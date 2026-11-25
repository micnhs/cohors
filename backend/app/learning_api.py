"""Learning-loop API (/api/learning/...): reason catalogue, feedback dataset, precedents, deviation analysis,
change proposals (four-eyes + evaluation gate + shadow mode) and the gold set."""
from __future__ import annotations

import csv
import io
import json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .api import _case, _wf, reader
from .auth import User, require_roles
from .database import get_db, session_factory
from .learning import catalog, evalgate, feedback, goldset, overlay, patterns, precedents, proposals
from .models import Case, ChangeProposal, EvalGateRun, GoldCase, GoldSetVersion, Precedent

router = APIRouter(prefix="/api/learning", tags=["learning"])
curators = require_roles("QA", "MedicalReviewer", "RAReviewer", "Admin", "Auditor")
qa_ra = require_roles("QA", "RAReviewer", "Admin")
qa = require_roles("QA", "Admin")


class DecideIn(BaseModel):
    action: str
    justification: str = ""
    reviewDue: str | None = None


class JustIn(BaseModel):
    justification: str = ""


class ProposalActionIn(BaseModel):
    action: str
    note: str = ""
    change: dict | None = None


class ShadowIn(BaseModel):
    enabled: bool = True
    note: str = ""
    runNow: bool = False
    cases: int = Field(default=5, ge=1, le=20)


class GateIn(BaseModel):
    proposalId: str | None = None
    limit: int | None = Field(default=None, ge=1, le=200)
    wait: bool = False


class GoldCurateIn(BaseModel):
    expected: dict | None = None
    signal: dict | None = None
    note: str | None = None
    debatable: bool | None = None
    pseudonymised: bool | None = None
    justification: str = ""


class TwinIn(BaseModel):
    twinOf: str
    signal: dict
    expected: dict
    note: str = ""


class VersionIn(BaseModel):
    changelog: str = ""


def _get(db: Session, model, key: str):
    try:
        obj = db.get(model, uuid.UUID(key))
    except ValueError:
        obj = None
    if obj is None:
        raise HTTPException(404, "not found")
    return obj


# ------------------------------------------------------------------------------------------------ catalogue / feedback
@router.get("/reasons")
def reasons(user: User = Depends(reader)) -> list[dict]:
    return catalog.catalogue()


@router.get("/feedback")
def feedback_dataset(format: str = Query("json", pattern="^(json|csv|jsonl)$"), includeInput: bool = False,
                     db: Session = Depends(get_db), user: User = Depends(curators)) -> Any:
    rows = feedback.dataset(db, include_input=includeInput and user.has("QA", "Admin"))
    if format == "json":
        return rows
    if format == "jsonl":
        return PlainTextResponse("\n".join(json.dumps(r, ensure_ascii=False, default=str) for r in rows),
                                 media_type="application/x-ndjson",
                                 headers={"Content-Disposition": "attachment; filename=feedback_dataset.jsonl"})
    buf = io.StringIO()
    cols = sorted({k for r in rows for k in r if k != "input"})
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for k, v in r.items()})
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=feedback_dataset.csv"})


@router.get("/cases/{case_id}/corrections")
def case_corrections(case_id: str, db: Session = Depends(get_db), user: User = Depends(reader)) -> list[dict]:
    return feedback.case_corrections(db, _case(db, case_id).case_id)


# ------------------------------------------------------------------------------------------------ precedents
@router.get("/precedents")
def list_precedents(status: str | None = None, db: Session = Depends(get_db), user: User = Depends(reader)) -> list[dict]:
    q = select(Precedent).order_by(Precedent.created_at.desc())
    if status:
        q = q.where(Precedent.status == status.upper())
    return [precedents.view(p) for p in db.scalars(q)]


@router.post("/cases/{case_id}/precedent")
def propose_precedent(case_id: str, body: JustIn, db: Session = Depends(get_db), user: User = Depends(curators)) -> dict:
    p = _wf(precedents.propose, db, _case(db, case_id), user, body.justification)
    db.commit()
    return precedents.view(p)


@router.post("/precedents/{precedent_id}/decision")
def decide_precedent(precedent_id: str, body: DecideIn, db: Session = Depends(get_db), user: User = Depends(qa)) -> dict:
    p = _get(db, Precedent, precedent_id)
    _wf(precedents.decide, db, p, body.action, user, body.justification, body.reviewDue)
    db.commit()
    return precedents.view(p)


# ------------------------------------------------------------------------------------------------ deviation analysis
@router.get("/dashboard")
def dashboard(days: int = Query(365, ge=7, le=1825), db: Session = Depends(get_db), user: User = Depends(curators)) -> dict:
    out = patterns.dashboard(db, days=days)
    out["overlay"] = {k: v for k, v in overlay.current().items() if k != "prompts"} | {
        "prompts": {a: [x["id"] for x in v] for a, v in (overlay.current().get("prompts") or {}).items()}}
    return out


@router.post("/patterns/run")
def run_patterns(minSupport: int = Query(patterns.MIN_SUPPORT, ge=2, le=50), db: Session = Depends(get_db),
                 user: User = Depends(qa_ra)) -> dict:
    created = patterns.run_job(db, actor=user.user_id, min_support=minSupport)
    db.commit()
    return {"created": [proposals.view(db, c) for c in created], "patterns": len(patterns.detect(db, min_support=minSupport))}


# ------------------------------------------------------------------------------------------------ change proposals
@router.get("/proposals")
def list_proposals(status: str | None = None, db: Session = Depends(get_db), user: User = Depends(curators)) -> list[dict]:
    q = select(ChangeProposal).order_by(ChangeProposal.created_at.desc())
    if status:
        q = q.where(ChangeProposal.status == status.upper())
    return [proposals.view(db, c) for c in db.scalars(q)]


@router.get("/proposals/{proposal_id}")
def get_proposal(proposal_id: str, db: Session = Depends(get_db), user: User = Depends(curators)) -> dict:
    return proposals.view(db, _get(db, ChangeProposal, proposal_id), detail=True)


@router.post("/proposals/{proposal_id}/action")
def proposal_action(proposal_id: str, body: ProposalActionIn, db: Session = Depends(get_db), user: User = Depends(qa_ra)) -> dict:
    cp = _get(db, ChangeProposal, proposal_id)
    _wf(proposals.transition, db, cp, body.action, user, body.note, change=body.change)
    db.commit()
    return proposals.view(db, cp, detail=True)


@router.post("/proposals/{proposal_id}/shadow")
def proposal_shadow(proposal_id: str, body: ShadowIn, db: Session = Depends(get_db), user: User = Depends(qa_ra)) -> dict:
    cp = _get(db, ChangeProposal, proposal_id)
    if cp.shadow != body.enabled:
        _wf(proposals.set_shadow, db, cp, body.enabled, user, body.note or "Schattenmodus")
    if body.runNow:
        proposals.run_shadow(db, cp, cases=body.cases, user_id=user.user_id)
    db.commit()
    return proposals.view(db, cp, detail=True)


# ------------------------------------------------------------------------------------------------ evaluation gate
@router.post("/gate/run")
def gate_run(body: GateIn, db: Session = Depends(get_db), user: User = Depends(qa_ra)) -> dict:
    limit = body.limit or evalgate.default_limit()
    if body.wait:
        prop = _get(db, ChangeProposal, body.proposalId) if body.proposalId else None
        run = evalgate.run_gate(db, user_id=user.user_id, proposal=prop, limit=limit)
        db.commit()
        return {"status": run.status, "run": evalgate.view(run, with_results=True)}
    if body.proposalId:
        _get(db, ChangeProposal, body.proposalId)
    job = evalgate.start_async(session_factory(), user_id=user.user_id, proposal_id=body.proposalId, limit=limit)
    return {"job": job, "status": "RUNNING"}


@router.get("/gate/jobs/{job}")
def gate_job(job: str, user: User = Depends(curators)) -> dict:
    st = evalgate.job_status(job)
    if st is None:
        raise HTTPException(404, "job not found")
    return st


@router.get("/gate/runs")
def gate_runs(proposalId: str | None = None, db: Session = Depends(get_db), user: User = Depends(curators)) -> list[dict]:
    q = select(EvalGateRun).order_by(EvalGateRun.created_at.desc()).limit(50)
    if proposalId:
        q = q.where(EvalGateRun.proposal_id == uuid.UUID(proposalId))
    return [evalgate.view(r) for r in db.scalars(q)]


@router.get("/gate/runs/{run_id}")
def gate_run_detail(run_id: str, db: Session = Depends(get_db), user: User = Depends(curators)) -> dict:
    return evalgate.view(_get(db, EvalGateRun, run_id), with_results=True)


# ------------------------------------------------------------------------------------------------ gold set
@router.get("/gold")
def gold_list(db: Session = Depends(get_db), user: User = Depends(curators)) -> dict:
    v = goldset.latest_version(db)
    return {"seed": goldset.seed_view(), "seedVersion": goldset.seed()["version"],
            "cases": [goldset.view(g) for g in db.scalars(select(GoldCase).order_by(GoldCase.created_at.desc()))],
            "versions": [goldset.version_view(x) for x in db.scalars(select(GoldSetVersion).order_by(GoldSetVersion.created_at.desc()))],
            "latestVersion": goldset.version_view(v) if v else None}


@router.post("/cases/{case_id}/gold")
def gold_promote(case_id: str, body: JustIn, db: Session = Depends(get_db), user: User = Depends(curators)) -> dict:
    g = _wf(goldset.promote, db, _case(db, case_id), user, body.justification)
    db.commit()
    return goldset.view(g)


@router.post("/gold/twins")
def gold_twin(body: TwinIn, db: Session = Depends(get_db), user: User = Depends(qa)) -> dict:
    g = _wf(goldset.create_twin, db, user, twin_of=body.twinOf, signal=body.signal, expected=body.expected, note=body.note)
    db.commit()
    return goldset.view(g)


@router.patch("/gold/{gold_id}")
def gold_curate(gold_id: str, body: GoldCurateIn, db: Session = Depends(get_db), user: User = Depends(qa)) -> dict:
    g = _get(db, GoldCase, gold_id)
    _wf(goldset.curate, db, g, user, expected=body.expected, signal=body.signal, note=body.note, debatable=body.debatable,
        pseudonymised=body.pseudonymised, justification=body.justification)
    db.commit()
    return goldset.view(g)


@router.post("/gold/{gold_id}/decision")
def gold_decide(gold_id: str, body: DecideIn, db: Session = Depends(get_db), user: User = Depends(qa)) -> dict:
    g = _get(db, GoldCase, gold_id)
    _wf(goldset.decide, db, g, body.action, user, body.justification)
    db.commit()
    return goldset.view(g)


@router.post("/gold/versions")
def gold_freeze(body: VersionIn, db: Session = Depends(get_db), user: User = Depends(qa)) -> dict:
    v = _wf(goldset.freeze_version, db, user, body.changelog)
    db.commit()
    return goldset.version_view(v)


@router.get("/gold/export.yaml")
def gold_export(version: str | None = None, db: Session = Depends(get_db), user: User = Depends(curators)) -> Response:
    v = db.scalar(select(GoldSetVersion).where(GoldSetVersion.version == version)) if version else None
    if version and v is None:
        raise HTTPException(404, "version not found")
    text = goldset.export_yaml(db, v)
    name = f"learning_loop_{v.version if v else 'draft'}.yaml"
    return Response(text, media_type="application/yaml", headers={"Content-Disposition": f"attachment; filename={name}"})


def _case_learning(db: Session, case: Case) -> dict:
    return {"precedent": next((precedents.view(p) for p in db.scalars(select(Precedent).where(Precedent.case_id == case.case_id))), None),
            "gold": next((goldset.view(g) for g in db.scalars(select(GoldCase).where(GoldCase.case_id == case.case_id))), None)}


@router.get("/cases/{case_id}")
def case_learning(case_id: str, db: Session = Depends(get_db), user: User = Depends(reader)) -> dict:
    return _case_learning(db, _case(db, case_id))
