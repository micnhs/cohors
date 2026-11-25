"""Backend callback: POST {BACKEND_URL}/api/integration/eudamed/ack (the backend can also poll GET /gateway/submissions/{id}).

Every attempt is signed (``X-Gateway-Timestamp`` / ``X-Gateway-Signature``, app/security.py); without ``GATEWAY_ACK_SECRET``
nothing is sent (fail closed) and the result says so."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, datetime
from typing import Any

import httpx

from .security import signed_headers

log = logging.getLogger(__name__)
CALLBACK_PATH = "/api/integration/eudamed/ack"


def callback_body(sub: dict[str, Any]) -> dict[str, Any]:
    return {
        "submissionId": sub["submissionId"],
        "messageId": sub["messageId"],
        "attempt": sub.get("attempt") or 1,
        "previousSubmissionId": sub.get("previousSubmissionId"),
        "correlationId": sub.get("correlationId"),
        "reportType": sub["reportType"],
        "jurisdiction": sub["jurisdiction"],
        "channel": sub["channel"],
        "status": sub["status"],
        "ackCode": sub.get("ackCode"),
        "eudamedReference": sub.get("eudamedReference"),
        "processingReport": sub.get("processingReport"),
        "error": sub.get("error"),
        "evidence": [{k: e.get(k) for k in ("type", "name", "uri", "sha256", "messageId")} for e in sub.get("evidence", [])],
        "traceId": sub.get("traceId"),
        "acknowledgedAt": sub.get("acknowledgedAt"),
    }


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


async def notify_backend(rt, sub: dict[str, Any], transport: httpx.AsyncBaseTransport | None = None) -> dict[str, Any] | None:
    base = rt.settings.backend_url
    if not base:
        return None
    url = base.rstrip("/") + CALLBACK_PATH
    secret = rt.settings.ack_secret
    if not secret:
        log.error("backend callback for %s not sent: GATEWAY_ACK_SECRET not configured", sub["submissionId"])
        return {"url": url, "result": "not sent: GATEWAY_ACK_SECRET not configured", "attempts": 0, "at": _now()}
    body = json.dumps(callback_body(sub), ensure_ascii=False, separators=(",", ":")).encode()
    attempts, last = 0, None
    async with httpx.AsyncClient(timeout=10, transport=transport) as client:
        for attempts in range(1, max(1, rt.settings.callback_retries) + 1):
            try:
                headers = {"Content-Type": "application/json", **signed_headers(secret, body)}
                resp = await client.post(url, content=body, headers=headers)
                last = f"HTTP {resp.status_code}"
                if resp.status_code < 300:
                    break
            except httpx.HTTPError as exc:
                last = f"{exc.__class__.__name__}: {exc}"
            log.warning("backend callback for %s failed (attempt %d): %s", sub["submissionId"], attempts, last)
            await asyncio.sleep(0.5 * attempts)
    return {"url": url, "result": last, "attempts": attempts, "at": _now()}
