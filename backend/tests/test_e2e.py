"""End-to-end: signal -> agents -> medical review -> RA review -> report -> four-eyes approval -> gateway -> ack -> closed."""
from __future__ import annotations

from conftest import as_user, post_ack

SERIOUS_SIGNAL = {
    "sourceType": "HOSPITAL", "jurisdiction": "IE", "country": "IE", "awarenessDate": "2026-11-18",
    "title": "Klappendislokation nach TAVI, Notfall-OP",
    "narrative": "Patient (78, m) developed severe aortic regurgitation due to valve migration 3 days after implantation of "
                 "AortaValve TX. Emergency surgical re-intervention required, ICU admission. Serious deterioration of health.",
    "device": {"tradeName": "AortaValve TX", "udiDi": "05391234500017", "lot": "AVTX-2025-047"},
    "patient": {"ageYears": 78, "sex": "M"}, "eventDate": "2026-11-15", "externalRef": "TEST-E2E-001",
}


def test_end_to_end_serious_incident(client):
    r = client.post("/api/signals", json=SERIOUS_SIGNAL, headers=as_user("dr.mueller"))
    assert r.status_code == 201, r.text
    sig = r.json()
    case_id = sig.get("caseId")
    assert case_id, sig

    case = client.get(f"/api/cases/{case_id}", headers=as_user("dr.mueller")).json()
    assert case["status"] == "MEDICAL_REVIEW", case["status"]
    assert case["criticalityProposal"], case
    assert case["deadlines"], "provisional deadline expected"

    # RA reviewer must not do medical review
    r = client.post(f"/api/cases/{case_id}/medical-review", json={"action": "ACCEPT", "justification": "x"},
                    headers=as_user("s.schmidt"))
    assert r.status_code == 403
    # RA review in wrong state -> 409
    r = client.post(f"/api/cases/{case_id}/ra-review", json={"decision": "REPORTABLE", "jurisdictions": ["IE"], "channels": ["HPRA"],
                                                             "justification": "x"}, headers=as_user("s.schmidt"))
    assert r.status_code == 409, r.text

    r = client.post(f"/api/cases/{case_id}/medical-review",
                    json={"action": "ACCEPT_WITH_CHANGES", "changes": {"harmSeverity": "SERIOUS_DETERIORATION"}, "reasonCode": "SEVERITY_WRONG",
                          "justification": "Bestätigt, Schweregrad präzisiert."}, headers=as_user("dr.mueller"))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "RA_REVIEW"

    # unknown report type is rejected up front instead of failing later at the gateway
    r = client.post(f"/api/cases/{case_id}/ra-review",
                    json={"decision": "REPORTABLE", "reportType": "MIR_X", "jurisdictions": ["IE"], "channels": ["HPRA"],
                          "justification": "x"}, headers=as_user("s.schmidt"))
    assert r.status_code == 422, r.text
    # legacy short form "MIR" is normalised to the gateway report type MIR_INITIAL
    r = client.post(f"/api/cases/{case_id}/ra-review",
                    json={"decision": "REPORTABLE", "reportType": "MIR", "jurisdictions": ["IE"], "channels": ["HPRA"],
                          "justification": "Schwerwiegendes Vorkommnis, Art. 87 MDR."}, headers=as_user("s.schmidt"))
    assert r.status_code == 200, r.text
    case = r.json()
    assert case["status"] == "REPORT_DRAFTED", case["status"]
    rep = case["reports"][0]
    assert rep["type"] == "MIR_INITIAL"
    rid = rep["id"]

    r = client.put(f"/api/cases/{case_id}/reports/{rid}", json={"sections": rep["sections"]}, headers=as_user("s.schmidt"))
    assert r.status_code == 200, r.text

    # four-eyes: author cannot approve; non-PRRC cannot approve
    r = client.post(f"/api/cases/{case_id}/reports/{rid}/approve", json={}, headers=as_user("dr.mueller"))
    assert r.status_code == 403
    r = client.post(f"/api/cases/{case_id}/reports/{rid}/approve", json={}, headers=as_user("j.keller"))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "APPROVED"

    r = client.post(f"/api/cases/{case_id}/reports/{rid}/submit", json={}, headers=as_user("s.schmidt"))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "SUBMITTED"
    sid = next(iter(client.gateway.submissions))

    r = post_ack(client, client.gateway.ack_body(sid))
    assert r.status_code == 200, r.text
    case = client.get(f"/api/cases/{case_id}", headers=as_user("k.becker")).json()
    assert case["reports"][0]["status"] == "ACKNOWLEDGED"
    pr = case["reports"][0]["submissions"][0]["processingReport"]
    assert pr == [{"entity": "MIR_INITIAL R-1", "status": "SUCCESS", "message": "Referenz MIR-IE-2026-000001"}], pr
    assert case["status"] in ("ACKNOWLEDGED", "FOLLOW_UP", "CLOSED"), case["status"]

    audit = client.get(f"/api/cases/{case_id}/audit", headers=as_user("k.becker")).json()
    types = [e["eventType"] for e in audit]
    assert "AGENT_RUN" in types and any("ACK" in t for t in types), types
    assert any("ab" * 32 in str(e) for e in audit), "evidence sha256 must be in audit trail"
    v = client.get("/api/audit/verify", headers=as_user("k.becker")).json()
    assert v["verified"] is True, v

    kpis = client.get("/api/dashboard/kpis", headers=as_user("admin")).json()
    assert kpis["submissionsTotal"] == 1


def test_failed_submission_back_to_draft(client):
    r = client.post("/api/signals", json={**SERIOUS_SIGNAL, "externalRef": "TEST-E2E-002"}, headers=as_user("dr.mueller"))
    case_id = r.json()["caseId"]
    client.post(f"/api/cases/{case_id}/medical-review", json={"action": "ACCEPT", "justification": "ok"}, headers=as_user("dr.fischer"))
    case = client.post(f"/api/cases/{case_id}/ra-review", json={"decision": "REPORTABLE", "reportType": "MIR_INITIAL",
                                                                 "jurisdictions": ["IE"], "channels": ["HPRA"], "justification": "x"},
                       headers=as_user("s.schmidt")).json()
    rid = case["reports"][0]["id"]
    assert client.post(f"/api/cases/{case_id}/reports/{rid}/approve", json={}, headers=as_user("dr.weber")).status_code == 200
    assert client.post(f"/api/cases/{case_id}/reports/{rid}/submit", json={}, headers=as_user("s.schmidt")).status_code == 200
    sid = next(iter(client.gateway.submissions))
    post_ack(client, client.gateway.ack_body(sid, ok=False))
    case = client.get(f"/api/cases/{case_id}", headers=as_user("s.schmidt")).json()
    assert case["status"] == "SUBMISSION_FAILED"
    rep = case["reports"][0]
    assert rep["status"] == "FAILED"
    r = client.put(f"/api/cases/{case_id}/reports/{rid}", json={"sections": rep["sections"]}, headers=as_user("s.schmidt"))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "DRAFT"


def test_unknown_ack_404(client):
    assert post_ack(client, {"submissionId": "nope", "status": "ACKNOWLEDGED"}).status_code == 404

def test_gateway_precheck_error_lists_failed_checks():
    import httpx
    import pytest
    from app.services import gateway

    body = {"error": "PRECHECK_FAILED", "message": "pre-submission check failed",
            "details": {"errors": ["CERTIFICATE_VALID NB9901-MDD-2019-0042: certificate EXPIRED"], "checks": []}}
    gateway.set_transport(httpx.MockTransport(lambda req: httpx.Response(422, json=body)))
    try:
        with pytest.raises(gateway.GatewayError) as exc:
            gateway.submit("MIR_INITIAL", "IE", "HPRA", {}, "c1")
    finally:
        gateway.set_transport(None)
    assert exc.value.status_code == 422
    assert "NB9901-MDD-2019-0042" in str(exc.value)


def test_async_signal_processing(client):
    """SIGNAL_PROCESSING=async: POST answers RECEIVED without a case; the pipeline runs as a background task."""
    from app.config import get_settings

    get_settings().signal_processing = "async"
    body = {**SERIOUS_SIGNAL, "externalRef": "TEST-E2E-ASYNC"}
    r = client.post("/api/signals", json=body, headers=as_user("dr.mueller"))
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "RECEIVED" and r.json()["caseId"] is None
    # TestClient executes background tasks before returning; the signal is processed now
    sig = client.get(f"/api/signals/{r.json()['id']}", headers=as_user("dr.mueller")).json()
    assert sig["status"] == "PROCESSED" and sig["caseId"], sig
    case = client.get(f"/api/cases/{sig['caseId']}", headers=as_user("dr.mueller")).json()
    assert case["status"] == "MEDICAL_REVIEW"


def test_unknown_source_type_is_rejected(client):
    r = client.post("/api/signals", json={**SERIOUS_SIGNAL, "sourceType": "INVALID", "externalRef": "TEST-E2E-SRC"},
                    headers=as_user("dr.mueller"))
    assert r.status_code == 422, r.text
    ok = client.post("/api/signals", json={**SERIOUS_SIGNAL, "sourceType": "hospital", "externalRef": "TEST-E2E-SRC2"},
                     headers=as_user("dr.mueller"))
    assert ok.status_code == 201 and ok.json()["sourceType"] == "HOSPITAL"
