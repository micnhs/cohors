"""Internationalisation (en/de): user language preference, system language settings, localized errors, PDF language."""
from __future__ import annotations

from conftest import as_user
from test_review_features import MED, RA, PRRC, AUD, _audit, _inject

ADMIN = as_user("admin")


def test_user_language_preference_roundtrip(client):
    r = client.get("/api/me/preferences", headers=MED)
    assert r.status_code == 200 and r.json()["defaultLanguage"] == "en" and set(r.json()["languages"]) == {"en", "de"}
    r = client.put("/api/me/preferences", json={"language": "de-DE"}, headers=MED)
    assert r.status_code == 200 and r.json()["language"] == "de"
    assert client.get("/api/me/preferences", headers=MED).json()["language"] == "de"
    r = client.put("/api/me/preferences", json={"language": "fr"}, headers=MED, )
    assert r.status_code == 422 and r.json()["code"] == "UNSUPPORTED_LANGUAGE"


def test_language_settings_admin_only_and_audited(client):
    r = client.put("/api/settings/language", json={"reportLanguage": "de"}, headers=MED)
    assert r.status_code == 403
    r = client.put("/api/settings/language", json={"reportLanguage": "de"}, headers=ADMIN)
    assert r.status_code == 200 and r.json()["reportLanguage"] == "de"
    r = client.put("/api/settings/language", json={"reportLanguage": "en"}, headers=ADMIN)
    assert client.get("/api/settings/language", headers=MED).json()["reportLanguage"] == "en"


def test_errors_have_stable_code_and_localized_message(client):
    _, case = _inject(client, externalRef="I18N-ERR")
    url = f"/api/cases/{case['id']}/medical-review"
    body = {"action": "ACCEPT", "justification": "x"}  # auditor may not decide -> role error
    en = client.post(url, json=body, headers={**AUD, "Accept-Language": "en-GB,en;q=0.9"}).json()
    de = client.post(url, json=body, headers={**AUD, "Accept-Language": "de-DE,de;q=0.9,en;q=0.5"}).json()
    assert en["code"] == de["code"] and en["code"] not in (None, "")
    assert en["lang"] == "en" and de["lang"] == "de" and en["message"] != de["message"]
    assert en["detailEn"] == de["detailEn"] and de["message"] == de["detailDe"]
    # language-neutral detail stays unchanged for existing clients
    assert en["detail"] == de["detail"]
    # ?lang= wins over Accept-Language
    q = client.post(url + "?lang=de", json=body, headers={**AUD, "Accept-Language": "en"}).json()
    assert q["lang"] == "de"


def test_report_pdf_language_default_and_override(client):
    _, case = _inject(client, externalRef="I18N-PDF")
    cid = case["id"]
    r = client.post(f"/api/cases/{cid}/medical-review", json={"action": "ACCEPT", "justification": "ok"}, headers=MED)
    assert r.status_code == 200, r.text
    r = client.post(f"/api/cases/{cid}/ra-review", json={"decision": "REPORTABLE", "reportType": "MIR_INITIAL",
                                                         "jurisdictions": ["IE"], "channels": ["HPRA"], "justification": "Art. 87"},
                    headers=RA)
    assert r.status_code == 200, r.text
    rid = r.json()["reports"][0]["id"]
    assert client.get(f"/api/cases/{cid}/reports/{rid}/pdf", headers=AUD).status_code == 200
    assert client.get(f"/api/cases/{cid}/reports/{rid}/pdf?lang=de", headers=AUD).status_code == 200
    assert client.get(f"/api/cases/{cid}/reports/{rid}/pdf?lang=xx", headers=AUD).status_code == 422
    langs = [e["payload"]["language"] for e in _audit(client, cid) if e["eventType"] == "REPORT_PDF_DOWNLOADED"]
    assert langs[-2:] == ["en", "de"]  # MIR (EUDAMED) defaults to English


def test_pdf_renderer_localizes_frame_texts():
    from datetime import datetime, timezone
    from types import SimpleNamespace

    from app.reporting.pdf import render_report_pdf

    rep = SimpleNamespace(report_type="PSUR", report_id="0000", version=1, status="DRAFT", title="t", approved_at=None,
                          jurisdiction="EU", channel="EUDAMED", period_start=None, period_end=None, device_family=None,
                          payload={"psur": {"benefitRiskConclusion": "x"}}, created_by="a", updated_by=None,
                          created_at=datetime.now(timezone.utc), updated_at=None, approved_by=None)

    def text(pdf: bytes) -> str:
        import io

        from pypdf import PdfReader

        return " ".join(pg.extract_text() or "" for pg in PdfReader(io.BytesIO(pdf)).pages)

    en, de = text(render_report_pdf(rep, lang="en")), text(render_report_pdf(rep, lang="de"))
    assert "Benefit-risk conclusion" in en and "Approvals" in en and "Freigaben" not in en
    assert "Nutzen-Risiko" in de and "Freigaben" in de

def test_process_steps_have_english_labels(client):
    _, case = _inject(client, externalRef="I18N-STEPS")
    steps = client.get(f"/api/cases/{case['id']}", headers=MED).json()["processSteps"]
    by = {s["key"]: s for s in steps}
    assert by["SIGNAL_RECEIVED"]["label"] == "Signal eingegangen" and by["SIGNAL_RECEIVED"]["labelEn"] == "Signal received"
    assert all(s["labelEn"] and s["labelEn"] != s["label"] or s["key"] in ("MEDICAL_REVIEW", "RA_REVIEW") for s in steps)
    assert all("Tage" not in (s["detailEn"] or "") and "Methode" not in (s["detailEn"] or "") for s in steps)


def test_deadline_watch_alerts_are_localized(client, db):
    from datetime import timedelta

    from app.jobs.deadline_watch import run_once
    from app.models import Deadline

    _inject(client, externalRef="I18N-DW")
    latest = max(dl.due_at for dl in db.query(Deadline).all() if dl.due_at)
    run_once(db, now=latest + timedelta(days=1))
    db.commit()
    en = client.get("/api/alerts", headers={**MED, "Accept-Language": "en"}).json()
    de = client.get("/api/alerts", headers={**MED, "Accept-Language": "de"}).json()
    assert en and de
    a_en, a_de = en[0], de[0]
    assert a_en["messageCode"] in ("DEADLINE_OVERDUE", "DEADLINE_ESCALATION") and a_en["messageCode"] == a_de["messageCode"]
    assert a_en["lang"] == "en" and a_de["lang"] == "de" and a_en["message"] != a_de["message"]
    assert "Frist" not in a_en["message"] and a_en["messageParams"]["caseRef"]
    assert a_de["message"] == a_de["messageDe"]


def test_alerts_of_closed_deadlines_leave_the_active_banner(client, db):
    """PMS-2026-00003: an OVERDUE alert must not stay active after the deadline was met (late) by an acknowledged submission."""
    from datetime import timedelta

    from app.jobs.deadline_watch import run_once
    from app.models import Case, Deadline
    from app.services.deadlines import mark_met

    _, case = _inject(client, externalRef="DW-CLOSED")
    dls = [d for d in db.query(Deadline).all() if str(d.case_id) == case["id"] and d.status == "OPEN"]
    run_once(db, now=max(d.due_at for d in dls) + timedelta(days=1))
    db.commit()
    active = [a for a in client.get("/api/alerts", headers=MED).json() if a["caseId"] == case["id"]]
    assert active and all(a["deadlineStatus"] == "OPEN" for a in active)
    mark_met(db, db.get(Case, dls[0].case_id), None)
    db.commit()
    open_ids = {str(d.deadline_id) for d in db.query(Deadline).all() if str(d.case_id) == case["id"] and d.status == "OPEN"}
    after = [a for a in client.get("/api/alerts", headers=MED).json() if a["caseId"] == case["id"]]
    assert all(a["deadlineId"] in open_ids for a in after)
    hist = [a for a in client.get("/api/alerts?include_resolved=true", headers=MED).json() if a["caseId"] == case["id"]]
    assert any(a["deadlineStatus"] in ("MET", "MISSED") for a in hist)


def test_case_title_comes_from_content_not_file_name(client):
    from app.services.pipeline import looks_like_filename

    assert looks_like_filename("0-QS-Pruefbericht_Gelvaro_Pro_Lot_GLVR-2025-015_v2.pdf")
    assert looks_like_filename("EVAL-r7 04_Literatur_Fallbericht_SpinaDisc_Migration_EN")
    assert not looks_like_filename("Schaftbruch Gelvaro Pro – Revision")
    text = ("QS-Prüfbericht\n\nGelvaro Pro Lot GLVR-2025-015: Ermüdungsbruch im Dauerschwingversuch nach 4,1 Mio. Zyklen. "
            "Prüfling 3 von 6 versagte unterhalb der Spezifikation.\n")
    r = client.post("/api/signals/upload", headers=MED, data={"sourceType": "QUALITY_TEST", "jurisdiction": "EU"},
                    files={"file": ("0-QS-Pruefbericht_Gelvaro_Pro_Lot_GLVR-2025-015.txt", text.encode(), "text/plain")})
    assert r.status_code == 201, r.text
    sig = r.json()
    case = client.get(f"/api/cases/{sig['caseId']}", headers=MED).json()
    assert "_" not in case["title"] and not case["title"].endswith(".txt")
    assert "Ermüdungsbruch" in case["title"]
    assert client.get(f"/api/signals/{sig['id']}", headers=MED).json()["title"].endswith(".txt")  # file name stays on the signal


def test_server_texts_translate_known_german_messages():
    from app.server_texts import localize, to_english

    assert localize("Ein FSN-Abruf läuft bereits", "en") != "Ein FSN-Abruf läuft bereits"
    assert localize("Ein FSN-Abruf läuft bereits", "de") == "Ein FSN-Abruf läuft bereits"
    assert to_english("kein EUDAMED-Datensatz") != "kein EUDAMED-Datensatz"
    assert localize(None, "en") is None


def test_learning_loop_errors_are_localized(client):
    from app.server_texts import to_english

    _, case = _inject(client, externalRef="I18N-LL")
    url = f"/api/learning/cases/{case['id']}/precedent"
    en = client.post(url, json={"justification": "x"}, headers={**MED, "Accept-Language": "en"}).json()
    de = client.post(url, json={"justification": "x"}, headers={**MED, "Accept-Language": "de"}).json()
    assert en["lang"] == "en" and en["message"].startswith("Only closed cases")
    assert de["lang"] == "de" and de["message"].startswith("Nur abgeschlossene")
    assert to_english("Begründung erforderlich.") == "Justification required."
    assert to_english("Evaluation-Gate muss vor dem Release bestanden sein (letzter Lauf: FAILED).") \
        == "The evaluation gate must be passed before release (last run: FAILED)."


def test_master_data_precheck_error_lists_the_findings_in_the_request_language(client, db):
    from sqlalchemy import select

    from app.models import Actor, DeviceMaster
    from app.reporting import MANUFACTURER_SRN
    from app.server_texts import to_english

    _, case = _inject(client, externalRef="I18N-PRECHECK")
    cid = case["id"]
    r = client.post(f"/api/cases/{cid}/medical-review", json={"action": "ACCEPT", "justification": "ok"}, headers=MED)
    assert r.status_code == 200, r.text
    r = client.post(f"/api/cases/{cid}/ra-review", json={"decision": "REPORTABLE", "reportType": "MIR_INITIAL",
                                                         "jurisdictions": ["IE"], "channels": ["HPRA"], "justification": "Art. 87"},
                    headers=RA)
    assert r.status_code == 200, r.text
    rid = r.json()["reports"][0]["id"]
    r = client.post(f"/api/cases/{cid}/reports/{rid}/approve", json={}, headers=PRRC)
    assert r.status_code == 200, r.text
    db.scalar(select(Actor).where(Actor.srn == MANUFACTURER_SRN)).status = "SUSPENDED"
    db.scalar(select(DeviceMaster).where(DeviceMaster.udi_di == "05391234500017")).registered_in_eudamed = False
    db.commit()

    url = f"/api/cases/{cid}/reports/{rid}/submit"
    en = client.post(url, json={}, headers={**RA, "Accept-Language": "en"})
    de = client.post(url, json={}, headers={**RA, "Accept-Language": "de"})
    assert en.status_code == de.status_code == 422, en.text
    en, de = en.json(), de.json()
    assert en["code"] == de["code"] == "MASTER_DATA_PRECHECK_FAILED" and en["detail"] == de["detail"]
    assert en["lang"] == "en" and en["message"] == en["detailEn"]
    assert en["detailEn"].startswith(f"Master-data pre-check failed: Manufacturer {MANUFACTURER_SRN} status SUSPENDED; "
                                     "AortaValve TX: not registered in EUDAMED")
    assert not any(w in en["detail"] for w in ("Hersteller", "nicht", "registriert", "Zertifikat"))
    assert de["lang"] == "de" and de["message"] == de["detailDe"]
    assert de["detailDe"].startswith(f"Stammdaten-Vorprüfung fehlgeschlagen: Hersteller {MANUFACTURER_SRN} Status SUSPENDED; "
                                     "AortaValve TX: nicht in EUDAMED registriert")
    assert to_english(f"Hersteller {MANUFACTURER_SRN} aktiv") == f"Manufacturer {MANUFACTURER_SRN} active"
    assert to_english("Hersteller-SRN XX-MF-000000001 unbekannt") == "Manufacturer SRN XX-MF-000000001 unknown"
    assert to_english("Produkt noch nicht identifiziert – freigegebene unvollständige Meldung (Art. 87(6) MDR); UDI-DI- und "
                      "Registrierungsprüfung mit der Folge- bzw. Abschlussmeldung").startswith("Device not yet identified")
