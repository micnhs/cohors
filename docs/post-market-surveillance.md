# Post-market surveillance with Cohors

## What this page answers

- Which post-market surveillance (PMS) and vigilance obligations of the EU MDR Cohors supports, and which stay with the manufacturer's quality management system (QMS).
- Who decides at each step: what an agent proposes, what the deterministic core enforces and what a person decides.
- How one field signal becomes an acknowledged vigilance report, and which ledger evidence each step leaves behind.
- Which PMS activities are partial or extensions rather than part of the pilot.

Cohors is built around one process: the manufacturer's PMS system as Regulation (EU) 2017/745 (MDR) defines it. A signal is collected (Art. 83 and Annex III), assessed and, if it is a serious incident, reported within the vigilance deadlines (Art. 87). Non-serious incidents feed the trend statistics (Art. 88), and every report is followed up until the final report (Art. 89). Five roles act on the way: medical review, regulatory affairs (RA), the person responsible for regulatory compliance (PRRC), quality assurance (QA) and audit. Terms follow the [Glossary](glossary.md). Legal provisions are short paraphrases of the [consolidated MDR of 2026-11-09 on EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:02017R0745-20261109), retrieved 2026-11-23; they are not legal text.

> [!IMPORTANT]
> Cohors is a prototype. It is not a medical device and has not been validated under ISO 13485 or IEC 62304. This page is not legal advice. Cases, people, clinics, the manufacturer and its products in the examples are fictional. IMDRF codes and terms, references to the MDR and MDCG guidance (paraphrased) and the MHRA and ANSM excerpts in the connector test fixtures are real public content; see [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

## The process at a glance

```mermaid
flowchart TD
  SRC[/"Field signals<br/>email, PDF, upload, connectors"/]
  INT(["Intake agent<br/>extracts fields, flags duplicates"])
  CASE["Case<br/>awareness date, status"]
  MED(["Medical agents<br/>assessment + blinded verifier"])
  RISK(["Correlation and risk agents<br/>statistics, SPHT indicators"])
  CLK["Deadline clock<br/>2 / 10 / 15 days"]
  MR{{"Medical review"}}
  RA{{"RA review<br/>reportable?"}}
  CL["Closed<br/>not reportable"]
  REP(["Reporting agent<br/>drafts narrative"])
  PRRC{{"PRRC approval<br/>four eyes"}}
  GW["EUDAMED gateway<br/>pre-check"]
  CA[/"Authority<br/>simulator in the pilot"/]
  TR["Trend statistics<br/>PMS plan indicators"]
  LED[("Hash-chained ledger")]

  SRC --> INT --> CASE --> MED --> RISK --> MR --> RA
  RISK --> CLK
  MR -. "request information,<br/>clock keeps running" .-> SRC
  RA -- "no" --> CL
  RA -- "yes" --> REP --> PRRC --> GW --> CA
  CA -- "acknowledgement:<br/>follow-up or close" --> CASE
  CLK -. "escalates from 75 %" .-> PRRC
  CASE --> TR
  TR -- "breach: trend case" --> CASE
  CASE & MR & RA & PRRC & GW -.-> LED

  classDef agent fill:#dbeafe,stroke:#1d4ed8,color:#0b1f4d
  classDef core fill:#e5e7eb,stroke:#374151,color:#111827
  classDef human fill:#fde68a,stroke:#b45309,color:#422006
  classDef ext fill:#ffffff,stroke:#6b7280,color:#111827,stroke-dasharray:4 3
  classDef ledger fill:#dcfce7,stroke:#15803d,color:#052e16
  class INT,MED,RISK,REP agent
  class CASE,CLK,CL,GW,TR core
  class MR,RA,PRRC human
  class SRC,CA ext
  class LED ledger
```

| Shape | Meaning |
|---|---|
| Rounded, blue | An agent proposes. Its output is a suggestion with a rationale. |
| Rectangle, grey | The deterministic core decides: state machine, rule packs, deadline clock, statistics, gateway checks. |
| Hexagon, yellow | A person decides, with a justification, under the four-eyes principle where required. |
| Slanted, dashed | Outside Cohors: reporters, connectors, authorities. |
| Cylinder, green | Hash-chained ledger. Dotted lines show the decisions it records. |

Source: [`diagrams/process-pms-end-to-end.mmd`](diagrams/process-pms-end-to-end.mmd). The deadlines are those of MDR Art. 87(3) to (5); the escalation level comes from [`backend/app/jobs/deadline_watch.py`](../backend/app/jobs/deadline_watch.py).

## PMS obligations under the EU MDR

The table lists the provisions Cohors is designed around and how far the pilot supports each. **Covered** means a mechanism exists and automated tests exercise it; it does not mean validated, and several mechanisms are not yet measured with deployed models (see [One case from signal to report](#one-case-from-signal-to-report)). **Partial** means Cohors drafts or supports part of the obligation. **Out of scope** means the obligation stays entirely with the manufacturer. The [Regulatory requirements](regulatory-requirements.md) page traces each mechanism to code and tests.

| Provision | What it requires (paraphrase) | Cohors | How |
|---|---|---|---|
| Art. 83(1) and (2) | A PMS system for each device, proportionate to its risk class and part of the QMS. It actively and systematically gathers, records and analyses data on quality, performance and safety over the device's lifetime and leads to preventive and corrective actions. | Partial | Cohors gathers, records and analyses signals and keeps every step in the ledger. Defining the PMS system and carrying out the actions stay in the QMS. |
| Art. 83(3)(e) | Use PMS data to identify the need for preventive, corrective or field safety corrective action. | Partial | The rule pack recommends an FSCA review for a serious public health threat (SPHT), and an indicator breach opens a trend case. Corrective and preventive action (CAPA) itself is a QMS process. |
| Art. 83(3)(h) | Use PMS data to detect and report trends under Art. 88. | Covered | See Art. 88 below. |
| Art. 83(3)(a) to (d), (f), (g) | Use PMS data to update the benefit-risk determination, design and labelling, clinical evaluation, the summary of safety and clinical performance, and the PMS of other devices. | Out of scope | Case and trend data can inform these updates; Cohors does not make them. |
| Art. 83(4) | Implement the necessary measures and inform the competent authorities and, where applicable, the notified body. Serious incidents and FSCAs are reported under Art. 87. | Partial | Reporting under Art. 87 is supported; informing authorities about other measures is not. |
| Art. 84 and Annex III, Section 1 | A PMS plan, part of the technical documentation. It covers sources, assessment methods, indicators and thresholds, the trend method and observation period, communication, procedures and the PMCF plan. | Partial | Indicators, method, significance level, baseline and observation window are versioned data, and each trend signal records the plan version. The plan document itself is not produced. |
| Art. 85 | PMS report (PMSR) for class I devices. | Out of scope | The pilot devices are class III ([`backend/app/seed.py`](../backend/app/seed.py)). |
| Art. 86(1) and (2) | Periodic safety update report (PSUR) for classes IIa, IIb and III; at least annually for IIb and III. For class III and implantable devices, submitted via EUDAMED to the notified body. | Partial | PSUR draft on request with exposure, incidents, trends and FSCA count. The CAPA section is a placeholder, and the benefit-risk conclusion is a draft for the PRRC. |
| Art. 87(1) | Report serious incidents, except expected undesirable side-effects that are documented, quantified and subject to trend reporting, and FSCAs, including those taken in third countries for devices also on the EU market. | Covered | Agents propose the category; the rule pack and two human reviews decide. The RA decision records whether the AI proposal was overridden. |
| Art. 87(3) to (5) | Report immediately, and at the latest 15 days after awareness for a serious incident, 2 days for an SPHT and 10 days for death or an unanticipated serious deterioration. | Covered | The deadline clock counts from the awareness date. A protective deadline applies from the first assessment, and only a second person can relax it. |
| Art. 87(6) | Submit an incomplete initial report first where needed, followed by a complete report. | Covered | Approving an incomplete report needs an explicit acknowledgement and justification; follow-up reports complete it. |
| Art. 87(7) | If it is uncertain whether an incident is reportable, report within the deadline anyway. | Covered | With insufficient information the protective deadline keeps running, and "not reportable" is locked while the awareness question is open. |
| Art. 87(8) | Report an FSCA before carrying it out, except in urgent cases. | Partial | RA can draft an FSCA report with a draft summary of the field safety notice. Deciding on and carrying out the FSCA stay in the QMS. |
| Art. 87(9) | Periodic summary reports for similar serious incidents, if agreed with the coordinating competent authority. | Covered | A periodic summary report (PSR) can only be generated when an agreement is recorded. |
| Art. 88 | Report any statistically significant increase in frequency or severity of non-serious incidents or expected side-effects. The PMS plan sets the method and observation period. | Covered | Poisson, CUSUM and threshold tests run for each indicator. A breach records a trend signal and opens a trend case; RA generates the trend report draft. |
| Art. 89(1) | Investigate the serious incident and the devices concerned without delay, including a risk assessment and FSCA where appropriate. | Out of scope | The investigation is a QMS activity. Cohors keeps the follow-up chain open until it ends. |
| Art. 89(5) | Provide a final report with the findings of the investigation. | Covered | Follow-up chain from initial to final report; the final report closes the chain. |
| Art. 89(8) | Inform users of an FSCA without delay through a field safety notice (FSN). Except in urgent cases, send the draft FSN to the competent authority for comments, and enter the FSN in the electronic system. | Partial | The FSCA draft contains an FSN summary. The rule pack defines a 48-hour comment window as a pilot value (`FSN_COMMENT`), mirroring MDCG 2023-3 Rev. 2, footnote 34; no workflow step opens it yet. |
| Art. 92 | Electronic system on vigilance and PMS, part of EUDAMED. | Partial | EUDAMED gateway with simulator and pilot schemas; see [Where reports go today](#where-reports-go-today). |
| Art. 10(9)(i) to (m) | The QMS addresses PMS, communication with authorities, vigilance reporting, CAPA, and monitoring and data analysis. | Out of scope | Cohors supports these processes inside a QMS; it does not replace the QMS. |
| Art. 15(3)(c) and (d) | The PRRC ensures that PMS and vigilance reporting obligations are met. | Covered | Only the PRRC role can approve a report for submission. The deadline clock alerts the PRRC from 75 % of a period. |

Sources: MDR as above; MDCG 2023-3 Rev. 2 (January 2025), see [References](references.md). Rule pack: [`backend/app/rules/packs/EU.yaml`](../backend/app/rules/packs/EU.yaml).

## Roles and responsibilities

Cohors maps PMS responsibilities to six application roles. The full list of permissions is in the [Glossary](glossary.md#roles-in-cohors).

| PMS responsibility | Cohors role | Acts in steps |
|---|---|---|
| Medical assessment of incidents | `MedicalReviewer` | 1, 5 |
| Regulatory assessment and reporting | `RAReviewer` | 1, 6, 7, 8 |
| Regulatory compliance under MDR Art. 15 | `PRRC` | 7 (approval) and escalations from step 4 |
| Quality assurance and change control | `QA` | 9 (precedents, gold set, change proposals) |
| Internal or external audit | `Auditor` | Read access, ledger verification |
| Technical operation | `Admin` | Settings, master data, jobs |

Medical reviewers, RA reviewers, the PRRC and administrators can enter signals. Nobody can approve a report they wrote or last edited. Closing a case as not reportable and relaxing a deadline each need a second person (added on 23 November 2026, tested with mock agents only).

## Signal sources

Annex III, Section 1(a) of the MDR lists six groups of information a PMS plan must collect. Cohors maps them to source types ([`backend/app/schemas.py`](../backend/app/schemas.py) l. 58, `SIGNAL_SOURCES`).

| Annex III source group | Cohors source type | How it arrives | Cohors |
|---|---|---|---|
| Serious incidents, including information from PSURs, and FSCAs | `HOSPITAL`, `PATIENT`, `EUDAMED` | API, document upload (PDF, email) | Covered |
| Non-serious incidents and undesirable side-effects | `HOSPITAL`, `PATIENT` | API, document upload | Covered; trend input |
| Information from trend reporting | Trend signal (internal) | Trend statistics after each countable signal | Covered |
| Specialist or technical literature, databases and registers | `LITERATURE` | Literature connector (PubMed, Europe PMC, Crossref, ClinicalTrials.gov, openFDA): a screening agent proposes, a person decides whether to import | Partial: screening, not a systematic review |
| Feedback and complaints from users, distributors and importers | `HOSPITAL`, `PATIENT`, `SOCIAL_MEDIA` | API, document upload; distributor reports as in sample S11 | Covered |
| Public information about similar devices | `AUTHORITY` | FSN connector (MHRA, BfArM, HPRA, ANSM): field safety notices become review tasks, and a person forwards relevant ones to vigilance | Partial |

Internal test findings arrive as `QUALITY_TEST` and count as a confirmed source. Each source type has a baseline reliability (confirmed, credible, unverified, vague); a signal that names no device is vague. Where rule and agent disagree, the more sceptical value wins ([`backend/app/services/infogaps.py`](../backend/app/services/infogaps.py)). Only signals from `HOSPITAL`, `PATIENT` and `EUDAMED` count towards trend rates (`COUNTABLE_SOURCES` in [`backend/app/agents/tools.py`](../backend/app/agents/tools.py)), so literature and authority notices do not change incident rates. Connector details: [Connectors for FSN, EUDAMED and literature](connectors-fsn-eudamed-literature.md).

## One case from signal to report

Each step separates what an agent proposes from what the deterministic core or a person decides. The ledger column names the event types that `GET /api/audit/verify` later checks; the test column names tests in `backend/tests/`. These tests run with mock agents, deterministic stand-ins for the models. Results with deployed models exist for the backend of [evaluation round 2](evaluation/test-results.md#2-agent-quality-round-2-measured) (21 November 2026) and in the cleanroom follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before any human decision ([Test results §2.16](evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)). The following were added on 23 November 2026: the protective deadline and the second person for closing a case as not reportable or relaxing a deadline; the isolation of the verifier and the resolution of dissent; the SPHT check; source reliability, the list of missing information and the awareness clarification; incomplete initial reports and linked follow-up reports; the already-reported check and the similarity threshold. They are implemented and tested with mock agents. The cleanroom follow-up observed the protective deadline, the SPHT check with its agent-only proposals, pending dissent resolutions and awareness clarifications, and the visible correlation links after the similarity threshold; the other mechanisms and every human decision, including the second person, the resolution of dissent and the decision on an awareness clarification, are not measured with deployed models.

| Step | Agents propose | Core or person decides | Ledger evidence | Tests |
|---|---|---|---|---|
| 1. Collect | `signal_intake` extracts device, lot, event, outcomes and reporter from text, PDF or email, and flags a possible duplicate. | The core stores the raw text hash and the awareness date (receipt time if none is given). A device guard checks the UDI-DI against the lot. A duplicate is linked to the existing case instead of opening a new one. | `SIGNAL_RECEIVED`, `SIGNAL_DUPLICATE` | `test_samples.py::test_upload_documents`, `test_e2e.py::test_async_signal_processing` |
| 2. Triage | Intake proposes a triage priority. | The core opens the case with the awareness date, and the state machine moves it from `RECEIVED` to `TRIAGED`. | `CASE_CREATED`, `CASE_TRANSITION` | `test_e2e.py::test_end_to_end_serious_incident` |
| 3. Assess | `medical_assessment` proposes category, IMDRF codes and rationale. `medical_verifier` assesses the same input blinded. `medical_reconciliation` compares with up to three approved precedents. `correlation` and `risk_criticality` add rates and SPHT indicators. | If the verifier disagrees, its shorter deadline applies as a protective deadline and the medical reviewer must resolve the dissent; the category of the first assessment stands until then. If a core agent fails, the fail-safe sends the case to manual assessment. | `AGENT_RUN` (model, prompt hash, rule-set version), `MEDICAL_DISSENT`, `PRECEDENT_RECONCILIATION`, `FAILSAFE_ACTIVATED` | `test_agent_isolation.py::test_run_agent_isolates_verifier_context_and_tools`, `test_dissent_resolution.py::test_serious_dissent_is_directed_with_protective_deadline` |
| 4. Protect | – | The deadline clock sets a protective deadline from the awareness date: 2, 10 or 15 days (Art. 87(3) to (5)); after an agent failure, 10 days or shorter. A job checks it every 15 minutes and escalates at 50, 75, 90 and 100 % of the period. | `DEADLINE_CREATED`, `DEADLINE_ESCALATED`, `DEADLINE_RELAXATION_BLOCKED` | `test_rules_stats_ledger.py::test_deadlines_from_awareness`, `test_deadline_guard.py::test_failsafe_never_relaxes_but_still_tightens`, `test_api.py::test_deadline_watch_job` |
| 5. Medical review | The proposal, the verifier result and similar cases above the similarity threshold are shown as suggestions. | The medical reviewer accepts, corrects with a reason, defers or requests information, and decides on any SPHT proposal and dissent. Requesting information does not stop the clock. | `MEDICAL_REVIEW_DECISION`, `SPHT_DECISION`, `DISSENT_RESOLVED`, `FEEDBACK_RECORDED` | `test_spht_check.py::test_rate_signal_proposal_needs_the_expert_decision`, `test_info_gaps.py::test_request_info_and_fulfilment_keep_the_deadline` |
| 6. Decide | The proposed report type and deadline are shown. | RA decides whether the case is reportable, with a justification. "Not reportable" needs a person other than the medical decision maker, and is blocked while an awareness question is open or answered "in doubt". Relaxing a deadline needs explicit confirmation by a second person; otherwise the stricter deadline stays. | `REPORTABILITY_DECISION` (with AI proposal and override flag), `AWARENESS_CLARIFICATION_DECIDED` | `test_deadline_guard.py::test_relaxation_and_not_reportable_need_a_second_person`, `test_info_gaps.py::test_clarification_lock_on_not_reportable` |
| 7. Draft and approve | `regulatory_reporting` drafts the narrative of the manufacturer incident report (MIR). All numbers come from deterministic code. | Only the PRRC approves, and never as author or last editor of the report. An incomplete initial report needs an explicit acknowledgement and justification. | `REPORT_DRAFTED` (payload hash, lineage), `REPORT_INCOMPLETE_ACKNOWLEDGED`, `REPORT_APPROVAL_DECISION` | `test_samples.py::test_four_eyes_prrc_author_cannot_self_approve`, `test_follow_up.py::test_incomplete_mir_approval_requires_acknowledgement` |
| 8. Submit and follow up | `regulatory_reporting` drafts the narrative of each follow-up and final report. If it fails, a person completes the narrative ([`services/submissions.py`](../backend/app/services/submissions.py) l. 101–114, l. 350). | The gateway runs a pre-check (for example certificate validity) and sends the report through the channel of the rule pack. An acknowledgement meets the deadline and opens a follow-up deadline; a failure returns the report to draft. Follow-up reports run until the final report. | `SUBMISSION_PRECHECK`, `SUBMITTED`, `GATEWAY_ACK`, `DEADLINE_MET`, `FOLLOW_UP_REPORT_DRAFTED` | `test_e2e.py::test_gateway_precheck_error_lists_failed_checks`, `test_e2e.py::test_failed_submission_back_to_draft`, `test_follow_up.py::test_follow_up_chain_until_final_report` |
| 9. Trend and learn | `regulatory_reporting` drafts the trend narrative. | The statistics decide on a breach and open a trend case. Reviewers propose precedents from closed cases, and a pattern job turns recurring corrections into change proposals. QA approves precedents; QA or an RA reviewer approves change proposals, never the person who created or reviewed them. A change is released only after a passed eval gate, and learned rules may only tighten. | `TREND_SIGNAL_DETECTED`, `PRECEDENT_PROPOSED`, `CHANGE_PROPOSAL_CREATED`, `EVAL_GATE_RUN` | `test_fabric_consistency.py::test_trend_breach_is_exercised`, `test_learning.py::test_learned_rule_only_tightens`, `test_learning.py::test_gate_fails_on_regression` |

The follow-up deadline of 30 days and the trend-case deadline of 15 days are pilot values, not legal periods ([`EU.yaml`](../backend/app/rules/packs/EU.yaml)). The case statuses and transitions are described in [Agent orchestration](architecture/agent-orchestration.md#case-state-machine); the ledger in [Data architecture](architecture/data-architecture.md#ledger).

## Use case: a fictional implant manufacturer

The examples come from a fictional manufacturer of cardiovascular and orthopaedic implants; all its devices are class III. Signals arrive the way they do in practice: as hospital letters, emails, PDF uploads, distributor reports, patient messages and phone notes, often incomplete or vague. The fictional sample signals are in [`samples/`](../samples/); inject them with `python samples/inject.py --scenario <name>` (see [Sample scenarios](../samples/SCENARIOS.md)). Three scenarios show the main paths.

### Scenario A: death after stent thrombosis (`stent`)

1. A hospital in Germany reports a death after stent thrombosis (sample S02). The agents propose death or unanticipated serious deterioration, and the deadline clock sets 10 days (Art. 87(5)). The EU rule pack routes the report to the `EUDAMED` channel.
2. A distributor reports the same death later (S11). The intake agent marks it as a duplicate, and Cohors links it to the existing case: no second case, no second deadline.
3. In the UI the medical reviewer accepts, RA decides "reportable", the reporting agent drafts the MIR narrative and the PRRC approves it. The gateway simulator acknowledges the report, the deadline is met and a follow-up deadline opens.

Tests: `test_samples.py::test_all_samples_match_expectations`, `test_e2e.py::test_end_to_end_serious_incident`.

### Scenario B: a cluster of early battery depletion (`icd-cluster`)

1. A first report of early battery depletion in an implantable cardioverter-defibrillator (S03a): loss of therapy of an active implant counts as a serious deterioration, so the rule pack sets 10 days (Art. 87(5)).
2. A second report (S03b): the risk agent finds a conspicuous rate and proposes an SPHT review. Until the medical reviewer decides, a protective 2-day SPHT deadline applies (Art. 87(4)). If the reviewer rejects the proposal, the deadline relaxes only with RA confirmation.
3. A third report from the same lot within 90 days, this time from Great Britain (S03c): the rule pack trigger "three reports from the same lot within 90 days" confirms the SPHT by rule. The deadline is 2 days, the channel is the UK authority's (GB rule pack), and the rule pack recommends an FSCA review.
4. The same reports also feed the trend indicator for early battery depletion (CUSUM method). In a local run on 2026-11-24 the three reports crossed its limit, and Cohors opened a trend case.

Tests: `test_spht_check.py::test_s03_series_rate_signal_then_rule_cluster`, `test_spht_check.py::test_rejected_proposal_relaxes_only_with_the_ra_confirmation`.

### Scenario C: loosening of a hip implant (`hip-trend`)

1. Four non-serious reports of aseptic loosening from Ireland, Germany, France and Great Britain (S09a to S09d). None is individually reportable; each is trend input under Art. 88.
2. Each report counts towards the PMS plan indicator for non-serious loosening of this hip system: Poisson test at a significance level of 0.05 ([`backend/app/seed_data/pms_plan_indicators.json`](../backend/app/seed_data/pms_plan_indicators.json)), observation window one quarter, baseline eight quarters (defaults of `PmsPlanIndicator` in [`backend/app/models.py`](../backend/app/models.py)).
3. RA generates the trend report (`POST /api/reports/trend`). For each indicator the draft lists observed rate, baseline, confidence interval and p-value, together with the PMS plan version and the version of the statistics code.
4. Whether the draft shows a statistically significant increase is decided by the test, not by the scenario. In a local run on 2026-11-24 the four hip reports alone stayed below the significance level, so the draft stated that the rates were within the limits of the PMS plan. When an indicator does breach, Cohors records a trend signal, opens a trend case with a protective deadline and returns deferred cases of the same device family to review.

Tests: `test_api.py::test_periodic_reports`, `test_rules_stats_ledger.py::test_rate_ci_and_poisson`, `test_rules_stats_ledger.py::test_cusum_alarm`.

> [!NOTE]
> **Vague and incomplete signals.** A field representative's note of a phone call names the stent but nothing else (S14), so the medical reviewer requests information. The case waits in `INFO_REQUESTED`, the deadline keeps running (Art. 87(7)), and the case returns to review when the information arrives. A social-media rumour (S08) names no device, so its source counts as vague. The reviewer can defer it, but closing it as not reportable first needs an awareness clarification by RA or the PRRC. Tests: `test_info_gaps.py::test_request_info_and_fulfilment_keep_the_deadline`, `test_samples.py::test_defer_social_media`.

## Scope: covered, partial and extensions

| PMS activity | In Cohors | Where it continues |
|---|---|---|
| Vigilance reports: initial, follow-up and final MIR (Art. 87, 89(5)) | Covered | – |
| Trend reporting (Art. 88) | Covered | – |
| Periodic summary report (Art. 87(9)) | Covered, only with a recorded agreement | – |
| FSCA report and FSN (Art. 87(8), 89(8)) | Partial: draft only | Decision, execution and FSN authoring in the QMS |
| PSUR (Art. 86) | Partial: draft with data sections; CAPA placeholder; benefit-risk conclusion drafted for the PRRC | [Adapting Cohors](adapting-cohors.md#other-mdr-manufacturers-and-device-classes) |
| Literature (Annex III, Section 1(a)) | Partial: automated screening. Case reports on own devices become signals; uncertain hits go to manual screening, other relevant hits to a human review | Systematic literature review as an extension |
| Post-market clinical follow-up (PMCF, Annex XIV Part B) | Not implemented | Extension; see [Adapting Cohors](adapting-cohors.md#adjacent-pms-processes) |
| PMS report for class I (Art. 85) | Out of scope | – |
| Complaint handling, CAPA, investigation (Art. 89(1)) | Out of scope: Cohors records signals and decisions | Manufacturer's QMS |
| UK vigilance (Great Britain and Northern Ireland) | Partial: rule packs exist; the MHRA MORE channel is simulated | [United Kingdom](adapting-cohors.md#united-kingdom) |
| Other reporting duties (IVDR, FDA, pharmacovigilance, clinical-trial safety reporting, high-risk AI incidents, data protection, NIS2, DORA, CRA) | Out of scope | Guidance and outlook in [Adapting Cohors](adapting-cohors.md) |

## Where reports go today

The MDR requires reports through the electronic system of Art. 92, the vigilance module of EUDAMED. That module is not yet mandatory.

- **Transition rule.** Under Art. 123(3)(d) MDR, as amended by Regulation (EU) 2024/1860, the obligations linked to an EUDAMED module, including Art. 87 and 88, apply six months after the Commission has published the notice that the module is functional. Until then, the corresponding provisions of Directives 90/385/EEC and 93/42/EEC on vigilance reporting continue to apply.
- **Guidance.** MDCG 2023-3 Rev. 2 (January 2025), question 21: until the vigilance module is mandatory, manufacturers and competent authorities continue to use the national reporting processes described in MDCG 2021-1 Rev. 1 and MDCG 2022-12.
- **Status as checked on 2026-11-24.** Commission Decision (EU) 2025/2371 declared four modules functional: actor registration, UDI and device registration, notified bodies and certificates, and market surveillance. According to the Commission's EUDAMED overview page, their use has been mandatory since 28 May 2026, while the vigilance module is "in development". The Commission's EUDAMED roadmap (November 2025) plans the notice for the vigilance module in Q4 2026 and mandatory use in Q2 2027, and states that this "might be updated depending on the audit results".
- **Form.** The Commission's page on PMS and vigilance reporting forms (updated 7 May 2026) makes MIR version 7.3.1 mandatory from 1 May 2026. The EU rule pack names this form; the report payload uses a pilot schema (`pms-pilot-v0`) and has not been validated against the official MIR schema.

In the pilot every channel (`EUDAMED`, `HPRA`, `MHRA_MORE`) ends in the simulator of the [EUDAMED gateway](../eudamed-gateway/README.md). The rule pack fields `eudamed_vigilance_live` and `interim_note` are documentation only; no code reads them. For production use, the EU channel must point to the national reporting route of the competent authority until the vigilance module is mandatory; see [Adapting Cohors](adapting-cohors.md) and [Regulatory requirements](regulatory-requirements.md#eudamed-and-its-gradual-roll-out). All sources with links are in [References](references.md).

## Related

- [Regulatory requirements](regulatory-requirements.md): traceability matrix from MDR article to mechanism, code and test, and the ISO 13485 view of the ledger.
- [Agent orchestration](architecture/agent-orchestration.md): case state machine, deadline clock and the order of agent calls.
- [Data architecture](architecture/data-architecture.md): ledger, hash chain and learning loop.
- [System overview](architecture/system-overview.md): components and data flows behind the nine steps.
- [Adapting Cohors](adapting-cohors.md): rule packs, production channels and other reporting duties.
- [ADR-003: Human in the loop](decisions/ADR-003-human-in-the-loop.md) and [ADR-007: Deadline clock](decisions/ADR-007-deadline-clock.md): why people and the core decide, not the agents.
- [Glossary](glossary.md): PMS, vigilance and Cohors terms.
- [Architecture concept of the PMS pilot](architecture-concept-pms-pilot.md): the original design document.
