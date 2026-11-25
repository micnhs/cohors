"""Deviation analysis ("Abweichungsanalyse") and pattern job.

Systematic corrections (same agent, field, AI value -> human value, product family; support >= MIN_SUPPORT, only
reason codes that count as AI errors) become *change proposals* with their evidence cases. Nothing is activated:
proposals go through review, four-eyes approval and the evaluation gate (see ``proposals``).

Direction rule: a correction where the human was *stricter* on category/deadline becomes a RULE proposal (learned
rules may only tighten). A laxer pattern (AI too conservative) never becomes a rule, only a PROMPT hint for review.
"""
from __future__ import annotations

import hashlib
import json
import logging
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit
from ..agents import consensus
from ..models import AgentAssessment, AiCorrection, Case, ChangeProposal
from ..i18n import L, system_agent_language
from . import catalog

log = logging.getLogger(__name__)

MIN_SUPPORT = 3
STRICT = list(consensus.CATEGORY_STRICTNESS)
FIELD_AGENT = {"category": "risk_criticality", "deadline_days": "risk_criticality", "serious": "medical_assessment",
               "spht": "risk_criticality", "harm_severity": "medical_assessment", "causality": "medical_assessment",
               "imdrf_codes": "medical_assessment", "reportability": "risk_criticality", "report_type": "risk_criticality",
               "duplicate": "signal_intake"}
CATEGORY_DEADLINE = {"SPHT": 2, "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION": 10, "OTHER_SERIOUS_INCIDENT": 15}


# ------------------------------------------------------------------------------------------------ dashboard
def _month(dt) -> str:
    return dt.strftime("%Y-%m") if dt else "?"


def _rows(db: Session, since: datetime | None) -> list[AiCorrection]:
    q = select(AiCorrection)
    if since:
        q = q.where(AiCorrection.created_at >= since)
    return list(db.scalars(q.order_by(AiCorrection.created_at)))


def dashboard(db: Session, *, days: int = 365) -> dict:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = [r for r in _rows(db, since) if r.ai_origin]
    reviewed = list(db.scalars(select(Case).where(Case.status.notin_(("RECEIVED", "TRIAGED", "AI_ASSESSED", "MEDICAL_REVIEW",
                                                                        "AI_FAILED")))))
    reviewed = [c for c in reviewed if not c.created_at or c.created_at.replace(tzinfo=c.created_at.tzinfo or timezone.utc) >= since]
    n_cases = len(reviewed) or 1
    corrected_cases = {r.case_id for r in rows if catalog.is_ai_error(r.reason_code)}

    def rate(group: dict[str, set], denom: dict[str, int]) -> list[dict]:
        return sorted(({"key": k, "corrections": len(v), "cases": denom.get(k, 0),
                        "rate": round(len(v) / denom[k], 3) if denom.get(k) else None} for k, v in group.items()),
                      key=lambda x: -x["corrections"])

    by_agent, by_field, by_family, by_jur = defaultdict(set), defaultdict(set), defaultdict(set), defaultdict(set)
    fam_den = Counter(c.device_family or "?" for c in reviewed)
    jur_den = Counter(c.jurisdiction or "EU" for c in reviewed)
    for r in rows:
        if not catalog.is_ai_error(r.reason_code):
            continue
        by_agent[r.agent_name or "?"].add(r.case_id)
        by_field[r.field].add(r.case_id)
        by_family[r.device_family or "?"].add(r.case_id)
        by_jur[r.jurisdiction or "EU"].add(r.case_id)
    months: dict[str, dict] = defaultdict(lambda: {"corrections": 0, "aiErrors": 0, "cases": set(), "reviewed": 0})
    for c in reviewed:
        months[_month(c.created_at)]["reviewed"] += 1
    for r in rows:
        m = months[_month(r.created_at)]
        m["corrections"] += 1
        if catalog.is_ai_error(r.reason_code):
            m["aiErrors"] += 1
            m["cases"].add(r.case_id)
    timeline = [{"month": k, "corrections": v["corrections"], "aiErrors": v["aiErrors"], "casesCorrected": len(v["cases"]),
                 "casesReviewed": v["reviewed"], "rate": round(len(v["cases"]) / v["reviewed"], 3) if v["reviewed"] else None}
                for k, v in sorted(months.items())]
    direction = Counter(_direction(r) for r in rows if r.field in ("category", "deadline_days", "reportability"))
    reasons = Counter(r.reason_code for r in rows)
    shadow = _shadow_summary(db)
    return {
        "periodDays": days, "casesReviewed": len(reviewed), "casesCorrected": len(corrected_cases),
        "correctionRate": round(len(corrected_cases) / n_cases, 3), "corrections": len(rows),
        "byAgent": rate(by_agent, {k: len(reviewed) for k in by_agent}), "byField": rate(by_field, {k: len(reviewed) for k in by_field}),
        "byProduct": rate(by_family, dict(fam_den)), "byJurisdiction": rate(by_jur, dict(jur_den)),
        "timeline": timeline,
        "reasons": [{"code": k, "label": catalog.REASONS.get(k, (k,))[0], "count": v} for k, v in reasons.most_common()],
        "direction": {"stricter": direction.get("stricter", 0), "laxer": direction.get("laxer", 0)},
        "topPatterns": [p for p in detect(db, min_support=2)][:10],
        "shadow": shadow,
    }


def _shadow_summary(db: Session) -> list[dict]:
    from ..models import ShadowRun

    out: dict[str, dict] = {}
    for s in db.scalars(select(ShadowRun).order_by(ShadowRun.created_at.desc()).limit(500)):
        d = out.setdefault(s.candidate_label, {"candidate": s.candidate_label, "runs": 0, "deltas": 0, "fields": Counter()})
        d["runs"] += 1
        if s.delta:
            d["deltas"] += 1
            d["fields"].update(x["field"] for x in s.delta)
    return [{**v, "fields": dict(v["fields"]), "deltaRate": round(v["deltas"] / v["runs"], 3) if v["runs"] else None}
            for v in out.values()]


def _cat_rank(v: Any) -> int:
    return STRICT.index(v) if v in STRICT else len(STRICT)


def _direction(r: AiCorrection) -> str:
    if r.field == "category":
        return "stricter" if _cat_rank(r.human_value) < _cat_rank(r.ai_value) else "laxer"
    if r.field == "deadline_days":
        try:
            return "stricter" if int(r.human_value) < int(r.ai_value) else "laxer"
        except (TypeError, ValueError):
            return "laxer"
    if r.field == "reportability":
        return "stricter" if str(r.human_value).upper() in ("TRUE", "REPORTABLE", "1") else "laxer"
    return "n/a"


# ------------------------------------------------------------------------------------------------ pattern detection
def _signature(p: dict) -> str:
    return hashlib.sha256(json.dumps([p["agent"], p["field"], p["aiValue"], p["humanValue"], p["deviceFamily"]],
                                     default=str).encode()).hexdigest()[:16]


def detect(db: Session, *, min_support: int = MIN_SUPPORT) -> list[dict]:
    groups: dict[tuple, list[AiCorrection]] = defaultdict(list)
    for r in _rows(db, None):
        if not r.ai_origin or not catalog.is_ai_error(r.reason_code):
            continue
        key = (r.agent_name or FIELD_AGENT.get(r.field, "?"), r.field, json.dumps(r.ai_value, default=str, sort_keys=True),
               json.dumps(r.human_value, default=str, sort_keys=True), r.device_family)
        groups[key].append(r)
    out = []
    for (agent, field, ai_v, hu_v, fam), rs in groups.items():
        cases = sorted({str(r.case_id) for r in rs if r.case_id})
        if len(cases) < min_support:
            continue
        p = {"agent": agent, "field": field, "aiValue": json.loads(ai_v), "humanValue": json.loads(hu_v), "deviceFamily": fam,
             "support": len(cases), "caseIds": cases, "jurisdictions": sorted({r.jurisdiction or "EU" for r in rs}),
             "reasons": dict(Counter(r.reason_code for r in rs)), "direction": _direction(rs[0]),
             "rulesetVersions": sorted({r.ruleset_version for r in rs if r.ruleset_version}),
             "promptHashes": sorted({r.prompt_hash[:12] for r in rs if r.prompt_hash})}
        p["signature"] = _signature(p)
        out.append(p)
    return sorted(out, key=lambda x: -x["support"])


def _evidence(db: Session, pattern: dict) -> list[dict]:
    cases = {str(c.case_id): c for c in db.scalars(select(Case).where(Case.case_id.in_(
        [__import__("uuid").UUID(x) for x in pattern["caseIds"]])))}
    ev = []
    for r in db.scalars(select(AiCorrection).where(AiCorrection.field == pattern["field"])):
        if str(r.case_id) in pattern["caseIds"] and r.ai_value == pattern["aiValue"] and r.human_value == pattern["humanValue"]:
            c = cases.get(str(r.case_id))
            ev.append({"caseId": str(r.case_id), "caseNumber": c.case_number if c else None, "reasonCode": r.reason_code,
                       "justification": (r.justification or "")[:300], "aiValue": r.ai_value, "humanValue": r.human_value,
                       "agentVersion": r.agent_version, "promptHash": (r.prompt_hash or "")[:12],
                       "rulesetVersion": r.ruleset_version, "correctionId": str(r.correction_id),
                       "at": r.created_at.isoformat() if r.created_at else None})
    return ev


def _facts_of(db: Session, case_ids: list[str]) -> dict:
    """Common traits of the evidence cases (for a learned rule's ``when``)."""
    import uuid as _u

    outcomes: Counter = Counter()
    loss = 0
    n = 0
    for cid in case_ids:
        a = db.scalar(select(AgentAssessment).where(AgentAssessment.case_id == _u.UUID(cid),
                                                    AgentAssessment.agent_name == "medical_assessment",
                                                    AgentAssessment.status == "OK").order_by(AgentAssessment.created_at.desc()))
        if not a:
            continue
        n += 1
        outcomes.update(set(a.output.get("outcomes") or []))
        loss += 1 if a.output.get("loss_of_therapy_active_implant") else 0
    common = [o for o, k in outcomes.items() if n and k == n]
    return {"outcomes_all": common, "loss_of_therapy": (loss == n) if n else None}


def draft_change(db: Session, p: dict) -> dict:
    """RULE (only if the human was stricter on category/deadline) or PROMPT proposal for a pattern.

    Title, rationale and prompt hint are written in the system agent language (default en)."""
    lang = system_agent_language(db)
    fam, field = p["deviceFamily"], p["field"]
    label = L(lang, catalog.FIELD_LABELS_DE.get(field, field), catalog.FIELD_LABELS_EN.get(field, field))
    every = L(lang, "alle", "all")
    if field in ("category", "deadline_days") and p["direction"] == "stricter":
        target = p["humanValue"] if field == "category" else next(
            (c for c, d in CATEGORY_DEADLINE.items() if d == p["humanValue"]), None)
        if target:
            facts = _facts_of(db, p["caseIds"])
            when: dict[str, Any] = {"device_family": [fam] if fam else None, "jurisdiction": p["jurisdictions"],
                                    "device_related": True}
            if facts.get("outcomes_all"):
                when["outcomes_any"] = facts["outcomes_all"]
            if facts.get("loss_of_therapy"):
                when["loss_of_therapy"] = True
            if field == "category":
                when["category_in"] = [p["aiValue"]]
            when = {k: v for k, v in when.items() if v is not None}
            return {"kind": "RULE", "target_agent": "risk_criticality",
                    "title": L(lang, "Regel", "Rule") + f": {fam or every} – {label} {p['aiValue']} → {p['humanValue']} "
                                                        f"(n={p['support']})",
                    "change": {"rule": {"when": when, "then": {"min_category": target}},
                               "rationale": L(lang,
                                              f"In {p['support']} geprüften Fällen haben Reviewer {label} von {p['aiValue']} "
                                              f"auf {p['humanValue']} verschärft. Die Regel darf nur verschärfen.",
                                              f"In {p['support']} reviewed cases, reviewers made the {label} stricter, from "
                                              f"{p['aiValue']} to {p['humanValue']}. The rule may only make results stricter.")}}
    agent = p["agent"] if p["agent"] and p["agent"] != "?" else FIELD_AGENT.get(field, "medical_assessment")
    if agent == "risk_criticality" and field in ("causality", "imdrf_codes", "harm_severity", "serious"):
        agent = "medical_assessment"
    reasons = ", ".join(p["reasons"])
    hint = L(lang,
             f"Bei {fam or 'allen Produktfamilien'}: Reviewer korrigierten '{label}' wiederholt von {p['aiValue']} auf "
             f"{p['humanValue']} (n={p['support']}, Gründe: {reasons}). Prüfe dieses Feld bei vergleichbaren "
             f"Fällen besonders sorgfältig und begründe explizit, falls du bei {p['aiValue']} bleibst.",
             f"For {fam or 'all device families'}: reviewers repeatedly corrected '{label}' from {p['aiValue']} to "
             f"{p['humanValue']} (n={p['support']}, reasons: {reasons}). Check this field with particular care in comparable "
             f"cases and justify explicitly if you keep {p['aiValue']}.")
    rationale = L(lang, "Korrekturmuster aus geprüften Entscheidungen", "Correction pattern from reviewed decisions")
    if p["direction"] == "laxer":
        rationale += L(lang, " (Mensch laxer als KI: nie als Regel, nur als Prüfhinweis)",
                       " (human laxer than AI: never a rule, only a review hint)")
    return {"kind": "PROMPT", "target_agent": agent,
            "title": L(lang, "Prompt-Hinweis", "Prompt hint") + f" {agent}: {label} {p['aiValue']} → {p['humanValue']} "
                                                                 f"({fam or every}, n={p['support']})",
            "change": {"snippet": hint, "rationale": rationale}}


def run_job(db: Session, *, actor: str = "pattern_job", min_support: int = MIN_SUPPORT) -> list[ChangeProposal]:
    """Detect patterns and create PROPOSED change proposals (deduplicated by pattern signature)."""
    from .proposals import next_key

    existing = {(c.pattern or {}).get("signature") for c in db.scalars(select(ChangeProposal))
                if c.status not in ("REJECTED",)}
    created = []
    patterns = detect(db, min_support=min_support)
    for p in patterns:
        if p["signature"] in existing:
            continue
        d = draft_change(db, p)
        cp = ChangeProposal(proposal_key=next_key(db), kind=d["kind"], title=d["title"][:300], target_agent=d["target_agent"],
                            pattern=p, change=d["change"], evidence=_evidence(db, p), status="PROPOSED", created_by=actor)
        db.add(cp)
        db.flush()
        audit.record(db, "CHANGE_PROPOSAL_CREATED", "change_proposal", cp.proposal_id, actor=actor,
                     actor_type="SYSTEM" if actor == "pattern_job" else "USER",
                     payload={"proposal_key": cp.proposal_key, "kind": cp.kind, "target_agent": cp.target_agent,
                              "pattern_signature": p["signature"], "support": p["support"], "change": cp.change,
                              "evidence_cases": p["caseIds"]})
        created.append(cp)
    audit.record(db, "PATTERN_JOB_RUN", "change_proposal", None, actor=actor, actor_type="SYSTEM" if actor == "pattern_job" else "USER",
                 payload={"patterns": len(patterns), "created": [c.proposal_key for c in created], "min_support": min_support})
    return created


def count_corrections(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(AiCorrection)) or 0
