"""AGENT_PROVIDER=foundry – Azure AI Foundry Agent Service (azure-ai-projects 2.x prompt agents, Responses API).

* Agents are created/updated by ``foundry/scripts/create_or_update_agents.py`` (name = ``pms-<agent>``) with the
  system prompts from ``foundry/prompts`` and the hosted tools (Content Understanding via function tool,
  AI Search / Foundry IQ knowledge bases, Fabric data agent).
* The deterministic function tools (device lookup, similarity, statistics, risk file; schemas in ``function_schemas``)
  are declared on the agent version and executed by the backend (function-call loop), so numbers and MDR criticality
  are never produced by the LLM.
* Risk & criticality: deterministic computation (stats + rule pack) is authoritative; the LLM adds a narrative and its
  own category opinion, which can only make the proposal stricter (conservative resolution, ``consensus``).
* Model + reasoning effort per agent from ``AGENT_MODEL_<NAME>`` / ``AGENT_REASONING_<NAME>`` (``profiles``), both part
  of the agent version (the service rejects per-request overrides when an agent is referenced); the Medical Verifier (second opinion) runs independently on its own model.
* Every output is JSON-validated; any failure raises ``AgentError`` -> pipeline fail-safe (manual assessment).
"""
from __future__ import annotations

import json
import logging
from typing import Any, Callable

from .. import rules
from ..config import get_settings
from .base import AGENT_VERSIONS, AgentError, AgentRun, Timer, load_prompt, prompt_hash
from . import consensus, fabric_retrieval, kb_retrieval, rationale
from .mock import MockProvider, _extraction_block
from .function_schemas import allowed_function_tools, function_tool_dicts
from .tools import TOOL_METHODS
from ..i18n import L, output_language_instruction
from .profiles import model_profile

log = logging.getLogger(__name__)

# Keys the LLM itself must deliver. Intake and correlation merge the LLM output over deterministic results
# (redaction, dedup key, device lookup, similarity), so only the LLM's own contribution is required there.
REQUIRED_KEYS = {
    "signal_intake": {"extracted_fields"},
    "medical_assessment": {"outcomes", "is_serious", "device_related", "causality", "imdrf", "missing_information"},
    "medical_verifier": {"severity", "is_serious", "device_related", "causality", "imdrf"},
    "medical_reconciliation": {"analysis", "proposed_changes"},
    "correlation": set(),
    "regulatory_reporting": set(),
}
MAX_TOOL_ROUNDS = 8
# Foundry agent name per model profile (the PSUR conclusion uses its own agent bound to the PSUR model)
AGENT_FOR_PROFILE = {"regulatory_reporting_psur": "regulatory_reporting"}


def _extract_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("no JSON object in agent response")
    return json.loads(text[start: end + 1])


class FoundryProvider:
    name = "foundry"

    def __init__(self) -> None:
        s = get_settings()
        if not s.ai_project_endpoint:
            raise RuntimeError("AGENT_PROVIDER=foundry requires AZURE_AI_PROJECT_ENDPOINT")
        from azure.ai.projects import AIProjectClient  # type: ignore
        from azure.identity import DefaultAzureCredential

        self.settings = s
        self.project = AIProjectClient(endpoint=s.ai_project_endpoint, credential=DefaultAzureCredential())
        self.openai = self.project.get_openai_client()
        self._agents: dict[str, tuple[str, str]] = {}
        self._fallback = MockProvider()

    # ------------------------------------------------------------------ helpers
    def _agent_ref(self, profile: str) -> tuple[str, str]:
        """(name, version) of the Foundry prompt agent ``pms-<profile>`` (latest version). Created with the profile's
        model + reasoning effort if missing; create_or_update_agents.py is the authoritative way to provision them."""
        if profile not in self._agents:
            name = f"pms-{profile.replace('_', '-')}"
            try:
                details = self.project.agents.get(agent_name=name)
                version = str(details.versions.latest.version)
                self._declared_tools()[profile] = {getattr(t, "name", None) or (t.get("name") if isinstance(t, dict) else None)
                                                  for t in (getattr(details.versions.latest.definition, "tools", None) or [])}
            except Exception as exc:  # noqa: BLE001
                if "not found" not in str(exc).lower() and "404" not in str(exc):
                    raise
                from azure.ai.projects.models import PromptAgentDefinition, Reasoning  # type: ignore

                prof = model_profile(profile)
                allowed = allowed_function_tools(AGENT_FOR_PROFILE.get(profile, profile))
                names = tuple(n for n in allowed if n in TOOL_METHODS)
                v = self.project.agents.create_version(
                    agent_name=name, metadata={"profile": profile, "reasoning_effort": prof.reasoning_effort},
                    definition=PromptAgentDefinition(
                        model=prof.deployment, instructions=load_prompt(AGENT_FOR_PROFILE.get(profile, profile)),
                        reasoning=Reasoning(effort=prof.reasoning_effort), tools=function_tool_dicts(names) or None,
                        text={"format": {"type": "json_object"}}))
                version = str(v.version)
                self._declared_tools()[profile] = set(names)
            self._agents[profile] = (name, version)
        return self._agents[profile]

    def _declared_tools(self) -> dict[str, set]:
        if not hasattr(self, "_tool_names"):
            self._tool_names: dict[str, set] = {}
        return self._tool_names

    def _kb_toolbox(self, agent_name: str, profile: str, invocation: str) -> "kb_retrieval.KnowledgeToolbox | None":
        """Foundry IQ toolbox if enabled for the agent. Agent tool only if the agent version declares
        ``search_knowledge_base`` (create_or_update_agents.py with FOUNDRY_IQ_TOOLS_ENABLED); otherwise - and for
        chat-completions models without tool support - the backend pre-retrieves (same audit record)."""
        if (not kb_retrieval.enabled_for(agent_name)
                or "search_knowledge_base" not in allowed_function_tools(agent_name)):
            return None
        declared = self._declared_tools().get(profile)
        as_tool = invocation == "agent" and declared is not None and "search_knowledge_base" in declared
        return kb_retrieval.KnowledgeToolbox(agent_name, "agent_tool" if as_tool else "backend_preretrieval")

    def _fabric_toolbox(self, agent_name: str, profile: str, invocation: str, tools) -> "fabric_retrieval.FabricToolbox | None":
        """Fabric PMS-analytics toolbox (FABRIC_DATA_AGENT_ENABLED; correlation + risk only, never the verifier).
        Agent tool if the agent version declares ``query_pms_analytics``, else backend pre-retrieval (astra)."""
        if (not fabric_retrieval.enabled_for(agent_name)
                or "query_pms_analytics" not in allowed_function_tools(agent_name)):
            return None
        declared = self._declared_tools().get(profile)
        as_tool = invocation == "agent" and declared is not None and "query_pms_analytics" in declared
        return fabric_retrieval.FabricToolbox(agent_name, "agent_tool" if as_tool else "backend_preretrieval", tools)

    @staticmethod
    def _function_tools(agent_name: str, tools) -> dict[str, Callable[..., str]]:
        """Backend-executed function tools of one agent - only those in its allowlist (agent isolation)."""
        def lookup_device(text: str, udi_di: str = "", lot_number: str = "") -> str:
            return json.dumps(tools.lookup_device(text, udi_di or None, lot_number or None))

        def find_similar_signals(device_family: str, imdrf_codes: str, text: str, lot_id: str = "") -> str:
            return json.dumps(tools.find_similar({"device_family": device_family, "lot_id": lot_id or None,
                                                  "imdrf_codes": [c for c in imdrf_codes.split(",") if c], "text": text}))

        def event_series(device_family: str, imdrf_code: str = "") -> str:
            return json.dumps(tools.event_series(device_family, imdrf_code or None, None, use_fabric=False))

        def risk_management_hazard(device_family: str, imdrf_code: str) -> str:
            return json.dumps(tools.risk_management_hazard(device_family, imdrf_code))

        def get_product_technical_data(product: str, lot_number: str = "") -> str:
            return json.dumps(tools.get_product_technical_data(product, lot_number or None), ensure_ascii=False, default=str)

        def search_technical_docs(query: str, product: str = "") -> str:
            return json.dumps(tools.search_technical_docs(query, product or None), ensure_ascii=False, default=str)

        allowed = allowed_function_tools(agent_name)
        return {f.__name__: f for f in (lookup_device, find_similar_signals, event_series, risk_management_hazard,
                                        get_product_technical_data, search_technical_docs) if f.__name__ in allowed}

    @staticmethod
    def _grounding(agent_name: str, ctx: dict, tools) -> dict:
        """Pre-computed results of the agent's allowlisted function tools for the chat-completions path (no tool calling
        there). Statistics only for agents allowed to use ``event_series`` and only from the backend SQL calculation."""
        from .tools import RISK_MANAGEMENT

        device = ctx.get("device") or {}
        family = device.get("device_family")
        if not family:
            return {}
        allowed = allowed_function_tools(agent_name)
        out = {"risk_management_file": {code: h for (fam, code), h in RISK_MANAGEMENT.items() if fam == family}}
        if "event_series" in allowed and not ctx.get("shared_statistics"):
            out["event_series"] = (tools.event_series(family, None, None, use_fabric=False) or [])[-12:]
        # otherwise counts/rates only come from ctx.shared_statistics (agents 3 and 4); medical agents get none
        if "get_product_technical_data" not in allowed:
            return out
        # product database: technical correlation (hazard -> component -> DV test -> lot QA) for correlation/risk agents
        known = ((ctx.get("candidates") or {}).get("technical_correlation")
                 or (ctx.get("correlation") or {}).get("technical_correlation"))
        if known is None and ctx.get("medical") is not None:
            known = tools.technical_correlation(device, ctx.get("medical"), ctx.get("narrative"), ctx.get("source"))
        if known:
            out["technical_correlation"] = known
        if ctx.get("medical") is not None and device.get("lot_number"):
            lot = (tools.get_product_technical_data(device.get("device_id") or device.get("trade_name") or "",
                                                    device["lot_number"]) or {}).get("lotQa")
            if lot:
                out["lot_qa_record"] = lot
        return out

    def _invoke_chat(self, agent_name: str, ctx: dict, tools, prof, kb=None, fab=None) -> tuple[dict, dict]:
        """Foundry Chat Completions with reasoning effort for models that do not work on the Agent Service."""
        grounding = self._grounding(agent_name, ctx, tools)
        if kb is not None:
            grounding["kb_retrieval"] = kb.preretrieve(ctx)
        if fab is not None:
            grounding["fabric_analytics"] = fab.preretrieve(ctx)
        content = ("Input (JSON):\n" + json.dumps(ctx, ensure_ascii=False, default=str)
                   + ("\nTool-Ergebnisse (deterministisch, vom Backend vorberechnet):\n"
                      + json.dumps(grounding, ensure_ascii=False, default=str) if grounding else "")
                   + (kb.instruction() if kb is not None else "")
                   + (fab.instruction() if fab is not None else "")
                   + "\nAntworte ausschließlich mit einem JSON-Objekt gemäß Output-Schema."
                   + output_language_instruction(ctx.get("output_language")))
        try:
            resp = self.openai.chat.completions.create(
                model=prof.deployment, reasoning_effort=prof.reasoning_effort, response_format={"type": "json_object"},
                messages=[{"role": "system", "content": load_prompt(AGENT_FOR_PROFILE.get(prof.key, prof.key))},
                          {"role": "user", "content": content}])
        except Exception as exc:  # noqa: BLE001
            raise AgentError(agent_name, f"Foundry chat completion failed: {str(exc)[:300]}") from exc
        choice = resp.choices[0]
        if choice.finish_reason != "stop":
            raise AgentError(agent_name, f"chat completion finish_reason {choice.finish_reason}")
        u = resp.usage
        details = getattr(u, "completion_tokens_details", None)
        usage = {"input_tokens": getattr(u, "prompt_tokens", 0) or 0, "output_tokens": getattr(u, "completion_tokens", 0) or 0,
                 "reasoning_tokens": getattr(details, "reasoning_tokens", 0) or 0}
        return choice.message.content or "", {"model": getattr(resp, "model", None) or prof.deployment, "usage": usage,
                                              "foundry_agent": f"chat:{prof.deployment}", "response_id": resp.id}

    def _invoke(self, agent_name: str, ctx: dict, tools, profile: str | None = None) -> tuple[dict, dict]:
        """One agent run via the Responses API (``agent_reference``); function calls are executed here and fed back
        with ``previous_response_id`` until the agent returns its final JSON answer."""
        prof = model_profile(profile or agent_name)
        if prof.invocation == "chat_completions":
            kb = self._kb_toolbox(agent_name, prof.key, prof.invocation)
            fab = self._fabric_toolbox(agent_name, prof.key, prof.invocation, tools)
            text, meta = self._invoke_chat(agent_name, ctx, tools, prof, kb, fab)
            return self._validate(agent_name, text), {**meta, "profile": prof, "kb": kb, "fabric": fab}
        name, version = self._agent_ref(prof.key)
        ref = {"agent_reference": {"name": name, "version": version, "type": "agent_reference"}}
        functions = self._function_tools(agent_name, tools)
        kb = self._kb_toolbox(agent_name, prof.key, prof.invocation)
        kb_context = ""
        if kb is not None and kb.mode == "agent_tool":
            functions["search_knowledge_base"] = kb.as_function()
        elif kb is not None:
            kb_context = ("\nWissensbasis-Treffer (kb_retrieval):\n"
                          + json.dumps(kb.preretrieve(ctx), ensure_ascii=False, default=str))
        fab = self._fabric_toolbox(agent_name, prof.key, prof.invocation, tools)
        if fab is not None and fab.mode == "agent_tool":
            functions["query_pms_analytics"] = fab.as_function()
        elif fab is not None:
            kb_context += ("\nPMS-Analytik (fabric_analytics):\n"
                           + json.dumps(fab.preretrieve(ctx), ensure_ascii=False, default=str))
        usage = {"input_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0}
        from ..learning import overlay

        content = ("Input (JSON):\n" + json.dumps(ctx, ensure_ascii=False, default=str)
                   + kb_context + (kb.instruction() if kb is not None else "")
                   + (fab.instruction() if fab is not None else "")
                   + overlay.prompt_suffix(agent_name)  # released learning-loop snippets (agent instructions are baked)
                   + "\nAntworte ausschließlich mit einem JSON-Objekt gemäß Output-Schema."
                   + output_language_instruction(ctx.get("output_language")))
        try:
            resp = self.openai.responses.create(input=[{"role": "user", "content": content}], extra_body=ref)
            for _ in range(MAX_TOOL_ROUNDS):
                u = getattr(resp, "usage", None)
                if u:
                    usage["input_tokens"] += u.input_tokens or 0
                    usage["output_tokens"] += u.output_tokens or 0
                    details = getattr(u, "output_tokens_details", None)
                    usage["reasoning_tokens"] += getattr(details, "reasoning_tokens", 0) or 0
                calls = [o for o in (resp.output or []) if getattr(o, "type", None) == "function_call"]
                if not calls:
                    break
                outputs = []
                for c in calls:
                    if c.name not in allowed_function_tools(agent_name):
                        # agent isolation: a tool declared on a stale agent version is never executed
                        log.warning("agent isolation: %s requested tool %s outside its allowlist - not executed",
                                    agent_name, c.name)
                        result = json.dumps({"error": f"tool {c.name} is not allowed for agent {agent_name} "
                                                      "(agent isolation)"})
                        outputs.append({"type": "function_call_output", "call_id": c.call_id, "output": result})
                        continue
                    fn = functions.get(c.name)
                    try:
                        result = fn(**json.loads(c.arguments or "{}")) if fn else json.dumps({"error": f"unknown tool {c.name}"})
                    except Exception as exc:  # noqa: BLE001 - tool errors are reported back to the model
                        result = json.dumps({"error": str(exc)[:300]})
                    outputs.append({"type": "function_call_output", "call_id": c.call_id, "output": result})
                resp = self.openai.responses.create(input=outputs, previous_response_id=resp.id, extra_body=ref)
            else:
                raise AgentError(agent_name, f"more than {MAX_TOOL_ROUNDS} tool rounds")
        except AgentError:
            raise
        except Exception as exc:  # noqa: BLE001 - service/HTTP errors -> fail-safe
            raise AgentError(agent_name, f"Foundry call failed: {str(exc)[:300]}") from exc
        if getattr(resp, "status", None) != "completed":
            raise AgentError(agent_name, f"response status {resp.status}: {getattr(resp, 'incomplete_details', None) or getattr(resp, 'error', None)}")
        out = self._validate(agent_name, resp.output_text or "")
        meta = {"model": getattr(resp, "model", None) or prof.deployment, "profile": prof, "usage": usage,
                "foundry_agent": f"{name}:{version}", "response_id": resp.id, "kb": kb, "fabric": fab}
        return out, meta

    @staticmethod
    def _validate(agent_name: str, text: str) -> dict:
        try:
            out = _extract_json(text)
        except Exception as exc:  # noqa: BLE001
            raise AgentError(agent_name, f"invalid JSON output: {exc}") from exc
        missing = REQUIRED_KEYS.get(agent_name, set()) - set(out)
        if missing:
            raise AgentError(agent_name, f"output misses keys {sorted(missing)}")
        return out

    def _run(self, agent_name: str, ctx: dict, tools, ruleset: str | None = None,
             post: Callable[[dict], dict] | None = None, profile: str | None = None) -> AgentRun:
        with Timer() as t:
            out, meta = self._invoke(agent_name, ctx, tools, profile)
            if post:
                out = post(out)
        prof = meta["profile"]
        kb, fab = meta.get("kb"), meta.get("fabric")
        evidence = out.get("evidence", []) if isinstance(out.get("evidence"), list) else []
        evidence = evidence + (fab.evidence(out) if fab is not None else [])
        return AgentRun(agent_name=agent_name, agent_version=AGENT_VERSIONS[agent_name], provider=self.name,
                        model=meta["model"], model_version=meta["model"], prompt_hash=prompt_hash(agent_name),
                        ruleset_version=ruleset, kb_snapshot=self.settings.kb_snapshot, output=out,
                        evidence=evidence + (kb.evidence(out) if kb is not None else []),
                        confidence=out.get("confidence"), duration_ms=t.ms,
                        deployment=prof.deployment, reasoning_effort=prof.reasoning_effort, invocation=prof.invocation,
                        foundry_agent=meta["foundry_agent"], usage=meta["usage"],
                        kb_retrieval=kb.summary(out) if kb is not None else None,
                        fabric_retrieval=fab.summary(out) if fab is not None else None)

    # ------------------------------------------------------------------ agents
    def intake(self, ctx: dict, tools) -> AgentRun:
        # Text/PDF text/EML: the LLM extracts the fields (value, confidence, quote). Scans/images were already converted to
        # text by Content Understanding or LLM vision (app.extraction); "manual" documents are not sent to the LLM.
        base = self._fallback.intake(ctx, tools)  # deterministic PII redaction, dedup key, device lookup
        extraction_in = ctx["signal"].get("extraction") or {}
        if extraction_in.get("method") == "manual":
            return base

        def merge(out: dict) -> dict:
            merged = dict(base.output)
            fields = {k: dict(v) for k, v in base.output["extracted_fields"].items()}
            for name, item in (out.get("extracted_fields") or {}).items():
                if name not in fields or not isinstance(item, dict) or item.get("value") in (None, ""):
                    continue
                keep_base = fields[name]["confidence"] >= 1.0 or (extraction_in.get("method") == "cu"
                                                                  and fields[name]["confidence"] > float(item.get("confidence") or 0))
                if not keep_base:
                    fields[name] = {"value": item["value"], "confidence": round(min(max(float(item.get("confidence") or 0.5), 0), 1), 2),
                                    "quote": item.get("quote")}
            merged["extracted_fields"] = fields
            llm_extracted = {k: fields[k]["value"] for k in ("udi_di", "lot_number", "event_date", "patient_age", "patient_sex")
                             if fields[k]["value"] is not None}
            merged["extracted"] = {**base.output["extracted"], **{k: v for k, v in (out.get("extracted") or {}).items() if v},
                                   **llm_extracted}
            merged["llm_classification"] = {k: out.get(k) for k in ("source", "triage_priority") if k in out}
            return merged

        try:
            run = self._run("signal_intake", {"signal": {**ctx["signal"], "narrative": base.output["redacted_narrative"],
                                                         "document_text": None}, "device_candidate": base.output["device"]},
                            tools, post=merge)
        except AgentError as exc:
            # LLM extraction failed -> keep the deterministic extraction (regex/master data) instead of failing the case;
            # the fallback is visible in the extraction block and the ledger (AGENT_RUN payload.extraction).
            log.warning("intake LLM failed, deterministic fallback: %s", exc)
            base.output["extraction"] = {**(base.output.get("extraction") or {}), "fallback": "deterministic",
                                         "llmError": str(exc)[:300]}
            return base
        fields = run.output["extracted_fields"]
        run.output["extraction"] = _extraction_block({**extraction_in, "model": extraction_in.get("model")
                                                      if extraction_in.get("method") == "llm_vision" else run.model},
                                                     fields, run.model, run.model_version)
        run.output["extraction_confidence"] = run.output["extraction"]["overallConfidence"]
        run.confidence = run.output["extraction_confidence"]
        return run

    def medical(self, ctx: dict, tools) -> AgentRun:
        def complete(out: dict) -> dict:
            # LLM writes the rationale; if missing/too short, the deterministic structured rationale is used (fail-safe)
            if isinstance(out.get("rationale"), str) and len(out["rationale"]) >= 400:
                out["rationale_origin"] = "llm"
                if not isinstance(out.get("rationale_sections"), list):
                    out["rationale_sections"] = [{"title": L(ctx.get("output_language"), "Medizinisch-technische Begründung",
                                                                "Medical-technical rationale"),
                                                  "content": out["rationale"],
                                                  "citations": out.get("citations") or []}]
            else:
                out["rationale"], out["rationale_sections"] = rationale.build(ctx, out, tools, out.get("evidence"),
                                                                          lang=ctx.get("output_language"))
                out["rationale_origin"] = "deterministic_fallback"
            out.setdefault("reportability_tendency", consensus.reportability_tendency(out))
            out["implied_category"] = consensus.implied_category(out)
            raw = list(out.get("spht_indicators") or [])
            out["spht_indicators"], out["spht_review_notes"] = rules.split_spht_indicators(
                raw, out.get("spht_review_notes"))
            if len(out["spht_indicators"]) != len(raw):
                out["spht_indicators_reclassified"] = [i for i in raw if i not in out["spht_indicators"]]
            return out

        return self._run("medical_assessment", ctx, tools, post=complete)

    def medical_verifier(self, ctx: dict, tools) -> AgentRun:
        """Independent second opinion (own model/prompt, no access to the primary assessment)."""
        def complete(out: dict) -> dict:
            out["reportability_tendency"] = out.get("reportability_tendency") or consensus.reportability_tendency(out)
            out["implied_category"] = consensus.implied_category(out)
            return out

        return self._run("medical_verifier", ctx, tools, post=complete)

    def medical_reconciliation(self, ctx: dict, tools) -> AgentRun:
        """Stage 2: reconcile the independent stage-1 result against <= 3 precedents (guard applied in the pipeline)."""
        return self._run("medical_reconciliation", ctx, tools)

    def correlation(self, ctx: dict, tools) -> AgentRun:
        base = self._fallback.correlation(ctx, tools)
        return self._run("correlation", {**ctx, "candidates": base.output}, tools,
                         post=lambda out: {**base.output, **{k: v for k, v in out.items()
                                                             if k in ("notifications", "summary", "technical_assessment")}})

    def risk(self, ctx: dict, tools) -> AgentRun:
        det = self._fallback.risk(ctx, tools)  # authoritative stats + MDR rule pack (+ agent 2 category)
        holder: dict = {}

        def add_opinion(out: dict) -> dict:
            # Agent 4's own category is a third candidate; the conservative resolution (stricter category, shorter
            # deadline) is recomputed deterministically - the LLM can only make the proposal stricter, never laxer.
            cat = out.get("category")
            final = self._fallback.risk({**ctx, "risk_agent_category": cat}, tools) if cat else det
            holder["final"] = final
            return {**final.output, "narrative": out.get("narrative") or out.get("summary"), "risk_agent_category": cat}

        run = self._run("risk_criticality", {**ctx, "deterministic_result": det.output}, tools, det.ruleset_version, add_opinion)
        run.evidence = holder.get("final", det).evidence + [e for e in run.evidence if e.get("citation")]
        return run

    def reporting(self, ctx: dict, tools) -> AgentRun:
        profile = "regulatory_reporting_psur" if ctx.get("report_type") == "PSUR" else None
        return self._run("regulatory_reporting", ctx, tools, profile=profile)


def analyze_document_with_content_understanding(data: bytes, content_type: str, analyzer: str) -> dict[str, Any] | None:
    """Azure AI Content Understanding (REST, analyzer per document class). Returns markdown + fields or None."""
    s = get_settings()
    if not s.cu_endpoint:
        return None
    import time

    import httpx
    from azure.identity import DefaultAzureCredential

    token = DefaultAzureCredential().get_token("https://cognitiveservices.azure.com/.default").token
    url = f"{s.cu_endpoint.rstrip('/')}/contentunderstanding/analyzers/{analyzer}:analyzeBinary?api-version=2025-11-01"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": content_type or "application/octet-stream"}
    with httpx.Client(timeout=60) as client:
        r = client.post(url, headers=headers, content=data)
        r.raise_for_status()
        op = r.headers.get("Operation-Location")
        for _ in range(60):
            res = client.get(op, headers={"Authorization": f"Bearer {token}"}).json()
            if res.get("status", "").lower() in ("succeeded", "failed"):
                break
            time.sleep(1)
    if res.get("status", "").lower() != "succeeded":
        log.warning("Content Understanding failed: %s", res)
        return None
    contents = (res.get("result") or {}).get("contents") or [{}]
    return {"markdown": contents[0].get("markdown"), "fields": contents[0].get("fields"), "analyzer": analyzer,
            "analyzer_version": f"api-2025-11-01/{(res.get('result') or {}).get('analyzerId') or analyzer}"}
