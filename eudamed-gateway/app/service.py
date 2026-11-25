"""Submission service: mapping, pre-check, idempotency, AS4 send, inbound Acknowledge, interim channels, callback."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, date, datetime
from typing import Any

from lxml import etree

from . import callback, telemetry
from .as4 import envelope as env
from .as4.client import As4TransportError
from .as4.envelope import Party
from .channels import interim
from .channels.routing import RoutingError, resolve_channel
from .mapping.common import MappingError
from .mapping.reports import REPORT_TYPES, MappingContext, MappingResult, map_report
from .mapping.validation import SchemaValidationError
from .precheck import run_precheck

log = logging.getLogger(__name__)
FINAL_STATUSES = ("ACKNOWLEDGED", "FAILED")
LIST_EXCLUDE = ("reportXml", "ackXml", "evidenceXml", "precheck")


class SubmissionError(Exception):
    def __init__(self, status_code: int, code: str, message: str, details: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details

    def as_dict(self) -> dict[str, Any]:
        body = {"error": self.code, "message": self.message}
        if self.details is not None:
            body["details"] = self.details
        return body


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def public_view(sub: dict[str, Any], full: bool = True) -> dict[str, Any]:
    out = {k: v for k, v in sub.items() if k != "idempotencyKey"}
    # aliases used by the frontend Submission type
    out["id"] = sub["submissionId"]
    out["submittedAt"] = sub.get("sentAt") or sub.get("createdAt")
    if not full:
        out = {k: v for k, v in out.items() if k not in LIST_EXCLUDE}
    else:
        out["xmlEvidence"] = sub.get("evidenceXml")
    return out


def _add_evidence(rt, sub: dict[str, Any], name: str, data: bytes, etype: str, message_id: str | None,
                  content_type: str = "application/xml") -> dict[str, Any]:
    seq = len(sub["evidence"]) + 1
    ref = rt.evidence.put(sub["submissionId"], f"{seq:02d}-{name}", data, content_type)
    entry = {"type": etype, "name": f"{seq:02d}-{name}", "uri": ref.uri, "sha256": ref.sha256, "size": ref.size,
             "messageId": message_id, "createdAt": now_iso()}
    sub["evidence"].append(entry)
    return entry


def _save(rt, sub: dict[str, Any]) -> None:
    sub["updatedAt"] = now_iso()
    rt.repo.update(sub)


# ----------------------------------------------------------------------------- mapping / validation


def prepare(rt, req: dict[str, Any]) -> tuple[str, str, str, MappingResult]:
    report_type = str(req.get("reportType") or "").upper()
    if report_type not in REPORT_TYPES:
        raise SubmissionError(422, "INVALID_REPORT_TYPE", f"reportType must be one of {REPORT_TYPES}")
    jurisdiction = str(req.get("jurisdiction") or "").upper()
    try:
        channel = resolve_channel(report_type, jurisdiction, req.get("channel"))
    except RoutingError as exc:
        raise SubmissionError(422, "INVALID_CHANNEL", str(exc)) from exc
    ctx = MappingContext(report_type, jurisdiction, channel, req.get("correlationId"),
                         default_manufacturer={"srn": rt.settings.srn})
    try:
        mapping = map_report(req.get("payload") or {}, ctx)
    except MappingError as exc:
        raise SubmissionError(422, "MAPPING_ERROR", str(exc), {"field": exc.field}) from exc
    except SchemaValidationError as exc:
        raise SubmissionError(422, "SCHEMA_VALIDATION_FAILED", str(exc), {"root": exc.root, "errors": exc.errors}) from exc
    return report_type, jurisdiction, channel, mapping


async def submit(rt, req: dict[str, Any], today: date | None = None) -> tuple[dict[str, Any], bool]:
    """Validate, map, pre-check and queue a submission. Returns (submission, created)."""
    report_type, jurisdiction, channel, mapping = prepare(rt, req)
    correlation_id = req.get("correlationId") or env.new_uuid()
    m2m_correlation_id = env.to_uuid(correlation_id)
    key = "|".join([correlation_id, report_type, jurisdiction, channel, mapping.entity_id, str(mapping.report_version)])
    attempts = rt.repo.attempts_by_idempotency_key(key)
    # replay only an accepted or an in-flight submission; an accepted report is never sent twice
    for status in (("ACKNOWLEDGED",), ("QUEUED", "SENT")):
        replay = next((a for a in reversed(attempts) if a["status"] in status), None)
        if replay:
            return replay, False
    previous = attempts[-1] if attempts else None  # NACK (ackCode ERROR) or transport FAILED -> new attempt
    pre = None
    if not req.get("skipPrecheck"):
        pre = await run_precheck(rt, mapping, jurisdiction, channel, today)
        if not pre["passed"]:
            raise SubmissionError(422, "PRECHECK_FAILED", "pre-submission check failed (MDR Art. 123(3)(ec))", pre)
    sub: dict[str, Any] = {
        "submissionId": env.new_uuid(),
        "messageId": env.new_uuid(),
        "as4MessageId": env.new_uuid(),
        "correlationId": correlation_id,
        "m2mCorrelationId": m2m_correlation_id,
        "idempotencyKey": key,
        "attempt": len(attempts) + 1,
        "previousSubmissionId": previous["submissionId"] if previous else None,
        "reportType": report_type,
        "jurisdiction": jurisdiction,
        "channel": channel,
        "mode": rt.settings.mode,
        "simulated": channel != "EUDAMED" or rt.settings.simulator,
        "status": "QUEUED",
        "ackCode": None,
        "eudamedReference": None,
        "processingReport": None,
        "error": None,
        "reportId": mapping.entity_id,
        "reportVersion": mapping.report_version,
        "entityType": mapping.entity_type,
        "formVariant": mapping.form_variant,
        "serviceID": mapping.service_id if channel == "EUDAMED" else None,
        "serviceOperation": mapping.service_operation if channel == "EUDAMED" else None,
        "manufacturerSrn": mapping.manufacturer_srn,
        "devices": mapping.devices,
        "warnings": mapping.warnings + (pre["warnings"] if pre else []),
        "precheck": pre,
        "incompleteReport": {"missingFields": mapping.incomplete_fields} if mapping.incomplete_fields is not None else None,
        "attempts": 0,
        "traceId": telemetry.current_trace_id(),
        "createdAt": now_iso(),
        "updatedAt": None,
        "sentAt": None,
        "acknowledgedAt": None,
        "callback": None,
        "evidence": [],
        "reportXml": mapping.xml.decode("utf-8"),
        "ackXml": None,
        "evidenceXml": mapping.xml.decode("utf-8"),
    }
    sub["updatedAt"] = sub["createdAt"]
    _add_evidence(rt, sub, "report.xml", mapping.xml, "REPORT_XML", sub["messageId"])
    if previous:
        # audit link to the failed attempt; its evidence stays under its own submissionId
        link = {"attempt": sub["attempt"], "submissionId": sub["submissionId"], "previousSubmissionId": previous["submissionId"],
                "previousMessageId": previous["messageId"], "previousStatus": previous["status"],
                "previousAckCode": previous.get("ackCode"), "previousError": previous.get("error"),
                "previousEvidence": [{k: e.get(k) for k in ("name", "sha256")} for e in previous.get("evidence", [])]}
        _add_evidence(rt, sub, "previous-attempt.json", json.dumps(link, indent=2).encode("utf-8"), "PREVIOUS_ATTEMPT",
                      previous["messageId"], "application/json")
    rt.repo.insert(sub)
    rt.spawn(dispatch(rt, sub["submissionId"], mapping))
    return sub, True


async def dispatch(rt, submission_id: str, mapping: MappingResult | None = None) -> None:
    sub = rt.repo.get(submission_id)
    if not sub:
        return
    try:
        if sub["channel"] == "EUDAMED":
            await send_eudamed(rt, sub)
        else:
            await send_interim(rt, sub, mapping)
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # pragma: no cover - defensive
        log.exception("dispatch of %s failed", submission_id)
        sub = rt.repo.get(submission_id) or sub
        await _fail(rt, sub, "INTERNAL_ERROR", str(exc))


async def _fail(rt, sub: dict[str, Any], code: str, message: str) -> None:
    sub["status"] = "FAILED"
    sub["error"] = {"code": code, "message": message}
    telemetry.record_ack(sub.get("ackCode") or "TRANSPORT_ERROR", sub["channel"])
    _save(rt, sub)
    await _callback(rt, sub)


async def _callback(rt, sub: dict[str, Any]) -> None:
    result = await callback.notify_backend(rt, sub)
    if result:
        fresh = rt.repo.get(sub["submissionId"]) or sub
        fresh["callback"] = result
        _save(rt, fresh)


# ----------------------------------------------------------------------------- EUDAMED (AS4)


def build_push_envelope(rt, sub: dict[str, Any]) -> bytes:
    s = rt.settings
    entity = etree.fromstring(sub["reportXml"].encode("utf-8"))
    sender = Party(s.srn, s.party_id, s.callback_service_id)
    recipient = Party(s.eudamed_node_code, s.eudamed_party_id, sub["serviceID"], sub["serviceOperation"], s.token_for(sub["serviceID"]))
    m2m = env.build_push(sub["messageId"], sub["m2mCorrelationId"], sender, recipient, [entity])
    return env.build_user_message(
        m2m, message_id=sub["as4MessageId"], conversation_id=sub["m2mCorrelationId"], from_party=s.party_id,
        to_party=s.eudamed_party_id, action="Push",
        properties={"originalSender": s.srn, "finalRecipient": s.eudamed_node_code, "trackingID": sub["submissionId"]},
    )


async def send_eudamed(rt, sub: dict[str, Any]) -> None:
    existing = next((e for e in sub["evidence"] if e["type"] == "AS4_PUSH"), None)
    if existing:  # resend: identical bytes (same messageID) so the access point eliminates duplicates
        envelope = rt.evidence.get(existing["uri"])
    else:
        envelope = build_push_envelope(rt, sub)
        _add_evidence(rt, sub, "as4-push.xml", envelope, "AS4_PUSH", sub["messageId"])
        _save(rt, sub)
    try:
        result = await rt.as4.send(envelope, sub["as4MessageId"])
    except As4TransportError as exc:
        sub = rt.repo.get(sub["submissionId"]) or sub
        sub["attempts"] += exc.attempts
        await _fail(rt, sub, "AS4_TRANSPORT_ERROR", str(exc))
        return
    sub = rt.repo.get(sub["submissionId"]) or sub
    sub["attempts"] += result.attempts
    kind = result.response.kind
    _add_evidence(rt, sub, f"as4-{'receipt' if kind == 'RECEIPT' else 'error' if kind == 'ERROR' else 'response'}.xml",
                  result.raw, f"AS4_{kind}", result.response.message_id)
    if kind == "ERROR":
        await _fail(rt, sub, result.response.error_code or "AS4_ERROR", result.response.error_detail or "ebMS error")
        return
    sub["sentAt"] = sub["sentAt"] or now_iso()
    if sub["status"] == "QUEUED":
        sub["status"] = "SENT"
    if sub["error"] and sub["error"].get("code") == "AS4_TRANSPORT_ERROR":
        sub["error"] = None
    _save(rt, sub)


async def resend(rt, submission_id: str) -> dict[str, Any]:
    sub = rt.repo.get(submission_id)
    if not sub:
        raise SubmissionError(404, "NOT_FOUND", "submission not found")
    if sub["channel"] != "EUDAMED" or sub["status"] != "FAILED" or sub.get("ackCode"):
        raise SubmissionError(409, "NOT_RESENDABLE", "only EUDAMED submissions that failed in transport (no ackCode) can be resent")
    latest = rt.repo.by_idempotency_key(sub.get("idempotencyKey") or "")
    if latest and latest["submissionId"] != submission_id:
        raise SubmissionError(409, "SUPERSEDED", f"attempt {sub.get('attempt', 1)} was superseded by submission {latest['submissionId']}")
    sub["status"] = "QUEUED"
    _save(rt, sub)
    rt.spawn(dispatch(rt, submission_id))
    return sub


def _ack_status(ack_code: str) -> str:
    return "ACKNOWLEDGED" if ack_code in ("SUCCESS", "WARNING") else "FAILED"


async def handle_inbound(rt, body: bytes) -> tuple[int, bytes]:
    """Inbound AS4 UserMessage from the access point (Acknowledge). Returns (http_status, soap_response)."""
    try:
        as4 = env.parse_envelope(body)
    except env.EnvelopeError as exc:
        return 400, env.build_error(None, exc.code, exc.message)
    if as4.kind != "USER":
        return 400, env.build_error(as4.message_id, "EBMS:0003", "UserMessage expected")
    try:
        m2m = env.parse_m2m(as4.payload)
    except env.EnvelopeError as exc:
        return 400, env.build_error(as4.message_id, "EBMS:0011", exc.message)
    if m2m.type != "Acknowledge":
        return 400, env.build_error(as4.message_id, "EBMS:0003", f"unexpected inbound M2M message {m2m.type}")
    sub = rt.repo.by_message_id(m2m.ref_to_message_id or "")
    if not sub:
        log.warning("Acknowledge for unknown messageID %s", m2m.ref_to_message_id)
        return 400, env.build_error(as4.message_id, "EBMS:0004", f"unknown refToMessageID {m2m.ref_to_message_id}")
    if sub.get("ackMessageId") == m2m.message_id:
        return 200, env.build_receipt(as4.message_id)  # duplicate Acknowledge
    _add_evidence(rt, sub, "as4-acknowledge.xml", body, "AS4_ACKNOWLEDGE", m2m.message_id)
    ack_code = m2m.ack_code or "ERROR"
    refs = [r.eudamed_reference for r in m2m.entity_reports if r.eudamed_reference]
    sub.update({
        "status": _ack_status(ack_code), "ackCode": ack_code, "ackMessageId": m2m.message_id,
        "eudamedReference": refs[0] if refs else sub.get("eudamedReference"),
        "processingReport": {"ackCode": ack_code, "entityReports": [r.as_dict() for r in m2m.entity_reports], "messages": m2m.messages},
        "acknowledgedAt": now_iso(), "sentAt": sub.get("sentAt") or now_iso(),
        "ackXml": as4.payload.decode("utf-8"), "evidenceXml": as4.payload.decode("utf-8"),
    })
    if ack_code == "ERROR":
        msgs = [m for r in m2m.entity_reports for m in r.messages if m.get("severity") == "ERROR"] + \
               [m for m in m2m.messages if m.get("severity") == "ERROR"]
        sub["error"] = {"code": msgs[0]["code"] if msgs else "ACK_ERROR", "message": "; ".join(m["text"] for m in msgs) or "rejected by EUDAMED"}
    else:
        sub["error"] = None
    _save(rt, sub)
    telemetry.record_ack(ack_code, sub["channel"])
    rt.spawn(_callback(rt, sub))
    return 200, env.build_receipt(as4.message_id)


# ----------------------------------------------------------------------------- national interim channels (simulated)


async def send_interim(rt, sub: dict[str, Any], mapping: MappingResult | None) -> None:
    if mapping is None:
        raise RuntimeError("interim channel submissions cannot be re-dispatched without their mapping")
    if sub["channel"] == "HPRA":
        package = interim.build_hpra_package(sub, mapping, sender=f"vigilance+{rt.settings.srn}@pms-pilot.example")
        _add_evidence(rt, sub, "hpra-package.eml", package, "HPRA_EMAIL_PACKAGE", sub["messageId"], "message/rfc822")
    else:
        package = interim.build_mhra_more_submission(sub, mapping)
        _add_evidence(rt, sub, "mhra-more-submission.json", package, "MHRA_MORE_SUBMISSION", sub["messageId"], "application/json")
    sub["status"], sub["sentAt"], sub["attempts"] = "SENT", now_iso(), 1
    _save(rt, sub)
    await asyncio.sleep(rt.settings.interim_ack_delay_seconds)
    sub = rt.repo.get(sub["submissionId"]) or sub
    year = datetime.now(UTC).year
    seq = int(rt.sim_state.next_reference(sub["channel"], "NAT", year).rsplit("-", 1)[1])
    reference = interim.national_reference(sub["channel"], seq)
    ack_code = "WARNING" if mapping.warnings else "SUCCESS"
    authority = "HPRA" if sub["channel"] == "HPRA" else "MHRA"
    report = {
        "ackCode": ack_code,
        "entityReports": [{
            "entityType": mapping.entity_type, "entityId": mapping.entity_id, "status": "ACCEPTED_WITH_WARNINGS" if mapping.warnings else "ACCEPTED",
            "eudamedReference": None, "nationalReference": reference, "version": mapping.report_version,
            "registrationDateTime": now_iso(),
            "messages": [{"code": "MAPPING_WARNING", "severity": "WARNING", "text": w} for w in mapping.warnings]
                        + [{"code": "REGISTERED", "severity": "INFO",
                            "text": f"{mapping.entity_type} {mapping.entity_id} registered by {authority} under {reference} (simulated)"}],
        }],
        "messages": [{"code": "SIMULATED_INTERIM_CHANNEL", "severity": "INFO",
                      "text": f"simulated {authority} acknowledgement - no real transmission"}],
    }
    receipt = etree.Element("InterimAcknowledgement", authority=authority, channel=sub["channel"], simulated="true")
    for k, v in (("reference", reference), ("ackCode", ack_code), ("submissionId", sub["submissionId"]),
                 ("messageId", sub["messageId"]), ("receivedAt", now_iso())):
        etree.SubElement(receipt, k).text = v
    receipt_xml = etree.tostring(receipt, xml_declaration=True, encoding="UTF-8", pretty_print=True)
    _add_evidence(rt, sub, "interim-acknowledgement.xml", receipt_xml, "INTERIM_ACKNOWLEDGEMENT", sub["messageId"])
    sub.update({"status": "ACKNOWLEDGED", "ackCode": ack_code, "eudamedReference": reference, "nationalReference": reference,
                "processingReport": report, "acknowledgedAt": now_iso(), "ackXml": receipt_xml.decode("utf-8"),
                "evidenceXml": receipt_xml.decode("utf-8")})
    _save(rt, sub)
    telemetry.record_ack(ack_code, sub["channel"])
    await _callback(rt, sub)
