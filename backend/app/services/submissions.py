"""Report drafting, editing, four-eyes approval, master-data pre-check, gateway submission and ACK handling
(concept sections 4.1, 7, 8, 11.2)."""
from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, reporting, rules
from ..auth import User
from ..models import (Actor, Case, Certificate, DeviceMaster, Lot, RegulatoryReport, Submission, utcnow)
from ..observability import current_trace_id, gateway_ack_total
from ..reporting import labels as _labels
from ..server_texts import to_english
from . import deadlines, gateway, workflow
from .reviews import record_review_decision
from .workflow import WorkflowError

log = logging.getLogger(__name__)

ACK_OK = {"SUCCESS", "WARNING", "ACCEPTED", "ACK_OK", "OK", "ACCEPTED_WITH_WARNINGS"}
ACK_ERR = {"ERROR", "REJECTED", "NACK", "FAILED"}
EDITABLE = {"DRAFT", "FAILED"}
MIR_TYPES = ("MIR_INITIAL", "MIR_FOLLOWUP", "MIR_FINAL")
FOLLOW_UP_TYPES = ("MIR_FOLLOWUP", "MIR_FINAL")
# Eval2 contract §3.5 – required MIR content checked before the four-eyes approval (list VORLÄUFIG). Keys are the
# dotted payload paths of sections[].fields[].key; missing values stay null in the payload and are never invented.
MIR_REQUIRED = ("device.udiDi", "device.tradeName", "device.lotNumber", "incident.awarenessDate", "incident.incidentDate",
                "incident.countryOfIncident", "incident.eventDescription", "incident.patientOutcome",
                "incident.patient.ageYears", "incident.patient.sex", "incident.imdrfCodes.A", "incident.imdrfCodes.E",
                "investigation.preliminaryResults")
MIR_FINAL_REQUIRED = MIR_REQUIRED + ("investigation.causality", "investigation.correctiveAction")
# placeholder values that do not count as content (the final report needs a concluded causality)
_PENDING_VALUES = {"investigation.causality": "UNDER_INVESTIGATION"}


def _now() -> datetime:
    return utcnow()


def _utc(v: datetime | None) -> datetime:
    if v is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    return v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v.astimezone(timezone.utc)


# --------------------------------------------------------------------------------------------- completeness (Eval2 §3.5)
def _value_at(payload, dotted: str):
    cur = payload
    for part in dotted.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return None
    return cur


def _missing(value, path: str) -> bool:
    if value is None or (isinstance(value, (list, dict)) and not value):
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return path in _PENDING_VALUES and value == _PENDING_VALUES[path]


def required_fields(report_type: str) -> tuple[str, ...]:
    return MIR_FINAL_REQUIRED if report_type == "MIR_FINAL" else MIR_REQUIRED


def report_completeness(rep: RegulatoryReport, lang: str | None = None) -> dict | None:
    """Required MIR content (contract §3.5); None for non-MIR report types."""
    if rep.report_type not in MIR_TYPES:
        return None
    if lang is None:
        from ..server_texts import ui_lang

        lang = ui_lang()
    payload = rep.payload or {}
    missing = []
    for key in required_fields(rep.report_type):
        if _missing(_value_at(payload, key), key):
            section = key.split(".", 1)[0]
            missing.append({"key": key, "label": _labels.field_label(key.rsplit(".", 1)[-1], lang), "section": section,
                            "sectionTitle": _labels.section_title(section, lang)})
    return {"complete": not missing, "missingFields": missing}


def incomplete_acknowledged(rep: RegulatoryReport) -> dict | None:
    ack = rep.incomplete_ack if isinstance(rep.incomplete_ack, dict) else None
    if not ack:
        return None
    return {k: ack.get(k) for k in ("by", "byName", "at", "justification")}


# --------------------------------------------------------------------------------------------- drafting
def _narrative(db: Session, report_type: str, case: Case | None, jurisdiction: str, extra: dict | None = None) -> dict:
    from .pipeline import lot_number, run_agent

    ctx = {"report_type": report_type, "jurisdiction": jurisdiction, **(extra or {})}
    if case is not None:
        dev = db.get(DeviceMaster, case.device_id) if case.device_id else None
        ctx["case"] = {"case_number": case.case_number, "event_description": case.event_description or "",
                       "device_trade_name": dev.trade_name if dev else None, "lot_number": lot_number(db, case.lot_id),
                       "category": case.final_category or case.ai_category}
    try:
        return run_agent(db, "regulatory_reporting", ctx, case=case).output or {}
    except Exception:  # fail-safe: report can be completed manually
        log.exception("reporting agent failed")
        return {}


def _store_report(db: Session, *, case: Case | None, report_type: str, jurisdiction: str | None, channel: str | None,
                  payload: dict, user: str, title: str, family: str | None = None, period: tuple[date, date] | None = None,
                  ) -> RegulatoryReport:
    rep = RegulatoryReport(case_id=case.case_id if case else None, report_type=report_type, version=1, channel=channel,
                           jurisdiction=jurisdiction, status="DRAFT", title=title[:300], payload=payload,
                           device_family=family or (case.device_family if case else None),
                           period_start=period[0] if period else None, period_end=period[1] if period else None,
                           lineage=payload.get("trend", {}).get("lineageTag") or payload.get("psr", {}).get("lineageTag")
                           or payload.get("psur", {}).get("lineageTag") or reporting.lineage_tag(db),
                           created_by=user)
    db.add(rep)
    db.flush()
    payload = dict(payload)
    payload["reportId"] = str(rep.report_id)
    rep.payload = payload
    rep.rendered_markdown = reporting.render_markdown(report_type, payload, status="DRAFT", channel=channel, jurisdiction=jurisdiction)
    audit.record(db, "REPORT_DRAFTED", "regulatory_report", rep.report_id, case_id=rep.case_id, actor=user,
                 actor_type="USER" if user != "system" else "SYSTEM",
                 payload={"report_type": report_type, "jurisdiction": jurisdiction, "channel": channel, "version": 1,
                          "payload_sha256": audit.sha256(audit.canonical_json(payload)), "lineage": rep.lineage})
    return rep


def draft_case_reports(db: Session, case: Case, report_type: str, jurisdictions: list[str], channels: list[str], user: User
                       ) -> list[RegulatoryReport]:
    out = []
    for j, ch in zip(jurisdictions, channels):
        narrative = _narrative(db, report_type, case, j)
        payload = reporting.build_case_report(db, report_type, case, j, narrative)
        out.append(_store_report(db, case=case, report_type=report_type, jurisdiction=j, channel=ch, payload=payload,
                                 user=user.user_id, title=f"{reporting.TITLES.get(report_type, report_type)} – {case.case_number} ({j})"))
    return out


# --------------------------------------------------------------------------------------------- edit / approve
def _check_case_link(case: Case | None, rep: RegulatoryReport) -> None:
    if case is not None and rep.case_id != case.case_id:
        raise WorkflowError("report does not belong to case", 404)


def update_report(db: Session, case: Case | None, rep: RegulatoryReport, *, sections: list[dict] | None, payload: dict | None,
                  justification: str | None, user: User) -> RegulatoryReport:
    _check_case_link(case, rep)
    if not user.has("RAReviewer", "PRRC"):
        raise WorkflowError("editing reports requires role RAReviewer or PRRC", 403)
    if rep.status not in EDITABLE:
        raise WorkflowError(f"report is {rep.status}; only DRAFT/FAILED reports can be edited")
    old = rep.payload or {}
    if sections is not None:
        new, diff = reporting.apply_sections(old, sections)
    elif payload is not None:
        new = {**old, **{k: v for k, v in payload.items() if k not in reporting.READONLY_KEYS}}
        diff = reporting.diff_payload(old, new)
    else:
        raise WorkflowError("sections or payload required", 422)
    if rep.status == "FAILED":
        rep.status = "DRAFT"
        rep.approved_by, rep.approved_at = None, None
        rep.incomplete_ack = None
        if case is not None and case.status == "SUBMISSION_FAILED":
            workflow.transition(db, case, "REPORT_DRAFTED", actor=user.user_id, actor_type="USER",
                                actor_role=user.primary_role("RAReviewer", "PRRC"), justification=justification,
                                payload={"reason": "report reopened after failed submission", "report_id": str(rep.report_id)})
    if not diff:
        return rep
    rep.version += 1
    # a follow-up keeps its MIR report version (sequence + 1, contract §3.6); rep.version counts the edits
    new["reportVersion"] = (rep.chain_sequence or 0) + 1 if rep.parent_report_id else rep.version
    rep.payload = new
    rep.updated_by = user.user_id
    rep.updated_at = _now()
    rep.approved_by, rep.approved_at = None, None
    rep.incomplete_ack = None
    rep.rendered_markdown = reporting.render_markdown(rep.report_type, new, status=rep.status, channel=rep.channel,
                                                      jurisdiction=rep.jurisdiction)
    record_review_decision(db, case, "REPORT_EDIT", "EDIT", None, diff, False, justification, user,
                           user.primary_role("RAReviewer", "PRRC"), report_id=rep.report_id)
    return rep


def approve_report(db: Session, case: Case | None, rep: RegulatoryReport, comment: str | None, user: User, *,
                   acknowledge_incomplete: bool | None = None, incomplete_justification: str | None = None
                   ) -> RegulatoryReport:
    _check_case_link(case, rep)
    if not user.has("PRRC"):
        raise WorkflowError("approval requires role PRRC (Art. 15 MDR)", 403)
    role = "PRRC"
    if rep.status not in ("DRAFT", "FAILED"):
        raise WorkflowError(f"report is {rep.status}; only DRAFT/FAILED reports can be approved")
    authors = {rep.created_by, rep.updated_by} - {None, "system"}
    if user.user_id in authors:
        raise WorkflowError("four-eyes principle: approver must differ from author/last editor", 403)
    # contract §3.5: an incomplete MIR may be approved (timely incomplete initial report, Art. 87 MDR) – but only with an
    # explicit acknowledgement and justification; missing values stay null and are listed, never invented
    comp = report_completeness(rep)
    ack = None
    if comp and not comp["complete"]:
        if not acknowledge_incomplete:
            raise WorkflowError("report incomplete – acknowledgement required", 422, code="REPORT_INCOMPLETE_ACK_REQUIRED",
                                detail_de="Die Meldung ist unvollständig. Freigabe als unvollständige Meldung nur mit "
                                          "ausdrücklicher Bestätigung und Begründung.",
                                extra={"missingFields": comp["missingFields"]})
        just = (incomplete_justification or "").strip()
        if not just:
            raise WorkflowError("justification required for the incomplete approval", 422, code="JUSTIFICATION_REQUIRED",
                                detail_de="Für die Freigabe einer unvollständigen Meldung ist eine Begründung erforderlich.")
        from .. import i18n

        ack = {"by": user.user_id, "byName": i18n.user_names(db, [user.user_id]).get(user.user_id), "at": _now().isoformat(),
               "justification": just, "missingFields": [f["key"] for f in comp["missingFields"]]}
    if rep.status == "FAILED" and case is not None and case.status == "SUBMISSION_FAILED":
        workflow.transition(db, case, "REPORT_DRAFTED", actor=user.user_id, actor_type="USER", actor_role=role,
                            justification=comment, payload={"reason": "re-approval after failed submission",
                                                            "report_id": str(rep.report_id)})
    rep.status = "APPROVED"
    rep.approved_by = user.user_id
    rep.approved_at = _now()
    rep.incomplete_ack = ack
    rep.rendered_markdown = reporting.render_markdown(rep.report_type, rep.payload or {}, status=rep.status, channel=rep.channel,
                                                      jurisdiction=rep.jurisdiction)
    if ack:
        audit.record(db, "REPORT_INCOMPLETE_ACKNOWLEDGED", "regulatory_report", rep.report_id, case_id=rep.case_id,
                     actor=user.user_id, actor_type="USER", actor_role=role, justification=ack["justification"],
                     payload={"report_type": rep.report_type, "missing_fields": ack["missingFields"]})
    record_review_decision(db, case, "REPORT_APPROVAL", "APPROVE",
                           {"incompleteAcknowledged": {"justification": ack["justification"],
                                                       "missingFields": ack["missingFields"]}} if ack else None,
                           [], False, (comment or "").strip() or (ack["justification"] if ack else comment), user, role,
                           report_id=rep.report_id)
    if case is not None and case.status == "REPORT_DRAFTED":
        reports = case_reports(db, case)
        if all(r.status in ("APPROVED", "SUBMITTED", "ACKNOWLEDGED") for r in reports):
            workflow.transition(db, case, "SUBMISSION_APPROVED", actor=user.user_id, actor_type="USER", actor_role=role,
                                justification=comment, payload={"four_eyes": {"authors": sorted(authors), "approver": user.user_id},
                                                                "report_ids": [str(r.report_id) for r in reports]})
    return rep


def case_reports(db: Session, case: Case) -> list[RegulatoryReport]:
    return list(db.scalars(select(RegulatoryReport).where(RegulatoryReport.case_id == case.case_id)
                           .order_by(RegulatoryReport.created_at)))


# --------------------------------------------------------------------------------------------- follow-up chain (Eval2 §3.6)
def chain_root_id(rep: RegulatoryReport):
    return rep.initial_report_id or rep.report_id


def report_chain(db: Session, rep: RegulatoryReport, reports: list[RegulatoryReport] | None = None) -> list[RegulatoryReport]:
    """Linear report chain (initial report + follow-ups) of ``rep``, ordered by sequence."""
    if rep.case_id is None:
        return [rep]
    if reports is None:
        reports = list(db.scalars(select(RegulatoryReport).where(RegulatoryReport.case_id == rep.case_id)))
    root = chain_root_id(rep)
    chain = [r for r in reports if chain_root_id(r) == root] or [rep]
    return sorted(chain, key=lambda r: (r.chain_sequence or 0, _utc(r.created_at)))


def initial_eudamed_reference(db: Session, root_report_id) -> str | None:
    """EUDAMED reference of the initial report of a chain (preferably from the acknowledged submission)."""
    subs = list(db.scalars(select(Submission).where(Submission.report_id == root_report_id)
                           .order_by(Submission.submitted_at.desc())))
    for s in subs:
        if s.status == "ACKNOWLEDGED" and s.eudamed_reference:
            return s.eudamed_reference
    return next((s.eudamed_reference for s in subs if s.eudamed_reference), None)


def follow_up_block(db: Session, case: Case | None, rep: RegulatoryReport,
                    reports: list[RegulatoryReport] | None = None) -> str | None:
    """First reason (fixed order, contract §3.6 v1.1) why no follow-up can be drafted on ``rep``; role-independent."""
    if rep.report_type not in MIR_TYPES:
        return "NOT_MIR"
    if case is None:
        return None
    chain = report_chain(db, rep, reports)
    if case.status in ("CLOSED", "CLOSED_NOT_REPORTABLE") or any(
            r.report_type == "MIR_FINAL" and r.status == "ACKNOWLEDGED" for r in chain):
        return "CASE_CLOSED"
    if any(r.report_id != rep.report_id and r.parent_report_id and r.status != "ACKNOWLEDGED" for r in chain):
        return "FOLLOW_UP_ALREADY_OPEN"
    if (rep.chain_sequence or 0) < max(r.chain_sequence or 0 for r in chain):
        return "NOT_LATEST_IN_CHAIN"
    if rep.status != "ACKNOWLEDGED":
        return "PARENT_NOT_ACKNOWLEDGED"
    if case.status != "ACKNOWLEDGED":
        return "CASE_NOT_ACKNOWLEDGED"
    return None


def lineage_view(db: Session, case: Case | None, rep: RegulatoryReport, user: User | None = None) -> dict:
    is_mir = rep.report_type in MIR_TYPES
    reports = case_reports(db, case) if case is not None and is_mir else None
    chain = report_chain(db, rep, reports) if is_mir else [rep]
    block = follow_up_block(db, case, rep, reports)
    return {
        "parentReportId": str(rep.parent_report_id) if rep.parent_report_id else None,
        "initialReportId": str(rep.initial_report_id) if rep.initial_report_id else None,
        "sequence": rep.chain_sequence or 0,
        # EUDAMED reference of the chain's initial report (= previousReference of a follow-up); also on the initial itself
        "initialEudamedReference": initial_eudamed_reference(db, chain_root_id(rep)) if is_mir else None,
        "followUpReportIds": [str(r.report_id) for r in chain if r.parent_report_id == rep.report_id],
        "followUpReason": rep.follow_up_reason,
        "followUpBlock": block,
        "canCreateFollowUp": bool(case is not None and block is None and user is not None and user.has("RAReviewer", "PRRC")),
    }


def create_follow_up(db: Session, case: Case, parent: RegulatoryReport, report_type: str, reason: str | None,
                     user: User) -> RegulatoryReport:
    """Draft a follow-up or final MIR linked to the acknowledged latest report of its chain (contract §3.6)."""
    _check_case_link(case, parent)
    if not user.has("RAReviewer", "PRRC"):
        raise WorkflowError("drafting a follow-up report requires role RAReviewer or PRRC", 403)
    role = user.primary_role("RAReviewer", "PRRC")
    if report_type not in FOLLOW_UP_TYPES:
        raise WorkflowError("reportType must be MIR_FOLLOWUP or MIR_FINAL", 422, code="VALIDATION_ERROR")
    reason = (reason or "").strip()
    if not reason:
        raise WorkflowError("justification required for the follow-up report", 422, code="JUSTIFICATION_REQUIRED",
                            detail_de="Für die Folgemeldung ist eine Begründung erforderlich.")
    reports = case_reports(db, case)
    block = follow_up_block(db, case, parent, reports)
    if block == "FOLLOW_UP_ALREADY_OPEN":
        raise WorkflowError("follow-up already open", 409, code="FOLLOW_UP_ALREADY_OPEN", extra={"reasonCode": block},
                            detail_de="Es gibt bereits eine offene Folgemeldung zu dieser Erstmeldung.")
    if block:
        raise WorkflowError(f"follow-up not allowed: {block}", 409, code="FOLLOW_UP_NOT_ALLOWED", extra={"reasonCode": block},
                            detail_de=f"Folgemeldung nicht möglich ({block}).")
    root = chain_root_id(parent)
    seq = (parent.chain_sequence or 0) + 1
    jur = parent.jurisdiction or case.jurisdiction or "EU"
    narrative = _narrative(db, report_type, case, jur)
    payload = reporting.build_case_report(db, report_type, case, jur, narrative, version=seq + 1)
    previous = initial_eudamed_reference(db, root)
    payload["previousReference"] = previous
    rep = _store_report(db, case=case, report_type=report_type, jurisdiction=jur, channel=parent.channel, payload=payload,
                        user=user.user_id,
                        title=f"{reporting.TITLES.get(report_type, report_type)} – {case.case_number} ({jur})")
    rep.parent_report_id = parent.report_id
    rep.initial_report_id = root
    rep.chain_sequence = seq
    rep.follow_up_reason = reason
    link = {"report_id": str(rep.report_id), "parent_report_id": str(parent.report_id), "initial_report_id": str(root),
            "report_type": report_type, "sequence": seq, "previous_reference": previous}
    workflow.transition(db, case, "REPORT_DRAFTED", actor=user.user_id, actor_type="USER", actor_role=role,
                        justification=reason, payload={"reason": "follow-up report drafted", **link})
    audit.record(db, "FOLLOW_UP_REPORT_DRAFTED", "regulatory_report", rep.report_id, case_id=case.case_id, actor=user.user_id,
                 actor_type="USER", actor_role=role, justification=reason, payload=link)
    record_review_decision(db, case, "REPORT_FOLLOW_UP", "CREATE_FOLLOW_UP",
                           {"reportType": report_type, "parentReportId": str(parent.report_id), "sequence": seq},
                           [], False, reason, user, role, report_id=rep.report_id)
    return rep


def _follow_up_owed(rep: RegulatoryReport) -> bool:
    """Acknowledged chain head that still owes a follow-up/final report (initial or linked follow-up MIR)."""
    return rep.status == "ACKNOWLEDGED" and (
        rep.report_type == "MIR_INITIAL" or (rep.report_type == "MIR_FOLLOWUP" and rep.parent_report_id is not None))


def _chain_heads(reports: list[RegulatoryReport]) -> list[RegulatoryReport]:
    heads: dict = {}
    for r in reports:
        if r.report_type not in MIR_TYPES:
            continue
        cur = heads.get(chain_root_id(r))
        if cur is None or (r.chain_sequence or 0, _utc(r.created_at)) > (cur.chain_sequence or 0, _utc(cur.created_at)):
            heads[chain_root_id(r)] = r
    return list(heads.values())


# --------------------------------------------------------------------------------------------- pre-check (Art. 123(3)(ec))
def legacy_transition_extension(cert: Certificate, today: date) -> date | None:
    """Art. 120(2) MDR (as amended by Reg. (EU) 2023/607): an expired MDD/AIMDD certificate of a legacy device only remains
    usable while a transition extension runs and the certificate was not withdrawn/suspended. Returns the end date or None."""
    until = cert.transition_extended_until
    if not until or cert.status in ("WITHDRAWN", "SUSPENDED"):
        return None
    return until if until >= today else None


# Art. 87(6) MDR: an initial report may be incomplete and is followed by a complete report; missing information must not
# hold the reporting deadline. Interim follow-ups may still be incomplete; final and combined reports must be complete.
INCOMPLETE_ALLOWED_TYPES = ("MIR_INITIAL", "MIR_FOLLOWUP")


def incomplete_signal(rep: RegulatoryReport) -> dict | None:
    """Payload signal for the gateway: approved incomplete MIR (four-eyes `incomplete_ack`)."""
    if rep.report_type not in INCOMPLETE_ALLOWED_TYPES or not rep.incomplete_ack:
        return None
    return {"acknowledged": True, "missingFields": list(rep.incomplete_ack.get("missingFields") or [])}


def precheck(db: Session, rep: RegulatoryReport, today: date | None = None) -> dict:
    today = today or _now().date()
    issues: list[dict] = []
    incomplete = incomplete_signal(rep)
    payload = rep.payload or {}
    mf_srn = (payload.get("manufacturer") or {}).get("srn") or reporting.MANUFACTURER_SRN
    mf = db.scalar(select(Actor).where(Actor.srn == mf_srn))
    if mf is None:
        issues.append({"entity": "ACTOR", "status": "ERROR", "message": f"Hersteller-SRN {mf_srn} unbekannt"})
    elif mf.status != "ACTIVE":
        issues.append({"entity": "ACTOR", "status": "ERROR", "message": f"Hersteller {mf_srn} Status {mf.status}"})
    else:
        issues.append({"entity": "ACTOR", "status": "OK", "message": f"Hersteller {mf_srn} aktiv"})
    devs = payload.get("devices") or ([payload["device"]] if payload.get("device") else [])
    for d in devs:
        udi = d.get("udiDi")
        dev = db.scalar(select(DeviceMaster).where(DeviceMaster.udi_di == udi)) if udi else None
        if dev is None and not udi and not d.get("basicUdiDi") and incomplete is not None:
            issues.append({"entity": "DEVICE", "status": "WARNING",
                           "message": "Produkt noch nicht identifiziert – freigegebene unvollständige Meldung (Art. 87(6) MDR); "
                                      "UDI-DI- und Registrierungsprüfung mit der Folge- bzw. Abschlussmeldung"})
            continue
        if dev is None:
            issues.append({"entity": "DEVICE", "status": "ERROR", "message": f"UDI-DI {udi or '-'} nicht in den Stammdaten"})
            continue
        if not dev.registered_in_eudamed:
            issues.append({"entity": "DEVICE", "status": "WARNING" if dev.legacy_flag else "ERROR",
                           "message": f"{dev.trade_name}: nicht in EUDAMED registriert" + (" (Legacy-Produkt)" if dev.legacy_flag else "")})
        else:
            issues.append({"entity": "DEVICE", "status": "OK", "message": f"{dev.trade_name} ({udi}) registriert"})
        cert = db.get(Certificate, dev.certificate_id) if dev.certificate_id else None
        if cert is None:
            issues.append({"entity": "CERTIFICATE", "status": "WARNING", "message": f"{dev.trade_name}: kein Zertifikat hinterlegt"})
            continue
        expired = cert.status in ("EXPIRED", "WITHDRAWN", "SUSPENDED") or (cert.valid_until and cert.valid_until < today)
        if expired:
            # Art. 120(2) MDR - same rule as the gateway pre-check (eudamed-gateway/app/certificates.py): a legacy device
            # with an expired certificate is only acceptable (WARNING) under a running transition extension
            ext = legacy_transition_extension(cert, today) if dev.legacy_flag else None
            if ext:
                issues.append({"entity": "CERTIFICATE", "status": "WARNING",
                               "message": f"Zertifikat {cert.certificate_number} abgelaufen ({cert.valid_until}) – Legacy-Produkt, "
                                          f"Übergangsverlängerung nach Art. 120(2) MDR bis {ext}"})
            else:
                issues.append({"entity": "CERTIFICATE", "status": "ERROR",
                               "message": f"Zertifikat {cert.certificate_number} {cert.status}/abgelaufen ({cert.valid_until})"
                                          + (" – Legacy-Produkt ohne Übergangsverlängerung nach Art. 120(2) MDR" if dev.legacy_flag else "")})
        elif cert.valid_until and cert.valid_until <= today + timedelta(days=60):
            issues.append({"entity": "CERTIFICATE", "status": "WARNING",
                           "message": f"Zertifikat {cert.certificate_number} läuft am {cert.valid_until} ab"})
        else:
            issues.append({"entity": "CERTIFICATE", "status": "OK", "message": f"Zertifikat {cert.certificate_number} gültig bis {cert.valid_until}"})
    ok = not any(i["status"] == "ERROR" for i in issues)
    result = {"ok": ok, "checked_at": _now().isoformat(), "items": issues}
    if incomplete is not None:
        result["incomplete_report"] = incomplete
    return result


# --------------------------------------------------------------------------------------------- submission
def submit_report(db: Session, case: Case | None, rep: RegulatoryReport, user: User) -> Submission:
    _check_case_link(case, rep)
    if not user.has("RAReviewer", "PRRC"):
        raise WorkflowError("submission requires role RAReviewer or PRRC", 403)
    role = user.primary_role("RAReviewer", "PRRC")
    if rep.status != "APPROVED":
        raise WorkflowError(f"report is {rep.status}; only APPROVED reports can be submitted (four-eyes)")
    if case is not None and case.status not in ("SUBMISSION_APPROVED", "SUBMITTED"):
        raise WorkflowError(f"case is {case.status}; submission requires SUBMISSION_APPROVED")
    pc = precheck(db, rep)
    rep.precheck = pc
    audit.record(db, "SUBMISSION_PRECHECK", "regulatory_report", rep.report_id, case_id=rep.case_id, actor=user.user_id,
                 actor_type="USER", actor_role=role, payload=pc)
    if not pc["ok"]:
        # findings are stored in German (localised at read time); translate them one by one for the English error text
        errors = [i["message"] for i in pc["items"] if i["status"] == "ERROR"]
        raise WorkflowError("master-data pre-check failed: " + "; ".join(to_english(m) or m for m in errors), 422,
                            detail_de="Stammdaten-Vorprüfung fehlgeschlagen: " + "; ".join(errors))
    channel = rep.channel or rules.channel_for(rep.jurisdiction or "EU", rep.report_type)
    correlation_id = str(rep.case_id or rep.report_id)
    incomplete = incomplete_signal(rep)
    payload = {**(rep.payload or {}), "incompleteReport": incomplete} if incomplete else (rep.payload or {})
    try:
        resp = gateway.submit(rep.report_type, rep.jurisdiction or "EU", channel, payload, correlation_id)
    except gateway.GatewayError as exc:
        audit.record(db, "SUBMISSION_ERROR", "regulatory_report", rep.report_id, case_id=rep.case_id, actor=user.user_id,
                     actor_type="USER", actor_role=role, payload={"error": str(exc)[:500], "body": exc.body})
        db.commit()  # keep the evidence of the failed attempt
        raise WorkflowError(str(exc), exc.status_code) from exc
    sub = Submission(report_id=rep.report_id, gateway_submission_id=resp.get("submissionId"), message_id=resp.get("messageId"),
                     correlation_id=resp.get("correlationId") or correlation_id, channel=resp.get("channel") or channel,
                     jurisdiction=rep.jurisdiction, status=resp.get("status") or "QUEUED", submitted_by=user.user_id,
                     trace_id=current_trace_id(), processing_report={"warnings": resp.get("warnings") or []} if resp.get("warnings") else None)
    db.add(sub)
    db.flush()
    rep.status = "SUBMITTED"
    rep.updated_at = _now()
    audit.record(db, "SUBMITTED", "submission", sub.submission_id, case_id=rep.case_id, actor=user.user_id, actor_type="USER",
                 actor_role=role, payload={"report_id": str(rep.report_id), "report_type": rep.report_type, "channel": sub.channel,
                                           "gateway_submission_id": sub.gateway_submission_id, "message_id": sub.message_id,
                                           "correlation_id": sub.correlation_id,
                                           "gateway_attempt": resp.get("attempt") or 1,
                                           "previous_gateway_submission_id": resp.get("previousSubmissionId"),
                                           "idempotent_replay": bool(resp.get("idempotentReplay")),
                                           "incomplete_report": incomplete,
                                           "payload_sha256": audit.sha256(audit.canonical_json(rep.payload or {}))})
    if case is not None and case.status == "SUBMISSION_APPROVED":
        if all(r.status in ("SUBMITTED", "ACKNOWLEDGED") for r in case_reports(db, case)):
            workflow.transition(db, case, "SUBMITTED", actor=user.user_id, actor_type="USER", actor_role=role,
                                payload={"submission_id": str(sub.submission_id), "channel": sub.channel})
    return sub


def find_submission(db: Session, *, submission_id: str | None = None, message_id: str | None = None,
                    correlation_id: str | None = None) -> Submission | None:
    if submission_id:
        s = db.scalar(select(Submission).where(Submission.gateway_submission_id == submission_id))
        if s:
            return s
        try:
            s = db.get(Submission, uuid.UUID(submission_id))
            if s:
                return s
        except ValueError:
            pass
    if message_id:
        s = db.scalar(select(Submission).where(Submission.message_id == message_id))
        if s:
            return s
    if correlation_id:
        return db.scalar(select(Submission).where(Submission.correlation_id == correlation_id, Submission.status.in_(("QUEUED", "SENT")))
                         .order_by(Submission.submitted_at.desc()))
    return None


def handle_ack(db: Session, sub: Submission, *, status: str | None, ack_code: str | None, eudamed_reference: str | None,
               processing_report=None, error=None, evidence=None, acknowledged_at: str | None = None, source: str = "callback") -> Submission:
    """Idempotent ACK processing (callback or polling)."""
    code = (ack_code or "").upper() or None
    st = (status or "").upper()
    if code is None and st not in ("ACKNOWLEDGED", "FAILED"):
        if st in ("SENT", "QUEUED") and sub.status != st and sub.status in ("QUEUED", "SENT"):
            sub.status = st
        return sub  # not final yet
    if sub.status in ("ACKNOWLEDGED", "FAILED") and sub.ack_code == code:
        return sub  # duplicate
    ok = (code in ACK_OK) if code else st == "ACKNOWLEDGED"
    when = _now()
    if acknowledged_at:
        try:
            when = datetime.fromisoformat(acknowledged_at.replace("Z", "+00:00"))
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    sub.status = "ACKNOWLEDGED" if ok else "FAILED"
    sub.ack_code = code or ("SUCCESS" if ok else "ERROR")
    sub.eudamed_reference = eudamed_reference or sub.eudamed_reference
    sub.processing_report = processing_report if processing_report is not None else sub.processing_report
    sub.error = (error if isinstance(error, str) else audit.canonical_json(error)) if error else None
    sub.acknowledged_at = when
    gateway_ack_total.add(1, {"ack_code": sub.ack_code, "channel": sub.channel})
    rep = db.get(RegulatoryReport, sub.report_id)
    case = db.get(Case, rep.case_id) if rep and rep.case_id else None
    audit.record(db, "GATEWAY_ACK", "submission", sub.submission_id, case_id=case.case_id if case else None, actor="eudamed-gateway",
                 actor_type="SYSTEM", payload={"ack_code": sub.ack_code, "status": sub.status, "eudamed_reference": sub.eudamed_reference,
                                               "message_id": sub.message_id, "source": source, "evidence": evidence,
                                               "processing_report_sha256": audit.sha256(audit.canonical_json(processing_report or {}))})
    if rep is None:
        return sub
    rep.status = "ACKNOWLEDGED" if ok else "FAILED"
    rep.updated_at = _now()
    if case is None:
        return sub
    if ok:
        deadlines.mark_met(db, case, rep.jurisdiction, when, rep.report_id)
        reports = case_reports(db, case)
        if rep.parent_report_id is not None:  # a follow-up/final report meets the open FOLLOW_UP deadline of its chain
            deadlines.mark_follow_up_met(db, case, rep.jurisdiction, when, [r.report_id for r in report_chain(db, rep, reports)])
        if case.status == "SUBMITTED" and all(r.status == "ACKNOWLEDGED" for r in reports):
            workflow.transition(db, case, "ACKNOWLEDGED", actor="eudamed-gateway", actor_type="SYSTEM",
                                payload={"ack_codes": sorted({sub.ack_code}), "eudamed_reference": sub.eudamed_reference})
            # every report chain whose latest report is an acknowledged initial or follow-up MIR keeps an open FOLLOW_UP
            # deadline; the case closes once no chain owes a follow-up/final report any more
            owed = [h for h in _chain_heads(reports) if _follow_up_owed(h)]
            if owed:
                open_fu = [d for d in deadlines.open_deadlines(db, case.case_id) if d.deadline_type == "FOLLOW_UP"]
                for head in owed:
                    ids = {r.report_id for r in report_chain(db, head, reports)}
                    if not any(d.report_id in ids for d in open_fu):
                        open_fu.append(deadlines.create_deadline(db, case, "FOLLOW_UP", head.jurisdiction or "EU", when,
                                                                 report_id=head.report_id))
            else:
                workflow.transition(db, case, "CLOSED", actor="system", actor_type="SYSTEM",
                                    payload={"reason": f"{rep.report_type} acknowledged – no follow-up required"})
    else:
        if case.status == "SUBMITTED":
            workflow.transition(db, case, "SUBMISSION_FAILED", actor="eudamed-gateway", actor_type="SYSTEM",
                                payload={"ack_code": sub.ack_code, "error": sub.error})
    return sub


def poll_pending(db: Session) -> int:
    """Fallback to the callback: poll open gateway submissions."""
    n = 0
    for sub in db.scalars(select(Submission).where(Submission.status.in_(("QUEUED", "SENT")))):
        if not sub.gateway_submission_id:
            continue
        try:
            st = gateway.status(sub.gateway_submission_id)
        except gateway.GatewayError as exc:
            log.debug("poll %s failed: %s", sub.gateway_submission_id, exc)
            continue
        before = sub.status
        err = st.get("error")
        handle_ack(db, sub, status=st.get("status"), ack_code=st.get("ackCode"), eudamed_reference=st.get("eudamedReference"),
                   processing_report=st.get("processingReport"), error=err, acknowledged_at=st.get("acknowledgedAt"),
                   evidence=[{k: e.get(k) for k in ("type", "name", "uri", "sha256", "messageId")} for e in st.get("evidence") or []] or None,
                   source="poll")
        if st.get("ackXml") or st.get("evidenceXml"):
            base = sub.processing_report if isinstance(sub.processing_report, dict) else {}
            sub.processing_report = {**base, "xmlEvidence": (st.get("evidenceXml") or st.get("ackXml"))[:20000]}
        n += int(before != sub.status)
    return n


def close_case(db: Session, case: Case, justification: str | None, user: User) -> Case:
    if not user.has("RAReviewer", "PRRC"):
        raise WorkflowError("closing requires role RAReviewer or PRRC", 403)
    role = user.primary_role("RAReviewer", "PRRC")
    deadlines.cancel_open(db, case, "case closed", user.user_id, ("FOLLOW_UP",))
    workflow.transition(db, case, "CLOSED", actor=user.user_id, actor_type="USER", actor_role=role, justification=justification)
    return case
