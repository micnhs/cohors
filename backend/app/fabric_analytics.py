"""Fabric as the single calculation basis for rates, Art. 88 trends and KPI aggregates.

When ``FABRIC_ANALYTICS_ENABLED`` is set, the backend reads the views of ``fabric/sql-endpoint/pms_analytics.sql`` from the
SQL analytics endpoint of the mirrored Azure SQL database (Entra token of the managed identity). Azure SQL is only the
fallback: the caller recomputes locally and marks the result ``calc_source = "sql_fallback"`` together with the reason.

Freshness gate (review B5): a readable mirror is not enough, it must also be current. Before every read ``call()``
compares the replication watermark of the source tables the views read (``WATERMARK_TABLES``: row count plus the sum of
the per-row change counter ``change_count``) on Azure SQL with ``pms_analytics.v_replication_watermark`` on the mirror.
Any difference - replication lag, a running reseed, stopped or failed mirroring - means the number comes from Azure SQL
(``mirror_stale``). A transaction that has itself written one of these tables never reads the mirror
(``uncommitted_changes``), because uncommitted rows cannot be replicated. Equal watermarks prove the mirror held the
committed source state at the moment of the check; ``lastSyncDateTime`` of the mirroring status is not used for this.
A short circuit breaker avoids hammering an unavailable capacity: the weekend pause (Fri 20:00 - Mon 06:00 Europe/Berlin,
Logic Apps in infra/modules/fabric-schedule.bicep), an outage, throttling or a manual admin pause. Deadlines and alerts
never read Fabric.

The exact Garwood CI is derived locally from the Fabric counts (pure function of events/exposure, see stats.py).
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import BigInteger, cast, func, literal_column, select, text, union_all
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from . import stats
from .config import get_settings

log = logging.getLogger(__name__)

CALC_FABRIC = "fabric"
CALC_FALLBACK = "sql_fallback"
CALC_SQL = "sql"
BREAKER_SECONDS = 60

# fallback reasons (FabricUnavailable.reason, reported next to calc_source = sql_fallback)
REASON_UNCOMMITTED = "uncommitted_changes"  # the caller's own transaction wrote watermark tables
REASON_CIRCUIT_OPEN = "circuit_open"  # breaker open after an earlier Fabric error
REASON_UNKNOWN = "freshness_unknown"  # Azure SQL watermark not readable, currency of the mirror not provable
REASON_STALE = "mirror_stale"  # mirror readable but behind Azure SQL
REASON_ERROR = "fabric_error"  # Fabric not readable (watermark probe or data query)

# Source tables read by the pms_analytics views. Must equal the UNION ALL list of v_replication_watermark (tested).
# review_decision / reportability_decision are append-only ledger tables (UPDATE impossible): their row count is exact.
WATERMARK_TABLES = ("case", "device_master", "lot", "lot_exposure", "pms_plan_indicator", "regulatory_report",
                    "reportability_decision", "review_decision", "signal", "submission")


class FabricUnavailable(RuntimeError):
    def __init__(self, message: str, *, reason: str = REASON_ERROR, behind: list[dict] | None = None):
        super().__init__(message)
        self.reason = reason
        self.behind = behind or []


def enabled() -> bool:
    return get_settings().fabric_analytics_enabled


def _key(v: Any) -> str | None:
    v = (v or "").strip().upper() if isinstance(v, str) else v
    return v or None


class FabricAnalytics:
    """Thin read-only client for the ``pms_analytics`` views (works on Fabric, SQL Server and - in tests - SQLite)."""

    def __init__(self, engine: Engine, schema: str | None = "pms_analytics"):
        self.engine = engine
        self.prefix = f"{schema}." if schema else ""

    def _rows(self, sql: str, **params) -> list[dict]:
        with self.engine.connect() as conn:
            return [dict(r._mapping) for r in conn.execute(text(sql.replace("{s}", self.prefix)), params)]

    # ------------------------------------------------------------------ freshness (review B5)
    def replication_watermark(self) -> dict[str, tuple[int, int]]:
        """Per mirrored source table: (rows, sum of change_count) as replicated so far."""
        return {r["table_name"]: (int(r["row_count"] or 0), int(r["change_sum"] or 0))
                for r in self._rows("SELECT table_name, row_count, change_sum FROM {s}v_replication_watermark")}

    # ------------------------------------------------------------------ trend indicators (Art. 88)
    def indicator_series(self, code: str) -> list[dict]:
        rows = self._rows("SELECT period, events, exposure, quarter_key FROM {s}v_indicator_series "
                          "WHERE indicator = :c ORDER BY quarter_key", c=code)
        return [{"period": r["period"], "events": int(r["events"] or 0), "exposure": int(r["exposure"] or 0)} for r in rows]

    def indicator_result(self, code: str) -> dict:
        res = self._rows("SELECT * FROM {s}v_trend_indicator_result WHERE indicator = :c", c=code)
        if not res:
            raise FabricUnavailable(f"indicator {code} not in v_trend_indicator_result (mirroring lag?)")
        r = res[0]
        series = self.indicator_series(code)
        path_rows = self._rows("SELECT cusum_s FROM {s}v_indicator_cusum WHERE indicator = :c ORDER BY quarter_key", c=code)
        method = (r["method"] or "").upper()
        cur_e, cur_x = int(r["current_events"] or 0), int(r["current_exposure"] or 0)
        rate = stats.rate_per_1000(cur_e, cur_x)  # CI from Fabric counts (closed form)
        cus = None
        if method == "CUSUM":
            h = r["threshold"] or 4.0
            raw = [float(p["cusum_s"] or 0.0) for p in path_rows]
            alarm = next((i for i, s in enumerate(raw) if s > h), None)
            path = [round(s, 4) for s in raw]
            cus = {"method": "cusum", "k": 0.5, "h": h, "path": path, "max": max(path) if path else 0.0,
                   "alarm": alarm is not None, "alarm_index": alarm}
        return {
            "indicator": r["indicator"], "method": method,
            "current_events": cur_e, "current_exposure": cur_x,
            "current_rate_per_1000": r["current_rate_per_1000"],
            "ci_low": rate["ci_low"], "ci_high": rate["ci_high"],
            "baseline_rate_per_1000": r["baseline_rate_per_1000"],
            "baseline_events": int(r["baseline_events"] or 0), "baseline_exposure": int(r["baseline_exposure"] or 0),
            "threshold": r["threshold"], "p_value": r["p_value"], "expected": r["expected"],
            "breach": bool(r["breach"]), "cusum": cus,
            "series": [{**p, "rate_per_1000": round(p["events"] / p["exposure"] * 1000, 4) if p["exposure"] else None}
                       for p in series],
            "stats_version": stats.STATS_VERSION,
        }

    # ------------------------------------------------------------------ ad-hoc series (agents' shared statistics)
    def event_series(self, device_family: str, imdrf_code: str | None, serious: bool | None,
                     market: str | None = None) -> list[dict]:
        cond, params = ["device_family = :f"], {"f": device_family}
        if imdrf_code:
            cond.append("imdrf_code = :c")
            params["c"] = _key(imdrf_code)
        if serious is not None:
            cond.append("is_serious = :sv")
            params["sv"] = bool(serious)
        if market:
            cond.append("market = :m")
            params["m"] = _key(market)
        ev = {r["quarter_key"]: int(r["events"] or 0) for r in self._rows(
            "SELECT quarter_key, SUM(events) AS events FROM {s}v_event_quarter WHERE " + " AND ".join(cond)
            + " GROUP BY quarter_key", **params)}
        xcond, xparams = ["device_family = :f"], {"f": device_family}
        if market:
            xcond.append("market = :m")
            xparams["m"] = _key(market)
        ex = {r["quarter_key"]: int(r["exposure"] or 0) for r in self._rows(
            "SELECT quarter_key, SUM(exposure) AS exposure FROM {s}v_exposure_quarter WHERE " + " AND ".join(xcond)
            + " GROUP BY quarter_key", **xparams)}
        quarters = self._rows("SELECT quarter_key, period FROM {s}v_quarter_offset ORDER BY quarter_key")
        return [{"period": q["period"], "events": ev.get(q["quarter_key"], 0), "exposure": ex.get(q["quarter_key"], 0)}
                for q in quarters]

    # ------------------------------------------------------------------ KPI aggregates
    def kpi_aggregates(self) -> dict:
        by_status = {r["status"]: int(r["cases"]) for r in self._rows("SELECT status, cases FROM {s}v_kpi_open_cases_by_status")}
        subs = self._rows("SELECT ack_code, submissions FROM {s}v_kpi_submissions_by_ack")
        ov = self._rows("SELECT decisions, overridden FROM {s}v_kpi_ai_override")
        decisions = int(ov[0]["decisions"] or 0) if ov else 0
        overridden = int(ov[0]["overridden"] or 0) if ov else 0
        return {
            "openCasesByStatus": by_status, "openCasesTotal": sum(by_status.values()),
            "overrideRatePct": round(100 * overridden / decisions, 1) if decisions else 0.0,
            "submissionsTotal": sum(int(r["submissions"]) for r in subs),
            "submissionsByAckCode": {r["ack_code"]: int(r["submissions"]) for r in subs if r["ack_code"] != "(pending)"},
        }

    def family_rates(self, device_family: str) -> list[dict]:
        return self._rows("SELECT period, events, exposure, rate_per_1000 FROM {s}v_family_rate_quarter "
                          "WHERE device_family = :f ORDER BY quarter_key", f=device_family)

    def indicators(self, device_family: str | None = None, imdrf_code: str | None = None) -> list[dict]:
        cond, params = [], {}
        if device_family:
            cond.append("device_family = :f")
            params["f"] = device_family
        if imdrf_code:
            cond.append("(imdrf_code = :c OR imdrf_code IS NULL)")
            params["c"] = _key(imdrf_code)
        where = (" WHERE " + " AND ".join(cond)) if cond else ""
        return self._rows("SELECT indicator, name, method, device_family, imdrf_code, market, current_period, "
                          "current_events, current_exposure, current_rate_per_1000, baseline_rate_per_1000, expected, "
                          "p_value, cusum_last, threshold, breach FROM {s}v_trend_indicator_result" + where
                          + " ORDER BY indicator", **params)


# ---------------------------------------------------------------------------------------------- freshness gate
def source_watermark(db: Session | None = None) -> dict[str, tuple[int, int]]:
    """Watermark of the mirroring source on Azure SQL, same numbers as ``v_replication_watermark``. Read through the
    caller's session when given (same connection, sees its own transaction), otherwise through a pooled connection."""
    from . import models

    parts = []
    for name in WATERMARK_TABLES:
        t = models.Base.metadata.tables[f"{models.SCHEMA}.{name}"]
        changes = (func.sum(cast(func.coalesce(t.c.change_count, 0), BigInteger)) if "change_count" in t.c
                   else literal_column("0"))
        parts.append(select(literal_column(f"'{name}'").label("table_name"), func.count().label("row_count"),
                            changes.label("change_sum")).select_from(t))
    stmt = union_all(*parts)
    if db is not None:
        rows = db.execute(stmt).all()
    else:
        from .database import get_engine

        with get_engine().connect() as conn:
            rows = conn.execute(stmt).all()
    return {r.table_name: (int(r.row_count or 0), int(r.change_sum or 0)) for r in rows}


def watermark_behind(source: dict, mirror: dict) -> list[dict]:
    """Tables whose mirror state differs from Azure SQL; [] = mirror current at the time of the check. The watermark
    tables have no deletes, so (rows, change sum) only grows and equality means the same committed state."""
    def fmt(v):
        return None if v is None else {"rows": v[0], "changes": v[1]}

    return [{"table": t, "source": fmt(source.get(t)), "mirror": fmt(mirror.get(t))}
            for t in WATERMARK_TABLES if source.get(t) != mirror.get(t)]


# ---------------------------------------------------------------------------------------------- singleton + breaker
_client: FabricAnalytics | None = None
_lock = threading.Lock()
_open_until = 0.0
_last_error: str | None = None
_freshness: dict = {"state": "unchecked"}


def _fabric_url() -> str:
    s = get_settings()
    if s.fabric_sql_url:
        return s.fabric_sql_url
    if not (s.fabric_sql_endpoint and s.fabric_sql_database):
        raise FabricUnavailable("FABRIC_SQL_ENDPOINT / FABRIC_SQL_DATABASE not configured")
    host = s.fabric_sql_endpoint.split("://")[-1].rstrip("/")
    host = host if ":" in host else f"{host}:1433"
    return (f"mssql+pyodbc://@{host}/{s.fabric_sql_database}?driver=ODBC+Driver+18+for+SQL+Server"
            f"&Encrypt=yes&TrustServerCertificate=no&timeout={s.fabric_sql_timeout}")


def get_client() -> FabricAnalytics:
    global _client
    with _lock:
        if _client is None:
            from sqlalchemy import create_engine

            url = _fabric_url()
            engine = create_engine(url, pool_pre_ping=True, pool_recycle=1800)
            if url.startswith("mssql") and "authentication=" not in url.lower():
                from .database import _mssql_token_provider

                _mssql_token_provider(engine)  # MI token, scope database.windows.net (valid for Fabric SQL endpoints)
            _client = FabricAnalytics(engine, get_settings().fabric_analytics_schema)
        return _client


def set_client(client: FabricAnalytics | None) -> None:
    """Test hook / reset (e.g. after settings change)."""
    global _client, _open_until, _last_error, _freshness
    with _lock:
        _client, _open_until, _last_error, _freshness = client, 0.0, None, {"state": "unchecked"}


def _record(state: str, reason: str | None = None, behind: list[dict] | None = None) -> None:
    global _freshness
    _freshness = {"state": state, "reason": reason, "behind": behind or [],
                  "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def _trip(exc: Exception) -> str:
    global _open_until, _last_error
    _last_error = (str(exc) if isinstance(exc, FabricUnavailable) else f"{type(exc).__name__}: {exc}")[:300]
    _open_until = time.monotonic() + BREAKER_SECONDS
    log.warning("Fabric analytics unavailable (%s) - falling back to Azure SQL", _last_error)
    return _last_error


def call(fn_name: str, *args, source_db: Session | None = None, **kwargs):
    """Run a client method behind the freshness gate and the circuit breaker. Raises FabricUnavailable (``reason``,
    for a stale mirror also ``behind``) whenever the number has to come from Azure SQL; the caller then falls back.
    ``source_db``: the caller's session - its own uncommitted writes and the source watermark are taken from it."""
    if source_db is not None:
        from .database import uncommitted_writes

        pending = sorted(uncommitted_writes(source_db) & set(WATERMARK_TABLES))
        if pending:  # expected, e.g. assessment statistics before the pipeline step commits: no probe, no breaker
            log.info("Fabric analytics skipped: uncommitted changes in %s", ", ".join(pending))
            raise FabricUnavailable("uncommitted changes in " + ", ".join(pending) + " cannot be in the mirror yet",
                                    reason=REASON_UNCOMMITTED)
    if time.monotonic() < _open_until:
        raise FabricUnavailable(f"circuit open after error: {_last_error}", reason=REASON_CIRCUIT_OPEN)
    try:
        source = source_watermark(source_db)
    except Exception as exc:  # noqa: BLE001 - Fabric not at fault, no breaker
        _record("unknown", REASON_UNKNOWN)
        log.warning("Azure SQL replication watermark unavailable (%s) - not reading Fabric", exc)
        raise FabricUnavailable(f"source watermark unavailable: {type(exc).__name__}: {exc}"[:300],
                                reason=REASON_UNKNOWN) from exc
    try:
        client = get_client()
        mirror = client.replication_watermark()
    except Exception as exc:  # noqa: BLE001 - any driver/network/capacity error -> fallback
        _record("unknown", REASON_ERROR)
        raise FabricUnavailable(_trip(exc), reason=REASON_ERROR) from exc
    behind = watermark_behind(source, mirror)
    if behind:
        _record("stale", REASON_STALE, behind)
        log.info("Fabric mirror behind Azure SQL (%s) - using Azure SQL", ", ".join(b["table"] for b in behind))
        raise FabricUnavailable("mirror behind Azure SQL: " + ", ".join(b["table"] for b in behind),
                                reason=REASON_STALE, behind=behind)
    _record("current")
    try:
        return getattr(client, fn_name)(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - any driver/network/capacity error -> fallback
        raise FabricUnavailable(_trip(exc), reason=REASON_ERROR) from exc


def fallback_reason(exc: Exception) -> str:
    return getattr(exc, "reason", None) or REASON_ERROR


def status() -> dict:
    return {"enabled": enabled(), "circuit_open": time.monotonic() < _open_until, "last_error": _last_error,
            "freshness": dict(_freshness)}
