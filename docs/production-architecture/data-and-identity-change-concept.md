# Change concept: data and identity architecture

> **Phase:** Production (target) · **Status:** Adopted concept, not implemented · **As of:** 2026-11-28 · **Part of:** [production architecture concept](README.md), section 12

## What this page answers

- Which findings on data access, agent identity and prompt protection lead to this change, and which principles stay as they are.
- How agents can ask free questions without writing queries: two tracks, an internal Data MCP with four typed tools and a data contract as code.
- Where the metrics are computed, how Gold is materialized and served, and how OneLake security and the Agent ID work together.
- Which decisions (DI1 to DI13), steps, risks and open points follow, and which sections of the concept change.
- How a fixed structural check per case, a conditional second round and a case-independent weekly search find hidden links (sections 12.18 to 12.27, addendum 1).

## 12.1 Reason and findings

The review "Cohors – concept revision: data access, agent identity and prompt protection" (draft of 2026-11-26, not in the repository) examined the pilot and this concept. Its findings are recorded in the [lessons learned](../pilot-target/lessons-learned.md) of the prototype. This page draws the consequences for the production architecture; the [pilot change plan](../pilot-target/change-plan-data-and-identity.md) describes the changes to the pilot.

- **The decision track is right.** The case worker selects the data for each case step, checks its data state against the freshness contract and stores it with a hash as a context snapshot ([ADR-005](../decisions/ADR-005-fabric-onelake-extension.md) D3 and D5). This stays.
- **For analysis, it is too narrow.** Agents see only the extracts that the worker selects in advance. The correlation agent can't check whether two cases share a component lot, whether a design change was effective before the event or whether a CAPA is open.
  - In evaluation round 2 (runs r7 and r8 of 2026-11-21, 86 cases), its pair precision was 27.3 % (35 of 128 pairs, 95 % confidence interval 19.8–35.9 %) at a recall of 97.2 % (35 of 36 true pairs, 95 % confidence interval 85.5–99.9 %), with 93 false positives and 1 false negative [pilot measurement]. Both intervals are exact (Clopper-Pearson); one more missed pair would lower the recall to 94.4 %.
  - 84 of the 93 false pairs (90.3 %) were SIMILAR_CASE links.
  - The runs predate the display threshold of 0.80 for SIMILAR_CASE links, decided on 2026-11-23. The A/B test therefore starts from a new baseline with the threshold (O90). Before it runs, QA fixes the tolerance by which recall may drop, the minimum number of true pairs with structural context and the test procedure (O82). "Recall not lower" alone isn't a criterion: with the 36 true pairs of round 2, a single missed pair changes the recall by 2.8 percentage points.
- **The data layer duplicates work.**
  - The MDR Art. 88 metrics are computed three times: in Python (`stats.py`, authoritative), in T-SQL views and in DAX measures. A consistency check compares them at runtime, and Python and DAX already round ties differently.
  - Two view sets (`pms_analytics`, `pms_ontology`) and two semantic models (PmsAnalytics and the preview model PmsOntology) describe the same domain model twice.
  - PmsAnalytics uses Direct Lake on SQL over non-materialized views. According to Learn, such queries fall back to DirectQuery, so the advantage of Direct Lake doesn't take effect.
  - Agents reach knowledge in three ways: the hosted AI Search tool, a Foundry IQ knowledge base via MCP and the backend search with fallback levels. The hosted calls don't appear in the ledger.
  - Agents are called in two ways: through the Responses API with `agent_reference`, and through Chat Completions without tools in the medical stages.
- **The concept of 2026-11-25 contradicted itself in two places.** The replacement texts resolve both (section 12.16).
  - Table T10 (D1, now in the [rejected design variant](../rejected-designs/fabric-only/comparison-and-recommendation.md)) named a semantic model "for agents", while [section 4.2](identity-and-agent-365.md) excluded OneLake access by agents.
  - [Section 4.1](onelake-integration.md) took the PSUR aggregates from the semantic model, while the worker read Gold through the SQL analytics endpoint.
- **A third contradiction doesn't come from the review.** The decision paper "Cohors – MCP access by agents to satellite systems" (draft of 2026-11-26, not in the repository; section 12.12) found it in the concept of 2026-11-25. Layer 3 in [section 4.4](llm-security.md) allowed only read-only function tools that the worker executes itself, and the next sentence allowed internal MCP with `allowed_tools`. The worker doesn't execute a Foundry MCP tool and can't check its results in advance. The replacement text of section 4.4 resolves this.
- **The Agent ID is unused for data.** No agent reads data with its Agent ID. Reads run under the identity of the worker or, with the hosted AI Search tool, according to Learn under a key or the managed identity of the Foundry account or project (section 12.7). Which agent may see which data is defined only in code, and the audit can't attribute a read to an agent.
- **The pilot Data Agent.** correlation and risk_criticality query the Fabric Data Agent through the tool `query_pms_analytics`, for aggregates only. It has been tested only with mocks [pilot state].

The revision adds one building block, the Data MCP, and removes several (section 12.13). What becomes free is the question, not the query language: agents ask through typed tools, and no agent writes SQL.

**Unchanged.**

- People make every regulatory decision, and the EUDAMED gateway remains the only way out ([ADR-003](../decisions/ADR-003-human-in-the-loop.md), [rule 2](requirements-and-assumptions.md)).
- Deadlines, workflow, rules and statistics stay deterministic ([rule 3](requirements-and-assumptions.md)).
- No running deadline depends on Fabric. Detection of trend exceedances depends on Fabric ([ADR-012](../decisions/ADR-012-one-metrics-engine-in-gold.md), D4 partly met). Stale data is never used silently (ADR-005 D5).
- The medical verifier stays blinded ([ADR-008](../decisions/ADR-008-blinded-verifier.md)).
- Fabric IQ stays outside the case path (section 12.9).

## 12.2 Two tracks (DI1)

Data access splits into a fixed decision track and a free but bounded investigation track. Both use the same data contract, the same Gold tables and the same metrics engine.

- **Decision track.** It supplies the data on which a decision rests.
  - The case worker reads Gold through the SQL analytics endpoint in user identity mode, with its own managed identity. A OneLake security role defines which tables, rows and columns it sees.
  - It checks the data-state stamp against the freshness contract (D5) and stores the data as a snapshot with SHA-256 and the Delta table version (D3).
  - signal_intake, medical_assessment, medical_reconciliation, regulatory_reporting and literature_screening work only on this track. medical_verifier receives no OneLake context ([ADR-008](../decisions/ADR-008-blinded-verifier.md)).
- **Investigation track.** correlation, risk_criticality and regulatory_reporting_psur may also ask the Data MCP their own questions (section 12.3).
  - Their results are hypotheses with evidence. They enter the case file only when the worker adopts the evidence and checks query ID, hash and data state.
  - A hypothesis is confirmed with the method of the PMS plan, and people assess it ([rule 2](requirements-and-assumptions.md)).

![Two tracks of data access: the system of record, PLM metadata, ERP, QMS and LIMS deliver into Bronze, Silver and materialized Gold in OneLake; the metrics engine and the data-state stamp belong to Gold; on the decision track the case worker reads Gold through the SQL analytics endpoint in user identity mode and stores snapshots in the case file; on the investigation track the Data MCP reads the same endpoint for the Foundry agents and audits every query; the semantic model on Direct Lake on OneLake and the Data Agent serve the business units; the data contract spans all components](diagrams/11-two-tracks.png)

*Diagram 11 – Two tracks of data access on one data contract. Source: [11-two-tracks.drawio](diagrams/11-two-tracks.drawio), [SVG](diagrams/11-two-tracks.svg).*

## 12.3 Data MCP

The Data MCP is an internal MCP server on Azure Container Apps, with internal ingress only and in its own subnet delegated to Container Apps. It reads only Gold. It accepts no SQL text and builds parameterized queries itself from the tool parameters and the data contract.

**Table T15 – Tools of the Data MCP**

| Tool | Purpose | Inputs | Limits [assumption] |
|---|---|---|---|
| `describe_model` | the part of the data contract released for the calling role: entities, fields, relationships, metrics, allowed filters and the contract version | entity (optional) | released parts only |
| `query_metric` | values from the Gold metric tables | metric, dimensions, filters, period | defined metrics only, no computation of its own |
| `follow_relationships` | follows declared relationships, e.g. case → lot → component lot → further cases | start object, path of relationship types | depth ≤ 3, ≤ 200 objects |
| `read_records` | records of one entity with a filter | entity, fields, filter | ≤ 50 rows per call, case scope only |

- **Case scope.** The product family, lots and period of the current case. Beyond the case scope, the tools return only metrics and counts. Section 12.22 extends it to the structural neighbourhood of the case.
- **Budget per agent step.** At most 12 queries, 500 rows and 30 s per query [assumption]. The limit of eight tool rounds still applies ([rule 6](requirements-and-assumptions.md)). When the budget is used up, the Data MCP rejects further queries, and the agent answers with what it has.
- **Audit per query.**
  - Every query gets a query ID.
  - The Data MCP logs the Agent ID, case ID, trace ID, tool, parameters, data state, row count and the SHA-256 of the result, and it stores the result. Where and for how long is open (O87).
- **Adoption by the worker.** Agents cite query IDs in their JSON output. The worker fetches the stored result, verifies the hash and the data state and stores the result as a snapshot (D3). Queries that the worker doesn't adopt stay in the audit only.
- **Free text.** Free-text fields (tiers T1 and T2, section 12.8) are returned only on explicit request and only if the role allows it.
  - Before returning them, the Data MCP checks them itself with Prompt Shields, in both stages, and marks them with delimiters and datamarking (Spotlighting). The worker checks the free text from its own function tools in the same way. API Management isn't the check point: the call to Prompt Shields may run through the dedicated API in API Management ([section 4.4](llm-security.md)) [assumption], which only routes it. The policy `llm-content-safety` stays an additional layer whose use the load test decides (O37).
  - The tool-response guardrails of Foundry are in preview and only complement this check.
  - Contract v1 returns no T2 text through the Data MCP [assumption].

## 12.4 Data contract as code (DI2)

The domain model (the ontology) becomes a versioned, machine-readable contract in the repository: [`contracts/cohors-data-contract.yaml`](../../contracts/cohors-data-contract.yaml). Changes go through a pull request with four-eyes review. The contract version is part of every snapshot and audit entry [assumption].

- **Basis.** The 13 views of `pms_ontology`, the canonical model of the pilot and target entities for the satellite systems. The pilot draft (version 1.0.0 of 2026-11-26) describes 24 Gold tables and 26 relationships [pilot state].
- **Per entity.** Key, source, Gold table, fields with type and trust tier, owner and freshness contract [assumption]. Read rights are not set per entity but per agent role, in the section `agent_roles` of the contract (table T18 in section 12.7).

**Table T16 – Core entities of the data contract**

| Entity | Key | Source | Gold table | Tier |
|---|---|---|---|---|
| Product | UDI-DI, Basic UDI-DI | ERP, master data | `dim_product` | T0 |
| Lot | lot number and UDI-DI | ERP | `dim_lot` | T0 |
| Component lot, supplier | material and lot, supplier ID | ERP | `dim_component_lot`, `dim_supplier` | T0 |
| Change | number, revision, effective date | PLM, metadata only (D6) | `dim_change` | T0; change text T1 |
| Signal, case | signal ID, case ID | SoR, pseudonymised | `fact_signal`, `fact_case` | T0; report text T2, not in Gold |
| IMDRF code | code with annex A to G; the pilot seed holds annexes A, E and F | versioned catalogue ([rule 9](requirements-and-assumptions.md)) | `dim_imdrf` | T0 |
| Complaint, CAPA | complaint ID, CAPA ID | QMS | `fact_complaint`, `dim_capa` | T0; description T2 |
| Test result | test ID | LIMS | `fact_test_result` | T0; comment T1 |
| Exposure | UDI-DI, country, month | ERP, implant registry | `fact_exposure` | T0 |
| Report | report ID | SoR | `fact_report` | T0 |
| MDR Art. 88 trend metric | product, period, method version | metrics engine | `kpi_trend_art88` | T0 |

- **Relationships.** The contract declares the relationships that `follow_relationships` may follow, among them `case_concerns_lot`, `lot_contains_component_lot`, `component_lot_supplied_by`, `change_effective_for_product` (with `effective_from`), `case_coded_with_imdrf_code`, `imdrf_code_child_of` and `complaint_leads_to_capa`. `case_similar_to_case` applies only from a similarity of 0.80 ([rule 4](requirements-and-assumptions.md)) and can't be followed in the pilot draft.
- **Derived artefacts.** The tool schemas of the Data MCP, the Gold contract tests, the descriptions and synonyms of the semantic model, the agent instructions and Data Agent instructions, and the Gold documentation follow from the contract [assumption]. The contract lists them with the status "Described for release 1.0.1, not generated." [pilot state]; the pilot change plan sets which of them are generated first.
- **Ontology in Fabric.** The contract can be imported into a Fabric IQ ontology as RDF/OWL if section 12.9 ever allows that.
- **Why a contract.** In a benchmark on an enterprise SQL database, GPT-4 answered 16 % of the questions correctly zero-shot on SQL and 54 % over a knowledge graph of the same data (Sequeda, Allemang and Jacob 2023, arXiv:2311.07509; [section 11.2](sources-and-icons.md)). That is no promise for Cohors; the A/B test in the evaluation gate (step 6 of section 12.15) measures the effect (O82).

## 12.5 One metrics engine in Gold (DI3)

[ADR-012: One metrics engine in Gold; every consumer reads the same metric tables](../decisions/ADR-012-one-metrics-engine-in-gold.md) records the decision for the pilot and for this concept.

- The MDR Art. 88 metrics are computed exactly once, in Gold, with the method and threshold from the versioned PMS plan. The metric tables hold numerator, denominator, rate, threshold, threshold result, method version and data state.
- The case worker, the Data MCP, the semantic model, the reports and the Data Agent read the same tables. The only exception is the case rate context, which isn't a PMS plan indicator: the worker computes it at assessment time on the system of record, with `stats.py` (DI13, section 12.25). It counts the signals on the system of record and reads the exposure from Gold `fact_exposure`, whose data state it checks against the freshness contract; the statistics snapshot names both sources, the system of record with its data state and `fact_exposure` with its Delta table version. The exposure isn't copied into the system of record, and nothing is written from Gold to the system of record. If this computation fails, or the exposure is missing or stale, the rate criterion of the SPHT check counts as not evaluated, never as not met (O106).
- The semantic model contains no domain logic. Its measures only sum numerators and denominators and display the values. Evaluations at levels that the PMS plan doesn't cover are marked as exploratory.
- `stats.py` stays as the reference and test oracle in CI: on fixed test data, both calculations must agree under the agreed rounding rule (O77). The consistency check of the pilot becomes a test, and the DAX re-implementation and the reconciliation gate are removed.
- **Gold unavailable or stale.** There is no silent switch to another calculation. The case continues with a flagged data state (D4, D5). The deadline clock and the request for missing information under MDR Art. 87(6) and (7) never wait for Gold. An emergency calculation is allowed only per runbook and is flagged as such [assumption].
- The capacity pause of the pilot is only a cost measure; production doesn't need it.

## 12.6 Gold, Direct Lake on OneLake and OneLake security (DI4)

The lakehouse and Direct Lake are not alternatives. The lakehouse stores the Delta tables, and Direct Lake is a storage mode of the semantic model.

- **Gold is materialized.** Gold consists of Delta tables, built as materialized lake views in Spark SQL (GA; PySpark Preview, full refresh only) or with notebooks (O78). For storage, access and security, materialized lake views behave like lakehouse tables. Under workspace-level Private Link, their refresh is in preview ([section 9](ga-preview-status.md)); the refresh path is therefore part of O78.
- **Semantic model on Direct Lake on OneLake (GA†).**
  - There's no DirectQuery fallback, and OneLake security applies. The framing time is part of the freshness contract.
  - On F64, the guardrails are 1.5 billion rows and 5,000 Parquet files per table. Beyond them, the refresh fails instead of falling back.
  - The model and the data must be in the same region. Shortcuts are allowed, so the model in the "Analytics" workspace reads Gold through a shortcut (O79, replaces O28).
  - Bidirectional relationships don't work with OneLake security row filters, and calculated tables and columns are in preview. The model doesn't use them [assumption].
- **Private networking.** Workspaces with workspace-level Private Link don't support semantic models. The case worker and the Data MCP therefore use the SQL analytics endpoint in the private workspace. The model serves reports, the PSUR tables and the Data Agent of the business units.
- **OneLake security in user identity mode (GA).** The SQL analytics endpoint passes the identity of the caller to OneLake, so OneLake security roles decide on tables, rows and columns for every reader.
  - Switching the mode makes all SQL analytics endpoints of the workspace temporarily unavailable and cancels running and queued queries. After the switch, cached queries can return results of the previous security state for up to one hour. The switch happens once before go-live, in a maintenance window.
  - Security sync doesn't work when the lakehouse owner is a service principal; ownership goes to a user or group account (O80). The owner must also be Admin, Member or Contributor of the workspace; otherwise OneLake security isn't applied to the SQL analytics endpoint.
  - A change to a OneLake security role takes up to 5 minutes to reach the SQL analytics endpoint. Token caching of 30 to 60 minutes applies only in delegated mode, which the target doesn't use.
  - Sources on Learn: [fabric/onelake/security/sql-analytics-endpoint-onelake-security](https://learn.microsoft.com/en-us/fabric/onelake/security/sql-analytics-endpoint-onelake-security) and [fabric/onelake/security/troubleshoot-onelake-security-for-sql-analytics-endpoints](https://learn.microsoft.com/en-us/fabric/onelake/security/troubleshoot-onelake-security-for-sql-analytics-endpoints), both as of 2026-11-21, retrieved 2026-11-27.
- **Data-state stamp.** Each Gold data product carries a stamp with source, last applied change state, materialization time, schema version and row count [assumption]. The worker checks it against the freshness contract. Mirroring health stays in [section 4.3](monitoring.md).
- **What the stamp replaces.** The stamp and the freshness contract replace the freshness gate of the pilot: reconciliation of ten tables, comparison of row counts and change counts, a heartbeat every 300 s (pilot setting; off by default in the code), a circuit breaker with five fallback reasons and recomputation on Azure SQL [pilot state].

**Table T17 – Storage modes of the semantic model**

| Aspect | Direct Lake on SQL (pilot) | Direct Lake on OneLake (target) | Import |
|---|---|---|---|
| Source | one item with a SQL analytics endpoint, views included | Delta tables of one or more items, shortcuts included | any source, copied |
| SQL views | only with DirectQuery fallback | non-materialized views not supported; materialized lake views work | possible |
| DirectQuery fallback | yes | no | not applicable |
| OneLake security | no (permissions of the SQL analytics endpoint) | yes | not applicable |
| Freshness | last framing | last framing | last refresh |
| Role in the target | transition only | target | small additional tables only |

## 12.7 Identity chain (DI5)

**Three boundaries.** The identity model of Foundry Agent Service separates three boundaries:

- **Management.** Only the pipeline identity changes agents; people do so only through PIM. Agent versions come only from CI.
- **Invocation.** Only the managed identity of the case worker calls agents, through API Management. Agents are not published to Microsoft Teams or Microsoft 365 Copilot [assumption].
- **Agent access.** Agents get no access to AI Search. They receive documents only through `search_knowledge_base` and similar cases only through `find_similar_signals`; the worker runs both function tools with "Search Index Data Reader" on the indexes they use. Writes to the indexes run only through the indexing pipeline approved by QA ([section 4.4](llm-security.md)), under a write identity of its own with "Search Index Data Contributor" [assumption]; in the pilot, the app identity of the backend still holds this role for its index writes (`backend/app/learning/precedents.py`, `backend/app/services/historical_index.py`) [pilot state]. The hosted AI Search tool isn't used: according to Learn, it authenticates with a key or with the managed identity of the Foundry account or project, which needs "Search Index Data Contributor" and "Search Service Contributor" ([azure/foundry/agents/how-to/tools/ai-search](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/ai-search), as of 2026-11-24, retrieved 2026-11-27), and its calls don't appear in the ledger (section 12.1). In stage 2, an agent reaches the Data MCP with its Agent ID and an app role (new); in stage 1, only through the function tools of the worker. It reaches nothing else.

**App roles.** The Data MCP has an app registration with the app roles `Data.Correlation`, `Data.Risk` and `Data.Metrics`.

- The roles are assigned to the Agent IDs as code and reviewed quarterly. A new Agent ID starts without permissions; Foundry assigns no roles automatically.
- The Foundry connection uses the authentication type "agent identity", with the OAuth resource identifier of the Data MCP as audience.
- The Data MCP checks the issuer, the audience, the Agent ID against an allowlist and the app role.
- Projects, agent code and the managed identity of the project never hold the credential; Agent Service requests the token at runtime. According to Learn, agent identity authentication suits cases where several agents need different access levels to one MCP server.

**Towards Fabric.** The Data MCP doesn't pass tokens on (no token passthrough).

- It uses one managed identity per agent role. Each is a member of exactly one OneLake security role on the Gold lakehouse.
- With the SQL analytics endpoint in user identity mode, there are two independent locks: the policy of the Data MCP (in stage 2 with the app role of the Agent ID) and the OneLake security role in Fabric. In stage 2, every read can be attributed to an Agent ID through its token. In stage 1, the attribution is only a statement of the worker, because only the managed identity of the worker calls the Data MCP.
- Learn doesn't state whether managed identities can be members of OneLake security roles (O80).

**Table T18 – Agents, tracks and data**

| Agent | Track | Data MCP tools | App role | Gold data [assumption] |
|---|---|---|---|---|
| signal_intake | decision | none | – | master data through the worker |
| medical_assessment, medical_reconciliation | decision | none | – | extracts through the worker |
| medical_verifier | decision, blinded | none | – | none ([ADR-008](../decisions/ADR-008-blinded-verifier.md)) |
| correlation | both | all four | `Data.Correlation` | lot, component lot, supplier, change, complaint, CAPA, test result, case, IMDRF code; records only in case scope; T1 free text only on explicit request |
| risk_criticality | both | `describe_model`, `query_metric`, `follow_relationships` | `Data.Risk` | metrics, exposure, case, IMDRF code; no free text |
| regulatory_reporting_psur | both | `describe_model`, `query_metric` | `Data.Metrics` | metric tables and exposure, aggregates only |
| regulatory_reporting, literature_screening | decision | none | – | through the worker |

**Table T19 – Stages of the identity chain**

| Aspect | Stage 1 (from go-live) | Stage 2 (target path, not released) |
|---|---|---|
| Caller of the Data MCP | the case worker with its managed identity; the agent calls a function tool | Foundry Agent Service with the Agent ID of the agent (MCP tool) |
| Agent and case | passed by the worker as checked parameters | Agent ID in the token; the case scope comes from a case ticket that the worker issues to the Data MCP for each agent step [assumption] |
| Attribution of a read to an agent | only a statement of the worker, because only the managed identity of the worker calls the Data MCP | through the Agent ID in the token |
| AI Search | no access for agents; the worker runs `search_knowledge_base` and `find_similar_signals` with "Search Index Data Reader"; writes only through the indexing pipeline with its own write identity | as in stage 1 |
| Preview features | none | none in REST API v1 (O33, [section 9](ga-preview-status.md)) |
| Network | inside the virtual network of the case worker | Standard Setup with its own virtual network and a dedicated MCP subnet (O83) |
| Prerequisites | steps 1, 2, 4 (role identities and OneLake security) and 5 (Data MCP) of section 12.15; stage 1 starts only after step 5 | O33 (met for REST API v1), O83, acceptance test, O82 and the decision O88 |
| Gain | business benefit of free questions | security gain: the Data MCP checks the Agent ID itself |

- Both stages use the same contract, tools, budget, audit and adoption by the worker. The switch is per agent, by configuration, and reversible.
- Whether agents use MCP servers directly or only through the case worker — this also covers live access to satellite systems and write access — is decided after this change concept is completed and on its basis (O88). Even when O33, O83, the acceptance test and O82 are met, stage 2 starts only with that decision.
- **O33 checked on 2026-11-26.** The MCP connection with agent identity authentication carries no preview label in REST API v1. The SDK samples still set a preview flag, and the .NET SDK and long-running MCP calls are in preview ([section 9](ga-preview-status.md)). O33 therefore no longer blocks stage 2; it doesn't release it either.
- **Configuration in stage 2 [assumption].** `require_approval: "never"` for the four read tools and `allowed_tools` per agent as in table T18. The limit of eight tool rounds still applies ([rule 6](requirements-and-assumptions.md)).

**Where the controls sit.**

- **In the Data MCP, in both stages:** policy per app role, case scope, budget, audit with query ID and SHA-256, snapshot (stored result, O87), check of T1 and T2 fields and the emergency stop. With direct access in stage 2, the worker doesn't see the call, so the Data MCP itself creates the snapshot and its hash.
- **In the case worker, on adoption:** hash, data state and snapshot (D3).
- **Emergency stop.** Changes to a Foundry connection don't take effect at once: Foundry caches the details of key-based connections for up to two minutes, and tokens already issued stay valid until they expire. The emergency stop therefore acts first in the Data MCP, which rejects blocked Agent IDs immediately. After that, the app role assignment and the connection are removed.

![Identity chain in stage 2: the case worker calls the correlation agent in Foundry Agent Service with agent_reference, case ID and trace ID; Agent Service requests an Agent ID token from Microsoft Entra ID with the Data MCP as audience and the app role; the agent calls follow_relationships on the Data MCP, which checks token, app role, case scope and budget, queries the SQL analytics endpoint with its role identity under OneLake security, writes the audit entry, checks free text with Prompt Shields and returns the result with a query ID; the agent returns its finding as JSON with evidence IDs, and the worker fetches the evidence and stores it as a snapshot](diagrams/12-identity-chain.png)

*Diagram 12 – Identity chain of the Data MCP in stage 2 (target path, not released, O88). Source: [12-identity-chain.drawio](diagrams/12-identity-chain.drawio), [SVG](diagrams/12-identity-chain.svg).*

## 12.8 Trust tiers (DI6)

Prompt protection is set per field, not per source system. The data owners set the tier of each field in the contract (O84); a field of unknown provenance counts as T2.

**Table T20 – Trust tiers**

| Tier | Definition | Examples | Check | On a hit |
|---|---|---|---|---|
| T0 structured | typed fields with a fixed value range from internal systems and own calculations | UDI-DI, lot number, date, quantity, IMDRF code, metric values | schema, type, length and value range; no Prompt Shields | the record is dropped and logged |
| T1 internally authored | free text written by employees in internal systems | PLM change description, LIMS test comment | Prompt Shields (document attacks) and Spotlighting | the field is withheld; the case is flagged and assessed without it |
| T2 externally authored | text by third parties or with parts from third parties | report, attachment, literature, complaint description in the QMS | Prompt Shields and Spotlighting (unchanged) | AI_FAILED and manual assessment ([rule 6](requirements-and-assumptions.md)) |

- Prompt Shields doesn't determine provenance; the application sets it through the contract.
- Free text in satellite systems often comes from outside. Complaint texts in the QMS come from customers or field staff, and PLM change texts may contain copied supplier e-mails. Such fields are T2 even though the system is internal.
- Prompt Shields is trained primarily on English. The eval gate therefore measures the false-block rate for German T1 text (O84, [rule 8](requirements-and-assumptions.md)).
- **Costs.** In the calculation of [section 4.4](llm-security.md), Prompt Shields in the worker costs €1,683.00 in year 1 (20 records per case [assumption]). That is 0.41 % of the total of €409,285.56 per year (12 × €34,107.13, [table T6](sizing-and-costs.md)). Checking every model call in full would cost €16,072.65 (3.93 %). Exempting internal free text from the check would save only part of the €1,683.00, so T1 fields are checked.

## 12.9 Fabric IQ outside the case path (DI8)

The Fabric IQ ontology and its agent tool stay outside the case path.

**Table T21 – Fabric IQ against the requirements of the case path**

| Criterion | State on Learn (2026-11-26) | Consequence |
|---|---|---|
| Status | all functions in preview; the previous ontology experience ends on 31 January 2027 | not for production |
| Identity | only on behalf of a person (`UserEntraToken` or `AgentOnBehalfOfUser`, preview) | the case worker can't use it |
| Data boundary | data may be processed outside the compliance boundary | conflicts with EU data residency ([section 2.4](requirements-and-assumptions.md)) |
| Network | private networking partly supported, depending on the item type; semantic models not supported under workspace-level Private Link | open |

- **Review every six months (O85).** The criteria are GA status, an Agent ID without a user, no processing outside the compliance boundary and private reachability. If all are met, the Fabric IQ tool can replace the tools of the Data MCP; the data contract and the metrics engine stay.
- **Pilot ontology (O91).** The pilot keeps its ontology `PmsOntology` until the review O85 ([pilot change plan](../pilot-target/change-plan-data-and-identity.md)). Whether it can stay that long depends on which ontology experience it uses, because the previous experience ends on 31 January 2027.
- **Data Agent for business units (O86).** The Fabric Data Agent stays available to business units and queries on behalf of the signed-in person. It is GA; service principal authentication is in preview, and managed identities are not supported. In the pilot, a call with a service principal returned HTTP 401 on 2026-11-24 [pilot state].
- According to Learn, the earlier Fabric data agent tool of Foundry was scheduled for deprecation on 2026-11-06 and is no longer supported from that date; its successor is the Fabric IQ tool (preview) ([azure/foundry/agents/how-to/tools/fabric](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/fabric), as of 2026-11-24, and [fabric/data-science/data-agent-foundry](https://learn.microsoft.com/en-us/fabric/data-science/data-agent-foundry), as of 2026-10-14, both retrieved 2026-11-27; [section 9](ga-preview-status.md)). The pilot removes its hosted `fabric_dataagent` entries as the plan's first change, before step 2 of section 12.15; the plan's start date is open; in v1.0.1, `foundry/agents` stays unchanged. The removal of the function tool `query_pms_analytics` follows as planned in step 7 of the [pilot change plan](../pilot-target/change-plan-data-and-identity.md).

## 12.10 Foundry adjustments (DI7)

**Table T22 – Foundry adjustments**

| Topic | Pilot state | Adjustment | Effect |
|---|---|---|---|
| Call path | two: Responses API with `agent_reference`, and Chat Completions without tools in the medical stages | one call path as the target: all nine agents through the Responses API with `agent_reference`. Exception ([ADR-010](../decisions/ADR-010-model-selection-and-eval-gate.md)): medical assessment and medical reconciliation (precedent stage) run on gpt-6.2-astra through Chat Completions without tools, because on 2026-11-20 the model returned empty output on the Responses API and rejected the reasoning-effort setting there. The exception ends only when a model for these stages passes the evaluation gate on the Responses API (O121). The worker keeps pre-fetching the data for the medical stages; whether they get tools is decided by an A/B comparison in the evaluation gate | one path for tracing, Agent ID and guardrails, apart from the exception. For the exception: according to Learn, server-side tracing covers agents hosted in Foundry, and own code is traced on the client side with OpenTelemetry, so the worker traces these calls itself ([section 4.3](monitoring.md)); only the guardrail of the model deployment applies, with the intervention points user input and output, because tool call and tool response (preview) exist only for agents; the worker checks untrusted text in the inputs with Prompt Shields ([section 4.4](llm-security.md)); the calls run under the identity of the worker and carry no Agent ID ([azure/foundry/observability/how-to/trace-agent-setup](https://learn.microsoft.com/en-us/azure/foundry/observability/how-to/trace-agent-setup) and [azure/foundry/guardrails/guardrails-overview](https://learn.microsoft.com/en-us/azure/foundry/guardrails/guardrails-overview), both as of 2026-11-17, retrieved 2026-11-27) |
| Structured output | `json_object` | strict JSON schema per agent, versioned in the repository; the worker still validates (layer 4 in [section 4.4](llm-security.md)) | fewer format errors [assumption] |
| Versions | an agent version is created only if none exists | CI creates a version per release; the worker calls a fixed version and stores the hash of the deployed definition per case | reproducible per case (D3, [ADR-010](../decisions/ADR-010-model-selection-and-eval-gate.md)) |
| Knowledge | three paths | one per data type: documents only through `search_knowledge_base` and similar cases only through `find_similar_signals`, both run by the worker with "Search Index Data Reader"; index writes only through the indexing pipeline with its own write identity (section 12.7); structured data through the Data MCP; the normative knowledge base contains no historical signals; the hosted AI Search tool and the other hosted duplicates are removed | one audit per path |
| Unused definitions | an agent definition `deadline_watch` exists | removed; the Deadline Watch job stays deterministic | smaller attack surface |
| Switches | six switches for Fabric, the Fabric Data Agent, Foundry IQ and search: `FABRIC_ANALYTICS_ENABLED`, `FABRIC_DATA_AGENT_ENABLED`, `FABRIC_DATA_AGENT_OBO_ENABLED`, `FOUNDRY_IQ_TOOLS_ENABLED` and `HISTORICAL_INDEX_LIVE_ENABLED` in `config.py`, and `FOUNDRY_DISABLE_SEARCH_TOOL` in `create_or_update_agents.py`; `FABRIC_DATA_AGENT_RETRIEVAL` and `FOUNDRY_IQ_RETRIEVAL` also choose the engine (four modes each) | `HISTORICAL_INDEX_LIVE_ENABLED` stays for the similarity index; the other five switches and the engine choice disappear, because each data type has one path and one engine (row Knowledge and ADR-012); plus one switch per agent, only for the change from stage 1 to stage 2 | fewer possible states |
| Proof of benefit | pair precision 27.3 % (35 of 128), recall 97.2 % (35 of 36) [pilot measurement] | A/B test for correlation with and without the Data MCP in the evaluation gate (step 6 of section 12.15; arms A, S, B and C in section 12.24); recall tolerance, minimum number of true pairs with structural context and test procedure fixed in advance (O82) | stage 2 needs a demonstrated benefit and the decision O88 |

## 12.11 Decisions

The review numbers its decisions E1 to E8. In this repository, E1 to E8 already denote business decisions of the pilot, so this concept calls them DI1 to DI8. DI1 to DI8 were decided on 2026-11-26; DI4 is subject to O79 and O80. DI9 to DI13 (section 12.25) were decided on 2026-11-27.

**Table T23 – Decisions DI1 to DI13**

| No. | Decision | Section |
|---|---|---|
| DI1 | Data access splits into a fixed decision track and a free but bounded investigation track. | 12.2 |
| DI2 | The domain model is a versioned data contract in the repository, with a trust tier per field. | 12.4 |
| DI3 | The MDR Art. 88 metrics are computed exactly once, in Gold ([ADR-012](../decisions/ADR-012-one-metrics-engine-in-gold.md)). | 12.5 |
| DI4 | Gold is materialized, the semantic model uses Direct Lake on OneLake, and OneLake security applies with the SQL analytics endpoint in user identity mode; subject to O79 and O80. | 12.6 |
| DI5 | Agents query structured data through the Data MCP with four typed tools. Stage 1 through the case worker applies from go-live. Stage 2 with the Agent ID is the target path and is not released (O88). | 12.3, 12.7 |
| DI6 | Prompt protection follows the trust tier of each field (T0 to T2). | 12.8 |
| DI7 | Foundry gets one call path, strict schemas, versions from CI and one knowledge path per data type. | 12.10 |
| DI8 | Fabric IQ stays outside the case path and is reviewed every six months. | 12.9 |
| DI9 | A fixed, deterministic structural check runs for every case on the decision track (table T38). | 12.19 |
| DI10 | A conditional second round runs by rule after the first pass and can only tighten (table T38). | 12.20 |
| DI11 | A case-independent search runs weekly on exploratory Gold metrics; its candidates go to QA and RA (table T38). | 12.21 |
| DI12 | Contract 1.1.0 adds hazards, parts, process parameters, change details, bridges and reverse names; the case scope is the structural neighbourhood (table T38). | 12.22 |
| DI13 | Exception to ADR-012: the worker computes the case rate context at assessment time on the system of record, with `stats.py`; Gold stays the only computation of the PMS plan indicators (table T38). | 12.5, 12.19 |

## 12.12 Entry criteria for direct MCP access

The decision paper "Cohors – MCP access by agents to satellite systems" (draft of 2026-11-26, not in the repository) sets seven entry criteria for direct MCP access by agents. Table T24 checks stage 2 of the Data MCP against them. The options of that paper stay open; the check prepares O88 and doesn't anticipate it.

**Table T24 – Stage 2 of the Data MCP against the entry criteria**

| No. | Criterion | Status |
|---|---|---|
| 1 | The platform checks MCP results before they reach the model (GA or GA†). | not met by the platform: the tool-response guardrails of Foundry are in preview and don't list MCP; compensated in the Data MCP (T1 and T2 check) |
| 2 | Only read-only tools with fixed parameters; no free text, or only filtered free text. | met (table T15) |
| 3 | The MCP server accepts the Agent ID without a person, read-only. | met at the Data MCP; towards Fabric through the role identities (O80) |
| 4 | Eval gate with red teaming ([rule 8](requirements-and-assumptions.md)). | open |
| 5 | Data protection impact assessment. | open (O89) |
| 6 | The worker takes every `mcp_call` into the SoR; the limit of [rule 6](requirements-and-assumptions.md) is enforced through approval requests. | differs: `require_approval: "never"`, adoption through the query ID, every call in the audit of the Data MCP; decided with O88 |
| 7 | Shadow run in pre-production. | planned (stage 2, table T27) |

## 12.13 Simplification

**Table T25 – What becomes simpler**

| Before | After | Result |
|---|---|---|
| three metric calculations and a consistency check | one in Gold, with Python as the reference in CI; the case rate context stays in the worker, with the same `stats.py` (DI13) | two runtime paths fewer |
| two view sets and two semantic models | materialized Gold, one model, contract as code | one view set and one model fewer |
| Direct Lake on SQL with DirectQuery fallback | Direct Lake on OneLake | no fallback path |
| freshness gate with reconciliation and recomputation | stamp and freshness contract | no recomputation |
| three knowledge paths | one per data type | one or two paths fewer |
| two call paths | one | one path fewer |
| Data Agent as a case tool | Data Agent for business units only | one dependency fewer in the case path |
| fixed case tools | four typed tools | fewer tools, more questions that can be answered |

Added are one Container App in its own environment, the maintenance of the contract, three app roles and three role identities. No new licences are needed. The running costs of the Data MCP beyond its nodes and the load of the materialization are [open].

## 12.14 Risks

**Table T26 – Risks of the change**

| Risk | Effect | Countermeasure |
|---|---|---|
| plausible but wrong links between cases | wrong correlations | adoption only with a query ID, human assessment, evaluation gate with arms A, S, B and C (step 6, section 12.24, O82) |
| query load from the agents | throttling of the capacity | budget per agent step, workspace-level surge protection, load test (O78) |
| contract and Gold drift apart | tools describe fields that don't exist | contract tests in CI, contract version in the audit, an owner per entity |
| materialization delays data | metrics are older | cadence per data product in the freshness contract, data state shown (D5) |
| switch to user identity mode | short outage of all SQL analytics endpoints of the workspace | switch once before go-live, in a maintenance window |
| stage 2 is not released or comes later | the Data MCP doesn't check the Agent ID itself | stage 1 with the same contract, budget and audit |

Table T40 in section 12.26 adds further risks.

## 12.15 Implementation steps and costs

The steps carry the numbers of the [pilot change plan](../pilot-target/change-plan-data-and-identity.md). Stage 2 of the Data MCP isn't a plan step; table T27 lists it without a number.

**Table T27 – Implementation steps**

| Step | Content | Acceptance | Depends on |
|---|---|---|---|
| 1 | Term model v1: contract v1 from the 13 `pms_ontology` views and the canonical model, with a trust tier per field | review by RA, QA and the data owners | O81, O84 |
| 2 | Gold metric tables as materialized lake views, compared with `stats.py` on the pilot data | no deviation under the rounding rule | step 1, O77, O78 |
| 3 | Semantic model on Direct Lake on OneLake; DAX reduced to sums and display | reports and PSUR tables unchanged | step 2, O79 |
| 4 | Role identities and OneLake security roles in user identity mode | negative tests per role | step 1, O80 |
| 5 | Data MCP with the four tools, budget and audit, for stage 1; stage 1 starts only after this step | tests per tool and role, red-team cases | steps 2 and 4, O89 |
| 6 | A/B test for correlation with the cases of round 2, in the evaluation gate | pair precision higher; recall tolerance, minimum number of true pairs with structural context and test procedure fixed in advance; no increase in ratings that are too lax | step 5, O82, O90 |
| 7 | Foundry adjustments (section 12.10), in parallel from step 1; as the plan's first change, before step 2, the hosted `fabric_dataagent` entries are removed (section 12.9); the plan's start date is open | eval gate ([rule 8](requirements-and-assumptions.md)) | per change |
| – | Stage 2, not a plan step and only if released: MCP connection with the Agent ID, switch per agent, shadow run in pre-production | acceptance test; emergency stop tested | step 6, O33 (met for REST API v1), O83, O82, O88 |

Table T39 in section 12.26 extends steps 1, 2, 4, 5 and 7, adds steps 5a, 5b and 8 and replaces step 6.

**Costs of the Data MCP.** List prices from the Azure Retail Prices API, retrieved 2026-11-26 21:58, region Sweden Central, currency EUR, product Azure Container Apps, SKU Dedicated, consumption price type, 730 operating hours per month. The Data MCP gets its own Container Apps environment with three nodes of the Dedicated D4 workload profile (4 vCPU, 16 GiB) [assumption]. The amounts are not included in the totals of [table T6](sizing-and-costs.md) ([section 5.7](sizing-and-costs.md)).

| Item | Meter | Calculation | €/month |
|---|---|---|---:|
| vCPU | Dedicated vCPU Usage, €0.0512 per vCPU hour | 3 nodes × 4 vCPU × 730 h | 448.51 |
| Memory | Dedicated Memory Usage, €0.0045 per GiB hour | 3 nodes × 16 GiB × 730 h | 157.68 |
| Plan management | Dedicated Plan Management, €0.0898 per hour | 1 environment × 730 h | 65.55 |
| **Total** | | | **671.75** |

- The total is computed from unrounded values; the rounded lines add up to €671.74. The total is 1.97 % of the monthly total of €34,107.13 in table T6.
- Levers, without amounts: fewer or smaller nodes after the load test (O78); a Consumption profile instead of Dedicated, where the plan management charge stays because private endpoints incur it on every plan; sharing the environment of the case worker, which gives up the dedicated subnet.
- The running costs beyond the nodes (logs, stored query results under O87) and the load of the materialization on the capacity are [open].

## 12.16 Pilot and changed sections

The [pilot change plan](../pilot-target/change-plan-data-and-identity.md) applies DI1 to DI13 to the pilot, together with [ADR-012](../decisions/ADR-012-one-metrics-engine-in-gold.md), the [data contract](../../contracts/cohors-data-contract.yaml) and the [lessons learned](../pilot-target/lessons-learned.md).

**Table T28 – Sections changed by this concept**

| Section | Change |
|---|---|
| [0 Summary](README.md) | reading guide, diagrams 11 and 12, summary; the reading guide and the summary describe the target state |
| [1 and 2 Requirements and assumptions](requirements-and-assumptions.md) | Data MCP among the services outside Fabric, PSUR figures from the metric tables, ADR-012 among the architecture principles, with the exception DI13 |
| [4 Shared building blocks](shared-building-blocks.md) | Data MCP as a shared building block; case rate context (DI13), Prompt Shields check by the Data MCP, read and write identity of the knowledge index, exception of the medical stages |
| [4.1 Integration via OneLake](onelake-integration.md) | context snapshot from materialized Gold tables in user identity mode, metrics engine, PSUR figures, investigation track, data contract, Data Agent; term model, change process and state of the data contract, case rate context (DI13), contract test of the OneLake roles; diagram 06 |
| [4.2 Agent 365 and agent identities](identity-and-agent-365.md) | permissions, no agent rights on AI Search indexes, agent table, data access of the agents with two tracks, stages and O88, tracing of the medical stages; write identity of the knowledge index, attribution of reads per stage, medical stages under the worker identity during the exception; diagram 07 |
| [4.3 Monitoring](monitoring.md) | tracing of the medical stages, queries and audit of the Data MCP, data-state stamps of Gold, cases whose rate criterion is not evaluated |
| [4.4 Security against prompt injection and other LLM risks](llm-security.md) | trust tiers T0 to T2, layer 3 with the Data MCP (resolves the contradiction), check points of Prompt Shields, no agent rights on AI Search indexes, exception of the medical stages on the call path, emergency stop; diagram 09 |
| [4.6 Operations, environments and validation](operations-and-validation.md) | service lifecycle: Fabric data agent tool replaced by the Data MCP in the investigation track; change process of the data contract and contract tests, test arms of the evaluation gate, runbook for a Gold outage |
| [5 Sizing, scaling and costs](sizing-and-costs.md) | nodes of the Data MCP and their list price outside table T6; load of the materialization (O78) and storage of the query results (O87) open |
| [6 Production target architecture](target-architecture.md) | data flows 4, 5, 6 and 10; "Analytics" workspace reads Gold through a shortcut; case rate context (DI13) in data flow 4, exception of the medical stages in data flow 6; diagram 02 |
| [6.8 Data access of the agents and the semantic layer](target-architecture.md#68-data-access-of-the-agents-and-the-semantic-layer) | context snapshot and semantic layer; exception DI13 in the semantic layer |
| [9 GA and preview status](ga-preview-status.md) | status of the new building blocks; Fabric data agent tool no longer supported; hosted AI Search tool not used |
| [10 Open points](open-points.md) | O28 replaced by O79, O33 met for REST API v1, new section 10.12 with O77 to O91 |
| [11 Sources, icons and files](sources-and-icons.md) | sources, diagrams 11 and 12; data contract patch 1.0.2, ADR index |

## 12.17 Open points

The open points of this change, O77 to O91, are in [section 10.12](open-points.md). O79 replaces O28, and O33 no longer blocks stage 2. O88 decides whether agents use MCP servers directly. O89 covers the data protection impact assessment of the Data MCP, O90 re-measures the correlation baseline with the 0.80 threshold, and O91 clarifies which ontology experience the pilot ontology uses. Addendum 1 adds O92 to O121 (section 12.27).

## 12.18 Reason: what free questions don't cover

Sections 12.18 to 12.27 come from addendum 1 of 2026-11-27 (not in the repository). They extend sections 12.1 to 12.17 as table T41 lists; where the two differ, sections 12.18 to 12.27 apply.

Section 12 frees the question for three agents: correlation, risk and PSUR reporting ask the Data MCP through typed tools, and the worker adopts cited results as evidence (DI1, DI5). A review of this proposal on 2026-11-27 (not in the repository) checked whether Cohors can then trace hidden lots and indirect problems that no worker function foresees. The answer is: partly.

- **What becomes possible.** The reverse direction, where-used (component lot → other lots → their cases), and the effectivity of changes over time. The fixed path already gives, per lot, hazard → component → design verification → lot QA, as `technical_correlation` in the deterministic candidates of the correlation agent ([`correlation.md`](../../foundry/prompts/correlation.md#input), section "Input").
- **What the pilot data already contain.** Lot GLVR-2025-033 carries `CR-GLVR-2025-012`, a supplier change of the VPS coating (new plasma torch), effective for this lot only. The PLM risk reference RR-007 marks the change as `AFFECTS_CONTROL` for hazard HAZ-GLVR-07, aseptic loosening of the stem ([`generate_plm_testdata.py`](../../extensions/plm/generate_plm_testdata.py) l. 206–224, 266). The trend series S09a–d consists of four loosenings on exactly this lot ([Sample scenarios](../../samples/SCENARIOS.md)). The pilot change plan uses the change only as a confounder for the fracture hypothesis of lot GLVR-2025-015; no document and no test in the repository links it to the S09 trend (branch state of 2026-11-26). That is the kind of indirect link that sections 12.18 to 12.27 are meant to find.
- **What stays limited.** Free questions help only where an agent thinks of them, and only along relationships that the contract declares. Table T29 lists the limits.

**Table T29 – Limits of the investigation track and their answers**

| No. | Limit | Effect | Answer | Section |
|---|---|---|---|---|
| L1 | The investigation track runs only inside a case, and only when an agent asks | no search without a new case; a link across many lots stays unseen while no single lot reaches a threshold | weekly search independent of cases (DI11) | 12.21 |
| L2 | Free questions depend on the model | two runs can investigate the same case differently | fixed structural check for every case (DI9) | 12.19 |
| L3 | Discovery hangs on the gate of the Data MCP: if arm B of the evaluation gate misses its target, the tools stay off for correlation | structural questions disappear with the tools | the structural check runs independently of the gate (DI9) | 12.19, 12.24 |
| L4 | The edges of the case scope are open: it isn't defined whether lots of the same family or lots sharing a component lot belong to it, and beyond it the counts are not broken down by IMDRF code or hazard | agents can't compare the case with its structural neighbours | case scope = structural neighbourhood; counts beyond it by code, hazard and seriousness (DI12) | 12.22 |
| L5 | The example path of table T15 (case → lot → component lot → further cases) takes four hops over the relationships that section 12.4 lists (case → lot → component lot → lot → case), while depth is limited to 3 | where-used needs two calls and more budget, or fails | derived bridges in Gold and declared reverse names (DI12) | 12.22 |
| L6 | Contract 1.0.0 describes a change only by number, revision and effective date (table T16), and none of its 18 entities is a hazard, part or process parameter | a change can't be tied to the hazard of the coded problem | hazard, part, process parameter, production actuals (target) and change details in contract 1.1.0 (DI12) | 12.22 |
| L7 | The pilot catalogue holds IMDRF annexes A, E and F only (34 codes in [`imdrf_codes.json`](../../samples/seed/imdrf_codes.json)); annexes B to D (investigation) and G (component) are missing, and so is A0102 "Osseointegration Problem" | components and investigation results can't be coded, and a loosening can't be coded by its mechanism | catalogue extension; codes from investigations (DI12, O93) | 12.22 |
| L8 | Complaint descriptions in the QMS are T2, and the Data MCP returns no T2 text | complaints count only by what someone coded | coded complaint fields as T0; the text stays out (DI6 unchanged) | 12.22 |
| L9 | Gold holds a signal only after the next refresh | related cases since the refresh are missing | the structural check adds newer cases from the system of record as IDs, without a rate | 12.19 |
| L10 | The prompts of correlation and risk allow counts and rates only from `shared_statistics` ([`correlation.md`](../../foundry/prompts/correlation.md#input), section "Input"; [`risk_criticality.md`](../../foundry/prompts/risk_criticality.md), introduction) | Data MCP figures can't be used, not even as a hypothesis | decision figures from the snapshot; investigation figures as hypotheses with a query ID | 12.22 |
| L11 | Untested: every planted cluster in the samples is a cluster of one finished-goods lot (S03, S04, S09) | the ability to find hidden links isn't measured | scenarios with hidden links and discovery measures in the evaluation gate | 12.24 |
| L12 | Each signal is assessed once, and stage 1 of the medical assessment runs before correlation | what correlation finds never reaches a medical assessment, and earlier cases aren't reassessed ([Sample scenarios](../../samples/SCENARIOS.md), cluster S03) | conditional second round with supplements to linked cases (DI10) | 12.20 |

## 12.19 Structural check per case (DI9)

The case worker asks a fixed set of structural questions for every incident case, on the decision track. The check is deterministic, carries a method version (`structural-1.0.0` [assumption]) and stores its result as a snapshot (D3). It proposes; it doesn't decide.

- **Position.** After the statistics snapshot and before correlation, next to the deterministic candidates. It needs the bound IMDRF codes. The medical verifier receives nothing from it ([ADR-008](../decisions/ADR-008-blinded-verifier.md)).
- **Input.** Case, lot, UDI-DI and device family, the bound IMDRF codes, the event date and the manufacturing date of the lot.
- **Access.** The managed identity of the worker reads Gold through the SQL analytics endpoint in user identity mode. Its OneLake security role is extended by the new tables of section 12.22. All inputs are T0 fields, so no Prompt Shields check applies (DI6).

**Table T30 – Checks of the structural check**

| Check | Question | Path (contract 1.1.0) | Result |
|---|---|---|---|
| K1 Same lot | Which other cases concern the lot of the case? | case → lot → cases | exists today as the same-lot cluster; now also with counts by IMDRF code, hazard and seriousness |
| K2 Shared component lot | Which other finished-goods lots, in any product family, contain a component lot of the case's lot, and which cases do they have? | case → component lot (bridge) → lots → cases | lots, cases and the exposure of the lots |
| K3 Effective change | Which changes were effective for the lot at its manufacture, and does one of them touch the hazard of the coded problem? | case → change (bridge) → hazard, compared with case → hazard (bridge) | MATCH if the hazards meet |
| K4 Supplier | Which suppliers delivered the component lots, and is a supplier change effective for them? | component lot → part → supplier; change of type `SUPPLIER_CHANGE` → part | suppliers and changes |
| K5 Quality actions | Is a CAPA, nonconformity or deviation open or recent for the lot, a component lot or an affected part? | lot, component lot, part → CAPA | IDs and status |
| K6 Test results | Are there failed, out-of-specification or near-limit results for the lot or its component lots, retained samples included? | lot, component lot → test result | IDs and results |
| K7 Process actuals (target) | Were parameters that control the hazard of the coded problem outside or near their limits in the production orders of the lot? | lot → production order → process actual → parameter → hazard | NOT_EVALUATED until MES data are connected |

- **Result values.** MATCH: a structural link touches the hazard of the coded problem. LINK: a structural link without a hazard match, or a link to other cases. NONE: the data exist and show no link. NOT_EVALUATED: data missing, stale or not mapped, with the reason. NOT_EVALUATED never counts as NONE, in the same way as a metric that can't be read (ADR-012, point 6).
- **Effective at manufacture.** A change with lot effectivity applies to the lots it names. A change with date effectivity applies to lots whose manufacturing date falls into its period; nothing applies retroactively.
- **Newer cases.** K1 and K2 add cases from the system of record that are newer than the data state of the Gold tables, as IDs with lot and codes, marked `since_refresh`. No rate is computed from them (ADR-012, point 2). The rate context of a case counts them, because the worker computes it on the system of record (DI13).
- **Snapshot.** Check results, object IDs, counts, exposure, contract version, method version, Gold tables, Delta versions, data state and SHA-256.
- **Use.**
  - The correlation agent receives the result as a deterministic candidate, like `technical_correlation`: authoritative as a fact, not as a cause.
  - The worker derives the case scope of the Data MCP from it (section 12.22).
  - MATCH, or LINK to another case, triggers the second round (section 12.20).
  - If the check links a new case to an earlier case that is still open, the worker attaches the link to the earlier case as a fact, without an assessment. This needs no agent and works even when the second round is off.
  - The medical reviewer sees the result in the case file. A MATCH changes no category, deadline or SPHT criterion by itself and is not a positive SPHT finding; people decide ([rule 2](requirements-and-assumptions.md)). The same-lot rule of the rule pack stays as it is.
  - Structural links are a link type of their own. SIMILAR_CASE links stay bound to a similarity of at least 0.80, which is configurable ([rule 4](requirements-and-assumptions.md)).
- **Why fixed.** The check runs whether or not an agent asks, and whether or not the evaluation gate releases the Data MCP for correlation (L2, L3). Its result is reproducible and can be tested against fixed expected values. Free questions start from it instead of replacing it.
- **Load.** About seven parameterized queries per case [assumption]; measured with O78.

## 12.20 Second analysis round (DI10)

**The first pass keeps its order.** Correlation needs the medical result and the bound IMDRF codes. Stage 1 of the medical assessment must stay independent of precedents and correlations; the precedent guard protects it against anchoring. The verifier stays blinded, and no deadline waits for an agent. So the medical assessment doesn't move behind correlation, correlation results never reach the verifier, and agents don't call each other ([ADR-002](../decisions/ADR-002-orchestration.md)).

**What the first pass can't do.** The medical assessment expects positive SPHT findings with evidence from the signal, the correlation or the knowledge base, and offers "check the cluster through the correlation agent" as a review note ([`medical_assessment.md`](../../foundry/prompts/medical_assessment.md#tasks), task 6). Yet stage 1 runs before correlation. Cohors assesses each signal once, and a later report doesn't reassess the earlier cases ([Sample scenarios](../../samples/SCENARIOS.md), cluster S03). A re-run doesn't help, because it resets the review decision of the case ([Agent orchestration](../pilot/architecture/agent-orchestration.md#fail-safe-and-re-run)).

**Table T31 – Triggers of the second round**

| Trigger | Condition | Detected by |
|---|---|---|
| R1 | The worker has adopted a hypothesis whose evidence links the case to another case, lot, component lot or change | the worker, on adoption |
| R2 | The structural check reports MATCH, or LINK to at least one other case | the worker, after the structural check |
| R3 | Gold receives a new object in the structural neighbourhood of an open case: CAPA, test result, change, effectivity or case | a job after each Gold refresh |
| R4 | The second round of a later case adopts evidence that links it to this case | the worker; leads to a supplement, not to another round |

**Steps of the second round, in a fixed order**

1. **Structural check again**, if R3 triggered the round.
2. **Medical plausibility.** A profile `medical_plausibility` of the medical assessment agent, in the same way as the PSUR profile reuses the reporting agent.
   - It receives the stage-1 result of the case, the structured fields of the adopted hypothesis (link type, object IDs, hazard, query IDs) and the structural result. It receives no free-text reasoning of the investigation agents and no text of other cases, so no text carries an injection from one agent to the next [assumption].
   - It answers whether the mechanism of the hypothesis fits the clinical picture and the coded problem: PLAUSIBLE, NOT_PLAUSIBLE or UNDETERMINED, with reasons, with recoding proposals from the IMDRF catalogue (through the IMDRF binding, [rule 9](requirements-and-assumptions.md)) and with positive SPHT findings only where evidence exists.
   - It can only tighten. A difference to stage 1 reaches the medical reviewer like a dissent of the verifier, with the protective deadline.
   - Its model and call path are open (O96); on gpt-6.2-astra it falls under the ADR-010 exception like stage 1 (section 12.10, O121).
3. **Risk with the cluster view.** `risk_criticality` receives the first-pass result, the adopted evidence, the cohort metrics from `query_metric` (component lot, change, exposure) and the plausibility result. It proposes a category (only a stricter one), whether an FSCA review is needed with the affected lots and markets, and a cluster summary.
4. **Conservative resolution, SPHT check and deadline guard**, as in the first pass: protect, never relax.
5. **Supplements to linked cases.** A case in medical review receives a supplement and a notification. A case after the medical decision receives a review task for RA, and also for the PRRC if the supplement would tighten. For a reported case, RA checks whether a follow-up report is due. Nothing reverses a decision automatically.

**Example: S09 and `CR-GLVR-2025-012`.** The coating change acts on the bony anchorage of a cementless stem. In the pilot, a loosening can only be coded A0103, "Loosening of Implant Not Related to Bone-Ingrowth", because the catalogue lacks A0102 "Osseointegration Problem" and its child A010202 "Loss of Osseointegration" ([IMDRF Annex A, release 2025](https://www.imdrf.org/sites/default/files/2025-03/Annexes%20A-G%20consolidated%20Release2025.xlsx), retrieved 2026-11-27). The trend indicator `HIP-LOOSENING-NS`, through which the S09 series becomes a trend, counts A0103 only ([`pms_plan_indicators.json`](../../samples/seed/pms_plan_indicators.json)). The plausibility step has to judge whether the loosenings fit the coating mechanism and whether to propose a code under A0102. Neither the worker nor correlation can decide that; it is a medical question. A recode would move the cases out of the indicator, so a recoding proposal shows its effect on the indicators before a person accepts it (O93).

**Rules**

- **Timing.** The case enters medical review after the first pass, as today. The second round runs alongside and attaches its result as a supplement. A reviewer may decide before it ends; a later proposal to tighten then becomes a review task.
- **Limits.** One second round per trigger event and at most two per case [assumption]; later triggers lead to supplements only. Each agent step gets its own case ticket, budget and limit of eight tool rounds ([rule 6](requirements-and-assumptions.md)). Precedent reconciliation and the verifier don't run again. The verifier stays blinded ([ADR-008](../decisions/ADR-008-blinded-verifier.md)); the profile `medical_plausibility` (O96) is separate from it.
- **No precedents.** The second round creates no precedents. Precedents arise only through QA with four-eyes approval after case closure ([rule 4](requirements-and-assumptions.md)).
- **Record.** `AGENT_RUN` records the round and the trigger; snapshots and definition hashes as in the first pass. The ledger records the start and end of each round and every supplement [event names: assumption].
- **Orchestration.** The worker starts the round by rule and runs it in a fixed order; no agent chooses the next step. This stays within [ADR-002](../decisions/ADR-002-orchestration.md); an amendment records it (O96).
- **Evidence.** Arm C of the evaluation gate measures the round (section 12.24).

![Diagram 13: on the left the first pass with the new structural check; in the middle the blinded medical verifier, Gold and the trigger; on the right the second round and the weekly search with its triage](diagrams/13-structural-check-second-round.png)

*Diagram 13 – First pass with the structural check, second round and weekly search. Source: [13-structural-check-second-round.drawio](diagrams/13-structural-check-second-round.drawio), [SVG](diagrams/13-structural-check-second-round.svg).*

## 12.21 Case-independent weekly search (DI11)

**Why.** Hidden links often show only across lots and products, while no single lot reaches the same-lot rule (three reports within 90 days) and no PMS plan indicator per family and code rises. A cohort such as one component lot, one supplier, one change or one process window cuts across both (L1).

**Regulatory frame.** The PMS system uses its data, among other things, to identify needs for preventive, corrective or field safety corrective action, to contribute to the post-market surveillance of other devices and to detect trends (MDR Art. 83(3)(e), (g) and (h)). The PMS plan covers methods and tools to investigate complaints and analyse market-related experience, and effective tools to trace and identify devices for which corrective action might be necessary (Annex III, Section 1(b)). ISO 13485:2016 clause 8.4 includes trends of processes and products and data on suppliers in the analysis of data. These are short paraphrases, not legal text.

- **Computation in Gold.** The search reads exploratory metric tables that Gold computes, as ADR-012 requires. Per cohort, IMDRF code or hazard, and seriousness, they hold the number of cases, the exposure (units implanted from the affected finished-goods lots, through the genealogy and `exposure_of_lot`), the rate per 1,000 units, the expected count from the reference (same family and code, same period, without the cohort) and the p-value of the exact Poisson test of the observed against the expected count. Table `gold.kpi_structural_scan` [name: assumption], method version `scan-1.0.0`, with data state; marked exploratory.
- **Cohorts.** Component lot, supplier, part, change (before and after its effective date), manufacturing month and, as a target, process-parameter band from MES.
- **Multiple testing.** One run tests many cohorts. The job controls the false discovery rate per run (Benjamini–Hochberg) and needs a minimum count and spread: at least three cases on at least two finished-goods lots, or a difference before and after a change, at q = 0.10 [assumption]. RA and QA set q and the minima in the PMS plan (O98).
- **Candidates.** The job writes new, persisting and rising hits as scan candidates into the system of record through the case API. A scan candidate is a record type of its own, not a case, and has no reporting deadline of its own. QA and RA triage each candidate: discard with a reason, monitor, open a CAPA, or start the trend or incident path.
- **No silent awareness.** A candidate is not a trend finding under Art. 88 (ADR-012, point 3). The job records the time of detection, and QA and RA triage the candidate within a bounded time [assumption]. Once the manufacturer becomes aware of a possibly reportable incident, the deadlines of Art. 87 run from that awareness. Missing information doesn't stop or restart a deadline and doesn't delay its start; if in doubt, a timely incomplete initial report goes out (Art. 87(6) and (7), [rule 1](requirements-and-assumptions.md)). A candidate that contains serious incidents goes to the PRRC at once. Whether and when it makes the manufacturer aware of a serious public health threat under Art. 87(4) is decided by RA; the rule is open (O99).
- **Cadence and freshness.** Weekly [assumption], after the refresh of the satellite data; the PMS plan sets the cadence. Each run records the data state per Gold table, and a cohort whose source is stale is NOT_EVALUATED in that run.
- **Identity.** The job has a managed identity of its own, with item Read and one OneLake security role on the scan tables. It writes only through the case API.
- **No agent.** The search is deterministic. Later, the correlation agent could prepare a dossier for a candidate, with a scan ticket instead of a case ticket. That needs a benefit shown in the evaluation gate (section 12.24) and a decision of its own (O102).
- **Output.** A weekly report for QA and RA. Candidates and their triage feed the PSR and the PSUR as exploratory analyses, with their data state.

## 12.22 Contract 1.1.0 and the Data MCP (DI12)

Contract 1.1.0 is a minor version: it only adds ([change process](../../contracts/README.md#change-process)). Relationships that version 1.0.0 and its patch 1.0.1 (draft of 2026-11-27) already declare stay as they are; the review compares the lists (O94).

**Table T32 – Additional entities**

| Entity | Key | Source | Gold table | Tier |
|---|---|---|---|---|
| Hazard | hazard ID | risk management file; PLM `risk_ref` | `dim_hazard` | T0; description T1 |
| Part | part ID and revision | PLM `part`, `part_revision` | `dim_part` | T0 |
| ProcessParameter | parameter ID | PLM `process_parameter`; IDs and links only, values stay in Silver | `dim_process_parameter` | T0 |
| ProductionOrder, ProcessActual (target) | order ID; order and parameter | ERP, MES; for actuals only the band against the limits | `fact_production_order`, `fact_process_actual` | T0 |
| ScanCandidate | candidate ID | system of record | `fact_scan_candidate` | T0; triage note T1 |

**Table T33 – Additional relationships**

| Relationship | From → to | Source | Note |
|---|---|---|---|
| `imdrf_code_indicates_hazard` | IMDRF code → hazard, per device family | risk management file; today the list `RISK_MANAGEMENT` in `tools.py` ([mirror](../../samples/knowledge/build_knowledge.py) l. 21–32) | owned by risk management; with the expected flag and the expected rate |
| `change_effective_for_lot` | change → lot | `fact_change_lot` | effectivity by lot or by date, with `effective_from` |
| `change_affects_part`, `change_affects_parameter` | change → part, parameter | PLM `change_affected_item` | |
| `change_touches_hazard` | change → hazard | PLM `risk_ref` with object type `CHANGE` | relation `AFFECTS_CONTROL` or `ADDS_CONTROL` |
| `part_controls_hazard`, `parameter_controls_hazard` | part, parameter → hazard | PLM `risk_ref` | |
| `component_lot_of_part` | component lot → part | ERP | links the genealogy to PLM |
| `production_order_for_lot`, `actual_of_parameter` (target) | production order → lot; process actual → parameter | ERP, MES | |
| `case_exposed_to_component_lot` (derived) | case → component lot | Gold bridge `fact_case_component_lot` | one hop instead of two |
| `case_lot_changed_by` (derived) | case → change effective for its lot | Gold bridge `fact_case_change` | |
| `case_concerns_hazard` (derived) | case → hazard | Gold bridge `fact_case_hazard` | from the bound codes and the device family |

- **Reverse names.** Every relationship gets a reverse name, for example `component_lot_used_in_lot`, and `follow_relationships` may follow both directions. With the bridges, where-used takes three hops: case → component lot → lot → case (L5).
- **Dimensions of `query_metric`.** Added: component lot, supplier, part, change with before and after, hazard, manufacturing month and, as a target, process-parameter band. IMDRF annexes C, D and G as soon as they're coded.
- **Metrics.** `structural_rate`, exploratory: cases per 1,000 units per cohort, with expected count and p-value (section 12.21). `case_count_by_code`: counts by IMDRF code, hazard and seriousness, also beyond the case scope.
- **IMDRF catalogue.** The pilot catalogue gets annexes B, C, D and G and the subtree of A0102. Codes of annexes B to D come from investigations (CAPA, complaint handling), not from the incident report; annex G codes the component. The IMDRF binding accepts them only from the catalogue ([rule 9](requirements-and-assumptions.md)). Which codes each hazard covers is O93.
- **Coded complaint fields.** The IMDRF codes, part and failure mode of a complaint are T0 fields with the attribute `coded_by` (person or model). The description stays T2 and outside the Data MCP (L8). If the QMS doesn't code complaints, intake codes them under the rules for T2: Prompt Shields, and `AI_FAILED` on a hit.
- **Intellectual property.** The planned PLM and ERP extension rates design data, process windows and supplier data as intellectual property with a high need for protection, and table T16 keeps PLM to metadata. Contract 1.1.0 therefore carries IDs, relationships and, for process actuals, a band (inside, near or outside the limits) instead of nominal values and limits. The values stay in Silver behind a OneLake security role of their own [assumption]; which values may enter Gold is O103.

**Changes to the Data MCP (table T15)**

- **Case scope.** The structural neighbourhood from the structural check: the lots of the case, lots that share a component lot with them, these component lots, their suppliers and the changes effective for them, within the period of the case [assumption]. The worker writes it into the case ticket (O95).
- **Beyond the case scope.** Metrics and counts, broken down by IMDRF code, hazard and seriousness (T0 aggregates). Records stay limited to the case scope.
- **Depth.** Depth counts hops and stays at 3 or less; the bridges shorten the paths.
- **Budget.** Unchanged; each agent step of the second round gets its own.

**Prompts.** The rule "counts and rates only from `shared_statistics`" stays for decision figures. Figures from `query_metric` may be cited as investigation figures with their query ID and are labelled as hypotheses; they never replace a figure of the snapshot (L10). The correlation agent receives the structural result as an input, like `technical_correlation`.

## 12.23 Data per process step after addendum 1

**Table T34 – Who reads which data in which step**

| Step | Executor | Data | Change by addendum 1 |
|---|---|---|---|
| Intake | agent and worker | case input, device master data | none |
| Medical assessment, stage 1 | agent, Chat Completions without tools | context precomputed by the worker | none |
| IMDRF binding | worker | catalogue | annexes B, C, D and G, subtree of A0102 |
| Reconciliation | agent | QA-approved precedents | none |
| Medical verifier | agent, blinded | case input only | none |
| Statistics snapshot | worker | case rate context with `stats.py`: signals counted on the system of record, exposure from Gold `fact_exposure` with its data state | signals counted on the system of record instead of in Gold (DI13); exposure still from Gold |
| Structural check | worker | Gold structural tables and bridges; system of record for newer cases | new (DI9) |
| Correlation | agent | snapshot, candidates, worker tools, four Data MCP tools | structural result as input; case scope from it; new dimensions |
| Risk and criticality | agent and deterministic risk path | snapshot, worker tools, three Data MCP tools | investigation figures with query ID |
| Resolution, SPHT check, deadline guard | worker | rule pack | none |
| Medical review | person | case file | structural result and supplements visible |
| Medical plausibility, second round | agent profile | stage-1 result, structured hypothesis fields, structural result | new (DI10) |
| Risk with cluster view, second round | agent | as in the first pass, plus cohort metrics | new (DI10) |
| Weekly search | job | `gold.kpi_structural_scan` | new (DI11) |
| PSUR reporting | agent | metric tables through two Data MCP tools | structural metrics as exploratory analyses |

## 12.24 Evaluation gate: test and acceptance

This section replaces the A/B test of step 6 in table T27 and in the pilot change plan.

**Why the current test isn't enough.**

- **Its cases contain no hidden link.** The planted clusters S03, S04 and S09 are clusters of one finished-goods lot (L11). All 35 correct pairs of round 2 were similar-case links: 17 in run r7 and 18 in run r8 ([Test results 2.9](../evaluation/test-results.md#29-duplicates-spht-and-similar-cases)). These cases can show whether structural context removes false pairs. They can't show whether Cohors finds links that similarity misses.
- **It is small.** Recomputed from the published table, the 0.80 threshold leaves about 30 correct pairs, 15 false pairs and 6 missed pairs: precision 66.7 % (95 % confidence interval 51.0–80.0 %) and recall 83.3 % (67.2–93.6 %) [pilot measurement, recomputed; the threshold was chosen on the same data, and O90 measures the new baseline]. With about 45 predicted pairs, the 95 % interval of precision spans about ±13 percentage points (Wilson), so a gain of 10 points can't be shown. With about 180 predicted pairs it shrinks to about ±7 points.
- **It gates discovery.** If the variant with the Data MCP misses its target, the tools stay off for correlation, and the structural questions go with them (L3). This section calls the variants of the test arms, because there are four.

**Table T35 – Arms of the test**

| Arm | Content | Shows |
|---|---|---|
| A | Correlation without `query_pms_analytics`, with the 0.80 threshold (new baseline, O90) | the baseline |
| S | A plus the structural check (DI9) as input | the value of the fixed check: S against A |
| B | S plus the Data MCP tools through the worker (stage 1) | the value of free questions beyond the fixed check: B against S |
| C | B plus the second round (DI10) | the value of the second round: C against B |

If B misses its target, C runs again as S plus the second round before the round is released.

**Table T36 – Scenarios with hidden links (HL) and negative controls (N)**

| ID | Type | Path and data | Instances | Expected |
|---|---|---|---|---|
| HL-01 | Effective supplier change on the hazard of the coded problem | S09a–d on GLVR-2025-033; `CR-GLVR-2025-012` → P-GLVR-1.2 (VPS coating) → RR-007 → HAZ-GLVR-07; A0103 → HAZ-GLVR-07; existing data | 1 | K3 MATCH; trigger R2; the second round judges A0103 against A0102 |
| HL-02 | Deviation with a failed retained sample (positive control of today's path) | target case S04b (field fracture), with S04a (internal test finding), on GLVR-2025-015; `DEV-GLVR-2025-002` → PP-GLVR-B-04 → HAZ-GLVR-02; DV-005 FAIL at 4.1 million cycles; existing data | 1 | K3 MATCH; K6 LINK with the failed retained-sample test DV-005 |
| HL-03 | Shared component lot within the family | one stem-body forging lot (P-GLVR-1.1, SUP-EXAMPLE-TIFORGE) in two Gelvaro lots; two fractures on each lot, so no lot reaches the same-lot rule; new genealogy rows and signals | 2 | K2 LINK across both lots; scan candidate for the component lot |
| HL-04 | Shared component lot across families | one Ti-6Al-4V ELI forging lot of SUP-EXAMPLE-TIFORGE in Gelvaro stem bodies (P-GLVR-1.1) and Lorvinta tibial plateaus (P-LRV-1.2), which already name this supplier and material in the PLM extract; one fracture in each family | 2 | K2 LINK across families; K3 NOT_EVALUATED for Lorvinta, because its pilot risk file maps no hazard to a fracture |
| HL-05 | Supplier change effective by date | a supplier change of the HA top coat (P-GLVR-1.3) for lots made after a date, with a new risk reference to HAZ-GLVR-07; loosenings on three lots after the date and none before | 2 | K3 MATCH after the date (with O93); before and after split in `query_metric`; scan candidate for the change |
| HL-06 | Process parameter outside its limits (target) | pickling time after heat treatment (PP-GLVR-B-02, 12–15 min, controls HAZ-GLVR-02 through RR-003) at 10 min in the production orders of one lot; fractures on that lot; synthetic MES rows | 2 | K7 MATCH; without MES data K7 NOT_EVALUATED |
| HL-07 | Late evidence | a CAPA or a failed test for the component lot of an open case arrives after the first pass | 2 | trigger R3; second round; supplement; no decision changes automatically |
| HL-08 | Link outside the fixed checks | a near-limit test result on another component lot of the same supplier in the same month, or a CAPA on a sister part of the same material | 3 | arm S: NONE for this link, by design; arms B and C should find it |
| N-01 | Clean lot | GLVR-2024-077, no effective change; one loosening and one fracture | 1 | K3 NONE; no structural cause adopted |
| N-02 | Product without changes | Lorvinta lots LRV-2025-014, LRV-2025-029 and LRV-2025-044 | 1 | K3 NONE |
| N-03 | No retroactive effect | `ECO-GLVR-2025-011`, effective from 2025-12-01; cases on lots made before | 2 | no link to the ECO |
| N-04 | Confounder | a fracture on GLVR-2025-033 | 2 | K3 LINK without MATCH (HAZ-GLVR-07, not HAZ-GLVR-02); the coating change isn't adopted as the cause |
| N-05 | Shared component lot without excess | where-used finds lots whose case counts match the expectation | 3 | K2 LINK; no scan candidate; no cluster adopted |
| N-06 | Look-alike narratives without a structural tie | similar texts; different lots, component lots and suppliers | 3 | K1 to K4 NONE; no pair |

- **Instances.** 15 positive and 12 negative instances; without MES data, 13 positive. An instance is one scenario with its own lots and signals; it counts as a hit for an arm only if the expected link is found in every run of that arm.
- **Data.** The cases of round 2, the PLM landing zone in Gold, and the synthetic ERP genealogy, LIMS and MES rows that the scenarios need, from a generator next to [`generate_plm_testdata.py`](../../extensions/plm/generate_plm_testdata.py) (O100). New lots go into `HELD_OUT_MARKERS` ([`test_samples.py`](../../backend/tests/test_samples.py) l. 20), so they never become knowledge or precedents.
- **Medical labels.** A physician sets the expected plausibility judgement of each scenario before the first run (O101).

**Table T37 – Measures**

| Measure | Definition | Arms |
|---|---|---|
| Pair precision, pair recall | as in the A/B test so far, on the round-2 cases and on the scenarios | all |
| Hit rate | share of positive instances in which the expected link (object and hazard) is adopted as evidence, or reported as MATCH or LINK in arm S | S, B, C |
| False-alarm rate | share of negative instances with an adopted structural cause | S, B, C |
| Too-lax ratings | as today ([Test results 2.3](../evaluation/test-results.md#23-error-direction)) | all |
| Plausibility agreement | agreement of the second round with the physician's expected judgement | C |
| Effort | queries, tokens, cost and duration per case; share of exhausted budgets; trigger rate of the second round | B, C |

**Statistical design**

- All arms run on the same cases, so the comparisons are paired. Each arm runs at least twice, as in round 2, and three times if the run time allows [assumption].
- Precision and recall get 95 % intervals from a bootstrap clustered by case; so do the paired differences S−A, B−S and C−B.
- Hit and false-alarm rates get exact Clopper-Pearson intervals. With 12 hits in 12 positive instances, the interval starts at 73.5 %; with 6 of 6 it would start at 54.1 %. With no false alarm in 12 negative instances, the upper bound is 26.5 %; with 24 instances it is 14.2 %. The set therefore holds at least 12 positive and 12 negative instances.
- Targets and margins are fixed before the first run (O82). A result whose interval doesn't clear the target counts as not shown, and so as missed.
- **Run time.** In round 2 the backend processed about 20 cases per hour, and one run took about 3 to 4 hours; a third repetition was dropped for that reason ([Test results 2.6](../evaluation/test-results.md#26-run-to-run-consistency)). Four arms with three runs each are 12 runs, or 36 to 48 hours at that rate before the scenarios add cases [assumption]. More lanes are the lever.

**Acceptance**

- **Structural check (DI9).** It is deterministic, so its acceptance is functional: every positive instance with a modelled link gives the expected MATCH or LINK, no negative instance gives MATCH, and missing data give NOT_EVALUATED, never NONE. A deviation is a defect, not a rate.
- **Data MCP for correlation (B against S).** Pair precision higher than in arm S; recall not lower than in arm S beyond a tolerance; the tolerance, the minimum number of true pairs with structural context and the test procedure are fixed in advance (O82); no more ratings that are too lax, and a hit rate on HL-08 at or above its target; cost and query counts recorded.
- **Second round (C against B).** No more ratings that are too lax, no later deadline, plausibility agreement at or above its target; trigger rate and effort recorded.
- **On a miss.** If B misses a target, the Data MCP tools stay off for correlation, as before. The structural check and the weekly search stay, because they don't depend on an agent. If C misses a target, the second round stays off; the deterministic links to earlier open cases (section 12.19) stay.

## 12.25 Decisions DI9 to DI13

DI9 to DI13 were decided on 2026-11-27. They don't anticipate O88.

**Table T38 – Decisions DI9 to DI13**

| No. | Decision | Section |
|---|---|---|
| DI9 | A fixed, deterministic structural check runs for every case on the decision track. Its result is a snapshot and an input, not a decision, and it doesn't depend on the release of the Data MCP for an agent. | 12.19 |
| DI10 | A conditional second round runs by rule after the first pass: medical plausibility of adopted hypotheses, risk with the cluster view, and supplements to linked cases. It can only tighten and never delays a deadline. | 12.20 |
| DI11 | A case-independent search runs weekly over component lots, suppliers, parts, changes and process parameters, on exploratory Gold metrics with exposure and control of the false discovery rate. Its candidates go to QA and RA, not into cases. | 12.21 |
| DI12 | Contract 1.1.0 adds hazards, parts, process parameters, production actuals (target), change details, derived bridges and reverse names. The case scope of the Data MCP is the structural neighbourhood of the case. | 12.22 |
| DI13 | Exception to ADR-012: the worker computes the case rate context at assessment time on the system of record, with the same versioned method library (`stats.py`) that serves as the CI reference. Gold stays the only computation of the PMS plan indicators. | 12.5, 12.19 |

## 12.26 Steps, risks and changed sections

**Table T39 – Implementation steps (changes and additions to table T27, in the numbering of the pilot change plan)**

| Step | Content | Acceptance | Depends on |
|---|---|---|---|
| 1 (extended) | contract 1.1.0 (tables T32, T33); IMDRF catalogue with annexes B, C, D and G and the A0102 subtree; until the hazard mapping comes from the risk management file, a test compares it with `RISK_MANAGEMENT` in `tools.py` | review by RA, QA, risk management and the data owners; contract tests (`test_data_contract.py`) | O93, O94 |
| 2 (extended) | bridges `fact_case_component_lot`, `fact_case_change`, `fact_case_hazard` and `gold.kpi_structural_scan`, with data-state stamps; PLM landing zone and synthetic ERP genealogy in Gold (O117); the trend evaluation starts on "new Gold version ready", and the freshness contract sets a fixed maximum cadence; the case rate context gets no Gold table (DI13) | as in table T27 | as in table T27 |
| 4 (extended) | worker OneLake roles for the new tables; the search job gets its own managed identity in exactly one role; before the switch to user identity mode, record the table-valued and scalar functions the switch removes | negative tests per role; a contract test checks the OneLake roles against the Gold tables, because renaming a table breaks the association with its roles | as in table T27 |
| 5 (extended) | case scope from the structural neighbourhood; counts beyond it by code, hazard and seriousness; reverse names; new `query_metric` dimensions; prompts (L10) | negative tests that try to bypass the case scope, because the case scope lives only in the Data MCP code and OneLake RLS supports only single-expression tables, without dynamic or multi-table RLS | as in table T27 |
| 5a (new) | structural check with method version and snapshot (DI9) | functional tests on table T36 | steps 1, 2 and 4; O92, O93, O95 |
| 5b (new) | second round with the profile `medical_plausibility` (DI10) | arm C | steps 5 and 5a; O96, O97 |
| 6 (replaced) | evaluation gate with arms A, S, B and C and the scenarios of table T36 | measures of table T37 and acceptance of section 12.24 | steps 5, 5a and 5b; O82, O90, O100, O101, O116, O117 |
| 7 (extended) | `medical_plausibility` follows the call path that ADR-010 records, one path or the recorded exception (O121); strict output schema | eval gate | per change |
| 8 (new) | weekly search: `gold.kpi_structural_scan`, job, scan candidate, triage (DI11) | method and parameters in the PMS plan; replay on table T36 | steps 1, 2 and 4; O98, O99, O103 |

According to Learn, OneLake row-level security supports only single-expression tables, without dynamic or multi-table RLS; switching the access mode removes table-valued and scalar-valued functions; and renaming a table breaks the association with its OneLake security roles, whose policies don't migrate automatically ([fabric/onelake/security/sql-analytics-endpoint-onelake-security](https://learn.microsoft.com/en-us/fabric/onelake/security/sql-analytics-endpoint-onelake-security), as of 2026-11-21, retrieved 2026-11-27).

**Costs.** The structural check adds Gold queries per case, the second round adds agent calls for the triggered cases, and the weekly search adds one materialization and one job run per week. None of them needs a new licence. The amounts are [open]; arm C measures the trigger rate, which drives the agent costs.

**Table T40 – Additional risks (continues table T26)**

| Risk | Effect | Countermeasure |
|---|---|---|
| The structural check shows too many links | reviewers stop reading them | MATCH only when hazards meet; LINKs grouped; false-alarm rate in the gate; which links reach the reviewer is O92 |
| The second round tightens too often | more protective deadlines and more work | it tightens only as a dissent does; trigger rate measured in arm C; at most two rounds per case |
| The search finds chance hits | investigations without a cause | control of the false discovery rate, minimum count and spread, exploratory label, triage by QA and RA |
| A candidate with serious incidents is assessed late | a deadline under Art. 87(4) is missed | candidates with serious incidents go to the PRRC at once; rule O99 |
| The hazard mapping is wrong or incomplete | a MATCH is missed or wrong | owned by risk management, versioned in the contract and checked by a contract test; NOT_EVALUATED where a mapping is missing |
| A recode moves cases out of an indicator | a trend disappears unnoticed | the recoding proposal shows its effect on the indicators, and a person accepts it (O93) |
| Genealogy and deliveries contain personal data | data protection | only market, country, quantity and date; the data protection impact assessment covers the search (O89) |
| PLM and ERP data are intellectual property with a high need for protection | disclosure | one OneLake security role per identity; T1 only after Prompt Shields; no drawings in Gold |
| More load on Gold | throttling of the capacity | materialized bridges; load measured with O78 |
| Supplements to decided cases | unclear case status | review task, never an automatic change |

**Table T41 – Sections changed by addendum 1**

| Section | Change |
|---|---|
| 12.1 | reference to the limits L1 to L12 (table T29) |
| 12.2 | the structural check on the decision track; the second round and supplements |
| 12.3 | table T15: case scope, counts beyond it, reverse names, depth in hops, budget per round |
| 12.4 | table T16 and the list of relationships, extended by tables T32 and T33; contract 1.1.0 |
| 12.5 | exploratory structural metrics in Gold, `gold.kpi_structural_scan`; the case rate context as the exception DI13 |
| 12.7 | table T18: profile `medical_plausibility` without Data MCP tools; identity of the search job |
| 12.8 | coded complaint fields as T0 |
| 12.10 | table T22: the profile `medical_plausibility` follows the call path that ADR-010 records, one path or the recorded exception (O121) |
| 12.11 | table T23 extended by DI9 to DI13 (table T38) |
| 12.13 | table T25: the case rate context stays in the worker (DI13) |
| 12.14 | table T26 extended by table T40 |
| 12.15 | table T27: steps 1, 2, 4, 5 and 7 extended, steps 5a, 5b and 8 added, step 6 replaced (table T39) |
| 12.16 | the pilot change plan also applies DI9 to DI13; the amendment of [ADR-002](../decisions/ADR-002-orchestration.md), the [sample scenarios](../../samples/SCENARIOS.md), the [contract README](../../contracts/README.md) and the prompts of correlation, risk and medical assessment change with its steps |
| 12.17 | open points O92 to O121 (section 12.27) |
| [0 Summary](README.md) | diagram 13; row of section 12 |
| [4.1 Integration via OneLake](onelake-integration.md) | the structural check and the weekly search as readers of Gold |
| [4.4 Security against prompt injection and other LLM risks](llm-security.md) | only structured fields pass from the investigation agents to the medical plausibility step; exception of the medical stages with O121 |
| [10 Open points](open-points.md) | section 10.12 extended by O92 to O121 |
| [11 Sources, icons and files](sources-and-icons.md) | IMDRF annexes, release 2025; diagram 13 |

## 12.27 Open points O92 to O121

O92 to O103 are new. O104 to O120 give a number to the open points that the pilot change plan lists without one or names as *open* in its text. O121 was added when addendum 1 was merged into this page.

**Table T42 – Open points O92 to O121**

| No. | What is open | Proposed owner | Section or step |
|---|---|---|---|
| O92 | Structural check: checks K1 to K7, result values, which LINKs reach the reviewer, owner of the method version | RA, QA | 12.19 |
| O93 | Mapping from IMDRF codes to hazards as contract data: owner, coverage per family (A0102 and A0103 for Gelvaro Pro), effect of a recode on the PMS plan indicators | risk management, RA | 12.20, 12.22 |
| O94 | Contract 1.1.0 against 1.0.1: duplicates, names and reverse names of relationships, bridges | data owners | 12.22 |
| O95 | Case scope as structural neighbourhood: period, maximum number of objects, data protection | RA, data protection | 12.22 |
| O96 | Second round: triggers R1 to R4, maximum rounds, profile `medical_plausibility` (model, prompt, evaluation), amendment of ADR-002 | architecture, medical | 12.20 |
| O97 | Supplements to decided and reported cases: workflow, roles, check for a follow-up report | RA, PRRC | 12.20 |
| O98 | Weekly search: cohorts, reference, method, level q, minimum count and spread, cadence; part of the PMS plan | RA, QA | 12.21 |
| O99 | When a candidate with serious incidents makes the manufacturer aware under Art. 87(4) | RA, PRRC | 12.21 |
| O100 | Synthetic ERP genealogy, LIMS and MES data for the scenarios; generator; held-out markers | architecture | 12.24 |
| O101 | Physician's expected judgement per scenario | medical | 12.24 |
| O102 | Optional agent dossier for scan candidates, with a scan ticket | architecture | 12.21 |
| O103 | MES as a source: which actual values, their provenance and trust tiers, and which values and limits may enter Gold | QA, data owners | 12.22 |
| O104 | Whether the change counters on eight tables stay | architecture | plan, step 2 |
| O105 | Emergency runbook for a Gold outage, including how long a trend evaluation may wait for Gold; go-live prerequisite | RA, QA, operations | plan, step 2 |
| O106 | Whether a rate criterion that can't be evaluated because the worker computation of the case rate context fails counts as open, with the 2-day protection until the medical reviewer decides, or only flags the case; go-live prerequisite | RA, QA | plan, step 2 |
| O107 | How the case rate context accounts for the signal being assessed and for the signals since the last Gold refresh; closed by DI13 (2026-11-27) | RA, QA | plan, step 2 |
| O108 | Which Gold table holds the case rate context; no longer applies (DI13) | architecture | plan, step 2 |
| O109 | How long Delta keeps old versions, compared with the snapshots in the case file | architecture, QA | plan, step 2 |
| O110 | Snapshots with a hash for the rest of what an agent sees: the case context from the worker and the results of the worker's function tools; go-live prerequisite | architecture | plan, steps 2 and 5 |
| O111 | The migration that drops `pms.mirror_heartbeat` | architecture | plan, step 2 |
| O112 | Counting rule of the periodic reports, and an FSCA metric | RA, QA | plan, step 2 |
| O113 | Jobs that need workspace rights | operations | plan, step 4 |
| O114 | Inventory of the agent identities | operations | plan, step 4 |
| O115 | Decided on 2026-11-27: agents get no index rights; the worker runs `search_knowledge_base` and `find_similar_signals` with Search Index Data Reader; the hosted tool isn't used. In the pilot, the app identity keeps Search Index Data Contributor for the index writes of the backend; target: a write identity of its own [assumption] | architecture | plan, steps 4 and 7 |
| O116 | Pair metrics in the evaluation tooling, now with the measures of table T37 | architecture | plan, step 6 |
| O117 | Loading the PLM landing zone and the synthetic ERP genealogy into Gold, for the structural check and the evaluation gate | architecture | plan, steps 2 and 6 |
| O118 | Status values of the contract beyond `draft` | data owners | plan, step 1 |
| O119 | Decided on 2026-11-27: the Data MCP checks its own free-text results in both stages; the worker checks the free text from its function tools; API Management isn't the check point, though the call may run through the dedicated API in API Management [assumption]; `llm-content-safety` stays an additional layer (O37) | architecture | plan, step 7 |
| O120 | Which engines `FOUNDRY_IQ_RETRIEVAL` keeps | architecture | plan, step 7 |
| O121 | Medical stages on the Responses API: a model for medical assessment and medical reconciliation that passes the evaluation gate, or the ADR-010 exception stays | architecture, medical | 12.10; plan, step 7 |

## Related

- [Lessons learned](../pilot-target/lessons-learned.md)
- [Pilot change plan for data and identity](../pilot-target/change-plan-data-and-identity.md)
- [ADR-012: One metrics engine in Gold; every consumer reads the same metric tables](../decisions/ADR-012-one-metrics-engine-in-gold.md)
- [Data contract](../../contracts/cohors-data-contract.yaml)
- [Integration via OneLake](onelake-integration.md)
- [Agent 365 and agent identities](identity-and-agent-365.md)
- [Security against prompt injection and other LLM risks](llm-security.md)
- [GA and preview status](ga-preview-status.md)
- [Open points](open-points.md)
- [ADR-005: Fabric and OneLake as the extension layer for external systems](../decisions/ADR-005-fabric-onelake-extension.md)
