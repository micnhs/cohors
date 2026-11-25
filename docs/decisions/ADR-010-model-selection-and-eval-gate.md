# ADR-010: Each agent has its own model profile; learned changes need four-eyes approval and a passed evaluation gate

## What this page answers

- Why does each agent run on its own model and reasoning effort, and how does each run record them?
- How does a pattern in reviewers' corrections become a rule or prompt change, and who releases it?
- What does the evaluation gate test, and which changes does it not cover?

**PMS link.** Process steps: every agent step of the vigilance path, from signal intake to report drafting, and the
learning loop that turns reviewers' corrections into rule or prompt changes. The manufacturer's quality management
system must address the post-market surveillance (PMS) system and the "processes for reporting of serious incidents
and field safety corrective actions in the context of vigilance" (MDR Art. 10(9), third subparagraph, points (i) and
(k)). The PMS plan covers "effective and appropriate methods and processes to assess the collected data" (Annex III,
Section 1(b)). ISO 13485 asks that software used in the quality management system is validated before first use and,
as appropriate, after changes, proportionate to the risk (§4.1.6, paraphrased). Changes are identified, reviewed,
verified or validated as appropriate, and approved before they are implemented (§7.3.9, paraphrased; the clause governs
design changes, and Cohors applies its pattern to its own AI components by analogy). A change that makes the proposals
laxer works against the duty to report serious incidents and, when in doubt, to report within the deadline anyway
(MDR Art. 87(1) and (7)). Accountable roles: quality assurance (QA) and the regulatory affairs (RA) reviewer approve
and release learned changes; the operator sets the model profiles. The agents only propose. See
[Post-market surveillance](../post-market-surveillance.md).

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-11-20 (model and reasoning-effort profile per agent, recorded per run) |
| Last amended | 2026-11-20 (chat-completions path for the medical model); 2026-11-21 (learning loop: change proposals, four-eyes approval, gold set, evaluation gate, shadow mode); 2026-11-23 (gate dry run behind the same isolation boundary as the pipeline); 2026-11-24 (follow-up decided by Michael Niehues: a candidate mode for the gate, an A/A series for its tolerance and four-eyes approval of twin cases, all open) |
| Priority | Should |
| Decision owner | Michael Niehues |

## Context

**Two ways the agents change.** The operator changes an agent's model or reasoning effort by configuration, or its
definition and system prompt, and provisions the agents again. The learning loop turns repeated corrections by
reviewers into proposals for a rule or a prompt hint. Both move the proposals that reviewers see. The rule set decides
reportability, category and deadline ([ADR-002](ADR-002-orchestration.md), [ADR-007](ADR-007-deadline-clock.md)), but it
relies on the medical assessment, the correlation and the risk opinion that the models deliver.

**What makes this hard in Cohors.**

1. *One model does not fit every step.* Intake extracts fields; the medical agent writes a reasoned assessment with nine
   required sections. In evaluation round 2, two repeated runs over 43 signals on one deployed backend revision (pilot
   deployment of 2026-11-21), an intake call took 4.8 s and a medical call 67.3 s at the median (measured, 2026-11-21).
   The three agents in the case chain that run on gpt-6.1-sol, the verifier, correlation and risk, used 44,581 of 58,182
   tokens per case on average, 76.6 % (measured, 2026-11-21). The model profiles have not changed since that revision.
2. *The platform behaves differently per model.* On 2026-11-20, gpt-6.2-astra returned empty output and rejected the
   reasoning-effort setting on the Responses API, and therefore in the agent service. On chat completions it accepted
   the effort, but without function tools. Microsoft Learn documents the same limit for chat completions:
   with function tools, these models fail at every effort value.
3. *Learning can drift.* A pattern in reviewers' corrections could teach the agents to be laxer than the rule set, or
   to copy how earlier cases were decided instead of assessing the case at hand. Past outcomes may reach the medical
   agents only through precedents that QA has released (decision E7, [ADR-003](ADR-003-human-in-the-loop.md); on
   anchoring, [ADR-008](ADR-008-blinded-verifier.md)).
4. *A system that keeps changing must stay validated.* Without a fixed reference set and a comparison, nobody can tell
   whether a change improved the proposals or degraded them, and the record would not show which version produced a
   proposal.

The decision took shape in five steps:

1. **2026-11-19.** An offline evaluation harness scores a running backend against evaluation datasets. It
   exits with an error below a minimum pass rate, 0.8 by default (configured).
2. **2026-11-20.** Three models replace the single general model gpt-4.1 and its smaller
   variant for a configured list of simple agents; gpt-4.1 has no reasoning-effort control. Each agent gets a profile of
   model and reasoning effort, overridable per agent by configuration. Every run now records deployment and reasoning
   effort beside model and prompt hash. The new blinded verifier runs on a different model than the medical agent
   ([ADR-008](ADR-008-blinded-verifier.md)).
3. **2026-11-20.** The medical model runs through chat completions without function tools. The backend
   computes the tool results beforehand and passes them in as grounding; the run records the invocation path.
4. **2026-11-21.** The learning loop: a pattern job drafts change proposals from corrections, QA or the RA
   reviewer approve them under four eyes, an evaluation gate compares candidate and production on a versioned gold
   set, and shadow mode compares them on recent cases. Only released proposals apply.
5. **2026-11-23.** The gate's dry run uses the same per-agent isolation boundary as the pipeline.

## Decision drivers

| ID | Driver | Origin |
|---|---|---|
| D1 | Each step gets the depth of reasoning it needs | MDR Annex III, Section 1(b); [Test results](../evaluation/test-results.md) |
| D2 | Every proposal can be traced to the model, reasoning effort, prompt and rule-set version that produced it | ISO 13485 §4.2.5; [ADR-004](ADR-004-ledger-architecture.md) |
| D3 | A change to a model, prompt or rule is validated and approved before it applies | ISO 13485 §4.1.6, §7.3.9 |
| D4 | No change makes reporting laxer or lets past outcomes anchor the assessment | MDR Art. 87(1), (7); decision E7 ([ADR-003](ADR-003-human-in-the-loop.md)); [ADR-008](ADR-008-blinded-verifier.md) |
| D5 | Platform support, cost and latency stay acceptable | Microsoft Learn, see Sources; [Cost model](../implementation/cost-model.md) |

## Considered options

The decision answers two questions: which model runs each agent, and how a change learned from reviews goes live.

**Model choice**

1. **One general model with a smaller variant for simple agents** (built until 2026-11-20)
2. **A model and reasoning-effort profile per agent**, defaults in code, overrides by configuration (chosen)
3. **A fine-tuned model per step**, trained on reviewed cases (not built; excluded in the
   [learning-loop design](../Lernkreislauf_Praezedenzfaelle.md) (German), §8)

| Driver | 1 One general model | 2 Profile per agent | 3 Fine-tuned per step |
|---|---|---|---|
| D1 Depth fits the step | Partial | Strong | Strong |
| D2 Traceable per run | Strong | Strong | Partial |
| D3 Validated before use | Partial | Partial | Weak |
| D4 No laxer reporting, no anchoring | Partial | Strong | Weak |
| D5 Platform, cost and latency | Strong | Partial | Weak |

**Release of learned changes**

4. **Four-eyes approval only**: a second person approves the change, without a test run
5. **Automatic adoption**: a pattern above a support threshold applies directly
6. **Four-eyes approval, evaluation gate and optional shadow mode before release** (chosen)

| Driver | 4 Four-eyes only | 5 Automatic adoption | 6 Four-eyes, gate, shadow |
|---|---|---|---|
| D2 Traceable per run | Strong | Partial | Strong |
| D3 Validated before use | Partial | Weak | Strong |
| D4 No laxer reporting, no anchoring | Partial | Weak | Strong |
| D5 Platform, cost and latency | Strong | Strong | Partial |

D1 concerns the model choice only.

Rating scale: **Strong** meets the driver as built. **Partial** meets it only with extra effort or workarounds.
**Weak** does not meet it.

Notes on the ratings:

- **Option 1** gave the simple agents the smaller variant, but no step could get deeper reasoning (D1 Partial). Each
  run recorded model and prompt hash; a model without reasoning effort needs nothing more (D2 Strong). One model
  family means fewer deployments and no per-model workarounds (D5 Strong), but also correlated errors: a second opinion
  on the same model repeats the first one ([ADR-008](ADR-008-blinded-verifier.md), D4 Partial).
- **Option 2** gives high effort to the medical stages, the verifier, risk and the PSUR conclusion, and low or
  medium effort to the other steps (D1 Strong). The verifier runs on a different model than the medical agent, the rule
  set decides, and the conservative resolution only tightens (D4 Strong). A model change by configuration needs no
  gate run; the offline harness or two manual gate runs are the workaround (D3 Partial). The medical model needs the
  chat-completions workaround, and gpt-6.1-sol carries most of the tokens (D5 Partial).
- **Option 3** would train the models on how earlier cases were decided. Past outcomes would then reach every
  assessment, not only through precedents that QA released (decision E7), and no guard could block them (D4 Weak).
  The learning-loop design excludes fine-tuning on purpose, because it would need its own validation and change-control
  procedure (D3 Weak). It would also need training runs and hosting per step (D5 Weak). In round 2 the evaluation
  report named the model as a main cause of none of the five error patterns (round 1: two of five); the main
  causes lay in the rule set, the prompt rules and the data or infrastructure (analysis, 2026-11-22).
- **Option 4** relies on the approver alone; validation happens only if someone runs the offline harness by hand
  (D3 Partial), and nothing stops a laxer change that looks plausible (D4 Partial).
- **Option 5** adopts what reviewers did most often, including laxer decisions, without validation or approval
  (D3, D4 Weak), and the record would show a change that nobody released (D2 Partial).
- **Option 6** validates the change against production on the gold set and lets two different people with QA or RA
  roles approve and release it (D3, D4 Strong, for learned rule and prompt changes; model changes are rated under
  option 2). Gate runs with the real models take minutes per case, for production and candidate (D5 Partial).

The agent overview gives these reasons: intake is extraction and needs no weighing, so it runs at low effort; the PSUR
conclusion summarises much data and needs more weighing; the verifier runs on a different model than the medical agent
and sees neither the first assessment nor precedents ([ADR-008](ADR-008-blinded-verifier.md)); the deadline arithmetic
must not depend on a model ([agent overview](../KI_Agenten_Aufgaben_Methoden_Datenbasis.md), sections 2.1, 2.4, 2.7
and 2.8, German). The medical stages use chat completions because gpt-6.2-astra rejects a reasoning effort on the
Responses API, and literature screening needs function tools (`backend/app/agents/profiles.py`). Why risk gets high
effort and correlation and regulatory reporting get medium is not recorded. Options 3, 4 and 5 were not built; their
ratings are expectations.

## Decision

Cohors sets a model and reasoning-effort profile per agent and records it with every run; changes that the learning
loop drafts apply only after four-eyes approval and a passed evaluation gate.

| Agent | Model | Reasoning effort | Invocation |
|---|---|---|---|
| Signal intake | gpt-6.1-terra | low | Agent service (Responses API) |
| Medical assessment | gpt-6.2-astra | high | Chat completions, no tools |
| Medical reconciliation (precedent stage) | gpt-6.2-astra | high | Chat completions, no tools |
| Blinded medical verifier | gpt-6.1-sol | high | Agent service |
| Correlation | gpt-6.1-sol | medium | Agent service |
| Risk and criticality | gpt-6.1-sol | high | Agent service |
| Regulatory reporting | gpt-6.1-terra | medium | Agent service |
| Regulatory reporting, PSUR conclusion | gpt-6.1-sol | high | Agent service |
| Literature screening | gpt-6.1-terra | low (Azure template: medium) | Agent service |

These are the code defaults (configured, `backend/app/agents/profiles.py`); the Azure template (`infra/main.bicep`)
keeps them, except where noted. The deadline watch calculates without a model ([ADR-007](ADR-007-deadline-clock.md)).

1. **Profiles in code, overrides by configuration.** Each agent's model and reasoning effort can be overridden by an
   environment variable per agent; an unknown effort value is rejected. A configured list of models, by default
   gpt-6.2-astra, runs through chat completions.
2. **Every run records its profile.** The agent run in the ledger carries the model returned by the platform, the
   deployment, the reasoning effort, the invocation path, the agent version used in the agent service, and a hash of
   the prompt file together with the released prompt hints. The risk agent's rule-set version includes a suffix for
   the released learned rules ([ADR-004](ADR-004-ledger-architecture.md)).
3. **The loop drafts, it never applies.** QA, the RA reviewer or an administrator runs a pattern job. It looks for
   corrections that reviewers marked as AI errors, with at least three cases per pattern by default (configured; the
   job accepts two to fifty), and skips patterns it has drafted before. If reviewers made the category or deadline
   stricter, it drafts a rule for the risk agent that may only tighten: the rule enters the conservative resolution as
   one more candidate, so the stricter category and the shorter deadline win. Every other pattern, and every pattern
   where the reviewers were laxer than the AI, becomes at most a prompt hint for the agent that owns the field, never
   a rule.
4. **Four eyes.** QA, the RA reviewer or an administrator starts the review, with a note, and may refine the draft
   then. Only QA or the RA reviewer approve, and never the person who ran the pattern job or started the review. As
   with precedents under decision E7, a proposal comes first and a second person approves; nothing applies
   automatically ([ADR-003](ADR-003-human-in-the-loop.md)).
5. **Gate before release.** The gate runs the agent chain from intake through the two medical stages, correlation and
   risk as a dry run on the gold set, once with the production overlay and once with the candidate. It runs behind the
   same isolation boundary as the pipeline and records only the gate run and a ledger event. The candidate fails on
   any of these:
   - lower accuracy of reportability, category or deadline;
   - more conservative or more lax errors;
   - a failed twin case: a case that closely resembles a precedent but needs a different result, so copying the
     precedent gives the wrong answer;
   - a higher anchoring rate: the share of precedent-stage runs that try to adopt a value from a precedent;
   - more agent errors.
6. **Shadow mode, optional.** During review or after approval, until release, QA, the RA reviewer or an administrator
   can compare candidate and production on recent cases from the last 90 days, field by field: category,
   reportability, deadline, report type, channel, serious public health threat (SPHT), severity and causality.
7. **A versioned gold set.** QA, the medical reviewer or the RA reviewer promote closed cases with a justification;
   QA writes twin cases, curates the expected values, confirms the pseudonymisation and approves. A promoted case
   needs an approver other than the person who promoted it. QA freezes versions with a change log and a content
   hash. The gate uses the seed set plus the latest frozen version.
8. **Release and retirement.** Only QA or the RA reviewer release, and only when the latest gate run for the proposal
   passed; the release stores that gate run. Retirement takes a released change out again. Every step, from draft to
   retirement, is a ledger event with its justification.

Why: profiles let each step get the reasoning depth it needs and keep the verifier's errors independent of the medical
agent's (D1, D4), while the record keeps every run traceable (D2). Learning goes through the same control as any other
change to a quality-relevant process: drafted, approved by a second person and validated against production before it
applies (D3, D4). The learning-loop design models this on the predetermined change control plan that the FDA describes
for AI-enabled device software: which changes are allowed, how they are validated and how their effect is watched are
fixed in advance. The price is a gap for model changes, gate runs that take minutes per case, and a small gold set.

```mermaid
flowchart LR
  PRF["Model profile per agent<br/>model and reasoning effort,<br/>code default or configuration"] -. "not gated" .-> AGT["Agents"]
  REV["Reviewer corrects a proposal<br/>with a reason"] --> JOB["Pattern job<br/>at least 3 cases by default"]
  JOB -- "reviewer stricter on<br/>category or deadline" --> RUL["Proposal: rule<br/>may only tighten"]
  JOB -- "other fields,<br/>or reviewer laxer" --> HNT["Proposal: prompt hint<br/>never a rule"]
  RUL --> RVW["Review started with a note<br/>QA, RA reviewer or administrator"]
  HNT --> RVW
  RVW --> APR{"Four-eyes approval<br/>QA or RA reviewer, not who<br/>ran the job or started the review"}
  RVW -. "optional,<br/>until release" .-> SHD["Shadow mode<br/>recent cases, fields compared"]
  APR --> GATE{"Evaluation gate<br/>candidate vs production,<br/>same isolation boundary"}
  GOLD[("Gold set<br/>versioned, with twin cases")] --> GATE
  GATE -- "FAILED" --> BLK["Release blocked"]
  GATE -- "PASSED" --> REL["Release<br/>QA or RA reviewer"]
  REL --> OVL["Overlay<br/>released rules and hints"]
  OVL --> AGT
  AGT -- "model, effort, prompt hash,<br/>rule-set version per run" --> LED[("Ledger<br/>ADR-004")]
  REL -- "every step with justification" --> LED
```

*Source: [adr-eval-gate.mmd](../diagrams/adr-eval-gate.mmd).*

## Consequences

### Positive

- Each step runs at the depth it needs: high effort where reasoning drives the reporting decision, lower effort for
  extraction and screening.
- Every proposal can be traced to the model, deployment, effort, invocation path and prompt of the run that produced
  it, and released rules are visible in the risk agent's rule-set version.
- No learned change applies by itself. A laxer pattern can never become a rule, and a rule can only tighten.
- A release needs two different people in QA or RA roles and a passed gate run. The gate blocks any loss of accuracy,
  more lax or conservative errors, a failed twin case and more anchoring.
- The gate runs behind the same isolation boundary as the pipeline, so a candidate sees no more than production would.
- 20 of 20 tests for profiles, the chat-completions path, the conservative resolution, the learning workflow, the gate,
  the gold set and the gate's isolation boundary passed in a local run with mock agents (measured, 2026-11-24).

### Negative

- **Model changes are not gated.** A change of model, reasoning effort, agent definition or system prompt goes live
  without a gate run. A gate run without a proposal compares production with itself and only checks the twin cases;
  the effect of a model change shows only in two runs, before and after, compared by hand.
  **Follow-up decided on 2026-11-24 (Michael Niehues):** a change of model, reasoning effort, agent definition or
  system prompt for an agent whose output feeds the decision on a signal or filters signals out (intake, the medical
  stages, the verifier, correlation, risk, literature screening) needs a passed gate run and release by two different
  people with QA or RA roles, as for a learned change. For the drafting agents (regulatory reporting, PSUR
  conclusion), a recorded before-and-after run and the same four-eyes release suffice: the PRRC releases every report
  under four eyes, and the gold set measures decisions, not text. Until the gate can run a candidate configuration
  and covers the verifier and literature screening, the before-and-after runs are done by hand and recorded; that gate
  mode is open.
- **The record can describe configuration rather than what ran.** Deployment, reasoning effort and prompt hash come
  from the backend's configuration and prompt files. In the agent service, the provisioned agent version runs, with
  the model and instructions it was provisioned with; it is recorded too, but the two diverge if the configuration
  changes without a new provisioning. For chat completions, a model change applies at once.
- **The gate run is not tied to the content it tested.** Release checks only that the latest gate run for the proposal
  passed. A run on the draft still counts after the reviewer refines the change at the start of the review, and a run
  on a subset of the gold set, which the learning-loop design suggests for real models, counts like a full run; the
  twin cases always run.
- **Zero tolerance meets non-deterministic models.** Any drop in accuracy fails the gate. Two runs of the same version
  already differ: in evaluation round 2, category, reportability and deadline were identical between the two runs in
  42 of 43 signals, 97.7 % (measured, 2026-11-21). The gate compares single runs, so an unchanged candidate can fail
  by chance.
  **Follow-up decided on 2026-11-24 (Michael Niehues):** zero tolerance stays for more lax errors, a failed twin case
  and a higher anchoring rate, the criteria that guard against a late or missed report. For accuracy and conservative
  errors, the gate will compare repeated runs or allow a measured margin; an A/A series (repeated runs of an unchanged
  candidate against production) decides between the two and sets the margin. That series is open.
- **Small gold set, no held-out split.** The seed has 21 entries, one of them a twin case (configured). Promotion
  checks the case's state and duplicates, not whether a pattern came from the case, so a rule can be tested on the
  same cases from which its pattern came. [ADR-008](ADR-008-blinded-verifier.md) shows how good a rule chosen and
  recomputed on the same data looks.
- **A twin case needs no second person.** The QA person who writes a twin case can approve it; the four-eyes check on
  gold entries applies only to promoted cases. Twin cases are the gate's main guard against anchoring.
  **Follow-up decided on 2026-11-24 (Michael Niehues):** twin cases will also need four-eyes approval; implemented
  after 2026-11-25, open. Until then the current exception applies.
- **Not every agent is in the gate.** The dry run leaves out the verifier, the reporting agents and literature
  screening. Learned changes target only intake, the medical agent and risk today, but a model change for the others
  cannot be checked even by hand.
- **Gate runs with real models are slow and not yet done.** In evaluation round 2, a case took 351 s from signal to
  case ready at the median including the queue, 176 to 179 s without it (measured, 2026-11-21); the gate runs its
  chain twice per entry. Mock-agent tests prove the workflow, not the model quality; a real-model gate run is open.
- **Shadow mode compares fields, not reasoning.** It shows different categories or deadlines, not different
  justifications or citations.
- **One backend replica learns of a release first.** The released overlay is held per backend process and reloaded at
  start-up and by the process that handles a release or retirement. The backend may run up to three replicas
  (configured); the others keep the previous overlay until they restart. No test covers this.
- **The medical model has no tools.** It cannot ask for more than the backend computed beforehand. Whether a
  tool-capable model does better is open; it needs the comparison run described in the
  [Foundry README](../../foundry/README.md) (German).
- **One model carries most of the cost.** In evaluation round 2, gpt-6.1-sol carried 76.6 % of the tokens per case
  (measured, 2026-11-21); a price or quota change hits three agents of the case chain at once. Costs:
  [cost model](../implementation/cost-model.md).
- **The gate is not a validation.** Cohors is a reference architecture without installation, operational and
  performance qualification. The gate is a building block of change control, not a replacement for it.

## Evidence

| What it shows | Kind | Where | Date |
|---|---|---|---|
| Offline evaluation harness with a minimum pass rate, 0.8 by default (configured) | Code | `foundry/scripts/evals.py` | 2026-11-19 |
| Model and reasoning-effort profile per agent, overrides by configuration, recorded per run | Code, test | `backend/app/agents/profiles.py`; `backend/tests/test_models_consensus.py::test_profiles_defaults_and_env_override` | 2026-11-20 |
| Model and reasoning effort per agent, with the reason given for each step | Design document | [Agent overview](../KI_Agenten_Aufgaben_Methoden_Datenbasis.md) (German), sections 1.2 and 2 | 2026-11-23 |
| Chat-completions path: the medical agent runs gpt-6.2-astra with high effort through chat completions, the verifier through the agent service; no statistics reach the medical messages; usage and invocation path are recorded; an empty model list switches back to the agent service | Code, test | `backend/app/agents/foundry.py`; `backend/tests/test_models_consensus.py::test_foundry_chat_completions_path_for_astra` | 2026-11-20 |
| Pattern job: the medical reviewer may not run it; a laxer pattern becomes a prompt hint; a second run drafts no duplicate; a review without a note is rejected; the person who started the review cannot approve; release before the gate is rejected; after a passed gate the release reaches the overlay; no shadow mode after release | Code, test | `backend/app/learning/`; `backend/tests/test_learning.py::test_pattern_job_proposal_workflow_gate_and_release` | 2026-11-21 |
| Gate fails on a regression; twin case passes with mock agents | Test | `backend/tests/test_learning.py::test_gate_fails_on_regression`, `::test_twin_case_passes_with_mock` | 2026-11-21 |
| Gold set: promote, curate, approve under four eyes, freeze a version with content hash, export | Test | `backend/tests/test_learning.py::test_gold_promote_curate_approve_version_export` | 2026-11-21 |
| Gold seed with 21 entries, one twin case (configured) | Configuration | `backend/app/seed_data/gold_seed.json` | 2026-11-21 |
| Gate dry run behind the same isolation boundary as the pipeline | Code, test (mock agents) | `backend/app/learning/evalgate.py`; `backend/tests/test_agent_isolation.py::test_eval_gate_dry_run_uses_the_same_boundary` | 2026-11-23 |
| 20 of 20 tests passed in a local run with mock agents (measured): all of `test_learning.py` and `test_models_consensus.py`, and the gate's isolation test | Test run | `backend/tests/test_learning.py`, `backend/tests/test_models_consensus.py`, `backend/tests/test_agent_isolation.py::test_eval_gate_dry_run_uses_the_same_boundary` | 2026-11-24 |
| Median run time per call: intake 4.8 s, medical 67.3 s, verifier 41.3 s, correlation 27.6 s, risk 37.6 s; 351 s per case through the backend including the queue, 176 to 179 s without it | Measurement (measured) | [Test results](../evaluation/test-results.md#212-latency); evaluation round 2, two repeated runs over 43 signals, pilot deployment of 2026-11-21 | 2026-11-21 |
| Tokens per case: mean 58,182; verifier 15,170, correlation 13,857, risk 15,554 | Measurement (measured) | [Test results](../evaluation/test-results.md#213-tokens-per-case); same runs | 2026-11-21 |
| Category, reportability and deadline identical between the two runs in 42 of 43 signals (97.7 %; 95 % CI 87.7 to 99.9 %) | Measurement (measured) | [Test results](../evaluation/test-results.md#26-run-to-run-consistency); same runs | 2026-11-21 |
| None of 14 precedent-stage runs tried to adopt a value from a precedent (0 of 14; 95 % CI 0 to 23.2 %) | Measurement (measured) | [Test results](../evaluation/test-results.md#214-precedents-learning-loop); same runs | 2026-11-21 |
| Root causes of five error patterns: the rule set was a main cause in four, prompt rules in two, data in two; the model in none, a contributing cause in four | Analysis | [Test results](../evaluation/test-results.md#215-cause-attribution); evaluation report of 2026-11-22, same runs | 2026-11-22 |
| Learning loop: pattern job, change-control workflow, gold set, gate rules, shadow mode and roles | Design document | [Learning-loop design](../Lernkreislauf_Praezedenzfaelle.md) (German), §5 to §7 | 2026-11-21 |
| Change control: every change to rule set, prompt or agent version needs validation; the loop follows the predetermined change control plan idea; a formal change-control document is still needed before production use; fine-tuning excluded because it would need its own validation and change control | Design document | [Learning-loop design](../Lernkreislauf_Praezedenzfaelle.md) (German), §8 | 2026-11-21 |
| Comparison run of the medical agent on a tool-capable model: procedure documented, result open | Procedure | [Foundry README](../../foundry/README.md) (German) | 2026-11-21 |

## Revisit when

- A model, reasoning effort or agent definition is to change; until a model change has a gate of its own, run the gate
  before and after and compare by hand.
- gpt-6.2-astra works with reasoning effort and function tools through the Responses API, as Microsoft Learn
  describes; the medical agent could then get its tools back.
- The comparison run of the medical agent on a tool-capable model has a result. Its example configuration moves the
  medical agent to the verifier's model; the verifier would then need another model
  ([ADR-008](ADR-008-blinded-verifier.md)).
- A gate run with the real models has been done, or its run time or cost blocks routine use.
- The gold set is large enough for a held-out split, or a released change fails in shadow mode or in review.
- A model version is retired or changes behaviour on the platform.
- The backend runs more than one replica in routine use, so a release must reach every replica.
- Cohors moves towards a validated system, or towards a regulated device function for which a predetermined change
  control plan would apply.
- A formal change-control document is written for production use, as the learning-loop design requires; it would also
  have to cover model changes.

## Sources

- Regulation (EU) 2017/745 on medical devices (MDR), consolidated version of 10 January 2025, Article 10(9), third
  subparagraph, points (i) and (k); Article 87(1) and (7); Annex III, Section 1(b).
  <https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110>. Retrieved 2026-11-23.
- Microsoft Learn: Azure OpenAI reasoning models: the reasoning-effort parameter; the Responses API as the only way to
  combine gpt-6.1-sol and gpt-6.2-astra with function tools; on chat completions these models fail with function
  tools. Page updated 2026-11-20. <https://learn.microsoft.com/azure/foundry/openai/how-to/reasoning>. Retrieved
  2026-11-24.
- U.S. Food and Drug Administration: Marketing Submission Recommendations for a Predetermined Change Control Plan for
  Artificial Intelligence-Enabled Device Software Functions, final guidance, issued December 2024, current version
  August 2025: a plan describes the planned modifications, the method to develop, validate and implement them, and an
  assessment of their impact. Cited as analogous good practice; Cohors is not a device.
  <https://www.fda.gov/regulatory-information/search-fda-guidance-documents/marketing-submission-recommendations-predetermined-change-control-plan-artificial-intelligence>.
  Retrieved 2026-11-24.
- ISO 13485:2016, clauses 4.1.6, 4.2.5 and 7.3.9, cited by number with own paraphrase.

## Related

- [ADR-001: Multi-agent design](ADR-001-multi-agent-design.md): the agents and their default models.
- [ADR-003: Human in the loop](ADR-003-human-in-the-loop.md): four-eyes approval and decision E7.
- [ADR-004: Ledger architecture](ADR-004-ledger-architecture.md): where runs, proposals and gate runs are recorded.
- [ADR-008: Blinded verifier](ADR-008-blinded-verifier.md): why the verifier runs on a different model.
- [Learning-loop design](../Lernkreislauf_Praezedenzfaelle.md) (German): proposals, gold set, gate and roles.
- [Decision index](README.md).
