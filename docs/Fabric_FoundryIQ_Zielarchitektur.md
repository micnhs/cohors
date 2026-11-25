# Zielarchitektur Fabric + Foundry IQ

Status: implementiert und lokal getestet, in Azure **noch nicht aktiviert** (nicht provisioniert, alle Schalter aus).
Die Aktivierung folgt Abschnitt 8 und setzt die dort genannten technischen Voraussetzungen voraus. Die Prüfbefunde
B1–B6 und die Mapping-Lücken aus dem Fabric-/Ontologie-Review sind lokal behoben und durch Regressionstests abgesichert.
Das ist **kein Fabric-End-to-End-Nachweis**, denn die Tests laufen gegen SQLite und die Definitionsdateien. Freigabereif
ist die Integration erst nach den Live-Nachweisen und Entscheidungen in Abschnitt 10. Bei aktiven Flags nutzt das System
die Ziel-Services tatsächlich; Azure SQL bleibt System of Record (Ledger) und Fallback.

```
Backend (System of Record, Workflow, Ledger)
 │ schreibt im Commit
 ▼
Azure SQL (pms.*, Ledger, Private Endpoint, kein Public Access)
 │ Mirroring, kontinuierlich werktags; Wochenend-Pause Fr 20:00–Mo 06:00 (VNet Data Gateway; SQL-Server-Identität mit Read + Write auf der Mirrored DB)
 ▼
Mirrored DB `mdb_pms_sql` (OneLake, Delta) mit SQL Analytics Endpoint
 ├─ Views `pms_analytics.*`: Bereinigung, Raten/1.000, Baseline 8 Q, Poisson, CUSUM, Watermark, Datenstand
 │   ├─▶ Backend (FABRIC_ANALYTICS_ENABLED; Trends Art. 88, Raten, KPIs): nur bei gleicher Watermark,
 │   │   sonst Azure SQL mit Grund (calc_source = sql_fallback, fabric_fallback_reason)
 │   └─▶ Semantic Model `PmsAnalytics` (Direct Lake, DAX, Data Freshness) ─┬─▶ Power BI
 │                                                                         └─▶ Data Agent, Quelle 1: Kennzahlen
 └─ Views `pms_ontology.*`: Datensätze, aktuelle Meldeentscheidung, ohne Eval-Daten und Freitext
     ├─▶ Data Agent, Quelle 2: Datensätze (Few-shot-Abfragen)
     └─▶ Ontologie `PmsOntology` (Fabric IQ, live gebunden) ──▶ Data Agent, Quelle 3: Kontext (im Portal angebunden)

Foundry-Agenten ─┬─ query_pms_analytics (FABRIC_DATA_AGENT_ENABLED; Korrelation, Risiko) ──▶ Data Agent `pms-data-agent`
                 │    App-Registrierung mit Rechten nur auf Quelle 1, also nur Aggregate (Abschnitt 4)
                 ├─ search_knowledge_base (FOUNDRY_IQ_TOOLS_ENABLED; kb-pms-regulatory/-product/Literatur)
                 └─ azure_ai_search `historical-signals` (nur Korrelation; Medizin nur bereinigt über
                      find_similar_signals, API-Vertrag Eval2 §6; nie Verifier)
                      ◀── Push aus dem Backend nach Commit (HISTORICAL_INDEX_LIVE_ENABLED) + Reconcile-Job
```

### Datenfluss: Erzeugung → Ledger → Fabric → Suche

| Schritt | Wo | Latenz | Zeitplan |
|---|---|---|---|
| 1. Erzeugung | Backend: Intake, Agenten, menschliche Entscheidungen | – | – |
| 2. Ledger | Azure SQL `pms.*` (Updatable/Append-only Ledger, Hash-Kette, Digests im WORM-Storage) | im Commit | – |
| 3. Fabric | Mirroring → OneLake (Delta) → Views `pms_analytics.*` (Kennzahlen) und `pms_ontology.*` (Ontologie) → Semantic Model `PmsAnalytics`, `PmsOntology`, Data Agent | Sekunden bis Minuten | keiner (kontinuierlich; im Pilot als Kostenmaßnahme am Wochenende mit der Kapazität pausiert) |
| 4. Suche | Backend pusht jedes geänderte Signal nach dem Commit in `historical-signals`; Job `caj-pms-hist-index-sync` gleicht alle 15 min per Content-Hash ab | Sekunden | Reconcile nur als Reparatur |
| 5. Nutzung | Agenten (Retrieval, Kennzahlen), Power BI, Reviewer-UI | – | – |

**Mirroring ist der einzige Datenweg, ohne Batch-Zeitplan.** Kennzahlen, Ontologie und Suchindex folgen Azure SQL live; es
gibt keinen täglichen Lauf und keine Batch- oder Export-Strecke. Einen Zeitplan hat Fabric nur im Pilot: Als
Kostenmaßnahme pausiert die Kapazität am Wochenende (Abschnitt 7); während der Pause rechnet das Backend auf Azure SQL.
Ein Produktivsystem braucht diese Pause nicht. Die Ledger-Historie wird nicht nach Fabric exportiert: Sie bleibt als
Audit-Nachweis in Azure SQL (Ledger-Views, `sp_verify_database_ledger`, Digests im WORM-Storage).

## 1. Schalter

| Variable (azd env) | Default | Wirkung |
|---|---|---|
| `FOUNDRY_IQ_TOOLS_ENABLED` | `false` | Function Tool `search_knowledge_base` für Medizin-, Verifier-, Risiko- und RA-Agenten, auditiert (siehe `foundry/README.md`). |
| `FOUNDRY_IQ_RETRIEVAL` | `auto` | `kb` → `index` → `local` |
| `FABRIC_ANALYTICS_ENABLED` | `false` | Trends nach Art. 88, Raten und KPI-Aggregate kommen aus den Fabric-Views, aber nur, wenn der Mirror nachweislich den committeten Stand von Azure SQL hat (Watermark, Abschnitt 3). Sonst und bei Ausfall (Circuit Breaker 60 s) rechnet das Backend auf Azure SQL; sichtbar als `calc_source` = `fabric` / `sql_fallback` mit `fabric_fallback_reason`. |
| `FABRIC_SQL_ENDPOINT`, `FABRIC_SQL_DATABASE` | leer | SQL Analytics Endpoint und Name der Mirrored DB (Ausgabe von `setup_fabric.py`). |
| `FABRIC_DATA_AGENT_ENABLED` | `false` | Function Tool `query_pms_analytics` für `correlation` und `risk_criticality`, auditiert. |
| `FABRIC_DATA_AGENT_RETRIEVAL` | `auto` | `data_agent` (wenn Endpoint gesetzt) → `views` (wenn Analytics aktiv) → `local` |
| `FABRIC_DATA_AGENT_ENDPOINT`, `FABRIC_DATA_AGENT_CLIENT_ID` | leer | Veröffentlichter Data Agent und App-Registrierung (Federated Credential auf der App-MI). In Azure nur gemeinsam setzen: Ohne Client-ID ruft das Backend den Data Agent mit der App-MI auf, die dafür nach Abschnitt 4 nicht vorgesehen ist. Lokal genügt die Identität von `az login`. |
| `FABRIC_DATA_AGENT_OBO_ENABLED` | `false` | Zusätzlich das gehostete Foundry-Tool `fabric_dataagent` mit Identity Passthrough, nur interaktiv (Playground). |
| `FABRIC_HEARTBEAT_SECONDS` | `0` (aus) | Takt, in dem das Backend `pms.mirror_heartbeat` schreibt. Speist `Data As Of` und `Data Freshness` in Power BI und Data Agent; ohne Heartbeat zeigt `Data Freshness` den Wert `unverified`. Das Backend braucht ihn nicht, weil es die Watermark exakt vergleicht. Pilot-Deploy: `300` (Entscheidung 23.11.2026); das Aktualitäts-SLO ist weiter offen (Abschnitt 10). |
| `FABRIC_REPORT_STALE_SECONDS` | `300` | Toleranz zusätzlich zum Heartbeat-Takt, ab der `Data Freshness` den Wert `delayed` zeigt. Platzhalter wie oben. |
| `ENABLE_FABRIC_CAPACITY` | `false` | Legt die Kapazität F2 an. Sie läuft werktags Mo 06:00 bis Fr 20:00 (Europe/Berlin) und ist am Wochenende pausiert (Abschnitt 7). |
| `ENABLE_FABRIC_SCHEDULE`, `FABRIC_MIRRORED_DATABASE_ID` | `true`, leer | Wochenend-Pause per Logic Apps (`infra/modules/fabric-schedule.bicep`), greift nur mit `ENABLE_FABRIC_CAPACITY`. Nach dem Resume ruft die Logic App `startMirroring` für die Mirrored DB auf, wenn `FABRIC_WORKSPACE_ID` und `FABRIC_MIRRORED_DATABASE_ID` gesetzt sind. |
| `HISTORICAL_INDEX_LIVE_ENABLED` | `false` | Suchindex `historical-signals` live aus Azure SQL (Push nach Commit + Reconcile-Job), siehe Abschnitt 9. |
| `HISTORICAL_INDEX_EMBED` | `true` | Vektoren (`contentVector`, text-embedding-3-large) für Live-Dokumente. |
| `FIND_SIMILAR_BACKEND` | `sql` | Kandidatenquelle von `find_similar`: `sql` oder `index` (SQL-Fallback). Die Bewertung bleibt im Backend. |
| `FABRIC_GATEWAY_SUBNET_PREFIX` | leer | z. B. `10.40.6.0/27`: Subnetz für das VNet Data Gateway (Delegation `Microsoft.PowerPlatform/vnetaccesslinks`). |

**Harte Regeln gehen vor.** Weder KB-Texte noch Fabric-Zahlen ändern Meldepflicht, MDR-Kategorie oder Fristen; diese
bestimmt weiterhin das Regelwerk. Fabric liefert nur die statistische Grundlage (Trend-Flag nach Art. 88), die das
Backend deterministisch auswertet. Das Risiko-LLM kann das Ergebnis nur verschärfen.

## 2. Eine Berechnungsgrundlage

- Bei `FABRIC_ANALYTICS_ENABLED=true` liefern die Views in `fabric/sql-endpoint/pms_analytics.sql` die Zahlen für
  Trendauswertung, die gemeinsame Agenten-Statistik (`stats_snapshot` → `shared_statistics`), Familienraten und
  KPI-Aggregate. Fristen und Alerts bleiben echtzeitnah auf Azure SQL (`calcSource.realtime = sql`). Das Function Tool
  `event_series` und die Ersatz-Quartalsserie im Grounding rechnen immer auf Azure SQL (Agentenisolation, Abschnitt 4).
- Dieselben Views speisen das Semantic Model `PmsAnalytics`, also Power BI und den Data Agent. Die DAX-Measures rechnen
  Poisson-p (`POISSON.DIST`), Trend-Flag und CUSUM nach; `Consistency Deviations` muss 0 sein. Auch die
  Reporting-KPIs (Berichte je Typ MIR/FSCA/MTR/PSR/PSUR, Submissions je Kanal und Ack-Zeit, Anteil meldepflichtiger
  Entscheidungen) liegen als Views `v_kpi_reports`, `v_kpi_submission_timing` und `v_kpi_reportability` im Modell.
- **Eine Kennzahlsemantik:** Inzidenzrate = zählbare Signale des Quartals je 1.000 im selben Quartal implantierte
  Einheiten (nicht kumuliert), in den Views, in der Ontologie-Regel `IncidentRateDenominator`, in den
  Data-Agent-Anweisungen und im Backend. Gerundet wird an denselben Stellen wie in `backend/app/stats.py` (Rate und
  CUSUM 4, p-Wert 6 Nachkommastellen).
- **Nachweis lokal** (`backend/tests/test_fabric_consistency.py`): Die View-Dateien laufen unverändert auf den
  Seed-Daten (SQLite-Dialekt-Shim) und liefern für alle Indikatoren (THRESHOLD, POISSON, CUSUM, auch mit erzwungenen
  Überschreitungen und an den Rundungsgrenzen der Schwellen), Serien, Familienraten sowie operative und Reporting-KPIs
  **identische** Zahlen wie der SQL/Python-Pfad. Dazu kommen ein statischer Abgleich des TMDL-Modells und der Ontologie
  mit den View-Spalten, die referentielle Integrität der Ontologie-Views, die aktuelle Meldeentscheidung und das
  Aktualitäts-Gate. Das sind Tests gegen SQLite, kein Nachweis gegen Fabric.
- **Nachweis live** (nach der Aktivierung, wenn das Mirroring aufgeholt hat):
  `az containerapp exec -n <backend> --command "python -m app.jobs.fabric_consistency"`. Exit-Code 0 bedeutet keine
  Abweichung, 1 mindestens eine Abweichung; der JSON-Bericht listet jede mit Pfad, Fabric- und SQL-Wert. Exit-Code 2
  heißt „nicht aussagekräftig, später wiederholen“: Der Mirror war nicht aktuell, oder die Daten änderten sich während
  der Prüfung.

## 3. Netzwerk: Mirroring ohne Public Access

Azure SQL bleibt ohne öffentlichen Zugang. Fabric erreicht die Datenbank über ein **VNet Data Gateway** in einem
delegierten Subnetz des Pilot-VNets, das den Private Endpoint auflöst (`privatelink.database.windows.net`).

| Option | Bewertung |
|---|---|
| **VNet Data Gateway** (gewählt) | Von Mirroring für Azure SQL unterstützt. Kein VM-Betrieb, läuft auf der Fabric-Kapazität (verbraucht dort 4 CU je Gateway-Mitglied, solange es läuft, siehe Abschnitt 7). |
| Managed Private Endpoint | Nicht benötigt: Er gilt für Spark-Workloads im Workspace, die der Pilot nicht nutzt, und ist für die Mirroring-Verbindung nicht nutzbar. |
| On-Premises Data Gateway auf VM | Funktioniert, aber zusätzliche VM inkl. Patching. Nur falls das VNet Gateway in der Region nicht verfügbar ist. |

Ledger: Die Haupttabellen der Updatable- und Append-only-Ledger werden gespiegelt, History-Tabellen und Ledger-Views nicht.
Für die Analyse reicht der aktuelle Stand. **Kein Export der Ledger-Historie nach Fabric:** Der Audit-Nachweis bleibt in
Azure SQL (Ledger-Views, `sp_verify_database_ledger`, Digests im WORM-Storage).

**Mirroring und SQL-Views, kein Spark:** Mirroring bringt die Tabellen kontinuierlich nach OneLake. Bereinigung und alle
Kennzahlen laufen als Views, weil die Logik mit Fensterfunktionen sauber abbildbar ist; CUSUM mit Reset läuft als
geschlossene Lindley-Form `S_t = C_t − min(0, min_{k≤t} C_k)` über kumulierte Summen ohne Rekursion. Damit entfällt
jede Zeitplanung, und die Zahlen sind so aktuell wie das Mirroring (Sekunden bis Minuten). Auch die Ontologie
`PmsOntology` hängt live an den gespiegelten Tabellen: `fabric/sql-endpoint/pms_ontology.sql` legt 13 Views
`pms_ontology.*` mit stabilen Spaltennamen an, ohne Eval-Daten und ohne Freitext. `fact_case.is_reportable` ist die
jeweils aktuelle Meldeentscheidung wie im Backend; die Historie zeigt `ever_reportable`. `setup_fabric.py` bindet die
Ontologie direkt an diese Views (Test `test_ontology_bound_live_to_mirror_views`).

**Ausfall oder Verzug des Mirrorings:** Es gibt keinen zweiten Datenweg nach Fabric. Vor jeder Fabric-Abfrage prüft das
Backend, ob der Mirror den committeten Stand von Azure SQL enthält: Zeilenzahl und Summe von `change_count` je
Quelltabelle in Azure SQL gegen `pms_analytics.v_replication_watermark` am Mirror. Nur bei gleicher Watermark gilt
`calc_source = fabric`. Sonst rechnet das Backend auf Azure SQL (`calc_source = sql_fallback`) und nennt den Grund in
`fabric_fallback_reason`: `uncommitted_changes`, `circuit_open`, `freshness_unknown`, `fabric_error` oder
`mirror_stale`. `lastSyncDateTime` aus dem Tabellenstatus dient nur der Information. Power BI und der Data Agent zeigen
bis zur Wiederaufnahme den zuletzt gespiegelten Stand und weisen ihn über `Data As Of` und `Data Freshness` aus (ohne
Heartbeat `unverified`). Bei pausierter Kapazität (Wochenende) sind Mirrored DB, Power BI und Data Agent nicht
erreichbar; das Backend rechnet dann mit `fabric_error` bzw. `circuit_open` auf Azure SQL (Abschnitt 7). Details:
`fabric/README.md`, Abschnitt „Datenaktualität“.

**Spätere ERP/QMS-Anbindung** (nur dokumentiert): Dataflow Gen2 für kleine Stammdaten-Quellen mit
Transformation (z. B. Implantatzahlen je Markt aus dem ERP als Nenner), eine Copy-Pipeline für große Batch-Extrakte
(QMS-Reklamationen, CAPA). Ziel sind Tabellen `ext_*` in einem Fabric Warehouse `wh_pms_ext` im selben Workspace, die
die Views per datenbankübergreifender Abfrage einbeziehen. Mirroring bleibt für Azure SQL.

## 4. Identitäten und Fabric-Rechte je Rolle

Empfehlung: je App-Rolle eine Entra-Gruppe (`sg-pms-<rolle>`), die im Fabric-Workspace bzw. auf Item-Ebene berechtigt wird.

| Prinzipal | Workspace-Rolle | Item-Rechte | Zweck |
|---|---|---|---|
| Setup-Prinzipal (`setup_fabric.py`) | Admin | – | Legt Workspace, Mirroring, Views, Semantic Model, Ontologie und Data Agent an; vergibt mit `--grant-sql-mi-workspace-role` die Workspace-Rolle der SQL-Server-Identität |
| SQL-Server-Identität (SAMI, azd-Output `AZURE_SQL_SERVER_PRINCIPAL_ID`) | – (oder Contributor per `--grant-sql-mi-workspace-role`) | Mirrored DB `mdb_pms_sql`: Read + Write, **vor** `startMirroring` | Schreibt die Änderungen nach OneLake. Beim Anlegen per API vergibt Fabric dieses Recht nicht automatisch. Das Contributor-Recht des SQL-Servers auf dem Mirror-Item nicht wieder entfernen. |
| Identität der Fabric-Verbindung | – | Azure SQL: `CONTROL` (enthält `ALTER ANY EXTERNAL MIRROR`, `infra/scripts/sql-grant.sql`) | Richtet das Mirroring an der Quelle ein |
| App-MI (Backend, Jobs) | Contributor | Mirrored DB / SQL Endpoint: Read + ReadData | `FABRIC_ANALYTICS_ENABLED`, Engine `views`, Watermark-Prüfung, Live-Konsistenzcheck |
| App-Registrierung (Federated Credential auf App-MI) | – | Data Agent: Read; `PmsAnalytics`: Read (ohne Build); Mirrored DB: Read ohne ReadData plus `SELECT` auf die 12 Modellobjekte; **kein** Recht auf `PmsOntology` und kein `SELECT` auf `pms_ontology.*` | Engine `data_agent` für Hintergrundläufe (kein Benutzertoken vorhanden); sieht nur Aggregate |
| MedicalReviewer | – | Data Agent: Read; `PmsAnalytics`: Read (Build nur für eigene Berichte); `PmsOntology`: Read; Mirrored DB: Read ohne ReadData plus `SELECT` auf die 12 Modellobjekte und das Schema `pms_ontology` | OBO-Playground, Power-BI-Trendbericht, Beziehungsfragen über die Ontologie; kein Zugriff auf die Rohtabellen `pms.*` |
| RAReviewer | – | wie MedicalReviewer | Trends, Meldungen, Submissions-KPIs |
| PRRC | Viewer | `PmsAnalytics`: Read + Build | Alle Berichte inkl. PSUR-Kennzahlen. Viewer liest über jeden SQL-Endpoint des Workspaces, also auch die pseudonymisierten Tabellen `pms.*`. Alternative: nur Item-Rechte wie RAReviewer (Entscheidung bei der Aktivierung). |
| Auditor | Viewer | Mirrored DB: Read + ReadData | Nachvollziehen der Berechnung; Audit-Nachweis selbst bleibt in SQL Ledger |
| Logic-App-Identität `id-pms-fabricops-<token>` (User-assigned MI, `infra/modules/fabric-schedule.bicep`) | Contributor (manuell unter *Manage access*) | – | Wochenend-Pause: pausiert die Kapazität Fr 20:00 und setzt sie Mo–Fr 06:00 fort, falls pausiert (Azure RBAC: Contributor nur auf der Kapazität), ruft danach `startMirroring` für `mdb_pms_sql` auf, falls das Mirroring nicht läuft |
| Admin | Admin + Kapazitäts-Admin | – | Betrieb, Gateway, Mirroring; außerhalb des Wochenend-Zeitplans einzige Rolle, die die Kapazität (nur manuell) pausieren oder fortsetzen darf |

**Zugriff über das Semantic Model (SSO):** `PmsAnalytics` fragt standardmäßig mit der Identität des Aufrufers ab (Direct
Lake on SQL mit Single Sign-on; weil die Tabellen auf Views zeigen, im DirectQuery-Fallback am SQL-Endpoint). Jeder
Konsument ohne ReadData braucht deshalb Read auf der Mirrored DB und `SELECT` auf die 12 Modellobjekte: die Views
`v_data_freshness`, `v_family_rate_quarter`, `v_indicator_cusum`, `v_indicator_series`, `v_trend_indicator_result`,
`v_kpi_ai_override`, `v_kpi_open_cases_by_status`, `v_kpi_reportability`, `v_kpi_reports`, `v_kpi_submission_timing`
und `v_kpi_submissions_by_ack` im Schema `pms_analytics` sowie die Tabelle `pms.pms_plan_indicator`. Nicht das ganze
Schema `pms_analytics` freigeben: Hilfsviews wie `v_signal_countable` zeigen einzelne Signale. Am SQL-Endpoint gibt es
kein `CREATE USER`; den Datenbankbenutzer legt Fabric beim ersten `GRANT` an
([Granulare Berechtigungen](https://learn.microsoft.com/fabric/data-warehouse/sql-granular-permissions)).

```sql
-- SQL Analytics Endpoint von mdb_pms_sql, als Workspace-Admin
GRANT SELECT ON OBJECT::pms_analytics.v_kpi_reports TO [sg-pms-medicalreviewer];
-- ... ebenso für die übrigen elf Modellobjekte und für [sg-pms-rareviewer] und [<App-Registrierung>]
GRANT SELECT ON SCHEMA::pms_ontology TO [sg-pms-medicalreviewer];
GRANT SELECT ON SCHEMA::pms_ontology TO [sg-pms-rareviewer];
-- Prüfung als Benutzer: SELECT * FROM sys.fn_my_permissions('pms_analytics.v_kpi_reports', 'OBJECT');
```

Live zu prüfen ist, ob `SELECT` auf die Views ohne Rechte auf die Basistabellen genügt (Ownership Chaining).
Alternative ohne Grants: eine Cloud-Verbindung mit fester Identität am Semantic Model. Dann lesen alle Leser des Modells
mit den Rechten dieser Identität, und der Zugriff wird nur noch über das Item-Recht auf `PmsAnalytics` gesteuert
(Entscheidung bei der Aktivierung).

**Grenze „nur Aggregate“ für Hintergrund-Agenten:** Die App-Registrierung hat weder ein Recht auf `PmsOntology` noch
`SELECT` auf `pms_ontology.*`. `fact_case` enthält Meldeentscheidung und Kategorie früherer Fälle; über diesen Weg könnten
Agenten sonst Präzedenzentscheidungen am QA- und Anti-Anchoring-Pfad vorbei lesen. Liefert eine Quelle keine Daten oder
einen Zugriffsfehler, sagt der Data Agent laut `fabric/data-agent/instructions.md`, dass sie für diesen Aufrufer nicht
verfügbar ist, und rekonstruiert keine Datensätze oder Entscheidungen aus Aggregaten. Live zu prüfen ist, dass eine
Hintergrundabfrage tatsächlich nur Kennzahlen liefert.

**OBO / Identity Passthrough:** Das gehostete Foundry-Tool `fabric_dataagent` fragt mit dem Token des angemeldeten
Benutzers ab. Die Agentenläufe der Pipeline laufen aber im Hintergrund ohne Benutzertoken. Deshalb ruft das Backend den
Data Agent selbst mit der App-Identität auf (`query_pms_analytics`) und schreibt jede Abfrage ins Ledger
(`AGENT_RUN.payload.fabric_retrieval`: Frage, Engine, Fallbacks, Dauer, Ergebnis, Zitate `[FABRIC:<id>]`). Die
Benutzerrechte bleiben damit für interaktive Nutzung maßgeblich, die Agenten sehen nur aggregierte Kennzahlen. Das
OBO-Tool gibt es nur zusätzlich (`FABRIC_DATA_AGENT_OBO_ENABLED`) und nicht, wenn das auditierte Tool aktiv ist.

**Verifier ohne Fabric, Historie und Statistik:** Trendserien und Familienraten verdichten frühere Fälle und würden den
blinden Zweitgutachter verankern. Er bekommt deshalb weder `query_pms_analytics` noch `fabric_dataagent`, kein
`event_series` und kein `find_similar_signals`; sein Input enthält keine Präzedenzfälle, ähnlichen Signale oder
Statistiken. Zugriff auf die Regulatory- und die Produkt-KB hat er (normatives Wissen, kein Fallwissen), siehe
`foundry/README.md`. Abgesichert ist das durch eine Allowlist je Agent (`AGENT_FUNCTION_TOOLS` in
`backend/app/agents/function_schemas.py`), die auf jeder Ebene greift:

- `run_agent` und der Eval-Gate-Trockenlauf übergeben nur die erlaubten Tools (`agent_boundary` in
  `backend/app/agents/tools.py`) und entfernen beim Verifier Historien-, Präzedenzfall- und Statistikschlüssel aus dem
  Kontext.
- Der Foundry-Provider bietet nur erlaubte Function Tools an, führt nicht erlaubte Tool-Aufrufe nicht aus und legt
  Statistik nur für Korrelation und Risiko ins Grounding.
- `create_or_update_agents.py` bricht ab, wenn eine YAML-Datei ein nicht erlaubtes Tool deklariert.

Bewusst erlaubte Statistik, nur für Korrelation und Risiko: `shared_statistics` aus `stats_snapshot` des Backends (bei
`FABRIC_ANALYTICS_ENABLED` aus den konsistenzgeprüften Views, Abschnitt 2, sonst Azure SQL), ersatzweise eine
Quartalsserie aus Azure SQL und `query_pms_analytics` (nur `FABRIC_TOOL_AGENTS` mit `FABRIC_DATA_AGENT_ENABLED`).
Tests: `backend/tests/test_agent_isolation.py`, `test_fabric_toolbox_astra_preretrieval_and_fallback`.

## 5. astra-Agenten (Chat Completions, keine Tools)

Wie bei Foundry IQ: Das Backend führt deterministische Vorab-Abfragen aus (Indikatoren der Familie/des IMDRF-Codes,
Quartalsserie) und gibt sie als `fabric_analytics` im Grounding mit. Modus `backend_preretrieval`, gleiches
Audit-Format, gleiche Zitat-IDs. Alternative pro Agent: Wechsel auf ein Tool-fähiges Modell über die Responses API.
Die Entscheidung trifft der A/B-Lauf.

## 6. Eval-A/B (beide Integrationen)

```powershell
$env:PMS_API_TOKEN = az account get-access-token --scope api://<api-app-id>/access_as_user --query accessToken -o tsv
# A: alle Flags aus (heutiger Stand)
python foundry/scripts/evals.py run --base-url https://<host>/api --label base   --out ab_base.json   --min-pass 0
# B1: FOUNDRY_IQ_TOOLS_ENABLED=true (+ create_or_update_agents.py)
python foundry/scripts/evals.py run --base-url https://<host>/api --label iq     --out ab_iq.json     --min-pass 0
# B2: zusätzlich FABRIC_ANALYTICS_ENABLED=true, FABRIC_DATA_AGENT_ENABLED=true (+ create_or_update_agents.py)
python foundry/scripts/evals.py run --base-url https://<host>/api --label fabric --out ab_fabric.json --min-pass 0
python foundry/scripts/evals.py compare ab_base.json ab_iq.json     --price-kb-query 0.001 --out ab_iq_cmp.json
python foundry/scripts/evals.py compare ab_iq.json   ab_fabric.json --out ab_fabric_cmp.json
```

| Kennzahl | Foundry IQ | Fabric |
|---|---|---|
| Entscheidungsgenauigkeit (Kategorie, Frist, Kanal) | ✓ | ✓ (muss gleich bleiben, da dieselben Zahlen) |
| Beleg-Recall (abgerufen / zitiert) | ✓ | – |
| Zitatpräzision | `citationPrecision` | `fabricCitationPrecision` |
| Abfragen, Engines, Fallbacks | `kbQueries` | `fabricQueries`, `fabricEngines`, `fabricFallbacks` |
| Latenz | p50/p95 Agent-Run, Falldauer | zusätzlich `fabricToolMsP50` |
| Kosten | Tokens + KB-Abfragen | Tokens; Kapazität ist Fixkosten (s. u.) |

Erwartung Fabric: identische Entscheidungen (gleiche Zahlen), höhere Latenz je Abfrage (SQL Endpoint bzw. Data Agent),
`fabricFallbacks = 0` bei aktiver Kapazität. Ein Lauf bei nicht erreichbarer Kapazität (Ausfall, Drosselung,
Wochenend-Pause) belegt den SQL-Fallback.

## 7. Kapazität, Kosten und Betrieb (werktags)

- **F2, swedencentral, Werktagsbetrieb** (Entscheidung vom 23.11.2026; ersetzt den früheren Dauerbetrieb).
  Die Kapazität läuft Mo 06:00 bis Fr 20:00 (Europe/Berlin) und ist am Wochenende pausiert. Zwei Logic Apps aus
  `infra/modules/fabric-schedule.bicep` pausieren sie Fr 20:00 und setzen sie fort (Resume-Trigger Mo–Fr 06:00,
  Zeitzone *W. Europe Standard Time*; idempotent, denn das Resume läuft nur, wenn die Kapazität pausiert ist, z. B. nach
  einer nächtlichen Pause durch die Umgebung). Die Resume-Logic-App wartet danach, bis die Kapazität *Active* ist, liest
  den Mirroring-Status und ruft `startMirroring` für die Mirrored DB nur auf, wenn das Mirroring nicht läuft (nur wenn
  `FABRIC_WORKSPACE_ID` und `FABRIC_MIRRORED_DATABASE_ID` gesetzt sind). Beide laufen unter der User-assigned MI `id-pms-fabricops-<token>` (Contributor auf der Kapazität, im
  Workspace Contributor). Der Zeitplan greift nur mit `ENABLE_FABRIC_CAPACITY=true` und `ENABLE_FABRIC_SCHEDULE=true`
  (Standard). Werktags ist kontinuierliches Mirroring der Regelbetrieb. Test
  `backend/tests/test_fabric_weekday_schedule.py` (ersetzt `test_fabric_capacity_always_on.py`): Nur
  `infra/modules/fabric-schedule.bicep`   pausiert die Kapazität; Suspend Fr 20:00, Resume Mo–Fr 06:00 nur
    bei *Paused*; `startMirroring` folgt erst auf den Zustand *Active* und nur, wenn das Mirroring nicht läuft; kein Container-Job und keine andere Identität hat
  Rechte auf der Kapazität.
- **Kapazitätskosten (Schätzung):** Listenpreis Pay-as-you-go laut Azure Retail Prices API, Stand 11/2026, ohne Steuern
  und Rabatte: 0,19 USD je CU-Stunde in swedencentral, also F2 ≈ **0,38 USD/h**. Werktags (110 h/Woche, rund
  478 h/Monat) sind das rund **182 USD/Monat**; durchgehend (730 h) wären es rund 277 USD/Monat. Die früher genannten
  0,36 USD/h bzw. 265 USD/Monat waren der Preis in eastus. Eine 1-Jahres-Reservierung läge bei etwa 165 USD/Monat und
  lohnt sich nur, wenn der Betrieb nach dem Pilot weiterläuft. Sie wird stündlich angerechnet; Stunden ohne laufende
  Kapazität, also die Wochenend-Pause, verfallen
  ([Reservierung](https://learn.microsoft.com/azure/cost-management-billing/reservations/fabric-capacity)). Die
  Replikation selbst kostet keine Compute-Leistung; Mirroring-Speicher ist bis 1 TB je CU frei (F2: 2 TB). Bei
  pausierter Kapazität wird er als OneLake-Speicher berechnet
  ([Kosten](https://learn.microsoft.com/fabric/mirroring/overview#cost-of-mirroring)). Abfragen verbrauchen CUs der
  Kapazität und sind im Festpreis enthalten.
- **Kapazitätsrisiko VNet Data Gateway:** F2 ist die am 23.11.2026 festgelegte Pilotgröße, keine geprüfte
  Dimensionierung und keine Budgetzusage. Laut Microsoft verbraucht das Gateway fest 4 CU je Gateway-Mitglied aus
  derselben Kapazität, solange es läuft
  ([Abrechnung](https://learn.microsoft.com/data-integration/vnet/data-gateway-business-model)). F2 hat 2 CU. Läuft das
  Gateway während der Betriebszeit durchgehend, reicht F2 nicht für Gateway plus Analytik (Drosselung). Die
  tatsächliche Gateway-Laufzeit im Mirroring-Pfad ist noch nicht gemessen; daraus wird keine andere SKU abgeleitet.
  Nach dem Setup (Di 24.11.2026) mit der [Capacity Metrics App](https://learn.microsoft.com/fabric/enterprise/metrics-app)
  messen (Operation *Virtual network data gateway uptime*) und nicht vorsorglich hochskalieren. Das Ergebnis wird hier
  nachgetragen.
- **Ausfall, Drosselung oder Pause:** Ist Fabric nicht erreichbar (Kapazitätsausfall, Drosselung, manuelle Admin-Pause,
  im Pilot auch die Wochenend-Pause Fr 20:00 bis Mo 06:00 als Kostenmaßnahme), liefert das Backend alle Indikatoren (Rate, Baseline,
  Poisson-p, CUSUM, Schwelle, Trend-Flag), die Agenten-Statistik
  (`stats_snapshot`, `event_series`) und die KPIs aus Azure SQL – dieselbe Berechnung, die der Konsistenztest gegen
  Fabric abgleicht. Nach dem ersten Fehler öffnet der Circuit Breaker (60 s), es folgen keine weiteren Fabric-Aufrufe,
  und die Werte tragen `calc_source = sql_fallback`. Danach ist die Quelle wieder `fabric`. Während einer Pause
  prüft nach jedem Ablauf des Breakers der nächste Aufruf Fabric erneut (Timeout `FABRIC_SQL_TIMEOUT`, Standard 15 s)
  und fällt wieder auf Azure SQL zurück. Sichtbar ist der Fallback in der API (`GET /api/dashboard/kpis`:
  `calcSource.aggregates = sql_fallback` mit `aggregatesFallbackReason`), in den Details der Trendsignale und im Log;
  das Frontend wertet `calcSource` noch nicht aus. Fristen, Alerts und Workflow-Übergänge rechnen immer auf Azure SQL
  und hängen nie von Fabric ab. Test:
  `test_capacity_outage_every_value_from_sql_fallback` (`backend/tests/test_fabric_consistency.py`). Der Suchindex hängt
  nicht an der Kapazität. Power BI und der Data Agent sind bei nicht verfügbarer Kapazität nicht nutzbar. Steht nur die
    Replikation still oder hängt sie nach, zeigen sie den zuletzt gespiegelten Stand, und das Backend rechnet mit
    `fabric_fallback_reason = mirror_stale` auf Azure SQL (Abschnitt 3).
- **Wiederanlauf (Resume-Trigger Mo–Fr 06:00):** Nach dem Resume steht die Mirrored DB auf *Paused* und repliziert
  nichts, bis die Replikation fortgesetzt wird. Das übernimmt die Resume-Logic-App per `startMirroring`, nur wenn
  `getMirroringStatus` nicht *Running* meldet. Fallback: im Portal *Resume
  replication* oder `POST .../workspaces/{workspaceId}/mirroredDatabases/{mirroredDatabaseId}/startMirroring`; danach
  den Replikationsstatus prüfen. `setup_fabric.py` setzt ein pausiertes Mirroring nicht fort, es bricht mit einem
  Hinweis ab. Nicht *Stop replication* und danach *Start replication* wählen: Jedes Stoppen und Starten liest alle
  Tabellen neu ein ([FAQ](https://learn.microsoft.com/fabric/mirroring/azure-sql-database-mirroring-faq)). Während der
  Pause kann Azure SQL das Transaktionslog für noch nicht replizierte Änderungen nicht kürzen, das Log wächst. Nach
  längerer Pause kann das Mirroring deshalb von vorn neu seeden, statt fortzusetzen
  ([Troubleshooting](https://learn.microsoft.com/fabric/mirroring/troubleshooting#changes-to-fabric-capacity)). Bis
  der Mirror aufgeholt hat, rechnet das Backend mit `mirror_stale` auf Azure SQL. Runbook: `fabric/README.md`,
  Abschnitt „Betrieb: Wochenend-Pause und Wiederanlauf“.
- **Zusätzliche manuelle Pause nur als Ausnahme** (z. B. nach Pilotende), durch einen Kapazitäts-Admin im Azure-Portal
  oder per `az resource invoke-action --action suspend --ids <FABRIC_CAPACITY_ID>` (bzw. `resume`). Das Mirroring
  stoppt dabei; nach einem manuellen Resume wie oben fortsetzen. Nach einer Drosselung läuft das Mirroring dagegen
  automatisch weiter.

## 8. Aktivierung (Reihenfolge)

Die technischen Voraussetzungen sind Teil der Schritte. `setup_fabric.py` hält an jedem Gate mit Exit-Code 3 an und
nennt die manuelle Aktion; danach das Skript erneut aufrufen, alle Schritte sind idempotent. Exit-Code 1 meldet einen
Fehler mit `failedStep`, `error`, `httpStatus` und `operationState`.

1. `azd env set ENABLE_FABRIC_CAPACITY true`, `FABRIC_GATEWAY_SUBNET_PREFIX 10.40.6.0/27`,
   `FABRIC_CAPACITY_ADMIN_UPNS <upn>` und `ENABLE_FABRIC_SCHEDULE true` (Standard), dann `azd provision` (Kapazität F2
   werktags mit Wochenend-Pause per Logic Apps, Gateway-Subnetz; siehe `infra/README.md`, Abschnitt „Fabric“). Den
   azd-Output `AZURE_SQL_SERVER_PRINCIPAL_ID` (Identität des SQL-Servers) in `fabric/config.json` unter
   `mirroring.sqlServerPrincipalId` eintragen.
2. Tenant-Einstellungen prüfen (Namen laut [Index](https://learn.microsoft.com/fabric/admin/tenant-settings-index)):
   - Mirroring ([Anleitung](https://learn.microsoft.com/fabric/mirroring/azure-sql-database-tutorial)): *Service
     principals can call Fabric public APIs* (dort noch unter dem alten Namen *Service principals can use Fabric APIs*)
     und *Users can access data stored in OneLake with apps external to Fabric*. Fehlt die zweite, erreichen die
     Tabellen nie den Status *Replicating*. Ist eine Einstellung für Service Principals auf Sicherheitsgruppen
     beschränkt, gilt sie nur für Mitglieder dieser Gruppen.
   - Ontologie ([Einstellungen](https://learn.microsoft.com/fabric/iq/ontology/overview-tenant-settings)): *Users can
     create Fabric items* und *Users can create Ontology (preview) items*.
   - Data Agent ([Einstellungen](https://learn.microsoft.com/fabric/data-science/data-agent-tenant-settings)): *Users
     can use Copilot and other features powered by Azure OpenAI* und *Capacities can be designated as Fabric Copilot
     capacities*. Die Einstellungen zur Verarbeitung und Speicherung außerhalb der Region der Kapazität braucht
     `swedencentral` als Region in der EU-Datengrenze nicht.
   - Legt ein Service Principal den Workspace an, zusätzlich *Service principals can create workspaces, connections,
     and deployment pipelines*.

   Stand 23.11.2026 (Fabric-Admin-API): Für die ganze Organisation aktiv sind `FabricGAWorkloads`, `OntologyPreview`,
   `EnableAOAI`, `CopilotCapacitySetupPermissionSwitch` und `OneLakeForThirdParty`. Die Ontologie-Einstellung ist damit
   keine offene Abhängigkeit mehr. Schlagen die Setup-Schritte `ontology` oder `data-agent` (`failedStep`) mehr als eine
   Stunde nach der Aktivierung fehl, ist das ein Code- oder API-Fehler. Für die Service-Principal-Einstellungen liegt kein Stand vor.
   *Copilot in Power BI/Fabric* (`CatalystTenantAdminSwitch`) ist aus; es ist keine Voraussetzung des Data Agents (siehe
   oben) und nur bei einem konkreten Fehler relevant.

   Im Fabric-Portal das VNet Data Gateway auf dem Subnetz und die Verbindung *Azure SQL Database*
   anlegen und die `connectionId` in `fabric/config.json` eintragen. Für die Identität dieser Verbindung einen
   SQL-Benutzer mit `CONTROL` anlegen (`infra/scripts/sql-grant.sql`).
3. `python fabric/scripts/setup_fabric.py --config fabric/config.json` mit einem Prinzipal, der im Workspace Admin ist.
   Gates in der Reihenfolge, in der sie auftreten:
   - `sql-mi-permission`: Im Portal an der Mirrored DB *Manage permissions* öffnen und die SQL-Server-Identität mit
     Read und Write hinzufügen, dann mit `--sql-mi-item-permission-confirmed` erneut aufrufen. Alternativ vergibt
     `--grant-sql-mi-workspace-role` die Workspace-Rolle Contributor. Erst danach startet das Mirroring.
   - `workspace`, `start-mirroring`, `table-status`, `sql-endpoint`: innerhalb von `--wait-seconds` (Standard 900)
     nicht fertig; später erneut aufrufen.
   - `ontology-context`: Im Data Agent *Sources → Add sources → Add an ontology → PmsOntology* wählen, die Quelle
     Mirrored DB behalten, alle Tabellen von `PmsAnalytics` auswählen und *Publish*. Dann an `PmsOntology`
     *Download ontology context* und mit `--verify-ontology-context <Datei>` erneut aufrufen. Der Agent lädt den
     Kontext alle 10 Minuten neu; *Refresh* erzwingt es.

   Bei Exit-Code 0 listet die Ausgabe `activation` die `azd env set`-Befehle (`FABRIC_WORKSPACE_ID`,
   `FABRIC_SQL_ENDPOINT`, `FABRIC_SQL_DATABASE`, `FABRIC_DATA_AGENT_ID`, `FABRIC_DATA_AGENT_ENDPOINT`). Die ID der
   Mirrored DB steht unter `env` (`FABRIC_MIRRORED_DATABASE_ID`); die Logic App braucht sie für `startMirroring` nach
   der Wochenend-Pause.
4. Rechte gemäß Abschnitt 4 vergeben: App-MI im Workspace, Gruppen je Rolle, App-Registrierung ohne Ontologie-Rechte,
   `id-pms-fabricops-<token>` als Contributor im Workspace.
   Bei SSO am Semantic Model die `GRANT`-Befehle am SQL-Endpoint ausführen, sonst die feste Identität einrichten.
   Vor dem Aktivieren nachweisen: ein `SELECT` mit der App-MI am SQL-Endpoint (Voraussetzung für
   `FABRIC_ANALYTICS_ENABLED`) und ein Testaufruf des Data Agents mit der App-Registrierung (Voraussetzung für
   `FABRIC_DATA_AGENT_ENDPOINT`).
5. Flags per `azd env set` setzen (siehe `activation`, dazu `FABRIC_MIRRORED_DATABASE_ID`; `FABRIC_DATA_AGENT_ENDPOINT`
   nur zusammen mit `FABRIC_DATA_AGENT_CLIENT_ID`, siehe Abschnitt 1), dann `azd provision`,
   `azd deploy backend` und
   `python foundry/scripts/create_or_update_agents.py`. `FABRIC_HEARTBEAT_SECONDS` steht im Pilot auf `300`
   (Entscheidung 23.11.2026); die Gateway-Last wird danach gemessen (Abschnitt 10). Für den Live-Suchindex:
   `azd env set HISTORICAL_INDEX_LIVE_ENABLED true`, `azd provision` (Env + Job), `python infra/scripts/setup_search.py`
   (neue Felder; der Index wird nur erweitert), dann einmalig
   `az containerapp job start -n caj-pms-hist-index-sync` für die Erstbefüllung.
6. Live-Konsistenzcheck (Abschnitt 2), nur werktags bei laufendem Mirroring: Exit-Code 0 = identisch, 1 = Abweichung
   (siehe Bericht) oder Abbruch, z. B. bei pausierter Kapazität, 2 = Mirror nicht aktuell, später wiederholen. Danach die
   Live-Nachweise aus Abschnitt 10 und Eval-A/B (Abschnitt 6).

## 9. Suchindex `historical-signals` live

Bisher war der Index ein statischer Seed (11 aggregierte Profile aus `samples/knowledge/build_knowledge.py`). Die gehosteten
`azure_ai_search`-Tools von Korrelation und Medizin sahen deshalb keine neuen Fälle. Mit
`HISTORICAL_INDEX_LIVE_ENABLED=true` folgt der Index Azure SQL laufend (`backend/app/services/historical_index.py`).

**Gewählt: Push aus dem Backend, kein AI-Search-Indexer.**

| Kriterium | Push aus dem Backend (gewählt) | Indexer auf SQL (Change Tracking, Shared Private Link) |
|---|---|---|
| Netzwerk | Kein neuer Pfad; die App-MI hat bereits *Search Index Data Contributor* | Shared Private Link von Search auf SQL (Freigabe am PE, Tier ≥ Basic, Zusatzkosten) |
| Aktualität | Sekunden nach dem Commit | Zeitplan, minimal 5 min |
| Pseudonymisierung, Ausschlüsse | Dieselbe PII-Redaktion und dieselben Regeln wie `find_similar` (ein Code-Pfad) | View plus Skillset; Regeln doppelt gepflegt |
| Ledger-Tabellen | Unabhängig von Change Tracking | Change Tracking auf Ledger-Tabellen ungeprüft |
| Robustheit | Best Effort nach Commit; Reconcile-Job repariert Drift per Content-Hash | Indexer-eigene High-Water-Mark |

Der Indexer bleibt die Alternative, falls künftig andere Systeme direkt in SQL schreiben.

**Ablauf:** Intake, Neubewertung (IMDRF/Schwere), Eval-Markierung und Duplikat-Verknüpfung merken die Signal-ID in der
Session vor; nach dem Commit wird gepusht (bei Rollback nichts). Ungeeignete Signale werden gelöscht, z. B. wenn ein
Signal nachträglich als Eval oder Duplikat markiert wird. Der Job `caj-pms-hist-index-sync` (`python -m
app.jobs.historical_index_sync [--dry-run]`, alle 15 min) gleicht über `contentHash` ab und repariert fehlgeschlagene
Pushes sowie Änderungen außerhalb der Hooks.

**Dokumentregeln** (Dokument-ID `sig-<signalId>`, `docType = SIGNAL`):

- Ausgeschlossen sind Eval-Daten (`is_eval_data`) und Duplikate (`duplicate_of_signal_id`), wie bei `find_similar`.
- Nur pseudonymisierte Felder: Titel und Narrativ laufen durch die PII-Redaktion. Kein Patientenpseudonym, kein Alter
  oder Geschlecht, keine Reviewer.
- **Keine Meldeentscheidung:** `reportable`, `reportType`, MDR-Kategorie und Status bleiben leer. Medizin- und
  Korrelationsagent lesen den Index direkt; eine Meldeentscheidung dort wäre ein Anker außerhalb des QA-freigegebenen
  Präzedenzpfads (Stufe 2, Anchoring-Guard). Entscheidungen erreichen Agenten weiterhin nur als freigegebene Präzedenzfälle.
- Der Verifier bekommt den Index weiterhin nicht (`FORBIDDEN_SOURCES`, kein Index-Tool und kein `find_similar_signals`
  in `foundry/agents/medical_verifier.yaml`; die Allowlist je Agent sperrt beides, siehe Abschnitt 4).
- **Seed-Profile bleiben** (`docType = PROFILE`, IDs `hist-NNN-…`); Push und Reconcile fassen sie nie an. Ihr Feld
  `reportable` ist ein aus der Schwere abgeleitetes Profil-Merkmal, keine Fallentscheidung.
- Vektoren: `contentVector` per text-embedding-3-large (Best Effort), damit `vector_semantic_hybrid` auch Live-Dokumente
  findet; ohne Vektor greifen Keyword- und Semantic-Suche.
- Neue Felder in `infra/search/pms-search.json`: `docType`, `signalId`, `lotId`, `historical`, `contentHash`.

**`find_similar` konsistent:** Der Index speichert genau die Merkmale, die `find_similar` bewertet (Charge, Familie,
IMDRF-Codes, Narrativ). Mit `FIND_SIMILAR_BACKEND=index` liefert der Index die Kandidaten über einen Filter, der jede
mögliche Fundstelle mit Score ≥ 0,4 enthält (Familie exakt; ohne Familie gleiche Charge oder gemeinsamer IMDRF-Code,
weil Text allein höchstens 0,25 bringt). Das Backend bewertet die Kandidaten danach mit derselben Formel aus SQL. Damit
sind Ranking und Scores identisch (Test `test_find_similar_index_backend_equals_sql`). Bei Indexfehlern greift der
SQL-Fallback (`search_backend` in der Korrelationsausgabe zeigt `ai_search`, `sql` oder `sql_fallback`).
**Empfehlung:** Default `sql` lassen, da es im Pilot-Volumen schneller und ohne Netzabhängigkeit ist. `index` ist die
Option für große Bestände.

Tests: `backend/tests/test_historical_index.py` (Push nach Intake ohne PII und ohne Meldeentscheidung, Eval/Duplikat
entfernen und wiederherstellen, Rollback, Reconcile mit Profilschutz und Idempotenz, Index = SQL, Filter).

## 10. Bekannte Grenzen

- Direct Lake kann Views nicht direkt lesen; die View-Tabellen des Modells laufen per DirectQuery-Fallback
  (`directLakeBehavior: automatic`), die gespiegelten Tabellen per Direct Lake. Für den Pilot-Umfang unkritisch.
- Die Tabellen der Ontologie `PmsOntology` (Modus Direct Lake) lesen die Views `pms_ontology.*` ebenfalls per
  DirectQuery-Fallback.
- Der Push ist Best Effort; zwischen einem fehlgeschlagenen Push und dem nächsten Reconcile (≤ 15 min) kann der Index
  hinterherhinken. Die Fallbearbeitung hängt davon nicht ab.
- Die Ontologie ist Preview. Der Data Agent ist allgemein verfügbar (GA); Preview sind nur die Purview-Kontrollen für
  Data Agents (Microsoft Learn: [Data Agent](https://learn.microsoft.com/fabric/data-science/concept-data-agent), Stand
  11.05.2026; [Ontologie](https://learn.microsoft.com/fabric/iq/ontology/overview), Stand 16.10.2026; abgerufen
  24.11.2026).
- Am Wochenende (Fr 20:00 bis Mo 06:00) ist die Kapazität pausiert: Power BI, Ontologie und Data Agent sind nicht
  verfügbar, das Backend rechnet auf Azure SQL. Nach dem Resume holt das Mirroring die Änderungen nach; bis dahin meldet
  das Backend `mirror_stale`.

### Prüfbefunde B1–B6 und Mapping-Lücken: Stand

Grundlage ist das Fabric-/Ontologie-Architekturreview. „Lokal behoben“ heißt: korrigiert und durch Regressionstests
gegen SQLite und die Definitionsdateien abgesichert. Das ist kein Nachweis gegen Fabric; die Live-Nachweise
folgen bei der Aktivierung (Abschnitt 8).

| Befund | Lokal behoben (Tests) | Live-Nachweis bei der Aktivierung | Entscheidung offen |
|---|---|---|---|
| **B1** Ontologie als Kontext des Data Agent | `setup_fabric.py` bindet als zweite Quelle die Mirrored DB mit genau den Views `pms_ontology.*` und Few-shot-Abfragen. Die View-Auswahl ist der Elementbaum, den die Data-Agent-UI schreibt (`data-agent/elements.ontology-views.json`); ein erneuter Lauf behält eine in der UI getroffene Auswahl derselben Views (`test_view_elements_are_the_ui_tree_with_exactly_the_bound_views`, `test_rerun_keeps_the_view_selection_made_in_the_ui`). Das Gate `ontology-context` prüft, dass der veröffentlichte Agent `PmsOntology` und beide Quellen führt und der heruntergeladene Ontologie-Kontext jede Entität, Beziehung und gebundene View nennt (`test_setup_gates_until_the_published_agent_has_the_ontology_as_context`, `test_ontology_context_matches_whole_names`, `test_fewshots_query_only_the_bound_ontology_views`). Gegen zwei bei Learn bekannte Probleme: Anweisung „Support group by in GQL“ für Aggregationen und eindeutige Beziehungsnamen (`test_ontology_definition_internally_consistent`). | Ontologie im Portal anbinden, Kontext-Datei prüfen, eine Beziehungsfrage stellen (z. B. „Welche Chargen gehören zu Fall X?“). Offen ist, ob eine an Mirrored-DB-Views gebundene Ontologie als Kontext wirkt und welche Rechte sie braucht: Learn nennt für Ontologie-Quellen nur Rechte auf gebundene Semantic Models, Lakehouses und KQL-Datenbanken. Mit über Semantic Models gebundenen Ontologien arbeitet der Data Agent laut Learn derzeit nicht; `PmsOntology` bindet direkt an den SQL-Endpoint. | – |
| **B2** REST-Part-Pfade der Ontologie | Teile item-relativ (`database.tmdl`, `model.tmdl`, `entities/…`), Readback nach jedem Schreiben. Fehler werden mit Schritt, HTTP-Status und Fehlertext gemeldet statt pauschal als Tenant-Einstellung (`test_ontology_layout_problems`, `test_fabric_errors_are_reported_as_they_are`). | Anlegen, Aktualisieren und `getDefinition` gegen den Tenant | – |
| **B3** Berechtigung der SQL-Server-Identität | Gate vor `startMirroring`: Read + Write auf der Mirrored DB oder Workspace-Rolle Contributor per Flag; `startMirroring` höchstens einmal je Lauf; Bicep-Output `AZURE_SQL_SERVER_PRINCIPAL_ID` (`test_sql_mi_decision`, `test_start_mirroring_is_sent_once`). | Berechtigung vergeben, Mirroring starten, alle Tabellen *Replicating* | Item-Recht (Portal) oder Workspace-Rolle |
| **B4** Kennzahl- und Rundungssemantik | Regel `IncidentRateDenominator` = Quartals-Exposure und zählbare Signale, wie `pms_analytics.sql`, Data-Agent-Anweisungen und Backend. Rundungspunkte wie `backend/app/stats.py` (Rate und CUSUM 4, p-Wert 6 Nachkommastellen) in Views und DAX (`test_incident_rate_rule_matches_binding_calculation`, `test_breach_rounding_semantic_identical_at_boundaries`). | SQL gegen DAX an den Schwellen auf echten Daten (Live-Konsistenzcheck) | – |
| **B5** Veraltete, aber lesbare Mirror-Daten | Watermark-Prüfung vor jeder Fabric-Abfrage mit Grund in `fabric_fallback_reason`, `Data Freshness` im Modell, Konsistenzcheck nur bei aktuellem Mirror (`test_stale_mirror_served_from_sql_until_caught_up`, `test_pending_writes_answered_from_azure_sql_without_probe`, `test_watermark_spans_every_table_the_views_read`, `test_live_consistency_job_inconclusive_unless_mirror_current`, `test_mirror_heartbeat_feeds_data_freshness_view`). | Replikation verzögern oder anhalten: Das Backend meldet `mirror_stale` und rechnet auf Azure SQL; Fabric-Anteil unter Werktagslast | Aktualitäts-SLO (Heartbeat-Takt, Toleranz) |
| **B6** Aktuelle Meldeentscheidung | `fact_case.is_reportable` ist die neueste Entscheidung (`decided_at`, dann `decision_id`) wie im Backend; die Historie steht in `ever_reportable` (`test_ontology_current_reportability_decision_matches_app`). | Entscheidung true → false an einem Beispielfall | – |
| Signal- und Indikatorattribute | `fact_signal` mit `is_duplicate`, `is_countable` und `duplicate_of_signal_id`; `dim_pms_plan_indicator` mit Code, Alpha, Baseline-Quartalen, normalisiertem IMDRF-Code und Markt sowie `serious_only` (`test_ontology_definition_internally_consistent`). | Ein Beispielfall durch alle Entitäten | – |
| Linktyp Fall–Signal | `fact_case_signal.link_type`: `PRIMARY`, `DUPLICATE` oder `CLUSTER` | wie oben | – |
| Eval-/Duplikatfilter, referentielle Integrität | Eval-Daten ausgeschlossen, Duplikatverweise nur auf sichtbare Signale, keine verwaisten Beziehungen. Fälle übernehmen `is_eval_data` vom Signal, auch wenn es erst in der Warteschlange markiert wurde; Links von Produktionsfällen auf Eval-Fälle werden ausgeblendet (`evalLinksHidden`) (`test_ontology_referential_integrity_with_eval_and_duplicates`, `test_case_created_after_its_queued_signal_was_marked_is_eval_data`, `test_links_to_a_later_marked_eval_case_are_hidden_for_production_cases`). | Integrität auf echten Daten. Die Bereinigung der Altfälle aus der Eval (00044–00048, Link 00069 → 00054) ist nicht beauftragt. | – |
| Widersprüchliche UDI und Charge | Konfliktpfad im Backend, nicht in der Ontologie: `UDI_LOT_MISMATCH` bzw. `DEVICE_MISMATCH` heben die Gerätezuordnung auf und lösen den Fail-safe `DEVICE_CONFLICT` (Agent `device_assignment`) zur menschlichen Klärung aus; Fristen laufen weiter (`backend/tests/test_device_conflict.py`). | Ein Konfliktfall end-to-end | – |
| Rechtegrenze Data Agent | App-Registrierung ohne Rechte auf `PmsOntology` und `pms_ontology.*`; Anweisung an den Data Agent, Datensätze nie aus Aggregaten zu rekonstruieren (Abschnitt 4) | Die Hintergrundabfrage der App-Registrierung liefert Kennzahlen und keine Datensätze; `GRANT` auf die Views wirkt per Ownership Chaining | SSO mit SQL-Grants oder feste Identität für `PmsAnalytics` |
| Kapazität VNet Data Gateway | Dokumentiert (Abschnitt 7); keine SKU abgeleitet | Gateway-Laufzeit und CU-Verbrauch nach dem Setup mit der Capacity Metrics App messen | Dimensionierung nach der Messung; F2 ist als Pilotgröße festgelegt (23.11.2026), eine größere SKU ist nicht freigegeben |

**Offene Entscheidungen** (bewusst nicht festgelegt):

- **Aktualitäts-SLO:** Heartbeat-Takt und Toleranz für `Data Freshness` in Power BI und Data Agent. Pilotwert seit
  23.11.2026: Takt 300 s, Toleranz 300 s (kein beschlossenes SLO). Jeder Heartbeat ist eine replizierte Änderung; ob er
  die Gateway-Laufzeit erhöht, wird nach dem Deploy gemessen. Das Backend braucht kein SLO, weil es
  exakt vergleicht. Eine tolerierte Verzögerung für reine Anzeige-KPIs gehört in Phase 2.
- **Gateway-Kapazität:** F2 ist die am 23.11.2026 festgelegte Pilotgröße, keine geprüfte Dimensionierung und keine
  Budgetzusage. F2 hat 2 CU, das VNet Data Gateway verbraucht 4 CU je Gateway-Mitglied, solange es läuft. Erst nach dem
  Setup mit der Capacity Metrics App messen, dann dimensionieren; nicht vorsorglich hochskalieren.
- **Lesezugriff auf `PmsAnalytics`:** SSO mit SQL-Grants am Endpoint oder Cloud-Verbindung mit fester Identität.
- **PRRC als Viewer:** sieht damit auch die gespiegelten Rohtabellen `pms.*`; alternativ nur Item-Rechte wie RAReviewer.
- **Berechtigung der SQL-Server-Identität:** Item-Recht Read + Write (Portal) oder Workspace-Rolle Contributor.
