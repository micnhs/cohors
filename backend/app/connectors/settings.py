"""Connector settings (env) – read at call time so tests/containers can change them without code changes."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str | None = None) -> str | None:
    v = os.environ.get(name)
    return v if v not in (None, "") else default


def _float(name: str, default: float) -> float:
    try:
        return float(_env(name) or default)
    except ValueError:
        return default


@dataclass
class ConnectorSettings:
    user_agent: str = field(default_factory=lambda: _env(
        "CONNECTOR_USER_AGENT", "CohorsPMS-Pilot/0.1 (+post-market surveillance pilot; contact: pms-pilot@example.invalid)"))
    contact_email: str = field(default_factory=lambda: _env("CONNECTOR_CONTACT_EMAIL", "pms-pilot@example.invalid"))
    min_interval_seconds: float = field(default_factory=lambda: _float("CONNECTOR_MIN_INTERVAL_SECONDS", 1.0))
    timeout_seconds: float = field(default_factory=lambda: _float("CONNECTOR_TIMEOUT_SECONDS", 30.0))
    respect_robots: bool = field(default_factory=lambda: (_env("CONNECTOR_RESPECT_ROBOTS", "true") or "").lower() != "false")
    # FSN
    fsn_authorities: list[str] = field(default_factory=lambda: [a.strip().upper() for a in (
        _env("FSN_AUTHORITIES", "MHRA,BFARM,HPRA,ANSM") or "").split(",") if a.strip()])
    fsn_max_items: int = field(default_factory=lambda: int(_env("FSN_MAX_ITEMS_PER_RUN", "60")))
    fsn_initial_lookback_days: int = field(default_factory=lambda: int(_env("FSN_INITIAL_LOOKBACK_DAYS", "60")))
    hpra_lookback_months: int = field(default_factory=lambda: int(_env("FSN_HPRA_LOOKBACK_MONTHS", "2")))
    # EUDAMED official public data API (no FSN/vigilance data, no certificates endpoint)
    eudamed_api_base: str = field(default_factory=lambda: (_env(
        "EUDAMED_DATA_API_BASE", "https://api.datalake.sante.service.ec.europa.eu/eudamed") or "").rstrip("/"))
    eudamed_api_fallback: str | None = field(default_factory=lambda: _env(
        "EUDAMED_DATA_API_FALLBACK", "https://tst-api.datalake.sante.service.ec.europa.eu/eudamed"))
    eudamed_api_version: str = field(default_factory=lambda: _env("EUDAMED_DATA_API_VERSION", "v1.0"))
    own_srn: str = field(default_factory=lambda: _env("OWN_MANUFACTURER_SRN", "IE-MF-000012345"))
    # Literature
    ncbi_api_key: str | None = field(default_factory=lambda: _env("NCBI_API_KEY"))
    ncbi_tool: str = field(default_factory=lambda: _env("NCBI_TOOL", "cohors-pms-pilot"))
    openfda_api_key: str | None = field(default_factory=lambda: _env("OPENFDA_API_KEY"))
    literature_sources: list[str] = field(default_factory=lambda: [a.strip().upper() for a in (
        _env("LITERATURE_SOURCES", "PUBMED,EUROPEPMC,CROSSREF,CTGOV,OPENFDA") or "").split(",") if a.strip()])
    literature_max_per_query: int = field(default_factory=lambda: int(_env("LITERATURE_MAX_PER_QUERY", "20")))
    literature_initial_lookback_days: int = field(default_factory=lambda: int(_env("LITERATURE_INITIAL_LOOKBACK_DAYS", "180")))
    literature_confidence_threshold: float = field(default_factory=lambda: _float("LITERATURE_CONFIDENCE_THRESHOLD", 0.75))


def connector_settings() -> ConnectorSettings:
    return ConnectorSettings()
