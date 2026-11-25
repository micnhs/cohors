"""Machine-to-machine security towards the EUDAMED gateway: signed callbacks (HMAC, fail closed, independent of
AUTH_MODE) and the X-API-Key the backend sends on its own calls to the gateway."""
from __future__ import annotations

import json
import time
from types import SimpleNamespace

import httpx
import pytest

from conftest import ACK_SECRET, GATEWAY_KEY, as_user, post_ack

# Known-answer vector of the callback signature; identical in eudamed-gateway/tests/test_auth.py and its README.
VECTOR = ("test-ack-secret", "1764000000", b'{"submissionId":"s1","status":"ACKNOWLEDGED"}',
          "sha256=682d66d1f9650f10076c37a048388b1d0b584b8c1dd957cbd1cd95be71e53155")
ACK = "/api/integration/eudamed/ack"
UNKNOWN = {"submissionId": "nope", "status": "ACKNOWLEDGED"}
RAW = json.dumps(UNKNOWN).encode()


def _signed(body: bytes, *, secret: str = ACK_SECRET, ts: str | None = None) -> dict:
    from app.gateway_auth import signature

    ts = str(int(time.time())) if ts is None else ts
    return {"Content-Type": "application/json", "X-Gateway-Timestamp": ts, "X-Gateway-Signature": signature(secret, ts, body)}


@pytest.fixture
def frozen_now(monkeypatch) -> int:
    """Stops the clock of the signature check on a whole second, so the window edges are exact. With a running clock, a
    second boundary crossed between int(time.time()) in the test and the check would shift them by one second."""
    from app import gateway_auth

    now = int(time.time())
    monkeypatch.setattr(gateway_auth, "time", SimpleNamespace(time=lambda: float(now)))
    return now


def test_signature_known_answer_vector():
    from app.gateway_auth import signature

    secret, timestamp, body, expected = VECTOR
    assert signature(secret, timestamp, body) == expected


def test_valid_signature_reaches_the_handler(client, frozen_now):
    assert post_ack(client, UNKNOWN).status_code == 404  # unknown submission: the signature check passed
    for ts in (frozen_now - 300, frozen_now + 300):  # the window includes its edges
        assert post_ack(client, UNKNOWN, timestamp=ts).status_code == 404, ts


def test_unsigned_callback_rejected_even_in_demo_mode(client):
    from app.config import get_settings

    assert get_settings().auth_mode == "demo"
    for headers in ({}, as_user("admin"), {"X-Gateway-Timestamp": str(int(time.time()))},
                    {"X-Gateway-Signature": "sha256=" + "0" * 64}):
        r = client.post(ACK, json=UNKNOWN, headers=headers)
        assert r.status_code == 401, (headers, r.text)
        assert r.json()["code"] == "GATEWAY_SIGNATURE_INVALID"


@pytest.mark.parametrize("case", ["wrong-secret", "tampered-body", "stale", "future", "non-numeric", "no-prefix"])
def test_invalid_signature_rejected(client, frozen_now, case):
    now = frozen_now
    content, headers = RAW, _signed(RAW, ts=str(now))
    if case == "wrong-secret":
        headers = _signed(RAW, secret="wrong-secret", ts=str(now))
    elif case == "tampered-body":
        content = json.dumps({**UNKNOWN, "status": "FAILED"}).encode()
    elif case == "stale":
        headers = _signed(RAW, ts=str(now - 301))
    elif case == "future":
        headers = _signed(RAW, ts=str(now + 301))
    elif case == "non-numeric":
        headers = _signed(RAW, ts=f"{now}.0")
    elif case == "no-prefix":
        headers = {**headers, "X-Gateway-Signature": headers["X-Gateway-Signature"].removeprefix("sha256=")}
    r = client.post(ACK, content=content, headers={**headers, **as_user("admin")})
    assert r.status_code == 401, r.text
    assert r.json()["code"] == "GATEWAY_SIGNATURE_INVALID"


def test_missing_or_blank_secret_fails_closed(client, monkeypatch):
    from app import config

    monkeypatch.setenv("GATEWAY_ACK_SECRET", "   ")
    assert config.Settings().gateway_ack_secret == ""
    monkeypatch.setattr(config.get_settings(), "gateway_ack_secret", "")
    for secret in (ACK_SECRET, ""):
        r = post_ack(client, UNKNOWN, secret=secret)
        assert r.status_code == 503, r.text
        assert r.json()["code"] == "GATEWAY_SIGNATURE_NOT_CONFIGURED"


def test_gateway_client_sends_api_key(monkeypatch):
    from app import config
    from app.services import gateway

    monkeypatch.setattr(config, "_settings", None)
    seen: list[httpx.Request] = []
    gateway.set_transport(httpx.MockTransport(lambda req: seen.append(req) or httpx.Response(200, json={"status": "QUEUED"})))
    try:
        gateway.status("s1")
    finally:
        gateway.set_transport(None)
    assert seen[0].headers["X-API-Key"] == GATEWAY_KEY


def test_gateway_client_without_key_fails_closed(monkeypatch):
    from app import config
    from app.services import gateway

    monkeypatch.setenv("GATEWAY_API_KEY", "")
    monkeypatch.setattr(config, "_settings", None)
    seen: list[httpx.Request] = []
    gateway.set_transport(httpx.MockTransport(lambda req: seen.append(req) or httpx.Response(200, json={})))
    try:
        with pytest.raises(gateway.GatewayError, match="GATEWAY_API_KEY"):
            gateway.status("s1")
    finally:
        gateway.set_transport(None)
    assert seen == []
