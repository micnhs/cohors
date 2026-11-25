"""Fixes from the agent-quality evaluation: IMDRF catalogue binding, dissent semantics, therapy loss of active
implants, shared case counts/rates and eval-data marking."""
import sys
from datetime import date
from pathlib import Path

from conftest import as_user

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "samples"))
import inject  # noqa: E402

H = as_user("dr.mueller")
ADMIN = as_user("admin")

ICD_THERAPY_LOSS = {
    "sourceType": "HOSPITAL", "jurisdiction": "IE", "country": "IE", "reporter": "Cork Example Heart Centre (fiktiv)",
    "title": "ICD: loss of shock therapy",
    "narrative": "68-year-old patient, Dunvoral ICD lot DVL-2507-018. Sustained VT episode with near-syncope; "
                 "device detected VT but no shock was delivered (loss of shock therapy). External defibrillation, "
                 "patient recovered without lasting harm.",
    "device": {"tradeName": "Dunvoral ICD", "udiDi": "05391234500062", "lot": "DVL-2507-018"},
    "patient": {"ageYears": 68, "sex": "M"},
    "externalRef": "UT2-01-TEST",
}


def _post(client, sig: dict) -> str:
    r = client.post("/api/signals", json={**sig, "awarenessDate": date.today().isoformat()}, headers=H)
    assert r.status_code in (200, 201, 202), r.text
    return r.json()["caseId"]


def _sample_case(client, name: str, ref: str | None = None) -> str:
    sig = inject.build_signal(inject.load_samples()[name], date.today())
    if ref:
        sig["externalRef"] = ref
    return client.post("/api/signals", json=sig, headers=H).json()["caseId"]


# ------------------------------------------------------------------------------------------- 1 IMDRF catalogue
def test_imdrf_bind_maps_unknown_codes_and_derives_f_deterministically():
    from app import imdrf

    out = {"imdrf": {"A": ["A070501", "X99"], "E": ["E0514"], "F": ["F10"]}, "outcomes": ["DEATH"],
           "device_related": True, "primary_imdrf_code": "A070501"}
    imdrf.bind(out)
    assert out["imdrf"]["A"] == ["A07"] and out["imdrf"]["F"] == ["F02"]
    assert out["primary_imdrf_code"] in {c for t in imdrf.catalog().values() for c in t}
    b = out["imdrf_binding"]
    assert {"annex": "A", "from": "A070501", "to": "A07"} in b["mapped"]
    assert any(d["code"] == "X99" for d in b["dropped"])
    unrelated = {"imdrf": {"A": [], "E": [], "F": ["F02"]}, "outcomes": ["DEATH"], "device_related": False}
    imdrf.bind(unrelated)
    assert unrelated["imdrf"]["F"] == ["F29"] and unrelated["imdrf"]["A"] and unrelated["imdrf"]["E"]


def test_prompts_list_full_catalogue_in_both_copies():
    from app import imdrf

    codes = {c for t in imdrf.catalog().values() for c in t}
    for agent in ("medical_assessment", "medical_verifier"):
        src = (ROOT / "foundry" / "prompts" / f"{agent}.md").read_text(encoding="utf-8")
        assert src == (ROOT / "backend" / "app" / "agents" / "prompts" / f"{agent}.md").read_text(encoding="utf-8")
        assert all(f"`{c}`" in src for c in codes), agent
        assert "`A0401`" not in src


# ----------------------------------------------------------------------------------------- 2 dissent semantics
def test_imdrf_only_difference_is_code_mismatch_not_dissent():
    from app.agents.consensus import compare_medical

    base = {"reportability_tendency": "REPORTABLE", "causality": "POSSIBLE", "implied_category": "OTHER_SERIOUS_INCIDENT",
            "severity": "SERIOUS", "imdrf": {"A": ["A24"], "E": ["E0514"], "F": ["F08"]}}
    ver = {**base, "imdrf": {"A": ["A04"], "E": ["E0514"], "F": ["F08"]}, "severity": "MODERATE"}
    dissent, mismatch = compare_medical(base, ver)
    assert dissent is None and mismatch["severity"] == "LOW" and set(mismatch["fields"]) == {"imdrf", "severity"}
    dissent, _ = compare_medical(base, {**ver, "causality": "NOT_RELATED"})
    assert dissent["severity"] == "HIGH" and "causality" in dissent["fields"]


# ---------------------------------------------------------------------------------------------- 3 therapy loss
def test_rules_classify_therapy_loss_is_serious_deterioration_10_days():
    from app import rules

    assert rules.therapy_loss_active_implant("ICD", None, narrative=ICD_THERAPY_LOSS["narrative"], jurisdiction="IE")
    assert not rules.therapy_loss_active_implant("Knee", None, narrative=ICD_THERAPY_LOSS["narrative"], jurisdiction="IE")
    assert not rules.therapy_loss_active_implant("ICD", None, narrative="Routine check, kein Therapieverlust.",
                                                 jurisdiction="IE")
    r = rules.classify(jurisdiction="IE", device_related=True, outcomes=["MEDICAL_INTERVENTION_TO_PREVENT"],
                       unanticipated=False, therapy_loss_active_implant=True)
    assert r["category"] == "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION" and r["deadline_days"] == 10


def test_ut2_01_icd_loss_of_therapy_end_to_end(client):
    case = client.get(f"/api/cases/{_post(client, ICD_THERAPY_LOSS)}", headers=H).json()
    assert case["medicalAssessment"]["lossOfTherapyActiveImplant"] is True
    assert case["ruleCategory"] == "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION"
    assert case["criticalityProposal"]["deadlineDays"] == 10


# --------------------------------------------------------------------------------------------- 4 shared stats
def test_correlation_and_risk_use_same_statistics_snapshot(client):
    import uuid

    from sqlalchemy import select

    from app import database
    from app.models import AgentAssessment

    case_id = _sample_case(client, "S03a-ICD-BATTERIE")
    s = database.session_factory()()
    try:
        runs = {a.agent_name: a.output or {} for a in s.scalars(
            select(AgentAssessment).where(AgentAssessment.case_id == uuid.UUID(case_id)))}
    finally:
        s.close()
    refs = [runs[a].get("shared_statistics_ref") for a in ("correlation", "risk_criticality")]
    assert refs[0] and refs[0] == refs[1]


# ------------------------------------------------------------------------------------------------- 5 eval data
def test_eval_data_marking_hides_cases_cancels_deadlines_and_is_audited(client):
    eval_case = _sample_case(client, "S02-STENT-TOD", ref="EVAL-r4-S02")
    keep = _sample_case(client, "S03a-ICD-BATTERIE")
    body = {"externalRefPattern": "EVAL-r%", "justification": "Orphan eval run r4 (Evaluation Agentenqualität)"}
    assert client.post("/api/admin/eval-data/mark", json=body, headers=H).status_code == 403
    r = client.post("/api/admin/eval-data/mark", json=body, headers=ADMIN)
    assert r.status_code == 200, r.text
    assert eval_case in r.json()["caseIds"]
    listed = client.get("/api/cases", headers=H).json()
    listed = listed["items"] if isinstance(listed, dict) else listed
    ids = {c["id"] for c in listed}
    assert eval_case not in ids and keep in ids
    with_eval = client.get("/api/cases?include_eval=true", headers=H).json()
    with_eval = with_eval["items"] if isinstance(with_eval, dict) else with_eval
    assert any(c["id"] == eval_case and c["evalData"] for c in with_eval)
    case = client.get(f"/api/cases/{eval_case}", headers=H).json()
    assert all(d["status"] != "OPEN" for d in case["deadlines"])
    audit = client.get(f"/api/cases/{eval_case}/audit", headers=as_user("k.becker")).json()
    audit = audit["items"] if isinstance(audit, dict) else audit
    assert "EVAL_DATA_MARKED" in [e.get("eventType") or e.get("event_type") for e in audit]
    bad = client.post("/api/admin/eval-data/mark", json={"caseIds": [eval_case], "justification": "x"}, headers=ADMIN)
    assert bad.status_code in (400, 422)


def test_case_created_after_its_queued_signal_was_marked_is_eval_data(client):
    """Cases 00044–00048: the harness marked the queued signals before the background pipeline created the cases."""
    from datetime import timedelta

    from sqlalchemy import select

    from app import database
    from app.jobs import deadline_watch
    from app.models import AuditEvent, Deadline, utcnow
    from app.schemas import SignalIn
    from app.services import deadlines, pipeline

    raw = {**inject.build_signal(inject.load_samples()["S02-STENT-TOD"], date.today()), "externalRef": "EVAL-r9-S02-QUEUED"}
    s = database.session_factory()()
    try:
        sig, case = pipeline.ingest_signal(s, SignalIn.model_validate(raw).normalized(), defer=True)
        s.commit()
        assert case is None and not sig.is_eval_data
        r = client.post("/api/admin/eval-data/mark", headers=ADMIN,
                        json={"signalIds": [str(sig.signal_id)], "justification": "Eval run r9, queued signal (test)"})
        assert r.status_code == 200 and r.json()["caseIds"] == [], r.text
        _, case = pipeline.process_queued_signal(s, str(sig.signal_id))  # stale signal object of the background session
        s.commit()
        assert case.is_eval_data is True
        dls = s.scalars(select(Deadline).where(Deadline.case_id == case.case_id)).all()
        assert dls and all(d.status == "CANCELLED" for d in dls)
        inherited = [e for e in s.scalars(select(AuditEvent).where(AuditEvent.case_id == case.case_id))
                     if e.event_type == "EVAL_DATA_INHERITED"]
        assert inherited and inherited[0].payload["basis"] == "signal" and inherited[0].payload["deadlinesCancelled"] >= 1
        # a deadline set later on an eval case (e.g. by a human re-classification) is not monitored either
        late = deadlines.create_deadline(s, case, "OTHER_SERIOUS_INCIDENT", "EU", utcnow() - timedelta(days=14))
        s.commit()
        assert not [a for a in deadline_watch.run_once(s) if a.deadline_id == late.deadline_id]
        case_id = str(case.case_id)
    finally:
        s.close()
    listed = client.get("/api/cases", headers=H).json()
    listed = listed["items"] if isinstance(listed, dict) else listed
    assert case_id not in {c["id"] for c in listed}


def test_links_to_a_later_marked_eval_case_are_hidden_for_production_cases(client, monkeypatch):
    """00069 kept the SIMILAR_CASE link to eval case 00054 marked afterwards: hidden on read and not counted in the
    MIR (similarIncidentsCount); the stored agent output is unchanged, the eval case keeps its own links."""
    import uuid

    from app import config, database, reporting
    from app.models import Case, CaseSignal

    # eval hiding independent of the M5 similarity threshold (test_correlation_threshold.py)
    monkeypatch.setattr(config.get_settings(), "correlation_similarity_threshold", 0.0)
    eval_case = _sample_case(client, "S03a-ICD-BATTERIE", ref="EVAL-r9-S03a")
    prod = _sample_case(client, "S03b-ICD-BATTERIE")
    before = client.get(f"/api/cases/{prod}", headers=H).json()["correlations"]
    assert eval_case in {i["refId"] for i in before["items"]} and before["evalLinksHidden"] == 0
    r = client.post("/api/admin/eval-data/mark", headers=ADMIN,
                    json={"caseIds": [eval_case], "justification": "Eval run r9, marked late (test)"})
    assert r.status_code == 200, r.text
    after = client.get(f"/api/cases/{prod}", headers=H).json()["correlations"]
    assert eval_case not in {i["refId"] for i in after["items"]}
    assert after["evalLinksHidden"] == len(before["items"]) - len(after["items"]) >= 1
    assert client.get(f"/api/cases/{eval_case}", headers=H).json()["correlations"]["evalLinksHidden"] == 0
    s = database.session_factory()()
    try:
        case = s.get(Case, uuid.UUID(prod))
        eval_signals = {str(x.signal_id) for x in s.query(CaseSignal).filter(CaseSignal.case_id == uuid.UUID(eval_case))}
        stored = reporting._corr(s, case).get("similar_signals") or []
        assert any(x["signal_id"] in eval_signals for x in stored)  # stored output unchanged
        mir = reporting.build_case_report(s, "MIR", case, "EU")
        assert mir["investigation"]["similarIncidentsCount"] == len([x for x in stored if x["signal_id"] not in eval_signals])
    finally:
        s.close()
