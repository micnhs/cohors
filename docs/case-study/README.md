# Post-market surveillance with Cohors

> **Phase:** Case · **Status:** Context for all phases · **As of:** 2026-11-28

## What this page answers

- Which post-market surveillance (PMS) and vigilance obligations of the EU MDR Cohors is designed around, and what each requires.
- Who decides at each step: what an agent proposes, what the deterministic core enforces and what a person decides.
- Which sources of PMS information the MDR names, and how they reach Cohors.
- How three scenarios of a fictional implant manufacturer run through the process.
- Which assumption of the example scenario every phase shares (C-A).

Cohors is built around one process: the manufacturer's PMS system as Regulation (EU) 2017/745 (MDR) defines it. A signal is collected (Art. 83 and Annex III), assessed and, if it is a serious incident, reported within the vigilance deadlines (Art. 87). Non-serious incidents feed the trend statistics (Art. 88), and every report is followed up until the final report (Art. 89). Five roles act on the way: medical review, regulatory affairs (RA), the person responsible for regulatory compliance (PRRC), quality assurance (QA) and audit. Terms follow the [Glossary](../glossary.md). Legal provisions are short paraphrases of the [consolidated MDR of 2026-11-09 on EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:02017R0745-20261109), retrieved 2026-11-23; they are not legal text. How far the pilot supports each obligation, how it takes one case from signal to report and which PMS activities it covers: [The Cohors pilot](../pilot/README.md).

> [!IMPORTANT]
> Cohors is a prototype. It is not a medical device and has not been validated under ISO 13485 or IEC 62304. This page is not legal advice. Cases, people, clinics, the manufacturer and its products in the examples are fictional. IMDRF codes and terms, references to the MDR and MDCG guidance (paraphrased) and the MHRA and ANSM excerpts in the connector test fixtures are real public content; see [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).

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

Source: [`diagrams/process-pms-end-to-end.mmd`](../diagrams/process-pms-end-to-end.mmd). The deadlines are those of MDR Art. 87(3) to (5); the escalation level comes from [`backend/app/jobs/deadline_watch.py`](../../backend/app/jobs/deadline_watch.py).

## PMS obligations under the EU MDR

The table lists the provisions Cohors is designed around and paraphrases what each requires. How far the pilot supports each provision, and how, is in [MDR obligations in the pilot](../pilot/README.md#mdr-obligations-in-the-pilot); [Compliance traceability](../pilot/compliance-traceability.md) traces each mechanism to code and tests.

| Provision | What it requires (paraphrase) |
|---|---|
| Art. 83(1) and (2) | A PMS system for each device, proportionate to its risk class and part of the QMS. It actively and systematically gathers, records and analyses data on quality, performance and safety over the device's lifetime and leads to preventive and corrective actions. |
| Art. 83(3)(e) | Use PMS data to identify the need for preventive, corrective or field safety corrective action. |
| Art. 83(3)(h) | Use PMS data to detect and report trends under Art. 88. |
| Art. 83(3)(a) to (d), (f), (g) | Use PMS data to update the benefit-risk determination, design and labelling, clinical evaluation, the summary of safety and clinical performance, and the PMS of other devices. |
| Art. 83(4) | Implement the necessary measures and inform the competent authorities and, where applicable, the notified body. Serious incidents and FSCAs are reported under Art. 87. |
| Art. 84 and Annex III, Section 1 | A PMS plan, part of the technical documentation. It covers sources, assessment methods, indicators and thresholds, the trend method and observation period, communication, procedures and the PMCF plan. |
| Art. 85 | PMS report (PMSR) for class I devices. |
| Art. 86(1) and (2) | Periodic safety update report (PSUR) for classes IIa, IIb and III; at least annually for IIb and III. For class III and implantable devices, submitted via EUDAMED to the notified body. |
| Art. 87(1) | Report serious incidents, except expected undesirable side-effects that are documented, quantified and subject to trend reporting, and FSCAs, including those taken in third countries for devices also on the EU market. |
| Art. 87(3) to (5) | Report immediately, and at the latest 15 days after awareness for a serious incident, 2 days for an SPHT and 10 days for death or an unanticipated serious deterioration. |
| Art. 87(6) | Submit an incomplete initial report first where needed, followed by a complete report. |
| Art. 87(7) | If it is uncertain whether an incident is reportable, report within the deadline anyway. |
| Art. 87(8) | Report an FSCA before carrying it out, except in urgent cases. |
| Art. 87(9) | Periodic summary reports for similar serious incidents, if agreed with the coordinating competent authority. |
| Art. 88 | Report any statistically significant increase in frequency or severity of non-serious incidents or expected side-effects. The PMS plan sets the method and observation period. |
| Art. 89(1) | Investigate the serious incident and the devices concerned without delay, including a risk assessment and FSCA where appropriate. |
| Art. 89(5) | Provide a final report with the findings of the investigation. |
| Art. 89(8) | Inform users of an FSCA without delay through a field safety notice (FSN). Except in urgent cases, send the draft FSN to the competent authority for comments, and enter the FSN in the electronic system. |
| Art. 92 | Electronic system on vigilance and PMS, part of EUDAMED. |
| Art. 10(9)(i) to (m) | The QMS addresses PMS, communication with authorities, vigilance reporting, CAPA, and monitoring and data analysis. |
| Art. 15(3)(c) and (d) | The PRRC ensures that PMS and vigilance reporting obligations are met. |

Sources: MDR as above; MDCG 2023-3 Rev. 2 (January 2025), see [References](../references.md).

## Roles and responsibilities

Cohors maps PMS responsibilities to six application roles. The steps are those of [One case from signal to report](../pilot/README.md#one-case-from-signal-to-report) in the pilot. The full list of permissions is in the [Glossary](../glossary.md#roles-in-cohors).

| PMS responsibility | Cohors role | Acts in steps |
|---|---|---|
| Medical assessment of incidents | `MedicalReviewer` | 1, 5 |
| Regulatory assessment and reporting | `RAReviewer` | 1, 6, 7, 8 |
| Regulatory compliance under MDR Art. 15 | `PRRC` | 7 (approval) and escalations from step 4 |
| Quality assurance and change control | `QA` | 9 (precedents, gold set, change proposals) |
| Internal or external audit | `Auditor` | Read access, ledger verification |
| Technical operation | `Admin` | Settings, master data, jobs |

Medical reviewers, RA reviewers, the PRRC and administrators can enter signals. Nobody can approve a report they wrote or last edited. Closing a case as not reportable and relaxing a deadline each need a second person.

## Signal sources

Annex III, Section 1(a) of the MDR lists six groups of information a PMS plan must collect. Cohors maps them to source types ([`backend/app/schemas.py`](../../backend/app/schemas.py) l. 58, `SIGNAL_SOURCES`). How far the pilot covers each group: [Signal sources in the pilot](../pilot/README.md#signal-sources-in-the-pilot).

| Annex III source group | Cohors source type | How it arrives |
|---|---|---|
| Serious incidents, including information from PSURs, and FSCAs | `HOSPITAL`, `PATIENT`, `EUDAMED` | API, document upload (PDF, email) |
| Non-serious incidents and undesirable side-effects | `HOSPITAL`, `PATIENT` | API, document upload |
| Information from trend reporting | Trend signal (internal) | Trend statistics after each countable signal |
| Specialist or technical literature, databases and registers | `LITERATURE` | Literature connector (PubMed, Europe PMC, Crossref, ClinicalTrials.gov, openFDA): a screening agent proposes, a person decides whether to import |
| Feedback and complaints from users, distributors and importers | `HOSPITAL`, `PATIENT`, `SOCIAL_MEDIA` | API, document upload; distributor reports as in sample S11 |
| Public information about similar devices | `AUTHORITY` | FSN connector (MHRA, BfArM, HPRA, ANSM): field safety notices become review tasks, and a person forwards relevant ones to vigilance |

Internal test findings arrive as `QUALITY_TEST` and count as a confirmed source. Each source type has a baseline reliability (confirmed, credible, unverified, vague); a signal that names no device is vague. Where rule and agent disagree, the more sceptical value wins ([`backend/app/services/infogaps.py`](../../backend/app/services/infogaps.py)). Only signals from `HOSPITAL`, `PATIENT` and `EUDAMED` count towards trend rates (`COUNTABLE_SOURCES` in [`backend/app/agents/tools.py`](../../backend/app/agents/tools.py)), so literature and authority notices do not change incident rates. Connector details: [Connectors for FSN, EUDAMED and literature](../pilot/connectors.md).

## Use case: a fictional implant manufacturer

The examples come from a fictional manufacturer of cardiovascular and orthopaedic implants; all its devices are class III. Signals arrive the way they do in practice: as hospital letters, emails, PDF uploads, distributor reports, patient messages and phone notes, often incomplete or vague. The fictional sample signals are in [`samples/`](../../samples/); inject them with `python samples/inject.py --scenario <name>` (see [Sample scenarios](../../samples/SCENARIOS.md)). Three scenarios show the main paths.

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
2. Each report counts towards the PMS plan indicator for non-serious loosening of this hip system: Poisson test at a significance level of 0.05 ([`backend/app/seed_data/pms_plan_indicators.json`](../../backend/app/seed_data/pms_plan_indicators.json)), observation window one quarter, baseline eight quarters (defaults of `PmsPlanIndicator` in [`backend/app/models.py`](../../backend/app/models.py)).
3. RA generates the trend report (`POST /api/reports/trend`). For each indicator the draft lists observed rate, baseline, confidence interval and p-value, together with the PMS plan version and the version of the statistics code.
4. Whether the draft shows a statistically significant increase is decided by the test, not by the scenario. In a local run on 2026-11-24 the four hip reports alone stayed below the significance level, so the draft stated that the rates were within the limits of the PMS plan. When an indicator does breach, Cohors records a trend signal, opens a trend case with a protective deadline and returns deferred cases of the same device family to review.

Tests: `test_api.py::test_periodic_reports`, `test_rules_stats_ledger.py::test_rate_ci_and_poisson`, `test_rules_stats_ledger.py::test_cusum_alarm`.

> [!NOTE]
> **Vague and incomplete signals.** A field representative's note of a phone call names the stent but nothing else (S14), so the medical reviewer requests information. The case waits in `INFO_REQUESTED`, the deadline keeps running (Art. 87(7)), and the case returns to review when the information arrives. A social-media rumour (S08) names no device, so its source counts as vague. The reviewer can defer it, but closing it as not reportable first needs an awareness clarification by RA or the PRRC. Tests: `test_info_gaps.py::test_request_info_and_fulfilment_keep_the_deadline`, `test_samples.py::test_defer_social_media`.

## Assumptions (C-A)

Assumptions of the case. They hold for every phase; the table names the registers of later phases that use them. All registers: [phase register](../decisions/phase-register.md#assumptions-by-phase).

| ID | Assumption | Used by |
|---|---|---|
| C-A1 | Planning volume of 250,000 signals per year for the fictional manufacturer of the example scenario. It is neither measured nor a market figure. | Pilot: [P-A6](../pilot/README.md#assumptions-p-a), model cost per year in the [cost model](../pilot/installation/cost-model.md#22-assumptions). Production: [A1](../production-architecture/requirements-and-assumptions.md#13-assumptions), the sizing. |

## Related

- [Regulatory context](regulatory-context.md): EUDAMED and its gradual roll-out.
- [The Cohors pilot](../pilot/README.md): what the pilot builds, how far it supports each obligation and how it takes one case from signal to report.
- [Compliance traceability](../pilot/compliance-traceability.md): traceability matrix from MDR article to mechanism, code and test, and the ISO 13485 view of the ledger.
- [Agent orchestration](../pilot/architecture/agent-orchestration.md): case state machine, deadline clock and the order of agent calls.
- [Data architecture](../pilot/architecture/data-architecture.md): ledger, hash chain and learning loop.
- [System overview](../pilot/architecture/system-overview.md): components and data flows behind the nine steps.
- [Adapting Cohors](../adapting-cohors.md): rule packs, production channels and other reporting duties.
- [ADR-003: Human in the loop](../decisions/ADR-003-human-in-the-loop.md) and [ADR-007: Deadline clock](../decisions/ADR-007-deadline-clock.md): why people and the core decide, not the agents.
- [Glossary](../glossary.md): PMS, vigilance and Cohors terms.
- [Architecture concept of the PMS pilot](../history/architecture-concept-v0.9.md): the original design document.
