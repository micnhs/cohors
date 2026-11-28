<p align="center"><img src="../frontend/public/brand/cohors-logo-full.png" alt="Cohors" width="220"></p>

# Cohors – KI-gestützte Post-Market-Surveillance und Vigilanz für Klasse-III-Implantate

> **Phase:** alle · **Status:** je nach Phase · **Stand:** 2026-11-28

Cohors ist ein **Prototyp** für die Marktüberwachung (Post-Market Surveillance, PMS) und Vigilanz von Klasse-III-Implantaten in
den Märkten **EU, Irland (IE), Großbritannien (GB) und Nordirland (NI)**. KI-Agenten in Microsoft Foundry bereiten Signale
auf, bewerten sie medizinisch, korrelieren sie und entwerfen Berichte. **Menschen treffen jede regulatorische Entscheidung.**
Fristen, Workflow, Regeln und Statistik sind deterministisch. Jede Entscheidung landet in einem Audit-Trail auf Basis von
Azure-SQL-Ledger-Tabellen.

> **Abgrenzung.** Alle Daten im Repository sind fiktiv. Cohors ist weder ein zugelassenes Medizinprodukt noch eine validierte
> Vigilanz-Software und auch keine produktive Behördenanbindung. Cohors ist kein offizielles Microsoft-Produkt und wird von
> Microsoft nicht unterstützt. EUDAMED, HPRA und MHRA werden im Pilot **simuliert**. Dieses Dokument beschreibt Konzept und
> Ist-Stand. Es ist keine Rechtsberatung und keine Zusicherung regulatorischer Konformität.

**Weiterführend (englisch):** Dokumentation nach Phasen → [docs/README.md](README.md) ·
Phasenregister → [docs/decisions/phase-register.md](decisions/phase-register.md) ·
Installation und Deployment des Piloten → **[docs/pilot/installation/README.md](pilot/installation/README.md)** ·
Pilotarchitektur → [docs/pilot/architecture/README.md](pilot/architecture/README.md) ·
KI-Agenten im Detail → [docs/pilot/agents.md](pilot/agents.md) ·
Fabric-Add-on (Profil F) und Foundry IQ → [docs/pilot/fabric-add-on.md](pilot/fabric-add-on.md), [fabric/README.md](../fabric/README.md) ·
Marktquellen → [docs/pilot/connectors.md](pilot/connectors.md) ·
Lernkreislauf → [docs/pilot/learning-loop.md](pilot/learning-loop.md) ·
Demo → [docs/pilot/demo-script.md](pilot/demo-script.md) ·
Zielarchitektur des Piloten (nächster geplanter Schritt) → [docs/pilot-target/README.md](pilot-target/README.md) ·
Produktionszielarchitektur → [docs/production-architecture/README.md](production-architecture/README.md) ·
Erweiterungen (PLM und ERP, Agent 365 im Piloten, Fine-Tuning-Versuch) → [docs/extensions/README.md](extensions/README.md) ·
Historisches Architekturkonzept (v0.9) → [docs/history/architecture-concept-v0.9.md](history/architecture-concept-v0.9.md)

## Inhalt

1. [Case Study: ein Brief, ein Inlay und eine laufende Frist](#1-case-study-ein-brief-ein-inlay-und-eine-laufende-frist)
2. [Anforderungen und Abläufe](#2-anforderungen-und-abläufe)
3. [Regulatorische Herausforderungen](#3-regulatorische-herausforderungen)
4. [Verbindliches Fristprinzip (MDR Art. 87 Abs. 6/7)](#4-verbindliches-fristprinzip-mdr-art-87-abs-67)
5. [Architektur](#5-architektur)
6. [Umsetzungsstand](#6-umsetzungsstand)
7. [Schnellstart, Agenten, Rollen und Funktionen](#7-schnellstart-agenten-rollen-und-funktionen)
8. [Repository-Struktur](#8-repository-struktur)

---

## 1. Case Study: ein Brief, ein Inlay und eine laufende Frist

**Szenario (fiktiv).** Ein Hersteller von Hüftimplantaten erhält den Brief eines Orthopäden: Ein Keramik-Inlay ist drei
Jahre nach der Implantation gebrochen, und die Patientin musste revidiert werden. Zwei Tage zuvor hatte ein Außendienstmitarbeiter
dieselbe Beschwerde bereits telefonisch notiert. Nach MDCG 2023-3 beginnt die Meldefrist am Tag, an dem **der erste Mitarbeiter
oder Vertreter** des Herstellers von dem möglicherweise schwerwiegenden Vorkommnis erfährt. Die Frist läuft also schon, bevor
der Brief eintrifft. Weitere Hinweise können in Reklamationen, Chargendaten, Literatur, Sicherheitsmitteilungen (FSN) anderer
Behörden und älteren Fällen liegen.

**Ausgangsproblem.** Signale kommen bruchstückhaft und über viele Kanäle. Bei Klasse-III-Implantaten sind die Meldefristen
kurz (2, 10 oder 15 Tage), die Rückverfolgbarkeit über UDI und Charge ist entscheidend, und jede Entscheidung muss später
prüfbar begründet sein. Manuelle Recherche über mehrere Systeme kostet die Zeit, die für die fachliche Bewertung fehlt.

**Rollen und Zielgruppen.**

| Rolle | Aufgabe in Cohors |
|---|---|
| Medical Reviewer | Prüft die KI-Bewertung medizinisch, fordert Informationen nach (`REQUEST_INFO`), stellt zurück (`DEFER`) oder gibt an RA weiter |
| Regulatory Affairs (RA) Reviewer | Entscheidet über die Meldepflicht, bearbeitet Berichte und übermittelt sie |
| PRRC (Art. 15 MDR) | Gibt Berichte frei (Vier-Augen-Prinzip) und erhält Fristeskalationen ab 75 % |
| QA | Steuert den Lernkreislauf: Präzedenzfälle, Gold-Set und Änderungsvorschläge |
| Auditor | Hat Lesezugriff auf Audit-Trail und Ledger-Verifikation |
| Admin | Verwaltet Einstellungen und den Stammdatenabgleich und startet Jobs manuell |
| Architekten und Betrieb | Betreiben die Azure-Plattform, Foundry, AI Search und optional Fabric |

**Ziele des Prototyps.**

- Signale aus heterogenen Quellen strukturiert erfassen und Produkt und Charge zuordnen.
- Eine nachvollziehbare medizinische Bewertung mit unabhängiger Zweitmeinung liefern, als **Vorschlag**.
- Fristen ab Kenntnisdatum deterministisch berechnen und eskalieren.
- Berichte (MIR 7.3.1, FSCA, Trend, PSR, PSUR) als Entwurf erzeugen, freigeben, über einen Gateway-Simulator übermitteln
  und den Vorgang samt ACK auditieren.
- Aus Korrekturen kontrolliert lernen, über Präzedenzfälle und freigegebene Änderungen, **ohne Fine-Tuning**.

**Grenzen.** Cohors liefert keine Wirksamkeits- oder ROI-Kennzahlen. Es gibt keine produktive EUDAMED- oder Behördenanbindung
und keine abgeschlossene Validierung nach ISO 13485 Abschnitt 4.1.6. Die Datenbasis ist synthetisch. Ob das System unter
den AI Act fällt, ist mit der eigenen Rechtsabteilung zu bewerten (siehe Abschnitt 3).

---

## 2. Anforderungen und Abläufe

### 2.1 Wer macht was: KI, Regeln, Jobs und Menschen

| Kategorie | Bausteine | Entscheidet? |
|---|---|---|
| **KI-Agenten** (Microsoft Foundry, Prompt-Agenten) | Signal Intake, Medical Assessment, Medical Reconciliation (Präzedenzabgleich), Medical Verifier (unabhängige Zweitmeinung), Correlation, Risk & Criticality, Regulatory Reporting (plus PSUR-Variante), Literatur-Screening | Nein, nur Vorschläge, Entwürfe und Begründungen |
| **Deterministische Services im Backend** | Workflow- und Zustandsmaschine, Rule Packs EU/IE/GB/NI, Fristberechnung, IMDRF-Codebindung, Statistik und Trend, Vier-Augen-Prüfung, PII-Pseudonymisierung, Berichtsmapping, Audit/Ledger | Setzen Regeln und Fristen technisch um |
| **Hintergrundjobs** (Container Apps Jobs) | Deadline Watch (alle 15 min), FSN-Abruf, EUDAMED-Stammdatenabgleich, Literatur-Monitoring, optional Sync des Suchindex `historical-signals`, SQL-Setup | Nein, sie erzeugen Alarme, Signale und Daten |
| **Menschen** | Medical Reviewer, RA, PRRC, QA | **Ja**, über authentifizierte Freigaben mit Rolle und Begründung |

Das Backend orchestriert die Agenten nacheinander. Agenten haben keine Schreib- oder Freigaberechte: Tool-Aufrufe
(Function Calling) führt das Backend aus, und Ergebnisse werden validiert und auditiert gespeichert. Für jeden Agentenlauf
schreibt das Backend Modell, Modellversion, Reasoning Effort und Prompt-Hash in den Audit-Trail (`AGENT_RUN`).

### 2.2 End-to-End-Prozess

![Fachlicher End-to-End-Prozess](diagrams/readme/prozess-end-to-end.svg)

*Quelle: [prozess-end-to-end.mmd](diagrams/readme/prozess-end-to-end.mmd). Gelb = menschliche Entscheidung,
lila = KI-Vorschlag, blau = deterministisch. Fallstatus laut `backend/app/services/workflow.py`.*

| Schritt | Was passiert | Umsetzung |
|---|---|---|
| 1 Eingang | Klinikmeldungen, Arztbriefe (PDF, Scan, E-Mail), Patientenmeldungen, Literatur, FSN, EUDAMED-Daten. **Eingangszeitpunkt und Kenntniszeitpunkt sind verschieden:** Die Frist beginnt am Kenntnisdatum (`awareness_date`), das früher liegen kann als der Eingang (im Szenario der Anruf beim Außendienst). Im Code gibt es dafür ein Feld; fehlt es, setzt das Backend den Eingangszeitpunkt ein. Dieser Ersatzwert kann zu spät liegen und ist zu prüfen. | `services/pipeline.py`, Connector-Jobs |
| 2 Intake und Extraktion | Bei Text extrahiert ein LLM die Felder, bei Scans und Bildern Content Understanding (`EXTRACTION_MODE=auto`). Der Intake-Agent ordnet Produkt und Charge über das Tool `lookup_device` zu und erkennt Duplikate. **Intake ist daher nicht rein deterministisch.** Nur Workflow und Fristen sind es. | `extraction.py`, `agents/tools.py` |
| 3 Medizinische Bewertung | Stufe 1: Medical Assessment (Schweregrad, IMDRF-Codes, Kausalität). Stufe 2: Reconciliation gegen freigegebene, pseudonymisierte Präzedenzfälle. **Verifier:** Zweitmeinung mit anderem Modell. Er erhält den Eingangskontext ohne die Ergebnisse von Stufe 1 und 2 und ohne Präzedenzfälle. Weicht er ab, markiert das Backend den Fall mit `dissent`. Seit 23.11.2026 erhält er auch technisch keine Fallhistorie, Statistik oder Fabric-Daten; geprüft ist das nur mit Mock-Tests (siehe [Abschnitt 5.2](#52-optionaler-fabric-ontologie-datenfluss)). | `agents/prompts/medical_*.md` |
| 4 Korrelation und Trend | Der Correlation-Agent verknüpft Charge, Gerät, Literatur und FSN. Raten, Konfidenzintervalle und CUSUM rechnet das Backend deterministisch (`stats.py`, `services/trend.py`), optional aus Fabric-Kennzahlen mit SQL-Fallback. | `agents/tools.py` |
| 5 Risiko und Regeln | Der Risk-Agent schlägt eine MDR-Kategorie vor. Das Rule Pack der Jurisdiktion liefert Frist-Schlüssel und Rechtsgrundlage. Weichen Regelwerk und Agenten ab, gelten die strengere Kategorie und die kürzere Frist. | `rules/packs/*.yaml` |
| 6 Frist | Die Frist beginnt am Kenntnisdatum: 2 Tage (Art. 87 Abs. 4), 10 Tage (Abs. 5) oder 15 Tage (Abs. 3), im Pilot in Kalendertagen. **Implementierungsbeschreibung, keine MDR-Vorgabe:** Bei `INSUFFICIENT_INFORMATION` setzt der Code pauschal eine provisorische 15-Tage-Frist, bei einem KI-Ausfall (`AI_FAILED`) eine provisorische 10-Tage-Frist. Ob das die Pflichten im Einzelfall abdeckt, ist eine offene Compliance-Prüfstelle (siehe [Abschnitt 4](#4-verbindliches-fristprinzip-mdr-art-87-abs-67)). | `services/pipeline.py`, `services/deadlines.py` |
| 7 Medical Review | Mögliche Entscheidungen: `ACCEPT`, `ACCEPT_WITH_CHANGES`, `DEFER` oder `REQUEST_INFO`. Außer bei `ACCEPT` ist eine Begründung Pflicht. | `services/reviews.py` |
| 8 RA/PRRC | Entscheidung über die Meldepflicht. `NOT_REPORTABLE` braucht eine Begründung und schließt offene Fristen. | `services/reviews.py` |
| 9–12 Bericht | Entwurf (MIR 7.3.1, FSCA, Trend, PSR, PSUR), Freigabe nach dem Vier-Augen-Prinzip (die freigebende Person darf nicht Autor oder letzter Bearbeiter sein), Übermittlung über das Gateway, ACK. Bei einem Fehler wird der Fall `SUBMISSION_FAILED` und geht zurück in den Entwurf. | `services/submissions.py`, `eudamed-gateway/` |
| 13 Nachmeldung | Nach dem ACK einer `MIR_INITIAL` legt das Backend eine Folgefrist an (Pilot-SLA 30 Tage) für Follow-up- und Final Report. Folgedokumente werden als `FOLLOW_UP`-Signal an den Fall gehängt. | `services/submissions.py`, `api.py` |
| Parallel | **Deadline Watch** eskaliert deterministisch bei 50, 75, 90 und 100 % der Frist, ab 75 % an PRRC. Er nutzt kein LLM. | `jobs/deadline_watch.py` |
| Querschnitt | Audit: jeder Statuswechsel und jeder Agentenlauf als Ledger-Ereignis. Lernkreislauf: Korrekturgründe, Präzedenzfälle und Änderungsvorschläge mit Vier-Augen-Freigabe und Eval-Gate. | `audit.py`, `learning/` |

Weitere Fallwege: `DEFERRED` (zurückgestellt, Reaktivierung manuell oder durch einen neuen Trend), `AI_FAILED` (Fail-safe
statt Fail-silent, erneuter KI-Lauf oder manuelle Bewertung) und der erneute KI-Lauf aus den Review-Status nach
Stammdatenkorrektur.

### 2.3 Fachliche Anforderungen im Überblick

| Bereich | Anforderung | Status im Pilot |
|---|---|---|
| Quellen | Klinik, Patient, Behörde/FSN (BfArM, HPRA, MHRA, ANSM), EUDAMED-Stammdaten, Literatur (PubMed, Europe PMC, Crossref, ClinicalTrials.gov, openFDA) | umgesetzt, Behörden-FSN und Literatur per Job |
| Produkt/Charge | UDI-DI und Charge eindeutig zuordnen | umgesetzt (Charge vor UDI). **Offen:** Ein Widerspruch zwischen UDI und Charge wird nicht markiert. |
| Medizin | unabhängige Zweitmeinung, Dissens sichtbar | Zweitmeinung und Dissens umgesetzt. **Offen:** technische Isolation des Verifiers von Fallhistorie und Fabric (Abschnitt 5.2) |
| Statistik | Raten und Trends deterministisch, Methode nach PMS-Plan | umgesetzt (Backend); Fabric optional |
| Gates | Medical → RA/PRRC → Vier-Augen-Freigabe | umgesetzt |
| Übermittlung | EUDAMED (AS4/M2M), HPRA, MHRA MORE | **simuliert**; Playground- und Produktionsmodus vorbereitet, nicht live nachgewiesen |
| Audit | lückenloser, manipulationserkennbarer Nachweis | Azure-SQL-Ledger-Tabellen, Digests im Storage |
| Lernen | Korrekturen kontrolliert nutzen | Präzedenzfälle, Muster und Change Control; kein Fine-Tuning |

---

## 3. Regulatorische Herausforderungen

| Thema | Anforderung (Quelle) | Antwort im Design |
|---|---|---|
| **Meldefristen** | Schwerwiegende Vorkommnisse unverzüglich, spätestens 15 Tage nach Kenntnis; 10 Tage bei Tod oder unerwarteter schwerwiegender Verschlechterung; 2 Tage bei schwerwiegender Gefahr für die öffentliche Gesundheit ([MDR Art. 87 Abs. 3–5](https://eur-lex.europa.eu/eli/reg/2017/745/oj)) | Versionierte Rule Packs, Fristberechnung außerhalb der KI, Deadline Watch |
| **Unsicherheit** | Unvollständige Erstmeldung mit späterer Nachmeldung zulässig; im Zweifel fristgerecht melden (Art. 87 Abs. 6 und 7) | Siehe [Abschnitt 4](#4-verbindliches-fristprinzip-mdr-art-87-abs-67) |
| **Kenntnisdatum** | Tag 0 ist der Tag, an dem der erste Mitarbeiter oder Vertreter des Herstellers Informationen erhält, nicht erst nach der Untersuchung ([MDCG 2023-3 Rev. 2](https://health.ec.europa.eu/document/download/af1433fd-ed64-4c53-abc7-612a7f16f976_en)) | `awareness_date` an Signal und Fall; Frist ab diesem Datum |
| **Trends** | Statistisch signifikante Zunahme nicht schwerwiegender Vorkommnisse oder erwarteter Nebenwirkungen melden (Art. 88) | Trendstatistik und CUSUM deterministisch; Agent erläutert, Mensch entscheidet |
| **PSUR** | Für Klasse IIb und III mindestens jährlich; für Klasse III und Implantate über EUDAMED an die Benannte Stelle (Art. 86) | PSUR-Entwurf (Agent mit `gpt-6.1-sol`), Zahlen aus dem Backend, Freigabe durch Menschen |
| **PRRC** | Eine verantwortliche Person überwacht unter anderem die PMS- und Vigilanzpflichten (Art. 15) | Rolle `PRRC`, Freigabe und Fristeskalation |
| **Aufbewahrung** | Technische Dokumentation bei Implantaten mindestens 15 Jahre (Art. 10 Abs. 8) | Pilot: WORM-Policy auf Ledger-Digests und Evidenz, **nicht gesperrt** und mit kurzer Retention. Produktivaufbewahrung ist offen. |
| **Märkte und Kanäle** | EU über EUDAMED; IE über HPRA; GB über MHRA MORE (GB-MIR); NI nach dem Windsor Framework mit EU-MIR über MHRA | Gateway-Routing: EU→EUDAMED, IE→HPRA, GB/NI→MHRA_MORE, PSUR nur EUDAMED |
| **EUDAMED** | Vier Module sind seit dem 28.05.2026 verpflichtend (Beschluss (EU) 2025/2371). Das Vigilanzmodul ist noch in Entwicklung und kommt ohne freiwillige Phase. Bis dahin gehen Meldungen an die nationale Behörde ([EUDAMED-Übersicht](https://health.ec.europa.eu/medical-devices-eudamed/overview_en)). MIR-Formular 7.3.1 ist seit dem 01.05.2026 verpflichtend ([PMSV-Formulare](https://health.ec.europa.eu/medical-devices-sector/new-regulations/guidance-mdcg-endorsed-documents-and-other-guidance/pmsv-reporting-forms_en)). | Gateway mit Simulator; `PLAYGROUND`/`PRODUCTION` brauchen einen eigenen Domibus-Access-Point und Playground-Tests ([M2M-Architektur](https://webgate.ec.europa.eu/eudamed-help/en/data-exchange/machine-to-machine/m2m-data-exchange-architecture.html)) |
| **Human Oversight und Vier-Augen-Prinzip** | Entscheidungen durch qualifizierte, benannte Personen | Getrennte Entra-App-Rollen, Freigeber ≠ Autor, Begründungspflicht |
| **Quellen- und Zitatnachweis** | Bewertungen müssen belegbar sein | Agenten zitieren Regelwerk, Produktwissen und Literatur (AI Search/Foundry IQ); Tool-Aufrufe werden auditiert |
| **Datenschutz** | Gesundheitsdaten minimieren (DSGVO Art. 9) | Pseudonymisierte Narrative als LLM-Eingabe (`agents/pii.py`), rollenabhängige Maskierung in der UI. Logs, Traces und Fabric-Data-Agent-Verlauf (bis 28 Tage) sind im Datenregister zu führen. |
| **Auditierbarkeit** | Lückenloser Nachweis | Azure-SQL-Ledger (append-only und updatable Tabellen), automatische Digest-Ablage, Verifikation per `sp_verify_database_ledger`. **Ledger macht Manipulation erkennbar, nicht unmöglich.** |
| **Validierung** | QMS-Software vor dem Ersteinsatz und nach Änderungen validieren (ISO 13485:2016, Abschnitt 4.1.6) | Versionierte Modelle, Prompts und Tools; Eval-Sätze und Gold-Set. Eine formale Validierung ist **nicht** Teil des Piloten. |
| **AI Act** | Einstufung hängt von der Zweckbestimmung ab. Nach der AI-Omnibus-Verordnung (EU) 2026/1744 gelten Hochrisikopflichten für Anhang III ab 02.12.2027 und für Anhang I ab 02.08.2028 ([Kommission](https://digital-strategy.ec.europa.eu/en/news/ai-omnibus-enters-force)). Art. 4 (KI-Kompetenz) gilt in der geänderten Fassung. | Einstufung mit der Rechtsabteilung dokumentieren; Schulung der Reviewer |
| **Rechtsänderungen** | Der Kommissionsvorschlag [COM(2025) 1023](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=COM:2025:1023:FIN) zur gezielten MDR-Revision ist im Gesetzgebungsverfahren ([2025/0404(COD)](https://oeil.europarl.europa.eu/oeil/en/procedure-file?reference=2025/0404(COD))) und nicht in Kraft. | Fristen stehen in versionierten Rule Packs; eine Rechtsänderung wird ein Regel-Release |

---

## 4. Verbindliches Fristprinzip (MDR Art. 87 Abs. 6/7)

**Bestätigte Anforderung:**

1. Fehlende Informationen dürfen eine Meldefrist **nicht anhalten, neu starten oder wegen Unvollständigkeit verschieben**.
2. `REQUEST_INFO` und die Fristüberwachung laufen **parallel**. `REQUEST_INFO` bedeutet weder automatisch `NOT_REPORTABLE` noch
   „keine Frist“.
3. Eingangszeitpunkt, maßgeblicher Kenntniszeitpunkt und fehlende Angaben müssen nachvollziehbar sein.
4. Bei völlig vagen Mitteilungen klärt RA/PRRC den Kenntnisstand. Bleibt ein Zweifel, wird **fristgerecht unvollständig erstgemeldet**
   und später vollständiger nachgemeldet.
5. Aus Art. 87 Abs. 3–5 folgt außerdem: Ist bereits eine kürzere Pflicht erkennbar (2 Tage bei schwerwiegender Gefahr für die
   öffentliche Gesundheit, 10 Tage bei Tod oder unerwarteter schwerwiegender Verschlechterung), darf Unsicherheit oder fehlende
   Information diese Frist **nicht** auf einen späteren Standardtermin verschieben.

**Umsetzungsstand (Fristenschutz R1 und M3; Vertrag: [API-Vertrag §1](pilot/api-contract.md#1-deadline-guard-r1-stable-except-14-provisional) und [§3](pilot/api-contract.md#3-m3-awareness-date-information-gaps-source-awareness-clarification-initialfollow-up-report)):**

| Aspekt | Status |
|---|---|
| `REQUEST_INFO` hält die Frist nicht an; die Frist bleibt `OPEN`, und Deadline Watch eskaliert weiter | **umgesetzt** (`services/reviews.py`, `services/deadlines.py`) |
| Provisorische Schutzfrist bei der Erstbewertung: die **kürzeste** aus KI-Vorschlag, 15-Tage-Standard bei `INSUFFICIENT_INFORMATION`, SPHT-Hinweis (2 Tage), 10-Tage-Hinweis (Tod, unerwartete schwerwiegende Verschlechterung) und strengerer Verifier-Frist; Fail-safe mindestens 10 Tage | **umgesetzt (R1)**, als `PROVISORISCH` gekennzeichnet. Die Pauschalwerte 15/10 Tage bleiben eine **offene Compliance-Prüfstelle**, keine allgemeine MDR-Freigabe. Hinweise verschärfen nur eine vorhandene Fristgrundlage. |
| Automatische Pfade (KI-Lauf, Re-Run, Fail-safe, Trendfall) lockern oder stornieren keine laufende Meldefrist | **umgesetzt (R1)**; ein verhinderter Versuch wird als `DEADLINE_RELAXATION_BLOCKED` auditiert. Lockerung nur durch Menschen: Medical Review schlägt vor, RA bestätigt im Vier-Augen-Prinzip (Zwischenregel E1, **vorläufig**); ein späteres Kenntnisdatum ist gesperrt (E2, **vorläufig**). |
| Berichtstypen `MIR_INITIAL`, `MIR_FOLLOWUP`, `MIR_FINAL`; Folgefrist nach ACK der Erstmeldung | **umgesetzt** (`reporting/`, `services/submissions.py`) |
| Kenntnisdatum am Signal und am Fall | **umgesetzt**; fehlt es, gilt der Eingangszeitpunkt |
| Getrennte Felder für Eingangszeitpunkt, maßgeblichen Kenntniszeitpunkt, Begründung und Liste fehlender Angaben | **umgesetzt** (M3, 23.11.2026): `awareness` mit `receivedAt`, `awarenessDate`, Grundlage und Verlauf samt Begründung; `missingInformationItems` und `informationRequests` ([API-Vertrag §3.1](pilot/api-contract.md#31-casedetailawareness-stable), [§3.2](pilot/api-contract.md#32-missing-information-and-information-requests-stable)) |
| Erstmeldung bei offenem `REQUEST_INFO`: Der Fall muss heute erst von `INFO_REQUESTED` zurück nach `MEDICAL_REVIEW` und dann zu RA. Ein direkter RA-Pfad „unvollständige Erstmeldung“ fehlt. | **offen** (bestätigte Anforderung). Umgesetzt ist seit 23.11.2026 die Freigabe einer unvollständigen Erstmeldung mit Bestätigung der Lücken und Begründung ([API-Vertrag §3.5](pilot/api-contract.md#35-incomplete-initial-report-stable-list-of-mandatory-fields-provisional)); die Pflichtfeldliste ist **vorläufig**. |
| RA/PRRC-Klärung des Kenntnisstands bei vagen Mitteilungen als eigener Workflowschritt | **umgesetzt** (M3, 23.11.2026) als Pflichtentscheidung ohne eigenen Status: Bevor ein Fall als nicht meldepflichtig geschlossen wird, hält RA oder PRRC mit Begründung `AWARE`, `IN_DOUBT` oder `NOT_AWARE` fest; Status und Fristen ändern sich nicht. Die Wirkung von `NOT_AWARE` ist **vorläufig** (E3) ([API-Vertrag §3.4](pilot/api-contract.md#34-awareness-clarification-by-raprrc-stable-effect-of-not_aware-provisional-e3)). |
| Fusion von Duplikaten: Das früheste Kenntnisdatum gewinnt | **nicht nachgewiesen**, fachlich zu prüfen |
| Verschiebung auf Werktage und Feiertage (MDCG 2023-3 Rev. 2, Frage 14) und MIR-Feld 1.2.d (Kenntnis der Meldepflicht) | **nicht umgesetzt und nicht beauftragt:** Kalendertage ohne Feiertagskalender. Die fachliche Entscheidung steht aus. |

---

## 5. Architektur

### 5.1 Gesamtbild

![Gesamtarchitektur Cohors](diagrams/readme/architektur-uebersicht.svg)

*Quelle: [architektur-uebersicht.mmd](diagrams/readme/architektur-uebersicht.mmd). Durchgezogen = primärer Daten- bzw.
Aufrufpfad. Gestrichelt = unterstützende Verbindung (Identität/Token, Secrets, Telemetrie, Tool-Call-Anfragen an das Backend)
oder optionaler Pfad; optional sind nur die mit „optional“ beschrifteten Fabric-Verbindungen und der grau gestrichelte
Fabric-Kasten.
Ausführliche Azure-Diagramme mit offiziellen Symbolen: [Gesamtbild](diagrams/cohors-architecture.png),
[Netzwerk](diagrams/cohors-network.png), [Agenten und Datenfluss](diagrams/cohors-agents-dataflow.png) (Quellen `.drawio`
in `docs/diagrams/`) sowie [docs/pilot/architecture/README.md](pilot/architecture/README.md).*

| Komponente | Verantwortung | Schnittstelle und Auth |
|---|---|---|
| **Application Gateway WAF_v2** | Einziger öffentlicher Einstieg (OWASP-Regeln, Prevention-Modus); Pfadrouting `/`, `/api*`, `/gateway/*`, `/sim/*` | HTTPS; selbstsigniertes Bootstrap-Zertifikat oder eigenes Zertifikat aus Key Vault |
| **Frontend** (React/Vite, nginx) | Review-Oberfläche, zweisprachig EN/DE | Entra-Login (MSAL), Bearer-Token an die API |
| **Backend** (FastAPI) | **Einziger Schreibpfad** für Fallzustand: Orchestrator, Workflow, Rules Engine, Statistik, Reporting, Learning, Connectors, Audit | JWT-Validierung mit App-Rollen (`AUTH_MODE=entra`); User-Assigned Managed Identity zu allen Azure-Diensten |
| **Container Apps Jobs** | Deadline Watch, FSN-Abruf, Stammdatenabgleich, Literatur-Monitoring, optional Index-Sync, SQL-Setup | Gleiches Image wie das Backend; Managed Identity |
| **EUDAMED-Gateway** | Mapping auf EUDAMED-XML (Pilotschema), AS4-Push, ACK, Pre-Check, nationale Kanäle HPRA und MHRA MORE (immer simuliert), Evidenz mit SHA-256 | `EUDAMED_MODE=SIMULATOR` (Standard); `PLAYGROUND`/`PRODUCTION` erst mit eigenem Domibus-Access-Point |
| **Azure SQL** (Serverless, Entra-only) | Operative Fallakte und Audit; Ledger-Tabellen (append-only für Audit und Entscheidungen, updatable für Falldaten) | Nur Private Endpoint; Managed Identity als Contained User |
| **Blob Storage** | Rohdokumente, Berichte, Evidenz, Ledger-Digests | Private Endpoint, kein Shared Key; zeitbasierte WORM-Policy (im Pilot **nicht gesperrt**) auf `sqldbledgerdigests` und `evidence` |
| **Microsoft Foundry** | Modell-Deployments (`gpt-6.2-astra`, `gpt-6.1-sol`, `gpt-6.1-terra`, `text-embedding-3-large`, DataZoneStandard), 10 Agentendefinitionen in `foundry/agents/`, Content Understanding (optional) | Öffentlicher Endpunkt mit Entra/RBAC (Private Endpoint vor der Produktion) |
| **Azure AI Search** | Indizes `regulatory-corpus`, `product-knowledge`, `literature`, `historical-signals`; Knowledge Bases `kb-pms-regulatory` und `kb-pms-product` (Foundry IQ) | Öffentlicher Endpunkt mit Entra/RBAC; Foundry-IQ-Tools per Flag (Standard aus) |
| **Microsoft Fabric** (Fabric-Add-on, Profil F, optional) | Read-only-Analytik: Mirror, Views, Semantic Model, Ontologie, Data Agent | Abschnitt 5.2; Standard **aus** |
| **Entra ID** | App-Registrierung mit den App-Rollen MedicalReviewer, RAReviewer, PRRC, Auditor, QA und Admin aus `infra/scripts/entra-app-roles.json` | OIDC/JWT |
| **Key Vault, App Insights, Log Analytics** | Zertifikate, Telemetrie, Workbook „PMS Operations“, Alerts | Private Endpoint (Key Vault); OpenTelemetry |

**Netzwerk.** VNet `10.40.0.0/16` mit den Subnetzen `snet-appgw` (/24), `snet-aca` (/23, delegiert), `pe` (/24) und
optional einem Subnetz für das Fabric VNet Data Gateway. Das Container Apps Environment ist intern. SQL, Storage und Key Vault
sind nur über Private Endpoints erreichbar. AI Services, Search und ACR sind im Pilot öffentlich erreichbar, aber über
Entra/RBAC abgesichert. Details stehen in [infra/README.md](../infra/README.md).

### 5.2 Optionaler Fabric-/Ontologie-Datenfluss

![Fabric-Datenfluss](diagrams/readme/fabric-datenfluss.svg)

*Quelle: [fabric-datenfluss.mmd](diagrams/readme/fabric-datenfluss.mmd). Details: [fabric/README.md](../fabric/README.md),
[docs/pilot/fabric-add-on.md](pilot/fabric-add-on.md).*

- **Azure SQL bleibt führend.** Fabric führt keinen operativen Fallzustand und erhält keinen Schreibzugriff. Gespiegelte
  Falldaten können dort als read-only Kopie für Analytik und Kontext liegen.
- **Mirroring ist der einzige Datenweg:** kontinuierlich über ein VNet Data Gateway. Es gibt keine Notebooks, keinen
  Notebook-Fallback und keinen Ledger-Export. Die Ledger-Historie bleibt in Azure SQL.
- **Wochenendpause als Kostenmaßnahme des Piloten (Entscheidung 23.11.2026):** F2 bleibt. Die Fabric-Kapazität wird am
  Wochenende pausiert. Nur Fabric pausiert: Fallbearbeitung, Deadline Watch und Fristen laufen weiter auf Azure SQL, und
  MDR-Fristen zählen Kalendertage, also auch am Wochenende. Am Wochenende sind Data Agent und Fabric-Kennzahlen nicht
  verfügbar. **Automatisiert:** Mit `ENABLE_FABRIC_SCHEDULE=true` (Standard) pausieren und starten zwei Logic Apps aus
  `infra/modules/fabric-schedule.bicep` die Kapazität nach Zeitplan; mit `FABRIC_PAUSE_MODE=nightly` pausiert sie zusätzlich
  werktags über Nacht. Nach dem Fortsetzen startet die Logic App die Spiegelung, wenn `FABRIC_WORKSPACE_ID` und
  `FABRIC_MIRRORED_DATABASE_ID` gesetzt sind und ihre Identität die Workspace-Rolle Contributor hat (von Hand zugewiesen).
  Sonst steht die Spiegelung auf *Paused* und muss im Portal fortgesetzt werden („Resume replication“,
  [Microsoft Learn](https://learn.microsoft.com/fabric/mirroring/troubleshooting#changes-to-fabric-capacity)). Details:
  [Operations, Fabric capacity pause](pilot/installation/operations.md#fabric-capacity-pause).
- **Frische ist nicht garantiert**, auch nicht während der Laufzeit. Das Backend vergleicht je Tabelle die Watermarks von Quelle
  und Mirror. Weichen sie ab oder tritt ein Fehler auf, rechnet es auf Azure SQL (`calc_source = sql_fallback`); am Montag
  also, bis die Spiegelung aufgeholt hat.
- **SQL-Views sind keine materialisierten Delta-Tabellen.** Das Semantic Model liest gespiegelte Tabellen per Direct Lake.
  Über Views fällt es auf DirectQuery zurück, ebenso die Ontologie.
- **Die Ontologie ist virtuell** und kein materialisierter, live aktualisierter Graph. Der Data Agent nutzt das Semantic Model
  und die `pms_ontology`-Views als Quellen. Die Ontologie selbst muss **manuell im Portal** als Quelle ergänzt werden.
- **Nutzung:** Statistik erhalten bewusst nur Correlation und Risk: `shared_statistics` aus `stats_snapshot` (mit
  `FABRIC_ANALYTICS_ENABLED` aus den konsistenzgeprüften Views, sonst aus Azure SQL), ersatzweise eine Quartalsreihe aus
  Azure SQL, und das Data-Agent-Tool `query_pms_analytics` (nur für `FABRIC_TOOL_AGENTS` mit `FABRIC_DATA_AGENT_ENABLED`,
  Standard aus). Die medizinischen Agenten erhalten keine Statistik, auch nicht als Grounding.
- **Unabhängigkeit des Medical Verifiers (umgesetzt am 23.11.2026):** Trendreihen und Familienraten verdichten frühere
  Fälle und würden den verblindeten Zweitgutachter verankern. Der Verifier erhält deshalb weder `query_pms_analytics` noch
  `fabric_dataagent`, weder `event_series` noch `find_similar_signals`. Sein Eingangskontext enthält keine Präzedenzfälle,
  ähnlichen Signale oder Statistik und nicht die Ergebnisse von Stufe 1 und 2. Zugriff hat er auf die regulatorische und
  die Produkt-Wissensbasis (normatives Wissen, kein Fallwissen). Eine Allowlist je Agent (`AGENT_FUNCTION_TOOLS` in
  `backend/app/agents/function_schemas.py`) setzt das auf jeder Ebene durch:
  - `pipeline.run_agent` und der Probelauf des Eval-Gates übergeben nur erlaubte Tools (`agent_boundary` in
    `backend/app/agents/tools.py`) und entfernen für den Verifier Historie, Präzedenzfälle und Statistik aus dem Kontext.
  - Der Foundry-Provider (`agents/foundry.py`) bietet nur erlaubte Function Tools an, führt nicht erlaubte Tool-Aufrufe
    nicht aus und gibt Statistik nur Correlation und Risk als Grounding mit.
  - `foundry/scripts/create_or_update_agents.py` bricht ab, wenn eine Agentendefinition ein nicht erlaubtes Tool deklariert;
    `foundry/agents/medical_verifier.yaml` deklariert weder `find_similar_signals` noch `event_series`.

  Geprüft ist das nur mit Mock-Tests (`backend/tests/test_agent_isolation.py`), nicht mit bereitgestellten Modellen. Eval2
  lief vor dieser Änderung; ob der Verifier dort Historie oder die Ereignisreihe live genutzt hat, ist **nicht** nachgewiesen.
- **Kapazität:** F2 ist Standard. Ob F2 zusammen mit dem VNet Data Gateway ausreicht, ist **nicht live belegt**. Die bekannten
  F2-Listenpreise sind kein Gesamtbudget; OneLake-Speicher wird auch während der Pause berechnet.

### 5.3 Zwei Arten von „Verifikation“

| | Medical Verifier | Ledger-/Audit-Verifikation |
|---|---|---|
| Was | KI-Agent, unabhängige medizinische Zweitmeinung | Kryptografische Prüfung der Ledger-Digests |
| Wann | Bei jeder KI-Bewertung | Auf Anforderung (Auditor, `sp_verify_database_ledger`) |
| Aussage | Fachlicher Dissens ja/nein | Wurden Ledger-Tabellen nachträglich verändert? |
| Grenze | Ein Vorschlag, keine Entscheidung | Macht Manipulation erkennbar; ein privilegierter Angreifer wird nicht verhindert |

---

## 6. Umsetzungsstand

Die Dokumentation ist nach Phasen geordnet. Die Case Study ist der Kontext für alle Phasen; der Pilot ist gebaut; die
Zielarchitektur des Piloten, die Produktion und die Erweiterungen sind Konzepte und Pläne. Welche Entscheidung in welcher
Phase gilt, wann sie getroffen wurde und ob sie umgesetzt ist, und wo die Annahmen und offenen Punkte jeder Phase stehen,
zeigt das [Phasenregister (englisch)](decisions/phase-register.md).

| Phase | Status | Lesen (englisch) |
|---|---|---|
| Case Study | Kontext für alle Phasen | [`docs/case-study/`](case-study/README.md) |
| Pilot | Umgesetzt, v1.0.x | [`docs/pilot/`](pilot/README.md), [`docs/pilot/installation/`](pilot/installation/README.md), [`docs/evaluation/`](evaluation/README.md) |
| Zielarchitektur des Piloten | Beschlossenes Konzept, nicht umgesetzt; nächster geplanter Schritt, Start offen, Begründung unten | [`docs/pilot-target/`](pilot-target/README.md) |
| Produktion | Beschlossenes Konzept, nicht umgesetzt | [`docs/production-architecture/`](production-architecture/README.md) |
| Erweiterungen | Geplant, nicht entschieden | [`docs/extensions/`](extensions/README.md) |

**Pilot.** Enthalten sind die Fabric-Korrekturen B1–B6 mit Mirror-Heartbeat, der Fristenschutz R1, die Eval2-Maßnahmen
M1–M6 ([API-Vertrag](pilot/api-contract.md), Teillieferungen R2a bis R4 vom 23.11.2026; bei M6 erscheinen die Kandidaten
nicht automatisch als `CANDIDATE`) und die technische Isolation des Medical Verifiers (23.11.2026, nur mit Mock-Tests
geprüft). Sechs fachliche Entscheidungen (E1–E4, E6, E8) gelten bis zur Expertenentscheidung als Zwischenregel
([API-Vertrag §10](pilot/api-contract.md#10-domain-decisions-open-e5-and-e7-decided-on-2026-11-23)).

| Umgesetzt | Optional/deaktiviert | Offen oder geplant |
|---|---|---|
| Workflow, Human Gates, Vier-Augen-Prinzip, Begründungspflicht | Fabric-Add-on (Profil F: Kapazität, Mirroring, Modell, Ontologie, Data Agent), Standard aus | Direkter RA-Pfad für eine unvollständige Erstmeldung aus `INFO_REQUESTED` |
| Rule Packs EU/IE/GB/NI, Fristen, Deadline Watch | Foundry-IQ-Tools (`FOUNDRY_IQ_TOOLS_ENABLED`, Standard aus) | Feiertags- und Werktagslogik, MIR-Feld 1.2.d |
| 9 genutzte LLM-Agenten über Foundry oder Mock, Verifier mit Dissens | Live-Index `historical-signals` (`HISTORICAL_INDEX_LIVE_ENABLED`, Standard aus) | Konflikterkennung UDI ↔ Charge |
| Statistik und Trend deterministisch | Content Understanding (Standard an, abschaltbar) | Private Endpoints für AI Services, Search und ACR; Firewall (vor der Produktion, [O132](production-architecture/open-points.md#1013-hardening-before-production)) |
| Ledger-Tabellen, Digest-Ablage, Verifikations-API | EUDAMED `PLAYGROUND`/`PRODUCTION` (eigener Domibus-AP nötig) | Gesperrte WORM-Policy mit Produktiv-Retention, Zweitregion |
| Gateway-Simulator EUDAMED/HPRA/MHRA mit ACK | Fabric-Korrekturen B1–B6 (Ontologie-Quelle am Data Agent bleibt manuell) | Formale Validierung (ISO 13485 4.1.6), AI-Act-Einstufung |
| Connectors FSN, EUDAMED-Stammdaten, Literatur | Dimensionierung F2 + Gateway; Wochenendpause als Kostenmaßnahme des Piloten (zwei Logic Apps in `infra/modules/fabric-schedule.bicep`) | Produktive Behördenanbindung |
| Fristenschutz R1: automatische Pfade lockern keine laufende Frist | | **Erweiterungen:** Fabric als gemeinsame analytische Zugriffsschicht, PLM als erste Zusatzquelle, ERP-Skizze ([Konzept](extensions/plm-erp-access-layer.md)) |
| Eval2-Maßnahmen M1–M6, darunter Kenntnisdatum mit Grundlage und Verlauf, Liste fehlender Angaben, Klärung des Kenntnisstands und unvollständige Erstmeldung mit Begründung | | |
| Isolation des Medical Verifiers: Tool-Allowlist, Kontext ohne Historie und Statistik, Grounding ohne Ereignisreihe (nur mit Mock-Tests geprüft) | | |
| Lernkreislauf mit Präzedenzfällen und Change Control (kein Fine-Tuning) | | |

**Nächster geplanter Schritt: Zielarchitektur des Piloten.** Das [Konzept (englisch)](pilot-target/README.md) beschreibt den Piloten nach allen Schritten des [Änderungsplans (englisch)](pilot-target/change-plan-data-and-identity.md); nicht umgesetzt, Startdatum offen. Heute berechnet der Pilot die Art.-88-Indikatoren dreifach und hält sie nur mit Tests und einer Konsistenzprüfung gleich, erreicht Fabric mit Workspace-Rechten, prüft keinen nicht vertrauenswürdigen Text auf Prompt-Angriffe, nutzt gehostete Suchwerkzeuge, deren Aufrufe nicht im Ledger erscheinen, und gibt Agenten nur vorberechnete Ausschnitte, sodass Verbindungen über Chargen, Komponenten und Änderungen verborgen bleiben. Die Zielarchitektur des Piloten schließt diese Lücken mit einer Berechnung in Gold, Leserecht auf Item-Ebene plus genau einer OneLake-Sicherheitsrolle je Identität, einer Prüfung mit Prompt Shields nach Vertrauensstufe, einer festen Strukturprüfung je Fall, typisierten Data-MCP-Tools, die der Worker ausführt, und einer fallunabhängigen wöchentlichen Suche. Prompt Shields läuft dabei über eine eigene, privat angebundene Azure-AI-Content-Safety-Ressource mit Zugriff über Microsoft Entra ID. Was die Zielarchitektur in den Demo-Szenarien ändert: [Demo-Skript (englisch)](pilot/demo-script.md#next-planned-step-pilot-target-architecture).

**Produktion.** Die [Produktionszielarchitektur (englisch)](production-architecture/README.md) behält Azure SQL als führendes System (System of Record) und nutzt Microsoft Fabric für die Analyse ([ADR-013](decisions/ADR-013-azure-sql-as-production-system-of-record.md)); SQL Ledger macht die Aufzeichnungen manipulationserkennbar ([ADR-014](decisions/ADR-014-sql-ledger-for-tamper-evidence.md)). Was der Pilot vor der Produktion braucht, für Identitäten und Geheimnisse, Netzwerk, Aufzeichnungen, Betrieb, Datenschutz und Lieferkette: [Härtung vor der Produktion (englisch)](production-architecture/open-points.md#1013-hardening-before-production).

**Erweiterungen.** PLM und ERP in der Fallanalyse, Microsoft Agent 365 für den Piloten und ein Fine-Tuning-Versuch sind geplant, nicht entschieden: [Erweiterungen (englisch)](extensions/README.md). Agent 365 gehört zum beschlossenen Produktionskonzept ([Agent 365 und Agentenidentitäten (englisch)](production-architecture/identity-and-agent-365.md)).

---

## 7. Schnellstart, Agenten, Rollen und Funktionen

### Schnellstart lokal

Voraussetzungen auf dem Host: Git, Docker mit Compose, Python ≥ 3.10. `samples/inject.py` braucht nur die Standardbibliothek.

```bash
git clone https://github.com/micnhs/cohors.git && cd cohors
python -c "import secrets as s; t=s.token_hex; open('.env','x').write(f'MSSQL_SA_PASSWORD=Pms-{t(12)}-Local\nGATEWAY_API_KEY={t(32)}\nGATEWAY_ACK_SECRET={t(32)}\n')"
docker compose up --build
python samples/inject.py --scenario all          # zweites Terminal, sobald die API antwortet: fiktive Demo-Signale
```

Die zweite Zeile legt einmalig eine `.env` mit zufälligen lokalen Geheimnissen an; Details in
[docs/pilot/installation/README.md, Quickstart](pilot/installation/README.md#quickstart). Die Seite EUDAMED-Postfach braucht die
Simulator-Admin-API des Gateways; sie ist standardmäßig aus und wird für Demos mit `SIM_ADMIN_ENABLED=true` in der `.env`
eingeschaltet.

Frontend http://localhost:5173 · API http://localhost:8000/api/docs · Gateway/Simulator http://localhost:8100.
Azure-Deployment, Voraussetzungen, Fabric, Betrieb und Rückbau: **[docs/pilot/installation/](pilot/installation/README.md)**.

### Agenten und Modelle (Standard)

| Agent | `AGENT_MODEL_<NAME>` | Modell | Reasoning | Prozessschritt |
|---|---|---|---|---|
| Signal Intake | `INTAKE` | `gpt-6.1-terra` | `low` | 2 |
| Medical Assessment | `MEDICAL` | `gpt-6.2-astra` | `high` | 3 (Stufe 1) |
| Medical Reconciliation | – (wie `MEDICAL`) | `gpt-6.2-astra` | – | 3 (Stufe 2, Präzedenzfälle) |
| Medical Verifier | `MEDICAL_VERIFIER` | `gpt-6.1-sol` | `high` | 3 (unabhängig) |
| Correlation | `CORRELATION` | `gpt-6.1-sol` | `medium` | 4 |
| Risk & Criticality | `RISK` | `gpt-6.1-sol` | `high` | 5 |
| Regulatory Reporting | `REPORTING` | `gpt-6.1-terra` | `medium` | 9 |
| Regulatory Reporting PSUR | `REPORTING_PSUR` | `gpt-6.1-sol` | `high` | periodisch |
| Literatur-Screening | `LITERATURE` | `gpt-6.1-terra` | `medium` | Job Literatur-Monitoring |
| Deadline Watch | – | **deterministisch** | – | parallel |

Für Deadline Watch gibt es in `foundry/agents/` eine Definition, aber der Job ruft kein Modell auf. Details zu Aufgaben,
Methoden und Datenbasis stehen in [docs/pilot/agents.md](pilot/agents.md),
Agentendefinitionen und Evals in [foundry/README.md](../foundry/README.md).

### Rollen

| Rolle | Darf |
|---|---|
| `MedicalReviewer` | Medical Review: `ACCEPT`, `ACCEPT_WITH_CHANGES`, `DEFER`, `REQUEST_INFO`; manuelle Bewertung nach `AI_FAILED` |
| `RAReviewer` | Entscheidung über die Meldepflicht, Berichte bearbeiten und übermitteln, Änderungsvorschläge prüfen |
| `PRRC` | Berichte freigeben, nicht für selbst bearbeitete (Vier-Augen-Prinzip); Fristeskalation ab 75 % |
| `QA` | Lernkreislauf: Präzedenzfälle, Gold-Set, Änderungsvorschläge (App-Rolle aus `infra/scripts/entra-app-roles.json`; Zuweisung siehe [Deployment guide, step 8](pilot/installation/README.md#8-assign-app-roles)) |
| `Auditor` | Lesezugriff auf Audit-Trail und Ledger-Verifikation |
| `Admin` | Alles |

### Review-Funktionen

| Funktion | API | Hinweise |
|---|---|---|
| Prozess-Stepper | `GET /api/cases/{id}` → `processSteps[]` | Aus Zustandsmaschine und Ledger abgeleitet |
| KI-Fail-safe | `AI_FAILED`, `POST /api/cases/{id}/rerun-ai`, `POST /api/cases/{id}/manual-assessment` | Nie ein leeres Review |
| Originaldokument | `GET /api/signals/{id}/source`, `GET /api/signals/{id}/document` | Audit `DOCUMENT_VIEWED` |
| Stammdatenkorrektur | `PATCH /api/cases/{id}/fields` | Begründungspflicht; Fristverkürzung nur mit Bestätigung |
| Folgedokumente | Upload als `FOLLOW_UP`-Signal | Fall geht zurück in das Medical Review |
| Fallverknüpfungen | `GET/POST /api/cases/{id}/links` | Bestätigte Duplikate zählen nicht doppelt |
| PDF-Export | `GET /api/cases/{id}/reports/{rid}/pdf` | Wasserzeichen „ENTWURF“ bis zur Freigabe; SHA-256 im Audit |

**Lernkreislauf:** Pflicht-Korrekturgründe, Präzedenzfall-Index mit Anti-Anchoring-Guard, Musterjob, Änderungsvorschläge mit
Vier-Augen-Freigabe und Eval-Gate, versioniertes Gold-Set, Schattenmodus; kein Fine-Tuning
([Konzept](pilot/learning-loop.md)).

**Sprachen:** UI, API-Fehler, Agentenausgaben und Berichte gibt es auf Englisch (Standard) und Deutsch (`AGENT_OUTPUT_LANGUAGE`,
`REPORT_LANGUAGE`, Umschalter in der UI). Regulatorische Begriffe und Codes werden nicht übersetzt.

---

## 8. Repository-Struktur

| Ordner | Inhalt |
|---|---|
| `backend/` | FastAPI: Domänenmodell, Workflow und Gates, Agenten (Foundry/Mock), Rule Packs, Statistik, Reporting, Jobs, Connectors, Learning, Ledger, OpenTelemetry |
| `foundry/` | Agentendefinitionen, System-Prompts, Evals, `create_or_update_agents.py` |
| `eudamed-gateway/` | EUDAMED-Gateway und AS4-Simulator, nationale Kanäle (simuliert) |
| `frontend/` | React/Vite-Web-App |
| `infra/`, `azure.yaml` | Bicep/azd, Hooks, Search- und CU-Definitionen |
| `fabric/` | Mirroring, SQL-Views, Semantic Model, Ontologie, Data Agent (optional) |
| `samples/` | Fiktive Signale, Dokumente, Wissensdaten, `inject.py` |
| `docs/` | Konzepte, Diagramme (`docs/diagrams/`, README-Bilder unter `docs/diagrams/readme/`), Screenshots, `openapi.json` |
