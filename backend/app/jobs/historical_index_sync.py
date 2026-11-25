"""Reconcile job for the live AI Search index ``historical-signals`` (Azure SQL -> index).

The backend pushes every signal seconds after commit (``services/historical_index``). This job repairs drift (failed
pushes, signals changed outside a hooked path, e.g. a medical review that edited IMDRF codes) by comparing content
hashes. Seed profiles are never touched.

Usage (Container Apps job ``caj-pms-hist-index-sync``, every 15 minutes)::

    python -m app.jobs.historical_index_sync [--dry-run]

Exit code 0 also when the feature flag HISTORICAL_INDEX_LIVE_ENABLED is off (nothing to do).
"""
from __future__ import annotations

import argparse
import json
import logging
import sys

log = logging.getLogger("historical_index_sync")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="report only, change nothing")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

    from ..database import session_scope
    from ..services import historical_index

    if not historical_index.enabled():
        log.info("HISTORICAL_INDEX_LIVE_ENABLED is off - nothing to do")
        print(json.dumps({"enabled": False}))
        return 0
    with session_scope() as db:
        report = historical_index.reconcile(db, dry_run=args.dry_run)
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
