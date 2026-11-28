# Pilot change plan: data and identity

> **Phase:** Pilot target (next planned step) · **Status:** Adopted concept, not implemented, start open · **As of:** 2026-11-28

## What this page answers

- Which changes the pilot makes to its data and identity architecture, and in which order.
- When each step is done, and which acceptance criterion confirms each rating in ADR-012.
- Which agents may ask their own questions after the plan, with which tools, identity and data.
- What goes away, what is added and what stays, with the risks and open items.

Under MDR Art. 88(1) the manufacturer reports any statistically significant increase in the frequency or severity of non-serious incidents or expected undesirable side-effects, established against their foreseeable frequency or severity during a specific period, and specifies in the PMS plan how the increase is established and which observation period applies. Annex III, Section 1(b) requires the PMS plan to name the assessment methods, indicators and threshold values, and Art. 86(1) requires the periodic safety update report (PSUR) to report the results and conclusions of these analyses. Serious incidents keep their deadlines under Art. 87(3) to (5), and the person responsible for regulatory compliance (PRRC) ensures that the PMS and reporting obligations are met (Art. 15(3)(c) and (d)). ISO 13485:2016 asks the manufacturer to validate computer software used in the quality management system before first use and after changes (clause 4.1.6) and to keep records legible, identifiable and retrievable (clause 4.2.5). This plan changes how Cohors computes these figures, how agents reach them and with which identities. RA and QA own the PMS plan, the data contract and the acceptance of each step; data owners assign the trust tiers; architects and operations carry out the steps. Terms follow the [Glossary](../glossary.md), in particular [case](../glossary.md#case), [ledger](../glossary.md#ledger), [eval gate](../glossary.md#eval-gate), [blinded verifier](../glossary.md#blinded-verifier), [similar-case link](../glossary.md#similar-case-link) and [Fabric add-on](../glossary.md#fabric-add-on). See [Post-market surveillance](../case-study/README.md). Legal provisions are short paraphrases of the [consolidated MDR of 2026-11-09 on EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:02017R0745-20261109), retrieved 2026-11-23; they are not legal text.

> [!IMPORTANT]
> Cohors is a prototype. It is not a medical device and has not been validated under ISO 13485 or IEC 62304. This page is not legal advice. Cases, people, clinics, the manufacturer and its products in the examples are fictional. IMDRF codes and terms, references to the MDR and MDCG guidance (paraphrased) and the MHRA and ANSM excerpts in the connector test fixtures are real public content; see [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).

**Status.** This is a plan. Nothing in it is implemented. The steps start after publication; the start date is *open*. Only the data contract ([`contracts/`](../../contracts/README.md)) and its test ([`test_data_contract.py`](../../backend/tests/test_data_contract.py)) exist, and they have no effect at runtime. The plan carries out the decision items DI1 to DI13 of the [production change concept](../production-architecture/data-and-identity-change-concept.md) and [ADR-012](../decisions/ADR-012-one-metrics-engine-in-gold.md); for DI5 it covers stage 1 only. Stage 2 is not part of this plan; the production change concept lists it as the target path, not released. Its release, and whether agents use MCP servers directly or through the worker, including live access to satellite systems and cases that write, are decided after the change concept is complete and on its basis (O88). No step and no acceptance criterion in this plan depends on that decision. The findings behind the plan are in [Lessons learned](lessons-learned.md). The target state after all steps is described in [Pilot target architecture](README.md).

| Decision item | What it decides | Steps |
|---|---|---|
| DI1 | Two tracks: a fixed decision track and an investigation track whose results are hypotheses | 5, 6 |
| DI2 | The term model is a versioned contract in the repository | 1 |
| DI3 | One metric computation in Gold | 2, 3 |
| DI4 | Gold, Direct Lake on OneLake and OneLake security | 2, 3, 4 |
| DI5 | Agent identity through the Data MCP; this plan covers stage 1 only, in which the worker calls the Data MCP | 4, 5 |
| DI6 | Prompt protection by trust tier | 1, 7 |
| DI7 | Foundry adjustments | 7 |
| DI8 | Fabric IQ stays outside the case path | 7 and [Fabric IQ and the pilot ontology](#fabric-iq-and-the-pilot-ontology-di8) |
| DI9 | A fixed, deterministic structural check per incident case on the decision track; its result is a snapshot and an input, not a decision | 5a, 6 |
| DI10 | A conditional second analysis round by rule; it only tightens and delays no deadline | 5b, 6 |
| DI11 | A case-independent weekly search on exploratory Gold metrics | 8 |
| DI12 | Contract 1.1.0, and the structural neighbourhood as the case scope of the Data MCP; planned, not implemented before publication | 1, 2, 5 |
| DI13 | Exception to ADR-012: the worker computes the case rate context at assessment time on the system of record, with the versioned `stats.py` that serves as the CI reference; Gold stays the only computation of the PMS plan indicators | 2 |

DI9 to DI13 were decided on 2026-11-27. Like the rest of the plan, they cover stage 1 only and don't anticipate O88.

## The target at a glance

The decision track stays fixed: the worker controls the flow, and agents read only through tools that the worker runs. Today the run record holds a hash of each agent's output and of its prompt, but not of the case context the agent saw. Step 2 adds snapshots with a hash for Gold values, and step 5 for cited Data MCP results; snapshots of the rest of the context are O110. The investigation track lets the correlation, risk and PSUR reporting agents ask their own questions through typed Data MCP tools on Gold. In this plan the worker makes these calls (stage 1), and every result is a hypothesis until the worker adopts it as evidence and a person decides. Step 5a adds a fixed structural check per incident case on the decision track, step 5b a second analysis round by rule, and step 8 a case-independent weekly search.

```mermaid
flowchart TD
  SOR[("System of record<br/>Azure SQL with ledger tables")]
  SAT[/"PLM, ERP, QMS, LIMS<br/>target state"/]
  CON["Data contract<br/>entities, keys, metrics, trust tiers"]
  GOLD[("Gold in OneLake<br/>materialized tables with data-state stamp")]
  SEM["Semantic model<br/>Direct Lake on OneLake,<br/>sums and display only"]
  OUT[/"Reports, PSUR tables,<br/>Data Agent of the business units"/]
  WORKER["Case worker<br/>stamp check, Prompt Shields by tier,<br/>snapshot with Delta version and SHA-256"]
  MCP["Data MCP proof of concept<br/>four read tools, budget, audit"]
  DEC(["Decision-track agents<br/>intake, medical, reporting, literature"])
  VER(["Medical verifier<br/>blinded"])
  INV(["Correlation, risk and<br/>PSUR reporting agents"])
  PEOPLE{{"Medical, RA and PRRC<br/>decide"}}

  SOR -->|"mirroring, materialization"| GOLD
  SAT -.->|"replication, target state"| GOLD
  CON -->|"defines"| GOLD
  GOLD -->|"SQL analytics endpoint,<br/>user identity mode"| WORKER
  GOLD -->|"shortcut"| SEM
  SEM --> OUT
  WORKER -->|"precomputed context"| DEC
  WORKER -->|"precomputed context"| INV
  WORKER -->|"case input,<br/>no OneLake context"| VER
  INV -->|"function tool request"| WORKER
  WORKER -->|"stage 1"| MCP
  MCP -->|"one managed identity per role"| GOLD
  INV -.->|"stage 2: agent identity,<br/>target path, not released (O88)"| MCP
  VER -.-x|"no access"| GOLD
  WORKER -->|"proposals, snapshots,<br/>adopted evidence"| SOR
  PEOPLE -->|"decide through the case API"| SOR

  classDef agent fill:#dbeafe,stroke:#1d4ed8,color:#0b1f4d
  classDef core fill:#e5e7eb,stroke:#374151,color:#111827
  classDef human fill:#fde68a,stroke:#b45309,color:#422006
  classDef ext fill:#ffffff,stroke:#6b7280,color:#111827,stroke-dasharray:4 3
  classDef ledger fill:#dcfce7,stroke:#15803d,color:#052e16
  class DEC,VER,INV agent
  class CON,SEM,WORKER,MCP,GOLD core
  class PEOPLE human
  class SAT,OUT ext
  class SOR ledger
```

| Shape | Meaning |
|---|---|
| Stadium, blue | An agent proposes. |
| Rectangle, grey | Deterministic part: contract, worker, Data MCP, semantic model. |
| Cylinder, grey | Gold in OneLake, a derived copy of the system of record. |
| Cylinder, green | System of record with ledger tables. |
| Hexagon, yellow | A person decides. |
| Slanted, dashed | Target state, or outside the case path. |

Source: [`diagrams/pilot-change-plan-data-and-identity.mmd`](../diagrams/pilot-change-plan-data-and-identity.mmd). Solid lines are planned or stay; dashed lines are the target state; the crossed line means no access. The dashed line from the investigation agents to the Data MCP is stage 2. Stage 2 is not part of this plan; the production change concept lists it as the target path, not released (O88). With direct access the Data MCP itself would have to create the snapshots and hashes (see [step 5](#step-5-data-mcp-proof-of-concept-stage-1)). The AI Search indexes and `search_knowledge_base` are not shown.

## What changes at a glance

| Area | Pilot today | After the plan | Step |
|---|---|---|---|
| Art. 88 indicators | Three computations: `stats.py` (binding), T-SQL views on the mirror and DAX measures in the semantic model, kept equal by 27 tests, a live consistency job and the measure `Consistency Deviations` | One computation in Gold metric tables; `stats.py` is the test oracle in CI | 2, 3 |
| Freshness | Fabric figures are used only if a watermark check over 10 tables matches exactly; a 60-second circuit breaker and 5 fallback reasons decide when Azure SQL computes instead. A heartbeat keeps the freshness display of Power BI and the Data Agent current; it is off by default, and the pilot sets its interval to 300 seconds (decision of 2026-11-23; [Fabric README, setup step 5](../../fabric/README.md#setup-sequence); [Deployment guide, F4](../pilot/installation/README.md#f4-activate-in-three-blocks)) | Every Gold table carries a data-state stamp; a stale or missing stamp flags the case; there is no second computation | 2 |
| Case rate context | `stats.py` computes it at run time for the correlation and risk agents and for the rate criterion of the SPHT check; during the assessment it reads Azure SQL, which includes the signal being assessed | The worker computes it at assessment time on the system of record with the versioned `stats.py` (DI13); it is not a Gold metric; a missing value is flagged and counts as not evaluated, never as not met (O106) | 2 |
| Semantic layer | A semantic model on the analytics views, with individual `SELECT` grants on the 12 objects it reads, and the ontology `PmsOntology` on 13 further views | The data contract in the repository is the term model; the semantic model reads Gold; the ontology stays until O85 | 1, 3 |
| Agent data access | Correlation and risk can ask the Fabric Data Agent through the backend tool `query_pms_analytics`; on the deployed pilot the tool is off after a 401 response ([Limitations](../evaluation/limitations.md#5-preview-dependencies)) | Correlation, risk and PSUR reporting request typed Data MCP tools through the worker (stage 1); the Data Agent leaves the case path | 5, 7 |
| Identity towards Fabric | The identity of the backend and jobs is workspace Contributor with Read and ReadData; an app registration reads the Data Agent, the semantic model and 12 objects | Item Read plus exactly one OneLake security role per identity; one managed identity per Data MCP role | 4 |
| Untrusted text | No prompt-attack detection, and untrusted text is not delimited ([open point O135](../production-architecture/open-points.md#1013-hardening-before-production)) | A trust tier per field; before an agent sees free text, the worker checks the text from its function tools and the Data MCP the text in its own results with Prompt Shields, and both delimit and mark it | 1, 5, 7 |
| Knowledge | Three paths: hosted index tools, hosted knowledge-base tools and the audited backend tool `search_knowledge_base` with three engines | Documents only through `search_knowledge_base`, similar cases only through `find_similar_signals`; agents hold no index rights, and the worker reads with Search Index Data Reader | 4, 7 |
| Model calls | Responses API with an agent reference; `medical_assessment` and `medical_reconciliation` run on `gpt-6.2-astra` through Chat Completions without tools | One call path, or an exception recorded with its reason in ADR-010 | 7 |
| Agent versions | The backend uses the latest version and creates a missing agent at run time | Versions are pinned from CI; the run record holds the definition hash | 7 |
| Output format | JSON mode; function tools with `strict=False` | Strict schemas; the worker still validates | 7 |
| Settings | Six switches for data paths: `FABRIC_ANALYTICS_ENABLED`, `FABRIC_DATA_AGENT_ENABLED`, `FABRIC_DATA_AGENT_OBO_ENABLED`, `FOUNDRY_IQ_TOOLS_ENABLED` and `HISTORICAL_INDEX_LIVE_ENABLED` in `config.py`, and `FOUNDRY_DISABLE_SEARCH_TOOL` in `create_or_update_agents.py`; `FOUNDRY_IQ_RETRIEVAL` and `FABRIC_DATA_AGENT_RETRIEVAL` also choose engines | Five switches go with the paths they control; `HISTORICAL_INDEX_LIVE_ENABLED` stays for the index of similar cases | 2, 7 |

## Steps

| Step | Change | Depends on | Open items |
|---|---|---|---|
| 1 | Term model v1 | – | O81, O84, O93, O94, O103, O118 |
| 2 | Gold metric tables and data-state stamp | 1 | O77, O78, O104 to O112, O117 |
| 3 | Semantic model on Gold | 2 | O78, O79 |
| 4 | Role identities and OneLake security | 1 | O80, O113, O114, O115 |
| 5 | Data MCP proof of concept, stage 1 | 2, 4 | O81, O84, O87, O95, O110 |
| 5a | Structural check per case (DI9) | 1, 2, 4 | O92, O93, O95, O103 |
| 5b | Second analysis round (DI10) | 5, 5a | O96, O97 |
| 6 | Evaluation gate with structural context: arms A, S, B and C | 5, 5a, 5b | O82, O90, O100, O101, O116, O117 |
| 7 | Foundry adjustments and prompt protection | Per change; see the table in step 7 | O84, O85, O86, O91, O115, O119, O120, O121 |
| 8 | Case-independent weekly search (DI11) | 1, 2, 4 | O98, O99, O102, O103 |

### Step 1: Term model v1

The data contract [`cohors-data-contract.yaml`](../../contracts/cohors-data-contract.yaml) is the term model: entities, keys across system boundaries, relationships, the IMDRF hierarchy as a dimension, metric definitions and a trust tier per field ([`contracts/README.md`](../../contracts/README.md)). Version 1.0.2 is a draft.

**Changes.**

- RA, QA and the data owners review the contract in a pull request with four-eyes review (O81).
- Each entity gets a named data owner, and each field a trust tier; a field of unknown provenance stays T2 (O84).
- The derived artifacts (Data MCP tool schemas, Gold contract tests, semantic model descriptions and synonyms, agent and Data Agent instructions, and Gold documentation) are described for release 1.0.1; this step does not generate them.
- Contract 1.1.0 adds what tables T32 and T33 in section 12.22 of the [production change concept](../production-architecture/data-and-identity-change-concept.md) describe (DI12): hazards, parts, process parameters, production orders and process actuals as a target, scan candidates, change details, derived bridges and a reverse name per relationship. It is a minor version ([change process](../../contracts/README.md#change-process)); how it differs from 1.0.1 is O94. It is planned and not implemented before publication.
- The IMDRF seed gets Annexes B, C, D and G and the A0102 subtree, and the binding accepts catalogue codes only (O93).
- The mapping from IMDRF codes to hazards becomes contract data. Until it comes from the risk management file, a test compares it with `RISK_MANAGEMENT` in [`tools.py`](../../backend/app/agents/tools.py) l. 33 (O93).
- Coded complaint fields are T0, with `coded_by`; the description stays T2.
- For process actuals the contract carries a band (inside, near or outside the limits) instead of nominal values and limits; the values stay in Silver behind a OneLake security role of their own [assumption], and which values may enter Gold is O103.

**Done when.**

- The reviews are recorded in the pull request, and the contract status changes from `draft` to a released status. The contract defines no status values beyond `draft` yet (O118).
- `test_data_contract.py` passes against the pilot ontology, the views and the backend.

### Step 2: Gold metric tables and data-state stamp

This step carries out points 1, 2 and 4 to 6 of the ADR-012 decision, with exception DI13 for the case rate context; step 3 carries out point 3.

**Changes.**

- The Art. 88 metrics become Gold metric tables, built as materialized lake views, or as notebooks where a materialized lake view can't express the metric (O78). Materialized lake views authored in Spark SQL are generally available: a Fabric blog post announced this on 2026-03-18, and the Microsoft Learn page "What's new in Microsoft Fabric" lists it under September 2026 ([GA and preview status](../production-architecture/ga-preview-status.md), point 12). Views authored in PySpark are preview and refresh fully only ([Microsoft Learn: Overview of materialized lake views](https://learn.microsoft.com/fabric/data-engineering/materialized-lake-views/overview-materialized-lake-view), retrieved 2026-11-26), and incremental refresh for updates and deletes is preview ([Microsoft Learn: Enable optimal refresh for deletes and updates in materialized lake views](https://learn.microsoft.com/fabric/data-engineering/materialized-lake-views/optimal-refresh-handling-deletes-updates), retrieved 2026-11-26).
- Every Gold table version carries a data-state stamp. The contract takes its fields from the production change concept: source, last applied change, materialization time, schema version and row count [assumption].
- The readers switch to Gold: the indicator results in [`trend.py`](../../backend/app/services/trend.py) l. 26–41, the event series in [`tools.py`](../../backend/app/agents/tools.py) l. 275–315 (not for the case rate context: under DI13, `stats_snapshot` in l. 242–273 keeps reading it from the system of record), the KPI aggregates in [`api.py`](../../backend/app/api.py) l. 982–994 and, until step 7 removes it, the view access in [`fabric_retrieval.py`](../../backend/app/agents/fabric_retrieval.py) l. 113–119.
- The case rate context does not become a Gold metric (DI13). The worker computes it at assessment time on the system of record, with the versioned `stats.py` that serves as the CI reference, as the pilot does today: `stats_snapshot` in [`tools.py`](../../backend/app/agents/tools.py) (l. 242–273) reads the event series and runs the Poisson test of `stats.py` for the device family and the primary IMDRF code of the signal over the current and eight preceding quarters, and the pipeline passes the result to the correlation and risk agents ([`pipeline.py`](../../backend/app/services/pipeline.py) l. 619–625). The cut is not an indicator of the PMS plan, so the contract marks it as exploratory and gives it no Gold table.
- Two fallbacks read Azure SQL directly when that snapshot is missing: the deterministic part of the risk agent computes the same cut again ([`mock.py`](../../backend/app/agents/mock.py) l. 541–548; the Foundry path uses it too, [`foundry.py`](../../backend/app/agents/foundry.py) l. 417), and the worker passes the agents the event series ([`foundry.py`](../../backend/app/agents/foundry.py) l. 168–169). Both go; in the target a missing case rate context is flagged. Today a failed snapshot passes without a flag: the pipeline sets it to `None` (`pipeline.py` l. 620–625), the SPHT check then takes the statistics of the risk agent (`shared_stats or risk.get("statistics")`, l. 658–662), and `_rate_signal` returns `False` when a value is missing ([`spht.py`](../../backend/app/services/spht.py) l. 40–44). A missing rate context therefore counts silently as a criterion that is not met.
- The SPHT check reads the case rate context. A significant rise (p below 0.05) in a serious category is an open criterion ([`spht.py`](../../backend/app/services/spht.py) l. 40–44, 84–91; `pipeline.py` l. 656–663), and an open criterion holds the 2-day protective deadline until the medical reviewer decides ([`deadlines.py`](../../backend/app/services/deadlines.py) l. 222–224; [ADR-007](../decisions/ADR-007-deadline-clock.md)). The statistics can make a protective deadline stricter, never laxer. Today a missing test result counts as not met, for example without baseline exposure ([`test_spht_check.py`](../../backend/tests/test_spht_check.py), `test_no_proposal_without_a_significant_serious_rate_signal`); the plan keeps that behaviour for a rate context that the worker computed without a test result, but a failed worker computation must be told apart from it. Then the criterion can't be evaluated, and a missing value must never count as a criterion that is not met. Whether it then counts as open, with the 2-day protection, or only flags the case is O106; RA and QA decide. The statistics basis of the check names its source as `FABRIC` or `SQL` today (`spht.py` l. 21); after step 2 it names the system of record and the method version of `stats.py` (DI13).
- The trend evaluation reads Gold. It runs after every countable signal (`pipeline.py` l. 351–354) and for the trend report ([`periodic.py`](../../backend/app/services/periodic.py) l. 62), and a breach opens a trend case whose awareness date and deadline start at that moment (`pipeline.py` l. 1044–1067). While Gold can't be read, no breach is detected, so a delay also moves the start of that deadline. How long a trend evaluation may wait for Gold belongs in the emergency runbook (O105). In the target, the trend evaluation runs when a new Gold version is ready, at most as often as a fixed cadence that the freshness contract sets.
- A materialized table holds a signal only after the next refresh. For the case rate context this gap does not apply (DI13): the worker reads the system of record at assessment time, after the pipeline has written the IMDRF code and seriousness of the signal being assessed (`pipeline.py` l. 612–615), so the current quarter includes that signal when it is countable, as it does today. O107 is closed by DI13.
- The counts of the periodic reports in [`periodic.py`](../../backend/app/services/periodic.py) become contract metrics. Today `_signals` (l. 38–47) excludes duplicates, follow-ups and evaluation data, filters no source and falls back to the awareness date when a signal has no event date, while the Art. 88 views count only signals from HOSPITAL, PATIENT and EUDAMED that have an event date ([`pms_analytics.sql`](../../fabric/sql-endpoint/pms_analytics.sql) l. 10, 60–72). Which counting rule the PSR and the PSUR follow is O112; RA and QA decide it. The FSCA count (l. 110–111) gets no metric in this step (O112).
- A CI test with `stats.py` as the oracle replaces the live consistency job [`fabric_consistency.py`](../../backend/app/jobs/fabric_consistency.py) and the 27 tests in `test_fabric_consistency.py`, which check the views and the fallback against `stats.py`.
- A Gold reader that checks the stamp replaces the freshness gate in [`fabric_analytics.py`](../../backend/app/fabric_analytics.py): the circuit breaker (l. 40), the five fallback reasons (l. 43–47) and the watermark check over ten tables (l. 51–52).
- The heartbeat goes: [`mirror_heartbeat.py`](../../backend/app/jobs/mirror_heartbeat.py) and its start in [`main.py`](../../backend/app/main.py) l. 113–115. It is off by default; the pilot sets its interval to 300 seconds (decision of 2026-11-23; [Fabric README, setup step 5](../../fabric/README.md#setup-sequence); [Deployment guide, F4](../pilot/installation/README.md#f4-activate-in-three-blocks)). The migration that added `pms.mirror_heartbeat` was additive ([`schema.sql`](../../backend/db/schema.sql) l. 197); dropping the table needs a reviewed, non-additive migration (O111). Whether the change counters that the same migration added to eight tables stay is O104.
- `FABRIC_ANALYTICS_ENABLED`, `FABRIC_HEARTBEAT_SECONDS` and `FABRIC_REPORT_STALE_SECONDS` go ([`config.py`](../../backend/app/config.py) l. 91, 100, 101; [`main.bicep`](../../infra/main.bicep) l. 588, 595, 596). The `FABRIC_SQL_*` settings (config l. 92–96; bicep l. 589–590) point to Gold.
- In [`setup_fabric.py`](../../fabric/scripts/setup_fabric.py) (steps l. 1035–1040) the `views` step builds Gold, and `v_data_freshness` (`pms_analytics.sql` l. 338–349), which reads the heartbeat, gives way to the stamp.
- Gold gets the bridges `fact_case_component_lot`, `fact_case_change` and `fact_case_hazard` for the structural check (step 5a) and the exploratory metric table `kpi_structural_scan` for the weekly search (step 8), each with a data-state stamp. The PLM landing zone and the synthetic ERP genealogy are loaded into Gold for them and for the evaluation gate (O117).

**Done when.**

- The Gold metric values equal the `stats.py` oracle under the rounding rule of O77 (D1, D7).
- The trend report, the PSR, the PSUR and the KPI aggregates give the same output as today, or RA and QA accept each listed deviation.
- A case snapshot holds the contract version, the Gold table, the Delta version, the data state, the query ID, the values and their SHA-256 hash; recomputing the hash passes; and the values stay in the case file however long Delta keeps old versions (D2; O109).
- A stale or missing stamp flags the case and shows the data state; nothing computes the figures a second time (D3).
- With Gold unavailable, the deadline clock and the deadlines already set stay unchanged. If the worker computation of the case rate context fails, the SPHT check records its rate criterion as not evaluated, never as not met, and the rule that RA and QA set for that case is applied and tested (D4; O106).
- A trend evaluation that can't read a current Gold table is recorded with its data state instead of reporting no breach (D3).
- The worker computes the case rate context at assessment time on the system of record with the versioned `stats.py` (DI13); no case path computes it a second time or falls back to another path, and Gold is the only computation of the PMS plan indicators (D6, D7).
- No view computes a statistic any more, so a method change is made in one place (D6).
- Refresh time and capacity load are measured on F2 (O78).

### Step 3: Semantic model on Gold

**Changes.**

- The semantic model `PmsAnalytics` moves to an analysis workspace and reads Gold through a OneLake shortcut, because a workspace that contains Power BI semantic models can't enable workspace-level private links ([Microsoft Learn: Supported scenarios for workspace private links](https://learn.microsoft.com/fabric/security/security-workspace-level-private-links-support), retrieved 2026-11-26). Whether Direct Lake works through the shortcut under a workspace private link is O79.
- The four statistics measures `Poisson p-Value`, `CUSUM S`, `CUSUM Earlier Max` and `Trend Flag` go, and with them the measure `Consistency Deviations`. The 12 tables are rebound to Gold; `data_freshness` gives way to the stamp.
- The model only sums and displays. Exploratory cuts are marked as such, and every report shows the data state.
- The Direct Lake guardrails are monitored. On F2 they are 1,000 Parquet files, 1,000 row groups and 300 million rows per table (F64: 5,000, 5,000 and 1,500 million). Direct Lake on OneLake has no fallback to DirectQuery: if a table exceeds a guardrail, refresh fails and the model can't be queried until the table is optimized ([Microsoft Learn: Direct Lake overview](https://learn.microsoft.com/fabric/fundamentals/direct-lake-overview#fabric-capacity-requirements), retrieved 2026-11-26).

**Done when.**

- The report figures are unchanged, apart from listed rounding differences that RA and QA accept.
- No report reads a view, and no table falls back to DirectQuery.
- Guardrail alerts are in place.
- No DAX measure computes a statistic (D1, D6).

### Step 4: Role identities and OneLake security

**Changes.**

- The identity of the backend and jobs goes from workspace Contributor with Read and ReadData to item Read plus exactly one OneLake security role. Admin, Member and Contributor are not governed by OneLake security roles ([Microsoft Learn: Data security overview](https://learn.microsoft.com/fabric/onelake/security/get-started-security), retrieved 2026-11-26). Today's rights are listed in the design of the [Fabric add-on (profile F)](../pilot/fabric-add-on.md#4-identities-and-fabric-rights-per-role).
- Jobs that need workspace rights get their own identity; which jobs need them is O113. The system-assigned identity of the SQL server (Read and Write on the mirror item `mdb_pms_sql`) and the Logic App identity `id-pms-fabricops-<token>` (Contributor, for the weekend pause and `startMirroring`) keep their rights.
- OneLake security roles replace the `SELECT` grants on the 12 model objects. The reviewers' access to `pms_ontology` stays as long as the ontology stays (O85).
- The SQL analytics endpoint switches to user identity mode in a maintenance window. The switch makes the SQL analytics endpoints of the workspace unavailable for a short time and cancels running and queued queries. Afterwards SQL row-level security, column-level security and table permissions are ignored, existing SQL roles are deleted and can't be recovered, and only Viewers and users with shared read-only access are governed by OneLake security. An Admin or Member makes the switch ([Microsoft Learn: OneLake security for SQL analytics endpoints](https://learn.microsoft.com/fabric/onelake/security/sql-analytics-endpoint-onelake-security), retrieved 2026-11-26). Whether managed identities work in this mode as planned is O80.
- Before the switch, the table-valued and scalar-valued functions on the endpoint are recorded so that they can be created again, because switching the mode in either direction removes inline metadata objects such as these; the data in OneLake are not affected ([Microsoft Learn: OneLake security for SQL analytics endpoints](https://learn.microsoft.com/fabric/onelake/security/sql-analytics-endpoint-onelake-security), retrieved 2026-11-27). The repository defines no such function under `fabric/` today, so the record covers functions created in the workspace.
- The Data MCP gets three managed identities, one per agent role (`Data.Correlation`, `Data.Risk`, `Data.Metrics`), each in exactly one OneLake security role. Tokens are not passed through.
- An app registration for the Data MCP defines these three app roles. In stage 1 the worker's managed identity is the only caller [assumption]; app roles would be assigned to agent identities only if stage 2 is released (O88; see [step 5](#step-5-data-mcp-proof-of-concept-stage-1)).
- The OneLake security role of the worker also covers the Gold bridges of step 2, which the structural check reads (step 5a). The weekly search of step 8 gets a managed identity of its own, with item Read and one OneLake security role on the scan tables; it writes only through the case API.
- An inventory of the agent identities in the Foundry project is PENDING (O114).
- Agents get no rights on Azure AI Search indexes (O115; decided on 2026-11-27). The worker runs `search_knowledge_base` and `find_similar_signals` with Search Index Data Reader, the role that Learn names for read-only queries in production ([Microsoft Learn: Connect your app to Foundry IQ (Azure AI Search) using identities](https://learn.microsoft.com/azure/search/search-security-rbac-client-code), retrieved 2026-11-27). Today the identity of the backend and jobs holds Search Index Data Contributor on the search service ([`role-assignments.bicep`](../../infra/modules/role-assignments.bicep) l. 114–122), because the backend also writes to the indexes: it mirrors approved precedents into `pms-precedents` ([`precedents.py`](../../backend/app/learning/precedents.py) l. 232–247) and keeps `historical-signals` current ([`historical_index.py`](../../backend/app/services/historical_index.py) l. 159–161). These writes move to an identity of their own [assumption]. The hosted Azure AI Search tool is not used: without a key it authenticates with the system-assigned managed identity of the Foundry account, which needs Search Index Data Contributor and Search Service Contributor ([Microsoft Learn: Connect a Foundry IQ (Azure AI Search) index to Foundry agents](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/ai-search), retrieved 2026-11-27), and its calls do not appear in the ledger ([lesson 2.5](lessons-learned.md#25-three-knowledge-paths-and-hosted-calls-are-not-audited)). In the pilot the Foundry project identity holds Search Index Data Reader and Search Service Contributor for the hosted tools (`role-assignments.bicep` l. 184–202); step 7 removes these roles with the tools.

**Done when.**

- Negative tests per identity pass: each identity reads only its released Gold tables (D5; Partial until O79 and O80 are closed).
- The inventory shows no agent rights on the system of record, OneLake or the reporting path.
- The workspace Contributor role of the backend identity and the `SELECT` grants on the 12 objects are removed.
- A contract test checks the OneLake security roles against the Gold tables of the contract. A role that references a renamed or deleted table no longer applies: in user identity mode the endpoint reports an error, and in delegated mode a query fails silently ([Microsoft Learn: OneLake security for SQL analytics endpoints](https://learn.microsoft.com/fabric/onelake/security/sql-analytics-endpoint-onelake-security), retrieved 2026-11-27).

### Step 5: Data MCP proof of concept, stage 1

The Data MCP is an internal MCP server with four typed read tools on Gold. In stage 1 the worker calls it; agents hold no token for it. The contract section `data_mcp` defines the details.

**Changes.**

- Hosting as the contract defines it: Azure Container Apps with internal ingress in its own delegated subnet; Gold only, through the SQL analytics endpoint; parameterized queries, and no SQL text from a model.
- Four tools: `describe_model`, `query_metric`, `follow_relationships` (depth up to 3, up to 200 objects) and `read_records` (up to 50 rows per call, in the case scope only). The derived relationship `case_similar_to_case` can't be traversed [assumption].
- Every call is bound to the case scope and to a short-lived case ticket per case and agent step.
- The case scope is the structural neighbourhood from the structural check of step 5a: the lots of the case, lots that share a component lot with them, these component lots, their suppliers and the changes effective for them, within the period of the case [assumption]. The worker writes it into the case ticket (O95). Beyond the case scope, the tools return only metrics and counts, broken down by IMDRF code, hazard and seriousness (T0 aggregates); records stay limited to the case scope.
- Depth counts hops and stays at 3 or less. Every relationship gets a reverse name in contract 1.1.0, for example `component_lot_used_in_lot`, and `follow_relationships` may follow both directions; with the Gold bridges of step 2, where-used takes three hops: case → component lot → lot → case.
- `query_metric` gets the dimensions component lot, supplier, part, change with before and after, hazard, manufacturing month and, as a target, process-parameter band.
- The rule "counts and rates only from `shared_statistics`" stays for decision figures ([`correlation.md`](../../foundry/prompts/correlation.md#input), section "Input"; [`risk_criticality.md`](../../foundry/prompts/risk_criticality.md), introduction). Figures from `query_metric` may be cited as investigation figures with their query ID and are labelled as hypotheses; they never replace a figure of the snapshot.
- A budget per agent step of 12 queries, 500 rows and 30 seconds per query [assumption]. When the budget is used up, the Data MCP rejects further queries. The limit of 8 tool rounds stays ([`foundry.py`](../../backend/app/agents/foundry.py) l. 43).
- Every call writes the audit fields `query_id`, `agent_id`, `case_id`, `trace_id`, `tool`, `parameters`, `data_state`, `row_count`, `sha256` and `contract_version`. Where results are stored, and for how long, is O87. In stage 1, `agent_id` is only the worker's statement, because only the worker's managed identity calls the Data MCP; in stage 2 each read would be attributable to an agent identity through its token (O88).
- The worker offers the tools as function tools to `correlation`, `risk_criticality` and `regulatory_reporting_psur` and passes the agent and the case ticket with each call.
- Agents cite query IDs. The worker checks each cited result and stores it as a snapshot in the case file; results that no agent cites stay in the audit only. Snapshots of the rest of the context are O110.
- T1 fields are returned only after the prompt protection of step 7 is in place, only on explicit request and only if the role allows them. The Data MCP itself checks this text in its results with Prompt Shields, delimits it and applies datamarking, in both stages (decided on 2026-11-27). T2 text is never returned [assumption].

**Done when.**

- Tests per tool and role pass, and every rejection is logged.
- Negative tests that try to leave the case scope are refused and logged: another case ID, lots outside the neighbourhood, a depth above 3, chains of calls that step out of the scope, and parameter tricks. OneLake security can't hold the case scope, because its row-level security roles don't support dynamic and multitable queries ([Microsoft Learn: OneLake table, column, and row-level security](https://learn.microsoft.com/fabric/onelake/security/table-column-row-security), retrieved 2026-11-27); the scope lives only in the code of the Data MCP.
- Every call carries all audit fields.
- A tampered or stale result is rejected when the worker adopts it.
- The medical verifier gets no Data MCP tool and no metric (`test_agent_isolation.py`, `test_data_contract.py`).
- Findings of a red-team test are fixed or accepted by QA.

**Stage 2 is not part of this plan.** The production change concept lists it as the target path, not released (O88). In stage 2 an agent would call the Data MCP directly with its own agent identity ([Microsoft Learn: Agent identity concepts](https://learn.microsoft.com/azure/foundry/agents/concepts/agent-identity), retrieved 2026-11-26). Its release needs O33 (checked and documented in the [production change concept](../production-architecture/data-and-identity-change-concept.md)), O83, an acceptance test, a demonstrated benefit under O82 and a release decision (O88); meeting the first four does not release it. With direct access the worker no longer sees the results, so the Data MCP itself would have to create the snapshots and their SHA-256 hashes; the Prompt Shields check already sits in the Data MCP in both stages. Foundry caches connection details and credentials for two minutes by default ([Microsoft Learn: Set up MCP server authentication](https://learn.microsoft.com/azure/foundry/agents/how-to/mcp-authentication), retrieved 2026-11-26), so an emergency stop would have to sit in the Data MCP. The tool would run with `require_approval` set to `never` [assumption], and a switch per agent would follow a release only.

### Step 5a: Structural check per case (DI9)

For every incident case the worker asks fixed structural questions on the decision track, as section 12.19 of the [production change concept](../production-architecture/data-and-identity-change-concept.md) describes (table T30). The check is deterministic and carries a method version (`structural-1.0.0` [assumption]). It proposes; it doesn't decide. It runs whether or not an agent asks, and whether or not step 6 releases the Data MCP tools for correlation.

| Check | Question |
|---|---|
| K1 Same lot | Which other cases concern the lot of the case, counted by IMDRF code, hazard and seriousness? |
| K2 Shared component lot | Which other finished-goods lots, in any product family, contain a component lot of the case's lot, and which cases do they have? |
| K3 Effective change | Which changes were effective for the lot at its manufacture, and does one of them touch the hazard of the coded problem? |
| K4 Supplier | Which suppliers delivered the component lots, and is a supplier change effective for them? |
| K5 Quality actions | Is a CAPA, nonconformity or deviation open or recent for the lot, a component lot or an affected part? |
| K6 Test results | Are there failed, out-of-specification or near-limit results for the lot or its component lots, retained samples included? |
| K7 Process actuals (target) | Were parameters that control the hazard of the coded problem outside or near their limits in the production orders of the lot? |

- **Result values.** MATCH: a structural link touches the hazard of the coded problem. LINK: a structural link without a hazard match, or a link to other cases. NONE: the data exist and show no link. NOT_EVALUATED: data missing, stale or not mapped, with the reason. NOT_EVALUATED never counts as NONE, in the same way as a metric that can't be read ([ADR-012](../decisions/ADR-012-one-metrics-engine-in-gold.md), point 6).
- **Effective at manufacture.** A change with lot effectivity applies to the lots it names; a change with date effectivity applies to lots whose manufacturing date falls into its period. Nothing applies retroactively.
- **Access.** All inputs are T0 fields, so no Prompt Shields check applies (DI6). The managed identity of the worker reads Gold through the SQL analytics endpoint with its role from [step 4](#step-4-role-identities-and-onelake-security). About seven parameterized queries per case [assumption]; the load is measured with O78.
- **Link type.** Structural links are a link type of their own. Similar-case links stay bound to the display threshold of 0.80, which stays configurable (`CORRELATION_SIMILARITY_THRESHOLD`, [`config.py`](../../backend/app/config.py) l. 66–67).
- **Use.** The result sets the case scope of the Data MCP ([step 5](#step-5-data-mcp-proof-of-concept-stage-1), O95). MATCH, or LINK to another case, triggers the second round of [step 5b](#step-5b-second-analysis-round-di10). A MATCH is not a positive SPHT finding and changes no category, deadline or SPHT criterion by itself; people decide. The same-lot rule of the rule pack stays as it is.

**Changes.**

- The worker runs checks K1 to K6 after the statistics snapshot and before correlation. K7 stays NOT_EVALUATED until MES data are connected (O103).
- The mapping from IMDRF codes to hazards comes from the contract ([step 1](#step-1-term-model-v1), O93).
- The result is stored as a snapshot with contract version, method version, Gold tables, Delta versions, data state and SHA-256.
- The correlation agent receives the result as a deterministic candidate, authoritative as a fact but not as a cause; its prompt names it next to `technical_correlation` ([`correlation.md`](../../foundry/prompts/correlation.md#input), section "Input").
- Cases from the system of record that are newer than the Gold data state are added as IDs, marked `since_refresh`, without a rate.
- If the check links a new case to an earlier open case, the worker attaches the link to the earlier case as a fact, without an assessment. This needs no agent and works even when the second round is off.
- The case file shows MATCH and LINK to the medical reviewer. The verifier receives nothing ([ADR-008](../decisions/ADR-008-blinded-verifier.md); `test_agent_isolation.py`).

**Done when.**

- Every positive scenario instance of table T36 ([step 6](#step-6-evaluation-gate-with-structural-context-arms-a-s-b-and-c)) with a modelled link gives the expected MATCH or LINK, and no negative instance gives MATCH.
- Missing, stale or unmapped data give NOT_EVALUATED with the reason, never NONE.
- Recomputing the snapshot hash passes, and the result for a past date can be reproduced from the snapshot.
- No category, deadline or SPHT criterion changes because of a MATCH alone (tests of the deadline guard).

### Step 5b: Second analysis round (DI10)

The first pass keeps its order. Stage 1 of the medical assessment stays independent of precedents and correlations, the verifier gets no correlation result ([ADR-008](../decisions/ADR-008-blinded-verifier.md)), no deadline waits for an agent, and agents don't call each other ([ADR-002](../decisions/ADR-002-orchestration.md)). Cohors assesses each signal once, and a later report doesn't reassess the earlier cases ([Sample scenarios](../../samples/SCENARIOS.md)); a re-run doesn't help, because it resets the review decision of the case ([Agent orchestration](../pilot/architecture/agent-orchestration.md#fail-safe-and-re-run)). The worker therefore runs a second round by rule, as section 12.20 of the production change concept describes (table T31).

- **Triggers.**
  - R1: the worker has adopted a hypothesis whose evidence links the case to another case, lot, component lot or change.
  - R2: the structural check of step 5a reports MATCH, or LINK to at least one other case.
  - R3: Gold receives a new object in the structural neighbourhood of an open case: CAPA, test result, change, effectivity or case. A job detects it after each Gold refresh.
  - R4: the second round of a later case adopts evidence that links it to this case. This leads to a supplement, not to another round.
- **Medical plausibility.** `medical_plausibility` is a profile of the medical assessment agent, in the same way as the PSUR profile `regulatory_reporting_psur` reuses the reporting agent. It receives the stage-1 result, the structured fields of the adopted hypothesis (link type, object IDs, hazard, query IDs) and the structural result, but no free-text reasoning of the investigation agents and no text of other cases [assumption]. It answers PLAUSIBLE, NOT_PLAUSIBLE or UNDETERMINED with reasons, with recoding proposals from the IMDRF catalogue and with positive SPHT findings only where evidence exists.
- **Example S09.** Lot GLVR-2025-033 carries `CR-GLVR-2025-012`, a supplier change of the plasma torch for the VPS coating at Example Surface Coatings, effective for this lot only (EFF-003). The change affects the parameter PP-GLVR-B-07, and the PLM risk reference RR-007 marks it as `AFFECTS_CONTROL` for the loosening hazard HAZ-GLVR-07 ([`generate_plm_testdata.py`](../../extensions/plm/generate_plm_testdata.py) l. 206–224, 266). The loosening series S09a–d concerns exactly this lot. In the pilot it can only be coded A0103, "Loosening of Implant not Related to Bone-Ingrowth", because the seed lacks A0102 "Osseointegration Problem" and its child A010202 "Loss of Osseointegration" ([IMDRF Annexes A–G, release 2025](https://www.imdrf.org/sites/default/files/2025-03/Annexes%20A-G%20consolidated%20Release2025.xlsx), retrieved 2026-11-27). The trend indicator `HIP-LOOSENING-NS` counts A0103 only ([`pms_plan_indicators.json`](../../samples/seed/pms_plan_indicators.json)). Whether the loosenings fit the coating mechanism, and whether to propose a code under A0102, is a medical question. A recode would move the cases out of the indicator, so a recoding proposal shows its effect on the indicators before a person accepts it (O93).
- **Rules.**
  - It only tightens and delays no deadline. A difference to stage 1 reaches the medical reviewer like a dissent of the verifier, with the protective deadline.
  - The case enters medical review after the first pass, as today. The second round runs alongside and attaches its result as a supplement. A reviewer may decide before it ends; a later proposal to tighten then becomes a review task.
  - It creates no precedents; they arise only through QA with four-eyes approval after the case is closed. Precedent reconciliation and the verifier don't run again, and the verifier stays blinded.
  - One second round per trigger event and at most two per case [assumption]; later triggers lead to supplements only.
  - The worker starts the round by rule and runs it in a fixed order; no agent chooses the next step. This stays within ADR-002; an amendment records it (O96).
- **Supplements.** A case in medical review receives a supplement and a notification. A case after the medical decision receives a review task for RA, and also for the PRRC if the supplement would tighten. For a reported case, RA checks whether a follow-up report is due (O97). Nothing reverses a decision automatically.

**Changes.**

- The worker evaluates triggers R1 to R4 after the first pass, and for open cases after each Gold refresh.
- The round runs in a fixed order: the structural check again (on R3), medical plausibility, risk with the cluster view, conservative resolution with SPHT check and deadline guard, and supplements to linked cases.
- `medical_plausibility` gets its own prompt and a strict output schema ([step 7](#step-7-foundry-adjustments-and-prompt-protection)).
- `risk_criticality` receives the first-pass result, the adopted evidence, the cohort metrics from `query_metric` (component lot, change, exposure) and the plausibility result. It proposes only a stricter category, whether an FSCA review is needed with the affected lots and markets, and a cluster summary.
- Each agent step gets a case ticket with the round number, its own budget and the limit of eight tool rounds.
- `AGENT_RUN` records the round and the trigger; the ledger records the start and end of each round and every supplement [event names: assumption].

**Done when.**

- The case enters medical review after the first pass without waiting for the second round.
- A result of the second round can only tighten: the deadline guard blocks every relaxation, and a difference to stage 1 reaches the reviewer like a dissent.
- A decided case receives a review task, never an automatic change.
- At most two rounds run per case; later triggers lead to supplements.
- Arm C of step 6 meets its targets (O82).

### Step 6: Evaluation gate with structural context: arms A, S, B and C

In round 2 (runs r7 and r8, "r78") the precision of correlated case pairs was 27.3% (CI 19.8–35.9) at a recall of 97.2% (TP 35, FP 93, FN 1) *measured*; round 1 (r4) reached 64% at 100% (TP 16, FP 9), recomputed with gold set v1.1.0 ([Test results](../evaluation/test-results.md#29-duplicates-spht-and-similar-cases)). Of the 93 false pairs, 84 were similar-case links; the other 9 were same-lot links (4), authority notices (3) and literature (2), which were not examined one by one. All 35 correct pairs were similar-case links too: 17 in run r7 and 18 in run r8. These figures predate the display threshold of 0.80 that filters similar-case links on read since 2026-11-23. Recomputed from the same table, 30 of the 36 similar-case links at or above 0.80 are correct, and 5 correct links below 0.80 would no longer be shown. With the 9 other false pairs and the pair missed before, about 30 correct, 15 false and 6 missed pairs remain: a precision of 66.7% (exact 95% CI 51.0–80.0) at a recall of 83.3% (exact 95% CI 67.2–93.6) *estimated*; the threshold was chosen on this data, so the estimate is not independent (O90). With about 45 predicted pairs, the 95% interval of precision spans about 13 percentage points either side (Wilson), so a gain of 10 points can't be shown; with about 180 predicted pairs it shrinks to about 7 points.

These cases contain no hidden link: every planted cluster (S03, S04, S09) is a cluster of one finished-goods lot. They can show whether structural context removes false pairs, not whether Cohors finds links that similarity misses. Structural context would separate true from false pairs: a shared component lot, an effective engineering change (ECO) or a supplier change. Today this context reaches the correlation agent only through fixed worker tools such as `get_product_technical_data` and `search_technical_docs` ([`tools.py`](../../backend/app/agents/tools.py) l. 321, 331), and every new question needs a new worker function and a release. The synthetic PLM landing zone holds such cases ([PLM extension](../../extensions/plm/README.md)). Lot GLVR-2025-015 carries the temporary deviation `DEV-GLVR-2025-002` (tool change M20 after 1,400 instead of 1,000 parts), which affects the parameter `PP-GLVR-B-04` that controls hazard HAZ-GLVR-02; its retained-sample test failed with a fracture at 4.1 million cycles, so the cause is a testable hypothesis. Lot GLVR-2024-077 has no effective change and is a negative control. Lot GLVR-2025-033 carries `CR-GLVR-2025-012`, a plasma torch change for the coating that touches the loosening hazard HAZ-GLVR-07, not HAZ-GLVR-02. Until now this plan used it only as a confounder for the fracture hypothesis of lot GLVR-2025-015; since the loosening series S09a–d concerns exactly this lot, it is now also the first hidden link and a positive scenario (HL-01, [step 5b](#step-5b-second-analysis-round-di10)). The three Lorvinta LRV-CR-4 lots are negative controls, and `ECO-GLVR-2025-011` (revision C) takes effect on 2025-12-01 and does not apply retroactively. PLM alone does not prove a cause: the pickling time, for example, is ERP and MES data (HL-06). In a 2023 benchmark on an insurance database, GPT-4 answered 16% of questions correctly directly on SQL and 54% over a knowledge graph (Sequeda, Allemang and Jacob); the direction supports semantic context, but the size does not carry over.

Section 12.24 of the [production change concept](../production-architecture/data-and-identity-change-concept.md) sets out the gate (tables T35 to T37). It compares four arms on the same cases:

| Arm | Content | Shows |
|---|---|---|
| A | Correlation without `query_pms_analytics`, with the 0.80 threshold (new baseline, O90) | The baseline |
| S | A plus the result of the structural check ([step 5a](#step-5a-structural-check-per-case-di9)) as input | The value of the fixed check: S against A |
| B | S plus the Data MCP tools through the worker (stage 1) | The value of free questions beyond the fixed check: B against S |
| C | B plus the second round ([step 5b](#step-5b-second-analysis-round-di10)) | The value of the second round: C against B |

If B misses its target, C runs again as S plus the second round before the second round is released.

**Changes.**

- The PLM landing zone and the synthetic ERP genealogy, LIMS and MES rows that the scenarios of table T36 need are loaded into Gold (O100, O117). Today the PLM landing zone is a separate open-mirroring landing zone that the ontology does not bind.
- Table T36 holds eight scenarios with hidden links, HL-01 to HL-08, and six negative controls, N-01 to N-06: 15 positive instances (13 without MES data) and 12 negative ones. HL-08 is a link outside the fixed checks, so arm S gives NONE for it by design. An instance counts as a hit for an arm only if the expected link is found in every run of that arm.
- A generator next to [`generate_plm_testdata.py`](../../extensions/plm/generate_plm_testdata.py) creates the rows (O100). New lots go into `HELD_OUT_MARKERS` ([`test_samples.py`](../../backend/tests/test_samples.py) l. 20), so they never become knowledge or precedents.
- The baseline is measured again with the 0.80 threshold active (O90).
- All arms run on the same cases, so the comparisons are paired. Each arm runs at least twice, and three times if the run time allows [assumption]. In round 2 the backend processed about 20 cases per hour, and one run took about 3 to 4 hours ([Test results](../evaluation/test-results.md#26-run-to-run-consistency)); four arms with three runs each are 12 runs, or 36 to 48 hours before the scenarios add cases *estimated*. More lanes are the lever.
- [`evals.py`](../../foundry/scripts/evals.py) computes evidence recall and citation precision today (l. 221–249), but no pair metric. It gets the measures of table T37 (O116): pair precision and pair recall (all arms); hit rate and false-alarm rate (S, B, C); ratings that are too lax ([Test results](../evaluation/test-results.md#23-error-direction); all arms); plausibility agreement (C); and effort as queries, tokens, cost and duration per case, share of exhausted budgets and trigger rate of the second round (B, C).
- Precision, recall and the paired differences S against A, B against S and C against B get 95% intervals from a bootstrap clustered by case. Hit and false-alarm rates get exact Clopper–Pearson intervals: with 12 hits in 12 positive instances the interval starts at 73.5%, with 6 of 6 at 54.1%; with no false alarm in 12 negative instances the upper bound is 26.5%, with 24 it is 14.2%. The set therefore holds at least 12 positive and 12 negative instances.
- Before the first run, a physician sets the expected plausibility judgement of each scenario (O101), and O82 fixes the targets and margins: the tolerated drop in recall, a minimum number of true pairs with structural context, the target hit and false-alarm rates, and the test procedure. The current baseline, before the threshold of 0.80, is pair precision 27.3% (35 of 128, exact 95% CI 19.8–35.9) and recall 97.2% (35 of 36, exact 95% CI 85.5–99.9) *measured*; one more missed pair gives 94.4%. "Recall not lower" alone is not a criterion. A result whose interval doesn't clear its target counts as missed.

**Done when.**

- Arm S passes the acceptance of step 5a on all instances; a deviation is a defect, not a rate.
- B against S: precision and recall not lower within the margin of O82, no more ratings that are too lax ([Test results](../evaluation/test-results.md#23-error-direction)), and the hit rate on HL-08 at or above its target; cost and query counts are recorded.
- C against B: no more ratings that are too lax, no later deadline, and plausibility agreement at or above its target; trigger rate and effort are recorded.
- If B misses a target, the Data MCP tools stay off for correlation; steps 5a and [8](#step-8-case-independent-weekly-search-di11) stay, because they don't depend on an agent. If C misses a target, the second round stays off; the links that step 5a attaches to earlier open cases stay.

### Step 7: Foundry adjustments and prompt protection

| Change | Pilot today | Done when |
|---|---|---|
| One call path | `medical_assessment` and `medical_reconciliation` run on `gpt-6.2-astra`, which returns empty output on the Responses API and rejects the reasoning effort there; they run through Chat Completions without function tools, and the backend precomputes their tool results ([`profiles.py`](../../backend/app/agents/profiles.py) l. 13–16, 27, 29; `foundry.py` l. 187–216) | ADR-010 is amended with either one call path or the exception and its reason (O121); whether these agents get tools is settled in an A/B comparison; the profile `medical_plausibility` ([step 5b](#step-5b-second-analysis-round-di10)) follows the same path, with a strict output schema |
| Strict schemas | Function tools are defined with `strict=False` ([`create_or_update_agents.py`](../../foundry/scripts/create_or_update_agents.py) l. 183), and the output format is JSON mode (l. 234; `foundry.py` l. 98). JSON mode doesn't enforce a schema ([Microsoft Learn: Structured outputs](https://learn.microsoft.com/azure/foundry/openai/how-to/structured-outputs), retrieved 2026-11-26) | All tool and output schemas are strict; the worker still validates every output; a test fails on a definition that isn't strict |
| Versions from CI | The backend uses the latest agent version and creates a missing agent at run time (`foundry.py` l. 75–102). The run record `AGENT_RUN` holds the output hash and a prompt hash, but no hash of the agent definition ([`pipeline.py`](../../backend/app/services/pipeline.py) l. 146–176) | CI creates and pins the agent versions; nothing is created at run time; `AGENT_RUN` records the definition hash |
| Knowledge | The hosted index and knowledge-base tools are removed only when `search_knowledge_base` is active (`create_or_update_agents.py` l. 76–80). The correlation agent's hosted index on `historical-signals` ([`correlation.yaml`](../../foundry/agents/correlation.yaml) l. 12–16) has no switch of its own; it is active and unaudited unless `FOUNDRY_DISABLE_SEARCH_TOOL` is set (`create_or_update_agents.py` l. 207) | The hosted tools and `FOUNDRY_DISABLE_SEARCH_TOOL` are removed, and with them the AI Search roles of the Foundry project identity; agents hold no index rights, and the worker runs both tools with Search Index Data Reader ([step 4](#step-4-role-identities-and-onelake-security), O115). Documents come only through `search_knowledge_base`, similar cases only through `find_similar_signals`. A normative knowledge base without historical signals or precedents replaces the deny list `FORBIDDEN_SOURCES` ([`kb_retrieval.py`](../../backend/app/agents/kb_retrieval.py) l. 34–35). `FOUNDRY_IQ_TOOLS_ENABLED` goes; which engines `FOUNDRY_IQ_RETRIEVAL` keeps is O120 |
| Unused agent definition | `deadline_watch` has an agent definition and two prompts, but the job is deterministic and records `deterministic` as its model ([`deadline_watch.py`](../../backend/app/jobs/deadline_watch.py) l. 23) | `foundry/agents/deadline_watch.yaml`, `foundry/prompts/deadline_watch.md` and `backend/app/agents/prompts/deadline_watch.md` are removed; the job stays; `test_foundry_defs.py` passes |
| Data Agent out of the case path (the hosted `fabric_dataagent` entries first, before step 2; the rest after step 2, before step 6) | `query_pms_analytics` ([`function_schemas.py`](../../backend/app/agents/function_schemas.py) l. 141–157) asks the Data Agent and reads the views; the hosted tool `fabric_dataagent` sits in `correlation.yaml` l. 21–23 and [`risk_criticality.yaml`](../../foundry/agents/risk_criticality.yaml) l. 25–26 | The hosted `fabric_dataagent` entries are removed first, before step 2; the Data Agent tool in Foundry is deprecated from 6 November 2026 ([Fabric IQ and the pilot ontology](#fabric-iq-and-the-pilot-ontology-di8)). Then `query_pms_analytics` and `fabric_retrieval.py` are removed, with the settings in `config.py` l. 85, 86, 88, 104–106, 108 and `main.bicep` l. 582, 583, 585, 591–594; `FABRIC_WORKSPACE_ID` (config l. 87, bicep l. 584) only if nothing else uses it. The app registration of the Data Agent is deleted. Family rates come from the contract metric `incident_rate_per_1000`. A Data Agent for the business units is O86 |
| Prompt protection (before step 5 returns T1 fields) | No prompt-attack detection, and untrusted text is not delimited ([open point O135](../production-architecture/open-points.md#1013-hardening-before-production)) | Before an agent sees free text, it is checked with Prompt Shields, delimited and marked with datamarking: the worker checks the T1 and T2 text from its function tools, and the Data MCP the T1 text in its own results, in both stages. A hit on a T1 field withholds the field and flags the case; a hit on T2 text sets the case to `AI_FAILED` for manual assessment. API Management is not the check point; its policy `llm-content-safety` is at most an additional layer (O37 in the [open points](../production-architecture/open-points.md)); O119, decided on 2026-11-27. Tests per tier pass, and the false-block rate on German text is measured (O84) |

Foundry guardrails close only part of this gap. Tool-call and tool-response checks are preview and currently support Foundry IQ (Azure AI Search), Azure Functions, OpenAPI, SharePoint grounding, the Fabric Data Agent, Bing grounding, Bing custom search and browser automation, but not function tools or MCP; each intervention point adds about 50 to 100 ms ([Microsoft Learn: Intervention points](https://learn.microsoft.com/azure/foundry/guardrails/intervention-points#supported-tools), retrieved 2026-11-26). Spotlighting and groundedness detection are not supported for agents ([Microsoft Learn: Guardrails overview](https://learn.microsoft.com/azure/foundry/guardrails/guardrails-overview), retrieved 2026-11-26). Spotlighting in Prompt Shields is preview and only available for models used through the Chat Completions API ([Microsoft Learn: Prompt Shields](https://learn.microsoft.com/azure/ai-services/content-safety/concepts/jailbreak-detection), retrieved 2026-11-26), and Prompt Shields is primarily trained and evaluated on English content ([Microsoft Learn: Content Safety language considerations](https://learn.microsoft.com/azure/ai-services/content-safety/region-availability#language-considerations), retrieved 2026-11-26). The Data MCP tools reach agents as function tools, and many case texts are German, so Cohors runs the check in its own code: the worker for the text from its function tools, the Data MCP for its own results.

### Step 8: Case-independent weekly search (DI11)

Hidden links often show only across lots and products, while no single lot reaches the same-lot rule of the rule pack (three cases from the same lot within 90 days; [Glossary](../glossary.md#serious-public-health-threat-spht)) and no PMS plan indicator per family and code rises. A cohort such as one component lot, one supplier, one change or one process window cuts across both. A job therefore searches Gold weekly, independently of single cases, as section 12.21 of the [production change concept](../production-architecture/data-and-identity-change-concept.md) describes. The PMS system uses its data, among other things, to identify needs for preventive, corrective or field safety corrective action, to contribute to the post-market surveillance of other devices and to detect trends (MDR Art. 83(3)(e), (g) and (h)). The PMS plan covers methods and tools to investigate complaints and analyse market-related experience, and tools to trace and identify devices for which corrective action might be necessary (Annex III, Section 1(b)). ISO 13485:2016 clause 8.4 includes trends of processes and products and data on suppliers in the analysis of data. These are short paraphrases, not legal text.

- **Computation in Gold.** Gold computes the exploratory metric table `gold.kpi_structural_scan` [name: assumption], with method version `scan-1.0.0` [assumption] and data state, as ADR-012 requires. Per cohort, IMDRF code or hazard, and seriousness, it holds the number of cases, the exposure (units implanted from the affected finished-goods lots, through the genealogy and `exposure_of_lot`), the rate per 1,000 units, the expected count from the reference (same family and code, same period, without the cohort) and the p-value of the exact Poisson test of the observed against the expected count.
- **Cohorts.** Component lot, supplier, part, change (before and after its effective date), manufacturing month and, as a target, process-parameter band.
- **Multiple testing.** One run tests many cohorts. The job controls the false discovery rate per run (Benjamini–Hochberg) at q = 0.10 and needs at least three cases on at least two finished-goods lots, or a difference before and after a change [assumption]. RA and QA set q, the minima and the cadence in the PMS plan (O98).
- **Candidates.** A scan candidate is a record type of its own, not a case, and has no deadline of its own. Its detection time is documented. QA and RA triage it in bounded time [assumption]: discard it with a reason, monitor it, open a CAPA, or pass it to the trend or incident path. Candidates with serious incidents go to the PRRC at once.
- **Deadlines.** A candidate is not an Art. 88 finding ([ADR-012](../decisions/ADR-012-one-metrics-engine-in-gold.md), point 3) and starts no deadline by itself. As soon as the manufacturer is aware of a potentially reportable incident, the regular deadlines run from that time. If the manufacturer is uncertain whether the incident is reportable, it reports within the deadline anyway, if necessary with an initial report that is incomplete (MDR Art. 87(6) and (7)). Requests for further information run in parallel and stop no deadline. When a candidate with serious incidents makes the manufacturer aware under Art. 87(4) is O99.
- **Cadence and freshness.** Weekly [assumption], after the refresh of the satellite data. The data state of each table is recorded; a cohort with stale data is NOT_EVALUATED.
- **Identity.** The job has its own managed identity with item Read and one OneLake role on the scan tables ([step 4](#step-4-role-identities-and-onelake-security)). It writes only through the case API.
- **No agent.** An agent dossier for a candidate, with a scan ticket, needs a benefit shown in the evaluation gate and a decision of its own (O102).

**Changes.**

- Gold computes `kpi_structural_scan` as a materialized, exploratory metric table with method version and data state.
- A job reads it weekly, applies the control of the false discovery rate and the minimum count and spread, and writes scan candidates through the case API.
- QA and RA triage the candidates in the user interface. Candidates with serious incidents go to the PRRC at once.
- A weekly report lists new, persisting and rising candidates with their data state. It also feeds the PSR and the PSUR as exploratory analyses.

**Done when.**

- A replay on the scenarios of table T36 ([step 6](#step-6-evaluation-gate-with-structural-context-arms-a-s-b-and-c)) produces candidates for HL-03 and HL-05, and for HL-06 once MES data exist, and none for N-05.
- A reference computation in CI checks the Gold values on fixed test data, as `stats.py` does for the Art. 88 metrics.
- No candidate starts a deadline, and the rule of O99 is decided and tested.
- The data protection impact assessment covers the search (O89 in the [open points](../production-architecture/open-points.md)).

## Agents, tools and data after the plan

| Agent | Track | Worker function tools | Data MCP tools, stage 1 | Gold entities | Free text from the Data MCP |
|---|---|---|---|---|---|
| `correlation` | Decision, investigation | `find_similar_signals`, `event_series`, `get_product_technical_data`, `search_technical_docs` | `describe_model`, `query_metric`, `follow_relationships`, `read_records` | Lot, ComponentLot, Supplier, Change, Complaint, Capa, TestResult, Case, ImdrfCode; metrics | T1 on request; records in the case scope only |
| `risk_criticality` | Decision, investigation | `event_series`, `get_product_technical_data`, `search_knowledge_base` | `describe_model`, `query_metric`, `follow_relationships` | Exposure, Case, ImdrfCode; metrics | None |
| `regulatory_reporting_psur` | Decision, investigation | `search_knowledge_base` | `describe_model`, `query_metric` | Exposure; aggregates only | None |
| `signal_intake` | Decision | `lookup_device` | None | None | None |
| `medical_assessment` | Decision | `lookup_device`, `find_similar_signals`, `risk_management_hazard`, `search_knowledge_base`, precomputed by the backend while the agent runs on Chat Completions | None | None | None |
| `medical_assessment`, profile `medical_plausibility` | Decision, second round only | None; the worker passes the structured hypothesis fields and the structural result | None | None | None |
| `medical_reconciliation` | Decision | None; the worker precomputes its context | None | None | None |
| `medical_verifier` | Decision, blinded | `lookup_device`, `risk_management_hazard`, `search_knowledge_base` | None | None; no metrics and no OneLake context ([ADR-008](../decisions/ADR-008-blinded-verifier.md)) | None |
| `regulatory_reporting` | Decision | `search_knowledge_base` | None | None | None |
| `literature_screening` | Decision | Literature tools, up to 6 rounds | None | None | None |

The roles follow the section `agent_roles` of the contract. `test_agent_roles_match_the_agent_definitions` in `test_data_contract.py` checks that every agent definition except `deadline_watch` has a role, that only investigation roles get Data MCP tools and an app role, that no role receives T2 text and that the verifier stays blinded. The worker function tools stay as they are, except `query_pms_analytics`, which step 7 removes. `risk_criticality` also runs in the second round ([step 5b](#step-5b-second-analysis-round-di10)), with the same tools.

## How the steps confirm ADR-012

ADR-012 rates option 1 as designed. Each Strong rating holds only if the acceptance criterion named here passes; if one fails, the rating and the decision are reviewed against [ADR-012: Revisit when](../decisions/ADR-012-one-metrics-engine-in-gold.md#revisit-when).

| Driver | Confirmed by |
|---|---|
| D1: one computation from the PMS plan | Step 2: Gold equals the oracle. Step 3: no DAX statistic |
| D2: reproducible for a past date | Step 2: snapshot fields, hash check, values kept regardless of Delta retention |
| D3: no silent stale data | Step 2: a stale or missing stamp flags the case; a trend evaluation without a current Gold table is recorded with its data state |
| D4: no deadline waits for the engine or is relaxed when it fails | Step 2: the clock and the deadlines already set unchanged with Gold unavailable; the rate criterion recorded as not evaluated when the worker computation of the case rate context fails, and handled by the agreed rule. Partial until that rule and the emergency runbook are decided (O105, O106) |
| D5: least privilege, private paths, no metrics for the verifier | Steps 4 and 5: negative tests, inventory, verifier isolation; Partial until O79 and O80 are closed |
| D6: one place for a change | Steps 2 and 3: no statistic in views or measures, and none at run time in the case path except the case rate context, which the worker computes with the versioned `stats.py` (DI13) |
| D7: independent reference | Step 2: `stats.py` as the oracle in CI |

## What goes away

| What | Where | Step |
|---|---|---|
| Art. 88 statistics in T-SQL views, and `v_data_freshness` | `pms_analytics.sql`, `v_data_freshness` at l. 338–349 | 2 |
| Live consistency job and its 27 tests | `fabric_consistency.py`, [`test_fabric_consistency.py`](../../backend/tests/test_fabric_consistency.py) | 2 |
| Freshness gate: watermark check over 10 tables, circuit breaker, 5 fallback reasons | `fabric_analytics.py` | 2 |
| Heartbeat job and the table `pms.mirror_heartbeat` | `mirror_heartbeat.py`, `main.py` l. 113–115, a reviewed non-additive migration | 2 |
| `FABRIC_ANALYTICS_ENABLED`, `FABRIC_HEARTBEAT_SECONDS`, `FABRIC_REPORT_STALE_SECONDS` | `config.py`, `main.bicep` | 2 |
| Four DAX statistics measures and `Consistency Deviations` | Semantic model `PmsAnalytics` | 3 |
| Workspace Contributor role of the backend identity; `SELECT` grants on 12 objects | Fabric workspace | 4 |
| `query_pms_analytics`, `fabric_retrieval.py`, the hosted `fabric_dataagent` tool, the Data Agent settings and its app registration | `function_schemas.py`, `backend/app/agents/`, `correlation.yaml`, `risk_criticality.yaml`, `config.py`, `main.bicep` | 7; the hosted tool first, before step 2 |
| Hosted index and knowledge-base tools; `FOUNDRY_DISABLE_SEARCH_TOOL` and `FOUNDRY_IQ_TOOLS_ENABLED`; the AI Search roles of the Foundry project identity | Agent definitions in `foundry/agents/`, `create_or_update_agents.py`, `config.py`, `role-assignments.bicep` | 7 |
| Agent definition and prompts of `deadline_watch` | `foundry/agents/`, `foundry/prompts/`, `backend/app/agents/prompts/` | 7 |
| Agent creation at run time | `foundry.py` l. 75–102 | 7 |

## What is added

| What | Where | Step |
|---|---|---|
| Data contract and its test, today a draft | `contracts/`, `test_data_contract.py` | 1 |
| Gold metric tables with a data-state stamp | Fabric: materialized lake views, notebooks where needed | 2 |
| Gold reader with stamp check; oracle test in CI | Backend, CI | 2 |
| Gold bridges `fact_case_component_lot`, `fact_case_change` and `fact_case_hazard`, and the exploratory table `kpi_structural_scan`, with data-state stamps | Fabric | 2 |
| Snapshots with the Delta version and a SHA-256 hash, for Gold values and cited Data MCP results | Case worker, case file | 2, 5 |
| Analysis workspace with a OneLake shortcut | Fabric | 3 |
| OneLake security roles; own identities for jobs that need workspace rights | Fabric, Microsoft Entra ID | 4 |
| Data MCP proof of concept with three managed identities and an app registration | Azure Container Apps, Microsoft Entra ID | 4, 5 |
| Structural check per case with method version and snapshot | Case worker, case file | 5a |
| Second analysis round with triggers, the profile `medical_plausibility` and supplements | Case worker, case file | 5b |
| Generator for synthetic ERP genealogy, LIMS and MES rows; the scenarios of table T36 | `extensions/plm/`, Gold | 6 |
| Pair precision and recall, hit rate, false-alarm rate, ratings that are too lax, plausibility agreement and effort (O116) | `evals.py` | 6 |
| Prompt Shields check by trust tier | Worker for the text from its function tools; Data MCP for its own results | 5, 7 |
| Agent versions from CI; definition hash in `AGENT_RUN` | CI, `pipeline.py` | 7 |
| Search job, scan candidate and weekly report | Job, case API, user interface | 8 |

This plan contains no costs. They are priced later with list prices from the Azure Retail Prices API (*open*); the levers are in the [Cost model](../pilot/installation/cost-model.md#6-levers). The weekend pause of the Fabric capacity is a cost measure only and no argument for or against an architecture choice.

## What stays

- The system of record in Azure SQL with ledger tables, and the case API as the only write path.
- The decision track: the worker controls the flow, and agents read only through tools that the worker runs.
- `stats.py`, from now on as the test oracle and, for the case rate context, as the method library of the worker (DI13).
- The deadline clock, independent of Fabric.
- The blinded medical verifier.
- Mirroring and its schedule ([`fabric-schedule.bicep`](../../infra/modules/fabric-schedule.bicep)).
- `search_knowledge_base` and `find_similar_signals`.
- The ontology `PmsOntology` on its 13 views, until the Fabric IQ review (O85).
- The limit of 8 tool rounds, and 6 rounds for literature screening ([`literature_screening.py`](../../backend/app/connectors/literature_screening.py) l. 31).

## Fabric IQ and the pilot ontology (DI8)

Fabric IQ ([Microsoft Learn: What is Fabric IQ?](https://learn.microsoft.com/fabric/iq/overview), retrieved 2026-11-26) stays outside the case path. Its tool in Foundry is preview. For the ontology and the semantic model it accepts only an incoming Microsoft Entra user context or a separate OAuth session through a managed or custom OAuth app; only the Data Agent endpoint also accepts a direct user or service principal token ([Microsoft Learn: Connect agents to Microsoft Fabric with Fabric IQ](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/fabric-iq), retrieved 2026-11-26). The case pipeline has no signed-in user. Private networking differs per item type: the ontology works only over a tenant private link, the Data Agent over tenant and workspace private links, and the semantic model only over public access. Microsoft also warns that connecting to Fabric IQ may incur costs and that data may be sent outside the Azure compliance boundary (same page). The Data Agent tool in Foundry Agent Service is deprecated from 6 November 2026 and no longer supported from that date; the Fabric IQ tool replaces it ([Microsoft Learn: Use the Microsoft Fabric data agent with Foundry agents](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/fabric), retrieved 2026-11-27; [Microsoft Learn: Consume a data agent in Microsoft Foundry](https://learn.microsoft.com/fabric/data-science/data-agent-foundry), retrieved 2026-11-27). The pilot's agent definitions still contain hosted `fabric_dataagent` entries; they are off by default (`main.bicep` l. 209–210) and are removed first, before step 2 ([step 7](#step-7-foundry-adjustments-and-prompt-protection)). In the pilot the service principal test of 2026-11-24 returned 401 "User is not authorized", so Data Agent answers through the backend are not evaluated ([Limitations](../evaluation/limitations.md#5-preview-dependencies)). The pilot ontology `PmsOntology` and its 13 views stay until the six-monthly Fabric IQ review (O85). The contract is the term model; importing it into Fabric IQ is an option, not a dependency.

## Risks

| Risk | Effect | Response |
|---|---|---|
| Gold lags behind the system of record or can't be read | Agents and reports see an older data state; if Gold can't be read, no trend breach is detected | The stamp check flags the case and shows the data state; the deadline clock never reads Gold; the emergency runbook is O105 (step 2) |
| Gold and `stats.py` round ties differently | The oracle test fails, or hides a real difference | One rounding rule (O77) before step 2 is accepted |
| Switching to user identity mode | The SQL analytics endpoints of the workspace are briefly unavailable, and SQL roles are deleted | A maintenance window outside evaluation runs; the SQL roles are documented before the switch (step 4) |
| A Direct Lake guardrail is exceeded on F2 | Refresh fails, and the model can't be queried until the table is optimized | Guardrail alerts and table maintenance; capacity sizing under O78 (step 3) |
| The Data MCP widens what agents read | More records in prompts and more room for prompt injection | Case scope, case ticket, budget, no T2 text, Prompt Shields before T1 (steps 5 and 7) |
| An exploratory result is taken as a finding | A hypothesis enters a decision unchecked | Only cited results that the worker verifies become evidence; confirmation uses the method in the PMS plan; people decide |
| Prompt Shields blocks German text wrongly | Fields are withheld, or cases go to manual assessment | The false-block rate is measured before T1 is released (O84) |
| Preview features change or retire | Steps 3, 5 and 7 need rework | Learn is checked at each step; Fabric IQ is reviewed every six months (O85) |
| The structural check shows too many links | Reviewers stop reading them | MATCH only where hazards meet; LINKs grouped; the false-alarm rate is measured in the evaluation gate; which links reach the reviewer is O92 (steps 5a and 6) |
| The second round tightens too often | More protective deadlines and more work | It tightens only as a dissent does, at most twice per case; arm C measures the trigger rate (steps 5b and 6) |
| The weekly search finds chance hits | Investigations without a cause | Control of the false discovery rate, minimum count and spread, the exploratory label, triage by QA and RA (O98; step 8) |
| A candidate with serious incidents is assessed late | A deadline under Art. 87(4) is missed | Candidates with serious incidents go to the PRRC at once; rule O99 (step 8) |
| The hazard mapping is wrong or incomplete | A MATCH is missed or wrong | Owned by risk management, versioned in the contract and checked by a contract test; NOT_EVALUATED where a mapping is missing (O93; steps 1 and 5a) |
| A recode moves cases out of an indicator | A trend disappears unnoticed | The recoding proposal shows its effect on the indicators, and a person accepts it (O93; step 5b) |
| Genealogy and deliveries contain personal data | Data protection | Only market, country, quantity and date; the data protection impact assessment covers the search (O89 in the [open points](../production-architecture/open-points.md)) |
| PLM and ERP data are intellectual property with a high need for protection | Disclosure | One OneLake security role per identity; T1 only after Prompt Shields; no drawings in Gold (steps 4, 5 and 7) |
| More load on Gold | Throttling of the capacity | Materialized bridges; the load is measured with O78 (step 2) |
| Supplements to decided cases | Unclear case status | A review task, never an automatic change (step 5b) |

## Open items

The items are defined in the [production change concept](../production-architecture/data-and-identity-change-concept.md).

| Item | What is open | Step |
|---|---|---|
| O33 | Checked and documented in the production change concept; a precondition for releasing stage 2, not a release (O88) | Stage 2 only |
| O77 | Rounding rule, including ties | 2 |
| O78 | Materialized lake views or notebooks, refresh cadence, F64 sizing | 2, 3 |
| O79 | Direct Lake through a shortcut under a workspace private link | 3 |
| O80 | OneLake security with managed identities in user identity mode | 4 |
| O81 | Sign-off of the data contract | 1, 5 |
| O82 | Targets and margins of the evaluation gate | 6 |
| O83 | Agent identity in the Standard Agent Setup; a precondition for releasing stage 2 (O88) | Stage 2 only |
| O84 | Trust tier per field; false-block rate on German T1 text | 1, 5, 7 |
| O85 | Fabric IQ review every six months; the pilot ontology until then | 7 |
| O86 | A Data Agent for the business units | 7 |
| O87 | Storage and retention of Data MCP results | 5 |
| O88 | Whether agents use MCP servers directly or only through the worker, including live access to satellite systems and write access, and the release of stage 2; decided after the change concept is complete and on its basis | None in this plan |
| O89 | Data protection impact assessment (GDPR Art. 35) for the Data MCP; it also covers the weekly search ([open points](../production-architecture/open-points.md)) | 5, 8 |
| O90 | New baseline for correlation with the display threshold of 0.80 for similar-case links | 6 |
| O91 | Which ontology experience `PmsOntology` uses; the old experience retires on 31 January 2027 ([Microsoft Learn: What Is Ontology (Preview)?](https://learn.microsoft.com/fabric/iq/ontology/overview), retrieved 2026-11-27), so this decides whether the pilot ontology can stay until the review O85 ([Fabric IQ and the pilot ontology](#fabric-iq-and-the-pilot-ontology-di8)) | 7 |
| O92 | Structural check: checks K1 to K7, result values, which LINKs reach the reviewer, owner of the method version | 5a |
| O93 | Mapping from IMDRF codes to hazards as contract data: owner, coverage per family (A0102 and A0103 for Gelvaro Pro), effect of a recode on the PMS plan indicators | 1, 5a, 5b |
| O94 | Contract 1.1.0 against 1.0.1: duplicates, names and reverse names of relationships, bridges | 1 |
| O95 | Case scope as structural neighbourhood: period, maximum number of objects, data protection | 5, 5a |
| O96 | Second round: triggers R1 to R4, maximum rounds, profile `medical_plausibility` (model, prompt, evaluation), amendment of ADR-002 | 5b |
| O97 | Supplements to decided and reported cases: workflow, roles, check for a follow-up report | 5b |
| O98 | Weekly search: cohorts, reference, method, level q, minimum count and spread, cadence; part of the PMS plan | 8 |
| O99 | When a candidate with serious incidents makes the manufacturer aware under Art. 87(4) | 8 |
| O100 | Synthetic ERP genealogy, LIMS and MES data for the scenarios; generator; held-out markers | 6 |
| O101 | Physician's expected judgement per scenario | 6 |
| O102 | Optional agent dossier for scan candidates, with a scan ticket | 8 |
| O103 | MES as a source: which actual values, their provenance and trust tiers, and which values and limits may enter Gold | 1, 5a, 8 |
| O104 | Whether the change counters on eight tables stay | 2 |
| O105 | Emergency runbook for a Gold outage, including how long a trend evaluation may wait for Gold | 2 |
| O106 | Whether a rate criterion that can't be evaluated because the worker computation of the case rate context fails counts as open, with the 2-day protection until the medical reviewer decides, or only flags the case | 2 |
| O107 | How the case rate context accounts for the signal being assessed and for the signals since the last Gold refresh; closed by DI13 (2026-11-27) | 2 |
| O108 | Which Gold table holds the case rate context; no longer applies (DI13) | 2 |
| O109 | How long Delta keeps old versions, compared with the snapshots in the case file | 2 |
| O110 | Snapshots with a hash for the rest of what an agent sees: the case context from the worker and the results of the worker's function tools | 2, 5 |
| O111 | The migration that drops `pms.mirror_heartbeat` | 2 |
| O112 | Counting rule of the periodic reports, and an FSCA metric | 2 |
| O113 | Jobs that need workspace rights | 4 |
| O114 | Inventory of the agent identities | 4 |
| O115 | Index rights per agent; decided on 2026-11-27: agents get no index rights, and the worker reads with Search Index Data Reader | 4, 7 |
| O116 | Pair metrics in the evaluation tooling, now with the measures of table T37 | 6 |
| O117 | Loading the PLM landing zone and the synthetic ERP genealogy into Gold, for the structural check and the evaluation gate | 2, 6 |
| O118 | Status values of the contract beyond `draft` | 1 |
| O119 | Whether the Prompt Shields check sits in the worker or in API Management; decided on 2026-11-27: the worker checks the text from its function tools and the Data MCP the text in its own results; API Management is not the check point | 7 |
| O120 | Which engines `FOUNDRY_IQ_RETRIEVAL` keeps | 7 |
| O121 | Medical stages on the Responses API: a model for medical assessment and medical reconciliation that passes the evaluation gate, or the ADR-010 exception stays | 7 |

O105, O106 and O110 are prerequisites for go-live.

Open point of this plan without an item number:

- Which identity writes `pms-precedents` and `historical-signals`, so that the worker keeps only Search Index Data Reader; the target is an identity of its own for these writes [assumption] (step 4).

## Sources

- Microsoft Learn, "Direct Lake overview": [learn.microsoft.com](https://learn.microsoft.com/fabric/fundamentals/direct-lake-overview), accessed 2026-11-26.
- Microsoft Learn, "OneLake Security for SQL analytics endpoints": [learn.microsoft.com](https://learn.microsoft.com/fabric/onelake/security/sql-analytics-endpoint-onelake-security), accessed 2026-11-26 and 2026-11-27.
- Microsoft Learn, "OneLake table, column, and row-level security": [learn.microsoft.com](https://learn.microsoft.com/fabric/onelake/security/table-column-row-security), accessed 2026-11-27.
- Microsoft Learn, "Data security overview": [learn.microsoft.com](https://learn.microsoft.com/fabric/onelake/security/get-started-security), accessed 2026-11-26.
- Microsoft Learn, "Overview of Materialized Lake Views": [learn.microsoft.com](https://learn.microsoft.com/fabric/data-engineering/materialized-lake-views/overview-materialized-lake-view), accessed 2026-11-26.
- Microsoft Learn, "Supported Scenarios for Workspace Private Links": [learn.microsoft.com](https://learn.microsoft.com/fabric/security/security-workspace-level-private-links-support), accessed 2026-11-26.
- Microsoft Learn, "What is Fabric IQ?": [learn.microsoft.com](https://learn.microsoft.com/fabric/iq/overview), accessed 2026-11-26.
- Microsoft Learn, "What Is Ontology (Preview)?": [learn.microsoft.com](https://learn.microsoft.com/fabric/iq/ontology/overview), accessed 2026-11-27.
- Microsoft Learn, "Connect agents to Microsoft Fabric with Fabric IQ (preview)": [learn.microsoft.com](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/fabric-iq), accessed 2026-11-26.
- Microsoft Learn, "Consume a data agent in Microsoft Foundry (preview)": [learn.microsoft.com](https://learn.microsoft.com/fabric/data-science/data-agent-foundry), accessed 2026-11-27.
- Microsoft Learn, "Use the Microsoft Fabric data agent with Foundry agents": [learn.microsoft.com](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/fabric), accessed 2026-11-27.
- Microsoft Learn, "Connect a Foundry IQ (Azure AI Search) index to Foundry agents": [learn.microsoft.com](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/ai-search), accessed 2026-11-27.
- Microsoft Learn, "Connect your app to Foundry IQ (Azure AI Search) using identities": [learn.microsoft.com](https://learn.microsoft.com/azure/search/search-security-rbac-client-code), accessed 2026-11-27.
- Microsoft Learn, "Agent identity concepts in Microsoft Foundry": [learn.microsoft.com](https://learn.microsoft.com/azure/foundry/agents/concepts/agent-identity), accessed 2026-11-26.
- Microsoft Learn, "Set up MCP server authentication": [learn.microsoft.com](https://learn.microsoft.com/azure/foundry/agents/how-to/mcp-authentication), accessed 2026-11-26.
- Microsoft Learn, "Intervention points concepts": [learn.microsoft.com](https://learn.microsoft.com/azure/foundry/guardrails/intervention-points), accessed 2026-11-26.
- Microsoft Learn, "Guardrails and controls overview in Microsoft Foundry": [learn.microsoft.com](https://learn.microsoft.com/azure/foundry/guardrails/guardrails-overview), accessed 2026-11-26.
- Microsoft Learn, "Prompt Shields in Azure AI Content Safety": [learn.microsoft.com](https://learn.microsoft.com/azure/ai-services/content-safety/concepts/jailbreak-detection), accessed 2026-11-26.
- Microsoft Learn, "Region availability and service limits - Azure AI Content Safety": [learn.microsoft.com](https://learn.microsoft.com/azure/ai-services/content-safety/region-availability), accessed 2026-11-26.
- Microsoft Learn, "How to use structured outputs with Azure OpenAI in Microsoft Foundry Models": [learn.microsoft.com](https://learn.microsoft.com/azure/foundry/openai/how-to/structured-outputs), accessed 2026-11-26.
- Regulation (EU) 2017/745 (MDR), consolidated version of 2026-11-09, Art. 15(3), 83(3), 86(1), 87(3) to (7), 88(1) and Annex III, Section 1(b): [EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:02017R0745-20261109), accessed 2026-11-23.
- Regulation (EU) 2016/679 (GDPR), Art. 35, cited by number.
- ISO 13485:2016, clauses 4.1.6, 4.2.5 and 8.4, cited by number with own paraphrase.
- IMDRF, "IMDRF terminologies for categorized adverse event reporting (AER): terms, terminology structure and codes", Annexes A to G, consolidated release 2025: [imdrf.org](https://www.imdrf.org/sites/default/files/2025-03/Annexes%20A-G%20consolidated%20Release2025.xlsx), accessed 2026-11-27 (terms A0102, A010202 and A0103).
- Benjamini, Y. and Hochberg, Y., "Controlling the false discovery rate: a practical and powerful approach to multiple testing", Journal of the Royal Statistical Society, Series B, 57(1), 289–300, 1995.
- Clopper, C. J. and Pearson, E. S., "The use of confidence or fiducial limits illustrated in the case of the binomial", Biometrika, 26(4), 404–413, 1934.
- Sequeda, J., Allemang, D. and Jacob, B., "A Benchmark to Understand the Role of Knowledge Graphs on Large Language Model's Accuracy for Question Answering on Enterprise SQL Databases", arXiv:2311.07509, 2023: [arxiv.org](https://arxiv.org/abs/2311.07509), accessed 2026-11-26.
- Code and templates of this repository, branch state of 2026-11-27; file and line in each section.

## Related

- [ADR-012: One metrics engine in Gold](../decisions/ADR-012-one-metrics-engine-in-gold.md): the decision this plan carries out.
- [Data contract](../../contracts/README.md): entities, metrics, trust tiers and agent roles.
- [Lessons learned](lessons-learned.md): the findings behind this plan.
- [Production change concept for data and identity](../production-architecture/data-and-identity-change-concept.md): decision items DI1 to DI13 and the open items.
- [Fabric add-on (profile F)](../pilot/fabric-add-on.md): today's switches, identities and Fabric rights.
- [Data architecture](../pilot/architecture/data-architecture.md): ledger, trend statistics and the analytics layer.
- [Security and compliance](../pilot/architecture/security-and-compliance.md): threat model of the pilot.
- [Open points, section 10.13](../production-architecture/open-points.md#1013-hardening-before-production): what is missing before production.
- [Test results](../evaluation/test-results.md): the measured correlation baseline.
- [Limitations](../evaluation/limitations.md): preview dependencies and what is not built.
