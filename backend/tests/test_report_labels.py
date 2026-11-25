"""Readable report labels: typed sections, dotted-path round-trip, localised enums, PDF without raw keys/JSON, label sync."""
from __future__ import annotations

import io
import json
import re
from pathlib import Path

from test_review_features import AUD, MED, RA, _inject

CAMEL = re.compile(r"\b[a-z]+[A-Z][A-Za-z]+\b")
SCREAMING = re.compile(r"\b[A-Z]{2,}(?:_[A-Z0-9]+)+\b")


def _mir(client, ref):
    _, case = _inject(client, externalRef=ref)
    cid = case["id"]
    assert client.post(f"/api/cases/{cid}/medical-review", json={"action": "ACCEPT", "justification": "ok"}, headers=MED).status_code == 200
    r = client.post(f"/api/cases/{cid}/ra-review", json={"decision": "REPORTABLE", "reportType": "MIR_INITIAL", "jurisdictions": ["IE"],
                                                         "channels": ["HPRA"], "justification": "Art. 87"}, headers=RA)
    assert r.status_code == 200, r.text
    return cid, r.json()["reports"][0]["id"]


def _fields(sections):
    return {f["key"]: f for s in sections for f in s["fields"]}


def test_sections_are_typed_localised_and_roundtrip(client):
    cid, rid = _mir(client, "LBL-1")
    en = client.get(f"/api/cases/{cid}/reports/{rid}", headers={**RA, "Accept-Language": "en"}).json()
    de = client.get(f"/api/cases/{cid}/reports/{rid}", headers={**RA, "Accept-Language": "de"}).json()
    f_en, f_de = _fields(en["sections"]), _fields(de["sections"])
    assert f_en["incident.awarenessDate"]["label"] == "Date of manufacturer awareness" and f_en["incident.awarenessDate"]["type"] == "date"
    assert f_en["reportId"]["readOnly"] is True
    assert "manufacturer.srn" in f_en and f_en["manufacturer.srn"]["label"] == "Single Registration Number (SRN)"
    # no raw identifiers as labels, no JSON dumps as values
    for f in f_en.values():
        assert not CAMEL.search(f["label"]) and not SCREAMING.search(f["label"]), f
        assert not str(f.get("value") or "").lstrip().startswith(("{", "[{")), f
    titles_en = [s["title"] for s in en["sections"]]
    assert not {"Vorkommnis", "Hersteller"} & set(titles_en) and "Vorkommnis" in [s["title"] for s in de["sections"]]
    # enum fields carry localised options while the stored value stays the code
    enums = [f for f in f_en.values() if f.get("type") in ("enum", "enumList")]
    assert enums and all(f["options"] for f in enums)
    codes = [o for f in enums for o in f["options"] if SCREAMING.fullmatch(o["value"])]
    assert codes and all(o["label"] != o["value"] for o in codes)
    assert f_en.keys() == f_de.keys()
    # dotted-path round-trip: edit a nested patient field
    secs = en["sections"]
    for s in secs:
        for f in s["fields"]:
            if f["key"] == "incident.patient.ageYears":
                f["value"] = "67"
    r = client.put(f"/api/cases/{cid}/reports/{rid}", json={"sections": secs, "justification": "age corrected"}, headers=RA)
    assert r.status_code == 200, r.text
    again = _fields(client.get(f"/api/cases/{cid}/reports/{rid}", headers=RA).json()["sections"])
    assert again["incident.patient.ageYears"]["value"] == "67"
    assert again["reportId"]["value"] == f_en["reportId"]["value"]


def test_pdf_has_readable_labels_and_names(client):
    from pypdf import PdfReader

    cid, rid = _mir(client, "LBL-PDF")
    pdf = client.get(f"/api/cases/{cid}/reports/{rid}/pdf?lang=en", headers=AUD).content
    text = " ".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(pdf)).pages)
    assert "Date of manufacturer awareness" in text
    for raw in ("awarenessDate", "imdrfCodes", "numberOfPatientsAffected", "reportingTimelineDays", "medicalTechnicalRationale", '{"'):
        assert raw not in text, raw


def test_frontend_label_resources_in_sync():
    from app.reporting.labels import frontend_resources

    root = Path(__file__).resolve().parents[2] / "frontend" / "src" / "i18n" / "locales"
    for lang in ("en", "de"):
        fe = json.loads((root / lang / "labels.json").read_text(encoding="utf-8"))
        for ns, block in frontend_resources(lang).items():
            assert fe.get(ns) == block, f"{lang}/{ns} out of sync - regenerate labels.json from labels.frontend_resources"


def test_user_directory_returns_names(client):
    d = client.get("/api/users/directory", headers=MED).json()
    assert d["dr.mueller"] and d["dr.mueller"] != "dr.mueller"
