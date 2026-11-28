# ADR-007: The deadline clock starts at the awareness date and is guarded against relaxation

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

## What this page answers

- When does the reporting deadline of a serious incident start, how long does it run, and who may change it?
- Why does Cohors count deadlines in deterministic backend code, instead of starting them once the case is complete or
  letting an agent, the analytics layer or a timer service compute them?
- What happens to a running deadline when information is missing, when the AI proposes a laxer deadline, or when a
  person wants to relax it?

**PMS link.** Process step: deadline control in the vigilance path of post-market surveillance (PMS), from the first
assessment of a signal to the acknowledged initial report and its follow-up reports. Manufacturers report a serious
incident immediately and no later than 15 days after they become aware of it (MDR Art. 87(3)). A serious public
health threat (SPHT) is due no later than 2 days after awareness (Art. 87(4)). A death or an unanticipated serious
deterioration in a person's state of health is due no later than 10 days after awareness (Art. 87(5)). Where this is
necessary to report in time, an incomplete initial report may come first (Art. 87(6)). A manufacturer who is
uncertain whether an incident is reportable reports nevertheless within the same period (Art. 87(7)). A field safety
corrective action (FSCA) is reported before it is undertaken, except in urgent cases (Art. 87(8)). The person
responsible for regulatory compliance (PRRC) is responsible for fulfilling these reporting obligations
(Art. 15(3)(d)). ISO 13485 asks for documented procedures and records for notifying regulatory authorities (§8.2.3,
paraphrased), and for records that stay identifiable and retrievable (§4.2.5, paraphrased). Accountable roles: the
medical reviewer, regulatory affairs (RA) and the PRRC. Agents propose a category; the backend counts the deadline.
See [Post-market surveillance](../case-study/README.md).

| Field | Value |
|---|---|
| Status | Accepted |
| Phase | Pilot (as built); status in the pilot target and production: [phase register](phase-register.md) |
| Decided | not recorded |
| Implemented | 2026-11-19 (deadlines counted from the awareness date with periods from versioned rule packs; deterministic deadline watch) |
| Last amended | 2026-11-23 (deadline guard; basis of the awareness date and requests for information; incomplete initial report, linked follow-up reports and SPHT check) |
| Priority | Must |
| Decision owner | Project owner |

## Context

**How the periods are counted.** The Medical Device Coordination Group (MDCG) explains the periods in MDCG 2023-3
Rev.2 (January 2025), question 14. They are calendar days. The awareness date is day 0: the date on which the
manufacturer is first made aware of the (potentially) serious incident, not the date after its investigation. The
period begins at the start of the following day and ends at the end of the 15th, 2nd or 10th day. If that day is a
Saturday, Sunday or public holiday, the period ends on the following working day. The guidance derives these rules
from Regulation (EEC, Euratom) No 1182/71 on periods, dates and time limits (Art. 3). Question 15 defines the
awareness date as the date on which the first employee or representative of the manufacturer receives the
information. Question 14 also says that a delay of the initial report because the information from the reporter is
incomplete is not justified: the manufacturer reports what it has and follows up (Art. 87(6)). If later information
calls for a shorter period, the earliest resulting date counts. In an exceptional case, a case first judged not
reportable becomes reportable through new information; the period then starts on the day of that information.

**What makes this hard in Cohors.** Agents propose the category and so the deadline type, and they can be wrong. In
evaluation round 2, two repeated runs over 43 signals on one deployed backend revision (pilot deployment of 2026-11-21),
4 of the 44 cases that required a deadline got none instead of 15 days (measured, 2026-11-21). Agents can also disagree
with the blinded verifier ([ADR-008](ADR-008-blinded-verifier.md)) or fail. People review in several steps and may
change the category in either direction. Many signals arrive without an awareness date, and requests for information to
a hospital take days.

The decision took shape in four steps:

1. **2026-11-19.** The backend core counts deadlines from the awareness date in calendar days, takes the
   periods from versioned rule packs per jurisdiction, and runs a deterministic deadline watch job.
2. **2026-11-23.** The deadline guard: a deadline is set in one of four modes (replace, protect, propose,
   keep stricter). AI results and the fail-safe can only tighten a deadline. A relaxation by a medical reviewer becomes
   a proposal that RA confirms or rejects. According to its change description, all eight new regression tests fail on
   the previous code.
3. **2026-11-23.** The awareness date gets a recorded basis and a correction history, and a later awareness
   date is rejected. Requests for information use fixed keys and never touch a deadline. "Not reportable" is locked
   while the awareness date is being clarified or in doubt.
4. **2026-11-23.** An incomplete initial manufacturer incident report (MIR) can be approved only with an
   explicit acknowledgement and a justification. Follow-up and final reports are linked to it and get their own
   follow-up deadline. An SPHT proposal made only by agents holds a 2-day protective deadline until the medical reviewer
   decides.

**Measured versus implemented.** The evaluation figures on this page come from evaluation round 2: two repeated runs
over 43 signals on 2026-11-21, against one deployed backend revision (pilot deployment of 2026-11-21)
([test results, section 2.2](../evaluation/test-results.md#22-accuracy)). That revision contained step 1 but none of
steps 2 to 4. The guard, the basis of the awareness date, the incomplete initial report and the SPHT proposal are
implemented and tested with mock agents only; their effect with the deployed models is open and needs a new evaluation
run ([test results, section 7](../evaluation/test-results.md#7-pending-and-open)). Step 4 answers a conservative error
that round 2 measured: in 1 of 86 cases the risk agent alone raised a case to SPHT, and the rule that the stricter
category wins made it the result (measured, 2026-11-21). The test results leave open whether this reflects variance
of the system or an artefact of the measurement design
([test results, section 2.6](../evaluation/test-results.md#26-run-to-run-consistency)). As of 2026-11-27, in the
cleanroom follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before any human decision, the case that the
risk agent alone had raised to SPHT in round 2 (UT2-05) had neither a resolved SPHT nor an active deadline in either
run, 20 provisional deadlines were stricter than their proposals (15 due to an agent-only SPHT proposal, four due to
insufficient information and one due to a stricter verifier), five observations retained a deadline despite a
non-reportable proposal, and an awareness clarification was pending in 8 of 88 case observations (measured,
[test results, section 2.16](../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)); the correctness of the
awareness date was not checked, and the incomplete initial report is not measured with deployed models.

## Decision drivers

| ID | Driver | Origin |
|---|---|---|
| D1 | The clock starts at the awareness date, when the first employee or representative learns of the incident; never later | MDR Art. 87(3) to (5); MDCG 2023-3 Rev.2, questions 14 and 15 |
| D2 | Missing information neither stops, restarts nor shifts a running deadline; the way out is an incomplete initial report | MDR Art. 87(6) and (7); MDCG 2023-3 Rev.2, question 14 |
| D3 | When several periods may apply, the shortest wins, also when agents are wrong, disagree or fail | MDR Art. 87(3) to (5); MDCG 2023-3 Rev.2, question 14 |
| D4 | Only an accountable person relaxes a deadline, and a second person confirms it | MDR Art. 15(3)(d); [ADR-003](ADR-003-human-in-the-loop.md) |
| D5 | Every deadline, change, escalation and outcome is recorded with its basis | ISO 13485 §4.2.5 and §8.2.3; [ADR-004](ADR-004-ledger-architecture.md) |
| D6 | The PRRC learns in time that a deadline is at risk | MDR Art. 15(3)(d) |
| D7 | Periods per jurisdiction change without a code change | Four jurisdictions in the pilot: EU, Ireland, Great Britain, Northern Ireland |

## Considered options

1. **Deterministic clock in the backend**: deadlines from the awareness date and versioned rule packs, a deadline guard
   and a polling watch job (chosen)
2. **Clock from completeness**: the deadline starts when the case information is complete, or pauses while a request
   for information is open
3. **Agent computes the deadline**: the medical or regulatory agent returns the due date with its assessment
4. **Analytics layer computes the deadline**: deadline and escalation are calculated in the mirrored analytics data
   ([ADR-005](ADR-005-fabric-onelake-extension.md))
5. **Event timer service**: one scheduled timer per deadline and escalation level, for example durable timers or
   scheduled messages, holds the deadline and fires the alerts

| Driver | 1 Backend clock | 2 From completeness | 3 Agent | 4 Analytics layer | 5 Timer service |
|---|---|---|---|---|---|
| D1 Start at awareness, never later | Strong | Not permissible | Partial | Strong | Strong |
| D2 Missing information does not stop the clock | Strong | Not permissible | Partial | Strong | Strong |
| D3 Shortest period wins | Strong | Partial | Weak | Partial | Partial |
| D4 Relaxation only by a person, confirmed by a second | Strong | Weak | Weak | Weak | Partial |
| D5 Every change recorded with its basis | Strong | Strong | Partial | Weak | Partial |
| D6 PRRC alerted in time | Partial | Weak | Partial | Weak | Strong |
| D7 Periods per jurisdiction without code change | Strong | Strong | Partial | Partial | Strong |

Rating scale: **Strong** meets the driver as built. **Partial** meets it only with extra effort or workarounds.
**Weak** does not meet it. **Not permissible** conflicts with a legal obligation and excludes the option.

Notes on the ratings:

- **Option 1, D1 Strong:** if a signal carries no awareness date, Cohors uses the time it received the signal. That
  is right when Cohors is the first point of contact. If someone in the organisation knew earlier, a person corrects
  the date backwards, which tightens every open deadline.
- **Option 1, D6 Partial:** the watch job runs every 15 minutes (configured), so an alert can come up to 15 minutes
  late. It raises in-app alerts only; the backend has no e-mail or push channel.
- **Option 2** is excluded. A start at completeness lies after the awareness date (D1), and a pause during a request
  for information shifts the deadline (D2); MDCG 2023-3 Rev.2 calls such a delay not justified. Every restart would
  also be a relaxation that no person approved (D4 Weak), and alerts would start late (D6 Weak).
- **Option 3** puts the legal period into a generated answer. The agent can read the awareness date and the periods
  (D1, D2 Partial), but a wrong category becomes a wrong deadline with nothing to stop it: in evaluation round 2, 4 of
  44 cases that needed a deadline got none (D3 Weak). The same input can give a different result; category,
  reportability and deadline agreed between the two runs for 42 of 43 signals (measured, 2026-11-21). The due date
  then cannot be recomputed from the record alone (D5 Partial). A changed period means a prompt release with an
  evaluation ([ADR-010](ADR-010-model-selection-and-eval-gate.md)) (D7 Partial).
- **Option 4** computes from mirrored data. The analytics layer is not the system of record and has no write path
  for decisions, so confirmations and relaxations cannot be recorded there (D4, D5 Weak). Its data are a mirrored
  copy that can lag behind or be unavailable while the periods run on calendar days
  ([ADR-005](ADR-005-fabric-onelake-extension.md)), so an alert computed there can come late or not at all (D6 Weak).
- **Option 5** fires escalations on time and can push them (D6 Strong). But the deadline then lives in two places,
  the case and the timer. Every reclassification has to cancel and re-create timers without leaving a stale or
  duplicate one (D3, D5 Partial), and the guard against relaxation still has to sit in the backend (D4 Partial).
  The repository records no comparison of the polling job with a timer or workflow service, and option 5 was not
  built; its ratings are expectations. Polling bounds the delay: with the job running every 15 minutes (configured),
  an escalation fires at most one interval plus the job's run time late, about 0.5 % of the shortest reporting period
  of 2 days (estimated: 15 of 2,880 minutes, 2026-11-24).

## Decision

Cohors counts every reporting deadline in deterministic backend code from the awareness date, and AI results can
only tighten it.

1. **Start at awareness.** The clock starts at the awareness date of the case. The receipt time of the signal and
   the basis of the awareness date are recorded: the date supplied with the signal, otherwise the time Cohors received
   the signal, or a manual correction with justification and history. A correction to an earlier date tightens all
   open deadlines. A correction to a later date is rejected (HTTP 422), as is any field correction that would extend a
   running deadline (interim rule E2, provisional).
2. **Periods from versioned rule packs.** One rule pack per jurisdiction holds the deadline types, their periods,
   their legal basis and a version. The EU pack sets 2 days for an SPHT, 10 days for a death or an unanticipated
   serious deterioration and 15 days for any other serious incident, in calendar days from the awareness date
   (configured). Each deadline is created with its legal basis, and the audit event records the ruleset version. The
   due time is the awareness time plus N times 24 hours, in Coordinated Universal Time (UTC).
3. **Shortest wins; AI only tightens.** After each AI first assessment, re-run or fail-safe, the backend computes a
   protective deadline. It is the shortest of:
   - the proposed deadline;
   - a 15-day default when the information is insufficient;
   - hints of an SPHT, of a death or unanticipated serious deterioration, or of a lost therapy function of an active
     implant;
   - an open SPHT proposal made only by agents;
   - a stricter deadline from the blinded verifier.

   The category is not changed. A laxer result is blocked and recorded. If agents fail, the fail-safe sets a
   provisional 10-day deadline or keeps a stricter open one, never a later one.
4. **Relaxation by people, in two steps.** When a medical reviewer downgrades a case, the relaxation becomes a
   proposal pending RA confirmation. RA confirms it, or rejects it and keeps the stricter deadline. Proposer and
   confirmer must be different people (interim rule E1, provisional). When the medical reviewer rejects an SPHT
   proposal, the 2-day deadline relaxes only through RA, with 10 days as the fallback (interim rule E8, provisional).
5. **Missing information never stops the clock.** A request for information moves the case to "information
   requested", never to "not reportable", and leaves all deadlines untouched; the requested items are recorded with
   fixed keys. "Not reportable" is locked while the awareness date is being clarified or in doubt, and a finding that
   the manufacturer was not aware does not end the protection; only "not reportable" does (interim rule E3,
   provisional). The PRRC may approve an incomplete initial MIR only with an explicit acknowledgement and a
   justification (Art. 87(6)). Follow-up and final reports are linked to it and carry a 30-day follow-up deadline
   (configured, pilot service level).
6. **Deterministic watch and escalation.** A job without a model runs every 15 minutes (configured). It computes the
   elapsed share of each open deadline and raises one in-app alert per level at 50, 75, 90 and 100 %. From 75 %, the
   alert goes to the PRRC; before that, it goes to the role that owns the current case state. The acknowledged
   submission marks the deadline met or missed ([ADR-006](ADR-006-eudamed-integration.md)). Every step is an event in
   the audit chain ([ADR-004](ADR-004-ledger-architecture.md)).

Why: D1 to D3 are legal obligations. They must hold also when agents are wrong or fail, and D4 keeps every relaxation
with accountable people. Only deterministic code in the system of record can guarantee this, and tests can prove it
without a model. The price is conservatism: more provisional deadlines and RA confirmations, and alerts that appear
only in the application and up to 15 minutes late.

```mermaid
flowchart LR
  AW["Awareness date, day 0<br/>signal date or receipt"] --> CLK["Deadline clock<br/>awareness + N days"]
  RP[("Rule pack per jurisdiction<br/>2, 10, 15 days, versioned")] --> CLK
  AI["AI first assessment<br/>proposal, verifier, fail-safe"] --> PROT{"Protect mode<br/>shortest wins"}
  PROT -- "tighten" --> CLK
  PROT -- "relax" --> BLK["Relaxation blocked<br/>and recorded"]
  MED["Medical reviewer<br/>proposes a relaxation"] --> RA{"RA as second person<br/>confirm or keep stricter"}
  RA -- "confirm" --> CLK
  INFO["Information request<br/>to the reporter"] -. "never pauses or restarts" .-> CLK
  CLK --> WATCH["Deadline watch job<br/>every 15 min, 50 to 100 %"]
  WATCH -- "from 75 %" --> PRRC["In-app alert<br/>to the PRRC"]
  CLK --> INC["Initial report, incomplete if needed<br/>PRRC acknowledges, Art. 87(6)"]
  INC --> ACK["Submission and acknowledgement<br/>ADR-006"]
  ACK --> LED[("Deadline met or missed<br/>audit chain, ADR-004")]
  BLK --> LED
```

*Source: [adr-deadline-clock.mmd](../diagrams/adr-deadline-clock.mmd).*

## Consequences

### Positive

- The legal periods hold when agents are wrong, disagree or fail: an AI result can shorten a deadline, never extend
  it.
- Every deadline carries its legal basis. Every block, proposal, confirmation, rejection, escalation and outcome is an
  audit event.
- Missing information leads to an incomplete initial report on time instead of a complete report too late.
- A new jurisdiction or a changed period is a new rule-pack version, not a code change.
- The deadline logic is tested with mock agents, without a deployed model: 47 of 47 deadline tests passed in a local
  run (measured, 2026-11-24).

### Negative

- Conservative by design: insufficient information, hints, verifier dissent and the fail-safe produce more
  provisional and shorter deadlines, and more confirmations for RA. How often this happens has not been measured;
  it is open. As of 2026-11-27, in the cleanroom follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before
  any human decision, 20 provisional deadlines were stricter than their proposals (15 due to an agent-only SPHT
  proposal, four due to insufficient information and one due to a stricter verifier), and no pipeline failed, so the
  fail-safe occurred in 0 of 88 case observations (measured,
  [test results, section 2.16](../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)); the fail-safe under
  failure and the confirmations by RA are not measured with deployed models.
- The due time is the awareness time plus N × 24 hours. MDCG 2023-3 counts to the end of the Nth calendar day and
  moves a deadline that ends on a weekend or public holiday to the next working day. Cohors is therefore up to one day
  early, plus any weekend or holiday shift, which is on the safe side. There is one exception: across the spring change
  to daylight saving time, an awareness time in the last local hour of a day gives a due time up to one hour after the
  end of day N in local time. No test covers time zones or daylight saving time.
- Alerts can come up to 15 minutes late and appear only in the application. A PRRC who is not logged in does not see
  them. The pilot is used on working days only, while the periods and the watch job run around the clock. An alert
  raised at a weekend, or at night while the pilot environment stops the entry point (configured outside the
  repository, as of 2026-11-24), waits for the next login.
- The time an acknowledgement carries becomes the time the deadline was met or missed, and the backend does not compare
  it with its own record of the submission ([ADR-006](ADR-006-eudamed-integration.md)). Since the authentication change
  of 2026-11-24 the backend accepts the acknowledgement callback only with the gateway's signature, implemented and
  tested in the repository. **Follow-up decided on 2026-11-24:** a plausibility check of the
  acknowledgement time, implemented after 2026-11-25 together with replay protection, open; until then this is a
  known limit.
- A case closed as not reportable cannot be reopened: the workflow has no transition out of that state. New
  information that makes it reportable, the exceptional case of MDCG 2023-3 question 14 with a new period from the day
  of that information, has to enter as a new signal. No test covers this path.
- The trend-report period (15 days) and the follow-up period (30 days) are pilot service levels, not legal periods.
- The EU rule pack cites only Art. 87(1)(b) for the FSCA deadline; the rule to report before the action is in
  Art. 87(8).
- The interim rules E1, E2, E3 and E8 stay provisional until experts decide them.
- The measured deadline agreement comes from evaluation round 2 and predates steps 2 to 4. Their effect with the
  deployed models, including whether the SPHT proposal removes the conservative false alarm, is open until a new run. As
  of 2026-11-27, in the cleanroom follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before any human
  decision, the captured active deadlines agreed strictly in 27 of 44 (61.4 %) and tolerantly in 67 of 88 (76.1 %) in
  the day component, with 21 conservative discrepancies and none lax, and UT2-05, the case of that false alarm, had
  neither a resolved SPHT nor an active deadline in either run (measured,
  [test results, section 2.16](../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)); this comparison is
  not an A/B test, because environment, instructions, catalogue and candidate pools changed together.

## Evidence

| What it shows | Kind | Where | Date |
|---|---|---|---|
| Deadlines counted from the awareness date with periods from rule packs; deterministic deadline watch | Code | `backend/app/services/deadlines.py`, `backend/app/rules/packs/EU.yaml` | 2026-11-19 |
| Deadline guard with four modes; AI and fail-safe only tighten; relaxation as a proposal with RA confirmation; eight regression tests that fail on the previous code (change description) | Code, test (mock agents) | `backend/app/services/deadlines.py`; `backend/tests/test_deadline_guard.py` | 2026-11-23 |
| Basis and history of the awareness date; a later date is rejected; requests for information keep the deadline | Code, test (mock agents) | `backend/app/services/infogaps.py`; `backend/tests/test_info_gaps.py::test_request_info_and_fulfilment_keep_the_deadline` | 2026-11-23 |
| Incomplete initial MIR only with acknowledgement; linked follow-up reports; SPHT check with a 2-day protective deadline | Code, test (mock agents) | `backend/app/services/spht.py`, `backend/app/services/submissions.py`; `backend/tests/test_follow_up.py`, `backend/tests/test_spht_check.py` | 2026-11-23 |
| Periods: SPHT 2, death or unanticipated serious deterioration 10, other serious incident 15 calendar days from the awareness date; trend report 15 and follow-up 30 days as pilot service levels (configured) | Configuration | `backend/app/rules/packs/EU.yaml` | 2026-11-23 (last change) |
| Deadline counted from the awareness date for four jurisdictions and three deadline types | Test | `backend/tests/test_rules_stats_ledger.py::test_deadlines_from_awareness` | 2026-11-19 |
| Watch job escalates at 75 % of the elapsed period, once per level | Test | `backend/tests/test_api.py::test_deadline_watch_job` | 2026-11-19 |
| Watch job every 15 minutes (configured) | Infrastructure code | `infra/modules/container-job.bicep` | 2026-11-19 |
| The watch job calls no model and warns at 50, 75, 90 and 100 % of the period, because deadlines are arithmetic and must not depend on a model | Design document | [Agent overview](../pilot/agents.md), section 2.8 | 2026-11-23 |
| 47 of 47 deadline tests passed in a local run with mock agents (measured): deadline guard, information gaps, follow-up, SPHT check, and the two tests above | Test run | `backend/tests` | 2026-11-24 |
| Deadline agreed with the expected deadline in 34 of 44 cases (77.3 %, 95 % confidence interval 62.2 to 88.5), before the guard existed; 4 deviations were lax (no deadline instead of 15 days), 6 used 15 instead of 10 days where the expected result allowed both | Measurement (measured) | [Test results](../evaluation/test-results.md#22-accuracy); evaluation round 2, two repeated runs over 43 signals, pilot deployment of 2026-11-21 | 2026-11-21 |
| Recomputed with the stricter verifier category on directed dissent: 40 of 44 (90.9 %); confirmation by a new run is open | Measurement (estimated) | [Test results](../evaluation/test-results.md#25-what-if-stricter-verifier-category-on-directed-dissent-estimated); evaluation report, recomputed on evaluation round 2 | 2026-11-22 |
| In 1 of 86 cases the risk agent alone raised a case to SPHT, and the stricter category became the result: a conservative false alarm | Measurement (measured) | [Test results](../evaluation/test-results.md#26-run-to-run-consistency); evaluation round 2, same runs | 2026-11-21 |
| Countdown of a 15-day deadline from the awareness date in the case view: "Kenntnisdatum (Awareness)" (awareness date), "Meldung schwerw. Vorkommnis (15 Tage)" (serious incident report, 15 days), "noch 11 T 15 h" (11 d 15 h left) | Screenshot | [Case pre-check](../screenshots/07-case-precheck-s13.png) (product names and lot numbers masked) | 2026-11-20 |
| Interim rules E1, E2, E3 and E8, all provisional | Decision record | [API contract](../pilot/api-contract.md), §10 | 2026-11-23 |

## Revisit when

- Experts decide the interim rules E1, E2, E3 and E8.
- A new evaluation run shows whether lax deadlines are gone and how often the guard sets provisional deadlines.
- RA confirmations or provisional deadlines become a bottleneck that the deadline watch escalates
  ([ADR-003](ADR-003-human-in-the-loop.md)).
- A manufacturer needs exact calendar-day counting or works across time zones; then the due-time rule needs tests for
  time zones and daylight saving time.
- A PRRC misses an in-app alert, or the 15-minute interval proves too coarse for the 2-day SPHT period; then alerts
  need a push channel or a timer.
- New information has to reopen a case closed as not reportable.
- MDCG revises its questions and answers on vigilance, or a national authority changes a period.
- The EUDAMED vigilance module goes live ([ADR-006](ADR-006-eudamed-integration.md)); the acknowledgement time then
  decides whether a deadline was met.

## Sources

- Regulation (EU) 2017/745 on medical devices (MDR), consolidated version of 10 January 2025, Art. 15(3)(d), 87(1)
  and 87(3) to (8). <https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110>. Retrieved
  2026-11-23.
- MDCG 2023-3 Rev.2, Questions and Answers on vigilance terms and concepts as outlined in the Regulation (EU) 2017/745
  and Regulation (EU) 2017/746, January 2025, questions 14 and 15.
  <https://health.ec.europa.eu/document/download/af1433fd-ed64-4c53-abc7-612a7f16f976_en?filename=mdcg_2023-3_en.pdf>.
  Retrieved 2026-11-23.
- Regulation (EEC, Euratom) No 1182/71 of the Council of 3 June 1971 determining the rules applicable to periods,
  dates and time limits, OJ L 124, 8.6.1971, Art. 3.
  <https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:31971R1182>. Retrieved 2026-11-24.
- ISO 13485:2016, clauses 4.2.5 and 8.2.3, cited by number with own paraphrase.

## Related

- [ADR-003: Human in the loop](ADR-003-human-in-the-loop.md): who may relax a deadline and who approves a report.
- [ADR-004: Ledger architecture](ADR-004-ledger-architecture.md): where deadline events are recorded.
- [ADR-006: EUDAMED integration](ADR-006-eudamed-integration.md): the submission that meets the deadline.
- [EUDAMED gateway](../pilot/eudamed-gateway.md): the submission and the acknowledgement that close a
  deadline.
- [EUDAMED registration and certificates](../pilot/eudamed-registration.md): reporting routes and dates
  while the vigilance module is not mandatory.
- [ADR-008: Blinded verifier](ADR-008-blinded-verifier.md): the second opinion whose stricter deadline counts.
- [API contract](../pilot/api-contract.md): §1 on the deadline guard, §3 on the awareness date and
  information gaps, §10 on the interim rules.
- [Decision index](README.md).
