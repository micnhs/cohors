"""FSN connector: adapters (MHRA/BfArM/HPRA/ANSM) against recorded fixtures, matching, dedup, cursor, API."""
from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import select

import connector_fixtures as cf
from conftest import as_user

TODAY = date(2026, 11, 20)


@pytest.fixture()
def fsn_db(db, monkeypatch, tmp_path):
    from app.connectors.models import ensure_tables

    ensure_tables()
    router = cf.use_fixtures(monkeypatch, tmp_path)
    db.router = router
    return db


def _run(db):
    from app.connectors.fsn_service import run_fsn

    return {r["authority"]: r for r in run_fsn(db, trigger="TEST", actor="test", today=TODAY)}


def _notice(db, authority, ref_part):
    from app.connectors.models import FsnNotice

    return next(n for n in db.scalars(select(FsnNotice).where(FsnNotice.authority == authority)) if ref_part in n.authority_ref)


def test_all_authorities_fetch_and_classify(fsn_db):
    from app.connectors.models import FsnNotice
    from app.models import AuditEvent, Signal

    res = _run(fsn_db)
    assert {k: v["status"] for k, v in res.items()} == {"MHRA": "OK", "BFARM": "OK", "HPRA": "OK", "ANSM": "OK"}
    assert all(not u.startswith("https://mhra-gov.filecamp.com") for u in fsn_db.router.calls)  # robots: link only

    own = _notice(fsn_db, "HPRA", "dunvoral")
    assert (own.match_class, own.status, own.action_type) == ("OWN_PRODUCT", "FORWARDED", "SOFTWARE_UPDATE")
    assert own.lots == ["DVL-2504-012", "DVL-2505-033"] and own.udi_dis == ["05391234500062"]
    assert own.implanted_devices_affected is True and own.response_deadline == date(2026, 11, 19)
    sig = fsn_db.get(Signal, own.signal_id)
    assert sig.source == "AUTHORITY" and sig.external_ref.startswith("FSN:HPRA:")

    bfarm = _notice(fsn_db, "BFARM", "99904")
    assert (bfarm.match_class, bfarm.status, bfarm.review_category) == ("COMPETITOR_SIMILAR", "TRANSFER_REVIEW", "NOT_AN_INCIDENT")
    assert bfarm.content_type == "application/pdf" and bfarm.raw_document_ref
    assert "9520001BSTENTR6" in bfarm.udi_dis

    vanta = _notice(fsn_db, "MHRA", "2023/006/006/601/048")
    assert vanta.match_class == "COMPETITOR_SIMILAR" and vanta.device_family == "ICD"

    irrelevant = fsn_db.scalars(select(FsnNotice).where(FsnNotice.match_class == "IRRELEVANT")).all()
    assert irrelevant and all(n.status == "FILTERED" for n in irrelevant)
    logged = {a.object_id for a in fsn_db.scalars(select(AuditEvent).where(AuditEvent.event_type == "FSN_NOTICE_RECEIVED"))}
    assert {str(n.fsn_id) for n in irrelevant} <= logged  # filtered but logged
    runs = fsn_db.scalars(select(AuditEvent).where(AuditEvent.event_type == "FSN_FETCH_RUN")).all()
    assert len(runs) == 4


def test_cross_authority_duplicate_is_linked(fsn_db):
    _run(fsn_db)
    bfarm, hpra = _notice(fsn_db, "BFARM", "99904"), _notice(fsn_db, "HPRA", "beispielstent")
    assert hpra.status == "DUPLICATE" and hpra.duplicate_of_fsn_id == bfarm.fsn_id
    assert hpra.match_class == "COMPETITOR_SIMILAR" and hpra.match_details["inherited_from"] == str(bfarm.fsn_id)


def test_incremental_second_run_creates_nothing(fsn_db):
    from app.connectors.models import ConnectorCursor

    _run(fsn_db)
    assert fsn_db.get(ConnectorCursor, "FSN:MHRA").value
    again = _run(fsn_db)
    assert all(r["stats"]["new"] == 0 for r in again.values())


def test_placeholder_manufacturer_name_matches_on_all_tokens(db):
    from app.connectors.matching import OwnCatalogue
    from app.models import Actor

    db.add(Actor(srn="XX-MF-000000099", role="MF", name="Example Implants Ltd"))
    db.flush()
    cat = OwnCatalogue.load(db)
    assert cat.own_manufacturer("Example Tubing Inc.") is None
    assert cat.own_manufacturer("Example Implants UK Ltd") == ("Example Implants Ltd", "XX-MF-000000099")


def test_fsn_api_inbox_detail_document_review(client, monkeypatch, tmp_path):
    from app import database
    from app.connectors.fsn_service import run_fsn

    cf.use_fixtures(monkeypatch, tmp_path)
    with database.session_scope() as db:
        run_fsn(db, trigger="TEST", actor="test", today=TODAY)
    rows = client.get("/api/fsn", headers=as_user("dr.mueller")).json()
    assert rows and all(r["status"] != "FILTERED" for r in rows)
    assert len(client.get("/api/fsn?include_filtered=true", headers=as_user("dr.mueller")).json()) > len(rows)
    bfarm = next(r for r in rows if r["authority"] == "BFARM")
    detail = client.get(f"/api/fsn/{bfarm['fsnId']}", headers=as_user("dr.mueller")).json()
    assert detail["duplicates"][0]["authority"] == "HPRA" and detail["audit"]
    doc = client.get(f"/api/fsn/{bfarm['fsnId']}/document", headers=as_user("dr.mueller"))
    assert doc.status_code == 200 and doc.content.startswith(b"%PDF") and "sandbox" in doc.headers["content-security-policy"]

    body = {"outcome": "NOT_TRANSFERABLE", "comment": "Anderes Design, keine eigenen Trachealstents"}
    assert client.post(f"/api/fsn/{bfarm['fsnId']}/review", json=body, headers=as_user("dr.mueller")).status_code == 403
    r = client.post(f"/api/fsn/{bfarm['fsnId']}/review", json=body, headers=as_user("s.schmidt"))
    assert r.status_code == 200 and r.json()["status"] == "REVIEWED"
    assert client.post("/api/fsn/fetch", json={}, headers=as_user("s.schmidt")).status_code == 403
    srcs = client.get("/api/fsn/sources", headers=as_user("dr.mueller")).json()
    assert {s["authority"] for s in srcs} == {"MHRA", "BFARM", "HPRA", "ANSM"} and all(s["lastRun"] for s in srcs)
