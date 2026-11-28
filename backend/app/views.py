"""Response serializers: ORM -> frontend contract (frontend/src/api/types.ts, camelCase)."""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import reporting
from .reporting.labels import LocalLabels
from .models import (Actor, AgentAssessment, Alert, AuditEvent, Case, CaseLink, CaseSignal, Certificate, Deadline, DeviceMaster, ImdrfCode,
                     Lot, Precedent, RegulatoryReport, ReportabilityDecision, ReviewDecision, Signal, Submission,
                     current_decision_order, utcnow)
from .schemas import RULE_TO_UI
from .services import casefields, infogaps, pipeline_view
from .services import deadlines as dl_svc
from .services import dissent as dissent_svc
from .services import spht as spht_svc
from .services.dissent import legacy_split as _legacy_split
from .services.pipeline import effective_medical, latest_assessments
from .technical.views import technical_view

FAMILY_ENUM = {"Heart Valve": "HEART_VALVE", "Stent": "STENT", "Hip": "HIP", "Knee": "KNEE", "Spine": "SPINE", "ICD": "ICD"}
SEVERITY_UI = {"DEATH": "DEATH", "SERIOUS": "SERIOUS_DETERIORATION", "NON_SERIOUS": "NON_SERIOUS", "NONE": "NONE"}
CAUSALITY_UI = {"INSUFFICIENT_INFORMATION": "POSSIBLE", "UNLIKELY": "NOT_RELATED"}
REPORTING_DEADLINES = {"SPHT", "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION", "OTHER_SERIOUS_INCIDENT", "FSCA"}
DEADLINE_LABELS = LocalLabels({
    "SPHT": ("SPHT report (2 days)", "Meldung SPHT (2 Tage)"),
    "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION": ("Death / unanticipated serious deterioration report (10 days)",
                                                     "Meldung Tod / unerwartete schwerwiegende Verschlechterung (10 Tage)"),
    "OTHER_SERIOUS_INCIDENT": ("Serious incident report (15 days)", "Meldung schwerwiegendes Vorkommnis (15 Tage)"),
    "FSCA": ("FSCA report (before implementation)", "FSCA-Meldung (vor Durchführung)"),
    "TREND": ("Trend report (15 days)", "Trendmeldung (15 Tage)"),
    "FOLLOW_UP": ("Follow-up / final report", "Follow-up-/Abschlussbericht"),
    "FSN_COMMENT": ("FSN draft to authority", "FSN-Entwurf an Behörde"),
    "PSUR_CYCLE": ("PSUR (annual)", "PSUR (jährlich)"),
    "MASTERDATA_UPDATE": ("Master data update (30 days)", "Stammdaten-Aktualisierung (30 Tage)"),
})
# consensus.DISSENT_FIELDS -> frontend field keys (review.ts changeFieldLabel); http.ts camelizes keys but not values
DISSENT_FIELD_UI = {"severity": "harmSeverity", "imdrf": "imdrfCodes", "causality": "causality",
                    "reportability_tendency": "reportabilityTendency", "category": "category", "deadline": "deadline"}
_CITATION_MARKER = re.compile(r"\s*【[^】]*】")


def _strip_citation_markers(text: Any) -> Any:
    """Remove raw Foundry/Azure OpenAI file-search citation markers such as 【20:0†source】 from display text."""
    return _CITATION_MARKER.sub("", text) if isinstance(text, str) else text


def _dissent_view(d: dict | None) -> dict | None:
    if not d:
        return d
    ren = lambda side: {DISSENT_FIELD_UI.get(k, k): v for k, v in (side or {}).items()}  # noqa: E731
    out = {**d, "fields": [DISSENT_FIELD_UI.get(f, f) for f in d.get("fields") or []],
           "primary": ren(d.get("primary")), "verifier": ren(d.get("verifier")),
           "verifierNotes": [_strip_citation_markers(n) for n in d.get("verifierNotes") or []]}
    if "fieldDirections" in d:
        out["fieldDirections"] = ren(d.get("fieldDirections"))
    for k in ("primaryRationale", "verifierRationale"):
        if k in d:
            out[k] = _strip_citation_markers(d[k])
    return out


def _dissent_detail(db: Session, c: Case, d: dict | None) -> dict | None:
    """``medicalAssessment.dissent`` incl. the M1 fields (contract section 2): protective deadline of the verifier and
    the human resolution recorded by the medical review."""
    if not d:
        return None
    from .i18n import user_names

    proposal = c.proposal or {}
    prot = proposal.get("deadline_protection") or {}
    by_verifier = bool(prot.get("applied")) and any(
        isinstance(r, dict) and r.get("messageCode") == "DEADLINE_PROTECTION_VERIFIER_STRICTER"
        for r in prot.get("reasons") or [])
    res = proposal.get("dissent_resolution") or {}
    name = res.get("by_name") or (user_names(db, [res["by"]]).get(res["by"]) if res.get("by") else None)
    out = _dissent_view(d)
    out.update({
        "resolutionRequired": bool(d.get("resolutionRequired")),
        "adoptVerifierCategory": _adopt_verifier_category(c, d),
        "protectiveDeadlineApplied": by_verifier, "protectiveDeadlineType": prot.get("type") if by_verifier else None,
        "protectiveDeadlineDays": prot.get("days") if by_verifier else None,
        "humanResolution": res.get("value"), "resolvedBy": res.get("by"), "resolvedByName": name,
        "resolvedAt": res.get("at"), "resolutionJustification": res.get("justification"),
    })
    return out


def _adopt_verifier_category(c: Case, d: dict) -> str | None:
    """Category ``ADOPT_VERIFIER`` would set (UI enum); None = not derivable (422 DISSENT_ADOPT_NOT_DERIVABLE)."""
    from .services import dissent as dissent_svc
    from .services.workflow import WorkflowError

    try:
        adopted = dissent_svc.adopted_category(d, c.jurisdiction or "EU")
    except WorkflowError:
        return None
    return ui_category(adopted or c.final_category or c.ai_category)


def _iso(v) -> str | None:
    return v.isoformat() if v is not None else None


def _s(v) -> str | None:
    return str(v) if v is not None else None


def family_enum(name: str | None) -> str | None:
    return FAMILY_ENUM.get(name or "", (name or "").upper().replace(" ", "_") or None)


def ui_category(cat: str | None) -> str | None:
    return RULE_TO_UI.get(cat or "", cat) if cat else None


def provenance(a: AgentAssessment | None, citations: list | None = None) -> dict | None:
    if a is None:
        return None
    return {"agentName": a.agent_name, "agentVersion": a.agent_version, "model": a.model, "modelVersion": a.model_version,
            "deployment": a.deployment, "reasoningEffort": a.reasoning_effort,
            "promptHash": a.prompt_hash, "rulesetVersion": a.ruleset_version, "kbSnapshot": a.kb_snapshot, "traceId": a.trace_id,
            "outputLanguage": (a.output or {}).get("output_language") if isinstance(a.output, dict) else None,
            "runAt": _iso(a.created_at), "provider": a.provider, "status": a.status, "confidence": a.confidence,
            "durationMs": a.duration_ms, "citations": citations if citations is not None else
            [str(e.get("external_ref") or e.get("quote") or e.get("source") or e) for e in (a.evidence or []) if e][:10]}


# --------------------------------------------------------------------------------------------- signals
FIELD_LABELS = LocalLabels({
    "device_trade_name": ("Device", "Produkt"), "device_family": ("Device family", "Produktfamilie"), "udi_di": ("UDI-DI", "UDI-DI"),
    "lot_number": ("Lot / batch number", "Lot-/Chargennummer"), "event_date": ("Date of incident", "Datum des Vorkommnisses"),
    "patient_age": ("Patient age", "Patientenalter"), "patient_sex": ("Patient sex", "Geschlecht"), "country": ("Country", "Land"),
    "implant_date": ("Implantation date", "Implantationsdatum"), "event_description": ("Event description", "Beschreibung des Ereignisses"),
    "outcome": ("Patient outcome", "Ausgang für den Patienten"), "serial_number": ("Serial number", "Seriennummer"),
    "reporter": ("Reporter", "Melder"), "awareness_date": ("Date of manufacturer awareness", "Datum der Kenntnisnahme durch den Hersteller"),
})


def extraction_view(xm: dict | None) -> dict | None:
    if not xm:
        return None
    return {"method": xm.get("method"), "documentKind": xm.get("documentKind"), "model": xm.get("model"),
            "modelVersion": xm.get("modelVersion"), "analyzer": xm.get("analyzer"), "analyzerVersion": xm.get("analyzerVersion"),
            "reason": xm.get("reason"), "overallConfidence": xm.get("overallConfidence"),
            "fieldConfidences": xm.get("fieldConfidences") or {}}


def _extracted_fields(ex: dict, xfields: dict, conf: float) -> list[dict]:
    out, seen = [], set()
    for k, v in ex.items():
        f = xfields.get(k)
        out.append({"name": k, "label": FIELD_LABELS.get(k, k), "value": v,
                    "confidence": f["confidence"] if f and f.get("value") is not None else (conf if v is not None else 0.0),
                    "quote": f.get("quote") if f else None})
        seen.add(k)
    for k, f in xfields.items():
        if k not in seen:
            out.append({"name": k, "label": FIELD_LABELS.get(k, k), "value": f.get("value"), "confidence": f.get("confidence", 0.0),
                        "quote": f.get("quote")})
    return out


def signal_view(db: Session, s: Signal) -> dict:
    link = db.scalar(select(CaseSignal).where(CaseSignal.signal_id == s.signal_id))
    ex = s.extracted_fields or {}
    conf = s.extraction_confidence or 0.0
    xm = s.extraction_meta or {}
    xfields = xm.get("fields") or {}
    lot = db.get(Lot, s.lot_id) if s.lot_id else None
    dev = db.get(DeviceMaster, s.device_id) if s.device_id else None
    docs = []
    if s.raw_document_ref or s.content_type:
        docs.append({"id": f"{s.signal_id}-doc", "fileName": (s.raw_document_ref or "signal").split("/")[-1],
                     "contentType": s.content_type or "application/json", "url": s.raw_document_ref
                     if (s.raw_document_ref or "").startswith("http") else None,
                     "textPreview": (s.narrative or "")[:500], "sha256": s.raw_sha256})
    return {
        "id": str(s.signal_id), "externalRef": s.external_ref, "sourceType": s.source, "title": s.title or (s.narrative or "")[:80],
        "narrative": s.narrative, "jurisdiction": s.jurisdiction or "EU", "country": s.country,
        "awarenessDate": _iso(s.awareness_date), "receivedAt": _iso(s.created_at), "status": s.status,
        "evalData": bool(s.is_eval_data),
        "caseId": str(link.case_id) if link else None, "duplicateOf": _s(s.duplicate_of_signal_id),
        "documents": docs,
        "extractedFields": _extracted_fields(ex, xfields, conf),
        "extractionMethod": xm.get("method"), "extraction": extraction_view(xm),
        "deviceUdiDi": dev.udi_di if dev else ex.get("udi_di"), "lot": lot.lot_number if lot else ex.get("lot_number"),
        "piiRedactions": s.pii_redactions, "historical": s.is_historical, "traceId": s.trace_id,
        "linkType": link.link_type if link else None, "processingErrors": pipeline_view.signal_errors(db, s),
    }


# --------------------------------------------------------------------------------------------- deadlines / alerts
def deadline_view(db: Session, d: Deadline, case: Case | None = None, now: datetime | None = None) -> dict:
    base = dl_svc.deadline_view(d, now)
    case = case or (db.get(Case, d.case_id) if d.case_id else None)
    lvl = d.escalation_level or 0
    status = {"MISSED": "BREACHED"}.get(d.status, d.status)
    if status == "OPEN" and (now or utcnow()) > d.due_at:
        status = "BREACHED"
    return {
        "id": str(d.deadline_id), "caseId": _s(d.case_id), "caseReference": case.case_number if case else None,
        "reportId": _s(d.report_id),
        "type": "TREND_REPORT" if d.deadline_type == "TREND" else ("VIGILANCE_REPORT" if d.deadline_type in REPORTING_DEADLINES
                                                                    else d.deadline_type),
        "deadlineType": d.deadline_type, "label": DEADLINE_LABELS.get(d.deadline_type, d.deadline_type),
        "jurisdiction": d.jurisdiction, "days": d.days, "legalBasis": d.legal_basis,
        "startDate": _iso(d.start_date), "dueDate": _iso(d.due_at), "status": status, "provisional": base["provisional"],
        "escalationLevel": 3 if lvl >= 90 else 2 if lvl >= 75 else 1 if lvl >= 50 else 0,
        "escalationPct": lvl, "consumedPct": base["consumed_pct"] if base["consumed_pct"] is not None else (100.0 if d.status == "MET" else None),
        "remainingHours": base["remaining_hours"], "metAt": _iso(d.met_at),
    }


def _localize_precheck(pc: Any) -> Any:
    from .server_texts import localize

    if not isinstance(pc, dict) or not isinstance(pc.get("items"), list):
        return pc
    return {**pc, "items": [{**i, "message": localize(i.get("message"))} if isinstance(i, dict) else i for i in pc["items"]]}


def alert_params(db: Session | None, a: Alert) -> dict | None:
    """Structured parameters of a deadline-watch alert, re-derived from the deadline at alert creation time."""
    from .services.deadlines import consumed_fraction

    dl = db.get(Deadline, a.deadline_id) if db is not None and a.deadline_id else None
    if dl is None:
        return None
    case = db.get(Case, a.case_id) if a.case_id else None
    created = a.created_at
    pct = consumed_fraction(dl, created) * 100 if created else None
    due = dl.due_at
    rem = None
    if created and due:
        aw = lambda v: v if v.tzinfo else v.replace(tzinfo=timezone.utc)  # noqa: E731
        rem = (aw(due) - aw(created)).total_seconds() / 3600
    return {"level": a.escalation_level, "deadlineType": a.deadline_type or dl.deadline_type,
            "jurisdiction": dl.jurisdiction, "caseRef": case.case_number if case else "–", "dueAt": _iso(due),
            "consumedPct": round(pct, 1) if pct is not None else None, "remainingHours": round(rem, 1) if rem is not None else None,
            "targetRole": a.target_role}


def alert_view(a: Alert, db: Session | None = None) -> dict:
    from .server_texts import deadline_alert_code, deadline_alert_text, localize, ui_lang

    level = {"INFO": "INFO", "ESCALATION": "WARNING"}.get(a.severity, "CRITICAL")
    params = alert_params(db, a)
    lang = ui_lang()
    if params:
        due = datetime.fromisoformat(params["dueAt"]) if params["dueAt"] else None
        msg = deadline_alert_text(lang, level=a.escalation_level, deadline_type=params["deadlineType"],
                                  jurisdiction=params["jurisdiction"], case_ref=params["caseRef"], due_at=due,
                                  consumed_pct=params["consumedPct"], remaining_h=params["remainingHours"],
                                  target_role=a.target_role)
    else:
        msg = localize(a.message, lang)
    return {"id": str(a.alert_id), "level": level, "severity": a.severity, "message": msg, "messageDe": a.message,
            "messageCode": deadline_alert_code(a.escalation_level or 0), "messageParams": params, "lang": lang,
            "caseId": _s(a.case_id),
            "deadlineId": _s(a.deadline_id), "createdAt": _iso(a.created_at), "agent": "deadline_watch",
            "acknowledged": a.acknowledged_at is not None, "acknowledgedAt": _iso(a.acknowledged_at),
            "escalationLevel": a.escalation_level, "deadlineType": a.deadline_type, "targetRole": a.target_role,
            "deadlineStatus": _deadline_status(db, a)}


def _deadline_status(db: Session | None, a: Alert) -> str | None:
    if db is None or a.deadline_id is None:
        return None
    dl = db.get(Deadline, a.deadline_id)
    return dl.status if dl else None


# --------------------------------------------------------------------------------------------- reports / submissions
ENTITY_STATUS_ACK = {"ACCEPTED": "SUCCESS", "SUCCESS": "SUCCESS", "OK": "SUCCESS", "ACCEPTED_WITH_WARNINGS": "WARNING",
                     "WARNING": "WARNING", "REJECTED": "ERROR", "ERROR": "ERROR", "FAILED": "ERROR"}


def _ack(status: Any, default: str = "SUCCESS") -> str:
    return ENTITY_STATUS_ACK.get(str(status or "").upper(), default)


def _msg_text(messages: Any) -> str:
    parts = []
    for m in messages or []:
        if isinstance(m, dict):
            code, text = m.get("code"), m.get("message") or m.get("text") or m.get("description") or ""
            parts.append(f"{code}: {text}" if code and text else (text or code or ""))
        else:
            parts.append(str(m))
    return "; ".join(p for p in parts if p)


def _processing_entries(pr: Any) -> list[dict]:
    """Flatten the gateway's ``processingReport.entityReports[]`` into ProcessingReportEntry {entity, status, message}."""
    if not pr:
        return []
    if isinstance(pr, list):
        return [{"entity": e.get("entity") or e.get("entityType") or "-", "status": _ack(e.get("status") or e.get("ackCode")),
                 "message": e.get("message") or _msg_text(e.get("messages"))} for e in pr if isinstance(e, dict)]
    out = []
    for e in pr.get("entityReports") or []:
        entity = " ".join(x for x in (e.get("entityType") or e.get("entity") or e.get("type"), e.get("entityId")) if x) or "-"
        msg = _msg_text(e.get("messages"))
        ref = e.get("eudamedReference") or e.get("nationalReference")
        if ref and ref not in msg:
            msg = f"Referenz {ref}" + (f"; {msg}" if msg else "")
        out.append({"entity": entity, "status": _ack(e.get("status"), _ack(pr.get("ackCode"))), "message": msg})
    if not out and pr.get("messages"):
        out.append({"entity": "MESSAGE", "status": _ack(pr.get("ackCode"), "WARNING"), "message": _msg_text(pr.get("messages"))})
    return out


def submission_view(sub: Submission, rep: RegulatoryReport | None = None) -> dict:
    pr = sub.processing_report
    return {"id": str(sub.submission_id), "gatewaySubmissionId": sub.gateway_submission_id, "reportId": str(sub.report_id),
            "reportType": rep.report_type if rep else None, "channel": sub.channel, "jurisdiction": sub.jurisdiction,
            "messageId": sub.message_id, "correlationId": sub.correlation_id, "status": sub.status, "ackCode": _ack(sub.ack_code) if sub.ack_code else None,
            "eudamedReference": sub.eudamed_reference, "processingReport": _processing_entries(pr),
            "xmlEvidence": pr.get("xmlEvidence") if isinstance(pr, dict) else None, "error": sub.error,
            "submittedBy": sub.submitted_by, "submittedAt": _iso(sub.submitted_at), "acknowledgedAt": _iso(sub.acknowledged_at),
            "traceId": sub.trace_id}


def report_view(db: Session, rep: RegulatoryReport, user=None) -> dict:
    subs = list(db.scalars(select(Submission).where(Submission.report_id == rep.report_id).order_by(Submission.submitted_at)))
    agent = db.scalar(select(AgentAssessment).where(AgentAssessment.agent_name == "regulatory_reporting",
                                                    AgentAssessment.case_id == rep.case_id)
                      .order_by(AgentAssessment.created_at.desc())) if rep.case_id else None
    from . import i18n
    from .services import submissions as sub_svc

    names = i18n.user_names(db, [rep.created_by, rep.updated_by, rep.approved_by] + [s.submitted_by for s in subs if hasattr(s, "submitted_by")])
    case = db.get(Case, rep.case_id) if rep.case_id else None
    terms = reporting.imdrf_terms(db, reporting.payload_codes(rep.payload or {}))
    return {
        "id": str(rep.report_id), "caseId": _s(rep.case_id), "caseNumber": case.case_number if case else None, "type": rep.report_type, "title": rep.title, "version": rep.version,
        "status": rep.status, "jurisdictions": [rep.jurisdiction] if rep.jurisdiction else [],
        "channels": [rep.channel] if rep.channel else [], "sections": reporting.to_sections(rep.payload or {}, terms=terms),
        "payload": rep.payload, "markdown": rep.rendered_markdown, "lineage": rep.lineage, "precheck": _localize_precheck(rep.precheck),
        "author": rep.updated_by or rep.created_by, "createdBy": rep.created_by, "updatedBy": rep.updated_by,
        "approvedBy": rep.approved_by, "approvedAt": _iso(rep.approved_at), "createdAt": _iso(rep.created_at),
        "authorName": names.get(rep.updated_by or rep.created_by), "createdByName": names.get(rep.created_by),
        "approvedByName": names.get(rep.approved_by) if rep.approved_by else None,
        "updatedAt": _iso(rep.updated_at), "submissions": [submission_view(s, rep) for s in subs],
        "provenance": provenance(agent),
        # Eval2 contract §3.5 (completeness, acknowledged incomplete approval) and §3.6 (follow-up chain)
        "completeness": sub_svc.report_completeness(rep),
        "incompleteAcknowledged": sub_svc.incomplete_acknowledged(rep),
        **sub_svc.lineage_view(db, case, rep, user),
    }


# --------------------------------------------------------------------------------------------- cases
def _case_device(db: Session, c: Case) -> tuple[DeviceMaster | None, Lot | None]:
    return (db.get(DeviceMaster, c.device_id) if c.device_id else None), (db.get(Lot, c.lot_id) if c.lot_id else None)


def _next_deadline(db: Session, c: Case) -> Deadline | None:
    return db.scalar(select(Deadline).where(Deadline.case_id == c.case_id, Deadline.status == "OPEN").order_by(Deadline.due_at))


def case_summary(db: Session, c: Case) -> dict:
    dev, lot = _case_device(db, c)
    nd = _next_deadline(db, c)
    cat = c.final_category or c.ai_category
    n = len(db.scalars(select(CaseSignal.case_signal_id).where(CaseSignal.case_id == c.case_id)).all())
    return {
        "id": str(c.case_id), "reference": c.case_number, "title": c.title or c.case_number, "status": c.status,
        "caseType": c.case_type, "evalData": bool(c.is_eval_data), "jurisdiction": c.jurisdiction or "EU", "deviceFamily": family_enum(c.device_family),
        "deviceName": dev.trade_name if dev else None, "udiDi": dev.udi_di if dev else None, "lot": lot.lot_number if lot else None,
        "criticality": ui_category(cat), "ruleCategory": cat, "serious": bool(c.is_serious),
        "manualAssessmentRequired": c.manual_assessment_required,
        "aiStatus": casefields.ai_status(c), "failedAgents": casefields.failed_agents(c),
        "failsafeReason": casefields.failsafe_reason(c), "canRerunAi": casefields.can_rerun(c),
        "awarenessDate": _iso(c.awareness_date), "nextDeadline": deadline_view(db, nd, c) if nd else None,
        "deadlineRelaxationPending": bool((c.proposal or {}).get("pending_relaxation")),
        "dissentResolutionPending": dissent_svc.pending(c),
        "sphtReviewRequired": spht_svc.review_required(c),
        **infogaps.summary_flags(db, c),
        "signalCount": n, "createdAt": _iso(c.created_at), "updatedAt": _iso(c.updated_at),
    }


def _deadline_protection(db: Session, c: Case, user=None) -> dict:
    """``CaseDetail.deadlineProtection`` (API contract docs/api-contract-eval2-mdr87.md section 1.3)."""
    from .i18n import user_names

    proposal = c.proposal or {}
    prot = proposal.get("deadline_protection") or {}
    pend = proposal.get("pending_relaxation")
    events = list(db.scalars(select(AuditEvent).where(
        AuditEvent.case_id == c.case_id,
        AuditEvent.event_type.in_(("DEADLINE_RELAXATION_CONFIRMED", "DEADLINE_RELAXATION_BLOCKED")))
        .order_by(AuditEvent.audit_event_id.desc())))
    confirmed = next((e for e in events if e.event_type == "DEADLINE_RELAXATION_CONFIRMED"), None)
    blocked = [e for e in events if e.event_type == "DEADLINE_RELAXATION_BLOCKED"][:10]
    names = user_names(db, [(pend or {}).get("proposed_by"), confirmed.actor if confirmed else None])
    reasons = list(prot.get("reasons") or [])
    pending = None
    if pend:
        reasons.append(dl_svc.message("DEADLINE_RELAXATION_PENDING"))
        uid = getattr(user, "user_id", None)
        can_confirm = bool(user is not None and user.has("RAReviewer", "PRRC") and c.status == "RA_REVIEW"
                           and uid not in {pend.get("proposed_by"), dl_svc.medical_decider(db, c)})
        pending = {"status": pend.get("status") or "PENDING_RA_CONFIRMATION", "source": pend.get("source"),
                   "proposedBy": pend.get("proposed_by"),
                   "proposedByName": pend.get("proposed_by_name") or names.get(pend.get("proposed_by")),
                   "proposedAt": pend.get("proposed_at"), "justification": pend.get("justification"),
                   "before": pend.get("before") or [], "after": pend.get("after") or [], "canConfirm": can_confirm}
    last = None
    if confirmed is not None:
        p = confirmed.payload or {}
        last = {"confirmedBy": p.get("confirmed_by") or confirmed.actor,
                "confirmedByName": p.get("confirmed_by_name") or names.get(confirmed.actor),
                "confirmedAt": p.get("at") or _iso(confirmed.event_time), "justification": confirmed.justification,
                "before": p.get("before") or [], "after": p.get("after") or []}
    return {
        "protectiveDeadlineApplied": bool(prot.get("applied")), "protectiveDeadlineType": prot.get("type"),
        "protectiveDeadlineDays": prot.get("days"),
        "proposalDeadlineType": prot.get("proposal_type") if prot else proposal.get("deadline_key"),
        "reasons": reasons, "pendingRelaxation": pending, "lastConfirmedRelaxation": last,
        "blockedRelaxations": [{"at": _iso(e.event_time), "source": (e.payload or {}).get("source") or "SYSTEM",
                                "before": (e.payload or {}).get("before") or [], "after": (e.payload or {}).get("after") or []}
                               for e in blocked],
    }


def _imdrf_terms(db: Session) -> dict[str, str]:
    return {c.imdrf_code: c.term for c in db.scalars(select(ImdrfCode))}


def _correlations(db: Session, out: dict | None, a: AgentAssessment | None, case: Case | None = None) -> dict | None:
    if out is None:
        return None
    from .services.correlation_links import similar_kind, similarity_threshold, strong_links
    from .services.evaldata import production_links

    cases = {}
    items = []

    def case_of(signal_id: str) -> str | None:
        if signal_id not in cases:
            link = db.scalar(select(CaseSignal).where(CaseSignal.signal_id == uuid.UUID(signal_id))) if signal_id else None
            cases[signal_id] = str(link.case_id) if link else None
        return cases[signal_id]

    similar, hidden_similar = production_links(db, out.get("similar_signals"), case)
    same_lot, hidden_lot = production_links(db, out.get("same_lot_signals"), case)
    thr = similarity_threshold()
    similar, weak = strong_links(similar, thr)  # Eval2 §6 (M5): weak SIMILAR_CASE links are filtered on read
    for s in similar:
        items.append({"kind": similar_kind(s), "refId": case_of(s["signal_id"]) or s["signal_id"], "signalId": s["signal_id"],
                      "title": s.get("title") or s.get("external_ref"), "date": s.get("event_date"), "similarity": s.get("similarity"),
                      "summary": "; ".join(s.get("reasons") or []), "source": s.get("source"), "historical": s.get("historical")})
    seen = {i["signalId"] for i in items}
    for s in same_lot:
        if s["signal_id"] in seen:
            continue
        items.append({"kind": "SAME_LOT", "refId": case_of(s["signal_id"]) or s["signal_id"], "signalId": s["signal_id"],
                      "title": s.get("external_ref") or s.get("source"), "date": None, "similarity": None,
                      "summary": s.get("narrative"), "source": s.get("source"), "historical": s.get("historical")})
    notes = out.get("notifications") or []
    summary = " · ".join(notes) if notes else f"{len(items)} korrelierte Signale; keine Häufung erkannt."
    shown = {str(i["signalId"]) for i in items}
    return {"summary": summary, "items": items, "notifications": notes, "clusterSize": out.get("same_lot_cluster_size"),
            "searchBackend": out.get("search_backend"), "provenance": provenance(a),
            # distinct correlated signals marked as evaluation data after the run (stored output unchanged, hidden on read)
            "evalLinksHidden": len(hidden_similar | hidden_lot),
            # Eval2 §6 (M5): threshold applied on read; distinct weak SIMILAR_CASE signals not shown under another kind
            "similarityThreshold": thr,
            "weakLinksFiltered": len({str(s["signal_id"]) for s in weak} - shown),
            "technicalCorrelation": technical_view(out.get("technical_correlation"), out.get("technical_assessment"))}


def _risk(c: Case, out: dict | None, a: AgentAssessment | None) -> dict | None:
    st = (out or {}).get("statistics") or (c.proposal or {}).get("statistics")
    if not st:
        return None
    method = {"POISSON": "POISSON_EXACT"}.get(st.get("method"), st.get("method"))
    base = st.get("baseline_rate_per_1000")
    rate = st.get("current_rate_per_1000")
    thr = st.get("threshold")
    return {
        "indicator": st.get("indicator"), "method": method, "observedCount": st.get("current_events"),
        "exposure": st.get("current_exposure"), "rate": rate, "baselineRate": base,
        "rateRatio": round(rate / base, 2) if rate is not None and base else None, "expected": st.get("expected"),
        "pValue": st.get("p_value"), "ciLow": st.get("ci_low"), "ciHigh": st.get("ci_high"), "threshold": thr,
        "thresholdExceeded": bool(st.get("breach")), "cusum": st.get("cusum"),
        "pmsPlanVersion": (out or {}).get("pms_plan_version") or (c.proposal or {}).get("pms_plan_version"),
        "riskLevel": (out or {}).get("risk_level") or (c.proposal or {}).get("risk_level"),
        "series": [{"period": p.get("period"), "rate": p.get("rate_per_1000"), "events": p.get("events"),
                    "exposure": p.get("exposure"), "baseline": base, "threshold": thr if method == "THRESHOLD" else None}
                   for p in st.get("series") or []],
        "provenance": provenance(a),
    }


def _reason_codes(diff) -> tuple[str | None, dict[str, str]]:
    """Correction reasons stored per diff entry: the category reason (else the first one) and field -> code."""
    codes = {d["field"]: d["reason_code"] for d in diff or [] if isinstance(d, dict) and d.get("field") and d.get("reason_code")}
    return codes.get("category") or next(iter(codes.values()), None), codes


def _review_decisions(db: Session, c: Case) -> list[dict]:
    out = []
    for r in db.scalars(select(ReviewDecision).where(ReviewDecision.case_id == c.case_id).order_by(ReviewDecision.created_at)):
        ch = r.changes if isinstance(r.changes, dict) else {}
        code, codes = _reason_codes(r.diff)
        out.append({"id": str(r.review_decision_id), "type": r.review_type, "role": r.role, "user": r.user_id, "action": r.action,
                    "justification": r.justification, "aiOverridden": r.ai_overridden, "reportId": _s(r.report_id),
                    "changes": [{"field": d.get("field"), "before": d.get("before", d.get("ai")), "after": d.get("after", d.get("human")),
                                 "reasonCode": d.get("reason_code")}
                                for d in (r.diff or []) if isinstance(d, dict)],
                    "reasonCode": code, "reasonCodes": codes,
                    "dissentResolution": ch.get("dissentResolution"), "sphtDecision": ch.get("sphtDecision"),
                    "requestedItems": ch.get("requestedItems"), "recipient": ch.get("recipient"),
                    "createdAt": _iso(r.created_at), "traceId": r.trace_id})
    for d in db.scalars(select(ReportabilityDecision).where(ReportabilityDecision.case_id == c.case_id)):
        out.append({"id": str(d.decision_id), "type": "RA_REVIEW", "role": d.decided_by_role, "user": d.decided_by,
                    "action": "REPORTABLE" if d.is_reportable else "NOT_REPORTABLE", "justification": d.justification,
                    "aiOverridden": d.ai_overridden, "reportId": None,
                    "changes": [{"field": "reportable", "before": (d.ai_proposal or {}).get("reportable"), "after": d.is_reportable,
                                 "reasonCode": None}]
                    if d.ai_overridden else [], "reasonCode": None, "reasonCodes": {}, "dissentResolution": None,
                    "sphtDecision": None,
                    "requestedItems": None, "recipient": None, "createdAt": _iso(d.decided_at), "traceId": d.trace_id})
    out.sort(key=lambda x: x["createdAt"] or "")
    from . import i18n

    names = i18n.user_names(db, [x["user"] for x in out])
    for x in out:
        x["userName"] = names.get(x["user"], x["user"])
    return out


def case_detail(db: Session, c: Case, user=None) -> dict:
    out = case_summary(db, c)
    asm = latest_assessments(db, c.case_id)
    med_a, corr_a, risk_a = asm.get("medical_assessment"), asm.get("correlation"), asm.get("risk_criticality")
    ver_a = asm.get("medical_verifier")
    rec_a = asm.get("medical_reconciliation")
    med = (effective_medical(asm) or None) if med_a and med_a.status == "OK" else None
    proposal = c.proposal or {}
    overrides = proposal.get("human_overrides") or {}
    terms = _imdrf_terms(db)
    codes = [{"annex": ci.annex, "code": ci.imdrf_code, "term": terms.get(ci.imdrf_code), "origin": ci.origin}
             for ci in c.imdrf_codes]
    if any(x["origin"] == "HUMAN" for x in codes):
        codes = [x for x in codes if x["origin"] == "HUMAN"]
    signals = [signal_view(db, db.get(Signal, cs.signal_id)) for cs in c.signals]
    medical = None
    rationale_md, rationale_sections = None, None
    if med is not None or c.manual_assessment_required:
        m = med or {}
        rationale_md = overrides.get("rationale") or m.get("rationale")
        rationale_sections = m.get("rationale_sections")
        if overrides.get("rationale"):
            rationale_sections = [{"title": "Medizinisch-technische Begründung (überarbeitet durch Medical Reviewer)",
                                   "content": overrides["rationale"], "citations": [ci for s in (rationale_sections or [])
                                                                                    for ci in s.get("citations") or []]}]
        sev = overrides.get("harm_severity") or SEVERITY_UI.get(m.get("severity"), "UNKNOWN")
        medical = {
            "rationale": rationale_md, "rationaleSections": rationale_sections,
            "rationaleOrigin": "human" if overrides.get("rationale") else m.get("rationale_origin"),
            "harm": bool(m.get("harm_present")), "harmSeverity": sev, "outcomes": m.get("outcomes"),
            "summary": overrides.get("summary") or m.get("summary") or (
                "Manuelle Bewertung erforderlich (Dokument ohne extrahierbaren Text)."
                if "extraction" in (proposal.get("failed_agents") or []) else
                "Manuelle Bewertung erforderlich (widersprüchliche Produktzuordnung UDI-DI/Lot)."
                if proposal.get("failsafe_reason") == "DEVICE_CONFLICT" else "Manuelle Bewertung erforderlich (Agentenfehler)."),
            "imdrfCodes": codes, "causality": overrides.get("causality") or CAUSALITY_UI.get(m.get("causality"), m.get("causality")),
            "causalityRationale": m.get("risk_management_reference") and f"Risikomanagement: {m.get('risk_management_reference')}",
            "deviceRelated": m.get("device_related"), "unanticipated": m.get("unanticipated"),
            "expectedSideEffect": m.get("expected_side_effect"), "individualIncident": m.get("individual_incident"),
            "missingInformation": m.get("missing_information") or [], "informationSufficient": m.get("information_sufficient"),
            "sphtIndicators": m.get("spht_indicators") or [], "sphtReviewNotes": m.get("spht_review_notes") or [],
            "sphtIndicatorsReclassified": m.get("spht_indicators_reclassified") or [],
            "confidence": med_a.confidence if med_a else None,
            "provenance": provenance(med_a),
            "reportabilityTendency": m.get("reportability_tendency"),
            # independent second opinion (agent 2b); dissent = decision-relevant difference (category/deadline/
            # reportability/causality) -> "Dissens" hint incl. direction and human resolution (contract M1);
            # codeMismatch = IMDRF/severity wording only (low severity)
            "dissent": _dissent_detail(db, c, dissent_svc.current(c, ver_a, med)),
            "codeMismatch": _dissent_view(_legacy_split(ver_a.output or {})[1] if ver_a and ver_a.status == "OK" else None),
            "imdrfBinding": m.get("imdrf_binding"),
            "lossOfTherapyActiveImplant": bool(m.get("loss_of_therapy_active_implant")),
            "verifier": ({"status": ver_a.status, "agreement": not _legacy_split(ver_a.output or {})[0],
                          "notes": [_strip_citation_markers(n) for n in (ver_a.output or {}).get("notes") or []],
                          "provenance": provenance(ver_a)}
                         if ver_a else None),
        }
    cat = c.final_category or c.ai_category
    rationale = proposal.get("rationale")
    crit = None
    if proposal:
        crit = {
            "serious": bool(proposal.get("is_serious")), "spht": bool(proposal.get("spht")), "category": ui_category(cat),
            "ruleCategory": cat, "aiCategory": c.ai_category, "deadlineDays": proposal.get("deadline_days"),
            "deadlineKey": proposal.get("deadline_key"), "trendRelevant": bool(proposal.get("trend_relevant")),
            "fscaRecommended": bool(proposal.get("fsca_review_recommended")), "reportable": proposal.get("reportable"),
            "reportType": proposal.get("report_type"), "channel": proposal.get("channel"), "legalBasis": proposal.get("legal_basis"),
            "riskLevel": proposal.get("risk_level"), "manualAssessmentRequired": c.manual_assessment_required,
            "rationale": "\n".join(rationale) if isinstance(rationale, list) else (rationale or ""),
            "ruleset": (risk_a.ruleset_version if risk_a else None) or proposal.get("ruleset_version"),
            # conservative resolution rules vs. agent 2 vs. agent 4 (stricter category, shorter deadline)
            "resolution": proposal.get("resolution"),
            "sphtCheck": spht_svc.view(c),
            "provenance": provenance(risk_a),
        }
    dec = db.scalar(select(ReportabilityDecision).where(ReportabilityDecision.case_id == c.case_id)
                    .order_by(*current_decision_order()))
    reportability = {
        "proposal": {"category": ui_category(cat), "ruleCategory": cat, "deadlineDays": proposal.get("deadline_days"),
                     "reportType": proposal.get("report_type"), "reportable": proposal.get("reportable"),
                     "channel": proposal.get("channel")},
        "decision": ("REPORTABLE" if dec.is_reportable else "NOT_REPORTABLE") if dec else None,
        "reportType": dec.report_type if dec else None, "jurisdictions": (dec.jurisdictions or []) if dec else [],
        "channels": (dec.channels or []) if dec else [], "justification": dec.justification if dec else None,
        "decidedBy": dec.decided_by if dec else None, "decidedAt": _iso(dec.decided_at) if dec else None,
        "aiOverridden": dec.ai_overridden if dec else None,
    }
    reports = list(db.scalars(select(RegulatoryReport).where(RegulatoryReport.case_id == c.case_id).order_by(RegulatoryReport.created_at)))
    dls = list(db.scalars(select(Deadline).where(Deadline.case_id == c.case_id).order_by(Deadline.due_at)))
    primary = next((s for s in signals if s), None)
    out.update({
        "extractionMethod": primary and primary.get("extractionMethod"), "extraction": primary and primary.get("extraction"),
        "narrative": c.event_description, "eventDate": _iso(c.event_date), "patientPseudonym": c.patient_pseudonym,
        "signals": signals, "medicalAssessment": medical, "rationale": rationale_md, "rationaleSections": rationale_sections,
        "correlations": _correlations(db, corr_a.output if corr_a and corr_a.status == "OK" else None, corr_a, c),
        "risk": _risk(c, risk_a.output if risk_a and risk_a.status == "OK" else None, risk_a),
        "criticalityProposal": crit, "humanOverrides": overrides, "reviewDecisions": _review_decisions(db, c),
        "reportability": reportability, "reports": [report_view(db, r, user) for r in reports],
        "deadlines": [deadline_view(db, d, c) for d in dls], "trendIndicator": proposal.get("indicator"),
        "deadlineProtection": _deadline_protection(db, c, user) if proposal else None,
        "agentRuns": [{"agent": k, "status": v.status, "provenance": provenance(v)} for k, v in asm.items()],
    })
    fields, can_edit = casefields.case_fields(db, c, list(user.roles) if user is not None else None)
    out.update({
        "processSteps": casefields.process_steps(db, c), "caseFields": fields, "canEditFields": can_edit,
        "links": [link_view(db, x) for x in db.scalars(select(CaseLink).where(CaseLink.case_id == c.case_id)
                                                          .order_by(CaseLink.created_at))],
        "countedInStatistics": casefields.is_counted(db, c),
        "pipelineRuns": pipeline_view.pipeline_runs(db, c), "aiRunHistory": pipeline_view.ai_run_history(db, c),
        **pipeline_view.rerun_flags(db, c, list(user.roles) if user is not None else None),
        **infogaps.detail(db, c, med, fields, user),
    })
    from .learning import feedback, precedents as prec
    from .services import already_reported

    rec_ok = rec_a is not None and rec_a.status == "OK" and med_a is not None and rec_a.created_at >= med_a.created_at
    out["precedentReconciliation"] = prec.reconciliation_view(db, rec_a.output if rec_ok else None, rec_a)
    out["corrections"] = feedback.case_corrections(db, c.case_id)
    p_row = db.scalar(select(Precedent).where(Precedent.case_id == c.case_id, Precedent.status != "RETIRED"))
    out["precedent"] = prec.view(p_row) if p_row else None
    # Eval2 §5/§18 (M2): informational "already reported?" check (literature single case / confirmed duplicate)
    out["alreadyReported"] = already_reported.view(db, c, med, corr_a.output if corr_a and corr_a.status == "OK" else None)
    out["canRerun"] = out["canRerunAi"]
    return out


def link_view(db: Session, x: CaseLink) -> dict:
    target_case = None
    if x.target_type == "CASE":
        target_case = x.target_id
    elif x.target_type == "SIGNAL":
        try:
            cs = db.scalar(select(CaseSignal).where(CaseSignal.signal_id == uuid.UUID(x.target_id)))
            target_case = str(cs.case_id) if cs else None
        except ValueError:
            target_case = None
    return {"id": str(x.link_id), "caseId": str(x.case_id), "targetType": x.target_type, "targetId": x.target_id,
            "targetLabel": x.target_label or x.target_id, "targetCaseId": target_case, "linkType": x.link_type,
            "justification": x.justification, "createdBy": x.created_by, "createdAt": _iso(x.created_at), "status": x.status,
            "removedBy": x.removed_by, "removedAt": _iso(x.removed_at), "removalJustification": x.removal_justification}


# --------------------------------------------------------------------------------------------- audit
def audit_view(e: AuditEvent) -> dict:
    p = e.payload or {}
    diff = p.get("diff") if isinstance(p, dict) else None
    ai_vs_human = None
    if isinstance(p, dict) and (p.get("ai_proposal") is not None or p.get("ai_overridden") is not None):
        ai_vs_human = {"ai": p.get("ai_proposal") or p.get("ai_category"), "human": p.get("final") or p.get("final_category"),
                       "overridden": p.get("ai_overridden")}
    summary = e.event_type
    if e.from_status or e.to_status:
        summary = f"{e.event_type}: {e.from_status or '–'} → {e.to_status or '–'}"
    if e.agent_name:
        summary += f" ({e.agent_name} {e.agent_version or ''})".rstrip()
    return {
        "id": str(e.audit_event_id), "seq": e.audit_event_id, "timestamp": _iso(e.event_time), "eventType": e.event_type,
        "actor": e.actor, "actorType": {"USER": "HUMAN"}.get(e.actor_type, e.actor_type), "role": e.actor_role,
        "objectType": e.object_type, "objectId": e.object_id, "caseId": _s(e.case_id), "summary": summary,
        "fromStatus": e.from_status, "toStatus": e.to_status, "justification": e.justification,
        "agent": {"name": e.agent_name, "version": e.agent_version, "model": e.model, "modelVersion": e.model_version,
                  "promptHash": e.prompt_hash, "rulesetVersion": e.ruleset_version, "kbSnapshot": e.kb_snapshot}
        if e.agent_name or e.ruleset_version else None,
        "payload": p, "diff": diff, "aiVsHuman": ai_vs_human, "payloadHash": e.payload_hash, "prevHash": e.prev_hash,
        "recordHash": e.record_hash, "traceId": e.trace_id,
    }


# --------------------------------------------------------------------------------------------- master data
def actor_view(a: Actor) -> dict:
    return {"srn": a.srn, "role": a.role, "name": a.name, "country": a.country, "status": a.status, "source": a.source,
            "lastSyncedAt": _iso(a.updated_at) if a.source != "SEED" else None, "updatedAt": _iso(a.updated_at)}


def device_view(db: Session, d: DeviceMaster) -> dict:
    cert = db.get(Certificate, d.certificate_id) if d.certificate_id else None
    return {"basicUdiDi": d.basic_udi_di, "udiDi": d.udi_di, "tradeName": d.trade_name, "model": d.model,
            "family": family_enum(d.device_family), "familyName": d.device_family, "riskClass": d.risk_class,
            "markets": d.markets or [], "emdn": d.emdn_code, "legacy": d.legacy_flag, "registered": d.registered_in_eudamed,
            "certificateNumber": cert.certificate_number if cert else None, "psrAgreements": d.psr_agreements or [],
            "source": d.source, "lastSyncedAt": _iso(d.updated_at) if d.source != "SEED" else None}


def certificate_view(c: Certificate, today=None) -> dict:
    today = today or utcnow().date()
    status = c.status
    if status == "VALID" and c.valid_until and c.valid_until < today:
        status = "EXPIRED"
    return {"certificateNumber": c.certificate_number, "nbNumber": c.nb_number, "nbName": c.nb_name, "type": c.certificate_type,
            "validFrom": _iso(c.valid_from), "validUntil": _iso(c.valid_until), "basicUdiDis": c.basic_udi_dis or [],
            "transitionExtendedUntil": _iso(c.transition_extended_until),
            "status": status, "daysToExpiry": (c.valid_until - today).days if c.valid_until else None, "source": c.source,
            "lastSyncedAt": _iso(c.updated_at) if c.source != "SEED" else None}
