"""Model profiles per agent, medical verifier dissent and the conservative criticality resolution."""
import sys
from datetime import date
from pathlib import Path

import pytest

from conftest import as_user

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
sys.path.insert(0, str(SAMPLES))
import inject  # noqa: E402

H = as_user("dr.mueller")


def _case(client, name: str) -> dict:
    sample = inject.load_samples()[name]
    case_id = client.post("/api/signals", json=inject.build_signal(sample, date.today()), headers=H).json()["caseId"]
    return client.get(f"/api/cases/{case_id}", headers=H).json()


def _audit(client, case_id: str) -> list[dict]:
    r = client.get(f"/api/cases/{case_id}/audit", headers=as_user("k.becker")).json()
    return r["items"] if isinstance(r, dict) else r


def test_profiles_defaults_and_env_override(monkeypatch):
    from app.agents.profiles import model_profile

    assert model_profile("medical_assessment").model == "gpt-6.2-astra"
    assert model_profile("medical_verifier").reasoning_effort == "high"
    assert model_profile("signal_intake").reasoning_effort == "low"
    monkeypatch.setenv("AGENT_MODEL_MEDICAL", "my-model")
    monkeypatch.setenv("AGENT_REASONING_MEDICAL", "MEDIUM")
    p = model_profile("medical_assessment")
    assert (p.model, p.deployment, p.reasoning_effort) == ("my-model", "my-model", "medium")
    monkeypatch.setenv("AGENT_REASONING_MEDICAL", "extreme")
    with pytest.raises(ValueError):  # misconfiguration fails fast
        model_profile("medical_assessment")


def test_conservative_resolution_takes_stricter_category_and_shorter_deadline():
    from app import rules
    from app.agents.consensus import resolve_conservative

    rule_result = rules.classify(jurisdiction="IE", device_related=True, outcomes=["HOSPITALISATION"], unanticipated=False)
    assert rule_result["category"] == "OTHER_SERIOUS_INCIDENT"
    crit, res = resolve_conservative("IE", rule_result, {"medical_agent": "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION",
                                                         "risk_agent": None})
    assert crit["category"] == "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION" and crit["deadline_days"] == 10
    assert res["conservative_override"] is True and res["spht_proposed_by"] == []
    crit2, res2 = resolve_conservative("IE", rule_result, {"medical_agent": "NON_SERIOUS_INCIDENT", "risk_agent": None})
    assert crit2["category"] == "OTHER_SERIOUS_INCIDENT" and res2["conservative_override"] is False


def test_agent_only_spht_is_a_proposal_not_a_category():
    """Contract M4: only rule criteria set SPHT; an agent's SPHT is recorded as proposal (deadline guard protects it)."""
    from app import rules
    from app.agents.consensus import resolve_conservative

    rule_result = rules.classify(jurisdiction="IE", device_related=True, outcomes=["HOSPITALISATION"], unanticipated=False)
    crit, res = resolve_conservative("IE", rule_result, {"medical_agent": "OTHER_SERIOUS_INCIDENT", "risk_agent": "SPHT"})
    assert crit["category"] == "OTHER_SERIOUS_INCIDENT" and crit["deadline_days"] == 15 and crit["spht"] is False
    assert res["spht_proposed_by"] == ["RISK_AGENT"] and res["conservative_override"] is False
    assert res["candidates"]["risk_agent"] == "SPHT" and res["agreement"] is False
    assert any("SPHT" in r for r in crit["reasons"]) and not any("SPHT" in r for r in rule_result["reasons"])
    crit3, res3 = resolve_conservative("IE", rule_result, {"learned_rule:LR-1": "SPHT"})
    assert crit3["category"] == "SPHT" and crit3["deadline_days"] == 2 and res3["spht_proposed_by"] == []


def test_s12_dissent_is_recorded_and_exposed(client):
    case = _case(client, "S12-KNIE-INFEKTION-NICHT-PRODUKT")
    dissent = case["medicalAssessment"]["dissent"]
    assert "causality" in dissent["fields"] and set(dissent["fields"]) <= {"causality", "category", "deadline",
                                                                            "reportabilityTendency"}
    assert "imdrfCodes" not in dissent["fields"] and "harmSeverity" not in dissent["fields"]
    assert dissent["primary"]["causality"] != dissent["verifier"]["causality"]
    assert case["medicalAssessment"]["verifier"]["agreement"] is False
    events = _audit(client, case["id"])
    types = [e.get("eventType") or e.get("event_type") for e in events]
    assert "MEDICAL_DISSENT" in types
    runs = [e for e in events if (e.get("eventType") or e.get("event_type")) == "AGENT_RUN"]
    profiles = {(e.get("agent") or {}).get("name") or e["actor"]: e["payload"]["model_profile"] for e in runs}
    assert profiles["medical_verifier"]["deployment"] == "gpt-6.1-sol"
    assert profiles["medical_assessment"]["reasoning_effort"] == "high"
    assert len(profiles["medical_assessment"]["prompt_hash"]) >= 16


def test_no_dissent_when_agents_agree_or_verifier_disabled(client, monkeypatch):
    case = _case(client, "S02-STENT-TOD")
    assert not case["medicalAssessment"].get("dissent")
    assert case["medicalAssessment"]["verifier"]["agreement"] is True
    monkeypatch.setenv("MEDICAL_VERIFIER_ENABLED", "false")
    s = inject.load_samples()["S12-KNIE-INFEKTION-NICHT-PRODUKT"]
    sig = {**inject.build_signal(s, date.today()), "externalRef": "S12-NO-VERIFIER"}
    case_id = client.post("/api/signals", json=sig, headers=H).json()["caseId"]
    case = client.get(f"/api/cases/{case_id}", headers=H).json()
    assert not case["medicalAssessment"].get("dissent")
    types = [e.get("eventType") or e.get("event_type") for e in _audit(client, case_id)]
    assert "MEDICAL_DISSENT" not in types

def test_foundry_invoke_runs_function_call_loop():
    """v2 Responses API: function calls are executed by the backend and fed back via previous_response_id."""
    import json
    from types import SimpleNamespace as NS
    from app.agents.foundry import FoundryProvider

    class Tools:
        def find_similar(self, query):
            return [{"signal_id": "s-1", "device_family": query["device_family"], "imdrf_codes": query["imdrf_codes"]}]

    usage = lambda i, o, r: NS(input_tokens=i, output_tokens=o, output_tokens_details=NS(reasoning_tokens=r))
    first = NS(id="r1", status="completed", model="gpt-6.1-terra", usage=usage(100, 10, 5), output_text="",
               output=[NS(type="function_call", name="find_similar_signals", call_id="c1",
                          arguments='{"device_family":"STENT","imdrf_codes":"A0401,E0514","text":"x"}')])
    final = NS(id="r2", status="completed", model="gpt-6.1-terra", usage=usage(200, 50, 20), output=[],
               output_text=json.dumps({"similar_signals": [], "same_lot_cluster_size": 0, "notifications": []}))
    calls = []

    class Responses:
        def create(self, **kw):
            calls.append(kw)
            return first if len(calls) == 1 else final

    p = FoundryProvider.__new__(FoundryProvider)
    p.openai = NS(responses=Responses())
    p._agents = {"correlation": ("pms-correlation", "3")}
    out, meta = p._invoke("correlation", {"case": 1}, Tools())
    assert out["same_lot_cluster_size"] == 0
    assert calls[1]["previous_response_id"] == "r1"
    fco = calls[1]["input"][0]
    assert fco["type"] == "function_call_output" and json.loads(fco["output"])[0]["imdrf_codes"] == ["A0401", "E0514"]
    assert calls[0]["extra_body"]["agent_reference"] == {"name": "pms-correlation", "version": "3", "type": "agent_reference"}
    assert meta["foundry_agent"] == "pms-correlation:3"
    assert meta["usage"] == {"input_tokens": 300, "output_tokens": 60, "reasoning_tokens": 25}

def test_foundry_chat_completions_path_for_astra(monkeypatch):
    """gpt-6.2-astra runs via Foundry Chat Completions with reasoning effort and pre-computed tool grounding."""
    import json
    from types import SimpleNamespace as NS
    from app.agents.foundry import FoundryProvider
    from app.agents.profiles import model_profile

    monkeypatch.delenv("AGENT_CHAT_COMPLETIONS_MODELS", raising=False)
    assert model_profile("medical_assessment").invocation == "chat_completions"
    assert model_profile("medical_verifier").invocation == "agent"
    seen = {}
    answer = {"outcomes": ["DEATH"], "is_serious": True, "device_related": "probable", "causality": "probable",
              "imdrf": {}, "missing_information": []}

    def create(**kw):
        seen.update(kw)
        return NS(id="cc1", model="gpt-6.2-astra", choices=[NS(finish_reason="stop", message=NS(content=json.dumps(answer)))],
                  usage=NS(prompt_tokens=900, completion_tokens=700, completion_tokens_details=NS(reasoning_tokens=500)))

    class Tools:
        def event_series(self, family, code, serious):
            return [{"quarter": "2026-Q3", "events": 2}]

    p = FoundryProvider.__new__(FoundryProvider)
    p.openai = NS(chat=NS(completions=NS(create=create)))
    out, meta = p._invoke("medical_assessment", {"device": {"device_family": "CORONARY_STENT"}, "narrative": "x"}, Tools())
    assert out["is_serious"] is True
    assert seen["reasoning_effort"] == "high" and seen["model"] == "gpt-6.2-astra"
    assert "2026-Q3" not in seen["messages"][1]["content"]  # agent isolation: no statistics for the medical assessment
    assert meta["usage"] == {"input_tokens": 900, "output_tokens": 700, "reasoning_tokens": 500}
    assert meta["foundry_agent"] == "chat:gpt-6.2-astra"
    monkeypatch.setenv("AGENT_CHAT_COMPLETIONS_MODELS", "")
    assert model_profile("medical_assessment").invocation == "agent"


def test_foundry_medical_moves_negated_spht_indicators_to_review_notes():
    """LLM review notes placed in spht_indicators (S02 on Azure) are reclassified and cannot trigger SPHT."""
    from app.agents.foundry import FoundryProvider

    note = "Prüfhinweis: Die aggregierten Daten belegen weder einen akuten Anstieg noch eine Häufung in Lot JLD-2025-139."
    positive = "Zwei weitere Patienten mit Stentthrombose aus derselben Charge"
    p = FoundryProvider.__new__(FoundryProvider)
    p._run = lambda name, ctx, tools, *a, post=None, **k: post(
        {"outcomes": ["DEATH"], "severity": "DEATH", "is_serious": True, "device_related": True, "rationale": "x" * 500,
         "spht_indicators": [note, positive], "spht_review_notes": ["Lot-Freigabedaten anfordern"]})
    out = p.medical({}, None)
    assert out["spht_indicators"] == [positive]
    assert out["spht_review_notes"] == ["Lot-Freigabedaten anfordern", note]
    assert out["spht_indicators_reclassified"] == [note]


def test_dissent_view_uses_frontend_field_keys_and_strips_citation_markers():
    from app.views import _dissent_view

    d = _dissent_view({"fields": ["imdrf", "reportability_tendency"],
                       "primary": {"imdrf": {"A": ["A24"]}, "reportability_tendency": "NOT_REPORTABLE"},
                       "verifier": {"imdrf": {"A": ["A26"]}, "reportability_tendency": "UNCLEAR"},
                       "verifierNotes": ["Kein Treffer.【20:0†source】 Tendenz UNCLEAR"]})
    assert d["fields"] == ["imdrfCodes", "reportabilityTendency"]
    assert d["primary"]["reportabilityTendency"] == "NOT_REPORTABLE" and d["verifier"]["imdrfCodes"] == {"A": ["A26"]}
    assert d["verifierNotes"] == ["Kein Treffer. Tendenz UNCLEAR"]
