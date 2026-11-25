"""Live consistency check Fabric vs. Azure SQL (single calculation basis, evidence after enabling the flag).

Compares on the current data - after Mirroring has caught up - the Fabric SQL analytics endpoint (mirrored ``pms.*`` +
``pms_analytics`` views) with the Azure SQL / Python path of the backend:

* every PMS-plan indicator (rate, baseline, expected, Poisson p, CUSUM, threshold, breach),
* the quarterly event/exposure series behind each indicator,
* the KPI aggregates (open cases by status, submissions by ACK code, AI override rate).

Usage (inside the backend container / job, with FABRIC_SQL_ENDPOINT + FABRIC_SQL_DATABASE set)::

    python -m app.jobs.fabric_consistency [--out report.json]

The comparison only counts on a stable, fully replicated state: before and after it the replication watermark of Azure
SQL is compared with ``pms_analytics.v_replication_watermark`` (see fabric_analytics). Exit codes: 0 consistent,
1 a number deviates, 2 inconclusive (mirror behind Azure SQL, or data changed during the check - rerun later).
Read-only on both sides.
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import os
import sys
from typing import Any

from sqlalchemy import select

log = logging.getLogger("fabric_consistency")


def _diff(a: Any, b: Any, path: str, out: list[dict]) -> None:
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append({"path": f"{path}.{k}", "fabric": a.get(k), "sql": b.get(k)})
            else:
                _diff(a[k], b[k], f"{path}.{k}", out)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append({"path": f"{path}.length", "fabric": len(a), "sql": len(b)})
        for i, (x, y) in enumerate(zip(a, b)):
            _diff(x, y, f"{path}[{i}]", out)
    elif isinstance(a, float) or isinstance(b, float):
        if a is None or b is None or not math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-6):
            out.append({"path": path, "fabric": a, "sql": b})
    elif a != b:
        out.append({"path": path, "fabric": a, "sql": b})


def _local_kpis(db) -> dict:
    from .. import config
    from ..api import kpis
    from ..auth import DEMO_USERS

    prev = os.environ.get("FABRIC_ANALYTICS_ENABLED")
    os.environ["FABRIC_ANALYTICS_ENABLED"] = "false"
    config.reset_settings()
    try:
        return kpis(db=db, user=next(iter(DEMO_USERS.values())))
    finally:
        if prev is None:
            os.environ.pop("FABRIC_ANALYTICS_ENABLED", None)
        else:
            os.environ["FABRIC_ANALYTICS_ENABLED"] = prev
        config.reset_settings()


def _watermarks(db, client) -> tuple[dict, dict]:
    from .. import fabric_analytics

    return fabric_analytics.source_watermark(db), client.replication_watermark()


def check(db, client) -> dict:
    """Compare ``client`` (FabricAnalytics) with the local SQL path. Returns a report with all deviations;
    ``consistent`` is None when the result is inconclusive (see ``freshness``)."""
    from .. import fabric_analytics
    from ..agents.tools import DbAgentTools
    from ..models import PmsPlanIndicator
    from ..services import trend

    source, mirror = _watermarks(db, client)
    behind = fabric_analytics.watermark_behind(source, mirror)
    if behind:
        return {"indicators": 0, "kpis": [], "deviations": [], "consistent": None,
                "freshness": {"state": "stale", "behind": behind}}
    tools = DbAgentTools(db)
    diffs: list[dict] = []
    inds = list(db.scalars(select(PmsPlanIndicator).order_by(PmsPlanIndicator.code)))
    for ind in inds:
        _diff(client.indicator_result(ind.code), trend._local_indicator(db, ind, tools), f"indicator[{ind.code}]", diffs)
        args = (ind.device_family, ind.imdrf_code, ind.serious_only, ind.market)
        _diff(client.event_series(*args), tools.event_series(*args, use_fabric=False), f"series[{ind.code}]", diffs)
    fab_kpi = client.kpi_aggregates()
    local_kpi = _local_kpis(db)
    _diff(fab_kpi, {k: local_kpi.get(k) for k in fab_kpi}, "kpi", diffs)
    report = {"indicators": len(inds), "kpis": sorted(fab_kpi), "deviations": diffs, "consistent": not diffs,
              "freshness": {"state": "current", "watermark": {t: {"rows": v[0], "changes": v[1]}
                                                              for t, v in sorted(source.items())}}}
    after = _watermarks(db, client)
    if after != (source, mirror):  # numbers on both sides may stem from different states
        report["consistent"] = None
        report["freshness"] = {"state": "changed_during_check",
                               "behind": fabric_analytics.watermark_behind(*after)}
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="write the JSON report to this file")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

    from .. import fabric_analytics
    from ..database import session_scope

    client = fabric_analytics.get_client()
    with session_scope() as db:
        report = check(db, client)
    text = json.dumps(report, indent=1, ensure_ascii=False, default=str)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
    print(text)
    log.info("indicators=%s deviations=%s freshness=%s", report["indicators"], len(report["deviations"]),
             report["freshness"]["state"])
    if report["consistent"] is None:
        return 2
    return 0 if report["consistent"] else 1


if __name__ == "__main__":
    sys.exit(main())
