# Fabric add-on (profile F): Fabric and Foundry IQ

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

Profile F is implemented and tested locally. It was provisioned in the pilot environment on 2026-11-23 and deployed
there on 2026-11-24. Manual checks on that deployment showed the analytics path in both directions: aggregates from
Fabric when the mirror is current, otherwise from Azure SQL
([test results, 5.2](../evaluation/test-results.md#52-analytics-path-on-the-deployed-pilot)). The Data Agent proof is
PENDING: a first test with the service principal returned 401, so the backend's Data Agent tool stays off
([test results, section 7](../evaluation/test-results.md#7-pending-and-open)). Activation follows section 8 and requires
the technical prerequisites listed there. The review findings B1–B6 and the mapping gaps from the Fabric/ontology
review are fixed locally and covered by regression tests. Neither is a **Fabric end-to-end proof**: the regression
tests run against SQLite and the definition files, and the checks on the deployed pilot covered the analytics path
once, with a small synthetic data set. The integration is ready for release only after the live proofs and decisions
in section 10. With the flags active, the system actually uses the target services; Azure SQL remains the system of
record (ledger) and fallback.

> [!NOTE]
> The [pilot target architecture](../pilot-target/README.md), the next planned step and a concept that is not implemented, changes the target on this page: one computation in Gold metric tables with a data-state stamp replaces the Art. 88 views and the watermark fallback, the Data Agent leaves the case path (`query_pms_analytics` and the hosted `fabric_dataagent` entries go), and agents use no hosted index tools.

```
Backend (System of Record, Workflow, Ledger)
 │ writes in the commit
 ▼
Azure SQL (pms.*, Ledger, Private Endpoint, no public access)
 │ Mirroring, continuous on working days; weekend pause Fri 20:00–Mon 06:00 (VNet Data Gateway; SQL server identity with Read + Write on the Mirrored DB)
 ▼
Mirrored DB `mdb_pms_sql` (OneLake, Delta) with SQL Analytics Endpoint
 ├─ Views `pms_analytics.*`: cleansing, rates/1,000, baseline 8 Q, Poisson, CUSUM, watermark, data as of
 │   ├─▶ Backend (FABRIC_ANALYTICS_ENABLED; trends Art. 88, rates, KPIs): only with the same watermark,
 │   │   otherwise Azure SQL with reason (calc_source = sql_fallback, fabric_fallback_reason)
 │   └─▶ Semantic Model `PmsAnalytics` (Direct Lake, DAX, Data Freshness) ─┬─▶ Power BI
 │                                                                         └─▶ Data Agent, source 1: metrics
 └─ Views `pms_ontology.*`: records, current reporting decision, without eval data and free text
     ├─▶ Data Agent, source 2: records (few-shot queries)
     └─▶ Ontology `PmsOntology` (Fabric IQ, bound live) ──▶ Data Agent, source 3: context (connected in the portal)

Foundry agents  ─┬─ query_pms_analytics (FABRIC_DATA_AGENT_ENABLED; correlation, risk) ──▶ Data Agent `pms-data-agent`
                 │    app registration with rights only on source 1, i.e. only aggregates (section 4)
                 ├─ search_knowledge_base (FOUNDRY_IQ_TOOLS_ENABLED; kb-pms-regulatory/-product/literature)
                 └─ azure_ai_search `historical-signals` (correlation only; medical only sanitised via
                      find_similar_signals, API contract Eval2 §6; never verifier)
                      ◀── push from the backend after commit (HISTORICAL_INDEX_LIVE_ENABLED) + reconcile job
```

### Data flow: creation → ledger → Fabric → search

| Step | Where | Latency | Schedule |
|---|---|---|---|
| 1. Creation | Backend: intake, agents, human decisions | – | – |
| 2. Ledger | Azure SQL `pms.*` (updatable/append-only ledger, hash chain, digests in WORM storage) | in the commit | – |
| 3. Fabric | Mirroring → OneLake (Delta) → views `pms_analytics.*` (metrics) and `pms_ontology.*` (ontology) → semantic model `PmsAnalytics`, `PmsOntology`, data agent | seconds to minutes | none (continuous; in the pilot paused at weekends together with the capacity as a cost measure) |
| 4. Search | The backend pushes every changed signal to `historical-signals` after the commit; job `caj-pms-hist-index-sync` reconciles every 15 min by content hash | seconds | reconcile only as a repair |
| 5. Use | Agents (retrieval, metrics), Power BI, reviewer UI | – | – |

**Mirroring is the only data path, without a batch schedule.** Metrics, ontology and search index follow Azure SQL live; there
is no daily run and no batch or export pipeline. Fabric has a schedule only in the pilot: as a
cost measure, the capacity pauses at weekends (section 7); during the pause the backend computes on Azure SQL.
A production system does not need this pause. The ledger history is not exported to Fabric: it remains as
audit evidence in Azure SQL (ledger views, `sp_verify_database_ledger`, digests in WORM storage).

## 1. Switches

| Variable (azd env) | Default | Effect |
|---|---|---|
| `FOUNDRY_IQ_TOOLS_ENABLED` | `false` | Function tool `search_knowledge_base` for the medical, verifier, risk and RA agents, audited (see `foundry/README.md`). |
| `FOUNDRY_IQ_RETRIEVAL` | `auto` | `kb` → `index` → `local` |
| `FABRIC_ANALYTICS_ENABLED` | `false` | Trends under Art. 88, rates and KPI aggregates come from the Fabric views, but only if the mirror provably has the committed state of Azure SQL (watermark, section 3). Otherwise, and on failure (circuit breaker 60 s), the backend computes on Azure SQL; visible as `calc_source` = `fabric` / `sql_fallback` with `fabric_fallback_reason`. |
| `FABRIC_SQL_ENDPOINT`, `FABRIC_SQL_DATABASE` | empty | SQL analytics endpoint and name of the mirrored database (output of `setup_fabric.py`). |
| `FABRIC_DATA_AGENT_ENABLED` | `false` | Function tool `query_pms_analytics` for `correlation` and `risk_criticality`, audited. |
| `FABRIC_DATA_AGENT_RETRIEVAL` | `auto` | `data_agent` (if the endpoint is set) → `views` (if analytics is active) → `local` |
| `FABRIC_DATA_AGENT_ENDPOINT`, `FABRIC_DATA_AGENT_CLIENT_ID` | empty | Published data agent and app registration (federated credential on the app MI). In Azure, set them only together: without a client ID, the backend calls the data agent with the app MI, which according to section 4 is not intended for this. Locally, the identity of `az login` is sufficient. |
| `FABRIC_DATA_AGENT_OBO_ENABLED` | `false` | Additionally the hosted Foundry tool `fabric_dataagent` with identity passthrough, interactive only (playground). |
| `FABRIC_HEARTBEAT_SECONDS` | `0` (off) | Interval at which the backend writes `pms.mirror_heartbeat`. Feeds `Data As Of` and `Data Freshness` in Power BI and the data agent; without a heartbeat, `Data Freshness` shows the value `unverified`. The backend does not need it, because it compares the watermark exactly. Pilot deploy: `300` (decision of 2026-11-23); the freshness SLO is still open (section 10). |
| `FABRIC_REPORT_STALE_SECONDS` | `300` | Tolerance on top of the heartbeat interval after which `Data Freshness` shows the value `delayed`. Placeholder, as above. |
| `ENABLE_FABRIC_CAPACITY` | `false` | Creates the F2 capacity. It runs on working days from Mon 06:00 to Fri 20:00 (Europe/Berlin) and is paused at weekends (section 7). |
| `ENABLE_FABRIC_SCHEDULE`, `FABRIC_MIRRORED_DATABASE_ID` | `true`, empty | Weekend pause via Logic Apps (`infra/modules/fabric-schedule.bicep`), takes effect only with `ENABLE_FABRIC_CAPACITY`. After the resume, the Logic App calls `startMirroring` for the mirrored database if `FABRIC_WORKSPACE_ID` and `FABRIC_MIRRORED_DATABASE_ID` are set. |
| `HISTORICAL_INDEX_LIVE_ENABLED` | `false` | Search index `historical-signals` live from Azure SQL (push after commit + reconcile job), see section 9. |
| `HISTORICAL_INDEX_EMBED` | `true` | Vectors (`contentVector`, text-embedding-3-large) for live documents. |
| `FIND_SIMILAR_BACKEND` | `sql` | Candidate source of `find_similar`: `sql` or `index` (SQL fallback). The scoring remains in the backend. |
| `FABRIC_GATEWAY_SUBNET_PREFIX` | empty | e.g. `10.40.6.0/27`: subnet for the VNet data gateway (delegation `Microsoft.PowerPlatform/vnetaccesslinks`). |

**Hard rules take precedence.** Neither KB texts nor Fabric figures change reportability, MDR category or deadlines; these
are still determined by the rule set. Fabric supplies only the statistical basis (trend flag under Art. 88), which the
backend evaluates deterministically. The risk LLM can only make the result stricter.

## 2. One calculation basis

- With `FABRIC_ANALYTICS_ENABLED=true`, the views in `fabric/sql-endpoint/pms_analytics.sql` supply the figures for
  trend analysis, the shared agent statistics (`stats_snapshot` → `shared_statistics`), family rates and
  KPI aggregates. Deadlines and alerts stay near real time on Azure SQL (`calcSource.realtime = sql`). The function tool
  `event_series` and the substitute quarterly series in the grounding always compute on Azure SQL (agent isolation, section 4).
- The same views feed the semantic model `PmsAnalytics`, i.e. Power BI and the data agent. The DAX measures recompute
  Poisson p (`POISSON.DIST`), trend flag and CUSUM; `Consistency Deviations` must be 0. The
  reporting KPIs (reports per type MIR/FSCA/MTR/PSR/PSUR, submissions per channel and ack time, share of reportable
  decisions) are also in the model, as views `v_kpi_reports`, `v_kpi_submission_timing` and `v_kpi_reportability`.
- **One metric semantics:** incidence rate = countable signals of the quarter per 1,000 units implanted in the same
  quarter (not cumulative), in the views, in the ontology rule `IncidentRateDenominator`, in the
  data agent instructions and in the backend. Values are rounded at the same places as in `backend/app/stats.py` (rate and
  CUSUM 4, p-value 6 decimal places).
- **Local proof** (`backend/tests/test_fabric_consistency.py`): the view files run unchanged on the
  seed data (SQLite dialect shim) and, for all indicators (THRESHOLD, POISSON, CUSUM, also with forced
  exceedances and at the rounding boundaries of the thresholds), series, family rates and operational and reporting KPIs,
  return **identical** figures to the SQL/Python path. In addition, the tests cover a static comparison of the TMDL model and the ontology
  with the view columns, the referential integrity of the ontology views, the current reporting decision and the
  freshness gate. These are tests against SQLite, not a proof against Fabric.
- **Live proof** (after activation, once mirroring has caught up):
  `az containerapp exec -n <backend> --command "python -m app.jobs.fabric_consistency"`. Exit code 0 means no
  deviation, 1 at least one deviation; the JSON report lists each one with path, Fabric value and SQL value. Exit code 2
  means "not conclusive, repeat later": the mirror was not current, or the data changed during
  the check.

## 3. Network: mirroring without public access

Azure SQL remains without public access. Fabric reaches the database via a **VNet data gateway** in a
delegated subnet of the pilot VNet that resolves the private endpoint (`privatelink.database.windows.net`).

| Option | Assessment |
|---|---|
| **VNet data gateway** (chosen) | Supported by mirroring for Azure SQL. No VM operations, runs on the Fabric capacity (consumes 4 CU there per gateway member while it is running, see section 7). |
| Managed Private Endpoint | Not needed: it applies to Spark workloads in the workspace, which the pilot does not use, and cannot be used for the mirroring connection. |
| On-Premises Data Gateway on VM | Works, but an additional VM incl. patching. Only if the VNet Gateway is not available in the region. |

Ledger: the main tables of the updatable and append-only ledgers are mirrored, but not the history tables and ledger views.
The current state is sufficient for analysis. **No export of the ledger history to Fabric:** the audit evidence remains in
Azure SQL (ledger views, `sp_verify_database_ledger`, digests in WORM storage).

**Mirroring and SQL views, no Spark:** mirroring brings the tables to OneLake continuously. Cleansing and all
metrics run as views, because the logic can be expressed cleanly with window functions; CUSUM with reset runs as the
closed Lindley form `S_t = C_t − min(0, min_{k≤t} C_k)` over cumulative sums without recursion. This eliminates
any scheduling, and the figures are as current as the mirroring (seconds to minutes). The ontology
`PmsOntology` is also bound live to the mirrored tables: `fabric/sql-endpoint/pms_ontology.sql` creates 13 views
`pms_ontology.*` with stable column names, without eval data and without free text. `fact_case.is_reportable` is the
current reporting decision at any given time, as in the backend; the history shows `ever_reportable`. `setup_fabric.py` binds the
ontology directly to these views (test `test_ontology_bound_live_to_mirror_views`).

**Mirroring outage or delay:** there is no second data path to Fabric. Before every Fabric query, the
backend checks whether the mirror contains the committed state of Azure SQL: row count and sum of `change_count` per
source table in Azure SQL against `pms_analytics.v_replication_watermark` on the mirror. Only with the same watermark does
`calc_source = fabric` apply. Otherwise the backend computes on Azure SQL (`calc_source = sql_fallback`) and states the reason in
`fabric_fallback_reason`: `uncommitted_changes`, `circuit_open`, `freshness_unknown`, `fabric_error` or
`mirror_stale`. `lastSyncDateTime` from the table status is for information only. Power BI and the data agent show
the last mirrored state until mirroring resumes and indicate it via `Data As Of` and `Data Freshness` (without a
heartbeat, `unverified`). When the capacity is paused (weekend), the mirrored database, Power BI and the data agent are not
reachable; the backend then computes on Azure SQL with `fabric_error` or `circuit_open` (section 7). Details:
`fabric/README.md`, section "Data freshness".

**Later ERP/QMS connection** (documented only): Dataflow Gen2 for small master data sources with
transformation (e.g. implant counts per market from the ERP as the denominator), a copy pipeline for large batch extracts
(QMS complaints, CAPA). The targets are tables `ext_*` in a Fabric Warehouse `wh_pms_ext` in the same workspace, which
the views include via cross-database queries. Mirroring remains for Azure SQL.

## 4. Identities and Fabric rights per role

Recommendation: one Entra group per app role (`sg-pms-<role>`), which is granted rights in the Fabric workspace or at item level.

| Principal | Workspace role | Item rights | Purpose |
|---|---|---|---|
| Setup principal (`setup_fabric.py`) | Admin | – | Creates the workspace, mirroring, views, semantic model, ontology and data agent; with `--grant-sql-mi-workspace-role`, assigns the workspace role of the SQL server identity |
| SQL server identity (SAMI, azd output `AZURE_SQL_SERVER_PRINCIPAL_ID`) | – (or Contributor via `--grant-sql-mi-workspace-role`) | Mirrored database `mdb_pms_sql`: Read + Write, **before** `startMirroring` | Writes the changes to OneLake. When the item is created via the API, Fabric does not grant this right automatically. Do not remove the SQL server's Contributor right on the mirror item afterwards. |
| Identity of the Fabric connection | – | Azure SQL: `CONTROL` (includes `ALTER ANY EXTERNAL MIRROR`, `infra/scripts/sql-grant.sql`) | Sets up mirroring at the source |
| App MI (backend, jobs) | Contributor | Mirrored database / SQL endpoint: Read + ReadData | `FABRIC_ANALYTICS_ENABLED`, engine `views`, watermark check, live consistency check |
| App registration (federated credential on the app MI) | – | Data agent: Read; `PmsAnalytics`: Read (without Build); mirrored database: Read without ReadData plus `SELECT` on the 12 model objects; **no** right on `PmsOntology` and no `SELECT` on `pms_ontology.*` | Engine `data_agent` for background runs (no user token available); sees only aggregates |
| MedicalReviewer | – | Data agent: Read; `PmsAnalytics`: Read (Build only for own reports); `PmsOntology`: Read; mirrored database: Read without ReadData plus `SELECT` on the 12 model objects and the schema `pms_ontology` | OBO playground, Power BI trend report, relationship questions via the ontology; no access to the raw tables `pms.*` |
| RAReviewer | – | same as MedicalReviewer | Trends, reports, submission KPIs |
| PRRC | Viewer | `PmsAnalytics`: Read + Build | All reports incl. PSUR metrics. Viewer reads via every SQL endpoint of the workspace, i.e. also the pseudonymised tables `pms.*`. Alternative: item rights only, like RAReviewer (decision at activation). |
| Auditor | Viewer | Mirrored database: Read + ReadData | Tracing the calculation; the audit evidence itself remains in SQL Ledger |
| Logic App identity `id-pms-fabricops-<token>` (user-assigned MI, `infra/modules/fabric-schedule.bicep`) | Contributor (manually under *Manage access*) | – | Weekend pause: pauses the capacity Fri 20:00 and resumes it Mon–Fri 06:00 if paused (Azure RBAC: Contributor only on the capacity), then calls `startMirroring` for `mdb_pms_sql` if mirroring is not running |
| Admin | Admin + capacity admin | – | Operations, gateway, mirroring; outside the weekend schedule, the only role allowed to pause or resume the capacity (manually only) |

**Access via the semantic model (SSO):** by default, `PmsAnalytics` queries with the caller's identity (Direct
Lake on SQL with single sign-on; because the tables point to views, in DirectQuery fallback on the SQL endpoint). Every
consumer without ReadData therefore needs Read on the mirrored database and `SELECT` on the 12 model objects: the views
`v_data_freshness`, `v_family_rate_quarter`, `v_indicator_cusum`, `v_indicator_series`, `v_trend_indicator_result`,
`v_kpi_ai_override`, `v_kpi_open_cases_by_status`, `v_kpi_reportability`, `v_kpi_reports`, `v_kpi_submission_timing`
and `v_kpi_submissions_by_ack` in the schema `pms_analytics`, plus the table `pms.pms_plan_indicator`. Do not grant the whole
schema `pms_analytics`: helper views such as `v_signal_countable` show individual signals. On the SQL endpoint there is
no `CREATE USER`; Fabric creates the database user on the first `GRANT`
([Granular permissions](https://learn.microsoft.com/fabric/data-warehouse/sql-granular-permissions)).

```sql
-- SQL Analytics Endpoint of mdb_pms_sql, as workspace admin
GRANT SELECT ON OBJECT::pms_analytics.v_kpi_reports TO [sg-pms-medicalreviewer];
-- ... likewise for the other eleven model objects and for [sg-pms-rareviewer] and [<app registration>]
GRANT SELECT ON SCHEMA::pms_ontology TO [sg-pms-medicalreviewer];
GRANT SELECT ON SCHEMA::pms_ontology TO [sg-pms-rareviewer];
-- Check as the user: SELECT * FROM sys.fn_my_permissions('pms_analytics.v_kpi_reports', 'OBJECT');
```

It remains to be verified live whether `SELECT` on the views suffices without rights on the base tables (ownership chaining).
Alternative without grants: a cloud connection with a fixed identity on the semantic model. All readers of the model then read
with the rights of this identity, and access is controlled only via the item right on `PmsAnalytics`
(decision at activation).

**"Aggregates only" boundary for background agents:** the app registration has neither a right on `PmsOntology` nor
`SELECT` on `pms_ontology.*`. `fact_case` contains the reporting decision and category of earlier cases; via this route,
agents could otherwise read precedent decisions bypassing the QA and anti-anchoring path. If a source returns no data or
an access error, the data agent, as instructed in `fabric/data-agent/instructions.md`, says that the source is not
available to this caller, and it does not reconstruct records or decisions from aggregates. It remains to be verified live that a
background query actually returns only metrics.

**OBO / identity passthrough:** the hosted Foundry tool `fabric_dataagent` queries with the token of the signed-in
user. The agent runs of the pipeline, however, run in the background without a user token. The backend therefore calls the
data agent itself with the app identity (`query_pms_analytics`) and writes every query to the ledger
(`AGENT_RUN.payload.fabric_retrieval`: question, engine, fallbacks, duration, result, citations `[FABRIC:<id>]`). The
user rights thus remain decisive for interactive use; the agents see only aggregated metrics. The
OBO tool exists only as an addition (`FABRIC_DATA_AGENT_OBO_ENABLED`) and not when the audited tool is active.

**Verifier without Fabric, history and statistics:** trend series and family rates condense earlier cases and would anchor the
blinded second reviewer. It therefore gets neither `query_pms_analytics` nor `fabric_dataagent`, no
`event_series` and no `find_similar_signals`; its input contains no precedents, similar signals or
statistics. It does have access to the regulatory and the product KB (normative knowledge, no case knowledge), see
`foundry/README.md`. This is enforced by an allowlist per agent (`AGENT_FUNCTION_TOOLS` in
`backend/app/agents/function_schemas.py`) that applies at every level:

- `run_agent` and the eval gate dry run pass only the permitted tools (`agent_boundary` in
  `backend/app/agents/tools.py`) and, for the verifier, remove history, precedent and statistics keys from the
  context.
- The Foundry provider offers only permitted function tools, does not execute non-permitted tool calls and puts
  statistics into the grounding only for correlation and risk.
- `create_or_update_agents.py` aborts if a YAML file declares a non-permitted tool.

Deliberately permitted statistics, only for correlation and risk: `shared_statistics` from the backend's `stats_snapshot` (with
`FABRIC_ANALYTICS_ENABLED` from the consistency-checked views, section 2, otherwise Azure SQL), as a substitute a
quarterly series from Azure SQL, and `query_pms_analytics` (only `FABRIC_TOOL_AGENTS` with `FABRIC_DATA_AGENT_ENABLED`).
Tests: `backend/tests/test_agent_isolation.py`, `test_fabric_toolbox_astra_preretrieval_and_fallback`.

## 5. astra agents (Chat Completions, no tools)

As with Foundry IQ, the backend runs deterministic pre-queries (indicators of the family/of the IMDRF code,
quarterly series) and passes them along as `fabric_analytics` in the grounding. Mode `backend_preretrieval`, same
audit format, same citation IDs. Alternative per agent: switch to a tool-capable model via the Responses API.
The A/B run makes the decision.

## 6. Eval A/B (both integrations)

```powershell
$env:PMS_API_TOKEN = az account get-access-token --scope api://<api-app-id>/access_as_user --query accessToken -o tsv
# A: all flags off (current state)
python foundry/scripts/evals.py run --base-url https://<host>/api --label base   --out ab_base.json   --min-pass 0
# B1: FOUNDRY_IQ_TOOLS_ENABLED=true (+ create_or_update_agents.py)
python foundry/scripts/evals.py run --base-url https://<host>/api --label iq     --out ab_iq.json     --min-pass 0
# B2: additionally FABRIC_ANALYTICS_ENABLED=true, FABRIC_DATA_AGENT_ENABLED=true (+ create_or_update_agents.py)
python foundry/scripts/evals.py run --base-url https://<host>/api --label fabric --out ab_fabric.json --min-pass 0
python foundry/scripts/evals.py compare ab_base.json ab_iq.json     --price-kb-query 0.001 --out ab_iq_cmp.json
python foundry/scripts/evals.py compare ab_iq.json   ab_fabric.json --out ab_fabric_cmp.json
```

| Metric | Foundry IQ | Fabric |
|---|---|---|
| Decision accuracy (category, deadline, channel) | ✓ | ✓ (must stay the same, since the figures are the same) |
| Evidence recall (retrieved / cited) | ✓ | – |
| Citation precision | `citationPrecision` | `fabricCitationPrecision` |
| Queries, engines, fallbacks | `kbQueries` | `fabricQueries`, `fabricEngines`, `fabricFallbacks` |
| Latency | p50/p95 agent run, case duration | additionally `fabricToolMsP50` |
| Cost | Tokens + KB queries | Tokens; capacity is a fixed cost (see below) |

Expectation for Fabric: identical decisions (same figures), higher latency per query (SQL endpoint or data agent),
`fabricFallbacks = 0` with the capacity active. A run with the capacity unreachable (outage, throttling,
weekend pause) demonstrates the SQL fallback.

## 7. Capacity, costs and operations (on working days)

- **F2, swedencentral, working-day operation** (decision of 2026-11-23; replaces the earlier round-the-clock operation).
  The capacity runs from Mon 06:00 to Fri 20:00 (Europe/Berlin) and is paused at weekends. Two Logic Apps from
  `infra/modules/fabric-schedule.bicep` pause it on Fri at 20:00 and resume it (resume trigger Mon–Fri 06:00,
  time zone *W. Europe Standard Time*; idempotent, because the resume runs only if the capacity is paused, e.g. after
  a nightly pause by the environment). The resume Logic App then waits until the capacity is *Active*, reads
  the mirroring status and calls `startMirroring` for the mirrored database only if mirroring is not running (only if
  `FABRIC_WORKSPACE_ID` and `FABRIC_MIRRORED_DATABASE_ID` are set). Both run under the user-assigned MI `id-pms-fabricops-<token>` (Contributor on the capacity, Contributor in the
  workspace). The schedule applies only with `ENABLE_FABRIC_CAPACITY=true` and `ENABLE_FABRIC_SCHEDULE=true`
  (default). On working days, continuous mirroring is the normal mode of operation. Test
  `backend/tests/test_fabric_weekday_schedule.py` (replaces `test_fabric_capacity_always_on.py`): only
  `infra/modules/fabric-schedule.bicep`   pauses the capacity; suspend Fri 20:00, resume Mon–Fri 06:00 only
    when *Paused*; `startMirroring` follows only after the state *Active* and only if mirroring is not running; no container job and no other identity has
  rights on the capacity.
- **Capacity costs (estimate):** pay-as-you-go list price according to the Azure Retail Prices API, as of 2026-11, excluding taxes
  and discounts: 0.19 USD per CU hour in swedencentral, so F2 ≈ **0.38 USD/h**. On working days (110 h/week, roughly
  478 h/month) that is roughly **182 USD/month**; around the clock (730 h) it would be roughly 277 USD/month. The previously stated
  0.36 USD/h and 265 USD/month respectively were the price in eastus. A 1-year reservation would be about 165 USD/month and
  only pays off if operation continues after the pilot. It is applied hourly; hours without a running
  capacity, i.e. the weekend pause, are lost
  ([reservation](https://learn.microsoft.com/azure/cost-management-billing/reservations/fabric-capacity)). The
  replication itself costs no compute; mirroring storage is free up to 1 TB per CU (F2: 2 TB). With a
  paused capacity it is billed as OneLake storage
  ([cost](https://learn.microsoft.com/fabric/mirroring/overview#cost-of-mirroring)). Queries consume CUs of the
  capacity and are included in the fixed price.
- **Capacity risk of the VNet data gateway:** F2 is the pilot size set on 2026-11-23, not a verified
  sizing and not a budget commitment. According to Microsoft, the gateway consumes a fixed 4 CU per gateway member from
  the same capacity while it is running
  ([billing](https://learn.microsoft.com/data-integration/vnet/data-gateway-business-model)). F2 has 2 CU. If the
  gateway runs continuously during operating hours, F2 is not enough for gateway plus analytics (throttling). The
  actual gateway runtime in the mirroring path has not been measured yet; no other SKU is derived from this.
  After the setup (Tue 2026-11-24), measure with the [Capacity Metrics App](https://learn.microsoft.com/fabric/enterprise/metrics-app)
  (operation *Virtual network data gateway uptime*) and do not scale up as a precaution. The result will be added here
  later.
- **Outage, throttling or pause:** If Fabric is unreachable (capacity outage, throttling, manual admin pause,
  in the pilot also the weekend pause Fri 20:00 to Mon 06:00 as a cost measure), the backend delivers all indicators (rate, baseline,
  Poisson p, CUSUM, threshold, trend flag), the agent statistics
  (`stats_snapshot`, `event_series`) and the KPIs from Azure SQL – the same calculation that the consistency test compares against
  Fabric. After the first error the circuit breaker opens (60 s), no further Fabric calls follow,
  and the values carry `calc_source = sql_fallback`. Afterwards the source is `fabric` again. During a pause,
  the next call after each expiry of the breaker checks Fabric again (timeout `FABRIC_SQL_TIMEOUT`, default 15 s)
  and falls back to Azure SQL again. The fallback is visible in the API (`GET /api/dashboard/kpis`:
  `calcSource.aggregates = sql_fallback` with `aggregatesFallbackReason`), in the details of the trend signals and in the log;
  the frontend does not evaluate `calcSource` yet. Deadlines, alerts and workflow transitions always compute on Azure SQL
  and never depend on Fabric. Test:
  `test_capacity_outage_every_value_from_sql_fallback` (`backend/tests/test_fabric_consistency.py`). The search index does
  not depend on the capacity. Power BI and the data agent cannot be used while the capacity is unavailable. If only
    replication stops or lags behind, they show the last mirrored state, and the backend computes with
    `fabric_fallback_reason = mirror_stale` on Azure SQL (section 3).
- **Restart (resume trigger Mon–Fri 06:00):** After the resume, the mirrored database is *Paused* and replicates
  nothing until replication is resumed. The resume Logic App does this via `startMirroring`, only if
  `getMirroringStatus` does not report *Running*. Fallback: in the portal *Resume
  replication* or `POST .../workspaces/{workspaceId}/mirroredDatabases/{mirroredDatabaseId}/startMirroring`; then
  check the replication status. `setup_fabric.py` does not resume a paused mirroring; it stops with a
  message. Do not choose *Stop replication* followed by *Start replication*: every stop and start reads all
  tables again ([FAQ](https://learn.microsoft.com/fabric/mirroring/azure-sql-database-mirroring-faq)). During the
  pause, Azure SQL cannot truncate the transaction log for changes not yet replicated; the log grows. After a
  longer pause, mirroring can therefore reseed from scratch instead of resuming
  ([troubleshooting](https://learn.microsoft.com/fabric/mirroring/troubleshooting#changes-to-fabric-capacity)). Until
  the mirror has caught up, the backend computes with `mirror_stale` on Azure SQL. Runbook: `fabric/README.md`,
  section "Operations: weekend pause and restart".
- **Additional manual pause only as an exception** (e.g. after the end of the pilot), by a capacity admin in the Azure portal
  or via `az resource invoke-action --action suspend --ids <FABRIC_CAPACITY_ID>` (or `resume`). Mirroring
  stops in the process; after a manual resume, resume it as above. After throttling, by contrast, mirroring continues
  automatically.

## 8. Activation (sequence)

The technical prerequisites are part of the steps. `setup_fabric.py` stops at every gate with exit code 3 and
names the manual action; then run the script again, all steps are idempotent. Exit code 1 reports an
error with `failedStep`, `error`, `httpStatus` and `operationState`.

1. `azd env set ENABLE_FABRIC_CAPACITY true`, `FABRIC_GATEWAY_SUBNET_PREFIX 10.40.6.0/27`,
   `FABRIC_CAPACITY_ADMIN_UPNS <upn>` and `ENABLE_FABRIC_SCHEDULE true` (default), then `azd provision` (capacity F2
   on working days with weekend pause via Logic Apps, gateway subnet; see `infra/README.md`, section "Fabric"). Enter the
   azd output `AZURE_SQL_SERVER_PRINCIPAL_ID` (identity of the SQL server) in `fabric/config.json` under
   `mirroring.sqlServerPrincipalId`.
2. Check the tenant settings (names according to the [index](https://learn.microsoft.com/fabric/admin/tenant-settings-index)):
   - Mirroring ([tutorial](https://learn.microsoft.com/fabric/mirroring/azure-sql-database-tutorial)): *Service
     principals can call Fabric public APIs* (listed there still under the old name *Service principals can use Fabric APIs*)
     and *Users can access data stored in OneLake with apps external to Fabric*. If the second one is missing, the
     tables never reach the status *Replicating*. If a setting for service principals is restricted to security
     groups, it applies only to members of these groups.
   - Ontology ([settings](https://learn.microsoft.com/fabric/iq/ontology/overview-tenant-settings)): *Users can
     create Fabric items* and *Users can create Ontology (preview) items*.
   - Data agent ([settings](https://learn.microsoft.com/fabric/data-science/data-agent-tenant-settings)): *Users
     can use Copilot and other features powered by Azure OpenAI* and *Capacities can be designated as Fabric Copilot
     capacities*. The settings for processing and storage outside the capacity's region are not needed
     for `swedencentral` as a region within the EU Data Boundary.
   - If a service principal creates the workspace, additionally *Service principals can create workspaces, connections,
     and deployment pipelines*.

   As of 2026-11-23 (Fabric admin API), the following are enabled for the entire organisation: `FabricGAWorkloads`, `OntologyPreview`,
   `EnableAOAI`, `CopilotCapacitySetupPermissionSwitch` and `OneLakeForThirdParty`. The ontology setting is therefore
   no longer an open dependency. If the setup steps `ontology` or `data-agent` (`failedStep`) fail more than one
   hour after activation, that is a code or API error. No status is available for the service principal settings.
   *Copilot in Power BI/Fabric* (`CatalystTenantAdminSwitch`) is off; it is not a prerequisite of the data agent (see
   above) and only relevant in the case of a specific error.

   In the Fabric portal, create the VNet data gateway on the subnet and the connection *Azure SQL Database*
   and enter the `connectionId` in `fabric/config.json`. For the identity of this connection, create a
   SQL user with `CONTROL` (`infra/scripts/sql-grant.sql`).
3. `python fabric/scripts/setup_fabric.py --config fabric/config.json` with a principal that is Admin in the workspace.
   Gates in the order in which they occur:
   - `sql-mi-permission`: in the portal, open *Manage permissions* on the mirrored database and add the SQL server identity with
     Read and Write, then run again with `--sql-mi-item-permission-confirmed`. Alternatively,
     `--grant-sql-mi-workspace-role` assigns the workspace role Contributor. Only then does mirroring start.
   - `workspace`, `start-mirroring`, `table-status`, `sql-endpoint`: not finished within `--wait-seconds` (default 900);
     run again later.
   - `ontology-context`: in the data agent, choose *Sources → Add sources → Add an ontology → PmsOntology*, keep the source
     mirrored database, select all tables of `PmsAnalytics` and *Publish*. Then, on `PmsOntology`, choose
     *Download ontology context* and run again with `--verify-ontology-context <file>`. The agent reloads the
     context every 10 minutes; *Refresh* forces it.

   On exit code 0, the output `activation` lists the `azd env set` commands (`FABRIC_WORKSPACE_ID`,
   `FABRIC_SQL_ENDPOINT`, `FABRIC_SQL_DATABASE`, `FABRIC_DATA_AGENT_ID`, `FABRIC_DATA_AGENT_ENDPOINT`). The ID of the
   mirrored database is under `env` (`FABRIC_MIRRORED_DATABASE_ID`); the Logic App needs it for `startMirroring` after
   the weekend pause.
4. Assign rights according to section 4: app MI in the workspace, groups per role, app registration without ontology rights,
   `id-pms-fabricops-<token>` as Contributor in the workspace.
   With SSO on the semantic model, run the `GRANT` commands on the SQL endpoint; otherwise set up the fixed identity.
   Before activating, prove: a `SELECT` with the app MI on the SQL endpoint (prerequisite for
   `FABRIC_ANALYTICS_ENABLED`) and a test call of the data agent with the app registration (prerequisite for
   `FABRIC_DATA_AGENT_ENDPOINT`).
5. Set the flags via `azd env set` (see `activation`, plus `FABRIC_MIRRORED_DATABASE_ID`; `FABRIC_DATA_AGENT_ENDPOINT`
   only together with `FABRIC_DATA_AGENT_CLIENT_ID`, see section 1), then `azd provision`,
   `azd deploy backend` and
   `python foundry/scripts/create_or_update_agents.py`. In the pilot, `FABRIC_HEARTBEAT_SECONDS` is set to `300`
   (decision 2026-11-23); the gateway load will be measured afterwards (section 10). For the live search index:
   `azd env set HISTORICAL_INDEX_LIVE_ENABLED true`, `azd provision` (env + job), `python infra/scripts/setup_search.py`
   (new fields; the index is only extended), then once
   `az containerapp job start -n caj-pms-hist-index-sync` for the initial load.
6. Live consistency check (section 2), only on working days while mirroring is running: exit code 0 = identical, 1 = deviation
   (see report) or abort, e.g. with a paused capacity, 2 = mirror not current, repeat later. Then the
   live proofs from section 10 and the eval A/B (section 6).

## 9. Search index `historical-signals` live

Previously the index was a static seed (11 aggregated profiles from `samples/knowledge/build_knowledge.py`). The hosted
`azure_ai_search` tools of the correlation and medical agents therefore did not see new cases. With
`HISTORICAL_INDEX_LIVE_ENABLED=true` the index follows Azure SQL continuously (`backend/app/services/historical_index.py`).

**Chosen: push from the backend, no AI Search indexer.**

| Criterion | Push from the backend (chosen) | Indexer on SQL (change tracking, shared private link) |
|---|---|---|
| Network | No new path; the app MI already has *Search Index Data Contributor* | Shared private link from Search to SQL (approval at the PE, tier ≥ Basic, additional costs) |
| Freshness | Seconds after the commit | Schedule, minimum 5 min |
| Pseudonymisation, exclusions | The same PII redaction and the same rules as `find_similar` (one code path) | View plus skillset; rules maintained twice |
| Ledger tables | Independent of change tracking | Change tracking on ledger tables unverified |
| Robustness | Best effort after commit; reconcile job repairs drift via content hash | Indexer's own high-water mark |

The indexer remains the alternative if other systems write directly to SQL in future.

**Flow:** intake, reassessment (IMDRF/severity), eval marking and duplicate linking queue the signal ID in the
session; after the commit it is pushed (nothing on rollback). Unsuitable signals are deleted, e.g. if a
signal is later marked as eval or duplicate. The job `caj-pms-hist-index-sync` (`python -m
app.jobs.historical_index_sync [--dry-run]`, every 15 min) reconciles via `contentHash` and repairs failed
pushes as well as changes outside the hooks.

**Document rules** (document ID `sig-<signalId>`, `docType = SIGNAL`):

- Excluded are eval data (`is_eval_data`) and duplicates (`duplicate_of_signal_id`), as with `find_similar`.
- Only pseudonymised fields: title and narrative pass through PII redaction. No patient pseudonym, no age
  or sex, no reviewers.
- **No reporting decision:** `reportable`, `reportType`, MDR category and status stay empty. The medical and
  correlation agents read the index directly; a reporting decision there would be an anchor outside the QA-approved
  precedent path (stage 2, anchoring guard). Decisions continue to reach agents only as approved precedents.
- The verifier still does not get the index (`FORBIDDEN_SOURCES`, no index tool and no `find_similar_signals`
  in `foundry/agents/medical_verifier.yaml`; the per-agent allowlist blocks both, see section 4).
- **Seed profiles remain** (`docType = PROFILE`, IDs `hist-NNN-…`); push and reconcile never touch them. Their field
  `reportable` is a profile attribute derived from the severity, not a case decision.
- Vectors: `contentVector` via text-embedding-3-large (best effort), so that `vector_semantic_hybrid` also finds live
  documents; without a vector, keyword and semantic search apply.
- New fields in `infra/search/pms-search.json`: `docType`, `signalId`, `lotId`, `historical`, `contentHash`.

**`find_similar` consistent:** the index stores exactly the attributes that `find_similar` scores (lot, family,
IMDRF codes, narrative). With `FIND_SIMILAR_BACKEND=index` the index delivers the candidates via a filter that contains every
possible hit with score ≥ 0.4 (family exact; without family, same lot or shared IMDRF code,
because text alone yields at most 0.25). The backend then scores the candidates with the same formula from SQL. This makes
ranking and scores identical (test `test_find_similar_index_backend_equals_sql`). On index errors, the
SQL fallback applies (`search_backend` in the correlation output shows `ai_search`, `sql` or `sql_fallback`).
**Recommendation:** keep the default `sql`, as it is faster at pilot volume and has no network dependency. `index` is the
option for large data volumes.

Tests: `backend/tests/test_historical_index.py` (push after intake without PII and without reporting decision, eval/duplicate
removal and restoration, rollback, reconcile with profile protection and idempotence, index = SQL, filter).

## 10. Known limitations

- Direct Lake cannot read views directly; the model's view tables run via DirectQuery fallback
  (`directLakeBehavior: automatic`), the mirrored tables via Direct Lake. Not critical for the pilot scope.
- The tables of the ontology `PmsOntology` (mode Direct Lake) also read the views `pms_ontology.*` via
  DirectQuery fallback.
- The push is best effort; between a failed push and the next reconcile (≤ 15 min), the index can
  lag behind. Case processing does not depend on it.
- The ontology is in preview. The data agent is generally available (GA); only the Purview controls for
  data agents are in preview (Microsoft Learn: [Data Agent](https://learn.microsoft.com/fabric/data-science/concept-data-agent), as of
  2026-05-11; [Ontology](https://learn.microsoft.com/fabric/iq/ontology/overview), as of 2026-10-16; retrieved
  2026-11-24).
- At weekends (Fri 20:00 to Mon 06:00), the capacity is paused: Power BI, ontology and data agent are not
  available, the backend computes on Azure SQL. After the resume, mirroring catches up on the changes; until then the backend
  reports `mirror_stale`.

### Review findings B1–B6 and mapping gaps: status

The basis is the Fabric/ontology architecture review. "Fixed locally" means: corrected and covered by regression tests
against SQLite and the definition files. This is not proof against Fabric; the live proofs
follow at activation (section 8).

| Finding | Fixed locally (tests) | Live proof at activation | Open decision |
|---|---|---|---|
| **B1** Ontology as context of the data agent | `setup_fabric.py` binds the mirrored database as the second source with exactly the views `pms_ontology.*` and few-shot queries. The view selection is the element tree that the data agent UI writes (`data-agent/elements.ontology-views.json`); a rerun keeps a selection of the same views made in the UI (`test_view_elements_are_the_ui_tree_with_exactly_the_bound_views`, `test_rerun_keeps_the_view_selection_made_in_the_ui`). The gate `ontology-context` checks that the published agent lists `PmsOntology` and both sources and that the downloaded ontology context names every entity, relationship and bound view (`test_setup_gates_until_the_published_agent_has_the_ontology_as_context`, `test_ontology_context_matches_whole_names`, `test_fewshots_query_only_the_bound_ontology_views`). Against two problems known from Learn: the instruction "Support group by in GQL" for aggregations and unique relationship names (`test_ontology_definition_internally_consistent`). | Connect the ontology in the portal, check the context file, ask a relationship question (e.g. "Which lots belong to case X?"). It is open whether an ontology bound to mirrored database views works as context and which rights it needs: for ontology sources, Learn names only rights on bound semantic models, lakehouses and KQL databases. According to Learn, the data agent currently does not work with ontologies bound via semantic models; `PmsOntology` binds directly to the SQL endpoint. | – |
| **B2** REST part paths of the ontology | Parts item-relative (`database.tmdl`, `model.tmdl`, `entities/…`), readback after every write. Errors are reported with step, HTTP status and error text instead of generically as a tenant setting (`test_ontology_layout_problems`, `test_fabric_errors_are_reported_as_they_are`). | Create, update and `getDefinition` against the tenant | – |
| **B3** Permission of the SQL server identity | Gate before `startMirroring`: Read + Write on the mirrored database or workspace role Contributor via flag; `startMirroring` at most once per run; Bicep output `AZURE_SQL_SERVER_PRINCIPAL_ID` (`test_sql_mi_decision`, `test_start_mirroring_is_sent_once`). | Grant the permission, start mirroring, all tables *Replicating* | Item permission (portal) or workspace role |
| **B4** Metric and rounding semantics | Rule `IncidentRateDenominator` = quarterly exposure and countable signals, as in `pms_analytics.sql`, the data agent instructions and the backend. Rounding points as in `backend/app/stats.py` (rate and CUSUM 4, p-value 6 decimal places) in views and DAX (`test_incident_rate_rule_matches_binding_calculation`, `test_breach_rounding_semantic_identical_at_boundaries`). | SQL against DAX at the thresholds on real data (live consistency check) | – |
| **B5** Stale but readable mirror data | Watermark check before every Fabric query with the reason in `fabric_fallback_reason`, `Data Freshness` in the model, consistency check only with a current mirror (`test_stale_mirror_served_from_sql_until_caught_up`, `test_pending_writes_answered_from_azure_sql_without_probe`, `test_watermark_spans_every_table_the_views_read`, `test_live_consistency_job_inconclusive_unless_mirror_current`, `test_mirror_heartbeat_feeds_data_freshness_view`). | Delay or stop replication: the backend reports `mirror_stale` and computes on Azure SQL; Fabric share under working-day load | Freshness SLO (heartbeat interval, tolerance) |
| **B6** Current reporting decision | `fact_case.is_reportable` is the latest decision (`decided_at`, then `decision_id`) as in the backend; the history is in `ever_reportable` (`test_ontology_current_reportability_decision_matches_app`). | Decision true → false on an example case | – |
| Signal and indicator attributes | `fact_signal` with `is_duplicate`, `is_countable` and `duplicate_of_signal_id`; `dim_pms_plan_indicator` with code, alpha, baseline quarters, normalised IMDRF code and market as well as `serious_only` (`test_ontology_definition_internally_consistent`). | One example case through all entities | – |
| Link type case–signal | `fact_case_signal.link_type`: `PRIMARY`, `DUPLICATE` or `CLUSTER` | as above | – |
| Eval/duplicate filter, referential integrity | Eval data excluded, duplicate references only to visible signals, no orphaned relationships. Cases inherit `is_eval_data` from the signal, even if it was only marked while in the queue; links from production cases to eval cases are hidden (`evalLinksHidden`) (`test_ontology_referential_integrity_with_eval_and_duplicates`, `test_case_created_after_its_queued_signal_was_marked_is_eval_data`, `test_links_to_a_later_marked_eval_case_are_hidden_for_production_cases`). | Integrity on real data. The clean-up of the legacy cases from the eval (00044–00048, link 00069 → 00054) has not been commissioned. | – |
| Contradictory UDI and lot | Conflict path in the backend, not in the ontology: `UDI_LOT_MISMATCH` or `DEVICE_MISMATCH` cancel the device assignment and trigger the fail-safe `DEVICE_CONFLICT` (agent `device_assignment`) for human clarification; deadlines keep running (`backend/tests/test_device_conflict.py`). | One conflict case end-to-end | – |
| Data agent rights boundary | App registration without rights on `PmsOntology` and `pms_ontology.*`; instruction to the data agent never to reconstruct records from aggregates (section 4) | The background query of the app registration returns metrics and no records; `GRANT` on the views takes effect via ownership chaining | SSO with SQL grants or fixed identity for `PmsAnalytics` |
| VNet data gateway capacity | Documented (section 7); no SKU derived | Measure gateway runtime and CU consumption after the setup with the Capacity Metrics App | Sizing after the measurement; F2 is set as the pilot size (2026-11-23), a larger SKU is not approved |

**Open decisions** (deliberately not fixed):

- **Freshness SLO:** heartbeat interval and tolerance for `Data Freshness` in Power BI and data agent. Pilot value since
  2026-11-23: interval 300 s, tolerance 300 s (not an agreed SLO). Every heartbeat is a replicated change; whether it
  increases the gateway runtime will be measured after the deployment. The backend needs no SLO because it
  compares exactly. A tolerated delay for display-only KPIs is a follow-up.
- **Gateway capacity:** F2 is the pilot size set on 2026-11-23, not a verified sizing and not a
  budget commitment. F2 has 2 CU, the VNet data gateway consumes 4 CU per gateway member while it is running. Measure only after the
  setup with the Capacity Metrics App, then size it; do not scale up as a precaution.
- **Read access to `PmsAnalytics`:** SSO with SQL grants on the endpoint or a cloud connection with a fixed identity.
- **PRRC as Viewer:** then also sees the mirrored raw tables `pms.*`; alternatively only item rights like RAReviewer.
- **Permission of the SQL server identity:** item permission Read + Write (portal) or workspace role Contributor.
