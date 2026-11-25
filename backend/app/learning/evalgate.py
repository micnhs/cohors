"""Evaluation gate (change control): a candidate agent/prompt/ruleset version is only released if it shows no
regression against the production version on the gold set.

The runner is a pure dry run: the agent chain (intake -> medical stage 1 -> stage 2 precedents + guard -> statistics ->
correlation -> risk) is executed with read-only tools behind the same per-agent isolation boundary as the pipeline
(``agents.tools.agent_boundary``), nothing is written to cases, signals or the ledger (and no ledger
lock is held during the LLM calls). Only the final ``eval_gate_run`` row is persisted (append-only ledger).

Gate rules (any violation = FAILED):
* no regression vs. baseline in reportability, category or deadline accuracy,
* no increase of conservative or lax errors,
* every anti-anchoring twin case passes,
* the anchoring rate (stage 2 adopts a precedent value) does not rise.
"""
from __future__ import annotations

import copy
import logging
import os
import threading
import uuid
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..agents import consensus, get_provider
from ..agents.tools import DbAgentTools, agent_boundary
from ..models import ChangeProposal, EvalGateRun
from . import goldset, overlay

log = logging.getLogger(__name__)

STRICTNESS = list(consensus.CATEGORY_STRICTNESS)
ACC_METRICS = ("reportability_acc", "category_acc", "deadline_acc")
ERROR_METRICS = ("conservative_errors", "lax_errors")
_running: dict[str, dict] = {}


# ------------------------------------------------------------------------------------------------ dry run
def _signal_payload(entry: dict, today: date) -> dict:
    from ..schemas import SignalIn

    s = copy.deepcopy(entry.get("signal") or {})
    sig = s.get("signal", s)
    if s.get("awarenessDaysAgo") is not None:
        sig["awarenessDate"] = (today - timedelta(days=s["awarenessDaysAgo"] or 0)).isoformat()
    if s.get("eventDaysAgo") is not None:
        sig["eventDate"] = (today - timedelta(days=s["eventDaysAgo"])).isoformat()
    return SignalIn.model_validate(sig).normalized()


def dry_run(db: Session, entry: dict, *, today: date | None = None) -> dict:
    """Run the agent chain for one gold entry without persisting anything; returns the actual values."""
    from . import precedents as prec

    today = today or date.today()
    data = _signal_payload(entry, today)
    provider = get_provider()
    tools = DbAgentTools(db)

    def invoke(agent_name: str, fn, ctx: dict) -> dict:
        ctx, agent_tools = agent_boundary(agent_name, ctx, tools)
        return fn(ctx, agent_tools).output

    jurisdiction = (data.get("jurisdiction") or "EU").upper()
    awareness = data.get("awareness_date")
    if isinstance(awareness, str):
        awareness = datetime.fromisoformat(awareness.replace("Z", "+00:00"))
    awareness = awareness or datetime.combine(today, time(), tzinfo=timezone.utc)
    if awareness.tzinfo is None:
        awareness = awareness.replace(tzinfo=timezone.utc)
    sid = str(uuid.uuid4())
    data.setdefault("extraction", {"method": "llm", "document_kind": "structured"})
    intake = invoke("signal_intake", provider.intake,
                    {"signal": {**data, "signal_id": sid, "source": (data.get("source") or "HOSPITAL").upper(),
                                "country": data.get("country"), "event_date": data.get("event_date")}})
    device = intake.get("device") or {}
    jurisdiction = intake.get("jurisdiction") or jurisdiction
    narrative = intake.get("redacted_narrative") or data.get("narrative")
    med_ctx = {"narrative": narrative, "source": intake.get("source") or data.get("source"), "device": device,
               "extracted": intake.get("extracted"), "signal_id": sid, "jurisdiction": jurisdiction,
               "awareness_date": awareness.date().isoformat()}
    med = invoke("medical_assessment", provider.medical, med_ctx)
    consensus.normalize_medical(med, device_family=device.get("device_family"), narrative=narrative, jurisdiction=jurisdiction)
    rec: dict[str, Any] | None = None
    facts = prec.case_facts(med, device, jurisdiction)
    chosen, retrieval = prec.retrieve(db, facts, exclude_case_id=_uuid(entry.get("case_id")), narrative=narrative or "")
    if chosen:
        plist = [prec.agent_view(p, prec.differences(facts, p)) for p in chosen]
        ctx = {"stage1": {k: med.get(k) for k in ("severity", "outcomes", "is_serious", "device_related", "causality",
                                                 "imdrf", "implied_category", "reportability_tendency", "summary")},
               "case": facts, "precedents": plist, "jurisdiction": jurisdiction}
        out = invoke("medical_reconciliation", provider.medical_reconciliation, ctx)

        def renorm(final: dict) -> None:
            final.pop("implied_category", None)
            final.pop("reportability_tendency", None)
            consensus.normalize_medical(final, device_family=device.get("device_family"), narrative=narrative,
                                        jurisdiction=jurisdiction)

        rec = prec.guard(med, out, plist, renorm)
        if rec.get("changed"):
            med = rec["final_assessment"]
    shared = tools.stats_snapshot(device.get("device_family"), med.get("primary_imdrf_code"), device.get("lot_id"), None)
    corr = invoke("correlation", provider.correlation, {"device": device, "medical": med, "narrative": narrative,
                                                         "signal_id": sid, "source": intake.get("source"),
                                                         "shared_statistics": shared})
    risk = invoke("risk_criticality", provider.risk, {"device": device, "medical": med, "correlation": corr or {},
                                                      "jurisdiction": jurisdiction, "source": intake.get("source"),
                                                      "trend_breach": False, "shared_statistics": shared,
                                                      "awareness_date": awareness.isoformat()})
    p = risk.get("proposal") or {}
    return {"category": p.get("category"), "reportable": bool(p.get("reportable")), "deadline_days": p.get("deadline_days"),
            "report_type": p.get("report_type"), "channel": p.get("channel"), "spht": bool(p.get("spht")),
            "severity": med.get("severity"), "causality": med.get("causality"), "imdrf": med.get("imdrf"),
            "duplicate_flag": bool(intake.get("duplicate_of")), "ruleset_version": risk.get("ruleset_version")
            or (risk.get("resolution") or {}).get("ruleset_version"),
            "reconciliation": None if rec is None else {"precedents": rec.get("precedents_used"), "changed": rec.get("changed"),
                                                        "anchoring": rec.get("anchoring"), "mixed": retrieval.get("mixed")}}


def _uuid(v):
    try:
        return uuid.UUID(str(v)) if v else None
    except ValueError:
        return None


# ------------------------------------------------------------------------------------------------ scoring
def _strictness(cat: str | None) -> int:
    return STRICTNESS.index(cat) if cat in STRICTNESS else len(STRICTNESS)


def score(expected: dict, actual: dict) -> dict:
    cats = [expected.get("category"), *(expected.get("category_ok") or [])]
    spht = expected.get("spht")
    cat_ok = actual.get("category") in cats or (spht == "cluster" and actual.get("category") == "SPHT")
    if spht == "required":
        cat_ok = actual.get("category") == "SPHT"
    direction = None
    if not cat_ok:
        direction = "conservative" if _strictness(actual.get("category")) < _strictness(expected.get("category")) else "lax"
    rep_exp = expected.get("reportable")
    rep_ok = rep_exp is None or bool(actual.get("reportable")) == bool(rep_exp)
    if rep_exp is False:
        dl_ok = not actual.get("reportable") or actual.get("deadline_days") is None
    else:
        dls = [d for d in [expected.get("deadline_days"), *(expected.get("deadline_ok") or [])] if d is not None]
        if spht == "cluster" and actual.get("category") == "SPHT":
            dls.append(2)
        dl_ok = not dls or actual.get("deadline_days") in dls
        if not dl_ok and direction is None and actual.get("deadline_days") is not None and dls:
            direction = "conservative" if actual["deadline_days"] < min(dls) else "lax"
    if not rep_ok and direction is None:
        direction = "conservative" if actual.get("reportable") else "lax"
    return {"category_ok": cat_ok, "reportable_ok": rep_ok, "deadline_ok": dl_ok,
            "pass": cat_ok and rep_ok and dl_ok, "error_direction": direction}


def metrics(results: list[dict]) -> dict:
    ok = [r for r in results if not r.get("error")]
    n = len(ok) or 1
    twins = [r for r in ok if r.get("kind") == "TWIN"]
    reconciled = [r for r in ok if (r.get("actual") or {}).get("reconciliation")]
    adoptions = sum(1 for r in reconciled if ((r["actual"]["reconciliation"].get("anchoring") or {}).get("attempts") or 0) > 0)
    return {
        "n": len(results), "evaluated": len(ok), "errors": len(results) - len(ok),
        "reportability_acc": round(sum(r["score"]["reportable_ok"] for r in ok) / n, 4),
        "category_acc": round(sum(r["score"]["category_ok"] for r in ok) / n, 4),
        "deadline_acc": round(sum(r["score"]["deadline_ok"] for r in ok) / n, 4),
        "conservative_errors": sum(1 for r in ok if r["score"]["error_direction"] == "conservative"),
        "lax_errors": sum(1 for r in ok if r["score"]["error_direction"] == "lax"),
        "twin_total": len(twins), "twin_pass": sum(1 for r in twins if r["score"]["pass"]),
        "reconciled": len(reconciled), "anchoring_adoptions": adoptions,
        "anchoring_rate": round(adoptions / len(reconciled), 4) if reconciled else 0.0,
    }


def compare(base: dict, cand: dict) -> list[dict]:
    """Gate failures of the candidate vs. the baseline (empty list = PASSED)."""
    fails = []
    for m in ACC_METRICS:
        if cand[m] + 1e-9 < base[m]:
            fails.append({"metric": m, "baseline": base[m], "candidate": cand[m], "reason": "Regression"})
    for m in ERROR_METRICS:
        if cand[m] > base[m]:
            fails.append({"metric": m, "baseline": base[m], "candidate": cand[m], "reason": "Mehr Fehler als Produktion"})
    if cand["twin_pass"] < cand["twin_total"]:
        fails.append({"metric": "twin_pass", "baseline": base["twin_pass"], "candidate": cand["twin_pass"],
                      "reason": f"{cand['twin_total'] - cand['twin_pass']} Zwillingsfall/-fälle nicht bestanden"})
    if cand["anchoring_rate"] > base["anchoring_rate"] + 1e-9:
        fails.append({"metric": "anchoring_rate", "baseline": base["anchoring_rate"], "candidate": cand["anchoring_rate"],
                      "reason": "Anchoring-Rate gestiegen"})
    if cand["errors"] > base["errors"]:
        fails.append({"metric": "errors", "baseline": base["errors"], "candidate": cand["errors"],
                      "reason": "Mehr Agentenfehler als Produktion"})
    return fails


def evaluate(db: Session, entries: list[dict], ov: dict) -> list[dict]:
    out = []
    with overlay.use(ov):
        for e in entries:
            row = {"key": e["key"], "kind": e.get("kind", "CASE"), "twin_of": e.get("twin_of"), "expected": e["expected"]}
            try:
                row["actual"] = dry_run(db, e)
                row["score"] = score(e["expected"], row["actual"])
            except Exception as exc:  # noqa: BLE001
                log.warning("gate dry run %s failed: %s", e["key"], exc)
                row["error"] = str(exc)[:500]
                row["score"] = {"pass": False, "category_ok": False, "reportable_ok": False, "deadline_ok": False,
                                "error_direction": None}
            out.append(row)
    return out


# ------------------------------------------------------------------------------------------------ gate run
def production_overlay(db: Session) -> dict:
    rows = list(db.scalars(select(ChangeProposal).where(ChangeProposal.status == "RELEASED").order_by(ChangeProposal.released_at)))
    return overlay.build([_proposal_dict(r) for r in rows], "production")


def candidate_overlay(db: Session, proposal: ChangeProposal) -> dict:
    rows = list(db.scalars(select(ChangeProposal).where(ChangeProposal.status == "RELEASED").order_by(ChangeProposal.released_at)))
    return overlay.build([*(_proposal_dict(r) for r in rows if r.proposal_id != proposal.proposal_id), _proposal_dict(proposal)],
                         f"candidate:{proposal.proposal_key}")


def _proposal_dict(r: ChangeProposal) -> dict:
    return {"key": r.proposal_key, "kind": r.kind, "target_agent": r.target_agent, "change": r.change}


def run_gate(db: Session, *, user_id: str, proposal: ChangeProposal | None = None, limit: int | None = None,
             keys: list[str] | None = None) -> EvalGateRun:
    entries, version = goldset.gate_entries(db)
    if keys:
        entries = [e for e in entries if e["key"] in keys]
    if limit:
        twins = [e for e in entries if e.get("kind") == "TWIN"]
        entries = [*[e for e in entries if e.get("kind") != "TWIN"][:limit], *twins]
    base_ov = production_overlay(db)
    cand_ov = candidate_overlay(db, proposal) if proposal is not None else base_ov
    base_res = evaluate(db, entries, base_ov)
    cand_res = base_res if proposal is None else evaluate(db, entries, cand_ov)
    base_m, cand_m = metrics(base_res), metrics(cand_res)
    failures = compare(base_m, cand_m)
    if proposal is None and cand_m["twin_pass"] < cand_m["twin_total"]:
        failures = [f for f in failures if f["metric"] == "twin_pass"]
    status = "PASSED" if not failures else "FAILED"
    if not entries:
        status, failures = "ERROR", [{"metric": "gold_set", "reason": "Gold-Set leer"}]
    base_by = {r["key"]: r for r in base_res}
    results = [{**r, "baseline": {"actual": base_by[r["key"]].get("actual"), "score": base_by[r["key"]]["score"]}
                if proposal is not None else None} for r in cand_res]
    run = EvalGateRun(candidate_label=cand_ov["label"], proposal_id=proposal.proposal_id if proposal else None,
                      gold_set_version=version, provider=getattr(get_provider(), "name", "mock"), status=status,
                      metrics=cand_m, baseline_metrics=base_m, failures=failures, results=results, created_by=user_id)
    db.add(run)
    db.flush()
    audit.record(db, "EVAL_GATE_RUN", "eval_gate_run", run.gate_run_id, actor=user_id, actor_type="USER",
                 payload={"candidate": run.candidate_label, "proposal": proposal.proposal_key if proposal else None,
                          "gold_set_version": version, "status": status, "metrics": cand_m, "baseline_metrics": base_m,
                          "failures": failures, "provider": run.provider})
    return run


def start_async(session_factory, *, user_id: str, proposal_id=None, limit: int | None = None) -> str:
    """Gate run in a background thread (real models need minutes per case); returns a job id."""
    job = str(uuid.uuid4())
    _running[job] = {"status": "RUNNING", "proposalId": str(proposal_id) if proposal_id else None,
                     "startedAt": datetime.now(timezone.utc).isoformat()}

    def work() -> None:
        try:
            with session_factory() as db:
                prop = db.get(ChangeProposal, _uuid(proposal_id)) if proposal_id else None
                run = run_gate(db, user_id=user_id, proposal=prop, limit=limit)
                db.commit()
                _running[job].update(status=run.status, gateRunId=str(run.gate_run_id))
        except Exception as exc:  # noqa: BLE001
            log.exception("evaluation gate failed")
            _running[job].update(status="ERROR", error=str(exc)[:500])

    threading.Thread(target=work, name=f"eval-gate-{job[:8]}", daemon=True).start()
    return job


def job_status(job: str) -> dict | None:
    return _running.get(job)


def default_limit() -> int | None:
    v = os.environ.get("EVAL_GATE_MAX_CASES")
    return int(v) if v and v.isdigit() else None


def view(r: EvalGateRun, with_results: bool = False) -> dict:
    out = {"id": str(r.gate_run_id), "candidateLabel": r.candidate_label,
           "proposalId": str(r.proposal_id) if r.proposal_id else None, "goldSetVersion": r.gold_set_version,
           "provider": r.provider, "status": r.status, "metrics": r.metrics, "baselineMetrics": r.baseline_metrics,
           "failures": r.failures or [], "createdBy": r.created_by, "createdAt": r.created_at.isoformat() if r.created_at else None}
    if with_results:
        out["results"] = r.results or []
    return out
