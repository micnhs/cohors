"""AS4 (ebMS3 / SOAP 1.2) envelopes and EUDAMED-style M2M messages.

Layering (mirrors the EUDAMED M2M user guide):

* **M2M message** (``urn:eu:pms-pilot:v0:m2m``): Push / PullRequest / PullResponse / Acknowledge with
  messageID, correlationID, sender/recipient ``node`` (nodeCode, nodeID) and ``service`` (serviceID,
  serviceOperation, serviceAccessToken), paging and per-entity processing report.
* **AS4 UserMessage**: SOAP 1.2 envelope with ``eb:Messaging`` header (MessageInfo, PartyInfo,
  CollaborationInfo, MessageProperties, PayloadInfo); the M2M XML is carried **base64-encoded** in the body.
  Pilot simplification: real AS4 carries the payload as a compressed MIME attachment, signed and encrypted
  by the Domibus access point; here the body element stands in for that attachment.
* **AS4 SignalMessage**: synchronous Receipt (transport-level ACK) or Error.
"""

from __future__ import annotations

import base64
import binascii
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from lxml import etree

from ..config import SCHEMA_VERSION
from ..mapping.common import M2M_NS

SOAP_NS = "http://www.w3.org/2003/05/soap-envelope"
EB_NS = "http://docs.oasis-open.org/ebxml-msg/ebms/v3.0/ns/core/200704/"
EBBP_NS = "http://docs.oasis-open.org/ebxml-bp/ebbp-signals-2.0"
GW_NS = "urn:eu:pms-pilot:v0:as4"
EDELIVERY_SERVICE_TYPE = "urn:oasis:names:tc:ebcore:partyid-type:unregistered"
M2M_SERVICE = "eudamed-m2m"
PAYLOAD_CID = "cid:message"
MAX_ENVELOPE_BYTES = 10 * 1024 * 1024
MESSAGE_TYPES = ("Push", "PullRequest", "PullResponse", "Acknowledge")


class EnvelopeError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def new_uuid() -> str:
    return str(uuid.uuid4())


def to_uuid(value: str) -> str:
    """M2M messageID/correlationID must be UUIDs; derive a stable UUIDv5 from any other identifier."""
    try:
        return str(uuid.UUID(str(value)))
    except ValueError:
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"urn:pms-pilot:correlation:{value}"))


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _parser() -> etree.XMLParser:
    return etree.XMLParser(resolve_entities=False, no_network=True, remove_blank_text=True, huge_tree=False)


def parse_xml(data: bytes) -> etree._Element:
    if len(data) > MAX_ENVELOPE_BYTES:
        raise EnvelopeError("EBMS:0010", "message too large")
    try:
        return etree.fromstring(data, _parser())
    except etree.XMLSyntaxError as exc:
        raise EnvelopeError("EBMS:0004", f"XML not well-formed: {exc}") from exc


def _m(name: str) -> str:
    return f"{{{M2M_NS}}}{name}"


def _sub(parent: etree._Element, name: str, value: Any = None, ns: str = M2M_NS) -> etree._Element:
    node = etree.SubElement(parent, f"{{{ns}}}{name}")
    if value is not None:
        node.text = str(value)
    return node


def _txt(node: etree._Element | None, path: str, ns: dict[str, str]) -> str | None:
    if node is None:
        return None
    found = node.find(path, ns)
    return found.text.strip() if found is not None and found.text else None


# ============================================================================ M2M layer


@dataclass
class Party:
    node_code: str
    node_id: str
    service_id: str
    service_operation: str | None = None
    service_access_token: str | None = None
    service_version: str | None = "1.0"

    def as_dict(self, redact: bool = True) -> dict[str, Any]:
        token = self.service_access_token
        if redact and token:
            token = token[:4] + "***"
        return {"nodeCode": self.node_code, "nodeID": self.node_id, "serviceID": self.service_id,
                "serviceOperation": self.service_operation, "serviceAccessToken": token, "serviceVersion": self.service_version}


@dataclass
class EntityReport:
    entity_type: str
    entity_id: str
    status: str
    eudamed_reference: str | None = None
    version: int | None = None
    registration_date_time: str | None = None
    messages: list[dict[str, str]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"entityType": self.entity_type, "entityId": self.entity_id, "status": self.status,
                "eudamedReference": self.eudamed_reference, "version": self.version,
                "registrationDateTime": self.registration_date_time, "messages": self.messages}


@dataclass
class M2MMessage:
    type: str
    message_id: str
    correlation_id: str
    creation_date_time: str
    sender: Party
    recipient: Party
    entities: list[etree._Element] = field(default_factory=list)
    criteria: list[dict[str, str]] = field(default_factory=list)
    page_number: int | None = None
    page_size: int | None = None
    pagination: dict[str, int] | None = None
    response_code: str | None = None
    ref_to_message_id: str | None = None
    ack_code: str | None = None
    entity_reports: list[EntityReport] = field(default_factory=list)
    messages: list[dict[str, str]] = field(default_factory=list)


def _party(parent: etree._Element, tag: str, party: Party) -> None:
    p = _sub(parent, tag)
    node = _sub(p, "node")
    _sub(node, "nodeCode", party.node_code)
    _sub(node, "nodeID", party.node_id)
    svc = _sub(p, "service")
    _sub(svc, "serviceID", party.service_id)
    if party.service_operation:
        _sub(svc, "serviceOperation", party.service_operation)
    if party.service_access_token:
        _sub(svc, "serviceAccessToken", party.service_access_token)
    if party.service_version:
        _sub(svc, "serviceVersion", party.service_version)


def _base(kind: str, message_id: str, correlation_id: str, sender: Party, recipient: Party) -> etree._Element:
    root = etree.Element(_m(kind), nsmap={"m2m": M2M_NS}, version=SCHEMA_VERSION)
    _sub(root, "messageID", message_id)
    _sub(root, "correlationID", correlation_id)
    _sub(root, "creationDateTime", now_iso())
    _party(root, "sender", sender)
    _party(root, "recipient", recipient)
    return root


def _detail(parent: etree._Element, msg: dict[str, str]) -> None:
    node = _sub(parent, "message", msg.get("text", ""))
    node.set("code", msg.get("code", "INFO"))
    node.set("severity", msg.get("severity", "INFO"))
    if msg.get("field"):
        node.set("field", msg["field"])


def build_push(message_id: str, correlation_id: str, sender: Party, recipient: Party, entities: list[etree._Element]) -> bytes:
    root = _base("Push", message_id, correlation_id, sender, recipient)
    ents = _sub(_sub(root, "payload"), "entities")
    for e in entities:
        ents.append(e)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8")


def build_pull_request(message_id: str, correlation_id: str, sender: Party, recipient: Party,
                       criteria: dict[str, Any], page_number: int, page_size: int) -> bytes:
    root = _base("PullRequest", message_id, correlation_id, sender, recipient)
    crit = _sub(_sub(root, "payload"), "criteria")
    for name, value in (criteria or {}).items():
        if value in (None, ""):
            continue
        operator = "EQUALS"
        if isinstance(value, dict):
            operator = str(value.get("operator", "EQUALS")).upper()
            value = value.get("value")
        node = _sub(crit, "criterion", value)
        node.set("name", name)
        node.set("operator", operator if operator in ("EQUALS", "CONTAINS") else "EQUALS")
    cap = _sub(root, "capabilities")
    _sub(cap, "pageNumber", page_number)
    _sub(cap, "pageSize", page_size)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8")


def build_pull_response(message_id: str, correlation_id: str, sender: Party, recipient: Party, response_code: str,
                        entities: list[etree._Element], pagination: dict[str, int], messages: list[dict] | None = None) -> bytes:
    root = _base("PullResponse", message_id, correlation_id, sender, recipient)
    _sub(root, "responseCode", response_code)
    ents = _sub(_sub(root, "payload"), "entities")
    for e in entities:
        ents.append(e)
    pag = _sub(root, "pagination")
    for key in ("pageNumber", "pageSize", "totalElements", "totalPages"):
        _sub(pag, key, pagination[key])
    for msg in messages or []:
        _detail(root, msg)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8")


def build_acknowledge(message_id: str, correlation_id: str, sender: Party, recipient: Party, ref_to_message_id: str,
                      ack_code: str, reports: list[EntityReport], messages: list[dict] | None = None) -> bytes:
    root = _base("Acknowledge", message_id, correlation_id, sender, recipient)
    _sub(root, "refToMessageID", ref_to_message_id)
    _sub(root, "ackCode", ack_code)
    rep = _sub(_sub(root, "payload"), "report")
    for r in reports:
        er = _sub(rep, "entityReport")
        _sub(er, "entityType", r.entity_type)
        _sub(er, "entityId", r.entity_id)
        _sub(er, "status", r.status)
        if r.eudamed_reference:
            _sub(er, "eudamedReference", r.eudamed_reference)
        if r.version:
            _sub(er, "version", r.version)
        if r.registration_date_time:
            _sub(er, "registrationDateTime", r.registration_date_time)
        for msg in r.messages:
            _detail(er, msg)
    for msg in messages or []:
        _detail(rep, msg)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8")


def _parse_party(node: etree._Element | None) -> Party:
    ns = {"m2m": M2M_NS}
    return Party(
        node_code=_txt(node, "m2m:node/m2m:nodeCode", ns) or "",
        node_id=_txt(node, "m2m:node/m2m:nodeID", ns) or "",
        service_id=_txt(node, "m2m:service/m2m:serviceID", ns) or "",
        service_operation=_txt(node, "m2m:service/m2m:serviceOperation", ns),
        service_access_token=_txt(node, "m2m:service/m2m:serviceAccessToken", ns),
        service_version=_txt(node, "m2m:service/m2m:serviceVersion", ns),
    )


def _details(nodes: list[etree._Element]) -> list[dict[str, str]]:
    out = []
    for n in nodes:
        item = {"code": n.get("code"), "severity": n.get("severity"), "text": (n.text or "").strip()}
        if n.get("field"):
            item["field"] = n.get("field")
        out.append(item)
    return out


def parse_m2m(data: bytes | etree._Element) -> M2MMessage:
    root = parse_xml(data) if isinstance(data, (bytes, str)) else data
    qn = etree.QName(root)
    if qn.namespace != M2M_NS or qn.localname not in MESSAGE_TYPES:
        raise EnvelopeError("M2M_UNKNOWN_MESSAGE", f"unexpected M2M root element {root.tag}")
    ns = {"m2m": M2M_NS}
    msg = M2MMessage(
        type=qn.localname,
        message_id=_txt(root, "m2m:messageID", ns) or "",
        correlation_id=_txt(root, "m2m:correlationID", ns) or "",
        creation_date_time=_txt(root, "m2m:creationDateTime", ns) or "",
        sender=_parse_party(root.find("m2m:sender", ns)),
        recipient=_parse_party(root.find("m2m:recipient", ns)),
    )
    ents = root.find("m2m:payload/m2m:entities", ns)
    if ents is not None:
        msg.entities = [e for e in ents if isinstance(e.tag, str)]
    for c in root.findall("m2m:payload/m2m:criteria/m2m:criterion", ns):
        msg.criteria.append({"name": c.get("name"), "operator": c.get("operator", "EQUALS"), "value": (c.text or "").strip()})
    if root.find("m2m:capabilities", ns) is not None:
        msg.page_number = int(_txt(root, "m2m:capabilities/m2m:pageNumber", ns) or 0)
        msg.page_size = int(_txt(root, "m2m:capabilities/m2m:pageSize", ns) or 1)
    pag = root.find("m2m:pagination", ns)
    if pag is not None:
        msg.pagination = {etree.QName(x).localname: int(x.text) for x in pag if isinstance(x.tag, str)}
    msg.response_code = _txt(root, "m2m:responseCode", ns)
    msg.ref_to_message_id = _txt(root, "m2m:refToMessageID", ns)
    msg.ack_code = _txt(root, "m2m:ackCode", ns)
    for er in root.findall("m2m:payload/m2m:report/m2m:entityReport", ns):
        version = _txt(er, "m2m:version", ns)
        msg.entity_reports.append(EntityReport(
            entity_type=_txt(er, "m2m:entityType", ns) or "",
            entity_id=_txt(er, "m2m:entityId", ns) or "",
            status=_txt(er, "m2m:status", ns) or "",
            eudamed_reference=_txt(er, "m2m:eudamedReference", ns),
            version=int(version) if version else None,
            registration_date_time=_txt(er, "m2m:registrationDateTime", ns),
            messages=_details(er.findall("m2m:message", ns)),
        ))
    msg.messages = _details(root.findall("m2m:payload/m2m:report/m2m:message", ns) + root.findall("m2m:message", ns))
    return msg


# ============================================================================ AS4 layer


@dataclass
class As4Message:
    kind: str  # USER | RECEIPT | ERROR
    message_id: str
    timestamp: str | None = None
    ref_to_message_id: str | None = None
    conversation_id: str | None = None
    from_party: str | None = None
    to_party: str | None = None
    service: str | None = None
    action: str | None = None
    properties: dict[str, str] = field(default_factory=dict)
    payload: bytes | None = None
    error_code: str | None = None
    error_detail: str | None = None


def _messaging(envelope: etree._Element) -> etree._Element:
    header = etree.SubElement(envelope, f"{{{SOAP_NS}}}Header")
    messaging = etree.SubElement(header, f"{{{EB_NS}}}Messaging")
    messaging.set(f"{{{SOAP_NS}}}mustUnderstand", "true")
    return messaging


def _envelope() -> etree._Element:
    return etree.Element(f"{{{SOAP_NS}}}Envelope", nsmap={"env": SOAP_NS, "eb": EB_NS})


def _message_info(parent: etree._Element, message_id: str, ref_to: str | None = None) -> None:
    info = _sub(parent, "MessageInfo", ns=EB_NS)
    _sub(info, "Timestamp", now_iso(), ns=EB_NS)
    _sub(info, "MessageId", message_id, ns=EB_NS)
    if ref_to:
        _sub(info, "RefToMessageId", ref_to, ns=EB_NS)


def build_user_message(m2m_xml: bytes, *, message_id: str, conversation_id: str, from_party: str, to_party: str,
                       action: str, ref_to_message_id: str | None = None, properties: dict[str, str] | None = None,
                       service: str = M2M_SERVICE) -> bytes:
    env = _envelope()
    um = _sub(_messaging(env), "UserMessage", ns=EB_NS)
    _message_info(um, message_id, ref_to_message_id)
    pinfo = _sub(um, "PartyInfo", ns=EB_NS)
    for tag, party, role in (("From", from_party, "http://docs.oasis-open.org/ebxml-msg/ebms/v3.0/ns/core/200704/initiator"),
                             ("To", to_party, "http://docs.oasis-open.org/ebxml-msg/ebms/v3.0/ns/core/200704/responder")):
        p = _sub(pinfo, tag, ns=EB_NS)
        pid = _sub(p, "PartyId", party, ns=EB_NS)
        pid.set("type", EDELIVERY_SERVICE_TYPE)
        _sub(p, "Role", role, ns=EB_NS)
    collab = _sub(um, "CollaborationInfo", ns=EB_NS)
    svc = _sub(collab, "Service", service, ns=EB_NS)
    svc.set("type", "eudamed")
    _sub(collab, "Action", action, ns=EB_NS)
    _sub(collab, "ConversationId", conversation_id, ns=EB_NS)
    props = _sub(um, "MessageProperties", ns=EB_NS)
    for name, value in (properties or {}).items():
        if value is not None:
            prop = _sub(props, "Property", value, ns=EB_NS)
            prop.set("name", name)
    pl = _sub(um, "PayloadInfo", ns=EB_NS)
    part = _sub(pl, "PartInfo", ns=EB_NS)
    part.set("href", PAYLOAD_CID)
    pprops = _sub(part, "PartProperties", ns=EB_NS)
    _sub(pprops, "Property", "application/xml", ns=EB_NS).set("name", "MimeType")
    _sub(pprops, "Property", "base64", ns=EB_NS).set("name", "ContentTransferEncoding")
    body = etree.SubElement(env, f"{{{SOAP_NS}}}Body")
    req = etree.SubElement(body, f"{{{GW_NS}}}submitRequest", nsmap={"as4": GW_NS})
    payload = etree.SubElement(req, f"{{{GW_NS}}}payload", contentId=PAYLOAD_CID, mimeType="application/xml")
    payload.text = base64.b64encode(m2m_xml).decode("ascii")
    return etree.tostring(env, xml_declaration=True, encoding="UTF-8")


def build_receipt(ref_to_message_id: str, message_id: str | None = None) -> bytes:
    env = _envelope()
    sm = _sub(_messaging(env), "SignalMessage", ns=EB_NS)
    _message_info(sm, message_id or new_uuid(), ref_to_message_id)
    receipt = _sub(sm, "Receipt", ns=EB_NS)
    etree.SubElement(receipt, f"{{{EBBP_NS}}}NonRepudiationInformation", nsmap={"ebbp": EBBP_NS})
    etree.SubElement(env, f"{{{SOAP_NS}}}Body")
    return etree.tostring(env, xml_declaration=True, encoding="UTF-8")


def build_error(ref_to_message_id: str | None, code: str, detail: str, short: str = "ProcessingError") -> bytes:
    env = _envelope()
    sm = _sub(_messaging(env), "SignalMessage", ns=EB_NS)
    _message_info(sm, new_uuid(), ref_to_message_id)
    err = _sub(sm, "Error", ns=EB_NS)
    err.set("errorCode", code)
    err.set("severity", "failure")
    err.set("shortDescription", short)
    if ref_to_message_id:
        err.set("refToMessageInError", ref_to_message_id)
    _sub(err, "ErrorDetail", detail, ns=EB_NS)
    body = etree.SubElement(env, f"{{{SOAP_NS}}}Body")
    fault = etree.SubElement(body, f"{{{SOAP_NS}}}Fault")
    fcode = etree.SubElement(fault, f"{{{SOAP_NS}}}Code")
    etree.SubElement(fcode, f"{{{SOAP_NS}}}Value").text = "env:Sender"
    reason = etree.SubElement(fault, f"{{{SOAP_NS}}}Reason")
    etree.SubElement(reason, f"{{{SOAP_NS}}}Text", attrib={"{http://www.w3.org/XML/1998/namespace}lang": "en"}).text = f"{code}: {detail}"
    return etree.tostring(env, xml_declaration=True, encoding="UTF-8")


def parse_envelope(data: bytes) -> As4Message:
    root = parse_xml(data)
    if root.tag != f"{{{SOAP_NS}}}Envelope":
        raise EnvelopeError("EBMS:0009", "not a SOAP 1.2 envelope")
    ns = {"env": SOAP_NS, "eb": EB_NS, "as4": GW_NS}
    messaging = root.find("env:Header/eb:Messaging", ns)
    if messaging is None:
        raise EnvelopeError("EBMS:0009", "missing eb:Messaging header")
    um = messaging.find("eb:UserMessage", ns)
    if um is not None:
        message_id = _txt(um, "eb:MessageInfo/eb:MessageId", ns)
        if not message_id:
            raise EnvelopeError("EBMS:0009", "missing MessageId")
        msg = As4Message(
            kind="USER", message_id=message_id,
            timestamp=_txt(um, "eb:MessageInfo/eb:Timestamp", ns),
            ref_to_message_id=_txt(um, "eb:MessageInfo/eb:RefToMessageId", ns),
            conversation_id=_txt(um, "eb:CollaborationInfo/eb:ConversationId", ns),
            from_party=_txt(um, "eb:PartyInfo/eb:From/eb:PartyId", ns),
            to_party=_txt(um, "eb:PartyInfo/eb:To/eb:PartyId", ns),
            service=_txt(um, "eb:CollaborationInfo/eb:Service", ns),
            action=_txt(um, "eb:CollaborationInfo/eb:Action", ns),
            properties={p.get("name"): (p.text or "") for p in um.findall("eb:MessageProperties/eb:Property", ns)},
        )
        if not (msg.from_party and msg.to_party and msg.action):
            raise EnvelopeError("EBMS:0009", "PartyInfo/CollaborationInfo incomplete")
        payload = root.find("env:Body/as4:submitRequest/as4:payload", ns)
        if payload is None or not (payload.text or "").strip():
            raise EnvelopeError("EBMS:0011", "payload missing (expected base64 in body)")
        if payload.get("contentId") != PAYLOAD_CID:
            raise EnvelopeError("EBMS:0011", "payload contentId does not match PartInfo href")
        try:
            msg.payload = base64.b64decode(payload.text.strip(), validate=True)
        except (binascii.Error, ValueError) as exc:
            raise EnvelopeError("EBMS:0011", f"payload is not valid base64: {exc}") from exc
        return msg
    sm = messaging.find("eb:SignalMessage", ns)
    if sm is None:
        raise EnvelopeError("EBMS:0009", "neither UserMessage nor SignalMessage present")
    msg = As4Message(
        kind="RECEIPT", message_id=_txt(sm, "eb:MessageInfo/eb:MessageId", ns) or "",
        timestamp=_txt(sm, "eb:MessageInfo/eb:Timestamp", ns),
        ref_to_message_id=_txt(sm, "eb:MessageInfo/eb:RefToMessageId", ns),
    )
    err = sm.find("eb:Error", ns)
    if err is not None:
        msg.kind = "ERROR"
        msg.error_code = err.get("errorCode")
        msg.error_detail = _txt(err, "eb:ErrorDetail", ns) or err.get("shortDescription")
    elif sm.find("eb:Receipt", ns) is None:
        raise EnvelopeError("EBMS:0009", "SignalMessage without Receipt or Error")
    return msg
