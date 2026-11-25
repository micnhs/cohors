"""Build the Foundry IQ / AI Search seed corpus (samples/knowledge/<index>.jsonl).

Consumed by infra/scripts/setup_search.py (postprovision hook), which uploads the JSONL files into the indexes
regulatory-corpus, product-knowledge, literature and historical-signals (schema: infra/search/pms-search.json).

All content is pilot demo material: the regulatory entries are short own-wording summaries (no verbatim legal text –
always check the official sources), product, literature and historical entries are fictional and derived from
samples/seed. No personal data.

    python samples/knowledge/build_knowledge.py
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEED = HERE.parent / "seed"
UPDATED = "2026-11-01T00:00:00Z"

# Mirrors backend/app/agents/tools.py RISK_MANAGEMENT (ISO 14971 excerpt of the fictional risk management file)
RISK_MANAGEMENT = [
    ("Hip", "A0103", "HAZ-GLVR-07", "Aseptische Lockerung des Schafts", True, 0.8, "IFU GLVR 9.2 Komplikationen"),
    ("Hip", "A040101", "HAZ-GLVR-02", "Ermüdungsbruch des Schafts", False, 0.1, "RMF GLVR 4.3"),
    ("Knee", "E2330", "HAZ-LRV-11", "Postoperativer Schmerz", True, 1.2, "IFU LRV 8.1"),
    ("Knee", "E1615", "HAZ-LRV-04", "Instabilität / Revision", False, 0.3, "RMF LRV 4.1"),
    ("ICD", "A070504", "HAZ-DVL-01", "Vorzeitige Batterieerschöpfung – Therapieverlust", False, 0.5, "RMF DVL 3.1"),
    ("ICD", "A070909", "HAZ-DVL-05", "Oversensing", True, 0.9, "IFU DVL 7.4"),
    ("Stent", "E0514", "HAZ-JLD-01", "Stentthrombose", False, 0.2, "RMF JLD 2.2"),
    ("Heart Valve", "E0514", "HAZ-AVTX-03", "Klappenthrombose", False, 1.0, "RMF AVTX 5.1"),
    ("Spine", "A010402", "HAZ-SDC-02", "Migration der Prothese", True, 0.6, "IFU SDC 6.3"),
]

REGULATORY = [
    ("mdr-art2-64-65", "MDR Art. 2 Nr. 64/65 – Vorkommnis und schwerwiegendes Vorkommnis", "MDR 2017/745", "Art. 2", "EU",
     "Vorkommnis: Fehlfunktion oder Verschlechterung der Eigenschaften/Leistung eines auf dem Markt bereitgestellten Produkts, "
     "einschließlich Anwendungsfehlern aufgrund ergonomischer Merkmale, sowie Unzulänglichkeiten der Herstellerinformationen und "
     "unerwünschte Nebenwirkungen. Schwerwiegendes Vorkommnis: Vorkommnis, das direkt oder indirekt zum Tod, zu einer "
     "vorübergehenden oder dauerhaften schwerwiegenden Verschlechterung des Gesundheitszustands oder zu einer schwerwiegenden "
     "Gefahr für die öffentliche Gesundheit geführt hat, hätte führen können oder führen könnte."),
    ("mdr-art87", "MDR Art. 87 – Meldung schwerwiegender Vorkommnisse und Fristen", "MDR 2017/745", "Art. 87", "EU",
     "Der Hersteller meldet schwerwiegende Vorkommnisse (ausgenommen erwartete, in der technischen Dokumentation quantifizierte "
     "Nebenwirkungen, die der Trendmeldung unterliegen) unverzüglich nach Feststellung eines (vermuteten) Kausalzusammenhangs, "
     "spätestens 15 Tage nach Kenntnis. Schwerwiegende Gefahr für die öffentliche Gesundheit: spätestens 2 Tage. Tod oder "
     "unerwartete schwerwiegende Verschlechterung des Gesundheitszustands: spätestens 10 Tage. Eine unvollständige Erstmeldung "
     "ist zulässig, um Fristen zu wahren. Die Frist beginnt mit dem Datum der Kenntnisnahme (Awareness Date)."),
    ("mdr-art88", "MDR Art. 88 – Trendmeldung (MTR)", "MDR 2017/745", "Art. 88", "EU",
     "Statistisch signifikante Zunahme der Häufigkeit oder des Schweregrads nicht schwerwiegender Vorkommnisse oder erwarteter "
     "Nebenwirkungen, die eine erhebliche Auswirkung auf die Nutzen-Risiko-Analyse haben könnte, ist über das elektronische "
     "System (EUDAMED) als Trendmeldung zu melden. Die Methodik und Schwellenwerte werden im PMS-Plan festgelegt."),
    ("mdr-art89", "MDR Art. 89 – Analyse schwerwiegender Vorkommnisse und FSCA", "MDR 2017/745", "Art. 89", "EU",
     "Nach der Meldung führt der Hersteller unverzüglich die erforderlichen Untersuchungen durch (Risikobewertung, "
     "Sicherheitskorrekturmaßnahmen im Feld). Field Safety Notices sind vor Versand der zuständigen Behörde vorzulegen, außer in "
     "dringenden Fällen. Periodische Sammelmeldungen (PSR) sind für gleichartige, gut verstandene Vorkommnisse nach "
     "Vereinbarung mit der koordinierenden Behörde möglich."),
    ("mdr-art86", "MDR Art. 86 – Sicherheitsbericht (PSUR) für Klasse III", "MDR 2017/745", "Art. 86", "EU",
     "Hersteller von Klasse-III-Produkten erstellen für jedes Produkt bzw. jede Produktkategorie mindestens jährlich einen PSUR "
     "mit Ergebnissen und Schlussfolgerungen der PMS-Daten, Nutzen-Risiko-Bewertung, PMCF-Hauptergebnissen, Absatzvolumen und "
     "Schätzung der Anwenderpopulation. Der PSUR wird über EUDAMED der Benannten Stelle vorgelegt, die ihre Bewertung ergänzt."),
    ("mdr-art83-84", "MDR Art. 83/84 – PMS-System und PMS-Plan", "MDR 2017/745", "Art. 83", "EU",
     "Das PMS-System ist Teil des QM-Systems und muss risikoangemessen aktiv und systematisch Daten über Qualität, Leistung und "
     "Sicherheit sammeln, aufzeichnen und analysieren. Der PMS-Plan (Anhang III) legt Indikatoren und Schwellenwerte für die "
     "fortlaufende Nutzen-Risiko-Neubewertung und die Methoden der Trendanalyse fest."),
    ("mdr-art15", "MDR Art. 15 – Für die Einhaltung der Regulierungsvorschriften verantwortliche Person (PRRC)", "MDR 2017/745",
     "Art. 15", "EU",
     "Die PRRC stellt u. a. sicher, dass die Berichtspflichten nach Art. 87 bis 91 erfüllt werden. Im Pilot gibt die PRRC "
     "regulatorische Meldungen nach dem Vier-Augen-Prinzip frei (Freigebende/r ungleich Autor/in)."),
    ("mdr-art120", "MDR Art. 120 – Übergangsbestimmungen (Legacy Devices)", "MDR 2017/745", "Art. 120", "EU",
     "MDD/AIMDD-Bescheinigungen bleiben unter den Bedingungen des Art. 120 (in der Fassung der Verordnung (EU) 2023/607) bis zu "
     "den Übergangsfristen gültig. Für Legacy Devices gelten die MDR-Anforderungen an PMS, Marktüberwachung und Vigilanz. "
     "Abgelaufene Bescheinigungen ohne Übergangsverlängerung führen im Pilot zu einem Pre-Check-Fehler."),
    ("mdcg-2023-3-causality", "MDCG 2023-3 – Kausalitätskategorien", "MDCG 2023-3", "Q&A Vigilanz", "EU",
     "Die Kausalitätsbewertung unterscheidet: nicht zusammenhängend (not related), möglich (possible), wahrscheinlich (probable) "
     "und kausaler Zusammenhang (causal relationship). Berücksichtigt werden zeitlicher Zusammenhang, biologische "
     "Plausibilität, Dechallenge/Rechallenge, alternative Erklärungen (Grunderkrankung, Komedikation, Anwendungsfehler) und "
     "frühere Vorkommnisse. Bestehen Zweifel, ist eine Meldung vorzunehmen."),
    ("mdcg-2023-3-awareness", "MDCG 2023-3 – Kenntnisnahme und Fristbeginn", "MDCG 2023-3", "Q&A Vigilanz", "EU",
     "Die Meldefrist beginnt, sobald irgendein Mitarbeiter des Herstellers oder seines Bevollmächtigten Kenntnis von "
     "Informationen erhält, die auf ein meldepflichtiges Vorkommnis hindeuten. Weitere Informationen werden per Folgemeldung "
     "nachgereicht; der Abschlussbericht schließt die Untersuchung ab."),
    ("mir-7-3-1", "Manufacturer Incident Report (MIR) Formular 7.3.1 – Struktur", "MIR 7.3.1", "Formular", "EU",
     "Abschnitte: 1 Verwaltungsinformationen (Meldetyp Initial/Follow-up/Final, Empfänger), 2 Angaben zum Hersteller/"
     "Bevollmächtigten (SRN), 3 Produktinformationen (Basic UDI-DI, UDI-DI, Los/Serie, Zertifikat), 4 Vorkommnisinformation "
     "(Datum, Kenntnisnahme, Beschreibung, IMDRF-Codes Anhang A/E/F), 5 Patienteninformationen (pseudonymisiert), 6 "
     "Untersuchungsergebnisse des Herstellers inkl. Kausalität und Ursachen (Anhang C/D/G), 7 Kommentare/Maßnahmen."),
    ("imdrf-annexes", "IMDRF Adverse Event Terminology – Anhänge", "IMDRF AET", "N43", "EU",
     "Anhang A: Medizinprodukt-Problem; Anhang B: Ursachenuntersuchung – Art der Untersuchung; Anhang C: Ergebnisse der "
     "Untersuchung; Anhang D: Schlussfolgerungen; Anhang E: klinische Anzeichen, Symptome, Zustände (Health Effect); Anhang F: "
     "Auswirkung auf die Gesundheit (Health Impact, z. B. Tod, Revision, Krankenhausaufenthalt); Anhang G: Komponenten."),
    ("uk-mdr-pms-2024", "UK MDR 2002 / SI 2024/1368 – PMS-Anforderungen Großbritannien", "UK MDR 2002", "Part 4A", "GB",
     "Seit 16.06.2025 gelten in Großbritannien verschärfte PMS-Anforderungen: Meldung schwerwiegender Vorkommnisse an die MHRA "
     "(MORE-Portal) spätestens 15 Tage nach Kenntnis, 2 Tage bei schwerwiegender Gefahr für die öffentliche Gesundheit, 10 Tage "
     "bei Tod oder unerwarteter schwerwiegender Verschlechterung. Trendmeldungen und PSUR/PMS-Berichte sind vorzuhalten."),
    ("ni-windsor", "Nordirland – Anwendung der EU-MDR", "MDR 2017/745", "Windsor Framework", "NI",
     "In Nordirland gilt die EU-MDR. Vigilanzmeldungen für in Nordirland bereitgestellte Produkte gehen an die MHRA als "
     "zuständige Behörde; der Pilot routet NI daher auf den Kanal MHRA_MORE mit EU-MDR-Fristen."),
    ("ie-hpra", "Irland – HPRA als zuständige Behörde", "MDR 2017/745", "Art. 87", "IE",
     "Für in Irland aufgetretene Vorkommnisse ist die HPRA die zuständige Behörde. Bis zur vollen Funktionsfähigkeit des "
     "EUDAMED-Vigilanzmoduls werden MIR-Meldungen an die HPRA übermittelt; im Pilot Kanal HPRA mit Referenzformat HPRA-VIG-…"),
]

LITERATURE = [
    ("lit-avtx-thrombosis", "Subklinische Klappenthrombose nach TAVI – Registeranalyse (fiktiv)", "Heart Valve", 2025,
     "10.0000/demo.avtx.2025.01",
     "Fiktive Registeranalyse (n=2.140 TAVI): hypoattenuierte Segeldicke (HALT) in 9,8 % nach 30 Tagen, klinisch manifeste "
     "Klappenthrombose 0,9 %/Jahr. Risikofaktoren: fehlende Antikoagulation, Klappengröße ≤23 mm. Implikation: erwartete "
     "Nebenwirkung, Ratenvergleich gegen Risikomanagementakte erforderlich."),
    ("lit-jld-stent-thrombosis", "Späte Stentthrombose bei medikamentenbeschichteten Stents – Metaanalyse (fiktiv)", "Stent",
     2024, "10.0000/demo.jld.2024.07",
     "Fiktive Metaanalyse (14 Studien): definitive/wahrscheinliche Stentthrombose 0,6 % nach 1 Jahr, Letalität 20–40 %. "
     "Prädiktoren: vorzeitiger Abbruch der dualen Plättchenhemmung, Unterexpansion, Malapposition."),
    ("lit-glvr-loosening", "Aseptische Lockerung zementfreier Hüftschäfte – Endoprothesenregister (fiktiv)", "Hip", 2026,
     "10.0000/demo.glvr.2026.03",
     "Fiktive Registerdaten: Revisionsrate wegen aseptischer Lockerung 0,7–0,9 je 1000 Implantate und Quartal in den ersten "
     "fünf Jahren; Anstieg bei Osteoporose und Unterdimensionierung."),
    ("lit-icd-battery", "Vorzeitige Batterieerschöpfung bei ICD – Sicherheitsmitteilungen und Fallserien (fiktiv)", "ICD", 2025,
     "10.0000/demo.dvl.2025.11",
     "Fiktive Fallserie: beschleunigte Batterieerschöpfung durch Lithium-Cluster-Bildung in einzelnen Losen; Therapieverlust "
     "potenziell lebensbedrohlich; Empfehlung engmaschiger Fernnachsorge und ggf. prophylaktischer Austausch (FSCA)."),
    ("lit-sdc-migration", "Migration zervikaler Bandscheibenprothesen – Kohortenstudie (fiktiv)", "Spine", 2024,
     "10.0000/demo.sdc.2024.05",
     "Fiktive Kohorte (n=860): radiologische Migration >3 mm in 1,4 %, Revision in 0,5 %. Risikofaktoren: Endplattenpräparation, "
     "Osteopenie."),
]


def _write(name: str, docs: list[dict]) -> None:
    path = HERE / f"{name}.jsonl"
    path.write_text("\n".join(json.dumps(d, ensure_ascii=False) for d in docs) + "\n", encoding="utf-8")
    print(f"{path.name}: {len(docs)} docs")


def main() -> None:
    _write("regulatory-corpus", [
        {"id": i, "title": t, "content": c, "source": "Zusammenfassung (Pilot, eigene Formulierung)", "url": None,
         "language": "de", "markets": ["EU", "IE", "NI"] if j == "EU" else [j], "lastUpdated": UPDATED,
         "regulation": reg, "article": art, "jurisdiction": j}
        for i, t, reg, art, j, c in REGULATORY])

    devices = json.loads((SEED / "devices.json").read_text(encoding="utf-8"))
    indicators = json.loads((SEED / "pms_plan_indicators.json").read_text(encoding="utf-8"))
    by_family = {d["device_family"]: d for d in devices}
    product: list[dict] = []
    for d in devices:
        lots = ", ".join(lot["lot_number"] for lot in d.get("lots", []))
        product.append({
            "id": f"ifu-{d['basic_udi_di'].lower()}", "title": f"Produktsteckbrief {d['trade_name']} ({d['model']})",
            "content": f"{d['trade_name']} – Produktfamilie {d['device_family']}, Basic UDI-DI {d['basic_udi_di']}, "
                       f"UDI-DI {d['udi_di']}, EMDN {d.get('emdn_code')}, Zertifikat {d.get('certificate')}. "
                       f"Ca. {d.get('quarterly_implants')} Implantationen je Quartal. Lose: {lots}. "
                       f"Hersteller: Example Cardio-Ortho Ltd (SRN IE-MF-000012345, fiktiv).",
            "source": "Technische Dokumentation (fiktiv)", "url": None, "language": "de", "markets": ["EU", "IE", "GB", "NI"],
            "lastUpdated": UPDATED, "deviceFamily": d["device_family"], "basicUdiDi": d["basic_udi_di"], "documentType": "IFU"})
    for fam, code, hid, hazard, expected, rate, section in RISK_MANAGEMENT:
        expected_txt = ("Erwartete, in der IFU beschriebene Nebenwirkung" if expected
                        else "Nicht als erwartete Nebenwirkung in der IFU beschrieben")
        product.append({
            "id": f"rmf-{hid.lower()}", "title": f"Risikomanagementakte {hid}: {hazard} ({fam})",
            "content": f"Gefährdung {hid} – {hazard}. IMDRF-Code {code}. {expected_txt}; dokumentierte Rate {rate} je 1000 "
                       f"Implantate und Quartal. Referenz: {section}. Neue oder häufigere Ereignisse sind gegen diese Rate zu "
                       f"bewerten (Nutzen-Risiko, ISO 14971).",
            "source": "Risikomanagementakte ISO 14971 (fiktiv)", "url": None, "language": "de",
            "markets": ["EU", "IE", "GB", "NI"], "lastUpdated": UPDATED, "deviceFamily": fam,
            "basicUdiDi": by_family.get(fam, {}).get("basic_udi_di"), "documentType": "RMF"})
    for ind in indicators:
        product.append({
            "id": f"pmsplan-{ind['code'].lower()}", "title": f"PMS-Plan-Indikator {ind['code']}",
            "content": f"{ind['name']}. Methode {ind['method']}, Schwellenwert {ind['threshold']}, alpha {ind.get('alpha')}, "
                       f"IMDRF {ind.get('imdrf_code')}, nur schwerwiegend: {ind.get('serious_only')}.",
            "source": "PMS-Plan (fiktiv)", "url": None, "language": "de", "markets": ["EU", "IE", "GB", "NI"],
            "lastUpdated": UPDATED, "deviceFamily": ind.get("device_family"), "basicUdiDi": None, "documentType": "PMS_PLAN"})
    # technical documentation chunks (samples/documents/technical-docs/generate_technical_docs.py)
    technical = HERE.parent / "documents" / "technical-docs" / "technical-docs.jsonl"
    if technical.exists():
        product += [json.loads(line) for line in technical.read_text(encoding="utf-8").splitlines() if line.strip()]
    _write("product-knowledge", product)

    _write("literature", [
        {"id": i, "title": t, "content": c, "source": "Literatur (fiktiv)", "url": None, "language": "de",
         "markets": ["EU", "IE", "GB", "NI"], "lastUpdated": UPDATED, "doi": doi, "publicationYear": year, "deviceFamily": fam}
        for i, t, fam, year, doi, c in LITERATURE])

    codes = {c["imdrf_code"]: c["term"] for c in json.loads((SEED / "imdrf_codes.json").read_text(encoding="utf-8"))}
    docs = []
    for n, h in enumerate(json.loads((SEED / "historical_signals_profile.json").read_text(encoding="utf-8")), 1):
        fam, code = h["device_family"], h["imdrf_code"]
        series = ", ".join(f"{q}: {v}" for q, v in h["counts_per_quarter"].items())
        docs.append({
            # docType PROFILE: aggregated seed profile; live signal documents (docType SIGNAL) are pushed by the backend
            "id": f"hist-{n:03d}-{fam.lower().replace(' ', '-')}-{code.lower()}", "docType": "PROFILE",
            "title": f"Historische Signale {fam} – {codes.get(code, code)} ({code})",
            "content": f"{h['narrative']} Quelle {h['source']}. {sum(h['counts_per_quarter'].values())} pseudonymisierte "
                       f"Meldungen in {len(h['counts_per_quarter'])} Quartalen ({series}). "
                       f"{'Schwerwiegend' if h['is_serious'] else 'Nicht schwerwiegend'}.",
            "source": "Historische Fälle (fiktiv, aggregiert)", "url": None, "language": "de",
            "markets": ["EU", "IE", "GB", "NI"], "lastUpdated": UPDATED, "deviceFamily": fam,
            "udiDi": by_family.get(fam, {}).get("udi_di"), "imdrfCodes": [code],
            "seriousness": "SERIOUS" if h["is_serious"] else "NON_SERIOUS", "reportable": bool(h["is_serious"]),  # profile flag (seriousness), not a case decision
                     "historical": True})
    _write("historical-signals", docs)


if __name__ == "__main__":
    main()
