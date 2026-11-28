# ADR-001: One specialised agent per PMS step

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

## What this page answers

- Why does Cohors split the AI work into specialised agents instead of one generalist agent or a rules-only system?
- Which post-market surveillance (PMS) steps do the agents serve, and what may each of them do?
- What does the split cost, and how is it evidenced?

**PMS link.** The agents serve the analysis steps between the receipt of a signal (a complaint, a literature hit, a
field report) and the regulatory decision: intake, medical assessment, correlation, risk and criticality, and report
drafting. Driving obligations: the PMS system must actively and systematically gather, record and analyse data on
quality, performance and safety (MDR Art. 83(2)), and serious incidents must be reported within the deadlines of
Art. 87(3) to (5). Accountable roles: the medical reviewer and the regulatory affairs (RA) reviewer decide; the
person responsible for regulatory compliance (PRRC) ensures that the reporting obligations are met (Art. 15(3)(d)).

| Field | Value |
|---|---|
| Status | Accepted |
| Phase | Pilot (as built); status in the pilot target and production: [phase register](phase-register.md) |
| Decided | not recorded |
| Implemented | 2026-11-19 (agent definitions, backend pipeline) |
| Last amended | 2026-11-20 (per-agent model profiles and medical verifier); 2026-11-23 (per-agent tool allowlist) |
| Priority | Must |
| Decision owner | Project owner |

## Context

A PMS signal needs several different kinds of work before a human can decide on it. Free text must be read,
pseudonymised and matched to a device and lot. A clinician-level judgement is needed on harm, severity and causality,
coded in IMDRF adverse event terms (the international terminology for device problems, clinical signs and health
effects). Similar cases, lots and literature must be found. Rates must be compared with a baseline, and the MDR
category and deadline must be proposed. After the decision, a manufacturer incident report (MIR), a field safety
corrective action (FSCA) report, a trend report or a periodic safety update report (PSUR) section must be drafted.

These steps differ in their inputs, their tools, the data they may see and the depth of reasoning they need. The
architecture concept defines the agent roles and lets intake and correlation act automatically, while the medical and
risk agents only propose ([Architecture concept](../history/architecture-concept-v0.9.md), §4 and principle A8).

## Decision drivers

| ID | Driver | Origin |
|---|---|---|
| D1 | Every analysis step is attributable and reproducible in the record: which agent, model, reasoning effort and prompt version produced which proposal | MDR Art. 83(2); ISO 13485 §4.2.5 (records are controlled and retrievable) |
| D2 | Each step sees only the data and tools it needs; an independent second opinion stays independent | Principle A8 and §4 of the architecture concept; API contract §2 |
| D3 | A change to one step can be evaluated and released without revalidating the whole chain | ISO 13485 §4.1.6 (validation of software used in the QMS), §7.3.9 (control of design changes) |
| D4 | Free-text narratives, literature and documents are read and coded, not only structured fields | MDR Art. 83(2), 87; MDCG 2023-3 rev.2 (causality and severity concepts) |
| D5 | Reasoning depth, latency and cost fit the step | Operating cost, see the [cost model](../pilot/installation/cost-model.md) |
| D6 | A failing step is visible and never leaves a case without a protective deadline | MDR Art. 87(3) to (5) |

## Considered options

1. **Specialised agents, one per PMS step, called by the backend** (chosen)
2. **One generalist agent** with all tools and the full case context
3. **Rules only**: deterministic rules and statistics, no language model; humans read all free text
4. **Autonomous agent group**: agents share one conversation, hand work to each other and agree on the result

| Driver | 1 Specialised agents | 2 Generalist agent | 3 Rules only | 4 Autonomous group |
|---|---|---|---|---|
| D1 Attribution per step | Strong | Weak | Strong | Partial |
| D2 Least privilege, independence | Strong | Weak | Strong | Weak |
| D3 Change per step | Strong | Weak | Strong | Weak |
| D4 Free text and coding | Strong | Strong | Weak | Strong |
| D5 Fit of model to step | Strong | Weak | Strong | Partial |
| D6 Visible failure | Strong | Partial | Strong | Weak |

Rating scale: **Strong** meets the driver as built. **Partial** meets it only with extra effort or workarounds.
**Weak** does not meet it.

Why the other options lose:

- **Generalist agent.** One run mixes all reasoning, so a wrong code cannot be attributed to a step (D1). It must see
  everything, including precedents and statistics, so there is no blinded second opinion (D2, see
  [ADR-008](ADR-008-blinded-verifier.md)). Every prompt change touches every step (D3).
- **Rules only.** Fully deterministic, but it cannot read narratives, literature or scanned documents (D4). The
  pilot keeps a rule-based provider (`AGENT_PROVIDER=mock`) for offline demos and tests, not for production triage.
- **Autonomous group.** The path through the steps would differ from case to case, a shared conversation leaks
  context between roles (D2), and a partial result is hard to detect (D6). Orchestration is decided in
  [ADR-002](ADR-002-orchestration.md).

The repository records the chosen design and its evidence, but no comparative trial against a single generalist agent
or a rules-only system.

## Decision

Cohors uses one specialised agent per PMS step. The backend calls each agent with a step-specific context and an
allowlist of tools; agents never call each other. Computation that must be exact stays deterministic code: rates,
Poisson test and cumulative sum (CUSUM) statistics, the rule pack and the deadline calculation. Agents receive these
results as tool output. Every agent output is a proposal; the deterministic core ([ADR-002](ADR-002-orchestration.md),
[ADR-007](ADR-007-deadline-clock.md)) and the human gates ([ADR-003](ADR-003-human-in-the-loop.md)) decide.

| Agent | PMS step | Output | Default model and reasoning effort |
|---|---|---|---|
| `signal_intake` | Intake: classify source, extract fields, pseudonymise, detect duplicates, match device and lot | Extraction proposal | gpt-6.1-terra, low |
| `medical_assessment` | Medical assessment: harm, severity, IMDRF codes, causality, missing information | Medical proposal | gpt-6.2-astra, high |
| `medical_reconciliation` | Comparison of that assessment with up to three QA-approved precedents | Adjusted proposal with reasons | gpt-6.2-astra, high |
| `medical_verifier` | Blinded second assessment ([ADR-008](ADR-008-blinded-verifier.md)) | Dissent, if any | gpt-6.1-sol, high |
| `correlation` | Similar cases, same lot, literature, notices of other manufacturers | Links above the similarity threshold | gpt-6.1-sol, medium |
| `risk_criticality` | Rate against baseline, MDR category and deadline proposal | Category and deadline proposal | gpt-6.1-sol, high |
| `regulatory_reporting` | Draft of MIR, FSCA or trend report after the RA decision | Report draft | gpt-6.1-terra, medium |
| `regulatory_reporting_psur` | Draft PSUR sections | Section drafts | gpt-6.1-sol, high |
| `literature_screening` | Literature monitoring | Screening proposal | gpt-6.1-terra, low |
| `deadline_watch` | Deadline monitoring and escalation | Deterministic job; a model only words the messages | none for the calculation |

Defaults come from `backend/app/agents/profiles.py` and can be changed per agent by configuration
([ADR-010](ADR-010-model-selection-and-eval-gate.md)).

## Consequences

**Positive**

- Each run records agent, model, reasoning effort and prompt hash; a wrong proposal can be traced to its step.
- The tool allowlist per agent is enforced in code since 2026-11-23 and covered by tests with mock agents; it makes the
  verifier's blinding enforceable.
- One agent's model can be changed by configuration; a gate run on the gold set shows the effect on intake, the medical
  stages, correlation and risk, but a model change does not require one
  ([ADR-010](ADR-010-model-selection-and-eval-gate.md)).
- A failed agent is named; the case goes to the state `AI_FAILED` with a conservative provisional deadline instead of
  an empty review.

**Negative**

- More parts to maintain: ten agent definitions, nine model profiles, prompts, evaluation data and function schemas
  that must stay in step with the backend.
- Latency adds up along the chain. In evaluation round 2, backend latency per case was p50 351 s and p95 726 s
  (measured, two repeated runs over 43 signals on the pilot deployment of 2026-11-21). The chain exceeded the gateway
  timeout, so signal processing became asynchronous (2026-11-20).
- Token use is high: measured mean 58,182 tokens per case (same runs). Costs: see the
  [cost model](../pilot/installation/cost-model.md).
- The steps can disagree. Measured: the IMDRF codes of medical assessment and verifier differed in 33.7 % of cases
  (29/86, same runs). Each disagreement needs a human resolution ([ADR-003](ADR-003-human-in-the-loop.md)).
- Context does not flow by itself; the backend must pass shared facts explicitly, for example one statistics
  snapshot for the correlation and risk agents so that both report the same numbers.

## Evidence

| What it shows | Kind | Where | Date |
|---|---|---|---|
| Ten agent definitions with instructions and evaluation data | Document | `foundry/agents/`, `foundry/scripts/evals.py` | 2026-11-19 |
| Task, process step, model and reasoning effort, data sources and recipient per agent; the backend calls each agent on its own and checks its result; agents never talk to each other; numbers and deadlines come from code, not from a model | Design document | [Agent overview](../pilot/agents.md), sections 1.1 and 1.2 | 2026-11-23 |
| Fixed order of the steps, fail-safe on any failed agent | Code | `backend/app/services/pipeline.py` (`assess_case`, `activate_failsafe`) | 2026-11-19; fail-safe 2026-11-20 |
| Model and reasoning effort per agent, overridable by configuration | Test | `backend/tests/test_models_consensus.py::test_profiles_defaults_and_env_override` | 2026-11-20 |
| Tool allowlist per agent enforced for hosted and local calls | Test (mock agents) | `backend/tests/test_agent_isolation.py` (7 tests, e.g. `test_foundry_invoke_refuses_tool_outside_allowlist`) | 2026-11-23 |
| Failed AI analysis leads to `AI_FAILED`, re-run or manual assessment | Test | `backend/tests/test_review_features.py::test_failsafe_ai_failed_then_rerun_and_manual_assessment`; `backend/tests/test_device_conflict.py::test_udi_lot_conflict_is_fail_safe_without_device_assignment` | 2026-11-20; device conflict 2026-11-22 |
| Agreement on reportability (yes/no) with the expected result: 91.9 % (79/86, 95 % CI 83.9 to 96.7); no fail-safe activation | Measurement (measured) | [Test results](../evaluation/test-results.md#22-accuracy); evaluation round 2, two repeated runs over 43 signals, pilot deployment of 2026-11-21 | 2026-11-21 |
| Latency p50 351 s, p95 726 s; mean 58,182 tokens per case | Measurement (measured) | [Test results](../evaluation/test-results.md#212-latency); same runs | 2026-11-21 |

## Revisit when

- The evaluation gate shows that fewer, broader agents reach at least the same agreement on the gold set at lower
  latency or token use.
- Measured latency or token use per case rises well above the baseline of evaluation round 2 (2026-11-21; p95 726 s,
  mean 58,182 tokens).
- The code disagreement between the medical agents does not fall after prompt and catalogue fixes; then the split of
  the medical steps needs a fresh look.
- Guidance on AI components in medical device quality processes is published (for example an MDCG document or a
  harmonised standard) and sets requirements for decomposition or traceability.

## Sources

- Regulation (EU) 2017/745 on medical devices (MDR), consolidated version of 10 January 2025, Art. 15(3), 83 and 87.
  <https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110>. Retrieved 2026-11-23.
- MDCG 2023-3 rev.2, Questions and answers on vigilance terms and concepts as outlined in the MDR, January 2025.
  <https://health.ec.europa.eu/latest-updates/mdcg-2023-3-rev2-questions-and-answers-vigilance-terms-and-concepts-outlined-regulation-eu-2017745-2025-01-07_en>.
  Retrieved 2026-11-23.
- ISO 13485:2016, clauses 4.1.6, 4.2.5 and 7.3.9, cited by number with own paraphrase.

## Related

- [Decision index](README.md)
- [ADR-002: Orchestration](ADR-002-orchestration.md), [ADR-003: Human in the loop](ADR-003-human-in-the-loop.md),
  [ADR-008: Blinded verifier](ADR-008-blinded-verifier.md),
  [ADR-010: Model selection and evaluation gate](ADR-010-model-selection-and-eval-gate.md)
- [Agent orchestration](../pilot/architecture/agent-orchestration.md)
- [Test results](../evaluation/test-results.md)
- [Architecture concept of the PMS pilot](../history/architecture-concept-v0.9.md), §4
