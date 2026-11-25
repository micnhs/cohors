"""Human-readable labels (en/de) for report payload fields, enum values and section titles.

Single source for the report editor API (``to_sections``), the PDF renderer and the periodic report view. Terminology
follows the MIR form 7.3.1 (MDCG 2023-3), the EUDAMED vigilance module and MDCG 2022-21 (PSUR). Internal codes in the
payload stay unchanged; only the display text is localised. The frontend keeps a copy in
``frontend/src/i18n/locales/{en,de}/labels.json`` (``reportField``/``reportSection``/``reportEnum``); a backend test
keeps both in sync.
"""
from __future__ import annotations

import re

# --------------------------------------------------------------------------------------------- section titles
SECTION_TITLES: dict[str, tuple[str, str]] = {  # key -> (en, de)
    "general": ("General information", "Allgemeine Angaben"),
    "manufacturer": ("Manufacturer", "Hersteller"),
    "authorisedRepresentative": ("Authorised representative", "Bevollmächtigter"),
    "device": ("Medical device", "Medizinprodukt"),
    "devices": ("Medical devices", "Medizinprodukte"),
    "incident": ("Incident", "Vorkommnis"),
    "investigation": ("Manufacturer investigation", "Untersuchung des Herstellers"),
    "fsca": ("Field safety corrective action (FSCA / FSN)", "Sicherheitskorrekturmaßnahme im Feld (FSCA / FSN)"),
    "trend": ("Trend analysis", "Trendanalyse"),
    "psr": ("Periodic summary report", "Periodische Sammelmeldung"),
    "psur": ("Periodic safety update report", "Regelmäßig aktualisierter Bericht über die Sicherheit"),
}

# --------------------------------------------------------------------------------------------- field labels
FIELD_LABELS: dict[str, tuple[str, str]] = {
    # general / administrative
    "schemaVersion": ("Schema version", "Schemaversion"),
    "reportType": ("Report type", "Meldungsart"),
    "reportVersion": ("Report version", "Berichtsversion"),
    "previousReference": ("EUDAMED reference of the initial report", "EUDAMED-Referenz der Erstmeldung"),
    "reportId": ("Report ID", "Bericht-ID"),
    "caseNumber": ("Manufacturer reference number", "Referenznummer des Herstellers"),
    "jurisdiction": ("Jurisdiction", "Jurisdiktion"),
    "form": ("Reporting form", "Meldeformular"),
    "generalComments": ("General comments", "Allgemeine Anmerkungen"),
    # actors
    "name": ("Name", "Name"),
    "country": ("Country", "Land"),
    "srn": ("Single Registration Number (SRN)", "Einmalige Registrierungsnummer (SRN)"),
    # device
    "basicUdiDi": ("Basic UDI-DI", "Basis-UDI-DI"),
    "udiDi": ("UDI-DI", "UDI-DI"),
    "tradeName": ("Trade name", "Handelsname"),
    "model": ("Model / catalogue number", "Modell / Katalognummer"),
    "deviceFamily": ("Device family", "Produktfamilie"),
    "riskClass": ("Risk class", "Risikoklasse"),
    "emdnCode": ("EMDN code", "EMDN-Code"),
    "legacyDevice": ("Legacy device (MDD/AIMDD)", "Altprodukt (MDD/AIMDD)"),
    "lotNumber": ("Lot / batch number", "Los- / Chargennummer"),
    "notifiedBodyNumber": ("Notified body number", "Kennnummer der Benannten Stelle"),
    "certificateNumber": ("Certificate number", "Zertifikatsnummer"),
    # incident
    "awarenessDate": ("Date of manufacturer awareness", "Datum der Kenntnisnahme durch den Hersteller"),
    "incidentDate": ("Date of incident", "Datum des Vorkommnisses"),
    "countryOfIncident": ("Country of incident", "Land des Vorkommnisses"),
    "seriousness": ("Type of reportable incident", "Art des meldepflichtigen Vorkommnisses"),
    "reportingTimelineDays": ("Reporting timeline (days)", "Meldefrist (Tage)"),
    "eventDescription": ("Description of the incident", "Beschreibung des Vorkommnisses"),
    "patientOutcome": ("Health impact (patient outcome)", "Auswirkung auf die Gesundheit (Patientenfolgen)"),
    "numberOfPatientsAffected": ("Number of patients affected", "Anzahl betroffener Patienten"),
    "patient": ("Patient information", "Angaben zum Patienten"),
    "pseudonym": ("Patient pseudonym", "Patienten-Pseudonym"),
    "ageYears": ("Age (years)", "Alter (Jahre)"),
    "sex": ("Sex", "Geschlecht"),
    "imdrfCodes": ("IMDRF codes (Annex A/E/F)", "IMDRF-Codes (Anhang A/E/F)"),
    # The German annex labels (mirrored in frontend/src/i18n/locales/de/labels.json) are our own, unofficial
    # translations; the English IMDRF term (IMDRF AET, Release 2026) is authoritative.
    "A": ("Annex A – Medical device problem", "Anhang A – Problem mit dem Medizinprodukt"),
    "E": ("Annex E – Health effect (clinical signs)", "Anhang E – Gesundheitliche Auswirkung (klinische Zeichen)"),
    "F": ("Annex F – Health effect (impact)", "Anhang F – Gesundheitliche Auswirkung (Folgen)"),
    # investigation
    "preliminaryResults": ("Manufacturer's preliminary results", "Vorläufige Ergebnisse des Herstellers"),
    "causality": ("Causal relationship (MDCG 2023-3)", "Kausalzusammenhang (MDCG 2023-3)"),
    "similarIncidentsCount": ("Number of similar incidents", "Anzahl ähnlicher Vorkommnisse"),
    "correctiveAction": ("Initial corrective / preventive actions", "Erste Korrektur- / Vorbeugemaßnahmen"),
    "medicalTechnicalRationale": ("Medical and technical rationale", "Medizinisch-technische Begründung"),
    # FSCA
    "actionType": ("Type of action", "Art der Maßnahme"),
    "reasonForFsca": ("Reason for the FSCA", "Grund für die FSCA"),
    "actionDescription": ("Description of the action", "Beschreibung der Maßnahme"),
    "countriesAffected": ("Countries affected", "Betroffene Länder"),
    "lots": ("Affected lots", "Betroffene Lose"),
    "fsn": ("Field safety notice (FSN)", "Sicherheitsanweisung im Feld (FSN)"),
    "summary": ("Summary", "Zusammenfassung"),
    "language": ("Language", "Sprache"),
    # trend (MTR)
    "indicators": ("Trend indicators (PMS plan)", "Trendindikatoren (PMS-Plan)"),
    "indicatorId": ("Indicator", "Indikator"),
    "imdrfCode": ("IMDRF code", "IMDRF-Code"),
    "method": ("Statistical method", "Statistische Methode"),
    "threshold": ("Threshold", "Schwellenwert"),
    "observationWindow": ("Observation window", "Beobachtungszeitraum"),
    "start": ("From", "Von"),
    "end": ("To", "Bis"),
    "baselineRate": ("Baseline rate (per 1,000)", "Basisrate (je 1.000)"),
    "observedRate": ("Observed rate (per 1,000)", "Beobachtete Rate (je 1.000)"),
    "eventCount": ("Number of events", "Anzahl Ereignisse"),
    "exposure": ("Exposure (devices)", "Exposition (Produkte)"),
    "pValue": ("p-value", "p-Wert"),
    "confidenceIntervalLower": ("95% confidence interval – lower", "95%-Konfidenzintervall – unten"),
    "confidenceIntervalUpper": ("95% confidence interval – upper", "95%-Konfidenzintervall – oben"),
    "breach": ("Statistically significant increase", "Statistisch signifikanter Anstieg"),
    "pmsPlanVersion": ("PMS plan version", "PMS-Plan-Version"),
    "series": ("Time series", "Zeitreihe"),
    "period": ("Period", "Zeitraum"),
    "trendDescription": ("Description of the trend", "Beschreibung des Trends"),
    "riskAssessment": ("Risk assessment", "Risikobewertung"),
    "actionsTaken": ("Actions taken", "Ergriffene Maßnahmen"),
    "countriesConcerned": ("Countries concerned", "Betroffene Länder"),
    "lineageTag": ("Data lineage", "Datenherkunft"),
    "dataAsOf": ("Data as of", "Datenstand"),
    "statsVersion": ("Statistics version", "Statistikversion"),
    "rulesetVersion": ("Rule set version", "Regelwerksversion"),
    "kbSnapshot": ("Knowledge base snapshot", "Wissensbasis-Stand"),
    # PSR
    "agreementReference": ("PSR agreement reference", "Referenz der PSR-Vereinbarung"),
    "coordinatingAuthority": ("Coordinating competent authority", "Koordinierende zuständige Behörde"),
    "participatingCountries": ("Participating countries", "Beteiligte Länder"),
    "reportingPeriod": ("Reporting period", "Berichtszeitraum"),
    "numberOfEvents": ("Number of events", "Anzahl Ereignisse"),
    "cases": ("Individual cases", "Einzelfälle"),
    "caseReference": ("Case reference", "Fallreferenz"),
    "eventDate": ("Event date", "Ereignisdatum"),
    "analysis": ("Analysis", "Analyse"),
    # PSUR (MDCG 2022-21)
    "notifiedBody": ("Notified body", "Benannte Stelle"),
    "number": ("Number", "Kennnummer"),
    "leadingBasicUdiDi": ("Leading Basic UDI-DI", "Führende Basis-UDI-DI"),
    "salesVolume": ("Sales volume by market (sect. 4)", "Verkaufsvolumen je Markt (Abschn. 4)"),
    "populationEstimate": ("Estimated patient population", "Geschätzte Patientenpopulation"),
    "incidentSummary": ("Incidents by IMDRF code (sect. 5)", "Vorkommnisse nach IMDRF-Code (Abschn. 5)"),
    "term": ("Term", "Begriff"),
    "serious": ("Serious", "Schwerwiegend"),
    "count": ("Count", "Anzahl"),
    "seriousIncidents": ("Serious incidents (sect. 5)", "Schwerwiegende Vorkommnisse (Abschn. 5)"),
    "nonSeriousIncidents": ("Non-serious incidents", "Nicht schwerwiegende Vorkommnisse"),
    "trendSummary": ("Trend reports (sect. 6)", "Trendberichte (Abschn. 6)"),
    "fscaSummary": ("Field safety corrective actions (sect. 7)", "Sicherheitskorrekturmaßnahmen im Feld (Abschn. 7)"),
    "capaSummary": ("Corrective and preventive actions (sect. 8)", "Korrektur- und Vorbeugemaßnahmen (Abschn. 8)"),
    "literatureSummary": ("Literature review (sect. 9)", "Literaturrecherche (Abschn. 9)"),
    "pmcfSummary": ("Post-market clinical follow-up (sect. 10)", "Klinische Nachbeobachtung nach dem Inverkehrbringen (Abschn. 10)"),
    "benefitRiskConclusion": ("Benefit-risk conclusion (sect. 11)", "Schlussfolgerung zum Nutzen-Risiko-Verhältnis (Abschn. 11)"),
    "approvedBy": ("Approved by", "Freigegeben von"),
    "role": ("Role", "Rolle"),
    "at": ("Date", "Datum"),
    "userId": ("User", "Benutzer"),
}

# --------------------------------------------------------------------------------------------- enum values
OUTCOMES = {
    "DEATH": ("Death", "Tod"),
    "LIFE_THREATENING": ("Life-threatening illness or injury", "Lebensbedrohliche Erkrankung oder Verletzung"),
    "PERMANENT_IMPAIRMENT": ("Permanent impairment of a body structure or function",
                             "Dauerhafte Beeinträchtigung einer Körperstruktur oder -funktion"),
    "SURGICAL_INTERVENTION": ("Medical or surgical intervention", "Medizinischer oder chirurgischer Eingriff"),
    "HOSPITALISATION": ("Hospitalisation or prolongation of hospitalisation",
                        "Krankenhausaufnahme oder Verlängerung des Krankenhausaufenthalts"),
    "MEDICAL_INTERVENTION_TO_PREVENT": ("Intervention to prevent serious deterioration",
                                        "Eingriff zur Verhinderung einer schwerwiegenden Verschlechterung"),
    "SERIOUS": ("Serious deterioration of health", "Schwerwiegende Verschlechterung des Gesundheitszustands"),
    "NON_SERIOUS": ("Non-serious", "Nicht schwerwiegend"),
    "NONE": ("No health impact", "Keine gesundheitliche Auswirkung"),
}
ENUMS: dict[str, dict[str, tuple[str, str]]] = {
    "seriousness": {
        "SERIOUS_PUBLIC_HEALTH_THREAT": ("Serious public health threat", "Schwerwiegende Gefahr für die öffentliche Gesundheit"),
        "DEATH": ("Death", "Tod"),
        "SERIOUS_DETERIORATION": ("Unanticipated serious deterioration in state of health",
                                  "Unerwartete schwerwiegende Verschlechterung des Gesundheitszustands"),
        "OTHER_SERIOUS": ("Other serious incident", "Sonstiges schwerwiegendes Vorkommnis"),
        "NON_SERIOUS": ("Non-serious incident", "Nicht schwerwiegendes Vorkommnis"),
    },
    "causality": {
        "NOT_RELATED": ("Not related", "Kein Zusammenhang"),
        "POSSIBLE": ("Possible", "Möglich"),
        "PROBABLE": ("Probable", "Wahrscheinlich"),
        "CAUSAL_RELATIONSHIP": ("Causal relationship", "Kausalzusammenhang"),
        "UNDER_INVESTIGATION": ("Under investigation", "In Untersuchung"),
    },
    "patientOutcome": OUTCOMES,
    "sex": {"M": ("Male", "Männlich"), "F": ("Female", "Weiblich"), "MALE": ("Male", "Männlich"),
            "FEMALE": ("Female", "Weiblich"), "D": ("Diverse", "Divers"), "U": ("Unknown", "Unbekannt"),
            "UNKNOWN": ("Unknown", "Unbekannt")},
    "jurisdiction": {"EU": ("EU (EUDAMED)", "EU (EUDAMED)"), "IE": ("Ireland (HPRA)", "Irland (HPRA)"),
                     "GB": ("Great Britain (MHRA)", "Großbritannien (MHRA)"),
                     "NI": ("Northern Ireland (MHRA)", "Nordirland (MHRA)")},
    "reportStatus": {
        "DRAFT": ("Draft", "Entwurf"), "APPROVED": ("Approved (PRRC)", "Freigegeben (PRRC)"),
        "SUBMITTED": ("Submitted – awaiting acknowledgement", "Übermittelt – warte auf Quittung"),
        "ACKNOWLEDGED": ("Acknowledged", "Quittiert"), "FAILED": ("Failed", "Fehlgeschlagen"),
    },
    "reportType": {
        "MIR_INITIAL": ("MIR – initial report", "MIR – Erstmeldung"),
        "MIR_FOLLOWUP": ("MIR – follow-up report", "MIR – Folgemeldung"),
        "MIR_FINAL": ("MIR – final report", "MIR – Abschlussmeldung"),
        "FSCA": ("FSCA report", "FSCA-Meldung"), "TREND": ("Trend report (MTR)", "Trendmeldung (MTR)"),
        "PSR": ("Periodic summary report (PSR)", "Periodische Sammelmeldung (PSR)"),
        "PSUR": ("Periodic safety update report (PSUR)", "PSUR"),
    },
    "form": {"MIR_7_3_1": ("EU MIR form 7.3.1", "EU-MIR-Formular 7.3.1"),
             "MHRA_GB_MIR": ("MHRA MIR form (GB)", "MHRA-MIR-Formular (GB)")},
    "actionType": {"RECALL": ("Recall", "Rückruf"), "MODIFICATION": ("Device modification", "Produktänderung"),
                   "ADVICE": ("Advice on use", "Hinweise zur Anwendung"), "EXCHANGE": ("Exchange", "Austausch"),
                   "DESTRUCTION": ("Destruction", "Vernichtung"), "RETROFIT": ("Retrofit", "Nachrüstung")},
    "method": {"POISSON_EXACT": ("Poisson exact test", "Exakter Poisson-Test"), "POISSON": ("Poisson exact test", "Exakter Poisson-Test"),
               "CUSUM": ("CUSUM", "CUSUM"), "THRESHOLD": ("Fixed threshold", "Fester Schwellenwert"),
               "PRR": ("Proportional reporting ratio (PRR)", "Proportional Reporting Ratio (PRR)")},
    "riskClass": {"III": ("Class III", "Klasse III"), "IIb": ("Class IIb", "Klasse IIb"), "IIa": ("Class IIa", "Klasse IIa"),
                  "I": ("Class I", "Klasse I")},
}
BOOLEAN = {"true": ("Yes", "Ja"), "false": ("No", "Nein")}

# field types for the editor (``to_sections``); anything else is "text"
MARKDOWN = {"medicalTechnicalRationale"}
MULTILINE = {"eventDescription", "preliminaryResults", "correctiveAction", "trendDescription", "riskAssessment", "reasonForFsca",
             "actionDescription", "benefitRiskConclusion", "analysis", "trendSummary", "fscaSummary", "capaSummary",
             "literatureSummary", "pmcfSummary", "generalComments", "actionsTaken", "summary"}
DATES = {"awarenessDate", "incidentDate", "eventDate", "start", "end"}
ENUM_LIST = {"patientOutcome"}
IMDRF_ANNEX = {"incident.imdrfCodes", "fsca.imdrfCodes", "psr.imdrfCodes"}
MAP_FIELDS = {"salesVolume"}  # dict with dynamic keys (market -> number) shown as a table

_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def lang_of(lang: str | None) -> int:
    return 1 if (lang or "en").lower().startswith("de") else 0


def humanize(key: str) -> str:
    """Fallback for unknown keys: 'someFieldName' / 'SOME_CODE' -> 'Some field name'."""
    s = key.replace("_", " ") if "_" in key else _CAMEL.sub(" ", key)
    s = s.strip().lower()
    return s[:1].upper() + s[1:] if s else key


def field_label(key: str, lang: str | None = "en") -> str:
    """Label of a payload field; ``key`` may be a dotted path (the last part is used)."""
    leaf = key.split(".")[-1]
    t = FIELD_LABELS.get(leaf)
    return t[lang_of(lang)] if t else humanize(leaf)


def section_title(key: str, lang: str | None = "en") -> str:
    t = SECTION_TITLES.get(key)
    return t[lang_of(lang)] if t else field_label(key, lang)


def enum_label(field: str, code: str | None, lang: str | None = "en") -> str:
    if code is None or code == "":
        return ""
    t = ENUMS.get(field.split(".")[-1], {}).get(str(code))
    return t[lang_of(lang)] if t else str(code)


def bool_label(v: bool, lang: str | None = "en") -> str:
    return BOOLEAN["true" if v else "false"][lang_of(lang)]


def frontend_resources(lang: str) -> dict:
    """The label resources as stored in the frontend ``labels.json`` (sync test / generator)."""
    i = lang_of(lang)
    return {"reportSection": {k: v[i] for k, v in SECTION_TITLES.items()},
            "reportField": {k: v[i] for k, v in FIELD_LABELS.items()},
            "reportEnum": {f: {c: t[i] for c, t in m.items()} for f, m in ENUMS.items()}}


class LocalLabels(dict):
    """Mapping key -> (en, de) that resolves to the request UI language (server_texts.ui_lang) on lookup."""

    def _pick(self, pair, lang=None):
        from ..server_texts import ui_lang

        return pair[lang_of(lang or ui_lang())]

    def __getitem__(self, key):
        return self._pick(dict.__getitem__(self, key))

    def get(self, key, default=None):
        return self._pick(dict.__getitem__(self, key)) if dict.__contains__(self, key) else default

    def de(self, key):
        return self._pick(dict.__getitem__(self, key), "de")

    def en(self, key):
        return self._pick(dict.__getitem__(self, key), "en")

    def items(self):
        return [(k, self[k]) for k in self]

    def values(self):
        return [self[k] for k in self]
