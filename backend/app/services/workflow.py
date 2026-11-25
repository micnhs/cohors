"""Case lifecycle state machine – exactly concept section 4.1.

Every transition is validated against ``TRANSITIONS`` and written to the append-only ledger (audit_event).
Human gates: transitions marked in ``HUMAN_GATES`` can only be triggered by a user with one of the listed roles.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from .. import audit
from ..models import Case, utcnow


class WorkflowError(Exception):
    """Domain error -> API error ``{detail, code, detailDe, ...extra}`` (``extra`` keys on the top level)."""

    def __init__(self, message: str, status_code: int = 409, *, detail_de: str | None = None, code: str | None = None,
                 extra: dict | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.detail_de, self.code, self.extra = detail_de, code, extra or {}


STATES = (
    "RECEIVED", "TRIAGED", "AI_ASSESSED", "AI_FAILED", "MEDICAL_REVIEW", "DEFERRED", "INFO_REQUESTED", "RA_REVIEW",
    "CLOSED_NOT_REPORTABLE", "REPORT_DRAFTED", "SUBMISSION_APPROVED", "SUBMITTED", "ACKNOWLEDGED",
    "SUBMISSION_FAILED", "CLOSED",
)

# AI_FAILED (pilot extension of 4.1): agent pipeline failed or document needs manual extraction. The case is never shown
# as an empty review; it is either re-run (-> TRIAGED) or explicitly taken over for manual assessment (-> MEDICAL_REVIEW).
# Re-running the AI (-> TRIAGED) is also possible from the review states after corrected master data.
RERUN_FROM = {"AI_FAILED", "MEDICAL_REVIEW", "DEFERRED", "INFO_REQUESTED", "RA_REVIEW"}
RERUN_ROLES = ("MedicalReviewer", "RAReviewer", "Admin", "SYSTEM")

TRANSITIONS: dict[str, set[str]] = {
    "RECEIVED": {"TRIAGED", "AI_FAILED"},
    "TRIAGED": {"AI_ASSESSED", "AI_FAILED"},
    "AI_ASSESSED": {"MEDICAL_REVIEW", "AI_FAILED"},
    "AI_FAILED": {"TRIAGED", "MEDICAL_REVIEW"},
    "MEDICAL_REVIEW": {"DEFERRED", "RA_REVIEW", "INFO_REQUESTED", "TRIAGED"},
    "INFO_REQUESTED": {"MEDICAL_REVIEW", "TRIAGED"},
    "DEFERRED": {"MEDICAL_REVIEW", "TRIAGED"},
    "RA_REVIEW": {"CLOSED_NOT_REPORTABLE", "REPORT_DRAFTED", "TRIAGED"},
    "REPORT_DRAFTED": {"SUBMISSION_APPROVED"},
    "SUBMISSION_APPROVED": {"SUBMITTED"},
    "SUBMITTED": {"ACKNOWLEDGED", "SUBMISSION_FAILED"},
    "SUBMISSION_FAILED": {"REPORT_DRAFTED"},
    "ACKNOWLEDGED": {"CLOSED", "REPORT_DRAFTED"},  # -> REPORT_DRAFTED: linked follow-up report (Eval2 section 3.6)
    "CLOSED_NOT_REPORTABLE": set(),
    "CLOSED": set(),
}

# (from, to) -> roles allowed to trigger the transition (human gates). Other transitions are agent/system driven.
HUMAN_GATES: dict[tuple[str, str], tuple[str, ...]] = {
    ("MEDICAL_REVIEW", "DEFERRED"): ("MedicalReviewer",),
    ("MEDICAL_REVIEW", "RA_REVIEW"): ("MedicalReviewer",),
    ("MEDICAL_REVIEW", "INFO_REQUESTED"): ("MedicalReviewer",),
    ("DEFERRED", "MEDICAL_REVIEW"): ("MedicalReviewer", "SYSTEM"),  # manual reactivation or new trend
    ("INFO_REQUESTED", "MEDICAL_REVIEW"): ("MedicalReviewer", "SYSTEM"),  # follow-up information received
    ("RA_REVIEW", "CLOSED_NOT_REPORTABLE"): ("RAReviewer", "PRRC"),
    ("RA_REVIEW", "REPORT_DRAFTED"): ("RAReviewer", "PRRC"),
    ("REPORT_DRAFTED", "SUBMISSION_APPROVED"): ("PRRC",),
    ("SUBMISSION_APPROVED", "SUBMITTED"): ("RAReviewer", "PRRC"),
    ("SUBMISSION_FAILED", "REPORT_DRAFTED"): ("RAReviewer", "PRRC"),
    ("ACKNOWLEDGED", "CLOSED"): ("RAReviewer", "PRRC", "SYSTEM"),
    ("ACKNOWLEDGED", "REPORT_DRAFTED"): ("RAReviewer", "PRRC"),
    ("AI_FAILED", "MEDICAL_REVIEW"): ("MedicalReviewer",),  # manual assessment without AI
    **{(s, "TRIAGED"): RERUN_ROLES for s in RERUN_FROM},  # re-run AI analysis
}
CLOSED_STATES = {"CLOSED", "CLOSED_NOT_REPORTABLE"}
OPEN_REVIEW_STATES = {"MEDICAL_REVIEW", "RA_REVIEW", "INFO_REQUESTED", "REPORT_DRAFTED", "SUBMISSION_APPROVED",
                      "SUBMITTED", "SUBMISSION_FAILED", "ACKNOWLEDGED"}


def can_transition(from_status: str, to_status: str) -> bool:
    return to_status in TRANSITIONS.get(from_status, set())


def transition(db: Session, case: Case, to_status: str, *, actor: str = "system", actor_type: str = "SYSTEM",
               actor_role: str | None = None, justification: str | None = None, payload: dict | None = None,
               agent: dict | None = None, event_type: str = "CASE_TRANSITION") -> Case:
    frm = case.status
    if not can_transition(frm, to_status):
        raise WorkflowError(f"transition {frm} -> {to_status} not allowed (concept 4.1)")
    gate = HUMAN_GATES.get((frm, to_status))
    if gate is not None:
        allowed = actor_role in gate or (actor_type == "SYSTEM" and "SYSTEM" in gate)
        if not allowed:
            raise WorkflowError(f"human gate {frm} -> {to_status} requires role {'/'.join(r for r in gate if r != 'SYSTEM')}", 403)
    case.status = to_status
    case.updated_at = utcnow()
    if to_status in CLOSED_STATES:
        case.closed_at = utcnow()
    audit.record(db, event_type, "case", case.case_id, case_id=case.case_id, actor=actor, actor_type=actor_type,
                 actor_role=actor_role, from_status=frm, to_status=to_status, payload=payload or {},
                 justification=justification, agent=agent)
    return case


def next_case_number(db: Session, prefix: str = "PMS", now: datetime | None = None) -> str:
    from sqlalchemy import func, select

    year = (now or utcnow()).year
    like = f"{prefix}-{year}-%"
    n = db.scalar(select(func.count()).select_from(Case).where(Case.case_number.like(like))) or 0
    return f"{prefix}-{year}-{n + 1:05d}"
