"""In-memory state of the EUDAMED access-point simulator (inbox, message history, fault injection, references)."""

from __future__ import annotations

import asyncio
import threading
from collections import OrderedDict
from dataclasses import asdict, dataclass, fields
from datetime import UTC, datetime
from typing import Any

HISTORY_LIMIT = 1000


@dataclass
class Faults:
    """Fault injection settings. ``remaining`` = number of AS4 requests affected (None = until cleared)."""

    ack_delay_seconds: float | None = None
    latency_ms: int = 0
    reject: bool = False
    reject_reason: str = "Rejected by EUDAMED simulator (fault injection)"
    timeout: bool = False
    unavailable: bool = False
    expired_token: bool = False
    device_not_registered: bool = False
    force_warning: bool = False
    schema_error: bool = False
    remaining: int | None = None
    include_pull: bool = False

    def active(self) -> bool:
        return any((self.latency_ms, self.reject, self.timeout, self.unavailable, self.expired_token,
                    self.device_not_registered, self.force_warning, self.schema_error, self.ack_delay_seconds is not None))

    def to_api(self) -> dict[str, Any]:
        return {
            "ackDelaySeconds": self.ack_delay_seconds, "latencyMs": self.latency_ms, "reject": self.reject,
            "rejectReason": self.reject_reason, "timeout": self.timeout, "unavailable": self.unavailable,
            "expiredToken": self.expired_token, "deviceNotRegistered": self.device_not_registered,
            "forceWarning": self.force_warning, "schemaError": self.schema_error, "remaining": self.remaining,
            "includePull": self.include_pull, "active": self.active(),
            # aliases used by the frontend (SimFaults)
            "tokenExpired": self.expired_token, "rejectAll": self.reject,
        }


API_TO_FIELD = {
    "ackDelaySeconds": "ack_delay_seconds", "latencyMs": "latency_ms", "reject": "reject", "rejectReason": "reject_reason",
    "timeout": "timeout", "unavailable": "unavailable", "expiredToken": "expired_token",
    "deviceNotRegistered": "device_not_registered", "forceWarning": "force_warning", "schemaError": "schema_error",
    "remaining": "remaining", "includePull": "include_pull",
    "tokenExpired": "expired_token", "rejectAll": "reject",
}

DIRECTIONS = {"IN": "INBOUND", "OUT": "OUTBOUND"}


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


class SimulatorState:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.faults = Faults()
        self.inbox: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self.history: list[dict[str, Any]] = []
        self._log_seq = 0
        self.responses: dict[str, tuple[int, bytes]] = {}
        self.sequences: dict[str, int] = {}
        self.tasks: set[asyncio.Task] = set()

    # ---------------------------------------------------------------- faults
    def update_faults(self, values: dict[str, Any]) -> Faults:
        with self._lock:
            current = asdict(self.faults)
            for key, value in values.items():
                name = API_TO_FIELD.get(key, key)
                if name in current:
                    current[name] = value
            self.faults = Faults(**{f.name: current[f.name] for f in fields(Faults)})
            return self.faults

    def clear_faults(self) -> None:
        with self._lock:
            self.faults = Faults()

    def take_faults(self, message_type: str = "Push") -> Faults:
        """Return the faults for the current request and consume one ``remaining`` unit.

        Faults only affect Push messages unless ``include_pull`` is set, so master-data pulls of the
        pre-submission check do not consume a one-shot fault meant for the submission.
        """
        with self._lock:
            faults = self.faults
            if message_type != "Push" and not faults.include_pull:
                return Faults()
            if faults.active() and faults.remaining is not None:
                if faults.remaining <= 0:
                    self.faults = Faults()
                    return Faults()
                self.faults = Faults(**{**asdict(faults), "remaining": faults.remaining - 1})
                if self.faults.remaining == 0:
                    self.faults = Faults()
            return faults

    # ---------------------------------------------------------------- references
    def next_reference(self, prefix: str, scope: str, year: int) -> str:
        key = f"{prefix}-{scope}-{year}"
        with self._lock:
            self.sequences[key] = self.sequences.get(key, 0) + 1
            return f"{key}-{self.sequences[key]:06d}"

    # ---------------------------------------------------------------- inbox/history
    def log(self, direction: str, kind: str, message_id: str, **extra: Any) -> None:
        """Append a history entry shaped like the frontend ``SimMessage`` (extra keys are kept)."""
        if "serviceID" in extra:
            extra["serviceId"] = extra.pop("serviceID")
        with self._lock:
            self._log_seq += 1
            entry = {"id": f"sim-{self._log_seq:06d}", "timestamp": now_iso(), "direction": DIRECTIONS.get(direction, direction),
                     "type": kind, "messageId": message_id, "correlationId": None, "serviceId": None, "serviceOperation": None,
                     "nodeCode": None, "nodeId": None, "ackCode": None, "eudamedReference": None}
            entry.update(extra)
            self.history.append(entry)
            del self.history[:-HISTORY_LIMIT]

    def put_inbox(self, record: dict[str, Any]) -> None:
        with self._lock:
            self.inbox[record["messageId"]] = record

    def reset(self) -> None:
        with self._lock:
            self.faults = Faults()
            self.inbox.clear()
            self.history.clear()
            self.responses.clear()
            self.sequences.clear()
        for task in list(self.tasks):
            task.cancel()
        self.tasks.clear()
