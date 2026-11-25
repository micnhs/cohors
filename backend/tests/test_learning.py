"""Learning loop: correction capture, precedents with anti-anchoring guard, pattern -> change proposal workflow with
evaluation gate, learned rules (tighten only), gold set versioning/export and the twin case."""
from __future__ import annotations

import yaml

from conftest import as_user
from test_e2e import SERIOUS_SIGNAL

MED, RA, QA, AUD = as_user("dr.mueller"), as_user("s.schmidt"), as_user("qa.horgan"), as_user("k.becker")
ADMIN = as_user("admin")


def _inject(client, ref: str, **over) -> dict:
    r = client.post("/api/signals", json={**SERIOUS_SIGNAL, "externalRef": ref, **over}, headers=MED)
    assert r.status_code == 201, r.text
    return client.get(f"/api/cases/{r.json()['caseId']}", headers=MED).json()


def _close_not_reportable(client, ref: str, **over) -> dict:
    case = _inject(client, ref, **over)
    cid = case["id"]
    r = client.post(f"/api/cases/{cid}/medical-review", json={"action": "ACCEPT", "justification": "ok"}, headers=MED)
    assert r.status_code == 200, r.text
    r = client.post(f"/api/cases/{cid}/ra-review", json={"decision": "NOT_REPORTABLE", "justification": "Kein Vorkommnis lt. RA",
                                                         "reasonCode": "REPORTABILITY_WRONG"}, headers=RA)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "CLOSED_NOT_REPORTABLE", r.json()["status"]
    return r.json()


def _downgrade(client, ref: str, **over) -> dict:
    """Medical reviewer relaxes category DEATH_OR_SERIOUS_DETERIORATION -> SERIOUS_INCIDENT (reason CATEGORY_WRONG)."""
    case = _inject(client, ref, **over)
    r = client.post(f"/api/cases/{case['id']}/medical-review",
                    json={"action": "ACCEPT_WITH_CHANGES", "changes": {"category": "SERIOUS_INCIDENT"},
                          "reasonCode": "CATEGORY_WRONG", "justification": "Keine unerwartete Verschlechterung"}, headers=MED)
    assert r.status_code == 200, r.text
    return case


def test_corrections_need_reason_and_land_in_feedback_dataset(client):
    case = _inject(client, "LL-FB-1")
    r = client.post(f"/api/cases/{case['id']}/medical-review",
                    json={"action": "ACCEPT_WITH_CHANGES", "changes": {"category": "SERIOUS_INCIDENT"},
                          "justification": "x"}, headers=MED)
    assert r.status_code == 422 and "Korrekturgrund" in r.text
    _downgrade(client, "LL-FB-2", eventDate="2026-11-11")
    reasons = client.get("/api/learning/reasons", headers=MED).json()
    assert {"CATEGORY_WRONG", "NEW_INFORMATION"} <= {x["code"] for x in reasons}
    rows = client.get("/api/learning/feedback", headers=QA).json()
    cat = [x for x in rows if x["field"] == "category"]
    assert cat and cat[0]["aiValue"] == "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION"
    assert cat[0]["humanValue"] == "OTHER_SERIOUS_INCIDENT" and cat[0]["reasonCode"] == "CATEGORY_WRONG"
    assert cat[0]["promptHash"] and cat[0]["rulesetVersion"] and cat[0]["isAiError"]
    csv = client.get("/api/learning/feedback?format=csv", headers=QA)
    assert csv.status_code == 200 and "reasonCode" in csv.text.splitlines()[0]
    assert client.get("/api/learning/feedback", headers=MED).status_code == 200


def test_precedent_four_eyes_and_two_stage_reconciliation(client):
    closed = _close_not_reportable(client, "LL-P-1")
    url = f"/api/learning/cases/{closed['id']}/precedent"
    assert client.post(url, json={"justification": ""}, headers=MED).status_code == 422
    p = client.post(url, json={"justification": "Lehrreicher Grenzfall"}, headers=MED).json()
    assert p["status"] == "CANDIDATE" and p["key"].startswith("PRC-")
    dec = f"/api/learning/precedents/{p['id']}/decision"
    assert client.post(dec, json={"action": "APPROVE", "justification": "ok"}, headers=MED).status_code == 403
    r = client.post(dec, json={"action": "APPROVE", "justification": "QA geprüft, pseudonymisiert"}, headers=QA)
    assert r.status_code == 200 and r.json()["status"] == "APPROVED", r.text
    # new similar case: stage 2 sees the precedent, verifier stays independent, hard rules unchanged
    case = _inject(client, "LL-P-2", eventDate="2026-11-10", patient={"ageYears": 71, "sex": "F"})
    rec = case.get("precedentReconciliation")
    assert rec and p["key"] in [x["key"] if isinstance(x, dict) else x for x in rec["precedentsUsed"]], rec
    assert case["reportability"]["proposal"]["category"] in ("DEATH_OR_SERIOUS_DETERIORATION", "SPHT")
    audit = client.get(f"/api/cases/{case['id']}/audit", headers=AUD).json()
    items = audit["items"] if isinstance(audit, dict) else audit
    ev = [e for e in items if e["eventType"] == "PRECEDENT_RECONCILIATION"]
    assert ev and p["key"] in str(ev[-1])


def _mark_eval(client, case_id: str, flag: bool = True) -> None:
    r = client.post("/api/admin/eval-data/mark", headers=ADMIN,
                    json={"caseIds": [case_id], "evalData": flag, "justification": "Held-out-Fall des Eval2-Laufs"})
    assert r.status_code == 200, r.text


def _precedents_used(case: dict) -> list[str]:
    rec = case.get("precedentReconciliation") or {}
    return [x["key"] if isinstance(x, dict) else x for x in rec.get("precedentsUsed") or []]


def test_eval_data_cannot_be_proposed_or_approved_as_precedent(client):
    closed = _close_not_reportable(client, "LL-EV-1")
    _mark_eval(client, closed["id"])
    url = f"/api/learning/cases/{closed['id']}/precedent"
    r = client.post(url, json={"justification": "Lehrreicher Grenzfall"}, headers=MED)
    assert r.status_code == 409 and r.json()["code"] == "CONFLICT", r.text
    assert r.json()["detailDe"].startswith("Evaluationsdaten"), r.text
    en = client.post(url, json={"justification": "Lehrreicher Grenzfall"}, headers={**MED, "Accept-Language": "en"}).json()
    assert en["message"] == "Evaluation data (held-out/eval run) cannot become a precedent."
    # marked only after the proposal: the QA approval is refused as well
    other = _close_not_reportable(client, "LL-EV-2", eventDate="2026-11-12", patient={"ageYears": 64, "sex": "M"})
    p = client.post(f"/api/learning/cases/{other['id']}/precedent", json={"justification": "Lehrreicher Grenzfall"},
                    headers=MED).json()
    assert p["status"] == "CANDIDATE"
    _mark_eval(client, other["id"])
    r = client.post(f"/api/learning/precedents/{p['id']}/decision",
                    json={"action": "APPROVE", "justification": "QA geprüft, pseudonymisiert"}, headers=QA)
    assert r.status_code == 409 and r.json()["detailDe"].startswith("Evaluationsdaten"), r.text


def test_precedent_of_eval_marked_source_drops_out_of_retrieval(client):
    # event dates >= 3 days apart: same device, +/-1 d and the same narrative would make a follow-up a duplicate
    closed = _close_not_reportable(client, "LL-EV-3")
    p = client.post(f"/api/learning/cases/{closed['id']}/precedent", json={"justification": "Lehrreicher Grenzfall"},
                    headers=MED).json()
    r = client.post(f"/api/learning/precedents/{p['id']}/decision",
                    json={"action": "APPROVE", "justification": "QA geprüft, pseudonymisiert"}, headers=QA)
    assert r.status_code == 200, r.text
    before = _inject(client, "LL-EV-4", eventDate="2026-11-10", patient={"ageYears": 71, "sex": "F"})
    assert p["key"] in _precedents_used(before)
    _mark_eval(client, closed["id"])  # source later becomes a held-out case of an eval run
    held_out = _inject(client, "LL-EV-5", eventDate="2026-11-07", patient={"ageYears": 66, "sex": "M"})
    assert held_out["id"] not in (closed["id"], before["id"])  # a new assessment, not a duplicate follow-up
    assert p["key"] not in _precedents_used(held_out)
    _mark_eval(client, closed["id"], flag=False)
    assert p["key"] in _precedents_used(_inject(client, "LL-EV-6", eventDate="2026-11-04", patient={"ageYears": 59, "sex": "F"}))


def test_guard_blocks_anchoring_and_locks_hard_rules():
    from app.learning import precedents as prec

    stage1 = {"severity": "SERIOUS_DETERIORATION", "causality": "POSSIBLE", "imdrf": {"A": ["A0401"], "E": ["E061202"]},
              "implied_category": "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION", "is_serious": True}
    p = {"precedent_id": "PRC-0001", "imdrf": {"A": ["A0401"]}, "reviewer_final": {"causality": "CAUSAL"},
         "differences_to_current_case": {"outcome": True, "failure_mechanism": False, "product": False, "lot": True,
                                         "jurisdiction": False}}
    out = {"proposed_changes": [
        {"field": "causality", "value": "CAUSAL", "precedent_id": "PRC-0001", "justification": "Wie im Präzedenzfall bestätigt."},
        {"field": "category", "value": "OTHER_SERIOUS_INCIDENT", "precedent_id": "PRC-0001",
         "justification": "Präzedenzfall wurde als sonstiges schwerwiegendes Vorkommnis eingestuft."}]}
    res = prec.guard(stage1, out, [p], lambda f: None)
    assert not res["changed"] and res["final_assessment"]["causality"] == "POSSIBLE"
    assert res["anchoring"]["blocked"] == 1
    reasons = " ".join(r["reason"] for r in res["rejected_changes"])
    assert "Anchoring-Schutz" in reasons and "gesperrt" in reasons
    # same adoption without outcome difference but changing a locked field -> stage 1 stays
    p["differences_to_current_case"]["outcome"] = False

    def renorm(f):
        f["implied_category"] = "OTHER_SERIOUS_INCIDENT"

    res = prec.guard(stage1, {"proposed_changes": out["proposed_changes"][:1]}, [p], renorm)
    assert not res["changed"] and "harte Regeln" in res["rejected_changes"][0]["reason"]


def test_learned_rule_only_tightens():
    from app.agents import mock
    from app.learning import overlay

    ov = overlay.build([{"key": "CP-9", "kind": "RULE", "target_agent": "risk_criticality",
                         "change": {"rule": {"when": {"device_family": ["TAVI"]}, "then": {"min_category": "SPHT"}}}},
                        {"key": "CP-8", "kind": "RULE", "target_agent": "risk_criticality",
                         "change": {"rule": {"when": {"device_family": ["TAVI"]}, "then": {"min_category": "NON_SERIOUS_INCIDENT"}}}}],
                       "candidate")
    with overlay.use(ov):
        cands = overlay.learned_candidates({"device_family": "TAVI", "jurisdiction": "IE"})
        assert set(cands.values()) == {"SPHT", "NON_SERIOUS_INCIDENT"}
        assert overlay.ruleset_suffix().startswith("+learn.2.")
    assert overlay.learned_candidates({"device_family": "TAVI"}) == {}  # production unaffected
    assert hasattr(mock, "MockProvider")


def test_pattern_job_proposal_workflow_gate_and_release(client):
    for i in range(3):
        _downgrade(client, f"LL-PT-{i}", eventDate=f"2026-11-0{1 + 3 * i}", patient={"ageYears": 60 + i, "sex": "M"})
    dash = client.get("/api/learning/dashboard", headers=QA).json()
    assert dash["corrections"] >= 3 and dash["byField"] and dash["direction"]["laxer"] >= 3
    assert client.post("/api/learning/patterns/run", headers=MED).status_code == 403
    r = client.post("/api/learning/patterns/run?minSupport=2", headers=QA).json()
    assert len(r["created"]) >= 1
    cp = next(c for c in r["created"] if "Kategorie" in c["title"])
    assert cp["kind"] == "PROMPT" and cp["status"] == "PROPOSED"  # laxer pattern never becomes a rule
    again = client.post("/api/learning/patterns/run", headers=QA).json()
    assert not any(c["title"] == cp["title"] for c in again["created"]), "deduplicated by signature"
    act = f"/api/learning/proposals/{cp['id']}/action"
    assert client.post(act, json={"action": "START_REVIEW", "note": ""}, headers=RA).status_code == 422
    assert client.post(act, json={"action": "START_REVIEW", "note": "Prüfung"}, headers=RA).status_code == 200
    assert client.post(act, json={"action": "APPROVE", "note": "selbst"}, headers=RA).status_code == 409  # four-eyes
    assert client.post(act, json={"action": "APPROVE", "note": "RA ok"}, headers=as_user("ra.byrne")).json()["status"] == "APPROVED"
    r = client.post(act, json={"action": "RELEASE", "note": "go"}, headers=QA)
    assert r.status_code == 409 and "Evaluation-Gate" in r.text
    g = client.post("/api/learning/gate/run", json={"proposalId": cp["id"], "limit": 3, "wait": True}, headers=QA).json()
    assert g["run"]["metrics"]["twin_total"] == 1 and g["run"]["baselineMetrics"], g
    assert g["status"] == "PASSED", g["run"]["failures"]
    rel = client.post(act, json={"action": "RELEASE", "note": "Gate bestanden"}, headers=QA).json()
    assert rel["status"] == "RELEASED" and rel["releasedVersion"]
    from app.learning import overlay

    assert cp["key"] in overlay.current()["keys"]
    shadow = client.post(f"/api/learning/proposals/{cp['id']}/shadow", json={"enabled": True, "note": "x"}, headers=QA)
    assert shadow.status_code == 409  # released proposals no longer run in shadow
    overlay._active = dict(overlay._EMPTY)


def test_gate_fails_on_regression():
    from app.learning import evalgate

    base = {"reportability_acc": 1.0, "category_acc": 0.9, "deadline_acc": 1.0, "conservative_errors": 0, "lax_errors": 1,
            "twin_total": 1, "twin_pass": 1, "anchoring_rate": 0.0, "errors": 0}
    assert evalgate.compare(base, dict(base)) == []
    worse = {**base, "category_acc": 0.85, "twin_pass": 0, "anchoring_rate": 0.5}
    assert {f["metric"] for f in evalgate.compare(base, worse)} == {"category_acc", "twin_pass", "anchoring_rate"}
    s = evalgate.score({"category": "NOT_DEVICE_RELATED", "category_ok": ["INSUFFICIENT_INFORMATION"], "reportable": False},
                       {"category": "OTHER_SERIOUS_INCIDENT", "reportable": True, "deadline_days": 15})
    assert not s["pass"] and s["error_direction"] == "conservative"


def test_gold_promote_curate_approve_version_export(client):
    closed = _close_not_reportable(client, "LL-G-1")
    g = client.post(f"/api/learning/cases/{closed['id']}/gold", json={"justification": "Umstrittene Meldepflicht"}, headers=MED)
    assert g.status_code == 200, g.text
    g = g.json()
    assert g["contested"] and g["expected"]["reportable"] is False and "78" not in (g["signal"]["signal"].get("narrative") or "")
    url = f"/api/learning/gold/{g['id']}"
    assert client.patch(url, json={"pseudonymised": True, "justification": "x"}, headers=MED).status_code == 403
    assert client.patch(url, json={"pseudonymised": True, "note": "geprüft", "justification": "Pseudonymisierung geprüft"},
                        headers=QA).status_code == 200
    r = client.post(f"{url}/decision", json={"action": "APPROVE", "justification": "QA Freigabe"}, headers=QA)
    assert r.status_code == 200 and r.json()["status"] == "APPROVED", r.text
    v = client.post("/api/learning/gold/versions", json={"changelog": "Erster Lernkreislauf-Fall"}, headers=QA).json()
    assert v["version"] == "1.1.0" and v["entries"] == 1 and len(v["contentHash"]) == 64
    assert client.post("/api/learning/gold/versions", json={"changelog": "nochmal"}, headers=QA).status_code == 409
    doc = yaml.safe_load(client.get("/api/learning/gold/export.yaml", headers=QA).text)
    assert doc["version"] == "1.1.0" and doc["signals"][0]["input"]["kind"] == "json_inline"
    assert doc["signals"][0]["expected"]["reportable"] is False
    gold = client.get("/api/learning/gold", headers=QA).json()
    assert any(s["kind"] == "TWIN" for s in gold["seed"]) and gold["latestVersion"]["version"] == "1.1.0"


def test_twin_case_passes_with_mock(db):
    from app.learning import evalgate, goldset

    twin = next(e for e in goldset.seed_entries() if e["kind"] == "TWIN")
    actual = evalgate.dry_run(db, twin)
    assert evalgate.score(twin["expected"], actual)["pass"], actual
