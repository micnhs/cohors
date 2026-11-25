"""Deadline Watch agent (concept section 4, agent 6).

Run as a job:  python -m app.jobs.deadline_watch   (OTEL_SERVICE_NAME=pms-deadline-watch)
Escalation levels at 50 / 75 / 90 % of the legal deadline consumed and at 100 % (overdue).
"""
from __future__ import annotations

import argparse
import logging
import os
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import audit
from ..models import Alert, Case, Deadline, utcnow
from ..observability import agent_span, deadline_escalations_total
from ..server_texts import deadline_alert_code, deadline_alert_text
from ..services.deadlines import consumed_fraction

log = logging.getLogger("app.jobs.deadline_watch")
AGENT = {"agent_name": "deadline_watch", "agent_version": "1.0.0", "model": "deterministic", "ruleset_version": None}
LEVELS = ((100, "OVERDUE"), (90, "CRITICAL"), (75, "ESCALATION"), (50, "INFO"))
STATE_OWNER = {"MEDICAL_REVIEW": "MedicalReviewer", "INFO_REQUESTED": "MedicalReviewer", "DEFERRED": "MedicalReviewer",
               "RA_REVIEW": "RAReviewer", "REPORT_DRAFTED": "PRRC", "SUBMISSION_APPROVED": "RAReviewer",
               "SUBMISSION_FAILED": "RAReviewer", "SUBMITTED": "RAReviewer"}


def _target_role(level: int, case: Case | None) -> str:
    if level >= 75:
        return "PRRC"
    return STATE_OWNER.get(case.status if case else "", "RAReviewer")


def run_once(db: Session, now: datetime | None = None) -> list[Alert]:
    now = now or utcnow()
    created: list[Alert] = []
    with agent_span("deadline_watch") as span:
        # evaluation data is never monitored (services/evaldata.py), also for deadlines set after the marking
        open_dls = select(Deadline).outerjoin(Case, Case.case_id == Deadline.case_id).where(
            Deadline.status == "OPEN", or_(Case.is_eval_data.is_(None), Case.is_eval_data == False))  # noqa: E712
        for dl in db.scalars(open_dls):
            pct = consumed_fraction(dl, now) * 100
            level, severity = next(((lv, sv) for lv, sv in LEVELS if pct >= lv), (0, None))
            if level <= (dl.escalation_level or 0):
                continue
            case = db.get(Case, dl.case_id) if dl.case_id else None
            ref = case.case_number if case else "–"
            role = _target_role(level, case)
            remaining_h = (dl.due_at - now).total_seconds() / 3600
            # stored in German (ledger/legacy clients); the API localises from code + params per request language
            msg = deadline_alert_text("de", level=level, deadline_type=dl.deadline_type, jurisdiction=dl.jurisdiction,
                                      case_ref=ref, due_at=dl.due_at, consumed_pct=pct, remaining_h=remaining_h,
                                      target_role=role)
            alert = Alert(deadline_id=dl.deadline_id, case_id=dl.case_id, severity=severity, escalation_level=level,
                          deadline_type=dl.deadline_type, target_role=role, message=msg)
            db.add(alert)
            db.flush()
            prev = dl.escalation_level or 0
            dl.escalation_level = level
            deadline_escalations_total.add(1, {"level": str(level), "deadline_type": dl.deadline_type})
            audit.record(db, "DEADLINE_ESCALATED", "deadline", dl.deadline_id, case_id=dl.case_id, actor="deadline_watch",
                         actor_type="AGENT", agent=AGENT,
                         payload={"from_level": prev, "level": level, "consumed_pct": round(pct, 1), "target_role": role,
                                  "alert_id": str(alert.alert_id), "due_at": dl.due_at.isoformat(), "deadline_type": dl.deadline_type,
                                  "message_code": deadline_alert_code(level), "remaining_hours": round(remaining_h, 1)})
            created.append(alert)
        span.set_attribute("pms.alerts_created", len(created))
    if created:
        log.info("deadline watch: %d escalation(s)", len(created))
    return created


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PMS Deadline Watch agent")
    parser.add_argument("--loop", type=int, default=0, help="repeat every N seconds (0 = run once)")
    args = parser.parse_args(argv)
    os.environ.setdefault("OTEL_SERVICE_NAME", "pms-deadline-watch")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    from ..database import init_db, session_scope
    from ..observability import setup_observability

    setup_observability(os.environ["OTEL_SERVICE_NAME"])
    init_db()
    import time

    while True:
        with session_scope() as db:
            alerts = run_once(db)
            print(f"deadline_watch: {len(alerts)} new alert(s)")
        if not args.loop:
            break
        time.sleep(args.loop)
    try:
        from opentelemetry import metrics, trace

        for p in (trace.get_tracer_provider(), metrics.get_meter_provider()):
            if hasattr(p, "force_flush"):
                p.force_flush()
    except Exception:  # noqa: BLE001
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
