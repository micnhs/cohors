"""All demo signals from /samples run through the API with the mock agents and match their expectations."""
import json
import re
import sys
from datetime import date
from pathlib import Path

import pytest

from conftest import as_user

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
sys.path.insert(0, str(SAMPLES))
import inject  # noqa: E402

H = as_user("dr.mueller")
# held-out upload tests of the Eval2 run: precedent candidates must not leak their content (lots, DOIs, wording)
HELD_OUT = [p for d in ("upload-test", "upload-test-2") for p in sorted((SAMPLES / "documents" / d).iterdir())
            if p.suffix in (".py", ".md", ".eml", ".txt")]
HELD_OUT_MARKERS = ("DVL-2507-018", "SDC-2025-005", "GLVR-2025-015", "GLVR-2025-033", "DVL-1910-005", "jfacr.", "fjscr.",
                    "farr.", "fksr.", "efjrq.", "#48213", "Example Cardio-Ortho Ltd; UDI-DI",
                    "reported to the manufacturer and the national competent authority",
                    "(Fictional article for PMS pilot testing.)")
# UDI-DI and lot references are catalog data shared by every sample of a family, not wording (held-out lots: markers)
DEVICE_REF = re.compile(r"(?:\b(?:UDI-DI|Lot|LOT|Charge|Batch)\b[\s:#]*)?(?:\b\d{14}\b|\b[A-Z]{2,5}-\d{4}-\d{3,4}\b)")


def _shingles(text: str, n: int = 8) -> set[tuple[str, ...]]:
    words = re.findall(r"\w+", DEVICE_REF.sub(" ", text).lower())
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def test_all_samples_match_expectations(client):
    results = {}
    for name, sample in inject.load_samples().items():
        r = client.post("/api/signals", json=inject.build_signal(sample, date.today()), headers=H)
        assert r.status_code == 201, (name, r.text)
        sig = r.json()
        case = client.get(f"/api/cases/{sig['caseId']}", headers=H).json() if sig.get("caseId") else None
        results[name] = (sig, case)
        exp = sample["expected"]
        if exp.get("criticality") and sig["status"] != "DUPLICATE":
            assert case["criticality"] == exp["criticality"], name
            assert (case.get("criticalityProposal") or {}).get("deadlineDays") == exp.get("deadlineDays"), name

    assert results["S11-STENT-TOD-DUPLIKAT"][0]["status"] == "DUPLICATE"
    # no shipped sample contradicts itself in UDI-DI/lot (the conflict guard must not hit legitimate signals)
    assert not [n for n, (_, c) in results.items() if c and c.get("failsafeReason") == "DEVICE_CONFLICT"]
    assert results["S03c-ICD-BATTERIE"][1]["criticality"] == "SPHT"
    assert results["S02-STENT-TOD"][1]["criticalityProposal"]["deadlineDays"] == 10
    s02 = results["S02-STENT-TOD"][1]
    assert s02["criticality"] == "DEATH_OR_SERIOUS_DETERIORATION"
    med = s02["medicalAssessment"]
    assert med["sphtIndicators"] == [] and any("JLD-2025-139" in n for n in med["sphtReviewNotes"])
    audit_items = client.get(f"/api/cases/{s02['id']}/audit", headers=H).json()
    audit_items = audit_items["items"] if isinstance(audit_items, dict) else audit_items
    assert any("spht_review_notes" in str(e.get("payload")) for e in audit_items)


def test_precedent_candidates_have_no_gold_and_do_not_leak_held_out_content():
    from app.schemas import SIGNAL_SOURCES

    cands = inject.load_candidates()
    assert len(cands) == 4 and not set(cands) & set(inject.load_samples())
    assert len(HELD_OUT) >= 6
    held_out = set().union(*(_shingles(p.read_text(encoding="utf-8", errors="replace")) for p in HELD_OUT))
    for name, c in cands.items():
        sig = c["signal"]
        text = f"{sig['title']} {sig['narrative']}"
        assert c["sampleId"] == name == sig["externalRef"] and c["scenario"] == "precedent-candidate", name
        assert sig["sourceType"] in SIGNAL_SOURCES and set(c["expected"]) == {"note"}, name  # no gold: reviewers decide
        assert not re.search(r"\bUT[12]-\d", json.dumps(c, ensure_ascii=False)), name
        assert not [m for m in HELD_OUT_MARKERS if m in text], name
        assert not _shingles(text) & held_out, (name, sorted(_shingles(text) & held_out)[:3])
        lot = (sig.get("device") or {}).get("lot")
        assert lot is None or lot in sig["narrative"], name


def test_precedent_candidates_run_through_the_pipeline(client):
    cases = {}
    for name, c in inject.load_candidates().items():
        r = client.post("/api/signals", json=inject.build_signal(c, date.today()), headers=H)
        assert r.status_code == 201 and r.json().get("caseId"), (name, r.text)
        cases[name] = client.get(f"/api/cases/{r.json()['caseId']}", headers=H).json()
    # one candidate per device family: precedent retrieval is family-scoped
    assert sorted(c["deviceFamily"] for c in cases.values()) == ["HIP", "ICD", "SPINE", "STENT"]
    assert all(c["status"] == "MEDICAL_REVIEW" and not c.get("failsafeReason") for c in cases.values())
    pc1, pc2 = cases["PC1-SPINE-LITERATUR-EINZELFALL"], cases["PC2-HIP-LITERATUR-EINZELFALL"]
    pc3 = cases["PC3-STENT-FORUM-UNBESTAETIGT"]
    assert pc1["medicalAssessment"]["individualIncident"] and pc2["medicalAssessment"]["individualIncident"]
    assert pc2["alreadyReported"]["publicationClaim"]
    assert "ALREADY_REPORTED_PUBLICATION_CLAIM_UNVERIFIED" in [b["messageCode"] for b in pc2["alreadyReported"]["basis"]]
    assert pc3["sourceAssessment"]["reliability"] == "UNVERIFIED"
    # the learning notes of PC1/PC3 describe this mock behaviour (no RMF entry -> unexpected); update them if it changes
    assert pc1["medicalAssessment"]["unanticipated"] and pc3["medicalAssessment"]["unanticipated"]


def test_defer_social_media(client):
    s = inject.load_samples()["S08-SOCIAL-GERUECHT"]
    case_id = client.post("/api/signals", json=inject.build_signal(s, date.today()), headers=H).json()["caseId"]
    r = client.post(f"/api/cases/{case_id}/medical-review", json={"action": "DEFER", "justification": "Keine Gerätedaten"},
                    headers=as_user("dr.fischer"))
    assert r.status_code == 200 and r.json()["status"] == "DEFERRED"


@pytest.mark.parametrize("doc,ctype", [("S01_arztbrief_tavi.pdf", "application/pdf"), ("S17_email_klinik_stent.eml", "message/rfc822")])
def test_upload_documents(client, doc, ctype):
    r = client.post("/api/signals/upload", headers=H, files={"file": (doc, (SAMPLES / "documents" / doc).read_bytes(), ctype)},
                    data={"source_type": "HOSPITAL", "jurisdiction": "IE"})
    assert r.status_code == 201 and r.json()["caseId"]


def test_four_eyes_prrc_author_cannot_self_approve(client):
    s = inject.load_samples()["S02-STENT-TOD"]
    case_id = client.post("/api/signals", json=inject.build_signal(s, date.today()), headers=H).json()["caseId"]
    client.post(f"/api/cases/{case_id}/medical-review", json={"action": "ACCEPT", "justification": "ok"}, headers=as_user("dr.fischer"))
    case = client.post(f"/api/cases/{case_id}/ra-review", json={"decision": "REPORTABLE", "reportType": "MIR_INITIAL",
                       "jurisdictions": ["EU"], "channels": ["EUDAMED"], "justification": "Tod"}, headers=as_user("j.keller")).json()
    rid = case["reports"][0]["id"]
    # j.keller (RA + PRRC) authored the report -> four-eyes violation
    assert client.post(f"/api/cases/{case_id}/reports/{rid}/approve", json={}, headers=as_user("j.keller")).status_code == 403
    assert client.post(f"/api/cases/{case_id}/reports/{rid}/approve", json={}, headers=as_user("dr.weber")).status_code == 200


def test_medical_rationale_and_reviewer_edit(client):
    s = inject.load_samples()["S02-STENT-TOD"]
    case_id = client.post("/api/signals", json=inject.build_signal(s, date.today()), headers=H).json()["caseId"]
    case = client.get(f"/api/cases/{case_id}", headers=H).json()
    med = case["medicalAssessment"]
    assert case["rationale"] == med["rationale"] and len(med["rationale"]) > 1000
    titles = [x["title"] for x in med["rationaleSections"]]
    assert len(titles) == 9 and titles[5].startswith("6. Kausalitätsbewertung (MDCG 2023-3)")
    assert "Art. 2 Nr. 65" in med["rationale"] and "IMDRF" in med["rationale"]
    assert any(c["source"].startswith("kb-pms") for sec in med["rationaleSections"] for c in sec["citations"])
    assert med["rationaleOrigin"] == "deterministic"

    edited = med["rationale"] + "\n\nErgänzung Reviewer: Angiographie bestätigt Stentthrombose."
    r = client.post(f"/api/cases/{case_id}/medical-review", headers=as_user("dr.fischer"),
                    json={"action": "ACCEPT_WITH_CHANGES", "changes": {"rationale": edited}, "justification": "Befund ergänzt", "reasonCode": "RATIONALE_INCOMPLETE"})
    assert r.status_code == 200, r.text
    case = client.get(f"/api/cases/{case_id}", headers=H).json()
    assert case["rationale"] == edited and case["medicalAssessment"]["rationaleOrigin"] == "human"
    assert case["humanOverrides"]["rationale"] == edited
    dec = [d for d in case["reviewDecisions"] if d["type"] == "MEDICAL_REVIEW"][-1]
    assert dec["action"] == "ACCEPT_WITH_CHANGES" and any(c["field"] == "rationale" and c["after"] == edited for c in dec["changes"])
    audit = client.get(f"/api/cases/{case_id}/audit", headers=H).json()
    items = audit["items"] if isinstance(audit, dict) else audit
    assert any("rationale" in str(e.get("diff") or e.get("payload")) for e in items)
