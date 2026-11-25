"""Regenerates samples/signals, samples/documents and samples/scenarios.json (python samples/generate_samples.py)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SIG = ROOT / "signals"
DOC = ROOT / "documents"
SIG.mkdir(parents=True, exist_ok=True)
DOC.mkdir(parents=True, exist_ok=True)

AV = {"tradeName": "AortaValve TX", "udiDi": "05391234500017"}
CF = {"tradeName": "Jelmoran DES", "udiDi": "05391234500024"}
HIP = {"tradeName": "Gelvaro Pro", "udiDi": "05391234500031"}
KNEE = {"tradeName": "Lorvinta", "udiDi": "05391234500048"}
SPINE = {"tradeName": "SpinaDisc C", "udiDi": "05391234500055"}
ICD = {"tradeName": "Dunvoral ICD", "udiDi": "05391234500062"}

S = []


def add(sid, scenario, concept_no, expected, signal, awareness_days_ago=1, event_days_ago=None, document=None):
    S.append({"sampleId": sid, "scenario": scenario, "conceptRef": f"Konzept Kap. 12 Nr. {concept_no}", "expected": expected,
              "awarenessDaysAgo": awareness_days_ago, "eventDaysAgo": event_days_ago, "document": document,
              "signal": {**signal, "externalRef": sid}})


add("S01-TAVI-THROMBOSE", "tavi", 1,
    {"criticality": "SERIOUS_INCIDENT", "deadlineDays": 15, "channel": "HPRA", "note": "Arztbrief als PDF (documents/S01_arztbrief_tavi.pdf)"},
    {"sourceType": "HOSPITAL", "jurisdiction": "IE", "country": "IE", "reporter": "Kardiologie, Musterklinik Dublin (fiktiv)",
     "title": "Arztbrief: Klappenthrombose 6 Monate nach TAVI – Re-Operation",
     "narrative": "Entlassungsbrief Kardiologie. 74-jährige Patientin, TAVI mit AortaValve TX (Lot AVTX-2025-031) vor sechs Monaten. "
                  "Aufnahme mit Belastungsdyspnoe, TEE: Klappenthrombose mit erhöhtem Gradienten. Stationäre Aufnahme, "
                  "Re-Operation mit chirurgischem Klappenersatz. Verlauf stabil. Zusammenhang mit dem Implantat möglich.",
     "device": {**AV, "lot": "AVTX-2025-031"}, "patient": {"ageYears": 74, "sex": "F"}, "outcome": "Re-Operation, stabil"},
    awareness_days_ago=3, event_days_ago=6, document="S01_arztbrief_tavi.pdf")

add("S02-STENT-TOD", "stent", 2, {"criticality": "DEATH_OR_SERIOUS_DETERIORATION", "deadlineDays": 10, "channel": "EUDAMED"},
    {"sourceType": "HOSPITAL", "jurisdiction": "EU", "country": "DE", "reporter": "Klinikum Musterstadt, Kardiologie (fiktiv)",
     "title": "Klinikmeldung: Tod nach Stent-Thrombose",
     "narrative": "68-jähriger Patient, Implantation Jelmoran DES (Lot JLD-2025-139). Akute Stent-Thrombose am Folgetag mit STEMI, "
                  "Notfall-PCI erfolglos, Patient verstorben. Antiplättchentherapie laut Akte leitliniengerecht.",
     "device": {**CF, "lot": "JLD-2025-139"}, "patient": {"ageYears": 68, "sex": "M"}, "outcome": "Tod"},
    awareness_days_ago=2, event_days_ago=4)

for i, (j, c, age, sex, days, extra) in enumerate([
        ("IE", "IE", 71, "M", 9, "Aggregatwechsel durchgeführt."),
        ("EU", "DE", 64, "F", 6, "Stationäre Aufnahme zur Überwachung, Aggregatwechsel."),
        ("GB", "GB", 77, "M", 2, "Bei Kammerflimmern keine Schockabgabe, Reanimation erfolgreich. Mehrere Patienten mit gleicher Charge betroffen.")], 1):
    add(f"S03{'abc'[i-1]}-ICD-BATTERIE", "icd-cluster", 3,
        {"criticality": "SPHT" if i == 3 else "DEATH_OR_SERIOUS_DETERIORATION", "deadlineDays": 2 if i == 3 else 10,
         "note": "Häufung: 3 Meldungen gleiches Lot DVL-2505-033 → SPHT, FSCA-Vorschlag"},
        {"sourceType": "HOSPITAL", "jurisdiction": j, "country": c, "reporter": "Device-Klinik (fiktiv)",
         "title": f"ICD Batterie-Frühentladung (Meldung {i}/3)",
         "narrative": f"{age}-jährige{'r' if sex == 'M' else ''} {'Patient' if sex == 'M' else 'Patientin'}, Dunvoral ICD Lot DVL-2505-033, "
                      f"implantiert vor 14 Monaten. Routineabfrage zeigt unerwartete Batterie-Frühentladung (ERI). {extra}",
         "device": {**ICD, "lot": "DVL-2505-033"}, "patient": {"ageYears": age, "sex": sex}},
        awareness_days_ago=1 if i == 3 else 4 - i, event_days_ago=days)

add("S04a-HIP-QS-ERMUEDUNG", "hip-fracture", 4, {"criticality": "NOT_AN_INCIDENT", "note": "Interner QS-Befund, Korrelation mit S04b"},
    {"sourceType": "QUALITY_TEST", "jurisdiction": "EU", "country": "IE", "reporter": "QS-Labor Example Cardio-Ortho (fiktiv)",
     "title": "QS-Labortest: Ermüdungsbruch Hüftschaft, Lot GLVR-2025-015",
     "narrative": "Dauerschwingversuch nach ISO 7206-4 mit Rückstellmustern Gelvaro Pro Lot GLVR-2025-015: Ermüdungsbruch "
                  "im Halsbereich nach 4,1 Mio. Zyklen (Spezifikation 5 Mio.). Kein Patientenbezug. Ursachenanalyse (CAPA) eröffnet.",
     "device": {**HIP, "lot": "GLVR-2025-015"}}, awareness_days_ago=5)
add("S04b-HIP-FELD-BRUCH", "hip-fracture", 4, {"criticality": "SERIOUS_INCIDENT", "deadlineDays": 15, "note": "Korrelation zu S04a (gleiches Lot)"},
    {"sourceType": "HOSPITAL", "jurisdiction": "EU", "country": "AT", "reporter": "Orthopädie, Klinik Musterberg (fiktiv)",
     "title": "Schaftbruch Gelvaro Pro – Revision",
     "narrative": "59-jähriger Patient, Gelvaro Pro Lot GLVR-2025-015 vor 11 Monaten. Plötzlicher Leistenschmerz, Röntgen: "
                  "Fraktur des Hüftschafts. Revision operativ mit Schaftwechsel.",
     "device": {**HIP, "lot": "GLVR-2025-015"}, "patient": {"ageYears": 59, "sex": "M"}}, awareness_days_ago=2, event_days_ago=5)

add("S05-KNIE-LITERATUR", "literature", 5, {"criticality": "NOT_AN_INCIDENT", "note": "Trend-/PSUR-Input, keine Einzelmeldung"},
    {"sourceType": "LITERATURE", "jurisdiction": "EU", "reporter": "J Arthroplasty Fict. 2026;12:345 (fiktiv)",
     "title": "Abstract: Erhöhte Revisionsrate bei posterior-stabilisierten Knieimplantaten",
     "narrative": "Abstract (fiktiv), doi:10.0000/fict.2026.001. Registerauswertung n=4.812: Revisionsrate nach 3 Jahren 4,1 % "
                  "für Lorvinta PS-Bauform vs. 2,6 % Registermittel. Häufigste Ursache aseptische Lockerung.",
     "device": KNEE}, awareness_days_ago=7)

add("S06-FSN-WETTBEWERBER", "authority", 6, {"criticality": "NOT_AN_INCIDENT", "note": "Korrelation Material, Prüfauftrag"},
    {"sourceType": "AUTHORITY", "jurisdiction": "GB", "reporter": "MHRA / BfArM Field Safety Notice (fiktiv)",
     "title": "FSN eines Wettbewerbers: PEEK-Bandscheibenprothese – Materialermüdung",
     "narrative": "Field Safety Notice (fiktiv) eines anderen Herstellers zu zervikalen Bandscheibenprothesen aus PEEK-Verbund: "
                  "Rissbildung am Inlay. Gleiche Materialklasse wie SpinaDisc C. Prüfung auf Übertragbarkeit empfohlen.",
     "device": {"tradeName": "SpinaDisc C"}}, awareness_days_ago=3)

add("S07-PATIENT-SCHMERZ", "patient", 7, {"criticality": "NON_SERIOUS", "note": "Trend-Input"},
    {"sourceType": "PATIENT", "jurisdiction": "IE", "country": "IE", "reporter": "Patientenportal",
     "title": "Patientenmeldung: Schmerzen seit Knie-OP",
     "narrative": "Ich habe seit der Knie-Operation (Lorvinta) vor einem Jahr immer wieder leichte Schmerzen beim Treppensteigen. "
                  "Kein Krankenhausaufenthalt, Physiotherapie hilft etwas.",
     "device": KNEE, "patient": {"ageYears": 66, "sex": "F"}}, awareness_days_ago=1)

add("S08-SOCIAL-GERUECHT", "social", 8, {"criticality": "NON_SERIOUS", "ruleCategory": "INSUFFICIENT_INFORMATION", "note": "Keine Gerätedaten → Zurückstellen (DEFER)"},
    {"sourceType": "SOCIAL_MEDIA", "jurisdiction": "EU", "reporter": "Social Listening",
     "title": "Social-Media-Post: Gerücht über 'gefährliche Herzklappen'",
     "narrative": "#herzklappe #warnung Hab gehört, die neuen Herzklappen gehen alle kaputt?! Kennt jemand jemanden? Teilen!!"},
    awareness_days_ago=0)

for i, (age, sex, ctry, j) in enumerate([(72, "F", "IE", "IE"), (68, "M", "DE", "EU"), (75, "F", "FR", "EU"), (63, "M", "GB", "GB")], 1):
    add(f"S09{'abcd'[i-1]}-HIP-LOCKERUNG", "hip-trend", 9,
        {"criticality": "NON_SERIOUS", "note": "Serie nicht schwerwiegender Lockerungen → MTR (Art. 88) über POST /api/reports/trend"},
        {"sourceType": "HOSPITAL", "jurisdiction": j, "country": ctry, "reporter": "Orthopädie-Ambulanz (fiktiv)",
         "title": f"Hüftschaft-Lockerung im Verlauf (Fall {i})",
         "narrative": f"{age}-jährige{'r' if sex == 'M' else ''} {'Patient' if sex == 'M' else 'Patientin'} mit Gelvaro Pro (Lot GLVR-2025-033). "
                      "Radiologisch beginnende Lockerung des Schafts, belastungsabhängige Beschwerden. Konservatives Vorgehen, Kontrolle in 3 Monaten.",
         "device": {**HIP, "lot": "GLVR-2025-033"}, "patient": {"ageYears": age, "sex": sex}},
        awareness_days_ago=10 - 2 * i, event_days_ago=20 - 3 * i)

add("S10a-GB-SPINE", "gb-ni", 10, {"criticality": "SERIOUS_INCIDENT", "deadlineDays": 15, "channel": "MHRA_MORE"},
    {"sourceType": "HOSPITAL", "jurisdiction": "GB", "country": "GB", "reporter": "Spinal Unit, Example Hospital (fiktiv)",
     "title": "GB: Migration SpinaDisc C mit Revision",
     "narrative": "52-year-old male patient, SpinaDisc C (Lot SDC-2025-012) implanted 8 months ago. Anterior migration of the "
                  "prosthesis with dysphagia, admitted for revision surgery. Device explanted.",
     "device": {**SPINE, "lot": "SDC-2025-012"}, "patient": {"ageYears": 52, "sex": "M"}}, awareness_days_ago=2, event_days_ago=4)
add("S10b-NI-TAVI", "gb-ni", 10, {"criticality": "DEATH_OR_SERIOUS_DETERIORATION", "deadlineDays": 10, "channel": "MHRA_MORE",
                                  "note": "NI: EU-MIR-Formular über MHRA MORE (Windsor Framework)"},
    {"sourceType": "HOSPITAL", "jurisdiction": "NI", "country": "GB", "reporter": "Cardiology, Belfast Example Hospital (fiktiv)",
     "title": "NI: Unerwartete Klappenmigration nach TAVI",
     "narrative": "81-year-old female patient, AortaValve TX (Lot AVTX-2025-058). Unexpected valve migration into the ascending aorta "
                  "on day 2, life-threatening haemodynamic instability, emergency surgical reintervention, ICU admission.",
     "device": {**AV, "lot": "AVTX-2025-058"}, "patient": {"ageYears": 81, "sex": "F"}}, awareness_days_ago=1, event_days_ago=3)

add("S11-STENT-TOD-DUPLIKAT", "stent", 11, {"duplicateOf": "S02-STENT-TOD", "note": "Gleicher Fall über Händler gemeldet → Dedup"},
    {"sourceType": "EUDAMED", "jurisdiction": "EU", "country": "DE", "reporter": "Vigilanzmeldung via Händler (fiktiv)",
     "title": "Händlermeldung: Todesfall nach Stentimplantation",
     "narrative": "Händler meldet: 68-jähriger Patient nach Implantation Jelmoran DES Lot JLD-2025-139 an Stent-Thrombose verstorben.",
     "device": {**CF, "lot": "JLD-2025-139"}, "patient": {"ageYears": 68, "sex": "M"}}, awareness_days_ago=1, event_days_ago=4)

add("S12-KNIE-INFEKTION-NICHT-PRODUKT", "misc", 7, {"criticality": "NOT_AN_INCIDENT", "note": "Nicht produktbezogen → RA: NOT_REPORTABLE"},
    {"sourceType": "HOSPITAL", "jurisdiction": "IE", "country": "IE", "reporter": "Orthopädie (fiktiv)",
     "title": "Periprothetische Infektion nach Knie-TEP – nicht produktbezogen",
     "narrative": "70-jähriger Patient, Lorvinta. Frühe Wundinfektion durch Staph. aureus bei Diabetes, kein Zusammenhang mit dem Implantat. "
                  "Antibiotische Therapie ambulant.", "device": {**KNEE, "lot": "LRV-2025-029"}, "patient": {"ageYears": 70, "sex": "M"}},
    awareness_days_ago=4, event_days_ago=8)

add("S13-ICD-LEGACY-MDD", "legacy", 3, {"criticality": "SERIOUS_INCIDENT", "deadlineDays": 15,
                                         "note": "Legacy-Device (MDD, Zertifikat NB9901-MDD-2019-0042 abgelaufen, keine Art.-120-Verlängerung) → Pre-Check FAIL (422)"},
    {"sourceType": "HOSPITAL", "jurisdiction": "IE", "country": "IE", "reporter": "Device-Klinik (fiktiv)",
     "title": "Legacy-ICD: Oversensing mit inadäquater Schockabgabe",
     "narrative": "73-jähriger Patient, Dunvoral ICD (MDD legacy) Lot DVL-1910-005. Oversensing mit inadäquaten Schocks, "
                  "stationäre Aufnahme, Umprogrammierung.", "device": {"tradeName": "Dunvoral ICD (MDD legacy)", "udiDi": "05391234500079",
                                                                     "lot": "DVL-1910-005"},
     "patient": {"ageYears": 73, "sex": "M"}}, awareness_days_ago=3, event_days_ago=5)

add("S14-STENT-INFO-FEHLT", "misc", 2, {"note": "Unvollständige Meldung → Medical Review: REQUEST_INFO"},
    {"sourceType": "HOSPITAL", "jurisdiction": "EU", "country": "NL", "reporter": "Telefonnotiz Außendienst",
     "title": "Telefonnotiz: Problem mit Stent?",
     "narrative": "Außendienst berichtet nach Telefonat: Bei einem Patienten mit Jelmoran DES sei es zu 'Problemen' gekommen. "
                  "Keine weiteren Angaben, Klinik meldet sich.", "device": CF}, awareness_days_ago=1)

for s in S:
    (SIG / f"{s['sampleId']}.json").write_text(json.dumps(s, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

SCEN = {
    "tavi": ["S01-TAVI-THROMBOSE"], "stent": ["S02-STENT-TOD", "S11-STENT-TOD-DUPLIKAT"],
    "icd-cluster": ["S03a-ICD-BATTERIE", "S03b-ICD-BATTERIE", "S03c-ICD-BATTERIE"],
    "hip-fracture": ["S04a-HIP-QS-ERMUEDUNG", "S04b-HIP-FELD-BRUCH"],
    "hip-trend": [s["sampleId"] for s in S if s["scenario"] == "hip-trend"],
    "gb-ni": ["S10a-GB-SPINE", "S10b-NI-TAVI"],
}
SCEN["all"] = [s["sampleId"] for s in S]
(ROOT / "scenarios.json").write_text(json.dumps(SCEN, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# ---------------------------------------------------------------- documents
LETTER_HIP = """Universitätsklinik Musterhausen (fiktiv) – Klinik für Orthopädie
Arztbrief / Entlassungsbericht

Betreff: Patient P-[pseudonymisiert], 61 Jahre, männlich

Diagnosen:
- Aseptische Lockerung Hüftschaft rechts nach Hüft-TEP (Gelvaro Pro, UDI-DI 05391234500031, Lot GLVR-2025-033)
- Z. n. Implantation vor 13 Monaten

Verlauf:
Vorstellung mit zunehmenden belastungsabhängigen Schmerzen. Röntgen: Saumbildung um den Schaft, Lockerung.
Stationäre Aufnahme und Revision operativ mit Schaftwechsel. Postoperativer Verlauf komplikationslos.

Beurteilung:
Lockerung des Implantats, Zusammenhang mit dem Produkt möglich. Meldung an den Hersteller erfolgt.

Mit freundlichen Grüßen
Dr. med. A. Beispiel (fiktiv), Oberarzt
"""
LETTER_ICD = """Herzzentrum Beispielau (fiktiv) – Rhythmologie
Kurzarztbrief

Patientin, 69 Jahre. Dunvoral ICD, UDI-DI 05391234500062, Lot DVL-2507-018.
Bei Fernabfrage unerwartete Batterie-Frühentladung (ERI nach 15 Monaten).
Elektiver Aggregatwechsel unter stationären Bedingungen durchgeführt. Keine Schockabgabe erforderlich gewesen.
Das explantierte Aggregat wird an den Hersteller zur Analyse gesandt.

Dr. med. B. Muster (fiktiv)
"""
(DOC / "S15_arztbrief_hueftlockerung.txt").write_text(LETTER_HIP, encoding="utf-8")
(DOC / "S16_kurzbrief_icd.txt").write_text(LETTER_ICD, encoding="utf-8")

EML = """From: Vigilanz Musterklinik <vigilanz@musterklinik.example>
To: pms@cardio-ortho.example
Subject: Meldung Vorkommnis Jelmoran DES - Stent-Thrombose
Date: Mon, 16 Nov 2026 08:15:00 +0100
MIME-Version: 1.0
Content-Type: text/plain; charset=utf-8
Content-Transfer-Encoding: 8bit

Sehr geehrte Damen und Herren,

hiermit melden wir ein Vorkommnis: 57-jähriger Patient, Jelmoran DES (UDI-DI 05391234500024, Lot JLD-2025-161).
Subakute Stent-Thrombose 9 Tage nach Implantation, NSTEMI, Notfall-PCI mit Thrombektomie, Intensivstation.
Patient inzwischen stabil. Unterlagen folgen.

Mit freundlichen Grüßen
Vigilanzbeauftragte (fiktiv)
"""
(DOC / "S17_email_klinik_stent.eml").write_text(EML.replace("\n", "\r\n"), encoding="utf-8")


def pdf(lines: list[str]) -> bytes:
    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    content = ["BT", "/F1 11 Tf", "14 TL", "50 790 Td"]
    for ln in lines:
        content.append(f"({esc(ln)}) Tj T*")
    content.append("ET")
    stream = "\n".join(content).encode("cp1252")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    out = bytearray(b"%PDF-1.4\n")
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for o in offs:
        out += b"%010d 00000 n \n" % o
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return bytes(out)


(DOC / "S01_arztbrief_tavi.pdf").write_bytes(pdf([
    "Musterklinik Dublin (fiktiv) - Klinik fuer Kardiologie",
    "Entlassungsbrief",
    "",
    "Patientin P-[pseudonymisiert], 74 Jahre, weiblich",
    "",
    "Diagnosen:",
    "- Klappenthrombose nach TAVI (AortaValve TX, UDI-DI 05391234500017, Lot AVTX-2025-031)",
    "- Z. n. TAVI vor sechs Monaten",
    "",
    "Verlauf:",
    "Aufnahme mit Belastungsdyspnoe. TEE: Klappenthrombose mit erhoehtem Gradienten.",
    "Stationaere Aufnahme, Re-Operation mit chirurgischem Klappenersatz.",
    "Postoperativer Verlauf stabil, Entlassung in Reha.",
    "",
    "Beurteilung: Zusammenhang mit dem Implantat moeglich. Meldung an Hersteller.",
    "",
    "Dr. med. C. Beispiel (fiktiv), Oberaerztin",
]))
print(len(S), "signals")



