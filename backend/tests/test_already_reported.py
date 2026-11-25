"""API contract Eval2 §5/§18 (M2): a literature case report is an individual incident, and the informational
``alreadyReported`` check (confirmed duplicate, possible match, unverified publication claim). Synthetic texts only."""
from __future__ import annotations

import uuid
from datetime import date

import pytest

from conftest import as_user
from test_e2e import SERIOUS_SIGNAL
from test_eval_fixes import _sample_case
from test_follow_up import _approve, _drafted_mir, _follow_up, _submit_and_ack

MED = as_user("dr.mueller")
DEVICE = {"tradeName": "AortaValve TX", "udiDi": "05391234500017"}
CLAIM = "The event was reported to the manufacturer and the national competent authority."
CASE_REPORT = ("Case report (fictitious). We describe a 74-year-old woman who developed valve migration with severe aortic "
               "regurgitation five days after implantation of an AortaValve TX. Emergency surgical valve replacement was "
               "required. " + CLAIM)
CASE_REPORT_DE = ("Fallbericht (fiktiv): 66-jähriger Patient mit Klappenthrombose sechs Wochen nach Implantation einer "
                  "AortaValve TX; operativer Klappenersatz. Solche Ereignisse sollten dem Hersteller gemeldet werden.")
BRIEF_NOTE = ("Brief communication (fictitious): valve thrombosis after AortaValve TX implantation, treated with surgical "
              "valve replacement.")


def _msg(code: str, **params) -> dict:
    return {"messageCode": code, "messageParams": params}


def _lit(client, ref: str, narrative: str) -> str:
    sig = {"sourceType": "LITERATURE", "jurisdiction": "EU", "reporter": "Fict. J Interv Cardiol 2026;7:211 (fiktiv)",
           "title": f"Publication {ref}", "narrative": narrative, "device": DEVICE, "externalRef": ref,
           "awarenessDate": date.today().isoformat()}
    r = client.post("/api/signals", json=sig, headers=MED)
    assert r.status_code == 201, r.text
    return r.json()["caseId"]


def _detail(client, case_id: str) -> dict:
    return client.get(f"/api/cases/{case_id}", headers=MED).json()


def _link(client, case_id: str, target_type: str, target_id: str, link_type: str) -> str:
    r = client.post(f"/api/cases/{case_id}/links", json={"targetType": target_type, "targetId": target_id,
                                                         "linkType": link_type, "justification": "Reviewer check"},
                    headers=MED)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _unlink(client, case_id: str, link_id: str) -> None:
    r = client.post(f"/api/cases/{case_id}/links/{link_id}/remove", json={"justification": "Not the same event"},
                    headers=MED)
    assert r.status_code == 200, r.text


def _reported_case(client, ref: str, reference: str) -> tuple[str, str, str]:
    case_id, rep = _drafted_mir(client, ref)
    assert _approve(client, case_id, rep["id"]).status_code == 200
    _submit_and_ack(client, case_id, rep["id"], reference)
    return case_id, _detail(client, case_id)["reference"], rep["id"]


@pytest.mark.parametrize("text, marker", [
    ("Case report: a 64-year-old woman developed a pocket haematoma after ICD implantation.", "Case report"),
    ("We describe a 71-year-old man with a lead fracture eleven months after implantation.", "We describe a"),
    ("Fallbericht: 59-jährige Patientin mit Prothesenlockerung.", "Fallbericht"),
    ("Kasuistik einer frühen Klappenthrombose.", "Kasuistik"),
    ("Registry analysis (n=2,300 implants): one patient died of device-related endocarditis.", None),
    ("Systematic review of 42 published case reports on lead fractures.", None),
    ("Retrospective cohort of 812 patients; we report a revision rate of 3.1 %.", None),
])
def test_single_patient_publication_markers(text, marker):
    from app.agents import mock

    assert mock.single_patient_publication(text) == marker


@pytest.mark.parametrize("text, claim", [
    ("Case report. " + CLAIM, CLAIM),
    ("The complication was reported by the treating surgeon to the manufacturer.", True),
    ("The adverse event was reported to the FDA MAUDE database.", True),
    ("The authors notified the manufacturer.", True),
    ("The competent authority was informed.", True),
    ("In May 2026 the incident was reported to the HPRA.", True),
    ("Das Ereignis wurde dem Hersteller und dem BfArM gemeldet.", True),
    ("Der Fall wurde bereits gemeldet.", True),
    ("Die zuständige Behörde wurde informiert.", True),
    ("Der Hersteller wurde über das Ereignis informiert.", True),
    ("Such events should be reported to the competent authority.", None),
    ("It is unclear whether the event was reported to the manufacturer.", None),
    ("Similar cases have been reported to the FDA.", None),
    ("The event was not reported to the manufacturer.", None),
    ("Clinicians are encouraged to report device failures to the manufacturer.", None),
    ("The event may have been reported to the manufacturer.", None),
    ("Ähnliche Fälle wurden dem BfArM gemeldet.", None),
    ("Es wurde gemeldet, dass der Patient Schmerzen hatte.", None),
    ("Der Fall sollte dem Hersteller gemeldet werden.", None),
    ("Der Hersteller wurde nicht informiert.", None),
    (None, None),
])
def test_publication_claim_is_conservative(text, claim):
    from app.services.already_reported import publication_claim

    assert publication_claim(text) == (text if claim is True else claim)


def test_literature_case_report_is_an_individual_incident_with_unverified_claim(client):
    d = _detail(client, _lit(client, "M2-LIT-1", CASE_REPORT))

    assert d["medicalAssessment"]["individualIncident"] is True
    crit = d["criticalityProposal"]
    assert crit["ruleCategory"] != "NO_INDIVIDUAL_INCIDENT" and crit["serious"] is True and crit["deadlineDays"]
    # a claim in the publication is never a confirmation
    assert d["alreadyReported"] == {
        "status": "UNKNOWN", "matchedCaseId": None, "matchedCaseNumber": None, "matchedReportId": None,
        "eudamedReference": None, "publicationClaim": CLAIM, "followUpCheckRequired": False,
        "basis": [_msg("ALREADY_REPORTED_NO_MATCH"), _msg("ALREADY_REPORTED_PUBLICATION_CLAIM_UNVERIFIED")]}


def test_check_only_for_individual_literature_cases(client):
    d = _detail(client, _lit(client, "M2-LIT-2", CASE_REPORT_DE))
    assert d["medicalAssessment"]["individualIncident"] is True
    assert (d["alreadyReported"]["status"], d["alreadyReported"]["publicationClaim"], d["alreadyReported"]["basis"]) == (
        "NO_MATCH", None, [_msg("ALREADY_REPORTED_NO_MATCH")])

    # aggregate literature (registry) stays signal-evaluation input without the check
    s05 = _detail(client, _sample_case(client, "S05-KNIE-LITERATUR"))
    assert s05["criticalityProposal"]["category"] == "NOT_AN_INCIDENT"
    assert s05["medicalAssessment"]["individualIncident"] is False and s05["alreadyReported"] is None

    hospital = client.post("/api/signals", json={**SERIOUS_SIGNAL, "externalRef": "M2-HOSP-1"}, headers=MED).json()
    assert _detail(client, hospital["caseId"])["alreadyReported"] is None

    # no single-patient marker: no individual incident until the medical reviewer reclassifies the case
    note = _lit(client, "M2-LIT-3", BRIEF_NOTE)
    assert _detail(client, note)["alreadyReported"] is None
    r = client.post(f"/api/cases/{note}/medical-review",
                    json={"action": "ACCEPT_WITH_CHANGES", "changes": {"category": "SERIOUS_INCIDENT"},
                          "reasonCode": "CATEGORY_WRONG", "justification": "Single patient with surgical revision"},
                    headers=as_user("dr.fischer"))
    assert r.status_code == 200, r.text
    assert _detail(client, note)["alreadyReported"]["status"] == "NO_MATCH"


def test_confirmed_duplicate_of_reported_case_and_follow_up_check(client):
    a_id, a_number, rid = _reported_case(client, "M2-DUP-A", "MIR-IE-2026-000777")
    b_id = _lit(client, "M2-DUP-B", CASE_REPORT)
    # the publication has no lot: its similarity to the reported case stays below the threshold (no possible match)
    assert _detail(client, b_id)["alreadyReported"]["status"] == "UNKNOWN"

    link_id = _link(client, b_id, "CASE", a_id, "DUPLICATE_OF")
    assert _detail(client, b_id)["alreadyReported"] == {
        "status": "CONFIRMED_DUPLICATE", "matchedCaseId": a_id, "matchedCaseNumber": a_number, "matchedReportId": rid,
        "eudamedReference": "MIR-IE-2026-000777", "publicationClaim": CLAIM, "followUpCheckRequired": True,
        "basis": [_msg("ALREADY_REPORTED_DUPLICATE_LINK", caseNumber=a_number, eudamedReference="MIR-IE-2026-000777"),
                  _msg("ALREADY_REPORTED_FOLLOW_UP_CHECK", caseNumber=a_number)]}
    assert _detail(client, a_id)["alreadyReported"] is None  # incoming link: hospital case without own duplicate link

    # a follow-up MIR submitted after the link was confirmed ends the check; the chain keeps its initial reference
    fu = _follow_up(client, a_id, rid, reason="Publication of the same event")
    assert fu.status_code == 201, fu.text
    fu_id = fu.json()["id"]
    assert _approve(client, a_id, fu_id).status_code == 200
    _submit_and_ack(client, a_id, fu_id, "MIR-IE-2026-000778")
    ar = _detail(client, b_id)["alreadyReported"]
    assert (ar["status"], ar["matchedReportId"], ar["eudamedReference"], ar["followUpCheckRequired"], ar["basis"]) == (
        "CONFIRMED_DUPLICATE", fu_id, "MIR-IE-2026-000777", False,
        [_msg("ALREADY_REPORTED_DUPLICATE_LINK", caseNumber=a_number, eudamedReference="MIR-IE-2026-000777")])

    _unlink(client, b_id, link_id)
    assert _detail(client, b_id)["alreadyReported"]["status"] == "UNKNOWN"


def test_duplicate_of_unreported_case_is_unknown(client):
    c_id = client.post("/api/signals", json={**SERIOUS_SIGNAL, "externalRef": "M2-HOSP-2"}, headers=MED).json()["caseId"]
    c_number = _detail(client, c_id)["reference"]
    b_id = _lit(client, "M2-DUP-C", CASE_REPORT_DE)
    _link(client, b_id, "CASE", c_id, "DUPLICATE_OF")

    ar = _detail(client, b_id)["alreadyReported"]
    # the confirmed link is the basis (no EUDAMED reference yet), never "no reported case found"
    dup = _msg("ALREADY_REPORTED_DUPLICATE_LINK", caseNumber=c_number, eudamedReference=None)
    assert (ar["status"], ar["matchedCaseId"], ar["matchedCaseNumber"], ar["matchedReportId"], ar["eudamedReference"],
            ar["followUpCheckRequired"], ar["basis"]) == ("UNKNOWN", c_id, c_number, None, None, False, [dup])

    # with an unverified publication claim
    d_id = _lit(client, "M2-DUP-D", CASE_REPORT)
    _link(client, d_id, "CASE", c_id, "DUPLICATE_OF")
    ar = _detail(client, d_id)["alreadyReported"]
    assert (ar["status"], ar["matchedCaseNumber"], ar["publicationClaim"], ar["basis"]) == (
        "UNKNOWN", c_number, CLAIM, [dup, _msg("ALREADY_REPORTED_PUBLICATION_CLAIM_UNVERIFIED")])


def test_possible_match_needs_strong_link_and_is_rejected_by_related_link(client, monkeypatch):
    from app import config, database
    from app.models import Case
    from app.services import already_reported
    from app.services.casefields import primary_signal

    monkeypatch.setattr(config.get_settings(), "correlation_similarity_threshold", 0.8)
    a_id, a_number, rid = _reported_case(client, "M2-PM-A", "MIR-IE-2026-000779")
    b_id = _lit(client, "M2-PM-B", CASE_REPORT_DE)
    s = database.session_factory()()
    try:
        a_sig = str(primary_signal(s, s.get(Case, uuid.UUID(a_id))).signal_id)
    finally:
        s.close()

    def check(similarity: float | None) -> dict:
        corr = {"similar_signals": [{"signal_id": a_sig, "source": "HOSPITAL", "similarity": similarity}]}
        s = database.session_factory()()
        try:
            return already_reported.view(s, s.get(Case, uuid.UUID(b_id)), None, corr)
        finally:
            s.close()

    ar = check(0.85)
    assert (ar["status"], ar["matchedCaseId"], ar["matchedCaseNumber"], ar["matchedReportId"], ar["eudamedReference"],
            ar["followUpCheckRequired"], ar["basis"]) == (
        "POSSIBLE_MATCH", a_id, a_number, rid, "MIR-IE-2026-000779", False,
        [_msg("ALREADY_REPORTED_POSSIBLE_MATCH", caseNumber=a_number)])
    assert check(0.79)["status"] == check(None)["status"] == "NO_MATCH"  # weak (§6) or unscored link

    # "related, not identical" rejects the candidate in either direction (case or signal as target)
    link_id = _link(client, a_id, "CASE", b_id, "RELATED")
    assert check(0.85)["status"] == "NO_MATCH"
    _unlink(client, a_id, link_id)
    assert check(0.85)["status"] == "POSSIBLE_MATCH"
    _link(client, b_id, "SIGNAL", a_sig, "RELATED")
    assert check(0.85)["status"] == "NO_MATCH"
