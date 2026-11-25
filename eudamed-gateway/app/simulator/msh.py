"""Simulated EUDAMED access point (MSH) at ``POST /sim/as4/msh``.

Behaviour modelled on the EUDAMED M2M user guide:
* Transport level: SOAP/ebMS3 envelope validation -> synchronous AS4 Receipt or ebMS Error (HTTP 400).
  Duplicate messageIDs return the original response without reprocessing (duplicate elimination).
* Push: business validation (service token, XSD, mandatory fields, actor/device/certificate) and an
  **asynchronous** Acknowledge (ackCode + processing report per entity) delivered to the gateway inbound endpoint.
* PullRequest: answered with a PullResponse from seed master data, with paging.
  Pilot deviation: the PullResponse is returned synchronously in the HTTP response.
"""

from __future__ import annotations

import asyncio
import logging
import math
from datetime import UTC, date, datetime
from typing import Any

import httpx
from fastapi import APIRouter, Depends, Request, Response
from lxml import etree

from ..as4 import envelope as env
from ..as4.envelope import EntityReport, Party
from ..certificates import legacy_transition_extension
from ..config import MODULES
from ..mapping import masterdata as md
from ..mapping.common import NS
from ..mapping.validation import validation_errors
from ..security import api_key_header, require_api_key
from . import seed
from .state import Faults

log = logging.getLogger(__name__)
# Machine-to-machine leg of the simulated AS4 exchange (gateway AS4 client -> simulated access point): X-API-Key required.
router = APIRouter(prefix="/sim/as4", tags=["simulator"], dependencies=[Depends(require_api_key)])
SOAP_CT = "application/soap+xml; charset=UTF-8"
PMS = {"pms": NS}
ENTITY_TYPES = {
    "ManufacturerIncidentReport": ("MIR", "VIGILANCE"),
    "FieldSafetyCorrectiveActionReport": ("FSCA", "VIGILANCE"),
    "TrendReport": ("TREND", "VIGILANCE"),
    "PeriodicSummaryReport": ("PSR", "VIGILANCE"),
    "PeriodicSafetyUpdateReport": ("PSUR", "PSUR"),
}
REF_PREFIX = {"MIR": "MIR", "FSCA": "FSCA", "TREND": "MTR", "PSR": "PSR", "PSUR": "PSUR"}


def _soap(content: bytes, status: int = 200) -> Response:
    return Response(content=content, status_code=status, media_type=SOAP_CT)


def _msg(code: str, text: str, severity: str = "ERROR", field: str | None = None) -> dict[str, str]:
    m = {"code": code, "severity": severity, "text": text}
    if field:
        m["field"] = field
    return m


async def _apply_transport_faults(faults: Faults, settings) -> Response | None:
    if faults.latency_ms:
        await asyncio.sleep(faults.latency_ms / 1000)
    if faults.timeout:
        await asyncio.sleep(settings.sim_timeout_seconds)
    if faults.unavailable:
        return Response(status_code=503, content=b"EUDAMED access point unavailable (simulated)")
    return None


@router.post("/msh", summary="Simulated EUDAMED access point (SOAP 1.2 / ebMS3 AS4)", response_class=Response)
async def msh(request: Request) -> Response:
    rt = request.app.state.runtime
    state = rt.sim_state
    body = await request.body()
    try:
        as4 = env.parse_envelope(body)
    except env.EnvelopeError as exc:
        state.log("IN", "INVALID", "-", error=f"{exc.code}: {exc.message}")
        return _soap(env.build_error(None, exc.code, exc.message), 400)
    if as4.kind != "USER":
        return _soap(env.build_error(as4.message_id, "EBMS:0003", "only UserMessages accepted by this MSH"), 400)
    try:
        m2m = env.parse_m2m(as4.payload)
    except env.EnvelopeError as exc:
        return _soap(env.build_error(as4.message_id, "EBMS:0011", exc.message), 400)
    # Faults are applied before duplicate detection/recording so that a retried message can succeed.
    faults = state.take_faults(m2m.type)
    early = await _apply_transport_faults(faults, rt.settings)
    if early is not None:
        state.log("IN", m2m.type, m2m.message_id, note="transport fault injected", faults=faults.to_api())
        return early
    cached = state.responses.get(as4.message_id)
    if cached:
        state.log("IN", "DUPLICATE", as4.message_id, note="duplicate messageID - original response returned")
        return _soap(cached[1], cached[0])

    if m2m.type == "PullRequest":
        status, content = _handle_pull(rt, as4, m2m, faults, as4.payload)
        state.responses[as4.message_id] = (status, content)
        return _soap(content, status)
    if m2m.type != "Push":
        return _soap(env.build_error(as4.message_id, "EBMS:0003", f"unsupported M2M message type {m2m.type}"), 400)

    receipt = env.build_receipt(as4.message_id)
    state.responses[as4.message_id] = (200, receipt)
    record = {
        "messageId": m2m.message_id, "as4MessageId": as4.message_id, "correlationId": m2m.correlation_id,
        "receivedAt": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "type": m2m.type, "serviceID": m2m.recipient.service_id, "serviceOperation": m2m.recipient.service_operation,
        "senderNodeCode": m2m.sender.node_code, "senderNodeID": m2m.sender.node_id,
        "entities": [etree.QName(e).localname for e in m2m.entities], "status": "RECEIVED",
        "ackCode": None, "eudamedReferences": [], "faults": faults.to_api() if faults.active() else None,
        "requestXml": as4.payload.decode("utf-8", errors="replace"),
    }
    state.put_inbox(record)
    state.log("IN", "Push", m2m.message_id, correlationId=m2m.correlation_id, serviceID=m2m.recipient.service_id,
              serviceOperation=m2m.recipient.service_operation, nodeCode=m2m.sender.node_code, nodeId=m2m.sender.node_id,
              payloadXml=record["requestXml"])
    delay = faults.ack_delay_seconds if faults.ack_delay_seconds is not None else rt.settings.sim_ack_delay_seconds
    task = asyncio.create_task(_acknowledge_later(rt, request.app, as4, m2m, record, faults, delay, as4.payload))
    state.tasks.add(task)
    task.add_done_callback(state.tasks.discard)
    return _soap(receipt)


# ----------------------------------------------------------------------------- Push validation


def _token_problem(rt, party: Party, faults: Faults) -> dict | None:
    if faults.expired_token:
        return _msg("SERVICE_ACCESS_TOKEN_EXPIRED", "serviceAccessToken expired - renew the security key for this module in EUDAMED")
    if party.service_id not in MODULES:
        return _msg("SERVICE_UNKNOWN", f"unknown serviceID {party.service_id!r}", field="recipient.service.serviceID")
    expected = rt.settings.token_for(party.service_id)
    if not party.service_access_token or party.service_access_token != expected:
        return _msg("SERVICE_ACCESS_TOKEN_INVALID", f"serviceAccessToken not valid for module {party.service_id}")
    return None


def _text(node: etree._Element, path: str) -> str | None:
    found = node.find(path, PMS)
    return found.text.strip() if found is not None and found.text else None


def validate_entity(entity: etree._Element, service_id: str, faults: Faults, today: date, warning_days: int) -> tuple[str, str, list[dict]]:
    """Return (entityType, entityId, messages) for one pushed entity."""
    root = etree.QName(entity).localname
    entity_type, expected_service = ENTITY_TYPES.get(root, (root, None))
    entity_id = _text(entity, "pms:administrativeInformation/pms:reportId") or "unknown"
    messages: list[dict] = []
    if expected_service is None:
        return entity_type, entity_id, [_msg("ENTITY_UNSUPPORTED", f"entity {root} not supported by this service")]
    if expected_service != service_id:
        messages.append(_msg("SERVICE_MISMATCH", f"{entity_type} must be sent to service {expected_service}", field="recipient.service.serviceID"))
    for err in validation_errors(entity):
        messages.append(_msg("SCHEMA_VALIDATION", err))
    if faults.schema_error:
        messages.append(_msg("SCHEMA_VALIDATION", f"{entity_type}: payload rejected by schema validation (simulated fault)"))
    if any(m["code"] == "SCHEMA_VALIDATION" for m in messages):
        return entity_type, entity_id, messages

    actors = {a["actorCode"]: a for a in seed.actors()}
    srn = _text(entity, "pms:manufacturer/pms:srn")
    if srn:
        actor = actors.get(srn)
        if not actor:
            messages.append(_msg("ACTOR_UNKNOWN", f"manufacturer SRN {srn} not registered in EUDAMED", field="manufacturer.srn"))
        elif actor["status"] != "ACTIVE":
            messages.append(_msg("ACTOR_NOT_ACTIVE", f"manufacturer {srn} status is {actor['status']}", field="manufacturer.srn"))

    devices = seed.devices()
    certs = {c["certificateNumber"]: c for c in seed.certificates(today)}
    device_nodes = entity.findall("pms:deviceInformation", PMS) + entity.findall("pms:devices/pms:device", PMS)
    # Art. 87(6) MDR: an incomplete initial/follow-up MIR may arrive before the device is identified (warning, not rejection)
    incomplete = entity_type == "MIR" and entity.get("reportType") in ("INITIAL", "FOLLOWUP") and \
        entity.find("pms:administrativeInformation/pms:incompleteReport", PMS) is not None
    for i, dev in enumerate(device_nodes):
        basic, udi = _text(dev, "pms:basicUdiDi"), _text(dev, "pms:udiDi")
        legacy = _text(dev, "pms:legacyDevice") == "true"
        label = basic or udi or f"device[{i}]"
        if legacy:
            messages.append(_msg("LEGACY_DEVICE", f"{label}: legacy device, UDI/device registration check skipped", "INFO"))
        elif incomplete and not (basic or udi or _text(dev, "pms:eudamedDi")) and not faults.device_not_registered:
            messages.append(_msg("DEVICE_NOT_IDENTIFIED", f"{label}: device not identified yet - incomplete report (MDR Art. 87(6)); "
                                 "identification expected with the follow-up or final report", "WARNING", field="device.udiDi"))
        else:
            match = next((d for d in devices if (basic and d["basicUdiDi"] == basic) or (udi and d["udiDi"] == udi)), None)
            if faults.device_not_registered or not match or match["registrationStatus"] != "REGISTERED":
                messages.append(_msg("DEVICE_NOT_REGISTERED", f"{label}: device/UDI-DI not registered in EUDAMED (MDR Art. 29, 123(3)(ec))", field="device.basicUdiDi"))
        cert_no = _text(dev, "pms:certificateNumber")
        if cert_no:
            cert = certs.get(cert_no)
            if not cert:
                messages.append(_msg("CERTIFICATE_UNKNOWN", f"certificate {cert_no} not found in EUDAMED", "WARNING", field="device.certificateNumber"))
            else:
                expiry = date.fromisoformat(cert["expiryDate"])
                if cert["status"] != "VALID" or expiry < today:
                    ext = legacy_transition_extension(cert, today) if legacy else None
                    if ext:
                        messages.append(_msg("LEGACY_CERTIFICATE_EXTENDED", f"certificate {cert_no} expired {cert['expiryDate']} - "
                                             f"legacy device covered by Art. 120(2) MDR extension until {ext}", "WARNING",
                                             field="device.certificateNumber"))
                    else:
                        messages.append(_msg("CERTIFICATE_NOT_VALID", f"certificate {cert_no} is {cert['status']} (expiry {cert['expiryDate']})", field="device.certificateNumber"))
                elif (expiry - today).days <= warning_days:
                    messages.append(_msg("CERTIFICATE_EXPIRING", f"certificate {cert_no} expires on {cert['expiryDate']}", "WARNING", field="device.certificateNumber"))
    if entity_type == "MIR" and not entity.findall("pms:incidentInformation/pms:imdrfCodes/pms:imdrfCode[@annex='A']", PMS):
        messages.append(_msg("IMDRF_ANNEX_A_MISSING", "no IMDRF Annex A (medical device problem) code", "WARNING", field="incident.imdrfCodes"))
    if faults.reject:
        messages.append(_msg("SIM_REJECTED", faults.reject_reason))
    if faults.force_warning:
        messages.append(_msg("SIM_WARNING", "warning forced by simulator fault injection", "WARNING"))
    return entity_type, entity_id, messages


def _reference(rt, entity: etree._Element, entity_type: str, today: date) -> tuple[str, int]:
    version = int(_text(entity, "pms:administrativeInformation/pms:reportVersion") or 1)
    previous = _text(entity, "pms:administrativeInformation/pms:previousReference")
    prefix = REF_PREFIX[entity_type]
    if previous and previous.startswith(prefix + "-"):
        return previous, version  # follow-up/final keeps the EUDAMED reference, new version
    if entity_type == "PSUR":
        scope = (_text(entity, "pms:notifiedBody/pms:actorCode") or _text(entity, "pms:notifiedBody/pms:srn") or "NB").removeprefix("NB-")
    elif entity_type == "MIR":
        # reporting jurisdiction first (IE -> MIR-IE-...); EU-wide reports use the country of incident
        juris = _text(entity, "pms:administrativeInformation/pms:jurisdiction") or "EU"
        scope = juris if juris != "EU" else (_text(entity, "pms:incidentInformation/pms:countryOfIncident") or "EU")
    else:
        juris = _text(entity, "pms:administrativeInformation/pms:jurisdiction") or "EU"
        scope = juris if juris != "EU" else (_text(entity, "pms:countriesAffected/pms:country") or "EU")
    return rt.sim_state.next_reference(prefix, scope, today.year), version


def process_push(rt, m2m: env.M2MMessage, faults: Faults, raw_payload: bytes, today: date | None = None) -> tuple[str, list[EntityReport], list[dict]]:
    today = today or date.today()
    global_messages: list[dict] = []
    errors = validation_errors(raw_payload)
    if errors:
        global_messages += [_msg("M2M_SCHEMA_VALIDATION", e) for e in errors]
    token = _token_problem(rt, m2m.recipient, faults)
    if token:
        global_messages.append(token)
    sender = next((a for a in seed.actors() if a["actorCode"] == m2m.sender.node_code), None)
    if not sender:
        global_messages.append(_msg("NODE_UNKNOWN", f"sender nodeCode {m2m.sender.node_code} is not a registered actor", field="sender.node.nodeCode"))
    elif sender["status"] != "ACTIVE":
        global_messages.append(_msg("ACTOR_NOT_ACTIVE", f"sender {m2m.sender.node_code} status is {sender['status']}", field="sender.node.nodeCode"))
    if not m2m.entities:
        global_messages.append(_msg("NO_ENTITIES", "Push contains no entities"))
    reports: list[EntityReport] = []
    blocked = any(m["severity"] == "ERROR" for m in global_messages)
    for entity in m2m.entities:
        etype, eid, msgs = validate_entity(entity, m2m.recipient.service_id, faults, today, rt.settings.certificate_warning_days)
        if blocked or any(m["severity"] == "ERROR" for m in msgs):
            reports.append(EntityReport(etype, eid, "REJECTED", messages=msgs))
            continue
        reference, version = _reference(rt, entity, etype, today)
        status = "ACCEPTED_WITH_WARNINGS" if any(m["severity"] == "WARNING" for m in msgs) else "ACCEPTED"
        msgs = msgs + [_msg("REGISTERED", f"{etype} {eid} registered in EUDAMED under {reference} (version {version})"
                            + (" with warnings" if status == "ACCEPTED_WITH_WARNINGS" else ""), "INFO")]
        reports.append(EntityReport(etype, eid, status, eudamed_reference=reference, version=version,
                                    registration_date_time=env.now_iso(), messages=msgs))
    if blocked or any(r.status == "REJECTED" for r in reports):
        ack_code = "ERROR"
    elif any(r.status == "ACCEPTED_WITH_WARNINGS" for r in reports) or any(m["severity"] == "WARNING" for m in global_messages):
        ack_code = "WARNING"
    else:
        ack_code = "SUCCESS"
    return ack_code, reports, global_messages


async def _acknowledge_later(rt, app, as4: env.As4Message, m2m: env.M2MMessage, record: dict, faults: Faults, delay: float, raw: bytes) -> None:
    try:
        await asyncio.sleep(max(0.0, delay))
        ack_code, reports, messages = process_push(rt, m2m, faults, raw)
        eudamed = Party(rt.settings.eudamed_node_code, rt.settings.eudamed_party_id, m2m.recipient.service_id, "CALLBACK")
        recipient = Party(m2m.sender.node_code, m2m.sender.node_id, rt.settings.callback_service_id, "CALLBACK")
        ack_id = env.new_uuid()
        ack_xml = env.build_acknowledge(ack_id, m2m.correlation_id, eudamed, recipient, m2m.message_id, ack_code, reports, messages)
        envelope = env.build_user_message(
            ack_xml, message_id=env.new_uuid(), conversation_id=m2m.correlation_id, from_party=rt.settings.eudamed_party_id,
            to_party=as4.from_party or rt.settings.party_id, action="Acknowledge", ref_to_message_id=as4.message_id,
            properties={"originalSender": rt.settings.eudamed_node_code, "finalRecipient": m2m.sender.node_code},
        )
        record.update({
            "status": "ACKNOWLEDGED", "ackCode": ack_code, "ackMessageId": ack_id,
            "acknowledgedAt": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "eudamedReferences": [r.eudamed_reference for r in reports if r.eudamed_reference],
            "processingReport": {"entityReports": [r.as_dict() for r in reports], "messages": messages},
            "ackXml": ack_xml.decode("utf-8"),
        })
        refs = [r.eudamed_reference for r in reports if r.eudamed_reference]
        rt.sim_state.log("OUT", "Acknowledge", ack_id, refToMessageID=m2m.message_id, ackCode=ack_code,
                         correlationId=m2m.correlation_id, serviceID=m2m.recipient.service_id, serviceOperation="CALLBACK",
                         nodeCode=rt.settings.eudamed_node_code, nodeId=rt.settings.eudamed_party_id,
                         eudamedReference=refs[0] if refs else None, payloadXml=ack_xml.decode("utf-8"))
        await deliver_to_gateway(rt, app, envelope)
    except asyncio.CancelledError:
        raise
    except Exception:  # pragma: no cover - defensive
        log.exception("simulator failed to acknowledge %s", m2m.message_id)


async def deliver_to_gateway(rt, app, envelope: bytes, attempts: int = 3) -> bool:
    url = rt.settings.sim_inbound_url
    if url:
        client = httpx.AsyncClient(timeout=10)
    else:
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://gateway.internal")
        url = "/gateway/as4/inbound"
    async with client:
        for attempt in range(1, attempts + 1):
            try:
                resp = await client.post(url, content=envelope, headers={"Content-Type": SOAP_CT, **api_key_header(rt.settings)})
                if resp.status_code < 300:
                    return True
                log.warning("gateway inbound returned HTTP %s (attempt %d)", resp.status_code, attempt)
            except httpx.HTTPError as exc:
                log.warning("gateway inbound unreachable (attempt %d): %s", attempt, exc)
            await asyncio.sleep(0.5 * attempt)
    return False


# ----------------------------------------------------------------------------- Pull


def _matches(value: Any, expected: str, operator: str) -> bool:
    values = value if isinstance(value, list) else [value]
    for v in values:
        if v is None:
            continue
        s, e = str(v).lower(), expected.lower()
        if (operator == "CONTAINS" and e in s) or s == e:
            return True
    return False


def query_master_data(entity: str, criteria: list[dict[str, str]], page_number: int, page_size: int, today: date | None = None) -> tuple[list[dict], dict[str, int]]:
    items = seed.master_data(entity, today)
    for crit in criteria:
        key = next((k for k in (items[0].keys() if items else []) if k.lower() == crit["name"].lower()), crit["name"])
        items = [i for i in items if _matches(i.get(key), crit["value"], crit.get("operator", "EQUALS"))]
    total = len(items)
    page_size = max(1, page_size)
    pages = math.ceil(total / page_size) if total else 0
    start = page_number * page_size
    return items[start : start + page_size], {"pageNumber": page_number, "pageSize": page_size, "totalElements": total, "totalPages": pages}


def _handle_pull(rt, as4: env.As4Message, m2m: env.M2MMessage, faults: Faults, raw: bytes) -> tuple[int, bytes]:
    state = rt.sim_state
    state.log("IN", "PullRequest", m2m.message_id, serviceID=m2m.recipient.service_id, criteria=m2m.criteria,
              correlationId=m2m.correlation_id, serviceOperation=m2m.recipient.service_operation,
              nodeCode=m2m.sender.node_code, nodeId=m2m.sender.node_id, payloadXml=raw.decode("utf-8", errors="replace"))
    entity = m2m.recipient.service_id
    messages: list[dict] = []
    entities: list[etree._Element] = []
    pagination = {"pageNumber": m2m.page_number or 0, "pageSize": m2m.page_size or 1, "totalElements": 0, "totalPages": 0}
    errors = validation_errors(raw)
    token = _token_problem(rt, m2m.recipient, faults)
    if errors:
        code, messages = "400", [_msg("M2M_SCHEMA_VALIDATION", e) for e in errors]
    elif token:
        code, messages = "401", [token]
    elif entity not in md.ENTITY_ROOT:
        code, messages = "400", [_msg("SERVICE_NOT_PULLABLE", f"service {entity} does not support PullRequest")]
    else:
        code = "200"
        items, pagination = query_master_data(entity, m2m.criteria, m2m.page_number or 0, m2m.page_size or 25)
        entities = [md.to_element(entity, i) for i in items]
    eudamed = Party(rt.settings.eudamed_node_code, rt.settings.eudamed_party_id, entity or "UNKNOWN", "GET")
    response_id = env.new_uuid()
    xml = env.build_pull_response(response_id, m2m.correlation_id, eudamed, m2m.sender, code, entities, pagination, messages)
    state.log("OUT", "PullResponse", response_id, refToMessageID=m2m.message_id, responseCode=code, totalElements=pagination["totalElements"],
              correlationId=m2m.correlation_id, serviceID=entity, serviceOperation="GET",
              nodeCode=rt.settings.eudamed_node_code, nodeId=rt.settings.eudamed_party_id, payloadXml=xml.decode("utf-8"))
    envelope = env.build_user_message(
        xml, message_id=env.new_uuid(), conversation_id=m2m.correlation_id, from_party=rt.settings.eudamed_party_id,
        to_party=as4.from_party or rt.settings.party_id, action="PullResponse", ref_to_message_id=as4.message_id,
    )
    return 200, envelope
