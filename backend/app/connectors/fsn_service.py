"""FSN fetch run: list -> enrich -> fetch original -> normalise -> match -> dedup -> route -> ledger.

Routing
  OWN_PRODUCT        -> signal (source AUTHORITY) into the regular vigilance/FSCA pipeline, notice FORWARDED
  COMPETITOR_SIMILAR -> notice TRANSFER_REVIEW, review_category NOT_AN_INCIDENT (transferability review task)
  IRRELEVANT         -> notice FILTERED (kept + logged, hidden from the default inbox filter)
  duplicate of a notice of another authority (same manufacturer + device, +-90 days) -> DUPLICATE, linked
"""
from __future__ import annotations

import logging
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..extraction import extract_document
from ..models import utcnow
from . import matching
from .fsn_adapters import ADAPTERS
from .fsn_normalize import clean_html, normalize
from .http import FetchDenied, PoliteClient
from .models import FsnNotice
from .runs import finish_run, get_cursor, set_cursor, start_run
from .settings import connector_settings
from .storage import store_raw

log = logging.getLogger(__name__)

REVIEW_OUTCOMES = {"NOT_TRANSFERABLE", "TRANSFERABLE_ACTION", "TRANSFERABLE_NO_ACTION", "NOT_RELEVANT", "ESCALATED"}


def run_fsn(db: Session, authorities: list[str] | None = None, *, trigger: str = "SCHEDULE", actor: str = "system",
            today: date | None = None) -> list[dict]:
    s = connector_settings()
    today = today or date.today()
    results = []
    cat = matching.OwnCatalogue.load(db)
    with PoliteClient() as client:
        for auth in [a.upper() for a in (authorities or s.fsn_authorities)]:
            adapter_cls = ADAPTERS.get(auth)
            if not adapter_cls:
                continue
            results.append(_run_authority(db, adapter_cls(), client, cat, trigger, actor, today, s.fsn_max_items,
                                          today - timedelta(days=s.fsn_initial_lookback_days)))
    return results


def _run_authority(db, adapter, client, cat, trigger, actor, today, max_items, since) -> dict:
    key = f"FSN:{adapter.authority}"
    cursor = get_cursor(db, key)
    run = start_run(db, "FSN", adapter.authority, trigger, actor, cursor)
    stats = {"listed": 0, "new": 0, "existing": 0, "OWN_PRODUCT": 0, "COMPETITOR_SIMILAR": 0, "IRRELEVANT": 0,
             "duplicates": 0, "forwarded": 0, "errors": 0, "documents": 0, "requests": 0}
    errors: list[str] = []
    req0 = client.requests
    try:
        entries, new_cursor = adapter.list_entries(client, cursor, since, today)
    except Exception as exc:  # noqa: BLE001
        log.exception("FSN listing %s failed", adapter.authority)
        stats["requests"] = client.requests - req0
        finish_run(db, run, "FAILED", stats, f"{type(exc).__name__}: {exc}", cursor, actor)
        db.commit()
        return {"authority": adapter.authority, "status": "FAILED", "stats": stats, "error": str(exc), "runId": str(run.run_id)}
    stats["listed"] = len(entries)
    for entry in entries[:max_items]:
        if db.scalar(select(FsnNotice.fsn_id).where(FsnNotice.authority == adapter.authority,
                                                    FsnNotice.authority_ref == entry["authority_ref"][:120])):
            stats["existing"] += 1
            continue
        try:
            with db.begin_nested():
                notice = process_entry(db, adapter, client, cat, entry, run.run_id, actor)
            stats["new"] += 1
            stats[notice.match_class] += 1
            stats["duplicates"] += notice.status == "DUPLICATE"
            stats["forwarded"] += notice.status == "FORWARDED"
            stats["documents"] += bool(notice.document_url and notice.content_type == "application/pdf")
        except Exception as exc:  # noqa: BLE001
            log.exception("FSN entry %s failed", entry.get("authority_ref"))
            stats["errors"] += 1
            errors.append(f"{entry.get('authority_ref')}: {type(exc).__name__}: {exc}")
    stats["requests"] = client.requests - req0
    status = "OK" if not errors else ("PARTIAL" if stats["new"] else "FAILED")
    if len(entries) > max_items:
        status, errors = "PARTIAL", errors + [f"{len(entries) - max_items} Einträge über FSN_MAX_ITEMS_PER_RUN – nächster Lauf"]
    advance = status == "OK"  # re-runs are idempotent (authority, ref) – only advance the cursor on a clean run
    if advance and new_cursor:
        set_cursor(db, f"FSN:{adapter.authority}", new_cursor)
    finish_run(db, run, status, stats, "\n".join(errors) or None, new_cursor if advance else cursor, actor)
    db.commit()
    return {"authority": adapter.authority, "status": status, "stats": stats, "error": "\n".join(errors) or None,
            "runId": str(run.run_id)}


def process_entry(db: Session, adapter, client: PoliteClient, cat: matching.OwnCatalogue, entry: dict, run_id,
                  actor: str = "system") -> FsnNotice:
    entry = adapter.enrich(client, entry)
    pre = matching.classify(cat, manufacturer=entry.get("manufacturer"), device_name=entry.get("device_name"),
                            title=entry.get("title"), device_type=entry.get("device_type"), models=entry.get("models"))
    text, raw_ref, ctype, sha, doc_note = None, None, None, None, None
    doc = None
    if pre["match_class"] != "IRRELEVANT" or entry.get("authority") == "BFARM" and "implantat" in (entry.get("device_type") or "").lower():
        try:
            doc = adapter.fetch_document(client, entry)
        except FetchDenied as exc:
            doc_note = str(exc)
    if doc:
        name, ctype, raw = doc
        raw_ref, sha = store_raw(name, raw, f"fsn-{adapter.authority.lower()}")
        ext = extract_document(name, ctype, raw, "AUTHORITY_FSN")
        text = ext.text
    else:
        snippet = entry.get("raw_snippet") or f"<p>{entry.get('title')}</p>"
        page = (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{adapter.authority} {entry['authority_ref']}</title>"
                f"</head><body>{snippet}<p>Quelle: <a href=\"{entry['url']}\">{entry['url']}</a></p></body></html>")
        raw_ref, sha = store_raw(f"{adapter.authority.lower()}-notice.html", page.encode("utf-8"), f"fsn-{adapter.authority.lower()}")
        ctype = "text/html"
        text = clean_html(snippet)
    if entry.get("summary") and entry["summary"] not in (text or ""):
        text = f"{entry['summary']}\n{text or ''}"
    norm = normalize(entry, text)
    m = matching.classify(cat, manufacturer=entry.get("manufacturer"), device_name=entry.get("device_name"),
                          title=entry.get("title"), device_type=entry.get("device_type"), text=text,
                          udi_dis=norm["udi_dis"], lots=norm["lots"], models=norm["models"],
                          implantable=norm["implantable"])
    notice = FsnNotice(
        authority=adapter.authority, country=adapter.country, authority_ref=entry["authority_ref"][:120],
        title=(entry.get("title") or "")[:500], manufacturer=(entry.get("manufacturer") or None) and entry["manufacturer"][:200],
        device_name=(entry.get("device_name") or "")[:300] or None, device_type=(entry.get("device_type") or None) and entry["device_type"][:200],
        models=norm["models"], lots=norm["lots"], udi_dis=norm["udi_dis"], action_type=norm["action_type"],
        problem=norm["problem"], risk=norm["risk"], implantable=norm["implantable"],
        implanted_devices_affected=norm["implanted_devices_affected"], required_actions=norm["required_actions"],
        response_deadline=norm["response_deadline"], published_at=entry.get("published"), url=entry["url"][:1000],
        document_url=(entry.get("document_url") or entry.get("letter_url") or None),
        raw_document_ref=raw_ref, content_type=ctype, raw_sha256=sha, text=(text or "")[:200000],
        extraction={**norm["extraction"], "document_note": doc_note or entry.get("note"),
                    "manufacturer_ref": entry.get("manufacturer_ref"), "fsn_date": str(entry.get("fsn_date") or "") or None,
                    "listing_url": entry.get("listing_url")},
        match_class=m["match_class"], match_details={"reasons": m["reasons"], "score": m["score"], "prematch": pre["match_class"]},
        matched_device_id=m["device_id"], device_family=m["device_family"],
        dedup_key=matching.dedup_key(entry.get("manufacturer"), entry.get("device_name")), run_id=run_id)
    db.add(notice)
    db.flush()
    original = _find_duplicate(db, notice)
    if original and original.match_class != "IRRELEVANT" and notice.match_class == "IRRELEVANT":
        # the same FSN from another authority inherits the classification of the first (richer) record
        m["reasons"] = list(m["reasons"]) + [f"Klassifikation übernommen von {original.authority} {original.authority_ref}"]
        notice.match_class, notice.device_family = original.match_class, original.device_family
        notice.matched_device_id = original.matched_device_id
        notice.match_details = {**(notice.match_details or {}), "inherited_from": str(original.fsn_id), "reasons": m["reasons"]}
    audit.record(db, "FSN_NOTICE_RECEIVED", "fsn_notice", notice.fsn_id, actor=actor, actor_type="SYSTEM",
                 payload={"authority": notice.authority, "authority_ref": notice.authority_ref, "url": notice.url,
                          "match_class": notice.match_class, "reasons": m["reasons"], "raw_sha256": sha,
                          "raw_document_ref": raw_ref, "action_type": notice.action_type,
                          "duplicate_of": str(original.fsn_id) if original else None})
    if original:
        notice.duplicate_of_fsn_id = original.fsn_id
        notice.signal_id = original.signal_id
        notice.status = "DUPLICATE"
        audit.record(db, "FSN_DUPLICATE_LINKED", "fsn_notice", notice.fsn_id, actor=actor, actor_type="SYSTEM",
                     to_status="DUPLICATE", payload={"duplicate_of": str(original.fsn_id), "original_authority": original.authority,
                                                     "original_ref": original.authority_ref, "dedup_key": notice.dedup_key})
        return notice
    if notice.match_class == "OWN_PRODUCT":
        forward_to_vigilance(db, notice, actor=actor)
    elif notice.match_class == "COMPETITOR_SIMILAR":
        notice.status, notice.review_category = "TRANSFER_REVIEW", "NOT_AN_INCIDENT"
        audit.record(db, "FSN_TRANSFER_REVIEW_OPENED", "fsn_notice", notice.fsn_id, actor=actor, actor_type="SYSTEM",
                     to_status="TRANSFER_REVIEW", payload={"device_family": notice.device_family,
                                                           "review_category": "NOT_AN_INCIDENT"})
    else:
        notice.status = "FILTERED"
    return notice


def _find_duplicate(db: Session, notice: FsnNotice) -> FsnNotice | None:
    if not notice.dedup_key:
        return None
    q = select(FsnNotice).where(FsnNotice.dedup_key == notice.dedup_key, FsnNotice.authority != notice.authority,
                                FsnNotice.fsn_id != notice.fsn_id, FsnNotice.duplicate_of_fsn_id.is_(None))
    for cand in db.scalars(q.order_by(FsnNotice.created_at)):
        if notice.published_at and cand.published_at and abs((notice.published_at - cand.published_at).days) > 90:
            continue
        return cand
    return None


def forward_to_vigilance(db: Session, notice: FsnNotice, *, actor: str = "system", actor_role: str | None = None) -> None:
    from ..services.pipeline import ingest_signal

    lot = (notice.lots or [None])[0]
    narrative = "\n".join(x for x in (
        f"Field Safety Notice {notice.authority} {notice.authority_ref} ({notice.published_at or ''}): {notice.title}",
        f"Maßnahme: {notice.action_type}", f"Problem: {notice.problem}" if notice.problem else None,
        f"Risiko: {notice.risk}" if notice.risk else None,
        f"Erforderliche Maßnahmen: {notice.required_actions}" if notice.required_actions else None,
        f"Antwortfrist: {notice.response_deadline}" if notice.response_deadline else None, f"Quelle: {notice.url}") if x)
    sig, _ = ingest_signal(db, {
        "source": "AUTHORITY", "title": f"FSN {notice.authority}: {notice.device_name or notice.title}"[:300],
        "narrative": narrative, "document_text": (notice.text or "")[:30000],
        "device": {"trade_name": notice.device_name, "udi_di": (notice.udi_dis or [None])[0], "lot_number": lot},
        "country": notice.country, "jurisdiction": {"GB": "GB", "IE": "IE"}.get(notice.country or "", "EU"),
        "event_date": notice.published_at.isoformat() if notice.published_at else None,
        "reporter_type": f"Behörde ({notice.authority})", "external_ref": f"FSN:{notice.authority}:{notice.authority_ref}"[:100],
        "raw_document_ref": notice.raw_document_ref, "content_type": notice.content_type, "raw_sha256": notice.raw_sha256,
        "extraction": {"method": "llm", "document_kind": "pdf_text" if notice.content_type == "application/pdf" else "text",
                       "reason": "FSN-Abruf: Dokument der Behörde"}}, actor=actor, actor_role=actor_role)
    notice.signal_id, notice.status = sig.signal_id, "FORWARDED"
    audit.record(db, "FSN_FORWARDED_TO_VIGILANCE", "fsn_notice", notice.fsn_id, actor=actor,
                 actor_type="USER" if actor_role else "SYSTEM", actor_role=actor_role, to_status="FORWARDED",
                 payload={"signal_id": str(sig.signal_id), "match_reasons": (notice.match_details or {}).get("reasons")})


def review(db: Session, notice: FsnNotice, *, outcome: str, comment: str | None, actor: str, actor_role: str | None,
           match_class: str | None = None) -> FsnNotice:
    """Reviewer decision: transferability outcome, re-classification or forwarding to vigilance."""
    before = notice.status
    if match_class and match_class != notice.match_class:
        audit.record(db, "FSN_RECLASSIFIED", "fsn_notice", notice.fsn_id, actor=actor, actor_type="USER", actor_role=actor_role,
                     payload={"from": notice.match_class, "to": match_class}, justification=comment)
        notice.match_class = match_class
    if outcome == "FORWARD":
        if notice.signal_id:
            raise ValueError("FSN ist bereits als Signal weitergeleitet")
        forward_to_vigilance(db, notice, actor=actor, actor_role=actor_role)
    elif outcome in REVIEW_OUTCOMES:
        notice.status = "REVIEWED"
    else:
        raise ValueError(f"unbekanntes Ergebnis {outcome}")
    notice.review_outcome = outcome
    notice.review_comment = comment
    notice.reviewed_by, notice.reviewed_at = actor, utcnow()
    audit.record(db, "FSN_REVIEWED", "fsn_notice", notice.fsn_id, actor=actor, actor_type="USER", actor_role=actor_role,
                 from_status=before, to_status=notice.status, justification=comment,
                 payload={"outcome": outcome, "match_class": notice.match_class, "review_category": notice.review_category})
    return notice
