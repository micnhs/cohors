"""Polite HTTP client for public sources.

* identifying ``User-Agent`` (``CONNECTOR_USER_AGENT``),
* robots.txt honoured per host (``urllib.robotparser``; robots 4xx = allowed, 5xx/unreachable = disallowed),
* static deny list for hosts whose robots.txt forbids crawling (``mhra-gov.filecamp.com``: ``Disallow: /``) – such
  URLs are only linked, never fetched,
* minimum interval per host (rate limit, overridable per host, e.g. NCBI 3 req/s without key),
* injectable transport (``set_transport``) so tests replay recorded fixtures via ``httpx.MockTransport``.
"""
from __future__ import annotations

import logging
import threading
import time
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from .settings import connector_settings

log = logging.getLogger(__name__)

DENY_HOSTS = {"mhra-gov.filecamp.com": "robots.txt Disallow: / (MHRA filecamp) - link only"}
# APIs with documented rate limits / API terms: robots.txt does not apply to the documented API endpoints, the
# provider's usage policy does (documented in docs/connectors-fsn-eudamed-literature.md)
API_HOSTS = {"www.gov.uk", "eutils.ncbi.nlm.nih.gov", "www.ebi.ac.uk", "api.crossref.org", "clinicaltrials.gov",
             "api.fda.gov", "api.datalake.sante.service.ec.europa.eu", "tst-api.datalake.sante.service.ec.europa.eu"}

_transport: httpx.BaseTransport | None = None


def set_transport(transport: httpx.BaseTransport | None) -> None:
    """Tests: route every connector request through ``transport`` (e.g. ``httpx.MockTransport``)."""
    global _transport
    _transport = transport


class FetchDenied(RuntimeError):
    """Fetching the URL is not allowed (robots.txt / terms)."""


class PoliteClient:
    def __init__(self, min_interval: float | None = None, host_intervals: dict[str, float] | None = None):
        s = connector_settings()
        self.settings = s
        self.min_interval = s.min_interval_seconds if min_interval is None else min_interval
        self.host_intervals = host_intervals or {}
        self._last: dict[str, float] = {}
        self._robots: dict[str, RobotFileParser | None] = {}
        self._lock = threading.Lock()
        self.requests = 0
        self.client = httpx.Client(transport=_transport, timeout=s.timeout_seconds, follow_redirects=True,
                                   headers={"User-Agent": s.user_agent, "Accept-Language": "de,en;q=0.8,fr;q=0.5"})

    def close(self) -> None:
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # ---------------------------------------------------------------- robots / rate limit
    def _robots_for(self, scheme: str, host: str) -> RobotFileParser | None:
        key = f"{scheme}://{host}"
        if key not in self._robots:
            rp = RobotFileParser()
            try:
                r = self.client.get(f"{key}/robots.txt")
                self.requests += 1
                if r.status_code >= 500:
                    rp.disallow_all = True
                elif r.status_code >= 400:
                    rp.allow_all = True
                else:
                    rp.parse(r.text.splitlines())
            except httpx.HTTPError:
                rp.disallow_all = True
            self._robots[key] = rp
        return self._robots[key]

    def allowed(self, url: str) -> tuple[bool, str | None]:
        parts = urlsplit(url)
        host = parts.hostname or ""
        if host in DENY_HOSTS:
            return False, DENY_HOSTS[host]
        if not self.settings.respect_robots or host in API_HOSTS:
            return True, None
        rp = self._robots_for(parts.scheme, host)
        if rp is not None and not rp.can_fetch(self.settings.user_agent, url):
            return False, f"robots.txt disallows {parts.path}"
        return True, None

    def _wait(self, host: str) -> None:
        interval = self.host_intervals.get(host, self.min_interval)
        with self._lock:
            delta = time.monotonic() - self._last.get(host, 0.0)
            if delta < interval and _transport is None:
                time.sleep(interval - delta)
            self._last[host] = time.monotonic()

    # ---------------------------------------------------------------- requests
    def get(self, url: str, params: dict | None = None, accept: str | None = None) -> httpx.Response:
        ok, reason = self.allowed(url)
        if not ok:
            raise FetchDenied(f"{url}: {reason}")
        host = urlsplit(url).hostname or ""
        self._wait(host)
        headers = {"Accept": accept} if accept else None
        for attempt in range(3):
            r = self.client.get(url, params=params, headers=headers)
            self.requests += 1
            if r.status_code in (429, 503) and attempt < 2:
                retry = r.headers.get("Retry-After", "")
                time.sleep(min(float(retry) if retry.isdigit() else 2.0 * (attempt + 1), 30.0) if _transport is None else 0)
                continue
            return r
        return r
