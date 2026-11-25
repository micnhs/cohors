"""Structured reviewer feedback: one append-only ``ai_correction`` row per corrected field (AI value, human value,
reason code, agent/prompt/ruleset version) -> analysable feedback dataset (SQL view ``pms.v_feedback_dataset``,
Fabric mirroring, JSONL export). The dataset is fine-tuning capable, but no training is performed."""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..models import AgentAssessment, AiCorrection, Case
from ..observability import current_trace_id
from . import catalog

# field -> agent that produced the AI value
FIELD_AGENT = {"category": "risk_criticality", "deadline_days": "risk_criticality", "serious": "risk_criticality",
               "spht": "risk_criticality", "trend_relevant": "risk_criticality", "reportability": "risk_criticality",
               "report_type": "risk_criticality", "harm_severity": "medical_assessment", "causality": "medical_assessment",
               "imdrf_codes": "medical_assessment", "summary": "medical_assessment", "rationale": "medical_assessment",
               "duplicate": "signal_intake"}
# field edits (case master data) are produced by the intake/extraction agent
FIELD_EDIT_AGENT = "signal_intake"


def _agent_run(db: Session, case_id, agent: str) -> AgentAssessment | None:
    runs = list(db.scalars(select(AgentAssessment).where(AgentAssessment.case_id == case_id, AgentAssessment.agent_name == agent,
                                                         AgentAssessment.status == "OK").order_by(AgentAssessment.created_at)))
    if not runs and agent == "signal_intake":
        from ..models import CaseSignal

        sig_ids = [cs.signal_id for cs in db.scalars(select(CaseSignal).where(CaseSignal.case_id == case_id))]
        if sig_ids:
            runs = list(db.scalars(select(AgentAssessment).where(AgentAssessment.signal_id.in_(sig_ids),
                                                                 AgentAssessment.agent_name == agent,
                                                                 AgentAssessment.status == "OK")
                                   .order_by(AgentAssessment.created_at)))
    return runs[-1] if runs else None


def _medical_agent(db: Session, case_id) -> str:
    """If stage 2 (precedent reconciliation) changed the medical result, it is the producing agent of those values."""
    rec = _agent_run(db, case_id, "medical_reconciliation")
    return "medical_reconciliation" if rec is not None and (rec.output or {}).get("changed") else "medical_assessment"


def record_corrections(db: Session, case: Case, *, source: str, diff: list[dict], reasons: dict[str, str],
                       reason_text: str | None, justification: str | None, user, role: str | None,
                       review_decision_id=None, field_agent: dict | None = None) -> list[AiCorrection]:
    """Write one ``ai_correction`` per diff entry and one FEEDBACK_RECORDED audit event (ledger)."""
    if not diff:
        return []
    out = []
    for d in diff:
        f = d["field"]
        agent = (field_agent or {}).get(f) or FIELD_AGENT.get(f) or FIELD_EDIT_AGENT
        if agent == "medical_assessment":
            agent = _medical_agent(db, case.case_id)
        run = _agent_run(db, case.case_id, agent)
        ai_origin = d.get("beforeOrigin") in (None, "AI", "EXTRACTED", "AGENT") if source == "FIELD_EDIT" else True
        row = AiCorrection(case_id=case.case_id, review_decision_id=review_decision_id, source=source, field=f,
                           agent_name=agent, ai_value=d.get("before"), human_value=d.get("after"), ai_origin=ai_origin,
                           reason_code=reasons.get(f) or "OTHER", reason_text=reason_text, justification=justification,
                           agent_version=run.agent_version if run else None, model=run.model if run else None,
                           prompt_hash=run.prompt_hash if run else None,
                           ruleset_version=(run.ruleset_version if run else None) or (case.proposal or {}).get("ruleset_version"),
                           device_family=case.device_family, jurisdiction=case.jurisdiction, user_id=user.user_id, role=role,
                           trace_id=current_trace_id())
        db.add(row)
        out.append(row)
    db.flush()
    audit.record(db, "FEEDBACK_RECORDED", "case", case.case_id, case_id=case.case_id, actor=user.user_id, actor_type="USER",
                 actor_role=role, justification=justification,
                 payload={"source": source, "corrections": [
                     {"correction_id": str(r.correction_id), "field": r.field, "agent": r.agent_name, "ai_value": r.ai_value,
                      "human_value": r.human_value, "reason_code": r.reason_code, "agent_version": r.agent_version,
                      "prompt_hash": r.prompt_hash, "ruleset_version": r.ruleset_version} for r in out],
                     "reason_text": reason_text})
    return out


def correction_view(r: AiCorrection, case_number: str | None = None) -> dict[str, Any]:
    return {"id": str(r.correction_id), "caseId": str(r.case_id) if r.case_id else None, "caseNumber": case_number,
            "source": r.source, "field": r.field, "fieldLabel": catalog.FIELD_LABELS_DE.get(r.field, r.field),
            "agent": r.agent_name, "aiValue": r.ai_value, "humanValue": r.human_value, "aiOrigin": r.ai_origin,
            "reasonCode": r.reason_code, "reasonLabel": catalog.REASONS.get(r.reason_code, (r.reason_code,))[0],
            "reasonText": r.reason_text, "justification": r.justification, "agentVersion": r.agent_version,
            "model": r.model, "promptHash": r.prompt_hash, "rulesetVersion": r.ruleset_version,
            "deviceFamily": r.device_family, "jurisdiction": r.jurisdiction, "user": r.user_id, "role": r.role,
            "createdAt": r.created_at.isoformat() if r.created_at else None}


def case_corrections(db: Session, case_id) -> list[dict]:
    return [correction_view(r) for r in db.scalars(select(AiCorrection).where(AiCorrection.case_id == case_id)
                                                   .order_by(AiCorrection.created_at))]


def dataset(db: Session, *, include_input: bool = False, limit: int = 5000) -> list[dict]:
    """Feedback dataset (same columns as pms.v_feedback_dataset). ``include_input`` adds the pseudonymised narrative
    (instruction/expected-output pairs -> fine-tuning capable; no training in the pilot)."""
    rows = []
    cases: dict = {}
    for r in db.scalars(select(AiCorrection).order_by(AiCorrection.created_at).limit(limit)):
        c = cases.get(r.case_id)
        if c is None and r.case_id:
            c = cases[r.case_id] = db.get(Case, r.case_id)
        item = correction_view(r, c.case_number if c else None)
        item["isAiError"] = catalog.is_ai_error(r.reason_code) and r.ai_origin
        if include_input and c is not None:
            item["input"] = {"narrative": c.event_description, "deviceFamily": c.device_family,
                             "jurisdiction": c.jurisdiction}
        rows.append(item)
    return rows
