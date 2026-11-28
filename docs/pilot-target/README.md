# Pilot target architecture (concept)

> **Phase:** Pilot target (next planned step) · **Status:** Adopted concept, not implemented, start open · **As of:** 2026-11-28

## What this page answers

- What the pilot looks like after all steps of the pilot change plan: what changes against today, and what stays.
- Which building blocks the target has, and how data flow on the decision track and the investigation track.
- Which identity reaches which data, and where untrusted text is checked before an agent sees it.
- What is not part of the target, what must be in place before go-live, and which points are open.

This page describes the target picture of the pilot: the pilot once the [pilot change plan](change-plan-data-and-identity.md) is carried out. The plan sets the order of the steps, their acceptance criteria and the risks, that is how and when; this page shows the result, that is what. The [production architecture](../production-architecture/README.md) and its [change concept](../production-architecture/data-and-identity-change-concept.md) stay a concept of their own for production operation. Today's pilot is described in [Architecture](../pilot/architecture/README.md). Terms follow the [Glossary](../glossary.md), in particular [case](../glossary.md#case), [agent](../glossary.md#agent), [deterministic core](../glossary.md#deterministic-core), [deadline clock](../glossary.md#deadline-clock), [protective deadline](../glossary.md#protective-deadline), [blinded verifier](../glossary.md#blinded-verifier), [ledger](../glossary.md#ledger), [eval gate](../glossary.md#eval-gate), [similar-case link](../glossary.md#similar-case-link), [trend report](../glossary.md#trend-report) and [Fabric add-on](../glossary.md#fabric-add-on).

> [!IMPORTANT]
> Cohors is a prototype. It is not a medical device and has not been validated under ISO 13485 or IEC 62304. This page is not legal advice. Cases, people, clinics, the manufacturer and its products in the examples are fictional. IMDRF codes and terms, references to the MDR and MDCG guidance (paraphrased) and the MHRA and ANSM excerpts in the connector test fixtures are real public content; see [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).

**Status.** This page is a concept. Nothing in it is implemented; only the data contract ([`contracts/`](../../contracts/README.md)) and its test exist, and they have no effect at runtime. The target is the next planned step of the pilot; the start date is *open*. It is the state after all [steps of the plan](change-plan-data-and-identity.md#steps), 1 to 8 including 5a and 5b, which carry out the decision items DI1 to DI13 of the production change concept and [ADR-012](../decisions/ADR-012-one-metrics-engine-in-gold.md). For DI5 the target covers stage 1 only: the worker calls the Data MCP. Stage 2 is not part of the target. Its release, and whether agents use MCP servers directly or only through the worker, are decided after the production change concept is complete and on its basis (O88); nothing on this page anticipates that decision. [pilot state] marks a rule or behaviour of today's pilot according to ADR, code or agent overview; [assumption] marks a planning assumption that a load test, the business unit or a decision confirms before implementation ([labels](../production-architecture/README.md#labels-in-the-text)). The O-numbers are defined in the [production change concept](../production-architecture/data-and-identity-change-concept.md).

## Why the pilot changes

Today the pilot computes the Art. 88 indicators three times and keeps them equal only with tests and a consistency check, reaches Fabric with workspace rights, checks no untrusted text for prompt attacks, runs hosted search tools whose calls don't appear in the ledger and gives agents only precomputed cuts, so links across lots, components and changes stay hidden. The target closes these gaps with one computation in Gold, item Read plus exactly one OneLake security role per identity, a Prompt Shields check by trust tier, a fixed structural check per case, typed Data MCP tools that the worker runs and a case-independent weekly search.

The findings behind these gaps are in [Lessons learned](lessons-learned.md), in particular [2.1](lessons-learned.md#21-the-art-88-indicators-are-computed-three-times), [2.4](lessons-learned.md#24-the-freshness-gate-guards-a-duplicate), [2.5](lessons-learned.md#25-three-knowledge-paths-and-hosted-calls-are-not-audited), [3.1](lessons-learned.md#31-agents-see-only-precomputed-cuts), [3.2](lessons-learned.md#32-similarity-links-cause-most-false-pairs), [5.1](lessons-learned.md#51-agent-identity-is-unused-for-data) and [5.2](lessons-learned.md#52-trust-follows-the-field-not-the-system).

## Today and target

The step numbers refer to the [steps of the plan](change-plan-data-and-identity.md#steps); the plan compares the same areas in [What changes at a glance](change-plan-data-and-identity.md#what-changes-at-a-glance).

| Building block | Today [pilot state] | Target | Step |
|---|---|---|---|
| Art. 88 indicators | Three computations: `stats.py` (binding), T-SQL views on the mirror and DAX measures in the semantic model, kept equal by tests, a live consistency job and the measure `Consistency Deviations` | One computation in Gold metric tables; `stats.py` is the test oracle in CI | 2, 3 |
| Freshness | A watermark check over 10 tables, a circuit breaker and fallback reasons decide when Azure SQL computes instead of Fabric; a heartbeat keeps the freshness display current | Every Gold table version carries a data-state stamp; a stale or missing stamp flags the case and shows the data state; nothing computes the figures a second time | 2 |
| Case rate context | `stats.py` computes it at run time on Azure SQL for the correlation and risk agents and for the rate criterion of the SPHT check; if it is missing, the check counts the criterion as not met | The worker computes it at assessment time on the system of record with the versioned `stats.py` (DI13); it is not a Gold metric; a missing value is flagged and counts as not evaluated, never as not met (O106) | 2 |
| Term model and semantic layer | Semantic model `PmsAnalytics` on the analytics views, with `SELECT` grants on the 12 objects it reads; ontology `PmsOntology` on 13 further views | The data contract in the repository is the term model; the semantic model reads Gold, only sums and displays, and shows the data state; the ontology stays until O85 | 1, 3 |
| Structural check | Structural context reaches the correlation agent only through fixed worker tools such as `get_product_technical_data` and `search_technical_docs`; every new question needs a new worker function | A fixed, deterministic check per incident case on the decision track; it proposes and doesn't decide (DI9) | 5a |
| Agent data access | Correlation and risk can ask the Fabric Data Agent through the backend tool `query_pms_analytics`; on the deployed pilot the tool is off after a 401 response ([Limitations](../evaluation/limitations.md#5-preview-dependencies)) | Correlation, risk and PSUR reporting request typed Data MCP tools on Gold, and the worker runs them (stage 1); the Data Agent leaves the case path | 5, 7 |
| Second analysis | Each signal is assessed once; a later report doesn't reassess earlier cases, and a re-run resets the review decision of the case ([Agent orchestration](../pilot/architecture/agent-orchestration.md#fail-safe-and-re-run)) | A second round by rule that only tightens, delays no deadline and attaches supplements (DI10) | 5b |
| Case-independent search | PMS plan indicators per family and IMDRF code, and the same-lot rule per case; no search across component lots, suppliers or changes | A weekly job reads exploratory Gold metrics per cohort and writes scan candidates for triage by QA and RA (DI11) | 8 |
| Identity towards Fabric | The identity of the backend and jobs is workspace Contributor with Read and ReadData; an app registration reads the Data Agent, the semantic model and 12 objects | Item Read plus exactly one OneLake security role per identity; one managed identity per Data MCP role; the weekly search has an identity of its own | 4 |
| Untrusted text | No prompt-attack detection, and untrusted text is not delimited ([open point O135](../production-architecture/open-points.md#1013-hardening-before-production)); no Content Safety resource | A trust tier per field; the worker and the Data MCP check free text with Prompt Shields on a dedicated Azure AI Content Safety resource, delimit it and mark it | 1, 5, 7 |
| Knowledge | Three paths: hosted index tools, hosted knowledge-base tools and the audited backend tool `search_knowledge_base`; the identity of the backend and jobs holds Search Index Data Contributor | Documents only through `search_knowledge_base`, similar cases only through `find_similar_signals`; agents hold no index rights, and the worker reads with Search Index Data Reader | 4, 7 |
| Model calls, versions and output | Responses API, and Chat Completions without tools for `medical_assessment` and `medical_reconciliation`; the latest agent version, and a missing agent is created at run time; JSON mode, and function tools with `strict=False` | One call path, or an exception recorded with its reason in ADR-010 (O121); versions pinned from CI with the definition hash in the run record; strict schemas, and the worker still validates | 7 |
| Settings | Six switches for data paths | Five go with the paths they control; `HISTORICAL_INDEX_LIVE_ENABLED` stays | 2, 7 |

## Diagram

![Pilot target architecture](../diagrams/pilot-target-architecture.png)

The diagram shows the target in the style of [today's pilot diagram](../pilot/architecture/pms-pilot-architecture.png), so that both can be compared side by side. Source: [`pilot-target-architecture.drawio`](../diagrams/pilot-target-architecture.drawio), generated by [`generate_pilot_target_architecture.py`](generate_pilot_target_architecture.py); vector version: [`pilot-target-architecture.svg`](../diagrams/pilot-target-architecture.svg).

## Building blocks

| Building block | Role in the target | Runs on | Step |
|---|---|---|---|
| System of record and case API | Cases, decisions, deadlines, snapshots and audit events in ledger tables; the case API is the only write path ([ADR-004](../decisions/ADR-004-ledger-architecture.md)) | Azure SQL; backend in the existing Container Apps environment | – |
| Case worker | Controls the flow on both tracks; computes the case rate context (DI13); runs the structural check, its function tools and the Data MCP calls; checks free text with Prompt Shields; adopts cited results as evidence and stores them as snapshots with a SHA-256 hash | Backend in the existing Container Apps environment | 2, 5, 5a, 5b, 7 |
| Data contract | Term model: entities, keys across system boundaries, relationships, metrics, a trust tier per field, agent roles and the Data MCP section; Gold tests, tool schemas and model descriptions derive from it ([`contracts/`](../../contracts/README.md)) | Repository, checked in CI | 1 |
| Gold | Materialized metric tables, the bridges for the structural check and the exploratory scan table, each with a data-state stamp; a derived copy of the system of record, filled by mirroring and materialization. The PLM landing zone and the synthetic ERP genealogy are loaded for the structural check and the evaluation gate (O117); MES data are a target (O103) | Microsoft Fabric, OneLake | 2 |
| SQL analytics endpoint | Read path to Gold for the worker, the Data MCP and the weekly search; in user identity mode, OneLake security roles govern the reads (O80) | Microsoft Fabric | 4 |
| Semantic model | Sums and displays for reports; no statistic in DAX; every report shows the data state | Power BI semantic model in an analysis workspace, Direct Lake on OneLake through a shortcut (O79) | 3 |
| Data MCP | Four typed read tools on Gold: `describe_model`, `query_metric`, `follow_relationships` and `read_records`. Every call is bound to the case scope and a short-lived case ticket, has a budget per agent step [assumption] and writes an audit record; parameterized queries, no SQL text from a model. OneLake security can't hold the case scope, so it lives in the code of the Data MCP. It checks the free text in its own results with Prompt Shields | Azure Container Apps with internal ingress, in a delegated subnet of its own and therefore in a Container Apps environment of its own; three managed identities | 4, 5 |
| Structural check | Fixed questions per incident case: other cases of the same lot; other finished-goods lots that share a component lot; changes effective for the lot at manufacture; suppliers and supplier changes; open or recent quality actions; failed or near-limit test results; and, as a target, process actuals near or outside their limits. Results are match, link, none or not evaluated; not evaluated never counts as none | Part of the case worker; reads Gold bridges | 5a |
| Second analysis round | Runs by rule after the first pass, in a fixed order, and attaches supplements; no agent chooses the next step | Part of the case worker | 5b |
| Weekly search job | Reads the exploratory scan table weekly, controls the false discovery rate per run and writes scan candidates through the case API; no agent | Container Apps job in the existing Container Apps environment, with a user-assigned managed identity of its own | 8 |
| Azure AI Content Safety | Prompt Shields for the free text that the worker and the Data MCP pass to agents | Dedicated resource in Sweden Central with a private endpoint; called with Microsoft Entra ID | 7 |
| Foundry agents | Propose; they read only through tools that the worker runs; versions pinned from CI; strict tool and output schemas | Microsoft Foundry | 7 |
| Azure AI Search | Indexes for documents, similar cases and precedents | Azure AI Search | 4, 7 |

The weekly search job runs as a Container Apps job in the existing environment because all jobs of the pilot run that way ([`main.bicep`](../../infra/main.bicep) through [`container-job.bicep`](../../infra/modules/container-job.bicep)), the production architecture runs its jobs in Azure Container Apps too ([Shared building blocks](../production-architecture/shared-building-blocks.md)), and no new compute service is added. Unlike today's jobs, which share the identity of the backend, it has a user-assigned managed identity of its own. The Data MCP needs an environment of its own because a delegated subnet serves one Container Apps environment ([Microsoft Learn: Networking in an Azure Container Apps environment](https://learn.microsoft.com/azure/container-apps/networking), accessed 2026-11-27).

## Data flows

### Decision track

The worker controls the flow, as today. For each incident case it computes the case rate context on the system of record with the versioned `stats.py`, after the pipeline has written the IMDRF code and seriousness of the signal being assessed (DI13). It reads both the events and the lot exposure on the system of record, because in the pilot the lot exposure is held there (`pms.lot_exposure`); production receives the exposure from the ERP and the implant registry only through Gold, so there the worker reads it from `fact_exposure` ([production change concept, 12.5](../production-architecture/data-and-identity-change-concept.md#125-one-metrics-engine-in-gold-di3)). It then runs the structural check, passes the agents precomputed context and the results of its function tools, and writes their proposals, the snapshots and the adopted evidence to the system of record. The SPHT check reads the case rate context; the statistics can make a protective deadline stricter, never laxer. A match from the structural check is not a positive SPHT finding and changes no category, deadline or SPHT criterion by itself. The medical verifier receives the case input only: no metrics, no OneLake context and no structural result ([ADR-008](../decisions/ADR-008-blinded-verifier.md)). The deadline clock never reads Gold, and the deadlines already set stay unchanged when Gold is unavailable ([ADR-007](../decisions/ADR-007-deadline-clock.md)). People decide through the case API.

### Investigation track (DI1)

The correlation, risk and PSUR reporting agents may ask their own questions. They request Data MCP tools as function tools; the worker runs each call with the agent and a case ticket, and the Data MCP reads Gold with the managed identity of that agent role (stage 1). Records stay within the case scope, the structural neighbourhood that the structural check sets (O95); beyond it the tools return only metrics and counts. Every result is a hypothesis. Agents cite query IDs, the worker checks each cited result and stores it as a snapshot, and results that no agent cites stay in the audit only. Figures from `query_metric` may be cited as investigation figures with their query ID; they never replace a figure of the case rate context. A person decides. Which agent gets which tool is in [Agents, tools and data after the plan](change-plan-data-and-identity.md#agents-tools-and-data-after-the-plan).

### Second round (DI10)

After the first pass the case enters medical review, as today. The worker starts a second round by rule when it has adopted evidence that links the case to another case, lot, component lot or change, when the structural check reports a match or a link to another case, or when Gold receives a new object in the structural neighbourhood of an open case. The round runs in a fixed order: the structural check again where needed; medical plausibility, a profile of the medical assessment agent that receives the structured fields of the adopted hypothesis but no free-text reasoning of the investigation agents [assumption]; risk with the cluster view; and conservative resolution with SPHT check and deadline guard. It runs alongside medical review and attaches a supplement. It only tightens: a difference to stage 1 reaches the medical reviewer like a dissent of the verifier, with the protective deadline. It creates no precedents, the verifier doesn't run again, and a case gets at most two rounds [assumption]. A decided case receives a review task, never an automatic change (O97). The rule-based round stays within [ADR-002](../decisions/ADR-002-orchestration.md); an amendment records it (O96).

### Weekly search (DI11)

Gold computes an exploratory metric table per cohort (component lot, supplier, part, change before and after its effective date, manufacturing month and, as a target, process-parameter band), with method version and data state. The weekly job reads it, controls the false discovery rate per run and writes scan candidates through the case API; a cohort with stale data is not evaluated. A scan candidate is a record type of its own, not a case, and starts no deadline by itself. QA and RA triage it; candidates with serious incidents go to the [PRRC](../glossary.md#person-responsible-for-regulatory-compliance-prrc) at once. As soon as the manufacturer is aware of a potentially reportable incident, the regular deadlines run, and missing information holds none of them: a manufacturer that is uncertain reports within the deadline anyway, if necessary with an incomplete initial report (MDR Art. 87(6) and (7)). When a candidate with serious incidents makes the manufacturer aware under Art. 87(4) is O99. A weekly report lists new, persisting and rising candidates and feeds the PSR and the [PSUR](../glossary.md#periodic-safety-update-report-psur) as exploratory analyses.

### Trend, reports and PSUR

The trend evaluation reads Gold when a new Gold version is ready, at most as often as a fixed cadence that the freshness contract sets. A breach opens a trend case whose awareness date and deadline start at that moment. While Gold can't be read, no breach is detected; the evaluation is recorded with its data state instead of reporting no breach, and how long it may wait for Gold is O105. The trend report, the PSR, the PSUR and the KPI aggregates read the contract metrics in Gold; which counting rule the PSR and the PSUR follow is O112. Fabric becomes a required part of the trend evaluation under Art. 88 ([ADR-012, Negative](../decisions/ADR-012-one-metrics-engine-in-gold.md#negative)). [Profiles](../pilot/architecture/system-overview.md#deployment-profiles) L and C, which run without Fabric, have no Gold data state and record the trend evaluation as not evaluated; they keep the decision track, the case rate context with `stats.py` (DI13) and the other demo scenarios. The trend scenario of the [demo](../pilot/demo-script.md#next-planned-step-pilot-target-architecture) therefore reaches the trend case only in profile F.

### Knowledge

Documents come only through `search_knowledge_base`, similar cases only through `find_similar_signals`; the worker runs both with Search Index Data Reader. The hosted index and knowledge-base tools are not used, and the Azure AI Search roles of the Foundry project identity go with them. A normative knowledge base without historical signals or precedents replaces the deny list `FORBIDDEN_SOURCES`; which engines `FOUNDRY_IQ_RETRIEVAL` keeps is O120. Only the QA-approved indexing pipeline writes to the indexes `pms-precedents` and `historical-signals`, with a write identity of its own [assumption].

## Identities and rights

| Identity | Reaches in the target | Today [pilot state] | Step |
|---|---|---|---|
| Backend and jobs (`id-pms-apps-<token>`, `id-pms-app` in the diagrams) | The system of record; item Read plus exactly one OneLake security role on Gold, including the bridges of the structural check; Search Index Data Reader; the Content Safety resource | Workspace Contributor with Read and ReadData; Search Index Data Contributor | 4, 7 |
| Jobs that need workspace rights | An identity of their own (O113) | The identity of the backend | 4 |
| Data MCP: `Data.Correlation`, `Data.Risk`, `Data.Metrics` | Three managed identities, each with item Read and exactly one OneLake security role; tokens are not passed through. An app registration defines the three app roles, and the worker's managed identity is its only caller [assumption]. The Data MCP reaches the Content Safety resource | – | 4, 5 |
| Weekly search job | A user-assigned managed identity with item Read and one OneLake security role on the scan tables; it writes only through the case API | – | 4, 8 |
| Index writer | Writes `pms-precedents` and `historical-signals` with an identity of its own [assumption] | The identity of the backend | 4 |
| SQL server, system-assigned | Read and Write on the mirror item, unchanged | Same | – |
| Logic App for Fabric operations | Contributor, for Fabric operations such as `startMirroring`, unchanged | Same | – |
| Foundry project identity | No Azure AI Search roles | Search Index Data Reader and Search Service Contributor for the hosted tools ([`role-assignments.bicep`](../../infra/modules/role-assignments.bicep) l. 184–202) | 7 |
| App registration of the Data Agent | Deleted | Reads the Data Agent, the semantic model and 12 objects | 7 |
| Agents | No rights on the system of record, OneLake, the reporting path or the indexes, and no token for the Data MCP; an inventory of the agent identities in the Foundry project is PENDING (O114) | Their own identity in Foundry, unused for data ([lesson 5.1](lessons-learned.md#51-agent-identity-is-unused-for-data)) | 4 |
| Medical verifier | The case input only; no metrics, no OneLake context, no structural result | Blinded; no correlation result | 5, 5a |
| Medical, RA, QA and PRRC | Decide through the case API; read `pms_ontology` as long as the ontology stays (O85) | Same | 4 |

OneLake security roles replace the `SELECT` grants on the 12 model objects. Admin, Member and Contributor are not governed by OneLake security roles, so the identity of the backend and jobs gives up its workspace Contributor role, and jobs that need workspace rights get an identity of their own ([plan, step 4](change-plan-data-and-identity.md#step-4-role-identities-and-onelake-security)). The SQL analytics endpoint switches to user identity mode, in which SQL roles no longer apply and OneLake security governs the reads ([Microsoft Learn: OneLake security for SQL analytics endpoints](https://learn.microsoft.com/fabric/onelake/security/sql-analytics-endpoint-onelake-security), accessed 2026-11-27); whether managed identities work in this mode as planned is O80. Search Index Data Reader is the role that Learn names for read-only queries ([Microsoft Learn: Connect your app to Foundry IQ (Azure AI Search) using identities](https://learn.microsoft.com/azure/search/search-security-rbac-client-code), accessed 2026-11-27).

## Prompt protection

| Tier | Data | Check before an agent sees it | On a hit |
|---|---|---|---|
| T0 | Structured and typed, with a fixed value range | Schema, type, length and range; no Prompt Shields | Drop the record and log it |
| T1 | Free text written internally, with documented provenance | Prompt Shields; delimited and marked with datamarking | Withhold the field and flag the case |
| T2 | Free text written externally or quoting third parties; a field of unknown provenance is T2 | Prompt Shields; delimited and marked with datamarking | `AI_FAILED` and manual assessment |

The tiers are defined in the [data contract](../../contracts/README.md#trust-tiers); data owners assign them per field (O84). The worker checks the T1 and T2 text from its function tools, and the Data MCP the T1 text in its own results. The Data MCP returns T1 fields only on explicit request and only if the agent role allows it, and never returns T2 text [assumption]. The structural check reads only T0 fields, so no Prompt Shields check applies to it.

Prompt Shields runs on a dedicated Azure AI Content Safety resource in Sweden Central, the region of the pilot ([`main.bicep`](../../infra/main.bicep) l. 25, 28), where Prompt Shields is available for direct use of Content Safety. The resource is connected privately through a private endpoint, and the worker and the Data MCP call it with Microsoft Entra ID under their managed identities (decided on 2026-11-27). API Management is not the check point (O119, decided on 2026-11-27): where it sits in front of model calls, it only routes [assumption], and its policy `llm-content-safety` is at most an additional layer (O37 in the [open points](../production-architecture/open-points.md)). The pilot has no API Management and no Content Safety resource today [pilot state].

Cohors runs the check in its own code because Foundry guardrails close only part of the gap. Tool-call and tool-response checks are preview and don't support function tools or MCP ([Microsoft Learn: Intervention points concepts](https://learn.microsoft.com/azure/foundry/guardrails/intervention-points#supported-tools), accessed 2026-11-27), and the Data MCP tools reach agents as function tools. Spotlighting and groundedness detection aren't supported for agents ([Microsoft Learn: Guardrails and controls overview](https://learn.microsoft.com/azure/foundry/guardrails/guardrails-overview), accessed 2026-11-27), and spotlighting in Prompt Shields is preview and only available for models used through Chat Completions ([Microsoft Learn: Prompt Shields](https://learn.microsoft.com/azure/ai-services/content-safety/concepts/jailbreak-detection), accessed 2026-11-27). Prompt Shields is primarily trained and evaluated on English content ([Microsoft Learn: Content Safety language considerations](https://learn.microsoft.com/azure/ai-services/content-safety/region-availability#language-considerations), accessed 2026-11-27), and many case texts are German, so the false-block rate on German text is measured before T1 fields are released (O84).

## What stays

- The system of record in Azure SQL with ledger tables, and the case API as the only write path ([ADR-004](../decisions/ADR-004-ledger-architecture.md)).
- The decision track: the worker controls the flow, and agents read only through tools that the worker runs ([lesson 1.1](lessons-learned.md#11-the-worker-stays-the-only-tool-runner)).
- The human gates: agents propose, people decide ([ADR-003](../decisions/ADR-003-human-in-the-loop.md)).
- The deadline clock, independent of Fabric ([ADR-007](../decisions/ADR-007-deadline-clock.md)); missing information holds no deadline (MDR Art. 87(6) and (7)).
- The blinded medical verifier ([ADR-008](../decisions/ADR-008-blinded-verifier.md)).
- `stats.py`, as the test oracle and, for the case rate context, as the method library of the worker (DI13).
- Mirroring of Azure SQL into Fabric, and its schedule ([`fabric-schedule.bicep`](../../infra/modules/fabric-schedule.bicep)).
- `search_knowledge_base` and `find_similar_signals`.
- The ontology `PmsOntology` on its 13 views, until the Fabric IQ review (O85).
- The limit of 8 tool rounds, and 6 for literature screening.

## Not part of the target

- **Stage 2.** Agents calling the Data MCP directly with their own agent identity ([Microsoft Learn: Agent identity concepts in Microsoft Foundry](https://learn.microsoft.com/azure/foundry/agents/concepts/agent-identity), accessed 2026-11-27) are not released. Whether agents use MCP servers directly or only through the worker, including live access to satellite systems and write access, is open (O88).
- **Fabric IQ and the Data Agent in the case path.** Fabric IQ stays outside the case path (DI8): for the ontology and the semantic model it acts only for a signed-in user, and the case pipeline has none ([lesson 4.2](lessons-learned.md#42-fabric-iq-acts-only-for-a-signed-in-user)). The Data Agent tool in Foundry Agent Service is deprecated and no longer supported from 6 November 2026; the Fabric IQ tool, in preview, replaces it. The hosted `fabric_dataagent` entries are removed first, before step 2, and `query_pms_analytics` goes in step 7. A Data Agent for the business units is O86, and which ontology experience `PmsOntology` uses is O91.
- **An agent for scan candidates.** An agent dossier for a scan candidate needs a benefit shown in the evaluation gate and a decision of its own (O102).
- **Fabric only.** The system of record stays in Azure SQL, in the pilot and in production; the switch to Fabric only was rejected ([ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md)).
- **Production.** The [production architecture](../production-architecture/README.md) and its change concept remain a concept of their own.

## Before go-live

The plan names three open items as prerequisites for go-live, and the eval gate decides which parts of the investigation track are switched on.

- **O105.** An emergency runbook for a Gold outage, including how long a trend evaluation may wait for Gold.
- **O106.** How a rate criterion is handled that can't be evaluated because the worker computation of the case rate context fails. Today a missing rate context counts silently as a criterion that is not met [pilot state]: the pipeline sets a failed snapshot to `None` ([`pipeline.py`](../../backend/app/services/pipeline.py) l. 620–625), the SPHT check then takes the statistics of the risk agent (l. 658–662), and `_rate_signal` returns `False` when a value is missing ([`spht.py`](../../backend/app/services/spht.py) l. 40–44). In the target the criterion is recorded as not evaluated, never as not met. Whether it then counts as open, with the protective deadline until the medical reviewer decides, or only flags the case, RA and QA decide.
- **O110.** Snapshots with a hash for the rest of what an agent sees: the case context from the worker and the results of its function tools. Snapshots of Gold values and of cited Data MCP results are part of steps 2 and 5.
- **Eval gate** ([ADR-010](../decisions/ADR-010-model-selection-and-eval-gate.md); [step 6](change-plan-data-and-identity.md#step-6-evaluation-gate-with-structural-context-arms-a-s-b-and-c)). Four arms run on the same cases: A, the baseline with the display threshold for similar-case links; S, A plus the structural check; B, S plus the Data MCP tools; C, B plus the second round. If B misses a target, the Data MCP tools stay off for correlation, while the structural check and the weekly search stay. If C misses a target, the second round stays off, while the links that the structural check attaches to earlier open cases stay. Targets and margins are O82.

## Assumptions (T-A)

Reserved. The pilot target has no numbered assumptions of its own yet, and none are invented here. Where this page or the [plan](change-plan-data-and-identity.md) relies on a planning assumption, the text marks it [assumption] at that place. The case assumption [C-A1](../case-study/README.md#assumptions-c-a) holds for every phase. All registers: [phase register](../decisions/phase-register.md#assumptions-by-phase).

## Open points

| Area | Open items |
|---|---|
| Data contract | O81 sign-off; O84 trust tier per field and false-block rate on German text; O94 how the next minor version of the contract differs from the current one; O118 status values beyond `draft` |
| Gold and data-state stamp | O77 rounding rule; O78 materialized lake views or notebooks, refresh cadence and sizing; O104 change counters; O109 Delta retention against snapshots; O111 migration that drops the heartbeat table; O112 counting rule of the periodic reports and an FSCA metric; O117 loading PLM and ERP data into Gold |
| Case rate context | O106, a prerequisite for go-live; O107 is closed and O108 no longer applies (DI13) |
| Semantic model | O79 Direct Lake through a shortcut under a workspace private link |
| Identities and OneLake security | O80 managed identities in user identity mode; O113 jobs that need workspace rights; O114 inventory of the agent identities; O115 is decided (no index rights for agents) |
| Data MCP | O87 storage and retention of results; O89 data protection impact assessment, which also covers the weekly search; O95 case scope as structural neighbourhood; O110, a prerequisite for go-live |
| Structural check | O92 checks, result values, which links reach the reviewer and the owner of the method version; O93 mapping from IMDRF codes to hazards; O103 MES as a source |
| Second round | O96 triggers, maximum rounds, the plausibility profile and the amendment of ADR-002; O97 supplements to decided and reported cases |
| Eval gate | O82 targets and margins; O90 new baseline with the display threshold; O100 synthetic data for the scenarios; O101 physician's expected judgement; O116 pair metrics |
| Weekly search | O98 cohorts, reference, method, level, minimum count and spread, and cadence, as part of the PMS plan; O99 awareness under Art. 87(4); O102 agent dossier; O89 |
| Prompt protection | O84; O119 is decided (worker and Data MCP check); O37 API Management as an additional layer |
| Foundry | O85 Fabric IQ review; O86 Data Agent for the business units; O91 ontology experience; O120 engines of `FOUNDRY_IQ_RETRIEVAL`; O121 medical stages on the Responses API |
| Operations | O105, a prerequisite for go-live |
| Stage 2 | O88, with O33 and O83 as preconditions; not part of the target |

Open point without an item number: which identity writes `pms-precedents` and `historical-signals`, so that the worker keeps only Search Index Data Reader; the target is an identity of its own for these writes [assumption] (step 4). The [plan](change-plan-data-and-identity.md#open-items) lists this point without a number as well.

## Sources

- Microsoft Learn, "What is Azure AI Content Safety?": [learn.microsoft.com](https://learn.microsoft.com/azure/ai-services/content-safety/overview#security), accessed 2026-11-27.
- Microsoft Learn, "Prompt Shields in Azure AI Content Safety": [learn.microsoft.com](https://learn.microsoft.com/azure/ai-services/content-safety/concepts/jailbreak-detection), accessed 2026-11-27.
- Microsoft Learn, "Region availability and service limits - Azure AI Content Safety": [learn.microsoft.com](https://learn.microsoft.com/azure/ai-services/content-safety/region-availability), accessed 2026-11-27.
- Microsoft Learn, "Configure Virtual Networks for Foundry Tools": [learn.microsoft.com](https://learn.microsoft.com/azure/ai-services/cognitive-services-virtual-networks), accessed 2026-11-27.
- Microsoft Learn, "Networking in an Azure Container Apps Environment": [learn.microsoft.com](https://learn.microsoft.com/azure/container-apps/networking), accessed 2026-11-27.
- Microsoft Learn, "Jobs in Azure Container Apps": [learn.microsoft.com](https://learn.microsoft.com/azure/container-apps/jobs), accessed 2026-11-27.
- Microsoft Learn, "OneLake Security for SQL analytics endpoints": [learn.microsoft.com](https://learn.microsoft.com/fabric/onelake/security/sql-analytics-endpoint-onelake-security), accessed 2026-11-27.
- Microsoft Learn, "OneLake table, column, and row-level security": [learn.microsoft.com](https://learn.microsoft.com/fabric/onelake/security/table-column-row-security), accessed 2026-11-27.
- Microsoft Learn, "Direct Lake overview": [learn.microsoft.com](https://learn.microsoft.com/fabric/fundamentals/direct-lake-overview), accessed 2026-11-27.
- Microsoft Learn, "Connect your app to Foundry IQ (Azure AI Search) using identities": [learn.microsoft.com](https://learn.microsoft.com/azure/search/search-security-rbac-client-code), accessed 2026-11-27.
- Microsoft Learn, "Intervention points concepts": [learn.microsoft.com](https://learn.microsoft.com/azure/foundry/guardrails/intervention-points), accessed 2026-11-27.
- Microsoft Learn, "Guardrails and controls overview in Microsoft Foundry": [learn.microsoft.com](https://learn.microsoft.com/azure/foundry/guardrails/guardrails-overview), accessed 2026-11-27.
- Microsoft Learn, "Connect agents to Microsoft Fabric with Fabric IQ (preview)": [learn.microsoft.com](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/fabric-iq), accessed 2026-11-27.
- Microsoft Learn, "Use the Microsoft Fabric data agent with Foundry agents": [learn.microsoft.com](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/fabric), accessed 2026-11-27.
- Microsoft Learn, "Agent identity concepts in Microsoft Foundry": [learn.microsoft.com](https://learn.microsoft.com/azure/foundry/agents/concepts/agent-identity), accessed 2026-11-27.
- Regulation (EU) 2017/745 (MDR), Art. 87(4), (6) and (7) and Art. 88(1), cited by number with own paraphrase.
- Code and templates of this repository, branch state of 2026-11-27; file and line in each section.

## Related

- [Pilot change plan: data and identity](change-plan-data-and-identity.md): order of the steps, acceptance criteria, risks and open items.
- [ADR-012: One metrics engine in Gold](../decisions/ADR-012-one-metrics-engine-in-gold.md): the decision the target carries out, with the exception DI13.
- [Data contract](../../contracts/README.md): entities, metrics, trust tiers and agent roles.
- [Lessons learned](lessons-learned.md): the findings behind the plan.
- [Change concept: data and identity architecture](../production-architecture/data-and-identity-change-concept.md) and [Production architecture](../production-architecture/README.md): the separate concepts for production operation.
- [Architecture](../pilot/architecture/README.md): today's pilot, with the [pilot diagram](../pilot/architecture/pms-pilot-architecture.png).
- [Fabric add-on (profile F)](../pilot/fabric-add-on.md): today's optional Fabric paths and their rights.
- [Demo script: next planned step](../pilot/demo-script.md#next-planned-step-pilot-target-architecture): what the target changes in the demo.
- [Open points, section 10.13](../production-architecture/open-points.md#1013-hardening-before-production): what today's pilot still lacks before production.
