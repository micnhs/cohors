"""M3a (contract docs/api-contract-eval2-mdr87.md 3.1-3.4): awareness basis, missing information items and information
requests, source reliability and the RA/PRRC awareness clarification incl. the NOT_REPORTABLE lock."""
from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

from conftest import as_user

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
sys.path.insert(0, str(SAMPLES))
import inject  # noqa: E402

MED, RA, PRRC, AUD = as_user("dr.mueller"), as_user("s.schmidt"), as_user("dr.weber"), as_user("k.becker")
NOT_REPORTABLE = {"decision": "NOT_REPORTABLE", "justification": "Kein meldepflichtiges Vorkommnis"}


def _case(client, sid: str, drop: tuple[str, ...] = (), **over) -> dict:
    """Inject sample ``sid`` (e.g. "S14"); ``drop`` removes signal keys, ``over`` overrides them."""
    samples = inject.load_samples()
    sig = inject.build_signal(next(v for k, v in samples.items() if k.split("-")[0] == sid), date.today())
    sig.update(over)
    for k in drop:
        sig.pop(k, None)
    r = client.post("/api/signals", json=sig, headers=MED)
    assert r.status_code == 201, r.text
    return client.get(f"/api/cases/{r.json()['caseId']}", headers=MED).json()


def _items(case: dict) -> dict[str, dict]:
    return {i["key"]: i for i in case["missingInformationItems"]}


def _due(case: dict) -> list[tuple]:
    return sorted((d["deadlineType"], d["dueDate"]) for d in case["deadlines"])


def _summary(client, case_id: str) -> dict:
    return next(s for s in client.get("/api/cases", headers=MED).json() if s["id"] == case_id)


def _events(client, case_id: str, event_type: str) -> list[dict]:
    a = client.get(f"/api/cases/{case_id}/audit", headers=AUD).json()
    return [e for e in (a["items"] if isinstance(a, dict) else a) if e["eventType"] == event_type]


def test_awareness_basis_and_manual_correction_history(client):
    c = _case(client, "S14")
    aw = c["awareness"]
    assert aw["basis"] == "SIGNAL_AWARENESS_DATE" and aw["basisNote"]["messageCode"] == "AWARENESS_BASIS_SIGNAL_DATE"
    assert aw["determinedBy"] == "signal_intake" and aw["receivedAt"] and aw["history"] == []
    received = _case(client, "S07", drop=("awarenessDate",))["awareness"]  # S14 again would be linked as duplicate
    assert received["basis"] == "SIGNAL_RECEIPT" and received["basisNote"]["messageCode"] == "AWARENESS_BASIS_RECEIPT"

    earlier = (date.fromisoformat(aw["awarenessDate"][:10]) - timedelta(days=1)).isoformat()
    r = client.patch(f"/api/cases/{c['id']}/fields", headers=MED,
                     json={"changes": {"awarenessDate": earlier}, "justification": "Erstkenntnis laut Telefonnotiz",
                           "reasonCode": "NEW_INFORMATION", "confirmDeadlineChange": True})
    assert r.status_code == 200, r.text
    aw2 = client.get(f"/api/cases/{c['id']}", headers=MED).json()["awareness"]
    assert aw2["basis"] == "MANUAL_CORRECTION" and aw2["determinedBy"] == "dr.mueller" and aw2["determinedByName"]
    assert aw2["awarenessDate"][:10] == earlier and aw2["determinedAt"]
    assert aw2["basisNote"]["messageCode"] == "AWARENESS_BASIS_MANUAL_CORRECTION"
    assert [(h["basis"], h["determinedBy"], h["awarenessDate"][:10]) for h in aw2["history"]] == [
        ("SIGNAL_AWARENESS_DATE", "signal_intake", aw["awarenessDate"][:10])]


def test_missing_items_rules_ai_keys_and_lab_test_without_patient_context(client):
    c = _case(client, "S14")
    items = _items(c)
    # sex "U" and the server-generated pseudonym do not identify a patient; "Patientenalter" stays a separate AI item
    assert set(items) == {"PATIENT_IDENTIFIER", "LOT_NUMBER", "EVENT_DATE", "IMPLANT_DATE", "PATIENT_OUTCOME", "AI_1"}
    assert {i["status"] for i in items.values()} == {"OPEN"} and c["informationStatus"] == "OPEN"
    assert (items["AI_1"]["source"], items["AI_1"]["group"], items["AI_1"]["label"]) == ("AI", "CLINICAL", "Patientenalter")
    assert (items["LOT_NUMBER"]["source"], items["LOT_NUMBER"]["group"], items["LOT_NUMBER"]["label"]) == ("RULE", "DEVICE", None)
    assert c["informationRequests"] == [] and _summary(client, c["id"])["informationStatus"] == "OPEN"
    # own quality test: patient/clinical keys do not apply
    assert [i["key"] for i in _case(client, "S04a")["missingInformationItems"]] == ["EVENT_DATE"]


def test_request_info_and_fulfilment_keep_the_deadline(client):
    c = _case(client, "S14")
    cid, due = c["id"], _due(c)
    url = f"/api/cases/{cid}/medical-review"
    r = client.post(url, headers=MED, json={"action": "REQUEST_INFO", "justification": "Angaben fehlen",
                                            "requestedItems": ["LOT_NUMBER", "FOO"]})
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR", r.text
    assert r.json()["field"] == "requestedItems" and r.json()["unknownKeys"] == ["FOO"]
    r = client.post(url, headers=MED, json={"action": "REQUEST_INFO", "justification": "Charge und Patientenalter fehlen",
                                            "requestedItems": ["lot_number", "AI_1"], "recipient": "Beispielklinik Galway (fiktiv)"})
    assert r.status_code == 200, r.text
    c = r.json()
    items, req = _items(c), c["informationRequests"][-1]
    assert c["status"] == "INFO_REQUESTED" and c["informationStatus"] == "REQUESTED" and _due(c) == due
    assert (req["items"], req["recipient"], req["requestedBy"], req["note"]) == (
        ["LOT_NUMBER", "AI_1"], "Beispielklinik Galway (fiktiv)", "dr.mueller", "Charge und Patientenalter fehlen")
    assert items["LOT_NUMBER"]["status"] == items["AI_1"]["status"] == "REQUESTED" and items["EVENT_DATE"]["status"] == "OPEN"
    assert items["LOT_NUMBER"]["requestId"] == req["id"] and items["LOT_NUMBER"]["requestedAt"]
    rd = next(d for d in c["reviewDecisions"] if d["action"] == "REQUEST_INFO")
    assert rd["requestedItems"] == ["LOT_NUMBER", "AI_1"] and rd["recipient"] == "Beispielklinik Galway (fiktiv)"

    docs = f"/api/cases/{cid}/documents"
    files = {"file": ("antwort.txt", "Antwort der Klinik: Charge und Alter siehe Anlage.".encode(), "text/plain")}
    r = client.post(docs, files=files, headers=MED, data={"justification": "Antwort Klinik", "fulfillsItems": "LOT_NUMBER,BAR"})
    assert r.status_code == 422 and r.json()["field"] == "fulfillsItems" and r.json()["unknownKeys"] == ["BAR"], r.text
    r = client.post(docs, files=files, headers=MED, data={"justification": "Antwort Klinik", "fulfillsItems": "lot_number, AI_1"})
    assert r.status_code == 201, r.text
    c = r.json()["case"]
    items = _items(c)
    assert c["status"] == "MEDICAL_REVIEW" and _due(c) == due
    assert items["LOT_NUMBER"]["status"] == items["AI_1"]["status"] == "RECEIVED" and items["AI_1"]["receivedAt"]
    assert items["AI_1"]["label"] == "Patientenalter" and c["informationStatus"] == "OPEN"


def test_source_reliability_baseline_and_vague_source(client):
    lab = _case(client, "S04a")
    sa = lab["sourceAssessment"]
    assert (sa["reliability"], sa["sourceType"], sa["origin"]) == ("CONFIRMED", "QUALITY_TEST", "RULE")
    first = lab["narrative"].split(". ")[0].strip()
    assert any(first[:60] in f for f in sa["documentedFacts"])  # own documented test: the finding is a fact
    assert lab["awarenessClarification"]["status"] == "NOT_REQUIRED"

    lay = _case(client, "S07")  # patient report that names the product
    assert lay["sourceAssessment"]["reliability"] == "UNVERIFIED" and lay["awarenessClarification"]["status"] == "NOT_REQUIRED"

    vague = _case(client, "S08")  # social media post, device only inferred from a generic keyword
    cl = vague["awarenessClarification"]
    assert vague["sourceAssessment"]["reliability"] == "VAGUE" and cl["required"] and cl["status"] == "PENDING"
    assert [m["messageCode"] for m in cl["reasons"]] == ["AWARENESS_CLARIFICATION_VAGUE_SOURCE"]
    assert cl["reasons"][0]["messageParams"] == {"sourceType": "SOCIAL_MEDIA"}
    assert vague["canResolveAwarenessClarification"] is False
    assert client.get(f"/api/cases/{vague['id']}", headers=RA).json()["canResolveAwarenessClarification"] is True
    assert _summary(client, vague["id"])["awarenessClarificationPending"] is True
    assert _summary(client, lay["id"])["awarenessClarificationPending"] is False


def test_clarification_lock_on_not_reportable(client):
    c = _case(client, "S08")
    cid, due = c["id"], _due(c)
    r = client.post(f"/api/cases/{cid}/medical-review", json={"action": "ACCEPT", "justification": "geprüft"}, headers=MED)
    assert r.status_code == 200 and r.json()["status"] == "RA_REVIEW", r.text
    ra, url = f"/api/cases/{cid}/ra-review", f"/api/cases/{cid}/awareness-clarification"

    r = client.post(ra, json=NOT_REPORTABLE, headers=RA)
    assert r.status_code == 422 and r.json()["code"] == "AWARENESS_CLARIFICATION_REQUIRED", r.text
    assert [m["messageCode"] for m in r.json()["reasons"]] == ["AWARENESS_CLARIFICATION_VAGUE_SOURCE"]

    def _err(body: dict, headers: dict) -> tuple[int, str]:
        res = client.post(url, json=body, headers=headers)
        return res.status_code, res.json().get("code")

    assert _err({"outcome": "NOT_AWARE", "justification": "x"}, MED) == (403, "ROLE_REQUIRED")
    assert _err({"outcome": "NOT_AWARE", "justification": " "}, RA) == (422, "JUSTIFICATION_REQUIRED")
    r = client.post(url, json={"outcome": "MAYBE", "justification": "x"}, headers=RA)  # schema validation (FastAPI body)
    assert r.status_code == 422 and isinstance(r.json()["detail"], list), r.text
    r = client.post(url, json={"outcome": "IN_DOUBT", "justification": "Beitrag nicht eindeutig zuordenbar"}, headers=RA)
    assert r.status_code == 200, r.text
    cl = r.json()["awarenessClarification"]
    assert (cl["status"], cl["outcome"], cl["decidedBy"], cl["required"]) == ("RESOLVED", "IN_DOUBT", "s.schmidt", True)
    assert r.json()["status"] == "RA_REVIEW" and _due(r.json()) == due  # no status or deadline change
    assert _summary(client, cid)["awarenessClarificationPending"] is False
    r = client.post(ra, json=NOT_REPORTABLE, headers=RA)
    assert r.status_code == 422 and r.json()["code"] == "AWARENESS_IN_DOUBT_REPORT_REQUIRED", r.text
    assert r.json()["hint"]["messageCode"] == "AWARENESS_IN_DOUBT_HINT"

    # repeatable: the PRRC revises the outcome; the history keeps both decisions
    r = client.post(url, json={"outcome": "NOT_AWARE", "justification": "Kein konkreter Produktbezug"}, headers=PRRC)
    assert r.status_code == 200, r.text
    cl = r.json()["awarenessClarification"]
    assert cl["outcome"] == "NOT_AWARE" and [h["outcome"] for h in cl["history"]] == ["IN_DOUBT", "NOT_AWARE"]
    rd = [d for d in r.json()["reviewDecisions"] if d["type"] == "AWARENESS_CLARIFICATION"]
    assert [(d["action"], d["user"], d["role"]) for d in rd] == [("IN_DOUBT", "s.schmidt", "RAReviewer"),
                                                                ("NOT_AWARE", "dr.weber", "PRRC")]
    ev = _events(client, cid, "AWARENESS_CLARIFICATION_DECIDED")
    assert [e["payload"]["previous_outcome"] for e in ev] == [None, "IN_DOUBT"]
    assert all(e["payload"]["deadlines_changed"] is False for e in ev)

    r = client.post(ra, json=NOT_REPORTABLE, headers=RA)
    assert r.status_code == 200 and r.json()["status"] == "CLOSED_NOT_REPORTABLE", r.text
    r = client.post(url, json={"outcome": "AWARE", "justification": "neue Information"}, headers=RA)
    assert r.status_code == 409 and r.json()["code"] == "INVALID_STATUS_FOR_CLARIFICATION"
