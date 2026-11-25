"""Contradictory UDI-DI/lot (Fabric/ontology review, mapping gap "Konflikt UDI versus Charge"): no silent wrong product
assignment. The case goes to the fail-safe (AI_FAILED, provisional deadline keeps running) until a reviewer corrects
UDI-DI/lot; the reviewer-confirmed master data are authoritative on the re-run."""
from __future__ import annotations

import copy
from types import SimpleNamespace

from sqlalchemy import select

from conftest import as_user
from test_e2e import SERIOUS_SIGNAL

MED, AUD = as_user("dr.mueller"), as_user("k.becker")
HIP_UDI, HIP_LOT, KNEE_LOT = "05391234500031", "GLVR-2025-015", "LRV-2025-014"
CONFLICT_SIGNAL = {
    **SERIOUS_SIGNAL, "title": "Revision nach Implantatlockerung", "eventDate": "2026-11-10",
    "narrative": "Patientin (71) mit aseptischer Lockerung und starken Schmerzen acht Monate nach der Implantation. "
                 "Revisionsoperation erforderlich, stationäre Aufnahme.",
    "device": {"udiDi": HIP_UDI, "lot": KNEE_LOT}, "patient": {"ageYears": 71, "sex": "F"},
}


def _inject(client, ref: str) -> dict:
    r = client.post("/api/signals", json={**CONFLICT_SIGNAL, "externalRef": ref}, headers=MED)
    assert r.status_code == 201, r.text
    return client.get(f"/api/cases/{r.json()['caseId']}", headers=MED).json()


def _events(client, cid: str, event_type: str) -> list[dict]:
    a = client.get(f"/api/cases/{cid}/audit", headers=AUD).json()
    return [e for e in (a["items"] if isinstance(a, dict) else a) if e["eventType"] == event_type]


def _rerun(client, cid: str, **body) -> dict:
    r = client.post(f"/api/cases/{cid}/rerun-ai", json={"justification": "Produktzuordnung geprüft", **body}, headers=MED)
    assert r.status_code == 202, r.text
    return client.get(f"/api/cases/{cid}", headers=MED).json()


def _correct(client, cid: str, changes: dict) -> None:
    r = client.patch(f"/api/cases/{cid}/fields", json={"changes": changes, "justification": "Laut Implantatpass",
                                                        "reasonCode": "EXTRACTION_WRONG"}, headers=MED)
    assert r.status_code == 200, r.text


def test_device_conflict_detection_and_counterexamples(db):
    from app.agents.tools import DbAgentTools
    from app.models import DeviceMaster

    t = DbAgentTools(db)
    # counterexamples: consistent UDI-DI + lot; unknown identifiers are no candidates
    assert t.device_conflict(HIP_UDI, HIP_LOT) is None
    assert t.lookup_device("", HIP_UDI, HIP_LOT)["trade_name"] == "Gelvaro Pro"
    assert t.device_conflict("00000000000000", KNEE_LOT) is None
    assert t.device_conflict(HIP_UDI, "XX-0000-000") is None
    # UDI-DI of one product, lot of another product -> no automatic assignment (formerly: the lot silently won)
    c = t.device_conflict(HIP_UDI, KNEE_LOT)
    assert c["type"] == "UDI_LOT_MISMATCH"
    assert {(x["by"], x["trade_name"]) for x in c["candidates"]} == {("lot_number", "Lorvinta"), ("udi_di", "Gelvaro Pro")}
    d = t.lookup_device("Gelvaro Pro", HIP_UDI, KNEE_LOT)
    assert d["device_id"] is None and d["matched_by"] == "conflict" and d["device_family"] is None
    # MDD legacy ICD vs. MDR ICD lot: different products of the same family -> only the family stays known
    d = t.lookup_device("", "05391234500079", "DVL-2504-012")
    assert d["device_id"] is None and d["device_family"] == "ICD" and d["conflict"]["type"] == "UDI_LOT_MISMATCH"
    # already assigned device vs. an extracted lot of another product (Foundry: LLM value overrides the tool result)
    hip = db.scalar(select(DeviceMaster).where(DeviceMaster.udi_di == HIP_UDI))
    c = t.device_conflict(None, KNEE_LOT, hip.device_id)
    assert c["type"] == "DEVICE_MISMATCH" and {x["by"] for x in c["candidates"]} == {"lot_number", "assigned"}


def test_device_guard_unassigns_without_mutating_the_agent_output(db):
    from app.agents.tools import DbAgentTools
    from app.services.pipeline import _device_guard

    t = DbAgentTools(db)
    hip = t.lookup_device("", HIP_UDI, None)
    intake = {"device": hip, "extracted": {"udi_di": None, "lot_number": KNEE_LOT, "device_trade_name": "Gelvaro Pro",
                                          "device_family": "Hip", "event_date": "2026-11-10"}}
    before = copy.deepcopy(intake)
    sig = SimpleNamespace(device_id=hip["device_id"], lot_id=None, extracted_fields=intake["extracted"])
    new, conflict = _device_guard(db, sig, intake)
    assert intake == before, "the persisted agent output must stay unchanged"
    assert conflict and conflict["type"] == "DEVICE_MISMATCH"
    assert new["device"]["device_id"] is None and new["device"]["matched_by"] == "conflict"
    assert new["extracted"]["lot_number"] is None and new["extracted"]["event_date"] == "2026-11-10"
    assert sig.device_id is None and sig.lot_id is None
    # counterexample: a consistent assignment passes unchanged
    ok = {"device": t.lookup_device("", HIP_UDI, HIP_LOT), "extracted": {"udi_di": HIP_UDI, "lot_number": HIP_LOT}}
    assert _device_guard(db, SimpleNamespace(device_id=None, lot_id=None, extracted_fields=None), ok) == (ok, None)


def test_udi_lot_conflict_is_fail_safe_without_device_assignment(client):
    case = _inject(client, "UDI-CONFLICT-1")
    cid = case["id"]
    assert (case["status"], case["failsafeReason"]) == ("AI_FAILED", "DEVICE_CONFLICT")
    assert "device_assignment" in case["failedAgents"] and case["manualAssessmentRequired"]
    assert case["deviceName"] is None and case["udiDi"] is None and case["lot"] is None
    assert case["caseFields"]["udiDi"]["value"] is None and case["caseFields"]["lotNumber"]["value"] is None
    assert case["signals"][0]["deviceUdiDi"] is None and case["signals"][0]["lot"] is None
    assert case["deadlines"], "the provisional fail-safe deadline keeps running"
    rationale = case["criticalityProposal"]["rationale"]
    assert "Lorvinta" in rationale and "Gelvaro Pro" in rationale and KNEE_LOT in rationale and HIP_UDI in rationale
    step = next(s for s in case["processSteps"] if s["key"] == "EXTRACTION")
    assert step["status"] == "error" and "UDI-DI/Lot" in step["detail"] and "UDI-DI/lot" in step["detailEn"]
    assert "udi-di/lot" in (case["rerunAiHint"] or "").lower()
    assert "Produktzuordnung" in case["medicalAssessment"]["summary"]
    ev = _events(client, cid, "DEVICE_ASSIGNMENT_CONFLICT")
    assert len(ev) == 1 and ev[0]["payload"]["resolution"] == "FAILSAFE"
    assert {c["by"] for c in ev[0]["payload"]["candidates"]} == {"lot_number", "udi_di"}
    assert _events(client, cid, "FAILSAFE_ACTIVATED")[-1]["payload"]["device_conflict"]["type"] == "UDI_LOT_MISMATCH"
    # a re-run without a correction (full or partial) never assigns a product silently
    for body in ({}, {"fromStep": "MEDICAL"}):
        case = _rerun(client, cid, **body)
        assert (case["status"], case["failsafeReason"], case["deviceName"]) == ("AI_FAILED", "DEVICE_CONFLICT", None), body


def test_lot_correction_resolves_the_conflict(client):
    cid = _inject(client, "UDI-CONFLICT-2")["id"]
    _correct(client, cid, {"lotNumber": HIP_LOT})
    case = _rerun(client, cid)
    assert (case["status"], case["aiStatus"], case["failsafeReason"]) == ("MEDICAL_REVIEW", "COMPLETED", None)
    assert (case["deviceName"], case["udiDi"], case["lot"]) == ("Gelvaro Pro", HIP_UDI, HIP_LOT)


def test_udi_correction_is_authoritative_and_drops_the_contradicting_lot(client):
    cid = _inject(client, "UDI-CONFLICT-3")["id"]
    _correct(client, cid, {"udiDi": HIP_UDI})
    case = _rerun(client, cid)
    assert (case["status"], case["failsafeReason"]) == ("MEDICAL_REVIEW", None)
    assert case["deviceName"] == "Gelvaro Pro" and case["lot"] is None
    assert case["caseFields"]["lotNumber"]["value"] is None and case["signals"][0]["lot"] is None
    ev = _events(client, cid, "DEVICE_ASSIGNMENT_CONFLICT")
    assert [e["payload"]["resolution"] for e in ev] == ["FAILSAFE", "MANUAL_CORRECTION"]
    assert ev[-1]["payload"]["dropped"] == {"lot_number": KNEE_LOT}
