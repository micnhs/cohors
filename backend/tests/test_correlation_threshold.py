"""API contract Eval2 §6 (M5): weak SIMILAR_CASE links are filtered on read (case view and MIR), and medical agents
see similar signals without decisions of other cases and without precedent source cases."""
from __future__ import annotations

import uuid

from sqlalchemy import select

from test_eval_fixes import H, _sample_case
from test_learning import MED, QA, _close_not_reportable


def _settings():
    from app import config

    return config.get_settings()


def test_weak_similar_case_links_are_hidden_and_counted_once(db, monkeypatch):
    from app import views
    from app.models import Signal

    monkeypatch.setattr(_settings(), "correlation_similarity_threshold", 0.8)
    ev = db.scalars(select(Signal).limit(1)).first()
    ev.is_eval_data = True
    db.flush()
    ids = {k: str(uuid.uuid4()) for k in ("edge", "weak", "lit", "auth", "unscored", "lot")}
    out = {"similar_signals": [
        {"signal_id": ids["edge"], "source": "HOSPITAL", "similarity": 0.8},
        {"signal_id": ids["weak"], "source": "HOSPITAL", "similarity": 0.799},
        {"signal_id": ids["lit"], "source": "LITERATURE", "similarity": 0.41},
        {"signal_id": ids["auth"], "source": "AUTHORITY", "similarity": 0.45},
        {"signal_id": ids["unscored"], "source": "PATIENT", "similarity": None},
        {"signal_id": ids["lot"], "source": "HOSPITAL", "similarity": 0.6},
        {"signal_id": str(ev.signal_id), "source": "HOSPITAL", "similarity": 0.5},
    ], "same_lot_signals": [{"signal_id": ids["lot"], "source": "HOSPITAL", "external_ref": "LOT-1"}]}

    res = views._correlations(db, out, None)

    assert {i["signalId"]: i["kind"] for i in res["items"]} == {
        ids["edge"]: "SIMILAR_CASE", ids["lit"]: "LITERATURE", ids["auth"]: "AUTHORITY_NOTICE",
        ids["unscored"]: "SIMILAR_CASE", ids["lot"]: "SAME_LOT"}
    # the weak same-lot link stays visible as SAME_LOT; the weak eval link counts only as hidden eval link
    assert (res["similarityThreshold"], res["weakLinksFiltered"], res["evalLinksHidden"]) == (0.8, 1, 1)


def test_threshold_applies_to_case_view_and_mir_without_rerun(client, monkeypatch):
    from app import database, reporting
    from app.models import Case

    settings = _settings()
    cid = _sample_case(client, "S03b-ICD-BATTERIE")

    def read(threshold: float) -> tuple[dict, int, int]:
        monkeypatch.setattr(settings, "correlation_similarity_threshold", threshold)
        corr = client.get(f"/api/cases/{cid}", headers=H).json()["correlations"]
        s = database.session_factory()()
        try:
            case = s.get(Case, uuid.UUID(cid))
            stored = reporting._corr(s, case).get("similar_signals") or []
            mir = reporting.build_case_report(s, "MIR", case, "EU")["investigation"]["similarIncidentsCount"]
        finally:
            s.close()
        return corr, mir, len(stored)

    loose, loose_mir, stored = read(0.0)
    strict, strict_mir, stored_after = read(0.8)

    assert stored == stored_after and stored >= 1  # stored agent output unchanged
    assert (loose["similarityThreshold"], loose["weakLinksFiltered"], loose_mir) == (0.0, 0, stored)
    assert strict["similarityThreshold"] == 0.8 and strict["weakLinksFiltered"] >= 1 and strict_mir < stored
    assert len(loose["items"]) - len(strict["items"]) == strict["weakLinksFiltered"]
    assert {i["signalId"] for i in strict["items"]} <= {i["signalId"] for i in loose["items"]}
    for corr, mir in ((loose, loose_mir), (strict, strict_mir)):
        assert mir == len([i for i in corr["items"] if i["kind"] != "SAME_LOT"])  # UI list and MIR agree
    assert all(i["similarity"] is None or i["similarity"] >= 0.8 for i in strict["items"] if i["kind"] == "SIMILAR_CASE")


def test_medical_agents_get_no_decisions_and_no_precedent_source_cases(client):
    from app import database
    from app.agents.tools import DbAgentTools, restricted_tools
    from app.models import CaseSignal, DeviceMaster, Signal

    closed = _close_not_reportable(client, "M5-PREC-1")
    s = database.session_factory()()
    try:
        sig = s.scalars(select(Signal).join(CaseSignal, CaseSignal.signal_id == Signal.signal_id)
                        .where(CaseSignal.case_id == uuid.UUID(closed["id"]))).first()
        family = s.get(DeviceMaster, sig.device_id).device_family
        sid = str(sig.signal_id)
        query = {"device_family": family, "lot_id": str(sig.lot_id) if sig.lot_id else None, "text": sig.narrative}
    finally:
        s.close()

    def search() -> tuple[list[dict], list[dict]]:
        s = database.session_factory()()
        try:
            raw = DbAgentTools(s)
            return (restricted_tools("correlation", raw).find_similar(query, limit=50),
                    restricted_tools("medical_assessment", raw).find_similar(query, limit=50))
        finally:
            s.close()

    def ids(rows: list[dict]) -> set[str]:
        return {r["signal_id"] for r in rows}

    corr, med = search()
    assert sid in ids(corr) and all("is_serious" in r and "imdrf_code" in r for r in corr)
    assert ids(med) == ids(corr)
    assert all(not {"is_serious", "imdrf_code"} & set(r) for r in med)
    assert all({"title", "source", "similarity", "reasons"} <= set(r) for r in med)

    url = f"/api/learning/cases/{closed['id']}/precedent"
    p = client.post(url, json={"justification": "Grenzfall für Präzedenz"}, headers=MED).json()
    assert p["status"] == "CANDIDATE"
    corr, med = search()
    assert sid in ids(corr) and ids(med) == ids(corr) - {sid}  # candidate: excluded for medical agents only

    r = client.post(f"/api/learning/precedents/{p['id']}/decision", json={"action": "REJECT", "justification": "nicht lehrreich"},
                    headers=QA)
    assert r.status_code == 200 and r.json()["status"] == "RETIRED", r.text
    assert sid in ids(search()[1])  # retired precedent: an ordinary similar case again

    p2 = client.post(url, json={"justification": "Erneut vorgeschlagen"}, headers=MED).json()
    r = client.post(f"/api/learning/precedents/{p2['id']}/decision",
                    json={"action": "APPROVE", "justification": "QA geprüft, pseudonymisiert"}, headers=QA)
    assert r.status_code == 200 and r.json()["status"] == "APPROVED", r.text
    corr, med = search()
    assert sid in ids(corr) and sid not in ids(med)  # approved: only via the QA-approved precedent path
