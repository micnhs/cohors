"""Deterministic, DB-backed function tools of the agents.

In Foundry these are registered as function tools (see /foundry/agents/*.yaml); locally the mock agents call them directly.
Every agent only gets its allowlisted tools (``function_schemas.AGENT_FUNCTION_TOOLS``) through ``agent_boundary``.
"""
from __future__ import annotations

import logging
import re
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import models as m
from .. import stats
from ..seed import seed_quarters
from ..stats import quarter_bounds
from .function_schemas import BLIND_AGENTS, MEDICAL_AGENTS, allowed_function_tools

log = logging.getLogger(__name__)
COUNTABLE_SOURCES = ("HOSPITAL", "PATIENT", "EUDAMED")  # field reports counted for rates/trends
_WORD = re.compile(r"[a-zäöüß0-9]{4,}")


def not_eval(col=None):
    """SQL filter: exclude evaluation/test data (``is_eval_data``) from counts, correlation and default lists."""
    col = m.Signal.is_eval_data if col is None else col
    return or_(col.is_(None), col == False)  # noqa: E712

# Excerpt of the risk management file (ISO 14971) – documented hazards and expected side effects (IFU)
RISK_MANAGEMENT = {
    ("Hip", "A0103"): {"hazard_id": "HAZ-GLVR-07", "hazard": "Aseptische Lockerung des Schafts", "expected_side_effect": True,
                       "documented_rate_per_1000_quarter": 0.8, "ifu_section": "IFU GLVR 9.2 Komplikationen"},
    ("Hip", "A040101"): {"hazard_id": "HAZ-GLVR-02", "hazard": "Ermüdungsbruch des Schafts", "expected_side_effect": False,
                         "documented_rate_per_1000_quarter": 0.1, "ifu_section": "RMF GLVR 4.3"},
    ("Knee", "E2330"): {"hazard_id": "HAZ-LRV-11", "hazard": "Postoperativer Schmerz", "expected_side_effect": True,
                        "documented_rate_per_1000_quarter": 1.2, "ifu_section": "IFU LRV 8.1"},
    ("Knee", "E1615"): {"hazard_id": "HAZ-LRV-04", "hazard": "Instabilität / Revision", "expected_side_effect": False,
                        "documented_rate_per_1000_quarter": 0.3, "ifu_section": "RMF LRV 4.1"},
    ("ICD", "A070504"): {"hazard_id": "HAZ-DVL-01", "hazard": "Vorzeitige Batterieerschöpfung – Therapieverlust", "expected_side_effect": False,
                         "documented_rate_per_1000_quarter": 0.5, "ifu_section": "RMF DVL 3.1"},
    ("ICD", "A070909"): {"hazard_id": "HAZ-DVL-05", "hazard": "Oversensing", "expected_side_effect": True,
                         "documented_rate_per_1000_quarter": 0.9, "ifu_section": "IFU DVL 7.4"},
    ("Stent", "E0514"): {"hazard_id": "HAZ-JLD-01", "hazard": "Stentthrombose", "expected_side_effect": False,
                         "documented_rate_per_1000_quarter": 0.2, "ifu_section": "RMF JLD 2.2"},
    ("Heart Valve", "E0514"): {"hazard_id": "HAZ-AVTX-03", "hazard": "Klappenthrombose", "expected_side_effect": False,
                               "documented_rate_per_1000_quarter": 1.0, "ifu_section": "RMF AVTX 5.1"},
    ("Spine", "A010402"): {"hazard_id": "HAZ-SDC-02", "hazard": "Migration der Prothese", "expected_side_effect": True,
                           "documented_rate_per_1000_quarter": 0.6, "ifu_section": "IFU SDC 6.3"},
}


def tokens(text: str | None) -> set[str]:
    return set(_WORD.findall((text or "").lower()))


def _uuid(v) -> uuid.UUID | None:
    if v in (None, ""):
        return None
    return v if isinstance(v, uuid.UUID) else uuid.UUID(str(v))


class DbAgentTools:
    def __init__(self, db: Session):
        self.db = db

    # ------------------------------------------------------------------ master data
    def device_conflict(self, udi_di: str | None, lot_number: str | None, device_id=None) -> dict | None:
        """Contradictory product identification: the lot, the UDI-DI and an already assigned device resolve to different
        devices. Returns the candidates so the caller stops the automatic assignment (no silent wrong product); unknown
        UDI-DIs/lot numbers are no candidates."""
        db = self.db
        cands: list[dict] = []

        def add(by: str, dev, lot=None) -> None:
            if dev is not None:
                cands.append({"by": by, "device_id": str(dev.device_id), "trade_name": dev.trade_name,
                              "udi_di": dev.udi_di, "device_family": dev.device_family,
                              **({"lot_number": lot.lot_number} if lot is not None else {})})

        lot = db.scalar(select(m.Lot).where(m.Lot.lot_number == lot_number)) if lot_number else None
        if lot is not None:
            add("lot_number", db.get(m.DeviceMaster, lot.device_id), lot)
        if udi_di:
            add("udi_di", db.scalar(select(m.DeviceMaster).where(m.DeviceMaster.udi_di == udi_di)))
        if device_id:
            add("assigned", db.get(m.DeviceMaster, _uuid(device_id)))
        if len({c["device_id"] for c in cands}) < 2:
            return None
        by = {c["by"]: c["device_id"] for c in cands}
        mismatch = "lot_number" in by and "udi_di" in by and by["lot_number"] != by["udi_di"]
        return {"type": "UDI_LOT_MISMATCH" if mismatch else "DEVICE_MISMATCH", "udi_di": udi_di,
                "lot_number": lot_number, "candidates": cands}

    def lookup_device(self, text: str, udi_di: str | None = None, lot_number: str | None = None) -> dict | None:
        db = self.db
        conflict = self.device_conflict(udi_di, lot_number)
        if conflict is not None:
            families = {c["device_family"] for c in conflict["candidates"]}
            return {"device_id": None, "trade_name": None, "device_family": families.pop() if len(families) == 1 else None,
                    "udi_di": None, "basic_udi_di": None, "risk_class": None, "lot_id": None, "lot_number": None,
                    "matched_by": "conflict", "legacy": None, "conflict": conflict}
        lot = db.scalar(select(m.Lot).where(m.Lot.lot_number == lot_number)) if lot_number else None
        dev = None
        how = None
        if lot is not None:
            dev, how = db.get(m.DeviceMaster, lot.device_id), "lot_number"
        if dev is None and udi_di:
            dev = db.scalar(select(m.DeviceMaster).where(m.DeviceMaster.udi_di == udi_di))
            how = "udi_di" if dev else None
        if dev is None and text:
            low = text.lower()
            best, score = None, 0
            for d in db.scalars(select(m.DeviceMaster)):
                s = 0
                if d.trade_name.lower() in low:
                    s += 10
                s += sum(len(k) for k in (d.keywords or []) if re.search(rf"(?<![a-zäöü]){re.escape(k)}", low))
                if d.legacy_flag:
                    s -= 1
                if s > score:
                    best, score = d, s
            if best is not None and score >= 3:
                dev, how = best, "keyword"
        if dev is None:
            return None
        if lot is None and text:
            for lo in db.scalars(select(m.Lot).where(m.Lot.device_id == dev.device_id)):
                if lo.lot_number.lower() in text.lower():
                    lot = lo
                    break
        return {
            "device_id": str(dev.device_id), "trade_name": dev.trade_name, "device_family": dev.device_family,
            "udi_di": dev.udi_di, "basic_udi_di": dev.basic_udi_di, "risk_class": dev.risk_class,
            "lot_id": str(lot.lot_id) if lot else None, "lot_number": lot.lot_number if lot else None,
            "matched_by": how, "legacy": dev.legacy_flag,
        }

    def find_duplicate(self, dedup_key: str, fingerprint: dict) -> dict | None:
        db = self.db
        hit = db.scalar(select(m.Signal).where(m.Signal.dedup_key == dedup_key, m.Signal.is_historical == False,
                                              m.Signal.duplicate_of_signal_id.is_(None), not_eval()))
        if hit is not None:
            return {"signal_id": str(hit.signal_id), "external_ref": hit.external_ref, "reason": "identical fingerprint"}
        # fuzzy: same device + same event date (+/-1 d) + same patient descriptor + narrative overlap
        dev, ev = fingerprint.get("device_id"), fingerprint.get("event_date")
        if not dev or not ev:
            return None
        ev = datetime.fromisoformat(str(ev)).date()
        cands = db.scalars(select(m.Signal).where(
            m.Signal.device_id == _uuid(dev), m.Signal.is_historical == False, m.Signal.duplicate_of_signal_id.is_(None),
            not_eval(),
            m.Signal.event_date >= ev - timedelta(days=1), m.Signal.event_date <= ev + timedelta(days=1)))
        my_tokens = tokens(fingerprint.get("narrative"))
        for c in cands:
            if str(c.signal_id) == fingerprint.get("signal_id"):
                continue
            ef = c.extracted_fields or {}
            same_patient = (fingerprint.get("patient_age") and ef.get("patient_age") == fingerprint.get("patient_age")
                            and ef.get("patient_sex") == fingerprint.get("patient_sex"))
            other = tokens(c.narrative)
            jac = len(my_tokens & other) / max(1, len(my_tokens | other))
            if same_patient or jac > 0.35:
                return {"signal_id": str(c.signal_id), "external_ref": c.external_ref,
                        "reason": f"same device, event date ±1 d, {'same patient descriptor' if same_patient else f'narrative similarity {jac:.2f}'}"}
        return None

    # ------------------------------------------------------------------ correlation
    def find_similar(self, query: dict, limit: int = 10) -> list[dict]:
        """Hybrid similarity (same scoring as the live AI Search index 'historical-signals' documents).

        Candidates come from Azure SQL, or with ``FIND_SIMILAR_BACKEND=index`` from the live index (same eligibility,
        superset filter, see ``historical_index.candidate_filter``); the scoring always runs here, so ranking and scores
        are identical. Index errors fall back to SQL (``last_similar_source = sql_fallback``)."""
        from ..services import historical_index

        db = self.db
        family = query.get("device_family")
        lot_id = _uuid(query.get("lot_id"))
        codes = set(query.get("imdrf_codes") or [])
        q_tokens = tokens(query.get("text"))
        stmt = select(m.Signal, m.DeviceMaster.device_family).join(m.DeviceMaster, m.Signal.device_id == m.DeviceMaster.device_id, isouter=True).where(not_eval())
        if family:
            stmt = stmt.where(m.DeviceMaster.device_family == family)
        self.last_similar_source, allowed = "sql", None
        if historical_index.index_search_enabled():
            try:
                allowed = {_uuid(i) for i in historical_index.candidates(family, query.get("lot_id"), codes)}
                self.last_similar_source = "ai_search"
            except Exception as exc:  # noqa: BLE001 - index unavailable -> SQL
                log.warning("find_similar: index unavailable (%s), SQL fallback", exc)
                self.last_similar_source = "sql_fallback"
        if allowed is not None:
            if not allowed:
                return []
            if len(allowed) <= 2000:
                stmt = stmt.where(m.Signal.signal_id.in_(allowed))
        results = []
        for s, fam in db.execute(stmt):
            if str(s.signal_id) == str(query.get("exclude_signal_id")) or s.duplicate_of_signal_id:
                continue
            if allowed is not None and s.signal_id not in allowed:
                continue
            reasons, score = [], 0.0
            if lot_id and s.lot_id == lot_id:
                score += 0.35
                reasons.append("same lot")
            if family and fam == family:
                score += 0.15
                reasons.append("same device family")
            s_codes = {s.imdrf_code} if s.imdrf_code else set((s.extracted_fields or {}).get("imdrf_codes", []))
            if codes & s_codes:
                score += 0.25
                reasons.append(f"same IMDRF {sorted(codes & s_codes)}")
            t = tokens(s.narrative)
            jac = len(q_tokens & t) / max(1, len(q_tokens | t))
            score += 0.25 * min(1.0, jac * 3)
            if score >= 0.4:
                results.append({"signal_id": str(s.signal_id), "external_ref": s.external_ref, "title": s.title,
                                "source": s.source, "historical": s.is_historical, "similarity": round(score, 3),
                                "reasons": reasons, "event_date": s.event_date.isoformat() if s.event_date else None,
                                "imdrf_code": s.imdrf_code, "is_serious": s.is_serious})
        results.sort(key=lambda r: (-r["similarity"], r["external_ref"] or ""))
        return results[:limit]

    def same_lot_signals(self, lot_id: str | None, days: int, exclude_signal_id: str | None) -> list[dict]:
        if not lot_id:
            return []
        since = datetime.now(timezone.utc) - timedelta(days=days)
        rows = self.db.scalars(select(m.Signal).where(
            m.Signal.lot_id == _uuid(lot_id), m.Signal.duplicate_of_signal_id.is_(None), m.Signal.awareness_date >= since,
            not_eval(),
            m.Signal.source.in_(COUNTABLE_SOURCES + ("QUALITY_TEST",))))
        return [{"signal_id": str(s.signal_id), "external_ref": s.external_ref, "source": s.source,
                 "historical": s.is_historical, "imdrf_code": s.imdrf_code, "is_serious": s.is_serious,
                 "narrative": (s.narrative or "")[:200]}
                for s in rows if str(s.signal_id) != str(exclude_signal_id)]

    # ------------------------------------------------------------------ statistics input
    def stats_snapshot(self, device_family: str | None, imdrf_code: str | None, lot_id: str | None = None,
                       exclude_signal_id: str | None = None) -> dict | None:
        """Single source of case counts and rates for one assessment run. Computed once by the pipeline and passed to
        agents 3 (correlation) and 4 (risk) as ``shared_statistics`` so both report identical numbers."""
        if not device_family:
            return None
        code = imdrf_code if imdrf_code and not imdrf_code.startswith(("E24", "A26")) else None
        series = self.event_series(device_family, code, None)
        calc_source = getattr(self, "last_calc_source", "sql")
        fallback_reason = getattr(self, "last_fallback_reason", None)
        statistics = (stats.evaluate_indicator(f"{device_family}/{code or 'ALL'}", "POISSON", 0.05, series).as_dict()
                      if any(p["exposure"] for p in series) else None)
        cur = series[-1] if series else {"period": None, "events": 0, "exposure": 0}
        base = series[:-1]
        base_events, base_exposure = sum(p["events"] for p in base), sum(p["exposure"] for p in base)
        same_lot = self.same_lot_signals(lot_id, 90, exclude_signal_id) if lot_id else []
        return {
            "indicator": f"{device_family}/{code or 'ALL'}",
            "device_family": device_family, "imdrf_code": code,
            "series": series, "statistics": statistics,
            "current_period": {**cur, "rate_per_1000": round(1000 * cur["events"] / cur["exposure"], 4)
                               if cur["exposure"] else None},
            "baseline": {"periods": len(base), "events": base_events, "exposure": base_exposure,
                         "rate_per_1000": round(1000 * base_events / base_exposure, 4) if base_exposure else None},
            "same_lot_90d": {"count": len(same_lot), "serious": sum(1 for s in same_lot if s["is_serious"]),
                             "signals": same_lot},
            "counting_rules": ["Duplikate (duplicate_of) nicht gezählt", "Eval-Daten (EVAL_DATA) nicht gezählt",
                               f"nur zählbare Quellen {list(COUNTABLE_SOURCES)}", "aktueller Signal ausgeschlossen (Lot)"],
            "computed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **({"calc_source": calc_source} if calc_source != "sql" else {}),
            **({"fabric_fallback_reason": fallback_reason} if fallback_reason else {}),
        }

    def event_series(self, device_family: str, imdrf_code: str | None, serious: bool | None, market: str | None = None,
                     *, use_fabric: bool = True) -> list[dict]:
        """Quarterly events/exposure (8 baseline quarters + current). From Fabric when FABRIC_ANALYTICS_ENABLED and the
        mirror is current (``last_calc_source`` = fabric | sql_fallback with ``last_fallback_reason``), else from Azure
        SQL (``sql``)."""
        from .. import fabric_analytics

        self.last_calc_source = fabric_analytics.CALC_SQL
        self.last_fallback_reason = None
        if use_fabric and fabric_analytics.enabled():
            try:
                series = fabric_analytics.call("event_series", device_family, imdrf_code, serious, market,
                                               source_db=self.db)
                self.last_calc_source = fabric_analytics.CALC_FABRIC
                return series
            except fabric_analytics.FabricUnavailable as exc:
                self.last_calc_source = fabric_analytics.CALC_FALLBACK
                self.last_fallback_reason = fabric_analytics.fallback_reason(exc)
        db = self.db
        series = []
        dev_ids = [d for d in db.scalars(select(m.DeviceMaster.device_id).where(m.DeviceMaster.device_family == device_family))]
        lot_ids = [lo for lo in db.scalars(select(m.Lot.lot_id).where(m.Lot.device_id.in_(dev_ids)))] if dev_ids else []
        for q in seed_quarters():
            start, end = quarter_bounds(q)
            stmt = select(func.count()).select_from(m.Signal).where(
                m.Signal.device_id.in_(dev_ids), m.Signal.duplicate_of_signal_id.is_(None), not_eval(),
                m.Signal.source.in_(COUNTABLE_SOURCES), m.Signal.event_date >= start, m.Signal.event_date < end)
            if imdrf_code:
                stmt = stmt.where(m.Signal.imdrf_code == imdrf_code)
            if serious is not None:
                stmt = stmt.where(m.Signal.is_serious == serious)
            if market:
                stmt = stmt.where(m.Signal.jurisdiction == market)
            events = db.scalar(stmt) or 0
            estmt = select(func.coalesce(func.sum(m.LotExposure.units_implanted), 0)).where(
                m.LotExposure.lot_id.in_(lot_ids), m.LotExposure.period_start >= start, m.LotExposure.period_start < end)
            if market:
                estmt = estmt.where(m.LotExposure.market == market)
            exposure = int(db.scalar(estmt) or 0)
            series.append({"period": q, "events": int(events), "exposure": exposure})
        return series

    def risk_management_hazard(self, device_family: str, imdrf_code: str | None) -> dict | None:
        return RISK_MANAGEMENT.get((device_family, imdrf_code))

    # ------------------------------------------------------------------ product database (technical documentation)
    def get_product_technical_data(self, product: str, lot_number: str | None = None, compact: bool = True) -> dict | None:
        """Specs, BOM/component tree, design verification, risk hazards and (optionally) lot QA of a product."""
        from ..technical import service

        data = service.product_technical(self.db, product, lot_number)
        if data and compact:  # keep LLM context small: drop long free-text blocks
            data = {**data, "assembly": data["assembly"][:12], "clinical": data["clinical"][:3],
                    "verificationTests": [{k: v for k, v in x.items() if k != "conclusion" or v} for x in data["verificationTests"]]}
        return data

    def search_technical_docs(self, query: str, product: str | None = None, top: int = 8) -> list[dict]:
        from ..technical import service

        return service.search_technical_docs(self.db, query, product, top)

    def technical_correlation(self, device: dict | None, medical: dict | None, narrative: str | None,
                              source: str | None = None, lang: str | None = None) -> dict | None:
        from ..technical import service

        try:
            return service.technical_correlation(self.db, device, medical, narrative, source, lang=lang)
        except Exception as exc:  # noqa: BLE001 - product DB is an add-on; never break the assessment
            import logging

            logging.getLogger(__name__).warning("technical correlation failed: %s", exc)
            return None

    def imdrf_terms(self, codes: list[str]) -> dict[str, str]:
        if not codes:
            return {}
        return {c.imdrf_code: c.term for c in self.db.scalars(select(m.ImdrfCode).where(m.ImdrfCode.imdrf_code.in_(codes)))}


# ---------------------------------------------------------------------- agent isolation (API contract Eval2 §2)
# LLM function tool name -> DbAgentTools method (search_knowledge_base / query_pms_analytics are separate toolboxes)
TOOL_METHODS: dict[str, str] = {
    "lookup_device": "lookup_device", "find_similar_signals": "find_similar", "event_series": "event_series",
    "risk_management_hazard": "risk_management_hazard", "get_product_technical_data": "get_product_technical_data",
    "search_technical_docs": "search_technical_docs",
}
# Deterministic backend helpers an agent implementation needs besides its function tools (never offered to the LLM)
AGENT_BACKEND_HELPERS: dict[str, tuple[str, ...]] = {
    "signal_intake": ("find_duplicate",),
    "medical_assessment": ("imdrf_terms",),
    "medical_verifier": ("imdrf_terms",),
    "correlation": ("db", "same_lot_signals", "technical_correlation", "last_similar_source"),
    "risk_criticality": ("db", "technical_correlation"),
}
# Context keys a blind agent never receives: history, precedents, statistics and the results of other agents
BLIND_CTX_KEYS = frozenset({"precedents", "candidates", "similar_signals", "same_lot_signals", "shared_statistics",
                            "statistics", "event_series", "fabric_analytics", "medical", "stage1", "correlation",
                            "deterministic_result", "risk_agent_category", "history", "retrieval"})
_BLIND_CTX_PATTERN = re.compile(r"histor|precedent|similar|statistic|series|same_lot|fabric|trend|cluster", re.I)


class ToolNotAllowedError(AttributeError):
    """A tool outside the agent's allowlist was requested. Subclass of AttributeError on purpose: ``hasattr`` /
    ``getattr(tools, name, default)`` probes (e.g. the deterministic rationale) treat a denied tool as absent."""

    def __init__(self, agent_name: str, tool: str):
        super().__init__(f"tool '{tool}' is not allowed for agent '{agent_name}' (agent isolation)")
        self.agent_name, self.tool = agent_name, tool


class AgentToolsView:
    """Per-agent view of ``DbAgentTools``: only the allowlisted function tools of the agent plus its backend helpers;
    every other attribute raises ``ToolNotAllowedError``. Methods are bound to the wrapped object (shared run state)."""

    __slots__ = ("_agent_name", "_tools", "_allowed")

    def __init__(self, agent_name: str, tools):
        allowed = {TOOL_METHODS[n] for n in allowed_function_tools(agent_name) if n in TOOL_METHODS}
        allowed |= set(AGENT_BACKEND_HELPERS.get(agent_name, ()))
        if isinstance(tools, AgentToolsView):  # re-wrapping only narrows
            allowed &= tools._allowed
            tools = tools._tools
        self._agent_name, self._tools, self._allowed = agent_name, tools, frozenset(allowed)

    @property
    def agent_name(self) -> str:
        return self._agent_name

    def __getattr__(self, name: str):
        if name.startswith("_"):
            raise AttributeError(name)
        if name not in self._allowed:
            raise ToolNotAllowedError(self._agent_name, name)
        attr = getattr(self._tools, name)
        if name == "find_similar" and self._agent_name in MEDICAL_AGENTS:
            from ..services.correlation_links import medical_find_similar

            # API contract Eval2 §6: no decisions/categories or precedent source cases of other cases
            return medical_find_similar(attr, getattr(self._tools, "db", None))
        return attr

    def __repr__(self) -> str:
        return f"AgentToolsView({self._agent_name!r}, allowed={sorted(self._allowed)})"


def restricted_tools(agent_name: str, tools):
    """The tools an agent may use (``None`` stays ``None``); idempotent for a view of the same agent."""
    if tools is None or (isinstance(tools, AgentToolsView) and tools.agent_name == agent_name):
        return tools
    return AgentToolsView(agent_name, tools)


def isolate_ctx(agent_name: str, ctx: dict) -> dict:
    """Blind agents (Medical Verifier) only get the case input: history, precedent, statistics and other agents'
    result keys are removed from their context (logged)."""
    if agent_name not in BLIND_AGENTS:
        return ctx
    dropped = sorted(k for k in ctx if k in BLIND_CTX_KEYS or _BLIND_CTX_PATTERN.search(str(k)))
    if not dropped:
        return ctx
    log.warning("agent isolation: removed %s from the %s context", dropped, agent_name)
    return {k: v for k, v in ctx.items() if k not in dropped}


def agent_boundary(agent_name: str, ctx: dict, tools) -> tuple[dict, AgentToolsView | None]:
    """Single isolation boundary in front of every agent invocation (pipeline.run_agent, learning.evalgate)."""
    return isolate_ctx(agent_name, ctx), restricted_tools(agent_name, tools)
