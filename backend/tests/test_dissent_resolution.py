"""M1 directed verifier dissent and its human resolution (docs/api-contract-eval2-mdr87.md section 2).

The server computes the direction of a dissent; a dissent in category, deadline or reportability needs an explicit
resolution by the Medical Reviewer (no "second model wins"); its deadline effect goes through the deadline guard R1
(stricter at once, laxer only as pending relaxation for the RA four-eyes confirmation)."""
from __future__ import annotations

from datetime import date

import pytest

from app.agents.consensus import dissent_directions, field_direction
from app.services import dissent as dissent_svc
from app.services.workflow import WorkflowError
from conftest import as_user
from test_models_consensus import _audit, _case as _sample_case, inject

MED = as_user("dr.mueller")
# S12 as shipped: primary "not device related"; the verifier (MDCG 2023-3) keeps a device contribution possible but sees
# no harm (outpatient antibiotics) -> stricter, yet no category, deadline or reporting effect
S12 = "S12-KNIE-INFEKTION-NICHT-PRODUKT"
OTHER, DEATH = "OTHER_SERIOUS_INCIDENT", "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION"
OPEN = ("OPEN", "BREACHED")
WHY = "Verifier-Begründung geprüft: Infektion im Implantatbett, Produktbezug nicht ausgeschlossen"


def _serious_case(client, ref: str) -> str:
    """S12 with a revision operation: the verifier implies a serious incident (15 days) -> protective deadline."""
    sig = inject.build_signal(inject.load_samples()[S12], date.today())
    sig.update(externalRef=ref, narrative=(
        "70-jähriger Patient, Lorvinta. Frühe periprothetische Infektion durch Staph. aureus bei Diabetes, "
        "Revisionsoperation mit Spülung und Inlaywechsel; laut Operateur kein Zusammenhang mit dem Implantat."))
    r = client.post("/api/signals", json=sig, headers=MED)
    assert r.status_code in (200, 201, 202), r.text
    return r.json()["caseId"]


def _case(client, cid: str) -> dict:
    r = client.get(f"/api/cases/{cid}", headers=MED)
    assert r.status_code == 200, r.text
    return r.json()


def _review(client, cid: str, **body):
    return client.post(f"/api/cases/{cid}/medical-review", json=body, headers=MED)


def _pending_flag(client, cid: str) -> bool:
    return next(c for c in client.get("/api/cases", headers=MED).json() if c["id"] == cid)["dissentResolutionPending"]


def _events(client, cid: str, event_type: str) -> list[dict]:
    return [e for e in _audit(client, cid) if (e.get("eventType") or e.get("event_type")) == event_type]


def _target(d, value, *, action="ACCEPT", justification=WHY, current="NOT_DEVICE_RELATED", changed=None, own=False,
            resolved=False):
    return dissent_svc.target_category(d, value, action=action, justification=justification, current=current,
                                       changed=changed, own_changes=own, jurisdiction="EU", resolved=resolved)


def _code(**kw) -> str:
    with pytest.raises(WorkflowError) as e:
        _target(**kw)
    assert e.value.status_code == 422
    return e.value.code


def test_directions_are_computed_per_field_and_overall():
    fields = ["reportability_tendency", "category", "deadline", "causality"]
    stricter = dissent_directions(
        fields, {"reportability_tendency": "NOT_REPORTABLE", "category": "NOT_DEVICE_RELATED", "deadline": None,
                 "causality": "NOT_RELATED"},
        {"reportability_tendency": "REPORTABLE", "category": OTHER, "deadline": OTHER, "causality": "POSSIBLE"})
    assert stricter == {"direction": "VERIFIER_STRICTER", "fieldDirections": dict.fromkeys(fields, "STRICTER"),
                        "underReportingRisk": True, "resolutionRequired": True}
    laxer = dissent_directions(["category", "deadline"], {"category": DEATH, "deadline": DEATH},
                               {"category": OTHER, "deadline": OTHER})
    assert (laxer["direction"], laxer["underReportingRisk"], laxer["resolutionRequired"]) == ("VERIFIER_LAXER", False, True)
    mixed = dissent_directions(["reportability_tendency", "category"],
                               {"reportability_tendency": "REPORTABLE", "category": OTHER},
                               {"reportability_tendency": "UNCLEAR", "category": DEATH})
    assert mixed["direction"] == "MIXED" and mixed["underReportingRisk"] is True
    assert mixed["fieldDirections"] == {"reportability_tendency": "LAXER", "category": "STRICTER"}
    # causality alone stays a hint: no resolution required
    assert dissent_directions(["causality"], {"causality": "PROBABLE"}, {"causality": "UNLIKELY"}) == {
        "direction": "VERIFIER_LAXER", "fieldDirections": {"causality": "LAXER"}, "underReportingRisk": False,
        "resolutionRequired": False}
    # a 15-day deadline of another type is not comparable, but a deadline dissent still needs a resolution
    assert dissent_directions(["deadline"], {"deadline": OTHER}, {"deadline": "TREND"}) == {
        "direction": "NONE", "fieldDirections": {"deadline": "DIFFERENT"}, "underReportingRisk": False,
        "resolutionRequired": True}
    # "no implied category" only compares with a category that triggers an action
    assert field_direction("category", None, "INSUFFICIENT_INFORMATION") == "STRICTER"
    assert field_direction("category", "TREND", None) == "LAXER"
    assert field_direction("category", None, "NON_SERIOUS_INCIDENT") == "DIFFERENT"
    assert field_direction("deadline", None, "SPHT") == "STRICTER"
    # ... and with an excluded device relation / no individual incident, which it outranks
    assert field_direction("category", "NOT_DEVICE_RELATED", None) == "STRICTER"
    assert field_direction("category", None, "NO_INDIVIDUAL_INCIDENT") == "LAXER"
    # S12: stricter, but without a reporting effect (the verifier implies no action category)
    s12 = dissent_directions(["category", "causality"], {"category": "NOT_DEVICE_RELATED", "causality": "NOT_RELATED"},
                             {"category": None, "causality": "POSSIBLE"})
    assert s12 == {"direction": "VERIFIER_STRICTER", "fieldDirections": {"category": "STRICTER", "causality": "STRICTER"},
                   "underReportingRisk": False, "resolutionRequired": True}
    # a stricter category without an action (non-serious incident) is no under-reporting risk either
    assert dissent_directions(["category"], {"category": "NOT_DEVICE_RELATED"},
                              {"category": "NON_SERIOUS_INCIDENT"})["underReportingRisk"] is False
    # no comparable decision field: the causality gives the direction
    tie = dissent_directions(["category", "causality"], {"category": "NON_SERIOUS_INCIDENT", "causality": "PROBABLE"},
                             {"category": None, "causality": "UNLIKELY"})
    assert (tie["direction"], tie["fieldDirections"]["category"], tie["resolutionRequired"]) == (
        "VERIFIER_LAXER", "DIFFERENT", True)


def test_resolution_rules():
    required = {"fields": ["category"], "primary": {"category": "NOT_DEVICE_RELATED"}, "verifier": {"category": OTHER},
                "resolutionRequired": True}
    assert _code(d=required, value=None) == "DISSENT_RESOLUTION_REQUIRED"
    assert _target(required, None, resolved=True) is None  # already resolved by an earlier medical review
    assert _code(d=required, value="ADOPT_VERIFIER", justification=" ") == "JUSTIFICATION_REQUIRED"
    assert _target(required, "ADOPT_VERIFIER") == OTHER
    assert _target(required, "ADOPT_VERIFIER", changed=OTHER) == OTHER  # same category in changes is allowed
    assert _code(d=required, value="ADOPT_VERIFIER", changed=DEATH) == "DISSENT_RESOLUTION_CONFLICT"
    assert _target(required, "KEEP_PRIMARY") is None
    assert _code(d=required, value="KEEP_PRIMARY", changed=OTHER) == "DISSENT_RESOLUTION_CONFLICT"
    assert _code(d=required, value="OWN_ASSESSMENT", changed=DEATH) == "DISSENT_OWN_ASSESSMENT_CHANGES_REQUIRED"
    assert _target(required, "OWN_ASSESSMENT", action="ACCEPT_WITH_CHANGES", changed=DEATH, own=True) == DEATH
    # without a verifier category the category follows from the verifier deadline (10 days -> death/deterioration)
    assert _target({"fields": ["deadline"], "verifier": {"deadline": DEATH}, "resolutionRequired": True},
                   "ADOPT_VERIFIER", current=OTHER) == DEATH
    assert _code(d={"fields": ["category"], "verifier": {"category": None}, "resolutionRequired": True},
                 value="ADOPT_VERIFIER") == "DISSENT_ADOPT_NOT_DERIVABLE"
    hint = {"fields": ["causality"], "resolutionRequired": False}
    assert _target(hint, None) is None and _target(hint, "KEEP_PRIMARY") is None
    assert _target(None, "ADOPT_VERIFIER", changed=DEATH) == DEATH  # no dissent: the resolution has no effect


def test_s12_dissent_is_stricter_without_reporting_effect(client):
    case = _sample_case(client, S12)
    cid = case["id"]
    assert case["status"] == "MEDICAL_REVIEW"
    d = case["medicalAssessment"]["dissent"]
    assert (d["direction"], d["underReportingRisk"], d["resolutionRequired"]) == ("VERIFIER_STRICTER", False, True)
    assert d["fieldDirections"] == {"category": "STRICTER", "causality": "STRICTER"}
    assert d["primaryRationale"] and d["verifierRationale"]
    assert (d["protectiveDeadlineApplied"], d["protectiveDeadlineType"], d["adoptVerifierCategory"]) == (False, None, None)
    assert d["humanResolution"] is None and d["resolvedBy"] is None and not case["deadlines"]
    # the fail-safe flag stays false: the category of the first assessment is available until the human decides
    assert case["manualAssessmentRequired"] is False
    assert _pending_flag(client, cid) is True
    # the verifier implies neither a category nor a deadline: adopting it needs an own assessment
    r = _review(client, cid, action="ACCEPT", dissentResolution="ADOPT_VERIFIER", justification=WHY)
    assert (r.status_code, r.json()["code"]) == (422, "DISSENT_ADOPT_NOT_DERIVABLE"), r.text
    r = _review(client, cid, action="ACCEPT", dissentResolution="KEEP_PRIMARY",
                justification="Abstrich und Verlauf: Wundinfektion bei Diabetes ohne Produktbezug")
    assert r.status_code == 200, r.text
    case = _case(client, cid)
    assert case["status"] == "RA_REVIEW" and case["criticalityProposal"]["category"] == "NOT_AN_INCIDENT"
    assert case["medicalAssessment"]["dissent"]["humanResolution"] == "KEEP_PRIMARY" and not case["deadlines"]
    assert case["deadlineProtection"]["pendingRelaxation"] is None
    assert _pending_flag(client, cid) is False


def test_serious_dissent_is_directed_with_protective_deadline(client):
    cid = _serious_case(client, "S12-SERIOUS-DIRECTED")
    case = _case(client, cid)
    assert case["status"] == "MEDICAL_REVIEW"
    d = case["medicalAssessment"]["dissent"]
    assert (d["direction"], d["underReportingRisk"], d["resolutionRequired"]) == ("VERIFIER_STRICTER", True, True)
    assert set(d["fieldDirections"]) == set(d["fields"]) and set(d["fieldDirections"].values()) == {"STRICTER"}
    assert {"reportabilityTendency", "category", "deadline", "causality"} <= set(d["fields"])
    assert (d["protectiveDeadlineApplied"], d["protectiveDeadlineType"], d["protectiveDeadlineDays"]) == (True, OTHER, 15)
    assert d["adoptVerifierCategory"] == "SERIOUS_INCIDENT"
    assert [x for x in case["deadlines"] if x["deadlineType"] == OTHER and x["status"] in OPEN]
    assert case["manualAssessmentRequired"] is False and _pending_flag(client, cid) is True


def test_invalid_resolutions_are_rejected_without_changes(client):
    cid = _serious_case(client, "S12-SERIOUS-INVALID")
    for body, code in (
        ({"action": "ACCEPT"}, "DISSENT_RESOLUTION_REQUIRED"),
        ({"action": "ACCEPT", "dissentResolution": "ADOPT_VERIFIER"}, "JUSTIFICATION_REQUIRED"),
        ({"action": "ACCEPT_WITH_CHANGES", "dissentResolution": "ADOPT_VERIFIER", "justification": WHY,
          "changes": {"category": "DEATH_OR_SERIOUS_DETERIORATION"}, "reasonCode": "CATEGORY_WRONG"},
         "DISSENT_RESOLUTION_CONFLICT"),
        ({"action": "ACCEPT_WITH_CHANGES", "dissentResolution": "KEEP_PRIMARY", "justification": WHY,
          "changes": {"category": "SPHT"}, "reasonCode": "CATEGORY_WRONG"}, "DISSENT_RESOLUTION_CONFLICT"),
        ({"action": "ACCEPT", "dissentResolution": "OWN_ASSESSMENT", "justification": WHY},
         "DISSENT_OWN_ASSESSMENT_CHANGES_REQUIRED"),
    ):
        r = _review(client, cid, **body)
        assert (r.status_code, r.json()["code"]) == (422, code), (body, r.text)
    case = _case(client, cid)
    assert case["status"] == "MEDICAL_REVIEW" and case["medicalAssessment"]["dissent"]["humanResolution"] is None
    assert not _events(client, cid, "DISSENT_RESOLVED")


def test_adopt_verifier_with_plain_accept_takes_the_verifier_category(client):
    cid = _serious_case(client, "S12-SERIOUS-ADOPT")
    r = _review(client, cid, action="ACCEPT", dissentResolution="ADOPT_VERIFIER", justification=WHY)
    assert r.status_code == 200, r.text
    case = _case(client, cid)
    assert case["status"] == "RA_REVIEW" and case["criticalityProposal"]["category"] == "SERIOUS_INCIDENT"
    assert len([x for x in case["deadlines"] if x["deadlineType"] == OTHER and x["status"] in OPEN]) == 1
    assert case["deadlineProtection"]["pendingRelaxation"] is None
    d = case["medicalAssessment"]["dissent"]
    assert (d["humanResolution"], d["resolvedBy"], d["resolutionJustification"]) == ("ADOPT_VERIFIER", "dr.mueller", WHY)
    assert d["resolvedByName"] and d["resolvedAt"]
    decision = [x for x in case["reviewDecisions"] if x["type"] == "MEDICAL_REVIEW"][-1]
    assert (decision["action"], decision["dissentResolution"]) == ("ACCEPT_WITH_CHANGES", "ADOPT_VERIFIER")
    # the server-converted decision carries the derived reason code (decision and per change)
    assert decision["reasonCode"] == "CATEGORY_WRONG" and decision["reasonCodes"]["category"] == "CATEGORY_WRONG"
    assert next(x for x in decision["changes"] if x["field"] == "category")["reasonCode"] == "CATEGORY_WRONG"
    # the UI sends no reason code with a plain ACCEPT: adopting the verifier corrects the category of the first assessment
    diff = _events(client, cid, "MEDICAL_REVIEW_DECISION")[-1]["payload"]["diff"]
    assert next(x for x in diff if x["field"] == "category")["reason_code"] == "CATEGORY_WRONG"
    (resolved,) = _events(client, cid, "DISSENT_RESOLVED")
    p = resolved["payload"]
    assert (p["resolution"], p["direction"], p["category_after"]) == ("ADOPT_VERIFIER", "VERIFIER_STRICTER", OTHER)
    assert p["fieldDirections"]["category"] == "STRICTER" and p["primaryRationale"] and p["verifierRationale"]
    assert _pending_flag(client, cid) is False


def test_keep_primary_leaves_the_protective_deadline_open_for_the_ra_confirmation(client):
    cid = _serious_case(client, "S12-SERIOUS-KEEP")
    r = _review(client, cid, action="ACCEPT", dissentResolution="KEEP_PRIMARY",
                justification="Abstrich und OP-Bericht: Infektion ohne Produktbezug")
    assert r.status_code == 200, r.text
    case = _case(client, cid)
    assert case["status"] == "RA_REVIEW" and case["medicalAssessment"]["dissent"]["humanResolution"] == "KEEP_PRIMARY"
    assert [x for x in case["deadlines"] if x["deadlineType"] == OTHER and x["status"] in OPEN]
    pending = case["deadlineProtection"]["pendingRelaxation"]
    assert (pending["source"], pending["status"]) == ("DISSENT_RESOLUTION", "PENDING_RA_CONFIRMATION")


def test_defer_needs_no_resolution_and_a_rerun_resets_it(client):
    cid = _serious_case(client, "S12-SERIOUS-RERUN")
    assert _review(client, cid, action="DEFER", justification="Warten auf OP-Bericht").status_code == 200
    assert _review(client, cid, action="REACTIVATE", justification="OP-Bericht liegt vor").status_code == 200
    assert _review(client, cid, action="ACCEPT", dissentResolution="ADOPT_VERIFIER", justification=WHY).status_code == 200
    r = client.post(f"/api/cases/{cid}/rerun-ai", json={"justification": "Neubewertung", "confirmResetReview": True},
                    headers=MED)
    assert r.status_code == 202, r.text
    case = _case(client, cid)
    assert case["status"] == "MEDICAL_REVIEW" and case["medicalAssessment"]["dissent"]["humanResolution"] is None
    assert _pending_flag(client, cid) is True
