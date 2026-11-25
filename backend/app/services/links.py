"""Manual reviewer links between a case and other cases, signals or (historical / knowledge-base) documents.

Links live in the updatable ledger table ``case_link``; removal is a status change (never a delete). Both actions are
audited (LINK_ADDED / LINK_REMOVED). A confirmed DUPLICATE_OF link to another case marks the primary signal of this case
as duplicate, so it is not counted twice in the statistics and trend analysis.
"""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..models import Case, CaseLink, Signal, utcnow
from .casefields import primary_signal
from .workflow import WorkflowError

LINK_ROLES = ("MedicalReviewer", "RAReviewer", "PRRC", "Admin")
LINK_TYPES = ("DUPLICATE_OF", "RELATED", "SAME_LOT_TREND", "LITERATURE_FSN")
TARGET_TYPES = ("CASE", "SIGNAL", "DOCUMENT")


class LinkError(WorkflowError):
    def __init__(self, message: str, status_code: int = 422, detail_de: str | None = None):
        super().__init__(message, status_code)
        self.detail_de = detail_de


def _uuid(v: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(v))
    except ValueError:
        return None


def _resolve_target(db: Session, case: Case, target_type: str, target_id: str) -> tuple[str, str]:
    """Returns (normalised target id, label)."""
    if target_type == "CASE":
        tid = _uuid(target_id)
        other = db.get(Case, tid) if tid else db.scalar(select(Case).where(Case.case_number == target_id))
        if other is None:
            raise LinkError(f"case {target_id} not found", 404, f"Fall {target_id} nicht gefunden.")
        if other.case_id == case.case_id:
            raise LinkError("a case cannot be linked to itself", detail_de="Ein Fall kann nicht mit sich selbst verknüpft werden.")
        return str(other.case_id), f"{other.case_number} – {other.title or ''}".strip(" –")[:300]
    if target_type == "SIGNAL":
        tid = _uuid(target_id)
        sig = db.get(Signal, tid) if tid else db.scalar(select(Signal).where(Signal.external_ref == target_id))
        if sig is None:
            raise LinkError(f"signal {target_id} not found", 404, f"Signal {target_id} nicht gefunden.")
        return str(sig.signal_id), f"{sig.source}: {sig.title or sig.external_ref or (sig.narrative or '')[:80]}"[:300]
    if not target_id.strip():
        raise LinkError("targetId required", detail_de="Ziel-Dokument fehlt.")
    return target_id.strip()[:200], target_id.strip()[:300]


def add_link(db: Session, case: Case, *, target_type: str, target_id: str, link_type: str, justification: str, user,
             target_label: str | None = None) -> CaseLink:
    target_type, link_type = (target_type or "").upper(), (link_type or "").upper()
    if target_type not in TARGET_TYPES:
        raise LinkError(f"invalid targetType {target_type}", detail_de="Ungültiger Zieltyp (CASE, SIGNAL, DOCUMENT).")
    if link_type not in LINK_TYPES:
        raise LinkError(f"invalid linkType {link_type}", detail_de="Ungültiger Verknüpfungstyp.")
    if not (justification or "").strip():
        raise LinkError("justification required", detail_de="Für die Verknüpfung ist eine Begründung erforderlich.")
    if link_type == "DUPLICATE_OF" and target_type != "CASE":
        raise LinkError("DUPLICATE_OF requires a case as target",
                        detail_de="„Duplikat von“ ist nur zwischen zwei Fällen möglich.")
    tid, label = _resolve_target(db, case, target_type, str(target_id))
    dup = db.scalar(select(CaseLink).where(CaseLink.case_id == case.case_id, CaseLink.target_type == target_type,
                                           CaseLink.target_id == tid, CaseLink.link_type == link_type,
                                           CaseLink.status == "ACTIVE"))
    if dup is not None:
        raise LinkError("link already exists", 409, "Diese Verknüpfung besteht bereits.")
    if link_type == "DUPLICATE_OF":
        other = db.get(Case, uuid.UUID(tid))
        reverse = db.scalar(select(CaseLink).where(CaseLink.case_id == other.case_id, CaseLink.target_id == str(case.case_id),
                                                   CaseLink.link_type == "DUPLICATE_OF", CaseLink.status == "ACTIVE"))
        if reverse is not None:
            raise LinkError("circular duplicate", 409, "Der Zielfall ist bereits als Duplikat dieses Falls markiert.")
    link = CaseLink(case_id=case.case_id, target_type=target_type, target_id=tid,
                    target_label=(target_label or label)[:300], link_type=link_type, justification=justification.strip(),
                    status="ACTIVE", created_by=user.user_id, created_at=utcnow())
    db.add(link)
    db.flush()
    payload = {"targetType": target_type, "targetId": tid, "targetLabel": link.target_label, "linkType": link_type}
    if link_type == "DUPLICATE_OF":
        payload["duplicateSignal"] = _mark_duplicate(db, case, uuid.UUID(tid))
    audit.record(db, "LINK_ADDED", "case_link", link.link_id, case_id=case.case_id, actor=user.user_id, actor_type="USER",
                 actor_role=next((r for r in LINK_ROLES if r in user.roles), None), justification=link.justification,
                 payload=payload)
    if link_type == "DUPLICATE_OF":  # the intake agent missed this duplicate -> feedback dataset
        from ..learning import feedback

        feedback.record_corrections(db, case, source="DUPLICATE_LINK",
                                    diff=[{"field": "duplicate", "before": None, "after": link.target_label}],
                                    reasons={"duplicate": "DUPLICATE_MISSED"}, reason_text=None,
                                    justification=link.justification, user=user,
                                    role=next((r for r in LINK_ROLES if r in user.roles), None))
    return link


def remove_link(db: Session, case: Case, link_id: str, justification: str, user) -> CaseLink:
    lid = _uuid(link_id)
    link = db.get(CaseLink, lid) if lid else None
    if link is None or link.case_id != case.case_id:
        raise LinkError(f"link {link_id} not found", 404, "Verknüpfung nicht gefunden.")
    if link.status != "ACTIVE":
        raise LinkError("link already removed", 409, "Die Verknüpfung wurde bereits entfernt.")
    if not (justification or "").strip():
        raise LinkError("justification required", detail_de="Für das Entfernen ist eine Begründung erforderlich.")
    link.status, link.removed_by, link.removed_at = "REMOVED", user.user_id, utcnow()
    link.removal_justification = justification.strip()
    payload = {"targetType": link.target_type, "targetId": link.target_id, "linkType": link.link_type}
    if link.link_type == "DUPLICATE_OF":
        payload["duplicateSignalReverted"] = _unmark_duplicate(db, case, uuid.UUID(link.target_id))
    audit.record(db, "LINK_REMOVED", "case_link", link.link_id, case_id=case.case_id, actor=user.user_id, actor_type="USER",
                 actor_role=next((r for r in LINK_ROLES if r in user.roles), None), justification=link.removal_justification,
                 payload=payload)
    return link


def _mark_duplicate(db: Session, case: Case, other_case_id: uuid.UUID) -> str | None:
    sig, other = primary_signal(db, case), db.get(Case, other_case_id)
    osig = primary_signal(db, other) if other else None
    if sig is None or osig is None or sig.duplicate_of_signal_id is not None:
        return None
    sig.duplicate_of_signal_id = osig.signal_id
    from . import historical_index

    historical_index.schedule(db, sig.signal_id)
    return str(sig.signal_id)


def _unmark_duplicate(db: Session, case: Case, other_case_id: uuid.UUID) -> str | None:
    sig, other = primary_signal(db, case), db.get(Case, other_case_id)
    osig = primary_signal(db, other) if other else None
    if sig is None or osig is None or sig.duplicate_of_signal_id != osig.signal_id:
        return None
    # only revert what the manual link set (an automatic SIGNAL_DUPLICATE on intake keeps its own status)
    if sig.status == "DUPLICATE":
        return None
    sig.duplicate_of_signal_id = None
    from . import historical_index

    historical_index.schedule(db, sig.signal_id)
    return str(sig.signal_id)


def case_links(db: Session, case: Case) -> list[CaseLink]:
    return list(db.scalars(select(CaseLink).where(CaseLink.case_id == case.case_id).order_by(CaseLink.created_at)))

