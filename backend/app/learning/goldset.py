"""Growing gold set (learning loop): closed / contested cases are promoted to gold candidates, QA curates the expected
values, pseudonymises and approves them (four-eyes); approved entries are frozen into immutable, hashed versions and
exported in the YAML format of the evaluation harness (``evals/gold/*.yaml``)."""
from __future__ import annotations

import hashlib
import json
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit
from ..models import AiCorrection, Case, CaseSignal, DeviceMaster, GoldCase, GoldSetVersion, Lot, Signal, utcnow
from ..services.workflow import WorkflowError

SEED_FILE = Path(__file__).resolve().parent.parent / "seed_data" / "gold_seed.json"
ELIGIBLE_STATES = ("CLOSED", "CLOSED_NOT_REPORTABLE", "ACKNOWLEDGED")
CURATOR_ROLES = ("QA",)
EXPECTED_KEYS = ("outcome", "category", "category_ok", "reportable", "report_type", "deadline_days", "deadline_ok",
                 "channel", "jurisdiction", "severity", "causality", "imdrf_a", "imdrf_e", "imdrf_f", "duplicate_of",
                 "cluster_with", "spht")


@lru_cache(maxsize=1)
def seed() -> dict:
    return json.loads(SEED_FILE.read_text(encoding="utf-8"))


def seed_entries() -> list[dict]:
    return [dict(e) for e in seed()["entries"]]


def _next_key(db: Session, prefix: str) -> str:
    n = db.scalar(select(func.count()).select_from(GoldCase)) or 0
    return f"{prefix}-{n + 1:04d}"


def _mask(text: str | None) -> str:
    from ..agents.pii import redact
    from ..services.knowledge import mask_pii

    red, _ = redact(text or "")
    return mask_pii(red, True)


def _days_ago(d) -> int | None:
    if d is None:
        return None
    d = d.date() if hasattr(d, "date") else d
    return max(0, (date.today() - d).days)


def _case_signal(db: Session, case: Case) -> dict:
    """Pseudonymised input signal of a case (original wording without PII, relative dates)."""
    sig = db.scalar(select(Signal).join(CaseSignal, CaseSignal.signal_id == Signal.signal_id)
                    .where(CaseSignal.case_id == case.case_id, CaseSignal.link_type == "PRIMARY"))
    dev = db.get(DeviceMaster, case.device_id) if case.device_id else None
    lot = db.get(Lot, case.lot_id) if case.lot_id else None
    sub = (sig.submitted_fields or {}) if sig else {}
    s = {"sourceType": (sig.source if sig else "HOSPITAL"), "jurisdiction": case.jurisdiction, "country": sig.country if sig else None,
         "title": _mask(sig.title if sig else case.title)[:300], "narrative": _mask(case.event_description),
         "device": {k: v for k, v in {"tradeName": dev.trade_name if dev else None, "udiDi": dev.udi_di if dev else None,
                                      "lot": lot.lot_number if lot else None}.items() if v},
         "outcome": sub.get("outcome"), "externalRef": f"GOLD-{case.case_number}"}
    pat = sub.get("patient") or {}
    if pat:  # age bands only (pseudonymisation)
        age = pat.get("age_years") or pat.get("ageYears")
        s["patient"] = {"ageYears": (int(age) // 5) * 5 if isinstance(age, (int, float)) else None, "sex": pat.get("sex")}
    return {"signal": {k: v for k, v in s.items() if v not in (None, "", {})},
            "awarenessDaysAgo": _days_ago(case.awareness_date), "eventDaysAgo": _days_ago(case.event_date)}


def _expected_from_case(db: Session, case: Case) -> dict:
    from .precedents import final_decision
    from ..models import ReportabilityDecision, current_decision_order

    fd = final_decision(db, case)
    dec = db.scalar(select(ReportabilityDecision).where(ReportabilityDecision.case_id == case.case_id)
                    .order_by(*current_decision_order()))
    imd = fd.get("imdrf") or {}
    caus = fd.get("causality")
    return {"outcome": "CASE", "category": fd.get("category"), "reportable": fd.get("reportable"),
            "report_type": getattr(dec, "report_type", None) if dec else None, "deadline_days": fd.get("deadline_days"),
            "jurisdiction": case.jurisdiction, "severity": fd.get("severity"), "causality": [caus] if caus else [],
            "imdrf_a": imd.get("A") or [], "imdrf_e": imd.get("E") or [], "imdrf_f": imd.get("F") or [],
            "spht": "required" if fd.get("category") == "SPHT" else "never"}


def promote(db: Session, case: Case, user, justification: str) -> GoldCase:
    if not user.has("QA", "MedicalReviewer", "RAReviewer"):
        raise WorkflowError("Nur QA, Medical oder RA Reviewer können Gold-Kandidaten vorschlagen.", 403)
    if case.status not in ELIGIBLE_STATES:
        raise WorkflowError("Nur abgeschlossene Fälle können in das Gold-Set übernommen werden.", 409)
    if not (justification or "").strip():
        raise WorkflowError("Begründung erforderlich.", 422)
    if db.scalar(select(GoldCase).where(GoldCase.case_id == case.case_id, GoldCase.status != "REJECTED")) is not None:
        raise WorkflowError("Fall ist bereits Gold-Kandidat.", 409)
    corrections = db.scalar(select(func.count()).select_from(AiCorrection).where(AiCorrection.case_id == case.case_id)) or 0
    contested = corrections > 0 or bool((case.proposal or {}).get("dissent"))
    g = GoldCase(gold_key=_next_key(db, "GC"), case_id=case.case_id, kind="CASE", origin="PROMOTED", status="CANDIDATE",
                 contested=contested, signal=_case_signal(db, case), expected=_expected_from_case(db, case),
                 note=justification.strip()[:2000], pseudonymised=False, created_by=user.user_id)
    db.add(g)
    db.flush()
    audit.record(db, "GOLD_CANDIDATE_PROMOTED", "gold_case", g.gold_id, case_id=case.case_id, actor=user.user_id,
                 actor_type="USER", actor_role=user.primary_role("QA", "MedicalReviewer", "RAReviewer"),
                 justification=justification, payload={"gold_key": g.gold_key, "contested": contested,
                                                       "corrections": corrections, "expected": g.expected})
    return g


def create_twin(db: Session, user, *, twin_of: str, signal: dict, expected: dict, note: str) -> GoldCase:
    if not user.has(*CURATOR_ROLES):
        raise WorkflowError("Zwillingsfälle legt QA an.", 403)
    if not (note or "").strip():
        raise WorkflowError("Begründung/Notiz erforderlich (worin unterscheidet sich der Zwilling?).", 422)
    g = GoldCase(gold_key=_next_key(db, "GT"), kind="TWIN", origin="TWIN", twin_of=twin_of, status="CANDIDATE",
                 signal=signal, expected=_clean_expected(expected), note=note.strip()[:2000], pseudonymised=True,
                 created_by=user.user_id, curated_by=user.user_id)
    db.add(g)
    db.flush()
    audit.record(db, "GOLD_TWIN_CREATED", "gold_case", g.gold_id, actor=user.user_id, actor_type="USER", actor_role="QA",
                 justification=note, payload={"gold_key": g.gold_key, "twin_of": twin_of, "expected": g.expected})
    return g


def _clean_expected(exp: dict) -> dict:
    out = {k: v for k, v in (exp or {}).items() if k in EXPECTED_KEYS}
    out.setdefault("outcome", "CASE")
    if not out.get("category") and out["outcome"] == "CASE":
        raise WorkflowError("Erwartete Kategorie fehlt.", 422)
    return out


def curate(db: Session, g: GoldCase, user, *, expected: dict | None, signal: dict | None, note: str | None,
           debatable: bool | None, pseudonymised: bool | None, justification: str) -> GoldCase:
    if not user.has(*CURATOR_ROLES):
        raise WorkflowError("Kuratierung des Gold-Sets erfordert die Rolle QA.", 403)
    if g.status == "APPROVED":
        raise WorkflowError("Freigegebene Gold-Fälle sind eingefroren – neuen Kandidaten anlegen.", 409)
    if not (justification or "").strip():
        raise WorkflowError("Begründung erforderlich.", 422)
    before = {"expected": g.expected, "note": g.note, "debatable": g.debatable, "pseudonymised": g.pseudonymised}
    if expected is not None:
        g.expected = _clean_expected(expected)
    if signal is not None:
        g.signal = signal
    if note is not None:
        g.note = note[:2000]
    if debatable is not None:
        g.debatable = bool(debatable)
    if pseudonymised is not None:
        g.pseudonymised = bool(pseudonymised)
    g.curated_by, g.updated_at = user.user_id, utcnow()
    after = {"expected": g.expected, "note": g.note, "debatable": g.debatable, "pseudonymised": g.pseudonymised}
    audit.record(db, "GOLD_CURATED", "gold_case", g.gold_id, case_id=g.case_id, actor=user.user_id, actor_type="USER",
                 actor_role="QA", justification=justification,
                 payload={"gold_key": g.gold_key, "diff": [{"field": k, "before": before[k], "after": after[k]}
                                                           for k in after if before[k] != after[k]]})
    return g


def decide(db: Session, g: GoldCase, action: str, user, justification: str) -> GoldCase:
    """QA approves (four-eyes: not the person who promoted the case) or rejects a gold candidate."""
    if not user.has(*CURATOR_ROLES):
        raise WorkflowError("Freigabe des Gold-Sets erfordert die Rolle QA.", 403)
    if not (justification or "").strip():
        raise WorkflowError("Begründung erforderlich.", 422)
    action = (action or "").upper()
    if g.status != "CANDIDATE":
        raise WorkflowError(f"Gold-Fall ist bereits {g.status}.", 409)
    if action == "APPROVE":
        if g.created_by == user.user_id and g.kind != "TWIN":
            raise WorkflowError("Vier-Augen-Prinzip: Freigabe durch eine andere Person als den Vorschlagenden.", 409)
        if not g.pseudonymised:
            raise WorkflowError("Vor der Freigabe Pseudonymisierung bestätigen.", 422)
        _clean_expected(g.expected or {})
        g.status, g.approved_by, g.approved_at = "APPROVED", user.user_id, utcnow()
    elif action == "REJECT":
        g.status = "REJECTED"
    else:
        raise WorkflowError("Aktion APPROVE oder REJECT.", 422)
    g.updated_at = utcnow()
    audit.record(db, f"GOLD_{g.status}", "gold_case", g.gold_id, case_id=g.case_id, actor=user.user_id, actor_type="USER",
                 actor_role="QA", justification=justification, payload={"gold_key": g.gold_key, "expected": g.expected})
    return g


# ------------------------------------------------------------------------------------------------ versions / export
def _entry(g: GoldCase) -> dict:
    return {"key": g.gold_key, "origin": g.origin, "kind": g.kind, "twin_of": g.twin_of, "signal": g.signal,
            "expected": g.expected, "debatable": g.debatable, "note": g.note,
            "case_id": str(g.case_id) if g.case_id else None}


def approved_entries(db: Session) -> list[dict]:
    return [_entry(g) for g in db.scalars(select(GoldCase).where(GoldCase.status == "APPROVED").order_by(GoldCase.gold_key))]


def latest_version(db: Session) -> GoldSetVersion | None:
    return db.scalar(select(GoldSetVersion).order_by(GoldSetVersion.created_at.desc()))


def gate_entries(db: Session) -> tuple[list[dict], str]:
    """Seed (bf8e808 signals_json + twin) + latest frozen version (or all approved entries if none frozen yet)."""
    v = latest_version(db)
    extra = list(v.entries or []) if v else approved_entries(db)
    return [*seed_entries(), *extra], (v.version if v else f"{seed()['version']}+approved")


def _bump(prev: str | None) -> str:
    if not prev:
        return "1.1.0"
    major, minor, *_ = (prev.split(".") + ["0", "0"])[:3]
    return f"{major}.{int(minor) + 1}.0"


def freeze_version(db: Session, user, changelog: str) -> GoldSetVersion:
    if not user.has(*CURATOR_ROLES):
        raise WorkflowError("Versionierung des Gold-Sets erfordert die Rolle QA.", 403)
    if not (changelog or "").strip():
        raise WorkflowError("Changelog erforderlich.", 422)
    entries = approved_entries(db)
    prev = latest_version(db)
    content = json.dumps(entries, sort_keys=True, ensure_ascii=False, default=str)
    h = hashlib.sha256(content.encode("utf-8")).hexdigest()
    if prev is not None and prev.content_hash == h:
        raise WorkflowError(f"Keine Änderung seit Version {prev.version}.", 409)
    v = GoldSetVersion(version=_bump(prev.version if prev else None), gold_keys=[e["key"] for e in entries],
                       entries=entries, changelog=changelog.strip(), content_hash=h, created_by=user.user_id)
    db.add(v)
    db.flush()
    audit.record(db, "GOLD_SET_VERSION_CREATED", "gold_set_version", v.gold_set_version_id, actor=user.user_id,
                 actor_type="USER", actor_role="QA", justification=changelog,
                 payload={"version": v.version, "content_hash": h, "entries": len(entries), "keys": v.gold_keys})
    return v


def export_yaml(db: Session, version: GoldSetVersion | None = None) -> str:
    """Harness format (bf8e808 evals/gold/README.md): inputs inline (``kind: json_inline``)."""
    v = version or latest_version(db)
    entries = list(v.entries or []) if v else approved_entries(db)
    doc: dict[str, Any] = {
        "version": v.version if v else "draft", "set": "learning_loop",
        "source_docs": ["Cohors Lernkreislauf: freigegebene Gold-Fälle (QA, Vier-Augen)"],
        "changelog": [f"{v.version}: {v.changelog} (sha256 {v.content_hash[:12]})"] if v else ["draft: noch nicht eingefroren"],
        "signals": [],
    }
    for e in entries:
        sig = dict((e.get("signal") or {}).get("signal") or {})
        item: dict[str, Any] = {"id": e["key"], "input": {"kind": "json_inline", "signal": sig,
                                                          "awarenessDaysAgo": (e.get("signal") or {}).get("awarenessDaysAgo"),
                                                          "eventDaysAgo": (e.get("signal") or {}).get("eventDaysAgo")},
                                "chain": e["key"], "expected": e.get("expected") or {}}
        if e.get("twin_of"):
            item["twin_of"] = e["twin_of"]
        if e.get("debatable"):
            item["debatable"] = True
        if e.get("note"):
            item["note"] = e["note"]
        doc["signals"].append(item)
    return yaml.safe_dump(doc, allow_unicode=True, sort_keys=False, width=120)


def view(g: GoldCase) -> dict:
    return {"id": str(g.gold_id), "key": g.gold_key, "caseId": str(g.case_id) if g.case_id else None, "kind": g.kind,
            "origin": g.origin, "twinOf": g.twin_of, "status": g.status, "contested": g.contested, "signal": g.signal,
            "expected": g.expected, "debatable": g.debatable, "note": g.note, "pseudonymised": g.pseudonymised,
            "createdBy": g.created_by, "curatedBy": g.curated_by, "approvedBy": g.approved_by,
            "approvedAt": g.approved_at.isoformat() if g.approved_at else None,
            "createdAt": g.created_at.isoformat() if g.created_at else None}


def version_view(v: GoldSetVersion) -> dict:
    return {"id": str(v.gold_set_version_id), "version": v.version, "entries": len(v.gold_keys or []),
            "goldKeys": v.gold_keys or [], "changelog": v.changelog, "contentHash": v.content_hash,
            "createdBy": v.created_by, "createdAt": v.created_at.isoformat() if v.created_at else None}


def seed_view() -> list[dict]:
    return [{"key": e["key"], "kind": e["kind"], "origin": e["origin"], "twinOf": e.get("twin_of"),
             "expected": e["expected"], "debatable": e.get("debatable"), "note": e.get("note"),
             "title": ((e.get("signal") or {}).get("signal") or {}).get("title"), "sourceRef": e.get("source_ref")}
            for e in seed_entries()]
