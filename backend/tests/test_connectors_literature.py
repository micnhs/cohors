"""Literature monitoring (background run, screening agent mock, routing, dedup, decisions, live search) with recorded
fixtures – no live calls in CI. Fixtures are fictional records and are never used as a data source in operation."""
from __future__ import annotations

import threading
import time
import uuid
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import select

import connector_fixtures as cf
from conftest import as_user

TODAY = date(2026, 11, 20)


@pytest.fixture()
def lit_db(db, monkeypatch, tmp_path):
    from app.connectors.models import ensure_tables

    ensure_tables()
    db.router = cf.use_fixtures(monkeypatch, tmp_path)
    return db


def _hits(db):
    from app.connectors.models import LiteratureHit

    return {h.source_id: h for h in db.scalars(select(LiteratureHit))}


def test_background_run_screens_and_routes(lit_db):
    from app.connectors.literature_service import run_literature
    from app.models import AuditEvent, Signal

    res = {r["source"]: r for r in run_literature(lit_db, trigger="TEST", actor="test", today=TODAY, force=True)}
    assert all(r["status"] == "OK" for r in res.values()) and set(res) == {"PUBMED", "EUROPEPMC", "CROSSREF", "CTGOV", "OPENFDA"}
    assert any("tool=" in u and "email=" in u for u in lit_db.router.calls if "eutils" in u)  # NCBI etiquette
    h = _hits(lit_db)
    case = h["PMID:99000001"]
    assert (case.classification, case.status) == ("CASE_REPORT_OWN_DEVICE", "IMPORTED") and case.fulltext_available
    assert {a["source"] for a in case.screening["also_in"]} == {"EUROPEPMC", "CROSSREF"}  # same PMID/DOI -> no new hits
    assert "EUROPEPMC" not in {x.source for x in h.values() if x.pmid == "99000001"}
    sig = lit_db.get(Signal, case.signal_id)
    assert sig.source == "LITERATURE" and sig.external_ref == "LIT:PMID:99000001"
    assert (h["PMID:99000002"].classification, h["PMID:99000002"].status) == ("SAFETY_SIGNAL_DEVICE_CLASS", "TRANSFER_REVIEW")
    assert h["PMID:99000003"].status == "SOTA" and h["PMID:99000004"].status == "FILTERED"
    assert h["PMID:99000005"].status == "MANUAL_SCREENING"  # below confidence threshold -> no auto-import
    assert h["NCT:NCT09990001"].device_family == "Spine" and h["MAUDE:99900001"].device_family == "ICD"
    assert all(x.rationale and x.citations for x in h.values() if x.classification != "IRRELEVANT")
    assert lit_db.scalar(select(AuditEvent).where(AuditEvent.event_type == "LITERATURE_FETCH_RUN"))


def test_cadence_gating_and_incremental_cursor(lit_db):
    from app.connectors.literature_service import run_literature
    from app.connectors.models import ConnectorCursor

    run_literature(lit_db, trigger="TEST", actor="test", today=TODAY, force=True)
    assert lit_db.scalar(select(ConnectorCursor).where(ConnectorCursor.cursor_key.like("LIT:PUBMED:%"))).value == TODAY.isoformat()
    again = run_literature(lit_db, trigger="SCHEDULE", actor="test", today=TODAY)
    assert {r["status"] for r in again} == {"SKIPPED"}  # not due yet: no API calls
    forced = run_literature(lit_db, ["PUBMED"], trigger="TEST", actor="test", today=TODAY, force=True)
    assert forced[0]["stats"]["new"] == 0


def test_doi_links_existing_signal_instead_of_importing(lit_db):
    from app.connectors.literature_service import run_literature
    from app.services.pipeline import ingest_signal

    sig, _ = ingest_signal(lit_db, {"source": "LITERATURE", "title": "Stem fracture Gelvaro Pro (journal)",
                                    "narrative": "Case report, doi:10.0000/jfacr.2026.1123", "country": "IE",
                                    "device": {"trade_name": "Gelvaro Pro"}}, actor="dr.mueller", actor_role="MedicalReviewer")
    lit_db.commit()
    run_literature(lit_db, ["PUBMED"], trigger="TEST", actor="test", today=TODAY, force=True)
    hit = _hits(lit_db)["PMID:99000001"]
    assert hit.status == "DUPLICATE" and str(sig.signal_id) in hit.linked_signal_ids and hit.signal_id is None


def test_decisions_are_ledgered(lit_db):
    from app.connectors import literature_service as ls
    from app.models import AuditEvent

    ls.run_literature(lit_db, trigger="TEST", actor="test", today=TODAY, force=True)
    h = _hits(lit_db)
    with pytest.raises(ValueError):
        ls.decide(lit_db, h["PMID:99000005"], action="DISCARD", reason="", actor="dr.mueller", actor_role="MedicalReviewer")
    ls.decide(lit_db, h["PMID:99000005"], action="IMPORT", reason="Eigenes Produkt, Revisionsfall in Tabelle 2",
              actor="dr.mueller", actor_role="MedicalReviewer")
    ls.decide(lit_db, h["PMID:99000002"], action="DISCARD", reason="Modularer Konus, nicht übertragbar", actor="dr.mueller",
              actor_role="MedicalReviewer")
    lit_db.commit()
    assert h["PMID:99000005"].signal_id and h["PMID:99000002"].status == "DISCARDED"
    ev = lit_db.scalars(select(AuditEvent).where(AuditEvent.event_type == "LITERATURE_HIT_DECIDED")).all()
    assert len(ev) == 2 and all(e.justification for e in ev)


def test_literature_api_status_profiles_live_search(client, monkeypatch, tmp_path):
    from app import database
    from app.connectors.literature_service import run_literature

    cf.use_fixtures(monkeypatch, tmp_path)
    with database.session_scope() as db:
        run_literature(db, trigger="TEST", actor="test", today=TODAY, force=True)
    st = client.get("/api/literature/status", headers=as_user("dr.mueller")).json()
    assert {s["source"] for s in st["sources"]} == {"PUBMED", "EUROPEPMC", "CROSSREF", "CTGOV", "OPENFDA"}
    assert all(s["lastRun"]["status"] == "OK" and s["nextDueAt"] for s in st["sources"])
    hits = client.get("/api/literature/hits", headers=as_user("dr.mueller")).json()
    assert hits and all(x["status"] != "FILTERED" for x in hits)
    one = next(x for x in hits if x["pmid"] == "99000001")
    doc = client.get(f"/api/literature/hits/{one['hitId']}/document", headers=as_user("dr.mueller"))
    assert doc.status_code == 200 and b"Gelvaro" in doc.content

    profs = client.get("/api/literature/profiles", headers=as_user("dr.mueller")).json()["profiles"]
    hip = next(p for p in profs if p["deviceFamily"] == "Hip")
    upd = {"hazardTerms": hip["hazardTerms"] + ["trunnionosis"], "changeNote": "Risikoakte Rev. 7"}
    assert client.put(f"/api/literature/profiles/{hip['profileKey']}", json=upd, headers=as_user("dr.mueller")).status_code == 403
    r = client.put(f"/api/literature/profiles/{hip['profileKey']}", json=upd, headers=as_user("admin"))
    assert r.status_code == 200 and r.json()["version"] == hip["version"] + 1
    assert len(client.get(f"/api/literature/profiles/{hip['profileKey']}/versions", headers=as_user("admin")).json()) == 2

    live = client.post("/api/literature/live-search", json={"query": "Gelvaro Pro stem fracture", "sources": ["PUBMED"]},
                       headers=as_user("dr.mueller"))
    assert live.status_code == 200
    body = live.json()
    assert body["hits"] and body["hits"][0]["classification"] == "CASE_REPORT_OWN_DEVICE"
    case_id = client.get("/api/cases", headers=as_user("dr.mueller")).json()[0]["id"]
    lk = client.post(f"/api/literature/hits/{body['hits'][0]['hitId']}/link-case", json={"caseId": case_id},
                     headers=as_user("dr.mueller"))
    assert lk.status_code == 200 and case_id in lk.json()["linkedCaseIds"]
    assert client.post("/api/literature/search-now", json={}, headers=as_user("dr.mueller")).status_code == 403


def test_mock_screening_needs_more_than_placeholder_word_of_manufacturer():
    from app.connectors.literature_screening import mock_classify

    profile = {"trade_names": ["TestStent"], "manufacturer": "Example Implants Ltd", "device_terms": ["stent"],
               "hazard_terms": ["thrombosis"]}
    generic = {"hit_id": "h1", "title": "Stent thrombosis after coronary stenting: a case report",
               "abstract": "For example, antiplatelet therapy had been interrupted before the event."}
    named = {"hit_id": "h2", "title": "Stent thrombosis: a case report",
             "abstract": "The stent was supplied by Example Implants Ltd."}
    assert mock_classify(profile, generic, lang="en")["own_device_mentioned"] is False
    assert mock_classify(profile, named, lang="en")["own_device_mentioned"] is True


# --------------------------------------------------------------------------- audit chain lock (SQL Server applock)
def _lock_probe(db, monkeypatch) -> dict:
    """Records the slow external calls of a literature run (HTTP search/full text, raw storage, screening LLM, agents)
    and flags those made while ``db`` holds the audit chain lock, i.e. after an audit event in a database transaction
    that has not ended yet (``audit._chain_guard``: transaction-owned applock on SQL Server)."""
    from sqlalchemy import event

    from app import audit
    from app.connectors import http
    from app.connectors import literature_service as ls
    from app.services import pipeline

    probe = {"held": False, "calls": [], "violations": []}

    def wrap(fn, kind):
        def wrapped(*a, **kw):
            probe["calls"].append(kind)
            if probe["held"]:
                probe["violations"].append(kind)
            return fn(*a, **kw)
        return wrapped

    real_record, real_get_screener = audit.record, ls.get_screener

    def record(session, *a, **kw):
        ev = real_record(session, *a, **kw)
        probe["held"] = probe["held"] or session is db
        return ev

    def get_screener():
        sc = real_get_screener()
        sc.screen = wrap(sc.screen, "screen")
        return sc

    def transaction_end(_session, transaction):
        if transaction.parent is None:  # COMMIT/ROLLBACK of the database transaction, not a savepoint
            probe["held"] = False

    monkeypatch.setattr(audit, "record", record)
    monkeypatch.setattr(ls, "get_screener", get_screener)
    monkeypatch.setattr(ls, "store_raw", wrap(ls.store_raw, "store"))
    monkeypatch.setattr(pipeline, "agent_span", wrap(pipeline.agent_span, "agent"))
    http.set_transport(httpx.MockTransport(wrap(db.router.handler, "http")))
    event.listen(db, "after_transaction_end", transaction_end)
    return probe


def test_run_never_holds_audit_lock_across_external_calls(lit_db, monkeypatch):
    """literature-watch must not keep the audit chain lock over search, full-text, storage or LLM time: on SQL Server
    every other audit writer would wait for the whole run (applock timeout 60 s)."""
    from app.connectors.literature_service import run_literature

    probe = _lock_probe(lit_db, monkeypatch)
    res = run_literature(lit_db, trigger="TEST", actor="test", today=TODAY, force=True)
    assert {r["status"] for r in res} == {"OK"} and _hits(lit_db)["PMID:99000001"].status == "IMPORTED"
    assert {"http", "store", "screen", "agent"} <= set(probe["calls"])  # import runs the agent pipeline
    assert probe["violations"] == []


def test_live_search_never_holds_audit_lock_across_external_calls(lit_db, monkeypatch):
    from app.connectors import literature_service as ls

    probe = _lock_probe(lit_db, monkeypatch)
    res = ls.live_search(lit_db, query="Gelvaro Pro stem fracture", sources=["PUBMED"], actor="dr.mueller",
                         actor_role="MedicalReviewer")
    assert res["hits"] and {"http", "screen"} <= set(probe["calls"])
    assert probe["violations"] == []


def test_overlapping_run_is_skipped(lit_db):
    from app.connectors.literature_service import run_literature
    from app.connectors.models import ConnectorRun

    running = ConnectorRun(kind="LITERATURE", source="PUBMED", trigger="SCHEDULE", started_by="literature-watch", stats={})
    lit_db.add(running)
    lit_db.commit()
    res = run_literature(lit_db, ["PUBMED"], trigger="TEST", actor="test", today=TODAY, force=True)
    assert (res[0]["status"], res[0]["error"]) == ("SKIPPED", "previous run still active") and not lit_db.router.calls
    running.started_at = datetime.now(timezone.utc) - timedelta(hours=2)  # killed by the job timeout: no longer blocks
    lit_db.commit()
    assert run_literature(lit_db, ["PUBMED"], trigger="TEST", actor="test", today=TODAY, force=True)[0]["status"] == "OK"


def test_parallel_audit_writer_not_blocked_during_screening(lit_db, monkeypatch):
    """SQL Server (TEST_DATABASE_URL): while the run waits for the screening LLM, another session (API request,
    deadline-watch) appends to the audit chain at once instead of waiting for the run's transaction."""
    from app import audit, database
    from app.connectors import literature_service as ls

    if lit_db.get_bind().dialect.name != "mssql":
        pytest.skip("transaction-owned applock only on SQL Server (TEST_DATABASE_URL)")
    screening, release, failed = threading.Event(), threading.Event(), []
    real_get_screener = ls.get_screener

    def get_screener():
        sc = real_get_screener()
        real_screen = sc.screen

        def slow_screen(*a, **kw):  # stands in for minutes of LLM time
            screening.set()
            release.wait(15)
            return real_screen(*a, **kw)

        sc.screen = slow_screen
        return sc

    def run():
        try:
            ls.run_literature(lit_db, ["PUBMED"], trigger="TEST", actor="test", today=TODAY, force=True)
        except Exception as exc:  # noqa: BLE001
            failed.append(exc)
        finally:
            screening.set()

    monkeypatch.setattr(ls, "get_screener", get_screener)
    worker = threading.Thread(target=run)
    worker.start()
    try:
        assert screening.wait(60)
        other = database.session_factory()()
        try:
            t0 = time.monotonic()
            audit.record(other, "TEST_PARALLEL_WRITER", "test", uuid.uuid4())
            other.commit()
            waited = time.monotonic() - t0
        finally:
            other.close()
    finally:
        release.set()
        worker.join(120)
    assert not failed and waited < 5
