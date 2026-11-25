"""Simulator admin API (``/sim/admin``): fault injection, EUDAMED inbox, message history, reset.

Off by default (404): the routes need no key, because the web app's EUDAMED mailbox page calls them from the browser.
Demos switch them on deliberately with SIM_ADMIN_ENABLED=true; with EUDAMED_MODE=PRODUCTION they stay off.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from . import seed

router = APIRouter(prefix="/sim/admin", tags=["simulator-admin"])


def _enabled(request: Request) -> None:
    settings = request.app.state.runtime.settings
    if not settings.sim_admin_enabled or settings.mode == "PRODUCTION":
        raise HTTPException(status_code=404, detail="simulator admin API disabled")


class FaultConfig(BaseModel):
    ackDelaySeconds: float | None = Field(None, ge=0, le=600, description="Delay before the asynchronous Acknowledge")
    latencyMs: int | None = Field(None, ge=0, le=120000, description="Added latency per AS4 request")
    reject: bool | None = Field(None, description="Business rejection: Acknowledge with ackCode ERROR")
    rejectReason: str | None = None
    timeout: bool | None = Field(None, description="Hold the request for SIM_TIMEOUT_SECONDS (client times out and retries)")
    unavailable: bool | None = Field(None, description="Answer HTTP 503 (retryable transport error)")
    expiredToken: bool | None = Field(None, description="serviceAccessToken treated as expired")
    deviceNotRegistered: bool | None = Field(None, description="Every non-legacy device reported as not registered")
    forceWarning: bool | None = Field(None, description="Acknowledge with ackCode WARNING")
    schemaError: bool | None = Field(None, description="Every pushed entity fails schema validation (ackCode ERROR)")
    tokenExpired: bool | None = Field(None, description="Alias of expiredToken (frontend SimFaults)")
    rejectAll: bool | None = Field(None, description="Alias of reject")
    remaining: int | None = Field(None, ge=0, description="Number of AS4 requests affected; null = until cleared")
    includePull: bool | None = Field(None, description="Also apply to PullRequests (default: Push only)")


class Scenario(BaseModel):
    scenario: Literal["reject", "timeout_once", "timeout", "expired_token", "device_not_registered", "latency", "warning", "unavailable_once"]


SCENARIOS: dict[str, dict[str, Any]] = {
    "reject": {"reject": True, "remaining": 1},
    "timeout_once": {"timeout": True, "remaining": 1},
    "timeout": {"timeout": True, "remaining": None},
    "expired_token": {"expiredToken": True, "remaining": 1},
    "device_not_registered": {"deviceNotRegistered": True, "remaining": 1},
    "latency": {"latencyMs": 3000, "remaining": None},
    "warning": {"forceWarning": True, "remaining": 1},
    "unavailable_once": {"unavailable": True, "remaining": 1},
}


@router.get("/faults", dependencies=[Depends(_enabled)])
def get_faults(request: Request) -> dict[str, Any]:
    return request.app.state.runtime.sim_state.faults.to_api()


@router.put("/faults", dependencies=[Depends(_enabled)])
def put_faults(cfg: FaultConfig, request: Request) -> dict[str, Any]:
    values = cfg.model_dump(exclude_unset=True)
    return request.app.state.runtime.sim_state.update_faults(values).to_api()


@router.post("/faults/scenario", dependencies=[Depends(_enabled)])
def apply_scenario(body: Scenario, request: Request) -> dict[str, Any]:
    state = request.app.state.runtime.sim_state
    state.clear_faults()
    return state.update_faults(SCENARIOS[body.scenario]).to_api()


@router.delete("/faults", dependencies=[Depends(_enabled)])
def clear_faults(request: Request) -> dict[str, Any]:
    state = request.app.state.runtime.sim_state
    state.clear_faults()
    return state.faults.to_api()


def _summary(record: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in record.items() if k not in ("requestXml", "ackXml")}


@router.get("/inbox", dependencies=[Depends(_enabled)])
def inbox(request: Request, limit: int = Query(50, ge=1, le=500)) -> dict[str, Any]:
    items = list(request.app.state.runtime.sim_state.inbox.values())[::-1]
    return {"total": len(items), "items": [_summary(r) for r in items[:limit]]}


@router.get("/inbox/{message_id}", dependencies=[Depends(_enabled)])
def inbox_item(message_id: str, request: Request) -> dict[str, Any]:
    record = request.app.state.runtime.sim_state.inbox.get(message_id)
    if not record:
        raise HTTPException(404, "message not found in simulator inbox")
    return record


@router.get("/messages", dependencies=[Depends(_enabled)])
def messages(request: Request, limit: int = Query(200, ge=1, le=1000)) -> dict[str, Any]:
    history = request.app.state.runtime.sim_state.history[::-1]
    return {"total": len(history), "items": history[:limit]}


@router.get("/masterdata/{entity}", dependencies=[Depends(_enabled)])
def masterdata(entity: Literal["ACTOR", "DEVICE", "CERTIFICATE"]) -> dict[str, Any]:
    items = seed.master_data(entity)
    return {"entity": entity, "total": len(items), "items": items}


@router.get("/status", dependencies=[Depends(_enabled)])
def status(request: Request) -> dict[str, Any]:
    rt = request.app.state.runtime
    return {
        "mode": rt.settings.mode, "inbox": len(rt.sim_state.inbox), "messages": len(rt.sim_state.history),
        "messageCount": len(rt.sim_state.history),
        "pendingAcks": len(rt.sim_state.tasks), "faults": rt.sim_state.faults.to_api(),
        "ackDelaySeconds": rt.settings.sim_ack_delay_seconds,
    }


@router.post("/reset", dependencies=[Depends(_enabled)])
def reset(request: Request, includeGateway: bool = Query(False, description="Also delete gateway submissions (not evidence)")) -> dict[str, Any]:
    rt = request.app.state.runtime
    rt.sim_state.reset()
    if includeGateway:
        rt.repo.clear()
    return {"reset": True, "includeGateway": includeGateway}
