"""Runtime configuration (environment variables, see infra/README.md for the Azure contract)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    return value if value not in (None, "") else default


def _bool(name: str, default: bool = False) -> bool:
    value = _env(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


BACKEND_DIR = Path(__file__).resolve().parent.parent


@dataclass
class Settings:
    app_env: str = field(default_factory=lambda: _env("APP_ENV", "local"))
    service_name: str = field(default_factory=lambda: _env("OTEL_SERVICE_NAME", "pms-backend"))
    database_url: str = field(
        default_factory=lambda: _env("DATABASE_URL", f"sqlite:///{(BACKEND_DIR / 'data' / 'pms.db').as_posix()}")
    )
    agent_provider: str = field(default_factory=lambda: (_env("AGENT_PROVIDER", "mock") or "mock").lower())
    # sync: agent pipeline runs inside POST /signals; async: signal is QUEUED and processed in the background
    # (default for foundry, where real models take minutes – longer than the App Gateway/ingress timeouts)
    signal_processing: str = field(default_factory=lambda: (_env(
        "SIGNAL_PROCESSING", "async" if (_env("AGENT_PROVIDER", "mock") or "").lower() == "foundry" else "sync") or "sync").lower())
    auth_mode: str = field(default_factory=lambda: (_env("AUTH_MODE", "demo") or "demo").lower())
    entra_tenant_id: str | None = field(default_factory=lambda: _env("ENTRA_TENANT_ID"))
    entra_client_id: str | None = field(default_factory=lambda: _env("ENTRA_CLIENT_ID"))
    entra_api_audience: str | None = field(default_factory=lambda: _env("ENTRA_API_AUDIENCE"))
    cors_origins: list[str] = field(
        default_factory=lambda: [o.strip() for o in (_env("CORS_ORIGINS", "http://localhost:5173") or "").split(",") if o.strip()]
    )
    public_base_url: str = field(default_factory=lambda: _env("PUBLIC_BASE_URL", "http://localhost:8000"))
    gateway_url: str = field(default_factory=lambda: _env("EUDAMED_GATEWAY_URL", "http://localhost:8100"))
    gateway_poll_seconds: float = field(default_factory=lambda: float(_env("GATEWAY_POLL_SECONDS", "5")))
    # Machine-to-machine secrets shared with the EUDAMED gateway, both mandatory (fail closed): X-API-Key on calls to the
    # gateway, HMAC check of its callbacks (app.gateway_auth). Independent of AUTH_MODE.
    gateway_api_key: str = field(default_factory=lambda: (_env("GATEWAY_API_KEY") or "").strip(), repr=False)
    gateway_ack_secret: str = field(default_factory=lambda: (_env("GATEWAY_ACK_SECRET") or "").strip(), repr=False)
    gateway_ack_max_skew_seconds: int = field(default_factory=lambda: int(_env("GATEWAY_ACK_MAX_SKEW_SECONDS", "300")))
    appinsights_connection_string: str | None = field(default_factory=lambda: _env("APPLICATIONINSIGHTS_CONNECTION_STRING"))
    # Foundry / models
    ai_project_endpoint: str | None = field(default_factory=lambda: _env("AZURE_AI_PROJECT_ENDPOINT"))
    openai_endpoint: str | None = field(default_factory=lambda: _env("AZURE_OPENAI_ENDPOINT"))
    # chat models: per agent via AGENT_MODEL_<NAME> / AGENT_REASONING_<NAME> (app.agents.profiles)
    embedding_deployment: str = field(default_factory=lambda: _env("AZURE_AI_EMBEDDING_DEPLOYMENT", "text-embedding-3-large"))
    search_endpoint: str | None = field(default_factory=lambda: _env("AZURE_SEARCH_ENDPOINT"))
    search_historical_index: str = field(default_factory=lambda: _env("AZURE_SEARCH_HISTORICAL_INDEX", "historical-signals"))
    # live index historical-signals: backend push after commit + reconcile job (app.jobs.historical_index_sync)
    historical_index_live_enabled: bool = field(default_factory=lambda: _bool("HISTORICAL_INDEX_LIVE_ENABLED"))
    historical_index_embed: bool = field(default_factory=lambda: _bool("HISTORICAL_INDEX_EMBED", True))
    # find_similar candidate source: sql (default) | index (AI Search candidates, same scoring, SQL fallback)
    find_similar_backend: str = field(default_factory=lambda: (_env("FIND_SIMILAR_BACKEND", "sql") or "sql").lower())
    # SIMILAR_CASE links below this score are neither shown nor counted in the MIR
    # (contract Eval2 §6; E5 decided on 23.11.: default 0.80, configurable, filtered on read)
    correlation_similarity_threshold: float = field(
        default_factory=lambda: float(_env("CORRELATION_SIMILARITY_THRESHOLD", "0.80")))
    search_kb_regulatory: str = field(default_factory=lambda: _env("AZURE_SEARCH_KB_REGULATORY", "kb-pms-regulatory"))
    search_kb_product: str = field(default_factory=lambda: _env("AZURE_SEARCH_KB_PRODUCT", "kb-pms-product"))
    search_connection_name: str = field(default_factory=lambda: _env("AZURE_SEARCH_CONNECTION_NAME", "aisearch"))
    cu_endpoint: str | None = field(default_factory=lambda: _env("CONTENT_UNDERSTANDING_ENDPOINT"))
    cu_analyzer_letter: str = field(default_factory=lambda: _env("CU_ANALYZER_CLINICAL_LETTER", "pms_clinical_letter"))
    cu_analyzer_hospital: str = field(default_factory=lambda: _env("CU_ANALYZER_HOSPITAL_REPORT", "pms_hospital_report"))
    # Signal extraction: llm (default for text/PDF text/EML) | cu (Content Understanding for every document) |
    # auto (LLM, CU only for scans/images). CU_ENABLED defaults to true when CONTENT_UNDERSTANDING_ENDPOINT is set.
    extraction_mode: str = field(default_factory=lambda: (_env("EXTRACTION_MODE", "auto") or "auto").lower())
    cu_enabled: bool = field(default_factory=lambda: _bool("CU_ENABLED", bool(_env("CONTENT_UNDERSTANDING_ENDPOINT"))))
    # Foundry IQ as agent-driven retrieval tool (search_knowledge_base, executed + audited by the backend); the backend
    # grounding stays mandatory context. retrieval: auto (KB retrieve if AZURE_SEARCH_ENDPOINT else local) | kb | index | local
    foundry_iq_tools_enabled: bool = field(default_factory=lambda: _bool("FOUNDRY_IQ_TOOLS_ENABLED"))
    foundry_iq_retrieval: str = field(default_factory=lambda: (_env("FOUNDRY_IQ_RETRIEVAL", "auto") or "auto").lower())
    foundry_iq_api_version: str = field(default_factory=lambda: _env("FOUNDRY_IQ_API_VERSION", "2026-10-01"))
    kb_regulatory: str = field(default_factory=lambda: _env("AZURE_SEARCH_KB_REGULATORY", "kb-pms-regulatory"))
    kb_product: str = field(default_factory=lambda: _env("AZURE_SEARCH_KB_PRODUCT", "kb-pms-product"))
    fabric_data_agent_enabled: bool = field(default_factory=lambda: _bool("FABRIC_DATA_AGENT_ENABLED"))
    fabric_data_agent_connection: str | None = field(default_factory=lambda: _env("FABRIC_DATA_AGENT_CONNECTION_NAME"))
    fabric_workspace_id: str | None = field(default_factory=lambda: _env("FABRIC_WORKSPACE_ID"))
    fabric_data_agent_id: str | None = field(default_factory=lambda: _env("FABRIC_DATA_AGENT_ID"))
    # Fabric as the single calculation basis (fabric/sql-endpoint/pms_analytics.sql on the mirrored DB). When enabled,
    # rates / Art. 88 trends / KPI aggregates come from the SQL analytics endpoint; Azure SQL is only the fallback.
    fabric_analytics_enabled: bool = field(default_factory=lambda: _bool("FABRIC_ANALYTICS_ENABLED"))
    fabric_sql_endpoint: str | None = field(default_factory=lambda: _env("FABRIC_SQL_ENDPOINT"))
    fabric_sql_database: str | None = field(default_factory=lambda: _env("FABRIC_SQL_DATABASE"))
    fabric_sql_url: str | None = field(default_factory=lambda: _env("FABRIC_SQL_URL"))  # full SQLAlchemy URL override
    fabric_analytics_schema: str = field(default_factory=lambda: _env("FABRIC_ANALYTICS_SCHEMA", "pms_analytics"))
    fabric_sql_timeout: int = field(default_factory=lambda: int(_env("FABRIC_SQL_TIMEOUT", "15")))
    # Freshness display for Power BI / the Data Agent: the backend rewrites pms.mirror_heartbeat every N seconds
    # (0 = off, default: the VNet data gateway must then stay active, sizing still open). The tolerated replication
    # lag on top of the interval is provisional; the freshness SLO itself is an open decision (docs, section 10).
    fabric_heartbeat_seconds: int = field(default_factory=lambda: int(_env("FABRIC_HEARTBEAT_SECONDS", "0")))
    fabric_report_stale_seconds: int = field(default_factory=lambda: int(_env("FABRIC_REPORT_STALE_SECONDS", "300")))
    # Data Agent as backend-executed function tool (query_pms_analytics) for correlation + risk agents.
    # retrieval: auto (data_agent if endpoint set, else views if analytics enabled, else local) | data_agent | views | local
    fabric_data_agent_endpoint: str | None = field(default_factory=lambda: _env("FABRIC_DATA_AGENT_ENDPOINT"))
    fabric_data_agent_client_id: str | None = field(default_factory=lambda: _env("FABRIC_DATA_AGENT_CLIENT_ID"))
    fabric_data_agent_retrieval: str = field(default_factory=lambda: (_env("FABRIC_DATA_AGENT_RETRIEVAL", "auto") or "auto").lower())
    # hosted fabric_dataagent tool (identity passthrough / OBO) - interactive playground use only
    fabric_data_agent_obo_enabled: bool = field(default_factory=lambda: _bool("FABRIC_DATA_AGENT_OBO_ENABLED"))
    azure_client_id: str | None = field(default_factory=lambda: _env("AZURE_CLIENT_ID"))
    azure_sql_server: str | None = field(default_factory=lambda: _env("AZURE_SQL_SERVER"))
    azure_sql_database: str = field(default_factory=lambda: _env("AZURE_SQL_DATABASE", "pmsdb"))
    # Storage / Key Vault
    storage_account_url: str | None = field(default_factory=lambda: _env("AZURE_STORAGE_ACCOUNT_URL"))
    storage_container_signals: str = field(default_factory=lambda: _env("AZURE_STORAGE_CONTAINER_SIGNALS", "raw-signals"))
    storage_container_reports: str = field(default_factory=lambda: _env("AZURE_STORAGE_CONTAINER_REPORTS", "reports"))
    ledger_digest_container: str = field(default_factory=lambda: _env("LEDGER_DIGEST_CONTAINER", "sqldbledgerdigests"))
    key_vault_url: str | None = field(default_factory=lambda: _env("AZURE_KEY_VAULT_URL"))
    # Behaviour
    seed_on_startup: bool = field(default_factory=lambda: _bool("SEED_ON_STARTUP", True))
    scheduler_enabled: bool = field(default_factory=lambda: _bool("DEADLINE_SCHEDULER_ENABLED", _env("APP_ENV", "local") == "local"))
    scheduler_interval_seconds: int = field(default_factory=lambda: int(_env("DEADLINE_SCHEDULER_INTERVAL", "60")))
    local_storage_dir: Path = field(default_factory=lambda: Path(_env("LOCAL_STORAGE_DIR", str(BACKEND_DIR / "data" / "blobs"))))
    # Version register (written to every agent run / decision)
    pms_plan_version: str = field(default_factory=lambda: _env("PMS_PLAN_VERSION", "PMS-PLAN-2026.1"))
    kb_snapshot: str = field(default_factory=lambda: _env("KB_SNAPSHOT", "kb-2026-11-01"))

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def is_mssql(self) -> bool:
        return self.database_url.startswith("mssql")


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reset_settings() -> Settings:
    global _settings
    _settings = Settings()
    return _settings
