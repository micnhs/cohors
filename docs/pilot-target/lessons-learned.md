# Lessons learned: data and identity architecture

> **Phase:** Pilot target (next planned step) · **Status:** Adopted concept, not implemented, start open · **As of:** 2026-11-28

## What this page answers

- What the review of the data and identity architecture found in the pilot and in the production concept.
- What each finding means for a process that must report incidents and trends under the MDR.
- Which measure answers each finding, and what is not evidenced yet.

The review "Cohors – concept revision: data access, agent identity and prompt protection" (draft of 2026-11-26, in German, not in this repository) assessed how agents reach data in the pilot v1.0.0-capstone, at the repository state of 2026-11-25, and in the production concept of 2026-11-25. The data and identity architecture is revised on the basis of its findings. Each lesson below states an observation, its consequence and the measure that answers it. The measures are in the [production change concept](../production-architecture/data-and-identity-change-concept.md), the [pilot change plan](change-plan-data-and-identity.md), [ADR-012](../decisions/ADR-012-one-metrics-engine-in-gold.md) and the [data contract](../../contracts/README.md). Evidence labels follow the [conventions](../README.md#conventions). Code lines refer to the branch state of 2026-11-26. Statements about the production concept of 2026-11-25 are marked "according to the review".

**Why it matters.** Under MDR Art. 88(1) and Annex III, Section 1(b), the PMS plan sets how a statistically significant increase is established, with its indicators and threshold values. Serious incidents keep their deadlines under Art. 87(3) to (5). ISO 13485:2016 asks for records that are legible, identifiable and retrievable (clause 4.2.5). The lessons measure the data and identity architecture against these duties: one method per figure, deadlines that no data path can change, and a case file that shows what each proposal rested on. The articles are paraphrased from the [consolidated MDR on EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:02017R0745-20261109) (retrieved 2026-11-23) and are not legal text.

> [!IMPORTANT]
> Cohors is a prototype. It is not a medical device and has not been validated under ISO 13485 or IEC 62304. This page is not legal advice. Cases, people, clinics, the manufacturer and its products in the examples are fictional. IMDRF codes and terms, references to the MDR and MDCG guidance (paraphrased) and the MHRA and ANSM excerpts in the connector test fixtures are real public content; see [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).

**Status.** The findings are dated 2026-11-26. None of the measures is implemented. Only the data contract ([`cohors-data-contract.yaml`](../../contracts/cohors-data-contract.yaml)) and its test ([`test_data_contract.py`](../../backend/tests/test_data_contract.py)) exist, and they have no effect at runtime. Whether agents use MCP servers directly or through the worker, including live access to satellite systems and cases that write, is decided after the change concept is complete and on its basis (O88). No measure on this page depends on that decision; where a lesson mentions stage 2, it is the target path of the production change concept, not released (O88) and not part of the pilot change plan.

## Lessons at a glance

Decision items DI1 to DI13 are those of the production change concept; the steps are those of the pilot change plan.

| Lesson | Measure | Decision item | Steps |
|---|---|---|---|
| [1.1 The worker stays the only tool runner](#11-the-worker-stays-the-only-tool-runner) | Keep the decision track; new data access runs behind the worker | DI1 | 5 |
| [1.2 The context an agent saw is not hashed yet](#12-the-context-an-agent-saw-is-not-hashed-yet) | Snapshots with SHA-256 for Gold values and cited Data MCP results | DI3, DI5 | 2, 5 |
| [1.3 Agent versions and output schemas are not pinned](#13-agent-versions-and-output-schemas-are-not-pinned) | Versions from CI, a definition hash and strict schemas | DI7 | 7 |
| [2.1 The Art. 88 indicators are computed three times](#21-the-art-88-indicators-are-computed-three-times) | One metrics engine in Gold; `stats.py` as the test oracle | DI3 | 2, 3 |
| [2.2 Two semantic layers with two permission concepts](#22-two-semantic-layers-with-two-permission-concepts) | One term model, one semantic model on Gold, OneLake security | DI2, DI4 | 1, 3, 4 |
| [2.3 Direct Lake on views runs as DirectQuery](#23-direct-lake-on-views-runs-as-directquery) | Direct Lake on OneLake over Gold tables | DI4 | 2, 3 |
| [2.4 The freshness gate guards a duplicate](#24-the-freshness-gate-guards-a-duplicate) | A data-state stamp; the gate and the heartbeat go | DI3 | 2 |
| [2.5 Three knowledge paths, and hosted calls are not audited](#25-three-knowledge-paths-and-hosted-calls-are-not-audited) | One audited path per data type; no index rights for agents | DI7 | 4, 7 |
| [2.6 Two call paths for agents](#26-two-call-paths-for-agents) | One call path or a recorded exception | DI7 | 7 |
| [2.7 Six switches for data paths](#27-six-switches-for-data-paths) | Five switches go | DI3, DI7 | 2, 7 |
| [3.1 Agents see only precomputed cuts](#31-agents-see-only-precomputed-cuts) | An investigation track with typed Data MCP tools, stage 1 | DI1, DI5 | 5 |
| [3.2 Similarity links cause most false pairs](#32-similarity-links-cause-most-false-pairs) | A structural check per case and an evaluation gate with structural context | DI1, DI9 | 5a, 6 |
| [3.3 Three paths to one number remain](#33-three-paths-to-one-number-remain) | Every consumer reads the same metric tables | DI3 | 2, 3, 5 |
| [4.1 A term model helps, as a contract first](#41-a-term-model-helps-as-a-contract-first) | Term model v1 as a contract in the repository | DI2 | 1, 6 |
| [4.2 Fabric IQ acts only for a signed-in user](#42-fabric-iq-acts-only-for-a-signed-in-user) | Fabric IQ stays outside the case path | DI8 | 7 |
| [4.3 Compliance boundary and private networking](#43-compliance-boundary-and-private-networking) | A six-monthly review against four criteria (O85) | DI4, DI8 | 3, 7 |
| [5.1 Agent identity is unused for data](#51-agent-identity-is-unused-for-data) | Role identities, OneLake security and an audit record per query | DI4, DI5 | 4, 5 |
| [5.2 Trust follows the field, not the system](#52-trust-follows-the-field-not-the-system) | Trust tiers T0, T1 and T2 per field | DI6 | 1, 5, 7 |

## 1 The decision track

According to the review, the decision track is cut correctly and stays. The worker controls the flow, agents read only through tools that the worker runs, and in the production concept every context that enters a decision is stored with a hash in the case file. In the pilot, the backend has the role of the worker; the hash of the context is not built yet ([lesson 1.2](#12-the-context-an-agent-saw-is-not-hashed-yet)).

### 1.1 The worker stays the only tool runner

**Observation.** Each agent may call only the read-only functions on its allowlist ([`function_schemas.py`](../../backend/app/agents/function_schemas.py) l. 160–177). The backend runs every call itself, in at most 8 rounds per agent run ([`foundry.py`](../../backend/app/agents/foundry.py) l. 43; 6 in literature screening, [`literature_screening.py`](../../backend/app/connectors/literature_screening.py) l. 31), and checks each call against the allowlist, so a tool declared on a stale agent version never runs (`foundry.py` l. 266–272). The medical agents `medical_assessment` and `medical_reconciliation` run on Chat Completions without tools; the backend computes their tool results in advance ([`profiles.py`](../../backend/app/agents/profiles.py) l. 13–16, 27, 29; `foundry.py` l. 157–159). Retrieved knowledge is informative only ([`kb_retrieval.py`](../../backend/app/agents/kb_retrieval.py) l. 13).

**Consequence.** Deadlines, report categories and statistics come from rules and code, and a model reaches data only through calls that the backend runs and checks. According to the review, this boundary is indispensable for a process that must report to authorities.

**Measure.** The decision track stays ([What stays](change-plan-data-and-identity.md#what-stays); [ADR-002](../decisions/ADR-002-orchestration.md); [ADR-003](../decisions/ADR-003-human-in-the-loop.md)), and so do the design principles "One write path" and "Rules before models" ([README](../../README.md#five-design-principles)). New data access for agents also runs behind the worker: in stage 1 the worker calls the Data MCP for the agent ([step 5](change-plan-data-and-identity.md#step-5-data-mcp-proof-of-concept-stage-1)).

### 1.2 The context an agent saw is not hashed yet

**Observation.** In the production concept, the worker stores a snapshot of every context it reads from OneLake in the case file: source, object (table and key), revision or version, change time in the source, retrieval time, the result of the freshness check and a SHA-256 hash of the content in canonical form ([Integration via OneLake](../production-architecture/onelake-integration.md)). In the pilot, the run record `AGENT_RUN` holds the model profile, a hash of the prompt, a hash of the output and the knowledge-base queries, but no hash of the case context the agent saw and none of the agent definition ([`pipeline.py`](../../backend/app/services/pipeline.py) l. 146–176). The design principle "Proof by default" lists the context hash as not built in the pilot.

**Consequence.** The case file cannot prove which exact data a proposal rested on. For a record that ISO 13485 clause 4.2.5 asks to keep identifiable and retrievable, a hash of the output alone is not enough.

**Measure.** Step 2 stores a snapshot for every Gold value used in a case, with the contract version, Gold table, Delta version, data state, query ID, values and SHA-256 hash ([step 2](change-plan-data-and-identity.md#step-2-gold-metric-tables-and-data-state-stamp)); step 5 does the same for every Data MCP result that an agent cites ([step 5](change-plan-data-and-identity.md#step-5-data-mcp-proof-of-concept-stage-1)). Snapshots for the rest of what an agent sees, the case context and the results of the worker's function tools, are an unnumbered open point of the plan ([Open items](change-plan-data-and-identity.md#open-items)). If agents called the Data MCP directly (stage 2, the target path of the production change concept, not released; O88), the Data MCP itself would have to create these snapshots and hashes.

### 1.3 Agent versions and output schemas are not pinned

**Observation.** According to the review, the agent design is sound: nine agents, deterministic orchestration, validated JSON outputs, no calls between agents and no agent memory. Two details weaken the record. The backend uses the latest version of each Foundry agent and creates a missing agent at run time (`foundry.py` l. 75–102), while the prompt hash in the run record comes from the prompt in the repository ([`base.py`](../../backend/app/agents/base.py) l. 38–50). Outputs use JSON mode (`foundry.py` l. 98; [`create_or_update_agents.py`](../../foundry/scripts/create_or_update_agents.py) l. 234), and function tools are declared with `strict=False` (l. 183). JSON mode produces valid JSON but does not enforce a schema ([Microsoft Learn: structured outputs](https://learn.microsoft.com/azure/foundry/openai/how-to/structured-outputs), retrieved 2026-11-26).

**Consequence.** A run record cannot prove which agent definition produced a proposal: a definition changed in Foundry or created at run time carries the prompt hash of the repository. An output that is valid JSON but lacks a field is caught only by the worker's validation.

**Measure.** Step 7 pins agent versions from CI, creates nothing at run time, records a definition hash in `AGENT_RUN` and moves outputs and function tools to strict schemas; the worker keeps validating every output ([step 7](change-plan-data-and-identity.md#step-7-foundry-adjustments-and-prompt-protection); [ADR-010](../decisions/ADR-010-model-selection-and-eval-gate.md)).

## 2 Redundancy in the pilot

According to the review, the pilot is more complicated and more redundant than it needs to be. The Art. 88 statistics are implemented three times, two semantic layers sit on two sets of views, and knowledge is reachable on three paths.

### 2.1 The Art. 88 indicators are computed three times

**Observation.** [`stats.py`](../../backend/app/stats.py) is binding (statistics version `stats-1.0.0`, l. 13) and computes Garwood intervals (l. 4), the Poisson test and CUSUM with k = 0.5 and h = 4.0 (l. 109). With `FABRIC_ANALYTICS_ENABLED` on, the analytics views reproduce the same statistics in T-SQL on the mirror ([`pms_analytics.sql`](../../fabric/sql-endpoint/pms_analytics.sql)), and the semantic model rebuilds them a third time in DAX with the measures `Poisson p-Value`, `CUSUM S`, `CUSUM Earlier Max` and `Trend Flag`. Three mechanisms keep them equal: 27 consistency tests ([`test_fabric_consistency.py`](../../backend/tests/test_fabric_consistency.py)), a live job ([`fabric_consistency.py`](../../backend/app/jobs/fabric_consistency.py)) and the measure `Consistency Deviations`. Even the residual difference is documented: Python rounds exact ties half to even, T-SQL and DAX half away from zero, and the Garwood interval exists only in `stats.py` ([ADR-012](../decisions/ADR-012-one-metrics-engine-in-gold.md#context)). On the deployed pilot the live check found 0 deviations across 6 indicators and 5 KPI groups, *measured* on 2026-11-24 ([Test results 5.2](../evaluation/test-results.md#52-analytics-path-on-the-deployed-pilot)).

**Consequence.** A change to an indicator touches the backend, the SQL views, the ontology rule and the semantic model; an earlier review on 2026-11-22 had to align denominator and rounding across all four ([ADR-005](../decisions/ADR-005-fabric-onelake-extension.md#negative)). The PMS plan names one method, and each further implementation is one more place where a figure can drift from it.

**Measure.** One metrics engine in Gold: the worker, the semantic model, reports and the Data Agent read the same metric tables, and `stats.py` becomes the test oracle in CI ([ADR-012](../decisions/ADR-012-one-metrics-engine-in-gold.md#decision); [step 2](change-plan-data-and-identity.md#step-2-gold-metric-tables-and-data-state-stamp); [step 3](change-plan-data-and-identity.md#step-3-semantic-model-on-gold)). The exception is the rate context of a case, which the worker computes at assessment time on the system of record with the same `stats.py` (DI13). The rounding rule, ties included, is O77. The design principle "Statistics are not left to a language model" stays.

### 2.2 Two semantic layers with two permission concepts

**Observation.** The semantic model `PmsAnalytics` reads the analytics views, and the ontology `PmsOntology` reads 13 further views ([`pms_ontology.sql`](../../fabric/sql-endpoint/pms_ontology.sql)). An app registration reads the Data Agent, the semantic model and, through individual `SELECT` grants, the 12 objects behind the model; reviewers get the same 12 objects plus the schema `pms_ontology` ([Fabric add-on (profile F)](../pilot/fabric-add-on.md#4-identities-and-fabric-rights-per-role)). The identity of the backend and jobs is workspace Contributor with Read and ReadData, and Admin, Member and Contributor are not governed by OneLake security roles ([Microsoft Learn: Data security overview](https://learn.microsoft.com/fabric/onelake/security/get-started-security), retrieved 2026-11-26).

**Consequence.** Two models and two permission concepts describe and guard the same data. The rights of the backend identity cannot be narrowed to the tables a case needs.

**Measure.** The data contract becomes the one term model ([step 1](change-plan-data-and-identity.md#step-1-term-model-v1)), the semantic model reads Gold ([step 3](change-plan-data-and-identity.md#step-3-semantic-model-on-gold)), and each identity gets item Read plus exactly one OneLake security role ([step 4](change-plan-data-and-identity.md#step-4-role-identities-and-onelake-security); O80). The ontology stays until the Fabric IQ review O85 ([Fabric IQ and the pilot ontology](change-plan-data-and-identity.md#fabric-iq-and-the-pilot-ontology-di8)).

### 2.3 Direct Lake on views runs as DirectQuery

**Observation.** The semantic model is set to `directLakeBehavior: automatic` ([`model.tmdl`](../../fabric/semantic-model/PmsAnalytics.SemanticModel/definition/model.tmdl) l. 5). Direct Lake cannot read views, so the view tables of the semantic model and of the ontology run in DirectQuery fallback, and the DAX measures are computed on demand against the current mirror ([ADR-005](../decisions/ADR-005-fabric-onelake-extension.md#negative); [Microsoft Learn: Direct Lake overview](https://learn.microsoft.com/fabric/fundamentals/direct-lake-overview), retrieved 2026-11-26).

**Consequence.** ADR-005 rates the fallback as uncritical for the pilot. Even so, a dashboard figure exists only at query time and is not stored in a table that a case could cite.

**Measure.** Gold metric tables are tables, not views, so the semantic model reads them with Direct Lake on OneLake ([step 2](change-plan-data-and-identity.md#step-2-gold-metric-tables-and-data-state-stamp); [step 3](change-plan-data-and-identity.md#step-3-semantic-model-on-gold)). Direct Lake on OneLake has no DirectQuery fallback, so step 3 sets alerts on the F2 guardrails of 1,000 Parquet files, 1,000 row groups and 300 million rows per table (Microsoft Learn: Direct Lake overview). How Gold is built, as materialized lake views or notebooks, is O78; Direct Lake through a shortcut under a workspace private link is O79.

### 2.4 The freshness gate guards a duplicate

**Observation.** The backend uses Fabric figures only if a watermark check over 10 tables matches exactly ([`fabric_analytics.py`](../../backend/app/fabric_analytics.py) l. 51–52); otherwise Azure SQL computes them, for one of 5 reasons: `uncommitted_changes`, `circuit_open`, `freshness_unknown`, `mirror_stale` or `fabric_error` (l. 43–47). After a Fabric error, a circuit breaker skips Fabric for 60 seconds (l. 40). A heartbeat job rewrites one row so that the freshness display in Power BI and in the Data Agent also works on quiet days; it is off by default, the pilot sets its interval to 300 seconds (decision of 2026-11-23; [Fabric README, setup step 5](../../fabric/README.md#setup-sequence); [Deployment guide, F4](../pilot/installation/README.md#f4-activate-in-three-blocks)), and `FABRIC_REPORT_STALE_SECONDS` adds a tolerance of 300 seconds ([`mirror_heartbeat.py`](../../backend/app/jobs/mirror_heartbeat.py) l. 1–11; [`main.bicep`](../../infra/main.bicep) l. 211–214). On the deployed pilot, only `fabric_error` and `circuit_open` were shown ([Test results 5.2](../evaluation/test-results.md#52-analytics-path-on-the-deployed-pilot)).

**Consequence.** According to the review, the gate is needed only because Fabric delivers figures on the case path that Azure SQL also holds. It guards a duplicate with a circuit breaker and five fallback reasons, three of which were never shown live. The review also counts the heartbeat as part of the gate; as the observation above shows, the heartbeat only feeds the freshness display and does not decide where a figure is computed.

**Measure.** Every Gold table carries a data-state stamp; a stale or missing stamp flags the case, and there is no second computation ([step 2](change-plan-data-and-identity.md#step-2-gold-metric-tables-and-data-state-stamp)). The watermark gate, the heartbeat and their settings go ([What goes away](change-plan-data-and-identity.md#what-goes-away)); mirroring stays. Step 2 is done only when deadlines stay unchanged with Gold unavailable ([ADR-007](../decisions/ADR-007-deadline-clock.md)). An emergency runbook for a Gold outage is an unnumbered open point of the plan ([Open items](change-plan-data-and-identity.md#open-items)).

### 2.5 Three knowledge paths, and hosted calls are not audited

**Observation.** Agents reach knowledge on three paths. Hosted Azure AI Search tools sit in the definitions of the correlation, medical assessment and verifier agents, for example on the index `historical-signals` ([`correlation.yaml`](../../foundry/agents/correlation.yaml) l. 12–16). Hosted knowledge-base tools of type `foundry_iq_knowledge_base` sit in those of the risk, reporting and PSUR agents. The backend tool `search_knowledge_base` has three engines, `kb`, `index` and `local` (`kb_retrieval.py` l. 155), and is switched by `FOUNDRY_IQ_TOOLS_ENABLED` ([`config.py`](../../backend/app/config.py) l. 80). Hosted calls are not auditable, which is why the backend tool exists (`kb_retrieval.py` l. 6–10). The deploy script removes the hosted tools only when `search_knowledge_base` is active, and keeps the index on `historical-signals` unless `FOUNDRY_DISABLE_SEARCH_TOOL` is set (`create_or_update_agents.py` l. 76–80, 207).

**Consequence.** According to the review, hosted calls do not land in the ledger, so a proposal can rest on retrieved text that the case file does not show. Three paths with different audit coverage are also three behaviours to test.

**Measure.** One path per data type: documents only through `search_knowledge_base`, similar cases only through `find_similar_signals`; the hosted tools and `FOUNDRY_DISABLE_SEARCH_TOOL` go ([step 7](change-plan-data-and-identity.md#step-7-foundry-adjustments-and-prompt-protection)). A normative knowledge base without historical signals or precedents replaces the deny list `FORBIDDEN_SOURCES` (`kb_retrieval.py` l. 34–35). Which engines of `FOUNDRY_IQ_RETRIEVAL` stay is *open*. Agents get no rights on Azure AI Search indexes, and the worker runs both tools with Search Index Data Reader (decided on 2026-11-27; [step 4](change-plan-data-and-identity.md#step-4-role-identities-and-onelake-security)). The hosted Azure AI Search tool is not used: without a key it runs with the system-assigned managed identity of the Foundry account, which needs Search Index Data Contributor and Search Service Contributor ([Microsoft Learn: Connect a Foundry IQ (Azure AI Search) index to Foundry agents](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/ai-search), retrieved 2026-11-27), and its calls do not land in the ledger.

### 2.6 Two call paths for agents

**Observation.** Most agents run through the Responses API with a reference to their Foundry agent. `medical_assessment` and `medical_reconciliation` run on `gpt-6.2-astra`, which returns empty output on the Responses API and rejects the reasoning effort there, so they run through Chat Completions without function tools (`profiles.py` l. 13–16; `foundry.py` l. 187–216).

**Consequence.** The two paths behave differently, and each needs its own tests.

**Measure.** One call path, or an exception recorded with its reason in ADR-010 ([step 7](change-plan-data-and-identity.md#step-7-foundry-adjustments-and-prompt-protection)). Whether these agents get tools is settled in an A/B comparison. According to the review, the worker keeps computing the context of the medical agents in advance.

### 2.7 Six switches for data paths

**Observation.** Six on/off switches choose data paths: `FABRIC_ANALYTICS_ENABLED`, `FABRIC_DATA_AGENT_ENABLED`, `FABRIC_DATA_AGENT_OBO_ENABLED`, `FOUNDRY_IQ_TOOLS_ENABLED` and `HISTORICAL_INDEX_LIVE_ENABLED` (`config.py` l. 91, 85, 108, 80 and 60), and `FOUNDRY_DISABLE_SEARCH_TOOL` (`create_or_update_agents.py` l. 207). `FOUNDRY_IQ_RETRIEVAL` and `FABRIC_DATA_AGENT_RETRIEVAL` also choose engines (`config.py` l. 81, 106).

**Consequence.** Six on/off switches allow up to 64 combinations before the engine settings are counted. According to the review, all of them would have to be tested.

**Measure.** Five switches go with the paths they control ([step 2](change-plan-data-and-identity.md#step-2-gold-metric-tables-and-data-state-stamp); [step 7](change-plan-data-and-identity.md#step-7-foundry-adjustments-and-prompt-protection)); `HISTORICAL_INDEX_LIVE_ENABLED` stays for the index of similar cases ([What changes at a glance](change-plan-data-and-identity.md#what-changes-at-a-glance)).

## 3 Too restrictive for investigation

According to the review, the production concept removes the redundancy but cuts agents off from every semantic layer. That is right for decisions and too narrow for analysis, because agents cannot ask follow-up questions.

### 3.1 Agents see only precomputed cuts

**Observation.** According to the review, agents in the production concept never reach a database directly: the case worker offers read-only function tools for master data, time series and a context snapshot from OneLake, scoped to the current case. In the pilot, correlation and risk receive one fixed statistics snapshot ([`tools.py`](../../backend/app/agents/tools.py) l. 242–273; [Data architecture](../pilot/architecture/data-architecture.md#one-statistics-snapshot-for-correlation-and-risk)), and structural context comes only through fixed tools such as `get_product_technical_data` and `search_technical_docs` (`tools.py` l. 321, 331). Whether two cases share a component lot, whether a product change took effect before the event, or whether a CAPA is open for the lot: according to the review, the data for these questions sits in Gold, but agents reach it only through queries written in advance.

**Consequence.** Every new question needs a new worker function and a new release. That hits correlation hardest, where structural context would tell true pairs from false ones ([lesson 3.2](#32-similarity-links-cause-most-false-pairs)).

**Measure.** An investigation track next to the decision track (DI1). Correlation, risk and PSUR reporting may ask their own questions through four typed Data MCP tools on Gold: `describe_model`, `query_metric`, `follow_relationships` and `read_records` ([step 5](change-plan-data-and-identity.md#step-5-data-mcp-proof-of-concept-stage-1)). Correlation gets all four, risk the first three, and PSUR reporting `describe_model` and `query_metric` for aggregates only ([Agents, tools and data after the plan](change-plan-data-and-identity.md#agents-tools-and-data-after-the-plan)). In stage 1 the worker makes every call, within the case scope, with a case ticket, a query budget and an audit record per query. Results are hypotheses until the worker adopts a cited result by its query ID as evidence and a person decides. The Data MCP reads only Gold. Stage 2, in which agents would call the Data MCP with their own agent identity, is not part of the plan; the production change concept lists it as the target path, not released (O88). Its release needs O33, O83, an acceptance test, a demonstrated benefit under O82 and a release decision (O88), and the Data MCP itself would then have to create the snapshots and hashes.

### 3.2 Similarity links cause most false pairs

**Observation.** In evaluation round 2 (runs r7 and r8, 2026-11-21), the precision of correlated case pairs was 27.3% (CI 19.8–35.9) at a recall of 97.2% (TP 35, FP 93, FN 1), *measured* ([Test results 2.9](../evaluation/test-results.md#29-duplicates-spht-and-similar-cases)). Of the 93 false pairs, 84 were [similar-case links](../glossary.md#similar-case-link); the other 9 were same-lot links (4), authority notices (3) and literature (2). Round 1 (run r4) reached 64% at 100% (TP 16, FP 9), recomputed with gold set v1.1.0. Since 2026-11-23 a display threshold of 0.80 filters similar-case links on read. Recomputed on round 2, 30 of the 36 similar-case links at or above 0.80 are correct (83.3%), and 5 correct links below it would no longer be shown, *estimated*; the threshold was chosen on the same data, so this is not an independent measurement.

**Consequence.** According to the review, structural context would tell the pairs apart: a shared component lot, an effective engineering change (ECO) or a supplier change. Today that context reaches the agent only as a fixed snapshot or through a fixed tool.

**Measure.** Step 5a adds a fixed structural check per case on the decision track (DI9, [step 5a](change-plan-data-and-identity.md#step-5a-structural-check-per-case-di9)). The evaluation gate of step 6 compares four arms on the same cases: A without `query_pms_analytics` and with the 0.80 threshold active, as the new baseline (O90); S with the result of the structural check; B with Data MCP tools through the worker in addition; and C with the second analysis round of step 5b in addition ([step 6](change-plan-data-and-identity.md#step-6-evaluation-gate-with-structural-context-arms-a-s-b-and-c)). The synthetic PLM landing zone holds such cases, for example lot GLVR-2025-015 with the temporary deviation `DEV-GLVR-2025-002`, which is effective only for this lot, and lot GLVR-2024-077 as a negative control ([PLM extension](../../extensions/plm/README.md)). The baseline before the 0.80 threshold is pair precision 27.3% (35 of 128, exact 95% CI 19.8–35.9) and recall 97.2% (35 of 36, exact 95% CI 85.5–99.9), *measured*; one more missed pair gives 94.4%, so "recall not lower" alone is not a criterion. Before the first run, O82 fixes the maximum drop in recall that is tolerated, a minimum number of true pairs with structural context, the target hit and false-alarm rates and the test procedure. B is judged against S: precision and recall not lower within the margin of O82 and no more ratings that are too lax ([Test results 2.3](../evaluation/test-results.md#23-error-direction)). If B misses a target, the Data MCP tools stay off for correlation; the structural check of step 5a stays.

### 3.3 Three paths to one number remain

**Observation.** According to the review, the production concept takes the Data Agent and Fabric IQ out of the case path but keeps three paths to one number: Gold for the worker, the semantic model for the PSUR and the Data Agent for the business units. The review also finds two contradictions in the concept of 2026-11-25. Table T10 named a semantic model for agents, while section 4.2 rules out any agent access to OneLake. Section 4.1 had the PSUR aggregate through the semantic model while the worker reads Gold through the SQL analytics endpoint, which leaves open where the binding figure is computed. The [production change concept](../production-architecture/data-and-identity-change-concept.md) takes up these findings in its section 12.1. [Section 12.1](../production-architecture/data-and-identity-change-concept.md#121-reason-and-findings) also names a third contradiction, found by the decision paper on MCP access by agents to satellite systems and not by the review: layer 3 in [section 4.4](../production-architecture/llm-security.md) allowed only read-only function tools that the worker executes itself, and the next sentence allowed internal MCP.

**Consequence.** Three paths can deliver different figures for the same indicator, and a PSUR figure could differ from the one a case decision used.

**Measure.** Every consumer reads the same Gold metric tables ([ADR-012](../decisions/ADR-012-one-metrics-engine-in-gold.md#decision)): the worker for case decisions ([step 2](change-plan-data-and-identity.md#step-2-gold-metric-tables-and-data-state-stamp)), the semantic model for reports and the PSUR ([step 3](change-plan-data-and-identity.md#step-3-semantic-model-on-gold)), and the PSUR agent through `query_metric` ([step 5](change-plan-data-and-identity.md#step-5-data-mcp-proof-of-concept-stage-1)). The Data Agent stays exploratory for the business units and outside the case path (O86). The exception is the rate context of a case, which is not an indicator of the PMS plan: the worker computes it at assessment time on the system of record with `stats.py` (DI13).

## 4 Semantics and Fabric IQ

According to the review, more semantics and freer questions are worthwhile, but in an investigation track of their own and not through today's Fabric IQ tools.

### 4.1 A term model helps, as a contract first

**Observation.** In the benchmark of Sequeda et al., the accuracy of GPT-4 on natural-language questions over an enterprise SQL schema rose from 16% directly on SQL to 54% over a knowledge graph. The study is from 2023 and uses an insurance schema; according to the review, the direction holds, but the size does not carry over. The ontology in Fabric is a preview ([Microsoft Learn: What is ontology (preview)?](https://learn.microsoft.com/fabric/iq/ontology/overview), retrieved 2026-11-27).

**Consequence.** Agents that ask their own questions gain from named entities, keys and relationships. According to the review, the term model should exist first as a contract in the repository and not as a runtime service, because the Fabric IQ tools act only on behalf of a signed-in user ([lesson 4.2](#42-fabric-iq-acts-only-for-a-signed-in-user)).

**Measure.** The data contract, draft 1.0.2, is the term model: entities, keys, relationships, metrics, trust tiers and agent roles, checked by a test ([step 1](change-plan-data-and-identity.md#step-1-term-model-v1); [data contract](../../contracts/README.md)); its sign-off is O81. According to the review, four things follow from the term model: the tool schema of the Data MCP, contract tests for the Gold tables in CI, descriptions and synonyms in the semantic model, and the instructions of a Data Agent for the business units. An import into the Fabric ontology stays an option, not a dependency. Step 6 measures whether the semantics pays off for correlation (O82).

### 4.2 Fabric IQ acts only for a signed-in user

**Observation.** For the ontology and the semantic model, the Fabric IQ tool in Foundry accepts only an incoming Microsoft Entra user context or a separate OAuth session through a managed or custom OAuth app; only the Data Agent endpoint also accepts a direct user or service principal token ([Microsoft Learn: Connect agents to Microsoft Fabric with Fabric IQ](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/fabric-iq), retrieved 2026-11-26). The case pipeline has no signed-in user. In the pilot, the backend calls the Data Agent through `query_pms_analytics` with an app registration; the first test on 2026-11-24 returned 401 "User is not authorized", *observed* ([Limitations](../evaluation/limitations.md#5-preview-dependencies)). On-behalf-of access is off (`main.bicep` l. 210), `query_pms_analytics` is off on the deployed pilot, and the Data Agent proof is PENDING ([Test results 7](../evaluation/test-results.md#7-pending-and-open)).

**Consequence.** The case path cannot use Fabric IQ for the ontology or the semantic model, because there is no user whose rights could apply. An app identity for the Data Agent would need a workspace role, which opens the whole workspace, including the ontology ([ADR-005](../decisions/ADR-005-fabric-onelake-extension.md#negative)).

**Measure.** Fabric IQ stays outside the case path ([Fabric IQ and the pilot ontology](change-plan-data-and-identity.md#fabric-iq-and-the-pilot-ontology-di8)). The hosted `fabric_dataagent` entries go first, before step 2; step 7 then removes `query_pms_analytics` and the app registration ([step 7](change-plan-data-and-identity.md#step-7-foundry-adjustments-and-prompt-protection)). Fabric IQ is reviewed every six months (O85); a Data Agent for the business units is O86.

### 4.3 Compliance boundary and private networking

**Observation.** Microsoft warns that connecting to Fabric IQ may incur costs and that data may be sent outside the Azure compliance boundary ([Microsoft Learn: Connect agents to Microsoft Fabric with Fabric IQ](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/fabric-iq), retrieved 2026-11-26); according to the review, this conflicts with the EU data residency that the production architecture assumes ([Requirements and assumptions](../production-architecture/requirements-and-assumptions.md), section 2.4). Private networking differs per item type: the ontology works only over a tenant private link, the Data Agent over tenant and workspace private links, and the semantic model only over public access (same page). A workspace with semantic models cannot use workspace private links ([Microsoft Learn: Supported scenarios for workspace private links](https://learn.microsoft.com/fabric/security/security-workspace-level-private-links-support), retrieved 2026-11-26). The Data Agent tool in Foundry Agent Service is deprecated from 6 November 2026 and no longer supported from that date; the Fabric IQ tool replaces it ([Microsoft Learn: Use the Microsoft Fabric data agent with Foundry agents](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/fabric), retrieved 2026-11-27; [Microsoft Learn: Consume a data agent in Microsoft Foundry](https://learn.microsoft.com/fabric/data-science/data-agent-foundry), retrieved 2026-11-27). The old experience of the ontology retires on 31 January 2027 ([Microsoft Learn: What is ontology (preview)?](https://learn.microsoft.com/fabric/iq/ontology/overview), retrieved 2026-11-27); which experience `PmsOntology` uses is O91.

**Consequence.** As long as these points hold, Fabric IQ cannot meet the data boundary and the private networking of the production concept.

**Measure.** According to the review, the six-monthly review O85 applies four criteria: the ontology and the semantic model are generally available as a Foundry tool, support sign-in with an agent identity without a person, no longer process data outside the compliance boundary, and are reachable privately. Then the Fabric IQ tool may replace the Data MCP tools; the term model and the metric computation stay. Until then, the pilot ontology stays as it is. In step 3, the semantic model moves to an analysis workspace and reads Gold through a OneLake shortcut, because a workspace with semantic models cannot use workspace private links ([step 3](change-plan-data-and-identity.md#step-3-semantic-model-on-gold)); whether Direct Lake works through the shortcut under a workspace private link is O79.

## 5 Identity and prompt protection

### 5.1 Agent identity is unused for data

**Observation.** According to the review, agents have their own identity in Foundry ([Microsoft Learn: Agent identity concepts in Microsoft Foundry](https://learn.microsoft.com/azure/foundry/agents/concepts/agent-identity), retrieved 2026-11-26), but no data access uses it. All reads run under the identity of the worker, only code (the allowlist) decides which agent may see which data, a fault in the worker would open all of the worker's data to every agent, and the audit does not attribute reads to an agent. In the pilot, the identity of the backend and jobs is workspace Contributor with Read and ReadData ([Fabric add-on (profile F)](../pilot/fabric-add-on.md#4-identities-and-fabric-rights-per-role)).

**Consequence.** Least privilege ends at the worker: the data platform cannot limit what an agent sees, and a read cannot be traced to the agent and the case it served.

**Measure.** Each identity gets item Read plus exactly one OneLake security role, with one managed identity per Data MCP role, `Data.Correlation`, `Data.Risk` and `Data.Metrics`; no token passes from an agent to the data ([step 4](change-plan-data-and-identity.md#step-4-role-identities-and-onelake-security); O80). Every Data MCP query records `agent_id` and `case_id` with its query ID, parameters, data state, row count and hash ([step 5](change-plan-data-and-identity.md#step-5-data-mcp-proof-of-concept-stage-1)); storage and retention of the results is O87. In stage 1, `agent_id` is only the worker's statement, because only the worker's managed identity calls the Data MCP; in stage 2 each read would be attributable to an agent identity through its token. Agent identity in the Standard Agent Setup (O83) matters only for stage 2, which is not released (O88).

### 5.2 Trust follows the field, not the system

**Observation.** According to the review, internal systems also hold text that third parties wrote, such as complaint texts, CRM notes or supplier messages, so the system a field comes from does not tell whether its text can be trusted; Prompt Shields detects attacks in text but does not check where the text came from. Prompt Shields is primarily trained and evaluated on English content ([Microsoft Learn: Content Safety language considerations](https://learn.microsoft.com/azure/ai-services/content-safety/region-availability#language-considerations), retrieved 2026-11-26), and many case texts are German. Foundry guardrails check tool calls and tool responses only as a preview, and not for function tools or MCP ([Microsoft Learn: Intervention points](https://learn.microsoft.com/azure/foundry/guardrails/intervention-points#supported-tools), retrieved 2026-11-26). The pilot checks no text with Prompt Shields yet and does not delimit untrusted text in prompts ([Security and compliance](../pilot/architecture/security-and-compliance.md#threat-model)).

**Consequence.** A tier per system would trust attacker-written text from an internal system. Foundry guardrails do not close the gap for Data MCP results, and the false-block rate of Prompt Shields on German text is unknown.

**Measure.** A trust tier per field, set by the data owner (O84): T0 for structured, typed values with a fixed range, T1 for free text written internally with documented provenance, and T2 for free text written externally or quoting third parties; a field with unknown provenance is T2 ([data contract](../../contracts/README.md#trust-tiers)). Before step 5 returns T1 fields, the prompt protection is in place: the worker checks the T1 and T2 text from its function tools with Prompt Shields, and the Data MCP the T1 text in its own results, in both stages; both delimit the text and apply datamarking. A hit on a T1 field withholds the field and flags the case, and a hit on T2 text sets the case to `AI_FAILED` for manual assessment ([step 7](change-plan-data-and-identity.md#step-7-foundry-adjustments-and-prompt-protection)). API Management is not the check point; its policy `llm-content-safety` is at most an additional layer (O37 in the [open points](../production-architecture/open-points.md)); decided on 2026-11-27. The Data MCP returns no T2 fields, and the false-block rate on German T1 text is measured (O84). The production change concept puts the cost of the check in the worker at €1,683.00 in year 1, 0.41% of the total of the production target architecture, *estimated* ([production change concept](../production-architecture/data-and-identity-change-concept.md)). See also [Hardening before production](../production-architecture/open-points.md#1013-hardening-before-production).

## 6 What is not evidenced yet

- The Data Agent path through the backend is covered only by tests with mock agents; the first test with the app registration returned 401 on 2026-11-24, *observed*, and the proof is PENDING ([Test results 7](../evaluation/test-results.md#7-pending-and-open)).
- Of the five fallback reasons of the freshness gate, only `fabric_error` and `circuit_open` were shown on the deployed pilot ([Test results 5.2](../evaluation/test-results.md#52-analytics-path-on-the-deployed-pilot)).
- The evaluation gate of step 6 has not run, and its targets and margins are O82; the A/B evaluation of Foundry IQ retrieval and Fabric analytics is *open* ([Test results 7](../evaluation/test-results.md#7-pending-and-open)).
- Snapshots with a hash are planned only for Gold values and cited Data MCP results; hashing the rest of an agent's context is not designed yet.
- The false-block rate of Prompt Shields on German text is not measured (O84).
- The pilot change plan has no cost estimate of its own, and the Data MCP is not priced (*open*).
- The benchmark of Sequeda et al. shows the direction of the effect of semantics, not its size for Cohors.
- Measurements with deployed models exist for evaluation round 2 and in the cleanroom follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before any human decision ([Test results 2.16](../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)). Mechanisms added later are covered by tests with mock agents; the follow-up observed only some of them, and every human decision and the remaining mechanisms are not measured with deployed models ([conventions](../README.md#conventions)).

## What stays open

- The open items of the [pilot change plan](change-plan-data-and-identity.md#open-items): O33 and O77 to O121, and one point without a number.
- The decision on direct or worker-mediated MCP access and on the release of stage 2 (O88).
- Which ontology experience `PmsOntology` uses, before the old experience retires on 31 January 2027 (O91).
- A data protection impact assessment (DPIA, GDPR Art. 35) for the Data MCP, covering the audit with case reference and the stored query results (O89 in the [open points](../production-architecture/open-points.md)); it concerns production, regardless of the fictional data of the pilot.

## Sources

- "Cohors – concept revision: data access, agent identity and prompt protection", revision of sections 4.1, 4.2 and 4.4 of the production concept, draft of 2026-11-26, in German; not in this repository.
- "Cohors – MCP access by agents to satellite systems", decision paper, draft of 2026-11-26; not in this repository.
- Microsoft Learn, "Direct Lake overview": [learn.microsoft.com](https://learn.microsoft.com/fabric/fundamentals/direct-lake-overview), accessed 2026-11-26.
- Microsoft Learn, "Data security overview": [learn.microsoft.com](https://learn.microsoft.com/fabric/onelake/security/get-started-security), accessed 2026-11-26.
- Microsoft Learn, "Supported Scenarios for Workspace Private Links": [learn.microsoft.com](https://learn.microsoft.com/fabric/security/security-workspace-level-private-links-support), accessed 2026-11-26.
- Microsoft Learn, "What Is Ontology (Preview)?": [learn.microsoft.com](https://learn.microsoft.com/fabric/iq/ontology/overview), accessed 2026-11-27.
- Microsoft Learn, "Connect agents to Microsoft Fabric with Fabric IQ (preview)": [learn.microsoft.com](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/fabric-iq), accessed 2026-11-26.
- Microsoft Learn, "Consume a data agent in Microsoft Foundry (preview)": [learn.microsoft.com](https://learn.microsoft.com/fabric/data-science/data-agent-foundry), accessed 2026-11-27.
- Microsoft Learn, "Use the Microsoft Fabric data agent with Foundry agents": [learn.microsoft.com](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/fabric), accessed 2026-11-27.
- Microsoft Learn, "Connect a Foundry IQ (Azure AI Search) index to Foundry agents": [learn.microsoft.com](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/ai-search), accessed 2026-11-27.
- Microsoft Learn, "Agent identity concepts in Microsoft Foundry": [learn.microsoft.com](https://learn.microsoft.com/azure/foundry/agents/concepts/agent-identity), accessed 2026-11-26.
- Microsoft Learn, "Intervention points concepts": [learn.microsoft.com](https://learn.microsoft.com/azure/foundry/guardrails/intervention-points), accessed 2026-11-26.
- Microsoft Learn, "Region availability and service limits - Azure AI Content Safety": [learn.microsoft.com](https://learn.microsoft.com/azure/ai-services/content-safety/region-availability), accessed 2026-11-26.
- Microsoft Learn, "How to use structured outputs with Azure OpenAI in Microsoft Foundry Models": [learn.microsoft.com](https://learn.microsoft.com/azure/foundry/openai/how-to/structured-outputs), accessed 2026-11-26.
- Regulation (EU) 2017/745 (MDR), consolidated version of 2026-11-09, Art. 87(3) to (5), 88(1) and Annex III, Section 1(b): [EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:02017R0745-20261109), accessed 2026-11-23.
- ISO 13485:2016, clause 4.2.5, cited by number with own paraphrase.
- Sequeda, J., Allemang, D. and Jacob, B., "A Benchmark to Understand the Role of Knowledge Graphs on Large Language Model's Accuracy for Question Answering on Enterprise SQL Databases", arXiv:2311.07509, 2023: [arxiv.org](https://arxiv.org/abs/2311.07509), accessed 2026-11-26.
- Code and templates of this repository, branch state of 2026-11-26; file and line in each section.

## Related

- [Pilot change plan: data and identity](change-plan-data-and-identity.md): the steps, acceptance criteria and open items behind the measures.
- [ADR-012: One metrics engine in Gold](../decisions/ADR-012-one-metrics-engine-in-gold.md): the decision on the metric computation.
- [Data contract](../../contracts/README.md): entities, keys, metrics, trust tiers and agent roles.
- [Change concept: data and identity architecture](../production-architecture/data-and-identity-change-concept.md): decision items DI1 to DI13 and the open items for production.
- [ADR-005: Fabric and OneLake as the extension layer for external systems](../decisions/ADR-005-fabric-onelake-extension.md): partly superseded by ADR-012.
- [Fabric add-on (profile F)](../pilot/fabric-add-on.md): today's switches, identities and Fabric rights.
- [Data architecture](../pilot/architecture/data-architecture.md): ledger, trend statistics and the analytics layer.
- [Security and compliance](../pilot/architecture/security-and-compliance.md): threat model of the pilot.
- [Open points, section 10.13](../production-architecture/open-points.md#1013-hardening-before-production): what is missing before production.
- [Test results](../evaluation/test-results.md): the measured correlation baseline and the analytics path.
- [Limitations](../evaluation/limitations.md): preview dependencies and what is not built.
