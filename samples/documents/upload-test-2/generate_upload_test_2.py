"""Generates the second upload test set (fictional documents, patterned on real public references) for the UI upload
(POST /api/signals/upload).

    python samples/documents/upload-test-2/generate_upload_test_2.py [--today YYYY-MM-DD]

All dates are relative to --today (default: today), so regenerate before a demo to keep deadlines current.
Only uses seed devices/lots (backend/app/seed_data/devices.json). No real manufacturer, patient or product data:
the real references listed in README.md were used as *patterns* only (failure modes, document structure).
"""
from __future__ import annotations

import argparse
import random
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import format_datetime
from pathlib import Path

OUT = Path(__file__).resolve().parent

p = argparse.ArgumentParser()
p.add_argument("--today", default=date.today().isoformat())
T = date.fromisoformat(p.parse_args().today)


def d(days: int, fmt: str = "de") -> str:
    x = T + timedelta(days=days)
    return {"de": x.strftime("%d.%m.%Y"), "en": x.strftime("%d %B %Y"), "fr": x.strftime("%d/%m/%Y")}.get(fmt, x.isoformat())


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
    objs.append(f"<< /Title ({esc(title)}) /Producer (PMS-Pilot upload-test-2 generator) >>".encode("cp1252", errors="replace"))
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


# --------------------------------------------------------------------------------------------- handwritten scan (no text layer)
def handwritten_scan(lines: list[str], seed: int):
    """Printed form header, 'handwritten' body (script font with jitter), stamp; rasterised, so no text layer."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    def font(names, size):
        for name in names:
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                continue
        return ImageFont.load_default()

    hand = ("Inkfree.ttf", "segoepr.ttf", "comic.ttf", "DejaVuSans-Oblique.ttf")
    rnd = random.Random(seed)
    img = Image.new("L", (1240, 1754), 248)
    dr = ImageDraw.Draw(img)
    dr.rectangle((70, 60, 1170, 200), outline=60, width=3)
    dr.text((95, 80), "Klinikum Beispieltal (fiktiv) - Kardiologie / Device-Ambulanz", fill=30,
            font=font(("arialbd.ttf", "DejaVuSans-Bold.ttf"), 30))
    dr.text((95, 130), "Formblatt: Meldung Produktproblem an Hersteller (handschriftlich auszufüllen)", fill=50,
            font=font(("arial.ttf", "DejaVuSans.ttf"), 24))
    for i in range(27):
        dr.line((90, 290 + i * 46, 1150, 290 + i * 46), fill=200, width=1)
    y = 252
    for ln in lines:
        dr.text((100 + rnd.randint(-6, 6), y + rnd.randint(-3, 3)), ln, fill=rnd.randint(20, 55),
                font=font(hand, 34 + rnd.randint(-2, 2)))
        y += 46
    pts = [(820 + i * 7, 1560 + int(20 * (-1) ** i * rnd.random())) for i in range(36)]
    dr.line(pts, fill=35, width=3)
    dr.ellipse((140, 1500, 480, 1660), outline=110, width=4)
    dr.text((178, 1565), "EINGANG PMS " + d(0), fill=110, font=font(("arialbd.ttf", "DejaVuSans-Bold.ttf"), 22))
    for _ in range(3000):
        img.putpixel((rnd.randrange(1240), rnd.randrange(1754)), rnd.randint(120, 210))
    return img.rotate(1.1, fillcolor=240, resample=Image.BICUBIC).filter(ImageFilter.GaussianBlur(0.7))


# --------------------------------------------------------------------------------------------- documents
PDFS: dict[str, list[str]] = {}

# ---- SPHT cluster Dunvoral ICD lot DVL-2507-018 (documents 01-03; pattern: lithium-cluster battery depletion advisories)
PDFS["01_Arztbrief_ICD_Batterie_Cluster1_IE_EN.pdf"] = [
    "# Example University Hospital Cork (fictional) - Cardiac Electrophysiology",
    "",
    f"To: Example Cardio-Ortho Ltd, Vigilance / PMS                     Date: {d(0, 'en')}",
    "",
    "## Clinical letter / adverse incident notification",
    "Patient: P-[pseudonymised], 58 years, male       MRN: [redacted]",
    f"Admission: {d(-20, 'en')}       Discharge: {d(-17, 'en')}",
    "",
    "## Device",
    "- Dunvoral ICD, single chamber, model DVL-ICD-VR, UDI-DI 05391234500062",
    "- Lot DVL-2507-018, implanted 11 months ago (secondary prevention after VT)",
    "",
    "## Course",
    f"Remote monitoring transmitted an Elective Replacement Indicator (ERI) alert on {d(-21, 'en')}. Expected longevity at "
    "the last in-clinic check 3 months earlier was > 9 years. The patient was called in the next morning; interrogation "
    f"on {d(-20, 'en')} showed the battery already at End of Service (EOS), capacitor charge time prolonged to 28 s and "
    "loss of high-voltage therapy capability. He reported dizziness and one near-syncope the previous evening.",
    "He was admitted with continuous ECG monitoring and a wearable defibrillator; generator replacement was performed "
    f"as an urgent procedure on {d(-19, 'en')} without complications. The explanted generator was returned to the "
    "manufacturer (returns kit RK-[redacted]).",
    "",
    "## Assessment",
    "Rapid, premature battery depletion within < 24 h after ERI, with loss of life-saving shock therapy. Device "
    "malfunction is likely. Serious deterioration in state of health (hospitalisation, urgent surgical intervention). "
    "Not described as an expected side-effect in the IFU.",
    "",
    "Outcome: generator exchanged, stable, discharged home",
    "",
    "Dr. N. Example (fictional), Consultant Electrophysiologist",
]

PDFS["02_Device_Ambulanz_ICD_Batterie_Cluster2_DE.pdf"] = [
    "# Universitäres Herzzentrum Beispielufer (fiktiv) - Device-Ambulanz",
    "Rheinuferweg 7, 99998 Beispielstadt, Deutschland",
    "",
    f"An: Example Cardio-Ortho Ltd, Vigilanz             Datum: {d(0)}",
    "",
    "## Meldung Vorkommnis: vorzeitige Batterieerschöpfung ICD",
    "Patientin: P-[pseudonymisiert], 77 Jahre, weiblich, schrittmacherabhängig (AV-Block III)",
    "",
    "## Produkt",
    "- Dunvoral ICD (DVL-ICD-VR), UDI-DI 05391234500062, Lot/Charge DVL-2507-018",
    "- Implantation vor 9 Monaten",
    "",
    "## Verlauf",
    f"Am {d(-13)} ERI-Alarm über Telemonitoring. Bei Vorstellung am Folgetag ({d(-12)}) war das Aggregat bereits "
    "vollständig erschöpft, keine effektive Stimulation mehr. Die Patientin war mit Bradykardie (28/min) und Synkope "
    "zu Hause gestürzt (Platzwunde Stirn). Notfallmäßige temporäre Schrittmacherstimulation, am selben Tag "
    "Aggregatwechsel. Im Vorbefund 4 Monate zuvor Restlaufzeit > 8 Jahre.",
    "",
    "## Beurteilung",
    "Unerwartete, rasche Batterieerschöpfung ohne die übliche Vorwarnzeit von ca. 3 Monaten. Bei einer "
    "schrittmacherabhängigen Patientin lebensbedrohlich. Uns ist ein weiterer Fall derselben Charge aus einer "
    "irischen Klinik über den Außendienst bekannt geworden. Explantat wird zur Analyse eingesandt.",
    "",
    "Outcome: Aggregatwechsel, Patientin stabil, stationäre Überwachung 2 Tage",
    "",
    "PD Dr. med. F. Platzhalter (fiktiv), Leiter Device-Ambulanz",
]

CLUSTER3_HANDWRITTEN = [
    f"Datum: {d(0)}     Meldende(r): Dr. H. Beispiel (fiktiv)",
    "Pat.: P-[pseud.], 74 J., männl.",
    "Produkt: Dunvoral ICD  DVL-ICD-VR",
    "UDI-DI 05391234500062   Lot DVL-2507-018",
    "impl. vor ca. 12 Mon.",
    "",
    f"Ereignis {d(-4)}: Pat. tot zu Hause aufgefunden.",
    f"ERI-Alarm Telemonitoring am {d(-6)} - Termin",
    "für Folgewoche vergeben (!).",
    "Post-mortem-Abfrage: Batterie erschöpft,",
    "VF-Episode erkannt, KEIN Schock abgegeben",
    "(Ladekondensator nicht geladen).",
    "",
    "Beurteilung: Tod, Produktversagen wahrscheinl.",
    "3. Fall dieser Charge, der uns bekannt ist (!)",
    "-> V.a. Serienfehler Batterie, bitte dringend",
    "Rückmeldung / Sicherheitsmaßnahme prüfen.",
    "Explantat liegt in Pathologie, wird gesandt.",
    "",
    "Outcome: TOD",
]

# ---- Literature
PDFS["04_Literatur_Fallbericht_SpinaDisc_Migration_EN.pdf"] = [
    "# Fictional Journal of Spine Case Reports - Case Report",
    f"Fict J Spine Case Rep. {T.year};9(2):e2047. doi:10.0000/fjscr.{T.year}.2047   Published online {d(-6, 'en')}",
    "",
    "## Late anterior migration of a cervical disc prosthesis presenting with progressive dysphagia",
    "Authors: E. Sample, T. Placeholder (fictional), Department of Neurosurgery, Example University Hospital, Belgium",
    "",
    "## Abstract",
    "Background: Implant migration is a recognised but uncommon complication of cervical disc arthroplasty (CDA). Late "
    "anterior migration may cause dysphagia or oesophageal injury.",
    "Case presentation: A 52-year-old woman underwent single-level C5/6 CDA with a SpinaDisc C prosthesis (Example "
    "Cardio-Ortho Ltd; UDI-DI 05391234500055; lot SDC-2025-005). Fourteen months later she presented with "
    "progressive dysphagia and globus sensation without trauma. Lateral radiographs and CT showed 5 mm anterior "
    "translation of the prosthesis with keel lucency. Oesophagoscopy showed mucosal irritation without perforation. "
    f"Revision surgery on {d(-35, 'en')} with explantation and anterior cervical discectomy and fusion was uneventful.",
    "Retrieval: no fracture of the endplates; partial absence of bony on-growth on the superior endplate coating.",
    "Conclusion: Patients with dysphagia after CDA should undergo early imaging. The case was reported to the manufacturer "
    "and the national competent authority.",
    "",
    "## Keywords",
    "cervical disc arthroplasty; migration; dysphagia; revision; SpinaDisc C",
    "",
    "Ethics: patient consent obtained; data anonymised. (Fictional article for PMS pilot testing.)",
]

PDFS["05_Literatur_Registerkohorte_Gelvaro_Schaftbruch_EN.pdf"] = [
    "# Fictional Arthroplasty Registry Report - Implant Outlier Supplement (fictional)",
    f"Fict Arthroplasty Regist Rep. {T.year};18(S2):45-58. doi:10.0000/farr.{T.year}.s245   Published {d(-14, 'en')}",
    "",
    "## Early femoral stem fractures in uncemented primary THA: registry cohort analysis and outlier notification",
    "Authors: Fictional Registry Steering Committee; statistical analysis by A. Hazard, K. Survival (fictional)",
    "",
    "## Abstract",
    "Objective: To identify stem brands with higher-than-expected early revision for implant fracture.",
    "Methods: Prospective national registry cohort (fictional), primary uncemented THA 2023-2025, n = 112,604. "
    "Cumulative revision for 'implant fracture (stem)' at 2 years; observed/expected ratios with funnel-plot outlier "
    "detection (3 SD). Aggregate data only; no individual case descriptions.",
    "Results: Overall 2-year stem-fracture revision 0.05% (95% CI 0.04-0.07). Gelvaro Pro (Example Cardio-Ortho "
    "Ltd, UDI-DI 05391234500031; n = 6,930) 0.38% (0.25-0.55), O/E 7.6, above the 3 SD control limit. "
    "26 fractures, 21 located at the neck-body junction; median time to fracture 10 months; 17 of 26 in stems "
    "from production lots GLVR-2025-015 and GLVR-2025-033 (registry lot field completeness 71%).",
    "Conclusion: Gelvaro Pro has been flagged as a statistical outlier for early stem fracture. The manufacturer and "
    "competent authorities have been notified; root-cause investigation is recommended.",
    "",
    "## Registry note",
    "Outlier notification per registry governance. Aggregate data only. (Fictional article for PMS pilot testing.)",
]

PDFS["06_Literatur_Review_Lorvinta_Tibia_Debonding_EN.pdf"] = [
    "# Fictional Knee Surgery Reviews - Systematic Review and Meta-analysis",
    f"Fict Knee Surg Rev. {T.year};21(5):311-327. doi:10.0000/fksr.{T.year}.0311   Published {d(-28, 'en')}",
    "",
    "## Tibial implant-cement interface debonding after cemented cruciate-retaining TKA: a systematic review",
    "Authors: O. Review, M. Analysis, S. Forest (fictional), Example Institute for Evidence-Based Orthopaedics, Ireland",
    "",
    "## Abstract",
    "Background: Early aseptic loosening due to debonding at the tibial implant-cement interface has been reported "
    "for several contemporary TKA designs.",
    "Methods: Systematic search (MEDLINE, Embase, registries) to 6 months before publication; 23 studies, 41,250 knees, "
    "9 designs. Random-effects meta-analysis of 3-year revision for tibial debonding. PRISMA; risk of bias ROBINS-I.",
    "Results: Pooled tibial debonding revision 0.6% (0.4-0.8). Lorvinta CR (Example Cardio-Ortho Ltd, "
    "UDI-DI 05391234500048; 4 studies, 3,904 knees) 1.9% (1.3-2.7), I2 = 38%. Subgroup: high-viscosity cement 3.2% vs "
    "0.9% with medium-viscosity cement; smooth tibial baseplate undersurface was a common design feature among "
    "designs above the pooled rate.",
    "Conclusion: A design- and cement-related signal for early tibial debonding exists for one system (Lorvinta CR). "
    "We recommend manufacturers review cementing instructions in the IFU and registries monitor this failure mode.",
    "",
    "Funding: none. Conflicts: none. (Fictional article for PMS pilot testing - no individual patient data.)",
]

# ---- Authority / EUDAMED
PDFS["07_FSN_Wettbewerber_ICD_Batterie_FR_DE_EN.pdf"] = [
    "# AVIS DE SECURITE URGENT / DRINGENDE SICHERHEITSINFORMATION / URGENT FIELD SAFETY NOTICE",
    f"Publication ANSM / Swissmedic / BfArM {d(-3, 'fr')} - Réf. FSCA-FR-{T.year}-00219 (fictif / fiktiv / fictional)",
    "",
    "## Fabricant / Hersteller / Manufacturer (not Example Cardio-Ortho)",
    "Lumen Rythmologie SAS (fictif), Lyon, France - SRN FR-MF-000044411 (fictif)",
    "",
    "## Dispositifs concernés / Betroffene Produkte",
    "Défibrillateurs automatiques implantables LUMEN-D VR/DR (fictif), classe III, EMDN J0105010101.",
    "Numéros de série fabriqués avant mars 2025 avec cellules lithium/SVO du fournisseur 'Example Battery Industries' (fictif).",
    "",
    "## FR - Description du problème",
    "Une formation de dépôts de lithium ('lithium clusters') dans la cellule peut provoquer un court-circuit interne et "
    "un épuisement prématuré et rapide de la batterie, parfois en moins de 24 heures après l'indicateur de remplacement "
    "électif (ERI). 47 dispositifs retournés, 2 décès signalés dans le monde.",
    "",
    "## DE - Beschreibung des Problems",
    "Lithium-Ablagerungen in der Batteriezelle können zu einem internen Kurzschluss und zu einer raschen vorzeitigen "
    "Batterieerschöpfung führen, teils innerhalb von 24 Stunden nach dem ERI-Hinweis. Bei schrittmacherabhängigen "
    "Patienten oder Patienten mit hohem Schockbedarf besteht Lebensgefahr.",
    "",
    "## EN - Actions to be taken by the user",
    "- Respond to any ERI alert within 24 hours; schedule generator replacement immediately.",
    "- Enable remote monitoring alerts; no prophylactic replacement unless pacemaker-dependent.",
    "",
    "## Note / Hinweis",
    "Le fournisseur Example Battery Industries livre également d'autres fabricants de DAI. / Der Zulieferer beliefert auch andere "
    "ICD-Hersteller. This notice contains no incident involving an Example Cardio-Ortho device.",
]

PDFS["08_HPRA_Auskunftsersuchen_TAVI_Migration_IE_EN.pdf"] = [
    "# Health Products Regulatory Authority - Medical Devices Vigilance (fictional letter)",
    "Example Street, Dublin 2 (fictional address)",
    "",
    f"To: PRRC, Example Cardio-Ortho Ltd (SRN IE-MF-000012345)          Date: {d(0, 'en')}",
    f"Our reference: HPRA-VIG-{T.year}-01877 (fictional)",
    "",
    "## Request for information - AortaValve TX (UDI-DI 05391234500017) - valve migration / embolisation",
    "The HPRA has been informed via the MHRA (Northern Ireland) and the ANSM (France) of serious incidents describing "
    "early post-procedural migration of AortaValve TX into the ascending aorta, both involving lot AVTX-2025-058. "
    "Published registry data report peri-procedural transcatheter valve embolisation/migration in about 1% of TAVI "
    "procedures; the HPRA wishes to understand whether the observed reports exceed the expected rate.",
    "",
    "## Under Article 89 MDR you are requested to provide",
    "1. All serious incidents and non-serious incidents of migration/embolisation for AortaValve TX in the last 24 months, "
    "per lot, with sales/implant denominators.",
    "2. Your trend analysis per the PMS plan, and whether Art. 88 MDR trend reporting is warranted.",
    "3. Status of the investigation (explant analysis, sizing/deployment instructions in the IFU).",
    "4. Any planned field safety corrective action.",
    "",
    f"Please respond by {d(10, 'en')} (10 calendar days) to the HPRA Medical Devices Vigilance team quoting the reference above.",
    "",
    "Yours sincerely, Medical Devices Vigilance Officer (fictional)",
    "Note: this letter does not report a new individual incident.",
]

PDFS["09_EUDAMED_MIR_Export_Legacy_ICD_MDD_DE_EN.pdf"] = [
    "# EUDAMED - Vigilance - Manufacturer Incident Report (MIR 7.3.1) - export (fictional)",
    f"Export generated: {d(0, 'iso')}T09:41:02Z     Forwarded by: BfArM (DE) competent authority [fictional]",
    f"CA reference: BfArM-{T.year}-0045217     Report type: Initial (user report forwarded by CA, Art. 87(11) MDR)",
    "",
    "## Section 1 - Administrative information",
    f"1.1 Date of this report: {d(0, 'iso')}      1.2 Reporter: Healthcare professional (hospital), Germany",
    f"1.3 Date manufacturer became aware: {d(0, 'iso')}      1.4 Type of report: Serious incident",
    "",
    "## Section 2 - Manufacturer / device",
    "2.1 Manufacturer: Example Cardio-Ortho Ltd, SRN IE-MF-000012345",
    "2.2 Basic UDI-DI: B-UDI-IEMF-DVLICD-MDD   UDI-DI: 05391234500079   Model: DVL-ICD-VR-L",
    "2.3 Trade name: Dunvoral ICD (legacy device, certificate under the former directive; Art. 120 MDR)",
    "2.4 Lot/Serial: DVL-1910-005     Certificate: NB9901-MDD-2019-0042",
    "",
    "## Section 3 - Incident information",
    f"3.1 Incident date: {d(-5, 'iso')}       3.2 Country: DE       3.3 Health impact: Serious deterioration of state of health",
    "3.4 Description (original DE): 69-jähriger Patient, ICD seit 6 Jahren implantiert. Patient bemerkte Wärmegefühl "
    "in der Aggregattasche, Abfrage: rasche Batterieentladung binnen 48 h, niederohmiger Strompfad im Schaltkreis "
    "vermutet. Herzfrequenz 38/min, Dyspnoe. Stationäre Aufnahme, vorzeitiger Aggregatwechsel.",
    "3.4 Description (EN translation): 69-year-old male, ICD implanted 6 years ago. Pocket heating, rapid battery "
    "depletion within 48 h, suspected low-resistance current path in a circuit component. Heart rate 38 bpm, "
    "dyspnoea. Hospitalised, early generator explant.",
    "3.5 Patient outcome: recovering.   3.6 Device available: yes (returned to manufacturer).",
    "3.7 IMDRF codes (reporter): A0705 (battery problem), A1005 (overheating), E060104 (bradycardia), F1905 (device replacement)",
    "",
    "Status in EUDAMED: received - awaiting manufacturer assessment (fictional data, PMS pilot test).",
]

# ---- GB vs NI split (same lot, same failure mode, different legal route)
PDFS["10_Incident_Report_Gelvaro_Schaftbruch_GB_EN.pdf"] = [
    "# Example Orthopaedic Centre, Leeds (fictional) - Adverse Incident Report to Manufacturer",
    "",
    f"To: Example Cardio-Ortho UK Ltd (UK Responsible Person, SRN GB-MF-000034567)     Date: {d(0, 'en')}",
    "Location of incident: England, United Kingdom (Great Britain)",
    "",
    "## Device",
    "Gelvaro Pro uncemented femoral stem, model GLVR-STEM-12, UDI-DI 05391234500031, Lot GLVR-2025-033 (UKCA/CE)",
    "",
    "## Incident",
    f"Patient P-[pseudonymised], 59 years, male, BMI 29, active. Primary THA 10 months ago. On {d(-3, 'en')} sudden "
    "thigh pain while walking, no fall. Radiographs: complete fracture of the stem at the neck-body junction. Revision "
    f"surgery with extended trochanteric osteotomy and long revision stem on {d(-1, 'en')}.",
    "",
    "## Assessment",
    "Implant fracture requiring revision surgery (serious deterioration, surgical intervention). Sizing and "
    "positioning were appropriate. Fragments retained for return. Hospital reported via MHRA Yellow Card.",
    "",
    "Outcome: post-revision, recovering",
    "Ms. J. Example (fictional), Consultant Orthopaedic Surgeon",
]

PDFS["11_Incident_Report_Gelvaro_Schaftbruch_NI_EN.pdf"] = [
    "# Belfast Example Hospital (fictional) - Trauma & Orthopaedics - Adverse Incident Report",
    "",
    f"To: Example Cardio-Ortho Ltd, Vigilance                         Date: {d(0, 'en')}",
    "Location of incident: Belfast, Northern Ireland (EU MDR applies under the Windsor Framework)",
    "",
    "## Device",
    "Gelvaro Pro uncemented femoral stem, model GLVR-STEM-12, UDI-DI 05391234500031, Lot GLVR-2025-033 (CE / UKNI)",
    "",
    "## Incident",
    f"Patient P-[pseudonymised], 64 years, female. Primary THA 12 months ago. On {d(-2, 'en')} sudden groin pain on "
    "standing up, unable to weight-bear. X-ray: fracture of the femoral stem at the neck-body junction. Revision "
    f"surgery on {d(-1, 'en')} (stem exchange via femoral window).",
    "",
    "## Assessment",
    "Fatigue-type implant fracture, no trauma. Serious deterioration requiring surgical intervention. A similar "
    "case at a hospital in England with the same lot has been discussed at a regional arthroplasty meeting.",
    "",
    "Outcome: recovering after revision",
    "Mr. D. Example (fictional), Consultant Orthopaedic Surgeon",
]

# ---- Edge cases
PDFS["14_Telefonnotiz_TAVI_unvollstaendig_DE.pdf"] = [
    "# Example Cardio-Ortho Ltd - Außendienst - Telefonnotiz (intern)",
    "",
    f"Datum: {d(0)}    Aufgenommen von: Außendienst Region Süd (fiktiv)",
    "",
    "## Notiz",
    "Anruf OP-Pflege einer Klinik im Raum München (Name der Klinik nicht genannt, Rückruf zugesagt).",
    "Bei einer TAVI mit AortaValve TX 'gab es Probleme beim Absetzen der Klappe'. Ob die Klappe implantiert wurde, "
    "welches Lot und was mit dem Patienten ist, war der Anruferin nicht bekannt. 'Arzt meldet sich.'",
    "",
    "## Fehlende Angaben",
    "- Klinik / Ansprechpartner, Patientendaten (Alter, Geschlecht), Ereignisdatum",
    "- Lot / Seriennummer, Größe, Zugangsweg",
    "- Gesundheitsfolgen (unbekannt), Produkt verfügbar? (unbekannt)",
    "",
    "Weiteres Vorgehen: Rückruf abwarten, Klinik über Vertrieb identifizieren.",
]

PDFS["15_Anwenderfehler_Stent_Ballonruptur_IE_EN.pdf"] = [
    "# St. Example's University Hospital Dublin (fictional) - Cath Lab - Product Complaint",
    "",
    f"To: Example Cardio-Ortho Ltd, Complaints / Vigilance            Date: {d(0, 'en')}",
    "",
    "## Device",
    "Jelmoran DES 3.0 x 18 mm (JL-DES-3.0x18), UDI-DI 05391234500024, Lot JLD-2025-161",
    "",
    "## Event description",
    f"During PCI of a calcified RCA lesion on {d(-2, 'en')} the stent was post-dilated with its own delivery balloon. "
    "The operator inflated to 24 atm (rated burst pressure on label and IFU: 16 atm) to improve expansion, contrary "
    "to the IFU. The balloon ruptured at 24 atm; the stent was fully deployed and well apposed (IVUS). The balloon "
    "was withdrawn intact. Procedure completed with a non-compliant balloon. No dissection, no perforation, no "
    "patient harm. The patient was discharged the next day as planned.",
    "",
    "## Hospital assessment",
    "The device performed as specified; the rupture occurred above the labelled rated burst pressure (abnormal use, "
    "not related to ergonomic features). Reported for information and complaint statistics only.",
    "",
    "Cath Lab Manager (fictional)",
]

# ---- Patient complaint (email, DE with an English quote)
EML_NAME = "12_Patientenbeschwerde_Lorvinta_DE.eml"


def patient_eml() -> bytes:
    m = EmailMessage()
    m["From"] = "Patient (pseudonymisiert) <patient.p-0007@example.invalid>"
    m["To"] = "Kundenservice Example Cardio-Ortho <service@cardio-ortho.example>"
    m["Subject"] = "Beschwerde: Knieprothese Lorvinta - Schmerzen und Klicken"
    m["Date"] = format_datetime(datetime(T.year, T.month, T.day, 7, 14, tzinfo=timezone.utc))
    m["Message-ID"] = f"<{T.isoformat()}.lorvinta.0007@example.invalid>"
    m.set_content(
        "Sehr geehrte Damen und Herren,\n\n"
        "vor 14 Monaten habe ich ein neues Kniegelenk (Lorvinta, links) bekommen. Laut Implantatpass: UDI-DI "
        "05391234500048, Charge LRV-2025-044. Seit etwa 3 Monaten habe ich beim Treppensteigen Schmerzen unter dem Knie "
        "und ein 'Klicken', manchmal fühlt sich das Knie instabil an. Gestürzt bin ich nicht.\n\n"
        f"Mein Orthopäde hat am {d(-9)} ein Röntgenbild gemacht und meinte, unter dem Schienbeinteil sei 'ein feiner "
        "Saum' zu sehen, man solle in 3 Monaten nochmal schauen. Eine Operation ist bisher nicht geplant. Ich nehme "
        "bei Bedarf Ibuprofen und mache Physiotherapie.\n\n"
        "In einem Forum habe ich gelesen: \"several people with this knee had the tibial part come loose\". Stimmt "
        "das? Ich mache mir Sorgen und möchte wissen, ob mit meiner Charge etwas nicht stimmt.\n\n"
        "Mit freundlichen Grüßen\nP-0007 (Name dem Hersteller bekannt, hier pseudonymisiert)\n\n"
        "-- \nFiktive Testnachricht für den PMS-Pilot. Keine echten Personendaten.\n"
    )
    return bytes(m)


# ---- Social media / forum post (plain text)
FORUM_NAME = "13_Forum_Post_Jelmoran_Stent_EN.txt"


def forum_post() -> str:
    return (
        "HeartHealthTalk Community Forum (fictional) > Stents & Angioplasty > Thread #48213\n"
        f"Exported: {d(0, 'iso')}  |  public post, username pseudonymised\n\n"
        "Title: Anyone else had a clot in a Jelmoran stent?? #Jelmoran #stent #DES\n"
        f"Posted by user 'w***_dad' on {d(-1, 'en')}:\n\n"
        "My dad (70s) had a Jelmoran stent put in about 3 weeks ago somewhere in Munster. Last weekend he had chest "
        "pain again and they said the stent had 'clotted' and had to open it again. He is ok now, back home. "
        "A nurse said 'we've seen a couple of these lately'. I read there was a recall for a different brand "
        "of stent because of the coating - is Jelmoran affected too?? Don't know the lot number, the card is "
        "at his house.\n\n"
        "Reply by 'cardio_nurse_ie' (unverified):\n"
        "Stent thrombosis can happen with any stent, especially if blood thinners are missed. Report it to the "
        "manufacturer and HPRA so they can look into it.\n\n"
        "Reply by 'w***_dad':\n"
        "He says he took all his tablets. Will try to get the details.\n\n"
        "[Fictional forum post for PMS pilot testing - no real persons.]\n"
    )


if __name__ == "__main__":
    for name, lines in PDFS.items():
        (OUT / name).write_bytes(pdf(lines, name.rsplit(".", 1)[0]))
    handwritten_scan(CLUSTER3_HANDWRITTEN, seed=3).convert("RGB").save(
        OUT / "03_Handschrift_ICD_Tod_Cluster3_SCAN_DE.pdf", "PDF", resolution=150, quality=80)
    (OUT / EML_NAME).write_bytes(patient_eml())
    (OUT / FORUM_NAME).write_text(forum_post(), encoding="utf-8")
    print(f"generated {len(PDFS) + 3} documents in {OUT} (today={T})")
