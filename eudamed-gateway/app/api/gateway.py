"""Gateway API (concept section 11.2)."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .. import masterdata_service as mds
from .. import service
from ..evidence import sha256_hex
from ..precheck import run_precheck
from ..security import require_api_key

# Machine-to-machine API: every route on this router, including the AS4 inbound endpoint of the access point,
# requires X-API-Key (fail closed, app/security.py).
router = APIRouter(prefix="/gateway", tags=["gateway"], dependencies=[Depends(require_api_key)])

ReportType = Literal["MIR_INITIAL", "MIR_FOLLOWUP", "MIR_FINAL", "FSCA", "TREND", "PSR", "PSUR"]
Jurisdiction = Literal["EU", "IE", "GB", "NI"]
Channel = Literal["EUDAMED", "HPRA", "MHRA_MORE"]


class SubmissionRequest(BaseModel):
    reportType: ReportType
    jurisdiction: Jurisdiction
    channel: Channel | None = Field(None, description="Default: EU->EUDAMED, IE->HPRA, GB/NI->MHRA_MORE, PSUR->EUDAMED")
    payload: dict[str, Any] = Field(..., description="Canonical JSON (concept section 5); camelCase or snake_case")
    correlationId: str | None = Field(None, description="Case/workflow correlation id (UUID); part of the idempotency key")
    skipPrecheck: bool = Field(False, description="Pilot/test only: skip the Art. 123(3)(ec) master-data pre-check")


class SubmissionAccepted(BaseModel):
    submissionId: str
    messageId: str
    correlationId: str | None = None
    status: str
    channel: str
    idempotentReplay: bool = False
    attempt: int = Field(1, description="Attempt number for this idempotency key (a NACK/FAILED attempt is followed by a new one)")
    previousSubmissionId: str | None = Field(None, description="Failed attempt this submission replaces (audit link)")
    warnings: list[str] = []


class PrecheckRequest(BaseModel):
    reportType: ReportType
    jurisdiction: Jurisdiction
    channel: Channel | None = None
    payload: dict[str, Any]
    correlationId: str | None = None
    today: date | None = Field(None, description="Reference date for certificate validity (default: today)")


class MasterDataPullRequest(BaseModel):
    entity: Literal["ACTOR", "DEVICE", "CERTIFICATE"]
    criteria: dict[str, Any] = Field(default_factory=dict, description='e.g. {"actorCode": "IE-MF-000012345"} or {"tradeName": {"operator": "CONTAINS", "value": "knee"}}')
    pageNumber: int = Field(0, ge=0)
    pageSize: int = Field(25, ge=1, le=300)
    allPages: bool = Field(False, description="Follow pagination and return all pages")
    correlationId: str | None = None


def _error(exc: service.SubmissionError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content=exc.as_dict())


@router.post("/submissions", status_code=202, response_model=SubmissionAccepted,
             responses={200: {"description": "Idempotent replay"}, 422: {"description": "Validation / mapping / pre-check error"}})
async def create_submission(body: SubmissionRequest, request: Request, response: Response):
    rt = request.app.state.runtime
    try:
        sub, created = await service.submit(rt, body.model_dump())
    except service.SubmissionError as exc:
        return _error(exc)
    if not created:
        response.status_code = 200
    return SubmissionAccepted(submissionId=sub["submissionId"], messageId=sub["messageId"], correlationId=sub["correlationId"],
                              status=sub["status"], channel=sub["channel"], idempotentReplay=not created,
                              attempt=sub.get("attempt") or 1, previousSubmissionId=sub.get("previousSubmissionId"),
                              warnings=sub.get("warnings") or [])


@router.get("/submissions")
def list_submissions(request: Request, status: str | None = None, channel: str | None = None, reportType: str | None = None,
                     jurisdiction: str | None = None, correlationId: str | None = None,
                     limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0)) -> dict[str, Any]:
    items, total = request.app.state.runtime.repo.list(limit=limit, offset=offset, status=status, channel=channel,
                                                       reportType=reportType, jurisdiction=jurisdiction, correlationId=correlationId)
    return {"total": total, "limit": limit, "offset": offset, "items": [service.public_view(i, full=False) for i in items]}


@router.get("/submissions/{submission_id}")
def get_submission(submission_id: str, request: Request) -> dict[str, Any]:
    sub = request.app.state.runtime.repo.get(submission_id)
    if not sub:
        raise HTTPException(404, "submission not found")
    return service.public_view(sub)


@router.post("/submissions/{submission_id}/resend", status_code=202)
async def resend_submission(submission_id: str, request: Request):
    try:
        sub = await service.resend(request.app.state.runtime, submission_id)
    except service.SubmissionError as exc:
        return _error(exc)
    return {"submissionId": sub["submissionId"], "messageId": sub["messageId"], "status": sub["status"]}


@router.get("/submissions/{submission_id}/evidence/{name}", response_class=Response)
def get_evidence(submission_id: str, name: str, request: Request) -> Response:
    rt = request.app.state.runtime
    sub = rt.repo.get(submission_id)
    entry = next((e for e in (sub or {}).get("evidence", []) if e["name"] == name), None)
    if not entry:
        raise HTTPException(404, "evidence not found")
    data = rt.evidence.get(entry["uri"])
    digest = sha256_hex(data)
    if digest != entry["sha256"]:
        raise HTTPException(500, "evidence integrity check failed (SHA-256 mismatch)")
    media = "message/rfc822" if name.endswith(".eml") else "application/json" if name.endswith(".json") else "application/xml"
    return Response(content=data, media_type=media, headers={"X-Evidence-SHA256": digest})


@router.post("/precheck")
async def precheck(body: PrecheckRequest, request: Request) -> dict[str, Any]:
    rt = request.app.state.runtime
    try:
        _, jurisdiction, channel, mapping = service.prepare(rt, body.model_dump())
    except service.SubmissionError as exc:
        return _error(exc)
    result = await run_precheck(rt, mapping, jurisdiction, channel, body.today)
    return {"channel": channel, **result}


@router.post("/masterdata/pull")
async def masterdata_pull(body: MasterDataPullRequest, request: Request):
    try:
        return await mds.pull(request.app.state.runtime, body.entity, body.criteria, body.pageNumber, body.pageSize,
                              body.allPages, body.correlationId)
    except mds.MasterDataError as exc:
        status = 401 if exc.code == "PULL_401" else 502 if exc.code.startswith("AS4") else 400
        return JSONResponse(status_code=status, content={"error": exc.code, "message": exc.message, "details": exc.details})


@router.post("/as4/inbound", response_class=Response, summary="Inbound AS4 endpoint (Acknowledge from the access point)")
async def as4_inbound(request: Request) -> Response:
    status, content = await service.handle_inbound(request.app.state.runtime, await request.body())
    return Response(content=content, status_code=status, media_type="application/soap+xml; charset=UTF-8")
