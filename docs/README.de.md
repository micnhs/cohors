<p align="center"><img src="../frontend/public/brand/cohors-logo-full.png" alt="Cohors" width="220"></p>

# Cohors – KI-gestützte Post-Market-Surveillance und Vigilanz für Klasse-III-Implantate

Cohors ist ein **Pilot** für die Marktüberwachung (Post-Market Surveillance, PMS) und Vigilanz von Klasse-III-Implantaten in
den Märkten **EU, Irland (IE), Großbritannien (GB) und Nordirland (NI)**. KI-Agenten in Microsoft Foundry bereiten Signale
auf, bewerten sie medizinisch, korrelieren sie und entwerfen Berichte. **Menschen treffen jede regulatorische Entscheidung.**
Fristen, Workflow, Regeln und Statistik sind deterministisch. Jede Entscheidung landet in einem Audit-Trail auf Basis von
Azure-SQL-Ledger-Tabellen.

> **Abgrenzung.** Alle Daten im Repository sind fiktiv. Cohors ist weder ein zugelassenes Medizinprodukt noch eine validierte
> Vigilanz-Software und auch keine produktive Behördenanbindung. EUDAMED, HPRA und MHRA werden im Pilot **simuliert**.
> Dieses Dokument beschreibt Konzept und Ist-Stand. Es ist keine Rechtsberatung und keine Zusicherung regulatorischer
> Konformität.

**Weiterführend:** Installation und Deployment → **[docs/Installation.md](Installation.md)** ·
Architekturkonzept → [docs/Architekturkonzept_PMS_Pilot.md](Architekturkonzept_PMS_Pilot.md) ·
KI-Agenten im Detail → [docs/KI_Agenten_Aufgaben_Methoden_Datenbasis.md](KI_Agenten_Aufgaben_Methoden_Datenbasis.md) ·
Fabric und Foundry IQ → [docs/Fabric_FoundryIQ_Zielarchitektur.md](Fabric_FoundryIQ_Zielarchitektur.md), [fabric/README.md](../fabric/README.md) ·
Marktquellen → [docs/Connectors_FSN_EUDAMED_Literatur.md](Connectors_FSN_EUDAMED_Literatur.md) ·
Lernkreislauf → [docs/Lernkreislauf_Praezedenzfaelle.md](Lernkreislauf_Praezedenzfaelle.md) ·
Demo → [docs/demo-script.md](demo-script.md) ·
**Geplante Ausbaustufe** (Fabric-Zugriffsschicht, PLM, ERP) → [docs/Ausbaustufe_Fabric_Zugriffsschicht_PLM_ERP.md](Ausbaustufe_Fabric_Zugriffsschicht_PLM_ERP.md)

## Inhalt

1. [Case Study: ein Brief, ein Inlay und eine laufende Frist](#1-case-study-ein-brief-ein-inlay-und-eine-laufende-frist)
2. [Anforderungen und Abläufe](#2-anforderungen-und-abläufe)
3. [Regulatorische Herausforderungen](#3-regulatorische-herausforderungen)
4. [Verbindliches Fristprinzip (MDR Art. 87 Abs. 6/7)](#4-verbindliches-fristprinzip-mdr-art-87-abs-67)
5. [Architektur](#5-architektur)
6. [Umsetzungsstand](#6-umsetzungsstand)
7. [Abgleich mit dem Blogartikel „PMS Multi-Agent“](#7-abgleich-mit-dem-blogartikel-pms-multi-agent)
8. [Schnellstart, Agenten, Rollen und Funktionen](#8-schnellstart-agenten-rollen-und-funktionen)
9. [Repository-Struktur](#9-repository-struktur)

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
| Architekten und Betrieb | Betreiben die Azure-Plattform, Foundry, AI Search und optional Fabric |

**Ziele des Piloten.**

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
| 3 Medizinische Bewertung | Stufe 1: Medical Assessment (Schweregrad, IMDRF-Codes, Kausalität). Stufe 2: Reconciliation gegen freigegebene, pseudonymisierte Präzedenzfälle. **Verifier:** Zweitmeinung mit anderem Modell. Er erhält den Eingangskontext ohne die Ergebnisse von Stufe 1 und 2 und ohne Präzedenzfälle. Weicht er ab, markiert das Backend den Fall mit `dissent`. Die Unabhängigkeit von Fallhistorie und Fabric ist eine **Soll-Anforderung, technisch noch nicht durchgesetzt** (siehe [Abschnitt 5.2](#52-optionaler-fabric-ontologie-datenfluss)). | `agents/prompts/medical_*.md` |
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

**Umsetzungsstand (Fristenschutz R1; Vertrag: [API-Vertrag §1](API_Vertrag_Eval2_MDR87.md#1-fristenschutz-r1-stabil-ausnahme-14-vorläufig)):**

| Aspekt | Status |
|---|---|
| `REQUEST_INFO` hält die Frist nicht an; die Frist bleibt `OPEN`, und Deadline Watch eskaliert weiter | **umgesetzt** (`services/reviews.py`, `services/deadlines.py`) |
| Provisorische Schutzfrist bei der Erstbewertung: die **kürzeste** aus KI-Vorschlag, 15-Tage-Standard bei `INSUFFICIENT_INFORMATION`, SPHT-Hinweis (2 Tage), 10-Tage-Hinweis (Tod, unerwartete schwerwiegende Verschlechterung) und strengerer Verifier-Frist; Fail-safe mindestens 10 Tage | **umgesetzt (R1)**, als `PROVISORISCH` gekennzeichnet. Die Pauschalwerte 15/10 Tage bleiben eine **offene Compliance-Prüfstelle**, keine allgemeine MDR-Freigabe. Hinweise verschärfen nur eine vorhandene Fristgrundlage. |
| Automatische Pfade (KI-Lauf, Re-Run, Fail-safe, Trendfall) lockern oder stornieren keine laufende Meldefrist | **umgesetzt (R1)**; ein verhinderter Versuch wird als `DEADLINE_RELAXATION_BLOCKED` auditiert. Lockerung nur durch Menschen: Medical Review schlägt vor, RA bestätigt im Vier-Augen-Prinzip (Zwischenregel E1, **vorläufig**); ein späteres Kenntnisdatum ist gesperrt (E2, **vorläufig**). |
| Berichtstypen `MIR_INITIAL`, `MIR_FOLLOWUP`, `MIR_FINAL`; Folgefrist nach ACK der Erstmeldung | **umgesetzt** (`reporting/`, `services/submissions.py`) |
| Kenntnisdatum am Signal und am Fall | **umgesetzt** (ein Feld; fehlt es, gilt der Eingangszeitpunkt) |
| Getrennte Felder für Eingangszeitpunkt, maßgeblichen Kenntniszeitpunkt, Begründung und Liste fehlender Angaben | **offen** (bestätigte Anforderung) |
| Erstmeldung bei offenem `REQUEST_INFO`: Der Fall muss heute erst von `INFO_REQUESTED` zurück nach `MEDICAL_REVIEW` und dann zu RA. Ein direkter RA-Pfad „unvollständige Erstmeldung“ fehlt. | **offen** (bestätigte Anforderung) |
| RA/PRRC-Klärung des Kenntnisstands bei vagen Mitteilungen als eigener Workflowschritt | **offen** (bestätigte Anforderung) |
| Fusion von Duplikaten: Das früheste Kenntnisdatum gewinnt | **nicht nachgewiesen**, fachlich zu prüfen |
| Verschiebung auf Werktage und Feiertage (MDCG 2023-3 Rev. 2, Frage 14) und MIR-Feld 1.2.d (Kenntnis der Meldepflicht) | **nicht umgesetzt und nicht beauftragt:** Kalendertage ohne Feiertagskalender. Der Blogartikel schlägt das vor; die fachliche Entscheidung steht aus. |

---

## 5. Architektur

### 5.1 Gesamtbild

![Gesamtarchitektur Cohors](diagrams/readme/architektur-uebersicht.svg)

*Quelle: [architektur-uebersicht.mmd](diagrams/readme/architektur-uebersicht.mmd). Durchgezogen = primärer Daten- bzw.
Aufrufpfad. Gestrichelt = unterstützende Verbindung (Identität/Token, Secrets, Telemetrie, Tool-Call-Anfragen an das Backend)
oder optionaler Pfad; optional sind nur die mit „optional“ beschrifteten Fabric-Verbindungen und der grau gestrichelte
Fabric-Kasten.
Ausführliche Azure-Diagramme mit offiziellen Symbolen: [Gesamtbild](diagrams/cohors-architektur.png),
[Netzwerk](diagrams/cohors-netzwerk.png), [Agenten und Datenfluss](diagrams/cohors-agenten-datenfluss.png) (Quellen `.drawio`
in `docs/diagrams/`) sowie [docs/architecture/README.md](architecture/README.md).*

| Komponente | Verantwortung | Schnittstelle und Auth |
|---|---|---|
| **Application Gateway WAF_v2** | Einziger öffentlicher Einstieg (OWASP-Regeln, Prevention-Modus); Pfadrouting `/`, `/api*`, `/gateway/*`, `/sim/*` | HTTPS; selbstsigniertes Bootstrap-Zertifikat oder eigenes Zertifikat aus Key Vault |
| **Frontend** (React/Vite, nginx) | Review-Oberfläche, zweisprachig EN/DE | Entra-Login (MSAL), Bearer-Token an die API |
| **Backend** (FastAPI) | **Einziger Schreibpfad** für Fallzustand: Orchestrator, Workflow, Rules Engine, Statistik, Reporting, Learning, Connectors, Audit | JWT-Validierung mit App-Rollen (`AUTH_MODE=entra`); User-Assigned Managed Identity zu allen Azure-Diensten |
| **Container Apps Jobs** | Deadline Watch, FSN-Abruf, Stammdatenabgleich, Literatur-Monitoring, optional Index-Sync, SQL-Setup | Gleiches Image wie das Backend; Managed Identity |
| **EUDAMED-Gateway** | Mapping auf EUDAMED-XML (Pilotschema), AS4-Push, ACK, Pre-Check, nationale Kanäle HPRA und MHRA MORE (immer simuliert), Evidenz mit SHA-256 | `EUDAMED_MODE=SIMULATOR` (Standard); `PLAYGROUND`/`PRODUCTION` erst mit eigenem Domibus-Access-Point |
| **Azure SQL** (Serverless, Entra-only) | Operative Fallakte und Audit; Ledger-Tabellen (append-only für Audit und Entscheidungen, updatable für Falldaten) | Nur Private Endpoint; Managed Identity als Contained User |
| **Blob Storage** | Rohdokumente, Berichte, Evidenz, Ledger-Digests | Private Endpoint, kein Shared Key; zeitbasierte WORM-Policy (im Pilot **nicht gesperrt**) auf `sqldbledgerdigests` und `evidence` |
| **Microsoft Foundry** | Modell-Deployments (`gpt-6.2-astra`, `gpt-6.1-sol`, `gpt-6.1-terra`, `text-embedding-3-large`, DataZoneStandard), 10 Agentendefinitionen in `foundry/agents/`, Content Understanding (optional) | Öffentlicher Endpunkt mit Entra/RBAC (Private Endpoint ist Phase 2) |
| **Azure AI Search** | Indizes `regulatory-corpus`, `product-knowledge`, `literature`, `historical-signals`; Knowledge Bases `kb-pms-regulatory` und `kb-pms-product` (Foundry IQ) | Öffentlicher Endpunkt mit Entra/RBAC; Foundry-IQ-Tools per Flag (Standard aus) |
| **Microsoft Fabric** (optional) | Read-only-Analytik: Mirror, Views, Semantic Model, Ontologie, Data Agent | Abschnitt 5.2; Standard **aus** |
| **Entra ID** | App-Registrierung mit den App-Rollen MedicalReviewer, RAReviewer, PRRC, Auditor, Admin (die vom Backend genutzte Rolle `QA` legt das Skript noch nicht an) | OIDC/JWT |
| **Key Vault, App Insights, Log Analytics** | Zertifikate, Telemetrie, Workbook „PMS Operations“, Alerts | Private Endpoint (Key Vault); OpenTelemetry |

**Netzwerk.** VNet `10.40.0.0/16` mit den Subnetzen `snet-appgw` (/24), `snet-aca` (/23, delegiert), `pe` (/24) und
optional einem Subnetz für das Fabric VNet Data Gateway. Das Container Apps Environment ist intern. SQL, Storage und Key Vault
sind nur über Private Endpoints erreichbar. AI Services, Search und ACR sind im Pilot öffentlich erreichbar, aber über
Entra/RBAC abgesichert. Details stehen in [infra/README.md](../infra/README.md).

### 5.2 Optionaler Fabric-/Ontologie-Datenfluss

![Fabric-Datenfluss](diagrams/readme/fabric-datenfluss.svg)

*Quelle: [fabric-datenfluss.mmd](diagrams/readme/fabric-datenfluss.mmd). Details: [fabric/README.md](../fabric/README.md),
[docs/Fabric_FoundryIQ_Zielarchitektur.md](Fabric_FoundryIQ_Zielarchitektur.md).*

- **Azure SQL bleibt führend.** Fabric führt keinen operativen Fallzustand und erhält keinen Schreibzugriff. Gespiegelte
  Falldaten können dort als read-only Kopie für Analytik und Kontext liegen.
- **Mirroring ist der einzige Datenweg:** kontinuierlich über ein VNet Data Gateway. Es gibt keine Notebooks, keinen
  Notebook-Fallback und keinen Ledger-Export. Die Ledger-Historie bleibt in Azure SQL.
- **Werktagsbetrieb (Entscheidung 23.11.2026):** F2 bleibt. Die Fabric-Kapazität wird am Wochenende pausiert, vorgeschlagen
  Fr 20:00 bis Mo 06:00 (Europe/Berlin). Nur Fabric pausiert: Fallbearbeitung, Deadline Watch und Fristen laufen weiter auf
  Azure SQL, und MDR-Fristen zählen Kalendertage, also auch am Wochenende. Am Wochenende sind Data Agent und Fabric-Kennzahlen
  nicht verfügbar. Nach dem Fortsetzen steht die Spiegelung auf *Paused* und muss im Portal fortgesetzt werden
  („Resume replication“, [Microsoft Learn](https://learn.microsoft.com/fabric/mirroring/troubleshooting#changes-to-fabric-capacity)).
  **Noch nicht automatisiert:** `infra/` enthält keinen Pause-/Fortsetzungs-Job (Bicep beschreibt noch 24/7); bis Infra einen
  Zeitplan umsetzt, wird manuell pausiert ([Installation §6.1](Installation.md#61-fabric-werktagsbetrieb-pause-am-wochenende)).
- **Frische ist nicht garantiert**, auch nicht während der Laufzeit. Das Backend vergleicht je Tabelle die Watermarks von Quelle
  und Mirror. Weichen sie ab oder tritt ein Fehler auf, rechnet es auf Azure SQL (`calc_source = sql_fallback`); am Montag
  also, bis die Spiegelung aufgeholt hat.
- **SQL-Views sind keine materialisierten Delta-Tabellen.** Das Semantic Model liest gespiegelte Tabellen per Direct Lake.
  Über Views fällt es auf DirectQuery zurück, ebenso die Ontologie.
- **Die Ontologie ist virtuell** und kein materialisierter, live aktualisierter Graph. Der Data Agent nutzt das Semantic Model
  und die `pms_ontology`-Views als Quellen. Die Ontologie selbst muss **manuell im Portal** als Quelle ergänzt werden.
- **Nutzung:** Das Data-Agent-Tool `query_pms_analytics` ist auf Correlation und Risk begrenzt (Flag
  `FABRIC_DATA_AGENT_ENABLED`, Standard aus). Diese Begrenzung gilt **nicht** für vorbereitete Kontexte: Ist
  `FABRIC_ANALYTICS_ENABLED` an, holt `tools.event_series` die Kennzahlen standardmäßig aus Fabric (`use_fabric=True`). Diese
  Ereignisreihe gibt das Backend im Chat-Completions-Pfad als Grounding mit, sobald eine Geräteklasse bekannt ist und
  `shared_statistics` fehlt. Damit kann auch Medical Assessment indirekt Fabric-Zahlen erhalten.
- **Unabhängigkeit des Medical Verifiers (Soll-Anforderung, technisch noch offen):** Der Verifier soll unabhängig von
  Fallhistorie, Präzedenzentscheidungen und Fabric-Kontext bewerten. **Belegt** ist: Er bekommt die Ergebnisse von Stufe 1
  und 2 und die Präzedenzfälle nicht in den Eingangskontext. **Nicht durchgesetzt** ist:
  - `foundry/agents/medical_verifier.yaml` deklariert das Tool `find_similar_signals` (ähnliche historische Signale). Das
    Setup übernimmt es, `pipeline.run_agent` übergibt die vollständigen `DbAgentTools`, und `agents/foundry.py` führt das
    Tool ohne agentenspezifische Sperre aus.
  - Liefe der Verifier über den Chat-Completions-Pfad, enthielte sein Grounding ebenfalls die Ereignisreihe, bei aktivierter
    Analytik möglicherweise aus Fabric.

  Ob diese Wege in Eval2 live genutzt wurden, ist damit **nicht** nachgewiesen. Die technische Durchsetzung liegt beim Core.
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

Enthalten sind die Fabric-Korrekturen B1–B6 mit Mirror-Heartbeat und der Fristenschutz R1. Die weiteren Eval2-Maßnahmen
(M1–M6, [API-Vertrag](API_Vertrag_Eval2_MDR87.md)) sind in Arbeit.

| Umgesetzt | Optional/deaktiviert | Geplant / Zielbild |
|---|---|---|
| Workflow, Human Gates, Vier-Augen-Prinzip, Begründungspflicht | Fabric (Kapazität, Mirroring, Modell, Ontologie, Data Agent), Standard aus | Getrennte Felder für Eingangs- und Kenntniszeitpunkt sowie fehlende Angaben; RA-Pfad für unvollständige Erstmeldung |
| Rule Packs EU/IE/GB/NI, Fristen, Deadline Watch | Foundry-IQ-Tools (`FOUNDRY_IQ_TOOLS_ENABLED`, Standard aus) | Feiertags- und Werktagslogik, MIR-Feld 1.2.d |
| 9 genutzte LLM-Agenten über Foundry oder Mock, Verifier mit Dissens | Live-Index `historical-signals` (`HISTORICAL_INDEX_LIVE_ENABLED`, Standard aus) | Konflikterkennung UDI ↔ Charge |
| Statistik und Trend deterministisch | Content Understanding (Standard an, abschaltbar) | Private Endpoints für AI Services, Search und ACR; Firewall (Phase 2) |
| Ledger-Tabellen, Digest-Ablage, Verifikations-API | EUDAMED `PLAYGROUND`/`PRODUCTION` (eigener Domibus-AP nötig) | Gesperrte WORM-Policy mit Produktiv-Retention, Zweitregion |
| Gateway-Simulator EUDAMED/HPRA/MHRA mit ACK | Fabric-Korrekturen B1–B6 (Ontologie-Quelle am Data Agent bleibt manuell) | Formale Validierung (ISO 13485 4.1.6), AI-Act-Einstufung |
| Connectors FSN, EUDAMED-Stammdaten, Literatur | Dimensionierung F2 + Gateway; Wochenendpause als Kostenmaßnahme des Piloten (zwei Logic Apps in `infra/modules/fabric-schedule.bicep`) | Produktive Behördenanbindung |
| Fristenschutz R1: automatische Pfade lockern keine laufende Frist | | **Geplante Ausbaustufe:** Fabric als gemeinsame analytische Zugriffsschicht, PLM als erste Zusatzquelle, ERP-Skizze ([Konzept](Ausbaustufe_Fabric_Zugriffsschicht_PLM_ERP.md)) |
| Lernkreislauf mit Präzedenzfällen und Change Control (kein Fine-Tuning) | | Technische Isolation des Medical Verifiers: Tool-Sperre für Historie, Grounding ohne Ereignisreihe/Fabric (Core in Arbeit) |

---

## 7. Abgleich mit dem Blogartikel „PMS Multi-Agent“

Der Blogartikel *„From weak signal to EUDAMED“* (Stand 21.11.2026) beschreibt ein **Architekturmuster**, nicht die
Cohors-Implementierung. Geprüft gegen Code und amtliche Quellen:

| Bloginhalt | Bewertung | Begründung / Quelle |
|---|---|---|
| Szenario Keramik-Inlay, Kenntnisdatum ab dem ersten Mitarbeiter | **übernommen** | MDCG 2023-3 Rev. 2 |
| Pflichtentabelle MDR (Art. 87, 88, 86, 10(8), 15) | **übernommen**, gekürzt | EUR-Lex MDR |
| „Agents propose, people decide“; Fristen nicht von KI abhängig | **übernommen** | `workflow.py`, `deadline_watch.py` |
| „Intake ist deterministisch“ | **korrigiert** | In Cohors extrahieren LLM oder Content Understanding, und der Intake-Agent ordnet Produkte zu. Deterministisch sind Workflow und Fristen. |
| Drei Zonen; Fabric SQL Database hält den Fallzustand | **korrigiert** | Azure SQL (Ledger) ist die operative Quelle; Fabric ist ein optionaler, read-only Mirror |
| Eigenes Read Gateway; Case API mit Outbox | **teilweise** | Das Backend ist der einzige Schreibpfad. Agenten lesen über Tools, die das Backend ausführt. Ein separates Read Gateway und ein Outbox-Muster gibt es nicht. |
| Vier Hosted Agents mit eigener Entra-Agent-Identität | **korrigiert** | Cohors nutzt 10 Prompt-Agenten-Definitionen (9 als LLM genutzt) mit Backend-Identität |
| Zwei WORM-Archive in zwei Regionen, Geo-Barriere `sp_wait_for_database_copy_sync` | **nur Zielbild** | Eine Region, ZRS-Storage, WORM-Policy ungesperrt; keine Geo-Replikation |
| Unabhängiger kryptografischer Verifier mit HSM-Signatur (Key Vault Premium) | **nicht belegt** | Es gibt Ledger-Verifikation per `sp_verify_database_ledger`, aber keine Signatur. Nicht mit dem Medical Verifier verwechseln. |
| Domibus-Access-Point | **nur Zielbild** | Gateway mit AS4-Simulator; Domibus erst für `PLAYGROUND`/`PRODUCTION` |
| Notfallroute: RA meldet manuell am System vorbei | **nicht übernommen** | Cohors umgeht keine Freigaben. Ein manueller Kanal ist eine organisatorische Prozessfrage außerhalb des Piloten. |
| Werktagsverschiebung und „früheste Frist gewinnt“ (Frage 14) | **nicht umgesetzt, nicht beauftragt** | Blogvorschlag; fachliche Entscheidung offen (Abschnitt 4) |
| Bedrohungen/Kontrollen, Gesundheitsdaten in Logs, ISO 13485 4.1.6, AI Act | **übernommen**, an Cohors angepasst | Abschnitt 3 |
| COM(2025) 1023 (30 statt 15 Tage), Plenardatum | **nur als Hinweis** | Vorschlag, nicht in Kraft; Detailinhalt hier nicht abschließend geprüft |
| BfArM-Statistik, Hosted-Agents-GA, Preview-Tabelle | **nicht übernommen** | Für Cohors nicht tragend bzw. zeitabhängig |
| Phasenmodell (Shadow → Front Door → Freigabekette → EUDAMED) | **übernommen** als Orientierung | Cohors hat einen Schattenmodus im Lernkreislauf |

---

## 8. Schnellstart, Agenten, Rollen und Funktionen

### Schnellstart lokal

Voraussetzungen auf dem Host: Git, Docker mit Compose, Python ≥ 3.10. `samples/inject.py` braucht nur die Standardbibliothek.

```bash
git clone https://github.com/micnhs/cohors.git && cd cohors
python -c "import secrets as s; t=s.token_hex; open('.env','x').write(f'MSSQL_SA_PASSWORD=Pms-{t(12)}-Local\nGATEWAY_API_KEY={t(32)}\nGATEWAY_ACK_SECRET={t(32)}\n')"
docker compose up --build
python samples/inject.py --scenario all          # zweites Terminal, sobald die API antwortet: fiktive Demo-Signale
```

Die zweite Zeile legt einmalig eine `.env` mit zufälligen lokalen Geheimnissen an; Details in
[docs/Installation.md §2.1](Installation.md#21-docker-compose-empfohlen). Die Seite EUDAMED-Postfach braucht die
Simulator-Admin-API des Gateways; sie ist standardmäßig aus und wird für Demos mit `SIM_ADMIN_ENABLED=true` in der `.env`
eingeschaltet.

Frontend http://localhost:5173 · API http://localhost:8000/api/docs · Gateway/Simulator http://localhost:8100.
Azure-Deployment, Voraussetzungen, Fabric, Betrieb und Rückbau: **[docs/Installation.md](Installation.md)**.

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
Methoden und Datenbasis stehen in [docs/KI_Agenten_Aufgaben_Methoden_Datenbasis.md](KI_Agenten_Aufgaben_Methoden_Datenbasis.md),
Agentendefinitionen und Evals in [foundry/README.md](../foundry/README.md).

### Rollen

| Rolle | Darf |
|---|---|
| `MedicalReviewer` | Medical Review: `ACCEPT`, `ACCEPT_WITH_CHANGES`, `DEFER`, `REQUEST_INFO`; manuelle Bewertung nach `AI_FAILED` |
| `RAReviewer` | Entscheidung über die Meldepflicht, Berichte bearbeiten und übermitteln, Änderungsvorschläge prüfen |
| `PRRC` | Berichte freigeben, nicht für selbst bearbeitete (Vier-Augen-Prinzip); Fristeskalation ab 75 % |
| `QA` | Lernkreislauf: Präzedenzfälle, Gold-Set, Änderungsvorschläge (App-Rolle derzeit manuell in Entra ergänzen, siehe [Installation](Installation.md#37-administrative-schritte-und-demo-daten-schreibend)) |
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
([Konzept](Lernkreislauf_Praezedenzfaelle.md)).

**Sprachen:** UI, API-Fehler, Agentenausgaben und Berichte gibt es auf Englisch (Standard) und Deutsch (`AGENT_OUTPUT_LANGUAGE`,
`REPORT_LANGUAGE`, Umschalter in der UI). Regulatorische Begriffe und Codes werden nicht übersetzt.

---

## 9. Repository-Struktur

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
