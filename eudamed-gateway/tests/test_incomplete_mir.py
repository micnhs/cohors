"""Incomplete initial MIR without device identification (Art. 87(6) MDR): warning instead of a blocker; final reports stay strict."""

import pytest

from tests.conftest import wait_final

UNKNOWN_DEVICE = {"riskClass": "III", "tradeName": None}
SIGNAL = {"acknowledged": True, "missingFields": ["device.udiDi", "device.lotNumber"]}


def body(payloads, report_type="MIR_INITIAL", signal=True, device=None, **extra):
    p = payloads["MIR_INITIAL"]()
    p["device"] = dict(device or UNKNOWN_DEVICE)
    p.update(extra)
    if signal:
        p["incompleteReport"] = SIGNAL
    return {"reportType": report_type, "jurisdiction": "EU", "channel": "EUDAMED", "payload": p, "correlationId": "CASE-TC15"}


async def test_incomplete_initial_mir_sent_with_warning(client, payloads):
    resp = await client.post("/gateway/submissions", json=body(payloads))
    assert resp.status_code == 202, resp.text
    sub = await wait_final(client, resp.json()["submissionId"])
    assert sub["status"] == "ACKNOWLEDGED" and sub["ackCode"] == "WARNING", sub
    assert sub["eudamedReference"].startswith("MIR-IE-")
    assert sub["precheck"]["passed"] is True
    check = next(c for c in sub["precheck"]["checks"] if c["check"] == "DEVICE_IDENTIFIED")
    assert check["status"] == "WARNING" and "87(6)" in check["message"]
    assert any("DEVICE_IDENTIFIED" in w for w in sub["warnings"])
    assert sub["incompleteReport"] == {"missingFields": SIGNAL["missingFields"]}
    assert "incompleteReport" in sub["reportXml"] and "<pms:missingField>device.udiDi</pms:missingField>" in sub["reportXml"]
    codes = [m["code"] for m in sub["processingReport"]["entityReports"][0]["messages"]]
    assert "DEVICE_NOT_IDENTIFIED" in codes and "DEVICE_NOT_REGISTERED" not in codes


async def test_incomplete_followup_mir_accepted(client, payloads):
    resp = await client.post("/gateway/submissions", json=body(payloads, "MIR_FOLLOWUP", reportVersion=2))
    assert resp.status_code == 202, resp.text
    assert (await wait_final(client, resp.json()["submissionId"]))["ackCode"] == "WARNING"


async def test_missing_device_without_signal_stays_blocked(client, payloads):
    resp = await client.post("/gateway/submissions", json=body(payloads, signal=False))
    assert resp.status_code == 422 and resp.json()["error"] == "MAPPING_ERROR"


@pytest.mark.parametrize("report_type,mir_type", [("MIR_FINAL", None), ("MIR_INITIAL", "COMBINED_INITIAL_FINAL"),
                                                  ("MIR_FINAL", "FINAL_NON_REPORTABLE")])
async def test_final_report_without_udi_di_stays_blocked(client, payloads, report_type, mir_type):
    extra = {"mirReportType": mir_type} if mir_type else {}
    resp = await client.post("/gateway/submissions", json=body(payloads, report_type, **extra))
    assert resp.status_code == 422 and resp.json()["error"] == "MAPPING_ERROR", resp.text
    assert (await client.get("/sim/admin/inbox")).json()["total"] == 0


async def test_signal_does_not_hide_an_unregistered_udi_di(client, payloads):
    device = {"udiDi": "05399999999999", "tradeName": "Unknown implant", "riskClass": "III"}
    resp = await client.post("/gateway/submissions", json=body(payloads, device=device))
    assert resp.status_code == 422 and resp.json()["error"] == "PRECHECK_FAILED"
