"""Agent interface shared by the mock (deterministic, offline) and the Foundry provider."""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

PROMPT_DIR = Path(__file__).resolve().parents[3] / "foundry" / "prompts"
_LOCAL_PROMPT_DIR = Path(__file__).parent / "prompts"

AGENT_NAMES = (
    "signal_intake",
    "medical_assessment",
    "medical_verifier",
    "medical_reconciliation",
    "correlation",
    "risk_criticality",
    "regulatory_reporting",
    "deadline_watch",
    "literature_screening",
)

AGENT_VERSIONS = {
    "signal_intake": "1.2.0",
    "medical_assessment": "1.5.1",
    "medical_verifier": "1.3.1",
    "medical_reconciliation": "1.0.0",
    "correlation": "1.3.0",
    "risk_criticality": "1.4.0",
    "regulatory_reporting": "1.1.0",
    "deadline_watch": "1.0.0",
    "literature_screening": "1.0.0",
}


def load_prompt(agent_name: str) -> str:
    """System prompt (source of truth: /foundry/prompts, copied into the image as app/agents/prompts)."""
    for base in (_LOCAL_PROMPT_DIR, PROMPT_DIR):
        p = base / f"{agent_name}.md"
        if p.exists():
            from ..learning import overlay

            return p.read_text(encoding="utf-8") + overlay.prompt_suffix(agent_name)
    return f"You are the {agent_name} agent of a PMS system."


def prompt_hash(agent_name: str) -> str:
    return hashlib.sha256(load_prompt(agent_name).encode("utf-8")).hexdigest()


@dataclass
class AgentRun:
    agent_name: str
    agent_version: str
    provider: str
    model: str | None
    model_version: str | None
    prompt_hash: str | None
    ruleset_version: str | None
    kb_snapshot: str | None
    output: dict[str, Any]
    evidence: list[dict] = field(default_factory=list)
    confidence: float | None = None
    duration_ms: int = 0
    status: str = "OK"
    # configured Foundry deployment (= model name) and reasoning effort of the agent profile
    deployment: str | None = None
    reasoning_effort: str | None = None
    # agent (Foundry Agent Service) | chat_completions (see profiles.chat_completions_models)
    invocation: str | None = None
    # Foundry prompt agent ``name:version`` and token usage of the run (input/output/reasoning tokens)
    foundry_agent: str | None = None
    usage: dict | None = None
    # Foundry IQ retrieval of the run (queries, hits, citations; kb_retrieval.KnowledgeToolbox.summary) - ledger payload
    kb_retrieval: dict | None = None
    # Fabric PMS-analytics queries of the run (fabric_retrieval.FabricToolbox.summary) - ledger payload
    fabric_retrieval: dict | None = None

    def meta(self) -> dict:
        return {
            "agent_name": self.agent_name,
            "agent_version": self.agent_version,
            "model": self.model,
            "model_version": self.model_version,
            "prompt_hash": self.prompt_hash,
            "ruleset_version": self.ruleset_version,
            "kb_snapshot": self.kb_snapshot,
            "deployment": self.deployment,
            "reasoning_effort": self.reasoning_effort,
            "invocation": self.invocation,
            "foundry_agent": self.foundry_agent,
            "usage": self.usage,
        }


class AgentError(RuntimeError):
    def __init__(self, agent_name: str, message: str):
        super().__init__(f"{agent_name}: {message}")
        self.agent_name = agent_name


class AgentProvider(Protocol):
    name: str

    def intake(self, ctx: dict, tools: "AgentTools") -> AgentRun: ...
    def medical(self, ctx: dict, tools: "AgentTools") -> AgentRun: ...
    def medical_verifier(self, ctx: dict, tools: "AgentTools") -> AgentRun: ...
    def medical_reconciliation(self, ctx: dict, tools: "AgentTools") -> AgentRun: ...
    def correlation(self, ctx: dict, tools: "AgentTools") -> AgentRun: ...
    def risk(self, ctx: dict, tools: "AgentTools") -> AgentRun: ...
    def reporting(self, ctx: dict, tools: "AgentTools") -> AgentRun: ...


class AgentTools(Protocol):
    """Function tools exposed to agents (deterministic, DB-backed). Same functions are registered as Foundry function tools."""

    def lookup_device(self, text: str, udi_di: str | None = None, lot_number: str | None = None) -> dict | None: ...
    def find_duplicate(self, dedup_key: str, fingerprint: dict) -> dict | None: ...
    def find_similar(self, query: dict, limit: int = 10) -> list[dict]: ...
    def same_lot_signals(self, lot_id: str | None, days: int, exclude_signal_id: str | None) -> list[dict]: ...
    def event_series(self, device_family: str, imdrf_code: str | None, serious: bool | None, market: str | None = None) -> list[dict]: ...
    def stats_snapshot(self, device_family: str | None, imdrf_code: str | None, lot_id: str | None = None,
                       exclude_signal_id: str | None = None) -> dict | None: ...
    def risk_management_hazard(self, device_family: str, imdrf_code: str | None) -> dict | None: ...
    def imdrf_terms(self, codes: list[str]) -> dict[str, str]: ...
    def get_product_technical_data(self, product: str, lot_number: str | None = None, compact: bool = True) -> dict | None: ...
    def search_technical_docs(self, query: str, product: str | None = None, top: int = 8) -> list[dict]: ...
    def technical_correlation(self, device: dict | None, medical: dict | None, narrative: str | None,
                              source: str | None = None, lang: str | None = None) -> dict | None: ...


class Timer:
    def __enter__(self):
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *exc):
        self.ms = int((time.perf_counter() - self.t0) * 1000)
