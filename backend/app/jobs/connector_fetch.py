"""Scheduled connector runs (Container Apps job ``pms-connector-fetch``).

    python -m app.jobs.connector_fetch --kind fsn|masterdata|literature [--source X ...] [--loop SECONDS]

Literature is gated per source by its own cadence (LITERATURE_CADENCE_<SOURCE> minutes), so the job may run hourly and
only due sources actually call the APIs. FSN (daily) and master data (weekly) are gated by the job's cron schedule.
Every run is written to ``connector_run`` and to the audit ledger (``<KIND>_FETCH_RUN``)."""
from __future__ import annotations

import argparse
import json
import logging
import os
import time


def run_kind(db, kind: str, sources: list[str] | None = None, trigger: str = "SCHEDULE") -> list[dict]:
    if kind == "fsn":
        from ..connectors.fsn_service import run_fsn

        return run_fsn(db, sources, trigger=trigger, actor="connector_fetch")
    if kind == "masterdata":
        from ..connectors.eudamed import run_masterdata

        return [run_masterdata(db, trigger=trigger, actor="connector_fetch")]
    if kind == "literature":
        from ..connectors.literature_service import run_literature

        return run_literature(db, sources, trigger=trigger, actor="connector_fetch")
    raise ValueError(f"unknown kind {kind}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PMS connector fetch (FSN / EUDAMED master data / literature)")
    parser.add_argument("--kind", choices=["fsn", "masterdata", "literature"], default=os.environ.get("CONNECTOR_KIND", "fsn"))
    parser.add_argument("--source", action="append", help="restrict to authority/source code (repeatable)")
    parser.add_argument("--loop", type=int, default=0, help="repeat every N seconds (0 = run once)")
    args = parser.parse_args(argv)
    os.environ.setdefault("OTEL_SERVICE_NAME", f"pms-connector-{args.kind}")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    from ..connectors.models import ensure_tables
    from ..database import init_db, session_scope
    from ..observability import setup_observability

    setup_observability(os.environ["OTEL_SERVICE_NAME"])
    init_db()
    ensure_tables()
    failed = False
    while True:
        with session_scope() as db:
            results = run_kind(db, args.kind, args.source)
        for r in results:
            failed |= r.get("status") == "FAILED"
            print(json.dumps({"kind": args.kind, "source": r.get("source") or r.get("authority"), "status": r.get("status"),
                              "stats": r.get("stats"), "error": r.get("error")}, default=str))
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
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
