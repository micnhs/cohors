"""M4 SPHT check (API contract docs/api-contract-eval2-mdr87.md section 4).

Only deterministic rule criteria set the category SPHT (CONFIRMED_BY_RULE). An SPHT proposal resting on agent output or a
significant rate signal alone (REVIEW_REQUIRED) protects the 2-day deadline provisionally and needs the medical
reviewer's sphtDecision (CONFIRM/REJECT with justification); a rejection relaxes the deadline only with the RA
confirmation (four-eyes)."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.agents import consensus, mock
from app.agents.tools import DbAgentTools
from app.seed import current_quarter
from app.services import spht
from app.stats import quarter_bounds
from test_deadline_guard import (DEATH, MED, OTHER, RA, REPORTABLE, SECOND, SPHT_HINT, _case, _inject, _insufficient,
                                 _msg, _open)
from test_e2e import SERIOUS_SIGNAL
from test_models_consensus import _audit, _case as _sample_case

PLAIN = SERIOUS_SIGNAL["narrative"]  # serious incident without SPHT keywords
STATS = {"p_value": 0.01, "current_rate_per_1000": 3.0, "baseline_rate_per_1000": 0.3}
SERIOUS = {"category": OTHER, "deadline_key": OTHER}
RATE_OPEN = _msg("SPHT_CRITERION_OPEN_RATE_SIGNAL", ratePer1000=3.0, pValue=0.01)
WHY = "Ratensignal geprüft: Häufung im aktuellen Quartal"


def _rate_signal(monkeypatch, calc_source: str | None = None) -> None:
    """Significant rate signal in the shared statistics snapshot (same numbers for agents 3/4 and the SPHT check)."""
    orig = DbAgentTools.stats_snapshot

    def snapshot(self, *a, **k):
        snap = orig(self, *a, **k)
        assert snap, "device family with exposure expected"
        st = {"ci_low": 1.2, "ci_high": 6.4, **(snap.get("statistics") or {}), **STATS}
        return {**snap, "statistics": st, **({"calc_source": calc_source} if calc_source else {})}

    monkeypatch.setattr(DbAgentTools, "stats_snapshot", snapshot)


def _verifier_non_serious(monkeypatch) -> None:
    """The independent verifier (mock) rates the event non-serious: decision-relevant dissent (VERIFIER_LAXER)."""
    orig = mock.MockProvider.medical_verifier

    def verifier(self, ctx, tools):
        run = orig(self, ctx, tools)
        out = run.output
        out.update(is_serious=False, harm_present=True, severity="NON_SERIOUS", unanticipated=False,
                   expected_side_effect=False)
        out["reportability_tendency"] = consensus.reportability_tendency(out)
        return run

    monkeypatch.setattr(mock.MockProvider, "medical_verifier", verifier)


def _review(client, cid: str, **body):
    return client.post(f"/api/cases/{cid}/medical-review", json=body, headers=MED)


def _ra_confirm(client, cid: str, **extra) -> dict:
    r = client.post(f"/api/cases/{cid}/ra-review", json={**REPORTABLE, "confirmDeadlineChange": True, **extra},
                    headers=RA)
    assert r.status_code == 200, r.text
    return _case(client, cid, RA)


def _medical_decision(case: dict) -> dict:
    return [d for d in case["reviewDecisions"] if d["type"] == "MEDICAL_REVIEW"][-1]


def _spht_events(client, cid: str) -> list[dict]:
    return [e["payload"] for e in _audit(client, cid) if e["eventType"] == "SPHT_DECISION"]


def _listed(client, cid: str) -> dict:
    data = client.get("/api/cases", headers=MED).json()
    return next(c for c in (data["items"] if isinstance(data, dict) else data) if c["id"] == cid)


# ------------------------------------------------------------------------------------------------ build (unit)
def test_rate_signal_alone_is_a_proposal_with_its_statistics_basis():
    chk = spht.build("IE", SERIOUS, {}, STATS, {"same_lot_cluster_size": 2})
    assert (chk["status"], chk["proposed"], chk["proposed_by"]) == ("REVIEW_REQUIRED", True, ["RISK_AGENT"])
    assert chk["criteria_met"] == [] and chk["criteria_open"] == [RATE_OPEN]
    assert chk["statistics_basis"] == {"window": "CALENDAR_QUARTER", "same_lot_cluster_size": 2, "cluster_window_days": 90,
                                       "rate_per_1000": 3.0, "baseline_rate_per_1000": 0.3, "p_value": 0.01,
                                       "source": "SQL"}
    assert all(chk[k] is None for k in ("decision", "decided_by", "decided_by_name", "decided_at", "justification"))
    basis = spht.build("IE", SERIOUS, {}, STATS, source="FABRIC")["statistics_basis"]
    assert (basis["source"], basis["same_lot_cluster_size"], basis["cluster_window_days"]) == ("FABRIC", None, None)
    with pytest.raises(ValueError):
        spht.build("IE", SERIOUS, {}, STATS, source="LAKEHOUSE")


@pytest.mark.parametrize("proposal, statistics", [
    ({"category": "NON_SERIOUS_INCIDENT"}, STATS),  # no SPHT from non-serious events
    (SERIOUS, {**STATS, "p_value": 0.05}),  # not significant
    (SERIOUS, {**STATS, "current_rate_per_1000": 0.3}),  # not above the baseline
    (SERIOUS, {**STATS, "p_value": None}),  # no test result (e.g. no baseline exposure)
    (SERIOUS, None),
])
def test_no_proposal_without_a_significant_serious_rate_signal(proposal, statistics):
    chk = spht.build("IE", proposal, {}, statistics, {"same_lot_cluster_size": 2})
    assert (chk["status"], chk["proposed"], chk["proposed_by"], chk["statistics_basis"]) == ("NOT_PROPOSED", False, [], None)
    assert chk["criteria_met"] == chk["criteria_open"] == []


def test_rule_spht_is_confirmed_by_rule_with_the_met_criteria():
    rule = {"category": "SPHT", "deadline_key": "SPHT", "spht_indicators": ["Mehrere Patienten"]}
    chk = spht.build("IE", rule, {}, STATS, {"same_lot_cluster_size": 3})
    assert (chk["status"], chk["proposed"], chk["proposed_by"]) == ("CONFIRMED_BY_RULE", True, ["RULES", "RISK_AGENT"])
    assert chk["criteria_met"] == [_msg("SPHT_CRITERION_SAME_LOT_CLUSTER", clusterSize=3, windowDays=90),
                                   _msg("SPHT_CRITERION_INDICATOR", indicator="Mehrere Patienten")]
    assert chk["criteria_open"] == []
    # below the rule-pack threshold (EU spht_triggers.min_cluster_same_lot = 3, GB extends EU) the cluster is no
    # criterion; a medical hint on a rule SPHT is a met indicator, not an agent proposal
    chk = spht.build("GB", {"category": "SPHT", "deadline_key": "SPHT"}, {"spht_indicators": [SPHT_HINT]}, None,
                     {"same_lot_cluster_size": 2})
    assert (chk["status"], chk["proposed_by"]) == ("CONFIRMED_BY_RULE", ["RULES"])
    assert chk["criteria_met"] == [_msg("SPHT_CRITERION_INDICATOR", indicator=SPHT_HINT)]


def test_medical_hint_is_a_proposal_only_on_a_reporting_base():
    med = {"spht_indicators": [SPHT_HINT]}
    assert spht.build("IE", {"category": "NON_SERIOUS_INCIDENT"}, med)["status"] == "NOT_PROPOSED"
    assert spht.build("IE", {"category": "INSUFFICIENT_INFORMATION"},
                      {**med, "individual_incident": False})["status"] == "NOT_PROPOSED"
    # a review note ("zu prüfen") is no positive SPHT evidence
    assert spht.build("IE", SERIOUS, {"spht_indicators": ["Häufung im Lot zu prüfen"]})["status"] == "NOT_PROPOSED"
    chk = spht.build("IE", SERIOUS, med)
    assert (chk["status"], chk["proposed_by"]) == ("REVIEW_REQUIRED", ["MEDICAL_AGENT"])
    assert chk["criteria_met"] == [_msg("SPHT_CRITERION_INDICATOR", indicator=SPHT_HINT)]
    assert chk["criteria_open"] == [_msg("SPHT_CRITERION_OPEN_AGENT_ONLY", proposedBy="MEDICAL_AGENT")]
    assert chk["statistics_basis"]["p_value"] is None
    assert spht.build("IE", {"category": "INSUFFICIENT_INFORMATION"}, med)["proposed_by"] == ["MEDICAL_AGENT"]


def test_verifier_and_combined_agent_proposals():
    chk = spht.build("IE", SERIOUS, {}, dissent={"verifier": {"category": OTHER, "deadline": "SPHT"}})
    assert (chk["status"], chk["proposed_by"]) == ("REVIEW_REQUIRED", ["VERIFIER"])
    proposal = {**SERIOUS, "resolution": {"spht_proposed_by": ["RISK_AGENT"]}}
    chk = spht.build("IE", proposal, {"spht_indicators": [SPHT_HINT]}, STATS, dissent={"verifier": {"category": "SPHT"}})
    assert chk["proposed_by"] == ["MEDICAL_AGENT", "RISK_AGENT", "VERIFIER"]
    assert chk["criteria_open"] == [RATE_OPEN, _msg("SPHT_CRITERION_OPEN_AGENT_ONLY",
                                                    proposedBy="MEDICAL_AGENT,RISK_AGENT,VERIFIER")]


def test_reject_target_and_non_spht_category():
    # every SPHT source is ignored; nothing derivable without SPHT -> type None (E8 fallback in the review)
    t = spht.reject_target("IE", {"category": "NON_SERIOUS_INCIDENT"}, {"spht_indicators": [SPHT_HINT]},
                           {"verifier": {"category": "SPHT", "deadline": "SPHT"}})
    assert (t["type"], t["days"], t["applied"]) == (None, None, False)
    pending = {**SERIOUS, "spht_check": {"status": "REVIEW_REQUIRED", "proposed_by": ["RISK_AGENT"]}}
    assert (spht.reject_target("IE", pending, {})["type"], spht.reject_target("IE", pending, {})["days"]) == (OTHER, 15)
    # the remaining protection hints bound the target below
    t = spht.reject_target("IE", pending, {"outcomes": ["DEATH"]})
    assert (t["type"], t["days"], t["applied"]) == (DEATH, 10, True)
    # withdrawing SPHT keeps the seriousness: strictest serious non-SPHT category
    cands = {"rules": "SPHT", "medical_agent": DEATH}
    assert spht.non_spht_category({"category": "SPHT", "resolution": {"candidates": cands}}, {}) == DEATH
    assert spht.non_spht_category({"category": "SPHT"}, {}) == OTHER


# ------------------------------------------------------------------------------------------------ review flow (API)
def test_rate_signal_proposal_needs_the_expert_decision(client, monkeypatch):
    _rate_signal(monkeypatch)
    case = _inject(client, "SPHT-RATE-1", narrative=PLAIN)
    cid, crit = case["id"], case["criticalityProposal"]
    base = crit["ruleCategory"]
    assert base in (DEATH, OTHER) and not crit["spht"] and "manualAssessmentRequired" not in crit["sphtCheck"]
    chk = crit["sphtCheck"]
    assert (chk["status"], chk["proposed"], chk["proposedBy"], chk["decisionRequired"]) == (
        "REVIEW_REQUIRED", True, ["RISK_AGENT"], True)
    assert chk["criteriaMet"] == [] and chk["criteriaOpen"] == [RATE_OPEN]
    b = chk["statisticsBasis"]
    assert (b["window"], b["ratePer1000"], b["baselineRatePer1000"], b["pValue"], b["source"]) == (
        "CALENDAR_QUARTER", 3.0, 0.3, 0.01, "SQL")
    # provisional 2-day protection until the decision
    first = _open(case, "SPHT")
    assert len(first) == 1 and first[0]["provisional"] and not _open(case, base)
    prot = case["deadlineProtection"]
    assert (prot["protectiveDeadlineType"], prot["protectiveDeadlineDays"], prot["protectiveDeadlineApplied"]) == (
        "SPHT", 2, True)
    assert prot["reasons"] == [_msg("DEADLINE_PROTECTION_SPHT_PROPOSED", proposedBy="RISK_AGENT")]
    assert _listed(client, cid)["sphtReviewRequired"] is True
    for body, code in (
        ({"action": "ACCEPT", "justification": "ok"}, "SPHT_DECISION_REQUIRED"),
        ({"action": "ACCEPT_WITH_CHANGES", "changes": {"spht": True}, "reasonCode": "CATEGORY_WRONG",
          "justification": WHY}, "SPHT_DECISION_REQUIRED"),
        ({"action": "ACCEPT", "sphtDecision": "CONFIRM", "justification": "  "}, "JUSTIFICATION_REQUIRED"),
        ({"action": "ACCEPT_WITH_CHANGES", "sphtDecision": "REJECT", "changes": {"spht": True},
          "justification": WHY}, "VALIDATION_ERROR"),
        ({"action": "ACCEPT_WITH_CHANGES", "sphtDecision": "REJECT", "changes": {"deadlineDays": 2},
          "justification": WHY}, "VALIDATION_ERROR"),
        ({"action": "ACCEPT_WITH_CHANGES", "sphtDecision": "CONFIRM", "changes": {"category": "SERIOUS_INCIDENT"},
          "reasonCode": "CATEGORY_WRONG", "justification": WHY}, "VALIDATION_ERROR"),
        ({"action": "ACCEPT_WITH_CHANGES", "sphtDecision": "CONFIRM", "changes": {"serious": False},
          "reasonCode": "SEVERITY_WRONG", "justification": WHY}, "VALIDATION_ERROR"),
    ):
        r = _review(client, cid, **body)
        assert (r.status_code, r.json()["code"]) == (422, code), (body, r.text)
    case = _case(client, cid)
    assert case["status"] == "MEDICAL_REVIEW" and case["criticalityProposal"]["sphtCheck"]["decision"] is None
    assert not _spht_events(client, cid)
    r = _review(client, cid, action="ACCEPT", sphtDecision="CONFIRM", justification=WHY)
    assert r.status_code == 200 and r.json()["status"] == "RA_REVIEW", r.text
    case = _case(client, cid, RA)
    crit = case["criticalityProposal"]
    assert (crit["ruleCategory"], crit["spht"], crit["deadlineDays"]) == ("SPHT", True, 2)
    chk = crit["sphtCheck"]
    assert (chk["status"], chk["decision"], chk["decidedBy"], chk["justification"], chk["decisionRequired"]) == (
        "CONFIRMED_BY_REVIEWER", "CONFIRM", "dr.mueller", WHY, False)
    assert chk["decidedAt"] and chk["proposedBy"] == ["RISK_AGENT"]
    dl = _open(case, "SPHT")
    assert len(dl) == 1 and not dl[0]["provisional"]
    assert _listed(client, cid)["sphtReviewRequired"] is False
    # confirming the agents' proposal is a change without an AI error (NEW_INFORMATION)
    rd = _medical_decision(case)
    assert (rd["action"], rd["sphtDecision"], rd["reasonCode"]) == ("ACCEPT_WITH_CHANGES", "CONFIRM", "NEW_INFORMATION")
    assert {"field": "category", "before": base, "after": "SPHT", "reasonCode": "NEW_INFORMATION"} in rd["changes"]
    [p] = _spht_events(client, cid)
    assert (p["decision"], p["status"], p["explicit"], p["proposedBy"]) == (
        "CONFIRM", "CONFIRMED_BY_REVIEWER", True, ["RISK_AGENT"])
    assert (p["category_before"], p["category_after"], p["deadline_key"], p["review_decision_id"]) == (
        base, "SPHT", "SPHT", rd["id"])


def test_rejected_proposal_relaxes_only_with_the_ra_confirmation(client, monkeypatch):
    _rate_signal(monkeypatch)
    case = _inject(client, "SPHT-RATE-2", narrative=PLAIN)
    cid, base = case["id"], case["criticalityProposal"]["ruleCategory"]
    # the decision belongs to ACCEPT / ACCEPT_WITH_CHANGES; DEFER ignores it and the proposal stays open
    r = _review(client, cid, action="DEFER", sphtDecision="CONFIRM", justification="Rückfrage zur Statistik")
    assert r.status_code == 200, r.text
    case = _case(client, cid)
    assert case["status"] == "DEFERRED" and case["criticalityProposal"]["sphtCheck"]["decisionRequired"] is True
    assert _listed(client, cid)["sphtReviewRequired"] is True and not _spht_events(client, cid)
    assert _review(client, cid, action="REACTIVATE", justification="Statistik geklärt").status_code == 200
    why = "Ratensignal durch Meldekampagne erklärt, keine Häufung"
    r = _review(client, cid, action="ACCEPT", sphtDecision="REJECT", justification=why)
    assert r.status_code == 200, r.text
    case = _case(client, cid, RA)
    crit = case["criticalityProposal"]
    assert crit["ruleCategory"] == base and not crit["spht"]
    chk = crit["sphtCheck"]
    assert (chk["status"], chk["decision"], chk["decidedBy"], chk["decisionRequired"]) == (
        "REJECTED_BY_REVIEWER", "REJECT", "dr.mueller", False)
    # the running SPHT deadline is only relaxed after the RA confirmation (four-eyes)
    assert _open(case, "SPHT") and not _open(case, base)
    pend = case["deadlineProtection"]["pendingRelaxation"]
    assert (pend["source"], pend["proposedBy"], pend["canConfirm"]) == ("SPHT_REJECTED", "dr.mueller", True)
    assert [a["deadlineType"] for a in pend["after"]] == [base]
    rd = _medical_decision(case)
    assert (rd["action"], rd["sphtDecision"], rd["changes"]) == ("ACCEPT", "REJECT", [])
    [p] = _spht_events(client, cid)
    assert (p["decision"], p["status"], p["explicit"], p["deadline_key"]) == ("REJECT", "REJECTED_BY_REVIEWER", True, base)
    case = _ra_confirm(client, cid)
    assert not _open(case, "SPHT") and len(_open(case, base)) == 1


def test_statistics_basis_names_the_calculation_source(client, monkeypatch):
    _rate_signal(monkeypatch, calc_source="fabric")
    case = _inject(client, "SPHT-FABRIC", narrative=PLAIN)
    assert case["criticalityProposal"]["sphtCheck"]["statisticsBasis"]["source"] == "FABRIC"
    monkeypatch.undo()
    _rate_signal(monkeypatch, calc_source="sql_fallback")  # Fabric not current -> computed on Azure SQL
    case = _inject(client, "SPHT-FALLBACK", narrative=PLAIN, **SECOND)
    assert case["criticalityProposal"]["sphtCheck"]["statisticsBasis"]["source"] == "SQL"


def _quarter_start() -> date:
    return quarter_bounds(current_quarter())[0]


@pytest.mark.skipif(date.today() - timedelta(days=9) < _quarter_start(),
                    reason="S03 events (up to 9 days ago) must fall into the current calendar quarter")
def test_s03_series_rate_signal_then_rule_cluster(client):
    a = _sample_case(client, "S03a-ICD-BATTERIE")
    assert (a["ruleCategory"], a["criticalityProposal"]["sphtCheck"]["status"]) == (DEATH, "NOT_PROPOSED")
    b = _sample_case(client, "S03b-ICD-BATTERIE")
    chk = b["criticalityProposal"]["sphtCheck"]
    assert (b["ruleCategory"], chk["status"], chk["proposedBy"], chk["decisionRequired"]) == (
        DEATH, "REVIEW_REQUIRED", ["RISK_AGENT"], True)
    basis = chk["statisticsBasis"]
    assert basis["pValue"] < 0.05 and basis["ratePer1000"] > basis["baselineRatePer1000"]
    assert (basis["sameLotClusterSize"], basis["clusterWindowDays"], basis["source"]) == (2, 90, "SQL")
    assert [m["messageCode"] for m in chk["criteriaOpen"]] == ["SPHT_CRITERION_OPEN_RATE_SIGNAL"]
    assert b["deadlineProtection"]["protectiveDeadlineType"] == "SPHT" and _open(b, "SPHT")
    c = _sample_case(client, "S03c-ICD-BATTERIE")
    chk = c["criticalityProposal"]["sphtCheck"]
    assert (c["ruleCategory"], chk["status"], chk["proposedBy"], chk["decisionRequired"]) == (
        "SPHT", "CONFIRMED_BY_RULE", ["RULES", "RISK_AGENT"], False)
    assert [m["messageCode"] for m in chk["criteriaMet"]] == ["SPHT_CRITERION_SAME_LOT_CLUSTER", "SPHT_CRITERION_INDICATOR"]
    assert chk["criteriaMet"][0] == _msg("SPHT_CRITERION_SAME_LOT_CLUSTER", clusterSize=3, windowDays=90)
    # a rule-confirmed SPHT takes no sphtDecision (a deviation goes through ACCEPT_WITH_CHANGES)
    r = _review(client, c["id"], action="ACCEPT", sphtDecision="REJECT", justification=WHY)
    assert (r.status_code, r.json()["code"]) == (422, "VALIDATION_ERROR"), r.text


def test_reject_without_derivable_deadline_falls_back_to_ten_days(client, monkeypatch):
    """E8 (VORLÄUFIG): nothing derivable without SPHT -> conservative 10 days, still subject to the RA confirmation."""
    _insufficient(monkeypatch, spht_hint=True)
    monkeypatch.setattr(spht, "reject_target", lambda *a, **k: {"proposal_type": None, "type": None, "days": None,
                                                                "applied": False, "reasons": []})
    case = _inject(client, "SPHT-E8")
    cid = case["id"]
    assert case["criticalityProposal"]["sphtCheck"]["proposedBy"] == ["MEDICAL_AGENT"]
    r = _review(client, cid, action="ACCEPT", sphtDecision="REJECT", justification="Keine Häufung belegt")
    assert r.status_code == 200, r.text
    case = _case(client, cid, RA)
    prot = case["deadlineProtection"]
    assert _msg("DEADLINE_RELAXATION_SPHT_REJECT_FALLBACK") in prot["reasons"]
    pend = prot["pendingRelaxation"]
    assert pend["source"] == "SPHT_REJECTED" and [a["deadlineType"] for a in pend["after"]] == [DEATH]
    assert [p["deadline_key"] for p in _spht_events(client, cid)] == [DEATH]
    # the RA review keeps the rejection target instead of the 15-day default for insufficient information
    # (REPORTABLE deviates from the AI tendency of an insufficient-information case -> correction reason)
    case = _ra_confirm(client, cid, reasonCode="NEW_INFORMATION")
    assert not _open(case, "SPHT") and len(_open(case, DEATH)) == 1 and not _open(case, OTHER)


def test_spht_decision_next_to_a_dissent_resolution(client, monkeypatch):
    """CONFIRM is an own SPHT category change: next to a verifier dissent it fits OWN_ASSESSMENT only (contract section
    2: ADOPT_VERIFIER / KEEP_PRIMARY with a contradicting category change -> DISSENT_RESOLUTION_CONFLICT)."""
    _rate_signal(monkeypatch)
    _verifier_non_serious(monkeypatch)
    case = _inject(client, "SPHT-DIS-1", narrative=PLAIN)
    cid, base = case["id"], case["criticalityProposal"]["ruleCategory"]
    dis = case["medicalAssessment"]["dissent"]
    assert (dis["direction"], dis["resolutionRequired"]) == ("VERIFIER_LAXER", True)
    # the verifier sees neither correlation nor statistics and implies no SPHT: the proposal stays the risk agent's
    chk = case["criticalityProposal"]["sphtCheck"]
    assert (chk["status"], chk["proposedBy"]) == ("REVIEW_REQUIRED", ["RISK_AGENT"]) and _open(case, "SPHT")
    for body, code in (
        ({"action": "ACCEPT", "dissentResolution": "KEEP_PRIMARY", "justification": WHY}, "SPHT_DECISION_REQUIRED"),
        ({"action": "ACCEPT", "sphtDecision": "CONFIRM", "justification": WHY}, "DISSENT_RESOLUTION_REQUIRED"),
        ({"action": "ACCEPT", "sphtDecision": "CONFIRM", "dissentResolution": "KEEP_PRIMARY", "justification": WHY},
         "DISSENT_RESOLUTION_CONFLICT"),
        ({"action": "ACCEPT", "sphtDecision": "CONFIRM", "dissentResolution": "ADOPT_VERIFIER", "justification": WHY},
         "DISSENT_RESOLUTION_CONFLICT"),
    ):
        r = _review(client, cid, **body)
        assert (r.status_code, r.json()["code"]) == (422, code), (body, r.text)
    r = _review(client, cid, action="ACCEPT", sphtDecision="CONFIRM", dissentResolution="OWN_ASSESSMENT",
                justification=WHY)
    assert r.status_code == 200, r.text
    case = _case(client, cid, RA)
    assert case["ruleCategory"] == "SPHT" and case["criticalityProposal"]["sphtCheck"]["status"] == "CONFIRMED_BY_REVIEWER"
    rd = _medical_decision(case)
    assert (rd["action"], rd["sphtDecision"], rd["dissentResolution"]) == (
        "ACCEPT_WITH_CHANGES", "CONFIRM", "OWN_ASSESSMENT")
    # REJECT + adopting the laxer verifier category: the SPHT protection still waits for the RA confirmation
    c2 = _inject(client, "SPHT-DIS-2", narrative=PLAIN, **SECOND)
    r = _review(client, c2["id"], action="ACCEPT", sphtDecision="REJECT", dissentResolution="ADOPT_VERIFIER",
                justification=WHY)
    assert r.status_code == 200, r.text
    c2 = _case(client, c2["id"], RA)
    assert c2["ruleCategory"] == "NON_SERIOUS_INCIDENT" != base
    assert c2["criticalityProposal"]["sphtCheck"]["status"] == "REJECTED_BY_REVIEWER" and _open(c2, "SPHT")
    pend = c2["deadlineProtection"]["pendingRelaxation"]
    assert (pend["source"], pend["after"]) == ("SPHT_REJECTED", [])
    rd = _medical_decision(c2)
    assert (rd["sphtDecision"], rd["dissentResolution"], rd["reasonCode"]) == ("REJECT", "ADOPT_VERIFIER", "CATEGORY_WRONG")


def test_withdrawing_a_rule_spht_is_a_rejection_that_keeps_the_seriousness(client):
    case = _inject(client, "SPHT-RULE")
    cid = case["id"]
    chk = case["criticalityProposal"]["sphtCheck"]
    assert (case["ruleCategory"], chk["status"], chk["decisionRequired"]) == ("SPHT", "CONFIRMED_BY_RULE", False)
    r = _review(client, cid, action="ACCEPT_WITH_CHANGES", changes={"spht": False}, reasonCode="CATEGORY_WRONG",
                justification="Keine Häufung belegt – Einzelfall")
    assert r.status_code == 200, r.text
    case = _case(client, cid, RA)
    crit = case["criticalityProposal"]
    assert (crit["ruleCategory"], crit["serious"], crit["spht"]) == (DEATH, True, False)
    chk = crit["sphtCheck"]
    assert (chk["status"], chk["decision"], chk["decidedBy"], chk["proposedBy"]) == (
        "REJECTED_BY_REVIEWER", "REJECT", "dr.mueller", ["RULES"])
    pend = case["deadlineProtection"]["pendingRelaxation"]
    assert pend["source"] == "SPHT_REJECTED" and [a["deadlineType"] for a in pend["after"]] == [DEATH]
    rd = _medical_decision(case)
    assert (rd["action"], rd["sphtDecision"], rd["reasonCode"]) == ("ACCEPT_WITH_CHANGES", "REJECT", "CATEGORY_WRONG")
    [p] = _spht_events(client, cid)
    assert (p["decision"], p["explicit"], p["category_before"], p["category_after"]) == ("REJECT", False, "SPHT", DEATH)


def test_manual_spht_without_proposal_is_confirmed_by_the_reviewer(client):
    case = _inject(client, "SPHT-MANUAL", narrative=PLAIN)
    cid = case["id"]
    chk = case["criticalityProposal"]["sphtCheck"]
    assert (chk["status"], chk["proposed"], chk["decisionRequired"], chk["statisticsBasis"]) == (
        "NOT_PROPOSED", False, False, None)
    assert case["criticalityProposal"]["sphtCheck"]["proposedBy"] == [] and not _open(case, "SPHT")
    r = _review(client, cid, action="ACCEPT", sphtDecision="CONFIRM", justification=WHY)
    assert (r.status_code, r.json()["code"]) == (422, "VALIDATION_ERROR"), r.text
    r = _review(client, cid, action="ACCEPT_WITH_CHANGES", changes={"spht": True}, reasonCode="CATEGORY_WRONG",
                justification="Zwei weitere Fälle derselben Charge telefonisch gemeldet")
    assert r.status_code == 200, r.text
    case = _case(client, cid, RA)
    chk = case["criticalityProposal"]["sphtCheck"]
    assert (case["ruleCategory"], chk["status"], chk["proposed"], chk["decision"], chk["decidedBy"]) == (
        "SPHT", "CONFIRMED_BY_REVIEWER", False, "CONFIRM", "dr.mueller")
    dl = _open(case, "SPHT")
    assert len(dl) == 1 and not dl[0]["provisional"]
    assert _medical_decision(case)["sphtDecision"] == "CONFIRM"
    [p] = _spht_events(client, cid)
    assert (p["decision"], p["explicit"], p["proposedBy"]) == ("CONFIRM", False, [])
