"""Replication heartbeat for the freshness display of Power BI and the Fabric Data Agent (review B5).

Every ``FABRIC_HEARTBEAT_SECONDS`` the backend rewrites the single row of ``pms.mirror_heartbeat``. Mirroring replicates
it like any other change, so ``pms_analytics.v_data_freshness`` and the semantic-model measures ``Data As Of`` /
``Data Freshness`` show when the mirror last received a change from Azure SQL and whether that lies within
``stale_after_seconds`` (interval + ``FABRIC_REPORT_STALE_SECONDS``). Unlike the age of the last business event this
also works on quiet days. It proves progress of the mirroring path (engine, connection, gateway), not completeness of
every table: the backend itself decides per call via the replication watermark (fabric_analytics).

Off by default (0): every beat is a change the VNet data gateway has to replicate, its capacity use is still unmeasured,
and the freshness SLO (interval/tolerance) is an open decision. Not a ledger table - operational metadata only.
"""
from __future__ import annotations

import logging
import socket
import threading

from sqlalchemy.orm import Session

from ..models import MirrorHeartbeat, utcnow

log = logging.getLogger(__name__)

HEARTBEAT_ID = 1


def beat(db: Session, interval_seconds: int, tolerance_seconds: int, writer: str | None = None) -> MirrorHeartbeat:
    """Upsert the heartbeat row (caller commits)."""
    row = db.get(MirrorHeartbeat, HEARTBEAT_ID)
    if row is None:
        row = MirrorHeartbeat(heartbeat_id=HEARTBEAT_ID)
        db.add(row)
    row.beat_at = utcnow()
    row.interval_seconds = int(interval_seconds)
    row.stale_after_seconds = int(interval_seconds) + max(int(tolerance_seconds), 0)
    row.writer = (writer or "")[:120] or None
    return row


def start(settings, stop: threading.Event) -> threading.Thread | None:
    """Start the heartbeat thread when ``fabric_heartbeat_seconds`` > 0; returns None when disabled."""
    interval = int(settings.fabric_heartbeat_seconds or 0)
    if interval <= 0:
        return None
    writer = f"{settings.app_env}:{socket.gethostname()}"[:120]
    tolerance = int(settings.fabric_report_stale_seconds or 0)

    def run() -> None:
        from ..database import session_scope

        while not stop.is_set():
            try:
                with session_scope() as db:
                    beat(db, interval, tolerance, writer)
            except Exception as exc:  # noqa: BLE001 - the next beat retries; a missing beat shows as "delayed"
                log.warning("mirror heartbeat failed: %s", exc)
            stop.wait(interval)

    thread = threading.Thread(target=run, daemon=True, name="mirror-heartbeat")
    thread.start()
    log.info("mirror heartbeat every %ss (stale after %ss)", interval, interval + max(tolerance, 0))
    return thread
