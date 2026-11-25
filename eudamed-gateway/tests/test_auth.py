"""Machine-to-machine security: X-API-Key on /gateway and the simulator MSH, signed backend callbacks, both fail closed."""

import hashlib
import hmac
import json
import re
import time

import httpx
import pytest

from app import callback, security
from app.as4.client import As4Client, As4TransportError
from app.config import Settings
from app.main import create_app
from tests.conftest import ACK_SECRET, API_KEY

# Known-answer vector of the callback signature; identical in backend/tests/test_gateway_auth.py and the README.
VECTOR = ("test-ack-secret", "1764000000", b'{"submissionId":"s1","status":"ACKNOWLEDGED"}',
          "sha256=682d66d1f9650f10076c37a048388b1d0b584b8c1dd957cbd1cd95be71e53155")
SUB = {"submissionId": "s1", "messageId": "m1", "reportType": "MIR_INITIAL", "jurisdiction": "EU", "channel": "EUDAMED",
       "status": "ACKNOWLEDGED", "evidence": []}
# Operation keys of an OpenAPI path item; keys such as "parameters" or "summary" are no routes.
HTTP_METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")


def _m2m_routes(app) -> list[tuple[str, str]]:
    """Every /gateway route and the simulator MSH, path parameters filled with a dummy value.

    Read from the OpenAPI schema, not from app.routes: FastAPI 0.163 keeps each included router as a single entry of
    app.routes, so scanning it for APIRoute entries finds nothing. The fixed count keeps the list from shrinking.
    """
    routes = sorted((method.upper(), re.sub(r"\{[^}]+\}", "x", path)) for path, item in app.openapi()["paths"].items()
                    if path.startswith(("/gateway/", "/sim/as4/")) for method in item if method in HTTP_METHODS)
    assert len(routes) == 9 and ("POST", "/gateway/as4/inbound") in routes and ("POST", "/sim/as4/msh") in routes, routes
    return routes


def _client(app, headers: dict[str, str]) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test", headers=headers)


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": ""}, {"X-API-Key": "wrong-key"}], ids=["missing", "empty", "wrong"])
async def test_m2m_routes_reject_missing_or_wrong_key(app, headers):
    async with _client(app, headers) as c:
        for method, path in _m2m_routes(app):
            resp = await c.request(method, path, json={})
            assert resp.status_code == 401, (method, path, resp.text)
            assert resp.headers["www-authenticate"] == "ApiKey"


async def test_m2m_routes_accept_correct_key(app, client):
    for method, path in _m2m_routes(app):
        resp = await client.request(method, path, json={})
        assert resp.status_code not in (401, 503), (method, path, resp.text)
    assert (await client.get("/gateway/submissions")).status_code == 200


async def test_m2m_routes_fail_closed_without_configured_key(settings):
    settings.api_key = ""
    app = create_app(settings)
    try:
        async with _client(app, {"X-API-Key": ""}) as c:
            for method, path in _m2m_routes(app):
                assert (await c.request(method, path, json={})).status_code == 503, (method, path)
    finally:
        await app.state.runtime.shutdown()


async def test_browser_routes_need_no_key(app):
    async with _client(app, {}) as c:
        assert (await c.get("/health")).status_code == 200
        assert (await c.get("/sim/admin/faults")).status_code == 200


@pytest.mark.parametrize(("env", "enabled"), [(None, False), ("", False), ("false", False), ("true", True)])
def test_sim_admin_on_only_when_switched_on(monkeypatch, env, enabled):
    if env is None:
        monkeypatch.delenv("SIM_ADMIN_ENABLED", raising=False)
    else:
        monkeypatch.setenv("SIM_ADMIN_ENABLED", env)
    assert Settings.from_env().sim_admin_enabled is enabled


async def test_sim_admin_off_by_default(tmp_path):
    app = create_app(Settings(data_dir=tmp_path))
    try:
        async with _client(app, {}) as c:
            resp = await c.get("/sim/admin/status")
            assert resp.status_code == 404 and resp.json()["detail"] == "simulator admin API disabled"
            assert (await c.get("/health")).json()["simAdminEnabled"] is False
    finally:
        await app.state.runtime.shutdown()


@pytest.mark.parametrize(("mode", "sends_key"), [("SIMULATOR", True), ("PLAYGROUND", False), ("PRODUCTION", False)])
async def test_as4_client_sends_key_only_to_simulator(tmp_path, mode, sends_key):
    seen: list[httpx.Request] = []
    settings = Settings(data_dir=tmp_path, mode=mode, as4_endpoint_url="https://ap.example.invalid/msh", api_key=API_KEY,
                        as4_max_retries=0)
    client = As4Client(settings)
    client._client = lambda: httpx.AsyncClient(transport=httpx.MockTransport(lambda r: seen.append(r) or httpx.Response(400)))
    with pytest.raises(As4TransportError):
        await client.send(b"<x/>", "m1")
    assert (seen[0].headers.get("X-API-Key") == API_KEY) is sends_key
    assert sends_key or "x-api-key" not in seen[0].headers


def test_signature_known_answer_vector():
    secret, timestamp, body, expected = VECTOR
    assert security.signature(secret, timestamp, body) == expected


async def test_callback_is_signed(app):
    received: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        received.append(request)
        return httpx.Response(200)

    rt = app.state.runtime
    rt.settings.backend_url = "http://backend:8000"
    result = await callback.notify_backend(rt, SUB, transport=httpx.MockTransport(handler))
    req = received[0]
    ts = req.headers["X-Gateway-Timestamp"]
    mac = hmac.new(ACK_SECRET.encode(), ts.encode() + b"." + req.content, hashlib.sha256).hexdigest()
    assert req.headers["X-Gateway-Signature"] == f"sha256={mac}"
    assert abs(int(ts) - time.time()) < 60
    assert req.headers["content-type"] == "application/json" and json.loads(req.content)["submissionId"] == "s1"
    assert "x-api-key" not in req.headers
    assert result["result"] == "HTTP 200"


async def test_callback_not_sent_without_secret(app):
    received: list[httpx.Request] = []
    rt = app.state.runtime
    rt.settings.backend_url, rt.settings.ack_secret = "http://backend:8000", ""
    result = await callback.notify_backend(rt, SUB, transport=httpx.MockTransport(lambda r: received.append(r) or httpx.Response(200)))
    assert received == []
    assert result["attempts"] == 0 and "GATEWAY_ACK_SECRET" in result["result"]
