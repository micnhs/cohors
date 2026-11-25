# Fabric-Datenbasis des PMS-Piloten (Fabric IQ, Ontologie, Semantic Model, Data Agent)

Dieser Ordner enthält alle Fabric-Artefakte und das Setup-Skript für die **analytische Datenbasis** des
Post-Market-Surveillance-Piloten (Klasse-III-Implantate, Märkte EU/IE/GB/NI). Die **operative** Fallführung inklusive
Ledger läuft in Azure SQL (`/backend`). Fabric bekommt die Daten über Mirroring und berechnet daraus
Inzidenzraten, Trends und KPIs für MTR, PSR und PSUR.

```
Azure SQL (pms.*, Ledger, Private Endpoint) ──Mirroring (kontinuierlich, VNet Data Gateway)──▶ mdb_pms_sql (OneLake)
                                                                                                    │
                                    SQL Analytics Endpoint: Views pms_analytics.* (Bereinigung, Raten/1.000,
                                    Baseline 8 Quartale, Poisson, CUSUM mit Reset per Fensterfunktionen)
                                    und Views pms_ontology.* (Bindung der Ontologie PmsOntology, live)
                                                                                                    │
                     ┌──────────────────────────────────────────────┬──────────────────────────────┤
                     ▼                                              ▼                              ▼
       Backend (FABRIC_ANALYTICS_ENABLED:              PmsAnalytics (Semantic Model,      pms-data-agent
       Trends Art. 88, Raten, KPIs; SQL = Fallback)    Direct Lake, DAX-Measures)  ◀────  (Fabric Data Agent)
                                                                    │                              │
                                                                Power BI           Korrelations- und Risikoagent
                                                                                   (query_pms_analytics, auditiert)

Ausfall von Mirroring oder Kapazität, ein lesbarer Mirror, der Azure SQL noch nicht eingeholt hat, oder eine pausierte
Kapazität (im Pilot als Kostenmaßnahme Fr 20:00 bis Mo 06:00): Das Backend rechnet auf Azure SQL weiter (calc_source =
sql_fallback, mit Grund). Steht nur das Mirroring, zeigen Power BI und Data Agent bis zur Wiederaufnahme den zuletzt
gespiegelten Stand und weisen den Datenstand aus (Data As Of, Data Freshness). Bei pausierter Kapazität sind sie nicht
erreichbar.
```

Mirroring ist der **einzige Datenweg** nach Fabric; eine eigene ETL-, Export- oder Batch-Strecke gibt es nicht. Als
Kostenmaßnahme des Piloten läuft die Kapazität (F2) standardmäßig **werktags von Mo 06:00 bis Fr 20:00**
(Europe/Berlin). Am Wochenende ist sie pausiert, gesteuert
per IaC-Zeitplan (zwei Logic Apps, `infra/modules/fabric-schedule.bicep`). Nach dem Resume setzt die Logic App das
Mirroring per `startMirroring` fort. Fristen und Alerts hängen nie von Fabric ab, sie laufen auf Azure SQL. Ablauf und
Prüfung: [Betrieb: Wochenend-Pause und Wiederanlauf](#betrieb-wochenend-pause-und-wiederanlauf). Gesamtbild, Schalter,
Rechte je Rolle, Eval-A/B und Aktivierung:
[`docs/Fabric_FoundryIQ_Zielarchitektur.md`](../docs/Fabric_FoundryIQ_Zielarchitektur.md).

## Wozu dienen die einzelnen Bausteine?

| Baustein | Rolle im Piloten | Bewertung |
|---|---|---|
| **Mirroring Azure SQL** | Kontinuierliche Replikation der operativen Tabellen `pms.*` nach OneLake, ohne eigene ETL-Strecke und ohne Batch-Zeitplan, über ein VNet Data Gateway (kein Public Access). Läuft werktags; am Wochenende ruht es mit der pausierten Kapazität. | **Standard**, einziger Datenweg |
| **SQL-Views `pms_analytics`** (`sql-endpoint/pms_analytics.sql`) | Bereinigung (Märkte, Quartale, Dedup, Eval-Daten ausgeschlossen), Raten je 1.000 Implantate, Baseline über 8 Quartale, Poisson, CUSUM und Reporting-KPIs. Eine Berechnungsgrundlage für Backend, Semantic Model und Data Agent. | **Standard** |
| **Semantic Model `PmsAnalytics`** | Modell auf der Mirrored DB mit DAX-Measures (Poisson über `POISSON.DIST`, Trend-Flag, Schwelle aus dem PMS-Plan, CUSUM, O/E-Verhältnis, Berichte, Übermittlungen, AI-Override-Rate) und `Consistency Deviations` als Selbstprüfung gegen die Views. Dieselbe Kennzahl erscheint in Power BI, PSUR-Entwurf und Agenten-Antwort und ist als TMDL im Git versioniert. Die Tabellen zeigen auf SQL-Views; für sie liest Direct Lake per DirectQuery-Fallback. | **Standard** |
| **Fabric IQ – Ontologie `PmsOntology`** | Semantische Schicht, **live** an die Views `pms_ontology.*` der Mirrored DB gebunden (kein Tageslauf), mit den Geschäftsentitäten aus Konzept-Abschnitt 5 (Actor, Certificate, DeviceMaster, Lot, Signal, Case, ImdrfCode, RegulatoryReport, Submission, TrendSignal, PmsPlanIndicator), ihren Beziehungen und fachlichen Regeln (Meldefristen, Trendverletzung erzwingt Fall, Nenner der Inzidenzrate). Agenten fragen über Geschäftsbegriffe statt Tabellennamen ab, z. B. „Welche Chargen gehören zu Fall X?“. | sinnvoll (Preview) |
| **Fabric Data Agent `pms-data-agent`** | Beantwortet natürlichsprachliche Fragen aus drei Quellen: `PmsAnalytics` für Kennzahlen (NL2DAX), die Mirrored DB mit genau den Views `pms_ontology.*` für Datensätze (mit Datenquellen-Anweisungen und Beispielabfragen) und `PmsOntology` als Kontextquelle für Geschäftsbegriffe und Beziehungen. Er wird **von Foundry-Agenten als Tool** genutzt; damit greifen die Agenten nicht direkt auf SQL zu. Hintergrundläufe nutzen eine App-Registrierung ohne Rechte auf `PmsOntology` und `pms_ontology.*` und sehen daher nur Kennzahlen (Zielarchitektur, Abschnitt 4). | empfohlen |
| **Foundry IQ** (in `/infra`, AI Search) | Wissensbasen für **unstrukturierte** Inhalte: regulatorischer Korpus (MDR/MEDDEV/MDCG/UK MDR), Produktwissen (IFU, Risikoakte), Literatur und historische Signale. Fabric IQ deckt dagegen die **strukturierten** Fakten ab. Beides wird in den Foundry-Agenten kombiniert. | notwendig |

**Abgrenzung Fabric IQ und Foundry IQ:** Fabric IQ (Ontologie plus Data Agent) antwortet auf Fragen wie „wie viele, welche
Rate, welcher Trend, welche Beziehung“ aus kuratierten Tabellen. Foundry IQ (Knowledge Bases über AI Search) antwortet
auf „was steht in der Vorschrift, der IFU oder der Literatur“ mit Zitaten. Content Understanding (in `/infra`) extrahiert
aus eingehenden Dokumenten die strukturierten Felder, die danach in SQL und anschließend in Fabric landen.

## Inhalt

| Pfad | Inhalt |
|---|---|
| `config.sample.json` | Konfiguration: Kapazität, Workspace, Mirroring-Verbindung, Quelltabellen und Namen der Fabric-Items. Kopieren nach `config.json`. |
| `mirroring/` | Definition der Mirrored Database (`mirroring.template.json`) und README mit **Einschränkungen**. |
| `sql-endpoint/pms_analytics.sql` | Views im SQL Analytics Endpoint der Mirrored DB (T-SQL, `CREATE OR ALTER`). Deployment: `scripts/deploy_sql_views.py`. |
| `sql-endpoint/pms_ontology.sql` | Views `pms_ontology.*` mit den Tabellen- und Spaltennamen, die die Ontologie erwartet (`dim_*`, `fact_*`), direkt auf `pms.*`; Eval-Daten ausgeschlossen. Wird mit denselben Skripten deployt. |
| `semantic-model/PmsAnalytics.SemanticModel/` | Semantic Model (TMDL) auf den Views; alle Measures liegen bei ihren Tabellen in `definition/tables/`. |
| `ontology/PmsOntology.Ontology/` | Fabric-IQ-Ontologie (TMDL): `entities/`, `entityRelationships.tmdl`, `rules/`, gebundene Views `pms_ontology.*` (Platzhalter `{{MIRROR_SQL_ENDPOINT}}`). Schritt 9 ergänzt zur Laufzeit in jeder Partition die sechs Quell-Annotationen `ONT_*` (Workspace, Mirrored-DB-Item, Pin-Zeit), wie das Portal sie schreibt. Ohne sie lehnt der Data Agent die Ontologie als Quelle ab (Livetest 23.11.2026). Das Repo-TMDL bleibt ohne sie. Die Pin-Zeit der Live-Definition bleibt erhalten, und der Vergleich ignoriert die Notation des Dienstes (Reihenfolge, CRLF, Standardwerte). Ein unveränderter Lauf schreibt deshalb nichts. Im Data Agent legt das Portal die Ontologiequelle als `Files/Config/<stage>/ontologies/<Name>/ontology.json` ab. Ein Agent nimmt nur eine Ontologie auf. |
| `data-agent/` | Data Agent: Anweisungen (`instructions.md`), Quelle `PmsAnalytics` (`datasource.analytics-model.json`), Quelle Mirrored DB mit den Views `pms_ontology.*` (`datasource.ontology-views.json`, Beispielabfragen in `fewshots.ontology-views.json`) und Beispielfragen je Quelle (`example-queries.md`). Die Auswahl der Views (`elements.ontology-views.json`) ist 1:1 der Elementbaum, den die Data-Agent-UI schreibt (per getDefinition gelesen, 23.11.2026): `Schemas` → Schema → `Views` → `mirrored_database.view` → Spalten. Ausgewählt sind genau die 13 Views `pms_ontology.*`. Die ältere Struktur aus einem Schema-Knoten auf oberster Ebene mit `.table`-Kindern zeigt die UI als verwaisten Knoten an; Schritt 10 entfernt sie. Eine in der UI getroffene Auswahl derselben Views bleibt beim erneuten Lauf erhalten. Ändern sich die gebundenen Views, die Auswahl in der UI treffen und die Datei aus der Definition neu übernehmen; Schritt 10 bricht sonst ab. Die Ontologiequelle `PmsOntology` wird im Portal hinzugefügt (Setup-Gate `ontology-context`). |
| `scripts/setup_fabric.py` | Idempotentes Setup über die Fabric REST API v1. |

## Voraussetzungen

1. Eine **Fabric-Kapazität** (F2 oder höher bzw. Trial) in derselben Region wie Azure SQL, Standard `swedencentral`. Der Data Agent
   und Copilot-Funktionen setzen eine bezahlte F-Kapazität voraus (F2+).
2. Diese Tenant-Einstellungen sind aktiviert (Admin-Portal; Namen laut
   [Index](https://learn.microsoft.com/fabric/admin/tenant-settings-index), Änderungen wirken nach bis zu einer Stunde):
   - Mirroring: *Service principals can call Fabric public APIs* (in der Mirroring-Anleitung noch unter dem alten Namen
     *Service principals can use Fabric APIs*) und *Users can access data stored in OneLake with apps external to Fabric*.
   - Ontologie: *Users can create Fabric items* und *Users can create Ontology (preview) items*.
   - Data Agent: *Users can use Copilot and other features powered by Azure OpenAI* und *Capacities can be designated as
     Fabric Copilot capacities*.
   - Legt ein Service Principal den Workspace an, zusätzlich *Service principals can create workspaces, connections, and
     deployment pipelines*.

   Stand 23.11.2026 (Fabric-Admin-API): Für die ganze Organisation aktiv sind die Einstellungen `FabricGAWorkloads`
   (Fabric-Items), `OntologyPreview` (Ontologie), `EnableAOAI` (Copilot/Azure OpenAI), `CopilotCapacitySetupPermissionSwitch`
   (Copilot-Kapazitäten) und `OneLakeForThirdParty` (OneLake-Zugriff externer Apps). Der Ontologie-Schalter ist damit keine
   offene Abhängigkeit mehr. Schlagen die Setup-Schritte `ontology` oder `data-agent` (`failedStep`) mehr als eine Stunde
   nach der Aktivierung fehl, ist das ein Code- oder API-Fehler, kein Tenant-Problem. Für die
   Service-Principal-Einstellungen liegt kein Stand vor. *Copilot in Power BI/Fabric* (`CatalystTenantAdminSwitch`) ist
   aus; es steht nicht unter den
   [Voraussetzungen des Data Agents](https://learn.microsoft.com/fabric/data-science/data-agent-tenant-settings) und ist nur
   bei einem konkreten Fehler relevant.

   Quellen und Auswirkungen: `docs/Fabric_FoundryIQ_Zielarchitektur.md`, Abschnitt 8.
3. Die Azure-Infrastruktur ist provisioniert (`azd up`, siehe `infra/README.md`) und das Backend hat das Schema `pms` angelegt.
4. Für die **SQL-Mirroring-Voraussetzungen** siehe `mirroring/README.md`: System-assigned Managed Identity am SQL-Server
   (in Bicep aktiviert, Objekt-ID im azd-Output `AZURE_SQL_SERVER_PRINCIPAL_ID`), eine Fabric-Verbindung vom Typ
   *Azure SQL Database* (Workspace Identity oder Organisationskonto) und `CONTROL`-Recht für deren Prinzipal (vorbereitet
   in `infra/scripts/sql-grant.sql`). Die Identität des SQL-Servers braucht vor dem Start des Mirrorings **Read und Write**
   auf der Mirrored DB. Bei Anlage im Portal geschieht das automatisch, bei Anlage über die REST API nicht; deshalb hält das
   Setup am Gate `sql-mi-permission` an.
5. Lokal: Python 3.10+, `az login` mit einem Konto, das Workspace-Admin ist.

## Setup-Reihenfolge

```powershell
# 1. Konfiguration
Copy-Item fabric/config.sample.json fabric/config.json
azd env get-values      # AZURE_SQL_SERVER_FQDN … in config.json übernehmen

# 2. Kapazität F2 (werktags; Wochenend-Pause Fr 20:00 bis Mo 06:00 per Logic Apps) + Gateway-Subnetz
azd env set ENABLE_FABRIC_CAPACITY true; azd env set FABRIC_GATEWAY_SUBNET_PREFIX 10.40.6.0/27
azd env set FABRIC_CAPACITY_ADMIN_UPNS <upn>; azd env set ENABLE_FABRIC_SCHEDULE true; azd provision
#    ENABLE_FABRIC_SCHEDULE ist standardmäßig true (greift nur mit ENABLE_FABRIC_CAPACITY); false schaltet die Pause ab.
#    azd-Output AZURE_SQL_SERVER_PRINCIPAL_ID (Identität des SQL-Servers) → config.json: mirroring.sqlServerPrincipalId

# 3. Im Fabric-Portal: VNet Data Gateway auf dem Subnetz `fabric-gw`, dann Verbindung "Azure SQL Database"
#    über dieses Gateway (Settings → Manage connections and gateways) → connectionId in config.json

# 4. Setup: Workspace, Mirroring, Views, PmsAnalytics, PmsOntology, Data Agent
python -m venv .venv-fabric; .venv-fabric/Scripts/pip install -r fabric/scripts/requirements.txt
.venv-fabric/Scripts/python fabric/scripts/setup_fabric.py --config fabric/config.json
#    Exit 0 = vollständig, 1 = Fehler (failedStep, error, httpStatus, operationState), 3 = Gate: die Aktion aus "gate"
#    ausführen und erneut aufrufen (alle Schritte sind idempotent). Gates in der Reihenfolge, in der sie auftreten:
#    - sql-mi-permission: Mirrored DB → Manage permissions → SQL-Server-Identität mit Read und Write, dann erneut mit
#      --sql-mi-item-permission-confirmed; alternativ --grant-sql-mi-workspace-role (Workspace-Rolle Contributor).
#      Erst danach startet das Mirroring.
#    - workspace, start-mirroring, table-status, sql-endpoint: nicht fertig innerhalb --wait-seconds (Standard 900).
#    - ontology-context: Data Agent → Sources → Add sources → Add an ontology → PmsOntology, Quelle Mirrored DB
#      behalten, alle Tabellen von PmsAnalytics auswählen, Publish; dann an PmsOntology "Download ontology context"
#      und erneut mit --verify-ontology-context <Datei>. Das Gate prüft auch, dass in der veröffentlichten Quelle
#      keine verwaisten Schema-Knoten früherer Läufe mehr stehen (sonst erneut Publish).
#    Solange das Mirroring nicht läuft, rechnet das Backend auf Azure SQL (calc_source = sql_fallback).

# 5. Rechte gemäß Zielarchitektur Abschnitt 4 vergeben, dann die Befehle aus "activation", "analyticsActivation" und
#    "dataAgentActivation" nach ihrem jeweiligen Gate ausführen.
#    FABRIC_HEARTBEAT_SECONDS=300 ist der Pilotwert (Entscheidung 23.11.2026); die Gateway-Last wird danach gemessen.
azd env set FABRIC_WORKSPACE_ID <ws-id>; azd env set FABRIC_SQL_ENDPOINT <endpoint>; azd env set FABRIC_SQL_DATABASE mdb_pms_sql
azd env set FABRIC_HEARTBEAT_SECONDS 300
azd env set FABRIC_DATA_AGENT_ID <agent-id>
#    Für startMirroring nach der Wochenend-Pause: ID der Mirrored DB aus "env" der Setup-Ausgabe setzen und der Identität
#    id-pms-fabricops-<token> im Workspace die Rolle Contributor geben (Manage access).
azd env set FABRIC_MIRRORED_DATABASE_ID <mirrored-db-id>
#    Analytics erst, wenn ein SELECT mit der App-MI id-pms-apps-<token> am SQL-Endpoint nachgewiesen ist (Workspace-Rolle
#    Contributor, Zielarchitektur Abschnitt 4); ohne dieses Recht rechnet das Backend auf Azure SQL (sql_fallback).
azd env set FABRIC_ANALYTICS_ENABLED true
#    Data Agent erst nach einem erfolgreichen Test mit der App-Registrierung. Endpoint und Client-ID nur gemeinsam setzen,
#    sonst ruft das Backend den Data Agent mit der App-MI auf (Abschnitt 4). Ohne Endpoint bleibt im Pilot
#    FABRIC_DATA_AGENT_ENABLED aus; Trends und Kennzahlen kommen dann über die Views.
azd env set FABRIC_DATA_AGENT_ENDPOINT <URL des veröffentlichten Agents>
azd env set FABRIC_DATA_AGENT_CLIENT_ID <App-ID der App-Registrierung>
azd env set FABRIC_DATA_AGENT_ENABLED true
azd provision; azd deploy backend; python foundry/scripts/create_or_update_agents.py

# 6. Live-Konsistenzcheck Fabric vs. Azure SQL (Exit 0 = identisch, 1 = Abweichungen,
#    2 = nicht aussagekräftig, weil der Mirror hinterherhinkt oder sich die Daten während der Prüfung geändert haben);
#    nur werktags bei laufendem Mirroring (siehe "Betrieb: Wochenend-Pause und Wiederanlauf")
az containerapp exec -n <backend-app> -g <rg> --command "python -m app.jobs.fabric_consistency"
```

Das Backend bindet die PMS-Analytik als auditiertes Function Tool `query_pms_analytics` an den Korrelations- und den
Risikoagenten an (`FABRIC_DATA_AGENT_ENABLED`; Engine `data_agent` → `views` → `local`). Jede Abfrage steht im Ledger.
Der Verifier bekommt keinen Fabric-Zugriff. Ist das Flag aus, verwenden die Agenten die SQL-Berechnung des Backends.

> **Identität:** Das gehostete Foundry-Tool `fabric_dataagent` nutzt *Identity Passthrough (On-Behalf-Of)* und funktioniert
> nur mit Benutzertoken (interaktiv, `FABRIC_DATA_AGENT_OBO_ENABLED`). Pipeline-Läufe laufen ohne Benutzer und nutzen daher
> die App-Identität über das Backend. Rechte je Rolle: siehe `docs/Fabric_FoundryIQ_Zielarchitektur.md`, Abschnitt 4.

## Annahmen für das operative Schema (Abstimmung mit dem Backend)

Das Mirroring erwartet das SQL-Schema **`pms`** mit den Tabellen aus `config.sample.json → sourceTables`:
`actor, certificate, device_master, lot, lot_exposure, signal, case, case_signal, case_imdrf, imdrf_code,
agent_assessment, reportability_decision, review_decision, regulatory_report, submission, deadline, trend_signal,
pms_plan_indicator, audit_event, ai_correction, precedent, change_proposal, gold_case, mirror_heartbeat`. `ai_correction` ist der Feedback-Datensatz des Lernkreislaufs (siehe `docs/Lernkreislauf_Praezedenzfaelle.md`); `mirror_heartbeat` speist die Anzeige des Datenstands (siehe „Datenaktualität“). Spaltennamen sind in snake_case.

Die Views `pms_analytics.*` und `pms_ontology.*` lesen genau diese Spalten. Ändert sich das Schema, schlägt
`backend/tests/test_fabric_consistency.py` fehl, weil die Views dort gegen dieselben Tabellen laufen.

**Bedingungen für Mirroring**, die das Backend einhalten sollte:
- Jede Tabelle hat einen **Primärschlüssel** vom Typ `uniqueidentifier`, `bigint` oder `int`, aber **nicht** `datetime2(7)`.
- JSON wird als `nvarchar(max)` gespeichert, **nicht** als nativer Typ `json`. Die Typen `vector` und `xml` werden nicht gespiegelt.
- **Ledger-Tabellen** werden gespiegelt (aktueller Stand). Die **History-Tabellen und Ledger-Views werden nicht gespiegelt**
  und auch nicht exportiert: Die Ledger-Historie bleibt als Audit-Nachweis in Azure SQL (Ledger-Views,
  `sys.database_ledger_transactions`, Digests im WORM-Storage). Fabric ist eine Analysekopie und kein Audit-Speicher.

## KPI-Definitionen (Auszug)

Verbindlich ist die Backend-Berechnung (`backend/app/stats.py`, `services/trend.py`, `agents/tools.event_series`); Views und
DAX-Measures bilden sie nach.

| KPI | Definition |
|---|---|
| Zählbare Signale | Nicht Duplikat, keine Eval-Daten, Quelle `HOSPITAL`, `PATIENT` oder `EUDAMED`, Ereignisdatum gesetzt. |
| Rate je 1.000 Implantate | Zählbare Signale des Quartals ÷ im selben Quartal implantierte Einheiten (`lot_exposure.period_start` im Quartal, **nicht kumuliert**) × 1.000, auf 4 Nachkommastellen gerundet. |
| Baseline-Rate | Summe der Ereignisse der vorangegangenen `baseline_quarters` Quartale (Standard 8) ÷ deren summierte Implantate × 1.000. |
| Erwartete Ereignisse, O/E | Baseline-Rate × Implantate des aktuellen Quartals ÷ 1.000; O/E = beobachtet ÷ erwartet (3 Nachkommastellen). |
| Trend-Flag (Art. 88) | Je PMS-Plan-Indikator: `THRESHOLD` Rate (4 Nachkommastellen) > Schwelle; `POISSON` exakter einseitiger p-Wert (6 Nachkommastellen) < Schwelle (falls < 1, sonst `alpha`); `CUSUM` (k = 0,5, Reset bei 0): erste Überschreitung von h im aktuellen Quartal oder letzter Wert (4 Nachkommastellen) > h (Schwelle, Standard 4). Parameter aus `pms_plan_indicator`. Rundungspunkte wie `backend/app/stats.py`; einzige Restabweichung: exakte binäre Gleichstände rundet Python zur geraden Ziffer, T-SQL/DAX vom Nullpunkt weg (siehe Kopf von `sql-endpoint/pms_analytics.sql`). |
| AI Override Rate | Anteil der menschlichen Entscheidungen (medizinische Annahmen und RA-Meldeentscheidungen), in denen der Agenten-Vorschlag geändert wurde. |
| Fristen, Signal bis Entscheidung | Bleiben bewusst echtzeitnah auf Azure SQL (Backend-Dashboard, Deadline-Watch), damit sie nicht von Replikationsverzug oder Kapazitätsausfall abhängen. |

Die statistische Methode ist für den Piloten bewusst einfach gehalten. Validierte Verfahren (z. B. SPRT, Bayes-Ansätze
oder methodenspezifische Ansätze je PMS-Plan) sind für Phase 2 vorgesehen.

## Datenaktualität: Fabric nur bei nachweislich aktuellem Mirror (Prüfbefund B5)

Mirroring läuft kontinuierlich, aber nicht synchron. Ein erfolgreich gelesener Mirror kann daher älter sein als Azure SQL,
etwa bei Replikationsverzug, beim Reseed nach einer Schemaänderung oder bei einem Gateway-Ausfall. Deshalb verlässt sich
das Backend nicht auf `lastSyncDateTime`. Es prüft vor **jeder** Fabric-Abfrage (`fabric_analytics.call`), ob der Mirror
den committeten Stand von Azure SQL enthält:

| Prüfung (in dieser Reihenfolge) | Ergebnis | `fabric_fallback_reason` |
|---|---|---|
| Die eigene, noch offene Transaktion hat eine Watermark-Tabelle geändert, z. B. in der Pipeline: Signal angelegt, danach Statistik und Trendprüfung. | Azure SQL, ohne Fabric-Abfrage, weil der Mirror diese Zeilen noch nicht kennen kann. | `uncommitted_changes` |
| Der Circuit Breaker ist nach einem früheren Fabric-Fehler offen. | Azure SQL | `circuit_open` |
| Die Watermark in Azure SQL ist nicht lesbar. | Azure SQL; der Breaker bleibt geschlossen. | `freshness_unknown` |
| Fabric ist nicht erreichbar, die Watermark- oder Datenabfrage schlägt fehl. | Azure SQL; der Breaker öffnet. | `fabric_error` |
| Die Watermarks von Mirror und Azure SQL weichen ab. | Azure SQL, mit Liste der betroffenen Tabellen; der Breaker bleibt geschlossen. | `mirror_stale` |
| Die Watermarks sind identisch. | Fabric (`calc_source = fabric`) | – |

**Watermark:** Für jede der zehn Quelltabellen der Views `pms_analytics.*` (`fabric_analytics.WATERMARK_TABLES`) vergleicht
das Backend Zeilenzahl und Summe von `change_count` in Azure SQL mit `pms_analytics.v_replication_watermark` am Mirror. Das
Backend setzt `change_count` beim Einfügen auf 1 und erhöht ihn bei jeder Änderung, auch bei Massen-Updates über die
Session. Sind beide Werte gleich, enthält der Mirror genau den committeten Stand zum Prüfzeitpunkt. So werden auch reine
Änderungen ohne neue Zeilen erkannt, etwa eine nachträgliche Eval-Markierung, die Quartalsraten verschiebt (Eval 2, A4/A11).
`reportability_decision` und `review_decision` sind Append-only-Ledger-Tabellen; dort genügt die Zeilenzahl. Bewusst wird
keine `rowversion` verwendet, weil Mirroring den Typ `timestamp` nicht repliziert.

**Wo der Datenstand sichtbar ist**
- Backend: `calc_source`, `fabric_fallback_reason` und bei Fehlern `fabric_error` stehen im Trendergebnis (bei einer
  Trendverletzung in `trend_signal.details`) und im Statistik-Snapshot der Agenten. `/api/dashboard/kpis` liefert sie unter
  `calcSource.aggregatesFallbackReason`. Fristen und Echtzeitkennzahlen (Signal bis Entscheidung) bleiben immer auf Azure SQL.
- Power BI und Data Agent: Die View `v_data_freshness` speist die Measures `Data As Of` (letzter replizierter
  Heartbeat), `Data Freshness` (`current`, `delayed` oder `unverified`) und `Last Change Replicated`. Ist der Stand nicht
  `current`, muss der Data Agent ihn in der Antwort nennen (`data-agent/instructions.md`).
- Live-Konsistenzcheck (`python -m app.jobs.fabric_consistency`): Er vergleicht nur, wenn der Mirror zu Beginn aktuell ist
  und sich bis zum Ende nichts geändert hat. Sonst endet er mit Exit 2 und `freshness.state = stale` bzw.
  `changed_during_check`; das bedeutet „später wiederholen“ und ist nie ein Konsistenznachweis.

**Heartbeat (im Code standardmäßig aus, im Pilot 300 s):** Mit `FABRIC_HEARTBEAT_SECONDS` > 0 schreibt das Backend in
diesem Takt die einzige Zeile von `pms.mirror_heartbeat`. Die Toleranz ist Takt plus `FABRIC_REPORT_STALE_SECONDS`
(Standard 300 s). Ohne Heartbeat zeigt `Data Freshness` den Wert `unverified`: Das Alter der letzten fachlichen Änderung
allein beweist an ruhigen Tagen keine Aktualität. Für den Pilot-Deploy am 24.11.2026 ist der Takt auf 300 s festgelegt
(Entscheidung 23.11.2026). Jeder Schlag ist eine Änderung, die das VNet Data Gateway replizieren muss. Solange das
Backend läuft, schreibt es ihn auch während der Wochenend-Pause in Azure SQL (bei 300 s rund 700 Einzeilen-Updates je
Wochenende; das Transaktionslog wächst dadurch nur geringfügig). Das Gateway verbraucht 4 CU je Gateway-Mitglied, solange es läuft
([Learn](https://learn.microsoft.com/data-integration/vnet/data-gateway-business-model)); seine tatsächliche Laufzeit im
Mirroring-Pfad ist noch nicht gemessen. F2 ist die am 23.11.2026 festgelegte Pilotgröße, keine geprüfte Dimensionierung
und keine Budgetzusage. Die Last wird nach dem Setup gemessen und nicht vorsorglich hochskaliert (siehe „Betrieb:
Wochenend-Pause und Wiederanlauf“ und `docs/Fabric_FoundryIQ_Zielarchitektur.md`, Abschnitt 10).

**Offene Entscheidung – Aktualitäts-SLO:** Das Backend braucht kein SLO, weil es exakt vergleicht: Entweder ist der Mirror
aktuell, oder es rechnet auf Azure SQL. Für die Anzeige in Power BI und im Data Agent fehlen dagegen ein festgelegter
Heartbeat-Takt und eine Toleranz. Für den Pilot gelten Takt 300 s und Toleranz 300 s; ein fachlich beschlossenes SLO
ist das nicht.
Unter dauerhafter Schreiblast liegt der Mirror zudem oft kurz zurück; das Backend rechnet dann häufiger auf Azure SQL.
Das ist korrekt, verringert aber den Fabric-Anteil. Eine tolerierte Verzögerung für reine Anzeige-KPIs setzt ein
beschlossenes SLO voraus (Phase 2).

**Invarianten und Grenzen**
- In den Watermark-Tabellen gibt es keine Löschungen; nur dann wachsen Zeilenzahl und Änderungssumme monoton.
  Schreibzugriffe außerhalb des ORM (reines SQL) müssen `change_count` selbst erhöhen.
- Liest eine View eine weitere Tabelle, muss diese in die Watermark und in `sourceTables` aufgenommen werden
  (Test `test_watermark_spans_every_table_the_views_read`).
- Eine Schemaänderung wie `ADD COLUMN` löst beim Mirroring einen Reseed der Tabelle aus. Bis er abgeschlossen ist, meldet
  die Prüfung `mirror_stale`, und das Backend rechnet auf Azure SQL.
- `datetime2(7)` wird mit 6 Nachkommastellen gespiegelt. Für die Watermark ist das unerheblich, weil sie nur Anzahlen und
  Ganzzahlen vergleicht. Nur ein Primärschlüssel dieses Typs würde die Spiegelung einer Tabelle verhindern.
- `lastSyncDateTime` aus dem Tabellenstatus (`setup_fabric.py`) dient nur der Information bei Setup und Monitoring. Er
  sagt, wann zuletzt repliziert wurde, nicht, ob der Mirror den aktuellen Stand hat.
- Kosten der Prüfung: Jeder Fabric-Aufruf führt zwei kleine Aggregatabfragen über die zehn Tabellen aus, eine auf Azure SQL
  und eine am Mirror. Bei Pilotvolumen ist das vernachlässigbar. Es gibt keinen Cache, damit keine veraltete Prüfung
  wiederverwendet wird.
- Befund aus der Umsetzung: Vor B5 hätten Statistik und Trendprüfung der Pipeline mit aktivem Fabric-Flag den Mirror ohne
  das auslösende Signal gelesen, das noch in der offenen Transaktion lag. Eine Trendverletzung hätte so übersehen werden
  können. Jetzt rechnen diese Schritte mit `uncommitted_changes` auf Azure SQL.

## Betrieb: Wochenend-Pause und Wiederanlauf

Der Pilot läuft nur an Werktagen. Zwei Logic Apps aus `infra/modules/fabric-schedule.bicep` (Identität
`id-pms-fabricops-<token>`) pausieren die Kapazität Fr 20:00 und setzen sie Mo–Fr 06:00 fort, falls pausiert (Europe/Berlin; werktäglich, weil eine
Umgebungsautomation außerhalb dieses Repos die Kapazität auch nachts pausieren kann). Infrastruktur
und Schalter: `infra/README.md`, Abschnitt „Fabric“.

- **Während der Pause:** Das Mirroring ist gestoppt. Mirrored DB, Power BI und Data Agent sind nicht erreichbar
  ([Pause/Resume](https://learn.microsoft.com/fabric/enterprise/pause-resume),
  [Troubleshooting](https://learn.microsoft.com/fabric/mirroring/troubleshooting#changes-to-fabric-capacity)). Das Backend
  rechnet auf Azure SQL (`calc_source = sql_fallback`, Grund `fabric_error`; danach ist der Circuit Breaker 60 s offen,
  Grund `circuit_open`). Fallbearbeitung, Fristen, Alerts und Audit laufen immer auf Azure SQL und hängen nie von Fabric ab.
- **Wiederanlauf (Mo–Fr 06:00):** Nach dem Resume steht die Mirrored DB auf `Paused` und repliziert nichts, bis die
  Replikation fortgesetzt wird ([Monitoring](https://learn.microsoft.com/fabric/mirroring/monitor)). Die Logic App
  wartet, bis die Kapazität `Active` ist, fragt `getMirroringStatus` ab und ruft `startMirroring` nur auf, wenn das
  Mirroring nicht `Running`/`Starting`/`Initializing` ist. Voraussetzung: `FABRIC_WORKSPACE_ID` und
  `FABRIC_MIRRORED_DATABASE_ID` sind gesetzt, und die Identität hat im Workspace die Rolle Contributor. Laut Learn setzt
  *Resume replication* dort fort, wo pausiert wurde; für `startMirroring` beschreibt Learn das nicht. Beobachtung beim
  ersten Wiederanlauf am 24.11.2026 nach rund 9 h Pause (geprüft mit den Reseed-Abfragen unten): Nach `startMirroring`
  setzte das Mirroring am Haltepunkt fort und las nicht alle Tabellen neu ein. Neu eingelesen wurde nur die Tabelle,
  deren Schema sich während der Pause geändert hatte (`pms.regulatory_report`, neue Spalten durch ein Deployment).
- **Prüfen:** Im Portal unter *Monitor replication* oder per REST `getMirroringStatus` (`Running`) und
  `getTablesMirroringStatus` ([REST API](https://learn.microsoft.com/fabric/mirroring/mirrored-database-rest-api)). Das
  Backend kehrt von selbst zu `calc_source = fabric` zurück, sobald die Watermarks übereinstimmen.
- **Fallback:** Steht das Mirroring weiter auf `Paused`, im Fabric-Portal an der Mirrored DB *Resume replication* wählen
  oder `POST https://api.fabric.microsoft.com/v1/workspaces/{workspaceId}/mirroredDatabases/{mirroredDatabaseId}/startMirroring`
  aufrufen. Danach wie oben prüfen. `setup_fabric.py` setzt ein pausiertes Mirroring nicht fort, es bricht mit einem
  Hinweis ab. Nicht *Stop replication* und danach *Start replication* wählen: Jedes Stoppen und Starten liest alle
  Tabellen neu ein ([FAQ](https://learn.microsoft.com/fabric/mirroring/azure-sql-database-mirroring-faq)).
- **Transaktionslog und Reseed:** Azure SQL kann das Transaktionslog erst kürzen, wenn die Änderungen repliziert sind.
  Während der Pause wächst das Log daher. Erreicht es die Maximalgröße, schlagen Schreibvorgänge fehl; davor schützt der
  automatische Reseed des Mirrorings, der das Log kürzt und das Mirroring mit einem neuen Initial-Snapshot neu aufsetzt.
  Nach einer langen Pause kann das Mirroring deshalb von vorn neu seeden, statt am Haltepunkt fortzusetzen
  ([Troubleshooting](https://learn.microsoft.com/fabric/mirroring/troubleshooting#changes-to-fabric-capacity),
  [Automatic reseed](https://learn.microsoft.com/fabric/mirroring/azure-sql-database-automatic-reseed)). Während des
  Reseeds ist die Mirrored DB lesbar, bekommt aber keine Änderungen; das Backend meldet `mirror_stale` und rechnet auf
  Azure SQL. Prüfung in Azure SQL
  ([Troubleshoot Azure SQL](https://learn.microsoft.com/fabric/mirroring/azure-sql-database-troubleshoot)):
  `SELECT name, log_reuse_wait_desc FROM sys.databases WHERE is_data_lake_replication_enabled = 1;` (`REPLICATION` =
  Mirroring hält das Log), `EXEC sys.sp_help_change_feed_settings;` (`reseed_state` 0 = normal, 1 oder 2 = Reseed läuft)
  und je Tabelle `EXEC sys.sp_help_change_feed_table @source_schema = N'pms', @source_name = N'<tabelle>';` (`state`
  4 = aktiv, 7 = Tabelle wird neu geseedet; `snapshot_start_time` zeigt den letzten Snapshot; ohne die beiden Parameter
  bricht die Prozedur mit Fehler 22770 ab).
- **Konsistenzcheck** (`app.jobs.fabric_consistency`) nur werktags bei laufendem Mirroring starten. Während der Pause
  bricht er mit einem Fehler ab (Exit-Code 1 wie bei einer Abweichung); das ist kein Konsistenzbefund.
- **F2-Last messen:** Nach dem Setup (Di 24.11.2026) die Auslastung mit der
  [Fabric Capacity Metrics App](https://learn.microsoft.com/fabric/enterprise/metrics-app) prüfen, u. a. die Operation
  *Virtual network data gateway uptime*, Mirroring und Abfragen. Nicht vorsorglich hochskalieren. Das Ergebnis wird hier
  nachgetragen; bis dahin gibt es keinen Messwert.

## Nachweis Ontologie-Kontext ohne Portal (MCP-Endpunkt)

`scripts/ontology_mcp_proof.py` ruft den Ontologie-MCP-Endpunkt von PmsOntology
(`/v1/mcp/dataPlane/workspaces/{ws}/items/{ontology}/ontologyEndpoint`) mit der angemeldeten Benutzeridentität auf
(`az login`). Der Lauf ist nur lesend: `initialize`, `tools/list`, `list_ontology_entities`, `list_ontology_rules` und
drei `ask_ontology`-Fachfragen (Fälle je Status, Berichte je Typ, Indikatoren je Produktfamilie). Jede Antwort wird
gegen PmsAnalytics (DAX `executeQueries`) und die Views `pms_ontology.*` am SQL-Endpunkt gegengeprüft.

```powershell
python fabric/scripts/ontology_mcp_proof.py --workspace-id <ws> --ontology-id <PmsOntology> `
  --model-id <PmsAnalytics> --sql-endpoint <host>.datawarehouse.fabric.microsoft.com --out proof.json
```

- Der MCP-Pfad nutzt nicht den materialisierten Graphen. Die Graph-Projektion ist optional und unterstützt nur
  Delta-Tabellen. Die View-Bindung von PmsOntology ist dafür nicht geeignet.
- Service Principals unterstützt der Ontologie-MCP nicht. Der Nachweis läuft deshalb immer mit Benutzeridentität.
- `kpi_open_cases` enthält nur offene Status. Die geschlossenen Fälle gleicht der SQL-Endpunkt ab.

## Einschränkungen und Phase 2

- Die Ontologie ist **Preview**; ihr Definitionsformat (TMDL) und ihre Ablage als Quelle im Data Agent (`ontology.json`)
  können sich ändern. Der Data Agent ist allgemein verfügbar (GA), Preview sind nur die Purview-Kontrollen für Data
  Agents (Microsoft Learn: [Data Agent](https://learn.microsoft.com/fabric/data-science/concept-data-agent), Stand
  11.05.2026; [Ontologie](https://learn.microsoft.com/fabric/iq/ontology/overview), Stand 16.10.2026; abgerufen
  24.11.2026).
- Die Prüfbefunde B1–B6 (Ontologie-Bindung, Data-Agent-Quellen, Mirroring-Berechtigung, Aktualität, Kennzahlsemantik,
  aktuelle Meldeentscheidung) und die Mapping-Lücken sind lokal behoben und durch Regressionstests abgesichert. Die
  Live-Nachweise stehen bis zur Aktivierung aus; lokale Tests sind kein Fabric-End-to-End-Nachweis. Stand je Befund:
  `docs/Fabric_FoundryIQ_Zielarchitektur.md`, Abschnitt 10.
- Das Semantic Model liest über den **SQL-Endpoint**; da die Tabellen auf Views zeigen, nutzt es dort DirectQuery-Fallback.
  Ob es mit der Identität des Aufrufers (SSO mit `GRANT` auf die Views am SQL-Endpoint) oder über eine Cloud-Verbindung
  mit fester Identität liest, ist noch zu entscheiden (Zielarchitektur, Abschnitte 4 und 10).
  In Phase 2 ist die Umstellung auf Direct Lake über OneLake mit fester Identität (Fixed Identity bzw. Workspace Identity)
  für materialisierte Tabellen vorgesehen.
- ERP/QMS-Anbindung (später, nur dokumentiert): Dataflow Gen2 bzw. Copy-Pipeline in Tabellen `ext_*` eines Fabric
  Warehouse `wh_pms_ext`, die die Views per datenbankübergreifender Abfrage einbeziehen.
- Phase 2: Data-Quality-Checks (Fabric Data Quality), Deployment Pipelines (Dev→Test→Prod), Git-Integration des
  Workspaces und Outbound-Access-Protection des Workspaces.
