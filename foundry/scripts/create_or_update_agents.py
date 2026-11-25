"""Create or update the PMS agents in an Azure AI Foundry project (6 agents + medical verifier + PSUR reporting).

Foundry Agent Service, azure-ai-projects 2.x: every run publishes a new version of the prompt agent ``pms-<agent>``
(model, instructions, reasoning effort, tools); the backend references the latest version via the Responses API.

  python foundry/scripts/create_or_update_agents.py --dry-run          # resolve + print definitions, no Azure calls
  python foundry/scripts/create_or_update_agents.py                    # create/update all agents
  python foundry/scripts/create_or_update_agents.py --agent medical_assessment
  python foundry/scripts/create_or_update_agents.py --sync-prompts     # only copy prompts into backend/app/agents/prompts

Environment (Workstream D contract): AZURE_AI_PROJECT_ENDPOINT, AGENT_MODEL_<NAME> / AGENT_REASONING_<NAME>
(INTAKE, MEDICAL, MEDICAL_VERIFIER, CORRELATION, RISK, REPORTING, REPORTING_PSUR; deployment name = model name),
AZURE_SEARCH_CONNECTION_NAME, AZURE_SEARCH_HISTORICAL_INDEX, AZURE_SEARCH_KB_REGULATORY, AZURE_SEARCH_KB_PRODUCT,
FABRIC_DATA_AGENT_ENABLED (backend tool query_pms_analytics), FABRIC_DATA_AGENT_OBO_ENABLED (hosted fabric_dataagent tool,
identity passthrough - only without the backend tool), FABRIC_DATA_AGENT_CONNECTION_NAME. Authentication:
DefaultAzureCredential (az login / UAMI).

Agents are matched by name (``pms-<agent>``), the same lookup the backend uses (backend/app/agents/foundry.py).
Function tool schemas come from backend/app/agents/function_schemas.py; the backend executes the calls. Agent isolation:
every declared function tool must be in the agent's allowlist (``AGENT_FUNCTION_TOOLS`` there) and the Medical Verifier
may not declare hosted tools other than the normative AI Search indexes - otherwise the script aborts before any Azure
call.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

import yaml

FOUNDRY = Path(__file__).resolve().parents[1]
ROOT = FOUNDRY.parent
BACKEND_PROMPTS = ROOT / "backend" / "app" / "agents" / "prompts"
_VAR = re.compile(r"\$\{([A-Z0-9_]+)(?::-([^}]*))?\}")
KB_TOOL_INDEXES = ("regulatory-corpus", "product-knowledge", "literature")
# hosted tools a blind agent (Medical Verifier) may keep: normative corpora only
BLIND_AGENT_INDEXES = ("regulatory-corpus", "product-knowledge")


def _resolve(value):
    if isinstance(value, str):
        return _VAR.sub(lambda m: os.getenv(m.group(1)) or (m.group(2) or ""), value)
    if isinstance(value, list):
        return [_resolve(v) for v in value]
    if isinstance(value, dict):
        return {k: _resolve(v) for k, v in value.items()}
    return value


def _truthy(name: str) -> bool:
    return (os.getenv(name) or "").lower() in ("1", "true", "yes", "on")


def load_definitions(only: list[str] | None = None) -> list[dict]:
    """Resolved agent definitions; raises ``ValueError`` if a YAML violates the agent isolation (see
    ``isolation_violations``) - checked on the declared tools, independent of feature flags."""
    defs, violations = [], []
    for p in sorted((FOUNDRY / "agents").glob("*.yaml")):
        d = _resolve(yaml.safe_load(p.read_text(encoding="utf-8")))
        if only and d["backend_name"] not in only:
            continue
        violations += [f"{p.name}: {v}" for v in isolation_violations(d)]
        d["instructions"] = (p.parent / d["instructions_file"]).resolve().read_text(encoding="utf-8")
        tools = []
        for t in d.get("tools") or []:
            if t.get("enabled_if") and not _truthy(t["enabled_if"]):
                continue
            if t["type"] == "fabric_dataagent" and not t.get("connection"):
                continue
            tools.append(t)
        if any(t.get("name") == "search_knowledge_base" for t in tools):
            # FOUNDRY_IQ_TOOLS_ENABLED: the audited backend tool replaces hosted KB/index retrieval of the same corpora
            # (hosted MCP/AI Search calls are invisible to the backend and cannot be written to the ledger)
            tools = [t for t in tools if not (t["type"] == "foundry_iq_knowledge_base" or (
                t["type"] == "azure_ai_search" and t.get("index") in KB_TOOL_INDEXES))]
        if any(t.get("name") == "query_pms_analytics" for t in tools):
            # FABRIC_DATA_AGENT_ENABLED: pipeline runs have no user token for identity passthrough (OBO); the audited
            # backend tool (app identity) replaces the hosted Fabric data agent tool on the published agent version
            tools = [t for t in tools if t["type"] != "fabric_dataagent"]
        d["tools"] = tools
        defs.append(d)
    if violations:
        raise ValueError("agent isolation violated (allowlist: backend/app/agents/function_schemas.py "
                         "AGENT_FUNCTION_TOOLS):\n  " + "\n  ".join(violations))
    return defs


def isolation_violations(d: dict) -> list[str]:
    """Agent isolation (API contract Eval2 §2): function tools outside the backend allowlist of the agent and, for blind
    agents (Medical Verifier), every hosted tool except the normative AI Search indexes (no historical signals,
    precedent-spanning Foundry IQ KBs or Fabric). Other medical agents must not attach the hosted historical-signals
    index or a Foundry IQ KB via MCP (kb-pms-* span ks-historical-signals): similar signals reach them only via the
    sanitized backend tool (API contract Eval2 §6)."""
    fs = _load_backend_module("function_schemas")
    agent, declared = d["backend_name"], d.get("tools") or []
    allowed = fs.allowed_function_tools(agent)
    out = [f"function tool '{t.get('name')}' is not allowed for agent {agent} (allowlist {list(allowed)})"
           for t in declared if t["type"] == "function" and t.get("name") not in allowed]
    if agent in fs.BLIND_AGENTS:
        out += [f"hosted tool {t['type']} {t.get('index') or t.get('knowledge_base') or ''} is not allowed for the "
                f"blind agent {agent}" for t in declared if t["type"] != "function"
                and not (t["type"] == "azure_ai_search" and t.get("index") in BLIND_AGENT_INDEXES)]
    elif agent in fs.MEDICAL_AGENTS:
        historical = {"historical-signals", os.getenv("AZURE_SEARCH_HISTORICAL_INDEX") or "historical-signals"}
        out += [f"hosted tool {t['type']} {t.get('index') or t.get('knowledge_base') or ''} is not allowed for the "
                f"medical agent {agent} (similar signals only via find_similar_signals)" for t in declared
                if t["type"] == "foundry_iq_knowledge_base" or (t["type"] == "azure_ai_search" and t.get("index") in historical)]
    return out


def sync_prompts() -> None:
    """Copy foundry/prompts into the backend image context (azd builds ./backend only)."""
    BACKEND_PROMPTS.mkdir(parents=True, exist_ok=True)
    for p in (FOUNDRY / "prompts").glob("*.md"):
        shutil.copyfile(p, BACKEND_PROMPTS / p.name)
    print(f"prompts synced -> {BACKEND_PROMPTS.relative_to(ROOT)}")


def _connection_id(project, name: str | None) -> str | None:
    if not name:
        return None
    try:
        return project.connections.get(name).id
    except Exception:  # noqa: BLE001 - connection not (yet) created
        return None


def kb_mcp_url(kb: str) -> str:
    endpoint = (os.getenv("AZURE_SEARCH_ENDPOINT") or "").rstrip("/")
    return f"{endpoint}/knowledgebases/{kb}/mcp?api-version={os.getenv('FOUNDRY_IQ_API_VERSION', '2025-11-01-preview')}"


def _load_backend_module(name: str):
    """Load a dependency-free backend module (single source of truth shared with the running backend)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(f"pms_backend_{name}", ROOT / "backend" / "app" / "agents" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[f"pms_backend_{name}"] = mod  # dataclasses resolve annotations via sys.modules
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def _profiles():
    return _load_backend_module("profiles")


def _function_schemas() -> dict:
    """Function tool schemas (executed by backend/app/agents/foundry.py)."""
    return _load_backend_module("function_schemas").FUNCTION_TOOLS


def _build_tools(project, d: dict):
    """Map the YAML tools to Foundry prompt-agent tools (azure-ai-projects 2.x).

    * ``function``: schema from backend/app/agents/function_schemas.py; the backend executes the calls. Only tools in
      the agent's allowlist (``AGENT_FUNCTION_TOOLS``, agent isolation) are published.
    * ``foundry_iq_knowledge_base``: the Foundry IQ knowledge base is attached as MCP tool (``knowledge_base_retrieve``)
      via a RemoteTool project connection (ProjectManagedIdentity), see
      https://learn.microsoft.com/azure/foundry/agents/how-to/foundry-iq-connect. If that connection does not exist,
      the underlying knowledge-source index is attached through the AI Search connection instead.
    * ``azure_ai_search``: one AI Search index per agent; further indexes are reported.
    * ``fabric_dataagent``: Fabric data agent (preview tool) if the project connection exists.
    """
    from azure.ai.projects import models as m  # type: ignore

    schemas = _function_schemas()
    allowed = _load_backend_module("function_schemas").allowed_function_tools(d["backend_name"])
    definitions, notes, indexes = [], [], []
    for t in d["tools"]:
        if t["type"] == "function":
            sch = schemas.get(t["name"])
            if t["name"] not in allowed:
                notes.append(f"function '{t['name']}' not allowed for agent {d['backend_name']} (agent isolation) "
                             "- skipped")
            elif sch:
                definitions.append(m.FunctionTool(name=t["name"], description=sch["description"],
                                                  parameters=sch["parameters"], strict=False))
            else:
                notes.append(f"function '{t['name']}' has no schema in function_schemas.py - skipped")
        elif t["type"] == "foundry_iq_knowledge_base":
            conn_id = _connection_id(project, t.get("connection"))
            if conn_id and os.getenv("AZURE_SEARCH_ENDPOINT"):
                definitions.append(m.MCPTool(server_label=t["knowledge_base"].replace("-", "_"),
                                             server_url=kb_mcp_url(t["knowledge_base"]), project_connection_id=conn_id,
                                             allowed_tools=["knowledge_base_retrieve"], require_approval="never"))
                notes.append(f"Foundry IQ KB '{t['knowledge_base']}' via MCP (connection {t['connection']})")
            else:
                indexes.append({"connection": t["fallback_connection"], "index": t["fallback_index"],
                                "query_type": "vector_semantic_hybrid", "top_k": 5})
                notes.append(f"KB '{t['knowledge_base']}': MCP connection '{t.get('connection')}' missing -> "
                             f"index '{t['fallback_index']}'")
        elif t["type"] == "azure_ai_search":
            indexes.append(t)
        elif t["type"] == "fabric_dataagent":
            conn_id = _connection_id(project, t["connection"])
            if conn_id:
                definitions.append(m.MicrosoftFabricPreviewTool(fabric_dataagent_preview=m.FabricDataAgentToolParameters(
                    project_connections=[m.ToolProjectConnection(project_connection_id=conn_id)])))
            else:
                notes.append(f"Fabric connection '{t['connection']}' not found - skipped")
    if indexes and not _truthy("FOUNDRY_DISABLE_SEARCH_TOOL"):
        t = indexes[0]
        conn_id = _connection_id(project, t["connection"])
        if conn_id:
            definitions.append(m.AzureAISearchTool(azure_ai_search=m.AzureAISearchToolResource(indexes=[m.AISearchIndexResource(
                project_connection_id=conn_id, index_name=t["index"], query_type=t.get("query_type", "vector_semantic_hybrid"),
                top_k=int(t.get("top_k", 5)))])))
        else:
            notes.append(f"AI Search connection '{t['connection']}' not found - index '{t['index']}' skipped")
        notes += [f"search index '{x['index']}' not attached (1 index per agent; reached via backend tools)"
                  for x in indexes[1:]]
    return definitions, notes


def apply(defs: list[dict]) -> None:
    from azure.ai.projects import AIProjectClient  # type: ignore
    from azure.ai.projects.models import PromptAgentDefinition, Reasoning  # type: ignore
    from azure.identity import DefaultAzureCredential  # type: ignore

    endpoint = os.getenv("AZURE_AI_PROJECT_ENDPOINT")
    if not endpoint:
        sys.exit("AZURE_AI_PROJECT_ENDPOINT is not set (azd env get-values)")
    project = AIProjectClient(endpoint=endpoint, credential=DefaultAzureCredential())
    for d in defs:
        tools, notes = _build_tools(project, d)
        # reasoning effort is part of the agent version (the service rejects per-request overrides for agents)
        kwargs = dict(model=d["model"], instructions=d["instructions"], tools=tools or None,
                      text={"format": {"type": d.get("response_format", "json_object")}})
        effort = d.get("reasoning_effort")
        if d["model"] in _profiles().chat_completions_models():
            # the Responses API rejects reasoning.effort for this model; the backend invokes it via Chat Completions
            # (reasoning_effort there) - the agent version documents prompt/tools and serves playground/evals
            notes.append(f"model {d['model']}: backend invokes via Chat Completions (reasoning {effort}); "
                         "agent version without reasoning.effort")
            effort = None
        if effort:
            kwargs["reasoning"] = Reasoning(effort=effort)
        if d.get("temperature") is not None:
            kwargs["temperature"] = d["temperature"]
        v = project.agents.create_version(
            agent_name=d["name"], definition=PromptAgentDefinition(**kwargs), description=d["description"][:512],
            metadata={"version": d["version"], "backend_name": d["backend_name"],
                      "reasoning_effort": effort or "model-default"})
        print(f"{d['name']} -> version {v.version} (agent v{d['version']}, {d['model']}, reasoning {effort or 'model-default'}, "
              f"{len(tools)} tools)")
        for n in notes:
            print(f"   note: {n}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--agent", action="append", help="backend agent name, e.g. medical_assessment (repeatable)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--sync-prompts", action="store_true", help="only sync prompts into backend/app/agents/prompts")
    a = ap.parse_args()
    sync_prompts()
    if a.sync_prompts:
        return
    defs = load_definitions(a.agent)
    if a.dry_run:
        for d in defs:
            print(json.dumps({**d, "instructions": f"<{len(d['instructions'])} chars>"}, ensure_ascii=False, indent=2))
        return
    apply(defs)


if __name__ == "__main__":
    main()
