"""Process-wide runtime container (stored on ``app.state.runtime``)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from .as4.client import As4Client
from .config import Settings
from .evidence import EvidenceStore, create_evidence_store
from .simulator.state import SimulatorState
from .store import SubmissionRepository


@dataclass
class Runtime:
    settings: Settings
    repo: SubmissionRepository
    evidence: EvidenceStore
    as4: As4Client
    sim_state: SimulatorState = field(default_factory=SimulatorState)
    masterdata_cache: dict[str, tuple[float, Any]] = field(default_factory=dict)
    tasks: set[asyncio.Task] = field(default_factory=set)

    @classmethod
    def create(cls, settings: Settings, app: Any | None = None) -> "Runtime":
        return cls(
            settings=settings,
            repo=SubmissionRepository(settings.db_path),
            evidence=create_evidence_store(settings),
            as4=As4Client(settings, asgi_app=app),
        )

    def spawn(self, coro) -> asyncio.Task:
        task = asyncio.create_task(coro)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return task

    async def shutdown(self) -> None:
        for task in list(self.tasks) + list(self.sim_state.tasks):
            task.cancel()
        await asyncio.gather(*self.tasks, *self.sim_state.tasks, return_exceptions=True)
