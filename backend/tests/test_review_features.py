"""Review support: fail-safe (AI_FAILED, rerun, manual assessment), field corrections, original documents, case links,
knowledge search, process stepper and report PDFs."""
from __future__ import annotations

import hashlib

from conftest import as_user
from test_e2e import SERIOUS_SIGNAL

MED, RA, PRRC, AUD = as_user("dr.mueller"), as_user("s.schmidt"), as_user("j.keller"), as_user("k.becker")


def _inject(client, **over) -> tuple[dict, dict]:
    body = {**SERIOUS_SIGNAL, **over}
    r = client.post("/api/signals", json=body, headers=MED)
    assert r.status_code == 201, r.text
    sig = r.json()
    return sig, client.get(f"/api/cases/{sig['caseId']}", headers=MED).json()


def _audit(client, case_id) -> list[dict]:
    a = client.get(f"/api/cases/{case_id}/audit", headers=AUD).json()
    return a["items"] if isinstance(a, dict) else a


def _fail_agent(monkeypatch):
    from app.agents import mock

    def boom(*a, **k):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(mock.MockProvider, "medical", boom)


def test_failsafe_ai_failed_then_rerun_and_manual_assessment(client, monkeypatch):
    _fail_agent(monkeypatch)
    _, case = _inject(client, externalRef="FS-1")
    cid = case["id"]
    assert case["status"] == "AI_FAILED" and case["aiStatus"] == "FAILED" and case["canRerunAi"]
    assert case["deadlines"], "conservative provisional deadline even without AI"
    # no empty review: medical review is not possible from AI_FAILED
    r = client.post(f"/api/cases/{cid}/medical-review", json={"action": "ACCEPT", "justification": "x"}, headers=MED)
    assert r.status_code == 409 and r.json().get("detailDe")
    # rerun requires justification and repairs the case once the agent works again
    assert client.post(f"/api/cases/{cid}/rerun-ai", json={}, headers=MED).status_code == 422
    monkeypatch.undo()
    r = client.post(f"/api/cases/{cid}/rerun-ai", json={"justification": "Modell wieder verfügbar"}, headers=MED)
    assert r.status_code == 202, r.text
    case = client.get(f"/api/cases/{cid}", headers=MED).json()
    assert case["status"] == "MEDICAL_REVIEW" and case["aiStatus"] == "COMPLETED" and case["medicalAssessment"]
    assert {"AI_RERUN_REQUESTED"} <= {e["eventType"] for e in _audit(client, cid)}

    # manual assessment path
    _fail_agent(monkeypatch)
    _, c2 = _inject(client, externalRef="FS-2", eventDate="2026-11-12", patient={"ageYears": 66, "sex": "F"})
    r = client.post(f"/api/cases/{c2['id']}/manual-assessment", json={"justification": "Bewertung ohne KI"}, headers=MED)
    assert r.status_code == 200 and r.json()["status"] == "MEDICAL_REVIEW"
    r = client.post(f"/api/cases/{c2['id']}/medical-review", json={"action": "ACCEPT", "justification": "ok"}, headers=MED)
    assert r.status_code == 422 and "Kritikalitätskategorie" in r.json()["detailDe"]


def test_case_field_correction_validation_and_ledger(client):
    _, case = _inject(client, externalRef="CF-1")
    cid = case["id"]
    assert case["caseFields"]["lotNumber"]["origin"] in ("SUBMITTED", "AI") and case["canEditFields"]
    url = f"/api/cases/{cid}/fields"
    # Auditor/PRRC-only users cannot edit; justification mandatory
    assert client.patch(url, json={"changes": {"patientAge": 79}, "justification": "x"}, headers=AUD).status_code == 403
    assert client.patch(url, json={"changes": {"patientAge": 79}}, headers=MED).status_code == 422
    # lot must belong to the device
    r = client.patch(url, json={"changes": {"lotNumber": "JLD-2025-139"}, "justification": "Arztbrief", "reasonCode": "EXTRACTION_WRONG"}, headers=MED)
    assert r.status_code == 422 and r.json().get("detailDe"), r.text
    lots = client.get("/api/master/lots?udiDi=05391234500024", headers=MED).json()
    assert any(x["lotNumber"] == "JLD-2025-139" for x in lots)
    # consistent product + lot change, rerun recommended
    r = client.patch(url, json={"changes": {"udiDi": "05391234500024", "lotNumber": "JLD-2025-139", "patientAge": 79},
                                "justification": "Laut Originaldokument Jelmoran DES", "reasonCode": "EXTRACTION_WRONG"}, headers=MED)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["rerunRecommended"] and out["caseFields"]["lotNumber"]["origin"] == "MANUAL"
    assert out["caseFields"]["lotNumber"]["value"] == "JLD-2025-139" and out["caseFields"]["deviceName"]["value"]
    ev = [e for e in _audit(client, cid) if e["eventType"] == "CASE_FIELDS_CORRECTED"]
    assert ev and ev[-1]["justification"] == "Laut Originaldokument Jelmoran DES"
    # awareness date change that moves the deadline needs explicit confirmation
    r = client.patch(url, json={"changes": {"awarenessDate": "2026-11-10"}, "justification": "Erstkenntnis früher", "reasonCode": "NEW_INFORMATION"}, headers=MED)
    assert r.status_code == 409 and r.json()["code"] == "DEADLINE_CHANGE_CONFIRMATION_REQUIRED"
    assert r.json()["deadlineImpact"]["shortened"] is True
    r = client.patch(url, json={"changes": {"awarenessDate": "2026-11-10"}, "justification": "Erstkenntnis früher",
                                "reasonCode": "NEW_INFORMATION", "confirmDeadlineChange": True}, headers=MED)
    assert r.status_code == 200, r.text
    assert "DEADLINE_RECALCULATED" in {e["eventType"] for e in _audit(client, cid)}


def test_source_view_for_json_inject_and_roles(client):
    sig, case = _inject(client, externalRef="SRC-1")
    assert client.get(f"/api/signals/{sig['id']}/source", headers=AUD).status_code == 403
    src = client.get(f"/api/signals/{sig['id']}/source", headers=RA).json()
    assert src["hasDocument"] is False and src["rawSignal"] and src["extractedText"]
    r = client.get(f"/api/signals/{sig['id']}/document", headers=RA)
    assert r.status_code == 404
    ev = [e for e in _audit(client, case["id"]) if e["eventType"] == "DOCUMENT_VIEWED"]
    assert ev and ev[-1]["actor"] == "s.schmidt"


def test_links_duplicate_counting_and_removal(client):
    _, a = _inject(client, externalRef="LNK-A")
    _, b = _inject(client, externalRef="LNK-B", eventDate="2026-11-13", patient={"ageYears": 70, "sex": "F"})
    url = f"/api/cases/{b['id']}/links"
    assert client.post(url, json={"targetType": "CASE", "targetId": a["reference"], "linkType": "DUPLICATE_OF"},
                       headers=MED).status_code == 422
    r = client.post(url, json={"targetType": "CASE", "targetId": a["reference"], "linkType": "DUPLICATE_OF",
                               "justification": "Gleicher Patient, gleiches Ereignis"}, headers=MED)
    assert r.status_code == 201, r.text
    link = r.json()
    assert link["targetCaseId"] == a["id"] and link["status"] == "ACTIVE"
    assert client.get(f"/api/cases/{b['id']}", headers=MED).json()["countedInStatistics"] is False
    # circular duplicate rejected
    r = client.post(f"/api/cases/{a['id']}/links", json={"targetType": "CASE", "targetId": b["id"], "linkType": "DUPLICATE_OF",
                                                         "justification": "x"}, headers=MED)
    assert r.status_code in (409, 422)
    r = client.post(f"{url}/{link['id']}/remove", json={"justification": "Doch anderer Patient"}, headers=MED)
    assert r.status_code == 200 and r.json()["status"] == "REMOVED"
    assert client.get(f"/api/cases/{b['id']}", headers=MED).json()["countedInStatistics"] is True
    types = [e["eventType"] for e in _audit(client, b["id"])]
    assert "LINK_ADDED" in types and "LINK_REMOVED" in types


def test_knowledge_search_and_pii_masking(client):
    _inject(client, externalRef="KB-1")
    r = client.get("/api/knowledge/search", params={"q": "valve migration"}, headers=MED)
    assert r.status_code == 200
    res = r.json()
    assert res["items"] and any(i["kind"] == "SIGNAL" for i in res["items"])
    kb = client.get("/api/knowledge/search", params={"q": "thrombosis", "kinds": "KB"}, headers=MED).json()
    assert kb["items"] and all(i["kind"] == "KB" for i in kb["items"])
    first = kb["items"][0]
    assert client.get(f"/api/knowledge/items/KB/{first['id']}", headers=MED).status_code == 200
    aud = client.get("/api/knowledge/search", params={"q": "valve migration", "kinds": "SIGNAL"}, headers=AUD).json()
    assert aud["items"] and all("78" not in (i.get("snippet") or "") for i in aud["items"])


def test_process_steps_not_reportable_branch(client):
    _, case = _inject(client, externalRef="PS-1")
    cid = case["id"]
    keys = [s["key"] for s in case["processSteps"]]
    assert keys[0] == "SIGNAL_RECEIVED" and keys[-1] == "ACK_CLOSED" and len(keys) == 10
    assert {s["key"]: s["status"] for s in case["processSteps"]}["MEDICAL_REVIEW"] == "active"
    client.post(f"/api/cases/{cid}/medical-review", json={"action": "ACCEPT", "justification": "ok"}, headers=MED)
    r = client.post(f"/api/cases/{cid}/ra-review", json={"decision": "NOT_REPORTABLE", "justification": "Kein Vorkommnis"},
                    headers=RA)
    assert r.status_code == 422 and "Korrekturgrund" in r.text  # overriding the AI reportability needs a reason code
    r = client.post(f"/api/cases/{cid}/ra-review", json={"decision": "NOT_REPORTABLE", "justification": "Kein Vorkommnis",
                                                         "reasonCode": "REPORTABILITY_WRONG"}, headers=RA)
    assert r.status_code == 200, r.text
    steps = {s["key"]: s["status"] for s in r.json()["processSteps"]}
    assert steps["RA_REVIEW"] == "done" and steps["SUBMISSION"] == "skipped"


def test_report_pdf_with_watermark_and_audit(client):
    _, case = _inject(client, externalRef="PDF-1")
    cid = case["id"]
    client.post(f"/api/cases/{cid}/medical-review", json={"action": "ACCEPT", "justification": "ok"}, headers=MED)
    r = client.post(f"/api/cases/{cid}/ra-review", json={"decision": "REPORTABLE", "reportType": "MIR_INITIAL",
                                                         "jurisdictions": ["IE"], "channels": ["HPRA"], "justification": "Art. 87"},
                    headers=RA)
    rid = r.json()["reports"][0]["id"]
    r = client.get(f"/api/cases/{cid}/reports/{rid}/pdf", headers=AUD)
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    assert r.headers["x-content-sha256"] == hashlib.sha256(r.content).hexdigest()
    assert "attachment" in r.headers["content-disposition"] and "Cohors_MIR_INITIAL" in r.headers["content-disposition"]
    ev = [e for e in _audit(client, cid) if e["eventType"] == "REPORT_PDF_DOWNLOADED"]
    assert ev and ev[-1]["payload"]["sha256"] == r.headers["x-content-sha256"] and ev[-1]["payload"]["draft"] is True

    psur = client.post("/api/reports/psur", json={"deviceFamily": "HEART_VALVE", "periodFrom": "2025-11-01", "periodTo": "2026-10-31"},
                       headers=RA)
    assert psur.status_code == 201, psur.text
    pid = psur.json().get("reportId") or psur.json().get("id")
    r = client.get(f"/api/reports/psur/{pid}/pdf", headers=MED)
    assert r.status_code == 200 and r.content[:4] == b"%PDF" and len(r.content) > 3000

def test_pipeline_error_details_classification():
    from app.services import pipeline_errors as perr

    info = perr.error_info("signal_intake: output misses keys ['dedup_key']")
    assert info["type"] == "SCHEMA_VALIDATION" and info["field"] == "dedup_key" and info["messageDe"] and info["recommendationDe"]
    assert perr.error_info("background job lost (restart/timeout)")["type"] == "JOB_LOST"
    assert perr.extraction_error({"method": "manual"}, cu_enabled=False)["recommendedAction"] == "ENABLE_CU"


def test_error_panel_versioned_partial_rerun_and_review_reset(client, monkeypatch):
    from app.agents import mock
    from app.agents.base import AgentError

    def bad(*a, **k):
        raise AgentError("medical_assessment", "output misses keys ['dedup_key']")

    monkeypatch.setattr(mock.MockProvider, "medical", bad)
    _, case = _inject(client, externalRef="K-1")
    cid = case["id"]
    runs = {r["step"]: r for r in case["pipelineRuns"]}
    assert case["status"] == "AI_FAILED"
    assert runs["MEDICAL"]["status"] == "FAILED" and runs["MEDICAL"]["error"]["type"] == "SCHEMA_VALIDATION"
    assert runs["MEDICAL"]["error"]["field"] == "dedup_key" and runs["INTAKE"]["status"] == "OK"
    assert runs["RISK"]["status"] == "SKIPPED"
    failed = [e for e in _audit(client, cid) if e["eventType"] == "AGENT_FAILED"]
    assert failed and (failed[-1].get("payload") or {}).get("error_type") == "SCHEMA_VALIDATION"
    assert case["rerunSteps"] == ["MEDICAL"] and case["canRerunAi"]
    monkeypatch.undo()

    # partial re-run from MEDICAL reuses the intake result
    r = client.post(f"/api/cases/{cid}/rerun-ai", json={"justification": "Schemafehler behoben", "fromStep": "MEDICAL"}, headers=MED)
    assert r.status_code == 202, r.text
    case = client.get(f"/api/cases/{cid}", headers=MED).json()
    assert case["status"] == "MEDICAL_REVIEW" and case["aiRunVersion"] == 2
    hist = case["aiRunHistory"]
    assert [h["version"] for h in hist] == [1, 2] and hist[1]["kind"] == "PARTIAL_RERUN" and hist[1]["fromStep"] == "MEDICAL"
    assert hist[0]["status"] == "FAILED" and hist[1]["current"] and hist[1]["justification"] == "Schemafehler behoben"
    assert any(d["field"] == "category" for d in hist[1]["diff"])
    assert {r["step"]: r["status"] for r in case["pipelineRuns"]}["MEDICAL"] == "OK"
    intakes = [e for e in _audit(client, cid) if e["eventType"] == "AGENT_RUN" and (e.get("payload") or {}).get("agent") == "signal_intake"]
    assert len(intakes) <= 1, "intake must not run again on a partial re-run"

    # existing review decision -> re-run needs confirmation (409) and resets the case to review
    r = client.post(f"/api/cases/{cid}/medical-review", json={"action": "ACCEPT", "justification": "plausibel"}, headers=MED)
    assert r.status_code == 200, r.text
    case = client.get(f"/api/cases/{cid}", headers=RA).json()
    assert case["status"] == "RA_REVIEW" and case["reviewResetWarning"]
    r = client.post(f"/api/cases/{cid}/rerun-ai", json={"justification": "neue Information"}, headers=RA)
    assert r.status_code == 409 and r.json().get("code") == "REVIEW_RESET_CONFIRMATION_REQUIRED" and r.json().get("detailDe")
    r = client.post(f"/api/cases/{cid}/rerun-ai", json={"justification": "neue Information", "confirmResetReview": True}, headers=RA)
    assert r.status_code == 202, r.text
    case = client.get(f"/api/cases/{cid}", headers=MED).json()
    assert case["status"] == "MEDICAL_REVIEW" and case["aiRunHistory"][-1]["reviewReset"] and not case["reviewResetWarning"]


def test_follow_up_document_and_extraction_rerun(client):
    _, case = _inject(client, externalRef="K-2")
    cid = case["id"]
    assert case["canAddDocument"] and not case["canRerunExtraction"]  # JSON inject has no stored document
    files = {"file": ("nachbericht.txt", "Nachbericht: Patient verstorben am Folgetag, Autopsie bestätigt Stentthrombose.".encode(),
                      "text/plain")}
    assert client.post(f"/api/cases/{cid}/documents", files=files, headers=MED).status_code == 422  # justification
    assert client.post(f"/api/cases/{cid}/documents", files=files, data={"justification": "x"}, headers=AUD).status_code == 403
    r = client.post(f"/api/cases/{cid}/documents", files=files, data={"justification": "Nachbericht Klinik"}, headers=MED)
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["signal"]["linkType"] == "FOLLOW_UP" and out["signal"]["duplicateOf"]
    case = out["case"]
    assert case["canRerunExtraction"] and "follow-up document" in (case["rerunExtractionHint"] or "")
    assert any(s["linkType"] == "FOLLOW_UP" for s in case["signals"])
    assert "FOLLOWUP_DOCUMENT_ADDED" in {e["eventType"] for e in _audit(client, cid)}
    r = client.post(f"/api/cases/{cid}/rerun-extraction", json={"justification": "Folgeinformation einbeziehen"}, headers=MED)
    assert r.status_code == 202, r.text
    case = client.get(f"/api/cases/{cid}", headers=MED).json()
    assert case["status"] == "MEDICAL_REVIEW" and case["aiRunHistory"][-1]["kind"] == "EXTRACTION_RERUN"
    assert "Folgeinformation" in (case["narrative"] or "") or case["medicalAssessment"]
    assert {"EXTRACTION_RERUN_REQUESTED", "DOCUMENT_REEXTRACTED"} <= {e["eventType"] for e in _audit(client, cid)}
