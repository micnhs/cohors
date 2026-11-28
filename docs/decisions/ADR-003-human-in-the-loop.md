# ADR-003: Mandatory human gates with four-eyes approval

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

## What this page answers

- Which post-market surveillance (PMS) decisions stay with people, and in which role?
- Why does every case pass a human gate, instead of only uncertain, sampled or disputed cases?
- How does the AI's own disagreement help the reviewer, and what does the design cost?

**PMS link.** The gates sit at every decision with regulatory effect in vigilance: the medical assessment of a
signal, the decision whether it is a serious incident and reportable, the deadline, the content and approval of the
manufacturer incident report (MIR), its submission, closing a case as not reportable, and every change to what the AI
learns from. Driving obligations: the manufacturer reports serious incidents and field safety corrective actions
(FSCA) within the deadlines of MDR Art. 87; the person responsible for regulatory compliance (PRRC) ensures that the
reporting obligations of Art. 87 to 91 are fulfilled (Art. 15(3)(d)). Accountable roles: medical reviewer, regulatory
affairs (RA) reviewer, PRRC and quality assurance (QA).

| Field | Value |
|---|---|
| Status | Accepted |
| Phase | Pilot (as built); status in the pilot target and production: [phase register](phase-register.md) |
| Decided | not recorded |
| Implemented | 2026-11-19 (human gates in the state machine and PRRC approval) |
| Last amended | 2026-11-23 (second person for "not reportable" and for relaxing a deadline; explicit resolution of AI dissent; decision E7) |
| Priority | Must |
| Decision owner | Project owner |

## Context

The agents propose ([ADR-001](ADR-001-multi-agent-design.md)); the state machine enforces who may take which step
([ADR-002](ADR-002-orchestration.md)). The open question was how many cases a person must see. Every option trades
review effort against the risk of under-reporting.

In vigilance, the two error directions are not equal. A conservative error, such as reporting an event that did not
need a report, costs work. A lax error, such as judging a serious incident as not reportable or assigning a longer
deadline, can mean a missing or late report under Art. 87. The architecture concept therefore made human gates
mandatory for reportability, causality, benefit-risk, corrective and preventive actions (CAPA) and FSCA, conclusions
of the periodic safety update report (PSUR), submission, closing as not reportable and master-data changes, with
four-eyes approval for FSCA, PSUR and submission ([Architecture concept](../history/architecture-concept-v0.9.md),
requirement A8).

## Decision drivers

| ID | Driver | Origin |
|---|---|---|
| D1 | The manufacturer decides reportability and deadline; the PRRC ensures the reporting obligations are met | MDR Art. 87(1), Art. 15(3)(d); ISO 13485 §8.2.3 |
| D2 | A confident but lax AI proposal must not lead to a missing or late report | MDR Art. 87(3) to (5); measured lax errors, see Evidence |
| D3 | Review effort fits the deadlines; asking for missing information never pauses them | MDR Art. 87(6), (7) |
| D4 | Decisions that end or weaken protection, and report approval, need a second person | ISO 13485 §5.5.1 (independence of those who verify); concept requirement A8 |
| D5 | Every human decision is attributable and justified, and recorded with the AI proposal it accepts or overrides | ISO 13485 §4.2.5; [ADR-004](ADR-004-ledger-architecture.md) |
| D6 | The AI learns only from human decisions, and changes to its rules and examples are controlled | ISO 13485 §4.1.6 (revalidation after changes) |

## Considered options

1. **A human gate on every case** for every decision with regulatory effect; roles enforced by the state machine;
   four-eyes approval where protection ends or weakens and for report approval (chosen)
2. **Automatic decision above a confidence threshold**; people see only low-confidence cases
3. **Automatic decision with sampling**: QA reviews a random share of the cases
4. **People only on dissent**: a person reviews a case only if the medical agent and the blinded verifier disagree
   ([ADR-008](ADR-008-blinded-verifier.md))

| Driver | 1 Gate on every case | 2 Confidence threshold | 3 Sampling | 4 Only on dissent |
|---|---|---|---|---|
| D1 Manufacturer decides | Strong | Weak | Weak | Partial |
| D2 Confident lax errors caught | Strong | Weak | Weak | Partial |
| D3 Effort fits deadlines | Partial | Strong | Strong | Strong |
| D4 Second person | Strong | Weak | Weak | Weak |
| D5 Attributable decisions | Strong | Partial | Partial | Partial |
| D6 Learning from human decisions | Strong | Weak | Weak | Partial |

Rating scale: **Strong** meets the driver as built. **Partial** meets it only with extra effort or workarounds.
**Weak** does not meet it.

Why the other options lose:

- **Confidence threshold.** The medical agents state a confidence value, but the repository contains no measurement
  of whether it separates right from wrong proposals. Without that calibration, a threshold decides on an untested
  number (D2). Automatically decided cases would also feed the learning loop with the AI's own output (D6).
- **Sampling.** By design most cases are decided without a person. A lax error in a case outside the sample is found
  late or never, while the deadline of 2, 10 or 15 days runs (D2). Sampling suits a QA check of the reviewers, not the
  reporting gate itself.
- **Only on dissent.** Evaluation round 2 tested this signal: two repeated runs over 43 signals on 2026-11-21, against
  one deployed backend revision (pilot deployment of 2026-11-21), which still had undirected dissent. Undirected dissent
  hardly predicts errors: category errors occurred in 2 of 30 cases with dissent (6.7 %) and in 3 of 56 cases without
  (5.4 %), so a dissent-only gate would have missed 3 of 5 category errors (measured). The direction of the dissent is
  different: in all 4 lax reportability errors the verifier was stricter than the result (measured). The decision
  therefore uses the direction as a warning and protection signal inside option 1, not as a replacement for the gate.

## Decision

All AI output is a proposal. Every case stops in medical review; the AI never closes, reports or submits a case.

| Decision | Who | Second person |
|---|---|---|
| Medical assessment: forward, defer, request information | Medical reviewer | – |
| Manual assessment after an AI failure | Medical reviewer | – |
| Reportable or not, report type, deadline | RA reviewer or PRRC | "Not reportable" must be decided by a person other than the medical reviewer |
| Relaxing a running deadline | RA reviewer or PRRC | A person other than the proposer and the medical reviewer; without confirmation the stricter deadline stays |
| MIR approval | PRRC only | Not the author and not the last editor |
| Submission, re-submission, follow-up report | RA reviewer or PRRC | – |
| Precedents, gold cases, rule and prompt changes | QA; rule and prompt changes QA or RA reviewer | Not the proposer (twin cases that QA writes are exempt until the follow-up decided on 2026-11-24 is implemented, open); for rule and prompt changes also not the person who started the review, and release only after a passed evaluation gate ([ADR-010](ADR-010-model-selection-and-eval-gate.md)) |

Further rules:

- **Incomplete reports.** An incomplete MIR may be approved as a timely initial report (Art. 87(6)), but only with an
  explicit acknowledgement and a justification. Missing fields stay empty and are listed, never invented.
- **Missing information.** "Not reportable" is blocked while the awareness date is being clarified or the outcome is in
  doubt. A request for information is recorded, and the deadline keeps running ([ADR-007](ADR-007-deadline-clock.md)).
- **AI dissent.** If the blinded verifier disagrees, the medical reviewer must resolve the dissent explicitly: adopt the
  verifier, keep the first assessment or enter an own assessment, each with a justification. If the stricter verifier
  implies a reportable category, a protective deadline opens at once. Keeping the laxer first assessment leaves that
  deadline open until a second person in RA confirms the relaxation. This rule was implemented on 2026-11-23
  and is tested with mock agents only. Its effect with the deployed models is open; it needs a new
  evaluation run ([ADR-008](ADR-008-blinded-verifier.md)). As of 2026-11-27, in the cleanroom follow-up (r10/r11) on a
  dated derivative of v1.0.0-capstone, before any human decision, one provisional deadline was stricter than its
  proposal due to a stricter verifier and 19 of 88 case observations had a pending dissent resolution (measured,
  [test results, section 2.16](../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)); the resolution and
  the confirmation of a relaxation by RA are not measured with deployed models.
- **SPHT raised by agents alone.** A serious public health threat (SPHT) that only agents see does not set the
  category. It is a proposal that the medical reviewer confirms or rejects, with a 2-day protective deadline until
  then ([ADR-007](ADR-007-deadline-clock.md)). Implemented on 2026-11-23 and tested with mock agents only. As of
  2026-11-27, in the cleanroom follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before any human decision,
  15 of 88 case observations required an SPHT review, and 15 provisional deadlines were stricter than their proposals
  due to an agent-only SPHT proposal (measured,
  [test results, section 2.16](../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)); the confirmation or
  rejection by the medical reviewer is not measured with deployed models.
- **Record.** Each human decision is written to the ledger with actor, role, justification, the AI proposal and
  whether it was overridden. Corrections feed the learning loop with reason codes.

How precedent candidates become precedents was decided on 23.11.2026 (decision E7, quoted from the
[API contract](../pilot/api-contract.md), §10):

> "only by QA in the existing path (proposal after case closure, approval under the four-eyes principle); PC4 only
> after the expert decision on the loss-of-therapy threshold (Eval2 P2 item 5, still open)"

In other words: only QA, in the existing path, releases precedents: a proposal after the case is closed, approval
under the four-eyes principle. The fourth sample candidate waits for the open expert decision on the
loss-of-therapy threshold. A candidate therefore never becomes a precedent automatically.

Two neighbouring rules in the same table are interim rules, marked provisional until a domain decision: RA may confirm
a relaxation after a medical downgrade under four-eyes approval (E1), and only "not reportable", not "not aware", ends
the deadline protection (E3).

```mermaid
flowchart LR
  AI["AI proposal"] --> MED{"Medical reviewer"}
  FAIL["AI failed"] -->|manual assessment| MED
  MED -->|defer| DEF["Deferred, trend watch"]
  MED -->|request information| INFO["Information requested,<br/>deadline keeps running"]
  MED -->|forward| RA{"RA reviewer or PRRC"}
  REL["Relaxing a running deadline"] -.->|second person confirms| RA
  RA -->|"not reportable,<br/>second person"| CNR["Closed not reportable"]
  RA -->|reportable| DRAFT["Report drafted"]
  DRAFT --> PRRC{"PRRC approval,<br/>not author or last editor"}
  PRRC --> SUB["Submitted"]
  QA{"QA, second person"} --> LEARN["Precedent, gold case<br/>or rule change released"]
```

*Source: [adr-human-gates.mmd](../diagrams/adr-human-gates.mmd).*

## Consequences

**Positive**

- No reportability decision, closure or submission happens without an identified person in the right role. In
  evaluation round 2, all 86 cases stopped in medical review, including the four lax proposals (measured, 2026-11-21).
- Decisions that end or weaken protection always involve two people; the record shows both.
- The learning loop contains only human decisions released by QA, never the AI's own output.

**Negative**

- Every case costs review time, also clearly non-reportable ones. The benefit must come from faster human decisions,
  not from fewer of them. The effect on reviewer time has not been measured; it is open.
- Automation bias remains: a reviewer can accept a well-written proposal without checking it. Mandatory justifications,
  visible differences and the dissent resolution counter this. In the backend of evaluation round 2 (pilot deployment of
  2026-11-21), dissent was recorded and sent to review, but nothing forced a resolution and no protective deadline
  opened. The dissent resolution and the protective deadline added on 2026-11-23 are tested with mock agents only;
  whether they remove the lax errors is open until a new run. Recomputing round 2 with the stricter verifier category
  gives 0 lax errors and 96.5 % correct reportability instead of 91.9 % (estimated, evaluation report of 2026-11-22). As
  of 2026-11-27, in the cleanroom follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before any human
  decision, the four historical lax observations (UT1-05 and UT2-04 in both runs) had correct reportable proposals, the
  proposals had 2 conservative and 0 lax discrepancies for category, reportability and deadline, and the captured active
  deadlines had 21 conservative discrepancies in the day component and none lax (measured,
  [test results, section 2.16](../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)); this comparison is
  not an A/B test and does not isolate the effect of a prompt or safeguard, and the dissent resolution is not measured
  with deployed models.
- Four-eyes approval needs at least two qualified people in each decision chain. A micro or small enterprise, which
  may have its PRRC available externally (MDR Art. 15(2)), must make sure that person can approve within 2 days.
- Not every AI output reaches a person: literature hits that the screening agent classifies as irrelevant with a
  confidence of at least 0.5 are filtered automatically, but kept and logged. Below the threshold, hits go to manual
  screening.
- The gate table in `workflow.py` also lists the RA reviewer for report approval, while the approval service accepts
  only the PRRC. The stricter service rule applies, but the two places should say the same.

## Evidence

| What it shows | Kind | Where | Date |
|---|---|---|---|
| Human gates with their roles; the AI cannot pass them | Code | `backend/app/services/workflow.py` (`HUMAN_GATES`) | 2026-11-19 |
| Every case ends in medical review; RA decides on reportability; the PRRC releases reports under four eyes, and only then does a report go to the gateway | Design document | [Agent overview](../pilot/agents.md), section 1.1 | 2026-11-23 |
| Approval only by the PRRC, not by the author or last editor; incomplete report only with acknowledgement | Code | `backend/app/services/submissions.py` (`approve_report`) | 2026-11-19; acknowledgement 2026-11-23 |
| "Not reportable" and deadline relaxation need a second person | Code | `backend/app/services/reviews.py` | 2026-11-23 |
| Report author cannot approve their own report | Test | `backend/tests/test_samples.py::test_four_eyes_prrc_author_cannot_self_approve` | 2026-11-19 |
| Relaxation waits for RA confirmation; "not reportable" needs a second person | Test | `backend/tests/test_deadline_guard.py::test_medical_relaxation_waits_for_ra_confirmation`, `::test_relaxation_and_not_reportable_need_a_second_person` | 2026-11-23 |
| Incomplete report keeps the four-eyes approval | Test | `backend/tests/test_follow_up.py::test_incomplete_mir_keeps_four_eyes_first` | 2026-11-23 |
| Directed dissent opens a protective deadline; dissent must be resolved explicitly | Test (mock agents) | `backend/tests/test_dissent_resolution.py` (8 tests) | 2026-11-23 |
| An SPHT raised by agents alone is a proposal with a 2-day protective deadline until the medical reviewer decides | Test (mock agents) | `backend/tests/test_spht_check.py` | 2026-11-23 |
| Precedents need QA approval by a second person | Test | `backend/tests/test_learning.py::test_precedent_four_eyes_and_two_stage_reconciliation` | 2026-11-21 |
| The user interface blocks self-approval | Test | `frontend/src/test/reviewFlows.test.tsx` | 2026-11-19 |
| 4 lax reportability errors in 86 cases; the verifier was stricter in all 4; undirected dissent 2 of 30 against 3 of 56 | Measurement (measured) | [Test results](../evaluation/test-results.md#28-dissent-and-human-review-effort); evaluation round 2, two repeated runs over 43 signals, pilot deployment of 2026-11-21 | 2026-11-21 |
| Decision E7 and the provisional rules E1 to E8 | Decision record | [API contract](../pilot/api-contract.md), §10 | 2026-11-23 |

## Revisit when

- A calibration on expert-reviewed cases shows that a confidence value or the direction of the dissent reliably
  separates correct from lax proposals. Only then is partial automation of clearly non-reportable cases worth a new
  decision, and only with sampling.
- Reviewer time, not AI time, causes escalations of the deadline watch ([ADR-007](ADR-007-deadline-clock.md)).
- Guidance on the use of AI in vigilance, or the role model of a manufacturer (for example an external PRRC), changes
  who must decide.
- The open expert decisions behind E1 to E4, E6 and E8 are taken.

## Sources

- Regulation (EU) 2017/745 on medical devices (MDR), consolidated version of 10 January 2025, Art. 2(65), 15(2),
  15(3)(d) and 87. <https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110>. Retrieved
  2026-11-23.
- MDCG 2023-3 rev.2, Questions and answers on vigilance terms and concepts as outlined in the MDR, January 2025.
  <https://health.ec.europa.eu/latest-updates/mdcg-2023-3-rev2-questions-and-answers-vigilance-terms-and-concepts-outlined-regulation-eu-2017745-2025-01-07_en>.
  Retrieved 2026-11-23.
- ISO 13485:2016, clauses 4.1.6, 4.2.5, 5.5.1 and 8.2.3, cited by number with own paraphrase.

## Related

- [Decision index](README.md)
- [ADR-002: Orchestration](ADR-002-orchestration.md), [ADR-007: Deadline clock](ADR-007-deadline-clock.md),
  [ADR-008: Blinded verifier](ADR-008-blinded-verifier.md),
  [ADR-010: Evaluation gate](ADR-010-model-selection-and-eval-gate.md)
- [Compliance traceability](../pilot/compliance-traceability.md)
- [Learning loop and precedents](../pilot/learning-loop.md)
