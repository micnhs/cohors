# ADR-002: Deterministic orchestration in the backend

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

## What this page answers

- Who decides which step a post-market surveillance (PMS) case takes next: a model, a workflow engine or code?
- Why is the case lifecycle a state machine in the backend, and how are agent failures handled?
- What does this cost in operations, and how is it evidenced?

**PMS link.** Orchestration carries every case through its lifecycle: receipt and triage of a signal, AI assessment,
medical review, regulatory affairs (RA) review, report drafting, approval, submission to the authorities and
acknowledgement. Driving obligations: the PMS system is part of the quality management system (MDR Art. 83(1),
Art. 10(9)); software used in the quality system must be validated for its intended use (ISO 13485 §4.1.6); a serious
incident must be reported within the deadlines of MDR Art. 87(3) to (5), whatever happens to the AI. Accountable
roles: the medical reviewer, the RA reviewer and the person responsible for regulatory compliance (PRRC) at their
gates; the system for all other transitions.

| Field | Value |
|---|---|
| Status | Accepted |
| Phase | Pilot (as built); status in the pilot target and production: [phase register](phase-register.md) |
| Decided | not recorded |
| Implemented | 2026-11-19 (state machine and pipeline) |
| Last amended | 2026-11-20 (asynchronous processing; fail-safe state `AI_FAILED` and stale-work recovery) |
| Priority | Must |
| Decision owner | Project owner |

## Context

The AI steps of [ADR-001](ADR-001-multi-agent-design.md) produce proposals. Something must decide in which order they
run, what happens when one fails, when a human must act and what is recorded. In a regulated process this flow is
itself part of the validated system: an inspector or notified body must be able to see that every case took an
allowed path and that no case was lost.

The architecture concept fixes the lifecycle as a state machine and gives the reason: a reproducible flow that can be
validated in the spirit of GAMP 5 ([Architecture concept](../history/architecture-concept-v0.9.md), §4 and §4.1).
With hosted models, one case takes minutes, longer than the timeout of the application gateway, which forced
background processing.

## Decision drivers

| ID | Driver | Origin |
|---|---|---|
| D1 | The same case takes the same path; the flow can be specified, tested and validated | ISO 13485 §4.1.6; GAMP 5 (analogous good practice); architecture concept §4 |
| D2 | Every state change is recorded with actor, role, justification and before/after state, together with the change itself | ISO 13485 §4.2.5; [ADR-004](ADR-004-ledger-architecture.md) |
| D3 | Human gates are enforced in one place and cannot be bypassed by a model | MDR Art. 15(3)(d); [ADR-003](ADR-003-human-in-the-loop.md) |
| D4 | A failed step leads to a visible state with a protective deadline, never to an empty review or a lost case | MDR Art. 87(3) to (5) |
| D5 | Agent calls of several minutes do not block users or time out | Measured latency, see Evidence |
| D6 | The whole flow runs offline and in automated tests | ISO 13485 §4.1.6 (evidence of validation) |

## Considered options

1. **Deterministic state machine and step pipeline in the backend**; agents are called like functions (chosen)
2. **Language-model planner or group chat** that decides the next step
3. **Workflow engine** such as Azure Durable Functions or Logic Apps that orchestrates the steps
4. **Agent-platform orchestration**: the agent service runs the steps as a multi-agent workflow (for example connected
   agents or workflows in Microsoft Foundry)

| Driver | 1 Backend state machine | 2 Model planner | 3 Workflow engine | 4 Agent platform |
|---|---|---|---|---|
| D1 Same path, validatable | Strong | Weak | Strong | Partial |
| D2 Record written with the change | Strong | Weak | Partial | Partial |
| D3 Gates in one place | Strong | Weak | Partial | Partial |
| D4 Visible failure, protective deadline | Strong | Weak | Partial | Partial |
| D5 Long-running calls | Partial | Partial | Strong | Partial |
| D6 Offline and in tests | Strong | Weak | Partial | Weak |

Rating scale: **Strong** meets the driver as built. **Partial** meets it only with extra effort or workarounds.
**Weak** does not meet it.

Why the other options lose:

- **Model planner.** The path would depend on the model's output, so it can neither be specified nor validated
  (D1), and a model could route a case around a human gate (D3).
- **Workflow engine.** Durable timers and retries are its strength (D5). But the engine keeps its own history next to
  the ledger, so the record of a state change is no longer written together with the change (D2), and roles would be
  checked in two places (D3).
- **Agent platform.** Hand-offs between agents are partly model-driven, the workflow definition and its run history
  live outside the versioned code and the ledger (D1, D2), and tests need the cloud service (D6).

The repository records the GAMP 5 reasoning for option 1 but no trial of options 3 and 4. Their ratings are therefore
expectations.

## Decision

The backend owns the flow. `backend/app/services/workflow.py` defines 15 states, the allowed transitions and the human
gates; `transition()` rejects any other step, checks the role at a gate and writes the change to the ledger in the
same database transaction. `backend/app/services/pipeline.py` runs the agents in a fixed order: intake, medical
assessment, precedent reconciliation, blinded verifier, correlation, risk and criticality, the check for a serious
public health threat and the protective deadline. Only then does the case become reviewable.

If any step fails, or a document cannot be read, or the device assignment is contradictory, the case goes to
`AI_FAILED` with a conservative provisional deadline. A reviewer re-runs the analysis or takes the case over for
manual assessment. With hosted models the pipeline runs in the background; a recovery loop re-queues lost signals and
moves cases stuck in the AI phase to `AI_FAILED`. Scheduled work such as the deadline watch runs as separate jobs
([ADR-007](ADR-007-deadline-clock.md)).

```mermaid
stateDiagram-v2
  [*] --> RECEIVED
  RECEIVED --> TRIAGED: intake
  TRIAGED --> AI_ASSESSED: agents
  AI_ASSESSED --> MEDICAL_REVIEW
  RECEIVED --> AI_FAILED: failure
  TRIAGED --> AI_FAILED: failure
  AI_FAILED --> TRIAGED: re-run
  AI_FAILED --> MEDICAL_REVIEW: manual
  MEDICAL_REVIEW --> RA_REVIEW: medical gate
  RA_REVIEW --> CLOSED_NOT_REPORTABLE: RA gate
  RA_REVIEW --> REPORT_DRAFTED: RA gate
  REPORT_DRAFTED --> SUBMISSION_APPROVED: PRRC four-eyes
  SUBMISSION_APPROVED --> SUBMITTED
  SUBMITTED --> ACKNOWLEDGED
```

The diagram shows the main path only; deferral, information requests, failed submissions and follow-up reports are
in `workflow.py` and in the [human-in-the-loop record](ADR-003-human-in-the-loop.md).

*Source: [adr-case-lifecycle.mmd](../diagrams/adr-case-lifecycle.mmd).*

## Consequences

**Positive**

- Every case path is one of the transitions in `workflow.py`; anything else is rejected and nothing reaches a
  reviewer half-assessed.
- The ledger shows each state change with actor, role and justification, written together with the change.
- No case loses its protective deadline because the AI failed; the fail-safe tightens but never relaxes it.
- The same code runs offline with a deterministic rule-based provider, so the flow is covered by automated tests.

**Negative**

- The orchestration is custom code. A manufacturer has to validate it, and adding a step needs a code change and a
  release.
- No durable workflow engine: the background queue lives in memory. Lost work is found by polling every five
  minutes: a signal without a case is re-queued after 15 minutes, and a case stuck in the AI phase is moved to
  `AI_FAILED` after 30 minutes. In an earlier evaluation round, a deployment during a run left signals in processing
  and the recovery moved two cases to `AI_FAILED` (observed, evaluation report of 2026-11-22).
- Background pipelines are serialised per process by a lock. Under a burst of signals the waiting time dominates: in
  evaluation round 2, backend latency was p50 351 s and p95 726 s, with the p95 caused by the queue (measured, two
  repeated runs over 43 signals on the pilot deployment of 2026-11-21).
- There is no dedicated test for the stale-work recovery; it is covered only by the observation above.

## Evidence

| What it shows | Kind | Where | Date |
|---|---|---|---|
| 15 states, allowed transitions, human gates; each transition validated and written to the ledger | Code | `backend/app/services/workflow.py` | 2026-11-19 |
| Fixed step order; fail-safe on failure, unreadable document or device conflict | Code | `backend/app/services/pipeline.py` (`assess_case`, `activate_failsafe`) | 2026-11-19; fail-safe 2026-11-20 |
| The backend steers the sequence and calls each agent on its own; the agents never talk to each other; every step is committed on its own; the case assessment runs strictly in sequence | Design document | [Agent overview](../pilot/agents.md), section 1.1 | 2026-11-23 |
| Full path from signal to acknowledged report | Test | `backend/tests/test_e2e.py::test_end_to_end_serious_incident` | 2026-11-19 |
| Background processing of signals | Test | `backend/tests/test_e2e.py::test_async_signal_processing` | 2026-11-20 |
| Fail-safe, re-run and manual assessment | Test | `backend/tests/test_review_features.py::test_failsafe_ai_failed_then_rerun_and_manual_assessment` | 2026-11-20 |
| Recovery of lost background work | Code | `backend/app/api.py` (`recover_stale_work`), `backend/app/main.py` | 2026-11-20 |
| Same category, reportability and deadline in both runs for 42 of 43 signals (97.7 %, 95 % CI 87.7 to 99.9); no fail-safe activation | Measurement (measured) | [Test results](../evaluation/test-results.md#26-run-to-run-consistency); evaluation round 2, two repeated runs over 43 signals, pilot deployment of 2026-11-21 | 2026-11-21 |
| Backend latency p50 351 s, p95 726 s | Measurement (measured) | [Test results](../evaluation/test-results.md#212-latency); same runs | 2026-11-21 |

## Revisit when

- Throughput needs more than one pipeline at a time, for example several manufacturers or sites on one instance;
  then a durable queue or workflow engine behind the same state machine becomes necessary.
- A workflow engine or the agent platform can write each step to the ledger in the same transaction as the state
  change and enforce the role gates, so that D2 and D3 no longer favour custom code.
- The recovery loop fires outside deployments or restarts; that would point to a reliability problem in the
  background processing.

## Sources

- Regulation (EU) 2017/745 on medical devices (MDR), consolidated version of 10 January 2025, Art. 10(9), 15(3),
  83(1) and 87. <https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110>. Retrieved 2026-11-23.
- ISO 13485:2016, clauses 4.1.6 and 4.2.5, cited by number with own paraphrase.
- ISPE GAMP 5, A Risk-Based Approach to Compliant GxP Computerized Systems, Second Edition, 2022; cited as analogous
  good practice, not as a requirement for medical device manufacturers.

## Related

- [Decision index](README.md)
- [ADR-001: Agents per PMS step](ADR-001-multi-agent-design.md),
  [ADR-003: Human in the loop](ADR-003-human-in-the-loop.md), [ADR-004: Ledger](ADR-004-ledger-architecture.md),
  [ADR-007: Deadline clock](ADR-007-deadline-clock.md)
- [Agent orchestration](../pilot/architecture/agent-orchestration.md)
- [Architecture concept of the PMS pilot](../history/architecture-concept-v0.9.md), §4.1
