"""Live AI Search index ``historical-signals``: push after commit, reconcile, eligibility, find_similar consistency."""
from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select

from conftest import as_user
from test_learning import MED, _inject

ADMIN = as_user("admin")
PROFILES = Path(__file__).resolve().parents[1] / "app" / "seed_data" / "knowledge" / "historical-signals.jsonl"


class FakeIndex:
    """In-memory stand-in for ``HttpSearchIndex`` (evaluates the three OData filter shapes of ``candidate_filter``)."""

    def __init__(self):
        self.docs: dict[str, dict] = {}
        self.fail = False
        self.queries: list[str] = []

    def upload(self, docs):
        for d in docs:
            self.docs[d["id"]] = {**self.docs.get(d["id"], {}), **d}

    def delete(self, ids):
        for i in ids:
            self.docs.pop(i, None)

    def signal_docs(self):
        return {i: d.get("contentHash") for i, d in self.docs.items() if d.get("docType") == "SIGNAL"}

    def count_profiles(self):
        return sum(1 for d in self.docs.values() if d.get("docType") != "SIGNAL")

    def candidates(self, flt):
        if self.fail:
            raise ConnectionError("search unavailable")
        self.queries.append(flt)
        sigs = [d for d in self.docs.values() if d.get("docType") == "SIGNAL"]
        fam = re.search(r"deviceFamily eq '((?:[^']|'')*)'", flt)
        if fam:
            return [d["signalId"] for d in sigs if d["deviceFamily"] == fam.group(1).replace("''", "'")]
        lot = re.search(r"lotId eq '([^']*)'", flt)
        codes = re.search(r"search\.in\(c, '([^']*)', ','\)", flt)
        codes = set(codes.group(1).split(",")) if codes else set()
        return [d["signalId"] for d in sigs if (lot and d["lotId"] == lot.group(1)) or codes & set(d["imdrfCodes"])]


@pytest.fixture()
def live(monkeypatch):
    from app import config
    from app.services import historical_index

    monkeypatch.setenv("HISTORICAL_INDEX_LIVE_ENABLED", "true")
    monkeypatch.setenv("HISTORICAL_INDEX_EMBED", "false")
    config.reset_settings()
    fake = FakeIndex()
    fake.upload([json.loads(line) for line in PROFILES.read_text(encoding="utf-8").splitlines() if line.strip()])
    historical_index.set_client(fake)
    monkeypatch.setattr(historical_index, "INLINE", True)
    yield fake
    historical_index.set_client(None)
    monkeypatch.delenv("HISTORICAL_INDEX_LIVE_ENABLED")
    config.reset_settings()


def _signal_id(case_id: str) -> str:
    from app import database
    from app.models import CaseSignal

    with database.session_scope() as s:
        return str(s.scalar(select(CaseSignal.signal_id).where(CaseSignal.case_id == uuid.UUID(case_id),
                                                               CaseSignal.link_type == "PRIMARY")))


def _other(client, ref):
    return _inject(client, ref, eventDate="2026-11-13", patient={"ageYears": 70, "sex": "F"})


def test_intake_pushes_pseudonymised_doc_without_reporting_decision(client, live):
    narrative = ("Patient Max Mustermann (max.mustermann@example.com) developed severe aortic regurgitation due to valve "
                 "migration 3 days after implantation of AortaValve TX. Emergency re-intervention, ICU admission.")
    case = _inject(client, "HIX-1", narrative=narrative)
    doc = live.docs[f"sig-{_signal_id(case['id'])}"]
    assert doc["docType"] == "SIGNAL" and doc["caseId"] == case["id"] and doc["deviceFamily"] and doc["imdrfCodes"]
    assert "Mustermann" not in doc["content"] and "example.com" not in doc["content"]
    assert doc["reportable"] is None and doc["reportType"] is None  # anchoring rule
    assert not {"status", "category", "patientPseudonym", "patient"} & set(doc)
    assert live.count_profiles() == 11  # seed profiles untouched


def test_eval_marking_and_duplicate_link_remove_and_restore_docs(client, live):
    a = _inject(client, "HIX-A")
    b = _other(client, "HIX-B")
    sa, sb = _signal_id(a["id"]), _signal_id(b["id"])
    assert {f"sig-{sa}", f"sig-{sb}"} <= set(live.docs)
    body = {"caseIds": [b["id"]], "justification": "Testdaten des Eval-Laufs, nicht produktiv"}
    assert client.post("/api/admin/eval-data/mark", json=body, headers=ADMIN).status_code == 200
    assert f"sig-{sb}" not in live.docs
    assert client.post("/api/admin/eval-data/mark", json={**body, "evalData": False}, headers=ADMIN).status_code == 200
    assert f"sig-{sb}" in live.docs
    r = client.post(f"/api/cases/{b['id']}/links", json={"targetType": "CASE", "targetId": a["id"], "linkType": "DUPLICATE_OF",
                                                         "justification": "Gleicher Patient, gleiches Ereignis"}, headers=MED)
    assert r.status_code == 201, r.text
    assert f"sig-{sb}" not in live.docs and f"sig-{sa}" in live.docs
    r = client.post(f"/api/cases/{b['id']}/links/{r.json()['id']}/remove", json={"justification": "Anderer Patient"},
                    headers=MED)
    assert r.status_code == 200
    assert f"sig-{sb}" in live.docs


def test_rollback_pushes_nothing(db, live):
    from app.models import Signal
    from app.services import historical_index

    sig = db.scalar(select(Signal).order_by(Signal.external_ref))
    historical_index.schedule(db, sig.signal_id)
    db.rollback()
    assert not live.signal_docs()
    historical_index.schedule(db, sig.signal_id)
    db.commit()
    assert set(live.signal_docs()) == {f"sig-{sig.signal_id}"}


def test_reconcile_repairs_drift_keeps_profiles_and_excludes_eval(db, live):
    from app.models import Signal
    from app.services import historical_index

    sigs = list(db.scalars(select(Signal).order_by(Signal.external_ref)))
    sigs[0].is_eval_data = True
    db.commit()
    live.upload([{"id": "sig-stale", "docType": "SIGNAL", "signalId": "stale", "contentHash": "x"}])
    dry = historical_index.reconcile(db, dry_run=True)
    assert dry["delete"] == 1 and dry["upsert"] == len(sigs) - 1 and dry["profilesKept"] == 11
    assert "sig-stale" in live.docs
    rep = historical_index.reconcile(db)
    assert "sig-stale" not in live.docs and f"sig-{sigs[0].signal_id}" not in live.docs
    assert len(live.signal_docs()) == rep["expected"] == len(sigs) - 1
    assert live.count_profiles() == 11
    assert historical_index.reconcile(db)["upsert"] == 0  # idempotent (content hash excludes lastUpdated)
    sigs[1].imdrf_code = "A9999"
    db.commit()
    assert historical_index.reconcile(db)["upsert"] == 1


def test_find_similar_index_backend_equals_sql(db, live, monkeypatch):
    from app import config
    from app.agents.tools import DbAgentTools
    from app.models import DeviceMaster, Signal
    from app.services import historical_index

    historical_index.reconcile(db)
    queries = []
    for s in db.scalars(select(Signal).where(Signal.lot_id.is_not(None), Signal.imdrf_code.is_not(None)).limit(6)):
        fam = db.get(DeviceMaster, s.device_id).device_family
        base = {"lot_id": str(s.lot_id).upper(), "imdrf_codes": [s.imdrf_code], "text": s.narrative}
        queries += [{**base, "device_family": fam}, base, {"imdrf_codes": [s.imdrf_code], "text": s.narrative},
                    {"lot_id": str(s.lot_id), "text": "unrelated words only"}]
    assert queries
    tools = DbAgentTools(db)
    expected = [tools.find_similar(q, limit=50) for q in queries]
    assert tools.last_similar_source == "sql" and any(expected)
    monkeypatch.setenv("FIND_SIMILAR_BACKEND", "index")
    config.reset_settings()
    assert [tools.find_similar(q, limit=50) for q in queries] == expected
    assert tools.last_similar_source == "ai_search" and live.queries
    live.fail = True
    assert [tools.find_similar(q, limit=50) for q in queries] == expected
    assert tools.last_similar_source == "sql_fallback"


def test_candidate_filter_and_disabled_job():
    from app.jobs import historical_index_sync
    from app.services.historical_index import candidate_filter

    assert candidate_filter("Hip", "L1", ["A1"]) == "docType eq 'SIGNAL' and deviceFamily eq 'Hip'"
    assert candidate_filter(None, "L1", ["A2", "A1"]) == (
        "docType eq 'SIGNAL' and (lotId eq 'L1' or imdrfCodes/any(c: search.in(c, 'A1,A2', ',')))")
    assert candidate_filter(None, None, []) is None
    assert "O''Brien" in candidate_filter("O'Brien", None, [])
    assert historical_index_sync.main([]) == 0  # flag off -> no-op
