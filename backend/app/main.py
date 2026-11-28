"""FastAPI entry point: ``uvicorn app.main:app --port 8000``."""
from __future__ import annotations

import logging
import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .database import init_db, session_scope
from .observability import current_trace_id, instrument_app, set_fallback_trace_id, setup_observability

log = logging.getLogger("pms")


def _scheduler(stop: threading.Event, interval: int) -> None:
    from .jobs.deadline_watch import run_once
    from .services.submissions import poll_pending

    while not stop.wait(interval):
        try:
            with session_scope() as db:
                run_once(db)
            with session_scope() as db:
                poll_pending(db)
        except Exception:  # noqa: BLE001
            log.exception("scheduler iteration failed")


def _stale_recovery(stop: threading.Event, first_delay: float, interval: float) -> None:
    """Independent of the deadline scheduler (disabled on Azure): lost background jobs after a restart/redeploy are
    re-queued or set to AI_FAILED so a case never stays 'running' forever."""
    from .api import recover_stale_work

    delay = first_delay
    while not stop.wait(delay):
        delay = interval
        try:
            recover_stale_work()
        except Exception:  # noqa: BLE001
            log.exception("stale-work recovery failed")


def _learning_jobs(stop: threading.Event, interval: float) -> None:
    """Learning loop: pattern job (change proposals from correction patterns) + shadow runs of candidate versions.
    Nothing is activated here - proposals stay PROPOSED until four-eyes approval and a passed evaluation gate."""
    from .database import session_factory
    from .learning import patterns, proposals

    while not stop.wait(interval):
        try:
            with session_scope() as db:
                patterns.run_job(db)
            proposals.shadow_cycle(session_factory())
        except Exception:  # noqa: BLE001
            log.exception("learning job failed")


def _init_database(seed_on_startup: bool) -> None:
    init_db()
    from .connectors.router import init_connectors

    init_connectors()
    if seed_on_startup:
        from .seed import is_seeded, seed

        with session_scope() as db:
            if not is_seeded(db):
                log.info("seeding demo data: %s", seed(db))
            else:
                from .technical.seed import seed_technical

                seed_technical(db)  # product database added after the initial seed (idempotent)
    from .learning import overlay

    with session_scope() as db:
        ov = overlay.load(db)
        log.info("learning overlay loaded: %s released change(s)", ov.get("version", 0))


def _init_retry(stop: threading.Event, seed_on_startup: bool, interval: float) -> None:
    while not stop.wait(interval):
        try:
            _init_database(seed_on_startup)
            log.info("database initialised after retry")
            return
        except Exception as exc:  # noqa: BLE001
            log.warning("database init retry failed: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    stop = threading.Event()
    try:
        _init_database(s.seed_on_startup)
    except Exception as exc:
        if s.app_env != "azure":
            raise
        # Azure: grants are applied by the SQL setup job after the first deploy -> keep serving /api/health and retry.
        log.error("database init failed, retrying in background: %s", exc)
        threading.Thread(target=_init_retry, args=(stop, s.seed_on_startup, 30.0), daemon=True, name="db-init").start()
    if s.scheduler_enabled:
        threading.Thread(target=_scheduler, args=(stop, s.scheduler_interval_seconds), daemon=True, name="deadline-watch").start()
    if s.app_env != "test":
        threading.Thread(target=_stale_recovery, args=(stop, 60.0, 300.0), daemon=True, name="stale-recovery").start()
        interval = float(os.environ.get("LEARNING_JOB_INTERVAL_SECONDS", str(6 * 3600)))
        if interval > 0:
            threading.Thread(target=_learning_jobs, args=(stop, interval), daemon=True, name="learning-jobs").start()
        from .jobs import mirror_heartbeat

        mirror_heartbeat.start(s, stop)  # no-op unless FABRIC_HEARTBEAT_SECONDS > 0
    from .connectors.router import start_scheduler

    start_scheduler(stop)
    yield
    stop.set()


def create_app() -> FastAPI:
    s = get_settings()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    setup_observability(s.service_name)
    app = FastAPI(title="Cohors – PMS prototype API", version="0.2.0", lifespan=lifespan,
                  description="Cohors – post-market surveillance prototype for class III implants (EU/IE/GB/NI), "
                              "see docs/architecture-concept-pms-pilot.md.",
                  docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
    from starlette.exceptions import HTTPException as StarletteHTTPException

    from .errors import http_exception_handler

    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_credentials=True, allow_methods=["*"],
                       allow_headers=["*"], expose_headers=["x-trace-id"])

    @app.middleware("http")
    async def trace_header(request: Request, call_next):
        set_fallback_trace_id(request.headers.get("x-trace-id"))
        from .i18n import request_lang
        from .server_texts import set_ui_lang

        set_ui_lang(request_lang(request))
        response = await call_next(request)
        response.headers["x-trace-id"] = current_trace_id()
        return response

    from .api import router
    from .connectors.router import router as connectors_router

    from .learning_api import router as learning_router

    app.include_router(router)
    app.include_router(learning_router)
    from .technical.api import router as technical_router

    app.include_router(technical_router)
    app.include_router(connectors_router)
    instrument_app(app)
    return app


app = create_app()
