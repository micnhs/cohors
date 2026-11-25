"""Signal extraction strategy: LLM for text/PDF text/EML, Content Understanding only for scans/images (EXTRACTION_MODE, CU_ENABLED)."""
import io
from pathlib import Path

import pytest
from pypdf import PdfWriter

from app import extraction
from app.config import get_settings
from conftest import as_user

DOCS = Path(__file__).resolve().parents[2] / "samples" / "documents"
H = as_user("dr.mueller")
PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")
CU_MARKDOWN = ("Arztbrief Universitätsklinikum (Scan). 72-jähriger Patient, TAVI-Klappe AuraValve TAVI 26, Lot AV-2025-118, "
               "implantiert am 03.03.2025. Am 12.09.2026 Klappenthrombose mit Notfall-Thrombektomie, stationäre Aufnahme.")


def _scan_pdf() -> bytes:
    w = PdfWriter()
    w.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


@pytest.fixture()
def cu_calls(monkeypatch):
    calls = []

    def fake_cu(raw, content_type, analyzer):
        calls.append(analyzer)
        return {"markdown": CU_MARKDOWN, "analyzer": analyzer, "analyzer_version": "api-2025-11-01/" + analyzer,
                "fields": {"lotNumber": {"valueString": "AV-2025-118", "confidence": 0.93}}}

    monkeypatch.setattr(extraction, "analyze_with_cu", fake_cu)
    return calls


def _upload(client, name, raw, ctype):
    r = client.post("/api/signals/upload", headers=H, files={"file": (name, raw, ctype)},
                    data={"source_type": "HOSPITAL", "jurisdiction": "IE"})
    assert r.status_code == 201, r.text
    sig = r.json()
    return sig, client.get(f"/api/cases/{sig['caseId']}", headers=H).json()


def test_text_pdf_uses_llm_even_with_cu_enabled(client, cu_calls, monkeypatch):
    monkeypatch.setattr(get_settings(), "cu_enabled", True)
    sig, case = _upload(client, "S01_arztbrief_tavi.pdf", (DOCS / "S01_arztbrief_tavi.pdf").read_bytes(), "application/pdf")
    assert cu_calls == []
    assert case["extractionMethod"] == "llm" and case["extraction"]["documentKind"] == "pdf_text"
    fields = {f["name"]: f for f in sig["extractedFields"]}
    assert fields["lot_number"]["value"] and 0 < fields["lot_number"]["confidence"] <= 1 and fields["lot_number"]["quote"]
    assert {"implant_date", "event_description", "outcome", "patient_age"} <= set(fields)
    assert case["extraction"]["fieldConfidences"]["lot_number"] == fields["lot_number"]["confidence"]
    assert not case["criticalityProposal"]["manualAssessmentRequired"]


def test_scan_pdf_uses_cu_when_enabled(client, cu_calls, monkeypatch):
    monkeypatch.setattr(get_settings(), "cu_enabled", True)
    sig, case = _upload(client, "scan_arztbrief.pdf", _scan_pdf(), "application/pdf")
    assert cu_calls == ["pms_clinical_letter"]
    x = case["extraction"]
    assert case["extractionMethod"] == "cu" and x["documentKind"] == "pdf_scan" and x["analyzer"] == "pms_clinical_letter"
    assert x["analyzerVersion"].startswith("api-2025-11-01")
    assert x["fieldConfidences"]["lot_number"] == 0.93
    assert not case["criticalityProposal"]["manualAssessmentRequired"]
    audit = client.get(f"/api/cases/{case['id']}/audit", headers=as_user("k.becker")).json()
    events = audit["items"] if isinstance(audit, dict) else audit
    runs = [e for e in events if e.get("eventType") == "AGENT_RUN"]
    intake_run = next(e for e in runs if (e.get("payload") or {}).get("extraction"))
    assert intake_run["payload"]["extraction"]["method"] == "cu"


def test_image_without_cu_goes_to_manual_review(client, cu_calls):
    assert get_settings().cu_enabled is False  # default without CONTENT_UNDERSTANDING_ENDPOINT
    sig, case = _upload(client, "foto_arztbrief.png", PNG, "image/png")
    assert cu_calls == []
    assert case["extractionMethod"] == "manual" and case["extraction"]["documentKind"] == "image"
    assert all(c <= 0.1 for c in case["extraction"]["fieldConfidences"].values())
    crit = case["criticalityProposal"]
    assert crit["manualAssessmentRequired"] and "manuelle Prüfung" in crit["rationale"]
    # fail-safe: never an empty review -> AI_FAILED with provisional (conservative) deadline
    assert case["status"] == "AI_FAILED" and case["aiStatus"] == "FAILED" and case["deadlines"], "fail-safe provisional deadline"
    steps = {s["key"]: s for s in case["processSteps"]}
    assert steps["EXTRACTION"]["status"] == "error"
    # the reviewer can still see the original document (fail-safe is exactly when it is needed)
    src = client.get(f"/api/signals/{sig['id']}/source", headers=H).json()
    assert src["hasDocument"] and src["viewerKind"] == "image" and src["extractionMethod"] == "manual"
    r = client.get(f"/api/signals/{sig['id']}/document", headers=H)
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content == PNG


def test_extraction_mode_llm_never_calls_cu(cu_calls, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "cu_enabled", True)
    monkeypatch.setattr(s, "extraction_mode", "llm")
    res = extraction.extract_document("scan.pdf", "application/pdf", _scan_pdf())
    assert cu_calls == [] and res.method == "manual" and res.document_kind == "pdf_scan"


def test_extraction_mode_cu_and_cu_failure_fallback(cu_calls, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "cu_enabled", True)
    monkeypatch.setattr(s, "extraction_mode", "cu")
    eml = (DOCS / "S17_email_klinik_stent.eml").read_bytes()
    assert extraction.extract_document("mail.eml", "message/rfc822", eml).method == "cu"
    monkeypatch.setattr(extraction, "analyze_with_cu", lambda *a: (_ for _ in ()).throw(RuntimeError("CU down")))
    res = extraction.extract_document("mail.eml", "message/rfc822", eml)
    assert res.method == "llm" and res.document_kind == "eml"


def test_scan_falls_back_to_llm_vision(cu_calls, monkeypatch):
    monkeypatch.setattr(extraction, "transcribe_with_vision", lambda images: ("Transkribierter Text", "gpt-4.1"))
    res = extraction.extract_document("foto.jpg", "image/jpeg", PNG)
    assert res.method == "llm_vision" and res.model == "gpt-4.1" and res.text == "Transkribierter Text"
