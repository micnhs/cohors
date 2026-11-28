# Fabric data basis of the PMS prototype (Fabric IQ, ontology, semantic model, data agent)

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

This folder contains all Fabric artefacts and the setup script for the **analytical data basis** of the
post-market surveillance prototype (class III implants, markets EU/IE/GB/NI). The **operational** case handling including
the ledger runs in Azure SQL (`/backend`). Fabric receives the data via mirroring and computes from them
incidence rates, trends and KPIs for MTR, PSR and PSUR.

```
Azure SQL (pms.*, Ledger, Private Endpoint) ──Mirroring (continuous, VNet Data Gateway)──────▶ mdb_pms_sql (OneLake)
                                                                                                    │
                                    SQL Analytics Endpoint: views pms_analytics.* (cleansing, rates/1,000,
                                    baseline 8 quarters, Poisson, CUSUM with reset via window functions)
                                    and views pms_ontology.* (binding of the ontology PmsOntology, live)
                                                                                                    │
                     ┌──────────────────────────────────────────────┬──────────────────────────────┤
                     ▼                                              ▼                              ▼
       Backend (FABRIC_ANALYTICS_ENABLED:              PmsAnalytics (Semantic Model,      pms-data-agent
       trends Art. 88, rates, KPIs; SQL = fallback)    Direct Lake, DAX measures)  ◀────  (Fabric Data Agent)
                                                                    │                              │
                                                                Power BI           correlation and risk agents
                                                                                   (query_pms_analytics, audited)

Outage of mirroring or capacity, a readable mirror that has not yet caught up with Azure SQL, or a paused
capacity (in the pilot as a cost measure Fri 20:00 to Mon 06:00): the backend keeps computing on Azure SQL (calc_source =
sql_fallback, with a reason). If only mirroring is down, Power BI and Data Agent show, until it resumes, the last
mirrored state and show how current the data are (Data As Of, Data Freshness). While the capacity is paused they are not
reachable.
```

Mirroring is the **only data path** into Fabric; there is no separate ETL, export or batch pipeline. As a
cost measure of the pilot, the capacity (F2) runs by default **on working days from Mon 06:00 to Fri 20:00**
(Europe/Berlin). At the weekend it is paused, controlled
by an IaC schedule (two Logic Apps, `infra/modules/fabric-schedule.bicep`). After the resume, the Logic App continues
mirroring via `startMirroring`. Deadlines and alerts never depend on Fabric; they run on Azure SQL. Procedure and
check: [Operations: weekend pause and restart](#operations-weekend-pause-and-restart). Overall picture, switches,
rights per role, eval A/B and activation:
[`docs/pilot/fabric-add-on.md`](../docs/pilot/fabric-add-on.md).

**Phase.** This folder is the Fabric add-on (profile F) of the pilot as built: optional and off by default
(`ENABLE_FABRIC_CAPACITY=false`). Installation: [Deployment guide, profile F](../docs/pilot/installation/README.md#profile-f-fabric-add-on).
List prices of the F2 capacity, around the clock and with the pause:
[Cost model, section 8](../docs/pilot/installation/cost-model.md#8-fabric-f2-capacity). The
[production target architecture](../docs/production-architecture/README.md) keeps Azure SQL as the system of record and
uses Microsoft Fabric for analysis ([ADR-013](../docs/decisions/ADR-013-azure-sql-as-production-system-of-record.md)).

## What are the individual building blocks for?

| Building block | Role in the pilot | Assessment |
|---|---|---|
| **Mirroring Azure SQL** | Continuous replication of the operational tables `pms.*` into OneLake, without a separate ETL pipeline and without a batch schedule, through a VNet data gateway (no public access). Runs on working days; at the weekend it is idle while the capacity is paused. | **Standard**, only data path |
| **SQL views `pms_analytics`** (`sql-endpoint/pms_analytics.sql`) | Cleansing (markets, quarters, dedup, eval data excluded), rates per 1,000 implants, baseline over 8 quarters, Poisson, CUSUM and reporting KPIs. One calculation basis for backend, semantic model and data agent. | **Standard** |
| **Semantic model `PmsAnalytics`** | Model on the mirrored database with DAX measures (Poisson via `POISSON.DIST`, trend flag, threshold from the PMS plan, CUSUM, O/E ratio, reports, submissions, AI override rate) and `Consistency Deviations` as a self-check against the views. The same metric appears in Power BI, the PSUR draft and the agent answer and is versioned as TMDL in Git. The tables point to SQL views; for them, Direct Lake reads via DirectQuery fallback. | **Standard** |
| **Fabric IQ – ontology `PmsOntology`** | Semantic layer, bound **live** to the views `pms_ontology.*` of the mirrored database (no daily run), with the business entities from the concept, section 5 (Actor, Certificate, DeviceMaster, Lot, Signal, Case, ImdrfCode, RegulatoryReport, Submission, TrendSignal, PmsPlanIndicator), their relationships and domain rules (reporting deadlines, trend breach forces a case, denominator of the incidence rate). Agents query via business terms instead of table names, e.g. "Which lots belong to case X?". | useful (preview) |
| **Fabric data agent `pms-data-agent`** | Answers natural-language questions from three sources: `PmsAnalytics` for metrics (NL2DAX), the mirrored database with exactly the views `pms_ontology.*` for records (with data source instructions and example queries) and `PmsOntology` as a context source for business terms and relationships. It is used **by Foundry agents as a tool**; this way the agents do not access SQL directly. Background runs use an app registration without rights on `PmsOntology` and `pms_ontology.*` and therefore see only metrics ([Fabric add-on (profile F)](../docs/pilot/fabric-add-on.md#4-identities-and-fabric-rights-per-role), section 4). | recommended |
| **Foundry IQ** (in `/infra`, AI Search) | Knowledge bases for **unstructured** content: regulatory corpus (MDR/MEDDEV/MDCG/UK MDR), device knowledge (IFU, risk management file), literature and historical signals. Fabric IQ, by contrast, covers the **structured** facts. Both are combined in the Foundry agents. | necessary |

**Fabric IQ versus Foundry IQ:** Fabric IQ (ontology plus data agent) answers questions such as "how many, which
rate, which trend, which relationship" from curated tables. Foundry IQ (knowledge bases over AI Search) answers
"what does the regulation, the IFU or the literature say" with citations. Content Understanding (in `/infra`) extracts
from incoming documents the structured fields that then land in SQL and subsequently in Fabric.

## Contents

| Path | Content |
|---|---|
| `config.sample.json` | Configuration: capacity, workspace, mirroring connection, source tables and names of the Fabric items. Copy to `config.json`. |
| `mirroring/` | Definition of the mirrored database (`mirroring.template.json`) and README with **limitations**. |
| `sql-endpoint/pms_analytics.sql` | Views in the SQL analytics endpoint of the mirrored database (T-SQL, `CREATE OR ALTER`). Deployment: `scripts/deploy_sql_views.py`. |
| `sql-endpoint/pms_ontology.sql` | Views `pms_ontology.*` with the table and column names that the ontology expects (`dim_*`, `fact_*`), directly on `pms.*`; eval data excluded. Deployed with the same scripts. |
| `semantic-model/PmsAnalytics.SemanticModel/` | Semantic model (TMDL) on the views; all measures sit with their tables in `definition/tables/`. |
| `ontology/PmsOntology.Ontology/` | Fabric IQ ontology (TMDL): `entities/`, `entityRelationships.tmdl`, `rules/`, bound views `pms_ontology.*` (placeholder `{{MIRROR_SQL_ENDPOINT}}`). At runtime, step 9 adds to every partition the six source annotations `ONT_*` (workspace, mirrored database item, pin time), as the portal writes them. Without them, the data agent rejects the ontology as a source (live test 2026-11-23). The repo TMDL stays without them. The pin time of the live definition is preserved, and the comparison ignores the service's notation (order, CRLF, default values). An unchanged run therefore writes nothing. In the data agent, the portal stores the ontology source as `Files/Config/<stage>/ontologies/<Name>/ontology.json`. An agent takes only one ontology. |
| `data-agent/` | Data agent: instructions (`instructions.md`), source `PmsAnalytics` (`datasource.analytics-model.json`), source mirrored database with the views `pms_ontology.*` (`datasource.ontology-views.json`, example queries in `fewshots.ontology-views.json`) and example questions per source (`example-queries.md`). The selection of the views (`elements.ontology-views.json`) is 1:1 the element tree that the data agent UI writes (read via getDefinition, 2026-11-23): `Schemas` → schema → `Views` → `mirrored_database.view` → columns. Exactly the 13 views `pms_ontology.*` are selected. The UI shows the older structure of a top-level schema node with `.table` children as an orphaned node; step 10 removes it. A selection of the same views made in the UI is preserved on a rerun. If the bound views change, make the selection in the UI and take the file over again from the definition; otherwise step 10 aborts. The ontology source `PmsOntology` is added in the portal (setup gate `ontology-context`). |
| `scripts/setup_fabric.py` | Idempotent setup via the Fabric REST API v1. |

## Prerequisites

1. A **Fabric capacity** (F2 or higher, or trial) in the same region as Azure SQL, default `swedencentral`. The data agent
   and Copilot features require a paid F capacity (F2+).
2. These tenant settings are enabled (admin portal; names as in the
   [index](https://learn.microsoft.com/fabric/admin/tenant-settings-index), changes take effect after up to one hour):
   - Mirroring: *Service principals can call Fabric public APIs* (in the mirroring tutorial still under the old name
     *Service principals can use Fabric APIs*) and *Users can access data stored in OneLake with apps external to Fabric*.
   - Ontology: *Users can create Fabric items* and *Users can create Ontology (preview) items*.
   - Data agent: *Users can use Copilot and other features powered by Azure OpenAI* and *Capacities can be designated as
     Fabric Copilot capacities*.
   - If a service principal creates the workspace, additionally *Service principals can create workspaces, connections, and
     deployment pipelines*.

   As of 2026-11-23 (Fabric admin API), the following settings are enabled for the entire organisation: `FabricGAWorkloads`
   (Fabric items), `OntologyPreview` (ontology), `EnableAOAI` (Copilot/Azure OpenAI), `CopilotCapacitySetupPermissionSwitch`
   (Copilot capacities) and `OneLakeForThirdParty` (OneLake access by external apps). The ontology switch is therefore no
   longer an open dependency. If the setup steps `ontology` or `data-agent` (`failedStep`) fail more than one hour
   after the activation, that is a code or API error, not a tenant problem. For the
   service principal settings, no status is available. *Copilot in Power BI/Fabric* (`CatalystTenantAdminSwitch`) is
   off; it is not listed among the
   [prerequisites of the data agent](https://learn.microsoft.com/fabric/data-science/data-agent-tenant-settings) and is only
   relevant in case of a specific error.

   Sources and effects: `docs/pilot/fabric-add-on.md`, section 8.
3. The Azure infrastructure is provisioned (`azd up`, see `infra/README.md`) and the backend has created the schema `pms`.
4. For the **SQL mirroring prerequisites** see `mirroring/README.md`: system-assigned managed identity on the SQL server
   (enabled in Bicep, object ID in the azd output `AZURE_SQL_SERVER_PRINCIPAL_ID`), a Fabric connection of type
   *Azure SQL Database* (workspace identity or organisational account) and the `CONTROL` right for its principal (prepared
   in `infra/scripts/sql-grant.sql`). Before mirroring starts, the identity of the SQL server needs **Read and Write**
   on the mirrored database. When it is created in the portal, this happens automatically, when created via the REST API it does not; therefore the
   setup stops at the gate `sql-mi-permission`.
5. Locally: Python 3.10+, `az login` with an account that is workspace admin.

## Setup sequence

```powershell
# 1. Configuration
Copy-Item fabric/config.sample.json fabric/config.json
azd env get-values      # copy AZURE_SQL_SERVER_FQDN … into config.json

# 2. Capacity F2 (working days; weekend pause Fri 20:00 to Mon 06:00 via Logic Apps) + gateway subnet
azd env set ENABLE_FABRIC_CAPACITY true; azd env set FABRIC_GATEWAY_SUBNET_PREFIX 10.40.6.0/27
azd env set FABRIC_CAPACITY_ADMIN_UPNS <upn>; azd env set ENABLE_FABRIC_SCHEDULE true; azd provision
#    ENABLE_FABRIC_SCHEDULE is true by default (takes effect only with ENABLE_FABRIC_CAPACITY); false switches the pause off.
#    azd output AZURE_SQL_SERVER_PRINCIPAL_ID (identity of the SQL server) → config.json: mirroring.sqlServerPrincipalId

# 3. In the Fabric portal: VNet data gateway on the subnet `fabric-gw`, then connection "Azure SQL Database"
#    through this gateway (Settings → Manage connections and gateways) → connectionId in config.json

# 4. Setup: workspace, mirroring, views, PmsAnalytics, PmsOntology, Data Agent
python -m venv .venv-fabric; .venv-fabric/Scripts/pip install -r fabric/scripts/requirements.txt
.venv-fabric/Scripts/python fabric/scripts/setup_fabric.py --config fabric/config.json
#    Exit 0 = complete, 1 = error (failedStep, error, httpStatus, operationState), 3 = gate: carry out the action from "gate"
#    and call again (all steps are idempotent). Gates in the order in which they occur:
#    - sql-mi-permission: Mirrored DB → Manage permissions → SQL server identity with Read and Write, then again with
#      --sql-mi-item-permission-confirmed; alternatively --grant-sql-mi-workspace-role (workspace role Contributor).
#      Only then does mirroring start.
#    - workspace, start-mirroring, table-status, sql-endpoint: not finished within --wait-seconds (default 900).
#    - ontology-context: Data Agent → Sources → Add sources → Add an ontology → PmsOntology, keep the mirrored DB source,
#      select all tables of PmsAnalytics, Publish; then on PmsOntology "Download ontology context"
#      and again with --verify-ontology-context <file>. The gate also checks that the published source
#      no longer contains orphaned schema nodes of earlier runs (otherwise Publish again).
#    As long as mirroring is not running, the backend computes on Azure SQL (calc_source = sql_fallback).

# 5. Grant rights according to docs/pilot/fabric-add-on.md, section 4, then run the commands from "activation", "analyticsActivation" and
#    "dataAgentActivation", each after its gate.
#    FABRIC_HEARTBEAT_SECONDS=300 is the pilot value (decision 2026-11-23); the gateway load is measured afterwards.
azd env set FABRIC_WORKSPACE_ID <ws-id>; azd env set FABRIC_SQL_ENDPOINT <endpoint>; azd env set FABRIC_SQL_DATABASE mdb_pms_sql
azd env set FABRIC_HEARTBEAT_SECONDS 300
azd env set FABRIC_DATA_AGENT_ID <agent-id>
#    For startMirroring after the weekend pause: set the ID of the mirrored DB from "env" of the setup output and give the identity
#    id-pms-fabricops-<token> the role Contributor in the workspace (Manage access).
azd env set FABRIC_MIRRORED_DATABASE_ID <mirrored-db-id>
#    Analytics only once a SELECT with the app MI id-pms-apps-<token> on the SQL endpoint is proven (workspace role
#    Contributor, docs/pilot/fabric-add-on.md, section 4); without this right the backend computes on Azure SQL (sql_fallback).
azd env set FABRIC_ANALYTICS_ENABLED true
#    Data Agent only after a successful test with the app registration. Set endpoint and client ID only together,
#    otherwise the backend calls the Data Agent with the app MI (section 4). Without an endpoint, in the pilot
#    FABRIC_DATA_AGENT_ENABLED stays off; trends and metrics then come via the views.
azd env set FABRIC_DATA_AGENT_ENDPOINT <URL of the published agent>
azd env set FABRIC_DATA_AGENT_CLIENT_ID <app ID of the app registration>
azd env set FABRIC_DATA_AGENT_ENABLED true
azd provision; azd deploy backend; python foundry/scripts/create_or_update_agents.py

# 6. Live consistency check Fabric vs. Azure SQL (exit 0 = identical, 1 = differences,
#    2 = not conclusive, because the mirror lags behind or the data changed during the check);
#    only on working days while mirroring runs (see "Operations: weekend pause and restart")
az containerapp exec -n <backend-app> -g <rg> --command "python -m app.jobs.fabric_consistency"
```

The backend binds the PMS analytics as the audited function tool `query_pms_analytics` to the correlation agent and the
risk agent (`FABRIC_DATA_AGENT_ENABLED`; engine `data_agent` → `views` → `local`). Every query is recorded in the ledger.
The verifier gets no Fabric access. If the flag is off, the agents use the backend's SQL calculation.

> **Identity:** The hosted Foundry tool `fabric_dataagent` uses *Identity Passthrough (On-Behalf-Of)* and works
> only with user tokens (interactive, `FABRIC_DATA_AGENT_OBO_ENABLED`). Pipeline runs run without a user and therefore use
> the app identity via the backend. Rights per role: see `docs/pilot/fabric-add-on.md`, section 4.

## Assumptions for the operational schema (alignment with the backend)

Mirroring expects the SQL schema **`pms`** with the tables from `config.sample.json → sourceTables`:
`actor, certificate, device_master, lot, lot_exposure, signal, case, case_signal, case_imdrf, imdrf_code,
agent_assessment, reportability_decision, review_decision, regulatory_report, submission, deadline, trend_signal,
pms_plan_indicator, audit_event, ai_correction, precedent, change_proposal, gold_case, mirror_heartbeat`. `ai_correction` is the feedback record of the learning loop (see `docs/pilot/learning-loop.md`); `mirror_heartbeat` feeds the data-as-of display (see "Data freshness"). Column names are in snake_case.

The views `pms_analytics.*` and `pms_ontology.*` read exactly these columns. If the schema changes,
`backend/tests/test_fabric_consistency.py` fails, because the views there run against the same tables.

**Conditions for mirroring** that the backend should meet:
- Every table has a **primary key** of type `uniqueidentifier`, `bigint` or `int`, but **not** `datetime2(7)`.
- JSON is stored as `nvarchar(max)`, **not** as the native type `json`. The types `vector` and `xml` are not mirrored.
- **Ledger tables** are mirrored (current state). The **history tables and ledger views are not mirrored**
  and not exported either: the ledger history stays in Azure SQL as audit evidence (ledger views,
  `sys.database_ledger_transactions`, digests in WORM storage). Fabric is an analysis copy and not an audit store.

## KPI definitions (excerpt)

The backend calculation is binding (`backend/app/stats.py`, `services/trend.py`, `agents/tools.event_series`); views and
DAX measures replicate it.

| KPI | Definition |
|---|---|
| Countable signals | Not a duplicate, no eval data, source `HOSPITAL`, `PATIENT` or `EUDAMED`, event date set. |
| Rate per 1,000 implants | Countable signals of the quarter ÷ units implanted in the same quarter (`lot_exposure.period_start` in the quarter, **not cumulative**) × 1,000, rounded to 4 decimal places. |
| Baseline rate | Sum of the events of the preceding `baseline_quarters` quarters (default 8) ÷ their summed implants × 1,000. |
| Expected events, O/E | Baseline rate × implants of the current quarter ÷ 1,000; O/E = observed ÷ expected (3 decimal places). |
| Trend flag (Art. 88) | Per PMS plan indicator: `THRESHOLD` rate (4 decimal places) > threshold; `POISSON` exact one-sided p-value (6 decimal places) < threshold (if < 1, otherwise `alpha`); `CUSUM` (k = 0.5, reset at 0): first exceedance of h in the current quarter or last value (4 decimal places) > h (threshold, default 4). Parameters from `pms_plan_indicator`. Rounding at the same points as `backend/app/stats.py`; the only remaining deviation: Python rounds exact binary ties to the even digit, T-SQL/DAX away from zero (see the header of `sql-endpoint/pms_analytics.sql`). |
| AI Override Rate | Share of human decisions (medical acceptances and RA reporting decisions) in which the agent proposal was changed. |
| Deadlines, signal to decision | Deliberately stay near real time on Azure SQL (backend dashboard, Deadline Watch), so that they do not depend on replication lag or a capacity outage. |

The statistical method is deliberately kept simple for the pilot. Validated procedures (e.g. SPRT, Bayesian approaches
or method-specific approaches per PMS plan) are planned as follow-ups of the Fabric add-on (profile F).

## Data freshness: Fabric only with a provably current mirror (review finding B5)

Mirroring runs continuously, but not synchronously. A successfully read mirror can therefore be older than Azure SQL,
for example with replication lag, during the reseed after a schema change or during a gateway outage. Therefore
the backend does not rely on `lastSyncDateTime`. Before **every** Fabric query (`fabric_analytics.call`), it checks whether the mirror
contains the committed state of Azure SQL:

| Check (in this order) | Result | `fabric_fallback_reason` |
|---|---|---|
| Its own still-open transaction has changed a watermark table, e.g. in the pipeline: signal created, then statistics and trend check. | Azure SQL, without a Fabric query, because the mirror cannot know these rows yet. | `uncommitted_changes` |
| The circuit breaker is open after an earlier Fabric error. | Azure SQL | `circuit_open` |
| The watermark in Azure SQL is not readable. | Azure SQL; the breaker stays closed. | `freshness_unknown` |
| Fabric is not reachable, the watermark or data query fails. | Azure SQL; the breaker opens. | `fabric_error` |
| The watermarks of mirror and Azure SQL differ. | Azure SQL, with a list of the affected tables; the breaker stays closed. | `mirror_stale` |
| The watermarks are identical. | Fabric (`calc_source = fabric`) | – |

**Watermark:** For each of the ten source tables of the views `pms_analytics.*` (`fabric_analytics.WATERMARK_TABLES`), the
backend compares row count and sum of `change_count` in Azure SQL with `pms_analytics.v_replication_watermark` on the mirror. The
backend sets `change_count` to 1 on insert and increments it on every change, also for bulk updates via the
session. If both values are equal, the mirror contains exactly the committed state at the time of the check. This way, pure
changes without new rows are detected as well, such as a subsequent eval marking that shifts quarterly rates (Eval 2, A4/A11).
`reportability_decision` and `review_decision` are append-only ledger tables; there the row count suffices. Deliberately,
no `rowversion` is used, because mirroring does not replicate the type `timestamp`.

**Where the freshness of the data is visible**
- Backend: `calc_source`, `fabric_fallback_reason` and, on errors, `fabric_error` are in the trend result (for a
  trend breach in `trend_signal.details`) and in the statistics snapshot of the agents. `/api/dashboard/kpis` returns them under
  `calcSource.aggregatesFallbackReason`. Deadlines and real-time metrics (signal to decision) always stay on Azure SQL.
- Power BI and data agent: the view `v_data_freshness` feeds the measures `Data As Of` (last replicated
  heartbeat), `Data Freshness` (`current`, `delayed` or `unverified`) and `Last Change Replicated`. If the state is not
  `current`, the data agent must state it in the answer (`data-agent/instructions.md`).
- Live consistency check (`python -m app.jobs.fabric_consistency`): it compares only if the mirror is current at the start
  and nothing has changed by the end. Otherwise it ends with exit 2 and `freshness.state = stale` or
  `changed_during_check`; this means "repeat later" and is never proof of consistency.

**Heartbeat (off by default in the code, 300 s in the pilot):** With `FABRIC_HEARTBEAT_SECONDS` > 0, the backend writes at
this interval the only row of `pms.mirror_heartbeat`. The tolerance is the interval plus `FABRIC_REPORT_STALE_SECONDS`
(default 300 s). Without a heartbeat, `Data Freshness` shows the value `unverified`: the age of the last business change
alone proves no freshness on quiet days. For the pilot deployment on 2026-11-24, the interval is set to 300 s
(decision 2026-11-23). Every beat is a change that the VNet data gateway must replicate. As long as the
backend runs, it also writes it to Azure SQL during the weekend pause (at 300 s, around 700 single-row updates per
weekend; the transaction log grows only slightly as a result). The gateway consumes 4 CU per gateway member as long as it runs
([Learn](https://learn.microsoft.com/data-integration/vnet/data-gateway-business-model)); its actual run time in the
mirroring path has not been measured yet. F2 is the pilot size set on 2026-11-23, not a verified sizing
and not a budget commitment. The load is measured after the setup and not scaled up as a precaution (see "Operations:
weekend pause and restart" and `docs/pilot/fabric-add-on.md`, section 10).

**Open decision – freshness SLO:** The backend needs no SLO, because it compares exactly: either the mirror is
current, or it computes on Azure SQL. For the display in Power BI and in the data agent, by contrast, a defined
heartbeat interval and a tolerance are missing. For the pilot, interval 300 s and tolerance 300 s apply; that is not an SLO
approved by the business.
Under sustained write load, the mirror also often lags briefly; the backend then computes on Azure SQL more often.
That is correct, but reduces the Fabric share. A tolerated delay for pure display KPIs requires an
approved SLO (follow-up of the Fabric add-on).

**Invariants and limits**
- There are no deletions in the watermark tables; only then do row count and change sum grow monotonically.
  Writes outside the ORM (plain SQL) must increment `change_count` themselves.
- If a view reads another table, that table must be added to the watermark and to `sourceTables`
  (test `test_watermark_spans_every_table_the_views_read`).
- A schema change such as `ADD COLUMN` triggers a reseed of the table in mirroring. Until it is complete,
  the check reports `mirror_stale`, and the backend computes on Azure SQL.
- `datetime2(7)` is mirrored with 6 decimal places. For the watermark this is irrelevant, because it compares only counts and
  integers. Only a primary key of this type would prevent the mirroring of a table.
- `lastSyncDateTime` from the table status (`setup_fabric.py`) serves only as information during setup and monitoring. It
  says when replication last took place, not whether the mirror has the current state.
- Cost of the check: every Fabric call runs two small aggregate queries over the ten tables, one on Azure SQL
  and one on the mirror. At pilot volume this is negligible. There is no cache, so that no outdated check
  is reused.
- Finding from the implementation: before B5, statistics and trend check of the pipeline with the Fabric flag active would have read the mirror without
  the triggering signal, which was still in the open transaction. A trend breach could thus have been
  missed. Now these steps compute on Azure SQL with `uncommitted_changes`.

## Operations: weekend pause and restart

The pilot runs only on working days. Two Logic Apps from `infra/modules/fabric-schedule.bicep` (identity
`id-pms-fabricops-<token>`) pause the capacity Fri 20:00 and resume it Mon–Fri 06:00 if paused (Europe/Berlin; on every working day, because an
environment automation outside this repo can also pause the capacity at night). Infrastructure
and switches: `infra/README.md`, section "Fabric".

- **During the pause:** Mirroring is stopped. The mirrored database, Power BI and the data agent are unreachable
  ([Pause/Resume](https://learn.microsoft.com/fabric/enterprise/pause-resume),
  [Troubleshooting](https://learn.microsoft.com/fabric/mirroring/troubleshooting#changes-to-fabric-capacity)). The backend
  computes on Azure SQL (`calc_source = sql_fallback`, reason `fabric_error`; after that the circuit breaker is open for 60 s,
  reason `circuit_open`). Case handling, deadlines, alerts and audit always run on Azure SQL and never depend on Fabric.
- **Restart (Mon–Fri 06:00):** After the resume, the mirrored database is `Paused` and replicates nothing until
  replication is resumed ([Monitoring](https://learn.microsoft.com/fabric/mirroring/monitor)). The Logic App
  waits until the capacity is `Active`, queries `getMirroringStatus` and calls `startMirroring` only if
  mirroring is not `Running`/`Starting`/`Initializing`. Prerequisite: `FABRIC_WORKSPACE_ID` and
  `FABRIC_MIRRORED_DATABASE_ID` are set, and the identity has the role Contributor in the workspace. According to Learn,
  *Resume replication* continues where it was paused; Learn does not describe this for `startMirroring`. Observation at the
  first restart on 2026-11-24 after a pause of about 9 h (checked with the reseed queries below): after `startMirroring`,
  mirroring resumed at the stopping point and did not read all tables again. The only table read again was the one
  whose schema had changed during the pause (`pms.regulatory_report`, new columns from a deployment).
- **Check:** In the portal under *Monitor replication*, or via REST `getMirroringStatus` (`Running`) and
  `getTablesMirroringStatus` ([REST API](https://learn.microsoft.com/fabric/mirroring/mirrored-database-rest-api)). The
  backend returns to `calc_source = fabric` by itself as soon as the watermarks match.
- **Fallback:** If mirroring stays `Paused`, select *Resume replication* on the mirrored database in the Fabric portal
  or call `POST https://api.fabric.microsoft.com/v1/workspaces/{workspaceId}/mirroredDatabases/{mirroredDatabaseId}/startMirroring`.
  Then check as above. `setup_fabric.py` does not resume a paused mirroring; it stops with a
  message. Do not select *Stop replication* and then *Start replication*: every stop and start reads all
  tables again ([FAQ](https://learn.microsoft.com/fabric/mirroring/azure-sql-database-mirroring-faq)).
- **Transaction log and reseed:** Azure SQL can truncate the transaction log only after the changes are replicated.
  The log therefore grows during the pause. If it reaches its maximum size, writes fail; this is prevented by the
  automatic reseed of the mirroring, which truncates the log and sets the mirroring up again from a new initial snapshot.
  After a long pause, mirroring may therefore seed again from the start instead of resuming at the stopping point
  ([Troubleshooting](https://learn.microsoft.com/fabric/mirroring/troubleshooting#changes-to-fabric-capacity),
  [Automatic reseed](https://learn.microsoft.com/fabric/mirroring/azure-sql-database-automatic-reseed)). During the
  reseed, the mirrored database is readable but receives no changes; the backend reports `mirror_stale` and computes on
  Azure SQL. Check in Azure SQL
  ([Troubleshoot Azure SQL](https://learn.microsoft.com/fabric/mirroring/azure-sql-database-troubleshoot)):
  `SELECT name, log_reuse_wait_desc FROM sys.databases WHERE is_data_lake_replication_enabled = 1;` (`REPLICATION` =
  mirroring holds the log), `EXEC sys.sp_help_change_feed_settings;` (`reseed_state` 0 = normal, 1 or 2 = reseed running)
  and per table `EXEC sys.sp_help_change_feed_table @source_schema = N'pms', @source_name = N'<table>';` (`state`
  4 = active, 7 = table is being reseeded; `snapshot_start_time` shows the last snapshot; without the two parameters
  the procedure fails with error 22770).
- Start the **consistency check** (`app.jobs.fabric_consistency`) only on working days while mirroring runs. During the pause
  it stops with an error (exit code 1, as for a difference); that is not a consistency finding.
- **Measure the F2 load:** After the setup (Tue 2026-11-24), check the utilisation with the
  [Fabric Capacity Metrics App](https://learn.microsoft.com/fabric/enterprise/metrics-app), among others the operation
  *Virtual network data gateway uptime*, mirroring and queries. Do not scale up as a precaution. The result will be
  added here; until then there is no measured value.

## Proof of the ontology context without the portal (MCP endpoint)

`scripts/ontology_mcp_proof.py` calls the ontology MCP endpoint of PmsOntology
(`/v1/mcp/dataPlane/workspaces/{ws}/items/{ontology}/ontologyEndpoint`) with the signed-in user identity
(`az login`). The run is read-only: `initialize`, `tools/list`, `list_ontology_entities`, `list_ontology_rules` and
three `ask_ontology` domain questions (cases per status, reports per type, indicators per device family). Every answer is
cross-checked against PmsAnalytics (DAX `executeQueries`) and the views `pms_ontology.*` at the SQL endpoint.

```powershell
python fabric/scripts/ontology_mcp_proof.py --workspace-id <ws> --ontology-id <PmsOntology> `
  --model-id <PmsAnalytics> --sql-endpoint <host>.datawarehouse.fabric.microsoft.com --out proof.json
```

- The MCP path does not use the materialised graph. The graph projection is optional and supports only
  Delta tables. The view binding of PmsOntology is not suitable for it.
- The ontology MCP does not support service principals. The proof therefore always runs with a user identity.
- `kpi_open_cases` contains only open statuses. The SQL endpoint reconciles the closed cases.

## Limitations and follow-ups of the Fabric add-on

- The ontology is in **preview**; its definition format (TMDL) and its storage as a source in the data agent (`ontology.json`)
  may change. The data agent is generally available (GA); only the Purview controls for data
  agents are in preview (Microsoft Learn: [Data Agent](https://learn.microsoft.com/fabric/data-science/concept-data-agent), as of
  2026-05-11; [Ontology](https://learn.microsoft.com/fabric/iq/ontology/overview), as of 2026-10-16; retrieved
  2026-11-24).
- The review findings B1–B6 (ontology binding, data agent sources, mirroring permission, freshness, metric semantics,
  current reporting decision) and the mapping gaps are fixed locally and covered by regression tests. The
  live proofs are pending until activation; local tests are not a Fabric end-to-end proof. Status per finding:
  `docs/pilot/fabric-add-on.md`, section 10.
- The semantic model reads via the **SQL endpoint**; because the tables point to views, it uses DirectQuery fallback there.
  Whether it reads with the caller's identity (SSO with `GRANT` on the views at the SQL endpoint) or via a cloud connection
  with a fixed identity is still to be decided ([Fabric add-on (profile F)](../docs/pilot/fabric-add-on.md), sections 4 and 10).
  As a follow-up, the switch to Direct Lake over OneLake with a fixed identity (or the workspace identity)
  is planned for materialised tables.
- ERP/QMS connection (later, documented only): Dataflow Gen2 or a copy pipeline into tables `ext_*` of a Fabric
  Warehouse `wh_pms_ext`, which the views include through a cross-database query.
- Follow-ups: data quality checks (Fabric Data Quality), deployment pipelines (Dev→Test→Prod), Git integration of the
  workspace and outbound access protection of the workspace.
