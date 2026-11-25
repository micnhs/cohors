# PMS-Pilot Klasse-III-Implantate – Architektur- & Implementierungskonzept

**Projekt:** Agentic Post-Market Surveillance (PMS) Pilot · **Repo:** `micnhs/cohors` · **Stand:** 19.11.2026 · **Version:** 0.9 (Pilot)

Grundlagen: Case Study 5, *PMS Klasse III – Rechtliche Bewertung*, *Regulatorische Analyse PMS/Vigilanz/PSUR/EUDAMED (08.10.2026)*, *PMS Technical Reference Architecture Paper v1.0 (24.09.2026)* (im Folgenden „RefArch“), EUDAMED M2M User Guide, die EUDAMED Technical Documentation und die Playground-Dokumentation.

---

## 1. Analyse der Unterlagen – Kernergebnisse

| # | Erkenntnis | Quelle | Konsequenz für den Piloten |
|---|---|---|---|
| A1 | **Fristen für Vigilanzmeldungen** (Art. 87 MDR): 2 Tage bei schwerwiegender Gefahr für die öffentliche Gesundheit, 10 Tage bei Tod oder unerwarteter schwerwiegender Verschlechterung, 15 Tage für sonstige schwerwiegende Vorkommnisse. Die Frist läuft ab dem Kenntnisdatum (*awareness date*). Unvollständige Erstmeldungen sind zulässig. | Analyse, RefArch 2.2, 7.4 | Der Deadline-Agent rechnet ab dem awareness date. Die Frist wird zusätzlich als Ledger-Eintrag festgeschrieben. |
| A2 | Das **MIR-Formular 7.3.1** ist seit 01.05.2026 verpflichtend. | Analyse, RefArch 8.6 | Das kanonische Datenmodell bildet die MIR-7.3.1-Sektionen ab (Abschnitte 1.x–3.x). |
| A3 | **EUDAMED:** Die Module Actor, UDI/Device, Notified Bodies & Certificates sowie Market Surveillance sind seit 28.05.2026 verpflichtend. Das Modul **Vigilanz/PMS ist noch nicht live** (Roadmap Q2 2027). Ab der Funktionsmitteilung gilt eine Übergangszeit von 6 Monaten. | Analyse, RefArch 13.2.1 | Ein konfigurierbares Submission-Gateway mit den Kanälen *EUDAMED M2M*, *national interim* (HPRA, MHRA MORE) und einem **Simulator**. |
| A4 | **M2M-Anbindung:** AS4 (eDelivery, e-SENS-Profil) über einen eigenen Access Point zum EUDAMED-Access-Point (Domibus). Die Nachrichten sind SOAP mit Base64-codiertem XML-Payload. Nachrichtentypen: Push, PullRequest, PullResponse, Acknowledge (mit ackCode und processing report). Felder: serviceID, serviceOperation, serviceAccessToken, nodeCode (SRN), nodeID (partyID), messageID und correlationID (UUID), Paging. Vor dem Produktivbetrieb ist eine erfolgreiche Übermittlung im Playground Pflicht. | M2M Guide, RefArch 13.2.3 | Der Simulator bildet genau dieses Protokoll nach. Umschaltbare Modi: SIMULATOR → PLAYGROUND → PRODUCTION. |
| A5 | Vor jeder Meldung (PSUR, Incident, FSCA, Trend) müssen die betroffenen Geräte registriert sein (Art. 123(3)(ec)). | RefArch 13.2.4 | Vor der Submission findet ein Pre-Check gegen den Actor-, Device- und Zertifikats-Stammdatenbestand statt. |
| A6 | **Großbritannien:** UK MDR Part 4A, Meldung über MHRA MORE mit GB-Formular. **Nordirland:** EU MDR mit der MHRA als zuständiger Behörde (Meldung über MORE mit EU-Formular). **Irland:** HPRA, bis VGL live ist. | Analyse, RefArch 2.6, 13.3 | Versionierte, jurisdiktionsspezifische **Rule Packs** EU / IE / GB / NI. |
| A7 | **Trendmeldung** (Art. 88, MTR): Methode und Schwelle sind im PMS-Plan definiert. **PSR** nur nach Vereinbarung mit der Behörde. **PSUR** mindestens jährlich, Übermittlung an die benannte Stelle (NB). | Analyse, RefArch 2.2, 12.4 | Der PMS-Plan wird als *ausführbare Konfiguration* abgebildet (Indikatoren, Schwellen, Beobachtungsfenster). Statistik ist deterministisch. Reproduzierbarkeit über Lineage. |
| A8 | **Menschliche Gates sind Pflicht** für: Meldepflicht, Kausalität, Nutzen-Risiko, CAPA/FSCA, PSUR-Schlussfolgerungen, Submission, Abschluss als „nicht meldepflichtig“ und Stammdatenänderungen. Vier-Augen-Prinzip für FSCA, PSUR und Submission. | Analyse, RefArch 1.3 | KI liefert nur Vorschläge (Autonomie L2–L4 laut Case Study). Alle Entscheidungen werden im Ledger hash-verkettet protokolliert. |
| A9 | **Unveränderliche Provenienzkette** von der Quelle über den Agenten-Output, die menschliche Änderung und die Begründung bis zur Freigabe. Modell-, Prompt-, Regel- und Wissensbasis-Versionen werden mitgespeichert. Aufbewahrung 15 Jahre (Art. 10(8)). | Analyse, RefArch 14.5 | → **Azure SQL Ledger ist erforderlich** (siehe Abschnitt 6). |
| A10 | **DSGVO** (Art. 6(1)(c), Art. 9(2)(i)): Datenminimierung und Pseudonymisierung bereits beim Intake. Nachforderungen müssen zweckgebunden sein. Fehlende Daten sind **kein** Ausschluss der Kausalität, und Meldefristen laufen trotzdem weiter. | Rechtliche Bewertung | PII-Redaction beim Intake. Ein „Information Request“-Vorgang wird dokumentiert. Die Fristen laufen unabhängig weiter. |
| A11 | **EU AI Act, GAMP 5, ISO 13485, Part-11-Äquivalent.** KPIs der Case Study: 70 % schnellerer Weg vom Signal zur Entscheidung, null verspätete Meldungen, 60 % weniger PSUR-Aufwand. | Case Study | Evaluations, Versionierung, Override-Tracking. KPI-Dashboard. |

---

## 2. Zielbild (logische Architektur)

```mermaid
flowchart LR
  subgraph Quellen
    S1[Klinik-Meldungen / Arztbriefe]
    S2[Literatur]
    S3[EUDAMED / Behörden-Notices]
    S4[Interne QS-Tests]
    S5[Patientenmeldungen]
    S6[Social Media]
  end
  U[Reviewer Web-App] --> WAF[App Gateway WAF_v2]
  Quellen --> API
  WAF --> FE[Frontend React]
  WAF --> API[PMS Backend API]
  API --> ORCH[Workflow-Orchestrator]
  ORCH --> AG[Foundry Agents]
  AG --> CU[Content Understanding]
  AG --> FIQ[Foundry IQ / AI Search]
  AG --> FAB[Fabric IQ Ontology + Data Agent]
  API --> SQL[(Azure SQL Ledger)]
  SQL -- Mirroring --> FAB
  API --> GW[EUDAMED Gateway]
  GW --> SIM[AS4 Simulator]
  GW -.-> EUD[EUDAMED Playground / Prod]
  API --> OBS[App Insights / OTel]
```

Diagramm-Hinweis: Die gestrichelte Kante zu EUDAMED steht für Phase 2 bzw. die Playground-Anbindung.

**Abbildung auf die RefArch.** Die Processes P-01…P-08 werden vom Workflow-Orchestrator ausgeführt. Komponenten-Mapping:

- C-01…C-03 (Intake): Intake-Agent und Content Understanding.
- C-04…C-06 (Case Management): Backend inklusive Zustandsmaschine.
- C-07 (Trend): Statistik-Service.
- C-11 / C-12: Report Assembly und EUDAMED-Gateway.
- C-14: Fabric.
- C-18: SQL Ledger.
- C-21 (AI Governance): Foundry-Evaluations und Versionsregister.
- C-25: PMS-Plan als Konfiguration.

---

## 3. Technologiebewertung (geprüfter Einsatzzweck)

| Baustein | Einsatz im Piloten | Begründung / Abgrenzung | Entscheidung |
|---|---|---|---|
| **Azure AI Foundry Agent Service** | Laufzeit der sechs Fach-Agenten mit Tools: Function Calling, AI Search / Foundry IQ, Fabric Data Agent. Tracing. Evaluations. | Gefordert. Bringt verwaltete Threads, Tool-Orchestrierung, Tracing und Evaluierung mit. | **Ja** |
| **Foundry IQ** (Knowledge Bases auf AI Search, agentic retrieval) | Wissensbasis „Regulatorik“ (MDR, MDCG 2023-3, IMDRF Annex A–G Codes, UK MDR) sowie „Produktwissen“ (IFU, Risikomanagementakte, PMS-Plan, Literatur). | Zitierfähiges, mehrstufiges Retrieval mit Quellenbelegen. Erfüllt die Nachweispflicht der Agenten-Outputs. | **Ja** |
| **Azure AI Search** | Unterbau von Foundry IQ. Zusätzlich ein Vektor-/Hybrid-Index „historische Signale“ für die Ähnlichkeitssuche (Korrelation). | Semantische Ähnlichkeit von Fallnarrativen lässt sich mit SQL bzw. Ontology nicht abbilden. | **Ja** |
| **Fabric (Mirroring, SQL-Analytics-Endpoint) + Fabric IQ Ontology** | Kanonisches Analysemodell: Device, Lot, Actor, Certificate, Signal, Case, IMDRF-Code, Report, FSCA/CAPA, Exposure (Verkaufszahlen). Azure SQL wird kontinuierlich nach OneLake gespiegelt. Die Ontology bindet die Entitäten live an die Views `pms_ontology.*` im SQL-Analytics-Endpoint und bildet die Beziehungen als Graph ab. | Korrelationen über Entitäten hinweg, etwa „alle Signale zu Lot X über alle Quellen“ oder „gleicher IMDRF-Code in anderen Produktfamilien“. Exposure-Nenner für die Statistik. | **Ja** |
| **Fabric Data Agent** | Wird Foundry-Agenten als Tool bereitgestellt. Natürlichsprachige Abfragen gegen Ontology und Semantic Model, z. B. für historische Korrelation und Trend-Kontext. | Damit fragen die Agenten das Datenmodell ab, ohne eigenen SQL-Zugriff zu benötigen. | **Ja** (Pilot: ein Agent) |
| **Semantisches Modell (Power BI, Direct Lake)** | Kennzahlen für MTR, PSR und PSUR: Inzidenzrate je 1.000 Implantate, Raten je IMDRF-Code, Quartal oder Region, Schwellwertverletzungen. Grundlage für Dashboards und den Data Agent. | Sinnvoll: Kennzahlen werden **einmal** definiert und konsistent genutzt (Dashboard, Data Agent, PSUR-Tabellen). Die Reproduzierbarkeit ist über das Lineage-Tag nachvollziehbar. | **Ja** |
| **Azure Content Understanding** | Strukturierte Extraktion aus Arztbriefen und Klinikmeldungen (PDF, Scan), MIR-ähnlichen Formularen, Studien-PDFs und E-Mails. Felder: Gerät/UDI, Lot, Implantationsdatum, Ereignis, Outcome, Patientenalter. Ein Analyzer je Quelltyp. | Schnellere, robustere Extraktion mit Konfidenzwerten als reines LLM-Prompting. Unterstützt den Mensch-im-Loop bei niedriger Konfidenz. | **Ja** (zwei Analyzer im Piloten) |
| **Azure SQL Database (Ledger)** | System of Record für Fälle, Entscheidungen, Fristen und Submissions. Append-only Audit Trail. | Siehe Abschnitt 6. | **Ja** |
| **Azure Container Apps** | Hosting für Backend, Gateway/Simulator und Frontend. Ein Container Apps Job für den Deadline-Agenten (alle 15 Minuten). | Einfach, skalierbar, VNet-integrierbar hinter App Gateway. | **Ja** |
| **Application Gateway WAF_v2** | Einziger öffentlicher Einstieg. OWASP DRS im Prevention Mode, TLS. | Gefordert. | **Ja** |
| Azure AI Language (PII) | Redaction beim Intake (Pseudonymisierungsgrenze laut RefArch 7.3). | Datenminimierung. | Pilot: einfache Regex-/LLM-Redaction. Phase 2: PII-Service plus Vault. |

---

## 4. Multi-Agenten-Design

Die Orchestrierung ist **deterministisch** im Backend umgesetzt (Zustandsmaschine). Fachliche Schritte laufen als Foundry-Agenten. Begründung: GAMP-5-Validierbarkeit und ein reproduzierbarer Ablauf.

Für jeden Agenten-Run werden protokolliert: `agent_name`, `agent_version`, `model`, `model_version`, `prompt_hash`, `ruleset_version`, `kb_snapshot`, `trace_id`. Alles landet im Ledger.

| Agent | Aufgabe | Tools | Autonomie |
|---|---|---|---|
| **1. Signal Intake & Triage** | Quelle klassifizieren, Felder per Content Understanding extrahieren, PII entfernen, Dubletten erkennen, Gerät und Lot dem Stammdatenbestand zuordnen. Awareness date setzen. | CU-Analyzer, Device-Lookup, Dedup-Suche | L4 |
| **2. Medical Assessment** | Medizinische Bewertung: Liegt ein Schaden vor, und wie schwer ist er (Tod, schwerwiegende Verschlechterung, Intervention)? IMDRF-Codes Annex A (Device Problem), E (Clinical Signs), F (Health Effect). Kausalität nach den MDCG-2023-3-Kategorien. Benennt fehlende Informationen. | Foundry IQ (Regulatorik, IFU, Risikomanagementakte) | L2 |
| **3. Correlation & Signal Detection** | Ähnliche historische Fälle (Vektorsuche) finden. Gleiches Lot, gleiche Produktfamilie, gleicher IMDRF-Code. Literatur und Behörden-Notices (FSN anderer Hersteller) einbeziehen. | AI Search (historische Signale), Fabric Data Agent, Foundry IQ (Literatur) | L4 + Benachrichtigung |
| **4. Risk & Criticality** | Statistische Risikoeinschätzung: Rate gegen die Baseline, Poisson-Test, 95-%-CI, CUSUM bzw. Schwelle aus dem PMS-Plan. Abgleich mit dem Risikomanagement (Annex I 3(e)). **MDR-Kritikalität:** serious incident ja/nein, SPHT, Meldekategorie und Frist (2/10/15 Tage), Trend-relevant (Art. 88). Ergebnis ist ein Vorschlag. | Statistik-Tool (Python, deterministisch), Rule Pack EU/IE/GB/NI | L2 |
| **5. Regulatory Reporting** | Nach der Entscheidung des RA-Reviewers: Entwurf MIR 7.3.1 (initial/follow-up/final) bzw. FSCA, Trendreport (MTR), PSR-Eintrag, PSUR-Abschnitte. Mapping auf das EUDAMED-XML (Pilot-Schema). | Report-Templates, Gateway-API | L3 |
| **6. Deadline Watch** | Läuft periodisch. Prüft alle offenen Fristen (Meldung, Follow-up, FSN-Kommentar 48 h, PSUR-Zyklus, Stammdaten-Updates 30 Tage). Eskaliert stufenweise: 50 % → Hinweis, 75 % → Eskalation an PRRC, 90 % → kritischer Alarm. | SQL, Benachrichtigung (UI und E-Mail/Teams in Phase 2) | L4 |

**Lokaler bzw. Offline-Modus:** Ein Provider `AGENT_PROVIDER=mock` liefert deterministische, regelbasierte Ergebnisse. So ist die Demo auch ohne Azure-Zugang lauffähig. Mit `AGENT_PROVIDER=foundry` wird der Foundry Agent Service genutzt (azure-ai-projects bzw. Agent Framework SDK).

### 4.1 Fall-Lebenszyklus (Zustandsmaschine)

```mermaid
stateDiagram-v2
  [*] --> RECEIVED
  RECEIVED --> TRIAGED: Intake-Agent
  TRIAGED --> AI_ASSESSED: Medical + Correlation + Risk
  AI_ASSESSED --> MEDICAL_REVIEW
  MEDICAL_REVIEW --> DEFERRED: Zurückstellen (nicht direkt relevant)
  MEDICAL_REVIEW --> RA_REVIEW: Annehmen / Ändern+Annehmen
  MEDICAL_REVIEW --> INFO_REQUESTED: Nachforderung (Frist läuft weiter)
  INFO_REQUESTED --> MEDICAL_REVIEW
  DEFERRED --> MEDICAL_REVIEW: Reaktivierung (z. B. neuer Trend)
  RA_REVIEW --> CLOSED_NOT_REPORTABLE: nicht meldepflichtig (Begründung)
  RA_REVIEW --> REPORT_DRAFTED: meldepflichtig
  REPORT_DRAFTED --> SUBMISSION_APPROVED: 4-Augen-Freigabe
  SUBMISSION_APPROVED --> SUBMITTED: Gateway
  SUBMITTED --> ACKNOWLEDGED: ackCode OK
  SUBMITTED --> SUBMISSION_FAILED: ackCode Fehler
  SUBMISSION_FAILED --> REPORT_DRAFTED
  ACKNOWLEDGED --> REPORT_DRAFTED: Folgemeldung (RA/PRRC)
  ACKNOWLEDGED --> CLOSED
```

Rollen (Entra-ID-App-Roles): `MedicalReviewer`, `RAReviewer`, `PRRC` (Freigabe), `Auditor` (read-only plus Ledger-Verifikation), `Admin`. Im lokalen Modus erfolgt die Benutzerwahl per Demo-Header.

---

## 5. Kanonisches Datenmodell

Das Modell orientiert sich an RefArch Kapitel 8 (E-01…E-22). Pilotumfang:

| Entität | RefArch | Kernattribute |
|---|---|---|
| Actor | E-17 | SRN, Rolle (MF/AR/IM), Name, Land, Status |
| Certificate | – | NB-Nummer, Zertifikats-Nr., Typ, gültig bis, Basic UDI-DIs |
| DeviceMaster | E-01 | Basic UDI-DI, UDI-DI, Handelsname, Familie (Herzklappe, Stent, Hüfte, Knie, Wirbelsäule, ICD), Klasse, Märkte, EMDN, Legacy-Flag |
| DeviceInstance / Lot | E-02 | UDI-PI, Lot/Serie, Herstelldatum, verkaufte Menge je Markt (Exposure E-16) |
| Signal | E-03 | Quelle (HOSPITAL, LITERATURE, AUTHORITY, EUDAMED, QUALITY_TEST, PATIENT, SOCIAL_MEDIA), Rohdokument-Ref (Blob), extrahierte Felder, Konfidenz, awareness_date, Jurisdiktion |
| Case / Incident | E-04 / E-05 | Status, verknüpfte Signale, Gerät, Lot, Patient-Pseudonym, Ereignisbeschreibung |
| AgentAssessment | – | Agent, Version, Output-JSON, Belege (Zitate), Trace-ID |
| RiskAssessment | E-13 | Rate, Baseline, p-Wert, CI, Methode, Schwelle, PMS-Plan-Version |
| ReportabilityDecision | E-07 | Vorschlag (KI) vs. Entscheidung (Mensch), Kategorie, Frist, Begründung |
| ReviewDecision | – | Rolle, Benutzer, Aktion, Diff der Änderungen, Begründung, Zeitstempel |
| RegulatoryReport | E-08 | Typ (MIR_INITIAL/FOLLOWUP/FINAL, FSCA, TREND/MTR, PSR, PSUR), Version, Kanal, Payload, Status |
| Submission | – | messageID, correlationID, Kanal, ackCode, EUDAMED-Referenz, Processing Report |
| Deadline | – | Typ, Startdatum, Fälligkeit, Status, Eskalationsstufe |
| TrendSignal | E-10 | Indikator, Fenster, Wert, Schwelle, Verletzung |
| PmsPlanIndicator | E-22 | Indikator, Methode, Schwelle, Beobachtungsfenster, Version |
| AuditEvent | E-20 | Append-only. Ereignis, Akteur, Objekt, Payload-Hash, Vorgänger-Hash |
| ImdrfCode | Vokabular | Annex A/E/F (Pilotauszug) |

Die physische Umsetzung als SQL-Schema liegt in `backend/db`. Fabric spiegelt dieses Schema kontinuierlich per Mirroring nach OneLake. Bereinigung und Kennzahlen liegen als SQL-Views (`pms_analytics`, `pms_ontology`) im SQL-Analytics-Endpoint, und die Ontology verwendet dieselben Entitätsnamen. Die Ledger-Historie bleibt als Audit-Nachweis in Azure SQL.

---

## 6. Ledger & Audit Trail – Bewertung

**Ergebnis: Ein Ledger ist erforderlich.** Gründe:

- Unveränderliche Provenienzkette (Analyse, A9).
- Elektronische Aufzeichnungen nach dem Part-11-Äquivalent bzw. EU GMP Annex 11 sowie ISO 13485 4.2.5.
- Integritätsnachweis über die gesamte Aufbewahrungsfrist; die Aufbewahrung selbst leisten Backup, WORM-Speicher und Archiv.
- Prüfbarkeit durch NB und Behörden.

Umsetzung mit **Azure SQL Database Ledger**:

- **Updatable Ledger Tables:** `case`, `review_decision`, `reportability_decision`, `regulatory_report`, `submission`, `deadline`. Die History wird automatisch und kryptografisch verkettet.
- **Append-only Ledger Table:** `audit_event`. Enthält jeden Agenten-Run, jede menschliche Entscheidung und jede Statusänderung.
- **Automatische Digest-Speicherung** in Azure Blob Storage mit Immutability Policy (WORM). Der Endpunkt `GET /api/audit/verify` ruft `sys.sp_verify_database_ledger_from_digest_storage` auf. In der UI gibt es dafür die Ansicht „Integrität geprüft“.
- **Lokaler Modus:** SQL Server 2022 Container (unterstützt Ledger) oder als Fallback SQLite mit Hash-Chain-Emulation.

---

## 7. EUDAMED-Integration (Gateway + Simulator)

Komponente `eudamed-gateway`, eigenständiger Service. Zuordnung RefArch C-12 bzw. IF-07/IF-09.

1. **Canonical → EUDAMED-Mapping:**
   - MIR 7.3.1 (Vigilanz, Pilotschema `pms-pilot-v0`; die offiziellen XSDs für VGL sind noch nicht final).
   - FSCA/FSN, Trend (MTR), PSR, PSUR.
   - Device/UDI, Actor, Certificate (Pull).
2. **AS4/M2M-Client:** Baut SOAP/AS4-Envelopes nach dem M2M Guide:
   - Nachrichtentypen Push, PullRequest, PullResponse, Acknowledge.
   - `serviceID` (z. B. DEVICE, ACTOR, CERTIFICATE, VIGILANCE, PSUR), `serviceOperation` (GET/POST/PUT/PATCH), `serviceAccessToken`, `nodeCode` (SRN), `nodeID` (partyID), `messageID`, `correlationID`, `pageNumber`, `pageSize`.
   - Das XML wird Base64-codiert. Idempotenz über messageID. Retry mit Backoff.
   - Jede gesendete und empfangene Nachricht wird als Evidenz im Blob abgelegt, der Hash im Ledger.
3. **Modi** (`EUDAMED_MODE`):
   - `SIMULATOR`: Standard.
   - `PLAYGROUND`: Konfiguration vorbereitet. Erfordert einen eigenen Access Point (Domibus), die LAA-Freigabe und Security Keys.
   - `PRODUCTION`: Phase 2.
4. **Kanalrouting nach Jurisdiktion:**
   - EU (ohne IE): EUDAMED, sobald VGL live ist, sonst nationale Interim-Kanäle (MDCG 2021-1).
   - IE: HPRA-Paket (E-Mail/PDF).
   - GB: MHRA MORE (GB-Formular).
   - NI: MHRA MORE (EU-Formular).
   - Im Piloten werden HPRA- und MORE-Kanäle simuliert: Das Paket wird erzeugt und der Versand protokolliert.
5. **Simulator (EUDAMED Mock Access Point):**
   - SOAP-Endpoint mit Schema- und Pflichtfeldvalidierung sowie Token-Prüfung.
   - Asynchrones Acknowledge mit `ackCode` (SUCCESS, WARNING, ERROR) und Processing Report je Entität.
   - Vergibt EUDAMED-Referenzen (z. B. `MIR-IE-2026-000123`).
   - Pull-Antworten für Actor, Device und Certificate aus Seed-Daten.
   - **Fehlerinjektion** über eine Admin-API: Latenz, Ablehnung, Timeout, Token abgelaufen, Gerät nicht registriert.
   - Eigene UI-Ansicht „EUDAMED-Postfach“ für die Demo.
6. **Pre-Submission-Check:** Die Geräte sind registriert, der Actor ist aktiv und das Zertifikat ist gültig (Art. 123(3)(ec)).

---

## 8. PMS-Reporting

| Report | Logik im Piloten |
|---|---|
| **MTR / Trend (Art. 88)** | Indikatoren aus dem PMS-Plan, z. B. die Rate nicht-schwerwiegender Vorkommnisse je IMDRF-Code und Familie pro Quartal. Baseline über 8 Quartale. Methoden: Poisson-Exakttest, CUSUM, Schwellwert. Bei einem signifikanten Anstieg wird ein TrendSignal erzeugt, daraus ein Fall und daraus der Trendreport-Entwurf. |
| **PSR (Periodic Summary Report)** | Sammelmeldung gleichartiger, gut bekannter Vorkommnisse, sofern eine Vereinbarung mit der Behörde besteht (Konfigurationsflag je Gerät und Behörde). Quartalsaggregation. |
| **PSUR (Art. 86)** | Generiert je Produktfamilie und Zeitraum: Verkaufszahlen und Population, Vorkommnis-Tabellen (IMDRF), Trends, FSCAs/CAPAs, Literatur, PMCF-Highlights. Den Text für die Nutzen-Risiko-Schlussfolgerung erstellt der Agent als **Entwurf**. Freigabe durch PRRC im Vier-Augen-Prinzip. Übermittlung an die NB über das Gateway. |

Die Zahlen stammen aus deterministischen SQL- und Python-Berechnungen. Das Semantic Model in Fabric liefert dieselben Kennzahlen für die Dashboards. Ein Lineage-Tag (Datenstand, PMS-Plan-Version) wird im Report gespeichert.

---

## 9. Observability & AI Governance

- **OpenTelemetry** in allen Services (`azure-monitor-opentelemetry`), angebunden an Application Insights und Log Analytics. Durchgängige `trace_id` von der UI über die API und die Agenten bis zum Gateway.
- **Foundry Tracing** für Agenten-Runs: Tool-Calls, Tokens, Latenz. Verknüpft mit derselben App-Insights-Ressource.
- **Foundry Evaluations:** Groundedness, Relevance, ein Custom Evaluator für die Genauigkeit der IMDRF-Codierung und der Seriousness-Klassifikation gegen einen Goldstandard aus den Sample-Signalen. Content Safety.
- **Fachliche Metriken:**
  - Signal-to-Decision-Zeit.
  - Fristeinhaltung.
  - **Override-Rate** der menschlichen Reviewer (KI-Vorschlag vs. Entscheidung) als False-Negative-Monitoring.
  - Agenten-Fehlerrate.
  - Gateway-ackCodes.
- **Azure Monitor Workbook** „PMS Operations“. Alerts: Frist zu ≥ 90 % verbraucht, Gateway-Fehler, Agenten-Ausfall (Fail-safe: Der Fall geht dann direkt in die manuelle Bewertung).

---

## 10. Sicherheit & Infrastruktur (Pilot)

- **Netzwerk:**
  - Ein VNet mit den Subnetzen `appgw`, `aca` und `pe` (Private Endpoints), optional `fabric-gw` (VNet Data Gateway).
  - **App Gateway WAF_v2** (OWASP DRS 2.1, Prevention Mode, HTTPS mit Zertifikat aus Key Vault) als einziger öffentlicher Endpunkt.
  - Container Apps Environment als *internal*.
  - Private Endpoints für Azure SQL, Key Vault und Blob Storage. **Keine** Firewall und kein VPN; Private Endpoints für AI Services, Search und ACR folgen in Phase 2.
- **Identität:**
  - Entra ID: App-Registrierung, App-Roles, Easy Auth bzw. MSAL im Frontend.
  - Managed Identities für SQL (Entra-only Auth), Foundry, AI Search, Storage, Content Understanding und Key Vault. Keine Secrets im Code.
- **IaC:** Bicep plus `azure.yaml` (azd). Ein `azd up` erzeugt die komplette Umgebung. Die Fabric-Kapazität (F2; als Kostenmaßnahme des Piloten standardmäßig am Wochenende per Logic Apps pausiert) ist optional in Bicep (`enableFabricCapacity`, Zeitplan `enableFabricSchedule`). Workspace und Fabric-Artefakte richtet ein Skript über die Fabric-REST-API ein, die Artefakte stammen aus `fabric/`.
- **Region:** Sweden Central oder West Europe (EU-Datenresidenz). Die Verfügbarkeit von Foundry und Content Understanding wird geprüft.

---

## 11. Repository-Struktur & Verantwortlichkeiten

```
/docs            Konzept, ADRs, Demo-Skript                (Session A)
/backend         FastAPI (Python 3.12): API, Domain/kanonisches Modell, Workflow,
                 Agents (mock+foundry), Statistik, Rule Packs, Ledger, Reporting,
                 Deadline-Job, db/ (SQL-Schema inkl. Ledger), tests/   (Session A)
/samples         Muster-Eingangssignale + Seed-Daten + Inject-Skript   (Session A)
/foundry         Agent-Definitionen, Prompts, Eval-Datasets   (Session A)
docker-compose.yml  lokaler Gesamtstack                        (Session A)
/eudamed-gateway FastAPI: Mapping, AS4-Client, Simulator, Admin-API, tests/ (Session B)
/frontend        React + TypeScript + Vite + Fluent UI v9      (Session C)
/infra, azure.yaml  Bicep/azd, App GW WAF, ACA, SQL, Foundry, Search, CU, KV, Monitor (Session D)
/fabric          Mirroring, SQL-Views, Ontology, Semantic Model (TMDL), Data-Agent-Config (Session D)
```

Ports lokal: Backend `8000`, Gateway/Simulator `8100`, Frontend `5173`. Jeder Service hat ein eigenes `Dockerfile` im Ordner.

### 11.1 API-Vertrag Backend (`/api`)

| Methode | Pfad | Zweck |
|---|---|---|
| POST | `/signals` · `/signals/upload` (multipart) | Signal einspielen (JSON bzw. Datei mit Metadaten). Startet den Workflow. |
| GET | `/signals` · `/signals/{id}` | Liste und Detail |
| GET | `/cases?status=&jurisdiction=` · `/cases/{id}` | Fälle inkl. Assessments, Belegen, Korrelationen, Risiko, Fristen und Timeline |
| POST | `/cases/{id}/medical-review` | `{action: ACCEPT \| ACCEPT_WITH_CHANGES \| DEFER \| REQUEST_INFO, changes?, justification}` |
| POST | `/cases/{id}/ra-review` | `{decision: REPORTABLE \| NOT_REPORTABLE, reportType, jurisdictions[], channels[], justification}` |
| GET / PUT | `/cases/{id}/reports/{reportId}` | Entwurf ansehen und bearbeiten |
| POST | `/cases/{id}/reports/{reportId}/approve` | Vier-Augen-Freigabe (Freigebender ≠ Ersteller) |
| POST | `/cases/{id}/reports/{reportId}/submit` | Übermittlung über das Gateway |
| GET | `/cases/{id}/audit` · `/audit/verify` | Audit-Timeline und Ledger-Verifikation |
| GET | `/deadlines` · `/alerts` | Fristen und Eskalationen |
| GET / POST | `/reports/trend` · `/reports/psr` · `/reports/psur` | Periodische Reports generieren und abrufen |
| GET / POST | `/master/actors` · `/master/devices` · `/master/certificates` · `/master/sync` | Stammdaten anzeigen und aus EUDAMED ziehen |
| GET | `/dashboard/kpis` · `/me` | KPIs und aktueller Benutzer mit Rollen |
| POST | `/integration/eudamed/ack` | Callback des Gateways (alternativ Polling) |

### 11.2 API-Vertrag Gateway (`/gateway`, Port 8100)

| Methode | Pfad | Zweck |
|---|---|---|
| POST | `/gateway/submissions` | `{reportType, jurisdiction, channel: EUDAMED \| HPRA \| MHRA_MORE, payload (canonical JSON), correlationId}` → `{submissionId, messageId, status: QUEUED}` |
| GET | `/gateway/submissions/{id}` | Status, ackCode, Processing Report, EUDAMED-Referenz, XML-Evidenz |
| POST | `/gateway/masterdata/pull` | `{entity: ACTOR \| DEVICE \| CERTIFICATE, criteria}` → Liste (über AS4 PullRequest/PullResponse) |
| POST | `/sim/as4/msh` | Simulierter EUDAMED Access Point (SOAP) |
| GET / POST | `/sim/admin/*` | Fehlerinjektion, Postfach und Nachrichtenhistorie |

---

## 12. Muster-Eingangssignale (Demo-Set)

Mindestens 15 Signale, fiktiv und ohne echte Personendaten, abgestimmt auf die fiktiven Produkte (z. B. *AortaValve TX* Herzklappe, *Jelmoran DES* Stent, *Gelvaro Pro*, *Lorvinta*, *SpinaDisc C*, *Dunvoral ICD*):

1. **Arztbrief (PDF):** Klappenthrombose sechs Monate nach TAVI, Re-Operation. Ergebnis: schwerwiegend, 15 Tage.
2. **Klinikmeldung (JSON/E-Mail):** Tod nach Stent-Thrombose. Ergebnis: 10 Tage.
3. **Häufung** von drei Meldungen zu ICD-Batterie-Frühentladung, gleiches Lot. Ergebnis: möglicher SPHT, 2 Tage, FSCA.
4. **Interner QS-Test:** Ermüdungsbruch eines Hüftschafts im Labortest, Lot X. Ergebnis: Korrelation mit Feldmeldung.
5. **Literatur-Abstract:** Erhöhte Revisionsrate bei Knie-Implantaten einer Bauform.
6. **Behörden-Notice / FSN** eines Wettbewerbers zu einem ähnlichen Material (BfArM, MHRA).
7. **Patientenmeldung:** Schmerzen, unspezifisch. Ergebnis: nicht schwerwiegend, Trend-Input.
8. **Social-Media-Post:** Gerücht ohne verwertbare Gerätedaten. Ergebnis: zurückstellen.
9. **Folge von nicht-schwerwiegenden Hüft-Lockerungen** im Quartal. Ergebnis: Auslösung des Trendreports (MTR).
10. **GB-Fall** (MHRA MORE) und **NI-Fall** (EU-Formular über MORE).
11. Duplikat zu Signal 2 aus einer anderen Quelle. Ergebnis: Dedup.

Außerdem Seed-Daten:

- Historische Signale der letzten acht Quartale für die Baseline.
- Exposure (Verkaufszahlen je Markt und Quartal).
- Actor (Hersteller-SRN `IE-MF-000012345`), Devices, NB-Zertifikate.
- PMS-Plan-Indikatoren.
- IMDRF-Codeauszug.

Ein Inject-Skript (`samples/inject.py`) spielt die Daten einzeln oder als Szenario ein. Ein Demo-Drehbuch liegt unter `docs/demo-script.md`.

---

## 13. Implementierungsplan Pilot

| Workstream | Inhalt | Session |
|---|---|---|
| A – Core & Agents | Kanonisches Modell, SQL Ledger, Workflow, sechs Agenten (mock + Foundry), Statistik, Rule Packs EU/IE/GB/NI, Reporting (MIR, MTR, PSR, PSUR), Deadline-Job, Samples, docker-compose, Tests | A |
| B – EUDAMED | Gateway, AS4-Client, Mapping, Simulator inkl. Fehlerinjektion, Stammdaten-Pull, Tests | B |
| C – Web-App | Fallliste, Fall-Detail (KI-Ergebnis, Belege, Korrelationen, Risiko, Fristen-Countdown), Medical-Review-Formular, RA-Review, Report-Editor, Freigabe und Submission, Audit-Timeline inkl. Ledger-Verifikation, Fristen/Alerts, Reports (Trend/PSR/PSUR), Stammdaten, EUDAMED-Postfach, Signal-Upload, KPI-Dashboard | C |
| D – Azure & Fabric | Bicep/azd (VNet, App GW WAF, ACA und Job, Azure SQL Ledger, Storage WORM, Foundry Hub/Project, AI Search, Content Understanding, Key Vault, App Insights, Workbook), Fabric-Artefakte (Mirroring, SQL-Views, Ontology, Semantic Model, Data Agent), Foundry-IQ-Index-Setup, Deploy-Doku | D |

Abschluss: Integrationstest des Gesamtstacks lokal (`docker compose up`) mit allen Szenarien. Danach `azd up` in die Ziel-Subscription.

---

## 14. Phase 2 (nach dem Piloten)

- **Echte EUDAMED-Anbindung:** eigener AS4 Access Point (Domibus), Playground-Onboarding, offizielle XSDs für VGL und PSUR, Produktionsfreigabe.
- **Echte MHRA-MORE- und HPRA-Anbindung.** Elektronische Signatur der Submissions.
- **Netzwerk:** vollständige Netzisolation (Private Endpoints, Azure Firewall, VPN/ExpressRoute) und Defender for Cloud.
- **Datenschutz:**
  - Pseudonymisierungs-Vault mit getrennter Schlüsseldomäne (C-19).
  - DPIA, Lawful-Basis-Register, Retention- und Erasure-Engine.
  - Workflow für Informationsnachforderungen bei Kliniken inkl. Rechtsgrundlagenprüfung.
- **CAPA/FSCA-Workflow** vollständig (FSN-Entwurf, 48-h-Kommentarfrist, Effektivitätsprüfung). PMCF-Modul und SSCP-Update.
- **Weitere Quellen:** Registries (NJR, EPRD), Social-Media-Listening-Connector, Literatur-Feeds (PubMed, Embase), FSN-Feeds der Behörden.
- **Validierung und Compliance:** CSV/GAMP-5-Validierung (IQ/OQ/PQ), EU-AI-Act-Konformitätsdokumentation, Modell-Monitoring und Drift.
- **Betrieb:** HA/DR, Multi-Region, Backup-Strategie 15 Jahre. Teams- und E-Mail-Eskalation, Bereitschaftsplanung.
- **Plattform:** Vollständige Ontology inkl. Risikomanagementakte und CER-Verknüpfung. Power-BI-Apps für das Management Review.
