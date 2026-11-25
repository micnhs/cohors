"""API contract smoke tests (frontend contract: list endpoints, periodic reports, master data, upload, deadline watch)."""
from __future__ import annotations

from datetime import date, timedelta

from conftest import as_user


def test_health_and_me(client):
    assert client.get("/api/health").json()["status"] == "ok"
    me = client.get("/api/me", headers=as_user("j.keller")).json()
    assert me["id"] == "j.keller" and {"RAReviewer", "PRRC"} <= set(me["roles"])
    assert client.get("/api/me", headers=as_user("unknown.user")).status_code in (401, 403)


def test_read_endpoints(client):
    h = as_user("k.becker")
    for path in ("/api/signals", "/api/cases", "/api/deadlines", "/api/alerts", "/api/master/actors", "/api/master/devices",
                 "/api/master/certificates", "/api/reports/trend", "/api/reports/psr", "/api/reports/psur"):
        r = client.get(path, headers=h)
        assert r.status_code == 200, (path, r.text)
        assert isinstance(r.json(), list), path
    actors = client.get("/api/master/actors", headers=h).json()
    assert any(a.get("name") == "Example Cardio-Ortho Ltd" for a in actors), actors
    certs = {c["certificateNumber"]: c for c in client.get("/api/master/certificates", headers=h).json()}
    assert "NB9901-MDD-2019-0042" in certs
    kpis = client.get("/api/dashboard/kpis", headers=h).json()
    assert {"openCasesTotal", "deadlinesAtRisk", "overrideRatePct", "signalsLast30Days"} <= kpis.keys()


def test_upload_doctor_letter(client):
    letter = ("Arztbrief – Kardiologie\nDiagnose: Prothesendysfunktion nach TAVI (AortaValve TX, UDI-DI 05391234500017, "
              "Lot AVTX-2025-031).\nVerlauf: Patientin verstorben am 2026-11-16 nach akuter Klappenthrombose.\n").encode()
    r = client.post("/api/signals/upload", headers=as_user("dr.mueller"),
                    files={"file": ("arztbrief.txt", letter, "text/plain")},
                    data={"source_type": "HOSPITAL", "jurisdiction": "IE", "awareness_date": "2026-11-18"})
    assert r.status_code == 201, r.text
    assert r.json()["caseId"]


def test_case_filters(client):
    h = as_user("dr.mueller")
    assert client.get("/api/cases", params={"status": "MEDICAL_REVIEW"}, headers=h).status_code == 200
    assert client.get("/api/cases", params={"device_family": "HEART_VALVE", "criticality": "SPHT",
                                            "deadline_within_days": 30, "q": "TAVI"}, headers=h).status_code == 200


def test_validation_422(client):
    r = client.post("/api/cases/00000000-0000-0000-0000-000000000000/medical-review", json={"action": "BOGUS"},
                    headers=as_user("dr.mueller"))
    assert r.status_code == 422


def test_periodic_reports(client):
    h = as_user("s.schmidt")
    today = date.today()
    body = {"deviceFamily": "HIP", "periodFrom": str(today - timedelta(days=365)), "periodTo": str(today)}
    r = client.post("/api/reports/trend", json=body, headers=h)
    assert r.status_code == 201, r.text
    assert r.json()["deviceFamily"]
    r = client.post("/api/reports/psur", json=body, headers=h)
    assert r.status_code == 201, r.text
    assert client.post("/api/reports/psur", json=body, headers=as_user("dr.mueller")).status_code == 403
    assert len(client.get("/api/reports/psur", headers=h).json()) == 1


def test_master_sync(client):
    r = client.post("/api/master/sync", json={"entity": "ACTOR"}, headers=as_user("s.schmidt"))
    assert r.status_code == 200, r.text
    assert r.json()["pulled"] >= 1


def test_deadline_watch_job(db):
    from datetime import datetime, timezone

    from app.jobs.deadline_watch import run_once
    from app.models import Deadline
    from app.services import pipeline

    sig, case = pipeline.ingest_signal(db, {"source": "HOSPITAL", "jurisdiction": "IE", "title": "Tod nach Implantation",
                                            "narrative": "Patient died after AortaValve TX valve migration.",
                                            "device": {"trade_name": "AortaValve TX", "udi_di": "05391234500017"},
                                            "awareness_date": datetime(2026, 11, 1, 9, tzinfo=timezone.utc)})
    db.flush()
    assert case is not None
    dl = db.query(Deadline).filter(Deadline.case_id == case.case_id).first()
    assert dl is not None
    alerts = run_once(db, now=dl.start_date + (dl.due_at - dl.start_date) * 0.8)
    assert alerts and alerts[0].escalation_level == 75
    assert run_once(db, now=dl.start_date + (dl.due_at - dl.start_date) * 0.8) == []  # idempotent per level
