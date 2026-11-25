"""REST API (concept 11.1) – all routes under /api."""
from __future__ import annotations

import hashlib
import logging
import statistics
import threading
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from . import audit, extraction, fabric_analytics, views
from .auth import DEMO_USERS, READ_ROLES, User, current_user, require_roles
from .config import get_settings
from .database import get_db, session_scope
from .errors import ApiError, german
from .gateway_auth import verify_gateway_signature
from .models import (Actor, AgentAssessment, Alert, AuditEvent, Case, Certificate, Deadline, DeviceMaster, RegulatoryReport, ReportabilityDecision,
                     ReviewDecision, Signal, Submission, utcnow)
from .schemas import (AckIn, ApproveIn, AwarenessClarificationIn, CloseIn, FollowUpIn, MasterSyncIn, MedicalReviewIn,
                      PeriodicReportIn, RaReviewIn, ReportUpdateIn, SignalIn, rule_category)
from .services import (casefields, documents, evaldata, gateway, infogaps, knowledge, links, masterdata, periodic, pipeline,
                       reviews, submissions)
from .agents.tools import not_eval
from .services.workflow import CLOSED_STATES, WorkflowError

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api")
reader = require_roles(*READ_ROLES)


def _uuid(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(value))
    except ValueError as exc:
        raise HTTPException(404, "not found") from exc


def _case(db: Session, case_id: str) -> Case:
    c = None
    try:
        c = db.get(Case, uuid.UUID(case_id))
    except ValueError:
        c = db.scalar(select(Case).where(Case.case_number == case_id))
    if c is None:
        raise HTTPException(404, f"case {case_id} not found")
    return c


def _report(db: Session, report_id: str) -> RegulatoryReport:
    rep = db.get(RegulatoryReport, _uuid(report_id))
    if rep is None:
        raise HTTPException(404, f"report {report_id} not found")
    return rep


def _wf(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except WorkflowError as exc:
        raise ApiError(exc.status_code, str(exc), detail_de=getattr(exc, "detail_de", None) or german(str(exc)),
                       code=getattr(exc, "code", None), **(getattr(exc, "extra", None) or {})) from exc


# --------------------------------------------------------------------------------------------- health / me
@router.get("/health", tags=["system"])
def health(db: Session = Depends(get_db, scope="function")) -> dict:
    s = get_settings()
    try:
        db.execute(select(1))
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "database": db.bind.dialect.name if db.bind else None, "databaseOk": db_ok,
            "agentProvider": s.agent_provider, "authMode": s.auth_mode, "appEnv": s.app_env, "gatewayUrl": s.gateway_url,
            "version": "0.2.0"}


@router.get("/me", tags=["user"])
def me(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)) -> dict:
    from . import i18n

    i18n.remember_user(db, user)
    db.flush()
    return {"id": user.user_id, "displayName": user.name, "email": user.email, "roles": user.roles, "authMode": user.auth_mode}


@router.get("/users/directory", tags=["user"])
def user_directory(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)) -> dict[str, str]:
    """user id -> display name (demo users + signed-in Entra users) so the UI shows names instead of object IDs."""
    from .auth import DEMO_USERS
    from .models import UserPreference

    out = {uid: u.name for uid, u in DEMO_USERS.items()}
    for row in db.scalars(select(UserPreference).where(UserPreference.display_name.is_not(None))):
        out[row.user_id] = row.display_name
    out.setdefault(user.user_id, user.name)
    return out


@router.get("/me/preferences", tags=["user"])
def get_preferences(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)) -> dict:
    """Per-user UI preferences. ``language`` is null until the user chose one (UI default: en)."""
    from . import i18n

    return {"language": i18n.get_user_language(db, user.user_id), "defaultLanguage": i18n.DEFAULT_LANG,
            "languages": list(i18n.LANGUAGES), "agentOutputLanguage": i18n.system_agent_language(db)}


@router.put("/me/preferences", tags=["user"])
def put_preferences(body: dict, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)) -> dict:
    from . import i18n

    lang = i18n.normalize((body or {}).get("language"))
    if not lang:
        raise ApiError(422, f"unsupported language, use one of {list(i18n.LANGUAGES)}", code="UNSUPPORTED_LANGUAGE",
                       detail_de=f"Nicht unterstützte Sprache – erlaubt: {', '.join(i18n.LANGUAGES)}.")
    i18n.set_user_language(db, user.user_id, lang)
    db.flush()
    return {"language": lang, "defaultLanguage": i18n.DEFAULT_LANG, "languages": list(i18n.LANGUAGES),
            "agentOutputLanguage": i18n.system_agent_language(db)}


@router.get("/settings/language", tags=["system"])
def get_language_settings(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)) -> dict:
    """System/tenant language settings: agent output language for new assessments and default report language."""
    from . import i18n

    return {"agentOutputLanguage": i18n.system_agent_language(db), "reportLanguage": i18n.system_report_language(db),
            "languages": list(i18n.LANGUAGES)}


@router.put("/settings/language", tags=["system"])
def put_language_settings(body: dict, db: Session = Depends(get_db, scope="function"),
                          user: User = Depends(require_roles("Admin"))) -> dict:
    from . import i18n

    changes = {}
    for field, key in (("agentOutputLanguage", i18n.SETTING_AGENT_LANG), ("reportLanguage", i18n.SETTING_REPORT_LANG)):
        if field in (body or {}):
            lang = i18n.normalize(body[field])
            if not lang:
                raise ApiError(422, f"unsupported language for {field}", code="UNSUPPORTED_LANGUAGE",
                               detail_de=f"Nicht unterstützte Sprache für {field}.")
            before = i18n.get_setting(db, key)
            i18n.set_setting(db, key, lang, user.user_id)
            changes[field] = {"before": before, "after": lang}
    if changes:
        audit.record(db, "SETTING_CHANGED", "app_setting", None, actor=user.user_id, actor_type="HUMAN",
                     actor_role="Admin", payload={"changes": changes})
    db.flush()
    return get_language_settings(db, user)


@router.get("/me/demo-users", tags=["user"])
def demo_users() -> list[dict]:
    if get_settings().auth_mode != "demo":
        return []
    return [{"id": u.user_id, "displayName": u.name, "email": u.email, "roles": u.roles} for u in DEMO_USERS.values()]


# --------------------------------------------------------------------------------------------- signals
_PROCESS_LOCK = threading.Lock()  # serialises background pipelines (case numbering, SQLite writers)


def _fail_linked_case(signal_id: str | None, case_id: str | None, exc: Exception) -> None:
    """Background exception: the signal is FAILED and a linked case goes to AI_FAILED (never an empty review)."""
    from .models import CaseSignal

    with session_scope() as db:
        case = db.get(Case, _uuid(case_id)) if case_id else None
        if signal_id:
            sig = db.get(Signal, _uuid(signal_id))
            if sig is not None:
                sig.status = "FAILED"
                audit.record(db, "SIGNAL_PROCESSING_FAILED", "signal", sig.signal_id, actor="system", actor_type="SYSTEM",
                             payload={"error": f"{type(exc).__name__}: {exc}"[:1000]})
                link = db.scalar(select(CaseSignal).where(CaseSignal.signal_id == sig.signal_id))
                case = case or (db.get(Case, link.case_id) if link else None)
        if case is not None:
            try:
                pipeline.mark_case_ai_failed(db, case, f"{type(exc).__name__}: {exc}")
            except Exception:  # noqa: BLE001
                log.exception("could not mark case %s as AI_FAILED", case.case_number)


def _process_in_background(signal_id: str) -> None:
    with _PROCESS_LOCK:
        try:
            with session_scope() as db:
                db.info["step_commit"] = True
                pipeline.process_queued_signal(db, signal_id)
        except Exception as exc:  # noqa: BLE001
            log.exception("background processing of signal %s failed", signal_id)
            _fail_linked_case(signal_id, None, exc)


def _rerun_in_background(case_id: str) -> None:
    with _PROCESS_LOCK:
        try:
            with session_scope() as db:
                db.info["step_commit"] = True
                pipeline.run_case_ai(db, case_id)
        except Exception as exc:  # noqa: BLE001
            log.exception("background AI re-run of case %s failed", case_id)
            _fail_linked_case(None, case_id, exc)


def recover_stale_work() -> dict:
    """Lost background jobs (restart, in-memory queue): re-queue signals without case, fail-safe stuck cases.
    Skipped while a pipeline is running in this process (queued work would be mistaken for lost work)."""
    if _PROCESS_LOCK.locked():
        return {"requeuedSignals": [], "failedCases": [], "skipped": "pipeline busy"}
    with session_scope() as db:
        sigs, cases = pipeline.stale_work(db)
        for c in cases:
            pipeline.mark_case_ai_failed(db, c, "background job lost (restart/timeout)")
        failed = [c.case_number for c in cases]
    for sid in sigs:
        threading.Thread(target=_process_in_background, args=(sid,), daemon=True, name=f"requeue-{sid[:8]}").start()
    if sigs or failed:
        log.warning("recovered stale work: requeued signals %s, cases set to AI_FAILED %s", sigs, failed)
    return {"requeuedSignals": sigs, "failedCases": failed}


def _ingest(db: Session, data: dict, user: User, background: BackgroundTasks | None = None) -> dict:
    defer = background is not None and get_settings().signal_processing == "async"
    sig, _ = pipeline.ingest_signal(db, data, actor=user.user_id, actor_role=user.primary_role(), defer=defer)
    db.flush()
    if defer:
        background.add_task(_process_in_background, str(sig.signal_id))
    return views.signal_view(db, sig)


@router.get("/signals", tags=["signals"])
def list_signals(include_historical: bool = False, include_eval: bool = False, limit: int = Query(200, le=1000),
                 db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> list[dict]:
    stmt = select(Signal).order_by(Signal.created_at.desc()).limit(limit)
    if not include_historical:
        stmt = stmt.where(Signal.is_historical == False)
    if not include_eval:
        stmt = stmt.where(not_eval(Signal.is_eval_data))
    return [views.signal_view(db, s) for s in db.scalars(stmt)]


@router.post("/signals", status_code=201, tags=["signals"])
def create_signal(body: SignalIn, background: BackgroundTasks, db: Session = Depends(get_db, scope="function"),
                  user: User = Depends(require_roles("MedicalReviewer", "RAReviewer", "PRRC", "Admin"))) -> dict:
    return _ingest(db, body.normalized(), user, background)


def _store_raw(name: str, raw: bytes, sha: str) -> str:
    s = get_settings()
    if s.storage_account_url:
        try:
            from azure.identity import DefaultAzureCredential
            from azure.storage.blob import BlobServiceClient

            blob = f"{datetime.now(timezone.utc):%Y/%m/%d}/{sha[:12]}-{name}"
            BlobServiceClient(s.storage_account_url, credential=DefaultAzureCredential()) \
                .get_blob_client(s.storage_container_signals, blob).upload_blob(raw, overwrite=True)
            return f"{s.storage_account_url.rstrip('/')}/{s.storage_container_signals}/{blob}"
        except Exception as exc:  # noqa: BLE001
            log.warning("blob upload failed, falling back to local storage: %s", exc)
    target = s.local_storage_dir / s.storage_container_signals / f"{sha[:12]}-{name}"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    return f"local://{s.storage_container_signals}/{target.name}"


@router.post("/signals/upload", status_code=201, tags=["signals"])
async def upload_signal(background: BackgroundTasks, file: UploadFile = File(...), sourceType: str | None = Form(None), source_type: str | None = Form(None),
                        jurisdiction: str | None = Form(None), awarenessDate: str | None = Form(None),
                        awareness_date: str | None = Form(None), title: str | None = Form(None), db: Session = Depends(get_db, scope="function"),
                        user: User = Depends(require_roles("MedicalReviewer", "RAReviewer", "PRRC", "Admin"))) -> dict:
    raw = await file.read()
    if len(raw) > 20 * 1024 * 1024:
        raise HTTPException(413, "file too large (max 20 MB)")
    name = (file.filename or "upload.txt").replace("/", "_").replace("\\", "_")
    ext = extraction.extract_document(name, file.content_type or "", raw, sourceType or source_type)
    text, meta = ext.text, ext.meta
    if not text.strip():
        raise HTTPException(422, "no text could be extracted from the document")
    sha = hashlib.sha256(raw).hexdigest()
    ref = _store_raw(name, raw, sha)
    body = SignalIn.model_validate({"sourceType": sourceType or source_type or "HOSPITAL", "jurisdiction": jurisdiction,
                                    "awarenessDate": awarenessDate or awareness_date, "title": title or meta.get("subject") or name,
                                    "documentText": text})
    data = body.normalized()
    data.update(raw_document_ref=ref, content_type=file.content_type or "text/plain", raw_sha256=sha, narrative=text,
                original_filename=name, title_source="explicit" if title else ("subject" if meta.get("subject") else "filename"))
    data["document_text"] = None
    data["extraction"] = ext.to_dict()
    return _ingest(db, data, user, background)


@router.get("/signals/{signal_id}", tags=["signals"])
def get_signal(signal_id: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> dict:
    s = db.get(Signal, _uuid(signal_id))
    if s is None:
        raise HTTPException(404, "signal not found")
    return views.signal_view(db, s)


def _signal(db: Session, signal_id: str) -> Signal:
    s = db.get(Signal, _uuid(signal_id))
    if s is None:
        raise HTTPException(404, "signal not found")
    return s


@router.get("/signals/{signal_id}/source", tags=["signals"])
def signal_source(signal_id: str, db: Session = Depends(get_db, scope="function"),
                  user: User = Depends(require_roles(*documents.DOCUMENT_ROLES))) -> dict:
    """Original document metadata + extracted text/fields (or raw signal data for JSON injects). Audited DOCUMENT_VIEWED."""
    return documents.source_view(db, _signal(db, signal_id), user)


@router.get("/signals/{signal_id}/document", tags=["signals"])
def signal_document(signal_id: str, download: bool = False, db: Session = Depends(get_db, scope="function"),
                    user: User = Depends(require_roles(*documents.DOCUMENT_ROLES))) -> Response:
    res = documents.document_response(db, _signal(db, signal_id), user, download)
    if res is None:
        raise ApiError(404, "no original document for this signal", detail_de="Zu diesem Signal liegt kein Originaldokument vor.")
    raw, media, name = res
    safe = name.encode("ascii", "replace").decode().replace('"', "")
    disp = "attachment" if download else "inline"
    return Response(raw, media_type=media, headers={"Content-Disposition": f'{disp}; filename="{safe}"',
                                                    "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


# --------------------------------------------------------------------------------------------- cases
@router.get("/cases", tags=["cases"])
def list_cases(status: str | None = None, jurisdiction: str | None = None, device_family: str | None = None,
               criticality: str | None = None, deadline_within_days: int | None = None, q: str | None = None,
               include_closed: bool = True, include_eval: bool = False, db: Session = Depends(get_db, scope="function"),
               user: User = Depends(reader)) -> list[dict]:
    stmt = select(Case).order_by(Case.updated_at.desc())
    if not include_eval:
        stmt = stmt.where(not_eval(Case.is_eval_data))
    if status:
        stmt = stmt.where(Case.status == status.upper())
    elif not include_closed:
        stmt = stmt.where(Case.status.notin_(CLOSED_STATES))
    if jurisdiction:
        stmt = stmt.where(Case.jurisdiction == jurisdiction.upper())
    if device_family:
        stmt = stmt.where(Case.device_family == periodic.family_name(device_family))
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Case.case_number.ilike(like), Case.title.ilike(like), Case.event_description.ilike(like)))
    out = []
    for c in db.scalars(stmt):
        v = views.case_summary(db, c)
        if criticality:
            crit = criticality.upper()
            if v["criticality"] != crit and v["ruleCategory"] != rule_category(crit):
                continue
        if deadline_within_days is not None:
            nd = v["nextDeadline"]
            if not nd or datetime.fromisoformat(nd["dueDate"]) > utcnow() + timedelta(days=deadline_within_days):
                continue
        out.append(v)
    return out


@router.get("/cases/{case_id}", tags=["cases"])
def get_case(case_id: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> dict:
    return views.case_detail(db, _case(db, case_id), user)


@router.post("/cases/{case_id}/medical-review", tags=["reviews"])
def medical_review(case_id: str, body: MedicalReviewIn, db: Session = Depends(get_db, scope="function"),
                   user: User = Depends(require_roles("MedicalReviewer"))) -> dict:
    c = _wf(reviews.medical_review, db, _case(db, case_id), body, user)
    db.flush()
    return views.case_detail(db, c, user)


@router.post("/cases/{case_id}/ra-review", tags=["reviews"])
def ra_review(case_id: str, body: RaReviewIn, db: Session = Depends(get_db, scope="function"),
              user: User = Depends(require_roles("RAReviewer", "PRRC"))) -> dict:
    c = _wf(reviews.ra_review, db, _case(db, case_id), body, user)
    db.flush()
    return views.case_detail(db, c, user)


@router.post("/cases/{case_id}/awareness-clarification", tags=["reviews"])
def awareness_clarification(case_id: str, body: AwarenessClarificationIn, db: Session = Depends(get_db, scope="function"),
                            user: User = Depends(require_roles("RAReviewer", "PRRC"))) -> dict:
    """M3a: RA/PRRC clarifies whether awareness of a potentially reportable incident exists (no status/deadline change)."""
    c = _wf(infogaps.decide_clarification, db, _case(db, case_id), body, user)
    db.flush()
    return views.case_detail(db, c, user)


@router.post("/cases/{case_id}/close", tags=["cases"])
def close_case(case_id: str, body: CloseIn, db: Session = Depends(get_db, scope="function"),
               user: User = Depends(require_roles("RAReviewer", "PRRC"))) -> dict:
    c = _wf(submissions.close_case, db, _case(db, case_id), body.justification, user)
    db.flush()
    return views.case_detail(db, c, user)


def _role_of(user: User, roles: tuple[str, ...]) -> str | None:
    return next((r for r in roles if r in user.roles), None)


def _justification(body: dict | None) -> str:
    j = ((body or {}).get("justification") or "").strip()
    if not j:
        raise ApiError(422, "justification required", detail_de="Eine Begründung ist erforderlich.")
    return j


def _start_rerun(db: Session, c: Case, background: BackgroundTasks, body: dict | None, user: User, kind: str) -> dict:
    b = body or {}
    if b.get("language") is not None:  # per-case agent output language (applies to this and later runs)
        from . import i18n

        lang = i18n.normalize(b.get("language"))
        if not lang:
            raise ApiError(422, "unsupported language", code="UNSUPPORTED_LANGUAGE", detail_de="Nicht unterstützte Sprache.")
        if lang != c.output_language:
            audit.record(db, "CASE_LANGUAGE_SET", "case", c.case_id, case_id=c.case_id, actor=user.user_id,
                         actor_type="HUMAN", payload={"before": c.output_language, "after": lang})
            c.output_language = lang
    _wf(pipeline.request_rerun, db, c, actor=user.user_id, justification=_justification(b),
        actor_role=_role_of(user, ("MedicalReviewer", "RAReviewer", "Admin")), kind=kind,
        from_step=b.get("fromStep") or b.get("from_step") if kind == "AI_RERUN" else None,
        confirm_reset_review=bool(b.get("confirmResetReview") or b.get("confirm_reset_review")))
    db.flush()
    out = views.case_detail(db, c, user)
    if get_settings().signal_processing == "async":
        db.commit()
        background.add_task(_rerun_in_background, str(c.case_id))
    else:
        _wf(pipeline.run_case_ai, db, c.case_id)
        db.flush()
        out = views.case_detail(db, c, user)
    return out


@router.post("/cases/{case_id}/rerun-ai", status_code=202, tags=["cases"])
def rerun_ai(case_id: str, background: BackgroundTasks, body: dict | None = None,
             db: Session = Depends(get_db, scope="function"),
             user: User = Depends(require_roles("MedicalReviewer", "RAReviewer", "Admin"))) -> dict:
    """Re-run the AI analysis as a new versioned run (optionally partial ``fromStep`` MEDICAL|CORRELATION|RISK).
    Manual corrections stay authoritative. If a review decision exists, ``confirmResetReview`` is required (409)."""
    return _start_rerun(db, _case(db, case_id), background, body, user, "AI_RERUN")


@router.post("/cases/{case_id}/rerun-extraction", status_code=202, tags=["cases"])
def rerun_extraction(case_id: str, background: BackgroundTasks, body: dict | None = None,
                     db: Session = Depends(get_db, scope="function"),
                     user: User = Depends(require_roles("MedicalReviewer", "RAReviewer", "Admin"))) -> dict:
    """Re-extract the original + follow-up documents (current CU configuration), then run the full AI analysis."""
    c = _case(db, case_id)
    sig = pipeline._primary_signal(db, c)
    if not any(s is not None and s.raw_document_ref for s in [sig, *pipeline.follow_up_signals(db, c)]):
        raise ApiError(409, "no stored document to re-extract",
                       detail_de="Kein Originaldokument vorhanden – Extraktion kann nicht neu gestartet werden "
                                 "(JSON-Signal). Bitte KI-Bewertung neu starten oder ein Dokument nachreichen.")
    return _start_rerun(db, c, background, body, user, "EXTRACTION_RERUN")


@router.post("/cases/{case_id}/documents", status_code=201, tags=["cases"])
async def add_case_document(case_id: str, file: UploadFile = File(...), justification: str | None = Form(None),
                            sourceType: str | None = Form(None), fulfillsItems: str | None = Form(None),
                            db: Session = Depends(get_db, scope="function"),
                            user: User = Depends(require_roles("MedicalReviewer", "RAReviewer", "Admin"))) -> dict:
    """Follow-up information: attach a further document to an existing case (new signal, link type FOLLOW_UP).
    It is extracted immediately; it enters the AI assessment with "Extraktion neu starten"/"KI-Bewertung neu starten".
    ``fulfillsItems`` (comma-separated ``missingInformationItems`` keys) marks requested information as RECEIVED."""
    from .models import CaseSignal
    from .services import casefields as cf
    from .services import workflow

    c = _case(db, case_id)
    if c.case_type != "INCIDENT" or c.status not in (*cf.EDIT_STATES, "TRIAGED"):
        raise ApiError(409, f"documents cannot be added in status {c.status}",
                       detail_de="Folgedokumente können nur zu Vorkommnisfällen im Review hinzugefügt werden.")
    j = _justification({"justification": justification})
    valid, item_labels = _wf(infogaps.known_keys, db, c)
    fulfills = _wf(infogaps.check_keys, infogaps.normalize_keys(fulfillsItems), valid, "fulfillsItems")
    raw = await file.read()
    if len(raw) > 20 * 1024 * 1024:
        raise ApiError(413, "file too large (max 20 MB)", detail_de="Datei zu groß (max. 20 MB).")
    if not raw:
        raise ApiError(422, "empty file", detail_de="Die Datei ist leer.")
    name = (file.filename or "followup.txt").replace("/", "_").replace("\\", "_")
    primary = pipeline._primary_signal(db, c)
    src = sourceType or (primary.source if primary else "HOSPITAL")
    ext = extraction.extract_document(name, file.content_type or "", raw, src)
    sha = hashlib.sha256(raw).hexdigest()
    ref = _store_raw(name, raw, sha)
    from .agents.pii import redact

    text, pii = redact(ext.text or "")
    sig = Signal(source=src, external_ref=f"FUP-{c.case_number}-{sha[:8]}", title=f"Folgeinformation: {name}"[:300],
                 narrative=text or None, jurisdiction=c.jurisdiction, country=primary.country if primary else None,
                 awareness_date=datetime.now(timezone.utc), status="FOLLOW_UP", raw_document_ref=ref,
                 content_type=file.content_type or "application/octet-stream", raw_sha256=sha, pii_redactions=pii,
                 device_id=c.device_id, lot_id=c.lot_id,
                 # same event as the primary signal: excluded from rates/trends/periodic counts (no double counting)
                 duplicate_of_signal_id=primary.signal_id if primary else None,
                 submitted_fields={"narrative": text, "extraction": ext.to_dict(), "source": src,
                                   **({"fulfills_items": fulfills,
                                       "fulfills_labels": {k: v for k, v in item_labels.items() if k in fulfills}}
                                      if fulfills else {})},
                 extraction_meta={"method": ext.method, "documentKind": ext.document_kind, "reason": ext.reason,
                                  "analyzer": ext.analyzer, "model": ext.model})
    db.add(sig)
    db.flush()
    db.add(CaseSignal(case_id=c.case_id, signal_id=sig.signal_id, link_type="FOLLOW_UP"))
    audit.record(db, "FOLLOWUP_DOCUMENT_ADDED", "signal", sig.signal_id, case_id=c.case_id, actor=user.user_id,
                 actor_type="USER", actor_role=_role_of(user, ("MedicalReviewer", "RAReviewer", "Admin")), justification=j,
                 payload={"file_name": name, "sha256": sha, "content_type": file.content_type, "size": len(raw),
                          "extraction_method": ext.method, "chars": len(text or ""), "pii_redactions": pii,
                          "fulfills_items": fulfills})
    if c.status == "INFO_REQUESTED":
        _wf(workflow.transition, db, c, "MEDICAL_REVIEW", actor=user.user_id, actor_type="USER",
            actor_role=_role_of(user, ("MedicalReviewer", "RAReviewer", "Admin")), justification=j,
            payload={"reason": "FOLLOWUP_INFORMATION_RECEIVED", "signal_id": str(sig.signal_id)})
    db.flush()
    db.expire(c, ["signals"])
    return {"signal": views.signal_view(db, sig), "case": views.case_detail(db, c, user)}


@router.post("/cases/{case_id}/manual-assessment", tags=["cases"])
def manual_assessment(case_id: str, body: dict | None = None, db: Session = Depends(get_db, scope="function"),
                      user: User = Depends(require_roles("MedicalReviewer"))) -> dict:
    """AI_FAILED -> MEDICAL_REVIEW without AI: the Medical Reviewer assesses manually (category mandatory)."""
    from .services import workflow

    c = _case(db, case_id)
    if c.status != "AI_FAILED":
        raise ApiError(409, f"case is {c.status}; manual assessment only from AI_FAILED",
                       detail_de="Manuelle Bewertung ist nur im Status „KI-Analyse fehlgeschlagen“ möglich.")
    c.manual_assessment_required = True
    _wf(workflow.transition, db, c, "MEDICAL_REVIEW", actor=user.user_id, actor_type="USER", actor_role="MedicalReviewer",
        justification=_justification(body), payload={"reason": "MANUAL_ASSESSMENT_WITHOUT_AI",
                                                     "failed_agents": (c.proposal or {}).get("failed_agents")})
    db.flush()
    return views.case_detail(db, c, user)


@router.patch("/cases/{case_id}/fields", tags=["cases"])
def patch_case_fields(case_id: str, body: dict, db: Session = Depends(get_db, scope="function"),
                      user: User = Depends(require_roles(*casefields.EDIT_ROLES))) -> dict:
    """Correct case/signal master data (justification mandatory; ledger event CASE_FIELDS_CORRECTED)."""
    c = _case(db, case_id)
    res = _wf(casefields.update_fields, db, c, body.get("changes") or {}, body.get("justification") or "", user=user,
              confirm_deadline_change=bool(body.get("confirmDeadlineChange")),
              reason_codes=body.get("reasonCodes") or body.get("reason_codes"),
              reason_code=body.get("reasonCode") or body.get("reason_code"),
              reason_text=body.get("reasonText") or body.get("reason_text"))
    db.flush()
    return {**views.case_detail(db, c, user), "rerunRecommended": res["rerunRecommended"],
            "deadlineImpact": res.get("deadlineImpact"), "changedFields": res["changed"]}


@router.get("/cases/{case_id}/links", tags=["cases"])
def get_case_links(case_id: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> list[dict]:
    c = _case(db, case_id)
    return [views.link_view(db, x) for x in links.case_links(db, c)]


@router.post("/cases/{case_id}/links", status_code=201, tags=["cases"])
def add_case_link(case_id: str, body: dict, db: Session = Depends(get_db, scope="function"),
                  user: User = Depends(require_roles(*links.LINK_ROLES))) -> dict:
    c = _case(db, case_id)
    x = _wf(links.add_link, db, c, target_type=body.get("targetType") or "", target_id=str(body.get("targetId") or ""),
            link_type=body.get("linkType") or "", justification=body.get("justification") or "", user=user,
            target_label=body.get("targetLabel"))
    db.flush()
    return views.link_view(db, x)


@router.post("/cases/{case_id}/links/{link_id}/remove", tags=["cases"])
def remove_case_link(case_id: str, link_id: str, body: dict | None = None, db: Session = Depends(get_db, scope="function"),
                     user: User = Depends(require_roles(*links.LINK_ROLES))) -> dict:
    c = _case(db, case_id)
    x = _wf(links.remove_link, db, c, link_id, (body or {}).get("justification") or "", user)
    db.flush()
    return views.link_view(db, x)


def _report_pdf(db: Session, rep: RegulatoryReport, user: User, lang: str | None = None) -> Response:
    from . import i18n
    from .reporting.pdf import default_pdf_language, render_report_pdf

    if lang is not None and not i18n.normalize(lang):
        raise ApiError(422, "unsupported language", code="UNSUPPORTED_LANGUAGE", detail_de="Nicht unterstützte Sprache.")
    pdf_lang = i18n.normalize(lang) or default_pdf_language(rep.report_type or "", i18n.system_report_language(db))

    c = db.get(Case, rep.case_id) if rep.case_id else None
    subs = list(db.scalars(select(Submission).where(Submission.report_id == rep.report_id).order_by(Submission.submitted_at)))
    last = db.scalars(select(AuditEvent).where(AuditEvent.object_id == str(rep.report_id))
                      .order_by(AuditEvent.event_time.desc())).first()
    from .reporting import imdrf_terms, payload_codes

    names = i18n.user_names(db, [rep.created_by, rep.updated_by, rep.approved_by, user.user_id])
    pdf = render_report_pdf(rep, case_number=c.case_number if c else None, submissions=subs,
                            ledger_hash=last.record_hash if last else None, generated_by=names.get(user.user_id, user.user_id),
                            lang=pdf_lang, terms=imdrf_terms(db, payload_codes(rep.payload or {})), names=names)
    sha = hashlib.sha256(pdf).hexdigest()
    audit.record(db, "REPORT_PDF_DOWNLOADED", "regulatory_report", str(rep.report_id), case_id=rep.case_id, actor=user.user_id,
                 actor_type="USER", actor_role=user.roles[0] if user.roles else None,
                 payload={"report_type": rep.report_type, "version": rep.version, "status": rep.status, "sha256": sha,
                          "bytes": len(pdf), "draft": rep.approved_at is None, "language": pdf_lang})
    ref = (c.case_number + "_") if c else ""
    name = f"Cohors_{rep.report_type}_{ref}{str(rep.report_id)[:8]}_v{rep.version}.pdf"
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Content-SHA256": sha,
                             "Access-Control-Expose-Headers": "X-Content-SHA256, Content-Disposition"})


@router.get("/cases/{case_id}/reports/{report_id}/pdf", tags=["reports"])
def case_report_pdf(case_id: str, report_id: str, lang: str | None = None, db: Session = Depends(get_db, scope="function"),
                    user: User = Depends(reader)) -> Response:
    c, rep = _case(db, case_id), _report(db, report_id)
    if rep.case_id != c.case_id:
        raise HTTPException(404, "report does not belong to case")
    return _report_pdf(db, rep, user, lang)


@router.get("/cases/{case_id}/reports", tags=["reports"])
def list_case_reports(case_id: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> list[dict]:
    return [views.report_view(db, r, user) for r in submissions.case_reports(db, _case(db, case_id))]


@router.get("/cases/{case_id}/reports/{report_id}", tags=["reports"])
def get_case_report(case_id: str, report_id: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> dict:
    c, rep = _case(db, case_id), _report(db, report_id)
    if rep.case_id != c.case_id:
        raise HTTPException(404, "report does not belong to case")
    return views.report_view(db, rep, user)


@router.put("/cases/{case_id}/reports/{report_id}", tags=["reports"])
def update_case_report(case_id: str, report_id: str, body: ReportUpdateIn, db: Session = Depends(get_db, scope="function"),
                       user: User = Depends(require_roles("RAReviewer", "PRRC"))) -> dict:
    rep = _wf(submissions.update_report, db, _case(db, case_id), _report(db, report_id), sections=body.sections,
              payload=body.payload, justification=body.justification, user=user)
    db.flush()
    return views.report_view(db, rep, user)


@router.post("/cases/{case_id}/reports/{report_id}/approve", tags=["reports"])
def approve_case_report(case_id: str, report_id: str, body: ApproveIn | None = None, db: Session = Depends(get_db, scope="function"),
                        user: User = Depends(require_roles("PRRC"))) -> dict:
    body = body or ApproveIn()
    rep = _wf(submissions.approve_report, db, _case(db, case_id), _report(db, report_id), body.comment, user,
              acknowledge_incomplete=body.acknowledge_incomplete, incomplete_justification=body.incomplete_justification)
    db.flush()
    return views.report_view(db, rep, user)


@router.post("/cases/{case_id}/reports/{report_id}/follow-up", tags=["reports"], status_code=201)
def create_follow_up_report(case_id: str, report_id: str, body: FollowUpIn, db: Session = Depends(get_db, scope="function"),
                            user: User = Depends(require_roles("RAReviewer", "PRRC"))) -> dict:
    """Linked follow-up/final MIR on the acknowledged latest report of its chain (Eval2 contract §3.6)."""
    c, parent = _case(db, case_id), _report(db, report_id)
    rep = _wf(submissions.create_follow_up, db, c, parent, body.report_type, body.reason, user)
    db.flush()
    return views.report_view(db, rep, user)


@router.post("/cases/{case_id}/reports/{report_id}/submit", tags=["reports"])
def submit_case_report(case_id: str, report_id: str, db: Session = Depends(get_db, scope="function"),
                       user: User = Depends(require_roles("RAReviewer", "PRRC"))) -> dict:
    rep = _report(db, report_id)
    _wf(submissions.submit_report, db, _case(db, case_id), rep, user)
    db.flush()
    return views.report_view(db, rep, user)


@router.get("/cases/{case_id}/audit", tags=["audit"])
def case_audit(case_id: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> list[dict]:
    c = _case(db, case_id)
    report_ids = [str(r) for r in db.scalars(select(RegulatoryReport.report_id).where(RegulatoryReport.case_id == c.case_id))]
    # include signal-level events (SIGNAL_RECEIVED, intake AGENT_RUN) recorded before the case existed
    signal_ids = [cs.signal_id for cs in c.signals]
    intake_ids = [str(a) for a in db.scalars(select(AgentAssessment.assessment_id).where(
        AgentAssessment.signal_id.in_(signal_ids), AgentAssessment.case_id.is_(None)))] if signal_ids else []
    related = report_ids + [str(s) for s in signal_ids] + intake_ids
    stmt = select(AuditEvent).where(or_(AuditEvent.case_id == c.case_id, AuditEvent.object_id == str(c.case_id),
                                        AuditEvent.object_id.in_(related) if related else False)) \
        .order_by(AuditEvent.audit_event_id)
    return [views.audit_view(e) for e in db.scalars(stmt)]


# --------------------------------------------------------------------------------------------- audit / ledger
@router.get("/audit/verify", tags=["audit"])
@router.post("/audit/verify", tags=["audit"], include_in_schema=False)
def verify_ledger(db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> dict:
    r = audit.verify(db)
    chain, ledger = r["hash_chain"], r["ledger"]
    ok = r["valid"]
    fresh = bool(ledger.get("fresh_digest"))
    if ok:
        msg = f"Ledger konsistent: {chain['events']} Audit-Events, Hash-Kette und {ledger.get('method')} erfolgreich geprüft."
        if fresh:
            msg += (" Geprüft gegen einen frisch erzeugten Digest (keine Digest-Ablage, kein externer Anker): "
                    "belegt die innere Konsistenz, nicht die Unverändertheit gegenüber einem extern gesicherten Stand.")
        if chain.get("warnings"):
            msg += (f" Hinweis: {len(chain['warnings'])} Verzweigung(en) der Hash-Kette durch nebenläufige Schreibvorgänge "
                    "(alle Hashes intakt, keine Manipulation).")
    elif ledger.get("error"):
        anchor = "einen frisch erzeugten Digest" if fresh else "die gespeicherten Digests (Digest-Ablage)"
        msg = f"Ledger nicht verifiziert. Die Prüfung gegen {anchor} ist fehlgeschlagen: {ledger['error']}"
    else:
        first = (chain["issues"] or [{}])[0]
        msg = f"Integritätsverletzung erkannt: {first.get('issue')} (Event {first.get('audit_event_id')})"
    digest = ledger.get("digest") or {}
    return {"verified": ok, "verifiedAt": r["verified_at"], "method": ledger.get("method"), "message": msg,
            "freshDigest": fresh, "error": ledger.get("error"),
            "digestCount": len(ledger.get("digest_locations") or []) or (1 if digest else None),
            "lastDigest": (digest.get("hash") if isinstance(digest, dict) else None) or chain["head_hash"],
            "checkedEvents": chain["events"], "issues": chain["issues"], "warnings": chain.get("warnings", []),
            "database": r["database"],
            "ledgerTables": r["ledger_tables"]}


@router.get("/audit/events", tags=["audit"])
def audit_events(limit: int = Query(200, le=2000), event_type: str | None = None, db: Session = Depends(get_db, scope="function"),
                 user: User = Depends(reader)) -> list[dict]:
    stmt = select(AuditEvent).order_by(AuditEvent.audit_event_id.desc()).limit(limit)
    if event_type:
        stmt = stmt.where(AuditEvent.event_type == event_type)
    return [views.audit_view(e) for e in db.scalars(stmt)]


# --------------------------------------------------------------------------------------------- deadlines / alerts
@router.get("/deadlines", tags=["deadlines"])
def list_deadlines(status: str | None = None, db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> list[dict]:
    stmt = select(Deadline).where(Deadline.status != "CANCELLED").order_by(Deadline.due_at)
    if status:
        stmt = stmt.where(Deadline.status == {"BREACHED": "MISSED"}.get(status.upper(), status.upper()))
    now = utcnow()
    return [views.deadline_view(db, d, now=now) for d in db.scalars(stmt)]


@router.get("/alerts", tags=["deadlines"])
def list_alerts(include_acknowledged: bool = False, include_resolved: bool = False, db: Session = Depends(get_db, scope="function"),
                user: User = Depends(reader)) -> list[dict]:
    stmt = select(Alert).order_by(Alert.created_at.desc()).limit(500)
    if not include_acknowledged:
        stmt = stmt.where(Alert.acknowledged_at.is_(None))
    if not include_resolved:
        # an escalation is only actionable while its deadline is open; once met/missed/cancelled it stays in the audit trail
        stmt = stmt.outerjoin(Deadline, Deadline.deadline_id == Alert.deadline_id).where(
            or_(Alert.deadline_id.is_(None), Deadline.status == "OPEN"))
    return [views.alert_view(a, db) for a in db.scalars(stmt)]


@router.post("/alerts/{alert_id}/ack", tags=["deadlines"])
def ack_alert(alert_id: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> dict:
    a = db.get(Alert, _uuid(alert_id))
    if a is None:
        raise HTTPException(404, "alert not found")
    if a.acknowledged_at is None:
        a.acknowledged_at = utcnow()
        audit.record(db, "ALERT_ACKNOWLEDGED", "alert", a.alert_id, case_id=a.case_id, actor=user.user_id, actor_type="USER",
                     actor_role=user.primary_role())
    return views.alert_view(a, db)


@router.post("/deadlines/watch", tags=["deadlines"])
def run_deadline_watch(db: Session = Depends(get_db, scope="function"), user: User = Depends(require_roles("Admin", "PRRC"))) -> dict:
    from .jobs.deadline_watch import run_once

    return {"alerts": [views.alert_view(a, db) for a in run_once(db)]}


# --------------------------------------------------------------------------------------------- admin: eval data
@router.post("/admin/eval-data/mark", tags=["admin"])
def mark_eval_data(body: dict, db: Session = Depends(get_db, scope="function"),
                   user: User = Depends(require_roles("Admin"))) -> dict:
    """Mark evaluation/test signals+cases (e.g. orphaned eval runs ``EVAL-r*``) as eval data: excluded from statistics,
    correlation, duplicate detection, KPIs and default lists; open deadlines cancelled. Nothing is deleted (ledger)."""
    try:
        return evaldata.mark(db, actor=user.user_id, actor_role=user.primary_role(),
                             justification=body.get("justification") or "", case_ids=body.get("caseIds"),
                             signal_ids=body.get("signalIds"), external_ref_pattern=body.get("externalRefPattern"),
                             eval_data=body.get("evalData", True) is not False)
    except evaldata.EvalDataError as exc:
        raise ApiError(422, str(exc), detail_de=german(str(exc))) from exc


# --------------------------------------------------------------------------------------------- periodic reports
GENERATORS = {
    "trend": lambda db, b, u: periodic.generate_trend_report(db, b.device_family, b.period_from, b.period_to, b.indicator, u),
    "psr": lambda db, b, u: periodic.generate_psr(db, b.device_family, b.period_from, b.period_to, b.jurisdiction, u),
    "psur": lambda db, b, u: periodic.generate_psur(db, b.device_family, b.period_from, b.period_to, u),
}


@router.get("/reports/{kind}", tags=["pms-reports"])
def list_periodic(kind: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> list[dict]:
    if kind not in GENERATORS:
        raise HTTPException(404, "unknown report type (trend|psr|psur)")
    return [periodic.periodic_view(db, r) for r in periodic.list_periodic(db, kind.upper())]


@router.post("/reports/{kind}", status_code=201, tags=["pms-reports"])
def generate_periodic(kind: str, body: PeriodicReportIn, db: Session = Depends(get_db, scope="function"),
                      user: User = Depends(require_roles("RAReviewer", "PRRC"))) -> dict:
    if kind not in GENERATORS:
        raise HTTPException(404, "unknown report type (trend|psr|psur)")
    rep = _wf(GENERATORS[kind], db, body, user)
    db.flush()
    return periodic.periodic_view(db, rep)


def _periodic_report(db: Session, report_id: str) -> RegulatoryReport:
    rep = _report(db, report_id)
    if rep.case_id is not None:
        raise HTTPException(409, "case-bound report – use /api/cases/{caseId}/reports/{reportId}")
    return rep


@router.get("/reports/{kind}/{report_id}/pdf", tags=["pms-reports"])
def periodic_pdf(kind: str, report_id: str, lang: str | None = None, db: Session = Depends(get_db, scope="function"),
                 user: User = Depends(reader)) -> Response:
    rep = _report(db, report_id)
    if kind.upper() not in ("TREND", "PSR", "PSUR", "MIR", "FSCA") and kind.lower() not in GENERATORS:
        raise HTTPException(404, "unknown report type")
    return _report_pdf(db, rep, user, lang)


@router.get("/reports/{kind}/{report_id}", tags=["pms-reports"])
def get_periodic(kind: str, report_id: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> dict:
    rep = _report(db, report_id)
    return {**periodic.periodic_view(db, rep), "report": views.report_view(db, rep, user)}


@router.put("/reports/{kind}/{report_id}", tags=["pms-reports"])
def update_periodic(kind: str, report_id: str, body: ReportUpdateIn, db: Session = Depends(get_db, scope="function"),
                    user: User = Depends(require_roles("RAReviewer", "PRRC"))) -> dict:
    rep = _wf(submissions.update_report, db, None, _periodic_report(db, report_id), sections=body.sections, payload=body.payload,
              justification=body.justification, user=user)
    db.flush()
    return views.report_view(db, rep, user)


@router.post("/reports/{kind}/{report_id}/approve", tags=["pms-reports"])
def approve_periodic(kind: str, report_id: str, body: ApproveIn | None = None, db: Session = Depends(get_db, scope="function"),
                     user: User = Depends(require_roles("PRRC"))) -> dict:
    body = body or ApproveIn()
    rep = _wf(submissions.approve_report, db, None, _periodic_report(db, report_id), body.comment, user,
              acknowledge_incomplete=body.acknowledge_incomplete, incomplete_justification=body.incomplete_justification)
    db.flush()
    return views.report_view(db, rep, user)


@router.post("/reports/{kind}/{report_id}/submit", tags=["pms-reports"])
def submit_periodic(kind: str, report_id: str, db: Session = Depends(get_db, scope="function"),
                    user: User = Depends(require_roles("RAReviewer", "PRRC"))) -> dict:
    rep = _periodic_report(db, report_id)
    _wf(submissions.submit_report, db, None, rep, user)
    db.flush()
    return views.report_view(db, rep, user)


# --------------------------------------------------------------------------------------------- master data
@router.get("/master/actors", tags=["master-data"])
def master_actors(db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> list[dict]:
    return [views.actor_view(a) for a in db.scalars(select(Actor).order_by(Actor.role, Actor.srn))]


@router.get("/master/devices", tags=["master-data"])
def master_devices(db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> list[dict]:
    return [views.device_view(db, d) for d in db.scalars(select(DeviceMaster).order_by(DeviceMaster.trade_name))]


@router.get("/master/certificates", tags=["master-data"])
def master_certificates(db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> list[dict]:
    return [views.certificate_view(c) for c in db.scalars(select(Certificate).order_by(Certificate.certificate_number))]


@router.get("/master/lots", tags=["master-data"])
def master_lots(udiDi: str | None = None, db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> list[dict]:
    return casefields.master_lots(db, udiDi)


# --------------------------------------------------------------------------------------------- knowledge / search
@router.get("/knowledge/search", tags=["knowledge"])
def knowledge_search(q: str = "", kinds: str | None = None, deviceFamily: str | None = None, lot: str | None = None,
                     source: str | None = None, jurisdiction: str | None = None, dateFrom: str | None = None,
                     dateTo: str | None = None, limit: int = Query(50, ge=1, le=200),
                     db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> dict:
    kl = [k.strip() for k in kinds.split(",") if k.strip()] if kinds else None
    return knowledge.search(db, user, q=q, kinds=kl, device_family=deviceFamily, lot=lot, source=source,
                            jurisdiction=jurisdiction, date_from=dateFrom, date_to=dateTo, limit=limit)


@router.get("/knowledge/items/{kind}/{item_id}", tags=["knowledge"])
def knowledge_item(kind: str, item_id: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> dict:
    it = knowledge.item(db, user, kind, item_id)
    if it is None:
        raise ApiError(404, "item not found", detail_de="Eintrag nicht gefunden.")
    return it


@router.post("/master/sync", tags=["master-data"])
def master_sync(body: MasterSyncIn, db: Session = Depends(get_db, scope="function"),
                user: User = Depends(require_roles("RAReviewer", "PRRC", "Admin"))) -> dict:
    try:
        return masterdata.sync(db, body.entity, user, body.criteria)
    except gateway.GatewayError as exc:
        raise HTTPException(502 if exc.status_code >= 500 else exc.status_code, f"gateway: {exc}") from exc


# --------------------------------------------------------------------------------------------- integration
@router.post("/integration/eudamed/ack", tags=["integration"], dependencies=[Depends(verify_gateway_signature)])
def eudamed_ack(body: AckIn, request: Request, db: Session = Depends(get_db, scope="function")) -> dict:
    """Callback from the EUDAMED gateway (ACKNOWLEDGED / FAILED). Machine-to-machine, idempotent.

    Requires the HMAC signature of the gateway (``X-Gateway-Timestamp`` / ``X-Gateway-Signature``, app.gateway_auth);
    independent of AUTH_MODE, 401 without a valid signature, 503 if GATEWAY_ACK_SECRET is not configured."""
    sub = submissions.find_submission(db, submission_id=body.submission_id, message_id=body.message_id,
                                      correlation_id=body.correlation_id)
    if sub is None:
        raise HTTPException(404, "unknown submission")
    evidence = [{k: e.get(k) for k in ("type", "name", "uri", "sha256", "messageId")} for e in body.evidence or []] or None
    submissions.handle_ack(db, sub, status=body.status, ack_code=body.ack_code, eudamed_reference=body.eudamed_reference,
                           processing_report=body.processing_report, error=body.error, evidence=evidence,
                           acknowledged_at=body.acknowledged_at, source="callback")
    return {"accepted": True, "submissionId": str(sub.submission_id), "status": sub.status, "ackCode": sub.ack_code}


@router.post("/integration/eudamed/poll", tags=["integration"])
def eudamed_poll(db: Session = Depends(get_db, scope="function"), user: User = Depends(require_roles("RAReviewer", "PRRC", "Admin"))) -> dict:
    return {"updated": submissions.poll_pending(db)}


@router.get("/submissions/{submission_id}", tags=["integration"])
def get_submission(submission_id: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> dict:
    sub = submissions.find_submission(db, submission_id=submission_id)
    if sub is None:
        raise HTTPException(404, "submission not found")
    return views.submission_view(sub, db.get(RegulatoryReport, sub.report_id))


# --------------------------------------------------------------------------------------------- dashboard
@router.get("/dashboard/kpis", tags=["dashboard"])
def kpis(db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> dict:
    now = utcnow()
    by_status = dict(db.execute(select(Case.status, func.count()).where(Case.status.notin_(CLOSED_STATES),
                                                                        not_eval(Case.is_eval_data))
                                .group_by(Case.status)).all())
    durations = [(c.first_decision_at - c.awareness_date).total_seconds() / 3600
                 for c in db.scalars(select(Case).where(Case.first_decision_at.is_not(None), not_eval(Case.is_eval_data)))]
    open_dls = list(db.scalars(select(Deadline).where(Deadline.status == "OPEN")))
    at_risk = sum(1 for d in open_dls if (d.escalation_level or 0) >= 75 or (d.due_at - now) <= timedelta(days=2))
    breached = db.scalar(select(func.count()).select_from(Deadline).where(Deadline.status == "MISSED")) or 0
    breached += sum(1 for d in open_dls if d.due_at < now)
    met = db.scalar(select(func.count()).select_from(Deadline).where(Deadline.status == "MET")) or 0
    med = list(db.scalars(select(ReviewDecision.ai_overridden).where(ReviewDecision.review_type == "MEDICAL_REVIEW",
                                                                     ReviewDecision.action.in_(("ACCEPT", "ACCEPT_WITH_CHANGES")))))
    ra = list(db.scalars(select(ReportabilityDecision.ai_overridden)))
    decisions = med + ra
    by_ack = dict(db.execute(select(Submission.ack_code, func.count()).where(Submission.ack_code.is_not(None))
                             .group_by(Submission.ack_code)).all())
    out = {
        "openCasesByStatus": by_status, "openCasesTotal": sum(by_status.values()),
        "signalToDecisionHoursMedian": round(statistics.median(durations), 1) if durations else None,
        "deadlinesAtRisk": at_risk, "deadlinesBreached": breached,
        "deadlineAdherencePct": round(100 * met / (met + breached), 1) if (met + breached) else None,
        "overrideRatePct": round(100 * sum(1 for d in decisions if d) / len(decisions), 1) if decisions else 0.0,
        "submissionsTotal": db.scalar(select(func.count()).select_from(Submission)) or 0, "submissionsByAckCode": by_ack,
        "signalsLast30Days": db.scalar(select(func.count()).select_from(Signal).where(
            Signal.is_historical == False, not_eval(Signal.is_eval_data), Signal.created_at >= now - timedelta(days=30))) or 0,
        "openAlerts": db.scalar(select(func.count()).select_from(Alert).where(Alert.acknowledged_at.is_(None))) or 0,
    }
    if fabric_analytics.enabled():
        # aggregates from Fabric (single calculation basis) when the mirror is current; deadlines/alerts stay
        # real-time on Azure SQL
        reason = None
        try:
            out.update(fabric_analytics.call("kpi_aggregates", source_db=db))
            agg = fabric_analytics.CALC_FABRIC
        except fabric_analytics.FabricUnavailable as exc:
            agg = fabric_analytics.CALC_FALLBACK
            reason = fabric_analytics.fallback_reason(exc)
        out["calcSource"] = {"aggregates": agg, "realtime": fabric_analytics.CALC_SQL,
                             **({"aggregatesFallbackReason": reason} if reason else {})}
    return out


__all__ = ["router", "date"]
