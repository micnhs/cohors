"""Signal ingestion and the agentic assessment pipeline (concept sections 4 and 4.1).

RECEIVED -> TRIAGED (intake agent) -> AI_ASSESSED (medical, correlation, risk agents) -> MEDICAL_REVIEW (human gate).
Fail-safe: when an agent fails, the case goes to AI_FAILED, is flagged ``manual_assessment_required`` and gets a
conservative provisional 10-day deadline; from there it is assessed manually or the analysis is re-run.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import uuid
from datetime import date, datetime, timezone

from ..i18n import L, case_output_language
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, rules
from ..agents import consensus, get_provider
from ..agents.base import AgentRun
from ..agents.profiles import verifier_enabled
from ..agents.tools import COUNTABLE_SOURCES, DbAgentTools
from ..observability import agent_failures_total, agent_span, current_trace_id, medical_dissent_total
from ..models import (AgentAssessment, Case, CaseImdrf, CaseSignal, DeviceMaster, Lot, PmsPlanIndicator, Signal,
                      TrendSignal, utcnow)
from . import deadlines, spht, workflow
from . import pipeline_errors as perr

log = logging.getLogger(__name__)

RERUN_EVENTS = ("AI_RERUN_REQUESTED", "EXTRACTION_RERUN_REQUESTED")


def run_version(db: Session, case: Case | None) -> int:
    """AI run version of a case: 1 = initial pipeline, +1 per requested re-run (counted from the ledger)."""
    if case is None:
        return 1
    from sqlalchemy import func

    from ..models import AuditEvent

    n = db.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.case_id == case.case_id,
                                                                     AuditEvent.event_type.in_(RERUN_EVENTS))) or 0
    return 1 + int(n)

AGENT_FUNCS = {"signal_intake": "intake", "medical_assessment": "medical", "medical_verifier": "medical_verifier",
               "medical_reconciliation": "medical_reconciliation",
               "correlation": "correlation", "risk_criticality": "risk", "regulatory_reporting": "reporting"}
FAILSAFE_DEADLINE = "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION"


def _uuid(v) -> uuid.UUID | None:
    if v in (None, ""):
        return None
    return v if isinstance(v, uuid.UUID) else uuid.UUID(str(v))


def _date(v) -> date | None:
    if not v:
        return None
    if isinstance(v, date):
        return v if not isinstance(v, datetime) else v.date()
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


# --------------------------------------------------------------------------------------------- agent execution
def _step_commit(db: Session) -> None:
    """Background pipelines commit after each step so no transaction (and no ledger applock) is held across the
    minutes-long LLM calls; request-scoped sessions keep their single transaction."""
    if db.info.get("step_commit"):
        db.commit()


def run_agent(db: Session, agent_name: str, ctx: dict, *, case: Case | None = None, signal: Signal | None = None,
              postprocess=None) -> AgentRun:
    """Run one agent inside an ``invoke_agent`` span, persist the assessment and write the audit event.
    ``postprocess(run)`` may enrich ``run.output`` before it is persisted (and hashed into the ledger).
    Agent isolation: the agent only gets its allowlisted tools, a blind agent (Medical Verifier) a context without
    history, precedents and statistics (``agents.tools.agent_boundary``).
    Raises on failure after recording it (caller decides on fail-safe)."""
    provider = get_provider()
    fn = getattr(provider, AGENT_FUNCS[agent_name])
    from ..agents.tools import agent_boundary
    from ..i18n import case_output_language

    out_lang = ctx.get("output_language") or case_output_language(db, case)
    ctx = {**ctx, "output_language": out_lang}
    ctx, tools = agent_boundary(agent_name, ctx, DbAgentTools(db))
    _step_commit(db)
    with agent_span(agent_name, **{"gen_ai.system": getattr(provider, "name", "mock"),
                                   "pms.case_id": str(case.case_id) if case else None,
                                   "pms.signal_id": str(signal.signal_id) if signal else None}) as span:
        try:
            run = fn(ctx, tools)
            if postprocess:
                postprocess(run)
            if isinstance(run.output, dict):
                run.output.setdefault("output_language", out_lang)
        except Exception as exc:
            agent_failures_total.add(1, {"agent": agent_name})
            span.set_attribute("error.type", type(exc).__name__)
            info = perr.error_info(str(exc)[:1000], exc_type=type(exc).__name__)
            version = run_version(db, case)
            try:
                from ..agents.profiles import model_profile

                prof = model_profile(agent_name)
                model, effort = prof.deployment, prof.reasoning_effort
            except Exception:  # noqa: BLE001
                model = effort = None
            db.add(AgentAssessment(case_id=case.case_id if case else None, signal_id=signal.signal_id if signal else None,
                                   agent_name=agent_name, agent_version="n/a", provider=getattr(provider, "name", "?"),
                                   model=model if getattr(provider, "name", "") == "foundry" else None, reasoning_effort=effort
                                   if getattr(provider, "name", "") == "foundry" else None,
                                   status="FAILED", output={"error": str(exc)[:1000], "error_info": info, "run_version": version},
                                   trace_id=current_trace_id()))
            audit.record(db, "AGENT_FAILED", "case" if case else "signal", (case or signal).case_id if case else signal.signal_id,
                         case_id=case.case_id if case else None, actor=agent_name, actor_type="AGENT",
                         payload={"error": str(exc)[:500], "provider": getattr(provider, "name", "?"),
                                  "step": perr.AGENT_STEP.get(agent_name), "run_version": version,
                                  "signal_id": str(signal.signal_id) if signal else None, **perr.ledger_payload(info)},
                         agent={"agent_name": agent_name})
            _step_commit(db)
            raise
        if run.model:
            span.set_attribute("gen_ai.request.model", run.model)
        if run.reasoning_effort:
            span.set_attribute("gen_ai.request.reasoning_effort", run.reasoning_effort)
        if run.usage:
            span.set_attribute("gen_ai.usage.input_tokens", run.usage.get("input_tokens") or 0)
            span.set_attribute("gen_ai.usage.output_tokens", run.usage.get("output_tokens") or 0)
        if run.kb_retrieval:
            span.set_attribute("pms.kb.queries", len(run.kb_retrieval.get("queries") or []))
            span.set_attribute("pms.kb.citations_unresolved", len(run.kb_retrieval.get("citations_unresolved") or []))
        if run.fabric_retrieval:
            span.set_attribute("pms.fabric.queries", len(run.fabric_retrieval.get("queries") or []))
            span.set_attribute("pms.fabric.citations_unresolved",
                               len(run.fabric_retrieval.get("citations_unresolved") or []))
    aa = AgentAssessment(
        case_id=case.case_id if case else None, signal_id=signal.signal_id if signal else None, agent_name=run.agent_name,
        agent_version=run.agent_version, provider=run.provider, model=run.model, model_version=run.model_version,
        deployment=run.deployment, reasoning_effort=run.reasoning_effort,
        prompt_hash=run.prompt_hash, ruleset_version=run.ruleset_version, kb_snapshot=run.kb_snapshot, status=run.status,
        output=run.output, evidence=run.evidence, confidence=run.confidence, duration_ms=run.duration_ms,
        trace_id=current_trace_id())
    db.add(aa)
    db.flush()
    audit.record(db, "AGENT_RUN", "agent_assessment", aa.assessment_id, case_id=aa.case_id, actor=run.agent_name,
                 actor_type="AGENT", payload={"provider": run.provider, "confidence": run.confidence,
                                              "duration_ms": run.duration_ms, "output_sha256": audit.sha256(audit.canonical_json(run.output)),
                                              "signal_id": str(signal.signal_id) if signal else None,
                                              "output_language": out_lang,
                                              # model, deployment, reasoning effort, prompt hash per run (ledger)
                                              "model_profile": {"model": run.model, "model_version": run.model_version,
                                                                "deployment": run.deployment,
                                                                "reasoning_effort": run.reasoning_effort,
                                                                "invocation": run.invocation,
                                                                "prompt_hash": run.prompt_hash,
                                                                "foundry_agent": run.foundry_agent},
                                              **({"usage": run.usage} if run.usage else {}),
                                              # Foundry IQ: every KB query with hits and resolved/unresolved citations
                                              **({"kb_retrieval": run.kb_retrieval} if run.kb_retrieval else {}),
                                              # Fabric PMS analytics: queries, engine, calc source, citations
                                              **({"fabric_retrieval": run.fabric_retrieval} if run.fabric_retrieval else {}),
                                              # extraction method, model/analyzer version and per-field confidences (ledger)
                                              **({"extraction": run.output["extraction"]} if run.output.get("extraction") else {}),
                                              # SPHT: positive criteria vs. review notes (only the former can trigger SPHT)
                                              **({"spht": _spht_audit(run.output)} if _spht_audit(run.output) else {})},
                 agent=run.meta())
    _step_commit(db)
    return run


def _spht_audit(out: dict) -> dict | None:
    src = out.get("proposal") if isinstance(out.get("proposal"), dict) and "spht_review_notes" in out["proposal"] else out
    if not (src.get("spht_indicators") or src.get("spht_review_notes") or src.get("spht_indicators_reclassified")):
        return None
    return {"spht_indicators": src.get("spht_indicators") or [], "spht_review_notes": src.get("spht_review_notes") or [],
            **({"spht_indicators_reclassified": src["spht_indicators_reclassified"]}
               if src.get("spht_indicators_reclassified") else {})}


def latest_assessments(db: Session, case_id) -> dict[str, AgentAssessment]:
    out: dict[str, AgentAssessment] = {}
    for a in db.scalars(select(AgentAssessment).where(AgentAssessment.case_id == case_id).order_by(AgentAssessment.created_at)):
        out[a.agent_name] = a
    return out


def effective_medical(runs: dict[str, AgentAssessment]) -> dict:
    """Final medical result: stage 2 (precedent reconciliation) output if it belongs to the latest stage-1 run, else
    the stage-1 output of agent 2."""
    med = runs.get("medical_assessment")
    if med is None or med.status != "OK":
        return {}
    rec = runs.get("medical_reconciliation")
    if rec is not None and rec.status == "OK" and rec.created_at >= med.created_at \
            and isinstance((rec.output or {}).get("final_assessment"), dict):
        return rec.output["final_assessment"]
    return med.output or {}


# --------------------------------------------------------------------------------------------- ingestion
def ingest_signal(db: Session, data: dict, *, actor: str = "system", actor_role: str | None = None,
                  defer: bool = False) -> tuple[Signal, Case | None]:
    """``data`` is the normalized signal (see schemas.SignalIn.normalized).

    ``defer=True``: only the signal is recorded (status RECEIVED, SIGNAL_RECEIVED in the ledger); the agent pipeline is
    run later via ``process_queued_signal`` (real models need minutes, longer than the ingress/App Gateway timeouts).
    """
    awareness = data.get("awareness_date") or utcnow()
    if isinstance(awareness, str):
        awareness = datetime.fromisoformat(awareness.replace("Z", "+00:00"))
    if awareness.tzinfo is None:
        awareness = awareness.replace(tzinfo=timezone.utc)
    jurisdiction = (data.get("jurisdiction") or "").upper() or None
    country = (data.get("country") or "").upper() or None
    if jurisdiction and jurisdiction not in rules.JURISDICTIONS:
        country, jurisdiction = country or jurisdiction, rules.jurisdiction_for_country(jurisdiction)
    if jurisdiction and not country:
        country = {"EU": None, "IE": "IE", "GB": "GB", "NI": "NI"}.get(jurisdiction)
    raw_text = "\n".join(x for x in (data.get("title"), data.get("narrative"), data.get("document_text")) if x)
    if not data.get("extraction"):
        structured = bool((data.get("device") or {}).get("udi_di") or (data.get("device") or {}).get("lot_number"))
        data = {**data, "extraction": {"method": "llm", "document_kind": "structured" if structured else "text",
                                       "reason": "Strukturierte/textuelle Eingabe – Feldextraktion durch LLM"}}
    manual_extraction = data["extraction"].get("method") == "manual"
    sig = Signal(
        external_ref=data.get("external_ref"), source=(data.get("source") or "HOSPITAL").upper(),
        reporter_type=data.get("reporter_type"), title=(data.get("title") or "")[:300] or None,
        narrative=None, raw_document_ref=data.get("raw_document_ref"), content_type=data.get("content_type"),
        raw_sha256=data.get("raw_sha256") or hashlib.sha256(raw_text.encode("utf-8")).hexdigest(),
        submitted_fields={k: v for k, v in data.items() if k not in ("document_text",)},
        awareness_date=awareness, event_date=_date(data.get("event_date")), jurisdiction=jurisdiction, country=country,
        status="RECEIVED", trace_id=current_trace_id())
    db.add(sig)
    db.flush()
    audit.record(db, "SIGNAL_RECEIVED", "signal", sig.signal_id, actor=actor, actor_type="USER" if actor_role else "SYSTEM",
                 actor_role=actor_role, payload={"source": sig.source, "external_ref": sig.external_ref,
                                                 "raw_sha256": sig.raw_sha256, "jurisdiction": jurisdiction,
                                                 "awareness_date": awareness.isoformat(), "content_type": sig.content_type,
                                                 "raw_document_ref": sig.raw_document_ref,
                                                 "extraction_method": data["extraction"].get("method"),
                                                 "document_kind": data["extraction"].get("document_kind"),
                                                 "cu_analyzer": data["extraction"].get("analyzer"),
                                                 "cu_analyzer_version": data["extraction"].get("analyzer_version")})
    if defer:  # stays RECEIVED until the background pipeline picks it up
        _PENDING[str(sig.signal_id)] = (data, country, awareness, raw_text, manual_extraction)
        return sig, None
    return _process_signal(db, sig, data, country, awareness, raw_text, manual_extraction)


# signal_id -> pipeline arguments of signals recorded with defer=True (consumed by process_queued_signal)
_PENDING: dict[str, tuple] = {}


def process_queued_signal(db: Session, signal_id: str) -> tuple[Signal, Case | None]:
    sig = db.get(Signal, _uuid(signal_id))
    pending = _PENDING.pop(str(signal_id), None)
    if pending is None:  # in-memory queue lost (restart/other replica): rebuild the arguments from the stored signal
        pending = _args_from_signal(sig)
    data, country, awareness, raw_text, manual_extraction = pending
    return _process_signal(db, sig, data, country, awareness, raw_text, manual_extraction)


def _args_from_signal(sig: Signal) -> tuple:
    data = dict(sig.submitted_fields or {})
    data.setdefault("extraction", {"method": "llm", "document_kind": "text"})
    raw_text = "\n".join(x for x in (data.get("title"), data.get("narrative"), data.get("document_text")) if x)
    awareness = sig.awareness_date
    if awareness is not None and awareness.tzinfo is None:
        awareness = awareness.replace(tzinfo=timezone.utc)
    return data, sig.country, awareness, raw_text, (data["extraction"] or {}).get("method") == "manual"


def stale_work(db: Session, *, signal_minutes: int = 15, case_minutes: int = 30) -> tuple[list[str], list[Case]]:
    """Signals still RECEIVED/PROCESSING without a case and incident cases stuck in the AI phase (lost background job)."""
    now = utcnow()
    sigs = []
    for s in db.scalars(select(Signal).where(Signal.status.in_(("RECEIVED", "PROCESSING")), Signal.is_historical == False)):
        created = s.created_at if s.created_at.tzinfo else s.created_at.replace(tzinfo=timezone.utc)
        if (now - created).total_seconds() > signal_minutes * 60 and \
                db.scalar(select(CaseSignal).where(CaseSignal.signal_id == s.signal_id)) is None:
            sigs.append(str(s.signal_id))
    cases = []
    for c in db.scalars(select(Case).where(Case.status.in_(("RECEIVED", "TRIAGED", "AI_ASSESSED")), Case.case_type == "INCIDENT")):
        upd = c.updated_at if c.updated_at.tzinfo else c.updated_at.replace(tzinfo=timezone.utc)
        if (now - upd).total_seconds() > case_minutes * 60:
            cases.append(c)
    return sigs, cases


def _process_signal(db: Session, sig: Signal, data: dict, country, awareness, raw_text: str,
                    manual_extraction: bool) -> tuple[Signal, Case | None]:
    jurisdiction = sig.jurisdiction
    sig.status = "PROCESSING"

    # ---- 1. intake & triage
    intake_ctx = {"signal": {**data, "signal_id": str(sig.signal_id), "source": sig.source, "country": country,
                             "event_date": data.get("event_date")}}
    intake: dict[str, Any] | None
    try:
        intake = run_agent(db, "signal_intake", intake_ctx, signal=sig).output
    except Exception:
        log.exception("intake agent failed")
        intake = None
    if intake:
        _apply_intake(sig, intake)
        intake, conflict = _device_guard(db, sig, intake)
        dup = intake.get("duplicate_of")
        if dup and conflict and str(dup.get("reason") or "").startswith("same device"):
            dup = None  # fuzzy match via a device that is not reliably assigned
        if dup:
            return _handle_duplicate(db, sig, dup), None
    else:
        from ..agents.pii import redact

        sig.narrative, sig.pii_redactions = redact(raw_text)
        sig.jurisdiction = sig.jurisdiction or "EU"
        sig.extraction_meta = {"method": data["extraction"].get("method"), "documentKind": data["extraction"].get("document_kind"),
                               "overallConfidence": 0.0, "fieldConfidences": {}, "fields": {}}

    # ---- 2. case
    from . import evaldata

    title, title_source = case_title(db, sig, intake, data)
    eval_data = evaldata.signal_is_eval(db, sig)  # marked by the harness while queued -> the case is eval data too
    case = Case(case_number=workflow.next_case_number(db), status="RECEIVED", title=title,
                case_type="INCIDENT", device_id=sig.device_id, lot_id=sig.lot_id,
                device_family=((intake or {}).get("device") or {}).get("device_family"), jurisdiction=sig.jurisdiction,
                patient_pseudonym=_pseudonym(sig), event_description=sig.narrative, event_date=sig.event_date,
                awareness_date=awareness, is_eval_data=True if eval_data else None)
    db.add(case)
    db.flush()
    db.add(CaseSignal(case_id=case.case_id, signal_id=sig.signal_id, link_type="PRIMARY"))
    audit.record(db, "CASE_CREATED", "case", case.case_id, case_id=case.case_id, actor="signal_intake", actor_type="AGENT",
                 to_status="RECEIVED", payload={"case_number": case.case_number, "signal_id": str(sig.signal_id),
                                                "title_source": title_source,
                                                **({"eval_data": "inherited_from_signal"} if eval_data else {})})
    workflow.transition(db, case, "TRIAGED", actor="signal_intake", actor_type="AGENT",
                        payload={"triage_priority": (intake or {}).get("triage_priority"), "intake_ok": intake is not None})
    assess_case(db, case, sig, intake, manual_extraction=manual_extraction)
    sig.status = "PROCESSED"
    if sig.device_id and sig.source in COUNTABLE_SOURCES and case.device_family:
        from .trend import evaluate_trends

        evaluate_trends(db, case.device_family)
    from . import historical_index

    historical_index.schedule(db, sig.signal_id)  # live index historical-signals: pushed after commit
    return sig, case


_FILE_EXT = re.compile(r"\.(pdf|docx?|txt|eml|msg|html?|json|xml|rtf|png|jpe?g|tiff?)$", re.I)


def looks_like_filename(title: str | None) -> bool:
    """Upload/eval titles such as ``0-QS-Pruefbericht_Gelvaro_Pro_Lot_GLVR-2025-015.pdf`` or
    ``EVAL-r7 04_Literatur_Fallbericht_SpinaDisc_Migration_EN`` are not meaningful case titles."""
    if not title:
        return False
    t = title.strip()
    return bool(_FILE_EXT.search(t)) or any(tok.count("_") >= 2 for tok in t.split())


def _first_sentence(text: str, limit: int = 90) -> str:
    for line in (text or "").splitlines():
        line = re.sub(r"^[#>*\-\s]+|\s+", " ", line).strip()
        if len(line.split()) < 4 or line.endswith(":") or looks_like_filename(line):
            continue
        s = re.split(r"(?<=[.!?])\s", line, maxsplit=1)[0].rstrip(".")
        return s if len(s) <= limit else s[:limit].rsplit(" ", 1)[0] + " …"
    return ""


def case_title(db: Session, sig: Signal, intake: dict | None, data: dict) -> tuple[str | None, str]:
    """Case title from the content when the signal only carries a file name; the file name stays on the signal/attachment."""
    from_file = data.get("title_source") == "filename" or looks_like_filename(sig.title)
    if not from_file:
        return sig.title or (sig.narrative or "")[:120], "signal"
    short = ((intake or {}).get("short_title") or "").strip()
    if short:
        return short[:300], "intake_agent"
    dev = db.get(DeviceMaster, sig.device_id) if sig.device_id else None
    lot = db.get(Lot, sig.lot_id) if sig.lot_id else None
    body = _first_sentence(sig.narrative or "")
    if dev is not None and body.lower().startswith(dev.trade_name.lower()):
        body = body[len(dev.trade_name):].lstrip(" :–-")
    parts = f"{dev.trade_name}: {body}" if dev and body else (body or (dev.trade_name if dev else ""))
    if lot is not None and lot.lot_number not in parts:
        parts = f"{parts} (Lot {lot.lot_number})" if parts else f"Lot {lot.lot_number}"
    return (parts or sig.title or "")[:300] or None, "content"


def _apply_intake(sig: Signal, intake: dict) -> None:
    sig.source = intake.get("source") or sig.source
    sig.narrative = intake.get("redacted_narrative")
    sig.pii_redactions = int(intake.get("pii_redactions") or 0)
    sig.extracted_fields = intake.get("extracted")
    sig.extraction_confidence = intake.get("extraction_confidence")
    sig.extraction_meta = {**(intake.get("extraction") or {}), "fields": intake.get("extracted_fields") or {}}
    sig.dedup_key = intake.get("dedup_key") or sig.dedup_key
    dev = intake.get("device") or {}
    sig.device_id, sig.lot_id = _uuid(dev.get("device_id")), _uuid(dev.get("lot_id"))
    sig.event_date = sig.event_date or _date((intake.get("extracted") or {}).get("event_date"))
    if not sig.jurisdiction:
        sig.jurisdiction = intake.get("jurisdiction") or "EU"


def _device_guard(db: Session, sig: Signal, intake: dict, *, case: Case | None = None) -> tuple[dict, dict | None]:
    """No silent wrong product: a UDI-DI, lot or extracted value that contradicts the device assignment stops the
    automatic assignment. Without a reviewer correction the device stays unassigned and the conflict is returned (case
    -> fail-safe); a reviewer-confirmed device (manual correction) is authoritative and the contradicting extracted value
    is dropped (ledger: DEVICE_ASSIGNMENT_CONFLICT). Returns a new intake dict: the agent output persisted in
    agent_assessment and the raw extraction evidence (extraction_meta.fields) stay unchanged."""
    device = intake.get("device") or {}
    extracted = intake.get("extracted") or {}
    conflict = device.get("conflict") or DbAgentTools(db).device_conflict(
        extracted.get("udi_di"), extracted.get("lot_number"), device.get("device_id"))
    if conflict is None:
        return intake, None
    corr = (case.manual_corrections or {}) if case is not None else {}
    confirmed = db.get(DeviceMaster, case.device_id) if case is not None and case.device_id and (
        "udiDi" in corr or "lotNumber" in corr) else None
    if confirmed is None:
        families = {c.get("device_family") for c in conflict.get("candidates") or []}
        family = families.pop() if len(families) == 1 else None
        new_extracted = {**extracted, "udi_di": None, "lot_number": None, "device_trade_name": None,
                         "device_family": family}
        new_device = {**{k: None for k in ("device_id", "trade_name", "udi_di", "basic_udi_di", "risk_class", "lot_id",
                                           "lot_number", "legacy")},
                      "device_family": family, "matched_by": "conflict", "conflict": conflict}
        sig.device_id = sig.lot_id = None
        sig.extracted_fields = new_extracted
        return {**intake, "device": new_device, "extracted": new_extracted}, conflict
    lots = {str(x.lot_id): x.lot_number for x in db.scalars(select(Lot).where(Lot.device_id == confirmed.device_id))}
    by_number = {v: k for k, v in lots.items()}
    lot_id = str(case.lot_id) if case.lot_id and str(case.lot_id) in lots else by_number.get(extracted.get("lot_number"))
    dropped = {k: v for k, v in (("udi_di", extracted.get("udi_di")), ("lot_number", extracted.get("lot_number")))
               if v and v != (confirmed.udi_di if k == "udi_di" else lots.get(lot_id))}
    new_extracted = {**extracted, "udi_di": confirmed.udi_di, "lot_number": lots.get(lot_id),
                     "device_trade_name": confirmed.trade_name, "device_family": confirmed.device_family}
    new_device = {"device_id": str(confirmed.device_id), "trade_name": confirmed.trade_name,
                  "device_family": confirmed.device_family, "udi_di": confirmed.udi_di,
                  "basic_udi_di": confirmed.basic_udi_di, "risk_class": confirmed.risk_class, "lot_id": lot_id,
                  "lot_number": lots.get(lot_id), "matched_by": "manual_correction", "legacy": confirmed.legacy_flag}
    sig.device_id, sig.lot_id = confirmed.device_id, _uuid(lot_id)
    sig.extracted_fields = new_extracted
    audit.record(db, "DEVICE_ASSIGNMENT_CONFLICT", "signal", sig.signal_id, case_id=case.case_id, actor="system",
                 payload={"resolution": "MANUAL_CORRECTION", "device_id": str(confirmed.device_id), "dropped": dropped,
                          "type": conflict.get("type"), "candidates": conflict.get("candidates")})
    return {**intake, "device": new_device, "extracted": new_extracted}, None


def _pseudonym(sig: Signal) -> str:
    return "PSN-" + hashlib.sha256(f"{sig.signal_id}".encode()).hexdigest()[:10].upper()


def _handle_duplicate(db: Session, sig: Signal, dup: dict) -> Signal:
    original = db.get(Signal, _uuid(dup["signal_id"]))
    sig.duplicate_of_signal_id = original.signal_id if original else _uuid(dup["signal_id"])
    sig.status = "DUPLICATE"
    link = db.scalar(select(CaseSignal).where(CaseSignal.signal_id == sig.duplicate_of_signal_id))
    case = db.get(Case, link.case_id) if link else None
    if case is not None:
        db.add(CaseSignal(case_id=case.case_id, signal_id=sig.signal_id, link_type="DUPLICATE"))
    audit.record(db, "SIGNAL_DUPLICATE", "signal", sig.signal_id, case_id=case.case_id if case else None,
                 actor="signal_intake", actor_type="AGENT",
                 payload={"duplicate_of": str(sig.duplicate_of_signal_id), "reason": dup.get("reason"),
                          "external_ref": dup.get("external_ref")})
    if case is not None and case.status == "INFO_REQUESTED":
        workflow.transition(db, case, "MEDICAL_REVIEW", payload={"reason": "follow-up information received",
                                                                 "signal_id": str(sig.signal_id)})
    return sig


# --------------------------------------------------------------------------------------------- assessment
def _normalizer(med_ctx: dict, jurisdiction: str):
    """postprocess for agent 2 / 2b: catalogue-bound IMDRF codes, therapy-loss rule, implied category (in the ledger)."""
    def apply(run: AgentRun) -> None:
        consensus.normalize_medical(run.output, device_family=(med_ctx.get("device") or {}).get("device_family"),
                                    narrative=med_ctx.get("narrative"), jurisdiction=jurisdiction)
    return apply


def _run_verifier(db: Session, case: Case, sig: Signal, med_ctx: dict, med: dict, stage1: dict | None = None) -> dict | None:
    """Independent second opinion (agent 2b). It gets the same input as agent 2, never its result. A difference in
    reportability tendency / implied category / deadline / causality is a ``dissent`` (ledger MEDICAL_DISSENT, shown to
    the Medical Reviewer, HUMAN_REVIEW). Differences only in IMDRF codes / severity wording are a low-severity
    ``code_mismatch`` (ledger CODE_MISMATCH, no escalation). A verifier failure is logged (AGENT_FAILED) but does not
    trigger the fail-safe – the primary assessment stays valid."""
    holder: dict = {}
    jurisdiction = case.jurisdiction or "EU"
    normalize = _normalizer(med_ctx, jurisdiction)

    def attach(run: AgentRun) -> None:
        normalize(run)
        holder["dissent"], holder["code_mismatch"] = consensus.compare_medical(med, run.output, jurisdiction)
        if holder["dissent"] and stage1 is not None and stage1 is not med:
            # stage 1 agreed with the independent verifier on these fields -> the deviation came from the precedents
            s1_dissent, _ = consensus.compare_medical(stage1, run.output, jurisdiction)
            s1_fields = set((s1_dissent or {}).get("fields") or [])
            holder["dissent"]["precedent_driven"] = [f for f in holder["dissent"]["fields"] if f not in s1_fields]
        run.output["dissent"] = holder["dissent"]
        run.output["code_mismatch"] = holder["code_mismatch"]

    try:
        run = run_agent(db, "medical_verifier", dict(med_ctx), case=case, signal=sig, postprocess=attach)
    except Exception as exc:  # noqa: BLE001
        log.warning("medical verifier failed: %s", exc)
        return None
    dissent, mismatch = holder.get("dissent"), holder.get("code_mismatch")
    if mismatch:
        audit.record(db, "CODE_MISMATCH", "case", case.case_id, case_id=case.case_id, actor="medical_verifier",
                     actor_type="AGENT", payload={**mismatch, "verifierModel": run.model}, agent=run.meta())
    if dissent:
        dissent = {**dissent, "verifierModel": run.model, "verifierReasoningEffort": run.reasoning_effort}
        medical_dissent_total.add(1, {"fields": ",".join(dissent["fields"])})
        audit.record(db, "MEDICAL_DISSENT", "case", case.case_id, case_id=case.case_id, actor="medical_verifier",
                     actor_type="AGENT", payload=dissent, agent=run.meta())
    return dissent


def _run_reconciliation(db: Session, case: Case, sig: Signal, med: dict, device: dict, med_ctx: dict) -> dict:
    """Stage 2 (learning loop): reconcile the independent stage-1 result against <= 3 QA-approved precedents. The guard
    (learning.precedents.guard) locks hard-rule fields; a failure or no precedent leaves stage 1 untouched."""
    from ..learning import precedents as prec

    if (os.environ.get("PRECEDENTS_ENABLED") or "true").strip().lower() not in ("1", "true", "yes", "on"):
        return med
    jurisdiction = case.jurisdiction or "EU"
    facts = prec.case_facts(med, device, jurisdiction)
    try:
        chosen, retrieval = prec.retrieve(db, facts, exclude_case_id=case.case_id, narrative=sig.narrative or "")
    except Exception as exc:  # noqa: BLE001
        log.warning("precedent retrieval failed: %s", exc)
        return med
    if not chosen:
        return med
    plist = [prec.agent_view(p, prec.differences(facts, p)) for p in chosen]
    ctx = {"stage1": {k: med.get(k) for k in ("severity", "outcomes", "is_serious", "device_related", "causality",
                                             "imdrf", "implied_category", "reportability_tendency", "summary")},
           "case": facts, "precedents": plist, "jurisdiction": jurisdiction,
           **({"simulate_anchoring": True} if med_ctx.get("simulate_anchoring") else {})}
    def guard(run: AgentRun) -> None:
        def renorm(final: dict) -> None:
            final.pop("implied_category", None)
            final.pop("reportability_tendency", None)
            consensus.normalize_medical(final, device_family=device.get("device_family"), narrative=sig.narrative,
                                        jurisdiction=jurisdiction)

        from ..i18n import case_output_language

        prec.guard(med, run.output, plist, renorm, lang=case_output_language(db, case))
        run.output["retrieval"] = retrieval

    try:
        run = run_agent(db, "medical_reconciliation", ctx, case=case, signal=sig, postprocess=guard)
    except Exception as exc:  # noqa: BLE001
        log.warning("precedent reconciliation failed (stage 1 stands): %s", exc)
        return med
    out = run.output
    audit.record(db, "PRECEDENT_RECONCILIATION", "case", case.case_id, case_id=case.case_id,
                 actor="medical_reconciliation", actor_type="AGENT", agent=run.meta(),
                 payload={"precedent_ids": out.get("precedents_used"), "changed": out.get("changed"),
                          "applied_changes": out.get("applied_changes"), "rejected_changes": out.get("rejected_changes"),
                          "anchoring": out.get("anchoring"), "retrieval": retrieval})
    return out["final_assessment"] if out.get("changed") else med


def assess_case(db: Session, case: Case, sig: Signal, intake: dict | None, *, manual_extraction: bool = False,
                reuse: dict | None = None) -> Case:
    reuse = reuse or {}
    device = (intake or {}).get("device") or {}
    conflict = device.get("conflict")
    jurisdiction = case.jurisdiction or "EU"
    failed: list[str] = [] if intake else ["signal_intake"]
    med = corr = risk = dissent = shared = None
    if manual_extraction:
        # scan/image without CU or vision: do not let agents assess a placeholder text
        failed.append("extraction")
    if conflict:
        # contradictory UDI-DI/lot: no assessment against a possibly wrong product (fail-safe until a reviewer corrects it)
        failed.append("device_assignment")
        audit.record(db, "DEVICE_ASSIGNMENT_CONFLICT", "case", case.case_id, case_id=case.case_id, actor="system",
                     payload={"resolution": "FAILSAFE", **conflict})
    if intake and not manual_extraction and not conflict:
        med_ctx = {"narrative": sig.narrative, "source": sig.source, "device": device,
                   "extracted": intake.get("extracted"), "signal_id": str(sig.signal_id), "jurisdiction": jurisdiction,
                   "awareness_date": case.awareness_date.date().isoformat() if case.awareness_date else None}
        if reuse.get("medical_assessment"):  # partial re-run: earlier result of agent 2 (+ verifier) is reused
            med, dissent = reuse["medical_assessment"], reuse.get("dissent")
        else:
            try:
                med = run_agent(db, "medical_assessment", med_ctx, case=case, signal=sig,
                                postprocess=_normalizer(med_ctx, jurisdiction)).output
            except Exception:
                failed.append("medical_assessment")
            stage1 = med
            if med:  # stage 2: precedents (the verifier below never sees them -> precedent-only deviation = dissent)
                med = _run_reconciliation(db, case, sig, med, device, med_ctx)
            if med and verifier_enabled():
                dissent = _run_verifier(db, case, sig, med_ctx, med, stage1=stage1)
    if med:
        # make the live signal countable for correlation/trends
        sig.imdrf_code = med.get("primary_imdrf_code")
        sig.is_serious = bool(med.get("is_serious"))
        db.flush()
        from . import historical_index

        historical_index.schedule(db, sig.signal_id)  # re-assessment updates IMDRF/seriousness in the index
        # one source of case counts and rates for agents 3 and 4 (identical numbers in both outputs)
        try:
            shared = DbAgentTools(db).stats_snapshot(device.get("device_family"), med.get("primary_imdrf_code"),
                                                     device.get("lot_id"), str(sig.signal_id))
        except Exception as exc:  # noqa: BLE001
            log.warning("shared statistics failed: %s", exc)
            shared = None
        if reuse.get("correlation"):
            corr = reuse["correlation"]
        else:
            try:
                corr = run_agent(db, "correlation", {"device": device, "medical": med, "narrative": sig.narrative,
                                                     "signal_id": str(sig.signal_id), "source": sig.source,
                                                     "shared_statistics": shared},
                                 case=case, signal=sig).output
            except Exception:
                failed.append("correlation")
        for annex, codes in (med.get("imdrf") or {}).items():
            for c in codes:
                db.add(CaseImdrf(case_id=case.case_id, imdrf_code=c, annex=annex, origin="AI"))
        try:
            risk = run_agent(db, "risk_criticality", {"device": device, "medical": med, "correlation": corr or {},
                                                      "jurisdiction": jurisdiction, "source": sig.source, "trend_breach": False,
                                                      "shared_statistics": shared,
                                                      "awareness_date": case.awareness_date.isoformat()}, case=case, signal=sig).output
        except Exception:
            failed.append("risk_criticality")
    if risk and not failed:
        workflow.transition(db, case, "AI_ASSESSED", actor="risk_criticality", actor_type="AGENT",
                            payload={"failed_agents": failed, "category": ((risk or {}).get("proposal") or {}).get("category")})
        proposal = dict(risk["proposal"])
        case.ai_category = proposal["category"]
        case.is_serious = proposal["is_serious"]
        case.manual_assessment_required = False
        case.proposal = {**proposal, "risk_level": risk.get("risk_level"), "rationale": risk.get("rationale"),
                         "notifications": (corr or {}).get("notifications", []),
                         "resolution": risk.get("resolution"), **({"dissent": dissent} if dissent else {})}
        # M4 SPHT check; statistics basis = the backend calculation shared with agents 3/4 (contract section 4): Fabric
        # views when enabled and current, else Azure SQL (also on sql_fallback and on the risk agent's own SQL series)
        shared_stats = (shared or {}).get("statistics")
        stats_basis = shared_stats or risk.get("statistics")
        basis_source = "FABRIC" if shared_stats and shared.get("calc_source") == "fabric" else "SQL"
        case.proposal = {**case.proposal, "spht_check": spht.build(jurisdiction, case.proposal, med, stats_basis, corr,
                                                                    dissent, source=basis_source)}
        _protect_deadline(db, case, jurisdiction, med, dissent, source="AI_RUN")
        # reviewable only now: all agent runs are complete
        workflow.transition(db, case, "MEDICAL_REVIEW", actor="system", payload={"manual_assessment_required": False})
    else:
        reason = "MANUAL_EXTRACTION" if manual_extraction else "DEVICE_CONFLICT" if conflict else "AGENT_FAILURE"
        activate_failsafe(db, case, failed, reason, dissent=dissent, device_conflict=conflict, med=med)
    from . import evaldata

    evaldata.inherit_from_signal(db, case, sig)  # eval data: no deadline monitoring for the deadlines just set
    return case


def _protect_deadline(db: Session, case: Case, jurisdiction: str, med: dict | None, dissent: dict | None, *,
                      source: str, base_key: str | None = None, base_reason: str | None = None) -> dict:
    """Automatic path (deadline guard R1): set the protective deadline of the first assessment without ever relaxing or
    cancelling an open reporting deadline (a prevented relaxation is audited as DEADLINE_RELAXATION_BLOCKED)."""
    proposal = case.proposal or {}
    target = deadlines.protection_target(jurisdiction, proposal, med, dissent, base_key=base_key, base_reason=base_reason)
    insufficient = proposal.get("category") == "INSUFFICIENT_INFORMATION"
    res = deadlines.set_reporting_deadline(db, case, target["type"], [jurisdiction] if target["type"] else [],
                                           provisional=bool(target["applied"] or insufficient or base_key),
                                           mode="PROTECT", source=source)
    prot = {"type": target["type"], "days": target["days"], "applied": target["applied"],
            "proposal_type": target["proposal_type"], "reasons": target["reasons"], "blocked": bool(res["blocked"])}
    if res["blocked"]:  # the stricter open deadline keeps running: it is the effective protective deadline
        refs = deadlines.current_refs(db, case)
        gov = next((r for r in refs if r["jurisdiction"] == jurisdiction), None) or (
            min(refs, key=lambda r: r["dueDate"] or "") if refs else None)
        if gov:  # the target's reasons only explain the running deadline if it is of the same type
            keep = target["reasons"] if gov["deadlineType"] == target["type"] else []
            prot.update(type=gov["deadlineType"], days=gov["days"], applied=True,
                        reasons=[*keep, deadlines.message("DEADLINE_RELAXATION_BLOCKED", source=source)])
    case.proposal = {**(case.proposal or {}), "deadline_protection": prot}
    return res


def _conflict_text(lang: str | None, conflict: dict) -> str:
    def part(c: dict) -> str:
        if c.get("by") == "lot_number":
            return f"Lot {c.get('lot_number')} → {c.get('trade_name')}"
        if c.get("by") == "udi_di":
            return f"UDI-DI {c.get('udi_di')} → {c.get('trade_name')}"
        return L(lang, f"bisherige Zuordnung → {c.get('trade_name')}", f"previous assignment → {c.get('trade_name')}")

    parts = ", ".join(part(c) for c in conflict.get("candidates") or [])
    return L(lang, f"Widersprüchliche Produktzuordnung ({parts}) – keine automatische Zuordnung; UDI-DI/Lot in den "
                   "Falldaten korrigieren und die KI-Analyse erneut ausführen oder manuell bewerten (fail-safe)",
             f"Contradictory device assignment ({parts}) – no automatic assignment; correct UDI-DI/lot in the case data "
             "and re-run the AI analysis or assess manually (fail-safe)")


def activate_failsafe(db: Session, case: Case, failed: list[str], reason: str, *, dissent: dict | None = None,
                      error: str | None = None, device_conflict: dict | None = None, med: dict | None = None) -> Case:
    """Fail-safe instead of fail-silent: the case goes to AI_FAILED (never an empty review), keeps a conservative
    provisional 10-day deadline (or a stricter open/hinted one, never a later one) and can be re-run or taken over for
    manual assessment by the Medical Reviewer."""
    lang = case_output_language(db, case)
    rationale = [] if reason == "DEVICE_CONFLICT" else [
        L(lang, "Kein extrahierbarer Text (Scan/Bild) – manuelle Prüfung des Originaldokuments erforderlich (fail-safe)",
          "No extractable text (scan/image) – manual review of the original document required (fail-safe)")
        if reason == "MANUAL_EXTRACTION" else
        L(lang, "KI-Analyse fehlgeschlagen – KI-Analyse erneut ausführen oder manuell bewerten (fail-safe)",
          "AI analysis failed – re-run the AI analysis or assess manually (fail-safe)")]
    if device_conflict:
        rationale.append(_conflict_text(lang, device_conflict))
    case.manual_assessment_required = True
    case.ai_category = None
    case.proposal = {"category": None, "manual_assessment_required": True, "failed_agents": failed,
                     "failsafe_reason": reason, **({"dissent": dissent} if dissent else {}),
                     **({"error": error[:300]} if error else {}),
                     **({"device_conflict": device_conflict} if device_conflict else {}),
                     "rationale": rationale, "deadline_key": FAILSAFE_DEADLINE}
    case.proposal = {**case.proposal, "spht_check": spht.build(case.jurisdiction or "EU", case.proposal, med, None, None,
                                                                dissent)}
    _protect_deadline(db, case, case.jurisdiction or "EU", med, dissent, source="FAILSAFE", base_key=FAILSAFE_DEADLINE,
                      base_reason="DEADLINE_PROTECTION_FAILSAFE")
    audit.record(db, "FAILSAFE_ACTIVATED", "case", case.case_id, case_id=case.case_id,
                 payload={"failed_agents": failed, "provisional_deadline": FAILSAFE_DEADLINE, "reason": reason,
                          **({"error": error[:300]} if error else {}),
                          **({"device_conflict": device_conflict} if device_conflict else {})})
    if case.status != "AI_FAILED":
        workflow.transition(db, case, "AI_FAILED", actor="system",
                            payload={"failed_agents": failed, "failsafe_reason": reason})
    return case


# --------------------------------------------------------------------------------------------- re-run
RERUN_KEY_FIELDS = ("udiDi", "lotNumber", "eventDate", "implantDate", "awarenessDate", "outcome")


def request_rerun(db: Session, case: Case, *, actor: str, actor_role: str | None, justification: str,
                  from_step: str | None = None, kind: str = "AI_RERUN", confirm_reset_review: bool = False) -> Case:
    """Human-triggered re-run of the AI analysis (e.g. after AI_FAILED or corrected master data) as a new versioned run.
    The case goes back to TRIAGED (not reviewable) and the agent pipeline runs in the background (``run_case_ai``).
    The previous result is kept in the ledger (``previous_result``); an existing review decision is only reset with
    explicit confirmation."""
    from ..errors import ApiError

    if case.case_type != "INCIDENT":
        raise workflow.WorkflowError("re-run is only possible for incident cases", 409)
    if case.status not in workflow.RERUN_FROM:
        raise workflow.WorkflowError(f"re-run not allowed in status {case.status}", 409)
    from_step = (from_step or "").upper() or None
    if from_step == "INTAKE":
        from_step = None
    if from_step and from_step not in rerun_steps(db, case):
        raise ApiError(422, f"partial re-run from {from_step} not possible",
                       detail_de=f"Teil-Neubewertung ab „{perr.STEP_LABELS.get(from_step, from_step)}“ ist nicht möglich – "
                                 "der vorherige Schritt hat kein gültiges Ergebnis. Bitte komplett neu starten.")
    warning = review_reset_warning(db, case)
    if warning and not confirm_reset_review:
        raise ApiError(409, "review decision exists; confirmResetReview required", code="REVIEW_RESET_CONFIRMATION_REQUIRED",
                       detail_de=warning)
    previous = result_summary(db, case)
    version = run_version(db, case) + 1
    event = "EXTRACTION_RERUN_REQUESTED" if kind == "EXTRACTION_RERUN" else "AI_RERUN_REQUESTED"
    run_kind = kind if kind == "EXTRACTION_RERUN" else ("PARTIAL_RERUN" if from_step else "AI_RERUN")
    workflow.transition(db, case, "TRIAGED", actor=actor, actor_type="USER", actor_role=actor_role,
                        justification=justification,
                        payload={"reason": event, "previous_category": case.final_category or case.ai_category,
                                 "run_version": version})
    audit.record(db, event, "case", case.case_id, case_id=case.case_id, actor=actor, actor_type="USER",
                 actor_role=actor_role, justification=justification,
                 payload={"run_version": version, "kind": run_kind, "from_step": from_step, "review_reset": bool(warning),
                          "previous_status": previous.pop("status", None), "previous_result": previous,
                          "manual_corrections": sorted((case.manual_corrections or {}).keys())})
    return case


def rerun_steps(db: Session, case: Case) -> list[str]:
    """Steps a partial re-run may start from: every earlier step must have a valid (OK) result in the current version."""
    if case.case_type != "INCIDENT":
        return []
    latest = case_runs(db, case)
    ok = {k for k, a in latest.items() if a.status == "OK"}
    out = []
    if "signal_intake" in ok:
        out.append("MEDICAL")
        if "medical_assessment" in ok:
            out.append("CORRELATION")
            if "correlation" in ok:
                out.append("RISK")
    return out


def has_review_decision(db: Session, case: Case) -> bool:
    from ..models import AuditEvent, ReportabilityDecision, ReviewDecision

    since = db.scalar(select(AuditEvent.event_time).where(AuditEvent.case_id == case.case_id,
                                                         AuditEvent.event_type.in_(RERUN_EVENTS))
                      .order_by(AuditEvent.event_time.desc()).limit(1))
    q1 = select(ReviewDecision.review_decision_id).where(ReviewDecision.case_id == case.case_id,
                                                         ReviewDecision.review_type == "MEDICAL_REVIEW")
    q2 = select(ReportabilityDecision.decision_id).where(ReportabilityDecision.case_id == case.case_id)
    if since is not None:
        q1, q2 = q1.where(ReviewDecision.created_at > since), q2.where(ReportabilityDecision.decided_at > since)
    return db.scalar(q1.limit(1)) is not None or db.scalar(q2.limit(1)) is not None


def review_reset_warning(db: Session, case: Case) -> str | None:
    if case.case_type != "INCIDENT" or case.status not in workflow.RERUN_FROM or not has_review_decision(db, case):
        return None
    from ..server_texts import ui_lang

    lang = ui_lang()
    where = {"RA_REVIEW": L(lang, "Der Fall befindet sich bereits im RA Review.", "The case is already in RA review."),
             "DEFERRED": L(lang, "Der Fall wurde zurückgestellt.", "The case was deferred."),
             "INFO_REQUESTED": L(lang, "Es wurden Informationen angefordert.", "Information was requested.")}.get(case.status, "")
    return L(lang, f"Es liegt bereits eine Review-Entscheidung vor. {where} Ein Neustart setzt den Fall nach Abschluss der "
                   "KI-Analyse auf „Medical Review“ zurück; die bisherige Entscheidung bleibt im Audit-Trail erhalten, muss "
                   "aber neu getroffen werden.",
             f"A review decision already exists. {where} A re-run resets the case to “Medical review” once the AI analysis "
             "has finished; the previous decision is kept in the audit trail but must be made again.").replace("  ", " ")


def result_summary(db: Session, case: Case) -> dict:
    """Compact AI result of the current run version (stored as ``previous_result`` when a re-run is requested)."""
    latest = latest_assessments(db, case.case_id)
    med = effective_medical(latest)
    p = case.proposal or {}
    cand = ((p.get("resolution") or {}).get("candidates") or {})
    return {"status": "FAILED" if (case.status == "AI_FAILED" or p.get("manual_assessment_required")) else "COMPLETED",
            "category": case.final_category or case.ai_category or p.get("category"),
            "aiCategory": case.ai_category, "ruleCategory": cand.get("rules") or cand.get("rule"),
            "severity": med.get("severity"), "primaryImdrf": med.get("primary_imdrf_code"),
            "causality": med.get("causality"), "deadlineKey": p.get("deadline_key"), "deadlineDays": p.get("deadline_days"),
            "reportable": p.get("reportable"), "failedAgents": list(p.get("failed_agents") or []),
            "udiDi": _udi(db, case.device_id), "lotNumber": lot_number(db, case.lot_id)}


def _udi(db: Session, device_id) -> str | None:
    dev = db.get(DeviceMaster, device_id) if device_id else None
    return dev.udi_di if dev else None


def _primary_signal(db: Session, case: Case) -> Signal | None:
    link = db.scalar(select(CaseSignal).where(CaseSignal.case_id == case.case_id, CaseSignal.link_type == "PRIMARY")
                     .order_by(CaseSignal.linked_at))
    return db.get(Signal, link.signal_id) if link else None


def apply_corrections(data: dict, corrections: dict | None) -> dict:
    """Reviewer corrections take precedence over the submitted/extracted values in the agent input."""
    if not corrections:
        return data
    data = {**data, "device": dict(data.get("device") or {}), "patient": dict(data.get("patient") or {})}
    v = {k: (c or {}).get("value") for k, c in corrections.items()}
    if "udiDi" in v:
        data["device"]["udi_di"] = v["udiDi"]
        data["device"]["trade_name"] = None
    if "lotNumber" in v:
        data["device"]["lot_number"] = v["lotNumber"]
    for key, target in (("eventDate", "event_date"), ("implantDate", "implant_date"), ("jurisdiction", "jurisdiction"),
                        ("country", "country"), ("reporter", "reporter_type")):
        if key in v:
            data[target] = v[key]
    if "patientAge" in v:
        data["patient"]["age"] = v["patientAge"]
    if "patientSex" in v:
        data["patient"]["sex"] = v["patientSex"]
    if v.get("outcome"):
        data["outcome"] = v["outcome"]
        if v["outcome"].lower() not in (data.get("narrative") or "").lower():
            data["narrative"] = f"{data.get('narrative') or ''}\nOutcome (manuell korrigiert): {v['outcome']}".strip()
    if v.get("implantDate") and "implant" not in (data.get("narrative") or "").lower():
        data["narrative"] = f"{data.get('narrative') or ''}\nImplantationsdatum (manuell korrigiert): {v['implantDate']}".strip()
    return data


def _pending_rerun(db: Session, case: Case) -> dict:
    from ..models import AuditEvent

    ev = db.scalars(select(AuditEvent).where(AuditEvent.case_id == case.case_id, AuditEvent.event_type.in_(RERUN_EVENTS))
                    .order_by(AuditEvent.audit_event_id.desc()).limit(1)).first()
    return {**(ev.payload or {}), "event_type": ev.event_type} if ev else {}


def case_runs(db: Session, case: Case) -> dict[str, AgentAssessment]:
    """Latest assessment per agent for a case, including signal-level runs (initial intake has no case_id yet)."""
    sig_ids = [cs.signal_id for cs in case.signals if cs.link_type == "PRIMARY"]
    cond = AgentAssessment.case_id == case.case_id
    if sig_ids:
        cond = cond | (AgentAssessment.signal_id.in_(sig_ids) & AgentAssessment.case_id.is_(None))
    out: dict[str, AgentAssessment] = {}
    for a in db.scalars(select(AgentAssessment).where(cond).order_by(AgentAssessment.created_at)):
        out[a.agent_name] = a
    return out


def _authoritative_device(db: Session, case: Case, device: dict) -> dict:
    """Human master-data corrections are authoritative over the (re-)extracted device/lot."""
    corr = case.manual_corrections or {}
    device = dict(device or {})
    if "udiDi" in corr and case.device_id:
        dev = db.get(DeviceMaster, case.device_id)
        if dev is not None:
            device.update(device_id=str(dev.device_id), udi_di=dev.udi_di, trade_name=dev.trade_name,
                          device_family=dev.device_family)
    if "lotNumber" in corr and case.lot_id:
        device.update(lot_id=str(case.lot_id), lot_number=lot_number(db, case.lot_id))
    return device


def follow_up_signals(db: Session, case: Case) -> list[Signal]:
    links = [cs for cs in case.signals if cs.link_type == "FOLLOW_UP"]
    return [s for s in (db.get(Signal, cs.signal_id) for cs in sorted(links, key=lambda x: x.linked_at)) if s is not None]


def reextract_signal(db: Session, sig: Signal, *, actor: str) -> dict | None:
    """Re-extract the stored original document (current CU/vision configuration). Returns the new extraction meta or
    None when the signal has no stored document (JSON inject: submitted data are reused)."""
    from .. import extraction
    from . import documents

    raw = documents.read_bytes(sig)
    if raw is None:
        return None
    name = documents.file_name(sig) or "document"
    sub = dict(sig.submitted_fields or {})
    before = (sub.get("extraction") or {}).get("method")
    ext = extraction.extract_document(name, sig.content_type or "", raw, sub.get("source") or sig.source)
    sub.update(narrative=ext.text, extraction=ext.to_dict())
    sub.pop("document_text", None)
    sig.submitted_fields = sub
    if sig.extraction_meta:
        sig.extraction_meta = {**sig.extraction_meta, "method": ext.method, "documentKind": ext.document_kind,
                               "reason": ext.reason, "analyzer": ext.analyzer, "model": ext.model}
    audit.record(db, "DOCUMENT_REEXTRACTED", "signal", sig.signal_id,
                 case_id=(db.scalar(select(CaseSignal.case_id).where(CaseSignal.signal_id == sig.signal_id))),
                 actor=actor, actor_type="SYSTEM",
                 payload={"method_before": before, "method": ext.method, "document_kind": ext.document_kind,
                          "analyzer": ext.analyzer, "model": ext.model, "reason": ext.reason, "chars": len(ext.text or ""),
                          "raw_sha256": sig.raw_sha256})
    return ext.to_dict()


def run_case_ai(db: Session, case_id) -> Case:
    """Background part of the re-run: (re-extraction +) intake (duplicate detection skipped) + assessment for an existing
    case, or a partial re-run from MEDICAL/CORRELATION/RISK that reuses the earlier results of the previous steps.
    Manual corrections are authoritative; follow-up documents are added to the agent input."""
    case = db.get(Case, _uuid(case_id))
    if case is None or case.status != "TRIAGED":
        raise workflow.WorkflowError("case is not queued for AI analysis", 409)
    pending = _pending_rerun(db, case)
    from_step = pending.get("from_step")
    sig = _primary_signal(db, case)
    if sig is None:
        return activate_failsafe(db, case, ["signal_intake"], "AGENT_FAILURE", error="no primary signal")
    followups = follow_up_signals(db, case)
    if pending.get("event_type") == "EXTRACTION_RERUN_REQUESTED":
        from_step = None
        for s in [sig, *followups]:
            reextract_signal(db, s, actor="extraction")
        _step_commit(db)
    prev = case_runs(db, case)
    reuse: dict[str, Any] = {}
    if from_step:
        reuse["signal_intake"] = prev["signal_intake"].output
        if from_step in ("CORRELATION", "RISK"):
            reuse["medical_assessment"] = effective_medical(prev) or prev["medical_assessment"].output
            ver = prev.get("medical_verifier")
            reuse["dissent"] = (ver.output or {}).get("dissent") if ver is not None and ver.status == "OK" else None
        if from_step == "RISK":
            reuse["correlation"] = prev["correlation"].output
    data = apply_corrections(dict(sig.submitted_fields or {}), case.manual_corrections)
    data.setdefault("extraction", {"method": "llm", "document_kind": "text"})
    texts = [f"Folgeinformation ({(s.title or s.external_ref or 'Dokument')}, {s.created_at:%Y-%m-%d}):\n"
             f"{(s.submitted_fields or {}).get('narrative') or s.narrative or ''}"
             for s in followups if ((s.submitted_fields or {}).get("extraction") or {}).get("method") != "manual"]
    if texts:
        data["narrative"] = "\n\n".join([data.get("narrative") or "", *texts]).strip()
    manual = (data["extraction"] or {}).get("method") == "manual" and not texts
    raw_text = "\n".join(x for x in (data.get("title"), data.get("narrative"), data.get("document_text")) if x)
    # reset the previous AI result (the history stays in the ledger and agent_assessment)
    case.ai_category = case.final_category = None
    case.is_serious = None
    case.proposal = None
    case.manual_assessment_required = False
    for row in list(case.imdrf_codes):
        if row.origin == "AI":  # reviewer codes (HUMAN) stay
            db.delete(row)
    db.flush()
    if "signal_intake" in reuse:
        intake = dict(reuse["signal_intake"])
    else:
        intake_ctx = {"signal": {**data, "signal_id": str(sig.signal_id), "source": sig.source, "country": sig.country,
                                 "event_date": data.get("event_date"), "skip_duplicate_check": True}}
        try:
            intake = run_agent(db, "signal_intake", intake_ctx, case=case, signal=sig).output
        except Exception:
            log.exception("intake agent failed on re-run")
            intake = None
        if intake:
            _apply_intake(sig, intake)
    if intake:
        intake, conflict = _device_guard(db, sig, intake, case=case)
        corrected = case.manual_corrections or {}
        if "udiDi" not in corrected:
            case.device_id = sig.device_id
            family = (intake.get("device") or {}).get("device_family")
            case.device_family = family if conflict else (family or case.device_family)
        if "lotNumber" not in corrected:
            case.lot_id = sig.lot_id
        if "eventDate" not in corrected:
            case.event_date = sig.event_date or case.event_date
        case.event_description = sig.narrative
        intake = {**intake, "device": _authoritative_device(db, case, intake.get("device") or {})}
    assess_case(db, case, sig, intake, manual_extraction=manual and not case.manual_corrections, reuse=reuse)
    return case


def mark_case_ai_failed(db: Session, case: Case, error: str) -> None:
    """Background exception / lost queue: never leave a case in a 'running' state forever."""
    if case.status in ("RECEIVED", "TRIAGED", "AI_ASSESSED"):
        if case.status == "RECEIVED":
            workflow.transition(db, case, "TRIAGED", actor="system")
        activate_failsafe(db, case, (case.proposal or {}).get("failed_agents") or ["pipeline"], "AGENT_FAILURE",
                          error=error)


# --------------------------------------------------------------------------------------------- trend cases
def create_trend_case(db: Session, ind: PmsPlanIndicator, ts: TrendSignal) -> Case:
    dev = db.scalar(select(DeviceMaster).where(DeviceMaster.device_family == ind.device_family,
                                               DeviceMaster.legacy_flag == False).order_by(DeviceMaster.udi_di))
    jurisdiction = ind.market or "EU"
    now = utcnow()
    case = Case(case_number=workflow.next_case_number(db, "TRD"), status="RECEIVED", case_type="TREND",
                title=f"Trendsignal {ind.code}: {ind.name}"[:300], device_id=dev.device_id if dev else None,
                device_family=ind.device_family, jurisdiction=jurisdiction, awareness_date=now, trend_signal_id=ts.trend_signal_id,
                event_description=(f"Statistisch signifikanter Anstieg ({ind.method}): {ts.observed} Ereignisse bei {ts.exposure} "
                                   f"Implantaten = {ts.value}/1000 vs. Baseline {ts.baseline}/1000, p={ts.p_value}"),
                is_serious=False, ai_category="TREND")
    db.add(case)
    db.flush()
    ts.case_id = case.case_id
    audit.record(db, "CASE_CREATED", "case", case.case_id, case_id=case.case_id, actor="correlation", actor_type="AGENT",
                 to_status="RECEIVED", payload={"case_number": case.case_number, "trend_signal_id": str(ts.trend_signal_id),
                                                "indicator": ind.code})
    workflow.transition(db, case, "TRIAGED", actor="correlation", actor_type="AGENT")
    crit = rules.classify(jurisdiction=jurisdiction, device_related=True, outcomes=[], unanticipated=False, trend_breach=True)
    proposal = {k: crit[k] for k in ("category", "is_serious", "reportable", "spht", "trend_relevant", "fsca_review_recommended",
                                     "report_type", "deadline_key", "deadline_days", "legal_basis", "channel", "form")}
    proposal["jurisdiction"] = jurisdiction
    due, _ = rules.deadline_for(jurisdiction, proposal["deadline_key"], now)
    proposal["deadline_due_at"] = due.isoformat()
    case.proposal = {**proposal, "risk_level": "MEDIUM", "rationale": crit["reasons"], "indicator": ind.code,
                     "statistics": ts.details}
    aa = AgentAssessment(case_id=case.case_id, agent_name="risk_criticality", agent_version="1.0.0", provider="deterministic",
                         ruleset_version=crit["ruleset_version"], output={"proposal": proposal, "statistics": ts.details,
                                                                          "rationale": crit["reasons"], "risk_level": "MEDIUM"},
                         confidence=0.95, trace_id=current_trace_id())
    db.add(aa)
    workflow.transition(db, case, "AI_ASSESSED", actor="risk_criticality", actor_type="AGENT", payload={"category": "TREND"})
    deadlines.set_reporting_deadline(db, case, proposal["deadline_key"], [jurisdiction], mode="PROTECT", source="SYSTEM")
    workflow.transition(db, case, "MEDICAL_REVIEW", actor="system")
    return case


def reactivate_deferred_for_trend(db: Session, ind: PmsPlanIndicator, trend_case: Case) -> list[Case]:
    """New trend information reactivates deferred cases of the same family (concept 4.1)."""
    out = []
    for c in db.scalars(select(Case).where(Case.status == "DEFERRED", Case.device_family == ind.device_family)):
        workflow.transition(db, c, "MEDICAL_REVIEW", payload={"reason": "new trend signal", "indicator": ind.code,
                                                              "trend_case": trend_case.case_number})
        out.append(c)
    return out


def lot_number(db: Session, lot_id) -> str | None:
    lot = db.get(Lot, lot_id) if lot_id else None
    return lot.lot_number if lot else None
