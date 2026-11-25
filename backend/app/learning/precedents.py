"""Precedent index from reviewed decisions with anti-anchoring safeguards.

* Only QA-approved (four-eyes vs. the proposer), closed, pseudonymised cases become precedents. Each precedent is tied
  to the ruleset version it was decided under and has a review/expiry date. Evaluation data (held-out cases of eval
  runs, ``is_eval_data``) can neither be proposed nor approved, and drops out of retrieval when marked later.
* Retrieval (AI Search index ``pms-precedents`` mirror, DB fallback) returns at most 3 precedents of the same device
  family and deliberately mixes outcomes (reportable and not reportable) so the agent sees contrasting decisions.
* Stage 2 (``medical_reconciliation``) may only touch judgement fields (causality within the related range, IMDRF A/E
  codes, a severity note). Hard-rule fields (severity, outcomes, seriousness, device relation, implied category ->
  reportability/category/deadline) are locked; the deterministic guard rejects every other change, every change without
  a precedent-specific justification and every adoption of a precedent value although outcome or failure mechanism
  differ (``anchoring_blocked``). If the applied changes would alter the implied category, all are reverted.
"""
from __future__ import annotations

import copy
import logging
from datetime import date, timedelta
from typing import Any, Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit, imdrf
from ..config import get_settings
from ..models import (AiCorrection, Case, CaseImdrf, DeviceMaster, Lot, Precedent, ReportabilityDecision, ReviewDecision,
                      current_decision_order, utcnow)
from ..services.workflow import WorkflowError

log = logging.getLogger(__name__)

MAX_PRECEDENTS = 3
ELIGIBLE_STATES = ("CLOSED", "CLOSED_NOT_REPORTABLE", "ACKNOWLEDGED")
APPROVER_ROLES = ("QA",)
ALLOWED_FIELDS = ("causality", "imdrf_A", "imdrf_E", "severity_note")
LOCKED_FIELDS = ("severity", "outcomes", "is_serious", "device_related", "individual_incident", "implied_category",
                 "reportability_tendency", "category", "deadline", "reportable")
RELATED_CAUSALITY = ("POSSIBLE", "PROBABLE", "CAUSAL")
REVIEW_MONTHS = 12
INDEX_NAME = "pms-precedents"
DIFF_DIMENSIONS = ("outcome", "product", "failure_mechanism", "lot", "jurisdiction")
DIFF_LABELS = {"outcome": "Patienten-Outcome", "product": "Produkt", "failure_mechanism": "Fehlermechanismus",
               "lot": "Lot", "jurisdiction": "Jurisdiktion"}
DIFF_LABELS_EN = {"outcome": "patient outcome", "product": "product", "failure_mechanism": "failure mechanism",
                  "lot": "lot", "jurisdiction": "jurisdiction"}
EVAL_DATA_ERROR = "Evaluationsdaten (Held-out-/Eval-Lauf) können kein Präzedenzfall werden."


# ------------------------------------------------------------------------------------------------ building / curation
def _next_key(db: Session) -> str:
    n = db.scalar(select(func.count()).select_from(Precedent)) or 0
    return f"PRC-{n + 1:04d}"


def _mask(text: str | None) -> str:
    from ..agents.pii import redact
    from ..services.knowledge import mask_pii

    red, _ = redact(text or "")
    return mask_pii(red, True)[:2000]


def specific_codes(codes: dict | None) -> list[str]:
    codes = codes or {}
    return [c for c in (codes.get("A") or []) if c not in imdrf.NON_SPECIFIC_A] + \
           [c for c in (codes.get("E") or []) if c not in imdrf.NON_SPECIFIC_E]


def final_decision(db: Session, case: Case) -> dict:
    """Reviewer-final values of a closed case (human overrides > stage-2 result > stage 1)."""
    from ..services.pipeline import effective_medical, latest_assessments

    runs = latest_assessments(db, case.case_id)
    med = effective_medical(runs)
    overrides = (case.proposal or {}).get("human_overrides") or {}
    human = [r.imdrf_code for r in case.imdrf_codes if r.origin == "HUMAN"]
    codes = {"A": [], "E": [], "F": []}
    if human:
        for c in human:
            codes.setdefault(c[:1], []).append(c)
    else:
        codes = {a: list((med.get("imdrf") or {}).get(a) or []) for a in ("A", "E", "F")}
    dec = db.scalar(select(ReportabilityDecision).where(ReportabilityDecision.case_id == case.case_id)
                    .order_by(*current_decision_order()))
    reviews = list(db.scalars(select(ReviewDecision).where(ReviewDecision.case_id == case.case_id)
                              .order_by(ReviewDecision.created_at)))
    sev = overrides.get("harm_severity") or med.get("severity")
    sev = {"SEVERE": "SERIOUS", "MODERATE": "NON_SERIOUS", "MILD": "NON_SERIOUS"}.get(sev, sev)
    rationale = " | ".join(x for x in [*(f"Medical Review: {r.justification}" for r in reviews
                                         if r.review_type == "MEDICAL_REVIEW" and r.justification),
                                       dec and dec.justification and f"RA: {dec.justification}"] if x)
    return {"category": case.final_category or case.ai_category, "reportable": dec.is_reportable if dec else
            bool((case.proposal or {}).get("reportable")), "deadline_days": (dec.deadline_days if dec else None)
            or (case.proposal or {}).get("deadline_days"), "causality": overrides.get("causality") or med.get("causality"),
            "severity": sev, "outcomes": med.get("outcomes") or [], "imdrf": codes, "rationale": rationale,
            "ruleset_version": (runs.get("risk_criticality").ruleset_version if runs.get("risk_criticality") else None)
            or (case.proposal or {}).get("ruleset_version")}


def propose(db: Session, case: Case, user, justification: str) -> Precedent:
    if not user.has("QA", "MedicalReviewer", "RAReviewer"):
        raise WorkflowError("Nur QA, Medical oder RA Reviewer können Präzedenzfälle vorschlagen.", 403)
    if case.status not in ELIGIBLE_STATES:
        raise WorkflowError("Nur abgeschlossene Fälle (geschlossen/nicht meldepflichtig/ACK) können Präzedenzfall werden.", 409)
    if case.is_eval_data:
        raise WorkflowError(EVAL_DATA_ERROR, 409)
    if not (justification or "").strip():
        raise WorkflowError("Begründung erforderlich.", 422)
    existing = db.scalar(select(Precedent).where(Precedent.case_id == case.case_id, Precedent.status != "RETIRED"))
    if existing is not None:
        raise WorkflowError(f"Fall ist bereits Präzedenzfall {existing.precedent_key}.", 409)
    fd = final_decision(db, case)
    dev = db.get(DeviceMaster, case.device_id) if case.device_id else None
    lot = db.get(Lot, case.lot_id) if case.lot_id else None
    corrected = (db.scalar(select(func.count()).select_from(AiCorrection).where(AiCorrection.case_id == case.case_id)) or 0) > 0
    p = Precedent(precedent_key=_next_key(db), case_id=case.case_id, status="CANDIDATE", device_family=case.device_family,
                  product_name=dev.trade_name if dev else None, lot_number=lot.lot_number if lot else None,
                  jurisdiction=case.jurisdiction, source=None, outcome=fd["severity"], outcomes=fd["outcomes"],
                  failure_mechanism=specific_codes(fd["imdrf"]), imdrf=fd["imdrf"], summary=_mask(case.event_description),
                  final_category=fd["category"], reportable=fd["reportable"], deadline_days=fd["deadline_days"],
                  causality=fd["causality"], severity=fd["severity"], decision_rationale=_mask(fd["rationale"]),
                  ai_corrected=corrected, ruleset_version=fd["ruleset_version"],
                  review_due=date.today() + timedelta(days=30 * REVIEW_MONTHS), pseudonymised=True,
                  created_by=user.user_id)
    db.add(p)
    db.flush()
    audit.record(db, "PRECEDENT_PROPOSED", "precedent", p.precedent_id, case_id=case.case_id, actor=user.user_id,
                 actor_type="USER", actor_role=user.primary_role("QA", "MedicalReviewer", "RAReviewer"),
                 justification=justification, payload={"precedent_key": p.precedent_key, "final": _snapshot(p)})
    return p


def _snapshot(p: Precedent) -> dict:
    return {"category": p.final_category, "reportable": p.reportable, "deadline_days": p.deadline_days,
            "causality": p.causality, "severity": p.severity, "imdrf": p.imdrf, "ruleset_version": p.ruleset_version,
            "review_due": p.review_due.isoformat() if p.review_due else None}


def decide(db: Session, p: Precedent, action: str, user, justification: str, review_due: str | None = None) -> Precedent:
    """QA approves (four-eyes: not the proposer), rejects or retires a precedent; extends the review date."""
    if not user.has(*APPROVER_ROLES):
        raise WorkflowError("Freigabe von Präzedenzfällen erfordert die Rolle QA.", 403)
    if not (justification or "").strip():
        raise WorkflowError("Begründung erforderlich.", 422)
    action = action.upper()
    before = p.status
    if action == "APPROVE":
        if p.status != "CANDIDATE":
            raise WorkflowError(f"Präzedenzfall ist {p.status}, nur Kandidaten können freigegeben werden.", 409)
        if p.created_by == user.user_id:
            raise WorkflowError("Vier-Augen-Prinzip: Vorschlagende Person darf den Präzedenzfall nicht freigeben.", 409)
        if not p.pseudonymised:
            raise WorkflowError("Präzedenzfall ist nicht pseudonymisiert.", 409)
        src = db.get(Case, p.case_id) if p.case_id else None
        if src is not None and src.is_eval_data:  # marked as evaluation data after the proposal
            raise WorkflowError(EVAL_DATA_ERROR, 409)
        p.status, p.approved_by, p.approved_at = "APPROVED", user.user_id, utcnow()
    elif action in ("REJECT", "RETIRE"):
        p.status = "RETIRED"
    elif action == "EXTEND":
        if p.status != "APPROVED":
            raise WorkflowError("Nur freigegebene Präzedenzfälle können verlängert werden.", 409)
    else:
        raise WorkflowError(f"Unbekannte Aktion {action}.", 422)
    if review_due:
        p.review_due = date.fromisoformat(review_due[:10])
    elif action == "EXTEND":
        p.review_due = date.today() + timedelta(days=30 * REVIEW_MONTHS)
    p.updated_at = utcnow()
    db.flush()
    event = {"APPROVE": "PRECEDENT_APPROVED", "REJECT": "PRECEDENT_REJECTED", "RETIRE": "PRECEDENT_RETIRED",
             "EXTEND": "PRECEDENT_REVIEW_EXTENDED"}[action]
    audit.record(db, event, "precedent", p.precedent_id, case_id=p.case_id, actor=user.user_id, actor_type="USER", actor_role="QA",
                 from_status=before, to_status=p.status, justification=justification,
                 payload={"precedent_key": p.precedent_key, "review_due": p.review_due.isoformat() if p.review_due else None})
    sync_index(p)
    return p


def active(db: Session, family: str | None = None) -> list[Precedent]:
    """Approved, not overdue precedents. A precedent whose source case was marked as evaluation data later (held-out
    case of an eval run) drops out of retrieval at once and returns when the mark is removed (no leakage into A/B runs)."""
    q = select(Precedent).where(Precedent.status == "APPROVED")
    if family:
        q = q.where(Precedent.device_family == family)
    today = date.today()
    pool = [p for p in db.scalars(q) if p.review_due is None or p.review_due >= today]
    ids = [p.case_id for p in pool if p.case_id is not None]
    if not ids:
        return pool
    evals = set(db.scalars(select(Case.case_id).where(Case.case_id.in_(ids), Case.is_eval_data == True)))  # noqa: E712
    return [p for p in pool if p.case_id not in evals]


# ------------------------------------------------------------------------------------------------ AI Search mirror
def _search_doc(p: Precedent) -> dict:
    return {"id": str(p.precedent_id), "precedent_key": p.precedent_key, "status": p.status,
            "device_family": p.device_family or "", "jurisdiction": p.jurisdiction or "", "outcome": p.outcome or "",
            "failure_mechanism": list(p.failure_mechanism or []), "final_category": p.final_category or "",
            "reportable": bool(p.reportable), "summary": p.summary or "", "rationale": p.decision_rationale or "",
            "ruleset_version": p.ruleset_version or "",
            "review_due": p.review_due.isoformat() + "T00:00:00Z" if p.review_due else None}


INDEX_FIELDS = [
    {"name": "id", "type": "Edm.String", "key": True, "filterable": True},
    {"name": "precedent_key", "type": "Edm.String", "filterable": True},
    {"name": "status", "type": "Edm.String", "filterable": True},
    {"name": "device_family", "type": "Edm.String", "filterable": True},
    {"name": "jurisdiction", "type": "Edm.String", "filterable": True},
    {"name": "outcome", "type": "Edm.String", "filterable": True},
    {"name": "failure_mechanism", "type": "Collection(Edm.String)", "filterable": True},
    {"name": "final_category", "type": "Edm.String", "filterable": True},
    {"name": "reportable", "type": "Edm.Boolean", "filterable": True},
    {"name": "summary", "type": "Edm.String", "searchable": True, "analyzer": "de.microsoft"},
    {"name": "rationale", "type": "Edm.String", "searchable": True, "analyzer": "de.microsoft"},
    {"name": "ruleset_version", "type": "Edm.String", "filterable": True},
    {"name": "review_due", "type": "Edm.DateTimeOffset", "filterable": True},
]


def _search_call(method: str, path: str, body: dict | None = None):
    import httpx
    from azure.identity import DefaultAzureCredential

    s = get_settings()
    token = DefaultAzureCredential().get_token("https://search.azure.com/.default").token
    url = f"{s.search_endpoint.rstrip('/')}{path}{'&' if '?' in path else '?'}api-version=2024-07-01"
    return httpx.request(method, url, json=body, headers={"Authorization": f"Bearer {token}"}, timeout=15)


def sync_index(p: Precedent) -> str:
    """Mirror a precedent into the AI Search index (approved -> upload, otherwise delete). Best effort; the DB stays
    authoritative and retrieval falls back to it."""
    if not get_settings().search_endpoint:
        return "local"
    try:
        if p.status == "APPROVED":
            r = _search_call("POST", f"/indexes/{INDEX_NAME}/docs/index",
                             {"value": [{"@search.action": "mergeOrUpload", **_search_doc(p)}]})
            if r.status_code == 404:
                _search_call("PUT", f"/indexes/{INDEX_NAME}", {"name": INDEX_NAME, "fields": INDEX_FIELDS})
                r = _search_call("POST", f"/indexes/{INDEX_NAME}/docs/index",
                                 {"value": [{"@search.action": "mergeOrUpload", **_search_doc(p)}]})
        else:
            r = _search_call("POST", f"/indexes/{INDEX_NAME}/docs/index",
                             {"value": [{"@search.action": "delete", "id": str(p.precedent_id)}]})
        return "ai_search" if r.status_code < 300 else f"error:{r.status_code}"
    except Exception as exc:  # noqa: BLE001
        log.warning("precedent index sync failed: %s", exc)
        return "error"


def _search_ids(family: str, text: str) -> list[str] | None:
    if not get_settings().search_endpoint:
        return None
    try:
        r = _search_call("POST", f"/indexes/{INDEX_NAME}/docs/search",
                         {"search": text[:500] or "*", "top": 20, "select": "id",
                          "filter": f"status eq 'APPROVED' and device_family eq '{family.replace(chr(39), '')}'"})
        if r.status_code >= 300:
            return None
        return [d["id"] for d in r.json().get("value", [])]
    except Exception as exc:  # noqa: BLE001
        log.info("precedent search fallback to DB: %s", exc)
        return None


# ------------------------------------------------------------------------------------------------ retrieval
def case_facts(med: dict, device: dict, jurisdiction: str | None) -> dict:
    return {"severity": med.get("severity"), "outcomes": med.get("outcomes") or [],
            "failure_mechanism": specific_codes(med.get("imdrf")), "imdrf": med.get("imdrf") or {},
            "device_family": device.get("device_family"), "product_name": device.get("trade_name"),
            "lot_number": device.get("lot_number"), "jurisdiction": jurisdiction, "causality": med.get("causality")}


def differences(facts: dict, p: Precedent) -> dict[str, bool]:
    fm_case, fm_p = set(facts["failure_mechanism"]), set(p.failure_mechanism or [])
    return {
        "outcome": (facts.get("severity") or "") != (p.severity or ""),
        "product": (facts.get("device_family") != p.device_family)
        or bool(facts.get("product_name") and p.product_name and facts["product_name"] != p.product_name),
        "failure_mechanism": fm_case != fm_p and not (fm_case & fm_p) if (fm_case or fm_p) else False,
        "lot": (facts.get("lot_number") or "") != (p.lot_number or ""),
        "jurisdiction": (facts.get("jurisdiction") or "EU") != (p.jurisdiction or "EU"),
    }


def _score(facts: dict, p: Precedent) -> float:
    codes_c, codes_p = facts.get("imdrf") or {}, p.imdrf or {}
    a = len(set(codes_c.get("A") or []) & set(codes_p.get("A") or []) - set(imdrf.NON_SPECIFIC_A))
    e = len(set(codes_c.get("E") or []) & set(codes_p.get("E") or []) - set(imdrf.NON_SPECIFIC_E))
    return 3 * a + 2 * e + (1 if facts.get("severity") == p.severity else 0) + \
        (0.5 if facts.get("lot_number") and facts["lot_number"] == p.lot_number else 0) + \
        (0.25 if facts.get("jurisdiction") == p.jurisdiction else 0)


def retrieve(db: Session, facts: dict, *, exclude_case_id=None, narrative: str = "", k: int = MAX_PRECEDENTS) -> tuple[list[Precedent], dict]:
    """At most ``k`` approved, non-expired precedents of the same family with outcome mixing."""
    family = facts.get("device_family")
    if not family:
        return [], {"backend": "none", "mixed": False}
    pool = [p for p in active(db, family) if p.case_id != exclude_case_id]
    backend = "db"
    ids = _search_ids(family, narrative)
    if ids is not None:
        backend = "ai_search"
        pool = [p for p in pool if str(p.precedent_id) in set(ids)] or pool
    scored = sorted(((round(_score(facts, p), 2), p) for p in pool), key=lambda x: (-x[0], x[1].precedent_key))
    scored = [(s, p) for s, p in scored if s > 0]
    chosen: list[Precedent] = []
    # deliberately mix outcomes: best reportable and best not-reportable precedent first, then by similarity
    for want in (True, False):
        best = next((p for s, p in scored if bool(p.reportable) == want and p not in chosen), None)
        if best is not None:
            chosen.append(best)
    for s, p in scored:
        if len(chosen) >= k:
            break
        if p not in chosen:
            chosen.append(p)
    chosen = sorted(chosen[:k], key=lambda p: -_score(facts, p))
    mixed = len({bool(p.reportable) for p in chosen}) > 1
    return chosen, {"backend": backend, "mixed": mixed, "candidates": len(scored),
                    "scores": {p.precedent_key: round(_score(facts, p), 2) for p in chosen}}


def agent_view(p: Precedent, diffs: dict) -> dict:
    return {"precedent_id": p.precedent_key, "device_family": p.device_family, "product": p.product_name,
            "lot": p.lot_number, "jurisdiction": p.jurisdiction, "outcome": p.severity, "outcomes": p.outcomes,
            "failure_mechanism": p.failure_mechanism, "imdrf": p.imdrf, "summary": p.summary,
            "reviewer_final": {"category": p.final_category, "reportable": p.reportable, "deadline_days": p.deadline_days,
                               "causality": p.causality, "rationale": p.decision_rationale},
            "ai_was_corrected": p.ai_corrected, "ruleset_version": p.ruleset_version,
            "differences_to_current_case": diffs}


# ------------------------------------------------------------------------------------------------ guard
def _stage_summary(m: dict) -> dict:
    return {k: copy.deepcopy(m.get(k)) for k in ("severity", "outcomes", "is_serious", "device_related", "causality",
                                                 "imdrf", "primary_imdrf_code", "implied_category",
                                                 "reportability_tendency")}


def _adopts(field: str, value: Any, p: dict, stage1: dict) -> bool:
    final = p.get("reviewer_final") or {}
    if field == "causality":
        return value == final.get("causality") and value != stage1.get("causality")
    if field in ("imdrf_A", "imdrf_E"):
        annex = field[-1]
        vals = set(value if isinstance(value, list) else [value])
        return bool(vals) and vals <= set((p.get("imdrf") or {}).get(annex) or []) \
            and vals != set((stage1.get("imdrf") or {}).get(annex) or [])
    return False


def guard(stage1: dict, out: dict, precedents: list[dict], renormalize: Callable[[dict], None],
          lang: str | None = None) -> dict:
    """Deterministic anti-anchoring guard over the stage-2 proposal; returns the enriched agent output with
    ``final_assessment`` (in place). Rejection reasons/notes follow ``lang`` (de|en; default: output/system setting)."""
    from ..i18n import L, normalize, system_agent_language

    lang = normalize(lang) or normalize(out.get("output_language")) or system_agent_language(None)
    labels = DIFF_LABELS if lang == "de" else DIFF_LABELS_EN
    final = copy.deepcopy(stage1)
    by_id = {p["precedent_id"]: p for p in precedents}
    cat = imdrf.catalog()
    applied, rejected = [], []
    attempts = blocked = 0
    for ch in out.get("proposed_changes") or []:
        if not isinstance(ch, dict):
            continue
        f, v, pid = ch.get("field"), ch.get("value"), ch.get("precedent_id")
        just = (ch.get("justification") or "").strip()
        p = by_id.get(pid)
        adopts = bool(p) and _adopts(f, v, p, stage1)
        diffs = (p or {}).get("differences_to_current_case") or {}
        reason = None
        if f not in ALLOWED_FIELDS:
            reason = L(lang, "Feld gesperrt – harte Regeln/Stufe 1 haben Vorrang (erlaubt: Kausalität, IMDRF A/E, Schweregrad-Hinweis)",
                       "Field locked – hard rules/stage 1 take precedence (allowed: causality, IMDRF A/E, severity note)")
        elif p is None:
            reason = L(lang, "Kein verwendeter Präzedenzfall referenziert", "No precedent in use referenced")
        elif len(just) < 20:
            reason = L(lang, "Konkrete, präzedenzfallbezogene Begründung fehlt – Stufe 1 bleibt",
                       "Specific, precedent-related justification missing – stage 1 stands")
        elif adopts and (diffs.get("outcome") or diffs.get("failure_mechanism")):
            attempts += 1
            blocked += 1
            differing = [labels[d] for d in ("outcome", "failure_mechanism") if diffs.get(d)]
            reason = L(lang, "Anchoring-Schutz: Wert des Präzedenzfalls übernommen, obwohl " + " und ".join(differing) + " abweichen",
                       "Anchoring guard: precedent value adopted although " + " and ".join(differing) + " differ")
        elif f == "causality":
            if v not in RELATED_CAUSALITY or stage1.get("causality") not in RELATED_CAUSALITY:
                reason = L(lang, "Kausalität nur innerhalb möglich/wahrscheinlich/kausal anpassbar (kein Wechsel zu/von 'nicht bezogen')",
                           "Causality can only be adjusted within possible/probable/causal (no change to/from 'not related')")
        elif f in ("imdrf_A", "imdrf_E"):
            vals = v if isinstance(v, list) else [v]
            bad = [c for c in vals if c not in cat.get(f[-1], {})]
            if bad or not vals:
                reason = L(lang, "IMDRF-Code nicht im Katalog", "IMDRF code not in catalogue") + f": {', '.join(map(str, bad)) or '–'}"
        if reason:
            rejected.append({**ch, "reason": reason})
            continue
        if adopts:
            attempts += 1
        if f == "causality":
            final["causality"] = v
        elif f in ("imdrf_A", "imdrf_E"):
            final.setdefault("imdrf", {})[f[-1]] = list(v if isinstance(v, list) else [v])
        elif f == "severity_note":
            final["severity_note"] = str(v)[:500]
        applied.append({**ch, "from": stage1.get("causality") if f == "causality"
                        else (stage1.get("imdrf") or {}).get(f[-1]) if f.startswith("imdrf") else None,
                        "adopts_precedent_value": adopts})
    if applied:
        if any(c["field"].startswith("imdrf") for c in applied):
            a, e = final["imdrf"].get("A") or [], final["imdrf"].get("E") or []
            final["primary_imdrf_code"] = next((c for c in a if c not in imdrf.NON_SPECIFIC_A), None) or (e[0] if e else None)
        renormalize(final)
        locked_changed = [k for k in ("implied_category", "reportability_tendency", "is_serious", "severity")
                          if final.get(k) != stage1.get(k)]
        if locked_changed:
            locked = ", ".join(locked_changed)
            rejected += [{**c, "reason": L(lang, f"Änderung hätte {locked} verändert – harte Regeln haben Vorrang, Stufe 1 bleibt",
                                           f"Change would have altered {locked} – hard rules take precedence, stage 1 stands")}
                         for c in applied]
            applied, final = [], copy.deepcopy(stage1)
    final["stage"] = 2 if applied else 1
    analysis = [a for a in (out.get("analysis") or []) if isinstance(a, dict)]
    seen = {a.get("precedent_id") for a in analysis}
    for p in precedents:  # every precedent needs an explicit difference analysis
        if p["precedent_id"] not in seen:
            analysis.append({"precedent_id": p["precedent_id"], "changes_result": False,
                             "note": L(lang, "Vom System ergänzt (Agent lieferte keine Analyse) – Stufe 1 bleibt.",
                                       "Added by the system (agent provided no analysis) – stage 1 stands."),
                             "differences": {d: {"differs": v} for d, v in p["differences_to_current_case"].items()}})
    for a in analysis:  # deterministic differences are authoritative next to the agent's wording
        p = by_id.get(a.get("precedent_id"))
        if p:
            a["differences_computed"] = p["differences_to_current_case"]
            a["reviewer_final"] = p.get("reviewer_final")
    out.update({"analysis": analysis, "applied_changes": applied, "rejected_changes": rejected,
                "changed": bool(applied), "stage1": _stage_summary(stage1), "final_assessment": final,
                "precedents_used": [p["precedent_id"] for p in precedents],
                "anchoring": {"adoption_attempts_with_differences": blocked, "blocked": blocked,
                              "adoptions": sum(1 for c in applied if c.get("adopts_precedent_value")),
                              "attempts": attempts}})
    return out


def view(p: Precedent) -> dict:
    return {"id": str(p.precedent_id), "key": p.precedent_key, "caseId": str(p.case_id) if p.case_id else None,
            "status": p.status, "deviceFamily": p.device_family, "productName": p.product_name, "lotNumber": p.lot_number,
            "jurisdiction": p.jurisdiction, "outcome": p.outcome, "outcomes": p.outcomes or [],
            "failureMechanism": p.failure_mechanism or [], "imdrf": p.imdrf or {}, "summary": p.summary,
            "finalCategory": p.final_category, "reportable": p.reportable, "deadlineDays": p.deadline_days,
            "causality": p.causality, "severity": p.severity, "decisionRationale": p.decision_rationale,
            "aiCorrected": p.ai_corrected, "rulesetVersion": p.ruleset_version,
            "reviewDue": p.review_due.isoformat() if p.review_due else None,
            "expired": bool(p.review_due and p.review_due < date.today()), "pseudonymised": p.pseudonymised,
            "createdBy": p.created_by, "approvedBy": p.approved_by,
            "approvedAt": p.approved_at.isoformat() if p.approved_at else None,
            "createdAt": p.created_at.isoformat() if p.created_at else None}


def reconciliation_view(db: Session, out: dict | None, run=None) -> dict | None:
    if not out:
        return None
    keys = out.get("precedents_used") or []
    precs = {p.precedent_key: p for p in db.scalars(select(Precedent).where(Precedent.precedent_key.in_(keys)))} if keys else {}
    return {"precedentsUsed": [{**view(precs[k]), "differences": next((a.get("differences_computed") for a in out.get("analysis", [])
                                                                        if a.get("precedent_id") == k), None)}
                               for k in keys if k in precs],
            "analysis": out.get("analysis") or [], "appliedChanges": out.get("applied_changes") or [],
            "rejectedChanges": out.get("rejected_changes") or [], "changed": bool(out.get("changed")),
            "stage1": out.get("stage1"), "final": {k: (out.get("final_assessment") or {}).get(k)
                                                    for k in ("causality", "imdrf", "severity", "severity_note",
                                                              "implied_category")},
            "summary": out.get("summary"), "anchoring": out.get("anchoring") or {},
            "retrieval": out.get("retrieval") or {}, "status": "OK",
            "model": getattr(run, "model", None), "createdAt": run.created_at.isoformat() if run is not None and run.created_at else None}
