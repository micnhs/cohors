"""Case/signal view parts for package K: per-step pipeline status with error details, versioned AI run history with
diff, and the hints/flags for the two re-run buttons and follow-up documents."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import AgentAssessment, AuditEvent, Case, CaseSignal, Signal
from . import pipeline, workflow
from . import pipeline_errors as perr
from .casefields import AI_RUNNING_STATES, EDIT_STATES

PIPELINE_STEPS = ("EXTRACTION", "INTAKE", "MEDICAL", "VERIFIER", "CORRELATION", "RISK")
REUSED_BY_STEP = {"MEDICAL": {"INTAKE"}, "CORRELATION": {"INTAKE", "MEDICAL", "VERIFIER"},
                  "RISK": {"INTAKE", "MEDICAL", "VERIFIER", "CORRELATION"}}
RESULT_LABELS = {"category": "Kategorie", "ruleCategory": "Regelwerk-Kategorie", "severity": "Schweregrad",
                 "primaryImdrf": "IMDRF (primär)", "causality": "Kausalität", "deadlineKey": "Frist", "deadlineDays": "Frist (Tage)",
                 "reportable": "Meldepflichtig", "failedAgents": "Fehlgeschlagene Agenten", "udiDi": "UDI-DI", "lotNumber": "Lot",
                 "status": "Status"}


def _aware(v: datetime | None) -> datetime | None:
    return None if v is None else (v if v.tzinfo else v.replace(tzinfo=timezone.utc))


def _iso(v) -> str | None:
    v = _aware(v) if isinstance(v, datetime) else v
    return v.isoformat() if v is not None else None


def _parse(v) -> datetime | None:
    try:
        return _aware(datetime.fromisoformat(str(v).replace("Z", "+00:00"))) if v else None
    except ValueError:
        return None


def _rerun_events(db: Session, case: Case) -> list[AuditEvent]:
    return list(db.scalars(select(AuditEvent).where(AuditEvent.case_id == case.case_id,
                                                    AuditEvent.event_type.in_(pipeline.RERUN_EVENTS))
                           .order_by(AuditEvent.audit_event_id)))


def _version_of(at: datetime | None, events: list[AuditEvent]) -> int:
    at = _aware(at)
    return 1 + sum(1 for e in events if at is not None and _aware(e.event_time) <= at)


def _err_of(a: AgentAssessment) -> dict:
    out = a.output or {}
    stored = out.get("error_info")
    if not stored:
        return perr.error_info(out.get("error"))
    if "messageEn" not in stored and stored.get("type") in perr.TYPE_LABELS:  # pre-i18n records: add English texts
        en = perr.error_info(out.get("error"), error_type=stored["type"])
        return {**stored, **{k: en[k] for k in ("typeLabelEn", "messageEn", "recommendationEn")}}
    return stored


def pipeline_runs(db: Session, case: Case) -> list[dict]:
    if case.case_type != "INCIDENT":
        return []
    events = _rerun_events(db, case)
    version = 1 + len(events)
    start = _aware(events[-1].event_time) if events else None
    reused = REUSED_BY_STEP.get((events[-1].payload or {}).get("from_step") or "", set()) if events else set()
    runs = pipeline.case_runs(db, case)
    sig = pipeline._primary_signal(db, case)
    running = case.status in AI_RUNNING_STATES
    s = get_settings()
    rows: list[dict] = []

    # extraction (no agent; derived from the stored extraction metadata + re-extraction events)
    xm = (sig.extraction_meta if sig else None) or {}
    sub_x = ((sig.submitted_fields if sig else None) or {}).get("extraction") or {}
    method = sub_x.get("method") or xm.get("method")
    rex = db.scalars(select(AuditEvent).where(AuditEvent.case_id == case.case_id, AuditEvent.event_type == "DOCUMENT_REEXTRACTED")
                     .order_by(AuditEvent.audit_event_id.desc()).limit(1)).first()
    x_err = perr.extraction_error({"method": method, "reason": sub_x.get("reason") or xm.get("reason")}, s.cu_enabled)
    rows.append({"step": "EXTRACTION", "agent": None, "label": perr.STEP_LABELS["EXTRACTION"],
                 "labelEn": perr.STEP_LABELS_EN["EXTRACTION"],
                 "status": "MANUAL" if x_err else ("OK" if sig else "NOT_RUN"),
                 "runVersion": _version_of(rex.event_time, events) if rex else 1,
                 "at": _iso(rex.event_time if rex else (sig.created_at if sig else None)), "durationMs": None,
                 "model": sub_x.get("model") or xm.get("model") or sub_x.get("analyzer") or xm.get("analyzer"),
                 "reasoningEffort": None, "provider": None, "method": method, "error": x_err})

    upstream_failed = False
    first_pending = True
    for step in PIPELINE_STEPS[1:]:
        agent = perr.STEP_AGENT[step]
        a = runs.get(agent)
        stale = a is not None and start is not None and _aware(a.created_at) < start and step not in reused
        row = {"step": step, "agent": agent, "label": perr.STEP_LABELS[step],
               "labelEn": perr.STEP_LABELS_EN[step], "status": "NOT_RUN", "runVersion": version,
               "at": None, "durationMs": None, "model": None, "reasoningEffort": None, "provider": None, "method": None,
               "error": None}
        if a is not None and not stale:
            row.update(status="OK" if a.status == "OK" else "FAILED", at=_iso(a.created_at), durationMs=a.duration_ms,
                       model=a.model or a.deployment, reasoningEffort=a.reasoning_effort, provider=a.provider,
                       runVersion=(a.output or {}).get("run_version") or _version_of(a.created_at, events))
            if a.status != "OK":
                row["error"] = _err_of(a)
                if step != "VERIFIER":  # verifier failure does not stop the pipeline
                    upstream_failed = True
        elif running and first_pending:
            row["status"], first_pending = "RUNNING", False
        elif running:
            row["status"] = "NOT_RUN"
        elif step == "VERIFIER" and not pipeline.verifier_enabled():
            row["status"] = "SKIPPED"
        elif upstream_failed or x_err or case.status == "AI_FAILED":
            row.update(status="SKIPPED", error=perr.error_info(None, error_type="UPSTREAM_FAILED"))
        rows.append(row)

    # lost background job / pipeline exception without an agent assessment: attach it to the first skipped step
    p = case.proposal or {}
    if case.status == "AI_FAILED" and p.get("error") and not any(r["status"] in ("FAILED", "MANUAL") for r in rows):
        target = next((r for r in rows[1:] if r["status"] in ("SKIPPED", "NOT_RUN")), rows[-1])
        target.update(status="FAILED", error=perr.error_info(p["error"]), runVersion=version)
    return rows


def _diff(before: dict | None, after: dict | None) -> list[dict]:
    if before is None or after is None:
        return []
    out = []
    for k, label in RESULT_LABELS.items():
        b, a = before.get(k), after.get(k)
        if (b or None) != (a or None):
            out.append({"field": k, "label": label, "before": b, "after": a})
    return out


def ai_run_history(db: Session, case: Case) -> list[dict]:
    if case.case_type != "INCIDENT":
        return []
    events = _rerun_events(db, case)
    sig = pipeline._primary_signal(db, case)
    versions = [{"version": 1, "kind": "INITIAL", "fromStep": None, "requestedAt": _iso(sig.created_at if sig else case.created_at),
                 "requestedBy": (sig.source if sig else None) or "system", "justification": None, "reviewReset": False,
                 "humanAuthoritative": []}]
    for i, e in enumerate(events):
        pl = e.payload or {}
        versions.append({"version": pl.get("run_version") or i + 2, "kind": pl.get("kind") or
                         ("EXTRACTION_RERUN" if e.event_type == "EXTRACTION_RERUN_REQUESTED" else "AI_RERUN"),
                         "fromStep": pl.get("from_step"), "requestedAt": _iso(e.event_time), "requestedBy": e.actor,
                         "justification": e.justification, "reviewReset": bool(pl.get("review_reset")),
                         "humanAuthoritative": list(pl.get("manual_corrections") or [])})
    results: list[dict | None] = []
    for i, e in enumerate(events):  # result of version i+1 was snapshotted when version i+2 was requested
        pl = e.payload or {}
        r = pl.get("previous_result")
        results.append({**r, "status": pl.get("previous_status") or ("FAILED" if r and r.get("failedAgents") else "COMPLETED")}
                       if r else None)
    current = pipeline.result_summary(db, case)
    if case.status in AI_RUNNING_STATES:
        current = None
    results.append(current)
    out = []
    for i, v in enumerate(versions):
        res = results[i]
        status = "RUNNING" if res is None and i == len(versions) - 1 and case.status in AI_RUNNING_STATES else \
            ((res or {}).get("status") or "COMPLETED")
        clean = None if res is None else {k: res.get(k) for k in ("category", "ruleCategory", "severity", "primaryImdrf",
                                                                     "causality", "deadlineKey", "deadlineDays", "reportable",
                                                                     "failedAgents", "udiDi", "lotNumber")}
        out.append({**v, "current": i == len(versions) - 1, "status": status, "result": clean,
                    "diff": _diff(results[i - 1], res) if i > 0 else []})
    return out


def _has_document(sig: Signal | None) -> bool:
    return bool(sig and sig.raw_document_ref)


from ..server_texts import localize  # noqa: E402


def rerun_flags(db: Session, case: Case, user_roles: list[str] | None = None) -> dict:
    incident = case.case_type == "INCIDENT"
    allowed = incident and case.status in workflow.RERUN_FROM
    events = _rerun_events(db, case)
    start = _aware(events[-1].event_time) if events else _aware(case.created_at)
    sig = pipeline._primary_signal(db, case)
    followups = pipeline.follow_up_signals(db, case)
    s = get_settings()
    docs = [x for x in [sig, *followups] if _has_document(x)]
    x_hint = None
    new_followups = [f for f in followups if _aware(f.created_at) > start]
    sub_x = ((sig.submitted_fields if sig else None) or {}).get("extraction") or {}
    if new_followups:
        x_hint = (f"{len(new_followups)} Folgedokument(e) seit dem letzten KI-Lauf hochgeladen – Extraktion neu starten, "
                  "damit die Folgeinformation in die Bewertung eingeht.")
    elif sub_x.get("method") == "manual" and s.cu_enabled:
        x_hint = "Content Understanding ist aktiv – das Dokument ohne Textebene kann jetzt extrahiert werden."
    elif sub_x.get("method") == "manual":
        x_hint = "Kein Text extrahiert (Scan ohne Textebene, Content Understanding aus)."
    corr = case.manual_corrections or {}
    new_corr = [k for k, m in corr.items() if (_parse((m or {}).get("at")) or start) > start]
    ai_hint = None
    if new_corr:
        ai_hint = (f"Felder manuell korrigiert ({', '.join(sorted(new_corr))}) – KI-Bewertung neu starten; die Korrekturen "
                   "bleiben maßgeblich.")
    elif case.status == "AI_FAILED" and (case.proposal or {}).get("failsafe_reason") == "DEVICE_CONFLICT":
        ai_hint = ("Produktzuordnung widersprüchlich (UDI-DI/Lot) – UDI-DI/Lot in den Falldaten korrigieren und "
                   "KI-Bewertung neu starten oder manuell bewerten.")
    elif case.status == "AI_FAILED":
        ai_hint = "KI-Analyse fehlgeschlagen – Fehlerdetails prüfen und KI-Bewertung neu starten oder manuell bewerten."
    roles_ok = user_roles is None or any(r in ("MedicalReviewer", "RAReviewer", "Admin") for r in user_roles)
    return {
        "canRerunAi": bool(allowed and roles_ok), "rerunAiHint": localize(ai_hint) if allowed else None,
        "rerunSteps": pipeline.rerun_steps(db, case) if allowed else [],
        "canRerunExtraction": bool(allowed and roles_ok and docs), "rerunExtractionHint": localize(x_hint) if allowed and docs else None,
        "reviewResetWarning": pipeline.review_reset_warning(db, case) if allowed else None,
        "canAddDocument": bool(incident and roles_ok and case.status in (*EDIT_STATES, "TRIAGED")),
        "aiRunVersion": 1 + len(events),
    }


def signal_errors(db: Session, sig: Signal) -> list[dict]:
    """Processing errors of a signal (latest failed run per agent that was not superseded, extraction, pipeline)."""
    latest: dict[str, AgentAssessment] = {}
    for a in db.scalars(select(AgentAssessment).where(AgentAssessment.signal_id == sig.signal_id)
                        .order_by(AgentAssessment.created_at)):
        latest[a.agent_name] = a
    out = []
    x_err = perr.extraction_error(((sig.submitted_fields or {}).get("extraction")) or sig.extraction_meta,
                                  get_settings().cu_enabled)
    if x_err:
        out.append({"step": "EXTRACTION", "at": _iso(sig.created_at), **x_err})
    for name, a in latest.items():
        if a.status != "OK":
            out.append({"step": perr.AGENT_STEP.get(name, name.upper()), "at": _iso(a.created_at), **_err_of(a)})
    if sig.status == "FAILED":
        ev = db.scalars(select(AuditEvent).where(AuditEvent.object_id == str(sig.signal_id),
                                                 AuditEvent.event_type == "SIGNAL_PROCESSING_FAILED")
                        .order_by(AuditEvent.audit_event_id.desc()).limit(1)).first()
        if ev is not None:
            out.append({"step": "PIPELINE", "at": _iso(ev.event_time), **perr.error_info((ev.payload or {}).get("error"))})
    return out


def link_type(db: Session, sig: Signal) -> str | None:
    return db.scalar(select(CaseSignal.link_type).where(CaseSignal.signal_id == sig.signal_id))
