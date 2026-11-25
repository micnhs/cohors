"""Run log, incremental cursors and ledger entries shared by all connectors."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy.orm import Session

from .. import audit
from ..models import utcnow
from .models import ConnectorCursor, ConnectorRun


def get_cursor(db: Session, key: str) -> str | None:
    c = db.get(ConnectorCursor, key)
    return c.value if c else None


def set_cursor(db: Session, key: str, value: str | None) -> None:
    c = db.get(ConnectorCursor, key)
    if c is None:
        db.add(ConnectorCursor(cursor_key=key, value=value))
    else:
        c.value = value
        c.updated_at = utcnow()


def start_run(db: Session, kind: str, source: str, trigger: str, started_by: str | None, cursor: str | None) -> ConnectorRun:
    run = ConnectorRun(kind=kind, source=source, trigger=trigger, started_by=started_by, cursor_before=cursor, stats={})
    db.add(run)
    db.flush()
    return run


def finish_run(db: Session, run: ConnectorRun, status: str, stats: dict, error: str | None = None,
               cursor_after: str | None = None, actor: str = "system") -> None:
    run.status = status
    run.stats = stats
    run.error = (error or None) and error[:4000]
    run.cursor_after = cursor_after
    run.finished_at = utcnow()
    audit.record(db, f"{run.kind}_FETCH_RUN", "connector_run", run.run_id, actor=actor or "system",
                 actor_type="USER" if run.trigger == "MANUAL" else "SYSTEM", to_status=status,
                 payload={"kind": run.kind, "source": run.source, "trigger": run.trigger, "stats": stats,
                          "error": run.error, "cursor_before": run.cursor_before, "cursor_after": cursor_after})


from ..server_texts import localize  # noqa: E402


def run_view(r: ConnectorRun) -> dict:
    return {"runId": str(r.run_id), "kind": r.kind, "source": r.source, "trigger": r.trigger, "status": r.status,
            "startedAt": _iso(r.started_at), "finishedAt": _iso(r.finished_at), "stats": r.stats or {}, "error": localize(r.error),
            "cursorBefore": r.cursor_before, "cursorAfter": r.cursor_after, "startedBy": r.started_by}


def _iso(v: datetime | None) -> str | None:
    return v.isoformat() if v else None


def as_uuid(v) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(v)) if v else None
    except ValueError:
        return None
