#!/usr/bin/env python3
"""Generate the supplementary test cases TC-15 ... TC-26 (docs/implementation/test-cases.md).

Deterministic (fixed random seed, no network, standard library only). Reads the master data in ``samples/seed`` and
writes, next to this script:

* ``manifest.json``                    - catalogue of all test cases TC-01 ... TC-26 (existing S01-S14/PC1-PC4 + new)
* ``signals/TC-nn-*.json``             - new signals in the ``samples/inject.py`` format (``--testcases``)
* ``products/TC-nn.product.json``      - product data sheet per case, derived from the seed (product, model,
                                          Basic UDI-DI/UDI-DI, lot, certificate/NB, manufacturer SRN, exposure,
                                          technical documentation)
* ``documents/TC-nn_*.txt``            - follow-up documents used by ``run_testcases.py``

Identifiers (model, Basic UDI-DI, UDI-DI, lot, certificate) are copied verbatim from the seed, so a re-run after a
master-data rename picks up the new values. Display names (trade names) are mapped through ``DISPLAY_NAME``.
All content is fictional.

    python samples/testcases/generate_testcases.py
"""
from __future__ import annotations

import json
import random
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAMPLES = HERE.parent
SEED = SAMPLES / "seed"
TECH_DOCS = SAMPLES / "documents" / "technical-docs"
RANDOM_SEED = 20261124
RNG = random.Random(RANDOM_SEED)

# display names (current naming); keys are the seed trade names before the rename, identity after it
DISPLAY_NAME = {
    "Jelmoran DES": "Jelmoran DES",
    "Lorvinta": "Lorvinta",
    "Gelvaro Pro": "Gelvaro Pro",
    "Dunvoral ICD": "Dunvoral ICD",
    "Dunvoral ICD (MDD legacy)": "Dunvoral ICD (MDD legacy)",
}


def load(name: str):
    return json.loads((SEED / name).read_text(encoding="utf-8"))


DEVICES = {d["udi_di"]: d for d in load("devices.json")}
CERTS = {c["certificate_number"]: c for c in load("certificates.json")}
EXPOSURE = load("exposure_profile.json")
ACTORS = load("actors.json")
MANUFACTURER = next(a for a in ACTORS if a["role"] == "MF" and a["country"] == "IE" and a["status"] == "ACTIVE")
CATALOGUE = {c["imdrf_code"] for c in load("imdrf_codes.json")}

UDI = {"AVTX": "05391234500017", "DES": "05391234500024", "HIP": "05391234500031", "KNEE": "05391234500048",
       "DISC": "05391234500055", "ICD": "05391234500062"}


def name(udi: str) -> str:
    tn = DEVICES[udi]["trade_name"]
    return DISPLAY_NAME.get(tn, tn)


def lot(udi: str, idx: int) -> str:
    return DEVICES[udi]["lots"][idx]["lot_number"]


def age_sex(lo: int, hi: int) -> tuple[int, str]:
    return RNG.randint(lo, hi), RNG.choice("MF")


def person_de(age: int, sex: str) -> str:
    return f"{age}-jähriger Patient" if sex == "M" else f"{age}-jährige Patientin"


def tech_docs(udi: str, lot_number: str | None) -> list[str]:
    """Technical-documentation PDFs of the product (TD-*) and the batch record of the lot (LR-*), if present."""
    folder = None
    for lo in DEVICES[udi]["lots"]:
        hit = sorted(TECH_DOCS.glob(f"*/LR-{lo['lot_number']}_*.pdf"))
        if hit:
            folder = hit[0].parent
            break
    if folder is None:
        return []
    files = sorted(folder.glob("TD-*.pdf"))
    if lot_number:
        files += sorted(folder.glob(f"LR-{lot_number}_*.pdf"))
    return [p.relative_to(SAMPLES.parent).as_posix() for p in files]


def product_sheet(tc: str, udi: str | None, lot_number: str | None, note: str | None = None) -> dict:
    sheet: dict = {"testCase": tc, "fictional": True,
                   "manufacturer": {"name": MANUFACTURER["name"], "srn": MANUFACTURER["srn"]}}
    if udi is None:
        sheet["product"] = None
        sheet["note"] = note
        return sheet
    d = DEVICES[udi]
    cert = CERTS[d["certificate"]]
    valid_until = cert.get("valid_until") or (f"today + {cert['valid_until_days_from_today']} days"
                                              if cert.get("valid_until_days_from_today") is not None else None)
    lots = {lo["lot_number"]: lo for lo in d["lots"]}
    exp = EXPOSURE.get(d["trade_name"], {})
    sheet["product"] = {
        "tradeName": name(udi), "model": d["model"], "deviceFamily": d["device_family"],
        "basicUdiDi": d["basic_udi_di"], "udiDi": d["udi_di"], "emdnCode": d["emdn_code"],
        "legacyMddDevice": bool(d.get("legacy")), "quarterlyImplants": d.get("quarterly_implants"),
    }
    if lot_number is None:
        sheet["lot"] = None
    elif lot_number in lots:
        sheet["lot"] = {"lotNumber": lot_number, "manufacturingDate": lots[lot_number].get("manufacturing_date"),
                        "inSeed": True}
    else:
        sheet["lot"] = {"lotNumber": lot_number, "inSeed": False,
                        "testPurpose": "Deliberately unknown lot: not in samples/seed/devices.json."}
    sheet["certificate"] = {"certificateNumber": cert["certificate_number"], "type": cert["certificate_type"],
                            "notifiedBody": f"{cert['nb_name']} (NB {cert['nb_number']})", "validFrom": cert["valid_from"],
                            "validUntil": valid_until, "status": cert["status"]}
    sheet["exposure"] = {"implantsPerQuarterTotal": exp.get("implants_per_quarter_total"),
                         "marketShare": exp.get("market_share"), "lots": exp.get("lots")}
    sheet["psrAgreements"] = d.get("psr_agreements")
    sheet["technicalDocumentation"] = tech_docs(udi, lot_number if lot_number in lots else None)
    if note:
        sheet["note"] = note
    return sheet


def device(udi: str, lot_number: str | None = None) -> dict:
    dev = {"tradeName": name(udi), "udiDi": udi}
    if lot_number:
        dev["lot"] = lot_number
    return dev


# ---------------------------------------------------------------------------------------------------------------------
# Catalogue: existing signals (TC-01 ... TC-14) - referenced, not regenerated
EXISTING = [
    ("TC-01", "Serious incident, IE, 15 days via HPRA (TAVI, discharge letter PDF)", ["S01-TAVI-THROMBOSE"], "tavi"),
    ("TC-02", "Death, EU, 10 days via EUDAMED, plus distributor duplicate", ["S02-STENT-TOD", "S11-STENT-TOD-DUPLIKAT"],
     "stent"),
    ("TC-03", "SPHT cluster: 3 battery depletions, same lot, IE/EU/GB",
     ["S03a-ICD-BATTERIE", "S03b-ICD-BATTERIE", "S03c-ICD-BATTERIE"], "icd-cluster"),
    ("TC-04", "Own QA fatigue finding correlated with a field stem fracture",
     ["S04a-HIP-QS-ERMUEDUNG", "S04b-HIP-FELD-BRUCH"], "hip-fracture"),
    ("TC-05", "Literature (registry) as trend/PSUR input, no individual incident", ["S05-KNIE-LITERATUR"], None),
    ("TC-06", "Competitor FSN from an authority, material correlation", ["S06-FSN-WETTBEWERBER"], None),
    ("TC-07", "Patient complaint, non-serious, trend input", ["S07-PATIENT-SCHMERZ"], None),
    ("TC-08", "Social-media rumour without device data", ["S08-SOCIAL-GERUECHT"], None),
    ("TC-09", "Series of non-serious loosenings, trend report (Art. 88)",
     ["S09a-HIP-LOCKERUNG", "S09b-HIP-LOCKERUNG", "S09c-HIP-LOCKERUNG", "S09d-HIP-LOCKERUNG"], "hip-trend"),
    ("TC-10", "GB vs. NI split: MHRA MORE for both, NI with the EU MIR form", ["S10a-GB-SPINE", "S10b-NI-TAVI"], "gb-ni"),
    ("TC-11", "Infection not related to the device, NOT_REPORTABLE", ["S12-KNIE-INFEKTION-NICHT-PRODUKT"], None),
    ("TC-12", "Legacy MDD device with expired certificate, pre-check FAIL", ["S13-ICD-LEGACY-MDD"], None),
    ("TC-13", "Incomplete report, medical review REQUEST_INFO", ["S14-STENT-INFO-FEHLT"], None),
    ("TC-14", "Precedent candidates without gold (reviewer decides)",
     ["PC1-SPINE-LITERATUR-EINZELFALL", "PC2-HIP-LITERATUR-EINZELFALL", "PC3-STENT-FORUM-UNBESTAETIGT",
      "PC4-ICD-THERAPIEVERLUST-GRENZFALL"], None),
]


def new_cases() -> list[dict]:
    cases: list[dict] = []

    def add(tc: str, slug: str, purpose: str, sig: dict, expected: dict, flow: str, udi: str | None,
            lot_number: str | None, awareness_days: int = 1, event_days: int | None = 3, product_note: str | None = None,
            documents: list[dict] | None = None, features: list[str] | None = None) -> None:
        sid = f"{tc}-{slug}"
        sig = {**sig, "externalRef": sid}
        for code in expected.get("imdrf", []):
            assert code in CATALOGUE, f"{code} not in the IMDRF catalogue"
        cases.append({"id": tc, "sampleId": sid, "purpose": purpose, "flow": flow, "features": features or [],
                      "sample": {"sampleId": sid, "scenario": "testcase", "testCase": tc, "flow": flow,
                                 "expected": expected, "awarenessDaysAgo": awareness_days, "eventDaysAgo": event_days,
                                 "document": None, "signal": sig},
                      "product": product_sheet(tc, udi, lot_number, product_note), "documents": documents or []})

    # TC-15 vague notification (mandatory case) -----------------------------------------------------------------------
    knee, knee_lot = UDI["KNEE"], lot(UDI["KNEE"], 2)
    age = 71
    add("TC-15", "VAGE-MITTEILUNG",
        "Vague notification: awareness clarification by RA/PRRC, timely incomplete initial MIR while information is "
        "requested, more complete follow-up MIR; the deadline neither stops nor restarts (MDR Art. 87(6)/(7)).",
        {"sourceType": "PATIENT", "jurisdiction": "EU", "country": "DE", "reporter": "Patientenhotline Example Cardio-Ortho (fiktiv)",
         "title": "Hotline-Anruf: Implantat 'kaputt', erneute Operation",
         "narrative": ("Anruf über die Patientenhotline: Eine Anruferin gibt an, ihr Implantat von Example Cardio-Ortho sei "
                       "'kaputtgegangen'. Sie habe sich vor einigen Wochen einer Re-Operation unterziehen müssen. Welches "
                       "Produkt, welche Klinik und wann operiert wurde, weiß sie nicht. Sie sucht ihre Unterlagen heraus "
                       "und meldet sich wieder. Rückruf vereinbart.")},
        {"criticality": "DEATH_OR_SERIOUS_DETERIORATION", "deadlineDays": 10,
         "deadlineNote": ("Serious outcome on an unidentified device: no anticipated hazard can be matched, so the "
                          "stricter 10-day deadline applies (conservative); it stays after the device is identified."),
         "channel": "EUDAMED",
         "sourceReliability": "VAGUE", "awarenessClarification": "PENDING -> IN_DOUBT",
         "notReportableBlocked": "422 AWARENESS_IN_DOUBT_REPORT_REQUIRED",
         "informationRequest": ["UDI_DI", "LOT_NUMBER", "EVENT_DATE", "CLINICAL_DOCUMENTATION"],
         "reports": ["MIR_INITIAL (incomplete, acknowledgeIncomplete)", "MIR_FOLLOWUP"],
         "deadlineInvariant": "Due date of the initial report unchanged by the information request and the follow-up",
         "initialSubmitPrecondition": ("Device identification (UDI-DI) known; without it the submit pre-check "
                                       "fails with MASTER_DATA_PRECHECK_FAILED."),
         "imdrf": ["A26", "E2401", "F19"],
         "note": "Missing at receipt: device, lot, facility, event date, clinical documentation."},
        "vague", knee, knee_lot, awareness_days=3, event_days=None,
        product_note=("Device unknown at receipt. Identified from the implant card (UDI-DI) in follow-up 1 and the lot "
                      "from the hospital letter in follow-up 2."),
        documents=[
            {"file": "TC-15_followup1_implantatausweis.txt", "fulfillsItems": ["UDI_DI"],
             "text": (f"Implantatausweis (Kopie, vom Patienten nachgereicht) - fiktiv\n\n"
                      f"Patientin: Pseudonym P-TC15, {age} Jahre, weiblich\n"
                      f"Implantat: {name(knee)} {DEVICES[knee]['model']} (Knieendoprothese)\n"
                      f"Hersteller: {MANUFACTURER['name']}\n"
                      f"UDI-DI: (01){knee}\n"
                      f"Charge: unleserlich (Etikett beschädigt)\n"
                      f"Klinik: Orthopädische Klinik Beispielheim (fiktiv)\n\n"
                      f"Anrufnotiz Hotline: Re-Operation wegen Lockerung, Datum der Revision noch unbekannt; "
                      f"Arztbrief wird bei der Klinik angefordert.\n")},
            {"file": "TC-15_followup2_arztbrief.txt",
             "fulfillsItems": ["LOT_NUMBER", "EVENT_DATE", "CLINICAL_DOCUMENTATION"],
             "text": (f"Orthopädische Klinik Beispielheim (fiktiv) - Entlassbrief\n\n"
                      f"Patientin Pseudonym P-TC15, {age} Jahre. Primärimplantation {name(knee)} "
                      f"(UDI-DI {knee}, Lot {knee_lot}) vor 14 Monaten.\n"
                      f"Seit 3 Monaten belastungsabhängige Schmerzen, radiologisch Lockerung der Tibiakomponente "
                      f"(Saumbildung > 2 mm). Revision mit Wechsel der Tibiakomponente vor 5 Wochen, stationär 8 Tage. "
                      f"Mikrobiologie negativ, kein Hinweis auf Infektion. Explantat asserviert und an den Hersteller "
                      f"übergeben.\n")},
        ],
        features=["DEATH_10", "VAGUE", "AWARENESS_IN_DOUBT", "REQUEST_INFO", "INCOMPLETE_MIR", "FOLLOW_UP", "GW_ACK"])

    # TC-16 unknown lot ----------------------------------------------------------------------------------------------
    avtx = UDI["AVTX"]
    unknown_lot = lot(avtx, 0).rsplit("-", 1)[0] + "-099"
    assert unknown_lot not in {lo["lot_number"] for lo in DEVICES[avtx]["lots"]}
    a, s = age_sex(76, 86)
    add("TC-16", "TAVI-UNBEKANNTE-CHARGE",
        "Lot number not in the master data: device identified via UDI-DI, lot flagged; incomplete MIR with "
        "acknowledgeIncomplete keeps the deadline.",
        {"sourceType": "HOSPITAL", "jurisdiction": "EU", "country": "DE",
         "reporter": "Herzzentrum Musterau, Kardiologie (fiktiv)",
         "title": "Klinikmeldung: Klappenthrombose nach TAVI, Charge unbekannt",
         "narrative": (f"{person_de(a, s)}, TAVI mit          {name(avtx)} (Lot {unknown_lot} laut OP-Bericht). Subklinische "
                                f"Klappenthrombose mit Gradientenanstieg am dritten Tag, Herzinsuffizienz, stationär verlängert, "
                                f"Reintervention mit Valve-in-Valve."),
         "device": device(avtx, unknown_lot), "patient": {"ageYears": a, "sex": s}},
        {"criticality": "SERIOUS_INCIDENT", "deadlineDays": 15, "channel": "EUDAMED", "lotResolved": False,
         "missingFields": ["device.lotNumber"], "precheck": [],
         "note": ("Lot not in seed: lot field empty, device matched by UDI-DI; MIR approved as incomplete and "
                  "acknowledged without a pre-check finding.")},
        "submit", avtx, unknown_lot, awareness_days=1, event_days=4,
        features=["SERIOUS_15", "UNKNOWN_LOT", "INCOMPLETE_MIR", "GW_ACK"])

    # TC-17 near duplicate of S02 ------------------------------------------------------------------------------------
    des, des_lot = UDI["DES"], lot(UDI["DES"], 1)
    add("TC-17", "STENT-AEHNLICHER-FALL",
        "Different patient, same lot and failure mode as S02: SIMILAR_CASE >= 0.80 (POSSIBLE_MATCH once S02 is "
        "submitted), but not an automatic duplicate.",
        {"sourceType": "HOSPITAL", "jurisdiction": "EU", "country": "AT",
         "reporter": "Herzzentrum Beispielau, Kardiologie (fiktiv)",
         "title": "Klinikmeldung: Tod nach akuter Stent-Thrombose",
         "narrative": (f"74-jährige Patientin, Implantation {name(des)} (Lot {des_lot}). Akute Stent-Thrombose am "
                       f"zweiten Tag mit STEMI, Notfall-PCI erfolglos, Patientin verstorben. Antiplättchentherapie "
                       f"laut Akte leitliniengerecht, keine Therapieunterbrechung."),
         "device": device(des, des_lot), "patient": {"ageYears": 74, "sex": "F"}, "outcome": "Tod"},
        {"criticality": "DEATH_OR_SERIOUS_DETERIORATION", "deadlineDays": 10, "channel": "EUDAMED",
         "similarTo": "S02-STENT-TOD", "similarityMin": 0.80,
         "alreadyReported": "POSSIBLE_MATCH if S02 has a submitted MIR", "duplicate": False,
         "imdrf": ["E0514", "E061202"]},
        "observe", des, des_lot, awareness_days=1, event_days=12,
        features=["DEATH_10", "SIMILAR_CASE", "NOT_DUPLICATE"])

    # TC-18 own FSCA -------------------------------------------------------------------------------------------------
    lrv_fsca = lot(UDI["KNEE"], 2)
    add("TC-18", "KNIE-STERILBARRIERE-FSCA",
        "Own QA finding without a patient: not an individual incident; RA decides on an FSCA (report type FSCA).",
        {"sourceType": "QUALITY_TEST", "jurisdiction": "EU", "country": "IE", "reporter": "QS-Labor Example Cardio-Ortho (fiktiv)",
         "title": f"QS-Befund: Siegelnaht Sterilbarriere, Lot {lrv_fsca}",
         "narrative": (f"Stabilitätsprüfung (Rückstellmuster) {name(UDI['KNEE'])} Lot {lrv_fsca}: Siegelnahtfestigkeit "
                       f"der Sterilbarriere bei 4 von 32 Mustern unter Spezifikation (Farbstoffpenetration positiv). "
                       f"Ausgelieferte Einheiten im Markt. Kein Patientenbezug. Rückruf zur Prüfung (FSCA) "
                       f"vorgeschlagen."),
         "device": device(UDI["KNEE"], lrv_fsca)},
        {"criticality": "NOT_AN_INCIDENT", "raDecision": "REPORTABLE", "reportType": "FSCA", "channel": "EUDAMED",
         "note": "No individual incident; FSCA reporting is a separate RA decision."},
        "fsca", UDI["KNEE"], lrv_fsca, awareness_days=1, event_days=None,
        features=["NOT_INCIDENT", "FSCA", "QUALITY_TEST"])

    # TC-19 certificate expiring -------------------------------------------------------------------------------------
    disc, disc_lot = UDI["DISC"], lot(UDI["DISC"], 0)
    a, s = age_sex(45, 62)
    add("TC-19", "SPINE-ZERTIFIKAT-LAEUFT-AB",
        "Serious incident on a device whose certificate expires within 60 days: pre-check WARNING, submission possible.",
        {"sourceType": "HOSPITAL", "jurisdiction": "EU", "country": "DE",
         "reporter": "Wirbelsäulenzentrum Beispielwald (fiktiv)",
         "title": "Klinikmeldung: Migration Bandscheibenprothese mit Revision",
         "narrative": (f"{person_de(a, s)}, {name(disc)} (Lot {disc_lot}) C6/C7. Migration der kaudalen Komponente um "
                       f"4 mm mit Radikulopathie, stationäre Aufnahme und Revision mit Fusion."),
         "device": device(disc, disc_lot), "patient": {"ageYears": a, "sex": s}},
        {"criticality": "SERIOUS_INCIDENT", "deadlineDays": 15, "channel": "EUDAMED",
         "precheck": "WARNING: certificate expires within 60 days"},
        "submit", disc, disc_lot, awareness_days=1, event_days=5,
        features=["SERIOUS_15", "CERT_WARNING", "GW_ACK"])

    # TC-20 ... TC-26 gateway carriers --------------------------------------------------------------------------------
    gw = [
        ("TC-20", "GW-NACK", "reject", UDI["DISC"], 1, "Wirbelsäulenzentrum Beispielwald (fiktiv)",
         "Anteriore Migration der Prothese mit Dysphagie, Revision.",
         "NACK: submission FAILED (ackCode ERROR), case SUBMISSION_FAILED. Edit the report (reportVersion + 1, case "
         "REPORT_DRAFTED), re-approve and resend: ACKNOWLEDGED. A plain re-approve reuses the gateway idempotency key "
         "and replays the FAILED result."),
        ("TC-21", "GW-TIMEOUT-RETRY", "timeout_once", UDI["KNEE"], 0, "Zentrum für Gelenkersatz Beispielsee (fiktiv)",
         "Instabilität der Prothese, Revision mit Inlaywechsel.",
         "Transport timeout on the first push is absorbed by the client retry: ACKNOWLEDGED on the first submit, "
         "no SUBMISSION_ERROR audit event."),
        ("TC-22", "GW-SCHEMAFEHLER", "schemaError", UDI["HIP"], 0, "Klinikum Beispielhausen, Orthopädie (fiktiv)",
         "Lockerung des Schafts, Revision.",
         "Schema validation error: submission FAILED (ackCode ERROR), case SUBMISSION_FAILED; after edit, "
         "re-approve and resend ACKNOWLEDGED."),
        ("TC-23", "GW-DUPLIKAT", "duplicate", UDI["DES"], 0, "Klinikum Beispieltal, Kardiologie (fiktiv)",
         "Stentthrombose mit NSTEMI, erneute PCI.",
         "Second submit of the acknowledged report: 409 CONFLICT (only APPROVED reports can be submitted); one "
         "message in the gateway inbox, one submission."),
        ("TC-24", "GW-TOKEN-ABGELAUFEN", "expired_token", UDI["AVTX"], 1, "Cork Example Heart Centre (fictional)",
         "Leaflet thrombosis with valve-in-valve reintervention.",
         "Expired EUDAMED token: submission FAILED (ackCode ERROR), case SUBMISSION_FAILED; after edit, re-approve "
         "and resend ACKNOWLEDGED."),
        ("TC-25", "GW-NICHT-VERFUEGBAR", "unavailable_once", UDI["ICD"], 0,
         "Herzzentrum Beispielau, Rhythmologie (fiktiv)",
         "Oversensing mit inadäquatem Schock, Aggregatwechsel.",
         "Gateway unavailable (503) once: absorbed by the client retry, ACKNOWLEDGED on the first submit."),
        ("TC-26", "GW-AUTH-FEHLER", "auth", UDI["DES"], 2, "Beispielklinik Galway, Cardiology (fictional)",
         "Stent thrombosis with NSTEMI, repeat PCI.",
         "Missing or wrong gateway API key: EUDAMED gateway answers 401 (no key configured: 503); backend API "
         "answers 502, records SUBMISSION_ERROR, report stays APPROVED."),
    ]
    rate_signal = {"reject", "schemaError", "expired_token", "auth"}  # measured after the baseline, in run order
    for tc, slug, fault, udi, li, facility, event, exp in gw:
        lot_number = lot(udi, li)
        a, s = age_sex(52, 79)
        english = "fictional" in facility
        narrative = (f"{a}-year-old {'male' if s == 'M' else 'female'} patient, {name(udi)} (Lot {lot_number}). {event}"
                     if english else f"{person_de(a, s)}, {name(udi)} (Lot {lot_number}). {event}")
        title = event.split(",")[0].split(" mit ")[0].split(" with ")[0]
        expected = {"criticality": "SERIOUS_INCIDENT", "deadlineDays": 15, "channel": "EUDAMED", "gatewayFault": fault,
                    "gateway": exp}
        if fault in rate_signal:
            expected.update(deadlineDays=2, sphtCheck="REVIEW_REQUIRED (RISK_AGENT rate signal) -> CONFIRM",
                            deadlineNote=("Order-dependent: after the baseline and TC-15...TC-19 the quarterly rate "
                                          "of the device family exceeds its baseline (p < 0.05); the risk agent "
                                          "proposes SPHT, the 2-day deadline is protected until the medical "
                                          "reviewer decides; the driver confirms. Injected alone: 15 days."))
        add(tc, slug, f"Gateway path '{fault}': {exp}",
            {"sourceType": "HOSPITAL", "jurisdiction": "EU", "country": "IE" if english else "DE", "reporter": facility,
             "title": f"{'Hospital report' if english else 'Klinikmeldung'}: {title}",
             "narrative": narrative, "device": device(udi, lot_number), "patient": {"ageYears": a, "sex": s}},
            expected,
            f"gateway:{fault}", udi, lot_number, awareness_days=1, event_days=4,
            features=["SPHT_2" if fault in rate_signal else "SERIOUS_15", f"GW_{fault.upper()}"])
    return cases


def main() -> int:
    for code in UDI.values():  # only existing seed UDI-DIs are used; no new UDI-DI is created
        assert code in DEVICES, code
    for sub in ("signals", "products", "documents"):
        shutil.rmtree(HERE / sub, ignore_errors=True)
        (HERE / sub).mkdir()
    cases = new_cases()
    manifest = {"description": "Test-case catalogue for docs/implementation/test-cases.md (fictional data).",
                "generator": "samples/testcases/generate_testcases.py", "randomSeed": RANDOM_SEED, "cases": []}
    for tc, purpose, ids, scenario in EXISTING:
        manifest["cases"].append({"id": tc, "kind": "existing", "purpose": purpose, "signals": ids,
                                  "injectScenario": scenario,
                                  "source": "samples/precedent_candidates" if ids[0].startswith("PC") else "samples/signals"})
    for c in cases:
        sig_path = HERE / "signals" / f"{c['sampleId']}.json"
        sig_path.write_text(json.dumps(c["sample"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        prod_path = HERE / "products" / f"{c['id']}.product.json"
        prod_path.write_text(json.dumps(c["product"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        docs = []
        for d in c["documents"]:
            (HERE / "documents" / d["file"]).write_text(d["text"], encoding="utf-8")
            docs.append({"file": f"samples/testcases/documents/{d['file']}", "fulfillsItems": d["fulfillsItems"]})
        manifest["cases"].append({"id": c["id"], "kind": "generated", "purpose": c["purpose"], "signals": [c["sampleId"]],
                                  "flow": c["flow"], "features": c["features"],
                                  "signalFile": f"samples/testcases/signals/{sig_path.name}",
                                  "productFile": f"samples/testcases/products/{prod_path.name}",
                                  "documents": docs, "expected": c["sample"]["expected"]})
    (HERE / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(cases)} generated cases, {len(EXISTING)} existing -> samples/testcases/manifest.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
