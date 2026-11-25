"""Agent provider registry (AGENT_PROVIDER=mock|foundry)."""
from __future__ import annotations

from functools import lru_cache

from ..config import get_settings
from .base import AGENT_NAMES, AgentError, AgentRun  # noqa: F401


@lru_cache(maxsize=1)
def get_provider():
    provider = (get_settings().agent_provider or "mock").lower()
    if provider == "foundry":
        from .foundry import FoundryProvider

        return FoundryProvider()
    from .mock import MockProvider

    return MockProvider()


def reset_provider() -> None:
    get_provider.cache_clear()
