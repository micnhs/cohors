# The Cohors pilot

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

## What this page answers

- What the pilot builds and in which deployment profiles it runs.
- How far the pilot supports each PMS and vigilance obligation of the EU MDR and each group of signal sources.
- How one field signal becomes an acknowledged vigilance report, and which ledger evidence and tests each step leaves behind.
- How each MDR duty becomes a duty for the architecture, and where reports go while the EUDAMED vigilance module is not yet mandatory.
- Which PMS activities the pilot covers, which only partly and which are extensions.
- Which assumptions the pilot's cost figures and its latency target rest on (P-A).

In this documentation, *pilot* means the Cohors prototype as built in releases v1.0.x, the environment in which it is operated and its evaluation. The problem, the MDR process, the roles and the scenarios are in the [case study](../case-study/README.md). The next planned step is the [pilot target architecture](../pilot-target/README.md); the [production architecture](../production-architecture/README.md) is a separate concept that is not implemented. Terms follow the [Glossary](../glossary.md).

> [!IMPORTANT]
> Cohors is a prototype. It is not a medical device and has not been validated under ISO 13485 or IEC 62304. This page is not legal advice. Cases, people, clinics, the manufacturer and its products in the examples are fictional. IMDRF codes and terms, references to the MDR and MDCG guidance (paraphrased) and the MHRA and ANSM excerpts in the connector test fixtures are real public content; see [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).

## What is built

The pilot consists of a backend with the case workflow, rule packs, deadline clock, statistics, audit trail and ledger; agents that only propose, as prompt agents in Microsoft Foundry or, in profile L, as mocks; an EUDAMED gateway whose channels end in a simulator; a web frontend; and scheduled jobs. Who decides what: [Who does what](../../README.md#who-does-what-ai-rules-jobs-and-people). Components, jobs and failure domains: [System overview](architecture/system-overview.md); the diagram: [PMS pilot architecture diagram](architecture/README.md); the agents: [AI agents](agents.md); measured results: [Test results](../evaluation/test-results.md).

| Profile | What runs | Steps |
|---|---|---|
| L, local | Docker Compose with mock agents and demo sign-in; no Azure | [Profile L](installation/README.md#profile-l-local-stack) |
| C, Azure core | All components on Azure, agents in Microsoft Foundry | [Profile C](installation/README.md#profile-c-azure-core) |
| F, Fabric add-on | Profile C plus Microsoft Fabric: mirroring, semantic model, data agent. Optional; uses preview features | [Profile F](installation/README.md#profile-f-fabric-add-on) |
| H, hybrid | Some components local, others on Azure. Experimental | [Profile H](installation/README.md#profile-h-hybrid-experimental) |

Prerequisites, status and evidence for each profile: [Deployment profiles](architecture/system-overview.md#deployment-profiles).

## MDR obligations in the pilot

The table shows how far the pilot supports each provision that the case study paraphrases under [PMS obligations under the EU MDR](../case-study/README.md#pms-obligations-under-the-eu-mdr). **Covered** means a mechanism exists and automated tests exercise it; it does not mean validated, and several mechanisms are not yet measured with deployed models (see [One case from signal to report](#one-case-from-signal-to-report)). **Partial** means Cohors drafts or supports part of the obligation. **Out of scope** means the obligation stays entirely with the manufacturer. [Compliance traceability](compliance-traceability.md) traces each mechanism to code and tests.

| Provision | Cohors | How |
|---|---|---|
| Art. 83(1) and (2) | Partial | Cohors gathers, records and analyses signals and keeps every step in the ledger. Defining the PMS system and carrying out the actions stay in the QMS. |
| Art. 83(3)(e) | Partial | The rule pack recommends an FSCA review for a serious public health threat (SPHT), and an indicator breach opens a trend case. Corrective and preventive action (CAPA) itself is a QMS process. |
| Art. 83(3)(h) | Covered | See Art. 88 below. |
| Art. 83(3)(a) to (d), (f), (g) | Out of scope | Case and trend data can inform these updates; Cohors does not make them. |
| Art. 83(4) | Partial | Reporting under Art. 87 is supported; informing authorities about other measures is not. |
| Art. 84 and Annex III, Section 1 | Partial | Indicators, method, significance level, baseline and observation window are versioned data, and each trend signal records the plan version. The plan document itself is not produced. |
| Art. 85 | Out of scope | The pilot devices are class III ([`backend/app/seed.py`](../../backend/app/seed.py)). |
| Art. 86(1) and (2) | Partial | PSUR draft on request with exposure, incidents, trends and FSCA count. The CAPA section is a placeholder, and the benefit-risk conclusion is a draft for the PRRC. |
| Art. 87(1) | Covered | Agents propose the category; the rule pack and two human reviews decide. The RA decision records whether the AI proposal was overridden. |
| Art. 87(3) to (5) | Covered | The deadline clock counts from the awareness date. A protective deadline applies from the first assessment, and only a second person can relax it. |
| Art. 87(6) | Covered | Approving an incomplete report needs an explicit acknowledgement and justification; follow-up reports complete it. |
| Art. 87(7) | Covered | With insufficient information the protective deadline keeps running, and "not reportable" is locked while the awareness question is open. |
| Art. 87(8) | Partial | RA can draft an FSCA report with a draft summary of the field safety notice. Deciding on and carrying out the FSCA stay in the QMS. |
| Art. 87(9) | Covered | A periodic summary report (PSR) can only be generated when an agreement is recorded. |
| Art. 88 | Covered | Poisson, CUSUM and threshold tests run for each indicator. A breach records a trend signal and opens a trend case; RA generates the trend report draft. |
| Art. 89(1) | Out of scope | The investigation is a QMS activity. Cohors keeps the follow-up chain open until it ends. |
| Art. 89(5) | Covered | Follow-up chain from initial to final report; the final report closes the chain. |
| Art. 89(8) | Partial | The FSCA draft contains an FSN summary. The rule pack defines a 48-hour comment window as a pilot value (`FSN_COMMENT`), mirroring MDCG 2023-3 Rev. 2, footnote 34; no workflow step opens it yet. |
| Art. 92 | Partial | EUDAMED gateway with simulator and pilot schemas; see [Where reports go today](#where-reports-go-today). |
| Art. 10(9)(i) to (m) | Out of scope | Cohors supports these processes inside a QMS; it does not replace the QMS. |
| Art. 15(3)(c) and (d) | Covered | Only the PRRC role can approve a report for submission. The deadline clock alerts the PRRC from 75 % of a period. |

Sources: MDR and MDCG 2023-3 Rev. 2 (January 2025), see [References](../references.md). Rule pack: [`backend/app/rules/packs/EU.yaml`](../../backend/app/rules/packs/EU.yaml).

## Signal sources in the pilot

The case study maps the source groups of MDR Annex III, Section 1(a) to Cohors source types and the ways they arrive: [Signal sources](../case-study/README.md#signal-sources). The pilot covers them as follows; the statuses have the meaning given under [MDR obligations in the pilot](#mdr-obligations-in-the-pilot).

| Annex III source group | Cohors |
|---|---|
| Serious incidents, including information from PSURs, and FSCAs | Covered |
| Non-serious incidents and undesirable side-effects | Covered; trend input |
| Information from trend reporting | Covered |
| Specialist or technical literature, databases and registers | Partial: screening, not a systematic review |
| Feedback and complaints from users, distributors and importers | Covered |
| Public information about similar devices | Partial |

## One case from signal to report

Each step separates what an agent proposes from what the deterministic core or a person decides. The ledger column names the event types that `GET /api/audit/verify` later checks; the test column names tests in `backend/tests/`. These tests run with mock agents, deterministic stand-ins for the models. Results with deployed models exist for the backend of [evaluation round 2](../evaluation/test-results.md#2-agent-quality-round-2-measured) (21 November 2026) and in the cleanroom follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before any human decision ([Test results §2.16](../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)). The following were added on 23 November 2026: the protective deadline and the second person for closing a case as not reportable or relaxing a deadline; the isolation of the verifier and the resolution of dissent; the SPHT check; source reliability, the list of missing information and the awareness clarification; incomplete initial reports and linked follow-up reports; the already-reported check and the similarity threshold. They are implemented and tested with mock agents. The cleanroom follow-up observed the protective deadline, the SPHT check with its agent-only proposals, pending dissent resolutions and awareness clarifications, and the visible correlation links after the similarity threshold; the other mechanisms and every human decision, including the second person, the resolution of dissent and the decision on an awareness clarification, are not measured with deployed models.

| Step | Agents propose | Core or person decides | Ledger evidence | Tests |
|---|---|---|---|---|
| 1. Collect | `signal_intake` extracts device, lot, event, outcomes and reporter from text, PDF or email, and flags a possible duplicate. | The core stores the raw text hash and the awareness date (receipt time if none is given). A device guard checks the UDI-DI against the lot. A duplicate is linked to the existing case instead of opening a new one. | `SIGNAL_RECEIVED`, `SIGNAL_DUPLICATE` | `test_samples.py::test_upload_documents`, `test_e2e.py::test_async_signal_processing` |
| 2. Triage | Intake proposes a triage priority. | The core opens the case with the awareness date, and the state machine moves it from `RECEIVED` to `TRIAGED`. | `CASE_CREATED`, `CASE_TRANSITION` | `test_e2e.py::test_end_to_end_serious_incident` |
| 3. Assess | `medical_assessment` proposes category, IMDRF codes and rationale. `medical_verifier` assesses the same input blinded. `medical_reconciliation` compares with up to three approved precedents. `correlation` and `risk_criticality` add rates and SPHT indicators. | If the verifier disagrees, its shorter deadline applies as a protective deadline and the medical reviewer must resolve the dissent; the category of the first assessment stands until then. If a core agent fails, the fail-safe sends the case to manual assessment. | `AGENT_RUN` (model, prompt hash, rule-set version), `MEDICAL_DISSENT`, `PRECEDENT_RECONCILIATION`, `FAILSAFE_ACTIVATED` | `test_agent_isolation.py::test_run_agent_isolates_verifier_context_and_tools`, `test_dissent_resolution.py::test_serious_dissent_is_directed_with_protective_deadline` |
| 4. Protect | – | The deadline clock sets a protective deadline from the awareness date: 2, 10 or 15 days (Art. 87(3) to (5)); after an agent failure, 10 days or shorter. A job checks it every 15 minutes and escalates at 50, 75, 90 and 100 % of the period. | `DEADLINE_CREATED`, `DEADLINE_ESCALATED`, `DEADLINE_RELAXATION_BLOCKED` | `test_rules_stats_ledger.py::test_deadlines_from_awareness`, `test_deadline_guard.py::test_failsafe_never_relaxes_but_still_tightens`, `test_api.py::test_deadline_watch_job` |
| 5. Medical review | The proposal, the verifier result and similar cases above the similarity threshold are shown as suggestions. | The medical reviewer accepts, corrects with a reason, defers or requests information, and decides on any SPHT proposal and dissent. Requesting information does not stop the clock. | `MEDICAL_REVIEW_DECISION`, `SPHT_DECISION`, `DISSENT_RESOLVED`, `FEEDBACK_RECORDED` | `test_spht_check.py::test_rate_signal_proposal_needs_the_expert_decision`, `test_info_gaps.py::test_request_info_and_fulfilment_keep_the_deadline` |
| 6. Decide | The proposed report type and deadline are shown. | RA decides whether the case is reportable, with a justification. "Not reportable" needs a person other than the medical decision maker, and is blocked while an awareness question is open or answered "in doubt". Relaxing a deadline needs explicit confirmation by a second person; otherwise the stricter deadline stays. | `REPORTABILITY_DECISION` (with AI proposal and override flag), `AWARENESS_CLARIFICATION_DECIDED` | `test_deadline_guard.py::test_relaxation_and_not_reportable_need_a_second_person`, `test_info_gaps.py::test_clarification_lock_on_not_reportable` |
| 7. Draft and approve | `regulatory_reporting` drafts the narrative of the manufacturer incident report (MIR). All numbers come from deterministic code. | Only the PRRC approves, and never as author or last editor of the report. An incomplete initial report needs an explicit acknowledgement and justification. | `REPORT_DRAFTED` (payload hash, lineage), `REPORT_INCOMPLETE_ACKNOWLEDGED`, `REPORT_APPROVAL_DECISION` | `test_samples.py::test_four_eyes_prrc_author_cannot_self_approve`, `test_follow_up.py::test_incomplete_mir_approval_requires_acknowledgement` |
| 8. Submit and follow up | `regulatory_reporting` drafts the narrative of each follow-up and final report. If it fails, a person completes the narrative ([`services/submissions.py`](../../backend/app/services/submissions.py) l. 101–114, l. 350). | The gateway runs a pre-check (for example certificate validity) and sends the report through the channel of the rule pack. An acknowledgement meets the deadline and opens a follow-up deadline; a failure returns the report to draft. Follow-up reports run until the final report. | `SUBMISSION_PRECHECK`, `SUBMITTED`, `GATEWAY_ACK`, `DEADLINE_MET`, `FOLLOW_UP_REPORT_DRAFTED` | `test_e2e.py::test_gateway_precheck_error_lists_failed_checks`, `test_e2e.py::test_failed_submission_back_to_draft`, `test_follow_up.py::test_follow_up_chain_until_final_report` |
| 9. Trend and learn | `regulatory_reporting` drafts the trend narrative. | The statistics decide on a breach and open a trend case. Reviewers propose precedents from closed cases, and a pattern job turns recurring corrections into change proposals. QA approves precedents; QA or an RA reviewer approves change proposals, never the person who created or reviewed them. A change is released only after a passed eval gate, and learned rules may only tighten. | `TREND_SIGNAL_DETECTED`, `PRECEDENT_PROPOSED`, `CHANGE_PROPOSAL_CREATED`, `EVAL_GATE_RUN` | `test_fabric_consistency.py::test_trend_breach_is_exercised`, `test_learning.py::test_learned_rule_only_tightens`, `test_learning.py::test_gate_fails_on_regression` |

The follow-up deadline of 30 days and the trend-case deadline of 15 days are pilot values, not legal periods ([`EU.yaml`](../../backend/app/rules/packs/EU.yaml)). The case statuses and transitions are described in [Agent orchestration](architecture/agent-orchestration.md#case-state-machine); the ledger in [Data architecture](architecture/data-architecture.md#ledger).

## From MDR duty to architecture duty

The table pairs each MDR duty with a duty for the architecture. The third column shows what Cohors implements; the legal sources and the evidence are in [Compliance traceability](compliance-traceability.md).

| MDR duty | Architecture duty | In Cohors |
|---|---|---|
| Report a serious incident no later than 15 days after awareness; 10 days after a death or an unanticipated serious deterioration in health; 2 days for a serious public health threat (Art. 87(3)–(5)) | Record the awareness date at intake; compute due dates from versioned rules, outside the AI path | Yes, see [principle 3](../../README.md#five-design-principles) |
| Report even when unsure; an incomplete initial report is allowed (Art. 87(6), (7)) | Alert RA well before the due date, whether or not the analysis is finished | Yes: Deadline Watch escalates every open deadline at 50, 75, 90 and 100 %, whatever the state of the case, to the owner of the current step and from 75 % to the PRRC ([`deadline_watch.py`](../../backend/app/jobs/deadline_watch.py) l. 24–42) |
| Report statistically significant increases in the frequency or severity of non-serious incidents or expected side effects (Art. 88) | Compute trends with the method and observation period from the PMS plan; agents explain, people decide | Yes, see [principle 4](../../README.md#five-design-principles) |
| Update the PSUR at least once a year for class IIb and III devices; for class III and implantable devices it goes through EUDAMED to the notified body (Art. 86(1), (2)) | Freeze a data snapshot, compute figures with versioned queries and require two human sign-offs | Partly: the figures come from code that records its statistics version, the agent drafts only the benefit-risk conclusion, and the PRRC approves once, never as author or last editor; no frozen snapshot |
| Keep the technical documentation of implantable devices available for at least 15 years (Art. 10(8)) | Store originals and approved packages in write-once storage in two regions | Partly: one zone-redundant storage account; only gateway evidence and ledger digests are write-once, under a 365-day policy that is not locked; incoming originals are not. See [Hardening before production](../production-architecture/open-points.md#1013-hardening-before-production) |
| Name a person responsible for regulatory compliance (PRRC) who ensures that PMS and vigilance duties are met (Art. 15(3)(c), (d)) | Give that person oversight of the approval path and its records | Yes: only the PRRC approves a report, never as its author or last editor, and receives every escalation from 75 %; see [principle 5](../../README.md#five-design-principles) |

Until the EUDAMED vigilance module is mandatory, a manufacturer incident report goes to the national competent authority: [Where reports go today](#where-reports-go-today).

## Scope: covered, partial and extensions

| PMS activity | In Cohors | Where it continues |
|---|---|---|
| Vigilance reports: initial, follow-up and final MIR (Art. 87, 89(5)) | Covered | – |
| Trend reporting (Art. 88) | Covered | – |
| Periodic summary report (Art. 87(9)) | Covered, only with a recorded agreement | – |
| FSCA report and FSN (Art. 87(8), 89(8)) | Partial: draft only | Decision, execution and FSN authoring in the QMS |
| PSUR (Art. 86) | Partial: draft with data sections; CAPA placeholder; benefit-risk conclusion drafted for the PRRC | [Adapting Cohors](../adapting-cohors.md#other-mdr-manufacturers-and-device-classes) |
| Literature (Annex III, Section 1(a)) | Partial: automated screening. Case reports on own devices become signals; uncertain hits go to manual screening, other relevant hits to a human review | Systematic literature review as an extension |
| Post-market clinical follow-up (PMCF, Annex XIV Part B) | Not implemented | Extension; see [Adapting Cohors](../adapting-cohors.md#adjacent-pms-processes) |
| PMS report for class I (Art. 85) | Out of scope | – |
| Complaint handling, CAPA, investigation (Art. 89(1)) | Out of scope: Cohors records signals and decisions | Manufacturer's QMS |
| UK vigilance (Great Britain and Northern Ireland) | Partial: rule packs exist; the MHRA MORE channel is simulated | [United Kingdom](../adapting-cohors.md#united-kingdom) |
| Other reporting duties (IVDR, FDA, pharmacovigilance, clinical-trial safety reporting, high-risk AI incidents, data protection, NIS2, DORA, CRA) | Out of scope | Guidance and outlook in [Adapting Cohors](../adapting-cohors.md) |

## Where reports go today

The MDR requires reports through the electronic system of Art. 92, the vigilance module of EUDAMED. That module is not yet mandatory.

- **Transition rule.** Under Art. 123(3)(d) MDR, as amended by Regulation (EU) 2024/1860, the obligations linked to an EUDAMED module, including Art. 87 and 88, apply six months after the Commission has published the notice that the module is functional. Until then, the corresponding provisions of Directives 90/385/EEC and 93/42/EEC on vigilance reporting continue to apply.
- **Guidance.** MDCG 2023-3 Rev. 2 (January 2025), question 21: until the vigilance module is mandatory, manufacturers and competent authorities continue to use the national reporting processes described in MDCG 2021-1 Rev. 1 and MDCG 2022-12.
- **Status as checked on 2026-11-24.** Commission Decision (EU) 2025/2371 declared four modules functional: actor registration, UDI and device registration, notified bodies and certificates, and market surveillance. According to the Commission's EUDAMED overview page, their use has been mandatory since 28 May 2026, while the vigilance module is "in development". The Commission's EUDAMED roadmap (November 2025) plans the notice for the vigilance module in Q4 2026 and mandatory use in Q2 2027, and states that this "might be updated depending on the audit results".
- **Form.** The Commission's page on PMS and vigilance reporting forms (updated 7 May 2026) makes MIR version 7.3.1 mandatory from 1 May 2026. The EU rule pack names this form; the report payload uses a pilot schema (`pms-pilot-v0`) and has not been validated against the official MIR schema.

In the pilot every channel (`EUDAMED`, `HPRA`, `MHRA_MORE`) ends in the simulator of the [EUDAMED gateway](../../eudamed-gateway/README.md). The rule pack fields `eudamed_vigilance_live` and `interim_note` are documentation only; no code reads them. For production use, the EU channel must point to the national reporting route of the competent authority until the vigilance module is mandatory; see [Adapting Cohors](../adapting-cohors.md) and [Regulatory context](../case-study/regulatory-context.md#eudamed-and-its-gradual-roll-out). All sources with links are in [References](../references.md).

## Implementation notes

Three practices from building Cohors are not design principles, but help when you adapt it:

- **Simulator-first gateway.** The authority interface exists first as a simulator with the same contract; `EUDAMED_MODE` switches the gateway between simulator, playground and production. See [Where reports go today](#where-reports-go-today).
- **Activation only after proof.** A switch is turned on only after its precondition has been proven: the Fabric add-on is activated in three blocks, each after its own check. See [Analytics layer](architecture/data-architecture.md#analytics-layer-fabric-and-onelake).
- **Policy-aware infrastructure as code.** Bicep declares what Azure Policy attaches, such as network security groups, instead of removing it on every deployment. See [Policy-attached NSGs](architecture/security-and-compliance.md#policy-attached-nsgs).

## Assumptions (P-A)

The assumptions behind the pilot's cost figures and its latency target. P-A1 to P-A10 are the assumptions of the cost model, which gives their full wording and their effect on the values; up to v1.0.2 they were numbered A1 to A10 (column *Formerly*). P-A11 and P-A12 had no ID before and are stated here in full. All registers: [phase register](../decisions/phase-register.md#assumptions-by-phase).

| ID | Formerly | Assumption | Source |
|---|---|---|---|
| P-A1 | A1 | Data Zone Standard prices for the deployed configuration; Global prices for comparison. | [Cost model, 2.2](installation/cost-model.md#22-assumptions) |
| P-A2 | A2 | Tokens per case are the measured means of evaluation round 2 (r78) or round 1 (r4). | [Cost model, 2.2](installation/cost-model.md#22-assumptions) |
| P-A3 | A3 | All input tokens are priced as uncached. | [Cost model, 2.2](installation/cost-model.md#22-assumptions) |
| P-A4 | A4 | Standard rates apply, not the long-context meters. | [Cost model, 2.2](installation/cost-model.md#22-assumptions) |
| P-A5 | A5 | Only the agents of the triage pipeline are counted. | [Cost model, 2.2](installation/cost-model.md#22-assumptions) |
| P-A6 | A6 | Planning volume of 250,000 signals per year, the case assumption [C-A1](../case-study/README.md#assumptions-c-a). | [Cost model, 2.2](installation/cost-model.md#22-assumptions) |
| P-A7 | A7 | A month has 730 hours. | [Cost model, 2.2](installation/cost-model.md#22-assumptions) |
| P-A8 | A8 | Apart from the F2 capacity, the pilot platform runs 730 hours per month at the minimums of the templates. | [Cost model, 2.2](installation/cost-model.md#22-assumptions) |
| P-A9 | A9 | The database never pauses itself, because the deadline watch job queries it every 15 minutes. | [Cost model, 2.2](installation/cost-model.md#22-assumptions) |
| P-A10 | A10 | A duplicate signal splits its tokens between input and output like the intake agent in the cases of r78. | [Cost model, 2.2](installation/cost-model.md#22-assumptions) |
| P-A11 | – | Latency target: backend latency from signal to case ready p95 ≤ 1 hour at pilot load. It was set retrospectively on 2026-11-24, after the round-2 measurement, and is a target of this project, not a requirement of the MDR. It was met at the measured pilot loads. | [Test results, targets and actual values](../evaluation/test-results.md#targets-and-actual-values) |
| P-A12 | – | The pilot is operated on working days, and the Fabric F2 capacity pauses at weekends. This is a cost measure of the pilot, not an architecture reason: during the pause the backend computes on Azure SQL, and a production system does not need the pause. | [`infra/README.md`](../../infra/README.md#fabric-after-the-infrastructure-deployment), [Fabric add-on, section 7](fabric-add-on.md#7-capacity-costs-and-operations-on-working-days) |

## Related

- [Post-market surveillance with Cohors](../case-study/README.md): the problem, the MDR process, roles, signal sources and scenarios.
- [Compliance traceability](compliance-traceability.md): traceability matrix from MDR article to mechanism, code and test, the ISO 13485 view of the ledger and the known gaps.
- [System overview](architecture/system-overview.md): components, scheduled jobs, failure domains and deployment profiles.
- [Deployment guide](installation/README.md): installation and operation for each profile.
- [Test results](../evaluation/test-results.md) and [Limitations](../evaluation/limitations.md): what was measured and what the pilot does not show.
- [Pilot target architecture](../pilot-target/README.md): the next planned step, a concept that is not implemented.
- [Production architecture](../production-architecture/README.md): the production concept, not implemented.
- [Glossary](../glossary.md): PMS, vigilance and Cohors terms.
