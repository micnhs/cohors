import asyncio
import hashlib
import json

import pytest

from app import callback, telemetry
from app.config import Settings
from app.main import create_app
from tests.conftest import wait_final


def submission(report_type="MIR_INITIAL", jurisdiction="EU", channel="EUDAMED", payload=None, correlation_id="CASE-0001", **extra):
    return {"reportType": report_type, "jurisdiction": jurisdiction, "channel": channel, "payload": payload,
            "correlationId": correlation_id, **extra}


async def submit(client, body, expected=202):
    resp = await client.post("/gateway/submissions", json=body)
    assert resp.status_code == expected, resp.text
    return resp.json()


async def test_health(client):
    body = (await client.get("/health")).json()
    assert body["status"] == "ok" and body["mode"] == "SIMULATOR" and body["service"] == "eudamed-gateway"


async def test_eudamed_mir_end_to_end(client, payloads):
    acc = await submit(client, submission(payload=payloads["MIR_INITIAL"]()))
    assert acc["status"] == "QUEUED" and acc["submissionId"] and acc["messageId"]
    sub = await wait_final(client, acc["submissionId"])
    assert sub["status"] == "ACKNOWLEDGED" and sub["ackCode"] == "SUCCESS", sub
    assert sub["eudamedReference"].startswith("MIR-IE-2026-")
    assert sub["correlationId"] == "CASE-0001" and sub["m2mCorrelationId"] != "CASE-0001"
    assert sub["processingReport"]["entityReports"][0]["status"] == "ACCEPTED"
    assert "<" in sub["evidenceXml"]
    names = {e["name"] for e in sub["evidence"]}
    assert {"01-report.xml"} <= names and len(sub["evidence"]) >= 4
    assert all(len(e["sha256"]) == 64 for e in sub["evidence"])

    # evidence download verifies the stored hash
    ev = sub["evidence"][0]
    resp = await client.get(f"/gateway/submissions/{acc['submissionId']}/evidence/{ev['name']}")
    assert resp.status_code == 200
    assert hashlib.sha256(resp.content).hexdigest() == ev["sha256"] == resp.headers["X-Evidence-SHA256"]

    listing = (await client.get("/gateway/submissions", params={"channel": "EUDAMED"})).json()
    assert listing["total"] == 1 and "reportXml" not in listing["items"][0]

    inbox = (await client.get("/sim/admin/inbox")).json()
    assert inbox["total"] == 1


async def test_idempotent_replay(client, payloads):
    body = submission(payload=payloads["MIR_INITIAL"]())
    first = await submit(client, body)
    second = await submit(client, body, expected=200)
    assert second["submissionId"] == first["submissionId"] and second["idempotentReplay"] is True


async def test_followup_keeps_reference(client, payloads):
    first = await wait_final(client, (await submit(client, submission(payload=payloads["MIR_INITIAL"]())))["submissionId"])
    p = payloads["MIR_INITIAL"]()
    p.update(reportVersion=2, previousReference=first["eudamedReference"])
    second = await wait_final(client, (await submit(client, submission("MIR_FOLLOWUP", payload=p)))["submissionId"])
    assert second["ackCode"] == "SUCCESS" and second["eudamedReference"] == first["eudamedReference"]


@pytest.mark.parametrize("report_type,prefix", [("FSCA", "FSCA-"), ("TREND", "MTR-"), ("PSR", "PSR-"), ("PSUR", "PSUR-9901-")])
async def test_other_report_types_acknowledged(client, payloads, report_type, prefix):
    sub = await wait_final(client, (await submit(client, submission(report_type, payload=payloads[report_type]())))["submissionId"])
    assert sub["status"] == "ACKNOWLEDGED", sub
    assert sub["eudamedReference"].startswith(prefix)


async def test_fault_reject(client, payloads):
    await client.post("/sim/admin/faults/scenario", json={"scenario": "reject"})
    sub = await wait_final(client, (await submit(client, submission(payload=payloads["MIR_INITIAL"]())))["submissionId"])
    assert sub["status"] == "FAILED" and sub["ackCode"] == "ERROR"
    assert sub["processingReport"]["entityReports"][0]["status"] == "REJECTED"


async def test_fault_expired_token(client, payloads):
    await client.post("/sim/admin/faults/scenario", json={"scenario": "expired_token"})
    sub = await wait_final(client, (await submit(client, submission(payload=payloads["MIR_INITIAL"]())))["submissionId"])
    assert sub["status"] == "FAILED" and sub["error"]["code"] == "SERVICE_ACCESS_TOKEN_EXPIRED"


async def test_fault_device_not_registered(client, payloads):
    await client.post("/sim/admin/faults/scenario", json={"scenario": "device_not_registered"})
    sub = await wait_final(client, (await submit(client, submission(payload=payloads["MIR_INITIAL"]())))["submissionId"])
    assert sub["ackCode"] == "ERROR" and "DEVICE_NOT_REGISTERED" in sub["error"]["code"]


async def test_fault_warning(client, payloads):
    await client.post("/sim/admin/faults/scenario", json={"scenario": "warning"})
    sub = await wait_final(client, (await submit(client, submission(payload=payloads["MIR_INITIAL"]())))["submissionId"])
    assert sub["status"] == "ACKNOWLEDGED" and sub["ackCode"] == "WARNING"


async def test_frontend_sim_admin_contract(client, payloads):
    faults = (await client.put("/sim/admin/faults", json={"tokenExpired": True, "rejectAll": True, "latencyMs": 0})).json()
    assert faults["tokenExpired"] is faults["expiredToken"] is True and faults["rejectAll"] is faults["reject"] is True
    await client.delete("/sim/admin/faults")

    await client.put("/sim/admin/faults", json={"schemaError": True, "remaining": 1})
    sub = await wait_final(client, (await submit(client, submission(payload=payloads["MIR_INITIAL"]())))["submissionId"])
    assert sub["ackCode"] == "ERROR" and "SCHEMA_VALIDATION" in sub["error"]["code"]
    assert sub["id"] == sub["submissionId"] and sub["xmlEvidence"] and sub["submittedAt"]

    status = (await client.get("/sim/admin/status")).json()
    assert status["mode"] == "SIMULATOR" and status["messageCount"] >= 2 and "tokenExpired" in status["faults"]
    items = (await client.get("/sim/admin/messages")).json()["items"]
    push = next(m for m in items if m["type"] == "Push")
    ack = next(m for m in items if m["type"] == "Acknowledge")
    assert push["direction"] == "INBOUND" and push["serviceId"] == "VIGILANCE" and push["nodeCode"] and push["payloadXml"]
    assert ack["direction"] == "OUTBOUND" and ack["ackCode"] == "ERROR" and ack["id"] != push["id"]
    assert (await client.post("/sim/admin/reset", json={})).status_code == 200


@pytest.mark.parametrize("scenario", ["timeout_once", "unavailable_once"])
async def test_transient_faults_are_retried(client, payloads, scenario):
    await client.post("/sim/admin/faults/scenario", json={"scenario": scenario})
    sub = await wait_final(client, (await submit(client, submission(payload=payloads["MIR_INITIAL"]())))["submissionId"])
    assert sub["status"] == "ACKNOWLEDGED", sub
    assert sub["attempts"] >= 2


async def test_permanent_timeout_fails_and_resend_succeeds(client, payloads):
    await client.put("/sim/admin/faults", json={"timeout": True, "remaining": 3})
    acc = await submit(client, submission(payload=payloads["MIR_INITIAL"]()))
    sub = await wait_final(client, acc["submissionId"])
    assert sub["status"] == "FAILED" and sub["ackCode"] is None
    await client.delete("/sim/admin/faults")
    resp = await client.post(f"/gateway/submissions/{acc['submissionId']}/resend")
    assert resp.status_code == 202
    sub = await wait_final(client, acc["submissionId"])
    assert sub["status"] == "ACKNOWLEDGED"


async def test_duplicate_message_id_is_detected(client, payloads, app):
    sub = await wait_final(client, (await submit(client, submission(payload=payloads["MIR_INITIAL"]())))["submissionId"])
    push = next(e for e in sub["evidence"] if e["type"] == "AS4_PUSH")
    data = app.state.runtime.evidence.get(push["uri"])
    resp = await client.post("/sim/as4/msh", content=data, headers={"Content-Type": "application/soap+xml"})
    assert resp.status_code == 200 and b"Receipt" in resp.content
    history = (await client.get("/sim/admin/messages")).json()["items"]
    assert any(m["type"] == "DUPLICATE" for m in history)
    assert (await client.get("/sim/admin/inbox")).json()["total"] == 1


async def test_msh_rejects_invalid_envelope_and_bad_token(client, payloads, app):
    resp = await client.post("/sim/as4/msh", content=b"<x/>", headers={"Content-Type": "application/soap+xml"})
    assert resp.status_code == 400 and b"Error" in resp.content

    sub = await wait_final(client, (await submit(client, submission(payload=payloads["MIR_INITIAL"]())))["submissionId"])
    push = next(e for e in sub["evidence"] if e["type"] == "AS4_PUSH")
    from app.as4 import envelope as env

    parsed = env.parse_envelope(app.state.runtime.evidence.get(push["uri"]))
    token = app.state.runtime.settings.token_for("VIGILANCE").encode()
    assert token and token in parsed.payload
    m2m = parsed.payload.replace(token, b"wrong-token")
    data = env.build_user_message(m2m, message_id=env.new_uuid(), conversation_id="c", from_party="PMS-PILOT-AP",
                                  to_party="EUDAMED-AP", action="Push")
    resp = await client.post("/sim/as4/msh", content=data, headers={"Content-Type": "application/soap+xml"})
    assert resp.status_code == 200 and b"Receipt" in resp.content  # business validation is reported in the async Acknowledge
    m2m_id = env.parse_m2m(m2m).message_id
    for _ in range(100):
        record = (await client.get(f"/sim/admin/inbox/{m2m_id}")).json()
        if record.get("ackCode"):
            break
        await asyncio.sleep(0.05)
    assert record["ackCode"] == "ERROR"
    assert "SERVICE_ACCESS_TOKEN_INVALID" in json.dumps(record)


async def test_precheck_fails_for_expired_legacy_certificate(client, payloads):
    p = payloads["MIR_INITIAL"]()
    p["device"] = {"basicUdiDi": "B-UDI-IEMF-DVLICD-MDD", "udiDi": "05391234500079", "tradeName": "Dunvoral ICD",
                   "legacy": True, "certificateNumber": "NB9901-MDD-2019-0042"}
    resp = await client.post("/gateway/submissions", json=submission(payload=p))
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"] == "PRECHECK_FAILED"
    checks = {c["check"]: c["status"] for c in body["details"]["checks"]}
    assert checks["CERTIFICATE_VALID"] == "FAIL" and checks["DEVICE_REGISTERED"] == "NOT_APPLICABLE"


async def test_precheck_endpoint_warnings_and_suspended_actor(client, payloads):
    p = payloads["MIR_INITIAL"]()
    p["device"] = {"basicUdiDi": "B-UDI-IEMF-SDC", "udiDi": "05391234500055", "tradeName": "SpinaDisc C",
                   "certificateNumber": "NB9901-TE-2021-0077"}
    resp = (await client.post("/gateway/precheck", json=submission(payload=p))).json()
    assert resp["passed"] is True and resp["warnings"]
    assert {c["check"]: c["status"] for c in resp["checks"]}["CERTIFICATE_VALID"] == "WARNING"

    p["manufacturer"] = {"srn": "IE-MF-000099999", "name": "Suspended Ltd", "country": "IE"}
    resp = (await client.post("/gateway/precheck", json=submission(payload=p))).json()
    assert resp["passed"] is False
    assert {c["check"]: c["status"] for c in resp["checks"]}["ACTOR_ACTIVE"] == "FAIL"


async def test_precheck_unknown_device(client, payloads):
    p = payloads["MIR_INITIAL"]()
    p["device"] = {"basicUdiDi": "B-UDI-UNKNOWN", "udiDi": "09999999999999", "tradeName": "Ghost"}
    resp = (await client.post("/gateway/precheck", json=submission(payload=p))).json()
    assert resp["passed"] is False
    assert {c["check"]: c["status"] for c in resp["checks"]}["DEVICE_REGISTERED"] == "FAIL"


async def test_precheck_today_parameter_expires_certificate(client, payloads):
    body = submission(payload=payloads["MIR_INITIAL"](), today="2029-06-01")
    resp = (await client.post("/gateway/precheck", json=body)).json()
    assert resp["passed"] is False


async def test_precheck_not_applicable_for_gb(client, payloads):
    p = payloads["MIR_INITIAL"]()
    p["incident"]["countryOfIncident"] = "GB"
    resp = (await client.post("/gateway/precheck", json=submission(jurisdiction="GB", channel="MHRA_MORE", payload=p))).json()
    assert resp["passed"] is True and resp["checks"][0]["status"] == "NOT_APPLICABLE"


async def test_skip_precheck(client, payloads):
    p = payloads["MIR_INITIAL"]()
    p["manufacturer"] = {"srn": "IE-MF-000099999", "name": "Suspended Ltd", "country": "IE"}
    resp = await client.post("/gateway/submissions", json=submission(payload=p, skipPrecheck=True))
    assert resp.status_code == 202


@pytest.mark.parametrize("body,code", [
    (dict(report_type="PSUR", jurisdiction="GB", channel="MHRA_MORE"), "INVALID_CHANNEL"),
    (dict(jurisdiction="GB", channel="EUDAMED"), "INVALID_CHANNEL"),
    (dict(jurisdiction="EU", channel="HPRA"), "INVALID_CHANNEL"),
])
async def test_routing_errors(client, payloads, body, code):
    payload = payloads[body.get("report_type", "MIR_INITIAL")]()
    resp = await client.post("/gateway/submissions", json=submission(payload=payload, **body))
    assert resp.status_code == 422 and resp.json()["error"] == code


async def test_mapping_error_returns_422(client, payloads):
    p = payloads["MIR_INITIAL"]()
    del p["incident"]["awarenessDate"]
    resp = await client.post("/gateway/submissions", json=submission(payload=p))
    assert resp.status_code == 422 and resp.json()["error"] == "MAPPING_ERROR"


async def test_request_validation(client, payloads):
    resp = await client.post("/gateway/submissions", json=submission(report_type="NOPE", payload=payloads["MIR_INITIAL"]()))
    assert resp.status_code == 422


async def test_hpra_package(client, payloads, app):
    p = payloads["MIR_INITIAL"]()
    sub = await wait_final(client, (await submit(client, submission(jurisdiction="IE", channel="HPRA", payload=p)))["submissionId"])
    assert sub["status"] == "ACKNOWLEDGED" and sub["eudamedReference"].startswith("HPRA-VIG-")
    eml = next(e for e in sub["evidence"] if e["name"].endswith(".eml"))
    content = app.state.runtime.evidence.get(eml["uri"])
    assert b"hpra-vigilance@example.org" in content and b"application/pdf" in content and b"application/xml" in content


async def test_mhra_more_gb_and_ni(client, payloads):
    p = payloads["MIR_INITIAL"]()
    p["incident"]["countryOfIncident"] = "GB"
    gb = await wait_final(client, (await submit(client, submission(jurisdiction="GB", channel="MHRA_MORE", payload=p)))["submissionId"])
    assert gb["status"] == "ACKNOWLEDGED" and gb["formVariant"] == "GB_7.2.1" and gb["ackCode"] == "WARNING"
    p2 = payloads["MIR_INITIAL"]()
    del p2["incident"]["countryOfIncident"]
    ni = await wait_final(client, (await submit(client, submission(jurisdiction="NI", channel="MHRA_MORE", correlation_id="CASE-NI", payload=p2)))["submissionId"])
    assert ni["channel"] == "MHRA_MORE" and ni["formVariant"] == "EU_7.3.1" and ni["status"] == "ACKNOWLEDGED"


async def test_masterdata_paging(client):
    page = (await client.post("/gateway/masterdata/pull", json={"entity": "DEVICE", "pageNumber": 1, "pageSize": 2})).json()
    assert page["pagination"]["totalElements"] == 7 and page["pagination"]["totalPages"] == 4
    assert len(page["items"]) == 2
    allp = (await client.post("/gateway/masterdata/pull", json={"entity": "DEVICE", "pageSize": 2, "allPages": True})).json()
    assert len(allp["items"]) == 7 and allp["pagesFetched"] == 4
    udis = {d["udiDi"] for d in allp["items"]}
    assert "05391234500017" in udis and "05391234500079" in udis


async def test_masterdata_criteria(client):
    resp = (await client.post("/gateway/masterdata/pull", json={"entity": "ACTOR", "criteria": {"actorCode": "IE-MF-000012345"}})).json()
    assert [a["actorCode"] for a in resp["items"]] == ["IE-MF-000012345"]
    resp = (await client.post("/gateway/masterdata/pull", json={"entity": "CERTIFICATE",
                                                                 "criteria": {"certificateNumber": {"operator": "CONTAINS", "value": "MDD"}}})).json()
    assert len(resp["items"]) == 1 and resp["items"][0]["status"] == "EXPIRED"


async def test_masterdata_pull_with_expired_token(client):
    await client.put("/sim/admin/faults", json={"expiredToken": True, "includePull": True, "remaining": 1})
    resp = await client.post("/gateway/masterdata/pull", json={"entity": "ACTOR"})
    assert resp.status_code == 401


async def test_backend_callback(client, payloads, monkeypatch):
    calls = []

    async def fake(rt, sub, transport=None):
        calls.append(callback.callback_body(sub))
        return {"url": "x", "result": "HTTP 204", "attempts": 1, "at": "now"}

    monkeypatch.setattr(callback, "notify_backend", fake)
    sub = await wait_final(client, (await submit(client, submission(payload=payloads["MIR_INITIAL"]())))["submissionId"])
    assert calls and calls[-1]["status"] == "ACKNOWLEDGED" and calls[-1]["ackCode"] == "SUCCESS"
    assert calls[-1]["eudamedReference"] == sub["eudamedReference"]
    assert all(e["sha256"] for e in calls[-1]["evidence"])


async def test_callback_body_posted_to_backend(app, payloads):
    import httpx

    received = []

    def handler(request: httpx.Request):
        received.append((request.url.path, request.content))
        return httpx.Response(204)

    rt = app.state.runtime
    rt.settings.backend_url = "http://backend:8000"
    result = await callback.notify_backend(rt, {"submissionId": "s1", "messageId": "m1", "reportType": "MIR_INITIAL", "jurisdiction": "EU", "channel": "EUDAMED", "status": "ACKNOWLEDGED", "evidence": []},
                                           transport=httpx.MockTransport(handler))
    assert received[0][0] == "/api/integration/eudamed/ack" and result["result"] == "HTTP 204"


async def test_ack_metric_recorded(client, payloads, monkeypatch):
    seen = []
    monkeypatch.setattr(telemetry, "record_ack", lambda code, channel: seen.append((code, channel)))
    await wait_final(client, (await submit(client, submission(payload=payloads["MIR_INITIAL"]())))["submissionId"])
    assert ("SUCCESS", "EUDAMED") in seen


async def test_admin_reset(client, payloads):
    await wait_final(client, (await submit(client, submission(payload=payloads["MIR_INITIAL"]())))["submissionId"])
    await client.post("/sim/admin/reset", params={"includeGateway": True})
    assert (await client.get("/sim/admin/inbox")).json()["total"] == 0
    assert (await client.get("/gateway/submissions")).json()["total"] == 0


async def test_unknown_submission_404(client):
    assert (await client.get("/gateway/submissions/does-not-exist")).status_code == 404


async def test_admin_disabled(tmp_path):
    import httpx

    app = create_app(Settings(data_dir=tmp_path, sim_admin_enabled=False))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        assert (await c.get("/sim/admin/faults")).status_code == 404
    await app.state.runtime.shutdown()


async def test_production_mode_has_no_simulator(tmp_path):
    import httpx

    app = create_app(Settings(data_dir=tmp_path, mode="PRODUCTION", as4_endpoint_url="https://ap.example.invalid/msh"))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        assert (await c.post("/sim/as4/msh", content=b"x")).status_code == 404
        assert (await c.get("/health")).json()["mode"] == "PRODUCTION"
    await app.state.runtime.shutdown()


def test_legacy_transition_extension_rule():
    """Art. 120(2) MDR - identical to the backend pre-check (backend/app/services/submissions.py)."""
    from datetime import date

    from app.certificates import legacy_transition_extension

    today = date(2026, 6, 1)
    base = {"status": "EXPIRED", "expiryDate": "2026-01-01"}
    assert legacy_transition_extension(base, today) is None
    assert legacy_transition_extension({**base, "transitionExtendedUntil": "2027-12-31"}, today) == "2027-12-31"
    assert legacy_transition_extension({**base, "transitionExtendedUntil": "2026-05-31"}, today) is None
    assert legacy_transition_extension({**base, "status": "WITHDRAWN", "transitionExtendedUntil": "2027-12-31"}, today) is None


async def test_precheck_warns_for_legacy_certificate_with_extension(client, payloads, monkeypatch):
    from datetime import date, timedelta

    from app.simulator import seed

    orig = seed.certificates

    def extended(today=None):
        certs = orig(today)
        for c in certs:
            if c["certificateNumber"] == "NB9901-MDD-2019-0042":
                c["transitionExtendedUntil"] = (date.today() + timedelta(days=365)).isoformat()
        return certs

    monkeypatch.setattr(seed, "certificates", extended)
    p = payloads["MIR_INITIAL"]()
    p["device"] = {"basicUdiDi": "B-UDI-IEMF-DVLICD-MDD", "udiDi": "05391234500079", "tradeName": "Dunvoral ICD",
                   "legacy": True, "certificateNumber": "NB9901-MDD-2019-0042"}
    resp = (await client.post("/gateway/precheck", json=submission(payload=p))).json()
    checks = {c["check"]: c for c in resp["checks"]}
    assert resp["passed"] is True and checks["CERTIFICATE_VALID"]["status"] == "WARNING"
    assert "Art. 120(2)" in checks["CERTIFICATE_VALID"]["message"]

async def test_mir_reference_follows_reporting_jurisdiction(client, payloads):
    p = payloads["MIR_INITIAL"]()
    inc = p.get("incident") or {}
    inc["countryOfIncident"] = "DE"
    p["incident"] = inc
    acc = await submit(client, submission(jurisdiction="IE", channel="EUDAMED", payload=p, correlation_id="CASE-IE-REF"))
    sub = await wait_final(client, acc["submissionId"])
    assert sub["status"] == "ACKNOWLEDGED", sub
    assert sub["eudamedReference"].startswith("MIR-IE-"), sub["eudamedReference"]