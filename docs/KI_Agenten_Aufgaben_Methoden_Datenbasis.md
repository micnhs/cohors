# KI-Agenten im PMS-Piloten „Cohors“: Aufgaben, Methoden und Datenbasis

Dieses Dokument beschreibt jeden der neun KI-Agenten des Piloten für Post-Market Surveillance (PMS) und Vigilanz von
Klasse-III-Implantaten (Märkte EU, IE, GB, NI). Für jeden Agenten steht hier, **was** er tut, **warum** und **an welcher
Stelle im Prozess**. Außerdem beschreibt es, **wie** er arbeitet (Modell, Tools, Leitplanken) und **auf welchen Daten** er
arbeitet: Inhalt, Datenmenge, technischer Service und Begründung für die Wahl des Service.

Grundlage ist der Code ab dem Integrationsstand vom 21.11.2026. Bei Abweichungen gilt der Code.
Die Datenmengen wurden am **21.11.2026** live und nur lesend in der Umgebung `rg-<name>` geprüft (AI Search,
Foundry-Agenten, Backend-Konfiguration) oder aus den Seed-Dateien im Repo abgeleitet. Die Quelle steht jeweils dabei.

> Alle Produkt-, Patienten- und Ereignisdaten sind fiktive Pilotdaten. Regulatorische Inhalte sind eigene Kurzfassungen,
> kein Gesetzestext.

---

## 1. Überblick

![Übersicht: Agenten, Orchestrator, Human Review und Datenquellen](diagrams/ki-agenten-uebersicht.svg)

*Quelle: [`docs/diagrams/ki-agenten-uebersicht.mmd`](diagrams/ki-agenten-uebersicht.mmd), PNG:
[`ki-agenten-uebersicht.png`](diagrams/ki-agenten-uebersicht.png)*

### 1.1 Wie die Agenten zusammenarbeiten

- **Die Agenten sprechen nicht direkt miteinander.** Das Backend (`backend/app/services/pipeline.py`) steuert den Ablauf.
  Es ruft jeden Agenten einzeln auf, prüft sein JSON-Ergebnis, speichert es als `AgentAssessment` mit
  Audit-Ereignis (Modell, Reasoning-Stufe, Prompt-Hash, Output-Hash) und gibt die benötigten Teile an den nächsten
  Agenten weiter. Jeder Schritt wird einzeln committet. Damit ist jeder Zwischenstand nachvollziehbar und ein Fall kann
  ab `MEDICAL`, `CORRELATION` oder `RISK` neu berechnet werden.
- **Die Fallbewertung läuft streng sequenziell**, nicht parallel: Intake → Medical Stufe 1 → (Stufe 2
  Präzedenzabgleich) → Verifier → Statistik-Snapshot → Correlation → Risk → Human Review. Der Verifier läuft
  zwar *nach* Stufe 2, arbeitet aber **blind**: ohne Ergebnisse von Stufe 1/2, Präzedenzfälle, ähnliche Signale,
  Statistik und Fabric-Kontext. Seit dem Core-Stand vom 23.11.2026 ist diese Isolation im Code durchgesetzt
  (Tool-Allowlist je Agent, Kontextfilter, Abbruch des Setup-Skripts bei Verstößen). Live wirksam wird sie erst mit der
  Neuprovisionierung der Agenten beim Deploy am Di 24.11. (siehe 2.4).
- **Zahlen und Fristen kommen nie vom LLM.** Raten, Konfidenzintervalle, Trendtests, Meldekategorien und Fristen
  rechnet das Backend deterministisch (Rule Packs, `stats.py`). Die LLM-Agenten interpretieren, begründen und
  schlagen vor. Wo sie eine Kategorie vorschlagen, darf dieser Vorschlag das Ergebnis nur verschärfen.
- **Menschen entscheiden.** Jeder Fall endet im Status `MEDICAL_REVIEW`. Danach entscheidet RA über die Meldepflicht.
  Berichte gibt die PRRC im Vier-Augen-Prinzip frei. Erst danach geht eine Meldung an das EUDAMED-Gateway (im Pilot ein
  Simulator).
- **Fail-safe:** Liefert ein Pflicht-Agent kein gültiges Ergebnis (Timeout, ungültiges JSON, mehr als 8 Tool-Runden),
  setzt das Backend den Fall auf manuelle Bewertung (`AI_FAILED`) mit einer vorläufigen Frist von 10 Tagen. Das ist die
  kürzeste Frist für einen schwerwiegenden Vorfall und damit die sichere Annahme.

### 1.2 Übersichtstabelle

| # | Agent (Foundry-Name, Version) | Prozessschritt / Auslöser | Modell · Reasoning | Datenquellen | Output → Empfänger |
|---|---|---|---|---|---|
| 1 | `signal_intake` (`pms-signal-intake` 1.2.0) | Neues Signal (Klinik, Patient, EUDAMED, Behörde/FSN, Literatur) | gpt-6.1-terra · low | SQL Stammdaten (`lookup_device`), deterministische PII- und Duplikatlogik | strukturierte Felder, Duplikatkennung → Orchestrator (Fall anlegen oder `DUPLICATE`) |
| 2a | `medical_assessment` (1.5.0) = Stufe 1 | Fall `TRIAGED` | gpt-6.2-astra · high (Chat Completions) | vom Backend vorberechnet: RMF-Auszug; keine Statistik, Technik- oder Fabric-Daten (Allowlist). Foundry-Objekt: gehostet nur `product-knowledge` (ein Index pro Agent), `regulatory-corpus` nur über `search_knowledge_base` (`FOUNDRY_IQ_TOOLS_ENABLED`), bereinigtes `find_similar_signals` | Outcomes, Schwere, Kausalität, IMDRF-Codes, fehlende Informationen → Normalizer → Stufe 2 / Verifier |
| 2b | `medical_reconciliation` (1.0.0) = Stufe 2 | Nach Stufe 1, nur wenn QA-freigegebene Präzedenzfälle existieren | gpt-6.2-astra · high (Chat Completions) | max. 3 Präzedenzfälle aus `pms-precedents` (AI Search) bzw. SQL | Abgleich, Änderungsvorschläge → Guard → finale medizinische Bewertung |
| 2c | `medical_verifier` (1.3.0) | Nach Stufe 1/2, blind (im Code durchgesetzt, live ab Deploy 24.11., siehe 2.4) | gpt-6.1-sol · high | AI Search gehostet nur `product-knowledge` (ein Index pro Agent), `regulatory-corpus` nur über `search_knowledge_base` (`FOUNDRY_IQ_TOOLS_ENABLED`); SQL-Tools (RMF, Stammdaten); keine ähnlichen Signale | zweite Bewertung → `consensus.compare_medical` → bei Dissens Ledger + Medical Review |
| 3 | `correlation` (1.3.0) | Nach Medical, mit gemeinsamem Statistik-Snapshot | gpt-6.1-sol · medium | AI Search `historical-signals`, SQL (`find_similar`, `event_series`, Technikdaten), `product-knowledge` (technische Dokus), optional Fabric (`query_pms_analytics`) | Zusammenfassung, Benachrichtigungen, technische Bewertung → Risk |
| 4 | `risk_criticality` (1.4.0) | Nach Correlation | gpt-6.1-sol · high | AI Search `regulatory-corpus`, SQL (`event_series`, Technikdaten), Rule Packs, optional Fabric (`query_pms_analytics`) | Begründung + eigene Kategorie (nur Verschärfung) → Frist, `AI_ASSESSED` → Medical Review |
| 5 | `regulatory_reporting` (1.1.0) / `…-psur` (1.1.0) | Nach menschlicher Entscheidung „meldepflichtig“ bzw. PSUR-Erstellung | terra · medium / sol · high | AI Search `regulatory-corpus` (KB regulatorisch + Produkt) | Freitextabschnitte für MIR, FSCA, MTR, PSR, PSUR → PRRC-Freigabe |
| 6 | `deadline_watch` (1.0.0) | Geplanter Job (`caj-pms-deadline-watch`) | Agent in Foundry angelegt, **Job läuft deterministisch** | SQL `deadline`, `case` | Eskalationen bei 50/75/90/100 % der Frist → Alerts, Audit |
| 7 | `literature_screening` (1.0.0) | Geplanter Job (`caj-pms-literature-watch`) | gpt-6.1-terra · low (Code-Default), **dev: medium** | Externe APIs: PubMed, Europe PMC, Crossref, ClinicalTrials.gov, openFDA; SQL-Stammdaten | Klassifikation + Konfidenz → Signal, Transfer-Review, SOTA, Filter oder manuelles Screening |

*Die Versionen stammen aus `foundry/agents/*.yaml` (Core-Stand vom 23.11.2026). Am 21.11.2026 entsprachen die angelegten
Foundry-Agenten im Projekt `pms-pilot` dem damaligen YAML-Stand (Abfrage der Agent-Liste per REST, nur lesend). Die
neueren Versionen (u. a. `medical_assessment` 1.5.0, `medical_verifier` 1.3.0) werden erst beim Deploy am Di 24.11.
provisioniert; sie wurden für dieses Dokument nicht live geprüft.*

### 1.3 Azure-Architektur

Die drei Bilder unten zeigen den Ist-Stand der Umgebung `rg-<name>`, Stand 21.11.2026. Grundlage
sind `infra/` (Bicep/azd) und eine lesende Abfrage der Ressourcengruppe (NSG-Regeln, App-Gateway- und WAF-Konfiguration,
Private Endpoints, DNS-Zonen). Die Bilder verwenden die offiziellen
[Azure Architecture Icons](https://learn.microsoft.com/azure/architecture/icons/) (V25, unverändert). Das Icon-Paket
enthält kein eigenes Symbol für Microsoft Entra ID und Microsoft Fabric. Entra ID ist deshalb mit den Identity-Symbolen
dargestellt (App-Registrierung, Rollen, Managed Identities), Fabric als grauer, gestrichelter Kasten.

| Bild | Inhalt | Dateien |
|---|---|---|
| Gesamtbild | Alle Dienste, Netz, Backend-Komponenten, Agenten, externe Systeme, 19 nummerierte Flüsse | [`cohors-architektur.drawio`](diagrams/cohors-architektur.drawio) · [PNG](diagrams/cohors-architektur.png) · [SVG](diagrams/cohors-architektur.svg) |
| Netzwerk-Detail | VNet, Subnetze, NSG-Regeln, App Gateway (Listener, Pfadregeln, Probes, WAF), interner Ingress, Private Endpoints mit IPs, private DNS-Zonen, Egress | [`cohors-netzwerk.drawio`](diagrams/cohors-netzwerk.drawio) · [PNG](diagrams/cohors-netzwerk.png) · [SVG](diagrams/cohors-netzwerk.svg) |
| Agenten und Datenfluss | Auslöser, Backend-Orchestrierung, 10 Foundry-Agenten in Prozessreihenfolge, menschliche Entscheidungen, Datenquellen je Agent | [`cohors-agenten-datenfluss.drawio`](diagrams/cohors-agenten-datenfluss.drawio) · [PNG](diagrams/cohors-agenten-datenfluss.png) · [SVG](diagrams/cohors-agenten-datenfluss.svg) |

Die `.drawio`-Dateien lassen sich mit [draw.io](https://www.drawio.com/) (Desktop oder Web) öffnen und bearbeiten. Die
Flusslegende steht jeweils direkt unter dem Bild.

![Azure-Architektur Cohors (Gesamtbild)](diagrams/cohors-architektur.png)

**Wichtige Punkte aus dem Ist-Stand:**

- **Eingang:** Einziger öffentlicher Eingang ist die Public IP des Application Gateway (WAF_v2, Autoscale 1–2). Die WAF
  läuft im Prevention-Modus mit Microsoft Default Rule Set 2.1 und Bot Manager 1.1. HTTP 80 wird per 301 auf HTTPS
  umgeleitet. Das TLS-Zertifikat kommt über `pe-kv` aus Key Vault.
- **Routing:** `/` geht an das Frontend, `/api/*` an das Backend, `/gateway/*` und `/sim/*` an den EUDAMED-Simulator. Ziel
  ist jeweils der interne Ingress des Container Apps Environment (statische IP <cae-static-ip>). Die NSG des Subnetzes `aca`
  lässt nur das Subnetz des App Gateway (10.40.0.0/24) auf 80/443 zu.
- **Privat:** SQL (Ledger), Key Vault und Blob Storage haben den öffentlichen Zugriff deaktiviert. Sie sind nur über
  Private Endpoints (<pe-ip>) und die privaten DNS-Zonen erreichbar.
- **Öffentliche Endpunkte mit Entra-Auth:** ACR, AI Search und Foundry sind im Pilot ohne Private Link angebunden. Der
  Zugriff läuft immer mit dem Entra-Token der Managed Identity `id-pms-apps`. Es gibt kein NAT Gateway und keine Firewall.
  Der ausgehende Verkehr nutzt den Standard-Egress des Environments.
- **Agenten:** Die zehn Foundry-Agenten werden nur vom Backend aufgerufen (siehe 1.1). Function-Tools führt das Backend
  aus. AI Search fragen die Agenten über die Projektverbindung `aisearch` ab. Die Foundry-IQ-Wissensbasen existieren,
  sind in dev aber noch nicht als Agenten-Tool angebunden.
- **Fabric** ist in dev deaktiviert (`FABRIC_DATA_AGENT_ENABLED=false`) und nur als Zielbild eingezeichnet.
- **Nicht eingezeichnet:** Ein Event-Grid-Systemthema am Storage-Konto. Es existiert in der Ressourcengruppe, wird aber vom
  Pilot-Code nicht genutzt.

![Netzwerk-Detail](diagrams/cohors-netzwerk.png)

![Agenten und Datenfluss](diagrams/cohors-agenten-datenfluss.png)

---

## 2. Agenten im Detail

### 2.1 `signal_intake`: Eingangserfassung

**Aufgabe und Zweck.** Der Agent wandelt ein eingehendes Rohsignal (Freitext einer Klinik, Patientenmeldung,
EUDAMED-Vorfall, FSN einer Behörde oder Fallbericht aus der Literatur) in einen strukturierten Datensatz um. Er
extrahiert Produkt, UDI-DI, Charge, Ereignisdatum, Ereignisbeschreibung, Patientenzustand und Meldequelle.
Grund: Nach MDR Art. 87 beginnt die Meldefrist mit Kenntnis des Herstellers („awareness date“). Deshalb müssen Signale
sofort, vollständig und ohne Doppelerfassung im System sein. Dieselbe Meldung kommt oft über mehrere Kanäle
(z. B. Klinik und EUDAMED). Doppelt gezählte Meldungen würden die Trendstatistik nach Art. 88 verfälschen.

**Wo im Prozess.** Das ist der erste Schritt. Er startet, sobald ein Signal über API, UI, Konnektor oder Literatur-Job
eintrifft (Status `RECEIVED` → `PROCESSING`). Ergebnis:
- **Duplikat:** Das Signal bekommt den Status `DUPLICATE` und wird mit dem bestehenden Fall verknüpft. Wartete dieser
  Fall auf Informationen (`INFO_REQUESTED`), geht er zurück in `MEDICAL_REVIEW`.
- **Neu:** Das Backend legt einen Fall an (`RECEIVED` → `TRIAGED`) mit einem Patienten-Pseudonym `PSN-<sha256>` und
  startet die Medizinbewertung.

**Methoden.**
- Zuerst läuft immer die **deterministische Basis** (`MockProvider`): PII-Schwärzung, Duplikatschlüssel und
  Stammdaten-Lookup. Danach legt der LLM-Agent seine Extraktion (`extracted_fields`) **darüber**. Das Backend führt
  beide zusammen.
- Fällt das LLM aus, wird das deterministische Ergebnis verwendet. Fällt auch das aus, schwärzt eine Regex-Schwärzung
  personenbezogene Daten. Das LLM ist hier also nur eine Qualitätsverbesserung und keine Voraussetzung.
- Kleines, schnelles Modell (terra, Reasoning low), weil die Aufgabe Extraktion ist und keine Abwägung erfordert.

**Datenbasis.**

| Quelle | Inhalt | Menge | Service | Warum dieser Service |
|---|---|---|---|---|
| Tool `lookup_device` | Gerätestammdaten: Produkt, Familie, UDI-DI, Chargen, Zertifikat, Hersteller | 7 Produkte, 18 Chargen (Seed) | Azure SQL, direkte Tabellenabfrage über Backend-Funktion | Die Zuordnung von UDI-DI oder Charge muss **exakt** sein (Schlüsselvergleich). Semantische Ähnlichkeit wäre hier falsch, weil ein „ähnliches“ Produkt ein anderes Produkt ist. |
| Duplikatlogik | Abgleich mit bestehenden (nicht historischen) Signalen | alle Signale in `signal` | Azure SQL | Der Duplikatschlüssel ist ein SHA-256 über Gerät, Ereignisdatum, Alter, Geschlecht und Charge. Fehlen Gerät oder Datum, wird stattdessen die normalisierte Beschreibung gehasht (`mock.py`). Ein exakter Schlüsselvergleich ist auditierbar und reproduzierbar. |

---

### 2.2 `medical_assessment`: Medizinische Bewertung, Stufe 1

**Aufgabe und Zweck.** Der Agent bewertet den Vorfall medizinisch: Was ist dem Patienten passiert (Outcomes), ist es
**schwerwiegend** im Sinne von MDR Art. 2 Nr. 58 und MDCG 2023-3, ist ein **Zusammenhang mit dem Produkt** möglich
(Kausalität nach MDCG 2023-3, Abschnitt zur Kausalitätsbewertung), welche **IMDRF-Codes** passen (Annex A Problem,
Annex E/F klinische Folgen) und welche Informationen fehlen. Diese Einschätzung steuert alle weiteren Schritte:
Schwere und Kausalität bestimmen, ob ein Vorfall meldepflichtig ist und welche Frist gilt (2, 10 oder 15 Tage).

**Wo im Prozess.** Zweiter Schritt, direkt nach Fallanlage (`TRIAGED`). Vorgänger ist Intake. Nachfolger sind
Stufe 2 (falls Präzedenzfälle existieren) und der Verifier.

**Methoden.**
- Modell **gpt-6.2-astra, Reasoning high**. Dieses Modell wird über **Chat Completions** aufgerufen, nicht über den
  Foundry Agent Service (`profiles.py`, `CHAT_COMPLETIONS_MODELS_DEFAULT`). Deshalb hat der Agent **keine** eigenen
  Tool-Aufrufe. Das Backend rechnet vorher nur die Ergebnisse vor, die seine Tool-Allowlist erlaubt
  (`function_schemas.AGENT_FUNCTION_TOOLS`, `foundry.py` `_grounding`):
  - Auszug aus der Risikomanagementakte (ISO 14971) für die Produktfamilie.
  - **Keine** Ereignisreihe oder Statistik (kein `event_series` in der Allowlist), **keine** technische Korrelation
    oder Chargen-QA (kein `get_product_technical_data`) und keine Fabric-Analytik (`query_pms_analytics` ist nur für
    Correlation und Risk freigegeben).
  - Bei `FOUNDRY_IQ_TOOLS_ENABLED` zusätzlich ein Foundry-IQ-Abruf aus regulatorischem Korpus, Produktwissen und
    Literatur. `historical-signals` und Präzedenzquellen sind dabei für alle Agenten ausgeschlossen
    (`kb_retrieval.FORBIDDEN_SOURCES`).
- Das Foundry-Objekt `pms-medical-assessment` hat zwar Tools (gehostet nur `product-knowledge`, ein Index pro
  Agent; `risk_management_hazard`, `find_similar_signals`, `lookup_device`), sie werden auf diesem Aufrufweg aber nicht
  genutzt. `regulatory-corpus` ist nur über `search_knowledge_base` bei `FOUNDRY_IQ_TOOLS_ENABLED` erreichbar; damit
  werden die Index-Tools ersetzt. `find_similar_signals` liefert medizinischen Agenten ähnliche Signale **ohne** `is_serious` und `imdrf_code`
  anderer Fälle und ohne Signale von Präzedenz-Quellfällen (`CANDIDATE` oder `APPROVED`,
  `services/correlation_links.py`). Version 1.5.0 hat keinen gehosteten Index `historical-signals` und keine
  Foundry-IQ-Wissensbasis per MCP mehr (API-Vertrag v1.6 §6).
- **Prompt-Regel Literatur (v1.5.0, gleichlautend im Verifier 1.3.0):** Eine Publikation über einen einzelnen
  Patienten (Fallbericht) ist ein individuelles Vorkommnis und wird auf Meldepflicht geprüft. Aggregierte Literatur,
  Behördenmitteilungen und Qualitätstests ohne Patient sind kein Einzelvorkommnis. Die Angabe einer Publikation, der
  Fall sei bereits gemeldet, ist kein Beleg; den Abgleich führen Backend (`alreadyReported`) und Mensch durch.
- **Normalizer nach dem LLM:** IMDRF-Codes werden gegen den Katalog geprüft (34 Codes, `imdrf.py`). Annex F wird
  deterministisch aus den Outcomes abgeleitet. Therapieverlust bei aktiven Implantaten wird als schwerwiegend
  gesetzt (Art. 87 Abs. 5, 10 Tage). Die implizite Kategorie wird abgeleitet. Ist die Begründung kürzer als 400 Zeichen,
  ersetzt sie das Backend durch eine deterministische Begründung. Fälle mit schwerwiegender Gefahr für die öffentliche
  Gesundheit (SPHT) werden getrennt behandelt.
- Danach setzt das Backend `imdrf_code` und `is_serious` am Signal. Diese Felder fließen in die Trendstatistik ein.

**Datenbasis.**

| Quelle | Inhalt | Menge | Service | Warum |
|---|---|---|---|---|
| RMF-Auszug (`RISK_MANAGEMENT` in `tools.py`) | Bekannte Gefährdungen je Familie und IMDRF-Code: erwartet ja/nein, erwartete Rate in %, Fundstelle IFU/RMF | 9 Gefährdungen über 6 Familien | im Backend-Code, gespiegelt in `product-knowledge` | Ob ein Ereignis eine bekannte Nebenwirkung ist, muss exakt aus der Risikoakte kommen und nicht aus einer Ähnlichkeitssuche. |
| Ereignisreihe, technische Korrelation, Chargen-QA | – | – | **nicht** für Stufe 1 (Allowlist seit 23.11.2026) | Zahlen und Technikdaten sollen die medizinische Erstbewertung nicht vorprägen. Sie gehen an Correlation und Risk (2.5, 2.6). |
---

### 2.3 `medical_reconciliation`: Präzedenzabgleich, Stufe 2

**Aufgabe und Zweck.** Der Agent vergleicht das unabhängige Ergebnis von Stufe 1 mit bis zu **drei
QA-freigegebenen, abgeschlossenen und pseudonymisierten Präzedenzfällen**. Ziel ist Konsistenz: Gleichartige Fälle
sollen gleich bewertet werden, und frühere Korrekturen durch Medical Review sollen in neue Fälle einfließen
(Lernkreislauf, siehe [`Lernkreislauf_Praezedenzfaelle.md`](Lernkreislauf_Praezedenzfaelle.md)).
Stufe 1 läuft bewusst **ohne** Präzedenzfälle, damit diese das Ergebnis nicht vorab beeinflussen (Anker-Effekt).
Präzedenzfall-Kandidaten (z. B. PC1–PC4 aus Eval2) werden nur über den bestehenden QA-Pfad im Vier-Augen-Prinzip zu
Präzedenzfällen; Evaluationsdaten lehnt das Backend mit 409 ab (M6, Stand 23.11.2026). PC4 folgt erst nach der
Expertenentscheidung zur Therapieverlust-Schwelle (E7 entschieden, Nutzerentscheidung 23.11.).

**Wo im Prozess.** Direkt nach Stufe 1. Er läuft nur, wenn `PRECEDENTS_ENABLED` aktiv ist (Standard: an) **und**
passende Präzedenzfälle gefunden wurden. Sonst gilt das Ergebnis von Stufe 1.

**Methoden.**
- gpt-6.2-astra, Reasoning high, über Chat Completions, keine Tools. Das Backend liefert Stufe-1-Ergebnis und
  Präzedenzfälle mit.
- Output: `analysis` und `proposed_changes`. Ein **deterministischer Guard** (`learning/precedents.py`) lässt nur
  Änderungen an `causality`, `imdrf_A`, `imdrf_E` und `severity_note` zu. Gesperrt sind `severity`, `outcomes`,
  `is_serious`, `device_related`, `individual_incident`, `implied_category`, `reportability_tendency`, `category`,
  `deadline` und `reportable`. Ein Präzedenzfall kann also nie Schwere, Meldepflicht oder Frist ändern. Die Auswahl der
  Präzedenzfälle mischt bewusst verschiedene Ausgänge, damit kein einseitiges Muster entsteht. Unterschiede zum
  aktuellen Fall werden je Dimension ausgewiesen (Outcome, Produkt, Fehlermechanismus, Charge, Rechtsraum).
- Ändert Stufe 2 etwas, wird das Ergebnis als `final_assessment` gespeichert und als „präzedenzgetrieben“ markiert.
  Der Konsensvergleich wertet diese Markierung aus.

**Datenbasis.**

| Quelle | Inhalt | Menge | Service | Warum |
|---|---|---|---|---|
| Index `pms-precedents` | QA-freigegebene (Rolle QA), abgeschlossene (`CLOSED`, `CLOSED_NOT_REPORTABLE`, `ACKNOWLEDGED`), pseudonymisierte Fälle mit Familie, Outcome, Fehlermechanismus und finaler Bewertung | **0 Dokumente** (live, 21.11.2026) | Azure AI Search (Hybrid). Fallback: SQL-Tabelle `precedent` (Status `APPROVED`) | Präzedenzfälle findet man über **inhaltliche Ähnlichkeit** des Vorfalls, also Vektorsuche. Der SQL-Fallback sorgt dafür, dass Stufe 2 auch ohne gefüllten Index funktioniert. |

*Hinweis: Weil der Index leer ist, greift in dev nur der SQL-Fallback. Ob dort Präzedenzfälle existieren, hängt von
den QA-Freigaben ab. SQL ließ sich nicht live prüfen (siehe 3.6).*

---

### 2.4 `medical_verifier`: Unabhängige Zweitbewertung

**Aufgabe und Zweck.** Der Agent bewertet denselben Vorfall ein zweites Mal, **ohne** die Ergebnisse von Stufe 1 und
Stufe 2 oder die Präzedenzfälle im Eingangskontext. Dafür nutzt er ein **anderes Modell** (gpt-6.1-sol statt astra). Grund: Fehler bei Schwere
oder Kausalität führen direkt zu einer verpassten oder falschen Meldung. Eine unabhängige zweite Meinung macht
Unsicherheit sichtbar und lenkt die Aufmerksamkeit des Medical Reviewers auf strittige Fälle.

**Unabhängigkeit: im Code durchgesetzt, live ab Deploy 24.11.** Anforderung ist eine Bewertung unabhängig von
Fallhistorie, Präzedenzentscheidungen, Statistik und Fabric-Kontext (API-Vertrag v1.6 §6, §18 Nr. 3). Seit dem
Core-Stand vom 23.11.2026 setzt der Code das an mehreren Stellen durch:
- **Tool-Allowlist:** Der Verifier darf nur `lookup_device`, `risk_management_hazard` und (bei
  `FOUNDRY_IQ_TOOLS_ENABLED`) `search_knowledge_base` aufrufen (`function_schemas.AGENT_FUNCTION_TOOLS`).
  `AgentToolsView` (`tools.py`) wirft bei anderen Tools `ToolNotAllowedError`, und `foundry.py` führt nur
  freigegebene Tools aus. `find_similar_signals`, `event_series` und `query_pms_analytics` sind gesperrt.
- **Kontextfilter:** `isolate_ctx` entfernt für blinde Agenten (`BLIND_AGENTS = ("medical_verifier",)`) u. a.
  Präzedenzfälle, ähnliche Signale, Statistik, Ereignisreihen, Fabric-Analytik und Ergebnisse von Stufe 1/2 und
  Correlation aus dem Eingangskontext. `agent_boundary` ist die gemeinsame Grenze für `pipeline.run_agent` und das
  Evaluation-Gate.
- **Wissensabruf:** Foundry IQ liefert dem Verifier nur regulatorische und Produktquellen; `historical-signals` und
  Präzedenzquellen sind für alle Agenten ausgeschlossen (`kb_retrieval.FORBIDDEN_SOURCES`).
- **Provisionierung:** `foundry/scripts/create_or_update_agents.py` bricht ab, wenn ein Agent Funktions-Tools außerhalb
  seiner Allowlist deklariert oder der Verifier ein anderes gehostetes Tool als `product-knowledge` bzw.
  `regulatory-corpus` hätte (`isolation_violations`).

**Live-Stand:** Die am 21.11.2026 angelegte Verifier-Version 1.1.0 deklarierte noch `find_similar_signals`. Wirksam
wird die Isolation im Foundry-Projekt erst mit der Neuprovisionierung beim Deploy am Di 24.11. Ob die alten Wege in
Eval2 tatsächlich genutzt wurden, ist nicht belegt.

**Wo im Prozess.** Nach Stufe 1 und Stufe 2, vor Correlation. Er ist per `MEDICAL_VERIFIER_ENABLED` schaltbar (in dev an).

**Methoden.**
- Foundry Agent Service (Responses API, `agent_reference pms-medical-verifier`). Das Modell ruft Funktions-Tools
  auf, das Backend führt sie aus (max. 8 Runden).
- **Konsensvergleich** (`consensus.compare_medical`): Abweichungen bei Meldetendenz, Kategorie, Frist oder
  Kausalität gelten als **Dissens**. Das Backend schreibt dann `MEDICAL_DISSENT` ins Ledger und markiert, ob der
  Dissens durch Präzedenzfälle entstanden ist. Abweichungen nur bei IMDRF-Code oder Schweregrad gelten als
  `CODE_MISMATCH`.
- Fällt der Verifier aus, wird **kein** Fail-safe ausgelöst. Er ist eine Kontrolle und kein Pflichtschritt.

**Datenbasis.**

| Quelle | Inhalt | Menge | Service | Warum |
|---|---|---|---|---|
| Index `product-knowledge` (gehostetes Tool) | IFU, RMF, Spezifikationen, Designbeschreibung, DV-Berichte, Chargenprotokolle, PMS-Pläne | 105 Dokumente (live) | Azure AI Search, `vector_semantic_hybrid`, top 5 | Der Verifier soll selbst in der Produktdokumentation nachschlagen, z. B. „Ist Oversensing in der IFU als Komplikation genannt?“. Das ist eine Frage nach **Textstellen**. |
| `risk_management_hazard`, `lookup_device` | RMF-Auszug, Stammdaten | siehe 2.2 und 3.2 | Backend-Funktionen auf SQL | exakte Werte, siehe oben. Ähnliche Signale (`find_similar_signals`) erhält der Verifier nicht (siehe oben). |

*In der YAML (v1.3.0) stehen die Indizes `product-knowledge` und `regulatory-corpus`, keine Foundry-IQ-Wissensbasis
und kein `historical-signals`. Das Provisionierungsskript hängt aber pro Agent **nur einen** AI-Search-Index als
gehostetes Tool an, den ersten der YAML (`product-knowledge`). Weitere Indizes erreichen die Agenten nur über
Backend-Tools. Mit `FOUNDRY_IQ_TOOLS_ENABLED` ersetzt `search_knowledge_base` die Index-Tools. Eine
Foundry-IQ-Wissensbasis als MCP-Tool hängt das Skript bei anderen Agenten nur an, wenn eine RemoteTool-Verbindung
existiert. Im dev-Projekt gab es am 21.11.2026 keine, nur die Verbindungen `aisearch`, `pmsstorage` und
`appinsights`.*

---

### 2.5 `correlation`: Korrelation mit historischen Signalen und Technik

**Aufgabe und Zweck.** Der Agent prüft, ob der Einzelfall Teil eines Musters ist: gleiche Charge, gleiche
Produktfamilie, gleicher IMDRF-Code oder ähnliche Ereignisbeschreibung. Außerdem prüft er, ob eine technische Ursache
plausibel ist (Design, Charge, Anwendung). Grund: MDR Art. 88 verlangt die Meldung statistisch signifikanter Zunahmen
(Trendmeldung). Art. 89 verlangt Ursachenanalyse und gegebenenfalls Korrekturmaßnahmen (FSCA). Ein Cluster in einer
Charge kann außerdem eine schwerwiegende Gefahr für die öffentliche Gesundheit (SPHT, 2 Tage) begründen.

**Wo im Prozess.** Nach dem Medical-Block. Vorher berechnet das Backend **einmal** einen Statistik-Snapshot
(`stats_snapshot`). Correlation und Risk bekommen **dieselben Zahlen**. Nach Correlation legt das Backend die
`CaseImdrf`-Zeilen an und startet Risk.

**Methoden.**
- gpt-6.1-sol, Reasoning medium, Foundry Agent Service mit Funktions-Tools.
- Das Backend rechnet zuerst deterministisch **Kandidaten** (`find_similar`, Statistik, technische Korrelation).
  Das LLM ergänzt nur `summary`, `notifications` und `technical_assessment`. Alle Zahlen bleiben die des Backends.
- `find_similar` ist ein SQL-Hybrid-Score: gleiche Charge 0,35, gleiche Familie 0,15, IMDRF-Überschneidung 0,25,
  Token-Jaccard der Beschreibung 0,25, Schwelle 0,4. Im Code steht ausdrücklich, dass dies der Pilot-Ersatz für eine
  Ähnlichkeitssuche auf Einzelsignalebene ist. Seit dem Stand vom 23.11.2026 (M5, Vertrag v1.6 §6) blendet das Backend
  `SIMILAR_CASE`-Verknüpfungen unter `CORRELATION_SIMILARITY_THRESHOLD` (0,80, weiter konfigurierbar; E5 entschieden,
  Nutzerentscheidung 23.11.) beim Lesen aus: Sie
  erscheinen nicht in der Korrelationsliste und zählen nicht als ähnliche Vorfälle im MIR. Die gespeicherte
  Agentenausgabe bleibt unverändert. Literatur, Behördenmitteilungen, Verknüpfungen derselben Charge und
  Duplikate sind nicht betroffen.
- Technische Attribution (`technical/service.py`): Gefährdung → Bauteil (BOM) → DV-Tests → Chargen-QA, NCR und CAPA
  → Hypothese DESIGN, LOT, USE oder UNDETERMINED. Das ist ausdrücklich eine **Hypothese** für die Ursachenanalyse und
  kein Befund.
- Nach der Verarbeitung prüft `evaluate_trends` die Indikatoren des PMS-Plans. Bei Überschreitung legt das Backend
  deterministisch einen Trendfall an.

**Datenbasis.**

| Quelle | Inhalt | Menge | Service | Warum |
|---|---|---|---|---|
| Index `historical-signals` (gehostetes Tool) | Verdichtete Profile der Meldehistorie je Produktfamilie × IMDRF-Code (siehe 3.1) | 11 Dokumente (live) | Azure AI Search, Hybrid (Vektor + Volltext + semantisches Ranking) | Der Agent soll Muster in **Freitext** erkennen („ähnelt das bekannten Verläufen?“). Dafür ist semantische Suche gebaut. |
| `find_similar_signals`, `event_series` | Einzelne historische und aktuelle Signale, Quartalszeitreihe | 134 historische Signale + laufende Signale (Seed) | Azure SQL über Backend | Für Charge, Zählung und Zeitreihe braucht man exakte Filter und Zählregeln. Nur so sind die Zahlen reproduzierbar und auditierbar. |
| `get_product_technical_data` | Spezifikation, Bauteile, Tests, Chargen-QA | 6 Produkte, 18 Chargenprotokolle | Azure SQL (Produkttabellen) über Backend | Strukturierte Beziehungen zwischen Bauteil, Test und Charge |
| `search_technical_docs` | Technische Dokumente (DV-Berichte, Spezifikationen) | Teil der 105 `product-knowledge`-Dokumente | AI Search `product-knowledge` (Filter auf technische Typen), Fallback SQL-Stichwortsuche | Volltextstellen in technischen Berichten |
| Fabric Data Agent (optional) | Analytik über gespiegelte SQL-Daten (Ontologie, KPI-Modell) | – | Fabric IQ, **in dev deaktiviert** (`FABRIC_DATA_AGENT_ENABLED=false`, keine Verbindung) | Für Fragen über viele Produkte und Zeiträume, z. B. „welche Chargen derselben Bauteil-Lieferung haben ebenfalls Meldungen?“ (siehe 3.5) |

---

### 2.6 `risk_criticality`: Kritikalität, Meldekategorie und Frist

**Aufgabe und Zweck.** Der Agent bestimmt die **Meldekategorie** und **Frist** je Markt. Kategorien:
SPHT (2 Tage), Tod oder unerwartete schwerwiegende Verschlechterung (10 Tage), sonstiger schwerwiegender Vorfall
(15 Tage), Trend, nicht schwerwiegend, erwartete Nebenwirkung, nicht produktbezogen, unzureichende Information und
kein Einzelvorfall. Außerdem begründet er die Kategorie nachvollziehbar. Grund: MDR Art. 87 Abs. 3–5, UK MDR 2002 und
die HPRA-Vorgaben legen gestaffelte Fristen fest. Eine falsche Kategorie bedeutet eine verspätete Meldung.

**Wo im Prozess.** Letzter KI-Schritt der Fallbewertung, nach Correlation. Danach setzt das Backend den Status
`AI_ASSESSED`, legt die Frist an (bei `INSUFFICIENT_INFORMATION` vorläufig 15 Tage) und übergibt an
`MEDICAL_REVIEW` (menschliche Prüfung).

**Methoden.**
- gpt-6.1-sol, Reasoning high.
- **Das deterministische Ergebnis ist maßgeblich:** Das Backend berechnet zuerst `rules.classify` mit dem Rule Pack
  des Markts (EU-MDR-2026.11.2, IE-HPRA-2026.11.2, GB-UKMDR-2026.11.2, NI) und der Statistik. Das Ergebnis geht als
  `deterministic_result` an den Agenten. Der Agent liefert eine Begründung und eine eigene Kategorie. Das Backend
  rechnet dann mit `resolve_conservative` neu: Gewinnt die strengere Kategorie bzw. kürzere Frist, wird sie übernommen.
  **Das LLM kann das Ergebnis nur verschärfen, nie lockern** (`foundry.py`, `risk`).
- SPHT wird über positive Indikatoren oder ein Cluster derselben Charge ab `min_cluster_same_lot` (EU: 3) erkannt.

**Datenbasis.**

| Quelle | Inhalt | Menge | Service | Warum |
|---|---|---|---|---|
| Index `regulatory-corpus` (gehostetes Tool) | Kurzfassungen MDR, MDCG 2023-3, MIR 7.3.1, IMDRF AET, UK MDR | 15 Dokumente (live) | Azure AI Search, Hybrid | Für die **Begründung mit Fundstelle**. Der Agent zitiert, welche Regel greift. |
| Rule Packs (`rules/packs/*.yaml`) | Kategorien, Fristen, SPHT-Schwellen, Marktbesonderheiten | 4 Packs, Version 2026.11.2 | deterministisch im Backend, versioniert | Fristen sind Rechtsvorgaben und müssen exakt, versioniert und testbar sein. |
| `shared_statistics`, `event_series` | Rate je 1.000 Implantate, Poisson-Test, CUSUM, Trend-Verletzung | siehe 3.2 | Azure SQL + `stats.py` | exakte, reproduzierbare Statistik |
| `get_product_technical_data` | Technik- und Chargendaten | siehe 2.5 | Backend | strukturierte Daten |

![Detail: Correlation und Risk mit Datenquellen](diagrams/ki-agenten-korrelation-risiko.svg)

---

### 2.7 `regulatory_reporting` und `regulatory_reporting_psur`: Berichtsentwürfe

**Aufgabe und Zweck.** Der Agent schreibt die **Freitextabschnitte** regulatorischer Berichte: MIR-Formular 7.3.1
(Vorfallbeschreibung, Ursachenanalyse, Maßnahmen), FSCA/FSN, Trendbericht (MTR), PSR und das Fazit des PSUR nach
Art. 86. Strukturierte Felder (Codes, Fristen, Stammdaten) füllt das Backend selbst. Grund: Diese Texte kosten viel
Zeit, müssen aber konsistent mit der Fallbewertung sein.

**Wo im Prozess.** Erst **nach** der menschlichen Entscheidung: RA stuft den Fall in der Prüfung als meldepflichtig
ein, oder ein PSUR wird erstellt. Der Entwurf geht in die Freigabe durch die PRRC (Vier-Augen-Prinzip, Art. 15).
Danach wird er an das EUDAMED-Gateway übermittelt (im Pilot ein Simulator).

**Methoden.**
- Standard: gpt-6.1-terra, Reasoning medium. **PSUR:** eigener Foundry-Agent `pms-regulatory-reporting-psur` mit
  gpt-6.1-sol, Reasoning high und gleichem Prompt. Das PSUR-Fazit fasst viele Daten zusammen und braucht mehr
  Abwägung.
- Das LLM schreibt nur Text. Es entscheidet nicht über die Meldepflicht und berechnet keine Kennzahlen.

**Datenbasis.**

| Quelle | Inhalt | Menge | Service | Warum |
|---|---|---|---|---|
| Index `regulatory-corpus` (gehostetes Tool) | Formular- und Inhaltsanforderungen | 15 Dokumente | Azure AI Search | Textanforderungen mit Fundstelle |
| Fallkontext vom Backend | Bewertung, Korrelation, Risiko, Entscheidungen, Kennzahlen | 1 Fall bzw. PSUR-Zeitraum | Azure SQL über Backend | Die Zahlen im Bericht müssen dieselben sein wie im Ledger. |

*Laut YAML sollen beide Wissensbasen angebunden werden (`kb-pms-regulatory`, `kb-pms-product`). Live ist wegen der
Ein-Index-Regel nur `regulatory-corpus` angebunden (siehe Hinweis in 2.4).*

---

### 2.8 `deadline_watch`: Fristüberwachung

**Aufgabe und Zweck.** Überwacht alle offenen Meldefristen und eskaliert rechtzeitig. Eine verpasste Frist ist ein
direkter Verstoß gegen Art. 87.

**Wo im Prozess.** Geplanter Container-App-Job `caj-pms-deadline-watch`, unabhängig vom Einzelfall.

**Methoden.** In Foundry ist `pms-deadline-watch` (terra, low) angelegt. Der Job ruft aber **kein LLM** auf
(`jobs/deadline_watch.py`, Modell `deterministic`). Er berechnet den verbrauchten Anteil jeder Frist und erzeugt bei
**50 % INFO, 75 % ESCALATION, 90 % CRITICAL und 100 % OVERDUE** eine Warnung und das Audit-Ereignis
`DEADLINE_ESCALATED`. Begründung: Fristen sind reine Arithmetik und dürfen nicht von einem Modell abhängen.

**Datenbasis.** Azure SQL `deadline` und `case` (Ledger-Tabellen), direkte Abfrage.

---

### 2.9 `literature_screening`: Literaturbeobachtung

**Aufgabe und Zweck.** Durchsucht Fachliteratur und öffentliche Register nach Fallberichten zu eigenen Produkten,
Sicherheitssignalen derselben Produktklasse und Stand-der-Technik-Informationen. Grund: MDR Anhang III und der PMS-Plan
verlangen die systematische Auswertung von Literatur. Ein Fallbericht zum eigenen Produkt ist ein Vigilanzsignal.

**Wo im Prozess.** Geplanter Job `caj-pms-literature-watch` (Konnektor-Job `literature`, Takt je Quelle). Abhängig
vom Ergebnis entsteht ein Signal (Quelle `LITERATURE`), das dann den normalen Ablauf ab Intake durchläuft.

**Methoden.**
- gpt-6.1-terra, Code-Default Reasoning low. **In dev ist `AGENT_REASONING_LITERATURE=medium` gesetzt.** Foundry
  Agent Service, max. 6 Tool-Runden. Das Backend führt die API-Aufrufe aus.
- Klassifikation mit Konfidenz. Routing nach Schwelle `LITERATURE_CONFIDENCE_THRESHOLD` (Standard 0,75):
  `CASE_REPORT_OWN_DEVICE` → Signal, `SAFETY_SIGNAL_DEVICE_CLASS` → Transfer-Review, `SOTA` → Stand der Technik,
  `IRRELEVANT` → gefiltert, unter der Schwelle → manuelles Screening.

**Datenbasis.**

| Quelle | Inhalt | Service | Warum |
|---|---|---|---|
| PubMed, Europe PMC, Crossref, ClinicalTrials.gov, openFDA | Live-Literatur und Register | externe REST-APIs, aufgerufen vom Backend | Aktuelle Literatur gibt es nur an der Quelle. Eine Kopie im Index wäre schnell veraltet. |
| `fetch_fulltext` | Volltext frei zugänglicher Artikel | externe API | Für die Bewertung reicht der Abstract oft nicht aus. |
| `lookup_device` | eigene Produkte, Familien, Marken | Azure SQL | Um eigene Produkte sicher von Wettbewerbsprodukten zu unterscheiden |
| Index `literature` | fiktive Beispielliteratur | AI Search, 5 Dokumente | Nur Demo- und Wissensbasis-Inhalt, kein Teil des Screenings |

---

### 2.10 Deterministische Komponenten ohne LLM

| Komponente | Aufgabe | Wo |
|---|---|---|
| FSN-Abruf (`caj-pms-fsn-fetch`, täglich) | Sicherheitsmitteilungen von BfArM, HPRA, MHRA und ANSM. Routing: eigenes Produkt → Signal (`AUTHORITY`), ähnliches Wettbewerbsprodukt → Transfer-Review, sonst gefiltert. Duplikate ±90 Tage. | `connectors/fsn_service.py` |
| EUDAMED-Stammdaten-Sync (`caj-pms-masterdata-sync`, wöchentlich) | öffentliche EUDAMED-API `/actors`, `/udi`. PII wird entfernt, Abweichungen werden zu Prüfaufgaben. | `connectors/` |
| EUDAMED-Gateway (`ca-pms-eudamed-gateway`) | Simulator für die Übermittlung (Einreichung, Bestätigung) | `infra/` |
| Rule Packs 2026.11.2 | Kategorie und Frist je Markt | `rules/` |
| IMDRF-Binding | Katalogprüfung (34 Codes), Annex F aus Outcomes | `imdrf.py` |
| Statistik | einseitiger exakter Poisson-Test, Rate je 1.000 Implantate mit Garwood-95 %-KI, Poisson-CUSUM (k = 0,5, h = 4), PMS-Indikatoren THRESHOLD, POISSON, CUSUM; Basis 8 Quartale + aktuelles | `stats.py`, `tools.stats_snapshot` |
| Lernkreislauf | Präzedenzfälle (QA-Vier-Augen), Musterjob mit Änderungsvorschlägen (strenger → Regel, lockerer → nur Prompt-Hinweis), Evaluation-Gate (keine Regression), Overlay nur für freigegebene Vorschläge | `learning/` |

![Detail: Medical-Block mit Stufe 1, Stufe 2 und Verifier](diagrams/ki-agenten-medizin.svg)

---

## 3. Datenquellen im Detail

### 3.1 Was ist `historical-signals`?

`historical-signals` ist ein Index in Azure AI Search. Er enthält die **verdichtete Meldehistorie** der eigenen
Produkte. Jedes Dokument ist **ein Profil**: eine Produktfamilie × ein IMDRF-Problemcode. Es fasst alle
pseudonymisierten, fiktiven historischen Meldungen dieser Kombination über **9 Quartale (2024-Q4 bis 2026-Q4)**
zusammen: Anzahl, typische Verläufe, Schwere, Meldepflicht, Märkte.

- **Menge:** **11 Dokumente** (live gezählt am 21.11.2026). 5 Profile sind schwerwiegend, 6 nicht schwerwiegend.
- **Felder:** `id`, `title`, `content` (Zusammenfassung), `deviceFamily`, `udiDi`, `imdrfCodes`, `seriousness`,
  `reportable`, `markets`, `lastUpdated` sowie `contentVector` (3.072 Dimensionen, `text-embedding-3-large`,
  HNSW/Kosinus). Dazu kommt eine semantische Konfiguration auf `title` und `content` (`infra/search/pms-search.json`).
- **Herkunft:** erzeugt von `samples/knowledge/build_knowledge.py`, hochgeladen von `infra/scripts/setup_search.py`
  aus `samples/knowledge/historical-signals.jsonl`.
- **Dahinter liegende Einzeldaten:** **134 historische Einzelsignale** in der SQL-Tabelle `signal`
  (`is_historical = true`, Status `ARCHIVED`), angelegt von `backend/app/seed.py`:

| Familie | IMDRF | Signale | | Familie | IMDRF | Signale |
|---|---|---|---|---|---|---|
| Hip (Gelvaro) | A0103 Lockerung | 17 | | Stent (Jelmoran) | E0514 Thrombose | 8 |
| Hip | A040101 Bruch | 3 | | Stent | A24 | 34 |
| Knee (Lorvinta) | E2330 Schmerz | 27 | | Heart Valve (AVTX) | E0514 Thrombose | 5 |
| Knee | E1615 Instabilität | 5 | | Heart Valve | A24 | 23 |
| ICD (Dunvoral) | A070504 Batterie | 2 | | Spine (SpinaDisc) | A010402 | 3 |
| ICD | A070909 Oversensing | 7 | | **Summe** | | **134** |

Die deutschen Kurzbezeichnungen der IMDRF-Codes in dieser Tabelle sind eigene, inoffizielle Übersetzungen;
maßgeblich ist der englische IMDRF-Begriff aus Release 2026 (Katalog `backend/app/seed_data/imdrf_codes.json`).

**Warum zwei Darstellungen?** Die Profile im Index beantworten die Frage „**Kennen wir so etwas schon?**“
inhaltlich und semantisch. Dafür reichen wenige, gut beschriebene Dokumente, und die Vektorsuche findet sie auch bei
anderer Wortwahl. Die Einzelsignale in SQL beantworten „**wie viele genau, in welcher Charge, in welchem Quartal?**“.
Das braucht exakte Filter, Zählregeln und Nenner (Implantationen). Eine Ähnlichkeitssuche liefert keine
vollständigen und reproduzierbaren Zählungen.

### 3.2 Azure SQL (operative Datenbank und Ledger)

`sql-pms-<suffix>/pmsdb`, nur über Private Endpoint erreichbar, Entra-ID-Authentifizierung.

| Bereich | Tabellen (Auswahl) | Seed-Menge | Verwendung |
|---|---|---|---|
| Stammdaten | `device_master`, `lot`, `actor`, `certificate`, `imdrf_code`, `pms_plan_indicator` | 7 Produkte (inkl. Legacy Dunvoral ICD, MDD), 18 Chargen (17 aktiv + 1 Legacy), 6 Akteure, 5 Zertifikate, 34 IMDRF-Codes, 6 PMS-Indikatoren | `lookup_device`, Rule Packs, Trendindikatoren |
| Exposition (Nenner) | `lot_exposure` | je Charge × Markt (EU 70 %, IE 5 %, GB 20 %, NI 5 %) × 9 Quartale. Implantationen je Quartal: AVTX 600, Jelmoran 5.000, Gelvaro 4.000, Lorvinta 3.500, SpinaDisc 800, Dunvoral 900 | Rate je 1.000 Implantate, Poisson-Erwartungswert |
| Signale und Fälle | `signal`, `case`, `case_signal`, `case_link`, `case_imdrf`, `agent_assessment`, `trend_signal`, `alert` | 134 historische Signale + laufende | Zählung, Ähnlichkeit, Fallakte |
| Lernkreislauf | `precedent`, `change_proposal`, `gold_case` | abhängig von QA-Freigaben | Stufe 2, Musterjob, Evaluation-Gate |
| Technik | `product_technical`, `product_spec`, `design_component`, `verification_test`, `lot_release`, `lot_qa_record`, `lot_component`, `risk_hazard`, `technical_document` (Seed aus `technical_data.json`) | 6 Produkte, 54 Dokumente (18 Chargenprotokolle, je 6 TECH_SPEC, DV, RMF, PMS-Plan, IFU, Designbeschreibung), 142 Tests, 50 Bauteile, 24 Gefährdungen | technische Korrelation |
| Ledger (aktualisierbar) | `case`, `regulatory_report`, `submission`, `deadline` | – | Status mit vollständiger Versionshistorie |
| Ledger (nur anhängen) | `audit_event`, `review_decision`, `reportability_decision`, `ai_correction`, `gold_set_version`, `eval_gate_run`, `shadow_run` | – | Nachweis gegenüber Behörde und Benannter Stelle |

**Zählregeln für die Statistik:** Nur die Quellen HOSPITAL, PATIENT und EUDAMED zählen. Duplikate und Eval-Daten
(`is_eval_data`) werden ausgeschlossen.

**Warum SQL und nicht Index oder Fabric?** Die Fallbewertung braucht **exakte, transaktionale und auditierbare**
Daten. Azure SQL Ledger macht jede Änderung kryptografisch nachweisbar. Das ist für Vigilanzentscheidungen wichtiger
als Komfort bei Abfragen. Die Agenten greifen **nie direkt** auf SQL zu, sondern nur über Backend-Funktionen mit
festen Parametern (keine LLM-generierten SQL-Abfragen).

### 3.3 Azure AI Search: Indizes

Alle Indizes verwenden dasselbe Schema (`infra/search/pms-search.json`): Volltext, Vektor (3.072 Dimensionen,
`text-embedding-3-large`, integrierter Vektorisierer) und semantisches Ranking. Agenten fragen im Modus
`vector_semantic_hybrid` ab (top 5).

| Index | Inhalt | Dokumente (live 21.11.2026) | Zusammensetzung | Genutzt von |
|---|---|---|---|---|
| `regulatory-corpus` | eigene Kurzfassungen der Regelwerke | **15** | MDR 2017/745: 10, MDCG 2023-3: 2, MIR 7.3.1: 1, IMDRF AET: 1, UK MDR 2002: 1; Rechtsräume EU 12, GB/NI/IE je 1 | Risk, Reporting |
| `product-knowledge` | Produkt- und technische Dokumentation | **105** | Typen: RMF 21, BATCH_RECORD 22, IFU 13, DESIGN_VERIFICATION 13, PMS_PLAN 12, TECH_SPEC 12, DESIGN_DESCRIPTION 12. Familien: ICD 20, Heart Valve 18, Hip 18, Stent 17, Knee 17, Spine 15. Davon 83 Abschnitte aus 54 technischen PDFs (`technical-docs.jsonl`) | Verifier, Medical (optionaler Foundry-IQ-Abruf), Correlation (`search_technical_docs`) |
| `literature` | fiktive Beispielliteratur | **5** | je 1 Artikel für 5 Familien (nicht Knee) | Wissensbasis `kb-pms-product` |
| `historical-signals` | Meldehistorie-Profile | **11** | siehe 3.1 | Correlation |
| `pms-precedents` | QA-freigegebene Präzedenzfälle | **0** | wird erst durch QA-Freigaben gefüllt | Medical Stufe 2 |

*Achtung: Die Datei `backend/app/seed_data/knowledge` enthält eine kleinere Variante von `product-knowledge` mit 22
Dokumenten. Hochgeladen wird aber `samples/knowledge/*.jsonl`.*

**Warum AI Search?** Fragen wie „Steht diese Komplikation in der IFU?“, „Welche Regel gilt für
Therapieverlust?“ oder „Gab es ähnliche Verläufe?“ beziehen sich auf **Textstellen** mit wechselnder Wortwahl.
Die Hybridsuche verbindet Stichworttreffer (Codes, Produktnamen) mit semantischer Ähnlichkeit. Das semantische
Ranking sortiert die besten Passagen nach oben. Die Treffer kommen mit Quelle zurück, sodass die Agenten zitieren
können.

### 3.4 Foundry IQ Knowledge Bases

| Wissensbasis | Wissensquellen (Typ `searchIndex`) |
|---|---|
| `kb-pms-product` | `ks-product-knowledge`, `ks-literature`, `ks-historical-signals` |
| `kb-pms-regulatory` | `ks-regulatory-corpus`, `ks-historical-signals` |

Die Wissensbasen bündeln **mehrere Indizes hinter einem Tool** (`knowledge_base_retrieve`): Abfrageplanung über
mehrere Quellen, extraktive Antworten mit Zitaten. Sie arbeiten ohne eigenes Modell (extraktiv). **Status in dev:**
Die Wissensbasen existieren im Search-Dienst. Als MCP-Tool sind sie aber **nicht** an die Agenten angebunden, weil die
nötige RemoteTool-Verbindung im Foundry-Projekt fehlt. Das Provisionierungsskript fällt dann auf **einen** direkten
Index pro Agent zurück (siehe 2.4). Beim auditierten Abruf über `search_knowledge_base` (`FOUNDRY_IQ_TOOLS_ENABLED`)
filtert das Backend die Quelle `ks-historical-signals` für alle Agenten heraus (`kb_retrieval.FORBIDDEN_SOURCES`);
medizinische Agenten erhalten keine Wissensbasis per MCP (`create_or_update_agents.py`, `isolation_violations`).

### 3.5 Microsoft Fabric: Ontologie, semantisches Modell, Data Agent (optional)

Fabric ist die **analytische Schicht** und nicht die operative. Azure SQL wird per Mirroring (Fallback: JDBC-Export
per Notebook 04) nach Bronze, Silver und Gold gespiegelt. Darauf bauen auf:

- **Ontologie `PmsOntology` (Fabric IQ, Preview):** 11 Geschäftsentitäten (Actor, Certificate, DeviceMaster, Lot,
  Signal, Case, ImdrfCode, RegulatoryReport, Submission, TrendSignal, PmsPlanIndicator) mit Beziehungen wie
  *Lot Of Device*, *Signal About Lot*, *Case Based On Signal*, *Case Coded As*. Dazu kommen 3 fachliche Regeln
  (Nenner der Inzidenzrate, Meldefrist für schwerwiegende Vorfälle, Trendverletzung erfordert Fall).
  **Zweck:** Fragen über die **Beziehungskette Gerät → Charge → Signal → Fall → Bericht** in Geschäftsbegriffen
  („welche Chargen gehören zu Fall X?“).
- **Semantisches Modell `PmsKpi` (Direct Lake):** 31 DAX-Measures (Rate je 1.000 Implantate, O/E, Trend-Flags,
  Fristtreue, AI-Override-Rate, Gateway-Bestätigungsrate). **Zweck:** **einheitlich definierte Kennzahlen** für
  Power-BI-Bericht, PSUR und Agentenantwort, versioniert als TMDL.
- **Data Agent `pms-data-agent`:** NL2SQL/NL2DAX über Gold-Lakehouse und semantisches Modell. Er ist als optionales
  Tool für `correlation` vorgesehen (Identity Passthrough).

**Status in dev:** **nicht aktiv** (`FABRIC_DATA_AGENT_ENABLED=false`, keine Fabric-Verbindung im Foundry-Projekt).
Die Fallbewertung funktioniert ohne Fabric, weil alle für den Einzelfall nötigen Zahlen aus SQL und `stats.py` kommen.

**Warum welcher Service?**

| Frage | Bester Service | Begründung |
|---|---|---|
| „Ähnelt dieser Vorfall bekannten Verläufen? Was steht in der IFU?“ | AI Search / Foundry IQ | semantische Ähnlichkeit in Texten, Zitate |
| „Wie viele Meldungen in Charge X im Quartal Y, Rate je 1.000, signifikant?“ | Azure SQL + `stats.py` | exakt, reproduzierbar, auditierbar, Zählregeln im Code |
| „Welche anderen Chargen mit demselben Bauteillieferanten haben Meldungen?“ | Fabric-Ontologie / Data Agent | Beziehungen über viele Entitäten, analytisch, produktübergreifend |
| „Fristtreue, Override-Rate, O/E über alle Produkte für PSUR oder Management“ | Fabric-Semantikmodell `PmsKpi` | eine KPI-Definition für Bericht und Agent |
| „Stimmt das Stammdatum, ist die Frist korrekt?“ | Azure SQL Ledger | Nachweisbarkeit jeder Änderung |

### 3.6 Externe Quellen

| Quelle | Zugriff | Takt |
|---|---|---|
| FSN: BfArM, HPRA, MHRA, ANSM | öffentliche Webseiten/Feeds über Konnektor | täglich |
| EUDAMED öffentliche API `/actors`, `/udi` | REST (bei 404 in Produktion Fallback auf die Abnahme-API) | wöchentlich |
| PubMed, Europe PMC, Crossref, ClinicalTrials.gov, openFDA | REST über Literatur-Agent | je Quelle |

### 3.7 Datenmengen und Herkunft

| Datenbestand | Menge | Quelle der Angabe |
|---|---|---|
| AI Search `regulatory-corpus` | 15 | live, `srch-pms-<suffix>`, 21.11.2026 |
| AI Search `product-knowledge` | 105 | live, 21.11.2026 |
| AI Search `literature` | 5 | live, 21.11.2026 |
| AI Search `historical-signals` | 11 | live, 21.11.2026 |
| AI Search `pms-precedents` | 0 | live, 21.11.2026 |
| Foundry IQ Knowledge Bases | 2 (`kb-pms-product`, `kb-pms-regulatory`) | live, 21.11.2026 |
| Foundry-Agenten im Projekt `pms-pilot` | 10 (9 Agenten + PSUR-Variante) | live, 21.11.2026 |
| Historische Einzelsignale (SQL `signal`) | 134 | Seed `backend/app/seed.py` |
| Produkte / Chargen | 7 / 18 | Seed `samples/seed`, `seed.py` |
| Akteure / Zertifikate / IMDRF-Codes / PMS-Indikatoren | 6 / 5 / 34 / 6 | Seed |
| Technische Daten | 6 Produkte, 54 Dokumente, 142 Tests, 50 Bauteile, 24 Gefährdungen | `backend/app/seed_data/technical_data.json` |
| RMF-Gefährdungen (Agent-Grounding) | 9 | `backend/app/agents/tools.py` (`RISK_MANAGEMENT`) |
| Fabric-Ontologie / KPI-Measures | 11 Entitäten / 31 Measures | `fabric/ontology`, `fabric/semantic-model` |
| **Eval-Daten (getrennt, nicht in der Statistik)** | Gold-Set v1.0.0: 21 Einträge; Szenario-Signale `samples/signals`: 21; Foundry-Evals: signal_intake 21, medical_assessment 20, correlation 20, risk_criticality 20, medical_reconciliation 3 | `gold_seed.json`, `foundry/evals` |

**Nicht live geprüft:** Die tatsächlichen Zeilenzahlen in Azure SQL. Der Server hat `publicNetworkAccess = Disabled`
und ist nur über Private Endpoint erreichbar. Eine Firewall-Freigabe oder Schreibzugriff war ausgeschlossen
(Deploy-Freeze). Die SQL-Angaben beruhen daher auf den Seed-Daten. Im Betrieb kommen laufende Signale, Fälle und
Eval-Läufe hinzu.

---

## 4. Einschränkungen im Pilot

- **astra ohne Tools:** `medical_assessment` und `medical_reconciliation` laufen über Chat Completions und nutzen nur
  das vom Backend vorberechnete Grounding (für Stufe 1 nur der RMF-Auszug, siehe 2.2). Freigegebene
  Lernkreislauf-Hinweise (Overlay) werden nur im Agent-Service-Pfad an die Eingabe angehängt.
- **Ein Index pro Agent:** Statt der vorgesehenen Foundry-IQ-Wissensbasen ist je Agent ein AI-Search-Index direkt
  angebunden. Weitere Inhalte erreichen die Agenten über Backend-Tools.
- **Fabric deaktiviert** in dev. **`pms-precedents` leer**, Stufe 2 nutzt den SQL-Fallback.
- **`find_similar`** ist ein SQL-Score als Ersatz für eine Vektorsuche auf Einzelsignalen.
- **EUDAMED-Übermittlung simuliert** (Gateway). Abgerufen wird von der öffentlichen EUDAMED-API.
- **`deadline_watch`** existiert als Foundry-Agent, der Job arbeitet aber deterministisch.
