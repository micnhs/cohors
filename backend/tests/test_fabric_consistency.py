"""Single calculation basis: the Fabric SQL-endpoint views (fabric/sql-endpoint/pms_analytics.sql) must deliver exactly
the same numbers as the Azure SQL / Python path on the seed data (rates, Art. 88 trend indicators, KPI aggregates).

The view file is executed unchanged on the seeded in-memory SQLite DB through a thin dialect shim (T-SQL scalar
functions registered as UDFs, ``CREATE OR ALTER`` -> ``DROP``/``CREATE``, schema prefixes stripped)."""
from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import select

SQL_FILE = Path(__file__).resolve().parents[2] / "fabric" / "sql-endpoint" / "pms_analytics.sql"
ONTOLOGY_SQL_FILE = SQL_FILE.with_name("pms_ontology.sql")
ONTOLOGY_DIR = SQL_FILE.parents[1] / "ontology" / "PmsOntology.Ontology"


def _ymd(v, a, b):
    return None if v is None else int(str(v)[a:b])


def _datediff_s(a, b):
    if a is None or b is None:
        return None
    return int((datetime.fromisoformat(str(b)) - datetime.fromisoformat(str(a))).total_seconds())


def _install_views(engine, sql_file: Path = SQL_FILE) -> None:
    raw = engine.raw_connection()
    con = raw.driver_connection
    con.create_function("YEAR", 1, lambda v: _ymd(v, 0, 4), deterministic=True)
    con.create_function("MONTH", 1, lambda v: _ymd(v, 5, 7), deterministic=True)
    con.create_function("GETUTCDATE", 0, lambda: datetime.now(timezone.utc).date().isoformat())
    con.create_function("LOG", 1, lambda x: None if x is None else math.log(x), deterministic=True)
    con.create_function("EXP", 1, lambda x: None if x is None else math.exp(x), deterministic=True)
    con.create_function("SQRT", 1, lambda x: None if x is None else math.sqrt(x), deterministic=True)
    con.create_function("CONCAT", -1, lambda *a: "".join("" if x is None else str(x) for x in a), deterministic=True)
    con.create_function("DATEDIFF_S", 2, _datediff_s, deterministic=True)
    batches = [b.strip() for b in re.split(r"^\s*GO\s*$", sql_file.read_text(encoding="utf-8"), flags=re.M | re.I)]
    for batch in batches:
        if not batch or "CREATE SCHEMA" in batch.upper():
            continue
        batch = re.sub(r"\b(pms_analytics|pms_ontology|pms)\.", "", batch)
        batch = re.sub(r"DATEDIFF\(\s*second\s*,", "DATEDIFF_S(", batch, flags=re.I)
        batch = re.sub(r"\bCOUNT_BIG\(", "COUNT(", batch, flags=re.I)
        m = re.search(r"CREATE OR ALTER VIEW\s+(\w+)", batch, re.I)
        assert m, f"unexpected batch: {batch[:80]}"
        con.execute(f"DROP VIEW IF EXISTS {m.group(1)}")
        con.execute(re.sub(r"CREATE OR ALTER VIEW", "CREATE VIEW", batch, count=1, flags=re.I))
    con.commit()
    raw.close()


@pytest.fixture()
def fabric(db, monkeypatch):
    from app import config, database, fabric_analytics

    _install_views(database.get_engine())
    client = fabric_analytics.FabricAnalytics(database.get_engine(), schema=None)
    monkeypatch.setenv("FABRIC_ANALYTICS_ENABLED", "true")
    config.reset_settings()
    fabric_analytics.set_client(client)
    yield client
    fabric_analytics.set_client(None)
    monkeypatch.delenv("FABRIC_ANALYTICS_ENABLED")
    config.reset_settings()


def _close(a, b, path=""):
    if isinstance(a, dict):
        assert set(a) == set(b), f"{path}: keys {sorted(set(a) ^ set(b))}"
        for k in a:
            _close(a[k], b[k], f"{path}.{k}")
    elif isinstance(a, list):
        assert len(a) == len(b), f"{path}: len {len(a)} != {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            _close(x, y, f"{path}[{i}]")
    elif isinstance(a, float) or isinstance(b, float):
        assert a is not None and b is not None and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-6), f"{path}: {a} != {b}"
    else:
        assert a == b, f"{path}: {a!r} != {b!r}"


def test_trend_indicators_identical(db, fabric):
    from app.models import PmsPlanIndicator
    from app.services import trend

    inds = list(db.scalars(select(PmsPlanIndicator).order_by(PmsPlanIndicator.code)))
    assert len(inds) >= 6
    methods = set()
    for ind in inds:
        local = trend._local_indicator(db, ind, None)
        via_fabric = trend.evaluate_indicator(db, ind)
        assert via_fabric.pop("calc_source") == "fabric"
        _close(via_fabric, local, ind.code)
        methods.add(ind.method.upper())
    assert {"THRESHOLD", "POISSON", "CUSUM"} <= methods


def test_trend_breach_is_exercised(db, fabric):
    """Inject a current-quarter cluster per indicator (plus a duplicate and an eval signal that must not count), so the
    comparison also covers the alarm path of every method, not only the quiet seed state."""
    from datetime import date

    from app.models import DeviceMaster, Lot, PmsPlanIndicator, Signal
    from app.services import trend

    today = datetime.now(timezone.utc).date()
    inds = list(db.scalars(select(PmsPlanIndicator).order_by(PmsPlanIndicator.code)))
    for ind in inds:
        dev = db.scalar(select(DeviceMaster).where(DeviceMaster.device_family == ind.device_family))
        lot = db.scalar(select(Lot).where(Lot.device_id == dev.device_id))
        kw = dict(source="HOSPITAL", awareness_date=datetime.now(timezone.utc), event_date=date(today.year, today.month, 1),
                  jurisdiction=ind.market or "EU", device_id=dev.device_id, lot_id=lot.lot_id, imdrf_code=ind.imdrf_code,
                  is_serious=True if ind.serious_only is None else ind.serious_only)
        first = Signal(title="fabric-consistency", **kw)
        db.add(first)
        db.flush()
        db.add_all([Signal(title="fabric-consistency", **kw) for _ in range(11)])
        db.add(Signal(title="dup", duplicate_of_signal_id=first.signal_id, **kw))
        db.add(Signal(title="eval", is_eval_data=True, **kw))
    db.commit()
    breaches = set()
    for ind in inds:
        local = trend._local_indicator(db, ind, None)
        via_fabric = trend.evaluate_indicator(db, ind)
        assert via_fabric.pop("calc_source") == "fabric"
        _close(via_fabric, local, ind.code)
        if local["breach"]:
            breaches.add(ind.method.upper())
    assert {"THRESHOLD", "POISSON", "CUSUM"} <= breaches, breaches


def _edge_family(db, family: str, events: list[int], implants: list[int]) -> None:
    """Synthetic product family with exactly these countable events / implants per quarter (8 baseline + current)."""
    from app.models import DeviceMaster, Lot, LotExposure, Signal
    from app.seed import seed_quarters
    from app.stats import quarter_bounds

    dev = DeviceMaster(basic_udi_di=f"{family}-B", udi_di=f"{family}-DI", trade_name=family, device_family=family)
    db.add(dev)
    db.flush()
    lot = Lot(device_id=dev.device_id, lot_number=f"{family}-L1")
    db.add(lot)
    db.flush()
    for q, n, x in zip(seed_quarters(), events, implants, strict=True):
        start, end = quarter_bounds(q)
        db.add(LotExposure(lot_id=lot.lot_id, market="IE", period_start=start, period_end=end, units_implanted=x))
        db.add_all(Signal(title=f"{family} boundary", source="HOSPITAL", awareness_date=datetime.now(timezone.utc),
                          event_date=start, jurisdiction="IE", device_id=dev.device_id, lot_id=lot.lot_id,
                          imdrf_code="A0401", is_serious=True) for _ in range(n))


def test_breach_rounding_semantic_identical_at_boundaries(db, fabric):
    """Review B4: the breach decision uses the backend's rounding points (rate 4 dp, p 6 dp, CUSUM 4 dp plus 'first
    alarm in the current quarter') in the SQL views too - checked exactly inside the rounding window."""
    from app.models import PmsPlanIndicator
    from app.services import trend

    cases = {  # family: method, threshold, events, implants, backend breach
        # rate 1/3000*1000 = 0.33333 > 0.33331, but the binding 4-dp rate 0.3333 is not
        "EDGE-T": ("THRESHOLD", 0.33331, [0] * 8 + [1], [1000] * 8 + [3000], False),
        # alarm already in the first baseline quarter; S_last = 4.000031 > h, rounded 4.0 -> no breach
        "EDGE-C": ("CUSUM", 4.0, [12, 0, 0, 0, 0, 0, 0, 0, 31], [1000] * 8 + [9401], False),
        # same S_last window, but the first alarm is the current quarter -> breach
        "EDGE-N": ("CUSUM", 4.0, [1] * 8 + [38], [1000] * 8 + [18595], True),
    }
    for fam, (method, thr, events, implants, _) in cases.items():
        _edge_family(db, fam, events, implants)
        db.add(PmsPlanIndicator(code=f"IND-{fam}", name=f"{fam} boundary", method=method, threshold=thr,
                                device_family=fam, plan_version="test"))
    db.commit()
    for fam, (method, thr, _, _, expected) in cases.items():
        ind = db.scalar(select(PmsPlanIndicator).where(PmsPlanIndicator.code == f"IND-{fam}"))
        local = trend._local_indicator(db, ind, None)
        row, = fabric.indicators(device_family=fam)
        via_fabric = trend.evaluate_indicator(db, ind)
        assert via_fabric.pop("calc_source") == "fabric"
        _close(via_fabric, local, fam)
        assert local["breach"] is expected, fam
        if method == "CUSUM":  # really inside the window: unrounded above h, rounded equal to h
            assert thr < row["cusum_last"] < thr + 0.00005 and local["cusum"]["path"][-1] == thr, fam
        else:
            assert local["current_events"] / local["current_exposure"] * 1000 > thr >= local["current_rate_per_1000"]


def test_dax_trend_flag_keeps_backend_rounding_points():
    """Review B4, DAX side (no DAX engine in the test run): Trend Flag rounds like stats.py and applies the
    first-alarm rule via the CUSUM Earlier Max measure."""
    tables = MODEL_DIR / "tables"
    flag = re.search(r"measure 'Trend Flag' = ```(.*?)```", (tables / "indicator_series.tmdl").read_text("utf-8"), re.S)
    dax = " ".join(flag.group(1).split())
    for rule in ("ROUND ( _rateRaw, 4 )", "ROUND ( _pRaw, 6 )", "VAR _sEarlier = [CUSUM Earlier Max]",
                 "( _s > _h && ( ISBLANK ( _sEarlier ) || _sEarlier <= _h ) ) || ROUND ( _s, 4 ) > _h"):
        assert rule in dax, rule
    assert re.search(r"^\tmeasure 'CUSUM Earlier Max' =", (tables / "indicator_cusum.tmdl").read_text("utf-8"), re.M)


def test_event_series_and_family_rates_identical(db, fabric):
    from app.agents.tools import DbAgentTools
    from app.models import DeviceMaster, Signal

    tools = DbAgentTools(db)
    families = sorted({f for f in db.scalars(select(DeviceMaster.device_family))})
    codes = sorted({c for c in db.scalars(select(Signal.imdrf_code)) if c})[:6]
    for fam in families:
        combos = [(None, None, None), (None, True, None), (None, False, "IE"), (None, None, "EU")]
        combos += [(c, None, None) for c in codes] + [(codes[0], True, "EU")] if codes else []
        for code, serious, market in combos:
            local = tools.event_series(fam, code, serious, market, use_fabric=False)
            remote = fabric.event_series(fam, code, serious, market)
            assert remote == local, (fam, code, serious, market)
        all_rows = tools.event_series(fam, None, None, use_fabric=False)
        assert [(r["period"], r["events"], r["exposure"]) for r in fabric.family_rates(fam)] == \
            [(r["period"], r["events"], r["exposure"]) for r in all_rows]


def test_shared_statistics_from_fabric(db, fabric):
    from app.agents.tools import DbAgentTools

    snap = DbAgentTools(db).stats_snapshot("Hip", "A0103")
    assert snap["calc_source"] == "fabric"
    local = _without_fabric(lambda: DbAgentTools(db).stats_snapshot("Hip", "A0103"))
    assert "calc_source" not in local
    for k in ("series", "statistics", "current_period", "baseline"):
        _close(snap[k], local[k], k)


def test_kpi_aggregates_identical(db, fabric):
    from app.api import kpis
    from app.auth import DEMO_USERS

    user = next(iter(DEMO_USERS.values()))
    with_fabric = kpis(db=db, user=user)
    assert with_fabric.pop("calcSource") == {"aggregates": "fabric", "realtime": "sql"}
    fabric_analytics_off = _without_fabric(lambda: kpis(db=db, user=user))
    assert "calcSource" not in fabric_analytics_off
    assert with_fabric == fabric_analytics_off


def _submitted_mir(client, ref: str, lot: str, age: int, event_date: str) -> str:
    from conftest import as_user
    from test_e2e import SERIOUS_SIGNAL

    sig = {**SERIOUS_SIGNAL, "externalRef": ref, "device": {**SERIOUS_SIGNAL["device"], "lot": lot},
           "patient": {"ageYears": age, "sex": "F"}, "eventDate": event_date,
           "narrative": SERIOUS_SIGNAL["narrative"].replace("(78, m)", f"({age}, f)")}
    case_id = client.post("/api/signals", json=sig, headers=as_user("dr.mueller")).json()["caseId"]
    client.post(f"/api/cases/{case_id}/medical-review", json={"action": "ACCEPT", "justification": "ok"}, headers=as_user("dr.fischer"))
    case = client.post(f"/api/cases/{case_id}/ra-review", json={"decision": "REPORTABLE", "reportType": "MIR_INITIAL",
                                                                 "jurisdictions": ["IE"], "channels": ["HPRA"], "justification": "x"},
                       headers=as_user("s.schmidt")).json()
    rid = case["reports"][0]["id"]
    # the fixture lots are outside the master data, so device.lotNumber stays null: approval needs the §3.5 acknowledgement
    approve = {"acknowledgeIncomplete": True, "incompleteJustification": "KPI fixture: lot outside the master data"}
    assert client.post(f"/api/cases/{case_id}/reports/{rid}/approve", json=approve, headers=as_user("dr.weber")).status_code == 200
    assert client.post(f"/api/cases/{case_id}/reports/{rid}/submit", json={}, headers=as_user("s.schmidt")).status_code == 200
    return case_id


def test_reporting_kpi_views_identical(client, db):
    """Reporting KPIs (reports per type, ACK turnaround, reportable share) come from the mirror views and equal the
    Azure SQL aggregation; evaluation cases are excluded."""
    import uuid
    from collections import Counter, defaultdict

    from app import database, fabric_analytics
    from app.models import Case, RegulatoryReport, ReportabilityDecision, Submission
    from conftest import post_ack

    _submitted_mir(client, "FAB-KPI-1", "AVTX-2025-101", 66, "2026-10-02")
    post_ack(client, client.gateway.ack_body(next(iter(client.gateway.submissions))))
    hidden = _submitted_mir(client, "FAB-KPI-EVAL", "AVTX-2025-202", 71, "2026-09-11")
    db.expire_all()
    db.get(Case, uuid.UUID(hidden)).is_eval_data = True  # must disappear from the views
    db.commit()

    def live(case_id):
        return case_id is None or not (db.get(Case, case_id).is_eval_data or False)

    reports = list(db.scalars(select(RegulatoryReport)))
    exp_reports: dict = defaultdict(lambda: [0, 0])
    for r in reports:
        if live(r.case_id):
            exp_reports[(r.report_type, r.status)][0] += 1
            exp_reports[(r.report_type, r.status)][1] += r.approved_at is not None
    exp_subs: dict = defaultdict(lambda: [0, 0, 0])
    for s in db.scalars(select(Submission)):
        if live(db.get(RegulatoryReport, s.report_id).case_id):
            acked = s.acknowledged_at is not None
            exp_subs[s.channel] = [exp_subs[s.channel][0] + 1, exp_subs[s.channel][1] + acked,
                                   exp_subs[s.channel][2] + (int((s.acknowledged_at - s.submitted_at).total_seconds()) if acked else 0)]
    exp_rep: Counter = Counter()
    for d in db.scalars(select(ReportabilityDecision)):
        if live(d.case_id):
            exp_rep[(d.final_category, "decisions")] += 1
            exp_rep[(d.final_category, "reportable")] += bool(d.is_reportable)

    _install_views(database.get_engine())
    rows = fabric_analytics.FabricAnalytics(database.get_engine(), schema=None)._rows
    got_reports = {(r["report_type"], r["status"]): [int(r["reports"]), int(r["approved"])]
                   for r in rows("SELECT report_type, status, reports, approved FROM {s}v_kpi_reports")}
    got_subs = {r["channel"]: [int(r["submissions"]), int(r["acknowledged"]), int(r["ack_seconds"])]
                for r in rows("SELECT channel, submissions, acknowledged, ack_seconds FROM {s}v_kpi_submission_timing")}
    got_rep: Counter = Counter()
    for r in rows("SELECT final_category, decisions, reportable FROM {s}v_kpi_reportability"):
        got_rep[(r["final_category"], "decisions")] += int(r["decisions"])
        got_rep[(r["final_category"], "reportable")] += int(r["reportable"])
    assert got_reports == dict(exp_reports) and sum(v[0] for v in got_reports.values()) < len(reports)
    assert got_subs == dict(exp_subs) and got_subs
    assert got_rep == exp_rep and sum(exp_rep.values()) > 0


def _without_fabric(fn):
    import os

    from app import config

    os.environ["FABRIC_ANALYTICS_ENABLED"] = "false"
    config.reset_settings()
    try:
        return fn()
    finally:
        os.environ["FABRIC_ANALYTICS_ENABLED"] = "true"
        config.reset_settings()


def test_fallback_to_sql_when_fabric_down(db, fabric, monkeypatch):
    from app import fabric_analytics
    from app.models import PmsPlanIndicator
    from app.services import trend

    def boom(*_a, **_k):
        raise OSError("capacity unavailable")

    monkeypatch.setattr(fabric, "indicator_result", boom)
    ind = db.scalar(select(PmsPlanIndicator).order_by(PmsPlanIndicator.code))
    res = trend.evaluate_indicator(db, ind)
    assert res["calc_source"] == "sql_fallback" and "capacity unavailable" in res["fabric_error"]
    assert res["fabric_fallback_reason"] == "fabric_error"
    assert fabric_analytics.status()["circuit_open"] is True
    # breaker open: no further Fabric call (not even the watermark probe), still a correct SQL result
    monkeypatch.setattr(fabric, "indicator_result", lambda *_: pytest.fail("breaker should short-circuit"))
    monkeypatch.setattr(fabric, "replication_watermark", lambda: pytest.fail("breaker should short-circuit"))
    res2 = trend.evaluate_indicator(db, ind)
    assert res2["calc_source"] == "sql_fallback" and res2["fabric_fallback_reason"] == "circuit_open"
    assert "capacity unavailable" in res2["fabric_error"]  # the cause stays visible while the breaker is open
    _close({k: v for k, v in res2.items() if k not in ("calc_source", "fabric_error", "fabric_fallback_reason")},
           trend._local_indicator(db, ind, None))


def test_capacity_outage_every_value_from_sql_fallback(db, fabric, monkeypatch):
    """Fabric capacity not available (weekend pause Fri 20:00 - Mon 06:00 by the IaC schedule, outage, throttling or a
    manual admin pause): every Fabric read fails, yet trends (Art. 88), statistics, event series and KPIs equal the
    flag-off Azure SQL results exactly and are marked ``sql_fallback``."""
    from app import fabric_analytics
    from app.agents.tools import DbAgentTools
    from app.api import kpis
    from app.auth import DEMO_USERS
    from app.models import PmsPlanIndicator
    from app.services import trend

    calls = []

    def unavailable(sql, **_):
        calls.append(sql)
        raise OSError("Fabric capacity is not active (CapacityNotActive)")

    monkeypatch.setattr(fabric, "_rows", unavailable)
    user = next(iter(DEMO_USERS.values()))
    inds = list(db.scalars(select(PmsPlanIndicator).order_by(PmsPlanIndicator.code)))
    off = _without_fabric(lambda: ([trend.evaluate_indicator(db, i) for i in inds], DbAgentTools(db).stats_snapshot("Hip", "A0103"),
                                   DbAgentTools(db).event_series("Hip", "A0103", True, "EU"), kpis(db=db, user=user)))
    for i, (ind, ref) in enumerate(zip(inds, off[0])):
        res = trend.evaluate_indicator(db, ind)
        assert res.pop("calc_source") == "sql_fallback" and "CapacityNotActive" in res.pop("fabric_error")
        assert res.pop("fabric_fallback_reason") == ("fabric_error" if i == 0 else "circuit_open")
        _close(res, ref, ind.code)
    tools = DbAgentTools(db)
    snap = tools.stats_snapshot("Hip", "A0103")
    assert snap.pop("calc_source") == "sql_fallback" and snap.pop("fabric_fallback_reason") == "circuit_open"
    for k in ("series", "statistics", "current_period", "baseline"):
        _close(snap[k], off[1][k], k)
    assert tools.event_series("Hip", "A0103", True, "EU") == off[2] and tools.last_calc_source == "sql_fallback"
    k = kpis(db=db, user=user)
    assert k.pop("calcSource") == {"aggregates": "sql_fallback", "realtime": "sql", "aggregatesFallbackReason": "circuit_open"}
    assert k == off[3]
    # breaker: the first watermark probe failed, no further Fabric query (no hammering)
    assert len(calls) == 1 and "v_replication_watermark" in calls[0] and fabric_analytics.status()["circuit_open"] is True
    # capacity available again: after the breaker window Fabric is used again and matches SQL
    monkeypatch.undo()
    monkeypatch.setenv("FABRIC_ANALYTICS_ENABLED", "true")
    fabric_analytics.set_client(fabric)
    res = trend.evaluate_indicator(db, inds[0])
    assert res.pop("calc_source") == "fabric"
    _close(res, off[0][0], inds[0].code)


def test_flag_off_leaves_output_unchanged(db):
    from app.models import PmsPlanIndicator
    from app.services import trend

    ind = db.scalar(select(PmsPlanIndicator).order_by(PmsPlanIndicator.code))
    assert "calc_source" not in trend.evaluate_indicator(db, ind)


# ---------------------------------------------------------------------------------------------- Data Agent toolbox
@pytest.fixture()
def fabric_tool(monkeypatch):
    from app import config

    monkeypatch.setenv("FABRIC_DATA_AGENT_ENABLED", "true")
    config.reset_settings()
    yield
    monkeypatch.delenv("FABRIC_DATA_AGENT_ENABLED")
    config.reset_settings()


def test_fabric_toolbox_views_equal_local_and_citations_audited(db, fabric, fabric_tool, monkeypatch):
    from app import config
    from app.agents.fabric_retrieval import FabricToolbox, enabled_for
    from app.agents.tools import DbAgentTools
    from app.models import PmsPlanIndicator

    assert enabled_for("correlation") and enabled_for("risk_criticality")
    assert not enabled_for("medical_verifier") and not enabled_for("medical_assessment")
    ind = db.scalars(select(PmsPlanIndicator).order_by(PmsPlanIndicator.code)).first()
    tools = DbAgentTools(db)
    via_views = FabricToolbox("risk_criticality", db_tools=tools).query(ind.device_family, ind.imdrf_code)
    monkeypatch.setenv("FABRIC_DATA_AGENT_RETRIEVAL", "local")
    config.reset_settings()
    tb = FabricToolbox("risk_criticality", db_tools=tools)
    via_local = tb.query(ind.device_family, ind.imdrf_code)
    assert via_views["calc_source"] == "fabric" and via_local["calc_source"] == "sql"
    assert via_views["indicators"] and len(via_views["indicators"]) == len(via_local["indicators"])
    for a, b in zip(via_views["indicators"], via_local["indicators"]):
        assert a["citation"] == b["citation"] and a["breach"] == b["breach"]
        for k in ("current_events", "current_exposure", "current_rate_per_1000", "baseline_rate_per_1000", "p_value"):
            _close(a[k], b[k], k)
    _close(via_views["family_rates"]["series"], via_local["family_rates"]["series"], "family_rates")
    cid = via_local["indicators"][0]["citation"]
    out = {"rationale": f"Rate unauffällig [{cid}], vgl. [FABRIC:v_trend_indicator_result/ERFUNDEN]."}
    s = tb.summary(out)
    assert s["citations_resolved"] == [cid] and s["citations_unresolved"] == ["FABRIC:v_trend_indicator_result/ERFUNDEN"]
    assert s["queries"][0]["engine"] == "local" and cid in s["queries"][0]["items"]
    assert tb.evidence(out)[0]["citation"] == cid
    monkeypatch.delenv("FABRIC_DATA_AGENT_RETRIEVAL")


def test_fabric_toolbox_astra_preretrieval_and_fallback(db, fabric_tool):
    """Chat-completions models (astra) get the analytics pre-retrieved; without Fabric analytics SQL answers."""
    from app.agents.foundry import FoundryProvider
    from app.agents.tools import DbAgentTools
    from app.models import PmsPlanIndicator

    ind = db.scalars(select(PmsPlanIndicator).order_by(PmsPlanIndicator.code)).first()
    p = FoundryProvider.__new__(FoundryProvider)
    fab = p._fabric_toolbox("risk_criticality", "risk_criticality", "chat_completions", DbAgentTools(db))
    assert fab.mode == "backend_preretrieval"
    res = fab.preretrieve({"device": {"device_family": ind.device_family}, "shared_statistics": {"imdrf_code": ind.imdrf_code}})
    assert res["indicators"] and res["calc_source"] == "sql"
    q = fab.calls[0]
    assert q["engine"] == "local" and "fallbacks" not in q  # FABRIC_ANALYTICS_ENABLED off -> SQL directly
    assert p._fabric_toolbox("medical_verifier", "medical_verifier", "agent", None) is None
    p._tool_names = {"correlation": {"query_pms_analytics"}}
    assert p._fabric_toolbox("correlation", "correlation", "agent", None).mode == "agent_tool"


def test_agent_definitions_fabric_tool_gating(monkeypatch):
    import importlib.util
    import sys

    path = Path(__file__).resolve().parents[2] / "foundry" / "scripts" / "create_or_update_agents.py"
    spec = importlib.util.spec_from_file_location("pms_create_agents", path)
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "pms_create_agents", mod)
    spec.loader.exec_module(mod)

    def tools(**env):
        for k in ("FABRIC_DATA_AGENT_ENABLED", "FABRIC_DATA_AGENT_OBO_ENABLED", "FABRIC_DATA_AGENT_CONNECTION_NAME"):
            monkeypatch.delenv(k, raising=False)
        for k, v in env.items():
            monkeypatch.setenv(k, v)
        return {d["backend_name"]: {t.get("name") or t["type"] for t in d["tools"]} for d in mod.load_definitions()}

    off = tools()
    assert "query_pms_analytics" not in off["correlation"] | off["risk_criticality"]
    assert "fabric_dataagent" not in off["correlation"]
    obo = tools(FABRIC_DATA_AGENT_OBO_ENABLED="true", FABRIC_DATA_AGENT_CONNECTION_NAME="fabric-pms")
    assert "fabric_dataagent" in obo["correlation"] and "fabric_dataagent" in obo["risk_criticality"]
    both = tools(FABRIC_DATA_AGENT_ENABLED="true", FABRIC_DATA_AGENT_OBO_ENABLED="true",
                 FABRIC_DATA_AGENT_CONNECTION_NAME="fabric-pms")
    for agent in ("correlation", "risk_criticality"):
        assert "query_pms_analytics" in both[agent] and "fabric_dataagent" not in both[agent]
    assert not any("query_pms_analytics" in both[a] for a in both if a not in ("correlation", "risk_criticality"))


MODEL_DIR = SQL_FILE.parents[1] / "semantic-model" / "PmsAnalytics.SemanticModel" / "definition"


def test_semantic_model_matches_views(db, fabric):
    """PmsAnalytics TMDL: every partition source exists, every sourceColumn is a view/table column, and every
    DAX column reference table[column] resolves inside the model."""
    from app import database

    raw = database.get_engine().raw_connection()
    con = raw.driver_connection
    model_cols: dict[str, set[str]] = {}
    tmdl = sorted((MODEL_DIR / "tables").glob("*.tmdl"))
    assert {p.stem for p in tmdl} >= {"indicator", "indicator_series", "indicator_cusum", "family_rate"}
    for path in tmdl:
        text = path.read_text(encoding="utf-8")
        entity = re.search(r"entityName:\s*(\w+)", text).group(1)
        assert "mode: directLake" in text and "expressionSource: DatabaseQuery" in text
        src = {r[1] for r in con.execute(f"PRAGMA table_info({entity})")}
        assert src, f"{path.name}: source {entity} missing"
        cols = set(re.findall(r"sourceColumn:\s*(\w+)", text))
        assert cols <= src, f"{path.name}: {sorted(cols - src)} not in {entity}"
        model_cols[path.stem] = cols
    raw.close()
    for path in tmdl:
        for table, col in re.findall(r"\b(\w+)\[(\w+)\]", path.read_text(encoding="utf-8")):
            assert col in model_cols.get(table, ()), f"{path.name}: {table}[{col}] unresolved"
    model = (MODEL_DIR / "model.tmdl").read_text(encoding="utf-8")
    assert set(re.findall(r"ref table (\w+)", model)) == set(model_cols)


def test_tmdl_property_values_escape_double_quotes():
    """TMDL rule 2.3: a property value containing double quotes must be enclosed in double quotes with every inner
    quote doubled; Fabric rejects anything else (Workload_FailedToParseFile, live setup step 8 on 23.11.). Lines inside
    ``` expression blocks are DAX/M and read verbatim."""
    quoted = re.compile(r'"(?:[^"]|"")*"')
    bad = []
    for path in sorted([*MODEL_DIR.rglob("*.tmdl"), *ONTOLOGY_DIR.rglob("*.tmdl")]):
        fenced = False
        for no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if line.count("```") % 2:
                fenced = not fenced
                continue
            m = None if fenced else re.match(r"^\s*\w+:\s*(.*?)\s*$", line)
            if m and '"' in m.group(1) and not quoted.fullmatch(m.group(1)):
                bad.append(f"{path.name}:{no}: {line.strip()}")
    assert not bad, bad
    series = (MODEL_DIR / "tables" / "indicator_series.tmdl").read_text(encoding="utf-8")
    assert 'formatString: """Breach"";""Breach"";""OK"""' in series


def test_live_consistency_job_reports_deviations(db, fabric):
    from app.jobs import fabric_consistency

    report = fabric_consistency.check(db, fabric)
    assert report["consistent"] and report["indicators"] >= 6 and "openCasesByStatus" in report["kpis"]

    class Drifted:  # e.g. Mirroring lag or a diverging view definition
        def __getattr__(self, name):
            return getattr(fabric, name)

        def indicator_result(self, code):
            res = fabric.indicator_result(code)
            return {**res, "current_events": res["current_events"] + 1}

    bad = fabric_consistency.check(db, Drifted())
    assert not bad["consistent"]
    assert {d["path"].split(".")[-1] for d in bad["deviations"]} == {"current_events"}
    assert report["freshness"]["state"] == "current" and bad["freshness"]["state"] == "current"


# ---------------------------------------------------------------------------------------------- freshness gate (B5)
def _lagging_mirror(fabric, monkeypatch, lag: dict) -> None:
    """Mirror that answers but is behind Azure SQL: ``lag`` maps table -> (row delta, change-sum delta), read per call."""
    real = fabric.replication_watermark

    def watermark():
        wm = real()
        for table, (rows, changes) in lag.items():
            wm[table] = (wm[table][0] + rows, wm[table][1] + changes)
        return wm

    monkeypatch.setattr(fabric, "replication_watermark", watermark)


def _hip_signal(db, title: str):
    """Countable serious Hip/A0103 signal in the current quarter (pending until the caller flushes/commits)."""
    from datetime import date

    from app.models import DeviceMaster, Lot, Signal

    dev = db.scalar(select(DeviceMaster).where(DeviceMaster.device_family == "Hip"))
    lot = db.scalar(select(Lot).where(Lot.device_id == dev.device_id))
    today = datetime.now(timezone.utc).date()
    sig = Signal(title=title, source="HOSPITAL", awareness_date=datetime.now(timezone.utc),
                 event_date=date(today.year, today.month, 1), jurisdiction="EU", device_id=dev.device_id,
                 lot_id=lot.lot_id, imdrf_code="A0103", is_serious=True)
    db.add(sig)
    return sig


def test_stale_mirror_served_from_sql_until_caught_up(db, fabric, monkeypatch):
    """Review B5: a mirror that answers but lags behind Azure SQL must not deliver numbers. The watermark gate detects
    it before any data query (missing rows or, for an update-only lag, the change counter); indicators, statistics and
    KPIs come from Azure SQL with reason ``mirror_stale`` - lag is no error, so no breaker - and Fabric answers again as
    soon as the mirror has caught up. An unreadable Azure SQL watermark never lets Fabric answer either."""
    from app import fabric_analytics
    from app.agents.tools import DbAgentTools
    from app.api import kpis
    from app.auth import DEMO_USERS
    from app.models import PmsPlanIndicator
    from app.services import trend

    ind = db.scalar(select(PmsPlanIndicator).order_by(PmsPlanIndicator.code))
    user = next(iter(DEMO_USERS.values()))
    local, local_kpi = trend._local_indicator(db, ind, None), _without_fabric(lambda: kpis(db=db, user=user))
    lag = {"signal": (-1, -1)}  # newest signal not replicated yet
    _lagging_mirror(fabric, monkeypatch, lag)
    real_result = fabric.indicator_result
    for name in ("indicator_result", "event_series", "kpi_aggregates"):
        monkeypatch.setattr(fabric, name, lambda *_: pytest.fail("a stale mirror must not be queried"))

    res = trend.evaluate_indicator(db, ind)
    assert res.pop("calc_source") == "sql_fallback" and res.pop("fabric_fallback_reason") == "mirror_stale"
    assert "signal" in res.pop("fabric_error")
    _close(res, local, ind.code)
    st = fabric_analytics.status()
    assert st["circuit_open"] is False and st["freshness"]["state"] == "stale"
    (behind,) = st["freshness"]["behind"]
    assert behind["table"] == "signal" and behind["mirror"]["rows"] == behind["source"]["rows"] - 1
    snap = DbAgentTools(db).stats_snapshot("Hip", "A0103")
    assert snap["calc_source"] == "sql_fallback" and snap["fabric_fallback_reason"] == "mirror_stale"
    k = kpis(db=db, user=user)
    assert k.pop("calcSource") == {"aggregates": "sql_fallback", "realtime": "sql",
                                   "aggregatesFallbackReason": "mirror_stale"}
    assert k == local_kpi
    # update-only lag (e.g. a re-marking not replicated yet): same row count, lower change sum
    lag["signal"] = (0, -1)
    assert trend.evaluate_indicator(db, ind)["fabric_fallback_reason"] == "mirror_stale"
    (behind,) = fabric_analytics.status()["freshness"]["behind"]
    assert behind["mirror"] == {"rows": behind["source"]["rows"], "changes": behind["source"]["changes"] - 1}
    # Azure SQL watermark unreadable: currency not provable -> Azure SQL; Fabric is not at fault (no breaker)
    lag.clear()
    real_source = fabric_analytics.source_watermark

    def unreadable(_db=None):
        raise OSError("watermark query failed")

    monkeypatch.setattr(fabric_analytics, "source_watermark", unreadable)
    assert trend.evaluate_indicator(db, ind)["fabric_fallback_reason"] == "freshness_unknown"
    assert fabric_analytics.status()["circuit_open"] is False
    # caught up -> Fabric again
    monkeypatch.setattr(fabric_analytics, "source_watermark", real_source)
    monkeypatch.setattr(fabric, "indicator_result", real_result)
    res = trend.evaluate_indicator(db, ind)
    assert res.pop("calc_source") == "fabric" and fabric_analytics.status()["freshness"]["state"] == "current"
    _close(res, local, ind.code)


def test_pending_writes_answered_from_azure_sql_without_probe(db, fabric, monkeypatch):
    """Pipeline case (signal flushed, statistics/trends evaluated before the step commit): the mirror cannot hold rows
    of an open transaction, so the gate answers from Azure SQL (``uncommitted_changes``) - counting the pending signal -
    without any Fabric access and without touching the caller's transaction. ORM flushes and bulk DML are tracked;
    change_count starts at 1, rises by 1 per update (computed by the database) and counts legacy NULL as 0."""
    from sqlalchemy import func, update

    from app import database, fabric_analytics
    from app.agents.tools import DbAgentTools
    from app.models import Signal

    before = _without_fabric(lambda: DbAgentTools(db).stats_snapshot("Hip", "A0103"))
    wm0 = fabric_analytics.source_watermark(db)
    real_wm, real_series = fabric.replication_watermark, fabric.event_series
    for name in ("replication_watermark", "event_series"):
        monkeypatch.setattr(fabric, name, lambda *_: pytest.fail("no Fabric access for an open write transaction"))
    sig = _hip_signal(db, "pending")
    db.flush()
    assert database.uncommitted_writes(db) == {"signal"}
    snap = DbAgentTools(db).stats_snapshot("Hip", "A0103")
    assert snap["calc_source"] == "sql_fallback" and snap["fabric_fallback_reason"] == "uncommitted_changes"
    assert snap["current_period"]["events"] == before["current_period"]["events"] + 1  # sees its own pending row
    db.commit()
    assert not database.uncommitted_writes(db)
    assert db.scalar(select(func.count()).select_from(Signal).where(Signal.signal_id == sig.signal_id)) == 1
    wm1 = fabric_analytics.source_watermark(db)
    assert wm1["signal"] == (wm0["signal"][0] + 1, wm0["signal"][1] + 1)  # insert: change_count 1

    # update-only change that alters the rates (Eval2 A4/A11: re-marking signals as evaluation data): same row count
    count = lambda: db.scalar(select(Signal.change_count).where(Signal.signal_id == sig.signal_id))  # noqa: E731
    assert count() == 1
    sig.is_eval_data = True
    db.flush()
    assert database.uncommitted_writes(db) == {"signal"}
    db.commit()
    assert count() == 2 and fabric_analytics.source_watermark(db)["signal"] == (wm1["signal"][0], wm1["signal"][1] + 1)
    db.execute(update(Signal).where(Signal.signal_id == sig.signal_id).values(change_count=None))  # predates the column
    assert database.uncommitted_writes(db) == {"signal"}  # bulk DML through the session is tracked as well
    assert DbAgentTools(db).stats_snapshot("Hip", "A0103")["fabric_fallback_reason"] == "uncommitted_changes"
    db.commit()
    db.execute(update(Signal).where(Signal.signal_id == sig.signal_id).values(is_eval_data=False))
    db.commit()
    assert count() == 1  # legacy NULL counts as 0
    # everything committed and replicated -> Fabric again, including the new signal
    monkeypatch.setattr(fabric, "replication_watermark", real_wm)
    monkeypatch.setattr(fabric, "event_series", real_series)
    snap = DbAgentTools(db).stats_snapshot("Hip", "A0103")
    assert snap["calc_source"] == "fabric" and snap["current_period"]["events"] == before["current_period"]["events"] + 1


def test_mirror_heartbeat_feeds_data_freshness_view(db, fabric):
    """Data state for Power BI / the Data Agent (v_data_freshness -> Data As Of / Data Freshness): without a heartbeat
    (default) only the informational last business change is known, so the model shows 'unverified'; beat() keeps
    exactly one row with interval and tolerance."""
    from sqlalchemy import func

    from app.jobs import mirror_heartbeat
    from app.models import MirrorHeartbeat

    (row,) = fabric._rows("SELECT * FROM {s}v_data_freshness")
    assert row["heartbeat_at"] is None and row["stale_after_seconds"] is None and row["last_change_at"] is not None
    mirror_heartbeat.beat(db, 300, 120, "test:host")
    db.commit()
    (row,) = fabric._rows("SELECT * FROM {s}v_data_freshness")
    assert (row["heartbeat_interval_seconds"], row["stale_after_seconds"]) == (300, 420) and row["heartbeat_at"]
    mirror_heartbeat.beat(db, 60, -5, None)  # a negative tolerance counts as 0
    db.commit()
    assert db.scalar(select(func.count()).select_from(MirrorHeartbeat)) == 1
    (row,) = fabric._rows("SELECT * FROM {s}v_data_freshness")
    assert (row["heartbeat_interval_seconds"], row["stale_after_seconds"]) == (60, 60)


def test_live_consistency_job_inconclusive_unless_mirror_current(db, fabric, monkeypatch, tmp_path):
    """The live comparison only counts on a fully replicated, unchanged state: mirror behind -> no comparison at all,
    data changed during the comparison -> inconclusive; both exit 2 (rerun later) and are never reported consistent."""
    import json

    from app.jobs import fabric_consistency

    lag = {"signal": (-1, -1)}
    _lagging_mirror(fabric, monkeypatch, lag)
    real_result = fabric.indicator_result
    monkeypatch.setattr(fabric, "indicator_result", lambda *_: pytest.fail("no comparison on a stale mirror"))
    out = tmp_path / "report.json"
    assert fabric_consistency.main(["--out", str(out)]) == 2
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["consistent"] is None and report["freshness"]["state"] == "stale"
    assert [b["table"] for b in report["freshness"]["behind"]] == ["signal"]
    # a signal is committed on Azure SQL while the numbers are being compared
    lag.clear()
    monkeypatch.setattr(fabric, "indicator_result", real_result)
    real_kpi = fabric.kpi_aggregates

    def kpi_while_signal_arrives():
        res = real_kpi()
        _hip_signal(db, "arrives mid-check")
        db.commit()
        return res

    monkeypatch.setattr(fabric, "kpi_aggregates", kpi_while_signal_arrives)
    report = fabric_consistency.check(db, fabric)
    assert report["consistent"] is None and report["freshness"]["state"] == "changed_during_check"


def test_watermark_spans_every_table_the_views_read():
    """The gate is only sound if the watermark covers every source table the backend-facing views aggregate, and
    mirroring replicates every table any view reads (config sourceTables)."""
    import json

    from app import fabric_analytics

    def tables(path: Path) -> set[str]:
        sql = re.sub(r"--[^\n]*", "", re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S))
        return set(re.findall(r"\bpms\.\[?(\w+)\]?", sql))

    text = SQL_FILE.read_text(encoding="utf-8")
    view = re.search(r"VIEW pms_analytics\.v_replication_watermark AS(.*?)^GO", text, re.S | re.M).group(1)
    assert re.findall(r"'(\w+)'", view) == list(fabric_analytics.WATERMARK_TABLES)
    assert tables(SQL_FILE) - {"mirror_heartbeat"} == set(fabric_analytics.WATERMARK_TABLES)
    config = json.loads((SQL_FILE.parents[1] / "config.sample.json").read_text(encoding="utf-8"))
    assert tables(SQL_FILE) | tables(ONTOLOGY_SQL_FILE) <= set(config["sourceTables"])


# ---------------------------------------------------------------------------------------------- live ontology binding
def _tmdl_columns(name: str) -> list[str]:
    return re.findall(r"^\s*column (\S+)", (ONTOLOGY_DIR / "tables" / f"{name}.tmdl").read_text(encoding="utf-8"), re.M)


def test_ontology_bound_live_to_mirror_views(client, db):
    """PmsOntology is bound live: every bound table is a pms_ontology view on the mirror with identical columns,
    evaluation data is excluded and the binding points at the mirror's SQL analytics endpoint."""
    from sqlalchemy import text

    from app import database
    from app.models import Case, Signal
    from test_learning import _close_not_reportable, _inject

    closed = _close_not_reportable(client, "ONTO-LIVE-1")
    hidden = _inject(client, "ONTO-LIVE-EVAL", title="Fracture of femoral stem", jurisdiction="DE", country="DE",
                     narrative="Stem fracture of Gelvaro Pro 14 months after implantation, revision surgery performed.",
                     device={"tradeName": "Gelvaro Pro", "lot": "GLVR-2025-015"})
    assert hidden["id"] != closed["id"]
    case = db.get(Case, __import__("uuid").UUID(hidden["id"]))
    case.is_eval_data = True
    db.commit()
    assert "{{MIRROR_SQL_ENDPOINT}}" in (ONTOLOGY_DIR / "expressions.tmdl").read_text(encoding="utf-8")
    # pms_ontology reuses the binding counting rule (pms_analytics.v_signal_countable) -> deploy order analytics first
    _install_views(database.get_engine())
    _install_views(database.get_engine(), ONTOLOGY_SQL_FILE)
    tables = sorted(p.stem for p in (ONTOLOGY_DIR / "tables").glob("*.tmdl"))
    assert len(tables) == 13
    eval_signal = db.scalar(select(Signal).order_by(Signal.external_ref))
    eval_signal.is_eval_data = True
    db.commit()
    with database.get_engine().connect() as con:
        for name in tables:
            tmdl = (ONTOLOGY_DIR / "tables" / f"{name}.tmdl").read_text(encoding="utf-8")
            assert "schemaName: pms_ontology" in tmdl and "dbo" not in tmdl, name
            cols = list(con.execute(text(f"SELECT * FROM {name} LIMIT 0")).keys())
            assert cols == _tmdl_columns(name), name
        n_cases = con.execute(text("SELECT COUNT(*) FROM fact_case")).scalar()
        signal_ids = {r[0] for r in con.execute(text("SELECT signal_id FROM fact_signal"))}
        quarters = {r[0] for r in con.execute(text("SELECT fiscal_quarter FROM fact_case"))}
        row = con.execute(text("SELECT is_reportable, signal_to_decision_hours, market FROM fact_case WHERE case_id = :c"),
                          {"c": __import__("uuid").UUID(closed["id"]).hex}).one()
        hidden_rows = con.execute(text("SELECT COUNT(*) FROM fact_case_signal WHERE case_id = :c"),
                                  {"c": case.case_id.hex}).scalar()
        link_types = {r[0] for r in con.execute(text("SELECT DISTINCT link_type FROM fact_case_signal"))}
        countable = {r[0] for r in con.execute(text("SELECT signal_id FROM fact_signal WHERE is_countable = 1"))}
    assert n_cases == len([c for c in db.scalars(select(Case)) if not c.is_eval_data]) > 0
    assert row.is_reportable == 0 and row.signal_to_decision_hours is not None and row.signal_to_decision_hours >= 0
    assert hidden_rows == 0
    assert eval_signal.signal_id.hex not in signal_ids and len(signal_ids) > 0
    assert all(re.fullmatch(r"\d{4}-Q[1-4]", q) for q in quarters)
    assert link_types and link_types <= {"PRIMARY", "DUPLICATE", "CLUSTER"}
    # Signal.is_countable == the backend counting rule of agents/tools.event_series (single calculation basis)
    from app.agents.tools import COUNTABLE_SOURCES
    from app.models import DeviceMaster

    known = set(db.scalars(select(DeviceMaster.device_id)))
    expected = {s.signal_id.hex for s in db.scalars(select(Signal))
                if s.duplicate_of_signal_id is None and not s.is_eval_data and s.source in COUNTABLE_SOURCES
                and s.event_date is not None and s.device_id in known}
    assert countable == expected and countable


def _tmdl_blocks(text: str, keyword: str) -> dict[str, str]:
    """Top-level TMDL objects of one kind (``entity X`` / ``relationship X`` / ...) -> body text."""
    out, name, body = {}, None, []
    for line in text.splitlines():
        m = re.match(rf"^{keyword} (?:'([^']+)'|(\S+))\s*$", line)
        if m:
            if name:
                out[name] = "\n".join(body)
            name, body = m.group(1) or m.group(2), []
        elif name and line and not line[0].isspace() and not line.startswith("///"):
            out[name], name, body = "\n".join(body), None, []
        elif name:
            body.append(line)
    if name:
        out[name] = "\n".join(body)
    return out


def _tmdl_column_types(table: str) -> dict[str, str]:
    text = (ONTOLOGY_DIR / "tables" / f"{table}.tmdl").read_text(encoding="utf-8")
    return dict(re.findall(r"^\tcolumn (\w+)\s*\n\t\tdataType: (\w+)", text.replace("\r\n", "\n"), re.M))


def test_ontology_definition_internally_consistent():
    """Every entity property, key, relationship and rule reference of PmsOntology resolves (no dangling names), entity
    data types equal the backing columns, and model.tmdl references exactly the part files."""
    read = lambda p: p.read_text(encoding="utf-8").replace("\r\n", "\n")  # noqa: E731
    tables = {p.stem: _tmdl_column_types(p.stem) for p in (ONTOLOGY_DIR / "tables").glob("*.tmdl")}
    entities: dict[str, dict] = {}
    for p in (ONTOLOGY_DIR / "entities").glob("*.tmdl"):
        (name, body), = _tmdl_blocks(read(p), "entity").items()
        assert p.stem == name
        backing = re.search(r"backingTable: (\w+)", body).group(1)
        props = {}
        for prop, dtype, t, c in re.findall(r"\tproperty (\w+)\n\t\tdataType: (\w+)\n(?:\t\t.*\n)*?\t\t\tvalueColumn: (\w+)\.(\w+)",
                                            body + "\n"):
            assert t == backing and c in tables[t], f"{name}.{prop} -> {t}.{c}"
            assert tables[t][c] == dtype, f"{name}.{prop}: {dtype} != column {tables[t][c]}"
            props[prop] = (t, c)
        assert len(props) == body.count("\tproperty "), f"{name}: unparsed property"
        key = re.search(r"keyProperty: (\w+)", body).group(1)
        assert key in props, f"{name}: key {key}"
        entities[name] = {"table": backing, "props": props, "key": props[key]}
    rels = {n: re.search(r"fromColumn: (\w+)\.(\w+)\n\ttoColumn: (\w+)\.(\w+)", b).groups()
            for n, b in _tmdl_blocks(read(ONTOLOGY_DIR / "relationships.tmdl"), "relationship").items()}
    for n, (ft, fc, tt, tc) in rels.items():
        assert fc in tables[ft] and tc in tables[tt], n
    er_text = read(ONTOLOGY_DIR / "entityRelationships.tmdl")
    ers = _tmdl_blocks(er_text, "entityRelationship")
    # Learn, ontology as data agent source: duplicate relationship names break natural-language queries
    assert len(re.findall(r"^entityRelationship ", er_text, re.M)) == len(ers), "duplicate relationship name"
    for n, b in ers.items():
        src, dst = (entities[re.search(rf"{k}: (\w+)", b).group(1)] for k in ("fromEntity", "toEntity"))
        if "type: table" in b:
            junction = re.search(r"\ttable: (\w+)", b).group(1)
            fr, tr = (rels[re.search(rf"{k}: (\w+)", b).group(1)] for k in ("fromRelationship", "toRelationship"))
            assert fr[0] == tr[0] == junction and fr[2:] == src["key"] and tr[2:] == dst["key"], n
        else:
            ft, fc, tt, tc = rels[re.search(r"relationship: (\w+)", b).group(1)]
            assert ft == src["table"] and (tt, tc) == dst["key"], n
    for p in (ONTOLOGY_DIR / "rules").glob("*.tmdl"):
        rules = _tmdl_blocks(read(p), "rule")
        (rname, body), = rules.items()
        assert p.stem == rname and re.search(r"statement: \S", body)
        current = None
        for line in body.splitlines():
            if m := re.match(r"\truleReferencedEntity (\w+)", line):
                current = m.group(1)
                assert current in entities, f"{rname}: entity {current}"
            elif m := re.match(r"\t\truleReferencedProperty (\w+)", line):
                assert m.group(1) in entities[current]["props"], f"{rname}: {current}.{m.group(1)}"
            elif m := re.match(r"\truleReferencedRelationship (?:'([^']+)'|(\S+))", line):
                assert (m.group(1) or m.group(2)) in ers, f"{rname}: relationship {m.group(0)}"
    model = read(ONTOLOGY_DIR / "model.tmdl")
    assert set(re.findall(r"^ref table (\w+)", model, re.M)) == set(tables)
    assert set(re.findall(r"^ref entity (\S+)", model, re.M)) == set(entities)
    assert set(re.findall(r"^ref rule (\w+)", model, re.M)) == {p.stem for p in (ONTOLOGY_DIR / "rules").glob("*.tmdl")}
    assert "ref namespace default" in model and (ONTOLOGY_DIR / "namespaces" / "default.tmdl").is_file()


def test_incident_rate_rule_matches_binding_calculation():
    """Review B4: the ontology rule names the same counting unit and denominator as pms_analytics / stats.py
    (countable signals per event quarter, implants of the same quarter) instead of cumulative exposure and cases."""
    body = (ONTOLOGY_DIR / "rules" / "IncidentRateDenominator.tmdl").read_text("utf-8")
    refs = dict(re.findall(r"^\truleReferencedEntity (\w+)\n\t\tpropertyScope: specific\n((?:\t\truleReferencedProperty \w+\n)+)",
                           body, re.M))
    assert set(refs) == {"Signal", "PmsPlanIndicator"}
    assert {"is_countable", "event_quarter", "jurisdiction"} <= set(re.findall(r"Property (\w+)", refs["Signal"]))
    statement = re.search(r"statement: (.*)", body).group(1)
    for phrase in ("Signal.is_countable = 1", "nicht kumuliert", "Fälle sind keine Zähleinheit", "4 Nachkommastellen"):
        assert phrase in statement, phrase
    assert len(statement) <= 4000 and "'Signal About Device'" in body


def test_ontology_referential_integrity_with_eval_and_duplicates(client, db):
    """No relationship of the bound ontology points at a row the views hide: eval signals/cases vanish together with
    their links, duplicates stay visible (is_duplicate) and only reference visible originals."""
    from sqlalchemy import text

    from app import database
    from app.models import Case, CaseSignal, Signal

    kept_mir = _submitted_mir(client, "ONTO-INT-MIR", "AVTX-2025-101", 66, "2026-10-02")
    eval_mir = db.get(Case, __import__("uuid").UUID(_submitted_mir(client, "ONTO-INT-MIR-EVAL", "AVTX-2025-202", 71,
                                                                    "2026-09-11")))
    eval_mir.is_eval_data = True  # report + submission + links of an eval case must vanish together
    linked = db.scalars(select(CaseSignal)).first()
    eval_sig = db.get(Signal, linked.signal_id)
    eval_sig.is_eval_data = True  # signal of a production case marked as eval -> the link must disappear
    dup, orig_visible, orig_eval = [s for s in db.scalars(select(Signal).order_by(Signal.external_ref))
                                    if s.signal_id != eval_sig.signal_id][:3]
    orig_eval.is_eval_data = True
    dup.duplicate_of_signal_id = orig_eval.signal_id
    orig_visible.duplicate_of_signal_id = dup.signal_id
    db.commit()
    _install_views(database.get_engine())
    _install_views(database.get_engine(), ONTOLOGY_SQL_FILE)
    rels = _tmdl_blocks((ONTOLOGY_DIR / "relationships.tmdl").read_text(encoding="utf-8").replace("\r\n", "\n"),
                        "relationship")
    with database.get_engine().connect() as con:
        for name, body in rels.items():
            ft, fc, tt, tc = re.search(r"fromColumn: (\w+)\.(\w+)\n\ttoColumn: (\w+)\.(\w+)", body).groups()
            orphans = con.execute(text(f"SELECT COUNT(*) FROM {ft} f WHERE f.{fc} IS NOT NULL AND NOT EXISTS "
                                       f"(SELECT 1 FROM {tt} t WHERE t.{tc} = f.{fc})")).scalar()
            assert orphans == 0, f"{name}: {orphans} orphan(s) {ft}.{fc} -> {tt}.{tc}"
        visible = {r[0] for r in con.execute(text("SELECT signal_id FROM fact_signal"))}
        dups = {r[0]: (r[1], r[2], r[3]) for r in con.execute(text(
            "SELECT signal_id, duplicate_of_signal_id, is_duplicate, is_countable FROM fact_signal"))}
        links = {r[0] for r in con.execute(text("SELECT signal_id FROM fact_case_signal"))}
        reports = {r[0] for r in con.execute(text("SELECT case_id FROM fact_report"))}
        n_sub = con.execute(text("SELECT COUNT(*) FROM fact_submission")).scalar()
    assert __import__("uuid").UUID(kept_mir).hex in reports and eval_mir.case_id.hex not in reports and n_sub >= 1
    assert eval_sig.signal_id.hex not in visible | links and orig_eval.signal_id.hex not in visible
    assert dups[dup.signal_id.hex] == (None, 1, 0)  # original is eval -> reference hidden, flag kept, not countable
    assert dups[orig_visible.signal_id.hex] == (dup.signal_id.hex, 1, 0)
    dangling = {d for d, *_ in dups.values() if d is not None} - visible
    assert not dangling


def test_ontology_current_reportability_decision_matches_app(client, db):
    """Regression (review B6): Case.is_reportable is the CURRENT decision like the case view of the app, not
    'ever reportable'. A later NOT_REPORTABLE overrides an earlier REPORTABLE; equal timestamps resolve identically."""
    import uuid
    from datetime import timedelta

    from sqlalchemy import text

    from app import database
    from app.models import ReportabilityDecision
    from conftest import as_user
    from test_learning import _close_not_reportable

    def decision(case_id, reportable, at, decision_id=None, overridden=False):
        db.add(ReportabilityDecision(decision_id=decision_id or uuid.uuid4(), case_id=case_id, final_category="SERIOUS_INCIDENT",
                                     is_reportable=reportable, ai_overridden=overridden, justification="test",
                                     decided_by="ra@test", decided_by_role="RAReviewer", decided_at=at))

    flipped = _close_not_reportable(client, "ONTO-DEC-FLIP")  # latest decision: NOT_REPORTABLE (now)
    fid = uuid.UUID(flipped["id"])
    decision(fid, True, datetime.now(timezone.utc) - timedelta(days=2), overridden=True)  # earlier: REPORTABLE
    tie = _close_not_reportable(client, "ONTO-DEC-TIE", title="Fracture of femoral stem", jurisdiction="DE", country="DE",
                                narrative="Stem fracture of Gelvaro Pro 14 months after implantation, revision surgery performed.",
                                device={"tradeName": "Gelvaro Pro", "lot": "GLVR-2025-015"})
    tid, later = uuid.UUID(tie["id"]), datetime.now(timezone.utc) + timedelta(days=1)
    decision(tid, False, later, uuid.UUID("00000000-0000-4000-8000-000000000001"))
    decision(tid, True, later, uuid.UUID("ffffffff-ffff-4fff-bfff-ffffffffffff"))  # same instant, higher id wins
    db.commit()
    _install_views(database.get_engine())
    _install_views(database.get_engine(), ONTOLOGY_SQL_FILE)
    with database.get_engine().connect() as con:
        rows = {r[0]: r[1:] for r in con.execute(text(
            "SELECT case_id, is_reportable, ever_reportable, ai_overridden, ever_ai_overridden, current_decision_at "
            "FROM fact_case WHERE case_id IN (:a, :b)"), {"a": fid.hex, "b": tid.hex})}
    app = {cid: client.get(f"/api/cases/{cid}", headers=as_user("s.schmidt")).json()["reportability"] for cid in (fid, tid)}
    assert app[fid]["decision"] == "NOT_REPORTABLE" and rows[fid.hex][:2] == (0, 1) and rows[fid.hex][3] == 1
    assert app[tid]["decision"] == "REPORTABLE" and rows[tid.hex][:2] == (1, 1)
    for cid in (fid, tid):
        assert bool(rows[cid.hex][2]) == bool(app[cid]["aiOverridden"])
        assert str(rows[cid.hex][4])[:19].replace(" ", "T") == app[cid]["decidedAt"][:19]