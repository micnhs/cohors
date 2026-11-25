"""Evaluation/test data marking (Admin).

Eval harness runs (``EVAL-r<n>`` in externalRef/title) and orphaned eval cases must not distort production KPIs,
statistics (rates/trends), correlation, duplicate detection or deadline monitoring. Nothing is deleted (ledger):
signals and cases get ``is_eval_data = true``, open deadlines of these cases are cancelled and open alerts are
acknowledged – each change is recorded as EVAL_DATA_MARKED in the append-only audit ledger.

Invariants (eval round 2, Evaluation_Agentenqualitaet A4/A11):
* a case created from a signal that is already marked is evaluation data too (``inherit_from_signal``; cases
  00044–00048 had been created after the harness marked their signals and stayed production cases);
* stored agent output is never rewritten: links of a production case to records marked later are hidden when read
  (``production_links``; 00069 kept showing the SIMILAR_CASE link to the later marked eval case 00054).
"""
from __future__ import annotations

import uuid

from sqlalchemy import inspect, or_, select
from sqlalchemy.orm import Session

from .. import audit
from ..models import Alert, Case, CaseSignal, Deadline, Signal, utcnow


class EvalDataError(ValueError):
    pass


def _ids(values) -> list[uuid.UUID]:
    out = []
    for v in values or []:
        try:
            out.append(uuid.UUID(str(v)))
        except ValueError:
            continue
    return out


def mark(db: Session, *, actor: str, actor_role: str, justification: str, case_ids=None, signal_ids=None,
         external_ref_pattern: str | None = None, eval_data: bool = True) -> dict:
    if not (justification or "").strip() or len(justification.strip()) < 10:
        raise EvalDataError("justification required (min. 10 characters)")
    case_ids, signal_ids = list(case_ids or []), list(signal_ids or [])
    if not (case_ids or signal_ids or external_ref_pattern):
        raise EvalDataError("caseIds, signalIds or externalRefPattern required")
    cases: dict[uuid.UUID, Case] = {}
    for ref in case_ids:
        c = None
        try:
            c = db.get(Case, uuid.UUID(str(ref)))
        except ValueError:
            c = db.scalar(select(Case).where(Case.case_number == str(ref)))
        if c is not None:
            cases[c.case_id] = c
    signals: dict[uuid.UUID, Signal] = {s.signal_id: s for s in db.scalars(select(Signal).where(Signal.signal_id.in_(_ids(signal_ids))))} \
        if signal_ids else {}
    if external_ref_pattern:
        like = external_ref_pattern.replace("*", "%")
        if "%" not in like:
            like += "%"
        for s in db.scalars(select(Signal).where(Signal.is_historical == False,  # noqa: E712
                                                 or_(Signal.external_ref.like(like), Signal.title.like(like)))):
            signals[s.signal_id] = s
        for c in db.scalars(select(Case).where(Case.title.like(like))):
            cases[c.case_id] = c
    # close the set: signals of the cases and cases of the signals
    if cases:
        for cs in db.scalars(select(CaseSignal).where(CaseSignal.case_id.in_(list(cases)))):
            if cs.signal_id not in signals and (s := db.get(Signal, cs.signal_id)) is not None:
                signals[s.signal_id] = s
    if signals:
        for cs in db.scalars(select(CaseSignal).where(CaseSignal.signal_id.in_(list(signals)))):
            if cs.case_id not in cases and (c := db.get(Case, cs.case_id)) is not None:
                cases[c.case_id] = c
    if not (cases or signals):
        raise EvalDataError("no matching signals/cases found")
    flag = True if eval_data else None
    cancelled = acked = 0
    for s in signals.values():
        s.is_eval_data = flag
    for c in cases.values():
        c.is_eval_data = flag
        if eval_data:
            n_dl, n_al = _retire(db, c)
            cancelled, acked = cancelled + n_dl, acked + n_al
    from . import historical_index

    historical_index.schedule(db, *signals)  # eval marking removes them from historical-signals (unmarking re-adds)
    payload = {"evalData": eval_data, "justification": justification.strip(),
               "caseNumbers": sorted(c.case_number for c in cases.values()),
               "caseIds": sorted(str(i) for i in cases), "signalIds": sorted(str(i) for i in signals),
               "externalRefs": sorted(s.external_ref or "" for s in signals.values()),
               "externalRefPattern": external_ref_pattern, "deadlinesCancelled": cancelled, "alertsAcknowledged": acked}
    for c in cases.values():
        audit.record(db, "EVAL_DATA_MARKED" if eval_data else "EVAL_DATA_UNMARKED", "case", c.case_id, case_id=c.case_id,
                     actor=actor, actor_type="USER", actor_role=actor_role, payload=payload)
    for s in signals.values():
        audit.record(db, "EVAL_DATA_MARKED" if eval_data else "EVAL_DATA_UNMARKED", "signal", s.signal_id,
                     actor=actor, actor_type="USER", actor_role=actor_role,
                     payload={"evalData": eval_data, "justification": justification.strip(),
                              "externalRef": s.external_ref})
    db.flush()
    return {k: payload[k] for k in ("evalData", "caseIds", "caseNumbers", "signalIds", "externalRefs",
                                    "deadlinesCancelled", "alertsAcknowledged")}


def _retire(db: Session, case: Case) -> tuple[int, int]:
    """Evaluation cases leave deadline monitoring: open deadlines cancelled, open alerts acknowledged."""
    cancelled = acked = 0
    for d in db.scalars(select(Deadline).where(Deadline.case_id == case.case_id, Deadline.status == "OPEN")):
        d.status = "CANCELLED"
        cancelled += 1
    for a in db.scalars(select(Alert).where(Alert.case_id == case.case_id, Alert.acknowledged_at.is_(None))):
        a.acknowledged_at = utcnow()
        acked += 1
    return cancelled, acked


def signal_is_eval(db: Session, sig: Signal) -> bool:
    """Committed flag of the signal: background pipelines keep their objects across step commits
    (``expire_on_commit=False``) while the harness may mark the signal in the meantime."""
    if inspect(sig).persistent:
        db.refresh(sig, attribute_names=["is_eval_data"])
    return bool(sig.is_eval_data)


def inherit_from_signal(db: Session, case: Case, sig: Signal | None) -> bool:
    """End of every (re-)assessment: a case whose primary signal is evaluation data is evaluation data as well and
    keeps no open deadline/alert (the assessment may just have set one). Same effect as ``mark``, recorded as
    EVAL_DATA_INHERITED; production cases are untouched."""
    from_signal = sig is not None and signal_is_eval(db, sig)
    if not (from_signal or case.is_eval_data):
        return False
    newly = not case.is_eval_data
    case.is_eval_data = True
    cancelled, acked = _retire(db, case)
    if newly or cancelled or acked:
        audit.record(db, "EVAL_DATA_INHERITED", "case", case.case_id, case_id=case.case_id, actor="system",
                     payload={"evalData": True, "basis": "signal" if from_signal else "case",
                              "signalId": str(sig.signal_id) if sig is not None else None,
                              "externalRef": sig.external_ref if sig is not None else None,
                              "deadlinesCancelled": cancelled, "alertsAcknowledged": acked})
    db.flush()
    return True


def eval_signal_ids(db: Session, signal_ids) -> set[str]:
    """Signals marked as evaluation data themselves or through the case they belong to."""
    ids = _ids(signal_ids)
    if not ids:
        return set()
    hit = {str(i) for i in db.scalars(select(Signal.signal_id).where(Signal.signal_id.in_(ids),
                                                                     Signal.is_eval_data == True))}  # noqa: E712
    hit |= {str(i) for i in db.scalars(select(CaseSignal.signal_id).join(Case, Case.case_id == CaseSignal.case_id)
                                       .where(CaseSignal.signal_id.in_(ids), Case.is_eval_data == True))}  # noqa: E712
    return hit


def production_links(db: Session, items: list[dict] | None, case: Case | None,
                     key: str = "signal_id") -> tuple[list[dict], set[str]]:
    """Correlation items of a stored agent output as shown/used for ``case``: a production case does not show (or count
    in reports) signals that are evaluation data by now. Evaluation cases keep their full list. Returns
    ``(items, hidden signal ids)``."""
    items = list(items or [])
    if not items or (case is not None and case.is_eval_data):
        return items, set()
    hidden = eval_signal_ids(db, [i.get(key) for i in items])
    return [i for i in items if str(i.get(key)) not in hidden], hidden
