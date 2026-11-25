"""Shared fixtures: in-memory SQLite (hash-chain ledger), demo auth, mock agents, stubbed EUDAMED gateway."""
from __future__ import annotations

import json
import os
import time
import uuid

import httpx
import pytest

os.environ.update({"DATABASE_URL": "sqlite:///:memory:", "AUTH_MODE": "demo", "AGENT_PROVIDER": "mock", "APP_ENV": "local",
                   "SEED_ON_STARTUP": "true", "DEADLINE_SCHEDULER_ENABLED": "false"})
# Fictitious machine-to-machine test values, identical in eudamed-gateway/tests/conftest.py
GATEWAY_KEY = "test-gateway-api-key"
ACK_SECRET = "test-ack-secret"
os.environ.update({"GATEWAY_API_KEY": GATEWAY_KEY, "GATEWAY_ACK_SECRET": ACK_SECRET})
os.environ.pop("GATEWAY_ACK_MAX_SKEW_SECONDS", None)
os.environ.pop("APPLICATIONINSIGHTS_CONNECTION_STRING", None)
# Legacy assertions expect German mock agent text; English behaviour is covered in test_i18n_agents.py
os.environ.setdefault("AGENT_OUTPUT_LANGUAGE", "de")


def _enforce_string_lengths() -> None:
    """SQLite ignores VARCHAR/NVARCHAR lengths; SQL Server rejects overflows. Fail tests the same way."""
    from sqlalchemy import String, event
    from sqlalchemy.orm import Session

    @event.listens_for(Session, "before_flush")
    def _check(session, _ctx, _instances):
        for obj in list(session.new) + list(session.dirty):
            for col in obj.__table__.columns:
                length = getattr(col.type, "length", None)
                if isinstance(col.type, String) and length:
                    val = getattr(obj, col.key, None)
                    if isinstance(val, str) and len(val) > length:
                        raise ValueError(f"{obj.__tablename__}.{col.name}: {len(val)} > {length} chars: {val[:80]!r}")


_enforce_string_lengths()


class FakeGateway:
    """Minimal stand-in for the EUDAMED gateway (contract 11.2)."""

    def __init__(self) -> None:
        self.submissions: dict[str, dict] = {}
        self.fail_next: str | None = None
        self.ack_code = "SUCCESS"

    def handler(self, request: httpx.Request) -> httpx.Response:
        if request.headers.get("X-API-Key") != GATEWAY_KEY:
            return httpx.Response(401, json={"error": "UNAUTHORIZED", "message": "missing or invalid API key"})
        path = request.url.path
        if request.method == "POST" and path == "/gateway/submissions":
            body = json.loads(request.content)
            if self.fail_next:
                err, self.fail_next = self.fail_next, None
                return httpx.Response(422, json={"error": err, "message": "stub failure", "details": {"checks": []}})
            sid = str(uuid.uuid4())
            ch = body.get("channel") or {"EU": "EUDAMED", "IE": "HPRA"}.get(body["jurisdiction"], "MHRA_MORE")
            self.submissions[sid] = {"submissionId": sid, "messageId": f"msg-{sid[:8]}", "correlationId": body["correlationId"],
                                     "reportType": body["reportType"], "jurisdiction": body["jurisdiction"], "channel": ch,
                                     "status": "QUEUED", "request": body}
            return httpx.Response(202, json={**{k: self.submissions[sid][k] for k in ("submissionId", "messageId", "correlationId",
                                                                                     "status", "channel")},
                                             "idempotentReplay": False, "warnings": []})
        if request.method == "GET" and path.startswith("/gateway/submissions/"):
            s = self.submissions.get(path.rsplit("/", 1)[1])
            if not s:
                return httpx.Response(404, json={"error": "NOT_FOUND", "message": "unknown"})
            return httpx.Response(200, json={**s, "evidence": []})
        if request.method == "POST" and path == "/gateway/masterdata/pull":
            entity = json.loads(request.content)["entity"]
            items = {"ACTOR": [{"actorCode": "IE-MF-000012345", "srn": "IE-MF-000012345", "role": "MANUFACTURER",
                                "name": "Example Cardio-Ortho Ltd", "country": "IE", "status": "ACTIVE"}],
                     "DEVICE": [], "CERTIFICATE": []}[entity]
            return httpx.Response(200, json={"entity": entity, "items": items, "messageId": "msg-md",
                                             "pagination": {"pageNumber": 0, "pageSize": 100, "totalItems": len(items)}})
        return httpx.Response(404, json={"error": "NOT_FOUND", "message": path})

    def ack_body(self, sid: str, ok: bool = True) -> dict:
        s = self.submissions[sid]
        s["status"] = "ACKNOWLEDGED" if ok else "FAILED"
        return {"submissionId": sid, "messageId": s["messageId"], "correlationId": s["correlationId"],
                "reportType": s["reportType"], "jurisdiction": s["jurisdiction"], "channel": s["channel"],
                "status": s["status"], "ackCode": self.ack_code if ok else "ERROR",
                "eudamedReference": f"MIR-{s['jurisdiction']}-2026-000001" if ok else None,
                "processingReport": {"ackCode": self.ack_code if ok else "ERROR", "messages": [],
                                     "entityReports": [{"entityType": s["reportType"], "entityId": "R-1",
                                                        "status": "ACCEPTED" if ok else "REJECTED",
                                                        "eudamedReference": f"MIR-{s['jurisdiction']}-2026-000001" if ok else None,
                                                        "messages": [] if ok else [{"code": "BR-001", "message": "stub rejection"}]}]},
                "error": None if ok else {"code": "BUSINESS_RULE", "message": "stub rejection"},
                "evidence": [{"type": "AS4_RECEIPT", "name": "receipt.xml", "uri": "sim://r", "sha256": "ab" * 32,
                              "messageId": s["messageId"]}],
                "traceId": "0" * 32, "acknowledgedAt": "2026-11-20T10:00:00Z"}


@pytest.fixture()
def fake_gateway():
    from app.services import gateway

    fg = FakeGateway()
    gateway.set_transport(httpx.MockTransport(fg.handler))
    yield fg
    gateway.set_transport(None)

_TEST_DB_TEMPLATE = os.getenv("TEST_DATABASE_URL")  # optional: mssql+pyodbc URL -> fresh SQL Server DB per test


@pytest.fixture()
def test_db_url():
    """In-memory SQLite by default; with TEST_DATABASE_URL a throw-away SQL Server database per test."""
    if not _TEST_DB_TEMPLATE:
        yield "sqlite:///:memory:"
        return
    from sqlalchemy import create_engine, make_url, text

    from app import database

    url = make_url(_TEST_DB_TEMPLATE).set(database=f"pmstest_{uuid.uuid4().hex[:12]}")
    yield url.render_as_string(hide_password=False)
    if database._engine is not None:
        database._engine.dispose()
    master = create_engine(url.set(database="master"), isolation_level="AUTOCOMMIT")
    with master.connect() as conn:
        conn.execute(text(f"IF DB_ID('{url.database}') IS NOT NULL BEGIN "
                          f"ALTER DATABASE [{url.database}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; DROP DATABASE [{url.database}]; END"))
    master.dispose()


@pytest.fixture()
def client(fake_gateway, test_db_url):
    from fastapi.testclient import TestClient

    from app import config, database
    from app.main import create_app

    config._settings = None
    database.reset_engine(test_db_url)
    with TestClient(create_app()) as c:
        c.gateway = fake_gateway
        yield c


@pytest.fixture()
def db(test_db_url):
    from app import config, database
    from app.seed import seed

    config._settings = None
    database.reset_engine(test_db_url)
    database.init_db()
    s = database.session_factory()()
    seed(s)
    s.commit()
    try:
        yield s
    finally:
        s.close()


def as_user(user: str) -> dict:
    return {"X-Demo-User": user}


def post_ack(client, body: dict, *, secret: str = ACK_SECRET, timestamp: int | None = None, headers: dict | None = None):
    """POST a gateway callback signed like eudamed-gateway/app/callback.py (HMAC-SHA256 over '<timestamp>.<raw body>')."""
    from app.gateway_auth import signature

    raw = json.dumps(body).encode()
    ts = str(int(time.time()) if timestamp is None else timestamp)
    return client.post("/api/integration/eudamed/ack", content=raw,
                       headers={"Content-Type": "application/json", "X-Gateway-Timestamp": ts,
                                "X-Gateway-Signature": signature(secret, ts, raw), **(headers or {})})
