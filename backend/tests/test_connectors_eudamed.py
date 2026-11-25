"""EUDAMED master-data sync via the official public data API (recorded fixtures): deltas, PII stripping, review decisions."""
from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import select

import connector_fixtures as cf
from conftest import as_user

TODAY = date(2026, 11, 20)


@pytest.fixture()
def md_db(db, monkeypatch, tmp_path):
    from app.connectors.models import ensure_tables

    ensure_tables()
    db.router = cf.use_fixtures(monkeypatch, tmp_path)
    return db


def _deltas(db):
    from app.connectors.models import MasterdataDelta

    return {(d.entity, d.local_key, d.field): d for d in db.scalars(select(MasterdataDelta))}


def test_sync_detects_deltas_without_overwriting(md_db):
    from app.connectors.eudamed import run_masterdata
    from app.models import DeviceMaster

    res = run_masterdata(md_db, trigger="TEST", actor="test", today=TODAY)
    assert res["status"] in ("OK", "PARTIAL") and res["stats"]["deltas_new"] == 8
    d = _deltas(md_db)
    assert d[("DEVICE", "05391234500024", "trade_name")].remote_value == "Jelmoran DES 3.0"
    assert d[("DEVICE", "05391234500048", "risk_class")].severity == "CRITICAL"
    assert d[("CERTIFICATE", "NB9901-MDD-2019-0042", "art120_validity")].rule == "ART120_CERT_EXPIRED"
    assert ("DEVICE", "05391234500086", "existence") in d
    # no silent overwrite
    assert md_db.scalar(select(DeviceMaster).where(DeviceMaster.udi_di == "05391234500024")).trade_name == "Jelmoran DES"
    # PII from the actor record never stored
    blob = repr([x.remote_snapshot for x in d.values()]).lower()
    assert "@" not in blob and "prrc" not in blob
    # unknown query parameters are not sent (API answers 400)
    assert all("api-version=v1.0" in u for u in md_db.router.calls if "datalake" in u and "robots" not in u)


def test_accept_applies_and_rerun_is_idempotent(md_db):
    from app.connectors import eudamed
    from app.models import AuditEvent, DeviceMaster

    eudamed.run_masterdata(md_db, trigger="TEST", actor="test", today=TODAY)
    delta = _deltas(md_db)[("DEVICE", "05391234500024", "trade_name")]
    eudamed.decide(md_db, delta, accept=True, comment="EUDAMED führend", actor="s.schmidt", actor_role="RAReviewer")
    md_db.commit()
    assert md_db.scalar(select(DeviceMaster).where(DeviceMaster.udi_di == "05391234500024")).trade_name == "Jelmoran DES 3.0"
    assert md_db.scalar(select(AuditEvent).where(AuditEvent.event_type == "MASTERDATA_DELTA_ACCEPTED")).justification
    with pytest.raises(ValueError):
        eudamed.decide(md_db, delta, accept=False, comment="x", actor="s.schmidt", actor_role="RAReviewer")
    res = eudamed.run_masterdata(md_db, trigger="TEST", actor="test", today=TODAY)
    assert res["stats"]["deltas_new"] == 0  # same fingerprints; the accepted trade-name delta no longer detected


def test_delta_api_requires_reason_for_reject(client, monkeypatch, tmp_path):
    from app import database
    from app.connectors.eudamed import run_masterdata

    cf.use_fixtures(monkeypatch, tmp_path)
    with database.session_scope() as db:
        run_masterdata(db, trigger="TEST", actor="test", today=TODAY)
    data = client.get("/api/masterdata/eudamed/deltas", headers=as_user("dr.mueller")).json()
    assert data["lastRun"]["status"] in ("OK", "PARTIAL") and data["deltas"][0]["severity"] == "CRITICAL"
    did = data["deltas"][0]["deltaId"]
    assert client.post(f"/api/masterdata/eudamed/deltas/{did}/decide", json={"accept": False},
                       headers=as_user("s.schmidt")).status_code == 422
    r = client.post(f"/api/masterdata/eudamed/deltas/{did}/decide", json={"accept": False, "comment": "lokal korrekt, EUDAMED-Korrektur beantragt"},
                    headers=as_user("s.schmidt"))
    assert r.status_code == 200 and r.json()["status"] == "REJECTED"
    assert client.post("/api/masterdata/eudamed/sync", headers=as_user("s.schmidt")).status_code == 403
