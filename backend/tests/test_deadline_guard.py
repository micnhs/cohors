"""Deadline guard R1 (MDR Art. 87(6)/(7), docs/api-contract-eval2-mdr87.md section 1).

Automatic paths (AI run/re-run, fail-safe) never relax or cancel an open reporting deadline; SPHT/10-day hints of the
first assessment win over the 15-day default for insufficient information; a relaxation by the medical review waits for
the RA confirmation (four-eyes); a later awareness date is not accepted, not even with a justification."""
from __future__ import annotations

from app import auth
from app.agents import consensus, mock
from app.services import deadlines
from conftest import as_user
from test_e2e import SERIOUS_SIGNAL

MED, RA, PRRC, AUD, DUAL = (as_user(u) for u in ("dr.mueller", "s.schmidt", "j.keller", "k.becker", "dr.dual"))
SPHT_NARRATIVE = SERIOUS_SIGNAL["narrative"] + " Mehrere Patienten aus derselben Charge sind betroffen."
SPHT_HINT = "mehrere Patienten derselben Charge betroffen"
DEATH, OTHER = "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION", "OTHER_SERIOUS_INCIDENT"
OPEN = ("OPEN", "BREACHED")  # the view shows an open deadline past its due date as BREACHED
SECOND = {"eventDate": "2026-11-12", "patient": {"ageYears": 66, "sex": "F"}}  # not a duplicate of the first signal
DOWNGRADE = {"action": "ACCEPT_WITH_CHANGES", "changes": {"category": "SERIOUS_INCIDENT"}, "reasonCode": "CATEGORY_WRONG",
             "justification": "Keine Häufung belegt – Einzelfall"}
REPORTABLE = {"decision": "REPORTABLE", "reportType": "MIR_INITIAL", "jurisdictions": ["IE"],
              "justification": "Meldepflichtiges Vorkommnis"}


def _msg(code: str, **params) -> dict:
    return {"messageCode": code, "messageParams": params}


def _case(client, cid: str, headers=MED) -> dict:
    r = client.get(f"/api/cases/{cid}", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def _inject(client, ref: str, narrative: str = SPHT_NARRATIVE, **over) -> dict:
    r = client.post("/api/signals", json={**SERIOUS_SIGNAL, "narrative": narrative, "externalRef": ref, **over}, headers=MED)
    assert r.status_code == 201, r.text
    return _case(client, r.json()["caseId"])


def _event_types(client, cid: str) -> set[str]:
    a = client.get(f"/api/cases/{cid}/audit", headers=AUD).json()
    return {e["eventType"] for e in (a["items"] if isinstance(a, dict) else a)}


def _open(case: dict, deadline_type: str) -> list[dict]:
    return [d for d in case["deadlines"] if d["deadlineType"] == deadline_type and d["status"] in OPEN]


def _rerun(client, cid: str) -> dict:
    r = client.post(f"/api/cases/{cid}/rerun-ai", json={"justification": "Neubewertung"}, headers=MED)
    assert r.status_code == 202, r.text
    return _case(client, cid)


def _insufficient(monkeypatch, *, spht_hint: bool = False) -> None:
    """Medical agent (mock) reports insufficient information: device relation unclear, no outcome, not serious –
    optionally with a positive SPHT hint (several patients of the same lot)."""
    orig = mock.MockProvider.medical

    def medical(self, ctx, tools):
        run = orig(self, ctx, tools)
        run.output.update(device_related=None, causality="INSUFFICIENT_INFORMATION", information_sufficient=False,
                          outcomes=[], severity="NONE", is_serious=False, harm_present=False, unanticipated=False,
                          expected_side_effect=False, loss_of_therapy=False,
                          spht_indicators=[SPHT_HINT] if spht_hint else [], spht_review_notes=[])
        run.output["reportability_tendency"] = consensus.reportability_tendency(run.output)
        run.output["implied_category"] = consensus.implied_category(run.output)
        return run

    monkeypatch.setattr(mock.MockProvider, "medical", medical)


def _fail_agent(monkeypatch) -> None:
    def boom(*a, **k):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(mock.MockProvider, "medical", boom)


def test_protection_target_hints_win_over_insufficient_default():
    ins = {"category": "INSUFFICIENT_INFORMATION", "deadline_key": None}
    t = deadlines.protection_target("IE", ins, {"spht_indicators": [SPHT_HINT]})
    assert (t["type"], t["days"], t["applied"], t["proposal_type"]) == ("SPHT", 2, True, None)
    assert t["reasons"] == [_msg("DEADLINE_PROTECTION_SPHT_PROPOSED", proposedBy="MEDICAL_AGENT")]
    t = deadlines.protection_target("IE", ins, {"severity": "DEATH"})
    assert (t["type"], t["days"]) == (DEATH, 10) and t["reasons"] == [_msg("DEADLINE_PROTECTION_DEATH_OR_UNANTICIPATED")]
    t = deadlines.protection_target("IE", ins, {"loss_of_therapy_active_implant": True})
    assert (t["type"], t["days"]) == (DEATH, 10) and t["reasons"] == [_msg("DEADLINE_PROTECTION_THERAPY_LOSS")]
    t = deadlines.protection_target("IE", ins, {})
    assert (t["type"], t["days"], t["applied"]) == (OTHER, 15, True)
    assert t["reasons"] == [_msg("DEADLINE_PROTECTION_INSUFFICIENT_INFORMATION")]
    # a review note ("zu prüfen") is no positive SPHT evidence
    assert deadlines.protection_target("IE", ins, {"spht_indicators": ["Häufung im Lot zu prüfen"]})["type"] == OTHER


def test_protection_target_base_verifier_and_proposal():
    # without a reportable base a keyword hint creates no deadline ...
    t = deadlines.protection_target("IE", {"category": "NON_SERIOUS_INCIDENT"}, {"spht_indicators": [SPHT_HINT]})
    assert t["type"] is None and not t["applied"]
    assert deadlines.protection_target("IE", {"category": "INSUFFICIENT_INFORMATION"},
                                       {"individual_incident": False})["type"] is None
    # ... the independent verifier deadline always counts
    t = deadlines.protection_target("IE", {"category": "NON_SERIOUS_INCIDENT"}, {}, {"verifier": {"deadline": OTHER}})
    assert (t["type"], t["applied"]) == (OTHER, True)
    assert t["reasons"] == [_msg("DEADLINE_PROTECTION_VERIFIER_STRICTER", days=15)]
    # a stricter proposal stays as it is, a shorter hint tightens a longer proposal
    t = deadlines.protection_target("IE", {"category": "SPHT", "deadline_key": "SPHT"}, {"outcomes": ["DEATH"]})
    assert (t["type"], t["applied"], t["reasons"]) == ("SPHT", False, [])
    t = deadlines.protection_target("IE", {"category": OTHER, "deadline_key": OTHER}, {"outcomes": ["DEATH"]})
    assert (t["type"], t["days"], t["applied"], t["proposal_type"]) == (DEATH, 10, True, OTHER)
    t = deadlines.protection_target("IE", {"category": None, "deadline_key": DEATH}, None, base_key=DEATH,
                                    base_reason="DEADLINE_PROTECTION_FAILSAFE")
    assert (t["type"], t["days"], t["applied"], t["proposal_type"]) == (DEATH, 10, True, None)
    assert t["reasons"] == [_msg("DEADLINE_PROTECTION_FAILSAFE")]


def test_first_assessment_spht_hint_beats_insufficient_default(client, monkeypatch):
    _insufficient(monkeypatch, spht_hint=True)
    case = _inject(client, "DG-1")
    cid = case["id"]
    assert case["status"] == "MEDICAL_REVIEW" and case["ruleCategory"] == "INSUFFICIENT_INFORMATION"
    spht = _open(case, "SPHT")
    assert len(spht) == 1 and spht[0]["provisional"] and spht[0]["legalBasis"].startswith("PROVISORISCH")
    assert not _open(case, OTHER)
    prot = case["deadlineProtection"]
    assert prot["protectiveDeadlineApplied"] and prot["protectiveDeadlineType"] == "SPHT"
    assert prot["protectiveDeadlineDays"] == 2 and prot["proposalDeadlineType"] is None
    assert prot["reasons"] == [_msg("DEADLINE_PROTECTION_SPHT_PROPOSED", proposedBy="MEDICAL_AGENT")]
    spht_check = case["criticalityProposal"]["sphtCheck"]
    assert (spht_check["status"], spht_check["proposedBy"], spht_check["decisionRequired"]) == (
        "REVIEW_REQUIRED", ["MEDICAL_AGENT"], True)
    # M4: an agent-only SPHT proposal needs the expert decision
    url = f"/api/cases/{cid}/medical-review"
    r = client.post(url, json={"action": "ACCEPT", "justification": "ok"}, headers=MED)
    assert r.status_code == 422 and r.json()["code"] == "SPHT_DECISION_REQUIRED", r.text
    # rejecting SPHT does not let the 15-day default displace the running SPHT deadline either
    r = client.post(url, json={"action": "ACCEPT", "sphtDecision": "REJECT", "justification": "Keine Häufung belegt"},
                    headers=MED)
    assert r.status_code == 200, r.text
    case = _case(client, cid, RA)
    assert [d["id"] for d in _open(case, "SPHT")] == [spht[0]["id"]] and not _open(case, OTHER)
    pend = case["deadlineProtection"]["pendingRelaxation"]
    assert pend["source"] == "SPHT_REJECTED" and pend["canConfirm"]
    assert [a["deadlineType"] for a in pend["after"]] == [OTHER]


def test_rerun_with_insufficient_information_keeps_running_spht_deadline(client, monkeypatch):
    case = _inject(client, "DG-2")
    cid = case["id"]
    spht = _open(case, "SPHT")
    assert case["ruleCategory"] == "SPHT" and len(spht) == 1
    _insufficient(monkeypatch)
    case = _rerun(client, cid)
    assert case["status"] == "MEDICAL_REVIEW" and case["ruleCategory"] == "INSUFFICIENT_INFORMATION"
    after = _open(case, "SPHT")
    assert [(d["id"], d["dueDate"]) for d in after] == [(spht[0]["id"], spht[0]["dueDate"])]
    assert not _open(case, OTHER)
    prot = case["deadlineProtection"]
    assert (prot["protectiveDeadlineType"], prot["protectiveDeadlineDays"], prot["protectiveDeadlineApplied"]) == ("SPHT", 2, True)
    # no "15-day deadline keeps running" text next to the running 2-day deadline
    assert prot["reasons"] == [_msg("DEADLINE_RELAXATION_BLOCKED", source="AI_RUN")]
    blocked = prot["blockedRelaxations"][0]
    assert blocked["source"] == "AI_RUN" and [a["deadlineType"] for a in blocked["after"]] == [OTHER]
    assert "DEADLINE_RELAXATION_BLOCKED" in _event_types(client, cid)


def test_failsafe_never_relaxes_but_still_tightens(client, monkeypatch):
    case = _inject(client, "DG-3")
    spht = _open(case, "SPHT")
    _fail_agent(monkeypatch)
    case = _rerun(client, case["id"])
    assert case["status"] == "AI_FAILED"
    assert [d["id"] for d in _open(case, "SPHT")] == [spht[0]["id"]] and not _open(case, DEATH)
    prot = case["deadlineProtection"]
    assert prot["protectiveDeadlineType"] == "SPHT" and prot["blockedRelaxations"][0]["source"] == "FAILSAFE"
    assert prot["reasons"] == [_msg("DEADLINE_RELAXATION_BLOCKED", source="FAILSAFE")]
    # the 10-day fail-safe deadline replaces a running 15-day deadline (shortening)
    monkeypatch.undo()
    _insufficient(monkeypatch)
    c2 = _inject(client, "DG-4", narrative=SERIOUS_SIGNAL["narrative"], **SECOND)
    assert [d["days"] for d in _open(c2, OTHER)] == [15]
    _fail_agent(monkeypatch)
    c2 = _rerun(client, c2["id"])
    assert c2["status"] == "AI_FAILED" and not _open(c2, OTHER)
    death = _open(c2, DEATH)
    assert len(death) == 1 and death[0]["provisional"]


def test_medical_relaxation_waits_for_ra_confirmation(client):
    case = _inject(client, "DG-5")
    cid = case["id"]
    url = f"/api/cases/{cid}/medical-review"
    # the correction reason is mandatory - the rejected request leaves no pending relaxation behind
    r = client.post(url, json={k: v for k, v in DOWNGRADE.items() if k != "reasonCode"}, headers=MED)
    assert r.status_code == 422, r.text
    case = _case(client, cid)
    assert case["status"] == "MEDICAL_REVIEW" and not case["deadlineProtection"]["pendingRelaxation"]
    r = client.post(url, json=DOWNGRADE, headers=MED)
    assert r.status_code == 200 and r.json()["status"] == "RA_REVIEW", r.text
    case = _case(client, cid, RA)
    assert _open(case, "SPHT") and not _open(case, OTHER) and case["deadlineRelaxationPending"]
    prot = case["deadlineProtection"]
    pend = prot["pendingRelaxation"]
    # M4: deviating from a rule-confirmed SPHT is an SPHT rejection by the reviewer
    assert (pend["source"], pend["proposedBy"], pend["canConfirm"]) == ("SPHT_REJECTED", "dr.mueller", True)
    assert [b["deadlineType"] for b in pend["before"]] == ["SPHT"] and [a["deadlineType"] for a in pend["after"]] == [OTHER]
    assert _msg("DEADLINE_RELAXATION_PENDING") in prot["reasons"]
    assert _case(client, cid, PRRC)["deadlineProtection"]["pendingRelaxation"]["canConfirm"]
    assert not _case(client, cid, MED)["deadlineProtection"]["pendingRelaxation"]["canConfirm"]
    listed = client.get("/api/cases", headers=RA).json()
    items = listed["items"] if isinstance(listed, dict) else listed
    assert next(c for c in items if c["id"] == cid)["deadlineRelaxationPending"] is True
    # RA: explicit decision required; keeping the stricter deadline closes the proposal
    url = f"/api/cases/{cid}/ra-review"
    r = client.post(url, json=REPORTABLE, headers=RA)
    assert r.status_code == 409 and r.json()["code"] == "DEADLINE_CHANGE_CONFIRMATION_REQUIRED", r.text
    impact = r.json()["deadlineImpact"]
    assert impact["relaxed"] and [i["effect"] for i in impact["items"]] == ["RELAXED"]
    r = client.post(url, json={**REPORTABLE, "confirmDeadlineChange": False}, headers=RA)
    assert r.status_code == 200, r.text
    case = _case(client, cid, RA)
    assert _open(case, "SPHT") and not _open(case, OTHER)
    assert not case["deadlineProtection"]["pendingRelaxation"] and not case["deadlineRelaxationPending"]
    assert "DEADLINE_RELAXATION_REJECTED" in _event_types(client, cid)
    # a confirmation by a second person applies the relaxation
    c2 = _inject(client, "DG-6", **SECOND)
    assert client.post(f"/api/cases/{c2['id']}/medical-review", json=DOWNGRADE, headers=MED).status_code == 200
    r = client.post(f"/api/cases/{c2['id']}/ra-review", json={**REPORTABLE, "confirmDeadlineChange": True}, headers=RA)
    assert r.status_code == 200, r.text
    c2 = _case(client, c2["id"], RA)
    assert not _open(c2, "SPHT") and [d["days"] for d in _open(c2, OTHER)] == [15]
    last = c2["deadlineProtection"]["lastConfirmedRelaxation"]
    assert last["confirmedBy"] == "s.schmidt" and [a["deadlineType"] for a in last["after"]] == [OTHER]


def test_relaxation_and_not_reportable_need_a_second_person(client, monkeypatch):
    monkeypatch.setitem(auth.DEMO_USERS, "dr.dual", auth.User("dr.dual", "Dr. Dual", ["MedicalReviewer", "RAReviewer"]))
    case = _inject(client, "DG-7")
    cid = case["id"]
    assert client.post(f"/api/cases/{cid}/medical-review", json=DOWNGRADE, headers=DUAL).status_code == 200
    assert not _case(client, cid, DUAL)["deadlineProtection"]["pendingRelaxation"]["canConfirm"]
    url = f"/api/cases/{cid}/ra-review"
    r = client.post(url, json={**REPORTABLE, "confirmDeadlineChange": True}, headers=DUAL)
    assert r.status_code == 403 and r.json()["code"] == "FOUR_EYES_VIOLATION", r.text
    r = client.post(url, json={"decision": "NOT_REPORTABLE", "reasonCode": "REPORTABILITY_WRONG",
                               "justification": "Kein Vorkommnis"}, headers=DUAL)
    assert r.status_code == 403 and r.json()["code"] == "FOUR_EYES_VIOLATION", r.text
    case = _case(client, cid, DUAL)
    assert case["status"] == "RA_REVIEW" and _open(case, "SPHT")
    # keeping the stricter deadline relaxes nothing and needs no second person
    r = client.post(url, json={**REPORTABLE, "confirmDeadlineChange": False}, headers=DUAL)
    assert r.status_code == 200, r.text
    assert _open(_case(client, cid, DUAL), "SPHT")


def test_later_awareness_date_is_not_permitted(client):
    case = _inject(client, "DG-8")
    cid = case["id"]
    due = [d["dueDate"] for d in _open(case, "SPHT")]
    body = {"changes": {"awarenessDate": "2026-11-19"}, "justification": "Kenntnis erst später",
            "reasonCode": "NEW_INFORMATION"}
    for extra in ({}, {"confirmDeadlineChange": True}):
        r = client.patch(f"/api/cases/{cid}/fields", json={**body, **extra}, headers=MED)
        assert r.status_code == 422 and r.json()["code"] == "DEADLINE_RELAXATION_NOT_PERMITTED", r.text
        assert r.json()["deadlineImpact"]["relaxed"] is True
    case = _case(client, cid)
    assert [d["dueDate"] for d in _open(case, "SPHT")] == due and case["awarenessDate"].startswith("2026-11-18")
