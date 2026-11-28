# Agent orchestration

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

## What this page answers

- Which PMS tasks Cohors leaves to code and which to agents, and why.
- Which agents assess an incident case, what each one may propose, and which tools and models it uses.
- In which order the backend runs the agents, how it isolates and checks them, and what happens when one fails.
- How a case moves through its 15 states, and which transitions only a person may make.
- How the deadline clock is set, protected against relaxation and escalated.

This page explains the assessment and decision steps of the [post-market surveillance process](../README.md#one-case-from-signal-to-report): from a recorded [signal](../../glossary.md#signal) to the decision whether an incident must be reported under MDR Art. 87, including the trend view under Art. 88. [Agents](../../glossary.md#agent) draft and propose. The [medical reviewer, the regulatory affairs (RA) reviewer and the person responsible for regulatory compliance (PRRC)](../../case-study/README.md#roles-and-responsibilities) decide. The orchestration is plain Python code in the backend, not an agent framework or a group chat. It fixes the order of the agents, the [deadline clock](../../glossary.md#deadline-clock) and the human gates ([ADR-002](../../decisions/ADR-002-orchestration.md)).

> [!IMPORTANT]
> Cohors is a prototype. It is not a medical device and has not been validated under ISO 13485 or IEC 62304. This page is not legal advice. Cases, people, clinics, the manufacturer and its products in the examples are fictional. IMDRF codes and terms, references to the MDR and MDCG guidance (paraphrased) and the MHRA and ANSM excerpts in the connector test fixtures are real public content; see [THIRD_PARTY_NOTICES.md](../../../THIRD_PARTY_NOTICES.md).

**Evidence status.** *Mock-tested* marks mechanisms added after the backend of [evaluation round 2](../../evaluation/test-results.md#2-agent-quality-round-2-measured) (21 November 2026): implemented and covered by tests with mock agents (status 2026-11-23). *Mock-tested; observed in r10/r11* marks those of them that were observed with deployed models in the cleanroom follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before any human decision ([Test results §2.16](../../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)); their individual effects are not isolated. The other mock-tested mechanisms and every human decision are not measured with deployed models. Everything else described here was part of the measured backend. All measured values are in [Test results](../../evaluation/test-results.md).

## Division of work between agents and core

Each agent handles one PMS step ([ADR-001](../../decisions/ADR-001-multi-agent-design.md)) and returns a JSON proposal. The [deterministic core](../../glossary.md#deterministic-core) handles everything with legal effect: the reporting category and deadline from the [rule pack](../../glossary.md#rule-pack), the case state, the deadline clock, the approvals and the [ledger](../../glossary.md#ledger). Three rules divide the work:

1. **Agents cannot change the record.** Their tools only read. The backend validates each output, stores it as a proposal and records the run in the ledger.
2. **The proposed category and deadline come from rules.** The rule pack classifies the case from the medical facts that the medical assessment extracts, such as outcomes, seriousness and device relation. The risk agent and learned rules can only tighten this result; the strictest category and the shortest deadline win. A serious public health threat (SPHT) that only an agent sees becomes a proposal with a two-day protective deadline (mock-tested; observed in r10/r11).
3. **A failed agent never delays the clock.** If a core agent fails, the case goes to a [fail-safe](../../glossary.md#fail-safe) with a 10-day deadline, or a stricter one that is already running, and is assessed manually.

## What is an agent and what is not

Microsoft Agent Framework guidance says: "If you can write a function to handle the task, do that instead of using an AI agent." ([Agent Framework overview](https://learn.microsoft.com/en-us/agent-framework/overview/), retrieved 2026-11-24). Cohors applies this task by task: code does whatever a rule can specify, and an agent works only where text has to be read or written.

| Task | Done by | Why |
|---|---|---|
| Recording a signal and its awareness date | Code: `ingest_signal` ([`pipeline.py`](../../../backend/app/services/pipeline.py) l. 218–222, 245–253) | The awareness date starts the reporting periods (Art. 87(3)–(5)) and must not depend on a model |
| Extracting fields from the signal | Agent: signal intake, a proposal with value, confidence and source quote per field | Signals arrive as free text, from hospital letters to phone notes; reviewers can correct each field |
| Medical assessment, reconciliation with precedents, correlation and risk | Agents; the blinded verifier gives a second medical opinion | Narratives, literature and technical data have to be read and weighed |
| Reporting category and deadline | Code: rule pack and [deadline clock](#deadline-clock); the risk agent can only tighten the result | Categories and periods are rules of the MDR and the rule pack |
| Case workflow and approvals | Code: state machine and [human gates](#human-gates) ([`workflow.py`](../../../backend/app/services/workflow.py) l. 57–100) | Approvals have legal effect and belong to named people, not to a model |
| Trend statistics and PSUR figures | Code ([`trend.py`](../../../backend/app/services/trend.py) l. 18–23; [`stats.py`](../../../backend/app/stats.py) l. 1–13) | The method comes from the PMS plan, and results must be reproducible |
| Report narratives and the PSUR conclusion | Agent: regulatory reporting; all numbers come from code | Text has to be drafted |
| Literature screening | Agent: one class per publication | Publications have to be read |
| Deadline monitoring and escalation | Code: [Deadline Watch](#deadline-watch) ([`deadline_watch.py`](../../../backend/app/jobs/deadline_watch.py) l. 23). An agent definition with this name exists in [`foundry/agents`](../../../foundry/agents/), but the job does not call it. | Escalation must work when no model is available |
| Dispatch to the authority | Code: [EUDAMED gateway](../../../eudamed-gateway/) | Message format and transport are fixed by EUDAMED |

Cohors splits intake: code records the signal and its awareness date, and the field extraction is an agent proposal. Principle by principle, with what Cohors does not build: [Design principles](system-overview.md#design-principles).

## Agents and their proposals

| Agent | PMS step | Proposes | Allowed tools | Default model, reasoning effort |
|---|---|---|---|---|
| Signal intake | Triage of a new signal | Extracted fields, each with value, confidence and source quote | `lookup_device` | gpt-6.1-terra, low |
| Medical assessment (stage 1) | Medical evaluation | Outcomes, seriousness, device relation, causality, IMDRF codes, missing information | `lookup_device`, `find_similar_signals`, `risk_management_hazard`, `search_knowledge_base` | gpt-6.2-astra, high |
| Medical reconciliation (stage 2) | Learning from approved precedents | An analysis and limited changes to stage 1 | none | gpt-6.2-astra, high |
| Medical verifier | Independent second opinion | Severity, seriousness, device relation, causality, IMDRF codes | `lookup_device`, `risk_management_hazard`, `search_knowledge_base` | gpt-6.1-sol, high |
| Correlation | Similar cases and trends (Art. 88) | Notifications, a summary and a technical assessment on top of deterministic candidates | `find_similar_signals`, `event_series`, `get_product_technical_data`, `search_technical_docs`, `query_pms_analytics` | gpt-6.1-sol, medium |
| Risk and criticality | Risk evaluation | A category opinion that can only tighten the rule result | `event_series`, `get_product_technical_data`, `search_knowledge_base`, `query_pms_analytics` | gpt-6.1-sol, high |
| Regulatory reporting | Drafting the manufacturer incident report (MIR), the trend report (Art. 88) and the periodic summary report (Art. 87(9)) | The narrative of the draft; if the agent fails, the report is completed manually | `search_knowledge_base` | gpt-6.1-terra, medium |
| Regulatory reporting, PSUR profile | Drafting the periodic safety update report (PSUR, Art. 86) | PSUR conclusion | `search_knowledge_base` | gpt-6.1-sol, high |
| Literature screening | Literature monitoring | One class per publication: case report on the own device, safety signal for the device class, state of the art, or irrelevant | literature search functions and `lookup_device`, at most 6 tool rounds | gpt-6.1-terra, low |
| Deadline Watch | Deadline monitoring | Nothing: a deterministic job without a model | none | none |

Sources: allowed tools in [`agents/function_schemas.py`](../../../backend/app/agents/function_schemas.py) (`AGENT_FUNCTION_TOOLS`), required output keys in [`agents/foundry.py`](../../../backend/app/agents/foundry.py) (`REQUIRED_KEYS`), models in [`agents/profiles.py`](../../../backend/app/agents/profiles.py) (`DEFAULT_PROFILES`), agent versions in [`agents/base.py`](../../../backend/app/agents/base.py), report drafting in [`services/submissions.py`](../../../backend/app/services/submissions.py) and [`services/periodic.py`](../../../backend/app/services/periodic.py), literature classes in [`connectors/literature_screening.py`](../../../backend/app/connectors/literature_screening.py).

- **Models are defaults, not requirements.** Override them per agent with `AGENT_MODEL_<SUFFIX>` and `AGENT_REASONING_<SUFFIX>`, where the suffix comes from `DEFAULT_PROFILES`, for example `AGENT_MODEL_MEDICAL_VERIFIER` (`test_models_consensus.py::test_profiles_defaults_and_env_override`). Model choice and the gate for changing it are explained in [ADR-010](../../decisions/ADR-010-model-selection-and-eval-gate.md).
- **The verifier runs on its own model profile.** By default it uses a different model from the medical assessment, so the second opinion does not come from the same model ([ADR-008](../../decisions/ADR-008-blinded-verifier.md)).
- **The PSUR profile reuses the reporting agent.** It binds the reporting agent to a stronger model when the report type is PSUR (`AGENT_FOR_PROFILE` in `agents/foundry.py`).
- **Two tools depend on optional add-ons** (mock-tested). `search_knowledge_base` searches the Foundry IQ knowledge bases when `FOUNDRY_IQ_TOOLS_ENABLED` is set. The setting is off by default ([`config.py`](../../../backend/app/config.py) l. 80; [`main.bicep`](../../../infra/main.bicep) l. 185), and each agent sees only its own scopes. `query_pms_analytics` queries the [Fabric add-on](../../glossary.md#fabric-add-on) when `FABRIC_DATA_AGENT_ENABLED` is set, for correlation and risk only. The backend runs every knowledge-base search and records each query and hit ([`agents/kb_retrieval.py`](../../../backend/app/agents/kb_retrieval.py) l. 9–10).
- **Locally, the agents are mocks.** In [profile L](../../glossary.md#profiles-l-c-f-h) the backend uses mock agents with the same interface ([`agents/mock.py`](../../../backend/app/agents/mock.py)), so the whole process runs without a model.

## Pipeline

[`services/pipeline.py`](../../../backend/app/services/pipeline.py) `assess_case` runs the agents for one incident case in a fixed order.

```mermaid
flowchart TD
  SIG[/"Field signal<br/>awareness date set"/]
  subgraph BND["Agent boundary: allowlisted read-only tools, schema check, deterministic post-processing"]
    INT(["Intake<br/>fields, duplicates, device"])
    MED(["Medical assessment<br/>stage 1"])
    IMD["IMDRF binding<br/>catalogue codes only"]
    REC(["Reconciliation<br/>stage 2, QA-approved precedents"])
    VER(["Medical verifier<br/>blinded"])
    COR(["Correlation<br/>similar signals, series"])
    RSK(["Risk and criticality<br/>may only tighten"])
  end
  STA["Shared statistics snapshot<br/>same numbers for both agents"]
  RES["Rule pack and conservative resolution<br/>strictest category, shortest deadline"]
  SPHT["SPHT check<br/>agent-only SPHT is a proposal"]
  DLG["Deadline guard<br/>protect, never relax"]
  MR{{"Medical review"}}
  FS["Fail-safe<br/>AI_FAILED, 10 days or shorter"]

  SIG --> INT --> MED --> IMD --> REC --> STA --> COR --> RSK --> RES --> SPHT --> DLG --> MR
  INT -. "stage-1 input without history or statistics" .-> VER
  VER -. "dissent: protective deadline" .-> DLG
  BND -. "core agent failure, unreadable scan, device conflict" .-> FS
  FS --> MR

  classDef agent fill:#dbeafe,stroke:#1d4ed8,color:#0b1f4d
  classDef core fill:#e5e7eb,stroke:#374151,color:#111827
  classDef human fill:#fde68a,stroke:#b45309,color:#422006
  classDef ext fill:#ffffff,stroke:#6b7280,color:#111827,stroke-dasharray:4 3
  class INT,MED,REC,VER,COR,RSK agent
  class IMD,STA,RES,SPHT,DLG,FS core
  class MR human
  class SIG ext
```

Source: [`architecture-agent-pipeline.mmd`](../../diagrams/architecture-agent-pipeline.mmd)

| Shape | Meaning |
|---|---|
| Stadium (blue) | Agent: proposes |
| Rectangle (grey) | Deterministic core: decides |
| Hexagon (amber) | A person decides |
| Parallelogram (dashed) | Outside Cohors |
| Dotted arrow | Side path: blinded input, dissent or failure |
| Frame around the agents | Agent boundary (mock-tested) |

### Order of one assessment

1. **Intake.** The agent extracts the fields. The backend redacts personal data, computes the duplicate key and assigns the device deterministically.
2. **Medical assessment, stage 1.** The agent assesses the case without precedents. A normaliser ([`imdrf.py`](../../../backend/app/imdrf.py) `bind`, [`agents/consensus.py`](../../../backend/app/agents/consensus.py) `normalize_medical`) binds the IMDRF codes to the catalogue and applies the rule pack's therapy-loss rule: loss of therapy of an implantable cardioverter-defibrillator (ICD) is classified as death or unanticipated serious deterioration, with a 10-day deadline (`test_eval_fixes.py::test_imdrf_bind_maps_unknown_codes_and_derives_f_deterministically`, `test_eval_fixes.py::test_rules_classify_therapy_loss_is_serious_deterioration_10_days`).
3. **Reconciliation, stage 2.** It runs only if precedents are enabled (`PRECEDENTS_ENABLED`) and QA-approved precedents match. The precedent guard decides what may change (see [Precedents and the anchoring guard](#precedents-and-the-anchoring-guard)).
4. **Medical verifier.** It assesses the same case blind and is compared with the result of stages 1 and 2.
5. **Statistics snapshot.** The backend computes event series and rates once. Correlation and risk receive the same numbers (`test_eval_fixes.py::test_correlation_and_risk_use_same_statistics_snapshot`).
6. **Correlation.** The backend finds similar signals and same-lot events. The agent adds notifications, a summary and a technical assessment.
7. **Risk and criticality.** The deterministic risk path classifies the case with the rule pack, applies learned rules that can only tighten, and tests the event rate with a Poisson test at α = 0.05 ([`agents/mock.py`](../../../backend/app/agents/mock.py) `MockProvider.risk`, also used with deployed models). The risk agent's category enters as one more source, so it can only make the result stricter.
8. **Decision support.** On success, the case becomes `AI_ASSESSED`. The backend builds the proposal, runs the SPHT check and sets the protective deadline (both mock-tested; observed in r10/r11), then moves the case to `MEDICAL_REVIEW`.
9. **Fail-safe.** If a core step failed, the case goes to the fail-safe instead (see [Fail-safe and re-run](#fail-safe-and-re-run)).
10. **Evaluation data.** The case inherits the evaluation-data marking of its signal, so test cases never trigger deadlines or alerts (mock-tested; the marking itself is part of the measured backend, `test_eval_fixes.py::test_eval_data_marking_hides_cases_cancels_deadlines_and_is_audited`).

The core steps are extraction, device assignment, medical assessment, correlation and risk. If the verifier or the reconciliation fails, the failure is recorded, but the case continues: stage 1 stands without a second opinion or reconciliation.

### Invocation paths and the run record

The Foundry provider ([`agents/foundry.py`](../../../backend/app/agents/foundry.py)) calls a model in one of two ways.

| | Agent Service path | Chat Completions path |
|---|---|---|
| Used for | All agents whose model is not listed in `AGENT_CHAT_COMPLETIONS_MODELS` | Models in `AGENT_CHAT_COMPLETIONS_MODELS` (default: gpt-6.2-astra, i.e. stage 1 and stage 2) |
| Call | Responses API with a reference to the Foundry agent and its version | Chat Completions with a JSON response format |
| Tools | Function-call loop, at most 8 rounds (`MAX_TOOL_ROUNDS`). A tool outside the allowlist is never executed; the model receives an error instead (mock-tested) | No function tools. The backend pre-computes only the grounding the allowlist permits: risk-management file, event series, technical data, knowledge-base and Fabric results |
| Success condition | Run status `completed` | Finish reason `stop` |
| Tests | `test_models_consensus.py::test_foundry_invoke_runs_function_call_loop`, `test_agent_isolation.py::test_foundry_invoke_refuses_tool_outside_allowlist` | `test_models_consensus.py::test_foundry_chat_completions_path_for_astra`, `test_agent_isolation.py::test_foundry_function_tools_and_grounding_follow_allowlist` |

On both paths, the backend checks the required output keys. A missing key raises an agent error, which triggers the fail-safe for a core agent. Every run is stored as an agent assessment and recorded in the ledger as `AGENT_RUN` ([`services/pipeline.py`](../../../backend/app/services/pipeline.py)). The record contains the agent version, model deployment, reasoning effort, invocation path, Foundry agent reference, a SHA-256 hash of the prompt, the rule-pack version, the knowledge-base snapshot, evidence, confidence, duration, token usage and a summary of all searches. The record makes every proposal traceable to the model, prompt and rules that produced it ([Data architecture](data-architecture.md#ledger)).

## Isolation and the blinded verifier

The [blinded verifier](../../glossary.md#blinded-verifier) gives a second medical opinion. It must not see what could anchor it on the first one ([ADR-008](../../decisions/ADR-008-blinded-verifier.md)).

- **One boundary for every run** (mock-tested). [`agents/tools.py`](../../../backend/app/agents/tools.py) `agent_boundary` isolates the context and restricts the tools. The pipeline and the eval gate use the same boundary (`test_agent_isolation.py::test_eval_gate_dry_run_uses_the_same_boundary`).
- **What the verifier does not see** (mock-tested). The boundary removes precedents, similar and same-lot signals, statistics, event series, Fabric analytics, the stage-1 result, the correlation result, the deterministic result, the risk agent's category, the case history and retrieval results. It also removes any other key whose name points to history, precedents, similarity, statistics, series, lots, Fabric, trends or clusters. Each removal is logged (`test_agent_isolation.py::test_run_agent_isolates_verifier_context_and_tools`).
- **Which tools it may call** (mock-tested). A call outside the agent's allowlist raises `ToolNotAllowedError` (`test_agent_isolation.py::test_restricted_tools_deny_history_and_statistics_for_verifier`). The script that provisions the Foundry agents publishes only allowlisted functions (`test_agent_isolation.py::test_agent_definitions_follow_allowlist_and_script_rejects_violations`).
- **What was measured.** In the measured backend, the verifier already ran as its own agent without the first assessment and without precedents. It could, however, still call `find_similar_signals`, and its context was not filtered. Isolation and allowlist were added on 23 November 2026.

### Dissent

[`agents/consensus.py`](../../../backend/app/agents/consensus.py) `compare_medical` compares the verifier with the result of stages 1 and 2.

- **Dissent** (`MEDICAL_DISSENT`): the opinions differ in category, deadline, reportability or causality. A person must look at it.
- **Code mismatch** (`CODE_MISMATCH`): they differ only in IMDRF codes or severity. This is shown for information (`test_eval_fixes.py::test_imdrf_only_difference_is_code_mismatch_not_dissent`).
- **Precedent-driven fields** list the dissent that exists only because stage 2 changed stage 1.
- Each dissent is counted in the metric `medical_dissent_total`.

**Direction and resolution** (mock-tested; direction observed in r10/r11). [`services/dissent.py`](../../../backend/app/services/dissent.py) adds a direction per field: is the verifier stricter or laxer? If the verifier's opinion implies a shorter deadline, the protective deadline takes it at once ([`services/deadlines.py`](../../../backend/app/services/deadlines.py) `protection_target`, `test_dissent_resolution.py::test_serious_dissent_is_directed_with_protective_deadline`). If the dissent needs a resolution, the medical reviewer chooses one of three options, each with a justification:

| Resolution | Effect |
|---|---|
| `ADOPT_VERIFIER` | The verifier's category is taken. If the verifier's opinion implies neither a category nor a deadline, the request fails with `DISSENT_ADOPT_NOT_DERIVABLE` (`test_dissent_resolution.py::test_adopt_verifier_with_plain_accept_takes_the_verifier_category`). |
| `KEEP_PRIMARY` | The first assessment stays. A stricter protective deadline stays in force until the RA review confirms the relaxation (`test_dissent_resolution.py::test_keep_primary_leaves_the_protective_deadline_open_for_the_ra_confirmation`). |
| `OWN_ASSESSMENT` | The reviewer records their own category, deadline, seriousness or SPHT decision. This needs the action "accept with changes" (`ACCEPT_WITH_CHANGES`); otherwise the request fails with `DISSENT_OWN_ASSESSMENT_CHANGES_REQUIRED`. |

No model overrides another; the medical reviewer decides, and the deadline guard applies the effect on the deadline. Deferring a case needs no resolution, and a re-run resets it (`test_dissent_resolution.py::test_resolution_rules`, `test_dissent_resolution.py::test_defer_needs_no_resolution_and_a_rerun_resets_it`).

## Precedents and the anchoring guard

Stage 2 reconciles the independent stage-1 result with up to three precedents that QA has approved under the [four-eyes principle](../../glossary.md#four-eyes-principle) ([`learning/precedents.py`](../../../backend/app/learning/precedents.py) `guard`). This mechanism is part of the measured backend. The full learning loop is described in [Data architecture](data-architecture.md#learning-loop).

- **Allowed changes:** causality, only within *possible*, *probable* and *causal*; IMDRF codes, only from the catalogue; a severity note of up to 500 characters.
- **Locked fields** (`LOCKED_FIELDS`): severity, outcomes, seriousness, device relation, individual incident, implied category, reportability tendency, category, deadline and reportability.
- **Rejected:** a change without a referenced precedent, a justification shorter than 20 characters, and anchoring, i.e. adopting a precedent's value although the outcome or the failure mechanism differs.
- **Reverted:** if the accepted changes would alter the implied category, the reportability tendency, the seriousness or the severity, all changes are reverted and stage 1 stands.
- Every reconciliation is recorded as `PRECEDENT_RECONCILIATION` (`test_learning.py::test_guard_blocks_anchoring_and_locks_hard_rules`, `test_learning.py::test_precedent_four_eyes_and_two_stage_reconciliation`).

## Conservative resolution and the SPHT check

[`agents/consensus.py`](../../../backend/app/agents/consensus.py) `resolve_conservative` combines the rule result, learned rules and agent opinions. The strictest category and the shortest deadline win (`test_models_consensus.py::test_conservative_resolution_takes_stricter_category_and_shorter_deadline`).

The [SPHT](../../glossary.md#serious-public-health-threat-spht) category has the shortest legal deadline, two days. Cohors therefore treats it with extra care (mock-tested; agent-only proposals observed in r10/r11; [`services/spht.py`](../../../backend/app/services/spht.py)):

- Only rule criteria can confirm an SPHT (`CONFIRMED_BY_RULE`). Examples from the EU rule pack are at least 3 events of the same lot within 90 days, or defined keywords.
- An SPHT that only an agent or a rate statistic suggests is a proposal. It starts a two-day protective deadline, but the category does not change (`test_models_consensus.py::test_agent_only_spht_is_a_proposal_not_a_category`).
- The medical reviewer must decide on the proposal (`test_spht_check.py::test_rate_signal_proposal_needs_the_expert_decision`). A rejection relaxes the deadline only after RA confirmation. If no deadline can be derived after a rejection, 10 days apply (`test_spht_check.py::test_rejected_proposal_relaxes_only_with_the_ra_confirmation`, `test_spht_check.py::test_reject_without_derivable_deadline_falls_back_to_ten_days`).
- The check names the source of its statistics: Fabric views when the add-on is enabled and current, otherwise the SQL database (`test_spht_check.py::test_statistics_basis_names_the_calculation_source`).

## Fail-safe and re-run

`activate_failsafe` in [`services/pipeline.py`](../../../backend/app/services/pipeline.py) handles three reasons:

| Reason | Trigger |
|---|---|
| `MANUAL_EXTRACTION` | The document has no extractable text, for example a scan |
| `DEVICE_CONFLICT` | UDI and lot point to different devices, so no device is assigned (mock-tested, added 22 November 2026) |
| `AGENT_FAILURE` | A core agent failed or returned invalid output |

The case moves to `AI_FAILED` and is flagged for manual assessment. The deadline becomes 10 days, the period for death or unanticipated serious deterioration, unless a stricter deadline is already running. It never becomes later. The ledger records `FAILSAFE_ACTIVATED` (`test_review_features.py::test_failsafe_ai_failed_then_rerun_and_manual_assessment`, `test_device_conflict.py::test_udi_lot_conflict_is_fail_safe_without_device_assignment`). The medical reviewer then assesses manually or requests a re-run.

A **re-run** (`request_rerun`) is possible for incident cases in `AI_FAILED`, `MEDICAL_REVIEW`, `DEFERRED`, `INFO_REQUESTED` and `RA_REVIEW`. The medical reviewer, the RA reviewer, an administrator or the system may request it.

- A partial re-run starts at the medical, correlation or risk step if the earlier steps succeeded; otherwise it is refused.
- If a review decision already exists, the request must confirm its reset (`REVIEW_RESET_CONFIRMATION_REQUIRED`).
- The case returns to `TRIAGED` with a new run version. Earlier results are kept, and the ledger records `AI_RERUN_REQUESTED` or `EXTRACTION_RERUN_REQUESTED` (`test_review_features.py::test_error_panel_versioned_partial_rerun_and_review_reset`).

**Concurrency.** Signals are processed in the background, so long agent runs do not block the API (`test_e2e.py::test_async_signal_processing`). A process lock serialises the background pipelines, which protects the case numbering and concurrent SQLite writes ([`api.py`](../../../backend/app/api.py) `_PROCESS_LOCK`). A background thread in [`main.py`](../../../backend/app/main.py) runs `recover_stale_work` ([`api.py`](../../../backend/app/api.py)) 60 seconds after start and then every 300 seconds. It re-queues signals whose job was lost in a restart and sets stuck cases to `AI_FAILED`, so no case stays "running" for ever. It skips a round while a pipeline is running.

## Guardrails at a glance

| Guardrail | What it prevents | Code | Status |
|---|---|---|---|
| Fixed pipeline order | Agents that call each other or skip a step | `services/pipeline.py` | measured backend |
| Output schema check | Incomplete proposals entering the case | `agents/foundry.py` `REQUIRED_KEYS` | measured backend |
| Catalogue-bound IMDRF codes | Invented codes | `imdrf.py` `bind`, `agents/consensus.py` `normalize_medical` | measured backend |
| Shared statistics snapshot | Correlation and risk arguing from different numbers | `services/pipeline.py` | measured backend |
| Conservative resolution | An agent relaxing the rule result | `agents/consensus.py` `resolve_conservative` | measured backend |
| Precedent guard | Anchoring on similar past cases | `learning/precedents.py` `guard` | measured backend |
| Blinded verifier and dissent detection | Unnoticed disagreement on reportability | `agents/consensus.py` `compare_medical` | measured backend |
| Fail-safe | A failed agent delaying the clock | `services/pipeline.py` `activate_failsafe` | measured backend; device conflict mock-tested |
| Agent boundary and tool allowlist | Verifier anchoring; tools outside the agent's role | `agents/tools.py` `agent_boundary` | mock-tested |
| Protective deadline | A deadline relaxed without a person | `services/deadlines.py` | mock-tested; observed in r10/r11 |
| Rule-only SPHT confirmation | An agent alone setting the two-day category | `services/spht.py` | mock-tested; observed in r10/r11 |
| Dissent resolution | A model overriding another model | `services/dissent.py` | mock-tested |
| Human gates | A state change without the responsible role | `services/workflow.py` `HUMAN_GATES` | measured backend |
| PRRC approval, not by the author | Self-approval of a report | `services/submissions.py` `approve_report` | measured backend |
| Second person for not reportable and for relaxation | One person closing a case or relaxing a deadline alone | `services/reviews.py` | mock-tested |

## Case state machine

A [case](../../glossary.md#case) has one of 15 states ([`services/workflow.py`](../../../backend/app/services/workflow.py)). `transition()` refuses an undefined transition (HTTP 409) and a wrong role (HTTP 403). Every transition is recorded in the ledger as `CASE_TRANSITION`.

```mermaid
stateDiagram-v2
  direction TB
  [*] --> RECEIVED
  RECEIVED --> TRIAGED: intake
  RECEIVED --> AI_FAILED: fail-safe
  TRIAGED --> AI_ASSESSED: agents done
  TRIAGED --> AI_FAILED: fail-safe
  AI_ASSESSED --> MEDICAL_REVIEW: proposal and deadline
  AI_ASSESSED --> AI_FAILED: fail-safe
  AI_FAILED --> TRIAGED: re-run
  AI_FAILED --> MEDICAL_REVIEW: manual assessment
  MEDICAL_REVIEW --> INFO_REQUESTED: request information
  INFO_REQUESTED --> MEDICAL_REVIEW: information received
  MEDICAL_REVIEW --> DEFERRED: defer
  DEFERRED --> MEDICAL_REVIEW: new trend
  MEDICAL_REVIEW --> RA_REVIEW: medical reviewer
  RA_REVIEW --> CLOSED_NOT_REPORTABLE: not reportable, second person
  RA_REVIEW --> REPORT_DRAFTED: reportable
  REPORT_DRAFTED --> SUBMISSION_APPROVED: PRRC, not the author
  SUBMISSION_APPROVED --> SUBMITTED: gateway
  SUBMITTED --> ACKNOWLEDGED: ACK
  SUBMITTED --> SUBMISSION_FAILED: NACK or error
  SUBMISSION_FAILED --> REPORT_DRAFTED: correct
  ACKNOWLEDGED --> REPORT_DRAFTED: linked follow-up
  ACKNOWLEDGED --> CLOSED: final
  CLOSED --> [*]
  CLOSED_NOT_REPORTABLE --> [*]

  classDef agent fill:#dbeafe,stroke:#1d4ed8,color:#0b1f4d
  classDef core fill:#e5e7eb,stroke:#374151,color:#111827
  classDef human fill:#fde68a,stroke:#b45309,color:#422006
  classDef ext fill:#ffffff,stroke:#6b7280,color:#111827,stroke-dasharray:4 3
  class TRIAGED agent
  class RECEIVED, AI_ASSESSED, CLOSED, CLOSED_NOT_REPORTABLE core
  class AI_FAILED, MEDICAL_REVIEW, DEFERRED, RA_REVIEW, REPORT_DRAFTED, SUBMISSION_APPROVED, SUBMISSION_FAILED, ACKNOWLEDGED human
  class INFO_REQUESTED, SUBMITTED ext
```

Source: [`architecture-case-state-machine.mmd`](../../diagrams/architecture-case-state-machine.mmd)

| Colour | Who acts next |
|---|---|
| Blue | Agents |
| Grey | Deterministic core, or the case is closed |
| Amber | A person |
| White, dashed | Outside Cohors: the reporter or the authority |

The diagram omits the re-run edges for readability: `MEDICAL_REVIEW`, `DEFERRED`, `INFO_REQUESTED` and `RA_REVIEW` can each return to `TRIAGED` through a re-run. The edge from `ACKNOWLEDGED` back to `REPORT_DRAFTED` for a linked follow-up report was added on 23 November 2026 (mock-tested).

### Human gates

| Transition | Allowed roles |
|---|---|
| `MEDICAL_REVIEW` → `DEFERRED`, `RA_REVIEW` or `INFO_REQUESTED` | Medical reviewer |
| `DEFERRED` → `MEDICAL_REVIEW` | Medical reviewer, or the system when a new trend appears |
| `INFO_REQUESTED` → `MEDICAL_REVIEW` | Medical reviewer, or the system when the information arrives |
| `AI_FAILED` → `MEDICAL_REVIEW` | Medical reviewer (manual assessment) |
| `RA_REVIEW` → `CLOSED_NOT_REPORTABLE` or `REPORT_DRAFTED` | RA reviewer, PRRC |
| `REPORT_DRAFTED` → `SUBMISSION_APPROVED` | PRRC only (see below) |
| `SUBMISSION_APPROVED` → `SUBMITTED` | RA reviewer, PRRC |
| `SUBMISSION_FAILED` → `REPORT_DRAFTED` | RA reviewer, PRRC |
| `ACKNOWLEDGED` → `CLOSED` | RA reviewer, PRRC, or the system |
| `ACKNOWLEDGED` → `REPORT_DRAFTED` | RA reviewer, PRRC |
| Re-run → `TRIAGED` | Medical reviewer, RA reviewer, administrator, system |

All other transitions are made by the agents or the system. Two services add checks that the state machine alone cannot express ([ADR-003](../../decisions/ADR-003-human-in-the-loop.md)):

- **Report approval** ([`services/submissions.py`](../../../backend/app/services/submissions.py) `approve_report`). Only the PRRC may approve (MDR Art. 15), and never the person who created or last edited the report (`test_samples.py::test_four_eyes_prrc_author_cannot_self_approve`). Only draft or failed reports can be approved. No other code path leads to `SUBMISSION_APPROVED`, so these checks always apply. Approving an incomplete initial report needs an explicit acknowledgement with a justification (mock-tested, `test_follow_up.py::test_incomplete_mir_approval_requires_acknowledgement`).
- **Second person** ([`services/reviews.py`](../../../backend/app/services/reviews.py), mock-tested, added 23 November 2026). Closing a case as not reportable needs a person other than the one who made the medical decision. Confirming a deadline relaxation needs explicit confirmation (`DEADLINE_CHANGE_CONFIRMATION_REQUIRED`) by a person other than the proposer and the medical decision maker. A violation is refused with `FOUR_EYES_VIOLATION` (`test_deadline_guard.py::test_relaxation_and_not_reportable_need_a_second_person`).

The not-reportable branch end to end is covered by `test_review_features.py::test_process_steps_not_reportable_branch`; the reportable branch by `test_e2e.py::test_end_to_end_serious_incident` and `test_e2e.py::test_failed_submission_back_to_draft`.

## Deadline clock

The deadline clock starts at the [awareness date](../../glossary.md#awareness-date), not when an agent finishes ([ADR-007](../../decisions/ADR-007-deadline-clock.md)). How Cohors counts days and where it deviates from the guidance is explained in [Compliance traceability](../compliance-traceability.md#how-cohors-counts-deadlines).

### Periods in the EU rule pack

The rule pack [`rules/packs/EU.yaml`](../../../backend/app/rules/packs/EU.yaml) (version EU-MDR-2026.11.2, effective 2026-05-01) defines the periods. Legal periods come from the MDR; pilot settings are service levels of the pilot, not legal requirements.

| Deadline type | Period | Basis | Kind |
|---|---|---|---|
| Serious public health threat (SPHT) | 2 days | MDR Art. 87(4) | legal |
| Death or unanticipated serious deterioration | 10 days | MDR Art. 87(5) | legal |
| Other serious incident | 15 days | MDR Art. 87(3) | legal |
| [Field safety corrective action (FSCA)](../../glossary.md#field-safety-corrective-action-fsca) | 0 days: before the action is taken, except in urgent cases | MDR Art. 87(1)(b) and 87(8) | legal |
| Trend report | 15 days | MDR Art. 88 | pilot setting |
| Follow-up report | 30 days | MDR Art. 89, MDCG 2023-3 | pilot setting |
| Comment on a field safety notice | 48 hours | MDR Art. 89(8) | pilot setting |
| PSUR cycle | 365 days | MDR Art. 86(1), class IIb and III | legal |

The pack also lists the seriousness outcomes of MDR Art. 2(58) and the reporting channel. In the pilot, reports go to the [EUDAMED simulator](../../glossary.md#eudamed-gateway-and-simulator); the EUDAMED vigilance module is not yet mandatory ([Where reports go today](../README.md#where-reports-go-today)). Clock tests: `test_rules_stats_ledger.py::test_deadlines_from_awareness`, `test_rules_stats_ledger.py::test_classification_categories`.

### Protective deadline and deadline modes

The [protective deadline](../../glossary.md#protective-deadline) is set at the first assessment, before any person has looked at the case (mock-tested; observed in r10/r11; [`services/deadlines.py`](../../../backend/app/services/deadlines.py)).

- **Base:** the agents' proposal, the fail-safe deadline, or, if information is insufficient, the 15-day default. The deadline keeps running while information is missing (`test_info_gaps.py::test_request_info_and_fulfilment_keep_the_deadline`).
- **Hints only tighten:** hints from the medical assessment (death, unanticipated serious deterioration, therapy loss, SPHT) and a stricter verifier deadline shorten the deadline. Hints act only on an existing base; the verifier deadline always counts. An SPHT that only agents see sets the two-day deadline with the reason `DEADLINE_PROTECTION_SPHT_PROPOSED`. The category itself does not change (`test_deadline_guard.py::test_protection_target_base_verifier_and_proposal`, `test_deadline_guard.py::test_protection_target_hints_win_over_insufficient_default`).
- **Order of strictness:** FSCA, then SPHT, then death or unanticipated serious deterioration, then other serious incident, then trend.

| Mode | Used by | Effect |
|---|---|---|
| `PROTECT` | Automatic paths: first assessment, fail-safe, re-run | A shorter deadline applies at once; a relaxation is blocked (`DEADLINE_RELAXATION_BLOCKED`) |
| `PROPOSE` | Medical review | A shorter deadline applies; a relaxation waits for the RA review |
| `REPLACE` | RA decision, or a confirmed relaxation | Sets the deadline |
| `KEEP_STRICTER` | RA rejects the proposed relaxation | The stricter deadline stays |

Tests: `test_deadline_guard.py::test_failsafe_never_relaxes_but_still_tightens`, `test_deadline_guard.py::test_medical_relaxation_waits_for_ra_confirmation`, `test_deadline_guard.py::test_rerun_with_insufficient_information_keeps_running_spht_deadline`, `test_deadline_guard.py::test_later_awareness_date_is_not_permitted`.

### Deadline Watch

The Deadline Watch ([`jobs/deadline_watch.py`](../../../backend/app/jobs/deadline_watch.py)) is a deterministic job. It runs every minute in profile L and as a scheduled job every 15 minutes on Azure.

| Share of the period used | Level |
|---|---|
| 50 % | Info |
| 75 % | Escalation |
| 90 % | Critical |
| 100 % | Overdue |

- From 75 % on, the alert goes to the PRRC. Below that, it goes to the role that owns the current state: the medical reviewer in medical review, deferral or information request; the PRRC when a report awaits approval; otherwise the RA reviewer.
- Each level is raised once per deadline. Only open deadlines of cases that are not evaluation data are monitored.
- Each escalation is recorded as `DEADLINE_ESCALATED` and counted in `deadline_escalations_total` (`test_api.py::test_deadline_watch_job`).

## Why a fixed pipeline and not a group chat

The order of the PMS steps follows from the MDR and the manufacturer's QMS. It should not depend on what a model decides to do next. A fixed pipeline in code makes every run reproducible, lets each step be tested with mock agents, and gives every failure a defined path. A conversational multi-agent pattern, in which agents hand over to each other, would make the order, the end of the discussion and the responsibility depend on model output, and the ledger would record a conversation instead of decisions. The price is flexibility: a new step means a code change and a new evaluation. [ADR-002](../../decisions/ADR-002-orchestration.md) records the decision and the alternatives.

## Evaluating the agents

- **Eval gate.** [`learning/evalgate.py`](../../../backend/app/learning/evalgate.py) replays the [gold set](../../glossary.md#gold-set) as a dry run through the agent chain without the verifier: intake, medical stages 1 and 2, statistics, correlation and risk. Nothing is written to cases or the ledger except the result of the gate run. The [eval gate](../../glossary.md#eval-gate) fails if, compared with production, the accuracy for reportability, category or deadline drops, more results are too lax or overly conservative, a twin case fails, the anchoring rate rises or more agents fail (`test_learning.py::test_gate_fails_on_regression`, `test_learning.py::test_twin_case_passes_with_mock`). Since 23 November 2026 the dry run uses the same agent boundary as the pipeline (mock-tested, `test_agent_isolation.py::test_eval_gate_dry_run_uses_the_same_boundary`).
- **Release paths.** Change proposals and learned rules go live only after a review, four-eyes approval and a passed eval gate ([ADR-010](../../decisions/ADR-010-model-selection-and-eval-gate.md)). Precedents need four-eyes approval by QA; evaluation data can never become a precedent (`test_learning.py::test_eval_data_cannot_be_proposed_or_approved_as_precedent`). Details are in [Data architecture](data-architecture.md#learning-loop).
- **Evaluation script.** [`foundry/scripts/evals.py`](../../../foundry/scripts/evals.py) builds the gold set, runs it against a backend and compares two runs. It exits with an error below the minimum pass rate (`--min-pass`, default 0.8). Its agent list covers intake, medical assessment, correlation and risk (see [Known limits](#known-limits)).
- **How the evaluation was run:** see [Methodology](../../evaluation/methodology.md).

**Measured results** for the backend of evaluation round 2 (21 November 2026):

| Value | Label | Source |
|---|---|---|
| Evaluation with 86 cases in 2 runs | measured | [Test results](../../evaluation/test-results.md), status 2026-11-23 |
| 311 IMDRF codes, 0 outside the catalogue | measured | [Test results](../../evaluation/test-results.md), status 2026-11-23 |
| 4 too-lax reportability classifications | measured | [Test results](../../evaluation/test-results.md), status 2026-11-23 |
| Precision of correlated case pairs 27.3 % | measured | [Test results](../../evaluation/test-results.md), status 2026-11-23 |
| A/B evaluation of agent quality | open | [Test results](../../evaluation/test-results.md), status 2026-11-23 |

The similarity threshold of 0.80 (`CORRELATION_SIMILARITY_THRESHOLD` in [`config.py`](../../../backend/app/config.py)) was set after the precision measurement. It is provisional (mock-tested; observed in r10/r11), and its effect has not been measured. In the cleanroom follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before any human decision, the visible within-run correlation pairs after the threshold had a precision of 14.3 % and a recall of 5.6 % (measured · source: [Test results §2.16](../../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11) · status 2026-11-27); 20 of 22 relation-expected observations had no bound master-data lot, and the pair metric is not candidate recall.

## Known limits

- **Measured scope.** On 24 November 2026 the pilot deployment, including its Foundry agents, was updated to these changes. In the cleanroom follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before any human decision, the protective deadline, the SPHT check and the direction of dissent were observed with deployed models: 20 provisional deadlines were stricter than their proposals (15 due to an agent-only SPHT proposal, four due to insufficient information and one due to a stricter verifier), 15 of 88 case observations required an SPHT review, 13 of 88 carried the under-reporting-risk flag and 19 of 88 were pending a dissent resolution (measured · source: [Test results §2.16](../../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11) · status 2026-11-27). Their individual effects are not isolated; measuring them is open ([Test results](../../evaluation/test-results.md#7-pending-and-open)). The isolation of the verifier, the resolution of dissent and the second-person checks remain mock-tested only and are not measured with deployed models: the isolation reported in §2.16 is that of the runs, and all cases were captured before any human decision.
- **Prompt hash.** The run record hashes the prompt in the repository, not the instructions of the deployed Foundry agent. The backend creates an agent version only if none exists ([`agents/foundry.py`](../../../backend/app/agents/foundry.py) l. 81–93), so a changed prompt reaches a deployed agent only when [`create_or_update_agents.py`](../../../foundry/scripts/create_or_update_agents.py) runs again; no azd hook runs it.
- **Placement of the deterministic risk path.** It lives in `agents/mock.py` (`MockProvider.risk`) and is used with deployed models too. The name suggests test code; moving it into the core is proposed.
- **Evaluation coverage.** `evals.py` does not yet evaluate the verifier and the reconciliation.
- **Rule-pack details.** The FSCA entry names Art. 87(1)(b) as its basis; the timing rule is in Art. 87(8). Trend, follow-up and field-safety-notice periods are pilot settings.
- **Reporting channel.** Submissions go to the simulator. A production channel is described in [Adapting Cohors](../../adapting-cohors.md).

## Related

- [System overview](system-overview.md): components, runtime and deployment profiles.
- [Security and compliance](security-and-compliance.md#threat-model): threat model, identities and network.
- [Data architecture](data-architecture.md#ledger): ledger, hash chain and the learning loop.
- [Post-market surveillance with Cohors](../../case-study/README.md): the process these agents serve.
- [Compliance traceability](../compliance-traceability.md#vigilance-mdr-art-87-to-89): the obligations behind states, gates and deadlines.
- [ADR-002](../../decisions/ADR-002-orchestration.md), [ADR-003](../../decisions/ADR-003-human-in-the-loop.md), [ADR-007](../../decisions/ADR-007-deadline-clock.md), [ADR-008](../../decisions/ADR-008-blinded-verifier.md): orchestration, human gates, deadline clock and blinded verifier.
- [Test results](../../evaluation/test-results.md): all measured values.
- [API contract Eval2 / MDR Art. 87](../api-contract.md): the detailed contract for deadlines, dissent and awareness.
- [Glossary](../../glossary.md): terms used on this page.
