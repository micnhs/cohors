"""AS4 sending client: posts ebMS3 envelopes to the access point (Domibus backend endpoint or simulator MSH).

* Idempotency: an envelope is built once per messageID; retries resend the *identical* bytes so the
  receiving MSH detects duplicates (ebMS3 duplicate elimination).
* Retries with exponential backoff on transport errors, timeouts and HTTP 5xx/429.
* ebMS Error signals (HTTP 4xx) are business/transport rejections and are **not** retried.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

import httpx

from ..config import Settings
from ..security import api_key_header
from .envelope import As4Message, EnvelopeError, parse_envelope

log = logging.getLogger(__name__)
SIM_MSH_PATH = "/sim/as4/msh"
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class As4TransportError(RuntimeError):
    def __init__(self, message: str, attempts: int):
        super().__init__(message)
        self.attempts = attempts


@dataclass
class As4Result:
    response: As4Message
    raw: bytes
    attempts: int
    http_status: int


class As4Client:
    def __init__(self, settings: Settings, asgi_app: Any | None = None):
        self.settings = settings
        self.asgi_app = asgi_app

    @property
    def endpoint(self) -> str:
        if self.settings.as4_endpoint_url:
            return self.settings.as4_endpoint_url
        if self.settings.simulator:
            return f"http://gateway.internal{SIM_MSH_PATH}"
        raise As4TransportError(
            f"EUDAMED_AS4_ENDPOINT must be configured in {self.settings.mode} mode (Domibus access point)", attempts=0
        )

    def _client(self) -> httpx.AsyncClient:
        if not self.settings.as4_endpoint_url and self.settings.simulator and self.asgi_app is not None:
            return httpx.AsyncClient(transport=httpx.ASGITransport(app=self.asgi_app), timeout=None)
        return httpx.AsyncClient(timeout=self.settings.as4_timeout_seconds)

    async def send(self, envelope: bytes, message_id: str) -> As4Result:
        endpoint = self.endpoint
        headers = {"Content-Type": 'application/soap+xml; charset=UTF-8', "X-AS4-MessageId": message_id}
        if self.settings.simulator:
            # The simulator MSH requires the gateway key; a real access point (PLAYGROUND, PRODUCTION) never receives it.
            headers.update(api_key_header(self.settings))
        attempts = 0
        last_error = "unknown"
        max_attempts = max(1, self.settings.as4_max_retries + 1)
        async with self._client() as client:
            while attempts < max_attempts:
                attempts += 1
                try:
                    # wait_for enforces the timeout also for in-process (ASGI) transport
                    resp = await asyncio.wait_for(
                        client.post(endpoint, content=envelope, headers=headers),
                        timeout=self.settings.as4_timeout_seconds,
                    )
                except (TimeoutError, asyncio.TimeoutError):
                    last_error = f"timeout after {self.settings.as4_timeout_seconds}s"
                except httpx.HTTPError as exc:
                    last_error = f"transport error: {exc.__class__.__name__}: {exc}"
                else:
                    if resp.status_code in RETRYABLE_STATUS:
                        last_error = f"HTTP {resp.status_code}"
                    else:
                        try:
                            parsed = parse_envelope(resp.content)
                        except EnvelopeError as exc:
                            raise As4TransportError(f"invalid AS4 response (HTTP {resp.status_code}): {exc}", attempts) from exc
                        return As4Result(response=parsed, raw=resp.content, attempts=attempts, http_status=resp.status_code)
                log.warning("AS4 send of %s failed (attempt %d/%d): %s", message_id, attempts, max_attempts, last_error)
                if attempts < max_attempts:
                    await asyncio.sleep(self.settings.as4_backoff_seconds * (2 ** (attempts - 1)))
        raise As4TransportError(f"AS4 delivery failed after {attempts} attempts: {last_error}", attempts)
