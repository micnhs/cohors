# Geplante Ausbaustufe: Fabric als gemeinsame analytische Zugriffsschicht, PLM als erste Zusatzquelle, ERP-Skizze

> **Status: geplant.** Nichts in diesem Dokument ist im Pilot live umgesetzt.
>
> Vorhanden sind nur:
> - dieses Konzept;
> - die **synthetische** PLM-Simulation unter [`extensions/plm/`](../extensions/plm/README.md): Generator, Landing-Zone-Dateien, Upload-Skript mit Dry-Run und Tests;
> - der Ontologie-Entwurf unter [`extensions/plm/ontology/`](../extensions/plm/ontology/README.md).
>
> Code-Basis: Integrationsstand vom 23.11.2026, mit B1–B6 und R1. Den aktuellen Pilotstand beschreiben [README](README.de.md) und [Installation](Installation.md). Die Fabric-Zielarchitektur verantwortet Core: [Fabric_FoundryIQ_Zielarchitektur.md](Fabric_FoundryIQ_Zielarchitektur.md).

## Inhalt

1. [Ausgangslage und Ziel](#1-ausgangslage-und-ziel)
2. [Zielbild](#2-zielbild)
3. [Leitprinzipien](#3-leitprinzipien)
4. [Warum PLM als erste Zusatzquelle](#4-warum-plm-als-erste-zusatzquelle)
5. [Anbindungsmuster und Status](#5-anbindungsmuster-und-status)
6. [PLM-Datenmodell (herstellerneutral)](#6-plm-datenmodell-herstellerneutral)
7. [Simulierter PLM-Anschluss in OneLake](#7-simulierter-plm-anschluss-in-onelake)
8. [ERP-Skizze](#8-erp-skizze)
9. [Governance und IP-Schutz](#9-governance-und-ip-schutz)
10. [Frische-Verträge je Quelle](#10-frische-verträge-je-quelle)
11. [Folgen des Werktagsbetriebs](#11-folgen-des-werktagsbetriebs)
12. [Messplan ohne kostenpflichtige Evals](#12-messplan-ohne-kostenpflichtige-evals)
13. [Phasenplan](#13-phasenplan)
14. [Offene Entscheidungen](#14-offene-entscheidungen)
15. [Quellen](#15-quellen)

---

## 1. Ausgangslage und Ziel

### Heute

- **Azure SQL (Ledger)** ist das operative System und das Auditsystem: Fälle, Signale, Entscheidungen, Fristen, Berichte.
- **Fabric** ist optional. Es spiegelt diese SQL-Daten per Mirroring und stellt darauf bereit:
  - SQL-Views (`pms_ontology`);
  - ein Semantic Model;
  - eine virtuelle Ontologie;
  - einen Data Agent.
- Nur **Correlation** und **Risk/Criticality** dürfen Fabric über `query_pms_analytics` direkt abfragen. Fällt Fabric aus oder ist es veraltet, rechnet das Backend auf Azure SQL (`sql_fallback`).

### Lücke

Die Agenten sehen Signale, Fälle und Chargen. Was sich an **Konstruktion, Prozess und Lieferkette** einer Charge geändert hat, sehen sie nicht. Ursachenhypothesen bleiben deshalb ohne technische Evidenz, zum Beispiel ein Schaftbruch durch eine Prozessabweichung.

### Ziel der Ausbaustufe

1. Fabric wird die **gemeinsame analytische Zugriffsschicht** für alle Quellen: eine Stelle für Abfragen, Ontologie und Data Agent.
2. **PLM** wird als erste zusätzliche Quelle angebunden, mit klar abgegrenztem Nutzen (Abschnitt 4).
3. **ERP** wird nur skizziert. Die Umsetzung entscheidet sich nach den Messergebnissen der PLM-Stufe.

## 2. Zielbild

![Zielbild Ausbaustufe](diagrams/ausbau/ausbau-uebersicht.svg)

*Quelle: [`diagrams/ausbau/ausbau-uebersicht.mmd`](diagrams/ausbau/ausbau-uebersicht.mmd). PNG: [`ausbau-uebersicht.png`](diagrams/ausbau/ausbau-uebersicht.png).*

| Schicht | Verantwortung | Bleibt / neu |
|---|---|---|
| **Azure SQL (Ledger)** | Operatives System und Auditsystem: Fallzustand, Entscheidungen, Fristen, **Evidenz-Snapshots** | bleibt; Snapshot-Tabelle neu (Core) |
| **Fabric / OneLake** | Read-only-Kopien je Quelle; Views, Semantic Model, Ontologie, Data Agent | bleibt; erweitert um PLM-Item und PLM-Views |
| **PLM-Quelle** | Teile, Revisionen, Stücklisten, Änderungen mit Wirksamkeit, Verifikation, Verweise auf technische Dokumentation und Risikoakte | neu (zunächst simuliert) |
| **ERP-Quelle** | Chargen, Fertigungsaufträge, Genealogie, Auslieferungen, QM/CAPA | Skizze |
| **Agenten** | Correlation und Risk lesen PLM-Kontext über Fabric; der Medical Verifier nicht | Tool-Scope erweitern (Core) |

Fabric führt **keinen operativen Fallzustand**. Gespiegelte Fall- und Quelldaten liegen dort nur als read-only Kopie.

## 3. Leitprinzipien

| # | Prinzip | Begründung |
|---|---|---|
| P1 | **SQL bleibt das System of Record.** Geht PLM- oder ERP-Evidenz in eine Fallentscheidung ein, legt das Backend sie als **Snapshot in SQL** ab: Quelle, Objekt-ID, Revision, `source_modified_at`, Abrufzeit, Hash. | ISO 13485 §4.2.5 (Lenkung von Aufzeichnungen); MDR Art. 10 Abs. 8 (Aufbewahrung der Unterlagen). Eine Fabric-Abfrage ist später nicht reproduzierbar, weil Spiegel und Retention sich ändern. |
| P2 | **Jede Quelle hat einen eigenen Frische-Vertrag** (Abschnitt 10). | „Fabric läuft“ heißt nicht „Daten sind frisch“. Ein veralteter PLM-Stand darf nicht still als aktuell erscheinen. |
| P3 | **Der Medical Verifier erhält keinen PLM-Zugriff.** | Die unabhängige Zweitmeinung soll klinisch urteilen, nicht anhand von Ursachenhypothesen. Isolation ist im Pilot eine Soll-Anforderung; die technische Durchsetzung bearbeitet Core ([README.de.md](README.de.md) §5.2). |
| P4 | **Fristen hängen nie von Fabric, PLM oder ERP ab.** | MDR Art. 87: Fristen laufen ab Kenntnis. Deadline Watch rechnet ausschließlich auf SQL, auch wenn Fabric nicht verfügbar oder gedrosselt ist oder der Mirror zurückliegt; MDR-Fristen zählen Kalendertage. |
| P5 | **Hinweis, kein Beweis.** PLM-Treffer sind Hypothesen-Hinweise für Correlation und Risk. | Eine wirksame Abweichung je Charge zeigt eine zeitliche und strukturelle Nähe, aber keine Kausalität. Bewertung und Entscheidung bleiben bei Medical, RA und PRRC. |
| P6 | **Datenminimierung.** Aus PLM nur Metadaten und Verweise, keine CAD-Dateien und keine Dokumentinhalte. | IP-Schutz (Abschnitt 9). |

## 4. Warum PLM als erste Zusatzquelle

Fachlicher Nutzen am Fallbeispiel Gelvaro Pro (fiktiv):

- Häufung von Schaftbrüchen in Charge **GLVR-2025-015**.
- Heute sieht Correlation nur die Signalhäufung je Charge.
- Mit PLM wird sichtbar:
  - Für genau diese Charge galt eine **Abweichung**: Werkzeugwechsel am Hals-Schaft-Radius erst nach 1400 statt nach 1000 Teilen.
  - Sie betrifft den Prozessparameter und den Hazard **Ermüdungsbruch** der Risikoakte.
  - Eine **Rückstellmusterprüfung** dieser Charge ist durchgefallen.
  - Ein **ECO** (CAPA-Maßnahme) wirkt erst für spätere Chargen.

| Frage | Ohne PLM | Mit PLM |
|---|---|---|
| Was unterscheidet die auffällige Charge? | nur Signalrate | wirksame Änderungen und Abweichungen, betroffene Parameter |
| Betrifft die Abweichung einen bekannten Hazard? | manuell in der Risikoakte suchen | `RiskRef` je Änderung |
| Ist die Korrekturmaßnahme schon wirksam? | Rückfrage bei der Fertigung | Wirksamkeit nach Datum bzw. Charge |
| Andere Chargen betroffen? | unklar | Störgröße erkennbar (Lieferantenwechsel bei GLVR-2025-033) |

ERP folgt erst danach. Viele ERP-Fragen (Auslieferungen, Genealogie) betreffen den **Umfang** von Maßnahmen (FSCA-Scope), nicht die Ursache. Außerdem ist der Anbindungsaufwand höher (Abschnitt 8).

## 5. Anbindungsmuster und Status

Stand der Prüfung auf Microsoft Learn: November 2026. Vor jeder Umsetzung neu prüfen.

| Muster | Funktionsweise | Status (Learn) | Eignung |
|---|---|---|---|
| **Database Mirroring** (z. B. Azure SQL, SQL Server, Oracle, SAP über Datasphere) | Kontinuierliche Replikation in Delta-Tabellen, Änderungen ab ca. 15 s | Azure SQL, SQL Server, Oracle und SAP ohne Preview-Kennzeichnung; einzelne Quellen (z. B. MySQL) Preview | Pilot-SQL (vorhanden); ERP-Datenbanken; PLM, falls seine Datenbank unterstützt und zugänglich ist |
| **Open Mirroring** | Eigene Anwendung oder Partner schreibt Änderungsdateien (Parquet/CSV mit `_metadata.json`, `__rowMarker__`) in eine Landing Zone | ohne Preview-Kennzeichnung; Partner-Ökosystem z. B. CData | **PLM-Simulation** und PLM-Anbindung über Export/API, wenn kein Mirroring-Konnektor existiert |
| **Metadata Mirroring / Shortcuts** | Keine Kopie; Verweis auf Daten in ADLS, S3, Databricks Unity Catalog u. a. | Shortcuts GA; einzelne Kataloge Preview (z. B. Dremio) | Liegen PLM- oder ERP-Exporte bereits als Delta/Parquet im Lake, z. B. Dynamics 365 *Link to Fabric* |
| **Copy Job** (Data Factory) | Geplante Voll- oder Inkrementalkopie; CDC je Konnektor | Copy Job GA; CDC für einzelne Quellen Preview | Stammdaten mit geringer Änderungsrate; Quellen ohne Mirroring |

**Wahl für PLM in dieser Stufe:** Open Mirroring.

- Simulierbar, ohne ein PLM-System zu betreiben.
- Gleiches Muster, das Partner-Konnektoren oder ein eigener Exporter später nutzen.
- Upsert und Delete über `__rowMarker__` bilden PLM-Lebenszyklen ab. Beispiel: ECO von `IN_REVIEW` nach `RELEASED`.

Querverbindung: Fabric erlaubt Abfragen über Items desselben Workspace mit dreiteiligen Namen, z. B. `PlmSimulation.plm.change_item` mit `pms_ontology.dim_lot` ([Learn: Cross-database queries](https://learn.microsoft.com/fabric/mirroring/overview#cross-database-queries)). Ob die Ontologie solche Views über Direct Lake oder per Shortcut bindet, ist `[verify]` in Phase 2.

## 6. PLM-Datenmodell (herstellerneutral)

Zwölf Tabellen im Schema `plm`. Details und Spalten: [`extensions/plm/README.md`](../extensions/plm/README.md).

| Bereich | Tabellen | Zweck |
|---|---|---|
| Struktur | `part`, `part_revision`, `bom_line` | Teile und Baugruppen mit Revision und Lifecycle; eBOM und mBOM/Arbeitsplan |
| Prozess | `process_parameter` | Sollwerte und Grenzen je Arbeitsgang, z. B. Werkzeugstandzeit |
| Werkstoffe, Lieferkette | `material`, `supplier` | Werkstoffnormen, Lieferanten und Qualifikationsstatus |
| Änderungen | `change_item`, `change_effectivity`, `change_affected_item` | ECR, ECO, Abweichung, Lieferantenwechsel; Wirksamkeit **nach Charge oder Datum**; betroffene Teile und Parameter |
| Verifikation | `design_verification` | z. B. Schaft-Dauerschwingprüfung, inklusive Rückstellmusterprüfung je Charge |
| Verweise | `document_ref`, `risk_ref` | Technische Dokumentation (MDR Anhang II/III) und Risikoakte (ISO 14971, Hazard-ID); **nur Verweise** |

**Brücken zum Bestand:**

| Ziel | Join |
|---|---|
| `DeviceMaster` | über `part.basic_udi_di` = `dim_device.basic_udi_di` (nur Baugruppen) |
| `Lot` | über `change_effectivity.lot_number` bzw. das Datumsintervall gegen `dim_lot.manufacturing_date` |

**Herstellerabbildung:** Teamcenter, Windchill, 3DEXPERIENCE und Aras sind in [`extensions/plm/README.md`](../extensions/plm/README.md#abbildung-auf-kommerzielle-plm-systeme-verify) nur als Orientierung zugeordnet. Alle Zuordnungen sind `[verify]`. Belegt wird erst bei Wahl des Systems.

## 7. Simulierter PLM-Anschluss in OneLake

![PLM-Detail](diagrams/ausbau/ausbau-plm-detail.svg)

*Quelle: [`diagrams/ausbau/ausbau-plm-detail.mmd`](diagrams/ausbau/ausbau-plm-detail.mmd). PNG: [`ausbau-plm-detail.png`](diagrams/ausbau/ausbau-plm-detail.png).*

| Baustein | Datei | Stand |
|---|---|---|
| Generator (Seed 20251114, nur Standardbibliothek) | [`generate_plm_testdata.py`](../extensions/plm/generate_plm_testdata.py) | fertig, deterministisch |
| Landing-Zone-Dateien | [`landing_zone_out/`](../extensions/plm/landing_zone_out/) | 27 Dateien, 85 Zeilen (Erstladung plus 3 Updates), SHA-256 im Manifest |
| Upload mit Dry-Run | [`upload_landing_zone.py`](../extensions/plm/upload_landing_zone.py) | standardmäßig Dry-Run; `--execute` nötig; überschreibt nie |
| Tests | [`tests/test_plm_testdata.py`](../extensions/plm/tests/test_plm_testdata.py) | 16 Tests: Format, Referenzen, Seed-Konsistenz, Szenario, Negativkontrollen, Upload-Plan |
| Upload-Anleitung | [`UPLOAD.md`](../extensions/plm/UPLOAD.md) | für Infra |
| Ontologie-Entwurf | [`ontology/README.md`](../extensions/plm/ontology/README.md) | Entwurf, nicht gebunden |

**Was die Daten leisten:**

- Sie machen die Hypothese „Prozessabweichung → Schaftbruch in GLVR-2025-015“ **prüfbar**: Abweichung, Parameter, Hazard und Rückstellmuster-FAIL sind über Wirksamkeit je Charge verknüpft.
- Sie **beweisen sie nicht**. Die verkürzte Beizzeit gehört bewusst nicht zu PLM; sie wäre ERP- bzw. MES-Evidenz.

**Kontrollen:**

| Kontrolle | Erwartung |
|---|---|
| Negativkontrolle GLVR-2024-077 | keine wirksame Änderung |
| Negativkontrolle Lorvinta (alle Chargen) | keine Änderungen |
| Störgröße | Lieferantenwechsel der Beschichtung wirkt nur auf GLVR-2025-033, mit anderem Hazard (Lockerung) |
| CAPA-ECO | wirkt nur ab 2025-12-01, **nicht rückwirkend** |
| Inkrement | ECO wird per `__rowMarker__ = 1` von `IN_REVIEW` auf `RELEASED` gesetzt |

**Hochladen:** nur durch Infra, und erst wenn der Pilot-Workspace steht und der Fabric-Nachweis für Mittwoch grün ist. Das Ziel ist ein **eigenes** Item „Mirrored Database (Open mirroring)“ `PlmSimulation`. Es hat keine Abhängigkeit zu Backend, Agenten oder SQL.

## 8. ERP-Skizze

| ERP-Objekt | Fachlicher Nutzen für PMS | Brücke |
|---|---|---|
| Charge / Batch-Stamm | Herstelldatum, Status, Freigabe; Abgleich mit `dim_lot` | `lot_number` |
| Fertigungsauftrag mit Ist-Daten | Ist-Prozessdaten, z. B. Beizzeit (MES bzw. ERP-Rückmeldung) | Auftrag → Charge |
| Genealogie | Komponentenchargen → Endproduktcharge; betroffene Chargen bei Zulieferfehlern | Charge ↔ Charge |
| Auslieferungen | Mengen je Markt und Kunde → **Nenner** für Raten und **FSCA-Umfang** (Länder, Kunden) | Charge → Lieferung |
| QM-Meldungen / CAPA | Interne Reklamationen, CAPA-Status; Abgleich mit `capa_ref` aus PLM | CAPA-Nummer |

| ERP-Pfad | Muster | Hinweise |
|---|---|---|
| **SAP S/4HANA, ECC, BW** | Mirroring für SAP über SAP Datasphere (Replikationsfluss → ADLS Gen2 → Mirrored SAP) | Setzt Datasphere mit Premium Outbound Integration voraus (SAP-Lizenz). Load Type „Initial and Delta“ oder „Initial Only“. Alternative: Open-Mirroring-Partner. |
| **Dynamics 365 Finance & Operations / SCM** | *Link to Fabric* (Dataverse → OneLake, Shortcuts) | F&O-Tabellen müssen **Change Tracking** aktiv haben, sonst fehlen sie. |
| Andere ERP | Database Mirroring (falls DB unterstützt), Open Mirroring oder Copy Job | je nach Zugriffsmöglichkeit |

ERP-Daten enthalten personenbezogene Daten, etwa Kunden- und Lieferadressen sowie Ansprechpartner. Vor einer Anbindung sind eine **Spaltenauswahl** (nur Markt, Land, Menge, Datum) und eine DSGVO-Prüfung nötig.

## 9. Governance und IP-Schutz

PLM-Daten sind geistiges Eigentum mit hohem Schutzbedarf: Konstruktion, Prozessfenster, Lieferanten.

| Thema | Vorgabe |
|---|---|
| **Was Mirroring nicht mitnimmt** | Berechtigungen der Quelle (PLM-Rollen, Projekt- und Exportkontrolle) und Sensitivity Labels der Quelle werden **nicht** übernommen. RLS, OLS und DDM wirken in der Spiegelkopie nicht automatisch. Zugriff muss in Fabric neu definiert werden. |
| Workspace-Trennung | PLM-Item in einem eigenen Workspace oder mit eigener Item-Freigabe (*Share* auf Item-Ebene). Agenten- bzw. Data-Agent-Identität nur mit Leserecht auf die benötigten Views. |
| Minimierung | Nur Metadaten und Verweise (`drawing_ref`, `document_id`). Keine Zeichnungen, CAD-Dateien oder Dokumentinhalte in OneLake. |
| Agentenzugriff | Nur Correlation und Risk über `query_pms_analytics`, mit Erweiterung des Tool-Scopes durch Core. **Kein** Zugriff für den Medical Verifier, Intake und Regulatory Reporting. |
| Labels | Fabric-Items und Semantic Model mit eigenem Sensitivity Label versehen (z. B. „Vertraulich – Konstruktion“), Auswahl durch Informationssicherheit. |
| Nachweis | Entscheidungsrelevante Evidenz wird als Snapshot in SQL abgelegt (P1). OneLake-Retention (Standard 1 Tag für neue gespiegelte Datenbanken) ist **kein** Aufbewahrungsort. |
| Synthetische Daten | Jede Zeile trägt `data_origin = SYNTHETIC`. Das Upload-Skript verweigert Daten ohne diese Kennzeichnung. |

## 10. Frische-Verträge je Quelle

| Quelle | Freshness-Signal | Schwelle (Vorschlag) | Verhalten bei Verletzung |
|---|---|---|---|
| Azure SQL → Fabric (vorhanden) | Heartbeat (`FABRIC_HEARTBEAT_SECONDS`) und Report-Stale (`FABRIC_REPORT_STALE_SECONDS` = 300) | 5 min | Backend nutzt `sql_fallback`. Bereits umgesetzt (B1–B6). |
| PLM → Fabric | `max(source_modified_at)` je Tabelle gegen Exportzeitpunkt; Replikationsstatus des Items | werktags 24 h (PLM-Änderungen sind selten und freigabegebunden) | Kein Fallback: Correlation und Risk erhalten „PLM-Kontext nicht verfügbar / Stand <Datum>“. Keine stille Nutzung veralteter Daten. |
| ERP → Fabric | Replikationsstatus; `max(changed_at)` | werktags 4 h (Auslieferungen) | wie PLM |

Die Verträge implementiert Core im Backend. Der Prompt allein reicht dafür nicht. Bis dahin ist PLM-Kontext nur im Data Agent manuell nutzbar.

## 11. Folgen des Werktagsbetriebs

Die F2-Kapazität ist **Fr 20:00 – Mo 06:00 (Europe/Berlin)** pausiert (siehe [Installation §6.1](Installation.md#61-fabric-werktagsbetrieb-pause-am-wochenende)).

| Bereich | Folge | Gegenmaßnahme |
|---|---|---|
| PLM-Open-Mirroring | Bei pausierter Kapazität repliziert nichts. Am Wochenende abgelegte Dateien werden erst nach Fortsetzen verarbeitet. Montags kann das Item auf **Paused** stehen. | Exporter oder Infra lädt nur werktags hoch. Der Zeitplan setzt die Kapazität Mo–Fr 06:00 fort und startet idempotent nur die gespiegelte Azure-SQL-Datenbank aus `FABRIC_MIRRORED_DATABASE_ID` ([fabric/README](../fabric/README.md#betrieb-wochenend-pause-und-wiederanlauf)). Für Open-Mirroring-Items wie PlmSimulation nach dem Resume „Resume replication“ wählen oder den Zeitplan erweitern. |
| Azure-SQL-Mirroring (PmsMirror) | Während der Pause kann Azure SQL das Transaktionslog nicht kürzen, es wächst. Bevor es die Maximalgröße erreicht und Schreibvorgänge fehlschlagen, kürzt ein automatischer Reseed das Log und setzt das Mirroring mit einem neuen Initial-Snapshot neu auf, statt am Haltepunkt fortzusetzen. Während des Reseeds meldet das Backend `mirror_stale` und rechnet auf Azure SQL. | Nach dem Wiederanlauf `reseed_state` und `log_reuse_wait_desc` prüfen (Abfragen in [fabric/README](../fabric/README.md#betrieb-wochenend-pause-und-wiederanlauf), „Transaktionslog und Reseed“). |
| Agenten am Wochenende | Kein PLM-Kontext; Fabric-Kennzahlen kommen aus SQL | Hinweis im Agentenkontext; Fallarbeit bleibt möglich |
| Fristen | **keine** Auswirkung (P4) | – |
| Kosten | Kapazität entfällt rund 58 von 168 Stunden; OneLake-Speicher wird weiter berechnet | Schätzung, kein Budget |
| Zusatzlast F2 | Ein weiteres gespiegeltes Item; die Replikation selbst verbraucht keine CUs, Abfragen schon | Messung in Phase 2 (Abschnitt 12) |

## 12. Messplan ohne kostenpflichtige Evals

Keine LLM-Eval-Läufe. Gemessen wird deterministisch oder mit Bordmitteln.

| # | Messgröße | Methode | Ziel |
|---|---|---|---|
| M1 | Datenintegrität der Simulation | `python -m pytest extensions\plm\tests -q` | 16/16 grün (erfüllt) |
| M2 | Upload-Vollständigkeit | Zeilen je Tabelle im SQL-Analyseendpunkt gegen `manifest.json`; Stichprobe ECO `RELEASED` | 100 % Übereinstimmung |
| M3 | Wirksamkeitsauflösung | Abfrage der Entwurf-View `fact_plm_change_lot` gegen die Erwartungstabelle im Ontologie-Entwurf | Treffer genau für GLVR-2025-015 und GLVR-2025-033; **0** für die Negativkontrollen |
| M4 | Frische | Zeit vom Upload bis zur Sichtbarkeit im SQL-Endpunkt; Wiederanlauf montags | dokumentiert; Montag < 30 min nach Resume |
| M5 | Kapazitätslast | Fabric Capacity Metrics App: CU-Verbrauch mit und ohne PLM-Abfragen | F2 ohne anhaltendes Throttling |
| M6 | Data-Agent-Antworten | Die vier Beispielfragen aus dem Ontologie-Entwurf, manuell geprüft. Kostet Kapazitäts-CUs, aber keine Eval-Läufe. | richtige Chargen, Negativprobe ohne Treffer |
| M7 | Verifier-Isolation | Konfigurations- und Code-Prüfung des Tool-Scopes (statisch) | kein PLM- oder Fabric-Tool beim Verifier |

## 13. Phasenplan

| Phase | Inhalt | Verantwortlich | Voraussetzung | Ergebnis |
|---|---|---|---|---|
| **0** (erledigt) | Konzept, Datenmodell, synthetische Daten, Upload-Skript, Ontologie-Entwurf | Doku | – | dieses Dokument, `extensions/plm/` |
| **1** | Item `PlmSimulation` anlegen, Upload, `[verify]`-Punkte klären, M2 und M4 | Infra | Fabric-Nachweis Mittwoch grün; Werktag | Protokoll mit Zeilenzahlen |
| **2** | PLM-Views und Ontologie-Bindung, Data-Agent-Quelle, Tool-Scope für Correlation/Risk, Frische-Vertrag, Snapshot-Tabelle in SQL; M3, M5–M7 | Core | Phase 1 grün | messbarer PLM-Kontext für zwei Agenten |
| **3** | Bewertung und Entscheidung: echtes PLM-System, Anbindungsweg, IP-Freigabe | Fachbereich, Informationssicherheit | Phase-2-Messungen | Go/No-Go echtes PLM |
| **4** (Option) | ERP: zunächst Auslieferungen und Genealogie (FSCA-Umfang, Nenner) | Core, Infra | Entscheidung Phase 3 | ERP-Item |

## 14. Offene Entscheidungen

Die Kennungen A1–A8 gelten nur für diese Ausbaustufe. Sie sind nicht zu verwechseln mit den Zwischenregeln E1–E8 zu Meldefristen in [README](README.de.md) und [API-Vertrag](API_Vertrag_Eval2_MDR87.md).

| # | Entscheidung | Optionen | Wer |
|---|---|---|---|
| A1 | Welches PLM-System (real) | Teamcenter, Windchill, 3DEXPERIENCE, Aras, sonstiges | Fachbereich |
| A2 | Anbindungsweg für das reale PLM | Partner-Open-Mirroring, eigener Exporter, Database Mirroring der PLM-Datenbank | Architektur |
| A3 | Schema der Evidenz-Snapshots in SQL | eigene Tabelle vs. Erweiterung bestehender Evidenzablage | Core |
| A4 | Frische-Schwellen je Quelle | Vorschläge in Abschnitt 10 | Fachbereich, Core |
| A5 | Automatisierte Wochenendpause | **keine offene Entscheidung mehr:** automatisiert per IaC (Infra-Stand vom 23.11.2026: Logic Apps mit Managed Identity, additives Template `infra/fabric-addon.bicep`); Rollout ausstehend | Infra |
| A6 | Reicht F2 mit PLM-Item und Abfragen? | messen (M5), erst dann entscheiden | Infra |
| A7 | Workspace-Trennung für PLM | eigener Workspace vs. Item-Freigabe | Informationssicherheit |
| A8 | ERP-Umfang und DSGVO-Spaltenauswahl | Auslieferungen/Genealogie zuerst vs. QM/CAPA | Fachbereich, Datenschutz |

## 15. Quellen

**Microsoft Learn** (geprüft November 2026):
- [Mirroring-Übersicht](https://learn.microsoft.com/fabric/mirroring/overview): Typen, Kosten, Pause, Cross-Database-Queries, Retention
- [Open Mirroring](https://learn.microsoft.com/fabric/mirroring/open-mirroring), [Landing-Zone-Format](https://learn.microsoft.com/fabric/mirroring/open-mirroring-landing-zone-format), [Partner](https://learn.microsoft.com/fabric/mirroring/open-mirroring-partners-ecosystem)
- [Mirroring SAP](https://learn.microsoft.com/fabric/mirroring/sap), [SAP Datasphere Tutorial](https://learn.microsoft.com/fabric/mirroring/sap-datasphere-tutorial)
- [Copy Job](https://learn.microsoft.com/fabric/data-factory/what-is-copy-job), [CDC im Copy Job](https://learn.microsoft.com/fabric/data-factory/cdc-copy-job)
- [Dynamics 365 Link to Fabric](https://learn.microsoft.com/power-apps/maker/data-platform/azure-synapse-link-view-in-fabric)
- [OneLake Shortcuts](https://learn.microsoft.com/fabric/onelake/onelake-shortcuts)
- [Pause und Fortsetzen der Kapazität](https://learn.microsoft.com/fabric/enterprise/pause-resume), [Mirroring-Troubleshooting](https://learn.microsoft.com/fabric/mirroring/troubleshooting#changes-to-fabric-capacity)
- [Automatischer Reseed bei Azure SQL Database](https://learn.microsoft.com/fabric/mirroring/azure-sql-database-automatic-reseed): Seite vom 15.10.2025, abgerufen 24.11.2026

**Regulatorik:**
- Verordnung (EU) 2017/745 (MDR), Art. 10 Abs. 8 und 13, Art. 87, Anhang II/III: [EUR-Lex](https://eur-lex.europa.eu/eli/reg/2017/745/oj)
- ISO 13485:2016 §4.2.5; ISO 14971:2019 (Normtexte kostenpflichtig, nicht verlinkt)
