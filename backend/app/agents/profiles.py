"""Model and reasoning effort per agent (env ``AGENT_MODEL_<KEY>`` / ``AGENT_REASONING_<KEY>``).

The Foundry deployment name equals the model name. Values are read at call time, so a container restart with new env
values (or a monkeypatched test env) takes effect without code changes. Every agent run records the resolved profile
(model, reasoning effort, prompt hash) in ``agent_assessment`` and in the ledger (``audit_event``).
"""
from __future__ import annotations

import os
from dataclasses import dataclass

REASONING_EFFORTS = ("minimal", "low", "medium", "high")
# Models the backend invokes via Foundry Chat Completions instead of the (Responses-based) Agent Service: gpt-6.2-astra
# returns empty output and rejects ``reasoning.effort`` on /responses, but supports reasoning_effort on
# /chat/completions (there without function tools, so tool results are pre-computed as grounding).
CHAT_COMPLETIONS_MODELS_DEFAULT = "gpt-6.2-astra"


def chat_completions_models() -> set[str]:
    raw = os.environ.get("AGENT_CHAT_COMPLETIONS_MODELS")
    raw = CHAT_COMPLETIONS_MODELS_DEFAULT if raw is None else raw
    return {m.strip() for m in raw.split(",") if m.strip()}

# profile key -> (env suffix, default model, default reasoning effort)
DEFAULT_PROFILES: dict[str, tuple[str, str, str]] = {
    "signal_intake": ("INTAKE", "gpt-6.1-terra", "low"),
    "medical_assessment": ("MEDICAL", "gpt-6.2-astra", "high"),
    "medical_verifier": ("MEDICAL_VERIFIER", "gpt-6.1-sol", "high"),
    "medical_reconciliation": ("MEDICAL_RECONCILIATION", "gpt-6.2-astra", "high"),
    "correlation": ("CORRELATION", "gpt-6.1-sol", "medium"),
    "risk_criticality": ("RISK", "gpt-6.1-sol", "high"),
    "regulatory_reporting": ("REPORTING", "gpt-6.1-terra", "medium"),
    "regulatory_reporting_psur": ("REPORTING_PSUR", "gpt-6.1-sol", "high"),
    # literature monitoring (connectors.literature_screening): needs function tools -> not a chat-completions model
    "literature_screening": ("LITERATURE", "gpt-6.1-terra", "low"),
}


@dataclass(frozen=True)
class ModelProfile:
    key: str
    model: str
    reasoning_effort: str
    env_model: str
    env_reasoning: str

    @property
    def deployment(self) -> str:
        return self.model

    @property
    def invocation(self) -> str:
        """``agent`` (Foundry Agent Service, Responses API) or ``chat_completions``."""
        return "chat_completions" if self.model in chat_completions_models() else "agent"

    def as_dict(self) -> dict:
        return {"profile": self.key, "model": self.model, "deployment": self.deployment,
                "reasoning_effort": self.reasoning_effort, "invocation": self.invocation}


def model_profile(key: str) -> ModelProfile:
    suffix, model, effort = DEFAULT_PROFILES[key]
    env_model, env_reasoning = f"AGENT_MODEL_{suffix}", f"AGENT_REASONING_{suffix}"
    model = (os.environ.get(env_model) or "").strip() or model
    effort = (os.environ.get(env_reasoning) or "").strip().lower() or effort
    if effort not in REASONING_EFFORTS:
        raise ValueError(f"{env_reasoning}={effort!r} - allowed: {', '.join(REASONING_EFFORTS)}")
    return ModelProfile(key, model, effort, env_model, env_reasoning)


def all_profiles() -> dict[str, dict]:
    return {k: model_profile(k).as_dict() for k in DEFAULT_PROFILES}


def verifier_enabled() -> bool:
    return (os.environ.get("MEDICAL_VERIFIER_ENABLED") or "true").strip().lower() in ("1", "true", "yes", "on")
