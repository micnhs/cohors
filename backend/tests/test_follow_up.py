"""Eval2 contract §3.5 (incomplete MIR approval with acknowledgement) and §3.6 (linked follow-up / final report chain)."""
from __future__ import annotations

from conftest import as_user, post_ack
from test_e2e import SERIOUS_SIGNAL

ACK_INCOMPLETE = {"acknowledgeIncomplete": True, "incompleteJustification": "Timely initial report, lot still being clarified"}


def _drafted_mir(client, ref: str, ra_user: str = "s.schmidt", **signal) -> tuple[str, dict]:
    sig = {**SERIOUS_SIGNAL, "externalRef": ref, **signal}
    case_id = client.post("/api/signals", json=sig, headers=as_user("dr.mueller")).json()["caseId"]
    client.post(f"/api/cases/{case_id}/medical-review", json={"action": "ACCEPT", "justification": "ok"}, headers=as_user("dr.fischer"))
    case = client.post(f"/api/cases/{case_id}/ra-review", json={"decision": "REPORTABLE", "reportType": "MIR_INITIAL",
                                                                 "jurisdictions": ["IE"], "channels": ["HPRA"],
                                                                 "justification": "Art. 87 MDR"}, headers=as_user(ra_user)).json()
    return case_id, case["reports"][0]


def _get(client, case_id: str, rid: str, user: str = "s.schmidt") -> dict:
    return client.get(f"/api/cases/{case_id}/reports/{rid}", headers=as_user(user)).json()


def _submit_and_ack(client, case_id: str, rid: str, reference: str, ok: bool = True) -> None:
    r = client.post(f"/api/cases/{case_id}/reports/{rid}/submit", json={}, headers=as_user("s.schmidt"))
    assert r.status_code == 200, r.text
    sid = list(client.gateway.submissions)[-1]
    body = client.gateway.ack_body(sid, ok=ok)
    if ok:
        body["eudamedReference"] = reference
    assert post_ack(client, body).status_code == 200


def _approve(client, case_id: str, rid: str, body: dict | None = None):
    return client.post(f"/api/cases/{case_id}/reports/{rid}/approve", json=body if body is not None else ACK_INCOMPLETE,
                       headers=as_user("dr.weber"))


def _follow_up(client, case_id: str, rid: str, report_type: str = "MIR_FOLLOWUP", reason: str | None = "New findings",
               user: str = "s.schmidt"):
    return client.post(f"/api/cases/{case_id}/reports/{rid}/follow-up", json={"reportType": report_type, "reason": reason},
                       headers=as_user(user))


def test_incomplete_mir_approval_requires_acknowledgement(client):
    # the reported lot is not in the master data: device.lotNumber stays null and is listed, never invented
    case_id, rep = _drafted_mir(client, "R3-INC-1", device={**SERIOUS_SIGNAL["device"], "lot": "AVTX-9999-999"})
    rid = rep["id"]
    assert rep["payload"]["device"]["lotNumber"] is None
    assert rep["completeness"]["complete"] is False
    lot = next(f for f in rep["completeness"]["missingFields"] if f["key"] == "device.lotNumber")
    assert lot["section"] == "device" and lot["label"] and lot["sectionTitle"]
    assert rep["incompleteAcknowledged"] is None

    r = _approve(client, case_id, rid, {})
    assert r.status_code == 422 and r.json()["code"] == "REPORT_INCOMPLETE_ACK_REQUIRED", r.text
    assert "device.lotNumber" in [f["key"] for f in r.json()["missingFields"]]
    r = _approve(client, case_id, rid, {"acknowledgeIncomplete": True, "incompleteJustification": "  "})
    assert r.status_code == 422 and r.json()["code"] == "JUSTIFICATION_REQUIRED", r.text

    r = _approve(client, case_id, rid)
    assert r.status_code == 200, r.text
    ack = r.json()["incompleteAcknowledged"]
    assert ack["by"] == "dr.weber" and ack["byName"] and ack["at"]
    assert ack["justification"] == ACK_INCOMPLETE["incompleteJustification"]
    audit = client.get(f"/api/cases/{case_id}/audit", headers=as_user("k.becker")).json()
    ev = next(e for e in audit if e["eventType"] == "REPORT_INCOMPLETE_ACKNOWLEDGED")
    assert ev["actor"] == "dr.weber" and "device.lotNumber" in ev["payload"]["missing_fields"]

    # a rejected submission reopens the report: approval and acknowledgement become void
    _submit_and_ack(client, case_id, rid, "", ok=False)
    rep = _get(client, case_id, rid)
    r = client.put(f"/api/cases/{case_id}/reports/{rid}", json={"sections": rep["sections"], "justification": "fix"},
                   headers=as_user("s.schmidt"))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "DRAFT" and r.json()["incompleteAcknowledged"] is None


def test_incomplete_mir_keeps_four_eyes_first(client):
    case_id, rep = _drafted_mir(client, "R3-INC-2", ra_user="j.keller", device={**SERIOUS_SIGNAL["device"], "lot": "AVTX-9999-998"})
    assert rep["completeness"]["complete"] is False
    r = client.post(f"/api/cases/{case_id}/reports/{rep['id']}/approve", json=ACK_INCOMPLETE, headers=as_user("j.keller"))
    assert r.status_code == 403, r.text


def test_follow_up_chain_until_final_report(client):
    case_id, initial = _drafted_mir(client, "R3-FU-1")
    iid = initial["id"]
    assert initial["sequence"] == 0 and initial["parentReportId"] is None and initial["initialReportId"] is None
    assert initial["followUpBlock"] == "PARENT_NOT_ACKNOWLEDGED" and initial["canCreateFollowUp"] is False
    assert _approve(client, case_id, iid).status_code == 200
    r = _follow_up(client, case_id, iid)
    assert r.status_code == 409 and r.json()["code"] == "FOLLOW_UP_NOT_ALLOWED", r.text
    assert r.json()["reasonCode"] == "PARENT_NOT_ACKNOWLEDGED"

    _submit_and_ack(client, case_id, iid, "MIR-IE-2026-000101")
    case = client.get(f"/api/cases/{case_id}", headers=as_user("s.schmidt")).json()
    assert case["status"] == "ACKNOWLEDGED"
    fu_deadlines = [d for d in case["deadlines"] if d["deadlineType"] == "FOLLOW_UP"]
    assert [(d["status"], d["reportId"]) for d in fu_deadlines] == [("OPEN", iid)]
    initial = _get(client, case_id, iid)
    assert initial["followUpBlock"] is None and initial["canCreateFollowUp"] is True
    assert initial["initialEudamedReference"] == "MIR-IE-2026-000101"
    medical = _get(client, case_id, iid, user="dr.mueller")
    assert medical["followUpBlock"] is None and medical["canCreateFollowUp"] is False

    assert _follow_up(client, case_id, iid, user="dr.mueller").status_code == 403
    r = _follow_up(client, case_id, iid, reason=" ")
    assert r.status_code == 422 and r.json()["code"] == "JUSTIFICATION_REQUIRED", r.text

    r = _follow_up(client, case_id, iid, reason="Explant analysis available")
    assert r.status_code == 201, r.text
    fu = r.json()
    assert (fu["type"], fu["status"], fu["sequence"]) == ("MIR_FOLLOWUP", "DRAFT", 1)
    assert fu["parentReportId"] == iid and fu["initialReportId"] == iid
    assert fu["followUpReason"] == "Explant analysis available"
    assert fu["payload"]["previousReference"] == "MIR-IE-2026-000101" and fu["payload"]["reportVersion"] == 2
    assert fu["initialEudamedReference"] == "MIR-IE-2026-000101"
    case = client.get(f"/api/cases/{case_id}", headers=as_user("s.schmidt")).json()
    assert case["status"] == "REPORT_DRAFTED"
    assert any(d["type"] == "REPORT_FOLLOW_UP" and d["action"] == "CREATE_FOLLOW_UP" and d["reportId"] == fu["id"]
               for d in case["reviewDecisions"])
    initial = _get(client, case_id, iid)
    assert initial["followUpReportIds"] == [fu["id"]] and initial["followUpBlock"] == "FOLLOW_UP_ALREADY_OPEN"
    r = _follow_up(client, case_id, iid)
    assert r.status_code == 409 and r.json()["code"] == "FOLLOW_UP_ALREADY_OPEN", r.text

    # ACK of the follow-up: the chain's FOLLOW_UP deadline is met and a new one starts; the case is acknowledged again
    assert _approve(client, case_id, fu["id"]).status_code == 200
    _submit_and_ack(client, case_id, fu["id"], "MIR-IE-2026-000102")
    case = client.get(f"/api/cases/{case_id}", headers=as_user("s.schmidt")).json()
    assert case["status"] == "ACKNOWLEDGED"
    fu_deadlines = sorted((d["status"], d["reportId"]) for d in case["deadlines"] if d["deadlineType"] == "FOLLOW_UP")
    assert fu_deadlines == sorted([("MET", iid), ("OPEN", fu["id"])])
    assert _get(client, case_id, iid)["followUpBlock"] == "NOT_LATEST_IN_CHAIN"
    r = _follow_up(client, case_id, iid)
    assert r.status_code == 409 and r.json()["reasonCode"] == "NOT_LATEST_IN_CHAIN", r.text

    r = _follow_up(client, case_id, fu["id"], report_type="MIR_FINAL", reason="Investigation concluded")
    assert r.status_code == 201, r.text
    final = r.json()
    assert final["sequence"] == 2 and final["parentReportId"] == fu["id"] and final["initialReportId"] == iid
    assert final["payload"]["previousReference"] == "MIR-IE-2026-000101" and final["payload"]["reportVersion"] == 3

    # the final report needs a concluded causality: UNDER_INVESTIGATION counts as missing
    sections = [{**s, "fields": [{**f, "value": "UNDER_INVESTIGATION"} if f["key"] == "investigation.causality" else f
                                 for f in s["fields"]]} for s in final["sections"]]
    r = client.put(f"/api/cases/{case_id}/reports/{final['id']}", json={"sections": sections, "justification": "pending"},
                   headers=as_user("s.schmidt"))
    assert r.status_code == 200, r.text
    assert r.json()["payload"]["reportVersion"] == 3
    assert "investigation.causality" in [f["key"] for f in r.json()["completeness"]["missingFields"]]
    assert _approve(client, case_id, final["id"], {}).status_code == 422

    assert _approve(client, case_id, final["id"]).status_code == 200
    _submit_and_ack(client, case_id, final["id"], "MIR-IE-2026-000103")
    case = client.get(f"/api/cases/{case_id}", headers=as_user("s.schmidt")).json()
    assert case["status"] == "CLOSED"
    assert not [d for d in case["deadlines"] if d["deadlineType"] == "FOLLOW_UP" and d["status"] == "OPEN"]
    assert _get(client, case_id, final["id"])["followUpBlock"] == "CASE_CLOSED"
    audit = client.get(f"/api/cases/{case_id}/audit", headers=as_user("k.becker")).json()
    drafted = [e for e in audit if e["eventType"] == "FOLLOW_UP_REPORT_DRAFTED"]
    assert [e["payload"]["sequence"] for e in drafted] == [1, 2]
    assert client.get("/api/audit/verify", headers=as_user("k.becker")).json()["verified"] is True
