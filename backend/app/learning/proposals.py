"""Change-proposal workflow (change control) and shadow mode.

PROPOSED -> UNDER_REVIEW -> APPROVED (four-eyes: QA or RAReviewer, not the creator / reviewer-starter) -> RELEASED
(requires the latest evaluation-gate run of this proposal to be PASSED) | REJECTED. Release reloads the production
overlay; nothing is activated automatically.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, true
from sqlalchemy.orm import Session

from .. import audit
from ..models import Case, CaseSignal, ChangeProposal, EvalGateRun, ShadowRun, Signal, utcnow
from ..services.workflow import WorkflowError
from . import evalgate, overlay

log = logging.getLogger(__name__)

APPROVER_ROLES = ("QA", "RAReviewer")
COMPARE_FIELDS = ("category", "reportable", "deadline_days", "report_type", "channel", "spht", "severity", "causality")


def next_key(db: Session) -> str:
    n = db.scalar(select(func.count()).select_from(ChangeProposal)) or 0
    return f"CP-{n + 1:04d}"


def _need(text: str | None) -> str:
    if not (text or "").strip():
        raise WorkflowError("Begründung erforderlich.", 422)
    return text.strip()


def _log(db: Session, cp: ChangeProposal, event: str, user, note: str, **extra) -> None:
    audit.record(db, event, "change_proposal", cp.proposal_id, actor=user.user_id, actor_type="USER",
                 actor_role=user.primary_role(*APPROVER_ROLES, "Admin"), justification=note,
                 payload={"proposal_key": cp.proposal_key, "status": cp.status, "kind": cp.kind,
                          "target_agent": cp.target_agent, "change": cp.change, **extra})


def latest_gate(db: Session, cp: ChangeProposal) -> EvalGateRun | None:
    return db.scalar(select(EvalGateRun).where(EvalGateRun.proposal_id == cp.proposal_id)
                     .order_by(EvalGateRun.created_at.desc()))


def transition(db: Session, cp: ChangeProposal, action: str, user, note: str, *, change: dict | None = None) -> ChangeProposal:
    action = (action or "").upper()
    note = _need(note)
    if not user.has(*APPROVER_ROLES, "Admin"):
        raise WorkflowError("Änderungsvorschläge bearbeiten QA, RA Reviewer oder Admin.", 403)
    if action == "START_REVIEW":
        if cp.status != "PROPOSED":
            raise WorkflowError(f"Vorschlag ist {cp.status}.", 409)
        if change is not None:  # reviewer may refine the draft before approval
            cp.change = change
        cp.status, cp.reviewed_by = "UNDER_REVIEW", user.user_id
    elif action == "APPROVE":
        if cp.status != "UNDER_REVIEW":
            raise WorkflowError("Freigabe erst nach Prüfung (Status UNDER_REVIEW).", 409)
        if not user.has(*APPROVER_ROLES):
            raise WorkflowError("Freigabe nur durch QA oder RA Reviewer.", 403)
        if user.user_id in (cp.created_by, cp.reviewed_by):
            raise WorkflowError("Vier-Augen-Prinzip: Freigabe durch eine andere Person als Ersteller/Prüfer.", 409)
        cp.status, cp.approved_by, cp.approved_at = "APPROVED", user.user_id, utcnow()
    elif action == "RELEASE":
        if cp.status != "APPROVED":
            raise WorkflowError("Nur freigegebene Vorschläge können ausgerollt werden.", 409)
        if not user.has(*APPROVER_ROLES):
            raise WorkflowError("Release nur durch QA oder RA Reviewer.", 403)
        gate = latest_gate(db, cp)
        if gate is None or gate.status != "PASSED":
            raise WorkflowError("Evaluation-Gate muss vor dem Release bestanden sein "
                                f"(letzter Lauf: {gate.status if gate else 'keiner'}).", 409)
        cp.status, cp.released_by, cp.released_at, cp.gate_run_id = "RELEASED", user.user_id, utcnow(), gate.gate_run_id
        cp.shadow = False
    elif action == "REJECT":
        if cp.status in ("RELEASED", "REJECTED"):
            raise WorkflowError(f"Vorschlag ist bereits {cp.status}.", 409)
        cp.status, cp.shadow = "REJECTED", False
    elif action == "RETIRE":
        if cp.status != "RELEASED":
            raise WorkflowError("Nur ausgerollte Vorschläge können zurückgenommen werden.", 409)
        if not user.has(*APPROVER_ROLES):
            raise WorkflowError("Rücknahme nur durch QA oder RA Reviewer.", 403)
        cp.status = "REJECTED"
    else:
        raise WorkflowError("Unbekannte Aktion.", 422)
    cp.decision_note, cp.updated_at = note[:4000], utcnow()
    if action in ("RELEASE", "RETIRE"):
        db.flush()
        ov = overlay.load(db)
        with overlay.use(ov):
            suffix = overlay.ruleset_suffix()
        cp.released_version = f"overlay.v{ov.get('version', 0)}{suffix}" if action == "RELEASE" else None
    _log(db, cp, f"CHANGE_PROPOSAL_{action}", user, note,
         gate_run_id=str(cp.gate_run_id) if cp.gate_run_id else None, released_version=cp.released_version)
    return cp


def set_shadow(db: Session, cp: ChangeProposal, on: bool, user, note: str) -> ChangeProposal:
    if not user.has(*APPROVER_ROLES, "Admin"):
        raise WorkflowError("Schattenmodus steuern QA, RA Reviewer oder Admin.", 403)
    if cp.status not in ("UNDER_REVIEW", "APPROVED"):
        raise WorkflowError("Schattenmodus nur für Vorschläge in Prüfung oder freigegeben (noch nicht ausgerollt).", 409)
    cp.shadow, cp.updated_at = bool(on), utcnow()
    _log(db, cp, "CHANGE_PROPOSAL_SHADOW_" + ("ON" if on else "OFF"), user, _need(note))
    return cp


# ------------------------------------------------------------------------------------------------ shadow mode
def _case_entry(db: Session, case: Case) -> dict | None:
    sig = db.scalar(select(Signal).join(CaseSignal, CaseSignal.signal_id == Signal.signal_id)
                    .where(CaseSignal.case_id == case.case_id, CaseSignal.link_type == "PRIMARY"))
    if sig is None:
        return None
    from .goldset import _case_signal

    return {"key": case.case_number, "kind": "CASE", "signal": _case_signal(db, case), "expected": {},
            "case_id": str(case.case_id)}


def _delta(prod: dict, cand: dict) -> list[dict]:
    return [{"field": f, "production": prod.get(f), "candidate": cand.get(f)} for f in COMPARE_FIELDS
            if prod.get(f) != cand.get(f)]


def run_shadow(db: Session, cp: ChangeProposal, *, cases: int = 5, user_id: str = "shadow_job") -> list[ShadowRun]:
    """Candidate and production assess recent cases in parallel (dry run, comparison only)."""
    since = datetime.now(timezone.utc) - timedelta(days=90)
    recent = list(db.scalars(select(Case).where(Case.created_at >= since).order_by(Case.created_at.desc()).limit(cases)))
    prod_ov, cand_ov = evalgate.production_overlay(db), evalgate.candidate_overlay(db, cp)
    out = []
    for c in recent:
        entry = _case_entry(db, c)
        if entry is None:
            continue
        try:
            with overlay.use(prod_ov):
                prod = evalgate.dry_run(db, entry)
            with overlay.use(cand_ov):
                cand = evalgate.dry_run(db, entry)
        except Exception as exc:  # noqa: BLE001
            log.warning("shadow run %s failed: %s", c.case_number, exc)
            continue
        strip = lambda d: {k: d.get(k) for k in COMPARE_FIELDS}  # noqa: E731
        sr = ShadowRun(case_id=c.case_id, proposal_id=cp.proposal_id, candidate_label=cand_ov["label"],
                       production=strip(prod), candidate=strip(cand), delta=_delta(prod, cand))
        db.add(sr)
        out.append(sr)
    db.flush()
    audit.record(db, "SHADOW_RUN", "change_proposal", cp.proposal_id, actor=user_id,
                 actor_type="SYSTEM" if user_id == "shadow_job" else "USER",
                 payload={"proposal_key": cp.proposal_key, "cases": [str(s.case_id) for s in out],
                          "deltas": sum(1 for s in out if s.delta)})
    return out


def shadow_view(s: ShadowRun, case_number: str | None = None) -> dict:
    return {"id": str(s.shadow_run_id), "caseId": str(s.case_id) if s.case_id else None, "caseNumber": case_number,
            "candidate": s.candidate_label, "production": s.production, "candidateResult": s.candidate,
            "delta": s.delta or [], "createdAt": s.created_at.isoformat() if s.created_at else None}


def view(db: Session, cp: ChangeProposal, detail: bool = False) -> dict:
    gate = latest_gate(db, cp)
    out = {"id": str(cp.proposal_id), "key": cp.proposal_key, "kind": cp.kind, "title": cp.title,
           "targetAgent": cp.target_agent, "status": cp.status, "shadow": cp.shadow, "change": cp.change,
           "support": (cp.pattern or {}).get("support"), "createdBy": cp.created_by, "reviewedBy": cp.reviewed_by,
           "approvedBy": cp.approved_by, "releasedBy": cp.released_by, "releasedVersion": cp.released_version,
           "decisionNote": cp.decision_note, "approvedAt": cp.approved_at.isoformat() if cp.approved_at else None,
           "releasedAt": cp.released_at.isoformat() if cp.released_at else None,
           "createdAt": cp.created_at.isoformat() if cp.created_at else None,
           "gate": evalgate.view(gate) if gate else None}
    if detail:
        out["pattern"] = cp.pattern
        out["evidence"] = cp.evidence or []
        runs = list(db.scalars(select(ShadowRun).where(ShadowRun.proposal_id == cp.proposal_id)
                               .order_by(ShadowRun.created_at.desc()).limit(50)))
        nums = {c.case_id: c.case_number for c in db.scalars(select(Case).where(Case.case_id.in_([r.case_id for r in runs])))} if runs else {}
        out["shadowRuns"] = [shadow_view(r, nums.get(r.case_id)) for r in runs]
    return out


def shadow_cycle(session_factory) -> None:
    """Scheduled: proposals with shadow=True assess the latest cases in parallel."""
    with session_factory() as db:
        for cp in db.scalars(select(ChangeProposal).where(ChangeProposal.shadow == true())):
            try:
                run_shadow(db, cp, cases=3)
                db.commit()
            except Exception:  # noqa: BLE001
                db.rollback()
                log.exception("shadow cycle %s failed", cp.proposal_key)
