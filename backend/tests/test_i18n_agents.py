"""Mock agent output follows the configured output language (English default, German optional)."""
import sys
import uuid
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import select

from conftest import as_user

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
sys.path.insert(0, str(SAMPLES))
import inject  # noqa: E402

H = as_user("dr.mueller")


def _run_s02(client):
    s = inject.load_samples()["S02-STENT-TOD"]
    r = client.post("/api/signals", json=inject.build_signal(s, date.today()), headers=H)
    assert r.status_code == 201, r.text
    case_id = r.json()["caseId"]
    case = client.get(f"/api/cases/{case_id}", headers=H).json()

    from app import database
    from app.models import AgentAssessment

    with database.session_factory()() as s:
        runs = list(s.scalars(select(AgentAssessment).where(AgentAssessment.case_id == uuid.UUID(case_id),
                                                            AgentAssessment.status == "OK")))
        outputs = {a.agent_name: dict(a.output or {}) for a in runs}
    return case, outputs


@pytest.mark.parametrize("lang", ["en", "de"])
def test_mock_agents_follow_output_language(client, monkeypatch, lang):
    monkeypatch.setenv("AGENT_OUTPUT_LANGUAGE", lang)
    case, outputs = _run_s02(client)

    # deterministic decisions do not depend on the language
    assert case["criticality"] == "DEATH_OR_SERIOUS_DETERIORATION"
    assert case["criticalityProposal"]["deadlineDays"] == 10

    assert outputs, "no agent outputs persisted"
    assert all(o.get("output_language") == lang for o in outputs.values()), {k: o.get("output_language") for k, o in outputs.items()}

    med = next(o for k, o in outputs.items() if "medical" in k)
    rationale = case.get("rationale") or ""
    summary = med.get("summary") or ""
    if lang == "en":
        assert "Medical-technical rationale" in rationale
        assert "Begründung" not in rationale and "Kausalität" not in rationale
        assert "causality" in summary.lower() and "Kausalität" not in summary
    else:
        assert "Medizinisch-technische Begründung" in rationale
        assert "Kausalität" in summary


def test_pipeline_error_info_has_english_variants():
    from app.services import pipeline_errors as perr

    info = perr.error_info("Read timed out", exc_type="TimeoutError")
    for key in ("messageDe", "recommendationDe", "messageEn", "recommendationEn"):
        assert info.get(key), key
    assert info["recommendationEn"] != info["recommendationDe"]


def test_literature_mock_rationale_language():
    from app.connectors.literature_screening import mock_classify

    profile = {"trade_names": ["CardioFlow"], "device_terms": ["stent"], "hazard_terms": ["thrombosis"]}
    hit = {"hit_id": "h1", "title": "CardioFlow stent thrombosis: a case report",
           "abstract": "We report a patient with stent thrombosis after CardioFlow implantation."}
    en = mock_classify(profile, hit, lang="en")
    de = mock_classify(profile, hit, lang="de")
    assert en["classification"] == de["classification"]
    assert "Own device mentioned" in en["rationale"] and "Eigenes Produkt" in de["rationale"]
