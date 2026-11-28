"""M3a (API contract docs/api-contract-eval2-mdr87.md section 3.1-3.4): awareness basis, missing information items and
information requests, source reliability and the RA/PRRC awareness clarification.

Everything here is derived from case/signal data and the ledger, except :func:`decide_clarification`. Nothing changes a
deadline: the awareness date starts the reporting clock (Art. 87 MDR) and stays untouched by information requests,
follow-up documents, the source reliability or a clarification outcome.
"""
from __future__ import annotations

import re
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..models import (AuditEvent, Case, DeviceMaster, ReportabilityDecision, ReviewDecision, current_decision_order,
                      utcnow)
from ..observability import current_trace_id
from ..reporting.labels import OUTCOMES, LocalLabels, lang_of
from . import casefields, deadlines
from .workflow import WorkflowError

FIXED_KEYS = ("REPORTER", "PATIENT_IDENTIFIER", "DEVICE_IDENTIFICATION", "UDI_DI", "LOT_NUMBER", "EVENT_DATE",
              "IMPLANT_DATE", "PATIENT_OUTCOME", "CLINICAL_DOCUMENTATION")
GROUPS = {"REPORTER": "REPORTER", "PATIENT_IDENTIFIER": "PATIENT", "DEVICE_IDENTIFICATION": "DEVICE", "UDI_DI": "DEVICE",
          "LOT_NUMBER": "DEVICE", "EVENT_DATE": "EVENT", "IMPLANT_DATE": "EVENT", "PATIENT_OUTCOME": "PATIENT",
          "CLINICAL_DOCUMENTATION": "CLINICAL"}
# case field (casefields.case_fields) that fills a fixed key
KEY_FIELD = {"REPORTER": "reporter", "UDI_DI": "udiDi", "LOT_NUMBER": "lotNumber", "EVENT_DATE": "eventDate",
             "IMPLANT_DATE": "implantDate", "PATIENT_OUTCOME": "outcome"}
# AI free texts (medicalAssessment.missingInformation) that a fixed key already covers are not listed as AI_n
COVERED_BY = tuple((re.compile(p, re.I), k) for p, k in (
    (r"\blos\b|\bcharge\b|chargen|\blot\b|serien|serial", "LOT_NUMBER"),
    (r"\budi", "UDI_DI"),
    (r"melder|reporter", "REPORTER"),
    (r"implant(ations)?datum|implant(ation)? date|date of implant", "IMPLANT_DATE"),
    (r"ereignisdatum|event date|datum des vorkommnisses|date of (the )?(incident|event)", "EVENT_DATE"),
    (r"outcome|verlauf|ausgang", "PATIENT_OUTCOME"),
    (r"produktangabe|produktidentifikation|device identification", "DEVICE_IDENTIFICATION"),
    (r"arztbrief|klinikbericht|entlassbrief|discharge letter|clinical report", "CLINICAL_DOCUMENTATION"),
    (r"pseudonym|patient identifier", "PATIENT_IDENTIFIER"),
))
AI_KEY = re.compile(r"^AI_(\d+)$")
# sources without a patient context (own lab/quality test): patient and clinical keys do not apply
NO_PATIENT_SOURCES = ("QUALITY_TEST",)
PATIENT_KEYS = ("PATIENT_IDENTIFIER", "IMPLANT_DATE", "PATIENT_OUTCOME", "CLINICAL_DOCUMENTATION")
CLARIFY_ROLES = ("RAReviewer", "PRRC")
OUTCOMES_CLARIFICATION = ("AWARE", "IN_DOUBT", "NOT_AWARE")

# source reliability, most trusted first; the more sceptical of rule baseline and AI wins (contract 3.3, VORLAEUFIG E6)
RELIABILITY_ORDER = ("CONFIRMED", "CREDIBLE", "UNVERIFIED", "VAGUE")
BASELINE = {"QUALITY_TEST": "CONFIRMED", "HOSPITAL": "CREDIBLE", "LITERATURE": "CREDIBLE", "AUTHORITY": "CREDIBLE",
            "EUDAMED": "CREDIBLE", "PATIENT": "UNVERIFIED", "SOCIAL_MEDIA": "UNVERIFIED"}
RATIONALE = LocalLabels({
    "CONFIRMED": ("Own quality test with documented test data ({source}).",
                  "Eigener Qualitätstest mit dokumentierten Prüfdaten ({source})."),
    "CREDIBLE": ("Professional or official source ({source}); plausible, not independently verified.",
                 "Fachliche oder behördliche Quelle ({source}); plausibel, nicht unabhängig verifiziert."),
    "UNVERIFIED": ("Lay or unverified source ({source}); statements not yet substantiated by documents.",
                   "Laien- bzw. nicht verifizierte Quelle ({source}); Aussagen noch nicht durch Dokumente belegt."),
    "VAGUE": ("Vague notification ({source}) without concrete device identification; awareness clarification by RA/PRRC "
              "required.",
              "Vage Mitteilung ({source}) ohne konkrete Produktidentifikation; Kenntnis-Klärung durch RA/PRRC erforderlich."),
    "AI": ("The AI assessment rates the source more sceptically than the source-type baseline ({source}).",
           "Die KI-Bewertung stuft die Quelle skeptischer ein als der Grundwert des Quellentyps ({source})."),
})

_iso = casefields._iso
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


def _ts(v: datetime | None) -> datetime | None:
    return deadlines._utc(v)


def _rank(reliability: str | None) -> int:
    return RELIABILITY_ORDER.index(reliability) if reliability in RELIABILITY_ORDER else -1


def _ai_num(key: str) -> int:
    m = AI_KEY.match(key)
    return int(m.group(1)) if m else 0


def _medical(db: Session, c: Case) -> dict:
    from .pipeline import effective_medical, latest_assessments

    return effective_medical(latest_assessments(db, c.case_id)) or {}


def _follow_ups(db: Session, c: Case) -> list:
    from .pipeline import follow_up_signals

    return follow_up_signals(db, c)


def _decisions(db: Session, c: Case, review_type: str, action: str | None = None) -> list[ReviewDecision]:
    stmt = select(ReviewDecision).where(ReviewDecision.case_id == c.case_id, ReviewDecision.review_type == review_type)
    if action:
        stmt = stmt.where(ReviewDecision.action == action)
    return list(db.scalars(stmt.order_by(ReviewDecision.created_at)))


def _changes(r: ReviewDecision) -> dict:
    return r.changes if isinstance(r.changes, dict) else {}


# --------------------------------------------------------------------------------------------- 3.1 awareness
def awareness(db: Session, c: Case) -> dict:
    """``CaseDetail.awareness``: basis of the awareness date (deadline start) and its correction history."""
    from .. import i18n

    sig = casefields.primary_signal(db, c)
    received = _iso((sig.created_at if sig is not None else None) or c.created_at)
    supplied = bool(((sig.submitted_fields if sig is not None else None) or {}).get("awareness_date"))
    state = {"basis": "SIGNAL_AWARENESS_DATE" if supplied else "SIGNAL_RECEIPT",
             "basisNote": deadlines.message("AWARENESS_BASIS_SIGNAL_DATE" if supplied else "AWARENESS_BASIS_RECEIPT"),
             "determinedBy": "signal_intake", "determinedAt": received, "justification": None}
    history = []
    events = db.scalars(select(AuditEvent).where(AuditEvent.case_id == c.case_id,
                                                 AuditEvent.event_type == "CASE_FIELDS_CORRECTED")
                        .order_by(AuditEvent.audit_event_id))
    for e in events:
        d = next((x for x in ((e.payload or {}).get("diff") or [])
                  if isinstance(x, dict) and x.get("field") == "awarenessDate"), None)
        if d is None:
            continue
        history.append({"awarenessDate": d.get("before"), "basis": state["basis"], "determinedBy": state["determinedBy"],
                        "determinedAt": state["determinedAt"], "justification": state["justification"]})
        state = {"basis": "MANUAL_CORRECTION", "basisNote": None, "determinedBy": e.actor,
                 "determinedAt": _iso(e.event_time), "justification": e.justification}
    by = state["determinedBy"]
    name = i18n.user_names(db, [by]).get(by) if by != "signal_intake" else None
    if state["basis"] == "MANUAL_CORRECTION":
        state["basisNote"] = deadlines.message("AWARENESS_BASIS_MANUAL_CORRECTION", by=name or by)
    return {"receivedAt": received, "awarenessDate": _iso(c.awareness_date), "basis": state["basis"],
            "basisNote": state["basisNote"], "determinedBy": by, "determinedByName": name,
            "determinedAt": state["determinedAt"], "history": history}


# --------------------------------------------------------------------------------------------- 3.2 missing information
def normalize_keys(raw) -> list[str]:
    """``requestedItems`` / ``fulfillsItems``: list or comma-separated string -> upper-case keys without duplicates."""
    parts = raw.split(",") if isinstance(raw, str) else list(raw or [])
    out: list[str] = []
    for p in parts:
        k = str(p or "").strip().upper()
        if k and k not in out:
            out.append(k)
    return out


def _ai_texts(med: dict | None) -> list[str]:
    out: list[str] = []
    for x in (med or {}).get("missing_information") or []:
        t = (x.get("text") or x.get("label") or x.get("item")) if isinstance(x, dict) else x
        t = str(t or "").strip()
        if t and not any(rx.search(t) for rx, _ in COVERED_BY) and t.lower() not in {o.lower() for o in out}:
            out.append(t)
    return out


def _known_ai_labels(reqs: list[ReviewDecision], fups: list) -> dict[str, str]:
    """AI_n -> free text as fixed at request or fulfilment time (keeps the numbering stable across AI re-runs)."""
    out: dict[str, str] = {}
    sources = [_changes(r).get("itemLabels") for r in reqs] + [(s.submitted_fields or {}).get("fulfills_labels")
                                                               for s in fups]
    for labels in sources:
        for k, v in (labels or {}).items() if isinstance(labels, dict) else ():
            if AI_KEY.match(str(k)) and v:
                out.setdefault(str(k), str(v))
    return out


def _current_ai(med: dict | None, known: dict[str, str]) -> dict[str, str]:
    """Current AI_n -> label: known texts keep their key, new texts get the next free number."""
    by_text: dict[str, str] = {}
    for k in sorted(known, key=_ai_num):
        by_text.setdefault(known[k].strip().lower(), k)
    n = max((_ai_num(k) for k in known), default=0)
    cur: dict[str, str] = {}
    for t in _ai_texts(med):
        k = by_text.get(t.lower())
        if k is None or k in cur:
            n += 1
            k = f"AI_{n}"
        cur[k] = t
    return cur


def _missing_fixed(c: Case, sig, fields: dict, med: dict | None, fups: list) -> set[str]:
    sub = (sig.submitted_fields if sig is not None else None) or {}
    sub_dev = sub.get("device") or {}
    ex = (sig.extracted_fields if sig is not None else None) or {}

    def has(key: str) -> bool:
        return (fields.get(key) or {}).get("value") not in (None, "")

    out = set()
    if not has("reporter"):
        out.add("REPORTER")
    # the server always generates the case pseudonym (PSN-...); missing means the signal names no patient (age or
    # sex; "U" = unknown)
    if not (has("patientAge") or (fields.get("patientSex") or {}).get("value") not in (None, "", "U")):
        out.add("PATIENT_IDENTIFIER")
    if not c.device_id:
        out.add("DEVICE_IDENTIFICATION")
    if not (has("udiDi") or sub_dev.get("udi_di")):
        out.add("UDI_DI")
    if not (has("lotNumber") or sub_dev.get("serial_number") or ex.get("serial_number")):
        out.add("LOT_NUMBER")
    if not (has("eventDate") or sub.get("event_date")):
        out.add("EVENT_DATE")
    if not (has("implantDate") or sub.get("implant_date")):
        out.add("IMPLANT_DATE")
    if not (has("outcome") or sub.get("outcome") or (med or {}).get("outcomes")):
        out.add("PATIENT_OUTCOME")
    if (sig is None or sig.source != "HOSPITAL") and not fups:
        out.add("CLINICAL_DOCUMENTATION")
    return out


def known_keys(db: Session, c: Case, med: dict | None = None) -> tuple[set[str], dict[str, str]]:
    """Keys accepted in ``requestedItems``/``fulfillsItems`` (all fixed keys + current and earlier AI_n) and the current
    AI labels (stored with a request so the numbering stays stable)."""
    med = _medical(db, c) if med is None else med
    known = _known_ai_labels(_decisions(db, c, "MEDICAL_REVIEW", "REQUEST_INFO"), _follow_ups(db, c))
    cur = _current_ai(med, known)
    return set(FIXED_KEYS) | set(known) | set(cur), {**known, **cur}


def check_keys(keys: list[str], valid: set[str], field: str = "requestedItems") -> list[str]:
    unknown = [k for k in keys if k not in valid]
    if unknown:
        raise WorkflowError(f"unknown {field}: {', '.join(unknown)}", 422, code="VALIDATION_ERROR",
                            detail_de=f"Unbekannte Angaben-Schlüssel ({field}): {', '.join(unknown)}.",
                            extra={"field": field, "unknownKeys": unknown})
    return keys


def information(db: Session, c: Case, med: dict | None = None, fields: dict | None = None,
                *, with_requests: bool = True) -> tuple[list[dict], list[dict], str]:
    """``missingInformationItems``, ``informationRequests`` and ``informationStatus`` (incident cases only)."""
    if c.case_type != "INCIDENT":
        return [], [], "COMPLETE"
    med = _medical(db, c) if med is None else med
    if fields is None:
        fields = casefields.case_fields(db, c)[0]
    sig = casefields.primary_signal(db, c)
    reqs = _decisions(db, c, "MEDICAL_REVIEW", "REQUEST_INFO")
    fups = _follow_ups(db, c)
    missing = _missing_fixed(c, sig, fields, med, fups)
    # no patient context (own lab test): patient/clinical keys are listed only if a reviewer requested them anyway
    not_applicable = set(PATIENT_KEYS) if sig is not None and sig.source in NO_PATIENT_SOURCES else set()
    known = _known_ai_labels(reqs, fups)
    cur_ai = _current_ai(med, known)
    labels = {**known, **cur_ai}

    def latest_request(key: str):
        return next((r for r in reversed(reqs) if key in (_changes(r).get("requestedItems") or [])), None)

    def latest_fulfilment(key: str):
        return next((s for s in reversed(fups) if key in ((s.submitted_fields or {}).get("fulfills_items") or [])), None)

    items = []
    for key in [*FIXED_KEYS, *sorted(labels, key=_ai_num)]:
        ai = key not in GROUPS
        req, ful = latest_request(key), latest_fulfilment(key)
        if key in not_applicable and req is None and ful is None:
            continue
        is_missing = key in cur_ai if ai else key in missing
        f = fields.get(KEY_FIELD.get(key, "")) or {}
        manual_at = f.get("correctedAt") if f.get("origin") == "MANUAL" else None
        received_at = None
        if ful is not None and (req is None or _ts(ful.created_at) >= _ts(req.created_at)):
            status, received_at = "RECEIVED", _iso(ful.created_at)
        elif is_missing:
            status = "REQUESTED" if req is not None else "OPEN"
        elif req is not None:
            status, received_at = "RECEIVED", manual_at
        elif manual_at and f.get("before") in (None, "") and f.get("value") not in (None, ""):
            status, received_at = "RECEIVED", manual_at  # filled in by a reviewer correction
        else:
            continue
        items.append({"key": key, "label": labels.get(key) if ai else None, "group": "CLINICAL" if ai else GROUPS[key],
                      "source": "AI" if ai else "RULE", "status": status,
                      "requestedAt": _iso(req.created_at) if req is not None else None, "receivedAt": received_at,
                      "requestId": str(req.review_decision_id) if req is not None else None})
    states = {i["status"] for i in items}
    status = "REQUESTED" if "REQUESTED" in states else "OPEN" if "OPEN" in states else "COMPLETE"
    requests: list[dict] = []
    if with_requests and reqs:
        from .. import i18n

        names = i18n.user_names(db, [r.user_id for r in reqs])
        requests = [{"id": str(r.review_decision_id), "requestedAt": _iso(r.created_at), "requestedBy": r.user_id,
                     "requestedByName": names.get(r.user_id), "recipient": _changes(r).get("recipient"),
                     "items": list(_changes(r).get("requestedItems") or []), "note": r.justification} for r in reqs]
    return items, requests, status


# --------------------------------------------------------------------------------------------- 3.3 source assessment
def _ai_source(med: dict | None) -> tuple[str | None, dict]:
    m = med or {}
    sa = m.get("source_assessment") if isinstance(m.get("source_assessment"), dict) else {}
    v = m.get("source_reliability") or sa.get("reliability")
    v = str(v).strip().upper() if v else None
    return (v if v in RELIABILITY_ORDER else None), sa


def _device_named(db: Session, c: Case, sig) -> bool:
    """The signal identifies a concrete product: submitted UDI-DI/lot/serial number/trade name, a lot number, the
    trade name or UDI-DI in the text, or a reviewer-confirmed device. A device inferred only from a generic keyword
    (e.g. "heart valve") does not count."""
    if sig is None:
        return bool(c.device_id)
    sub_dev = (sig.submitted_fields or {}).get("device") or {}
    if any(sub_dev.get(k) for k in ("udi_di", "lot_number", "serial_number", "trade_name")):
        return True
    corr = c.manual_corrections or {}
    if c.device_id and ("udiDi" in corr or "lotNumber" in corr):
        return True
    if (sig.extracted_fields or {}).get("lot_number"):
        return True
    dev = db.get(DeviceMaster, c.device_id) if c.device_id else None
    text = (sig.narrative or "").lower()
    return bool(dev is not None and text and any(v and v.lower() in text for v in (dev.trade_name, dev.udi_di)))


def source_assessment(db: Session, c: Case, med: dict | None = None, fields: dict | None = None) -> dict | None:
    """``CaseDetail.sourceAssessment``; the more sceptical of source-type baseline and AI wins. Never relaxes a deadline."""
    if c.case_type != "INCIDENT":
        return None
    from ..server_texts import ui_lang

    med = _medical(db, c) if med is None else med
    if fields is None:
        fields = casefields.case_fields(db, c)[0]
    sig = casefields.primary_signal(db, c)
    source = (sig.source if sig is not None else None) or "UNKNOWN"
    rule = BASELINE.get(source, "UNVERIFIED")
    if rule == "UNVERIFIED" and not _device_named(db, c, sig):
        rule = "VAGUE"
    ai, sa = _ai_source(med)
    reliability = ai if ai is not None and _rank(ai) > _rank(rule) else rule
    origin = "RULE" if ai is None or _rank(ai) < _rank(rule) else "RULE+AI" if ai == rule else "AI"
    rationale = (sa.get("rationale") or RATIONALE["AI"].format(source=source)) if origin == "AI" \
        else RATIONALE[reliability].format(source=source)
    facts = [f"{f.get('label') or k}: {f['value']}" for k, f in fields.items()
             if k not in ("awarenessDate", "jurisdiction") and f.get("origin") in ("SUBMITTED", "MANUAL")
             and f.get("value") not in (None, "")]
    sentences = [s.strip()[:300] for s in _SENTENCE.split((c.event_description or "").strip()) if s.strip()][:3]
    i = lang_of(ui_lang())
    outcomes = [OUTCOMES[o][i] for o in (med or {}).get("outcomes") or [] if o in OUTCOMES]
    if reliability == "CONFIRMED":  # own documented test: the narrative is the documented finding
        facts, claims = facts + sentences, outcomes
    else:
        claims = sentences + outcomes
    if isinstance(sa.get("claims"), list) and sa["claims"]:
        claims = [str(x) for x in sa["claims"]]
    if isinstance(sa.get("documented_facts"), list) and sa["documented_facts"]:
        facts = [str(x) for x in sa["documented_facts"]]
    return {"reliability": reliability, "sourceType": source, "claims": claims[:5], "documentedFacts": facts,
            "rationale": rationale, "origin": origin}


# --------------------------------------------------------------------------------------------- 3.4 clarification
def _reported(db: Session, c: Case) -> bool:
    dec = db.scalar(select(ReportabilityDecision).where(ReportabilityDecision.case_id == c.case_id)
                    .order_by(*current_decision_order()))
    return bool(dec is not None and dec.is_reportable)


def clarification(db: Session, c: Case, source: dict | None, user=None) -> tuple[dict, bool]:
    """``awarenessClarification`` and ``canResolveAwarenessClarification``. Required for an incident with category
    INSUFFICIENT_INFORMATION or a VAGUE source until it is reported (a REPORTABLE decision supersedes it)."""
    from .. import i18n
    from ..schemas import rule_category

    reasons = []
    if c.case_type == "INCIDENT" and not _reported(db, c):
        cat = rule_category(c.final_category or c.ai_category or (c.proposal or {}).get("category"))
        if cat == "INSUFFICIENT_INFORMATION":
            reasons.append(deadlines.message("AWARENESS_CLARIFICATION_INSUFFICIENT_INFORMATION"))
        if (source or {}).get("reliability") == "VAGUE":
            reasons.append(deadlines.message("AWARENESS_CLARIFICATION_VAGUE_SOURCE", sourceType=source.get("sourceType")))
    required = bool(reasons)
    decisions = _decisions(db, c, "AWARENESS_CLARIFICATION")
    last = decisions[-1] if decisions else None
    names = i18n.user_names(db, [last.user_id]) if last is not None else {}
    out = {"required": required, "status": "RESOLVED" if last is not None else "PENDING" if required else "NOT_REQUIRED",
           "reasons": reasons, "outcome": last.action if last is not None else None,
           "justification": last.justification if last is not None else None,
           "decidedBy": last.user_id if last is not None else None,
           "decidedByName": names.get(last.user_id) if last is not None else None,
           "decidedAt": _iso(last.created_at) if last is not None else None,
           "history": [{"outcome": r.action, "justification": r.justification, "decidedBy": r.user_id,
                        "decidedAt": _iso(r.created_at)} for r in decisions]}
    can = bool(user is not None and user.has(*CLARIFY_ROLES) and c.status in casefields.EDIT_STATES
               and (required or last is not None))
    return out, can


def summary_flags(db: Session, c: Case) -> dict:
    """CaseSummary: ``informationStatus`` and ``awarenessClarificationPending`` (actionable only in review states)."""
    if c.case_type != "INCIDENT":
        return {"informationStatus": "COMPLETE", "awarenessClarificationPending": False}
    med = _medical(db, c)
    fields = casefields.case_fields(db, c)[0]
    _, _, status = information(db, c, med, fields, with_requests=False)
    pending = False
    if c.status in casefields.EDIT_STATES:
        cl, _ = clarification(db, c, source_assessment(db, c, med, fields))
        pending = cl["status"] == "PENDING"
    return {"informationStatus": status, "awarenessClarificationPending": pending}


def detail(db: Session, c: Case, med: dict | None, fields: dict, user=None) -> dict:
    """The M3a keys of ``CaseDetail`` (``med`` None/empty: no valid AI assessment, fail-safe)."""
    med = med or {}
    items, requests, status = information(db, c, med, fields)
    source = source_assessment(db, c, med, fields)
    cl, can = clarification(db, c, source, user)
    return {"awareness": awareness(db, c), "missingInformationItems": items, "informationStatus": status,
            "informationRequests": requests, "sourceAssessment": source, "awarenessClarification": cl,
            "canResolveAwarenessClarification": can}


def decide_clarification(db: Session, c: Case, body, user) -> Case:
    """``POST /cases/{id}/awareness-clarification``: RA/PRRC decision, repeatable, no status or deadline change."""
    if not user.has(*CLARIFY_ROLES):
        raise WorkflowError("awareness clarification requires role RAReviewer or PRRC", 403)
    if c.status not in casefields.EDIT_STATES:
        raise WorkflowError(f"awareness clarification not possible in status {c.status}", 409,
                            code="INVALID_STATUS_FOR_CLARIFICATION",
                            detail_de=f"Die Kenntnis-Klärung ist im Status {c.status} nicht möglich.")
    justification = (body.justification or "").strip()
    if not justification:
        raise WorkflowError("justification required", 422)
    role = user.primary_role(*CLARIFY_ROLES)
    med = _medical(db, c)
    cl, _ = clarification(db, c, source_assessment(db, c, med, casefields.case_fields(db, c)[0]))
    rd = ReviewDecision(case_id=c.case_id, review_type="AWARENESS_CLARIFICATION", action=body.outcome,
                        changes={"required": cl["required"], "reasons": cl["reasons"]}, diff=[], ai_overridden=False,
                        justification=justification, user_id=user.user_id, role=role, trace_id=current_trace_id())
    db.add(rd)
    db.flush()
    audit.record(db, "AWARENESS_CLARIFICATION_DECIDED", "review_decision", rd.review_decision_id, case_id=c.case_id,
                 actor=user.user_id, actor_type="USER", actor_role=role, justification=justification,
                 payload={"outcome": body.outcome, "previous_outcome": cl["outcome"], "required": cl["required"],
                          "reasons": cl["reasons"], "deadlines_changed": False})
    c.updated_at = utcnow()
    return c


def not_reportable_lock(db: Session, c: Case) -> None:
    """RA ``NOT_REPORTABLE`` is blocked while the clarification is pending or its outcome is IN_DOUBT (contract 3.4)."""
    if c.case_type != "INCIDENT":
        return
    med = _medical(db, c)
    cl, _ = clarification(db, c, source_assessment(db, c, med, casefields.case_fields(db, c)[0]))
    if cl["status"] == "PENDING":
        raise WorkflowError("awareness clarification by RA/PRRC required before NOT_REPORTABLE", 422,
                            code="AWARENESS_CLARIFICATION_REQUIRED",
                            detail_de="Vor „nicht meldepflichtig“ ist die Kenntnis-Klärung durch RA/PRRC erforderlich.",
                            extra={"reasons": cl["reasons"]})
    if cl["outcome"] == "IN_DOUBT":
        raise WorkflowError("awareness in doubt: a (possibly incomplete) initial report is required", 422,
                            code="AWARENESS_IN_DOUBT_REPORT_REQUIRED",
                            detail_de="Kenntnis im Zweifel: Eine fristgerechte, ggf. unvollständige Erstmeldung ist "
                                      "erforderlich.",
                            extra={"hint": deadlines.message("AWARENESS_IN_DOUBT_HINT")})
