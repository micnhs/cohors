"""Foundry IQ retrieval tool (FOUNDRY_IQ_TOOLS_ENABLED): scope per agent, audit of queries/hits/citations, verifier blindness."""
import json
from types import SimpleNamespace as NS

import pytest

from app.config import reset_settings


@pytest.fixture
def iq(monkeypatch):
    monkeypatch.setenv("FOUNDRY_IQ_TOOLS_ENABLED", "true")
    monkeypatch.setenv("FOUNDRY_IQ_RETRIEVAL", "local")
    reset_settings()
    yield
    monkeypatch.delenv("FOUNDRY_IQ_TOOLS_ENABLED")
    monkeypatch.delenv("FOUNDRY_IQ_RETRIEVAL")
    reset_settings()


def test_toolbox_scope_audit_and_citations(iq):
    from app.agents.kb_retrieval import KnowledgeToolbox, enabled_for

    assert enabled_for("medical_verifier") and not enabled_for("medical_reconciliation") and not enabled_for("correlation")
    kb = KnowledgeToolbox("medical_verifier")
    denied = kb.search("literature", "stent thrombosis")
    assert "error" in denied and kb.calls[-1]["error"]  # denied queries are audited too
    res = kb.search("regulatory", "schwerwiegendes Vorkommnis Tod Meldepflicht")
    assert res["hits"] and all(h["citation"].startswith("KB:") for h in res["hits"])
    assert not any(h["source"] == "historical-signals" for h in res["hits"])
    cid = res["hits"][0]["citation"]
    out = {"rationale": f"Schwerwiegend gemäß [{cid}] und [KB:erfunden-123].", "evidence": []}
    s = kb.summary(out)
    assert s["citations_resolved"] == [cid] and s["citations_unresolved"] == ["KB:erfunden-123"]
    assert s["citation_precision"] == 0.5 and s["queries"][1]["engine"] == "local" and s["queries"][1]["hits"]
    ev = kb.evidence(out)
    assert len(ev) == 1 and ev[0]["citation"] == cid and ev[0]["quote"]


def test_kb_retrieve_drops_historical_signals_source(iq, monkeypatch):
    """kb-pms-regulatory also spans ks-historical-signals (past reporting decisions) - never returned to an agent."""
    import sys
    import types
    import httpx
    from app.agents.kb_retrieval import KnowledgeToolbox

    monkeypatch.setenv("AZURE_SEARCH_ENDPOINT", "https://srch.example")
    monkeypatch.setenv("FOUNDRY_IQ_RETRIEVAL", "kb")
    reset_settings()
    ident = types.ModuleType("azure.identity")
    ident.DefaultAzureCredential = lambda: NS(get_token=lambda *_: NS(token="t"))
    monkeypatch.setitem(sys.modules, "azure", sys.modules.get("azure") or types.ModuleType("azure"))
    monkeypatch.setitem(sys.modules, "azure.identity", ident)
    seen = {}

    def post(url, json=None, headers=None, timeout=None):
        seen.update(url=url, body=json)
        data = {"activity": [{"id": 1, "knowledgeSourceName": "ks-regulatory-corpus"},
                             {"id": 2, "knowledgeSourceName": "ks-historical-signals"}],
                "references": [{"activitySource": 1, "docKey": "mdr-art87", "rerankerScore": 3.1,
                                "sourceData": {"id": "mdr-art87", "title": "MDR Art. 87", "content": "Meldung schwerwiegender Vorkommnisse"}},
                               {"activitySource": 2, "docKey": "hist-9", "rerankerScore": 3.5,
                                "sourceData": {"id": "hist-9", "title": "Historischer Fall", "content": "nicht meldepflichtig"}}]}
        return NS(raise_for_status=lambda: None, json=lambda: data)

    monkeypatch.setattr(httpx, "post", post)
    kb = KnowledgeToolbox("medical_verifier")
    res = kb.search("regulatory", "Meldepflicht Tod")
    assert [h["citation"] for h in res["hits"]] == ["KB:mdr-art87"]
    assert "knowledgebases('kb-pms-regulatory')/retrieve" in seen["url"]
    assert seen["body"]["knowledgeSourceParams"][0]["knowledgeSourceName"] == "ks-regulatory-corpus"
    assert kb.calls[0]["engine"] == "kb"
    monkeypatch.delenv("AZURE_SEARCH_ENDPOINT")


def test_foundry_agent_calls_kb_tool_and_run_is_audited(iq):
    from app.agents.foundry import FoundryProvider

    usage = NS(input_tokens=10, output_tokens=5, output_tokens_details=NS(reasoning_tokens=0))
    calls = []
    answer = {"severity": "DEATH", "is_serious": True, "device_related": "possible", "causality": "possible", "imdrf": {}}

    class Responses:
        def create(self, **kw):
            calls.append(kw)
            if len(calls) == 1:
                return NS(id="r1", status="completed", model="gpt-6.1-sol", usage=usage, output_text="", output=[
                    NS(type="function_call", name="search_knowledge_base", call_id="c1",
                       arguments=json.dumps({"kb": "regulatory", "query": "schwerwiegendes Vorkommnis Tod"}))])
            hit = json.loads(kw["input"][0]["output"])["hits"][0]["citation"]
            return NS(id="r2", status="completed", model="gpt-6.1-sol", usage=usage, output=[],
                      output_text=json.dumps({**answer, "notes": f"Einstufung schwerwiegend [{hit}]"}))

    p = FoundryProvider.__new__(FoundryProvider)
    p.settings = reset_settings()
    p.openai = NS(responses=Responses())
    p._agents = {"medical_verifier": ("pms-medical-verifier", "3")}
    p._tool_names = {"medical_verifier": {"lookup_device", "search_knowledge_base"}}
    run = p._run("medical_verifier", {"device": {"device_family": "CORONARY_STENT"}}, NS())
    assert "search_knowledge_base(kb, query)" in calls[0]["input"][0]["content"]
    kr = run.kb_retrieval
    assert kr["mode"] == "agent_tool" and kr["allowed_kbs"] == ["regulatory", "product"]
    assert kr["queries"][0]["query"] == "schwerwiegendes Vorkommnis Tod" and kr["citations_unresolved"] == []
    assert kr["citations_resolved"] and run.evidence[-1]["citation"] == kr["citations_resolved"][0]


def test_agent_without_declared_tool_and_astra_get_backend_preretrieval(iq, monkeypatch):
    """Not (yet) re-provisioned agent versions and chat-completions models (astra, no tools) get pre-retrieved hits."""
    from app.agents.foundry import FoundryProvider

    monkeypatch.delenv("AGENT_CHAT_COMPLETIONS_MODELS", raising=False)
    seen = {}
    answer = {"outcomes": ["DEATH"], "is_serious": True, "device_related": "probable", "causality": "probable",
              "imdrf": {}, "missing_information": [], "rationale": "kurz"}

    def create(**kw):
        seen.update(kw)
        return NS(id="cc1", model="gpt-6.2-astra", choices=[NS(finish_reason="stop", message=NS(content=json.dumps(answer)))],
                  usage=NS(prompt_tokens=1, completion_tokens=1, completion_tokens_details=NS(reasoning_tokens=0)))

    class Tools:
        def event_series(self, *a):
            return []

    p = FoundryProvider.__new__(FoundryProvider)
    p.settings = reset_settings()
    p.openai = NS(chat=NS(completions=NS(create=create)))
    ctx = {"device": {"device_family": "CORONARY_STENT", "trade_name": "Jelmoran DES"}, "narrative": "Stentthrombose mit Tod"}
    out, meta = p._invoke("medical_assessment", ctx, Tools())
    assert meta["kb"].mode == "backend_preretrieval"
    msg = seen["messages"][1]["content"]
    assert '"kb_retrieval"' in msg and "[KB:<id>]" in msg
    assert {q["kb"] for q in meta["kb"].calls} == {"regulatory", "product", "literature"}
    # Responses-API agent whose version does not declare the tool -> pre-retrieval, no unknown function
    p._tool_names = {"risk_criticality": {"event_series"}}
    assert p._kb_toolbox("risk_criticality", "risk_criticality", "agent").mode == "backend_preretrieval"


def test_flag_off_no_kb_retrieval():
    from app.agents.kb_retrieval import enabled_for

    reset_settings()
    assert not enabled_for("medical_assessment")
