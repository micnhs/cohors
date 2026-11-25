"""Deterministic medical-technical rationale (Markdown, German or English per ``lang``) for the Medical Assessment agent.

Used by the mock provider and as a fallback/completion for the Foundry provider, so every assessment carries an
auditable, structured justification (stored in ``agent_assessment.output`` -> covered by the ledger).
"""
from __future__ import annotations

from typing import Any

from ..i18n import L, normalize, system_agent_language

SOURCE_DE = {
    "HOSPITAL": "Meldung eines Krankenhauses / Arztbrief", "LITERATURE": "Wissenschaftliche Publikation",
    "AUTHORITY": "Behördenmeldung (EUDAMED / zuständige Behörde)", "EUDAMED": "EUDAMED-Meldung",
    "QUALITY_TEST": "Interner Qualitätstest", "PATIENT": "Patientenmeldung", "SOCIAL_MEDIA": "Social-Media-Beitrag",
}
OUTCOME_DE = {
    "DEATH": "Tod des Patienten", "LIFE_THREATENING": "lebensbedrohliche Erkrankung/Verletzung",
    "PERMANENT_IMPAIRMENT": "dauerhafte Beeinträchtigung einer Körperfunktion oder -struktur",
    "SURGICAL_INTERVENTION": "medizinischer/chirurgischer Eingriff zur Abwendung einer Schädigung",
    "HOSPITALISATION": "stationäre Aufnahme bzw. Verlängerung des Krankenhausaufenthalts",
    "MEDICAL_INTERVENTION_TO_PREVENT": "medizinische Intervention zur Verhinderung einer lebensbedrohlichen Erkrankung oder dauerhaften Beeinträchtigung",
}
CAUSALITY_DE = {
    "NOT_RELATED": "kein Zusammenhang (not related)", "UNLIKELY": "unwahrscheinlich (unlikely)",
    "POSSIBLE": "möglich (possible)", "PROBABLE": "wahrscheinlich (probable)",
    "CAUSAL_RELATIONSHIP": "gesicherter Zusammenhang (causal relationship)",
    "INSUFFICIENT_INFORMATION": "nicht beurteilbar – unzureichende Informationen",
}
SEVERITY_DE = {"DEATH": "Tod", "SERIOUS": "schwerwiegend", "NON_SERIOUS": "nicht schwerwiegend", "NONE": "kein Schaden"}
ALTERNATIVES = {
    "Heart Valve": ["Progression der kardialen Grunderkrankung", "Komorbiditäten (z. B. Diabetes, Niereninsuffizienz)",
                "Antikoagulations-/Thrombozytenaggregationshemmer-Compliance", "Implantationstechnik / Prozedurfaktoren"],
    "Hip": ["Patientenbezogene Faktoren (BMI, Osteoporose, Aktivitätsniveau)", "Operationstechnik / Implantatpositionierung",
            "Periprothetische Infektion (Low-grade)", "Trauma / Sturzereignis"],
    "Knee": ["Patientenbezogene Faktoren (BMI, Achsfehlstellung)", "Operationstechnik / Bandbalancierung",
             "Periprothetische Infektion", "Trauma"],
    "Stent": ["Progression der koronaren Herzerkrankung", "Unzureichende duale Plättchenhemmung", "Stentexpansion/-positionierung", "Komorbiditäten"],
    "Spine": ["Degeneration angrenzender Segmente", "Operationstechnik / Implantatgröße", "Trauma", "Knochenqualität"],
    "ICD": ["Programmierung / Sensing-Einstellungen", "Elektroden- statt Aggregatproblem", "Elektromagnetische Interferenz",
            "Progression der Rhythmuserkrankung"],
}
DEFAULT_ALT = ["Grunderkrankung / Komorbiditäten", "Prozedur- bzw. Anwenderfaktoren", "Begleitmedikation", "Zufallsbefund"]


SOURCE_EN = {
    "HOSPITAL": "Hospital report / physician letter", "LITERATURE": "Scientific publication",
    "AUTHORITY": "Authority report (EUDAMED / competent authority)", "EUDAMED": "EUDAMED report",
    "QUALITY_TEST": "Internal quality test", "PATIENT": "Patient report", "SOCIAL_MEDIA": "Social media post",
}
OUTCOME_EN = {
    "DEATH": "death of the patient", "LIFE_THREATENING": "life-threatening illness or injury",
    "PERMANENT_IMPAIRMENT": "permanent impairment of a body function or body structure",
    "SURGICAL_INTERVENTION": "medical/surgical intervention to prevent harm",
    "HOSPITALISATION": "hospitalisation or prolongation of hospitalisation",
    "MEDICAL_INTERVENTION_TO_PREVENT": "medical intervention to prevent a life-threatening illness or permanent impairment",
}
CAUSALITY_EN = {
    "NOT_RELATED": "not related", "UNLIKELY": "unlikely", "POSSIBLE": "possible", "PROBABLE": "probable",
    "CAUSAL_RELATIONSHIP": "causal relationship", "INSUFFICIENT_INFORMATION": "not assessable – insufficient information",
}
SEVERITY_EN = {"DEATH": "death", "SERIOUS": "serious", "NON_SERIOUS": "non-serious", "NONE": "no harm"}
ALTERNATIVES_EN = {
    "Heart Valve": ["Progression of the underlying cardiac disease", "Comorbidities (e.g. diabetes, renal insufficiency)",
                    "Anticoagulation / antiplatelet compliance", "Implantation technique / procedural factors"],
    "Hip": ["Patient-related factors (BMI, osteoporosis, activity level)", "Surgical technique / implant positioning",
            "Periprosthetic infection (low-grade)", "Trauma / fall"],
    "Knee": ["Patient-related factors (BMI, axial malalignment)", "Surgical technique / ligament balancing",
             "Periprosthetic infection", "Trauma"],
    "Stent": ["Progression of coronary artery disease", "Insufficient dual antiplatelet therapy", "Stent expansion/positioning",
              "Comorbidities"],
    "Spine": ["Adjacent segment degeneration", "Surgical technique / implant size", "Trauma", "Bone quality"],
    "ICD": ["Programming / sensing settings", "Lead rather than generator problem", "Electromagnetic interference",
            "Progression of the arrhythmia"],
}
DEFAULT_ALT_EN = ["Underlying disease / comorbidities", "Procedural or user factors", "Concomitant medication", "Incidental finding"]


def _cite(source: str, reference: str, excerpt: str | None = None) -> dict:
    return {"source": source, "reference": reference, **({"excerpt": excerpt} if excerpt else {})}


def _alternatives(device: dict, lang: str = "de") -> list[str]:
    fam = (device.get("device_family") or "")
    table, default = (ALTERNATIVES, DEFAULT_ALT) if lang == "de" else (ALTERNATIVES_EN, DEFAULT_ALT_EN)
    for key, alts in table.items():
        if key.lower() in fam.lower():
            return alts
    return default


def build(ctx: dict, out: dict, tools: Any, evidence: list[dict] | None = None, lang: str | None = None) -> tuple[str, list[dict]]:
    """Return (markdown, sections[{title, content, citations[]}]) in ``lang`` (de|en; default: ctx/system setting)."""
    lang = normalize(lang) or normalize(ctx.get("output_language")) or system_agent_language(None)
    de = lang == "de"
    SOURCE, OUTCOME, CAUSALITY, SEVERITY = ((SOURCE_DE, OUTCOME_DE, CAUSALITY_DE, SEVERITY_DE) if de
                                            else (SOURCE_EN, OUTCOME_EN, CAUSALITY_EN, SEVERITY_EN))
    na = L(lang, "n. a.", "n/a")
    device = ctx.get("device") or {}
    ext = ctx.get("extracted") or {}
    text = (ctx.get("narrative") or "").strip()
    source = ctx.get("source") or L(lang, "UNBEKANNT", "UNKNOWN")
    codes = out.get("imdrf") or {}
    outcomes = out.get("outcomes") or []
    hazard = out.get("risk_management_reference")
    hazard = hazard if isinstance(hazard, dict) else None
    causality = out.get("causality") or "INSUFFICIENT_INFORMATION"
    terms = tools.imdrf_terms([c for v in codes.values() for c in v]) if hasattr(tools, "imdrf_terms") else {}
    sections: list[dict] = []

    def add(title: str, content: str, citations: list[dict] | None = None) -> None:
        sections.append({"title": title, "content": content.strip(), "citations": citations or []})

    # 1 case summary & sources
    sex = {"F": L(lang, "weiblich", "female"), "M": L(lang, "männlich", "male")}.get(str(ext.get("patient_sex") or "").upper())
    pat = ", ".join(x for x in (L(lang, f"{ext['patient_age']} Jahre", f"{ext['patient_age']} years") if ext.get("patient_age")
                                else None, sex) if x)
    individual = (L(lang, " (individuelles Patientenereignis – Einzelfallpublikation, Meldepflicht prüfen)",
                    " (individual patient incident – single-patient publication, check reportability)")
                  if out.get("individual_incident") and source == "LITERATURE" else
                  L(lang, " (individuelles Patientenereignis)", " (individual patient incident)") if out.get("individual_incident")
                  else L(lang, " (keine individuelle Patientenmeldung – Input für Signal-/Trendbewertung)",
                         " (no individual patient report – input for signal/trend evaluation)"))
    quote = f"> {text[:600]}{'…' if len(text) > 600 else ''}"
    add(L(lang, "1. Fallzusammenfassung und Quellenlage", "1. Case summary and sources"),
        L(lang,
          f"Quelle: **{SOURCE.get(source, source)}**{individual}. "
          f"Jurisdiktion: {ctx.get('jurisdiction') or 'EU'}; Kenntnisnahme: {ctx.get('awareness_date') or na}; "
          f"Ereignisdatum: {ext.get('event_date') or 'nicht angegeben'}{'; Patient: ' + pat if pat else ''}.\n\n"
          f"Kurzfassung: {out.get('summary') or ''}\n\n{quote}",
          f"Source: **{SOURCE.get(source, source)}**{individual}. "
          f"Jurisdiction: {ctx.get('jurisdiction') or 'EU'}; awareness date: {ctx.get('awareness_date') or na}; "
          f"event date: {ext.get('event_date') or 'not stated'}{'; patient: ' + pat if pat else ''}.\n\n"
          f"Summary: {out.get('summary') or ''}\n\n{quote}"),
        [_cite("signal", ctx.get("signal_id") or L(lang, "eingangssignal", "incoming-signal"), text[:200])])

    # 2 device and lot context
    title2 = L(lang, "2. Produkt- und Chargenkontext", "2. Device and lot context")
    if device:
        add(title2,
            L(lang,
              f"Produkt: **{device.get('trade_name')}** (Familie {device.get('device_family')}, Klasse {device.get('risk_class') or 'III'}); "
              f"UDI-DI {device.get('udi_di') or na}, Basic UDI-DI {device.get('basic_udi_di') or na}; "
              f"Charge/Lot: {device.get('lot_number') or 'nicht angegeben'}; Zuordnung über {device.get('matched_by') or na}.",
              f"Device: **{device.get('trade_name')}** (family {device.get('device_family')}, class {device.get('risk_class') or 'III'}); "
              f"UDI-DI {device.get('udi_di') or na}, Basic UDI-DI {device.get('basic_udi_di') or na}; "
              f"lot: {device.get('lot_number') or 'not stated'}; matched by {device.get('matched_by') or na}.")
            + (L(lang, "\n\nHinweis: Legacy-Produkt (MDD, Art. 120 MDR) – Zertifikatsstatus vor Meldung prüfen.",
                 "\n\nNote: legacy device (MDD, Art. 120 MDR) – check certificate status before reporting.")
               if device.get("legacy") else ""),
            [_cite("fabric:device_master", device.get("udi_di") or device.get("trade_name") or "device")])
    else:
        add(title2, L(lang,
                      "Kein Produkt des Herstellers eindeutig identifizierbar (weder UDI-DI, Handelsname noch Charge). "
                      "Ein Zusammenhang mit einem Produkt des Herstellers kann daher derzeit nicht bewertet werden.",
                      "No device of the manufacturer can be identified unambiguously (neither UDI-DI, trade name nor lot). "
                      "A relationship with a device of the manufacturer can therefore not be assessed at this time."))

    # 3 clinical course (quotes stay verbatim)
    ev = [e for e in (evidence or []) if e.get("quote")]
    course = "\n".join(f"- {OUTCOME.get(e.get('claim'), e.get('claim'))}: „{' '.join(e['quote'].split())}“" for e in ev) or \
        L(lang, "- Im Bericht sind keine schwerwiegenden klinischen Folgen dokumentiert.",
          "- The report documents no serious clinical consequences.")
    add(L(lang, "3. Klinischer Verlauf", "3. Clinical course"),
        L(lang, "Aus dem Bericht extrahierte klinisch relevante Angaben:", "Clinically relevant information extracted from the report:")
        + f"\n{course}",
        [_cite("signal", L(lang, "Narrativ", "Narrative"), e["quote"]) for e in ev])

    # 4 harm assessment
    serious = out.get("is_serious")
    crit = ", ".join(OUTCOME.get(o, o) for o in outcomes) or L(lang, "keines der Kriterien erfüllt", "none of the criteria met")
    spht = out.get("spht_indicators")
    notes = out.get("spht_review_notes")
    if de:
        body4 = (f"Schweregrad: **{SEVERITY.get(out.get('severity'), out.get('severity'))}**. "
                 f"Kriterien schwerwiegende Verschlechterung des Gesundheitszustands (Art. 2 Nr. 65 lit. b MDR i. V. m. MDCG 2023-3): {crit}. "
                 f"Einstufung als **{'schwerwiegendes Vorkommnis (Art. 2 Nr. 65 MDR)' if serious else 'kein schwerwiegendes Vorkommnis'}**"
                 f"{'; unerwartet (nicht im Risikomanagement dokumentiert)' if out.get('unanticipated') else ''}"
                 f"{'; positiv belegte Hinweise auf schwerwiegende Gefahr für die öffentliche Gesundheit (SPHT): ' + ', '.join(spht) if spht else ''}"
                 f"{'. SPHT-Prüfhinweise (kein positiver Beleg, lösen SPHT nicht aus): ' + ' | '.join(notes) if notes else ''}.\n\n"
                 "Die finale Kritikalität und Meldefrist (2/10/15 Tage, Art. 87 MDR) ermittelt der Risk & Criticality Agent "
                 "deterministisch über das Regelwerk; die Entscheidung trifft der Mensch.")
    else:
        body4 = (f"Severity: **{SEVERITY.get(out.get('severity'), out.get('severity'))}**. "
                 f"Criteria for serious deterioration in state of health (Art. 2(65)(b) MDR in conjunction with MDCG 2023-3): {crit}. "
                 f"Classified as **{'serious incident (Art. 2(65) MDR)' if serious else 'not a serious incident'}**"
                 f"{'; unanticipated (not documented in risk management)' if out.get('unanticipated') else ''}"
                 f"{'; positively evidenced indications of a serious public health threat (SPHT): ' + ', '.join(spht) if spht else ''}"
                 f"{'. SPHT review notes (no positive evidence, do not trigger SPHT): ' + ' | '.join(notes) if notes else ''}.\n\n"
                 "The final criticality and reporting deadline (2/10/15 days, Art. 87 MDR) are determined deterministically "
                 "by the Risk & Criticality Agent via the rule pack; the decision is made by a human.")
    add(L(lang, "4. Schadensbewertung und Schweregrad (MDR)", "4. Harm assessment and severity (MDR)"), body4,
        [_cite("kb-pms-regulatory", "MDR 2017/745 Art. 2 Nr. 64, 65, 66"), _cite("kb-pms-regulatory", "MDR 2017/745 Art. 87")])

    # 5 IMDRF
    # The German annex labels are our own, unofficial translations; the English IMDRF term
    # (IMDRF AET, Release 2026) is authoritative.
    lines = []
    for annex, label in (("A", L(lang, "Anhang A – Produktproblem", "Annex A – device problem")),
                         ("E", L(lang, "Anhang E – Gesundheitliche Auswirkung", "Annex E – health effect")),
                         ("F", L(lang, "Anhang F – Gesundheitliche Auswirkung (Folgen)", "Annex F – health effect (impact)"))):
        for c in codes.get(annex, []):
            lines.append(f"- {label}: **{c}** {terms.get(c) or ''}".rstrip())
    add(L(lang, "5. Begründung der IMDRF-Codierung (Anhang A, E, F)", "5. Rationale for the IMDRF coding (Annexes A, E, F)"),
        "\n".join(lines) + L(lang,
                             "\n\nCodes wurden aus den im Narrativ beschriebenen Produktproblemen und klinischen Folgen abgeleitet; "
                             "Generalcodes (A24/A26, E2401) kennzeichnen fehlende Spezifität und sind im Review zu verfeinern.",
                             "\n\nCodes were derived from the device problems and clinical consequences described in the narrative; "
                             "general codes (A24/A26, E2401) indicate missing specificity and should be refined during review."),
        [_cite("kb-pms-regulatory", "IMDRF AET Annexes A/E/F (Auszug)" if de else "IMDRF AET Annexes A/E/F (excerpt)")])

    # 6 causality
    alts = _alternatives(device, lang)
    add(L(lang, "6. Kausalitätsbewertung (MDCG 2023-3)", "6. Causality assessment (MDCG 2023-3)"),
        L(lang, "Kategorie", "Category") + f": **{CAUSALITY.get(causality, causality)}**. "
        + (L(lang, "Der Bericht schließt einen Zusammenhang mit dem Implantat ausdrücklich aus. ",
             "The report explicitly excludes a relationship with the implant. ") if causality == "NOT_RELATED" else "")
        + (L(lang, "Produktbezogener Befund (Qualitätstest/spezifischer Produktfehler) stützt einen wahrscheinlichen Zusammenhang. ",
             "A device-related finding (quality test/specific device malfunction) supports a probable relationship. ")
           if causality == "PROBABLE" else "")
        + (L(lang, "Zeitlicher Zusammenhang plausibel, Produktbeteiligung kann nicht ausgeschlossen werden. ",
             "Temporal relationship plausible; device involvement cannot be excluded. ") if causality == "POSSIBLE" else "")
        + L(lang, "\n\nZu prüfende alternative Erklärungen:\n", "\n\nAlternative explanations to consider:\n")
        + "\n".join(f"- {a}" for a in alts),
        [_cite("kb-pms-regulatory", L(lang, "MDCG 2023-3 Q&A Vigilance, Kausalitätskategorien",
                                      "MDCG 2023-3 Q&A Vigilance, causality categories"))])

    # 7 IFU / risk management
    if hazard:
        if de:
            rm = (f"**Bekanntes Risiko** laut Risikomanagementakte: **{hazard.get('hazard_id')} – {hazard.get('hazard')}** ({hazard.get('ifu_section')}); "
                  f"dokumentierte Rate {hazard.get('documented_rate_per_1000_quarter')} je 1000 Implantate/Quartal. "
                  + ("Als erwartete Nebenwirkung gelistet → Trendrelevanz (Art. 88 MDR) prüfen." if hazard.get("expected_side_effect")
                     else "Nicht als erwartete Nebenwirkung gelistet → beobachtete Häufigkeit gegen die dokumentierte Rate prüfen; bei Überschreitung Neubewertung des Nutzen-Risiko-Verhältnisses (Anhang I Nr. 1–9 MDR)."))
        else:
            rm = (f"**Known risk** per risk management file: **{hazard.get('hazard_id')} – {hazard.get('hazard')}** ({hazard.get('ifu_section')}); "
                  f"documented rate {hazard.get('documented_rate_per_1000_quarter')} per 1000 implants/quarter. "
                  + ("Listed as an expected side effect → check trend relevance (Art. 88 MDR)." if hazard.get("expected_side_effect")
                     else "Not listed as an expected side effect → compare the observed frequency with the documented rate; if exceeded, re-evaluate the benefit-risk ratio (Annex I sections 1–9 MDR)."))
        cits = [_cite("kb-pms-product", f"{hazard.get('hazard_id')} / {hazard.get('ifu_section')}", hazard.get("hazard"))]
    else:
        rm = (L(lang, "Kein passendes Risiko in Risikomanagementakte/IFU gefunden → potenziell **neues bzw. unerwartetes Risiko**; "
                      "Aktualisierung der Risikomanagementakte (ISO 14971) prüfen.",
                "No matching risk found in the risk management file/IFU → potentially **new or unanticipated risk**; "
                "consider updating the risk management file (ISO 14971).") if device else
              L(lang, "Ohne Produktidentifikation kein Abgleich mit IFU/Risikomanagement möglich.",
                "Without device identification no comparison with the IFU/risk management is possible."))
        cits = []
    add(L(lang, "7. Abgleich mit IFU und Risikomanagementakte", "7. Comparison with IFU and risk management file"), rm, cits)

    # 8 evidence
    cits, lines = [], []
    if device and hasattr(tools, "find_similar"):
        try:
            sims = tools.find_similar({"device_family": device.get("device_family"), "lot_id": device.get("lot_id"),
                                       "imdrf_codes": codes.get("A", []) + codes.get("E", []), "text": text,
                                       "exclude_signal_id": ctx.get("signal_id")}, limit=3)
        except Exception:  # noqa: BLE001
            sims = []
        for s in sims:
            lines.append(f"- {s.get('external_ref') or s.get('signal_id')}: {s.get('title') or ''} "
                         f"({L(lang, 'Ähnlichkeit', 'similarity')} {s.get('similarity')}; {', '.join(s.get('reasons') or [])})")
            cits.append(_cite("historical-signals", s.get("external_ref") or s.get("signal_id"), s.get("title")))
    add(L(lang, "8. Unterstützende Evidenz", "8. Supporting evidence"),
        (L(lang, "Vergleichbare Signale (Foundry IQ / AI Search, Index historical-signals):\n",
           "Comparable signals (Foundry IQ / AI Search, index historical-signals):\n") + "\n".join(lines)) if lines else
        L(lang, "Keine vergleichbaren historischen Signale gefunden. Die Korrelationsanalyse erfolgt zusätzlich durch den Correlation Agent.",
          "No comparable historical signals found. The correlation analysis is additionally performed by the Correlation Agent."),
        cits)

    # 9 missing information
    missing = out.get("missing_information") or []
    sufficient = out.get("information_sufficient")
    add(L(lang, "9. Fehlende Informationen und Unsicherheiten", "9. Missing information and uncertainties"),
        ((L(lang, "Fehlend:\n", "Missing:\n") + "\n".join(f"- {m}" for m in missing)) if missing
         else L(lang, "Keine wesentlichen Informationslücken identifiziert.", "No material information gaps identified."))
        + L(lang,
            f"\n\nInformationslage {'ausreichend' if sufficient else 'nicht ausreichend'} für eine abschließende "
            "Bewertung. Die Meldefrist läuft unabhängig von fehlenden Informationen (Art. 87 MDR, Erstmeldung ggf. unvollständig).",
            f"\n\nInformation {'sufficient' if sufficient else 'not sufficient'} for a conclusive assessment. "
            "The reporting deadline runs regardless of missing information (Art. 87 MDR; the initial report may be incomplete)."))

    md = L(lang, "## Medizinisch-technische Begründung\n\n", "## Medical-technical rationale\n\n") + \
        "\n\n".join(f"### {s['title']}\n\n{s['content']}" for s in sections)
    return md, sections
