"""TC-15 variant: an approved incomplete initial MIR without UDI-DI is sent in time (Art. 87(6) MDR); final reports stay strict."""
from __future__ import annotations

from conftest import as_user
from test_follow_up import ACK_INCOMPLETE, _approve, _drafted_mir, _follow_up, _get, _submit_and_ack

UNKNOWN_DEVICE = {"tradeName": None, "udiDi": None, "lot": None}
VAGUE = {"sourceType": "PATIENT", "title": "Revisionsoperation nach Sturz",
         "narrative": "Patient hotline: revision surgery after a fall, hospitalisation. Implant type and manufacturer data unknown."}


def _deadlines(client, case_id: str) -> list[dict]:
    return client.get(f"/api/cases/{case_id}", headers=as_user("s.schmidt")).json()["deadlines"]


def _unknown_device_mir(client, ref: str) -> tuple[str, dict]:
    case_id, rep = _drafted_mir(client, ref, device=UNKNOWN_DEVICE, **VAGUE)
    assert not rep["payload"]["device"].get("udiDi")
    assert rep["completeness"]["complete"] is False
    return case_id, rep


def test_incomplete_initial_mir_without_udi_di_is_sent_with_warning(client):
    case_id, rep = _unknown_device_mir(client, "TC15-NO-UDI")
    rid = rep["id"]
    reporting = [d for d in _deadlines(client, case_id) if d["reportId"] == rid or d["deadlineType"] != "FOLLOW_UP"]
    due_before = {(d["deadlineType"], d["jurisdiction"]): d["dueDate"] for d in reporting}
    assert _approve(client, case_id, rid).status_code == 200

    _submit_and_ack(client, case_id, rid, "MIR-IE-2026-000151")
    sent = client.gateway.submissions[list(client.gateway.submissions)[-1]]["request"]
    assert sent["reportType"] == "MIR_INITIAL"
    assert sent["payload"]["incompleteReport"]["acknowledged"] is True
    assert sent["payload"]["incompleteReport"]["missingFields"]

    rep = _get(client, case_id, rid)
    assert rep["status"] == "ACKNOWLEDGED", rep["status"]
    audit = client.get(f"/api/cases/{case_id}/audit", headers=as_user("k.becker")).json()
    pc = next(e for e in audit if e["eventType"] == "SUBMISSION_PRECHECK")["payload"]
    assert pc["ok"] is True and pc["incomplete_report"]["acknowledged"] is True
    dev = next(i for i in pc["items"] if i["entity"] == "DEVICE")
    assert dev["status"] == "WARNING" and "87(6)" in dev["message"]
    submitted = next(e for e in audit if e["eventType"] == "SUBMITTED")["payload"]
    assert submitted["incomplete_report"]["acknowledged"] is True and submitted["gateway_attempt"] == 1

    # the reporting deadline is met in time and its due date is unchanged
    after = {(d["deadlineType"], d["jurisdiction"]): d for d in _deadlines(client, case_id)}
    for key, due in due_before.items():
        assert after[key]["dueDate"] == due
    met = [d for k, d in after.items() if k in due_before and d["deadlineType"] != "FOLLOW_UP"]
    assert met and all(d["metAt"] for d in met), met


def test_final_mir_without_udi_di_stays_blocked(client):
    case_id, rep = _unknown_device_mir(client, "TC15-FINAL-NO-UDI")
    iid = rep["id"]
    assert _approve(client, case_id, iid).status_code == 200
    _submit_and_ack(client, case_id, iid, "MIR-IE-2026-000152")
    sent = len(client.gateway.submissions)

    r = _follow_up(client, case_id, iid, "MIR_FINAL", "Investigation closed")
    assert r.status_code in (200, 201), r.text
    final = r.json()
    assert final["type"] == "MIR_FINAL" and not final["payload"]["device"].get("udiDi")
    assert _approve(client, case_id, final["id"], ACK_INCOMPLETE).status_code == 200
    r = client.post(f"/api/cases/{case_id}/reports/{final['id']}/submit", json={}, headers=as_user("s.schmidt"))
    assert r.status_code == 422 and "UDI-DI" in r.text, r.text
    assert len(client.gateway.submissions) == sent
