"""SPHT check (API contract docs/api-contract-eval2-mdr87.md section 4, M4).

Only the deterministic rule criteria (positive SPHT indicators, same-lot cluster at the rule-pack threshold, learned
rules) set the category SPHT (``CONFIRMED_BY_RULE``). An SPHT proposal that rests on agent output alone – positive
indicators of the medical assessment, a significant rate signal of the risk statistics, an SPHT category of an agent or
the verifier – is no category: it needs the medical reviewer's ``sphtDecision`` (``REVIEW_REQUIRED``) and protects the
2-day deadline provisionally until then (``deadlines.protection_target``).

Stored as ``case.proposal["spht_check"]`` (snake_case); ``view`` renders ``criticalityProposal.sphtCheck``.
"""
from __future__ import annotations

import copy

from .. import rules
from ..agents import consensus
from . import deadlines
from .dissent import OPEN_STATES

ORDER = ("RULES", "MEDICAL_AGENT", "RISK_AGENT", "VERIFIER")
BASIS_SOURCES = ("SQL", "FABRIC")
RATE_SIGNAL_ALPHA = 0.05
# the rate signal of the risk statistics only counts for serious incidents (no SPHT from non-serious events)
RATE_SIGNAL_CATEGORIES = ("SPHT", "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION", "OTHER_SERIOUS_INCIDENT")
NON_SPHT_SERIOUS = ("DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION", "OTHER_SERIOUS_INCIDENT")
DECISION_STATUS = {"CONFIRM": "CONFIRMED_BY_REVIEWER", "REJECT": "REJECTED_BY_REVIEWER"}
# E8 (VORLÄUFIG): target of the relaxation after REJECT when no reporting deadline is derivable without SPHT
FALLBACK_KEY = "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION"


def _ordered(names) -> list[str]:
    s = {n for n in names if n}
    return [n for n in ORDER if n in s] + sorted(s - set(ORDER))


def _num(v) -> float | int | None:
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _rate_signal(category: str | None, statistics: dict | None) -> bool:
    st = statistics or {}
    p, cur, base = (_num(st.get(k)) for k in ("p_value", "current_rate_per_1000", "baseline_rate_per_1000"))
    return (category in RATE_SIGNAL_CATEGORIES and None not in (p, cur, base)
            and p < RATE_SIGNAL_ALPHA and cur > base)


def _has_base(proposal: dict, med: dict) -> bool:
    """A medical SPHT hint only tightens an existing reporting deadline (contract section 1.1 no. 3)."""
    return bool(proposal.get("deadline_key")) or (
        proposal.get("category") == "INSUFFICIENT_INFORMATION" and med.get("individual_incident", True) is not False)


def _indicators(items) -> list[dict]:
    return [deadlines.message("SPHT_CRITERION_INDICATOR", indicator=i) for i in dict.fromkeys(items or []) if i]


def build(jurisdiction: str, proposal: dict | None, med: dict | None, statistics: dict | None = None,
          corr: dict | None = None, dissent: dict | None = None, source: str = "SQL") -> dict:
    """SPHT check of a first assessment (AI run or fail-safe); decision fields empty. ``source`` names where the
    statistics were computed: ``FABRIC`` (consistency-checked Fabric views) or ``SQL`` (Azure SQL, incl. fallback)."""
    if source not in BASIS_SOURCES:
        raise ValueError(f"unknown statistics source {source!r}")
    proposal, med = proposal or {}, med or {}
    category = proposal.get("category")
    triggers = rules.load_pack(jurisdiction)["seriousness"]["spht_triggers"]
    positive = rules.split_spht_indicators(med.get("spht_indicators"), med.get("spht_review_notes"))[0]
    agents = set((proposal.get("resolution") or {}).get("spht_proposed_by") or [])
    if positive and category != "SPHT" and _has_base(proposal, med):
        agents.add("MEDICAL_AGENT")
    verifier = (dissent or {}).get("verifier") or {}
    if "SPHT" in (verifier.get("category"), verifier.get("deadline")):
        agents.add("VERIFIER")
    rate = _rate_signal(category, statistics)
    st = statistics or {}
    cluster = _num((corr or {}).get("same_lot_cluster_size"))
    met: list[dict] = []
    open_: list[dict] = []
    if category == "SPHT":
        status, by = "CONFIRMED_BY_RULE", {"RULES", *agents, *(("RISK_AGENT",) if rate else ())}
        if cluster is not None and cluster >= triggers["min_cluster_same_lot"]:
            met.append(deadlines.message("SPHT_CRITERION_SAME_LOT_CLUSTER", clusterSize=cluster,
                                         windowDays=triggers.get("cluster_window_days")))
        met += _indicators(proposal.get("spht_indicators") or positive)
    elif agents or rate:
        status, by = "REVIEW_REQUIRED", {*agents, *(("RISK_AGENT",) if rate else ())}
        if "MEDICAL_AGENT" in agents:
            met += _indicators(positive)
        if rate:
            open_.append(deadlines.message("SPHT_CRITERION_OPEN_RATE_SIGNAL",
                                           ratePer1000=_num(st.get("current_rate_per_1000")),
                                           pValue=_num(st.get("p_value"))))
        if agents:
            open_.append(deadlines.message("SPHT_CRITERION_OPEN_AGENT_ONLY", proposedBy=",".join(_ordered(agents))))
    else:
        status, by = "NOT_PROPOSED", set()
    proposed = status != "NOT_PROPOSED"
    basis = None
    if proposed:
        basis = {"window": "CALENDAR_QUARTER", "same_lot_cluster_size": cluster,
                 "cluster_window_days": triggers.get("cluster_window_days") if cluster is not None else None,
                 "rate_per_1000": _num(st.get("current_rate_per_1000")),
                 "baseline_rate_per_1000": _num(st.get("baseline_rate_per_1000")),
                 "p_value": _num(st.get("p_value")), "source": source}
    return {"proposed": proposed, "proposed_by": _ordered(by), "status": status, "criteria_met": met,
            "criteria_open": open_, "statistics_basis": basis, "decision": None, "decided_by": None,
            "decided_by_name": None, "decided_at": None, "justification": None}


def check(case) -> dict:
    """Stored check; cases assessed before M4 fall back to the AI category (rule SPHT or not proposed)."""
    chk = (case.proposal or {}).get("spht_check")
    if isinstance(chk, dict):
        return chk
    rule = case.ai_category == "SPHT"
    return {"proposed": rule, "proposed_by": ["RULES"] if rule else [],
            "status": "CONFIRMED_BY_RULE" if rule else "NOT_PROPOSED"}


def review_required(case) -> bool:
    """``decisionRequired`` / ``CaseSummary.sphtReviewRequired``: open agent-only SPHT proposal in an open state."""
    chk = check(case)
    return chk.get("status") == "REVIEW_REQUIRED" and not chk.get("decision") and case.status in OPEN_STATES


def view(case) -> dict:
    chk = check(case)
    b = chk.get("statistics_basis")
    basis = None if not b else {
        "window": b.get("window") or "CALENDAR_QUARTER", "sameLotClusterSize": b.get("same_lot_cluster_size"),
        "clusterWindowDays": b.get("cluster_window_days"), "ratePer1000": b.get("rate_per_1000"),
        "baselineRatePer1000": b.get("baseline_rate_per_1000"), "pValue": b.get("p_value"),
        "source": b.get("source") or "SQL"}
    return {"proposed": bool(chk.get("proposed")), "proposedBy": list(chk.get("proposed_by") or []),
            "status": chk.get("status") or "NOT_PROPOSED", "criteriaMet": list(chk.get("criteria_met") or []),
            "criteriaOpen": list(chk.get("criteria_open") or []), "statisticsBasis": basis,
            "decisionRequired": review_required(case), "decision": chk.get("decision"),
            "decidedBy": chk.get("decided_by"), "decidedByName": chk.get("decided_by_name"),
            "decidedAt": chk.get("decided_at"), "justification": chk.get("justification")}


def non_spht_category(proposal: dict | None, med: dict | None) -> str:
    """``changes.spht = false`` on an SPHT case: the strictest serious non-SPHT category of rules, agents and the
    medical assessment (default other serious incident – the seriousness itself is not withdrawn)."""
    proposal = proposal or {}
    cats = set(((proposal.get("resolution") or {}).get("candidates") or {}).values())
    cats |= {consensus.implied_category(med or {}), proposal.get("category")}
    return next((c for c in NON_SPHT_SERIOUS if c in cats), "OTHER_SERIOUS_INCIDENT")


def reject_target(jurisdiction: str, proposal: dict | None, med: dict | None, dissent: dict | None = None) -> dict:
    """``protection_target`` without the SPHT proposal (contract section 4, REJECT target 2): the deadline of the
    category without SPHT, bounded below by the remaining protection hints. ``type`` None = nothing derivable (E8)."""
    p = copy.deepcopy(proposal or {})
    p["spht_check"] = {**(p.get("spht_check") or {}), "status": "NOT_PROPOSED"}
    res = p.get("resolution")
    if isinstance(res, dict) and isinstance(res.get("candidates"), dict):
        res["candidates"] = {k: v for k, v in res["candidates"].items() if v != "SPHT"}
    m = {**(med or {}), "spht_indicators": []}
    d = copy.deepcopy(dissent) if dissent else None
    if d and isinstance(d.get("verifier"), dict) and d["verifier"].get("deadline") == "SPHT":
        d["verifier"]["deadline"] = None
    target = deadlines.protection_target(jurisdiction, p, m, d)
    if target.get("type") == "SPHT":
        target = {**target, "type": None, "days": None, "applied": False, "reasons": []}
    return target
