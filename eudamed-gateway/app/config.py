"""Runtime configuration (environment variables, optional Azure Key Vault)."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from .simulator.seed import MANUFACTURER_SRN as SIMULATOR_MANUFACTURER_SRN

log = logging.getLogger(__name__)

SCHEMA_VERSION = "pms-pilot-v0"
MODES = ("SIMULATOR", "PLAYGROUND", "PRODUCTION")
# EUDAMED modules that have their own M2M security key (serviceAccessToken).
MODULES = ("ACTOR", "DEVICE", "CERTIFICATE", "VIGILANCE", "PSUR")
# SRN outside SIMULATOR mode while EUDAMED_SRN is unset: matches the pilot XSD pattern, but is no registered actor.
SRN_PLACEHOLDER = "XX-MF-000000000"
BASE_DIR = Path(__file__).resolve().parent.parent
SCHEMA_DIR = BASE_DIR / "schemas"


def _bool(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def _float(name: str, default: float) -> float:
    raw = os.getenv(name)
    return float(raw) if raw not in (None, "") else default


def _int(name: str, default: int) -> int:
    raw = os.getenv(name)
    return int(raw) if raw not in (None, "") else default


@dataclass
class Settings:
    app_env: str = "local"
    mode: str = "SIMULATOR"
    service_name: str = "eudamed-gateway"
    backend_url: str | None = None
    public_base_url: str | None = None
    data_dir: Path = BASE_DIR / "data"
    db_path: Path | None = None
    cors_origins: list[str] = field(default_factory=lambda: ["http://localhost:5173"])

    # Evidence (WORM blob container in Azure, local folder otherwise)
    evidence_storage_account_url: str | None = None
    evidence_container: str = "evidence"
    evidence_dir: Path | None = None

    azure_key_vault_url: str | None = None
    azure_client_id: str | None = None
    applicationinsights_connection_string: str | None = None

    # AS4 / M2M addressing
    as4_endpoint_url: str | None = None  # None in SIMULATOR mode => in-process simulator
    party_id: str = "PMS-PILOT-AP"  # nodeID = eDelivery partyID of our access point
    srn: str = ""  # nodeCode = SRN of the manufacturer (EUDAMED_SRN); empty => default in __post_init__
    eudamed_party_id: str = "EUDAMED-AP"
    eudamed_node_code: str = "EUDAMED"
    callback_service_id: str = "PMS_CALLBACK"
    access_tokens: dict[str, str] = field(default_factory=dict)

    as4_timeout_seconds: float = 10.0
    as4_max_retries: int = 3
    as4_backoff_seconds: float = 0.5

    # Simulator
    sim_admin_enabled: bool = False  # SIM_ADMIN_ENABLED: /sim/admin has no key, so it is off unless a demo switches it on
    sim_ack_delay_seconds: float = 2.0
    sim_timeout_seconds: float = 30.0
    sim_inbound_url: str | None = None  # where the simulator delivers Acknowledge messages; None => in-process

    interim_ack_delay_seconds: float = 1.0
    certificate_warning_days: int = 90
    masterdata_cache_seconds: int = 300
    callback_retries: int = 3

    # Machine-to-machine security (app/security.py); empty => fail closed
    api_key: str = field(default="", repr=False)  # GATEWAY_API_KEY: X-API-Key on /gateway and /sim/as4
    ack_secret: str = field(default="", repr=False)  # GATEWAY_ACK_SECRET: HMAC key of the backend callbacks

    def __post_init__(self) -> None:
        self.mode = self.mode.upper()
        if self.mode not in MODES:
            raise ValueError(f"EUDAMED_MODE must be one of {MODES}, got {self.mode!r}")
        self.data_dir = Path(self.data_dir)
        if self.db_path is None:
            self.db_path = self.data_dir / "gateway.db"
        if self.evidence_dir is None:
            self.evidence_dir = self.data_dir / "evidence"
        for module in MODULES:
            self.access_tokens.setdefault(module, f"sim-token-{module.lower()}" if self.mode == "SIMULATOR" else "")
        if not self.srn:
            # No built-in manufacturer identity: the simulator accepts only its fictional seed actors as sender.
            self.srn = SIMULATOR_MANUFACTURER_SRN if self.mode == "SIMULATOR" else SRN_PLACEHOLDER
            if self.srn == SRN_PLACEHOLDER:
                log.warning("EUDAMED_SRN is not set; using the placeholder %s", SRN_PLACEHOLDER)

    @property
    def simulator(self) -> bool:
        return self.mode == "SIMULATOR"

    def token_for(self, module: str) -> str:
        return self.access_tokens.get(module.upper(), "")

    @classmethod
    def from_env(cls) -> "Settings":
        mode = os.getenv("EUDAMED_MODE", "SIMULATOR")
        tokens = {m: os.environ[f"EUDAMED_TOKEN_{m}"] for m in MODULES if os.getenv(f"EUDAMED_TOKEN_{m}")}
        cors = os.getenv("CORS_ORIGINS")
        settings = cls(
            app_env=os.getenv("APP_ENV", "local"),
            mode=mode,
            service_name=os.getenv("OTEL_SERVICE_NAME", "eudamed-gateway"),
            backend_url=os.getenv("BACKEND_URL") or None,
            public_base_url=os.getenv("PUBLIC_BASE_URL") or None,
            data_dir=Path(os.getenv("DATA_DIR", str(BASE_DIR / "data"))),
            db_path=Path(os.environ["GATEWAY_DB_PATH"]) if os.getenv("GATEWAY_DB_PATH") else None,
            cors_origins=[o.strip() for o in cors.split(",") if o.strip()] if cors else ["http://localhost:5173"],
            evidence_storage_account_url=os.getenv("EVIDENCE_STORAGE_ACCOUNT_URL")
            or os.getenv("AZURE_STORAGE_ACCOUNT_URL")
            or None,
            evidence_container=os.getenv("EVIDENCE_CONTAINER", "evidence"),
            evidence_dir=Path(os.environ["EVIDENCE_DIR"]) if os.getenv("EVIDENCE_DIR") else None,
            azure_key_vault_url=os.getenv("AZURE_KEY_VAULT_URL") or None,
            azure_client_id=os.getenv("AZURE_CLIENT_ID") or None,
            applicationinsights_connection_string=os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING") or None,
            as4_endpoint_url=os.getenv("EUDAMED_AS4_ENDPOINT") or None,
            party_id=os.getenv("EUDAMED_PARTY_ID", "PMS-PILOT-AP"),
            srn=os.getenv("EUDAMED_SRN", "").strip(),
            eudamed_party_id=os.getenv("EUDAMED_RECIPIENT_PARTY_ID", "EUDAMED-AP"),
            access_tokens=tokens,
            as4_timeout_seconds=_float("AS4_TIMEOUT_SECONDS", 10.0),
            as4_max_retries=_int("AS4_MAX_RETRIES", 3),
            as4_backoff_seconds=_float("AS4_BACKOFF_SECONDS", 0.5),
            sim_admin_enabled=_bool(os.getenv("SIM_ADMIN_ENABLED"), False),
            sim_ack_delay_seconds=_float("SIM_ACK_DELAY_SECONDS", 2.0),
            sim_timeout_seconds=_float("SIM_TIMEOUT_SECONDS", 30.0),
            sim_inbound_url=os.getenv("SIM_INBOUND_URL") or None,
            interim_ack_delay_seconds=_float("INTERIM_ACK_DELAY_SECONDS", 1.0),
            certificate_warning_days=_int("CERTIFICATE_WARNING_DAYS", 90),
            masterdata_cache_seconds=_int("MASTERDATA_CACHE_SECONDS", 300),
            callback_retries=_int("CALLBACK_RETRIES", 3),
            api_key=os.getenv("GATEWAY_API_KEY", "").strip(),
            ack_secret=os.getenv("GATEWAY_ACK_SECRET", "").strip(),
        )
        if settings.azure_key_vault_url and not settings.simulator:
            settings.load_tokens_from_key_vault()
        return settings

    def load_tokens_from_key_vault(self) -> None:
        """Load per-module M2M security keys from Key Vault secrets ``eudamed-token-<module>``."""
        try:
            from azure.identity import DefaultAzureCredential
            from azure.keyvault.secrets import SecretClient
        except ImportError:  # pragma: no cover - optional dependency
            log.warning("azure-keyvault-secrets not installed; module tokens not loaded from Key Vault")
            return
        credential = DefaultAzureCredential(managed_identity_client_id=self.azure_client_id)
        client = SecretClient(vault_url=self.azure_key_vault_url, credential=credential)
        for module in MODULES:
            if self.access_tokens.get(module):
                continue
            try:
                self.access_tokens[module] = client.get_secret(f"eudamed-token-{module.lower()}").value or ""
            except Exception as exc:  # pragma: no cover - depends on Azure
                log.warning("Key Vault secret eudamed-token-%s not available: %s", module.lower(), exc)
