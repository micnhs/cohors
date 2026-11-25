import base64

import pytest

from app.as4 import envelope as env
from app.mapping.reports import MappingContext, map_report
from app.mapping.validation import validation_errors

SENDER = env.Party("PMS-PILOT-AP", "IE-MF-000012345", "VIGILANCE", "POST", "sim-token-VIGILANCE")
RECIPIENT = env.Party("EUDAMED", "EUDAMED", "VIGILANCE", "POST")


def _push(payloads) -> bytes:
    from lxml import etree

    result = map_report(payloads["MIR_INITIAL"](), MappingContext("MIR_INITIAL", "EU", "EUDAMED", today="2026-11-19"))
    return env.build_push(env.new_uuid(), env.new_uuid(), SENDER, RECIPIENT, [etree.fromstring(result.xml)])


def test_push_roundtrip_and_m2m_schema(payloads):
    xml = _push(payloads)
    assert validation_errors(xml) == []
    msg = env.parse_m2m(xml)
    assert msg.type == "Push" and len(msg.entities) == 1
    assert msg.sender.service_access_token == "sim-token-VIGILANCE"
    assert msg.sender.as_dict()["serviceAccessToken"] == "sim-***"


def test_user_message_carries_base64_payload(payloads):
    m2m = _push(payloads)
    mid = env.new_uuid()
    data = env.build_user_message(m2m, message_id=mid, conversation_id="conv-1", from_party="PMS-PILOT-AP",
                                  to_party="EUDAMED-AP", action="Push", properties={"originalSender": "IE-MF-000012345"})
    parsed = env.parse_envelope(data)
    assert parsed.kind == "USER" and parsed.message_id == mid and parsed.action == "Push"
    assert parsed.payload == m2m
    assert parsed.properties["originalSender"] == "IE-MF-000012345"
    assert base64.b64encode(m2m) in data


def test_pull_request_paging_roundtrip():
    xml = env.build_pull_request(env.new_uuid(), env.new_uuid(), SENDER, RECIPIENT,
                                 {"srn": "IE-MF-000012345", "tradeName": {"operator": "contains", "value": "Knee"}}, 2, 5)
    assert validation_errors(xml) == []
    msg = env.parse_m2m(xml)
    assert (msg.page_number, msg.page_size) == (2, 5)
    assert {"name": "tradeName", "operator": "CONTAINS", "value": "Knee"} in msg.criteria


def test_acknowledge_with_entity_report():
    report = env.EntityReport("MIR", "MIR-1", "ACCEPTED_WITH_WARNINGS", "MIR-IE-2026-000001", 1,
                              messages=[{"code": "W1", "severity": "WARNING", "text": "check"}])
    xml = env.build_acknowledge(env.new_uuid(), env.new_uuid(), RECIPIENT, SENDER, env.new_uuid(), "WARNING", [report])
    assert validation_errors(xml) == []
    msg = env.parse_m2m(xml)
    assert msg.ack_code == "WARNING"
    assert msg.entity_reports[0].eudamed_reference == "MIR-IE-2026-000001"
    assert msg.entity_reports[0].messages[0]["code"] == "W1"


def test_receipt_and_error_signals():
    r = env.parse_envelope(env.build_receipt("abc"))
    assert r.kind == "RECEIPT" and r.ref_to_message_id == "abc"
    e = env.parse_envelope(env.build_error("abc", "EBMS:0004", "boom"))
    assert e.kind == "ERROR" and e.error_code == "EBMS:0004" and e.error_detail == "boom"


@pytest.mark.parametrize("data", [b"not xml", b"<a/>", b"<!DOCTYPE x [<!ENTITY e SYSTEM 'file:///etc/passwd'>]><a>&e;</a>"])
def test_invalid_envelopes_rejected(data):
    with pytest.raises(env.EnvelopeError):
        env.parse_envelope(data)


def test_tampered_base64_rejected(payloads):
    data = env.build_user_message(_push(payloads), message_id="m1", conversation_id="c", from_party="a", to_party="b", action="Push")
    start = data.index(b'contentId="cid:message"')
    tampered = data[:start] + data[start:].replace(b">", b">!!!", 1)
    with pytest.raises(env.EnvelopeError):
        env.parse_envelope(tampered)


def test_to_uuid_is_stable():
    assert env.to_uuid("CASE-1") == env.to_uuid("CASE-1") != env.to_uuid("CASE-2")
    u = env.new_uuid()
    assert env.to_uuid(u) == u
