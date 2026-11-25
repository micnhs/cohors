"""Authenticity of EUDAMED gateway callbacks (machine to machine, independent of AUTH_MODE).

The gateway signs every callback with ``X-Gateway-Signature: sha256=<hex>``, the HMAC-SHA256 with the shared secret
``GATEWAY_ACK_SECRET`` over ``<X-Gateway-Timestamp>.<raw body>`` (``eudamed-gateway/app/security.py``). A callback is
accepted only if the signature matches (constant-time comparison) and the timestamp (unix seconds) lies within
``GATEWAY_ACK_MAX_SKEW_SECONDS`` (default 300). Fail closed: without a configured secret every callback gets 503.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import time
from typing import Annotated

from fastapi import Header, Request

from .config import get_settings
from .errors import ApiError

log = logging.getLogger(__name__)

TIMESTAMP_HEADER = "X-Gateway-Timestamp"
SIGNATURE_HEADER = "X-Gateway-Signature"


def signature(secret: str, timestamp: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()


def _reject(detail: str) -> ApiError:
    log.warning("gateway callback rejected: %s", detail)
    return ApiError(401, detail, detail_de="Gateway-Callback abgewiesen: Signatur fehlt oder ist ungültig.",
                    code="GATEWAY_SIGNATURE_INVALID")


async def verify_gateway_signature(
        request: Request,
        timestamp: Annotated[str | None, Header(alias=TIMESTAMP_HEADER, description="Unix seconds of the signature")] = None,
        sig: Annotated[str | None, Header(alias=SIGNATURE_HEADER,
                                          description="sha256=<hex HMAC-SHA256 over '<timestamp>.<raw body>'>")] = None,
) -> None:
    s = get_settings()
    if not s.gateway_ack_secret:
        log.error("GATEWAY_ACK_SECRET not set - gateway callbacks are rejected (fail closed)")
        raise ApiError(503, "gateway callback secret not configured (GATEWAY_ACK_SECRET)",
                       detail_de="Gateway-Callbacks sind nicht konfiguriert (GATEWAY_ACK_SECRET fehlt).",
                       code="GATEWAY_SIGNATURE_NOT_CONFIGURED")
    if not timestamp or not sig:
        raise _reject("missing gateway signature")
    if not (timestamp.isascii() and timestamp.isdigit() and len(timestamp) <= 12) \
            or abs(time.time() - int(timestamp)) > s.gateway_ack_max_skew_seconds:
        raise _reject("gateway signature timestamp outside tolerance")
    if not hmac.compare_digest(sig.encode(), signature(s.gateway_ack_secret, timestamp, await request.body()).encode()):
        raise _reject("invalid gateway signature")
