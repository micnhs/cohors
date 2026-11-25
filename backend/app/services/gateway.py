"""HTTP client for the EUDAMED gateway (contract 11.2). Trace context is propagated (W3C traceparent); every call
authenticates with the shared key GATEWAY_API_KEY in the header ``X-API-Key``."""
from __future__ import annotations

from typing import Any

import httpx

from ..config import get_settings
from ..observability import propagation_headers

API_KEY_HEADER = "X-API-Key"
_transport: httpx.BaseTransport | None = None


class GatewayError(Exception):
    def __init__(self, message: str, status_code: int = 502, body: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.body = body


def set_transport(transport: httpx.BaseTransport | None) -> None:
    """Test hook – e.g. ``httpx.MockTransport`` to stub the gateway."""
    global _transport
    _transport = transport


def _client() -> httpx.Client:
    s = get_settings()
    if not s.gateway_api_key:  # fail closed: the gateway rejects calls without X-API-Key anyway
        raise GatewayError("gateway API key not configured (GATEWAY_API_KEY)")
    return httpx.Client(base_url=s.gateway_url.rstrip("/"), timeout=20, transport=_transport,
                        headers={**propagation_headers(), API_KEY_HEADER: s.gateway_api_key})


def _call(method: str, path: str, **kw) -> dict:
    try:
        with _client() as c:
            r = c.request(method, path, **kw)
    except httpx.HTTPError as exc:
        raise GatewayError(f"gateway unreachable: {exc.__class__.__name__}: {exc}") from exc
    try:
        body = r.json()
    except ValueError:
        body = {"raw": r.text[:2000]}
    if r.status_code >= 400:
        msg = body.get("message") or body.get("detail") or body.get("error") if isinstance(body, dict) else None
        details = body.get("details") if isinstance(body, dict) else None
        if isinstance(details, dict) and details.get("errors"):
            msg = f"{msg}: " + "; ".join(str(e) for e in details["errors"])
        raise GatewayError(f"gateway HTTP {r.status_code}: {msg or body}", 422 if r.status_code in (400, 409, 422) else 502, body)
    return body


def submit(report_type: str, jurisdiction: str, channel: str, payload: dict, correlation_id: str) -> dict:
    return _call("POST", "/gateway/submissions", json={"reportType": report_type, "jurisdiction": jurisdiction,
                                                         "channel": channel, "payload": payload, "correlationId": correlation_id})


def status(submission_id: str) -> dict:
    return _call("GET", f"/gateway/submissions/{submission_id}")


def masterdata_pull(entity: str, criteria: dict | None = None, correlation_id: str | None = None) -> dict:
    return _call("POST", "/gateway/masterdata/pull", json={"entity": entity, "criteria": criteria or {}, "allPages": True,
                                                            "pageSize": 100, "correlationId": correlation_id})
