"""REST API for FSN monitoring, EUDAMED master-data deltas and literature monitoring (``/api/fsn``, ``/api/masterdata/eudamed``,
``/api/literature``, ``/api/connectors``). Registered in main.py with a single ``include_router`` hook."""
from __future__ import annotations

import logging
import threading
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import READ_ROLES, User, require_roles
from ..database import get_db, session_scope
from ..models import AuditEvent, Case
from . import eudamed, fsn_service, literature_profiles as lp, literature_service as ls
from .fsn_adapters import AUTHORITY_INFO
from .literature_sources import SOURCES
from .models import ConnectorRun, FsnNotice, LiteratureHit, MasterdataDelta, ensure_tables
from ..server_texts import localize
from .runs import run_view
from .storage import load_raw

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["connectors"])
reader = require_roles(*READ_ROLES)
reviewer = require_roles("MedicalReviewer", "RAReviewer", "PRRC", "Admin")
ra = require_roles("RAReviewer", "PRRC", "Admin")
admin = require_roles("Admin")

_RUN_LOCK = threading.Lock()
# Serialises connector runs within one process: SQLite (local) allows a single writer, and on Azure SQL it avoids
# overlapping runs competing for the same cursors. Further "fetch now" requests queue behind the running one.
_EXEC_LOCK = threading.Lock()
_running: dict[str, bool] = {}


def _uuid(v: str) -> uuid.UUID:
    try:
        return uuid.UUID(v)
    except ValueError as exc:
        raise HTTPException(404, "not found") from exc


def _iso(v):
    return v.isoformat() if v else None


def _start_background(kind: str, fn, *args, **kwargs) -> dict:
    """Manual 'fetch now': runs in a background thread (live calls can take minutes); progress via the run list."""
    with _RUN_LOCK:
        if _running.get(kind):
            raise HTTPException(409, localize(f"Ein {kind}-Abruf läuft bereits"))
        _running[kind] = True

    def work():
        try:
            with _EXEC_LOCK, session_scope() as db:
                fn(db, *args, **kwargs)
        except Exception:  # noqa: BLE001
            log.exception("manual %s run failed", kind)
        finally:
            _running[kind] = False

    threading.Thread(target=work, daemon=True, name=f"connector-{kind.lower()}").start()
    return {"status": "STARTED", "kind": kind}


def _document(ref: str | None, ctype: str | None, name: str) -> Response:
    raw = load_raw(ref) if ref else None
    if raw is None:
        raise HTTPException(404, "Originaldokument nicht verfügbar")
    ctype = ctype or "application/octet-stream"
    if ctype.startswith("application/json"):
        ctype = "application/json; charset=utf-8"
    elif "xml" in ctype:
        ctype = "text/plain; charset=utf-8"  # display XML as text (no XSLT/entity processing in the browser)
    # stored third-party HTML is shown sandboxed (no scripts, no same-origin access)
    return Response(raw, media_type=ctype, headers={"Content-Disposition": f'inline; filename="{name}"',
                                                    "Content-Security-Policy": "sandbox; default-src 'none'; img-src data:; style-src 'unsafe-inline'",
                                                    "X-Content-Type-Options": "nosniff"})


def _audit(db: Session, entity_type: str, entity_id) -> list[dict]:
    rows = db.scalars(select(AuditEvent).where(AuditEvent.object_type == entity_type, AuditEvent.object_id == str(entity_id))
                      .order_by(AuditEvent.audit_event_id))
    return [{"eventType": a.event_type, "actor": a.actor, "actorRole": a.actor_role, "at": _iso(a.event_time),
             "fromStatus": a.from_status, "toStatus": a.to_status, "justification": a.justification,
             "recordHash": a.record_hash} for a in rows]


# =========================================================================== FSN
def fsn_view(n: FsnNotice, full: bool = False) -> dict:
    d = {"fsnId": str(n.fsn_id), "authority": n.authority, "country": n.country, "authorityRef": n.authority_ref, "title": n.title,
         "manufacturer": n.manufacturer, "deviceName": n.device_name, "deviceType": n.device_type, "models": n.models or [],
         "lots": n.lots or [], "udiDis": n.udi_dis or [], "actionType": n.action_type, "implantable": n.implantable,
         "implantedDevicesAffected": n.implanted_devices_affected, "responseDeadline": _iso(n.response_deadline),
         "publishedAt": _iso(n.published_at), "url": n.url, "documentUrl": n.document_url, "matchClass": n.match_class,
         "deviceFamily": n.device_family, "status": n.status, "duplicateOf": str(n.duplicate_of_fsn_id) if n.duplicate_of_fsn_id else None,
         "signalId": str(n.signal_id) if n.signal_id else None, "reviewCategory": n.review_category,
         "reviewOutcome": n.review_outcome, "hasDocument": bool(n.raw_document_ref), "createdAt": _iso(n.created_at)}
    if full:
        d.update({"problem": n.problem, "risk": n.risk, "requiredActions": n.required_actions, "contentType": n.content_type,
                  "rawSha256": n.raw_sha256, "extraction": n.extraction, "matchDetails": n.match_details,
                  "matchedDeviceId": str(n.matched_device_id) if n.matched_device_id else None, "reviewComment": n.review_comment,
                  "reviewedBy": n.reviewed_by, "reviewedAt": _iso(n.reviewed_at), "text": (n.text or "")[:20000]})
    return d


@router.get("/fsn")
def list_fsn(authority: str | None = None, match_class: str | None = None, status: str | None = None,
             include_filtered: bool = False, limit: int = Query(300, le=2000), db: Session = Depends(get_db, scope="function"),
             user: User = Depends(reader)) -> list[dict]:
    q = select(FsnNotice).order_by(FsnNotice.published_at.desc(), FsnNotice.created_at.desc())
    if authority:
        q = q.where(FsnNotice.authority == authority.upper())
    if match_class:
        q = q.where(FsnNotice.match_class == match_class)
    if status:
        q = q.where(FsnNotice.status == status)
    elif not include_filtered:
        q = q.where(FsnNotice.status != "FILTERED")
    return [fsn_view(n) for n in db.scalars(q.limit(limit))]


@router.get("/fsn/sources")
def fsn_sources(db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> list[dict]:
    out = []
    for code, info in AUTHORITY_INFO.items():
        last = db.scalars(select(ConnectorRun).where(ConnectorRun.kind == "FSN", ConnectorRun.source == code)
                          .order_by(ConnectorRun.started_at.desc())).first()
        out.append({**info, "lastRun": run_view(last) if last else None, "running": bool(_running.get("FSN"))})
    return out


@router.get("/fsn/{fsn_id}")
def get_fsn(fsn_id: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> dict:
    n = db.get(FsnNotice, _uuid(fsn_id))
    if not n:
        raise HTTPException(404, "FSN nicht gefunden")
    root = n.duplicate_of_fsn_id or n.fsn_id
    dups = db.scalars(select(FsnNotice).where((FsnNotice.duplicate_of_fsn_id == root) | (FsnNotice.fsn_id == root),
                                              FsnNotice.fsn_id != n.fsn_id))
    return {**fsn_view(n, full=True), "duplicates": [fsn_view(d) for d in dups], "audit": _audit(db, "fsn_notice", n.fsn_id)}


@router.get("/fsn/{fsn_id}/document")
def fsn_document(fsn_id: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> Response:
    n = db.get(FsnNotice, _uuid(fsn_id))
    if not n:
        raise HTTPException(404, "FSN nicht gefunden")
    ext = "pdf" if n.content_type == "application/pdf" else "html"
    return _document(n.raw_document_ref, n.content_type, f"{n.authority}-{n.authority_ref[:40]}.{ext}".replace("/", "-"))


class FsnReviewIn(BaseModel):
    outcome: str = Field(..., description="FORWARD | NOT_TRANSFERABLE | TRANSFERABLE_ACTION | TRANSFERABLE_NO_ACTION | NOT_RELEVANT | ESCALATED")
    comment: str | None = Field(None, max_length=4000)
    matchClass: str | None = None


@router.post("/fsn/{fsn_id}/review")
def review_fsn(fsn_id: str, body: FsnReviewIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(ra)) -> dict:
    n = db.get(FsnNotice, _uuid(fsn_id))
    if not n:
        raise HTTPException(404, "FSN nicht gefunden")
    if body.matchClass and body.matchClass not in ("OWN_PRODUCT", "COMPETITOR_SIMILAR", "IRRELEVANT"):
        raise HTTPException(422, "ungültige Klasse")
    try:
        fsn_service.review(db, n, outcome=body.outcome, comment=body.comment, actor=user.user_id,
                           actor_role=user.primary_role("RAReviewer", "PRRC", "Admin"), match_class=body.matchClass)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    db.commit()
    return fsn_view(n, full=True)


class FetchIn(BaseModel):
    sources: list[str] | None = None


@router.post("/fsn/fetch", status_code=202)
def fetch_fsn(body: FetchIn | None = None, user: User = Depends(admin)) -> dict:
    srcs = [s.upper() for s in (body.sources if body and body.sources else [])] or None
    return _start_background("FSN", fsn_service.run_fsn, srcs, trigger="MANUAL", actor=user.user_id)


# =========================================================================== EUDAMED master data
def delta_view(d: MasterdataDelta) -> dict:
    return {"deltaId": str(d.delta_id), "entity": d.entity, "localKey": d.local_key, "field": d.field, "localValue": d.local_value,
            "remoteValue": localize(d.remote_value) if isinstance(d.remote_value, str) else d.remote_value,
            "severity": d.severity, "rule": d.rule, "message": localize(d.message), "messageDe": d.message,
            "remoteSnapshot": d.remote_snapshot, "applicable": d.applicable, "status": d.status, "decidedBy": d.decided_by,
            "decidedAt": _iso(d.decided_at), "decisionComment": d.decision_comment, "createdAt": _iso(d.created_at),
            "lastSeenAt": _iso(d.last_seen_at)}


@router.get("/masterdata/eudamed/deltas")
def list_deltas(status: str | None = "OPEN", db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> dict:
    q = select(MasterdataDelta).order_by(MasterdataDelta.created_at.desc())
    if status and status != "ALL":
        q = q.where(MasterdataDelta.status == status)
    last = db.scalars(select(ConnectorRun).where(ConnectorRun.kind == "MASTERDATA").order_by(ConnectorRun.started_at.desc())).first()
    sev = {"CRITICAL": 0, "WARNING": 1, "INFO": 2}
    rows = sorted(db.scalars(q), key=lambda d: (sev.get(d.severity, 3), d.entity, d.local_key))
    return {"deltas": [delta_view(d) for d in rows], "lastRun": run_view(last) if last else None,
            "running": bool(_running.get("MASTERDATA"))}


class DeltaDecisionIn(BaseModel):
    accept: bool
    comment: str | None = Field(None, max_length=2000)


@router.post("/masterdata/eudamed/deltas/{delta_id}/decide")
def decide_delta(delta_id: str, body: DeltaDecisionIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(ra)) -> dict:
    d = db.get(MasterdataDelta, _uuid(delta_id))
    if not d:
        raise HTTPException(404, "Delta nicht gefunden")
    if not body.accept and not (body.comment or "").strip():
        raise HTTPException(422, "Begründung für Ablehnen erforderlich")
    try:
        eudamed.decide(db, d, accept=body.accept, comment=body.comment, actor=user.user_id,
                       actor_role=user.primary_role("RAReviewer", "PRRC", "Admin"))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    db.commit()
    return delta_view(d)


@router.post("/masterdata/eudamed/sync", status_code=202)
def sync_eudamed(user: User = Depends(admin)) -> dict:
    return _start_background("MASTERDATA", eudamed.run_masterdata, trigger="MANUAL", actor=user.user_id)


# =========================================================================== literature
@router.get("/literature/status")
def literature_status(db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> dict:
    from .settings import connector_settings

    return {"sources": ls.source_status(db), "running": bool(_running.get("LITERATURE")),
            "threshold": connector_settings().literature_confidence_threshold}


@router.get("/literature/hits")
def list_hits(status: str | None = None, classification: str | None = None, source: str | None = None,
              include_filtered: bool = False, case_id: str | None = None, limit: int = Query(300, le=2000),
              db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> list[dict]:
    q = select(LiteratureHit).order_by(LiteratureHit.created_at.desc())
    if status:
        q = q.where(LiteratureHit.status == status)
    elif not include_filtered:
        q = q.where(LiteratureHit.status.notin_(("FILTERED", "LIVE_RESULT")))
    if classification:
        q = q.where(LiteratureHit.classification == classification)
    if source:
        q = q.where(LiteratureHit.source == source.upper())
    rows = list(db.scalars(q.limit(limit)))
    if case_id:
        rows = [h for h in rows if case_id in (h.linked_case_ids or [])]
    return [ls.hit_view(h) for h in rows]


@router.get("/literature/hits/{hit_id}")
def get_hit(hit_id: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> dict:
    h = db.get(LiteratureHit, _uuid(hit_id))
    if not h:
        raise HTTPException(404, "Treffer nicht gefunden")
    cases = [{"caseId": str(c.case_id), "caseNumber": c.case_number, "title": c.title}
             for c in (db.get(Case, _uuid(x)) for x in (h.linked_case_ids or [])) if c]
    return {**ls.hit_view(h, full=True), "linkedCases": cases, "audit": _audit(db, "literature_hit", h.hit_id)}


@router.get("/literature/hits/{hit_id}/document")
def hit_document(hit_id: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> Response:
    h = db.get(LiteratureHit, _uuid(hit_id))
    if not h:
        raise HTTPException(404, "Treffer nicht gefunden")
    ext = "xml" if "xml" in (h.content_type or "") else "json"
    return _document(h.raw_document_ref, h.content_type, f"{h.source_id.replace(':', '-').replace('/', '_')[:60]}.{ext}")


class HitDecisionIn(BaseModel):
    action: str = Field(..., description="IMPORT | ACCEPT | DISCARD")
    reason: str | None = Field(None, max_length=4000)
    classification: str | None = None


@router.post("/literature/hits/{hit_id}/decide")
def decide_hit(hit_id: str, body: HitDecisionIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(reviewer)) -> dict:
    h = db.get(LiteratureHit, _uuid(hit_id))
    if not h:
        raise HTTPException(404, "Treffer nicht gefunden")
    if body.classification and body.classification not in ls.ROUTE:
        raise HTTPException(422, "ungültige Klassifikation")
    try:
        ls.decide(db, h, action=body.action, reason=body.reason, actor=user.user_id,
                  actor_role=user.primary_role("MedicalReviewer", "RAReviewer", "PRRC", "Admin"), classification=body.classification)
    except ValueError as exc:
        raise HTTPException(422 if "Begründung" in str(exc) or "unbekannt" in str(exc) else 409, str(exc)) from exc
    db.commit()
    return ls.hit_view(h, full=True)


class LinkCaseIn(BaseModel):
    caseId: str
    comment: str | None = Field(None, max_length=2000)


@router.post("/literature/hits/{hit_id}/link-case")
def link_hit(hit_id: str, body: LinkCaseIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(reviewer)) -> dict:
    h = db.get(LiteratureHit, _uuid(hit_id))
    c = db.get(Case, _uuid(body.caseId)) or db.scalar(select(Case).where(Case.case_number == body.caseId))
    if not h or not c:
        raise HTTPException(404, "Treffer oder Fall nicht gefunden")
    ls.link_case(db, h, c, actor=user.user_id, actor_role=user.primary_role(), comment=body.comment)
    db.commit()
    return ls.hit_view(h, full=True)


@router.post("/literature/search-now", status_code=202)
def literature_search_now(body: FetchIn | None = None, user: User = Depends(admin)) -> dict:
    srcs = [s.upper() for s in (body.sources if body and body.sources else [])] or None
    return _start_background("LITERATURE", ls.run_literature, srcs, trigger="MANUAL", actor=user.user_id, force=True)


class LiveSearchIn(BaseModel):
    query: str | None = Field(None, max_length=300)
    caseId: str | None = None
    sources: list[str] | None = None
    sinceDays: int = Field(1825, ge=7, le=7300)
    maxResults: int = Field(10, ge=1, le=25)


@router.post("/literature/live-search")
def literature_live_search(body: LiveSearchIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(reviewer)) -> dict:
    case = None
    if body.caseId:
        case = db.get(Case, _uuid(body.caseId)) if len(body.caseId) == 36 else db.scalar(select(Case).where(Case.case_number == body.caseId))
        if not case:
            raise HTTPException(404, "Fall nicht gefunden")
    if not (body.query or "").strip() and not case:
        raise HTTPException(422, "Suchbegriff oder Fall erforderlich")
    res = ls.live_search(db, query=(body.query or "").strip() or None, case=case, sources=body.sources,
                         since_days=body.sinceDays, max_results=body.maxResults, actor=user.user_id, actor_role=user.primary_role())
    db.commit()
    return {**res, "hits": [ls.hit_view(h, full=True) for h in res["hits"]],
            "case": {"caseId": str(case.case_id), "caseNumber": case.case_number} if case else None}


@router.get("/literature/profiles")
def list_profiles(db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> dict:
    if not lp.current_profiles(db):
        lp.ensure_default_profiles(db)
        db.commit()
    return {"profiles": [lp.profile_view(p) for p in lp.current_profiles(db)], "sources": [
        {"code": c, "name": s.name, "attribution": s.attribution} for c, s in SOURCES.items()]}


@router.get("/literature/profiles/{key}/versions")
def profile_versions(key: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> list[dict]:
    return [lp.profile_view(p) for p in lp.history(db, key)]


class ProfileIn(BaseModel):
    name: str | None = Field(None, max_length=200)
    active: bool | None = None
    deviceFamily: str | None = None
    emdnCode: str | None = None
    tradeNames: list[str] | None = None
    manufacturer: str | None = None
    deviceTerms: list[str] | None = None
    hazardTerms: list[str] | None = None
    sources: list[str] | None = None
    changeNote: str = Field(..., min_length=3, max_length=500)


@router.put("/literature/profiles/{key}")
def save_profile(key: str, body: ProfileIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(admin)) -> dict:
    data = body.model_dump(exclude={"changeNote"}, exclude_none=True)
    if not lp.get_profile(db, key) and not (data.get("tradeNames") or data.get("deviceTerms")):
        raise HTTPException(422, "Neues Profil braucht Handelsnamen oder Gerätetyp-Begriffe")
    p = lp.save_profile(db, key, data, actor=user.user_id, actor_role="Admin", change_note=body.changeNote)
    db.commit()
    return lp.profile_view(p)


# =========================================================================== runs
@router.get("/connectors/runs")
def list_runs(kind: str | None = None, source: str | None = None, limit: int = Query(50, le=500),
              db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> list[dict]:
    q = select(ConnectorRun).order_by(ConnectorRun.started_at.desc())
    if kind:
        q = q.where(ConnectorRun.kind == kind.upper())
    if source:
        q = q.where(ConnectorRun.source == source.upper())
    return [run_view(r) for r in db.scalars(q.limit(limit))]


def init_connectors() -> None:
    """Create connector tables (idempotent) – called after ``init_db`` in main.py."""
    try:
        ensure_tables()
    except Exception:  # noqa: BLE001 - keep the core app serving even if the connector tables cannot be created yet
        log.exception("connector tables could not be created")


def start_scheduler(stop: threading.Event) -> None:
    """Optional in-process background run for local/demo use (CONNECTOR_SCHEDULER_ENABLED=true). In Azure the
    Container Apps jobs do this. Literature is checked every few minutes and gated per source by its cadence;
    FSN and master data run when their interval (CONNECTOR_FSN_INTERVAL_HOURS / CONNECTOR_MASTERDATA_INTERVAL_HOURS) elapsed."""
    import os
    from datetime import datetime, timedelta, timezone

    if (os.environ.get("CONNECTOR_SCHEDULER_ENABLED") or "false").lower() != "true":
        return
    tick = int(os.environ.get("CONNECTOR_SCHEDULER_TICK_SECONDS", "300"))
    every = {"FSN": float(os.environ.get("CONNECTOR_FSN_INTERVAL_HOURS", "24")),
             "MASTERDATA": float(os.environ.get("CONNECTOR_MASTERDATA_INTERVAL_HOURS", "168"))}

    def due(db, kind: str) -> bool:
        last = db.scalars(select(ConnectorRun).where(ConnectorRun.kind == kind, ConnectorRun.status != "SKIPPED")
                          .order_by(ConnectorRun.started_at.desc())).first()
        if not last:
            return True
        at = last.started_at if last.started_at.tzinfo else last.started_at.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) - at >= timedelta(hours=every[kind])

    def loop():
        while not stop.wait(tick):
            for kind, fn in (("LITERATURE", lambda db: ls.run_literature(db, actor="scheduler")),
                             ("FSN", lambda db: fsn_service.run_fsn(db, actor="scheduler")),
                             ("MASTERDATA", lambda db: eudamed.run_masterdata(db, actor="scheduler"))):
                if _running.get(kind):
                    continue
                try:
                    with _EXEC_LOCK, session_scope() as db:
                        if kind == "LITERATURE" or due(db, kind):
                            _running[kind] = True
                            fn(db)
                except Exception:  # noqa: BLE001
                    log.exception("scheduled %s run failed", kind)
                finally:
                    _running[kind] = False

    threading.Thread(target=loop, daemon=True, name="connector-scheduler").start()
    log.info("connector scheduler started (tick %ss)", tick)
