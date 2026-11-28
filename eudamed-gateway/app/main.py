"""FastAPI application: EUDAMED gateway (``/gateway``) + EUDAMED access point simulator (``/sim``)."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__, telemetry
from .api import gateway
from .config import Settings
from .runtime import Runtime
from .simulator import admin as sim_admin
from .simulator import msh as sim_msh

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger(__name__)

DESCRIPTION = """
Submission gateway of the PMS prototype (Class III implants, EU/IE/GB/NI).

* **/gateway** – canonical JSON → EUDAMED XML (pilot schema `pms-pilot-v0`), AS4/M2M Push, asynchronous Acknowledge,
  master-data PullRequest/PullResponse, pre-submission check (MDR Art. 123(3)(ec)), national interim channels (HPRA, MHRA MORE),
  evidence with SHA-256 for the backend ledger. Machine-to-machine API: every route, including the AS4 inbound endpoint
  `/gateway/as4/inbound`, requires the header `X-API-Key` (`GATEWAY_API_KEY`). Callbacks to the backend are signed
  (HMAC-SHA256, `GATEWAY_ACK_SECRET`).
* **/sim** – simulated EUDAMED access point (`/sim/as4/msh`, also `X-API-Key`) and admin API (`/sim/admin`, called by the
  web app, no key) for fault injection. The admin API is off by default (404); demos switch it on with
  `SIM_ADMIN_ENABLED=true`. Not mounted when `EUDAMED_MODE=PRODUCTION`.
"""


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    telemetry.setup_telemetry(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        await app.state.runtime.shutdown()

    app = FastAPI(title="PMS Prototype – EUDAMED Gateway", version=__version__, description=DESCRIPTION, lifespan=lifespan)
    app.state.runtime = Runtime.create(settings, app)
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"],
                       expose_headers=["X-Evidence-SHA256"])

    @app.get("/health", tags=["health"])
    def health() -> dict:
        rt = app.state.runtime
        return {"status": "ok", "service": settings.service_name, "version": __version__, "mode": settings.mode,
                "environment": settings.app_env, "evidenceStore": rt.evidence.backend,
                "simulator": settings.mode != "PRODUCTION", "simAdminEnabled": settings.sim_admin_enabled and settings.mode != "PRODUCTION"}

    app.include_router(gateway.router)
    if not settings.api_key:
        log.error("GATEWAY_API_KEY is not set: /gateway and /sim/as4 reject every request with 503 (fail closed)")
    if settings.backend_url and not settings.ack_secret:
        log.error("GATEWAY_ACK_SECRET is not set: backend callbacks are not sent (fail closed)")
    if settings.mode != "PRODUCTION":
        app.include_router(sim_msh.router)
        app.include_router(sim_admin.router)
    telemetry.instrument_app(app)
    return app


app = create_app()
