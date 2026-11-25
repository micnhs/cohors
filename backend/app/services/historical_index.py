"""Live AI Search index ``historical-signals`` (Foundry IQ / hosted azure_ai_search tool of the correlation agent),
kept current from Azure SQL by the backend.

Why push from the backend and not an AI Search indexer on SQL: Azure SQL is reachable only via Private Endpoint, so an
indexer would need a Shared Private Link (extra approval and cost, Search tier constraint) and still runs on a schedule
(>= 5 min). The push happens right after the commit of the business transaction (seconds), uses the same eligibility
rules as ``DbAgentTools.find_similar`` and the backend PII redaction, and needs no new network path; the app identity
already holds *Search Index Data Contributor*. A reconcile job (``python -m app.jobs.historical_index_sync``) repairs
drift (missed pushes, later eval marking or duplicate links) by comparing a content hash per document.

Document rules (one document per signal, id ``sig-<signal_id>``, ``docType = SIGNAL``):
* only signals that ``find_similar`` would consider: no evaluation data, no duplicates (``duplicate_of_signal_id``),
* pseudonymised text only (``agents.pii.redact``); no patient descriptors, no external references, no reporter data,
* facts only: device family, UDI-DI, lot, IMDRF codes, seriousness, market, event date. **No reporting decision, final
  category or case status**: reporting decisions reach an agent only as QA-approved precedents behind the
  anti-anchoring guard (stage 2). Medical agents get no hosted access (API contract Eval2 §6): they see similar
  signals only via ``find_similar_signals`` without seriousness/IMDRF code of other cases and without precedent source
  cases (``services.correlation_links``); the verifier gets no similar signals at all.
* the aggregated seed profiles (``hist-*``, ``docType = PROFILE``) from samples/knowledge stay untouched.
"""
from __future__ import annotations

import hashlib
import logging
import threading
import uuid
from datetime import datetime, timezone

from sqlalchemy import event, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import CaseSignal, DeviceMaster, Lot, Signal

log = logging.getLogger(__name__)

DOC_PREFIX = "sig-"
DOC_TYPE = "SIGNAL"
API_VERSION = "2024-07-01"
_PENDING = "historical_index_pending"
INLINE = False  # tests: push synchronously in after_commit instead of a daemon thread
_client = None
_lock = threading.Lock()


def enabled() -> bool:
    s = get_settings()
    return bool(s.historical_index_live_enabled and (s.search_endpoint or _client is not None))


def index_search_enabled() -> bool:
    return get_settings().find_similar_backend == "index" and enabled()


# ------------------------------------------------------------------------------------------------ documents
def signal_codes(sig: Signal) -> list[str]:
    """IMDRF codes exactly as ``find_similar`` compares them."""
    return sorted({sig.imdrf_code} if sig.imdrf_code else set((sig.extracted_fields or {}).get("imdrf_codes") or []))


def eligible(sig: Signal | None) -> bool:
    return sig is not None and sig.duplicate_of_signal_id is None and not sig.is_eval_data


def _iso(d) -> str | None:
    if d is None:
        return None
    if isinstance(d, datetime):
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).isoformat().replace("+00:00", "Z")
    return f"{d.isoformat()}T00:00:00Z"


def build_doc(db: Session, sig: Signal) -> dict:
    from ..agents.pii import redact

    dev = db.get(DeviceMaster, sig.device_id) if sig.device_id else None
    lot = db.get(Lot, sig.lot_id) if sig.lot_id else None
    case_id = db.scalar(select(CaseSignal.case_id).where(CaseSignal.signal_id == sig.signal_id))
    title = redact(sig.title)[0] or ""
    content = (redact(sig.narrative)[0] or "")[:6000]
    doc = {
        "id": f"{DOC_PREFIX}{sig.signal_id}", "docType": DOC_TYPE, "signalId": str(sig.signal_id),
        "title": title[:300], "content": content, "source": sig.source, "url": None, "language": None,
        "markets": [sig.jurisdiction] if sig.jurisdiction else [], "market": sig.jurisdiction,
        "caseId": str(case_id) if case_id else None,
        "deviceFamily": dev.device_family if dev else None, "udiDi": dev.udi_di if dev else None,
        "lotId": str(sig.lot_id) if sig.lot_id else None, "lotNumber": lot.lot_number if lot else None,
        "imdrfCodes": signal_codes(sig),
        "seriousness": None if sig.is_serious is None else ("SERIOUS" if sig.is_serious else "NON_SERIOUS"),
        "eventDate": _iso(sig.event_date), "historical": bool(sig.is_historical),
        # deliberately empty (anchoring rule): reporting decisions only via QA-approved precedents
        "reportable": None, "reportType": None,
    }
    doc["contentHash"] = hashlib.sha256(repr(sorted(doc.items())).encode()).hexdigest()[:32]
    doc["lastUpdated"] = _iso(datetime.now(timezone.utc))
    return doc


def _embed(docs: list[dict]) -> None:
    """Document vectors (field ``contentVector``, text-embedding-3-large via the integrated vectorizer's deployment) so
    the hosted ``vector_semantic_hybrid`` queries also find live documents. Best effort: keyword/semantic still work."""
    s = get_settings()
    if not (docs and s.historical_index_embed and s.openai_endpoint):
        return
    try:
        import httpx
        from azure.identity import DefaultAzureCredential

        token = DefaultAzureCredential().get_token("https://cognitiveservices.azure.com/.default").token
        r = httpx.post(f"{s.openai_endpoint.rstrip('/')}/openai/deployments/{s.embedding_deployment}/embeddings"
                       "?api-version=2024-10-21", headers={"Authorization": f"Bearer {token}"}, timeout=30,
                       json={"input": [f"{d['title']}\n{d['content']}"[:8000] for d in docs]})
        r.raise_for_status()
        for d, e in zip(docs, r.json()["data"]):
            d["contentVector"] = e["embedding"]
    except Exception as exc:  # noqa: BLE001
        log.warning("historical index: embeddings skipped (%s)", exc)


# ------------------------------------------------------------------------------------------------ search client
def _odata(v: str) -> str:
    return v.replace("'", "''")


def candidate_filter(family: str | None, lot_id: str | None, codes: list[str]) -> str | None:
    """OData filter that returns a superset of every signal ``find_similar`` can score >= 0.4.

    With a family the SQL query is restricted to that family, so the family filter is exact. Without a family a hit
    needs the same lot or the same IMDRF code (text similarity alone contributes at most 0.25)."""
    base = f"docType eq '{DOC_TYPE}'"
    if family:
        return f"{base} and deviceFamily eq '{_odata(family)}'"
    ors = []
    if lot_id:
        ors.append(f"lotId eq '{_odata(str(lot_id))}'")
    if codes:
        ors.append(f"imdrfCodes/any(c: search.in(c, '{_odata(','.join(sorted(codes)))}', ','))")
    return f"{base} and ({' or '.join(ors)})" if ors else None


class HttpSearchIndex:
    """Minimal REST client (Entra token of the app identity, Search Index Data Contributor)."""

    page = 1000

    def __init__(self, endpoint: str, index: str):
        self.endpoint, self.index = endpoint.rstrip("/"), index

    def _call(self, method: str, path: str, body: dict | None = None) -> dict:
        import httpx
        from azure.identity import DefaultAzureCredential

        token = DefaultAzureCredential().get_token("https://search.azure.com/.default").token
        r = httpx.request(method, f"{self.endpoint}/indexes/{self.index}{path}?api-version={API_VERSION}", json=body,
                          headers={"Authorization": f"Bearer {token}"}, timeout=30)
        r.raise_for_status()
        return r.json() if r.content else {}

    def upload(self, docs: list[dict]) -> None:
        for i in range(0, len(docs), 100):
            self._call("POST", "/docs/index", {"value": [{"@search.action": "mergeOrUpload", **d} for d in docs[i:i + 100]]})

    def delete(self, ids: list[str]) -> None:
        for i in range(0, len(ids), 500):
            self._call("POST", "/docs/index", {"value": [{"@search.action": "delete", "id": x} for x in ids[i:i + 500]]})

    def _all(self, flt: str, select_: str) -> list[dict]:
        out, skip = [], 0
        while True:
            res = self._call("POST", "/docs/search", {"search": "*", "filter": flt, "select": select_, "top": self.page,
                                                      "skip": skip, "orderby": "id"})
            batch = res.get("value") or []
            out += batch
            if len(batch) < self.page or skip + self.page > 100000:
                return out
            skip += self.page

    def signal_docs(self) -> dict[str, str | None]:
        return {d["id"]: d.get("contentHash") for d in self._all(f"docType eq '{DOC_TYPE}'", "id,contentHash")}

    def count_profiles(self) -> int:
        res = self._call("POST", "/docs/search", {"search": "*", "filter": f"docType ne '{DOC_TYPE}'", "top": 0, "count": True})
        return int(res.get("@odata.count") or 0)

    def candidates(self, flt: str) -> list[str]:
        return [d["signalId"] for d in self._all(flt, "signalId")]


def get_client():
    global _client
    with _lock:
        if _client is None:
            s = get_settings()
            _client = HttpSearchIndex(s.search_endpoint, s.search_historical_index)
        return _client


def set_client(client) -> None:
    """Test hook / reset."""
    global _client
    with _lock:
        _client = client


# ------------------------------------------------------------------------------------------------ sync
def sync(db: Session, signal_ids) -> dict:
    """Upsert eligible signals, delete the others (eval-marked, duplicate, removed)."""
    up, gone = [], []
    for sid in {str(i) for i in signal_ids if i}:
        sig = db.get(Signal, uuid.UUID(sid))
        (up.append(build_doc(db, sig)) if eligible(sig) else gone.append(f"{DOC_PREFIX}{sid}"))
    client = get_client()
    _embed(up)
    if up:
        client.upload(up)
    if gone:
        client.delete(gone)
    return {"upserted": len(up), "deleted": len(gone)}


def reconcile(db: Session, *, dry_run: bool = False) -> dict:
    """Full comparison SQL -> index by content hash. Seed profiles (docType PROFILE / no docType) are never touched."""
    client = get_client()
    expected = {}
    for sig in db.scalars(select(Signal).where(Signal.duplicate_of_signal_id.is_(None))):
        if eligible(sig):
            d = build_doc(db, sig)
            expected[d["id"]] = d
    indexed = client.signal_docs()
    stale = sorted(set(indexed) - set(expected))
    changed = [d for i, d in expected.items() if indexed.get(i) != d["contentHash"]]
    report = {"expected": len(expected), "indexed": len(indexed), "upsert": len(changed), "delete": len(stale),
              "profilesKept": client.count_profiles(), "dryRun": dry_run}
    if not dry_run:
        _embed(changed)
        if changed:
            client.upload(changed)
        if stale:
            client.delete(stale)
    return report


def candidates(family: str | None, lot_id: str | None, codes) -> list[str]:
    try:  # same canonical form as the documents (str(uuid))
        lot_id = str(uuid.UUID(str(lot_id))) if lot_id else None
    except ValueError:
        pass
    flt = candidate_filter(family, lot_id, sorted(set(codes or [])))
    return [] if flt is None else get_client().candidates(flt)


# ------------------------------------------------------------------------------------------------ transaction hooks
def schedule(db: Session, *signal_ids) -> None:
    """Queue signals for a push after the surrounding transaction commits (nothing is pushed on rollback)."""
    if enabled():
        db.info.setdefault(_PENDING, set()).update(str(i) for i in signal_ids if i)


def _push(ids: set[str]) -> None:
    from ..database import session_scope

    try:
        with session_scope() as s:
            res = sync(s, ids)
        log.info("historical index push: %s", res)
    except Exception as exc:  # noqa: BLE001 - best effort; reconcile job repairs
        log.warning("historical index push failed (%s); reconcile job will repair", exc)


@event.listens_for(Session, "after_commit")
def _after_commit(session: Session) -> None:
    ids = session.info.pop(_PENDING, None)
    if ids:
        if INLINE:
            _push(ids)
        else:
            threading.Thread(target=_push, args=(ids,), daemon=True, name="historical-index-push").start()


@event.listens_for(Session, "after_rollback")
def _after_rollback(session: Session) -> None:
    session.info.pop(_PENDING, None)
