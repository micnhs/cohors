# ADR-008: A blinded verifier gives a second medical opinion, and a person resolves the dissent

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

## What this page answers

- Why does a second agent assess every case without seeing the first result, the precedents, the case history or any
  statistics?
- When does a difference between the two assessments count as dissent, and what does dissent change?
- Why does a person resolve the dissent, instead of the stricter opinion applying automatically?

**PMS link.** Process step: medical assessment in the vigilance path of post-market surveillance (PMS). The
assessment of harm, severity and causality decides whether a manufacturer incident report (MIR) is due and how soon.
Manufacturers report every serious incident involving their devices (MDR Art. 87(1)). A manufacturer who is uncertain
whether an incident is reportable reports nevertheless within the period (Art. 87(7)). MDCG 2023-3 Rev.2 adds two
rules of caution: an incident counts as serious if the manufacturer cannot exclude that it could have led to one of
the outcomes of a serious incident (question 1), and in case of doubt about the causal link the report is still
submitted (question 2, criterion C). ISO 13485 asks for documented complaint handling that includes deciding whether
to notify an authority (§8.2.2, paraphrased) and for documented procedures for notifying authorities (§8.2.3,
paraphrased). Accountable roles: the medical reviewer resolves the dissent; regulatory affairs (RA) confirms any
relaxation of a deadline; the person responsible for regulatory compliance (PRRC) ensures that the reporting
obligations are met (Art. 15(3)(d)). The agents only propose.
See [Post-market surveillance](../case-study/README.md).

| Field | Value |
|---|---|
| Status | Accepted |
| Phase | Pilot (as built); status in the pilot target and production: [phase register](phase-register.md) |
| Decided | not recorded |
| Implemented | 2026-11-20 (blinded medical verifier as its own agent with its own model; dissent recorded and sent to human review) |
| Last amended | 2026-11-23 (tool allowlist and blind context in backend, agent provider, evaluation gate and provisioning; directed dissent, protective deadline and human resolution; verifier agent definition updated) |
| Priority | Should |
| Decision owner | Project owner |

## Context

**Why a second opinion.** In vigilance, a lax error weighs more than a conservative one: judging a serious incident as
not serious, or a 10-day case as a 15-day case, can mean a missing or late report
([ADR-003](ADR-003-human-in-the-loop.md)). An agent states such an error with the same confidence as a correct result.
In evaluation round 2, two repeated runs over 43 signals on one deployed backend revision (pilot deployment of
2026-11-21), 4 of 86 cases got a lax reportability result, and these came from 2 signals that were judged laxly in both
runs (measured, 2026-11-21). Running the same agent again does not catch such an error. A second opinion helps only if
its errors are independent of the first. If it sees the first result, it tends to stay close to it, an effect known as
anchoring (Tversky and Kahneman, 1974).

**What makes this hard in Cohors.** The medical agent's first assessment is compared with up to three precedents
approved by quality assurance (QA), and it may change in that step ([ADR-001](ADR-001-multi-agent-design.md)). Other
agents use historical signals and statistics on purpose, because correlation and risk need them
([ADR-005](ADR-005-fabric-onelake-extension.md)). Exactly this information would anchor a second medical opinion. It
can reach an agent through its context, through tools that the backend executes, and through tools hosted by the
agent platform, which the backend cannot intercept (`backend/app/agents/kb_retrieval.py`).

The decision took shape in five steps:

1. **2026-11-20.** The verifier becomes its own agent with its own model profile. It gets the same input as
   the medical agent, never its result. Any difference is recorded as dissent and sent to human review.
2. **2026-11-21.** A difference only in codes of the International Medical Device Regulators
   Forum (IMDRF) or in severity wording becomes a code mismatch without escalation; this rule was part of the backend
   evaluated that day. After the evaluation runs, the verifier loses the knowledge bases, which also span historical
   signals, and the historical-signals index; its knowledge search is limited to regulatory and product knowledge.
3. **2026-11-22.** The evaluation report of the same day shows that undirected dissent hardly predicts
   errors, while its direction does (see Evidence). Isolation of the verifier is recorded as a requirement; its
   technical enforcement is still open.
4. **2026-11-23.** A tool allowlist per agent enforces the isolation in the backend, in the agent provider,
   in the evaluation gate and when the agent definitions are provisioned. The verifier loses the similar-signal search.
5. **2026-11-23.** Dissent gets a direction. A stricter verifier deadline runs as a protective deadline,
   and the medical reviewer resolves every dissent in a decision field with a justification. The API contract
   rejects a provisional verifier category.

**Measured versus implemented.** The evaluation figures on this page come from evaluation round 2: two repeated runs
over 43 signals on 2026-11-21, against one deployed backend revision (pilot deployment of 2026-11-21)
([test results, section 2.8](../evaluation/test-results.md#28-dissent-and-human-review-effort)). That revision
contained step 1 and the code-mismatch rule of step 2: undirected dissent, and a verifier that got the same input as
the medical agent but never its result. Its verifier definition (version 1.1.0) still listed the similar-signal search
and the historical-signals index among its tools, and the evaluation report records neither the definition versions
that were live during the runs nor the tools the verifier called. Everything after that, the limited knowledge search,
the allowlist, directed dissent, the protective deadline and the resolution by the medical reviewer, is implemented
and tested with mock agents only. Its effect with the deployed models is open; it needs a new evaluation run. As of
2026-11-27, in the cleanroom follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before any human decision, 29
of 88 case observations had semantic dissent (33.0 %), 13 of 88 carried the under-reporting-risk flag, 19 of 88 had a
pending dissent resolution and one provisional deadline was stricter than its proposal due to a stricter verifier
(measured, [test results, section 2.16](../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)); the limited
knowledge search, the allowlist and the resolution by the medical reviewer are not measured with deployed models.

## Decision drivers

| ID | Driver | Origin |
|---|---|---|
| D1 | A lax assessment is flagged before the reportability decision: a serious incident judged as not serious, or a deadline that is too long | MDR Art. 87(1), 87(7); MDCG 2023-3 Rev.2, questions 1 and 2; ISO 13485 §8.2.2, §8.2.3 |
| D2 | The second opinion errs independently: same case, but never the first result, precedents, case history or statistics | Anchoring; [API contract](../pilot/api-contract.md), §2; requirement recorded 2026-11-22 |
| D3 | A person decides which opinion counts; no model overrides another | MDR Art. 15(3)(d); [ADR-003](ADR-003-human-in-the-loop.md) |
| D4 | Review effort stays proportionate: the second opinion adds few cases that a person must work through | Measured dissent rate, see Evidence; [ADR-003](ADR-003-human-in-the-loop.md), driver D3 |
| D5 | Cost and latency per case stay acceptable | [Cost model](../pilot/installation/cost-model.md) |

## Considered options

1. **No second opinion**: the medical assessment, reconciled with precedents, goes straight to the medical reviewer
2. **Repeated runs of the same agent**: the medical agent assesses each case twice, and differences are flagged
3. **Critic that sees the first result**: a second agent reviews the medical assessment and comments on it
4. **Blinded verifier with undirected dissent**: its own agent and model assess the same input, and any difference in
   a decision field escalates (built 2026-11-20, replaced 2026-11-23)
5. **Blinded verifier whose stricter result applies**: on directed dissent, the stricter verifier category applies
   provisionally until a person decides (recommended by the evaluation report of 2026-11-22)
6. **Blinded verifier with directed dissent and human resolution**: the direction is computed per field, a stricter
   verifier deadline runs as a protective deadline, and the medical reviewer resolves the dissent with a justification
   (chosen)

| Driver | 1 None | 2 Repeat | 3 Critic | 4 Undirected | 5 Stricter applies | 6 Directed, person resolves |
|---|---|---|---|---|---|---|
| D1 Lax assessment flagged | Weak | Weak | Partial | Partial | Strong | Strong |
| D2 Independent errors | Weak | Weak | Weak | Strong | Strong | Strong |
| D3 A person decides | Strong | Strong | Strong | Strong | Partial | Strong |
| D4 Proportionate review effort | Strong | Strong | Partial | Weak | Partial | Partial |
| D5 Cost and latency | Strong | Partial | Partial | Partial | Partial | Partial |

Rating scale: **Strong** meets the driver as built. **Partial** meets it only with extra effort or workarounds.
**Weak** does not meet it.

Notes on the ratings:

- **Option 1** adds no review effort (D4 Strong) because nothing points the medical reviewer at a lax proposal
  (D1 Weak).
- **Option 2** repeats the errors of the first run: same model, prompt and context (D1, D2 Weak). In evaluation
  round 2, category, reportability and deadline agreed between the two runs for 42 of 43 signals, and both lax signals
  were lax in both runs (measured, 2026-11-21).
- **Option 3** sees the first result and is anchored on it (D2 Weak). It may catch an obvious error (D1 Partial), and
  its comments on every case need reading (D4 Partial).
- **Option 4** was built first, and evaluation round 2 measured it. Its dissent flagged all 4 lax cases, but among 30
  of 86 cases, all with severity HIGH, and without saying which opinion was stricter (D1 Partial). Category errors were
  about as frequent in cases with dissent (2 of 30) as in cases without (3 of 56) (measured, 2026-11-21), so the flags
  cost much effort for little selectivity (D4 Weak).
- **Options 4 to 6, D2 Strong:** the ratings assume the isolation boundary as built since 2026-11-23, which is tested
  with mock agents only. Option 4 as measured had a weaker boundary: the verifier got the same input, but its tools
  were not yet restricted (see Context).
- **Option 5** was recomputed on evaluation round 2. It would have changed 8 of 86 cases, raised the agreement on
  reportability from 91.9 % to 96.5 % and removed all 4 lax errors (estimated, 2026-11-22). But a model would change
  the category before a person decides (D3 Partial). The API contract rejects a provisional verifier category: the
  category stays that of the first assessment and the rules until a person decides, and there is no general rule that
  the second model wins (§2). The rule was also chosen on the same data on which it was recomputed.
- **Option 6, D1 Strong:** as built, the stricter verifier deadline protects the clock at once, and the case cannot be
  accepted until a person resolves the dissent. Both are implemented and tested with mock agents only. How often the
  medical reviewer then adopts the stricter opinion has not been measured and is open; it needs a new run. As of
  2026-11-27, in the cleanroom follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before any human decision,
  one provisional deadline was stricter than its proposal due to a stricter verifier and 19 of 88 case observations had
  a pending dissent resolution (measured,
  [test results, section 2.16](../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)); the resolutions are
  not measured with deployed models.
- **Option 6, D4 Partial:** every dissent in category, deadline or reportability needs a justified resolution,
  whatever its direction. How many cases that is under the current rules is open; it needs a new run. As of 2026-11-27,
  in the cleanroom follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before any human decision, 19 of 88
  case observations had a pending dissent resolution (measured,
  [test results, section 2.16](../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)).
- **D5:** every second opinion costs one more agent run per case. In evaluation round 2, the verifier used a mean of
  15,170 tokens per case with a median run time of 41.3 s; the first medical assessment used 8,182 tokens (measured,
  2026-11-21). Costs are in the [cost model](../pilot/installation/cost-model.md).

Options 2, 3 and 5 were not built as designs; their ratings are expectations, for option 5 recomputed from evaluation
round 2. Option 3 falls short of the independence the design asks for: the verifier is to be independent of the first
assessment and of earlier case decisions, and a critic that reads the first result is not. Severity and causality
errors lead directly to a missed or wrong report, so the second opinion is there to make the uncertainty visible and
to point the medical reviewer to the disputed cases ([agent overview](../pilot/agents.md),
section 2.4; [Foundry README](../../foundry/README.md)).

## Decision

Cohors runs a blinded medical verifier on every assessed case, compares its result field by field with the final
medical assessment, and leaves the resolution of any dissent in a decision field to the medical reviewer.

1. **Blinded by construction.** The verifier is its own agent with its own model profile. It gets the same input as
   the medical agent: narrative, source, device, extracted fields, jurisdiction and awareness date. It never gets the
   medical result, precedents, historical signals or statistics. A tool allowlist per agent enforces this at every
   layer. The backend passes only allowed tools and removes history, precedent and statistics keys from the verifier's
   context. The agent provider offers only allowed tools and does not execute any other tool call. The evaluation gate
   uses the same boundary ([ADR-010](ADR-010-model-selection-and-eval-gate.md)), and provisioning aborts if an agent
   definition declares a tool outside the allowlist. The verifier may look up the device, read the hazards from risk
   management and search regulatory and product knowledge
   ([agent overview](../pilot/agents.md), section 2.4).
2. **Compared after the precedents.** The verifier runs after the precedent reconciliation and is compared with the
   final medical assessment. If the first assessment had agreed with the verifier in a dissent field, that field is
   marked as driven by precedents, so the reviewer sees when precedents moved the result away from the independent
   opinion.
3. **Dissent versus code mismatch.** A difference in reportability tendency, category, deadline or causality is
   dissent: an audit event with severity HIGH that goes to human review. A difference only in IMDRF codes or severity
   wording is a code mismatch: an audit event with severity LOW, without escalation.
4. **Directed dissent.** The backend computes the direction per field (stricter, laxer or different) and overall
   (verifier stricter, verifier laxer, mixed or none). It flags an under-reporting risk when the verifier is stricter
   on reportability or deadline, or sees a stricter category that triggers action.
5. **Only the deadline is protected automatically.** A shorter verifier deadline runs as a protective deadline through
   the deadline guard ([ADR-007](ADR-007-deadline-clock.md)). The category stays that of the medical assessment and
   the rules until a person decides.
6. **A person resolves.** If the dissent touches category, deadline or reportability, the medical reviewer can accept
   the case only with one of three resolutions and a justification: adopt the verifier, keep the primary assessment,
   or enter an own assessment. Otherwise the request is rejected (HTTP 422). Keeping the primary assessment leaves the
   protective deadline open; relaxing it needs RA confirmation by a second person. A dissent only in causality stays a
   hint. Deferring the case or requesting information needs no resolution, and the deadline keeps running. A re-run
   creates a new dissent, and an earlier resolution no longer applies. Both assessments, their evidence, the
   contradiction per field and the resolution are recorded in the audit chain
   ([ADR-004](ADR-004-ledger-architecture.md)).
7. **A failed verifier does not block.** A verifier failure is recorded as a failed agent run; the primary assessment
   stands, and no fail-safe runs. The verifier is on by default and can be switched off by configuration.

Why: only a blinded second opinion can catch a lax error that the first agent makes consistently (D1, D2), and only a
person may decide which opinion counts (D3). The direction turns 30 undirected flags into a pointer at under-reporting:
in evaluation round 2, the verifier was stricter than the result in all 4 lax cases (measured). The deadline guard
keeps the clock safe while the person decides. The direction, the guard and the resolution are tested with mock
agents only. As of 2026-11-27, the direction and the guard were observed with deployed models in the cleanroom follow-up
(r10/r11) on a dated derivative of v1.0.0-capstone, before any human decision
([test results, section 2.16](../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)); the resolution is not
measured with deployed models. The price is one more agent run per case and a justified resolution whenever the two
opinions differ in a decision field.

```mermaid
flowchart LR
  IN["Case input<br/>narrative, device, awareness date"] --> S1["Medical agent, stage 1<br/>first assessment"]
  S1 --> S2["Precedent reconciliation<br/>stage 2, QA-approved precedents"]
  IN --> ISO{"Isolation boundary<br/>tool allowlist, blind context"}
  OUT[("History, precedents,<br/>statistics, literature")] -.-x ISO
  ISO --> VER["Blinded verifier<br/>own agent, own model"]
  KB[("Normative knowledge<br/>regulatory, product")] --> VER
  S2 --> CMP{"Field comparison<br/>direction per field"}
  VER --> CMP
  CMP -- "codes or wording only" --> CM["Code mismatch<br/>recorded, no escalation"]
  CMP -- "decision fields" --> DIS["Directed dissent<br/>under-reporting risk flag"]
  DIS -- "verifier stricter" --> GRD["Deadline guard<br/>protective deadline, ADR-007"]
  DIS --> MR{"Medical reviewer<br/>adopt, keep or own, justified"}
  MR -- "keep primary, relax" --> RA["RA confirms relaxation<br/>second person"]
  CM --> LED[("Audit chain<br/>ADR-004")]
  MR --> LED
```

*Source: [adr-blinded-verifier.mmd](../diagrams/adr-blinded-verifier.mmd).*

## Consequences

### Positive

- A lax assessment becomes visible with its direction. In evaluation round 2, still with undirected dissent, the
  verifier was stricter than the result in all 4 lax cases (measured, 2026-11-21); the direction is computed since
  2026-11-23 and tested with mock agents only. As of 2026-11-27, in the cleanroom follow-up (r10/r11) on a dated
  derivative of v1.0.0-capstone, before any human decision, 13 of 88 case observations carried the under-reporting-risk
  flag, and the proposals had 2 conservative and 0 lax discrepancies for category, reportability and deadline (measured,
  [test results, section 2.16](../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)).
- The deadline is protected from the moment of dissent, without letting a model change the category (implemented
  2026-11-23, tested with mock agents only). As of 2026-11-27, in the cleanroom follow-up (r10/r11) on a dated
  derivative of v1.0.0-capstone, before any human decision, one provisional deadline was stricter than its proposal due
  to a stricter verifier (measured,
  [test results, section 2.16](../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)).
- Deviations that come from precedents are visible as such.
- Every dissent, code mismatch and resolution is an audit event with both assessments, the models used and the
  justification.
- The isolation and the resolution rules are tested with mock agents, without a deployed model: 59 of 59 tests in
  the nine related test files passed in a local run, among them 7 isolation and 8 dissent-resolution tests
  (measured, 2026-11-24).

### Negative

- One more agent run per case: a mean of 15,170 tokens and a median of 41.3 s for the verifier, added after the
  precedent stage (measured, evaluation round 2, 2026-11-21).
- More work for the medical reviewer: every dissent in a decision field needs a justified resolution before the case
  can be accepted. In evaluation round 2, before the change to directed dissent, 30 of 86 cases had dissent (measured,
  2026-11-21). The share under the current rules is open; it needs a new run. As of 2026-11-27, in the cleanroom
  follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before any human decision, 29 of 88 case observations
  had semantic dissent (33.0 %) and 19 of 88 had a pending dissent resolution (measured,
  [test results, section 2.16](../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)); the resolutions
  themselves are not measured with deployed models.
- The estimated gains of option 5 (reportability 91.9 % to 96.5 %, no lax errors) are not realised automatically. They
  depend on the medical reviewer adopting the stricter opinion.
- The verifier is no safety net against over-reporting: it did not object to any of the 3 conservative errors in
  evaluation round 2.
- The verifier can be wrong as well. How often a stricter verifier is wrong has not been calibrated against expert
  judgement; this is open and needs the expert review of the expected results.
- Keeping the primary assessment against a stricter verifier deadline leaves a protective deadline that only RA can
  relax, which adds confirmations for RA.
- A failed or disabled verifier leaves the case without a second opinion. The case goes on, and only the audit chain
  shows it; there is no alert.
- The hosted agent definitions follow the allowlist only after they are provisioned again at the next deployment
  (PENDING). Until then, the backend refuses any tool call outside the allowlist from an older definition.

## Evidence

| What it shows | Kind | Where | Date |
|---|---|---|---|
| Blinded verifier as its own agent with its own model profile; dissent recorded and sent to human review | Code | `backend/app/agents/profiles.py`, `backend/app/agents/consensus.py`, `foundry/agents/medical_verifier.yaml` | 2026-11-20 |
| Dissent recorded and exposed; no dissent when the agents agree or the verifier is switched off | Test | `backend/tests/test_models_consensus.py::test_s12_dissent_is_recorded_and_exposed`, `::test_no_dissent_when_agents_agree_or_verifier_disabled` | 2026-11-20 |
| A difference only in IMDRF codes is a code mismatch, not dissent | Code, test | `backend/app/agents/consensus.py`; `backend/tests/test_eval_fixes.py::test_imdrf_only_difference_is_code_mismatch_not_dissent` | 2026-11-21 |
| Verifier definition without the knowledge bases and the historical-signals index; knowledge search limited to regulatory and product knowledge; committed after the evaluation runs of the day | Agent definition | `foundry/agents/medical_verifier.yaml` | 2026-11-21 |
| Allowlist per agent; the verifier gets no history or statistics; context and tools isolated in the backend and the provider; the evaluation gate uses the same boundary; provisioning rejects a violating definition | Code, test (mock agents) | `backend/app/agents/tools.py`; `backend/tests/test_agent_isolation.py` (7 tests) | 2026-11-23 |
| The verifier runs after the precedent stage but blind, without the results of stages 1 and 2, precedents, similar signals, statistics and Fabric context, and on a different model than the medical agent; the isolation is enforced in code and takes effect live only once the agents are provisioned again | Design document | [Agent overview](../pilot/agents.md), sections 1.1, 1.2 and 2.4 | 2026-11-23 |
| Direction per field and overall; resolution rules; invalid resolutions rejected; keeping the primary assessment leaves the protective deadline for RA; a re-run resets the resolution | Code, test (mock agents) | `backend/app/services/dissent.py`; `backend/tests/test_dissent_resolution.py` (8 tests) | 2026-11-23 |
| 59 of 59 tests in the nine related test files passed in a local run with mock agents (measured): isolation, dissent resolution, consensus, evaluation fixes, knowledge search, similarity threshold, historical index, agent definitions, learning loop | Test run | `backend/tests/`: `test_agent_isolation.py`, `test_dissent_resolution.py`, `test_models_consensus.py`, `test_eval_fixes.py`, `test_foundry_iq.py`, `test_correlation_threshold.py`, `test_historical_index.py`, `test_foundry_defs.py`, `test_learning.py` | 2026-11-24 |
| Verifier definition in the evaluated backend revision: version 1.1.0, with the similar-signal search and the historical-signals index among its tools; the definition versions live during the runs and the verifier's tool calls were not recorded | Agent definition | `foundry/agents/medical_verifier.yaml` as of the pilot deployment of 2026-11-21; [Test results](../evaluation/test-results.md#28-dissent-and-human-review-effort) | 2026-11-21 |
| Undirected dissent in 30 of 86 cases (34.9 %), all with severity HIGH; fields: category 16, causality 15, reportability 14, deadline 9; category errors in 2 of 30 cases with dissent against 3 of 56 without | Measurement (measured) | [Test results](../evaluation/test-results.md#28-dissent-and-human-review-effort); evaluation round 2, two repeated runs over 43 signals, pilot deployment of 2026-11-21 | 2026-11-21 |
| The verifier was stricter than the result in all 4 lax reportability cases and did not object to the 3 conservative errors | Measurement (measured) | [Test results](../evaluation/test-results.md#28-dissent-and-human-review-effort); same runs | 2026-11-21 |
| With the stricter verifier category applied on directed dissent: 8 of 86 cases changed; reportability 91.9 % to 96.5 % (83 of 86, 95 % confidence interval 90.1 to 99.3); lax errors 4 to 0; confirmation by a new run is open | Measurement (estimated) | [Test results](../evaluation/test-results.md#25-what-if-stricter-verifier-category-on-directed-dissent-estimated); evaluation report, recomputed on evaluation round 2 | 2026-11-22 |
| Verifier median run time 41.3 s; mean 15,170 tokens per case | Measurement (measured) | [Test results](../evaluation/test-results.md); evaluation round 2, same runs | 2026-11-21 |
| Directed dissent, protective deadline and human resolution; provisional verifier category rejected; no general rule that the second model wins | Decision record | [API contract](../pilot/api-contract.md), §2 | 2026-11-23 |

## Revisit when

- A new evaluation run measures directed dissent: how many cases need a resolution, and how often the medical reviewer
  adopts the stricter opinion.
- Experts calibrate how often a stricter verifier is wrong. If it is rarely wrong, a provisional verifier category
  (option 5) is worth a new decision.
- Resolving dissent becomes a bottleneck for the medical reviewer within the reporting periods.
- The verifier and the medical agent are moved to the same model, or a model change reduces the independence of their
  errors ([ADR-010](ADR-010-model-selection-and-eval-gate.md)).
- Normative knowledge bases without historical signals become available to hosted agents
  ([agent overview](../pilot/agents.md), section 3.4).
- A verifier failure goes unnoticed in practice; then failures need an alert.

## Sources

- Regulation (EU) 2017/745 on medical devices (MDR), consolidated version of 10 January 2025, Art. 2(65), 15(3)(d),
  87(1) and 87(7). <https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110>. Retrieved
  2026-11-23.
- MDCG 2023-3 Rev.2, Questions and Answers on vigilance terms and concepts as outlined in the Regulation (EU) 2017/745
  and Regulation (EU) 2017/746, January 2025, questions 1 and 2.
  <https://health.ec.europa.eu/document/download/af1433fd-ed64-4c53-abc7-612a7f16f976_en?filename=mdcg_2023-3_en.pdf>.
  Retrieved 2026-11-23.
- Tversky, A. and Kahneman, D.: Judgment under Uncertainty: Heuristics and Biases. Science 185 (4157), 1124 to 1131,
  27 September 1974. <https://doi.org/10.1126/science.185.4157.1124>. Retrieved 2026-11-24.
- ISO 13485:2016, clauses 8.2.2 and 8.2.3, cited by number with own paraphrase.

## Related

- [ADR-001: Multi-agent design](ADR-001-multi-agent-design.md): the medical agent and the precedent stage.
- [ADR-003: Human in the loop](ADR-003-human-in-the-loop.md): who resolves the dissent and who confirms a relaxation.
- [ADR-004: Ledger architecture](ADR-004-ledger-architecture.md): where dissent and resolution are recorded.
- [ADR-007: Deadline clock](ADR-007-deadline-clock.md): the protective deadline.
- [ADR-010: Model selection and evaluation gate](ADR-010-model-selection-and-eval-gate.md): the verifier's model and
  the shared isolation boundary.
- [API contract](../pilot/api-contract.md): §2 on directed dissent and the verifier's independence.
- [Decision index](README.md).
