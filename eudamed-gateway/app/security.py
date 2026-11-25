"""Machine-to-machine security between backend and gateway.

* Callers -> gateway: every ``/gateway`` route and the simulator MSH ``/sim/as4/msh`` require the header ``X-API-Key``
  (``GATEWAY_API_KEY``), compared in constant time. The backend sends it; in ``SIMULATOR`` mode the AS4 client and the
  simulator's Acknowledge delivery send it as well. In ``PLAYGROUND``/``PRODUCTION`` the AS4 client never sends it to
  the access point, and the access point must send it on ``/gateway/as4/inbound``.
* Gateway -> backend: callbacks carry ``X-Gateway-Timestamp`` (unix seconds) and ``X-Gateway-Signature: sha256=<hex>``,
  the HMAC-SHA256 with ``GATEWAY_ACK_SECRET`` over ``<timestamp>.<raw body>``; the backend checks it
  (``backend/app/gateway_auth.py``).
* The simulator admin API ``/sim/admin`` is called by the web app in the browser and has no key; it is therefore off
  by default and switched on only for demos (``SIM_ADMIN_ENABLED=true``, ``app/simulator/admin.py``).

Fail closed: without ``GATEWAY_API_KEY`` the protected routes answer 503, without ``GATEWAY_ACK_SECRET`` no callback is sent.
"""

from __future__ import annotations

import hashlib
import hmac
import time

from fastapi import HTTPException, Request, Security
from fastapi.security import APIKeyHeader

API_KEY_HEADER = "X-API-Key"
TIMESTAMP_HEADER = "X-Gateway-Timestamp"
SIGNATURE_HEADER = "X-Gateway-Signature"

_api_key_header = APIKeyHeader(name=API_KEY_HEADER, scheme_name="GatewayApiKey", auto_error=False,
                               description="Shared machine-to-machine key (GATEWAY_API_KEY) of the backend and the access point")


def require_api_key(request: Request, api_key: str | None = Security(_api_key_header)) -> None:
    expected = request.app.state.runtime.settings.api_key
    if not expected:
        raise HTTPException(503, "gateway API key not configured (GATEWAY_API_KEY)")
    if not api_key or not hmac.compare_digest(api_key.encode(), expected.encode()):
        raise HTTPException(401, "missing or invalid API key", headers={"WWW-Authenticate": "ApiKey"})


def api_key_header(settings) -> dict[str, str]:
    """Header for the gateway's own M2M calls (simulator legs); empty when no key is configured."""
    return {API_KEY_HEADER: settings.api_key} if settings.api_key else {}


def signature(secret: str, timestamp: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()


def signed_headers(secret: str, body: bytes, now: float | None = None) -> dict[str, str]:
    timestamp = str(int(time.time() if now is None else now))
    return {TIMESTAMP_HEADER: timestamp, SIGNATURE_HEADER: signature(secret, timestamp, body)}
