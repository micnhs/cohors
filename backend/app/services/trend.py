"""Trend evaluation (Art. 88 MDR, concept section 8 – MTR): PMS-plan indicators vs. 8-quarter baseline."""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, fabric_analytics, stats
from ..agents.tools import DbAgentTools
from ..config import get_settings
from ..models import Case, PmsPlanIndicator, TrendSignal, utcnow
from ..seed import current_quarter

log = logging.getLogger(__name__)


def _local_indicator(db: Session, ind: PmsPlanIndicator, tools: DbAgentTools | None) -> dict:
    tools = tools or DbAgentTools(db)
    serious = ind.serious_only  # True / False / None
    series = tools.event_series(ind.device_family, ind.imdrf_code, serious, ind.market, use_fabric=False)
    series = series[-(ind.baseline_quarters + 1):]
    return stats.evaluate_indicator(ind.code, ind.method, ind.threshold, series, ind.alpha).as_dict()


def evaluate_indicator(db: Session, ind: PmsPlanIndicator, tools: DbAgentTools | None = None) -> dict:
    """Indicator result. With FABRIC_ANALYTICS_ENABLED the numbers come from the Fabric views (single calculation
    basis) when the mirror is provably current; otherwise from Azure SQL with ``fabric_fallback_reason``.
    ``calc_source`` is only added when Fabric is enabled."""
    if not fabric_analytics.enabled():
        return _local_indicator(db, ind, tools)
    try:
        res = fabric_analytics.call("indicator_result", ind.code, source_db=db)
        res["calc_source"] = fabric_analytics.CALC_FABRIC
        return res
    except fabric_analytics.FabricUnavailable as exc:
        res = _local_indicator(db, ind, tools)
        res["calc_source"] = fabric_analytics.CALC_FALLBACK
        res["fabric_fallback_reason"] = fabric_analytics.fallback_reason(exc)
        res["fabric_error"] = str(exc)[:300]
        return res


def evaluate_trends(db: Session, device_family: str | None = None, *, create_cases: bool = True,
                    actor: str = "system") -> list[dict]:
    """Evaluate all (or one family's) indicators for the current quarter. On breach: TrendSignal + TREND case
    (max. one per indicator and quarter)."""
    from .pipeline import create_trend_case, reactivate_deferred_for_trend

    stmt = select(PmsPlanIndicator)
    if device_family:
        stmt = stmt.where(PmsPlanIndicator.device_family == device_family)
    tools = DbAgentTools(db)
    q = current_quarter()
    start, end = stats.quarter_bounds(q)
    out = []
    for ind in db.scalars(stmt.order_by(PmsPlanIndicator.code)):
        r = evaluate_indicator(db, ind, tools)
        entry = {"indicator": ind.code, "name": ind.name, "device_family": ind.device_family, "imdrf_code": ind.imdrf_code,
                 "method": ind.method, "quarter": q, "result": r, "trend_signal_id": None, "case_id": None}
        if r["breach"]:
            from datetime import datetime, timezone

            ws = datetime(start.year, start.month, start.day, tzinfo=timezone.utc)
            existing = db.scalar(select(TrendSignal).where(TrendSignal.indicator_id == ind.indicator_id,
                                                           TrendSignal.window_start == ws, TrendSignal.is_breach == True))
            if existing is None:
                ts = TrendSignal(
                    indicator_id=ind.indicator_id, device_family=ind.device_family, imdrf_code=ind.imdrf_code,
                    market=ind.market, window_start=ws,
                    window_end=datetime(end.year, end.month, end.day, tzinfo=timezone.utc),
                    observed=r["current_events"], exposure=r["current_exposure"], value=r["current_rate_per_1000"] or 0.0,
                    baseline=r["baseline_rate_per_1000"], threshold=ind.threshold, p_value=r["p_value"], is_breach=True,
                    method=ind.method, details=r, plan_version=ind.plan_version)
                db.add(ts)
                db.flush()
                audit.record(db, "TREND_SIGNAL_DETECTED", "trend_signal", ts.trend_signal_id, actor=actor,
                             actor_type="AGENT" if actor == "system" else "USER",
                             payload={"indicator": ind.code, "quarter": q, "observed": ts.observed, "exposure": ts.exposure,
                                      "rate_per_1000": ts.value, "baseline": ts.baseline, "p_value": ts.p_value,
                                      "method": ind.method, "pms_plan_version": ind.plan_version},
                             agent={"agent_name": "correlation", "ruleset_version": stats.STATS_VERSION})
                if create_cases:
                    case = create_trend_case(db, ind, ts)
                    entry["case_id"] = str(case.case_id)
                    reactivate_deferred_for_trend(db, ind, case)
                existing = ts
            else:
                # keep the latest numbers on the existing (one per quarter) trend signal
                existing.observed, existing.exposure = r["current_events"], r["current_exposure"]
                existing.value, existing.p_value, existing.details = r["current_rate_per_1000"] or 0.0, r["p_value"], r
                entry["case_id"] = str(existing.case_id) if existing.case_id else None
            entry["trend_signal_id"] = str(existing.trend_signal_id)
        out.append(entry)
    return out


def trend_signals(db: Session, limit: int = 100) -> list[TrendSignal]:
    return list(db.scalars(select(TrendSignal).order_by(TrendSignal.created_at.desc()).limit(limit)))


def trend_case_for(db: Session, ts: TrendSignal) -> Case | None:
    return db.get(Case, ts.case_id) if ts.case_id else None


__all__ = ["evaluate_trends", "evaluate_indicator", "trend_signals", "get_settings", "utcnow"]
