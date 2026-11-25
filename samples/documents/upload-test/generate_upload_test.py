"""Generates the upload test set (fictional documents) for the UI upload (POST /api/signals/upload).

    python samples/documents/upload-test/generate_upload_test.py [--today YYYY-MM-DD]

All dates are relative to --today (default: today), so regenerate before a demo to keep deadlines current.
Only uses seed devices/lots (samples/seed/devices.json). No real personal data.
"""
from __future__ import annotations

import argparse
import random
from datetime import date, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parent

p = argparse.ArgumentParser()
p.add_argument("--today", default=date.today().isoformat())
T = date.fromisoformat(p.parse_args().today)


def d(days: int, fmt: str = "de") -> str:
    x = T + timedelta(days=days)
    return x.strftime("%d.%m.%Y") if fmt == "de" else x.strftime("%d %B %Y") if fmt == "en" else x.isoformat()


# --------------------------------------------------------------------------------------------- text PDF writer
def _wrap(line: str, width: int) -> list[str]:
    if len(line) <= width:
        return [line]
    out, cur = [], ""
    indent = "  " if line.startswith("- ") else ""
    for word in line.split(" "):
        if cur and len(cur) + 1 + len(word) > width:
            out.append(cur)
            cur = indent + word
        else:
            cur = f"{cur} {word}" if cur else word
    return out + [cur]


def pdf(lines: list[str], title: str) -> bytes:
    """Minimal multi-page PDF with a real text layer (Helvetica, WinAnsi). '# ' = title, '## ' = bold heading."""
    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    rendered: list[tuple[str, str, int]] = []
    for ln in lines:
        if ln.startswith("# "):
            rendered.append(("F2", ln[2:], 13))
        elif ln.startswith("## "):
            rendered.append(("F2", ln[3:], 11))
        else:
            rendered += [("F1", w, 10) for w in _wrap(ln, 100)]
    pages, cur, y = [], [], 800
    for font, text, size in rendered:
        step = size + 5
        if y - step < 50:
            pages.append(cur)
            cur, y = [], 800
        y -= step
        cur.append(f"BT /{font} {size} Tf 50 {y} Td ({esc(text)}) Tj ET")
    pages.append(cur)
    n = len(pages)
    objs: list[bytes] = [b"<< /Type /Catalog /Pages 2 0 R >>",
                         ("<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join(f"{5 + 2 * i} 0 R" for i in range(n)), n)).encode(),
                         b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
                         b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
    for i, pg in enumerate(pages):
        footer = f"BT /F1 8 Tf 50 30 Td ({esc(f'FIKTIVES TESTDOKUMENT / FICTIONAL TEST DOCUMENT - {title} - {i + 1}/{n}')}) Tj ET"
        stream = "\n".join(pg + [footer]).encode("cp1252", errors="replace")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {6 + 2 * i} 0 R "
                    f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >>".encode())
        objs.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    objs.append(f"<< /Title ({esc(title)}) /Producer (PMS-Pilot upload-test generator) >>".encode("cp1252", errors="replace"))
    out, offs = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for o in offs:
        out += b"%010d 00000 n \n" % o
    out += b"trailer\n<< /Size %d /Root 1 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, len(objs), xref)
    return bytes(out)


# --------------------------------------------------------------------------------------------- "scanned" images (no text layer)
def scan_image(lines: list[str], seed: int, fax: bool = False):
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    def font(size, bold=False):
        for name in (("arialbd.ttf", "DejaVuSans-Bold.ttf") if bold else ("arial.ttf", "DejaVuSans.ttf")):
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                continue
        return ImageFont.load_default()

    rnd = random.Random(seed)
    img = Image.new("L", (1240, 1754), 250)
    dr = ImageDraw.Draw(img)
    y = 110
    for ln in lines:
        bold = ln.startswith("#")
        f = font(34 if ln.startswith("# ") else 26 if bold else 26, bold)
        dr.text((95 + rnd.randint(-2, 2), y), ln.lstrip("# "), fill=25, font=f)
        y += 48 if bold else 40
    if fax:
        dr.text((95, 35), f"FAX  {d(0)} 07:42  +44 0000 000000 (fictional)   p. 1/1", fill=60, font=font(20))
    else:
        pts = [(800 + i * 6, 1520 + int(18 * (-1) ** i * rnd.random())) for i in range(40)]
        dr.line(pts, fill=40, width=3)
        dr.rectangle((780, 1580, 1160, 1670), outline=90, width=3)
        dr.text((800, 1608), "Eingang PMS " + d(0), fill=90, font=font(26))
    for _ in range(2500):
        img.putpixel((rnd.randrange(1240), rnd.randrange(1754)), rnd.randint(120, 200))
    return img.rotate(-0.6 if fax else 0.8, fillcolor=245, resample=Image.BICUBIC).filter(ImageFilter.GaussianBlur(0.6))


# --------------------------------------------------------------------------------------------- documents
DOCS: dict[str, list[str]] = {}

DOCS["01_S02_Arztbrief_Stentthrombose_Tod_DE.pdf"] = [
    "# Klinikum Musterstadt (fiktiv) - Medizinische Klinik I, Kardiologie",
    "Musterallee 1, 99999 Musterstadt, Deutschland",
    "",
    f"An: Example Cardio-Ortho Ltd, Abteilung Vigilanz / PMS            Datum: {d(0)}",
    "",
    "## Meldung eines Vorkommnisses / Arztbrief (Todesfall)",
    "",
    "Patient: P-[pseudonymisiert], 68 Jahre, männlich",
    f"Aufnahme: {d(-2)}    Implantation: {d(-2)}    Ereignis: {d(-1)}    Tod: {d(-1)}",
    "",
    "## Betroffenes Produkt",
    "- Handelsname: Jelmoran DES (medikamentenfreisetzender Koronarstent), Modell JL-DES-3.0x18",
    "- UDI-DI: 05391234500024    Lot/Charge: JLD-2025-139",
    "- Hersteller: Example Cardio-Ortho Ltd (SRN IE-MF-000012345)",
    "",
    "## Diagnosen",
    "- Akuter Vorderwandinfarkt (STEMI) bei akuter Stent-Thrombose im RIVA",
    "- Z. n. PCI mit Implantation Jelmoran DES 3,0 x 18 mm in den proximalen RIVA am Vortag",
    "- Koronare 2-Gefäßerkrankung, arterielle Hypertonie, Hyperlipidämie",
    "",
    "## Verlauf",
    f"Elektive Aufnahme am {d(-2)} bei instabiler Angina pectoris. Koronarangiographie mit hochgradiger proximaler "
    "RIVA-Stenose, komplikationslose PCI mit Implantation eines Jelmoran DES (Lot JLD-2025-139). Gutes angiographisches "
    "Ergebnis, TIMI-III-Fluss. Antiplättchentherapie mit ASS 100 mg und Ticagrelor 2 x 90 mg, Gabe dokumentiert und "
    "laut Pflegeakte leitliniengerecht eingenommen.",
    f"Am Folgetag ({d(-1)}) um 06:10 Uhr akuter Thoraxschmerz, EKG mit ST-Hebungen V1-V5. Notfall-Koronarangiographie: "
    "thrombotischer Verschluss im Stent (akute Stent-Thrombose, ARC definite). Notfall-PCI mit Thrombusaspiration und "
    "Ballondilatation ohne Reperfusionserfolg. Kardiogener Schock, Reanimation. Der Patient verstarb um 08:35 Uhr.",
    "",
    "## Beurteilung",
    "Akute Stent-Thrombose innerhalb von 24 h nach Implantation mit tödlichem Ausgang. Unterexpansion oder Dissektion "
    "waren angiographisch nicht erkennbar. Ein Zusammenhang mit dem Produkt kann nicht ausgeschlossen werden. "
    "Das Explantat ist nicht verfügbar; Restmaterial derselben Charge (2 Stents) wurde in Quarantäne genommen. "
    "Eine Obduktion wurde von den Angehörigen abgelehnt.",
    "",
    "Outcome: Tod",
    "",
    "Mit freundlichen Grüßen",
    "Dr. med. K. Beispiel (fiktiv), Oberarzt Kardiologie / Beauftragter für Medizinproduktesicherheit",
]

DOCS["02_S11_Haendlermeldung_Stent_Duplikat_DE.pdf"] = [
    "# MedVertrieb Süd GmbH (fiktiv) - Händler / Distributor",
    "Weiterleitung einer Beschwerde gemäß Art. 14 Abs. 2 MDR",
    "",
    f"An: Example Cardio-Ortho Ltd, PMS      Weiterleitung am: {d(0)}      Unser Zeichen: MVS-VIG-{T.year}-0417",
    "",
    "## Weitergeleitete Beschwerde / Vorkommnis",
    "Meldende Stelle: Klinikum Musterstadt, Kardiologie (telefonisch über Einkauf/OP-Lager)",
    f"Datum des Ereignisses: {d(-1)}        Land: Deutschland",
    "",
    "Produkt: Jelmoran DES, UDI-DI 05391234500024, Lot JLD-2025-139 (Lieferschein LS-88213)",
    "",
    "Beschreibung (Angaben der Klinik): Bei einem 68-jährigen männlichen Patienten ist es am Tag nach der "
    "Implantation des Jelmoran DES zu einer Stent-Thrombose mit Herzinfarkt gekommen. Trotz Notfalleingriff ist der "
    "Patient verstorben. Die Klinik hat 2 weitere Stents derselben Charge gesperrt und um Abholung gebeten.",
    "",
    "Weitere Angaben (Medikation, Angiographie) liegen dem Händler nicht vor; die Klinik meldet direkt an den Hersteller.",
    "",
    "## Maßnahmen Händler",
    "- Rücknahme der 2 gesperrten Stents (Lot JLD-2025-139) veranlasst",
    "- Keine weiteren Beschwerden zu dieser Charge im eigenen Vertriebsgebiet bekannt",
    "",
    "Ansprechpartner: Qualitätsmanagement MedVertrieb Süd (fiktiv), qm@medvertrieb.example",
]

DOCS["03_Discharge_Letter_TAVI_Valve_Thrombosis_IE_EN.pdf"] = [
    "# St. Example's University Hospital Dublin (fictional) - Department of Cardiology",
    "",
    f"To: Example Cardio-Ortho Ltd, Vigilance Unit             Date: {d(0, 'en')}",
    "",
    "## Discharge Summary / Adverse Incident Notification",
    "Patient: P-[pseudonymised], 79 years, female       MRN: [redacted]",
    f"Admission: {d(-6, 'en')}       Discharge: {d(-1, 'en')}",
    "",
    "## Device",
    "- AortaValve TX transcatheter aortic valve, model AVTX-26",
    "- UDI-DI 05391234500017, Lot AVTX-2025-047, implanted 4 months ago (transfemoral TAVI)",
    "",
    "## Clinical course",
    f"Presented on {d(-6, 'en')} with progressive exertional dyspnoea (NYHA III). Transthoracic and transoesophageal "
    "echocardiography showed hypoattenuated leaflet thickening with reduced leaflet motion and a mean transvalvular "
    "gradient of 38 mmHg (post-implant baseline 9 mmHg), consistent with clinical valve thrombosis. "
    "CT confirmed leaflet thrombus on two cusps. She was on single antiplatelet therapy (aspirin) per protocol. "
    "Admitted for anticoagulation (IV heparin, then apixaban). Gradient fell to 16 mmHg after 5 days; symptoms improved. "
    "No embolic event. No surgical reintervention required.",
    "",
    "## Assessment",
    "Clinical leaflet thrombosis of AortaValve TX requiring hospitalisation and medical intervention to prevent "
    "permanent impairment. Relationship to the device: possible. Valve thrombosis is listed in the IFU; the time course "
    "and severity are being reviewed. Incident reported to the manufacturer; reporter informed HPRA.",
    "",
    "Outcome: recovering, discharged home on apixaban",
    "",
    "Dr. A. Example (fictional), Consultant Cardiologist",
]

DOCS["05_Literatur_Fallbericht_Gelvaro_Schaftbruch_EN.pdf"] = [
    "# Journal of Fictional Arthroplasty Case Reports (fictional) - Case Report",
    f"J Fict Arthroplasty Case Rep. {T.year};7(4):e1123. doi:10.0000/jfacr.{T.year}.1123   Published online {d(-9, 'en')}",
    "",
    "## Early fatigue fracture of a cementless hip stem neck: a case report",
    "Authors: M. Sample, L. Placeholder, R. Example (fictional), Department of Orthopaedics, Example Hospital, Austria",
    "",
    "## Abstract",
    "Background: Fatigue fractures of modern titanium femoral stems are rare. We report an early neck fracture of an "
    "Gelvaro Pro stem (Example Cardio-Ortho Ltd; UDI-DI 05391234500031, lot GLVR-2025-015).",
    "Case presentation: A 63-year-old male (BMI 31) underwent uncemented primary THA for osteoarthritis. Eleven months "
    f"later ({d(-40, 'en')}) he experienced sudden groin pain while climbing stairs without trauma and was unable to bear "
    "weight. Radiographs showed a complete fracture at the stem neck-body junction. He underwent revision surgery with "
    "stem exchange via extended trochanteric osteotomy; recovery was uneventful at 6 weeks.",
    "Retrieval analysis: Scanning electron microscopy showed beach marks originating at the anterolateral neck surface, "
    "consistent with high-cycle fatigue. No material inclusions were identified. Component sizing was appropriate.",
    "Conclusion: Early stem fracture may occur even in the absence of classic risk factors. Surgeons should report such "
    "events to the manufacturer.",
    "",
    "## Keywords",
    "total hip arthroplasty; stem fracture; fatigue; revision; Gelvaro Pro",
    "",
    "## Conflict of interest / Ethics",
    "None declared. Patient consent obtained; all data anonymised. (Fictional article for PMS pilot testing.)",
]

DOCS["06_Literatur_Registerstudie_Lorvinta_Kohorte_EN.pdf"] = [
    "# European Fictional Joint Registry Quarterly (fictional) - Original Article",
    f"Eur Fict Joint Regist Q. {T.year};12(3):201-214. doi:10.0000/efjrq.{T.year}.0312   Published {d(-21, 'en')}",
    "",
    "## Mid-term survivorship of contemporary cruciate-retaining total knee systems: a multinational registry cohort",
    "Authors: J. Registry, A. Cohort, P. Statistic (fictional), on behalf of the Fictional Arthroplasty Registry Group",
    "",
    "## Abstract",
    "Objective: To compare 3-year all-cause revision rates of cruciate-retaining (CR) total knee arthroplasty (TKA) "
    "systems in a multinational registry.",
    "Methods: Retrospective cohort, 2021-2024, n = 61,408 primary TKA from 4 national registries (IE, DE, AT, NL). "
    "Kaplan-Meier survivorship with revision for any reason as endpoint; Cox regression adjusted for age, sex, BMI, "
    "ASA grade and hospital volume. No individual patient-level case descriptions are reported.",
    "Results: Lorvinta CR (Example Cardio-Ortho Ltd, UDI-DI 05391234500048, n = 4,812) 3-year revision rate "
    "3.1% (95% CI 2.6-3.7) versus 2.6% (2.4-2.8) for the pooled class; adjusted HR 1.14 (0.96-1.35, p = 0.13). Leading "
    "causes of revision across all systems: aseptic loosening (34%), infection (27%), instability (15%). For Lorvinta "
    "aseptic loosening accounted for 41% of revisions. No device-specific failure mode was identified.",
    "Conclusion: Revision rates were within the expected range for the class, with a non-significant trend towards "
    "more aseptic loosening for one system. Continued registry surveillance is recommended.",
    "",
    "## Notes for the reader",
    "Aggregate registry data only. No individual incident; no patient-identifiable information. (Fictional article.)",
]

DOCS["07_EUDAMED_FSN_Wettbewerber_Koronarstent_EN.pdf"] = [
    "# EUDAMED - Vigilance - Field Safety Notice (FSN) - public view (fictional export)",
    f"FSCA reference: FSCA-DE-{T.year}-000873    FSN published: {d(-5, 'en')}    Competent authority: BfArM (DE) [fictional]",
    "",
    "## Manufacturer (not Example Cardio-Ortho)",
    "Name: Nordlicht Vascular Systems GmbH (fictional)       SRN: DE-MF-000077788 (fictional)",
    "",
    "## Device(s) concerned",
    "- Trade name: NordFlow SES sirolimus-eluting coronary stent system (fictional), Class III",
    "- Basic UDI-DI: 4260000NFSESXY (fictional)      EMDN: P0704030102 (coronary drug-eluting stents)",
    "- Affected lots: NF-24-118 to NF-24-131, distributed in DE, AT, IE, NL, GB",
    "",
    "## Type of action: Advisory notice and recall of affected lots",
    "Description of the problem: Increased reports of acute and subacute stent thrombosis (within 30 days) linked to a "
    "polymer coating non-uniformity introduced by a supplier change of the coating solvent. Root cause: incomplete "
    "solvent evaporation leading to localized coating webbing and impaired endothelialisation.",
    "Number of reported incidents: 14 (3 deaths) in the affected lots; rate 0.42% vs 0.11% historic.",
    "",
    "## Advice on action to be taken by users",
    "- Quarantine and return unused stents of the affected lots.",
    "- Patients already implanted: no prophylactic intervention; ensure adherence to DAPT for 12 months.",
    "",
    "## Note",
    "This notice concerns a device of another manufacturer (same device class and EMDN code as Jelmoran DES). "
    "It contains no individual incident involving an Example Cardio-Ortho device.",
]

DOCS["08_EUDAMED_MIR_Export_TAVI_Migration_FR_EN.pdf"] = [
    "# EUDAMED - Vigilance - Manufacturer Incident Report (MIR 7.3.1) - export (fictional)",
    f"Export generated: {d(0, 'iso')}T08:12:44Z     Forwarded by: ANSM (FR) competent authority [fictional]",
    f"CA reference: ANSM-MV-{T.year}-004521     Report type: Initial (user report forwarded by CA, Art. 87(11) MDR)",
    "",
    "## Section 1 - Administrative information",
    f"1.1 Date of this report: {d(0, 'iso')}       1.2 Reporter: Healthcare professional (hospital), France",
    f"1.3 Date manufacturer became aware: {d(0, 'iso')}       1.4 Type of report: Serious incident",
    "",
    "## Section 2 - Manufacturer / device",
    "2.1 Manufacturer: Example Cardio-Ortho Ltd, SRN IE-MF-000012345",
    "2.2 Basic UDI-DI: B-UDI-IEMF-AVTX     UDI-DI: 05391234500017     Model: AVTX-26",
    "2.3 Trade name: AortaValve TX     Lot: AVTX-2025-058     Certificate: NB9901-TD-2024-0101",
    "",
    "## Section 3 - Incident information",
    f"3.1 Incident date: {d(-3, 'iso')}       3.2 Country: FR       3.3 Health impact: Serious deterioration of state of health",
    "3.4 Description: 84-year-old female patient. Transfemoral TAVI with AortaValve TX 26 mm. On day 1 after implantation "
    "sudden haemodynamic deterioration; echocardiography showed embolisation/migration of the valve into the ascending "
    "aorta. Life-threatening; emergency conversion to open surgery with valve removal and surgical AVR. ICU stay 6 days.",
    "3.5 Patient outcome: recovering.   3.6 Device available for analysis: yes (explanted, sent to manufacturer).",
    "3.7 IMDRF codes (reporter): A0401 (device migration), E0612 (haemodynamic instability), F1905 (surgical intervention)",
    "",
    "## Section 4 - Initial comments of the reporter",
    "Annulus sizing per CT was within IFU range; correct deployment height documented. Cause unknown.",
    "",
    "Status in EUDAMED: received - awaiting manufacturer assessment (fictional data, PMS pilot test).",
]

ICD_SCAN = [
    "# Herzzentrum Beispielau (fiktiv) - Rhythmologie",
    "Kurzarztbrief / Meldung an Hersteller",
    "",
    f"Datum: {d(0)}",
    "Patient: P-[pseudonymisiert], 66 Jahre, männlich",
    "",
    "## Produkt",
    "Dunvoral ICD, UDI-DI 05391234500062",
    "Lot DVL-2505-033, implantiert vor 13 Monaten",
    "",
    "## Befund",
    f"Fernabfrage am {d(-2)}: unerwartete Batterie-",
    "Frühentladung, ERI-Status erreicht (erwartete",
    "Laufzeit > 8 Jahre). Ladezeit verlängert.",
    "Stationäre Aufnahme zur Rhythmusüberwachung,",
    f"Aggregatwechsel am {d(-1)} komplikationslos.",
    "Keine Schockabgabe im Beobachtungszeitraum.",
    "",
    "## Beurteilung",
    "Produktfehler wahrscheinlich (vorzeitige",
    "Batterieerschöpfung). Explantat wird an den",
    "Hersteller zur Analyse gesandt.",
    "",
    "Outcome: Aggregatwechsel, stabil",
    "",
    "Dr. med. B. Muster (fiktiv)",
]

GB_FAX = [
    "# Spinal Unit - Example General Hospital (fictional)",
    "Urgent: adverse incident - manufacturer notification",
    "",
    f"Date: {d(0, 'en')}",
    "Patient: P-[pseudonymised], 47 y, female",
    "",
    "Device: SpinaDisc C cervical disc prosthesis",
    "UDI-DI 05391234500055   Lot SDC-2025-012",
    "Implanted 6 months ago (C5/6)",
    "",
    f"Event {d(-2, 'en')}: progressive dysphagia and",
    "neck pain. X-ray/CT: anterior migration of the",
    "prosthesis by 4 mm. Admitted, revision surgery",
    "with explantation and anterior fusion.",
    "",
    "Outcome: recovering after revision",
    "Reported to MHRA (Yellow Card) by the hospital.",
    "",
    "Mr. S. Example (fictional), Consultant Spinal Surgeon",
]

if __name__ == "__main__":
    for name, lines in DOCS.items():
        (OUT / name).write_bytes(pdf(lines, name.rsplit(".", 1)[0]))
    scan_image(ICD_SCAN, seed=4).convert("RGB").save(OUT / "04_Kurzbrief_ICD_Batterie_SCAN_DE.pdf", "PDF", resolution=150, quality=80)
    scan_image(GB_FAX, seed=9, fax=True).save(OUT / "09_Fax_SpinaDisc_Migration_GB_EN.png", optimize=True)
    print(f"generated {len(DOCS) + 2} documents in {OUT} (today={T})")
