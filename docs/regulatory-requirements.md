# Regulatory requirements

## What this page answers

- Which obligations of the EU MDR, MDCG guidance and EN ISO 13485 Cohors traces to a mechanism, code and tests, and how far each is covered.
- Where vigilance reports go while the EUDAMED vigilance module is not yet mandatory.
- Why the quality management system (QMS) requirements lead to a ledger, and what a manufacturer still has to add.
- How Cohors counts reporting deadlines, and where it deviates from the guidance.

This page is the evidence behind the [post-market surveillance process](post-market-surveillance.md). For each obligation it names the provision, the Cohors mechanism, the code and the tests. MDR provisions are paraphrased from the [consolidated MDR of 2026-11-09](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:02017R0745-20261109) and vigilance guidance from [MDCG 2023-3 Rev. 2](https://health.ec.europa.eu/document/download/af1433fd-ed64-4c53-abc7-612a7f16f976_en?filename=mdcg_2023-3_en.pdf) (January 2025), both retrieved 2026-11-23. The paraphrases are not legal text. All other sources, with retrieval dates, are in [References](references.md); terms follow the [Glossary](glossary.md).

> [!IMPORTANT]
> Cohors is a prototype. It is not a medical device and has not been validated under ISO 13485 or IEC 62304; no installation, operational or performance qualification (IQ/OQ/PQ) has been performed. This page is not legal advice. **Covered** describes a software mechanism with a test, not compliance: compliance is a property of the manufacturer's QMS, in which Cohors would be one validated tool. Cases, people, clinics, the manufacturer and its products in the examples are fictional. IMDRF codes and terms, references to the MDR and MDCG guidance (paraphrased) and the MHRA and ANSM excerpts in the connector test fixtures are real public content; see [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

## How to read the matrix

| Status | Meaning |
|---|---|
| Covered | A mechanism exists in the code, and at least one automated test exercises it. Covered does not mean validated or measured with deployed models (see below). |
| Partial | Cohors drafts or supports part of the obligation. The rest stays with the manufacturer or is a known gap. |
| Out of scope | The obligation stays entirely with the manufacturer's QMS. |

- Code paths without a prefix are relative to [`backend/app/`](../backend/app/). Other paths start at the repository root.
- Tests are in [`backend/tests/`](../backend/tests/) unless their name starts with `eudamed-gateway/tests/`.
- The statuses match the obligations table on the [PMS page](post-market-surveillance.md#pms-obligations-under-the-eu-mdr). This page adds the evidence, the electronic-system provisions and the ISO 13485 view.
- The tests run with mock agents, deterministic stand-ins for the models. Results with deployed models exist for the backend of [evaluation round 2](evaluation/test-results.md#2-agent-quality-round-2-measured) (21 November 2026) and in the cleanroom follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before any human decision ([Test results §2.16](evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)). Mechanisms added on 22–23 November 2026, among them the protective deadline, the second person for closing a case as not reportable, the resolution of dissent, the SPHT check and the list of missing information, are tested with mock agents; of these, the cleanroom follow-up observed the protective deadline and the SPHT check, while the second person, the resolution of dissent and the list of missing information are not measured with deployed models.

## Traceability matrix

### Vigilance: MDR Art. 87 to 89

| Provision | Requirement (paraphrase) | Cohors mechanism | Evidence | Status |
|---|---|---|---|---|
| Art. 87(1) | Report serious incidents and field safety corrective actions (FSCAs), including FSCAs taken in third countries for devices also on the EU market. Expected side-effects that are documented, quantified and trend-reported are excluded. | Agents propose a category, the rule pack classifies, and medical and RA review decide. Expected side-effects become trend input. | Code: [`rules/__init__.py`](../backend/app/rules/__init__.py) `classify`, [`rules/packs/EU.yaml`](../backend/app/rules/packs/EU.yaml) `categories`<br>Tests: `test_rules_stats_ledger.py::test_classification_categories`, `test_samples.py::test_all_samples_match_expectations` | Covered |
| Art. 87(3) to (5) | Report at the latest 15 days after awareness, 2 days for a serious public health threat (SPHT), 10 days for death or an unanticipated serious deterioration. | The deadline clock counts from the awareness date. If the rule pack and the agents disagree, the stricter category and the shorter deadline apply. An SPHT proposed only by an agent sets a protective 2-day deadline until the medical review decides. | Code: [`rules/__init__.py`](../backend/app/rules/__init__.py) `deadline_for`, [`services/deadlines.py`](../backend/app/services/deadlines.py), [`agents/consensus.py`](../backend/app/agents/consensus.py) `resolve_conservative`<br>Tests: `test_rules_stats_ledger.py::test_deadlines_from_awareness`, `test_spht_check.py::test_rate_signal_proposal_needs_the_expert_decision`, `test_dissent_resolution.py::test_serious_dissent_is_directed_with_protective_deadline`, `test_info_gaps.py::test_awareness_basis_and_manual_correction_history` | Covered |
| Art. 87(3) to (5): "immediately" | Report immediately once a causal relationship is established or reasonably possible; the periods are outer limits. | A job checks every 15 minutes and escalates at 50, 75, 90 and 100 % of a period, from 75 % to the PRRC. Reporting before the limit remains a human duty. | Code: [`jobs/deadline_watch.py`](../backend/app/jobs/deadline_watch.py), [`infra/modules/container-job.bicep`](../infra/modules/container-job.bicep)<br>Tests: `test_api.py::test_deadline_watch_job` | Partial |
| Art. 87(3) to (5): deadline protection | A reclassification or correction must not silently extend a running period. This is a design safeguard derived from the outer limits. | Relaxing a deadline needs explicit confirmation by a second person. The fail-safe only tightens. A later awareness date is rejected; an earlier one is accepted with a justification and kept in the history. | Code: [`services/deadlines.py`](../backend/app/services/deadlines.py) `set_reporting_deadline`, [`services/reviews.py`](../backend/app/services/reviews.py)<br>Tests: `test_deadline_guard.py::test_failsafe_never_relaxes_but_still_tightens`, `test_deadline_guard.py::test_relaxation_and_not_reportable_need_a_second_person`, `test_deadline_guard.py::test_later_awareness_date_is_not_permitted` | Covered |
| Art. 87(6) | Submit an incomplete initial report first where needed, followed by a complete report. | Approving an incomplete initial report needs an explicit acknowledgement with justification. Follow-up reports complete it. | Code: [`services/submissions.py`](../backend/app/services/submissions.py) `approve_report`, `create_follow_up`<br>Tests: `test_follow_up.py::test_incomplete_mir_approval_requires_acknowledgement`, `test_follow_up.py::test_follow_up_chain_until_final_report` | Covered |
| Art. 87(7) | If it is uncertain whether an incident is reportable, report within the period anyway. | With insufficient information the 15-day deadline of `OTHER_SERIOUS_INCIDENT` keeps running. "Not reportable" is locked while an awareness question is open or answered "in doubt". | Code: [`services/deadlines.py`](../backend/app/services/deadlines.py) `INSUFFICIENT_DEFAULT`, [`services/infogaps.py`](../backend/app/services/infogaps.py) `not_reportable_lock`<br>Tests: `test_info_gaps.py::test_clarification_lock_on_not_reportable`, `test_info_gaps.py::test_request_info_and_fulfilment_keep_the_deadline` | Covered |
| Art. 87(8) | Report an FSCA before undertaking it, except in urgent cases. | RA can draft an FSCA report with a draft summary of the field safety notice (FSN). The gateway maps it, expands the affected lots and warns if an initial FSCA report has no FSN. The RA review maps an FSCA to the 15-day period, and the backend records no FSCA start date ([gap 3](#known-gaps)). | Code: [`reporting/__init__.py`](../backend/app/reporting/__init__.py), [`services/reviews.py`](../backend/app/services/reviews.py), [`eudamed-gateway/app/mapping/reports.py`](../eudamed-gateway/app/mapping/reports.py)<br>Tests: `eudamed-gateway/tests/test_mapping.py::test_fsca_expands_lots`, `eudamed-gateway/tests/test_mapping.py::test_gb_fsca_variant`, `eudamed-gateway/tests/test_api.py::test_other_report_types_acknowledged` | Partial |
| Art. 87(9) | Periodic summary reports (PSRs) for similar serious incidents, if the coordinating competent authority has agreed format, content and frequency. | The backend refuses a PSR without a recorded agreement, and the gateway rejects a PSR without an agreement reference. | Code: [`services/periodic.py`](../backend/app/services/periodic.py) `generate_psr`, [`eudamed-gateway/app/mapping/reports.py`](../eudamed-gateway/app/mapping/reports.py)<br>Tests: `eudamed-gateway/tests/test_mapping.py::test_missing_mandatory_fields_raise`; the backend refusal has no test of its own ([gap 5](#known-gaps)) | Covered |
| Art. 88(1) | Report any statistically significant increase in the frequency or severity of non-serious incidents or expected side-effects. The PMS plan sets the method and observation period. | Poisson, CUSUM and fixed-threshold tests per PMS plan indicator. A breach records a trend signal and opens a trend case, and RA drafts the trend report. The pilot indicators are illustrative; a manufacturer takes them from its own PMS plan. | Code: [`stats.py`](../backend/app/stats.py), [`services/trend.py`](../backend/app/services/trend.py), [`services/pipeline.py`](../backend/app/services/pipeline.py) `create_trend_case`, [`services/periodic.py`](../backend/app/services/periodic.py) `generate_trend_report`<br>Tests: `test_rules_stats_ledger.py::test_rate_ci_and_poisson`, `test_rules_stats_ledger.py::test_cusum_alarm`, `test_fabric_consistency.py::test_trend_breach_is_exercised`, `test_api.py::test_periodic_reports` | Covered |
| Art. 89(1) | Investigate the serious incident and the devices concerned without delay, with a risk assessment and FSCA where appropriate. | Not performed by Cohors. The follow-up chain stays open until the final report. | – | Out of scope |
| Art. 89(5) | Provide a final report with the findings of the investigation. | Follow-up chain from initial to final report. The final report closes the chain and its follow-up deadline. | Code: [`services/submissions.py`](../backend/app/services/submissions.py) `create_follow_up`, `handle_ack`<br>Tests: `test_follow_up.py::test_follow_up_chain_until_final_report` | Covered |
| Art. 89(8) | Inform users of an FSCA without delay through an FSN. Except in urgent cases, send the draft FSN to the competent authority for comments. Enter the FSN in the electronic system. | The FSCA draft carries a template FSN summary. The gateway maps an optional FSN block, which needs a summary and can be flagged as draft. The 48-hour comment window `FSN_COMMENT` is defined in the rule pack but never opened ([gap 4](#known-gaps)). | Code: [`reporting/__init__.py`](../backend/app/reporting/__init__.py), [`eudamed-gateway/app/mapping/reports.py`](../eudamed-gateway/app/mapping/reports.py)<br>Tests: `eudamed-gateway/tests/test_mapping.py::test_all_report_types_map_to_schema_valid_xml` (FSCA payload with FSN) | Partial |

### PMS system, QMS and roles

| Provision | Requirement (paraphrase) | Cohors mechanism | Evidence | Status |
|---|---|---|---|---|
| Art. 10(9)(i) to (m) | The QMS addresses the PMS system, communication with authorities and other parties, vigilance reporting, corrective and preventive action (CAPA), and monitoring, data analysis and product improvement. | Cohors supports these processes inside a QMS. It does not define or replace them. | – | Out of scope |
| Art. 10(13) | Have a system for recording and reporting incidents and FSCAs as described in Art. 87 and 88. | Cases, decisions, reports, submissions and acknowledgements are kept in ledger tables, and reports go out through the gateway. The production reporting route is missing ([gap 1](#known-gaps)). | Code: [`services/pipeline.py`](../backend/app/services/pipeline.py), [`services/submissions.py`](../backend/app/services/submissions.py), [`backend/db/schema.sql`](../backend/db/schema.sql)<br>Tests: `test_e2e.py::test_end_to_end_serious_incident` | Partial |
| Art. 15(3)(c) and (d) | The person responsible for regulatory compliance (PRRC) ensures that the PMS obligations under Art. 10(10) and the reporting obligations of Art. 87 to 91 are fulfilled. | Only the PRRC approves a report for submission, and never as its author or last editor. The deadline clock alerts the PRRC from 75 % of a period. | Code: [`services/submissions.py`](../backend/app/services/submissions.py) `approve_report`, [`jobs/deadline_watch.py`](../backend/app/jobs/deadline_watch.py)<br>Tests: `test_samples.py::test_four_eyes_prrc_author_cannot_self_approve`, `test_api.py::test_deadline_watch_job` | Covered |
| Art. 83 and 84, Annex III | PMS system and PMS plan: sources, assessment methods, indicators and thresholds, trend method and observation period, communication and procedures. | Signals are typed by source, for example hospital, patient, literature, authority or EUDAMED. PMS plan indicators are versioned data with method, significance level, baseline and window, and each trend signal records the plan version. The plan document itself is not produced. | Code: [`schemas.py`](../backend/app/schemas.py) `SIGNAL_SOURCES`, [`models.py`](../backend/app/models.py) `PmsPlanIndicator`, [`seed_data/pms_plan_indicators.json`](../backend/app/seed_data/pms_plan_indicators.json)<br>Tests: `test_fabric_consistency.py::test_trend_breach_is_exercised` | Partial |
| Art. 86(1) and (2) | Periodic safety update report (PSUR) for classes IIa, IIb and III, at least annually for IIb and III. For class III and implantable devices it goes to the notified body via the electronic system. | PSUR draft on request with exposure, incidents, trends and FSCA count. The CAPA section is a placeholder, and the benefit-risk conclusion is a draft for the PRRC. The annual `PSUR_CYCLE` deadline is defined but never opened ([gap 4](#known-gaps)). | Code: [`services/periodic.py`](../backend/app/services/periodic.py) `generate_psur`<br>Tests: `test_api.py::test_periodic_reports`, `eudamed-gateway/tests/test_mapping.py::test_all_report_types_map_to_schema_valid_xml` | Partial |

### Electronic system and EUDAMED

| Provision | Requirement (paraphrase) | Cohors mechanism | Evidence | Status |
|---|---|---|---|---|
| Art. 92 with Art. 123(3)(d) | Report through the electronic system on vigilance and PMS. Until its module is mandatory, the corresponding Directive provisions continue to apply. | Rule packs name the channel per jurisdiction and report type: EU to `EUDAMED`, IE to `HPRA`, GB and NI to `MHRA_MORE`. The gateway validates the XML against pilot schemas. In the pilot every channel ends in the simulator. | Code: [`rules/__init__.py`](../backend/app/rules/__init__.py) `channel_for`, [`eudamed-gateway/app/channels/routing.py`](../eudamed-gateway/app/channels/routing.py)<br>Tests: `test_rules_stats_ledger.py::test_channel_routing`, `eudamed-gateway/tests/test_mapping.py::test_xsd_rejects_tampered_report`, `eudamed-gateway/tests/test_api.py::test_eudamed_mir_end_to_end`, `eudamed-gateway/tests/test_api.py::test_hpra_package`, `eudamed-gateway/tests/test_api.py::test_production_mode_has_no_simulator` | Partial |
| Art. 123(3)(ec) | When submitting a PSUR, a serious incident or FSCA report or a trend report through the electronic system, also register the device in the device registration and UDI modules. Devices placed on the market under the Directives are exempt. | Before submission, the backend and the gateway check that the manufacturer's actor registration is active, the UDI-DI is in the master data and the device is registered. A missing registration of a legacy device does not block: the backend warns, and the gateway marks the check as not applicable. | Code: [`services/submissions.py`](../backend/app/services/submissions.py) `precheck`, [`eudamed-gateway/app/precheck.py`](../eudamed-gateway/app/precheck.py)<br>Tests: `test_e2e.py::test_gateway_precheck_error_lists_failed_checks` | Covered |
| Art. 120(2) and (3d) | Directive certificates stay valid within the transition if its conditions are met. For legacy devices, the MDR requirements on PMS and vigilance apply instead of the Directives. | The pre-check computes the Art. 120 extension. During the extension it warns; an expired certificate without extension is an error that blocks the submission. Art. 87(1) attaches the reporting duty to devices made available on the Union market, not to a valid certificate, so blocking a vigilance report is too strict for production ([gap 6](#known-gaps)). | Code: [`services/submissions.py`](../backend/app/services/submissions.py) `legacy_transition_extension`, `precheck`, [`eudamed-gateway/app/precheck.py`](../eudamed-gateway/app/precheck.py)<br>Tests: `test_rules_stats_ledger.py::test_legacy_certificate_precheck_art120`, `eudamed-gateway/tests/test_api.py::test_precheck_fails_for_expired_legacy_certificate`, `eudamed-gateway/tests/test_api.py::test_precheck_warns_for_legacy_certificate_with_extension` | Partial |
| Art. 31(4); Annex VI Part C, Section 5.8 | Update actor registration data within one week of a change. Update a UDI database record within 30 days of a change that does not need a new UDI-DI. | A master-data sync that changes actor or device data opens a 30-day `MASTERDATA_UPDATE` deadline. Thirty days matches the UDI rule but is too long for actor data ([gap 7](#known-gaps)). | Code: [`services/masterdata.py`](../backend/app/services/masterdata.py)<br>Tests: `test_api.py::test_master_sync` (sync only; the deadline has no test) | Partial |

### EN ISO 13485:2016

Clause numbers refer to EN ISO 13485:2016 with amendment A11:2021. The requirements are paraphrased; the standard text is not reproduced. Why the standard matters for an EU manufacturer is explained in [ISO 13485 and the ledger](#iso-13485-and-the-ledger).

| Clause | Requirement (paraphrase) | Cohors mechanism | Evidence | Status |
|---|---|---|---|---|
| 4.1.4 | Changes to QMS processes are evaluated for their effect, controlled and documented. | Change proposals for rules and prompts need review, four-eyes approval and a passed eval gate before release. Learned rules may only tighten. | Code: [`learning/proposals.py`](../backend/app/learning/proposals.py), [`learning/overlay.py`](../backend/app/learning/overlay.py)<br>Tests: `test_learning.py::test_learned_rule_only_tightens`, `test_learning.py::test_precedent_four_eyes_and_two_stage_reconciliation` | Partial |
| 4.1.6 | Software used in the QMS is validated for its intended use before first use and after changes, proportionate to risk, and the validation is recorded. | An eval gate against a frozen gold set runs before each change is released, alongside the automated tests. There is no validation package ([gap 9](#known-gaps)). | Code: [`learning/evalgate.py`](../backend/app/learning/evalgate.py)<br>Tests: `test_learning.py::test_gate_fails_on_regression` | Partial |
| 4.2.5 | Records stay legible, identifiable and retrievable, changes stay identifiable, and records are kept at least for the device lifetime or as regulations require. | Ledger tables, hash chain, digests in immutable storage and a verification endpoint. Four working tables sit outside the ledger ([gap 14](#known-gaps)), and the default retention is shorter than required ([gap 8](#known-gaps)). | Code: [`audit.py`](../backend/app/audit.py), [`backend/db/schema.sql`](../backend/db/schema.sql), [`infra/modules/storage.bicep`](../infra/modules/storage.bicep)<br>Tests: `test_rules_stats_ledger.py::test_ledger_tamper_detected` | Partial |
| 7.3.9 | Design and development changes are identified, reviewed, verified, validated and approved before they are implemented. | Concerns the manufacturer's device design. Cohors provides PMS input but does not manage design changes. | – | Out of scope |
| 8.2.1 | Gather and monitor feedback from production and post-production. The feedback is input to risk management and to product realisation or improvement. | Signal intake from documents and the API. Connectors fetch authority field safety notices and literature: notices and case reports about own devices enter the pipeline as signals, notices about similar devices of other manufacturers go to a human review, and literature hits below a confidence threshold go to manual screening. The link to risk management stays in the QMS. | Code: [`services/pipeline.py`](../backend/app/services/pipeline.py), [`connectors/`](../backend/app/connectors/)<br>Tests: `test_connectors_fsn.py::test_all_authorities_fetch_and_classify`, `test_connectors_literature.py::test_decisions_are_ledgered` | Partial |
| 8.2.2 | Handle complaints in time: receive, record, evaluate, investigate where needed, decide on reporting to authorities, and decide on corrections and corrective action. | Each signal, its assessment and the reportability decision are recorded with a justification. Investigation and product handling stay in the QMS. | Code: [`services/pipeline.py`](../backend/app/services/pipeline.py), [`services/reviews.py`](../backend/app/services/reviews.py)<br>Tests: `test_e2e.py::test_end_to_end_serious_incident` | Partial |
| 8.2.3 | Report complaints that meet the reporting criteria to the regulatory authorities, and keep records of the reports. | Rule-pack criteria, deadline clock, submission through the gateway and the acknowledgement in the ledger. | Code: [`rules/packs/EU.yaml`](../backend/app/rules/packs/EU.yaml), [`services/submissions.py`](../backend/app/services/submissions.py)<br>Tests: `eudamed-gateway/tests/test_api.py::test_eudamed_mir_end_to_end` | Partial |
| 8.3.3 | Act on nonconforming product detected after delivery, including issuing advisory notices, and keep records. | The rule pack recommends an FSCA review for an SPHT, and RA can draft an FSCA report with an FSN summary. The decision and the notice stay in the QMS. | Code: [`rules/packs/EU.yaml`](../backend/app/rules/packs/EU.yaml) `fsca_review`, [`reporting/__init__.py`](../backend/app/reporting/__init__.py)<br>Tests: `eudamed-gateway/tests/test_mapping.py::test_fsca_expands_lots` | Partial |
| 8.4 | Collect and analyse appropriate data, including feedback and trends, with statistical techniques where appropriate. | Rates with confidence intervals and Poisson and CUSUM tests per indicator, recorded with the version of the statistics code. Only the PMS data are analysed. | Code: [`stats.py`](../backend/app/stats.py), [`services/trend.py`](../backend/app/services/trend.py)<br>Tests: `test_rules_stats_ledger.py::test_rate_ci_and_poisson`, `test_rules_stats_ledger.py::test_cusum_alarm` | Partial |
| 8.5.2 and 8.5.3 | Corrective and preventive action: find causes, act, verify effectiveness and keep records. | Case and trend data can start a CAPA in the QMS. The PSUR draft has a CAPA placeholder. | – | Out of scope |

### Frameworks for orientation

These frameworks are not binding for devices placed on the EU market. They are listed because auditors of computerised systems often use them as a reference and because they show what Cohors still lacks.

| Framework and section | What it asks (paraphrase) | Cohors today | Missing |
|---|---|---|---|
| 21 CFR Part 11, §11.10(a) | Validate systems for accuracy, reliability, consistent performance and the ability to detect invalid or altered records. | Automated tests, eval gate, and ledger verification that detects altered records. | Validation package. |
| §11.10(d) | Limit system access to authorised individuals. | With `AUTH_MODE=entra`, Entra ID tokens and six application roles, checked per endpoint. In local mode (`AUTH_MODE=demo`) a request header selects the user without authentication. Calls between backend and EUDAMED gateway are authenticated in both modes, with a shared API key and signed acknowledgements. | Identity governance in the operator's tenant. |
| §11.10(e) | Secure, computer-generated, time-stamped audit trails of user actions. Changes must not obscure earlier entries, and the trail is kept as long as the records. | `audit_event` is an append-only ledger table with time, actor, role and justification. Updatable ledger tables keep every earlier version. | Retention as long as the records ([gap 8](#known-gaps)). |
| §11.10(f) | Operational checks enforce the permitted sequence of steps. | The case state machine allows only defined transitions. | – |
| §11.10(g) | Authority checks: only authorised individuals can sign, alter records or perform an operation. | Role checks per action, and four-eyes rules for approval, closing as not reportable and relaxing a deadline. | – |
| §11.50 | Signed records show the signer's name, the date and time, and the meaning of the signature. | The report PDF lists the author and the PRRC approver with date and time, marks drafts with a watermark and shows the ledger hash of the version. | Signature meaning for steps other than the approval. |
| Subpart C (§11.100 ff.) | Electronic signatures are unique to one person, and non-biometric signatures use at least two identification components. | Approval is an authenticated action, not an electronic signature. | Re-authentication at signing ([gap 10](#known-gaps)). |
| EU GMP Annex 11, Computerised Systems (2011) | Risk management, validation, audit trails, security, electronic signatures and archiving for computerised systems in GMP. | The mechanisms above. | Validation, signatures, archiving. |
| ISPE GAMP 5, Second Edition (2022) | A risk-based approach to the assurance of computerised systems. | Test suite and eval gate as building blocks. | Risk-based validation plan and report. |

### AI Act and data protection

| Provision | Requirement (paraphrase) | Cohors | Status |
|---|---|---|---|
| AI Act Art. 6(1) with Annex I, Section A | An AI system is high-risk if it is a product, or the safety component of a product, covered by the listed Union legislation and that product needs a third-party conformity assessment. Annex I, Section A lists the MDR. Applies from 2 August 2028 (Art. 113(c), as amended by Regulation (EU) 2026/1744). | Cohors is designed as QMS software for the manufacturer's PMS process, with no medical purpose for individual patients. Under this intended purpose it is neither a medical device nor its safety component. The deployer confirms the classification for its own intended purpose, including Annex III. | Out of scope |
| AI Act Art. 4 | Providers and deployers take measures to support the development of AI literacy of their staff and of other persons who operate or use AI systems on their behalf; they need not guarantee a specific level of AI literacy for any individual. The article was replaced by Regulation (EU) 2026/1744, in force since 27 July 2026; Chapter I applies from 2 February 2025 (Art. 113(a)). | Agents propose and people decide. The UI shows rationales, evidence and dissent. Training stays with the deployer. | Out of scope |
| GDPR Art. 9(1) and 9(2)(i) | Health data are a special category. Processing is allowed where it is necessary for reasons of public interest in public health, such as high standards of quality and safety of medical devices, on the basis of Union or Member State law with suitable and specific measures. | Signal text is redacted by pattern rules before any language model sees it. Scans are transcribed before that step. Cases carry a pseudonym, and precedents and gold cases must be pseudonymised. The legal basis is for the controller to document. | Partial |
| GDPR Art. 32(1)(a) and (b) | Appropriate technical measures, such as pseudonymisation and encryption, and lasting confidentiality, integrity, availability and resilience. | Pseudonymisation, Entra ID roles, Key Vault, storage without public network access or shared keys, and ledger integrity. Status per threat: [Security and compliance](architecture/security-and-compliance.md). | Partial |
| GDPR Art. 35(3)(b) | A data protection impact assessment (DPIA) is required in particular for large-scale processing of special categories of data. | Whether the processing is large-scale is for the controller to assess. No DPIA is supplied. | Out of scope |

AI Act sources: Regulation (EU) 2024/1689 as published in the Official Journal on 12 July 2024 and amended by Regulation (EU) 2026/1744 (Digital Omnibus on AI). Check EUR-Lex for later amendments before relying on the dates. GDPR: Regulation (EU) 2016/679. All retrieved 2026-11-24, see [References](references.md).

## EUDAMED and its gradual roll-out

EUDAMED is the European database on medical devices (Art. 33). It consists of several electronic systems; the one on vigilance and post-market surveillance is Art. 33(2)(f), described in Art. 92. The systems become mandatory one at a time:

1. **Audit and notice.** Once independent audits show that one or more systems are functional, the Commission informs the Medical Device Coordination Group (MDCG) and publishes a notice in the Official Journal (Art. 34(2) and (3), paragraph 2 as amended by Regulation (EU) 2024/1860).
2. **Six months later.** Under Art. 123(3)(d), as amended by Regulation (EU) 2024/1860, the obligations linked to a system, including Art. 87 to 90 for vigilance, apply six months after its notice. Until then the corresponding provisions of Directives 90/385/EEC and 93/42/EEC continue to apply.
3. **Interim route.** MDCG 2023-3 Rev. 2, question 21: until the vigilance module is mandatory, manufacturers report through the national processes described in MDCG 2021-1 Rev. 1 and MDCG 2022-12. Once it is mandatory, Art. 8 of Implementing Regulation (EU) 2021/2078 governs what happens when EUDAMED is technically unavailable.

**Status as checked on 2026-11-24.**

| EUDAMED system | Status | Source |
|---|---|---|
| Actor registration; UDI and device registration; notified bodies and certificates; market surveillance | Mandatory since 28 May 2026 | [Commission Decision (EU) 2025/2371](https://eur-lex.europa.eu/eli/dec/2025/2371/oj/eng); [EUDAMED overview](https://health.ec.europa.eu/medical-devices-eudamed/overview_en) |
| Vigilance and post-market surveillance | "In development". The roadmap of November 2025 plans the notice for Q4 2026 and mandatory use for Q2 2027, and says this "might be updated depending on the audit results". | [EUDAMED overview](https://health.ec.europa.eu/medical-devices-eudamed/overview_en); [EUDAMED roadmap](https://health.ec.europa.eu/document/download/04ce2012-97df-4dd0-8a39-d4f6993b9e16_en?filename=md_eudamed_roadmap_en.pdf) |
| Manufacturer incident report (MIR) form | Version 7.3.1 mandatory from 1 May 2026 | [PMS and vigilance reporting forms](https://health.ec.europa.eu/medical-devices-sector/new-regulations/guidance-mdcg-endorsed-documents-and-other-guidance/pmsv-reporting-forms_en), updated 7 May 2026 |

Art. 123(3)(ec) ties device registration to reports submitted through the vigilance system. Actor and device registration are already mandatory, so Cohors checks registration before every submission, although the report itself still travels the national route.

**What Cohors does today.**

- Each rule pack names a channel. The EU pack uses `EUDAMED`. The packs for Ireland (`HPRA`), Great Britain and Northern Ireland (both `MHRA_MORE`) extend the EU pack ([`backend/app/rules/packs/`](../backend/app/rules/packs/)).
- The gateway runs in one of three modes, `SIMULATOR`, `PLAYGROUND` or `PRODUCTION` (`EUDAMED_MODE`). In `PRODUCTION` the simulator endpoints are not mounted ([`eudamed-gateway/app/config.py`](../eudamed-gateway/app/config.py), [`eudamed-gateway/app/main.py`](../eudamed-gateway/app/main.py)).
- The payload follows a pilot schema (`pms-pilot-v0`) modelled on MIR 7.3.1. It has not been validated against the official schema ([gap 2](#known-gaps)).
- The rule pack fields `eudamed_vigilance_live` and `interim_note` document the interim route; no code reads them.

**What production needs.** An actor registration with a single registration number (SRN); an eDelivery AS4 access point operated by the manufacturer for machine-to-machine (M2M) exchange with EUDAMED; the official EUDAMED schemas; and, until the vigilance module is mandatory, an adapter for the national reporting route of each competent authority. See [Adapting Cohors](adapting-cohors.md) and the [gateway documentation](../eudamed-gateway/README.md).

## ISO 13485 and the ledger

### Why a certified QMS needs evidence of this kind

- **The MDR requires a QMS.** Art. 10(9) obliges every manufacturer to establish, document, implement, maintain, keep up to date and continually improve a QMS. Its letters (i) to (m) cover the PMS system, communication with authorities, vigilance reporting, CAPA, and data analysis.
- **For class III devices a notified body certifies it.** Under Art. 52(3) class III devices undergo the conformity assessment of Annex IX. The application includes the documentation of the PMS system, the post-market clinical follow-up (PMCF) plan and the procedures for the vigilance obligations of Art. 87 to 92 (Annex IX, Section 2.1). The notified body audits the QMS and issues an EU quality management system certificate (Section 2.3). In its surveillance assessments the manufacturer supplies the findings from the PMS plan and the vigilance provisions (Section 3.2).
- **EN ISO 13485 is the harmonised route.** EN ISO 13485:2016 with A11:2021 is a harmonised standard under the MDR: Implementing Decision (EU) 2021/1182 lists it as entry 10, in the wording inserted by Implementing Decision (EU) 2022/757. Checked on 2026-11-24 against the consolidated version of 2026-06-17 and the later amendment (EU) 2026/2479, which does not concern it. Under Art. 8(1), conformity with a harmonised standard gives a presumption of conformity with the requirements it covers, explicitly including QMS and PMS system requirements. A separate ISO 13485 certificate from an accredited certification body is voluntary and does not replace the notified body's certificate.
- **Introducing Cohors may be a change.** Annex IX, Section 2.4 requires the manufacturer to inform the notified body of plans for substantial changes to the QMS. Whether introducing Cohors is such a change is for the manufacturer to assess.

The auditor's question is therefore always the same: can the manufacturer show, for any report, who decided what, when, on which information and with which validated configuration, and that the record has not changed since? The ledger is Cohors' answer.

### From clause to ledger design

| Clause | What the auditor needs | Ledger design |
|---|---|---|
| 4.2.5 Records | Records that stay identifiable and retrievable, with every change identifiable. | Decisions are rows in append-only ledger tables. Updatable records such as cases, reports and deadlines keep every earlier version in a history table. |
| 4.1.6 Software validation | Evidence of which validated configuration produced an output. | The audit event of each agent run records agent and version, model and model version, prompt hash, rule-set version and knowledge-base snapshot. Eval gate runs and gold-set versions are ledger rows. |
| 4.1.4 Process changes | Controlled, documented changes to the process. | Change proposals are versioned ledger records. Shadow runs and eval gate runs are append-only. |
| 8.2.2 and 8.2.3 Complaints and reporting | Who decided on reportability, with which justification, and when the report reached the authority. | `reportability_decision`, `review_decision`, `regulatory_report`, `submission` and `deadline` are ledger tables. |
| 8.4 Data analysis | Reproducible statistics. | A trend signal records method and PMS plan version. Its audit event also records the version of the statistics code. |

### Ledger structure

Cohors uses two layers ([`backend/db/schema.sql`](../backend/db/schema.sql), [`audit.py`](../backend/app/audit.py)):

1. **SQL ledger tables** (Azure SQL Database or SQL Server 2022).
   - Append-only: `audit_event`, `reportability_decision`, `review_decision`, `ai_correction`, `eval_gate_run`, `gold_set_version`, `shadow_run`.
   - Updatable with system versioning and a history table: `case`, `regulatory_report`, `submission`, `deadline`, `case_link`, `precedent`, `change_proposal`, `gold_case`.
   - All other tables, such as master data, `signal`, `agent_assessment`, `trend_signal` and `pms_plan_indicator`, are ordinary tables. Receiving a signal, each agent run and each detected trend signal are recorded as audit events.
2. **Application hash chain** on `audit_event`. Each event stores the hash of its payload, the hash of the previous event and its own record hash. Each event records:
   - event time and type, object and case;
   - actor, actor type and role, and the status change;
   - agent name and version, model and model version, prompt hash, rule-set version and knowledge-base snapshot;
   - justification, payload and trace ID.

`GET /api/audit/verify`, available to every authenticated role including `Auditor`, checks both layers. It recomputes the hash chain, reporting mismatches as issues and forks as warnings. Then it runs the SQL ledger verification: against the digests in immutable storage if digest storage is configured, otherwise against a freshly generated digest. Local SQLite runs only the hash chain. Database digests go to the blob container `sqldbledgerdigests`, which has an immutability policy ([`infra/modules/sql-ledger-digest.bicep`](../infra/modules/sql-ledger-digest.bicep), [`infra/modules/storage.bicep`](../infra/modules/storage.bicep)).

According to [Microsoft Learn](https://learn.microsoft.com/en-us/sql/relational-databases/security/ledger/ledger-overview) (retrieved 2026-11-24), the ledger feature makes tampering *evident*, including tampering by database and cloud administrators. It does not prevent it. Digests stored outside the database in immutable storage are what make later verification possible. Details: [Data architecture](architecture/data-architecture.md#ledger).

### Retention

Art. 10(8) MDR requires the technical documentation, to which PMS documentation belongs, to be available for at least 10 years after the last device has been placed on the market, and 15 years for implantable devices. The ledger proves that records are intact; keeping them that long is a separate task. The pilot defaults are far shorter:

| Store | Pilot default | Source |
|---|---|---|
| Ledger digests (`sqldbledgerdigests`) | Immutability 365 days. The pilot policy is not locked; locking it before go-live cannot be undone. | [`infra/modules/storage.bicep`](../infra/modules/storage.bicep) |
| Evidence container | Immutability 365 days | [`infra/modules/storage.bicep`](../infra/modules/storage.bicep) |
| SQL long-term backup retention | Only with auto-pause disabled; the default auto-pause of 60 minutes leaves it off. If enabled: 12 weeks, 12 months, 10 years. | [`infra/modules/sql.bicep`](../infra/modules/sql.bicep) |
| Log Analytics | 90 days | [`infra/modules/monitoring.bicep`](../infra/modules/monitoring.bicep) |
| Key Vault | Soft delete 30 days, purge protection | [`infra/modules/keyvault.bicep`](../infra/modules/keyvault.bicep) |

### What a manufacturer still has to add

1. **Validation package**: intended use, risk-based validation plan, IQ/OQ/PQ in the manufacturer's environment, traceability from requirements to tests, and a validation report (clause 4.1.6; GAMP 5 as orientation).
2. **Electronic signatures**: re-authentication when the PRRC approves, and a defined signature meaning for each signing step.
3. **Retention**: locked immutability policies of at least 15 years for implantable devices, long-term backups on a tier without auto-pause, and an archive of ledger digests and report exports.

## How Cohors counts deadlines

MDCG 2023-3 Rev. 2 counts reporting periods in calendar days. The day of awareness is day 0, and the period begins on the following day, day 1 (questions 14 and 15). A 15-day period therefore ends with the fifteenth calendar day after awareness.

Cohors adds the period to the awareness timestamp: 15 days are 15 × 24 hours, 2 days are 48 hours ([`rules/__init__.py`](../backend/app/rules/__init__.py) `deadline_for`). The due time falls on the last calendar day of the period at the time of day of awareness, so it is never later than the end of that day. Cohors does not shift for weekends or public holidays. It counts in UTC, so a change to summer time within the period can move the due time by one hour in local time.

The awareness date defaults to the date given in the signal, otherwise the receipt time, and the case shows which basis applies. A later awareness date is rejected. An earlier one is accepted with a justification; each correction is an audit event and appears in the history (`test_info_gaps.py::test_awareness_basis_and_manual_correction_history`, `test_deadline_guard.py::test_later_awareness_date_is_not_permitted`).

| Deadline type | Period | Basis | Opened by |
|---|---|---|---|
| `SPHT` | 2 days | Art. 87(4) | Assessment or reclassification of the case ([`services/deadlines.py`](../backend/app/services/deadlines.py) `set_reporting_deadline`) |
| `DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION` | 10 days | Art. 87(5) | As above |
| `OTHER_SERIOUS_INCIDENT` | 15 days | Art. 87(3) | As above. Also the protective default when information is insufficient. |
| `FSCA` | 0 days | The rule pack cites Art. 87(1)(b); the duty to report in advance is Art. 87(8) | Not opened. The RA review maps an FSCA to `OTHER_SERIOUS_INCIDENT` ([`services/reviews.py`](../backend/app/services/reviews.py)). |
| `TREND` | 15 days | Pilot value; Art. 88 sets no period | Trend case after an indicator breach ([`services/pipeline.py`](../backend/app/services/pipeline.py) `create_trend_case`) |
| `FOLLOW_UP` | 30 days | Pilot value | Acknowledgement of a report that still owes a follow-up ([`services/submissions.py`](../backend/app/services/submissions.py) `handle_ack`) |
| `FSN_COMMENT` | 48 hours | MDCG 2023-3 Rev. 2, footnote 34: allow 48 hours, "equivalent to two weekdays" | Not opened |
| `PSUR_CYCLE` | 365 days | Art. 86(1): at least annually for class IIb and III | Not opened |
| `MASTERDATA_UPDATE` | 30 days | The rule pack cites Art. 31(4) and 29(4). Thirty days is the UDI rule of Annex VI Part C, Section 5.8; actor data need one week (Art. 31(4)). | Master-data sync that changes actor or device data ([`services/masterdata.py`](../backend/app/services/masterdata.py)) |

Source of all periods: [`rules/packs/EU.yaml`](../backend/app/rules/packs/EU.yaml), version `EU-MDR-2026.11.2`. "Immediately" in Art. 87(3) to (5) cannot be computed. Cohors escalates while a period runs; reporting before the limit stays a decision of RA and the PRRC.

## Known gaps

Each gap is a deliberate pilot limit or a finding of this review. Proposed changes to the code are tracked separately and are not part of this page.

1. **Production reporting route.** Every channel ends in the simulator. Production needs the national reporting route until the vigilance module is mandatory, and an eDelivery AS4 access point afterwards.
2. **Pilot schema.** The payload schema `pms-pilot-v0` has not been validated against the official MIR 7.3.1 schema.
3. **FSCA timing.** An FSCA gets the 15-day period, and the backend records no planned start date. Art. 87(8) requires the report before the FSCA is undertaken.
4. **Unused deadline types.** `FSN_COMMENT` and `PSUR_CYCLE` are defined but never opened. `FSN_COMMENT` counts 48 clock hours, while the guidance equates 48 hours with two weekdays.
5. **PSR refusal untested in the backend.** The refusal without an agreement is implemented in the backend but only tested in the gateway.
6. **Pre-check blocks vigilance reports.** An expired legacy certificate without extension blocks submission in the backend and the gateway. For vigilance reports the pre-check should warn and let the PRRC confirm, because the reporting duty does not depend on the certificate. Conversely, the gateway accepts a `skipPrecheck` flag intended for tests and does not restrict it by mode; the backend never sets it.
7. **Actor data period.** `MASTERDATA_UPDATE` gives 30 days for actor data; Art. 31(4) requires one week.
8. **Retention.** Digest immutability is 365 days and not locked, long-term backups are off by default and at most 10 years, and logs are kept 90 days. Implantable devices need 15 years.
9. **Validation package.** Tests and the eval gate exist; a validation plan and report for the intended use do not.
10. **Electronic signatures.** Approval is an authenticated action without re-authentication.
11. **PMS plan.** Indicators are illustrative data. The PMS plan document is the manufacturer's.
12. **AI Act.** The classification and the AI literacy measures are for the deployer to confirm.
13. **Data protection.** The legal basis and the DPIA are for the controller. Scans are transcribed before redaction, so the transcription service processes unredacted images.
14. **Working tables outside the ledger.** Agent assessments, the IMDRF codes of a case, trend signals and the links between cases and signals are ordinary tables. The audit event of an agent run hashes its output but not the evidence stored with it, a re-evaluation overwrites trend figures without an audit event, and the integrity check does not compare these tables with their audit events ([Limits](architecture/data-architecture.md#limits)).

## Related

- [Post-market surveillance with Cohors](post-market-surveillance.md): the process these requirements belong to.
- [Security and compliance](architecture/security-and-compliance.md): threat model, identities, network and data protection.
- [Data architecture](architecture/data-architecture.md#ledger): ledger tables, hash chain and digests in detail.
- [ADR-004: Ledger architecture](decisions/ADR-004-ledger-architecture.md) and [ADR-007: Deadline clock](decisions/ADR-007-deadline-clock.md): the decisions behind the ledger and the clock.
- [Adapting Cohors](adapting-cohors.md): production channels, rule packs and other reporting duties.
- [Glossary](glossary.md) and [References](references.md): terms and sources with retrieval dates.
- [API contract Eval2 / MDR Art. 87](api-contract-eval2-mdr87.md): the detailed contract for deadlines, dissent and awareness.
