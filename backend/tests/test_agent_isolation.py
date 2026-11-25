"""Agent isolation (API contract Eval2 §2): the Medical Verifier gets no history, precedents or statistics -
enforced by the per-agent allowlist at every layer (agent definitions, run_agent / eval gate, Foundry provider tools
+ grounding)."""
from __future__ import annotations

import importlib.util
import json
import sys
import types
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[2]
HISTORY_OR_STATS = {"find_similar_signals", "event_series", "query_pms_analytics", "historical-signals",
                    "fabric_dataagent", "foundry_iq_knowledge_base"}


def _script(monkeypatch):
    path = ROOT / "foundry" / "scripts" / "create_or_update_agents.py"
    spec = importlib.util.spec_from_file_location("pms_create_agents_isolation", path)
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "pms_create_agents_isolation", mod)
    spec.loader.exec_module(mod)
    return mod


def test_agent_definitions_follow_allowlist_and_script_rejects_violations(monkeypatch, tmp_path):
    mod = _script(monkeypatch)
    for k, v in {"FOUNDRY_IQ_TOOLS_ENABLED": "true", "FABRIC_DATA_AGENT_ENABLED": "true",
                 "FABRIC_DATA_AGENT_OBO_ENABLED": "true", "FABRIC_DATA_AGENT_CONNECTION_NAME": "fabric-pms"}.items():
        monkeypatch.setenv(k, v)
    defs = {d["backend_name"]: d for d in mod.load_definitions()}
    names = {a: {t.get("name") or t.get("index") or t["type"] for t in d["tools"]} for a, d in defs.items()}
    assert not names["medical_verifier"] & HISTORY_OR_STATS
    assert "find_similar_signals" in names["medical_assessment"] and "event_series" not in names["medical_assessment"]
    assert {"find_similar_signals", "event_series"} <= names["correlation"]
    # load_definitions checks the declared tools independent of flags: medical_assessment.yaml declares neither the
    # hosted historical-signals index nor a Foundry IQ KB via MCP (kb-pms-* span ks-historical-signals), Eval2 §6
    medical = defs["medical_assessment"]
    stale_med = {**medical, "tools": medical["tools"] + [
        {"type": "azure_ai_search", "index": "historical-signals"},
        {"type": "foundry_iq_knowledge_base", "knowledge_base": "kb-pms-product"},
        {"type": "azure_ai_search", "index": "product-knowledge"}]}
    violations = mod.isolation_violations(stale_med)
    assert len(violations) == 2 and "historical-signals" in violations[0] and "kb-pms-product" in violations[1]

    verifier = defs["medical_verifier"]
    stale = {**verifier, "tools": verifier["tools"] + [{"type": "function", "name": "find_similar_signals"},
                                                       {"type": "azure_ai_search", "index": "historical-signals"}]}
    violations = mod.isolation_violations(stale)
    assert len(violations) == 2 and "find_similar_signals" in violations[0] and "historical-signals" in violations[1]

    # a YAML that declares a history tool for the verifier aborts the deployment before any Azure call
    (tmp_path / "agents").mkdir()
    (tmp_path / "prompts").mkdir()
    (tmp_path / "prompts" / "medical_verifier.md").write_text("prompt", encoding="utf-8")
    yaml_text = (ROOT / "foundry" / "agents" / "medical_verifier.yaml").read_text(encoding="utf-8")
    stale_yaml = yaml_text.replace("tools:\n", "tools:\n  - type: function\n    name: find_similar_signals\n", 1)
    (tmp_path / "agents" / "medical_verifier.yaml").write_text(stale_yaml, encoding="utf-8")
    monkeypatch.setattr(mod, "FOUNDRY", tmp_path)
    with pytest.raises(ValueError, match="find_similar_signals"):
        mod.load_definitions()


def test_build_tools_publishes_only_allowlisted_functions(monkeypatch):
    mod = _script(monkeypatch)
    sdk = types.ModuleType("azure.ai.projects")
    sdk.models = NS(FunctionTool=lambda **kw: NS(**kw))
    monkeypatch.setitem(sys.modules, "azure.ai.projects", sdk)  # azure-ai-projects is not a backend dependency
    tools, notes = mod._build_tools(None, {"backend_name": "medical_verifier",
                                           "tools": [{"type": "function", "name": "find_similar_signals"},
                                                     {"type": "function", "name": "lookup_device"}]})
    assert [t.name for t in tools] == ["lookup_device"] and "agent isolation" in notes[0]


def test_restricted_tools_deny_history_and_statistics_for_verifier(db):
    from app.agents.tools import DbAgentTools, ToolNotAllowedError, restricted_tools

    raw = DbAgentTools(db)
    verifier = restricted_tools("medical_verifier", raw)
    for name in ("find_similar", "event_series", "same_lot_signals", "stats_snapshot", "technical_correlation", "db"):
        assert not hasattr(verifier, name), name
    with pytest.raises(ToolNotAllowedError, match="not allowed for agent 'medical_verifier'"):
        verifier.find_similar({"device_family": "Stent", "imdrf_codes": ["E0514"], "text": "Thrombose"})
    assert verifier.risk_management_hazard("Stent", "E0514")["hazard_id"] == "HAZ-JLD-01"

    correlation = restricted_tools("correlation", raw)
    assert isinstance(correlation.find_similar({"device_family": "Stent", "imdrf_codes": ["E0514"], "text": "x"}), list)
    assert correlation.event_series("Stent", None, None, use_fabric=False)
    assert not hasattr(restricted_tools("medical_verifier", correlation), "find_similar")  # re-wrapping only narrows
    primary = restricted_tools("medical_assessment", raw)
    assert hasattr(primary, "find_similar") and not hasattr(primary, "event_series")


class _Recorder:
    def __init__(self):
        self.calls = []

    def event_series(self, *args, **kwargs):
        self.calls.append(("event_series", args, kwargs))
        return [{"quarter": "2026-Q3", "events": 2}]

    def find_similar(self, query):
        self.calls.append(("find_similar", query))
        return [{"signal_id": "old-1"}]


def test_foundry_function_tools_and_grounding_follow_allowlist():
    from app.agents.foundry import FoundryProvider

    rec = _Recorder()
    assert set(FoundryProvider._function_tools("medical_verifier", rec)) == {"lookup_device", "risk_management_hazard"}
    assert "event_series" not in FoundryProvider._function_tools("medical_assessment", rec)
    assert FoundryProvider._function_tools("unknown_agent", rec) == {}
    ctx = {"device": {"device_family": "Stent"}, "narrative": "Stentthrombose"}
    for agent in ("medical_assessment", "medical_verifier"):
        grounding = FoundryProvider._grounding(agent, dict(ctx), rec)
        assert "event_series" not in grounding and "technical_correlation" not in grounding
    assert rec.calls == []

    grounding = FoundryProvider._grounding("correlation", ctx, rec)
    assert grounding["event_series"] == [{"quarter": "2026-Q3", "events": 2}]
    json.loads(FoundryProvider._function_tools("correlation", rec)["event_series"]("Stent"))
    assert rec.calls == [("event_series", ("Stent", None, None), {"use_fabric": False})] * 2  # backend SQL only


def test_foundry_invoke_refuses_tool_outside_allowlist():
    """A stale live agent version may still declare find_similar_signals - the backend never executes it."""
    from app.agents.foundry import FoundryProvider

    first = NS(id="r1", status="completed", model="gpt-6.1-sol", usage=None, output_text="",
               output=[NS(type="function_call", name="find_similar_signals", call_id="c1",
                          arguments='{"device_family":"Stent","imdrf_codes":"E0514","text":"x"}')])
    final = NS(id="r2", status="completed", model="gpt-6.1-sol", usage=None, output=[],
               output_text=json.dumps({"severity": "SERIOUS", "is_serious": True, "device_related": True,
                                       "causality": "POSSIBLE", "imdrf": {}}))
    calls = []

    class Responses:
        def create(self, **kw):
            calls.append(kw)
            return first if len(calls) == 1 else final

    rec = _Recorder()
    p = FoundryProvider.__new__(FoundryProvider)
    p.openai = NS(responses=Responses())
    p._agents = {"medical_verifier": ("pms-medical-verifier", "3")}
    p._tool_names = {"medical_verifier": {"find_similar_signals", "lookup_device"}}
    out, _ = p._invoke("medical_verifier", {"narrative": "x"}, rec)
    assert out["causality"] == "POSSIBLE" and rec.calls == []
    assert "not allowed for agent medical_verifier" in json.loads(calls[1]["input"][0]["output"])["error"]


def test_run_agent_isolates_verifier_context_and_tools(db, monkeypatch):
    from app.agents.mock import MockProvider
    from app.agents.tools import ToolNotAllowedError, isolate_ctx
    from app.services.pipeline import run_agent

    seen = {}
    original = MockProvider.medical_verifier

    def spy(self, ctx, tools):
        seen.update(ctx=ctx, tools=tools)
        return original(self, ctx, tools)

    monkeypatch.setattr(MockProvider, "medical_verifier", spy)
    case_input = {"narrative": "Stentthrombose drei Tage nach Implantation, Revision erforderlich.",
                  "source": "HOSPITAL", "device": {"device_family": "Stent"}, "extracted": {}, "signal_id": "sig-1",
                  "jurisdiction": "EU"}
    ctx = {**case_input, "precedents": [{"case": "P-1"}], "candidates": {"similar_signals": []},
           "similar_signals": [{"signal_id": "old-1"}], "shared_statistics": {"rate": 1.0},
           "historical_outcomes": ["MIR"], "medical": {"causality": "NOT_RELATED"}}
    run = run_agent(db, "medical_verifier", ctx)
    assert run.output["causality"]
    assert set(seen["ctx"]) == set(case_input) | {"output_language"}
    assert "precedents" in ctx  # the caller's context is not mutated
    with pytest.raises(ToolNotAllowedError):
        seen["tools"].find_similar({"device_family": "Stent"})
    assert not hasattr(seen["tools"], "event_series")
    assert isolate_ctx("correlation", ctx) is ctx  # only blind agents lose context keys


def test_eval_gate_dry_run_uses_the_same_boundary(db, monkeypatch):
    from app.agents.mock import MockProvider
    from app.learning import evalgate, goldset

    seen = {}
    for method in ("medical", "correlation"):
        original = getattr(MockProvider, method)

        def spy(self, ctx, tools, _name=method, _original=original):
            seen[_name] = tools
            return _original(self, ctx, tools)

        monkeypatch.setattr(MockProvider, method, spy)
    twin = next(e for e in goldset.seed_entries() if e["kind"] == "TWIN")
    evalgate.dry_run(db, twin)
    assert hasattr(seen["medical"], "find_similar") and not hasattr(seen["medical"], "event_series")
    assert hasattr(seen["correlation"], "event_series")
