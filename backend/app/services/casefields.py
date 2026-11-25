"""Reviewer correction of case master data (Stammdaten-Korrektur), AI status and process stepper of a case.

Every correction needs a justification and is written append-only to the ledger (CASE_FIELDS_CORRECTED with old/new
value, actor, justification, timestamp). Manually corrected values are marked ``origin = MANUAL`` and take precedence
over the AI extraction, also in a later AI re-run. A change of the awareness date or the jurisdiction never shortens a
running deadline silently: the caller must confirm the deadline impact explicitly.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, rules
from ..reporting.labels import LocalLabels
from ..models import AgentAssessment, AuditEvent, Case, CaseSignal, DeviceMaster, Lot, Signal, utcnow
from . import deadlines
from .workflow import WorkflowError

EDIT_ROLES = ("MedicalReviewer", "RAReviewer", "Admin")
EDIT_STATES = ("AI_FAILED", "MEDICAL_REVIEW", "INFO_REQUESTED", "DEFERRED", "RA_REVIEW")
AI_RUNNING_STATES = ("RECEIVED", "TRIAGED", "AI_ASSESSED")
FIELD_LABELS = LocalLabels({
    "udiDi": ("UDI-DI", "UDI-DI"), "lotNumber": ("Lot / batch number", "Lot-/Chargennummer"), "deviceName": ("Device", "Produkt"),
    "deviceFamily": ("Device family", "Produktfamilie"), "implantDate": ("Implantation date", "Implantationsdatum"),
    "eventDate": ("Date of incident", "Datum des Vorkommnisses"),
    "awarenessDate": ("Date of manufacturer awareness", "Datum der Kenntnisnahme durch den Hersteller"),
    "patientAge": ("Patient age", "Patientenalter"), "patientSex": ("Patient sex", "Geschlecht"),
    "outcome": ("Patient outcome", "Ausgang für den Patienten"), "jurisdiction": ("Jurisdiction", "Jurisdiktion"),
    "country": ("Country", "Land"), "reporter": ("Reporter", "Melder"),
})
READONLY = ("deviceName", "deviceFamily")
EDITABLE = tuple(k for k in FIELD_LABELS if k not in READONLY)
RERUN_FIELDS = ("udiDi", "lotNumber", "eventDate", "implantDate", "awarenessDate", "outcome")
# extraction field name per case field (signal.extraction_meta.fields / extracted_fields)
_XF = {"udiDi": "udi_di", "lotNumber": "lot_number", "implantDate": "implant_date", "eventDate": "event_date",
       "patientAge": "patient_age", "patientSex": "patient_sex", "outcome": "outcome", "country": "country"}


class FieldError(WorkflowError):
    def __init__(self, message: str, status_code: int = 422, *, detail_de: str | None = None, code: str | None = None,
                 extra: dict | None = None):
        super().__init__(message, status_code, detail_de=detail_de, code=code, extra=extra)


def _iso(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        return (v if v.tzinfo else v.replace(tzinfo=timezone.utc)).isoformat()
    return v.isoformat() if isinstance(v, date) else str(v)


def primary_signal(db: Session, c: Case) -> Signal | None:
    link = db.scalar(select(CaseSignal).where(CaseSignal.case_id == c.case_id).order_by(CaseSignal.linked_at))
    return db.get(Signal, link.signal_id) if link else None


# --------------------------------------------------------------------------------------------- AI status
def failed_agents(c: Case) -> list[str]:
    return list((c.proposal or {}).get("failed_agents") or []) if c.manual_assessment_required or c.status == "AI_FAILED" else []


def failsafe_reason(c: Case) -> str | None:
    if not (c.manual_assessment_required or c.status == "AI_FAILED"):
        return None
    p = c.proposal or {}
    return p.get("failsafe_reason") or ("MANUAL_EXTRACTION" if "extraction" in (p.get("failed_agents") or []) else "AGENT_FAILURE")


def ai_status(c: Case) -> str:
    if c.case_type != "INCIDENT":
        return "NOT_APPLICABLE"
    if c.status in AI_RUNNING_STATES:
        return "RUNNING"
    if c.status == "AI_FAILED" or (c.manual_assessment_required and (c.proposal or {}).get("category") is None):
        return "FAILED"
    return "COMPLETED"


def can_rerun(c: Case) -> bool:
    # a re-run is allowed in every review state; if a review decision already exists the API asks for confirmation
    return c.case_type == "INCIDENT" and c.status in ("AI_FAILED", "MEDICAL_REVIEW", "DEFERRED", "INFO_REQUESTED", "RA_REVIEW")


# --------------------------------------------------------------------------------------------- fields view
def case_fields(db: Session, c: Case, user_roles: list[str] | None = None) -> tuple[dict, bool]:
    sig = primary_signal(db, c)
    sub = (sig.submitted_fields if sig else None) or {}
    sub_dev, sub_pat = sub.get("device") or {}, sub.get("patient") or {}
    ex = (sig.extracted_fields if sig else None) or {}
    xf = ((sig.extraction_meta if sig else None) or {}).get("fields") or {}
    dev = db.get(DeviceMaster, c.device_id) if c.device_id else None
    lot = db.get(Lot, c.lot_id) if c.lot_id else None
    corr = c.manual_corrections or {}
    can_edit = c.status in EDIT_STATES and (user_roles is None or any(r in EDIT_ROLES for r in user_roles))

    def ai_or_sub(key: str, value, submitted) -> tuple:
        if value in (None, ""):
            return None, "NONE"
        return value, ("SUBMITTED" if submitted not in (None, "") else "AI")

    raw = {
        "udiDi": ai_or_sub("udiDi", dev.udi_di if dev else ex.get("udi_di"), sub_dev.get("udi_di")),
        "lotNumber": ai_or_sub("lotNumber", lot.lot_number if lot else ex.get("lot_number"), sub_dev.get("lot_number")),
        "deviceName": (dev.trade_name, "AI") if dev else (None, "NONE"),
        "deviceFamily": (c.device_family, "AI") if c.device_family else (None, "NONE"),
        "implantDate": ai_or_sub("implantDate", ex.get("implant_date") or (xf.get("implant_date") or {}).get("value"),
                                 sub.get("implant_date")),
        "eventDate": ai_or_sub("eventDate", _iso(c.event_date), sub.get("event_date")),
        "awarenessDate": (_iso(c.awareness_date), "SUBMITTED"),
        "patientAge": ai_or_sub("patientAge", ex.get("patient_age") if ex.get("patient_age") is not None else sub_pat.get("age"),
                                sub_pat.get("age")),
        "patientSex": ai_or_sub("patientSex", ex.get("patient_sex") or (sub_pat.get("sex") if sub_pat.get("sex") not in ("U", None) else None),
                                sub_pat.get("sex") if sub_pat.get("sex") != "U" else None),
        "outcome": ai_or_sub("outcome", ex.get("outcome") or (xf.get("outcome") or {}).get("value"), sub.get("outcome")),
        "jurisdiction": (c.jurisdiction, "SUBMITTED" if sub.get("jurisdiction") else "AI") if c.jurisdiction else (None, "NONE"),
        "country": ai_or_sub("country", sig.country if sig else None, sub.get("country")),
        "reporter": ai_or_sub("reporter", (sig.reporter_type if sig else None) or sub.get("reporter_type"), sub.get("reporter_type")),
    }
    out = {}
    for key, (value, origin) in raw.items():
        x = xf.get(_XF.get(key, "")) or {}
        f = {"value": value, "origin": origin, "label": FIELD_LABELS[key], "editable": can_edit and key not in READONLY,
             "confidence": x.get("confidence") if origin == "AI" else (1.0 if origin == "SUBMITTED" else None),
             "quote": x.get("quote"), "correctedBy": None, "correctedAt": None, "justification": None}
        if key in corr:
            m = corr[key]
            f.update(value=m.get("value"), origin="MANUAL", confidence=None, correctedBy=m.get("by"), correctedAt=m.get("at"),
                     justification=m.get("justification"), before=m.get("before"))
        out[key] = f
    return out, can_edit


# --------------------------------------------------------------------------------------------- PATCH fields
def master_lots(db: Session, udi_di: str | None) -> list[dict]:
    stmt = select(Lot, DeviceMaster).join(DeviceMaster, Lot.device_id == DeviceMaster.device_id)
    if udi_di:
        stmt = stmt.where(DeviceMaster.udi_di == udi_di)
    return [{"lotNumber": lot.lot_number, "udiDi": dev.udi_di, "deviceName": dev.trade_name, "deviceFamily": dev.device_family,
             "manufacturingDate": _iso(lot.manufacturing_date)}
            for lot, dev in db.execute(stmt.order_by(DeviceMaster.udi_di, Lot.lot_number))]


def _parse_date(key: str, v) -> date | None:
    if v in (None, ""):
        return None
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError as exc:
        raise FieldError(f"invalid date for {key}: {v}", detail_de=f"Ungültiges Datum für {FIELD_LABELS.de(key)}: {v}") from exc


def _deadline_impact(db: Session, c: Case, awareness: datetime, jurisdiction: str) -> dict | None:
    """``deadlineImpact`` of an awareness/jurisdiction correction on the open case-level deadlines (API contract 1.2):
    ``{before, after, shortened, deadlineType}`` plus ``relaxed`` and ``items`` per deadline; None if no due date moves."""
    open_dls = [d for d in deadlines.open_deadlines(db, c.case_id) if d.case_id == c.case_id and d.report_id is None]
    if not open_dls:
        return None
    items, after_dues = [], []
    for d in open_dls:
        j = jurisdiction if d.jurisdiction == c.jurisdiction else d.jurisdiction
        due, _ = rules.deadline_for(j, d.deadline_type, awareness)
        after_dues.append(due)
        cmp = deadlines.compare(due, d.deadline_type, d.due_at, d.deadline_type)
        items.append({"jurisdiction": j, "previousJurisdiction": d.jurisdiction if j != d.jurisdiction else None,
                      "deadlineType": d.deadline_type, "targetDeadlineType": d.deadline_type,
                      "before": deadlines._iso(d.due_at), "after": due.isoformat(),
                      "effect": "SHORTENED" if cmp < 0 else "RELAXED" if cmp > 0 else "UNCHANGED"})
    if all(i["effect"] == "UNCHANGED" for i in items):
        return None
    before = min(open_dls, key=lambda d: deadlines._utc(d.due_at))
    b, after = deadlines._utc(before.due_at), min(after_dues)
    return {"before": b.isoformat(), "after": after.isoformat(), "shortened": after < b,
            "deadlineType": before.deadline_type, "relaxed": any(i["effect"] == "RELAXED" for i in items), "items": items}


def update_fields(db: Session, c: Case, changes: dict, justification: str, *, user, confirm_deadline_change: bool = False,
                  reason_codes: dict | None = None, reason_code: str | None = None, reason_text: str | None = None) -> dict:
    """Apply reviewer corrections. Returns {"changed": [...], "rerunRecommended": bool, "deadlineImpact": dict|None}."""
    if not any(r in EDIT_ROLES for r in user.roles):
        raise FieldError("editing case fields requires role MedicalReviewer or RAReviewer", 403,
                         detail_de="Stammdaten-Korrektur erfordert die Rolle MedicalReviewer oder RAReviewer.")
    if c.status not in EDIT_STATES:
        raise FieldError(f"case fields cannot be edited in status {c.status}", 409,
                         detail_de="Felder können nur im Medical Review, RA Review oder bei fehlgeschlagener KI-Analyse "
                                   "bearbeitet werden.")
    if not (justification or "").strip():
        raise FieldError("justification required", detail_de="Für die Korrektur ist eine Begründung erforderlich.")
    if not changes:
        raise FieldError("no changes", detail_de="Keine Änderungen übermittelt.")
    unknown = [k for k in changes if k not in EDITABLE]
    if unknown:
        raise FieldError(f"fields not editable: {unknown}", detail_de=f"Nicht bearbeitbare Felder: {', '.join(unknown)}")
    current, _ = case_fields(db, c)
    new: dict = {}
    device = db.get(DeviceMaster, c.device_id) if c.device_id else None
    # ---- validation (master data, consistency)
    if "udiDi" in changes:
        device = db.scalar(select(DeviceMaster).where(DeviceMaster.udi_di == str(changes["udiDi"] or "").strip()))
        if device is None:
            raise FieldError(f"unknown UDI-DI {changes['udiDi']}",
                             detail_de=f"UDI-DI {changes['udiDi']} ist nicht in den Produktstammdaten vorhanden.")
        new["udiDi"] = device.udi_di
    lot = None
    if "lotNumber" in changes and changes["lotNumber"] not in (None, ""):
        lots = list(db.scalars(select(Lot).where(Lot.lot_number == str(changes["lotNumber"]).strip())))
        if not lots:
            raise FieldError(f"unknown lot {changes['lotNumber']}",
                             detail_de=f"Lot {changes['lotNumber']} ist nicht in den Stammdaten vorhanden.")
        lot = next((x for x in lots if device is None or x.device_id == device.device_id), None)
        if lot is None:
            raise FieldError(f"lot {changes['lotNumber']} does not belong to UDI-DI {device.udi_di}",
                             detail_de=f"Lot {changes['lotNumber']} gehört nicht zum Produkt {device.trade_name} "
                                       f"({device.udi_di}).")
        if device is None:
            device = db.get(DeviceMaster, lot.device_id)
            new["udiDi"] = device.udi_di
        new["lotNumber"] = lot.lot_number
    elif "udiDi" in changes and c.lot_id:
        old_lot = db.get(Lot, c.lot_id)
        if old_lot and old_lot.device_id != device.device_id:
            raise FieldError("current lot does not belong to the new UDI-DI",
                             detail_de=f"Das bisherige Lot {old_lot.lot_number} passt nicht zum neuen Produkt – bitte "
                                       "passendes Lot auswählen.")
    for key in ("implantDate", "eventDate"):
        if key in changes:
            d = _parse_date(key, changes[key])
            if d and d > date.today():
                raise FieldError(f"{key} in the future", detail_de=f"{FIELD_LABELS.de(key)} darf nicht in der Zukunft liegen.")
            new[key] = d.isoformat() if d else None
    awareness = c.awareness_date if c.awareness_date.tzinfo else c.awareness_date.replace(tzinfo=timezone.utc)
    if "awarenessDate" in changes:
        try:
            aw = datetime.fromisoformat(str(changes["awarenessDate"]).replace("Z", "+00:00"))
        except ValueError as exc:
            raise FieldError("invalid awarenessDate", detail_de="Ungültiges Awareness-Datum.") from exc
        if aw.tzinfo is None:
            if aw.time() == datetime.min.time() and aw.date() == awareness.date():
                aw = awareness  # date-only input of the recorded awareness day keeps the recorded time
            else:
                aw = aw.replace(hour=aw.hour or 9, tzinfo=timezone.utc)
        if aw > utcnow():
            raise FieldError("awarenessDate in the future", detail_de="Das Awareness-Datum darf nicht in der Zukunft liegen.")
        awareness = aw
        new["awarenessDate"] = aw.isoformat()
    jurisdiction = c.jurisdiction or "EU"
    if "jurisdiction" in changes:
        j = str(changes["jurisdiction"] or "").upper()
        if j not in rules.JURISDICTIONS:
            raise FieldError(f"unknown jurisdiction {j}", detail_de=f"Unbekannte Jurisdiktion {j} (EU, IE, GB, NI).")
        jurisdiction = j
        new["jurisdiction"] = j
    if "patientAge" in changes:
        v = changes["patientAge"]
        if v not in (None, ""):
            try:
                v = int(v)
            except (TypeError, ValueError) as exc:
                raise FieldError("invalid patientAge", detail_de="Patientenalter muss eine Zahl sein.") from exc
            if not 0 <= v <= 120:
                raise FieldError("invalid patientAge", detail_de="Patientenalter muss zwischen 0 und 120 liegen.")
        new["patientAge"] = v if v != "" else None
    if "patientSex" in changes:
        v = (str(changes["patientSex"] or "U")).upper()[:1]
        if v not in ("M", "F", "U"):
            raise FieldError("invalid patientSex", detail_de="Geschlecht muss M, F oder U sein.")
        new["patientSex"] = v
    for key in ("outcome", "reporter"):
        if key in changes:
            new[key] = (str(changes[key]).strip() or None) if changes[key] is not None else None
    if "country" in changes:
        v = (str(changes["country"] or "")).upper().strip()
        if v and len(v) != 2:
            raise FieldError("invalid country", detail_de="Land als ISO-Code mit 2 Buchstaben angeben (z. B. IE).")
        new["country"] = v or None

    diff = [{"field": k, "label": FIELD_LABELS[k], "before": current[k]["value"], "after": v,
             "beforeOrigin": current[k]["origin"]}
            for k, v in new.items() if str(current[k]["value"] or "") != str(v or "")]
    if not diff:
        raise FieldError("no effective change", detail_de="Die Werte entsprechen bereits dem aktuellen Stand.")
    changed = {d["field"] for d in diff}
    from ..learning import catalog

    try:  # mandatory correction reason per field (feedback dataset / learning loop)
        reasons = catalog.resolve_reasons([d["field"] for d in diff], reason_codes, reason_code, reason_text,
                                          labels=FIELD_LABELS)
    except WorkflowError as exc:
        raise FieldError(str(exc), 422, detail_de=str(exc), code="REASON_CODE_REQUIRED") from exc

    # ---- deadline impact (never silently shorten / move a running deadline; never relax it – API contract 1.2, E2)
    impact = None
    if changed & {"awarenessDate", "jurisdiction"}:
        impact = _deadline_impact(db, c, awareness, jurisdiction)
        later_awareness = "awarenessDate" in changed and (awareness - deadlines._utc(c.awareness_date)).total_seconds() >= 1
        if later_awareness or (impact and impact["relaxed"]):
            raise FieldError("the correction would relax the reporting deadline (later awareness date or longer deadline); "
                             "not permitted", 422, code="DEADLINE_RELAXATION_NOT_PERMITTED", extra={"deadlineImpact": impact},
                             detail_de="Die Korrektur würde die Meldefrist lockern (späteres Kenntnisdatum oder längere "
                                       "Frist). Das ist bis zu einer fachlichen Regel nicht zulässig – auch nicht mit "
                                       "Begründung.")
        if impact and not confirm_deadline_change:
            raise FieldError("deadline change requires confirmation", 409, code="DEADLINE_CHANGE_CONFIRMATION_REQUIRED",
                             detail_de=("Die Änderung verschiebt die laufende Meldefrist nach vorne (Frist wird kürzer): "
                                        f"{impact['before'][:10]} → {impact['after'][:10]}. Bitte bestätigen."),
                             extra={"deadlineImpact": impact})

    # ---- apply
    now, actor = utcnow(), user.user_id
    corr = dict(c.manual_corrections or {})
    for d in diff:
        corr[d["field"]] = {"value": d["after"], "before": d["before"], "beforeOrigin": d["beforeOrigin"], "by": actor,
                            "at": now.isoformat(), "justification": justification}
    c.manual_corrections = corr
    if "udiDi" in changed or "lotNumber" in changed:
        c.device_id = device.device_id if device else c.device_id
        c.device_family = device.device_family if device else c.device_family
        if lot is not None:
            c.lot_id = lot.lot_id
        elif "udiDi" in changed:
            c.lot_id = None if (c.lot_id and db.get(Lot, c.lot_id).device_id != device.device_id) else c.lot_id
    if "eventDate" in changed:
        c.event_date = date.fromisoformat(new["eventDate"]) if new["eventDate"] else None
    if "awarenessDate" in changed:
        c.awareness_date = awareness
    if "jurisdiction" in changed:
        c.jurisdiction = jurisdiction
    c.updated_at = now
    role = next((r for r in EDIT_ROLES if r in user.roles), None)
    audit.record(db, "CASE_FIELDS_CORRECTED", "case", c.case_id, case_id=c.case_id, actor=actor, actor_type="USER",
                 actor_role=role, justification=justification,
                 payload={"diff": diff, "origin": "MANUAL", "reasonCodes": reasons, "reasonText": reason_text,
                          **({"deadlineImpact": impact} if impact else {})})
    from ..learning import feedback

    feedback.record_corrections(db, c, source="FIELD_EDIT", diff=diff, reasons=reasons, reason_text=reason_text,
                                justification=justification, user=user, role=role)
    if impact:
        _recompute_deadlines(db, c, actor, justification, impact)
    return {"changed": sorted(changed), "rerunRecommended": bool(changed & set(RERUN_FIELDS)), "deadlineImpact": impact}


def _recompute_deadlines(db: Session, c: Case, actor: str, justification: str, impact: dict) -> None:
    open_dls = [d for d in deadlines.open_deadlines(db, c.case_id) if d.report_id is None]
    specs = [(d.deadline_type, d.jurisdiction, bool(d.legal_basis and d.legal_basis.startswith("PROVISORISCH"))) for d in open_dls]
    deadlines.cancel_open(db, c, f"recomputed after correction: {justification[:120]}", actor,
                          tuple({s[0] for s in specs}))
    juris = c.jurisdiction or "EU"
    for dtype, j, provisional in specs:
        deadlines.create_deadline(db, c, dtype, juris if len(specs) == 1 else j, c.awareness_date, provisional=provisional,
                                  actor=actor)
    audit.record(db, "DEADLINE_RECALCULATED", "case", c.case_id, case_id=c.case_id, actor=actor, actor_type="USER",
                 justification=justification, payload=impact)


# --------------------------------------------------------------------------------------------- process stepper
STEP_LABELS = [
    ("SIGNAL_RECEIVED", "Signal eingegangen"), ("EXTRACTION", "Extraktion"),
    ("AI_MEDICAL", "KI-Bewertung (Medical + Verifier)"), ("CORRELATION", "Korrelation/Statistik"),
    ("RISK_DEADLINE", "Risiko/Frist"), ("MEDICAL_REVIEW", "Medical Review"), ("RA_REVIEW", "RA Review"),
    ("REPORT_APPROVAL", "Bericht/Vier-Augen"), ("SUBMISSION", "Einreichung"), ("ACK_CLOSED", "ACK/abgeschlossen"),
]
# index of the first step that is not yet done for a case status
_STATUS_POS = {"RECEIVED": 1, "TRIAGED": 2, "AI_ASSESSED": 4, "AI_FAILED": 5, "MEDICAL_REVIEW": 5, "DEFERRED": 5,
               "INFO_REQUESTED": 5, "RA_REVIEW": 6, "REPORT_DRAFTED": 7, "SUBMISSION_APPROVED": 8, "SUBMITTED": 9,
               "SUBMISSION_FAILED": 8, "ACKNOWLEDGED": 9, "CLOSED": 10, "CLOSED_NOT_REPORTABLE": 7}
_AGENT_STEP = {"EXTRACTION": ("signal_intake",), "AI_MEDICAL": ("medical_assessment", "medical_verifier"),
               "CORRELATION": ("correlation",), "RISK_DEADLINE": ("risk_criticality",)}
_FAILED_STEP = {"signal_intake": "EXTRACTION", "extraction": "EXTRACTION", "device_assignment": "EXTRACTION",
                "medical_assessment": "AI_MEDICAL", "correlation": "CORRELATION", "risk_criticality": "RISK_DEADLINE",
                "pipeline": "AI_MEDICAL"}


def process_steps(db: Session, c: Case) -> list[dict]:
    sig = primary_signal(db, c)
    events = list(db.scalars(select(AuditEvent).where(AuditEvent.case_id == c.case_id).order_by(AuditEvent.audit_event_id)))
    reruns = [e for e in events if e.event_type in ("AI_RERUN_REQUESTED", "EXTRACTION_RERUN_REQUESTED")]
    rerun_at = reruns[-1].event_time if reruns else None
    # partial re-run: upstream agent results are reused and stay valid for the stepper
    reused = {"MEDICAL": {"signal_intake"}, "CORRELATION": {"signal_intake", "medical_assessment", "medical_verifier"},
              "RISK": {"signal_intake", "medical_assessment", "medical_verifier", "correlation"}}.get(
        ((reruns[-1].payload or {}).get("from_step") if reruns else None) or "", set())

    def last_transition(to: tuple[str, ...], frm: tuple[str, ...] | None = None):
        for e in reversed(events):
            if e.to_status in to and (frm is None or e.from_status in frm) and e.event_type != "CASE_CREATED":
                return e
        return None

    sig_ids = [cs.signal_id for cs in c.signals]
    runs = list(db.scalars(select(AgentAssessment).where(
        (AgentAssessment.case_id == c.case_id) | (AgentAssessment.signal_id.in_(sig_ids) if sig_ids else False))
        .order_by(AgentAssessment.created_at)))
    if rerun_at is not None:
        runs = [r for r in runs if _aware(r.created_at) >= _aware(rerun_at) or r.agent_name in reused]
    latest: dict[str, AgentAssessment] = {}
    for r in runs:
        latest[r.agent_name] = r
    pos = _STATUS_POS.get(c.status, 0)
    failed = {_FAILED_STEP.get(a, "AI_MEDICAL") for a in failed_agents(c)}
    first_failed = min((i for i, (k, _) in enumerate(STEP_LABELS) if k in failed), default=None)
    trend = c.case_type != "INCIDENT"
    steps = []
    for i, (key, label) in enumerate(STEP_LABELS):
        st: dict = {"key": key, "label": label, "status": "open", "at": None, "actor": None, "detail": None}
        if key == "SIGNAL_RECEIVED":
            st.update(status="done", at=_iso(sig.created_at if sig else c.created_at),
                      actor=(sig.source if sig else ("Trend-Erkennung" if trend else None)))
        elif key in _AGENT_STEP:
            run = next((latest[a] for a in _AGENT_STEP[key] if a in latest and latest[a].status == "OK"), None)
            if trend:
                st.update(status="done" if key == "RISK_DEADLINE" else "skipped",
                          detail="Statistisches Trendsignal" if key != "RISK_DEADLINE" else "Trendmeldung (Art. 88)")
                if key == "RISK_DEADLINE":
                    st["at"] = _iso(c.created_at)
            elif key in failed:
                reason = failsafe_reason(c) if key == "EXTRACTION" else None
                st.update(status="error", detail="Kein extrahierbarer Text – manuelle Prüfung" if reason == "MANUAL_EXTRACTION"
                          else "Produktzuordnung widersprüchlich (UDI-DI/Lot) – manuelle Prüfung"
                          if reason == "DEVICE_CONFLICT" else "Agent fehlgeschlagen")
                fr = next((latest[a] for a in _AGENT_STEP[key] if a in latest), None)
                st["at"] = _iso(fr.created_at) if fr else None
            elif run is not None and c.status not in AI_RUNNING_STATES:
                st.update(status="done", at=_iso(run.created_at), actor=f"{run.agent_name} ({run.model or run.provider})")
                if key == "EXTRACTION" and sig and sig.extraction_meta:
                    st["detail"] = f"Methode: {sig.extraction_meta.get('method')}"
                if key == "RISK_DEADLINE" and c.proposal and c.proposal.get("deadline_days"):
                    st["detail"] = f"{c.proposal.get('category')} – {c.proposal.get('deadline_days')} Tage"
            elif first_failed is not None and i > first_failed:
                st.update(status="skipped", detail="Nicht ausgeführt (fail-safe)")
            elif c.status in AI_RUNNING_STATES:
                if run is not None:
                    st.update(status="done", at=_iso(run.created_at), actor=f"{run.agent_name} ({run.model or run.provider})")
                elif all(s["status"] == "done" for s in steps):
                    st["status"] = "active"
            elif run is not None:
                st.update(status="done", at=_iso(run.created_at), actor=run.agent_name)
        elif key == "MEDICAL_REVIEW":
            e = last_transition(("RA_REVIEW",), ("MEDICAL_REVIEW",))
            if c.status in ("MEDICAL_REVIEW", "DEFERRED", "INFO_REQUESTED"):
                st.update(status="active", detail={"DEFERRED": "Zurückgestellt", "INFO_REQUESTED": "Informationen angefordert"}
                          .get(c.status, "Manuelle Bewertung (ohne KI)" if c.manual_assessment_required else None))
            elif c.status == "AI_FAILED":
                st.update(status="open", detail="Wartet auf erneute KI-Analyse oder manuelle Bewertung")
            elif pos > i and e:
                st.update(status="done", at=_iso(e.event_time), actor=e.actor)
        elif key == "RA_REVIEW":
            e = last_transition(("REPORT_DRAFTED", "CLOSED_NOT_REPORTABLE"), ("RA_REVIEW",))
            if c.status == "RA_REVIEW":
                st["status"] = "active"
            elif pos > i and e:
                st.update(status="done", at=_iso(e.event_time), actor=e.actor,
                          detail="Nicht meldepflichtig" if c.status == "CLOSED_NOT_REPORTABLE" else "Meldepflichtig")
        elif c.status == "CLOSED_NOT_REPORTABLE":
            st.update(status="skipped", detail="Geschlossen – nicht meldepflichtig" if key == "ACK_CLOSED" else None)
            if key == "ACK_CLOSED":
                e = last_transition(("CLOSED_NOT_REPORTABLE",))
                st["at"] = _iso(e.event_time) if e else None
        elif key == "REPORT_APPROVAL":
            e = last_transition(("SUBMISSION_APPROVED",))
            if c.status == "REPORT_DRAFTED":
                st.update(status="active", detail="Bericht im Entwurf – Freigabe PRRC (Vier-Augen)")
            elif pos > i and e:
                st.update(status="done", at=_iso(e.event_time), actor=e.actor)
        elif key == "SUBMISSION":
            e = last_transition(("SUBMITTED",))
            if c.status == "SUBMISSION_APPROVED":
                st["status"] = "active"
            elif c.status == "SUBMISSION_FAILED":
                st.update(status="error", detail="Übermittlung fehlgeschlagen")
            elif pos > i and e:
                st.update(status="done", at=_iso(e.event_time), actor=e.actor)
        elif key == "ACK_CLOSED":
            e = last_transition(("CLOSED", "ACKNOWLEDGED"))
            if c.status == "SUBMITTED":
                st.update(status="active", detail="Warte auf ACK")
            elif c.status == "ACKNOWLEDGED":
                st.update(status="active", at=_iso(e.event_time) if e else None, detail="ACK erhalten – Abschluss offen")
            elif c.status == "CLOSED" and e:
                st.update(status="done", at=_iso(e.event_time), actor=e.actor)
        steps.append(st)
    for st in steps:
        st["labelEn"] = _STEP_LABELS_EN.get(st["key"], st["label"])
        st["detailEn"] = _detail_en(st["detail"])
    return steps


_STEP_LABELS_EN = {"SIGNAL_RECEIVED": "Signal received", "EXTRACTION": "Extraction",
                   "AI_MEDICAL": "AI assessment (medical + verifier)", "CORRELATION": "Correlation/statistics",
                   "RISK_DEADLINE": "Risk/deadline", "MEDICAL_REVIEW": "Medical review", "RA_REVIEW": "RA review",
                   "REPORT_APPROVAL": "Report/four-eyes", "SUBMISSION": "Submission", "ACK_CLOSED": "ACK/closed"}
_DETAIL_EN = {
    "Statistisches Trendsignal": "Statistical trend signal", "Trendmeldung (Art. 88)": "Trend report (Art. 88)",
    "Kein extrahierbarer Text – manuelle Prüfung": "No extractable text – manual review",
    "Produktzuordnung widersprüchlich (UDI-DI/Lot) – manuelle Prüfung":
        "Contradictory device assignment (UDI-DI/lot) – manual review",
    "Agent fehlgeschlagen": "Agent failed", "Nicht ausgeführt (fail-safe)": "Not executed (fail-safe)",
    "Zurückgestellt": "Deferred", "Informationen angefordert": "Information requested",
    "Manuelle Bewertung (ohne KI)": "Manual assessment (without AI)",
    "Wartet auf erneute KI-Analyse oder manuelle Bewertung": "Waiting for AI re-run or manual assessment",
    "Nicht meldepflichtig": "Not reportable", "Meldepflichtig": "Reportable",
    "Geschlossen – nicht meldepflichtig": "Closed – not reportable",
    "Bericht im Entwurf – Freigabe PRRC (Vier-Augen)": "Report draft – PRRC approval (four-eyes)",
    "Übermittlung fehlgeschlagen": "Submission failed", "Warte auf ACK": "Waiting for ACK",
    "ACK erhalten – Abschluss offen": "ACK received – closure pending",
}


def _detail_en(d: str | None) -> str | None:
    if d is None:
        return None
    if d in _DETAIL_EN:
        return _DETAIL_EN[d]
    if d.startswith("Methode: "):
        return "Method: " + d[len("Methode: "):]
    if d.endswith(" Tage"):
        return d[: -len(" Tage")] + " days"
    return d


def _aware(v: datetime) -> datetime:
    return v if v.tzinfo else v.replace(tzinfo=timezone.utc)


def is_counted(db: Session, c: Case) -> bool:
    """A case confirmed as duplicate (link DUPLICATE_OF to another case) is not counted twice in statistics/trends."""
    from ..models import CaseLink

    return db.scalar(select(CaseLink.link_id).where(CaseLink.case_id == c.case_id, CaseLink.link_type == "DUPLICATE_OF",
                                                    CaseLink.status == "ACTIVE")) is None

