"""Literature monitoring (MDR Art. 83/84, Annex III: scientific literature as PMS data source).

Primary mode: continuous background run (Container Apps job, short cadence). Per source a cadence gate
(``LITERATURE_CADENCE_<SOURCE>`` minutes) and the source's rate limit apply; per (source, profile) an incremental cursor
``LIT:<SOURCE>:<profile_key>`` (date) is kept. Records come live from the official APIs only – there is no upload path.

Routing after screening by ``pms-literature-screening`` (confidence threshold ``LITERATURE_CONFIDENCE_THRESHOLD``):
  confidence < threshold              -> MANUAL_SCREENING (no auto-import)
  CASE_REPORT_OWN_DEVICE              -> signal (source LITERATURE) into the regular pipeline, hit IMPORTED
  SAFETY_SIGNAL_DEVICE_CLASS          -> TRANSFER_REVIEW (trend/PSUR input, transferability review)
  STATE_OF_THE_ART                    -> SOTA (PSUR/CER input)
  IRRELEVANT                          -> FILTERED (kept + logged)
  DOI/PMID already in a signal        -> DUPLICATE, linked to that signal and its case(s)
  same DOI/PMID/NCT from another source -> no new hit, recorded in ``screening.also_in`` of the existing hit

Optional add-on: ``live_search`` (interactive, from the UI / a case) – same sources and agent, results stored as
LIVE_RESULT (not in the default inbox) until the reviewer imports or links them.
"""
from __future__ import annotations

import logging
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import audit
from ..agents.base import AgentError
from ..models import Case, CaseSignal, DeviceMaster, Signal, utcnow
from . import literature_profiles as lp
from .literature_screening import BATCH, MockLiteratureScreener, ToolBox, get_screener, mock_classify
from .literature_sources import SOURCES, cadence_minutes, make_client
from .models import ConnectorRun, LiteratureHit, LiteratureProfile
from .runs import as_uuid, finish_run, get_cursor, run_view, set_cursor, start_run
from .settings import connector_settings
from .storage import store_raw

log = logging.getLogger(__name__)

ROUTE = {"CASE_REPORT_OWN_DEVICE": "IMPORTED", "SAFETY_SIGNAL_DEVICE_CLASS": "TRANSFER_REVIEW",
         "STATE_OF_THE_ART": "SOTA", "IRRELEVANT": "FILTERED"}
OPEN_STATUSES = ("MANUAL_SCREENING", "TRANSFER_REVIEW", "SOTA", "IMPORTED", "DUPLICATE", "NEW")
MAX_FULLTEXT_PER_RUN = 5
RUN_STALE_MINUTES = 55  # literature-watch job timeout is 50 min: an older RUNNING run was killed


# --------------------------------------------------------------------------- transactions
@contextmanager
def _step_commits(db: Session):
    """Commit after every ledger write. ``audit.record`` holds the audit chain lock (SQL Server applock owned by the
    transaction) until commit, so no transaction may stay open across search, full-text or LLM time. Same flag as the
    signal pipeline (``run_agent`` commits before each agent call)."""
    prev = db.info.get("step_commit")
    db.info["step_commit"] = True
    try:
        yield
    finally:
        if prev is None:
            db.info.pop("step_commit", None)
        else:
            db.info["step_commit"] = prev


def _step_commit(db: Session) -> None:
    if db.info.get("step_commit"):
        db.commit()


def _active_run(db: Session, code: str) -> bool:
    """Overlap guard: a run of this source started less than RUN_STALE_MINUTES ago and not finished yet."""
    since = datetime.now(timezone.utc) - timedelta(minutes=RUN_STALE_MINUTES)
    return db.scalar(select(ConnectorRun.run_id).where(
        ConnectorRun.kind == "LITERATURE", ConnectorRun.source == code, ConnectorRun.status == "RUNNING",
        ConnectorRun.started_at >= since).limit(1)) is not None


# --------------------------------------------------------------------------- helpers
def dedup_key(rec: dict) -> str:
    if rec.get("doi"):
        return f"doi:{rec['doi'].lower().strip()}"[:220]
    if rec.get("pmid"):
        return f"pmid:{rec['pmid']}"
    if rec.get("nct_id"):
        return f"nct:{rec['nct_id'].upper()}"
    return f"src:{rec['source_id']}"[:220]


def _external_ref(hit: LiteratureHit) -> str:
    if hit.pmid:
        return f"LIT:PMID:{hit.pmid}"
    if hit.doi:
        return f"LIT:DOI:{hit.doi}"[:100]
    return f"LIT:{hit.source_id}"[:100]


def _find_existing_signals(db: Session, rec: dict) -> list[Signal]:
    conds = []
    for ident in (rec.get("doi"), rec.get("pmid") and f"PMID:{rec['pmid']}", rec.get("pmid") and f"PMID {rec['pmid']}",
                  rec.get("nct_id")):
        if ident:
            conds += [func.lower(Signal.external_ref).contains(ident.lower()), func.lower(Signal.narrative).contains(ident.lower())]
    if not conds:
        return []
    return list(db.scalars(select(Signal).where(or_(*conds)).limit(20)))


def _cases_for(db: Session, signal_ids: list[uuid.UUID]) -> list[uuid.UUID]:
    if not signal_ids:
        return []
    return list(dict.fromkeys(db.scalars(select(CaseSignal.case_id).where(CaseSignal.signal_id.in_(signal_ids)))))


def profile_dict(p: LiteratureProfile | dict) -> dict:
    if isinstance(p, dict):
        return p
    return {"profile_key": p.profile_key, "version": p.version, "name": p.name, "device_family": p.device_family,
            "emdn_code": p.emdn_code, "trade_names": p.trade_names or [], "manufacturer": p.manufacturer,
            "device_terms": p.device_terms or [], "hazard_terms": p.hazard_terms or [], "device_id": p.device_id}


def _own_device(db: Session, prof: dict, text: str) -> uuid.UUID | None:
    low = text.lower()
    q = select(DeviceMaster)
    if prof.get("device_family"):
        q = q.where(DeviceMaster.device_family == prof["device_family"])
    for d in db.scalars(q):
        if d.trade_name.split("(")[0].strip().lower() in low or (d.udi_di and d.udi_di in text):
            return d.device_id
    return as_uuid(prof.get("device_id"))


def _matched_terms(prof: dict, text: str) -> list[str]:
    low = text.lower()
    return [t for t in (prof.get("trade_names") or []) + (prof.get("device_terms") or []) + (prof.get("hazard_terms") or [])
            if t and t.lower() in low][:15]


# --------------------------------------------------------------------------- background run
def run_literature(db: Session, sources: list[str] | None = None, *, trigger: str = "SCHEDULE", actor: str = "system",
                   today: date | None = None, force: bool = False, profile_keys: list[str] | None = None) -> list[dict]:
    """One pass over all due sources. Scheduled runs skip a source whose last successful run is younger than its cadence
    (``force``/manual runs ignore the gate). Returns one result per source."""
    s = connector_settings()
    today = today or date.today()
    if not lp.current_profiles(db):
        lp.ensure_default_profiles(db)
        db.commit()
    profiles = [p for p in lp.current_profiles(db, active_only=True) if not profile_keys or p.profile_key in profile_keys]
    screener = get_screener()
    results = []
    with _step_commits(db), make_client() as client:
        for code in [c.upper() for c in (sources or s.literature_sources)]:
            src = SOURCES.get(code)
            if not src:
                continue
            due, next_due = _due(db, code, today_dt=datetime.now(timezone.utc))
            if not (due or force or trigger == "MANUAL"):
                results.append({"source": code, "status": "SKIPPED", "nextDueAt": next_due.isoformat() if next_due else None,
                                "stats": {}, "error": None, "runId": None})
                continue
            if _active_run(db, code):
                results.append({"source": code, "status": "SKIPPED", "nextDueAt": None, "stats": {},
                                "error": "previous run still active", "runId": None})
                continue
            results.append(_run_source(db, src, client, screener, [p for p in profiles if code in (p.sources or SOURCES)],
                                       trigger, actor, today, s))
    return results


def _due(db: Session, code: str, today_dt: datetime) -> tuple[bool, datetime | None]:
    last = db.scalars(select(ConnectorRun).where(ConnectorRun.kind == "LITERATURE", ConnectorRun.source == code,
                                                 ConnectorRun.status.in_(("OK", "PARTIAL")))
                      .order_by(ConnectorRun.started_at.desc())).first()
    if not last:
        return True, None
    started = last.started_at if last.started_at.tzinfo else last.started_at.replace(tzinfo=timezone.utc)
    nxt = started + timedelta(minutes=cadence_minutes(code))
    return today_dt >= nxt - timedelta(minutes=1), nxt


def _run_source(db, src, client, screener, profiles, trigger, actor, today, s) -> dict:
    run = start_run(db, "LITERATURE", src.code, trigger, actor, None)
    db.commit()  # RUNNING is visible to the overlap guard; hits are committed one by one below
    stats = {"profiles": len(profiles), "queries": 0, "found": 0, "new": 0, "existing": 0, "cross_source_duplicates": 0,
             "signal_duplicates": 0, "imported": 0, "manual_screening": 0, "transfer_review": 0, "sota": 0, "filtered": 0,
             "fulltexts": 0, "errors": 0, "requests": 0, "agent_fallbacks": 0}
    errors: list[str] = []
    req0 = client.requests
    cursors: dict[str, str] = {}
    for p in profiles:
        key = f"LIT:{src.code}:{p.profile_key}"[:80]
        cur = get_cursor(db, key)
        since = date.fromisoformat(cur) if cur else today - timedelta(days=s.literature_initial_lookback_days)
        records: dict[str, dict] = {}
        ok = True
        for q in lp.queries_for(p):
            stats["queries"] += 1
            try:
                for r in src.search(client, q, since, s.literature_max_per_query):
                    records.setdefault(r["source_id"], r)
            except Exception as exc:  # noqa: BLE001
                ok = False
                stats["errors"] += 1
                errors.append(f"{p.profile_key}/{q.kind}: {type(exc).__name__}: {str(exc)[:200]}")
                log.warning("literature %s %s failed: %s", src.code, p.profile_key, exc)
        stats["found"] += len(records)
        try:
            process_records(db, list(records.values()), profile_dict(p), screener, client, run.run_id, actor, stats,
                            since=since, auto_route=True)
        except Exception as exc:  # noqa: BLE001
            ok = False
            stats["errors"] += 1
            errors.append(f"{p.profile_key}: {type(exc).__name__}: {str(exc)[:200]}")
            log.exception("literature processing %s failed", p.profile_key)
            db.rollback()  # only the hit in flight: received hits are committed with their ledger entry
        if ok:
            set_cursor(db, key, today.isoformat())
            cursors[p.profile_key] = today.isoformat()
        db.commit()
    stats["requests"] = client.requests - req0
    status = "OK" if not errors else ("PARTIAL" if stats["found"] or len(errors) < max(1, stats["queries"]) else "FAILED")
    finish_run(db, run, status, stats, "\n".join(errors) or None, today.isoformat() if cursors else None, actor)
    db.commit()
    return {"source": src.code, "status": status, "stats": stats, "error": "\n".join(errors) or None, "runId": str(run.run_id)}


def process_records(db: Session, records: list[dict], prof: dict, screener, client, run_id, actor: str, stats: dict, *,
                    since: date | None = None, auto_route: bool = True, live: bool = False) -> list[LiteratureHit]:
    """Dedup -> store original -> (OA full text) -> screen -> route. Returns the hits for ``records`` (new or existing)."""
    s = connector_settings()
    out: list[LiteratureHit] = []
    new: list[tuple[LiteratureHit, dict]] = []
    for rec in records:
        key = dedup_key(rec)
        existing = db.scalars(select(LiteratureHit).where(LiteratureHit.dedup_key == key)
                              .order_by(LiteratureHit.created_at)).first()
        if existing:
            if existing.source != rec["source"]:
                also = list((existing.screening or {}).get("also_in") or [])
                if rec["source_id"] not in [a.get("source_id") for a in also]:
                    also.append({"source": rec["source"], "source_id": rec["source_id"], "url": rec.get("url")})
                    existing.screening = {**(existing.screening or {}), "also_in": also}
                    stats["cross_source_duplicates"] = stats.get("cross_source_duplicates", 0) + 1
            else:
                stats["existing"] = stats.get("existing", 0) + 1
            out.append(existing)
            continue
        raw = rec.get("raw") or b""
        ref, sha = store_raw(f"{rec['source_id']}.{'xml' if 'xml' in (rec.get('content_type') or '') else 'json'}",
                             raw, f"lit-{rec['source'].lower()}") if raw else (None, None)
        hit = LiteratureHit(
            source=rec["source"], source_id=rec["source_id"][:120], pmid=rec.get("pmid"), pmcid=rec.get("pmcid"),
            doi=(rec.get("doi") or None) and rec["doi"][:200], nct_id=rec.get("nct_id"), dedup_key=key,
            title=(rec.get("title") or rec["source_id"])[:1000], authors=(rec.get("authors") or None) and rec["authors"][:1000],
            journal=(rec.get("journal") or None) and rec["journal"][:300], publication_date=rec.get("publication_date"),
            publication_type=(rec.get("publication_type") or None) and rec["publication_type"][:200],
            abstract=rec.get("abstract"), url=(rec.get("url") or None) and rec["url"][:1000],
            open_access=bool(rec.get("open_access")), raw_document_ref=ref, content_type=rec.get("content_type"),
            raw_sha256=sha, profile_key=prof.get("profile_key"), profile_version=prof.get("version"),
            device_family=prof.get("device_family"), status="LIVE_RESULT" if live else "NEW", run_id=run_id,
            screening={"query_since": since.isoformat() if since else None})
        db.add(hit)
        db.flush()
        item = {"hit_id": hit.source_id, "source": hit.source, "title": hit.title, "abstract": hit.abstract,
                "publication_type": hit.publication_type, "publication_date": str(hit.publication_date or ""),
                "journal": hit.journal, "doi": hit.doi}
        # open-access full text (Europe PMC fullTextXML) becomes the stored original document
        if hit.pmcid and hit.open_access and stats.get("fulltexts", 0) < MAX_FULLTEXT_PER_RUN:
            try:
                ft = SOURCES["EUROPEPMC"].fulltext(client, hit.pmcid)  # type: ignore[attr-defined]
            except Exception as exc:  # noqa: BLE001
                ft = None
                log.info("full text %s unavailable: %s", hit.pmcid, exc)
            if ft:
                text, xml = ft
                hit.raw_document_ref, hit.raw_sha256 = store_raw(f"{hit.pmcid}-fulltext.xml", xml, "lit-fulltext")
                hit.content_type, hit.fulltext_available = "application/xml", True
                item["fulltext"] = text[:20000]
                stats["fulltexts"] = stats.get("fulltexts", 0) + 1
        audit.record(db, "LITERATURE_HIT_RECEIVED", "literature_hit", hit.hit_id, actor=actor, actor_type="SYSTEM",
                     payload={"source": hit.source, "source_id": hit.source_id, "doi": hit.doi, "pmid": hit.pmid,
                              "url": hit.url, "profile_key": hit.profile_key, "profile_version": hit.profile_version,
                              "raw_sha256": hit.raw_sha256, "fulltext": hit.fulltext_available, "live": live})
        _step_commit(db)
        stats["new"] = stats.get("new", 0) + 1
        new.append((hit, item))
        out.append(hit)
    if new:
        _screen_and_route(db, new, prof, screener, client, since, actor, stats, s.literature_confidence_threshold,
                          auto_route=auto_route)
    return out


def _screen_and_route(db, new, prof, screener, client, since, actor, stats, threshold, *, auto_route: bool) -> None:
    toolbox = ToolBox(client, since or date.today() - timedelta(days=365),
                      lookup_device=lambda text, udi=None, lot=None: None)
    by_id = {h.source_id: (h, item) for h, item in new}
    from ..i18n import system_agent_language

    lang = system_agent_language(db)
    for i in range(0, len(new), BATCH):
        batch = new[i:i + BATCH]
        items = [item for _, item in batch]
        fallback = False
        try:
            results, meta = screener.screen(prof, items, toolbox, lang=lang)
        except AgentError as exc:
            log.warning("literature screening failed, fail-safe to manual screening: %s", exc)
            results, meta = MockLiteratureScreener().screen(prof, items, lang=lang)
            meta = {**meta, "error": str(exc)[:500]}
            fallback = True
            stats["agent_fallbacks"] = stats.get("agent_fallbacks", 0) + 1
        res_by_id = {r["hit_id"]: r for r in results}
        for hit, item in batch:
            r = res_by_id.get(hit.source_id)
            if r is None:  # agent skipped an item -> deterministic baseline, manual screening
                r, missing = mock_classify(prof, item, lang) | {"hit_id": hit.source_id}, True
            else:
                missing = False
            _apply(db, hit, r, meta, prof, threshold, actor, stats, manual=fallback or missing, auto_route=auto_route,
                   text=" ".join(x for x in (item.get("title"), item.get("abstract"), item.get("fulltext")) if x))
            _step_commit(db)
    # records the agent found itself via its search tools (iterative search) -> additional hits
    # (screened with the deterministic baseline; below-threshold ones land in manual screening as usual)
    extra = [rec for sid, rec in toolbox.discovered.items() if sid not in by_id]
    if extra and screener.provider != "mock":
        process_records(db, extra[:20], prof, MockLiteratureScreener(), client, new[0][0].run_id, actor, stats,
                        since=since, auto_route=auto_route)


def _apply(db, hit: LiteratureHit, r: dict, meta: dict, prof: dict, threshold: float, actor: str, stats: dict, *,
           manual: bool, auto_route: bool, text: str) -> None:
    hit.classification, hit.confidence = r["classification"], float(r.get("confidence") or 0)
    hit.rationale, hit.citations = r.get("rationale"), r.get("citations") or []
    hit.matched_terms = _matched_terms(prof, text)
    hit.screening = {**(hit.screening or {}), **{k: v for k, v in meta.items() if k not in ("tool_calls",)},
                     "hazards": r.get("hazards") or [], "threshold": threshold, "manual_reason": None,
                     "tool_calls": (meta.get("tool_calls") or [])[:20]}
    if hit.classification == "CASE_REPORT_OWN_DEVICE":
        hit.matched_device_id = _own_device(db, prof, text)
    audit.record(db, "LITERATURE_HIT_SCREENED", "literature_hit", hit.hit_id, actor=meta.get("agent_name") or "agent",
                 actor_type="AGENT", payload={"classification": hit.classification, "confidence": hit.confidence,
                                              "rationale": hit.rationale, "citations": hit.citations,
                                              "agent_version": meta.get("agent_version"), "provider": meta.get("provider"),
                                              "model": meta.get("model"), "prompt_hash": meta.get("prompt_hash"),
                                              "fallback": manual})
    sigs = _find_existing_signals(db, {"doi": hit.doi, "pmid": hit.pmid, "nct_id": hit.nct_id})
    if sigs:
        _link(db, hit, sigs, actor)
        hit.status = "DUPLICATE"
        stats["signal_duplicates"] = stats.get("signal_duplicates", 0) + 1
        return
    if not auto_route:
        return  # live search: keep LIVE_RESULT, reviewer decides
    reason = None
    if manual:
        reason = "Screening-Agent nicht verfügbar/unvollständig – Fail-safe"
    elif hit.confidence < threshold and hit.classification != "IRRELEVANT":
        reason = f"Konfidenz {hit.confidence:.2f} < Schwelle {threshold:.2f}"
    elif hit.classification == "IRRELEVANT" and hit.confidence < 0.5:
        reason = f"Unsicher irrelevant (Konfidenz {hit.confidence:.2f})"
    if reason:
        hit.status = "MANUAL_SCREENING"
        hit.screening = {**hit.screening, "manual_reason": reason}
        stats["manual_screening"] = stats.get("manual_screening", 0) + 1
        audit.record(db, "LITERATURE_MANUAL_SCREENING", "literature_hit", hit.hit_id, actor="system", actor_type="SYSTEM",
                     to_status="MANUAL_SCREENING", payload={"reason": reason, "classification": hit.classification})
        return
    target = ROUTE[hit.classification]
    if target == "IMPORTED":
        import_as_signal(db, hit, actor=actor)
        stats["imported"] = stats.get("imported", 0) + 1
    else:
        hit.status = target
        stats[{"TRANSFER_REVIEW": "transfer_review", "SOTA": "sota", "FILTERED": "filtered"}[target]] = \
            stats.get({"TRANSFER_REVIEW": "transfer_review", "SOTA": "sota", "FILTERED": "filtered"}[target], 0) + 1
        audit.record(db, "LITERATURE_HIT_ROUTED", "literature_hit", hit.hit_id, actor="system", actor_type="SYSTEM",
                     to_status=target, payload={"classification": hit.classification, "confidence": hit.confidence,
                                                "review_category": "NOT_AN_INCIDENT" if target != "FILTERED" else None})


def _link(db, hit: LiteratureHit, sigs: list[Signal], actor: str, actor_role: str | None = None) -> None:
    sig_ids = [s.signal_id for s in sigs]
    cases = _cases_for(db, sig_ids)
    hit.linked_signal_ids = list(dict.fromkeys((hit.linked_signal_ids or []) + [str(x) for x in sig_ids]))
    hit.linked_case_ids = list(dict.fromkeys((hit.linked_case_ids or []) + [str(x) for x in cases]))
    audit.record(db, "LITERATURE_HIT_LINKED", "literature_hit", hit.hit_id, actor=actor,
                 actor_type="USER" if actor_role else "SYSTEM", actor_role=actor_role,
                 payload={"signal_ids": [str(x) for x in sig_ids], "case_ids": [str(x) for x in cases],
                          "basis": "DOI/PMID bereits in Signal"})


def import_as_signal(db: Session, hit: LiteratureHit, *, actor: str = "system", actor_role: str | None = None) -> Signal:
    from ..services.pipeline import ingest_signal

    if hit.signal_id:
        raise ValueError("Treffer wurde bereits als Signal importiert")
    dev = db.get(DeviceMaster, hit.matched_device_id) if hit.matched_device_id else None
    cites = "; ".join(f"„{c.get('quote')}“" for c in (hit.citations or [])[:3] if isinstance(c, dict) and c.get("quote"))
    narrative = "\n".join(x for x in (
        f"Literaturfund ({hit.source} {hit.source_id}): {hit.title}",
        f"{hit.authors or ''} – {hit.journal or ''} ({hit.publication_date or ''})".strip(" –()"),
        f"DOI: {hit.doi}" if hit.doi else None, f"PMID: {hit.pmid}" if hit.pmid else None,
        f"Screening: {hit.classification} (Konfidenz {hit.confidence:.2f}) – {hit.rationale}" if hit.classification else None,
        f"Zitate: {cites}" if cites else None, f"Quelle: {hit.url}" if hit.url else None) if x)
    sig, _ = ingest_signal(db, {
        "source": "LITERATURE", "title": f"Literatur: {hit.title}"[:300], "narrative": narrative,
        "document_text": (hit.abstract or "")[:30000],
        "device": {"trade_name": dev.trade_name if dev else None, "udi_di": dev.udi_di if dev else None, "lot_number": None},
        "jurisdiction": "EU", "event_date": hit.publication_date.isoformat() if hit.publication_date else None,
        "reporter_type": f"Literatur ({hit.journal or hit.source})"[:100], "external_ref": _external_ref(hit),
        "raw_document_ref": hit.raw_document_ref, "content_type": hit.content_type, "raw_sha256": hit.raw_sha256,
        "extraction": {"method": "llm", "document_kind": "text", "reason": "Literatur-Monitoring: Abstract/OA-Volltext"}},
        actor=actor, actor_role=actor_role)
    hit.signal_id, hit.status = sig.signal_id, "IMPORTED"
    cases = _cases_for(db, [sig.signal_id])
    hit.linked_case_ids = list(dict.fromkeys((hit.linked_case_ids or []) + [str(c) for c in cases]))
    audit.record(db, "LITERATURE_IMPORTED_AS_SIGNAL", "literature_hit", hit.hit_id, actor=actor,
                 actor_type="USER" if actor_role else "SYSTEM", actor_role=actor_role, to_status="IMPORTED",
                 payload={"signal_id": str(sig.signal_id), "external_ref": _external_ref(hit), "case_ids": hit.linked_case_ids})
    return sig


# --------------------------------------------------------------------------- reviewer actions
DECISIONS = {"IMPORT", "ACCEPT", "DISCARD"}


def decide(db: Session, hit: LiteratureHit, *, action: str, reason: str | None, actor: str, actor_role: str | None,
           classification: str | None = None) -> LiteratureHit:
    """IMPORT (as signal), ACCEPT (confirm SOTA/transfer review/class) or DISCARD (reason required). Ledger entry each."""
    action = action.upper()
    if action not in DECISIONS:
        raise ValueError(f"unbekannte Entscheidung {action}")
    if action == "DISCARD" and not (reason or "").strip():
        raise ValueError("Begründung für Verwerfen erforderlich")
    before = hit.status
    if classification and classification != hit.classification:
        audit.record(db, "LITERATURE_HIT_RECLASSIFIED", "literature_hit", hit.hit_id, actor=actor, actor_type="USER",
                     actor_role=actor_role, justification=reason, payload={"from": hit.classification, "to": classification})
        hit.classification = classification
    if action == "IMPORT":
        import_as_signal(db, hit, actor=actor, actor_role=actor_role)
    elif action == "ACCEPT":
        hit.status = {"SAFETY_SIGNAL_DEVICE_CLASS": "TRANSFER_REVIEW", "STATE_OF_THE_ART": "SOTA"}.get(hit.classification or "", "ACCEPTED")
        if before == hit.status:
            hit.status = "ACCEPTED"
    else:
        hit.status = "DISCARDED"
    hit.decided_by, hit.decided_at, hit.decision_reason = actor, utcnow(), reason
    audit.record(db, "LITERATURE_HIT_DECIDED", "literature_hit", hit.hit_id, actor=actor, actor_type="USER",
                 actor_role=actor_role, from_status=before, to_status=hit.status, justification=reason,
                 payload={"action": action, "classification": hit.classification, "confidence": hit.confidence,
                          "signal_id": str(hit.signal_id) if hit.signal_id else None})
    return hit


def link_case(db: Session, hit: LiteratureHit, case: Case, *, actor: str, actor_role: str | None,
              comment: str | None = None) -> LiteratureHit:
    ids = list(hit.linked_case_ids or [])
    if str(case.case_id) not in ids:
        ids.append(str(case.case_id))
    hit.linked_case_ids = ids
    if hit.status == "LIVE_RESULT":
        hit.status = "ACCEPTED"
    audit.record(db, "LITERATURE_HIT_LINKED", "literature_hit", hit.hit_id, actor=actor, actor_type="USER",
                 actor_role=actor_role, justification=comment,
                 payload={"case_id": str(case.case_id), "case_number": case.case_number, "basis": "manuell"})
    audit.record(db, "LITERATURE_LINKED_TO_CASE", "case", case.case_id, actor=actor, actor_type="USER", actor_role=actor_role,
                 justification=comment, payload={"hit_id": str(hit.hit_id), "doi": hit.doi, "pmid": hit.pmid, "title": hit.title})
    return hit


# --------------------------------------------------------------------------- optional interactive live search
def case_profile(db: Session, case: Case) -> dict:
    dev = db.get(DeviceMaster, case.device_id) if case.device_id else None
    fam = case.device_family or (dev.device_family if dev else None)
    base = next((profile_dict(p) for p in lp.current_profiles(db) if p.device_family == fam), None) or {}
    defaults = lp.FAMILY_DEFAULTS.get(fam or "", {})
    names = [dev.trade_name.split("(")[0].strip()] if dev else base.get("trade_names") or []
    return {"profile_key": f"case-{case.case_number}"[:60], "version": None, "name": f"Fall {case.case_number}",
            "device_family": fam, "trade_names": names, "manufacturer": base.get("manufacturer"),
            "device_terms": base.get("device_terms") or defaults.get("device_terms") or [],
            "hazard_terms": base.get("hazard_terms") or defaults.get("hazard_terms") or [],
            "device_id": dev.device_id if dev else None}


def live_search(db: Session, *, query: str | None = None, case: Case | None = None, sources: list[str] | None = None,
                since_days: int = 1825, max_results: int = 10, actor: str, actor_role: str | None) -> dict:
    """Interactive search for further investigation (optional add-on). Live API calls, screening by the agent, results
    returned immediately and stored as LIVE_RESULT (reviewer imports/links with one click)."""
    from .literature_sources import Query

    if not (query or case):
        raise ValueError("Suchbegriff oder Fall erforderlich")
    prof = case_profile(db, case) if case else {
        "profile_key": "live", "version": None, "name": f"Live-Suche: {query}"[:200], "device_family": None,
        "trade_names": [], "manufacturer": None, "device_terms": [query], "hazard_terms": [], "device_id": None}
    if case and query:
        prof["hazard_terms"] = list(dict.fromkeys([query] + prof["hazard_terms"]))
    if query and not case:
        # free text: match against own profiles to give the screener own trade names / hazards
        for p in lp.current_profiles(db):
            pd = profile_dict(p)
            if any(t.lower() in query.lower() for t in pd["trade_names"] + pd["device_terms"] + [pd["device_family"] or "-"]):
                prof.update({k: pd[k] for k in ("trade_names", "manufacturer", "device_family", "device_id")})
                prof["hazard_terms"] = pd["hazard_terms"]
                break
    q = Query(terms=[query], kind="CLASS") if query and not case else None
    since = date.today() - timedelta(days=since_days)
    codes = [c.upper() for c in (sources or ["PUBMED", "EUROPEPMC", "CTGOV", "OPENFDA"]) if c.upper() in SOURCES]
    run = start_run(db, "LITERATURE", "LIVE", "MANUAL", actor, None)
    stats: dict = {"sources": codes, "found": 0, "new": 0, "existing": 0, "errors": 0, "fulltexts": 0}
    errors, records = [], {}
    screener = get_screener()
    with make_client() as client:
        req0 = client.requests
        queries = [q] if q else lp.queries_for(LiteratureProfile(
            trade_names=prof["trade_names"], device_terms=prof["device_terms"], hazard_terms=prof["hazard_terms"]))
        for code in codes:
            for qq in queries:
                try:
                    for r in SOURCES[code].search(client, qq, since, max_results):
                        records.setdefault(r["source_id"], r)
                except Exception as exc:  # noqa: BLE001
                    stats["errors"] += 1
                    errors.append(f"{code}: {type(exc).__name__}: {str(exc)[:200]}")
        stats["found"] = len(records)
        with _step_commits(db):
            hits = process_records(db, list(records.values()), prof, screener, client, run.run_id, actor, stats,
                                   since=since, auto_route=False, live=True)
        stats["requests"] = client.requests - req0
    finish_run(db, run, "OK" if not errors else ("PARTIAL" if records else "FAILED"), stats, "\n".join(errors) or None,
               None, actor)
    audit.record(db, "LITERATURE_LIVE_SEARCH", "connector_run", run.run_id, actor=actor, actor_type="USER", actor_role=actor_role,
                 payload={"query": query, "case_id": str(case.case_id) if case else None, "sources": codes,
                          "found": stats["found"], "since": since.isoformat()})
    order = {"CASE_REPORT_OWN_DEVICE": 0, "SAFETY_SIGNAL_DEVICE_CLASS": 1, "STATE_OF_THE_ART": 2, "IRRELEVANT": 3}
    hits.sort(key=lambda h: (order.get(h.classification or "", 4), -(h.confidence or 0)))
    return {"run": run_view(run), "profile": {k: (str(v) if isinstance(v, uuid.UUID) else v) for k, v in prof.items()},
            "hits": hits, "errors": errors}


# --------------------------------------------------------------------------- status per source (UI)
def source_status(db: Session) -> list[dict]:
    s = connector_settings()
    now = datetime.now(timezone.utc)
    out = []
    for code, src in SOURCES.items():
        runs = list(db.scalars(select(ConnectorRun).where(ConnectorRun.kind == "LITERATURE", ConnectorRun.source == code)
                               .order_by(ConnectorRun.started_at.desc()).limit(10)))
        last = runs[0] if runs else None
        last_ok = next((r for r in runs if r.status in ("OK", "PARTIAL")), None)
        due, nxt = _due(db, code, now)
        since24 = now - timedelta(hours=24)
        recent = [r for r in runs if (r.started_at if r.started_at.tzinfo else r.started_at.replace(tzinfo=timezone.utc)) >= since24]
        hits = db.scalar(select(func.count()).select_from(LiteratureHit).where(LiteratureHit.source == code)) or 0
        out.append({"source": code, "name": src.name, "enabled": code in s.literature_sources,
                    "cadenceMinutes": cadence_minutes(code), "attribution": src.attribution,
                    "lastRun": run_view(last) if last else None, "lastSuccessAt": last_ok.finished_at.isoformat()
                    if last_ok and last_ok.finished_at else None, "nextDueAt": nxt.isoformat() if nxt else None, "due": due,
                    "runs24h": len(recent), "hits24h": sum((r.stats or {}).get("new", 0) for r in recent),
                    "errors24h": sum((r.stats or {}).get("errors", 0) for r in recent), "hitsTotal": hits})
    return out


def hit_view(h: LiteratureHit, full: bool = False) -> dict:
    d = {"hitId": str(h.hit_id), "source": h.source, "sourceId": h.source_id, "pmid": h.pmid, "pmcid": h.pmcid, "doi": h.doi,
         "nctId": h.nct_id, "title": h.title, "authors": h.authors, "journal": h.journal,
         "publicationDate": h.publication_date.isoformat() if h.publication_date else None,
         "publicationType": h.publication_type, "url": h.url, "openAccess": h.open_access,
         "fulltextAvailable": h.fulltext_available, "classification": h.classification, "confidence": h.confidence,
         "rationale": h.rationale, "citations": h.citations or [], "status": h.status, "profileKey": h.profile_key,
         "profileVersion": h.profile_version, "deviceFamily": h.device_family, "matchedTerms": h.matched_terms or [],
         "signalId": str(h.signal_id) if h.signal_id else None, "linkedCaseIds": h.linked_case_ids or [],
         "linkedSignalIds": h.linked_signal_ids or [], "alsoIn": (h.screening or {}).get("also_in") or [],
         "manualReason": (h.screening or {}).get("manual_reason"), "decidedBy": h.decided_by,
         "decidedAt": h.decided_at.isoformat() if h.decided_at else None, "decisionReason": h.decision_reason,
         "hasDocument": bool(h.raw_document_ref), "createdAt": h.created_at.isoformat() if h.created_at else None}
    if full:
        d.update({"abstract": h.abstract, "screening": h.screening, "contentType": h.content_type, "rawSha256": h.raw_sha256,
                  "matchedDeviceId": str(h.matched_device_id) if h.matched_device_id else None})
    return d
