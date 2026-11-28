# Operations, environments and validation

> Part of the [production architecture concept](README.md) (section 4.6). Status: concept, not implemented. As of 2026-11-27.

## What this page answers

- Which environments exist, and how does a change reach production?
- How are changes to models, prompts and agents released, and how is Cohors validated as a computerised system?
- How is round-the-clock operation organised, with which runbooks and exercises?
- What does NIS2 require, and what does the load test measure?

This section applies to both variants. Whatever concerns only one variant, such as region outage and SoR capacity, is in sections [6.5](variant-a-azure-sql.md), [7.3](variant-b-fabric-only.md) and [7.5](variant-b-fabric-only.md).

**Environments [assumption].**

| Environment | Purpose | Data | EUDAMED | PLM, ERP, satellites | Fabric capacity |
|---|---|---|---|---|---|
| Dev | Development | synthetic | Simulator | Test files | may pause |
| Test | Integration, eval gate, red teaming | synthetic or anonymised | Playground | Test systems | may pause |
| Pre-production | Validation, acceptance, load test, runbook exercises | anonymised, production-like volume | Playground | Test systems | same SKUs as production, zone-redundant; may pause outside validation and load test |
| Production | Operation | real data | production M2M connection | production systems | runs around the clock, never pauses |

- Each environment has its own subscription, its own Fabric workspaces and its own capacity, its own Foundry project, its own Agent IDs (registry per environment) and its own key vaults. The certificates of the access point and the 3rd Party Agreement apply per environment ([section 4.5](eudamed-integration.md)).
- Real data exist only in production. Pre-production receives data only in anonymised form, via an approved procedure with a data protection impact assessment (DPIA) [open].
- The simulator and test functions exist only in Dev and Test; the production build does not contain them ([section 4.5](eudamed-integration.md)).
- The non-production environments are not priced ([section 1.4](requirements-and-assumptions.md)).

**Change control and deployment.**

- **Everything as code.** Infrastructure in Bicep (including the Fabric capacity, which is an Azure resource), container images, agent definitions and prompts, rule packs and the IMDRF catalogue, policies of API Management and Azure Policy, alert rules and dashboards. Fabric items are kept in the repository via Git integration. The data contract ([`contracts/cohors-data-contract.yaml`](../../contracts/cohors-data-contract.yaml)) has its own change process: a pull request with four-eyes review by RA, QA and the data owner, a version raised by the type of change, and contract tests in CI ([section 4.1](onelake-integration.md)).
- **Path of every change.** Pull request with four-eyes review into a protected main branch. Only the pipeline deploys to pre-production and production. Changes in the portal are made only in an emergency, via break-glass access with PIM and documentation afterwards [assumption].
- **Identity of the pipeline.** Workload Identity Federation (OIDC, without stored secrets; GA†) with one identity per environment. A second person approves a deployment to production after QA has approved the change [assumption].

| Stage | Content |
|---|---|
| Build | Build the image, generate the SBOM, scan for vulnerabilities, sign with Notation; Bicep what-if; build the SQL project; unit, rule and contract tests |
| Test | Integration tests; both XSD versions against the Playground ([section 4.5](eudamed-integration.md)); eval gate |
| Pre-production | the same artefacts by digest; IQ and OQ tests; load test if the change affects load or models |
| Production | Switchover with rollback (see below) |

- **Fabric.** Fabric deployment pipelines are ruled out: a workspace in a deployment pipeline cannot block public access. Fabric items reach the workspaces via Git integration and the Fabric REST APIs, e.g. with the open-source library fabric-cicd (support status [open]). Self-hosted runners in the VNet carry this out [assumption]. Learn does not say whether Git integration works under tenant-level Private Link with public access blocked (variant B) [open].
- **Database schema.** The schema is a SQL project (A: Azure SQL; B: SQL database in Fabric via Git integration). Changes follow the expand/contract pattern: first expand, then switch over, finally remove the old parts. The deadline clock and the deadline watch keep running throughout. If an update fails with SQL database in Fabric, it must be reverted by hand in source control; every schema change therefore runs in pre-production first.
- **Ledger and hash chain.** QA reviews changes to ledger tables (A) or to the tables of the hash chain (B) separately; columns are only added there [assumption]. The schema is not rolled back automatically; a new version fixes errors.
- **Container Apps.** A new revision gets a label and 0 % of the traffic. After a smoke test via the label URL, the traffic is switched over; the old revision stays active for rollback (traffic splitting, GA†). Workers without ingress: the new revision starts, and the old one is deactivated as soon as its in-flight messages are completed. Processing is idempotent (keys in the SoR).
- **Rollback.** Containers: traffic back to the old revision. Fabric: Git revert and redeployment. Models and prompts: the last approved version, as long as the model has not been retired.

**Eval gate and approval** (rule 8 in [section 2.3](requirements-and-assumptions.md); [ADR-010](../decisions/ADR-010-model-selection-and-eval-gate.md)).

- **Triggers.** Every change to the model version, reasoning effort, agent definition, system prompt, tools or learned rules; in addition, new versions of the Content Safety API and of Agent Framework, and a new embedding model or index schema.
- **Rule packs and the IMDRF catalogue** are checked by deterministic regression tests against the gold set. The rule version stored per case identifies the resolved rule set including inherited packs, e.g. as a hash [assumption].
- **Metrics and data access.** `stats.py` stays the reference and test oracle in CI: on fixed test data, the metric tables of Gold and `stats.py` must agree under the agreed rounding rule (O77, [section 12.5](data-and-identity-change-concept.md)). The eval gate tests the correlation in the arms A, S, B and C of table T35, with criteria fixed before it runs (O82, [section 12.24](data-and-identity-change-concept.md)). A contract test checks the OneLake roles against the Gold tables (step 4 in [section 12.26](data-and-identity-change-concept.md)).

| Metric | Assessment |
|---|---|
| Missed reportable cases | critical; assessed with the upper confidence limit |
| Report category and deadline | Accuracy per category |
| IMDRF codes | exact matches and prefix matches |
| AI_FAILED rate | Share of cases without a usable agent result |
| Tokens per case, latency | against the sizing ([section 5](sizing-and-costs.md)) |
| Red-teaming suite | [Section 4.4](llm-security.md) |

- QA sets the thresholds [open]. The gate runs in Cohors' own pipeline because the CI/CD evaluation of Foundry is in preview. Approval under the four-eyes principle by QA and the head of vigilance or the PRRC [assumption]. The result goes into the validation report.
- **Model switch.** The model deployments are set to `NoAutoUpgrade`. The version then never changes by itself, but on the retirement date the deployment stops working. Under the standard lifecycle, GA models are retired 18 months after launch. After 12 months they are "Deprecated" and can only be deployed in subscriptions that have deployed this version before. Microsoft announces the retirement at least 60 days in advance and does not extend it. Consequently [assumption]:
  - A daily job reads the lifecycle status and deprecation date of each model from the Models API and raises an alert from "Legacy" or "Deprecated" onwards.
  - The switch via the eval gate begins at the latest at "Deprecated" and ends before the retirement.
  - No environment is rebuilt with a deprecated model version.
- **Agent Framework.** The version is pinned. The Python package was released in quick succession from 1.0.0 (2026-04-02) to 1.26.0 (2026-11-13). Updates are bundled, e.g. quarterly, security fixes immediately [assumption], each via the eval gate.
- **Content Safety.** The API version is pinned. A GA version is deprecated 90 days after a new GA version is released; the switch goes through the eval gate within this period.

**Computerised system validation.**

- **Basis.** ISO 13485:2016 requires software used in the quality management system to be validated before initial use and after changes, proportionate to the risk (clause 4.1.6), and records to be controlled (clause 4.2.5). The approach is risk-based, e.g. following ISO/TR 80002-2:2017. QA defines the method.

| Deliverable [assumption] | Content |
|---|---|
| Validation plan | Scope, roles, acceptance criteria |
| Requirements | from sections [2](requirements-and-assumptions.md) and [4](shared-building-blocks.md) |
| Risk analysis | including the AI risks ([section 4.4](llm-security.md)) |
| IQ | Infrastructure from code, what-if result, compliance with Azure Policy |
| OQ | Deadline calculation, deadline alarms, approval steps, gateway against the Playground |
| PQ | Gold set; trial operation in pre-production |
| Report and approval | Deviations, residual risks, approval by QA |

- **Suppliers.** Microsoft is assessed via the reports in the Service Trust Portal, e.g. on ISO/IEC 27001, SOC 2 and BSI C5. The provider of the access point is a supplier under ISO 13485, clause 7.4.
- **Agents** do not work deterministically. Validation is therefore statistical, across the whole process with human review ([ADR-003](../decisions/ADR-003-human-in-the-loop.md)), not of the individual response. The periodic review is annual [assumption]; every change is revalidated via the eval gate.

**Service lifecycle.** The platform team checks announcements, Azure Service Health and the status of the features from [section 9](ga-preview-status.md) every month, and additionally in full before go-live [assumption]. Known dates, as of 2026-11-26:

| Component | Date | Consequence for Cohors |
|---|---|---|
| Foundry Models (GA) | Retirement under the standard lifecycle 18 months after launch | Switch via the eval gate (above) |
| Foundry Workflows | Retirement 2026-12-01 | not used ([ADR-002](../decisions/ADR-002-orchestration.md)) |
| Fabric data agent tool in the Foundry Agent Service | according to Learn not supported since 2026-11-06; successor Fabric IQ tool (Preview) | not used; the investigation track uses the Data MCP ([section 12.3](data-and-identity-change-concept.md)) |
| Preview features of Content Safety, among others Groundedness Detection, Analyze Multimodal, Custom Categories (rapid) and containers | Retirement 2027-04-30 | not used |
| Data governance features of Microsoft Purview (Unified Catalog and classic data governance) | Maintenance mode until 2027-11-12; Microsoft is consolidating data governance in Fabric | not used; lineage and catalogue in Fabric ([section 4.1](onelake-integration.md)). According to Learn, labels, DLP and audit of Purview are not affected |
| GA API versions of Content Safety | 90 days after a new GA version | Switch within this period |
| Azure Managed Grafana Essential | 2027-03-31 | Standard in use |
| Registration of custom agents in Foundry governance | 2027-05-07 | not used; inventory in Agent 365 ([section 4.2](identity-and-agent-365.md)) |
| Observability SDK of Agent 365 | deprecated | OpenTelemetry distro ([section 4.2](identity-and-agent-365.md)) |
| Application Gateway v1 | retired since 2026-04-28 | v2 in use |
| Docker Content Trust in Azure Container Registry | Removal 2028-03-31 | Notation in use |
| URL ping tests of Application Insights | End 2028-09-30 | Standard tests in use |

**Round-the-clock operation.** The deadlines run in calendar days ([section 2.2](requirements-and-assumptions.md)). Therefore there are:

- a round-the-clock on-call team for platform and operations in case of Sev 0 and Sev 1 ([section 4.3](monitoring.md));
- an on-call duty of RA/PRRC for deadline alarms and acknowledgement errors;
- a round-the-clock SOC, as an in-house team or as a service provider [open];
- a **deadline export** [assumption]: every hour, the deadline watch writes the open deadlines (case ID, report type, awareness date, deadline end) to a dedicated geo-redundant blob container outside the SoR. Only RA/PRRC and the on-call team may read it. If the SoR or the deadline watch fails, RA/PRRC uses it to monitor the deadlines by hand (sections [6.5](variant-a-azure-sql.md) and [7.3](variant-b-fabric-only.md)).

**Runbooks.** No runbook stops a deadline; the deadlines keep running in every case.

| No. | Trigger | Key steps | Responsible | Section |
|---|---|---|---|---|
| 1 | Outage of the SoR or the region | Switchover depending on the variant; deadlines from the deadline export; reserve access point, if available | On-call team, RA/PRRC | [6.5](variant-a-azure-sql.md), [7.5](variant-b-fabric-only.md), [4.5](eudamed-integration.md) |
| 2 | Fabric capacity overloaded or throttled; capacity paused in production | Postpone background jobs, scale up (B: SoR capacity F32 → F64), resume a paused capacity, check freshness | On-call team, data team | [4.1](onelake-integration.md), [7.3](variant-b-fabric-only.md) |
| 3 | Acknowledgement overdue or report in state UNKNOWN | Reconcile the status via GET; do not resend blindly | RA/PRRC, on-call team | [4.5](eudamed-integration.md) |
| 4 | M2M disrupted or EUDAMED unavailable | Bulk upload from the WORM storage after a hash check; otherwise emergency procedure towards the NCA | RA/PRRC | [4.5](eudamed-integration.md) |
| 5 | Certificate or key expires or is compromised, including the EUDAMED security key | Rotate; if compromised, withdraw the permissions for backup and restore, create a new key (not a new version) in a separate vault, switch dependent services over, only then disable the old one; revoke and reissue the certificate; have the LAA regenerate the EUDAMED security key; check and re-sign the chain heads; NIS2 check | On-call team, SOC, RA/PRRC | [4](shared-building-blocks.md), [4.5](eudamed-integration.md), [6.3](variant-a-azure-sql.md) |
| 6 | Agent behaves anomalously | Emergency shutdown of the agent; its cases go to manual assessment as AI_FAILED | On-call team, vigilance | [4.4](llm-security.md), layer 3 |
| 7 | Malware scanning limit reached | Raise the limit; unscanned attachments stay blocked and go to manual review | On-call team, SOC | [4.4](llm-security.md), layer 1 |
| 8 | Token limit reached (HTTP 429 or 403) | Clarify load or misuse; increase the quota or shift load; AI_FAILED after retries | On-call team | [4.4](llm-security.md), layer 2 |
| 9 | Freshness contract violated | Label the data product, do not use it silently ([ADR-005](../decisions/ADR-005-fabric-onelake-extension.md), D5); repair the source or mirroring | Data team | [4.1](onelake-integration.md) |
| 10 | Prompt Shields hit or other security incident | Triage in Sentinel, playbooks; emergency shutdown if needed; NIS2 check | SOC | [4.4](llm-security.md), NIS2 (below) |
| 11 | Heartbeat of the deadline watch missing | Recover the deadline watch; until then, deadlines by hand from the deadline export | On-call team, RA/PRRC | [4.3](monitoring.md) |
| 12 | Gold unavailable | Label the affected Gold data products and do not use them silently ([ADR-005](../decisions/ADR-005-fabric-onelake-extension.md), D5); repair the materialization or its source; without current exposure, the rate criterion of a case counts as not evaluated, never as not met (O106); the emergency runbook, including how long a trend evaluation may wait for Gold, is open (O105) | Data team, on-call team, RA, QA | [4.1](onelake-integration.md), [12.5](data-and-identity-change-concept.md) |

**Exercises [assumption].** The results go into the validation as evidence.

| Frequency | Exercise |
|---|---|
| monthly | Alarm chain through to the on-call team and RA/PRRC |
| quarterly | one runbook in rotation, including the bulk upload in the Playground |
| half-yearly | Region switchover with deadline alarms during the switchover (sections [6.5](variant-a-azure-sql.md) and [7.5](variant-b-fabric-only.md)) |
| annually | Restore from the WORM storage with hash check, NIS2 exercise, key rotation |

**NIS2.**

- **Classification.** Manufacturers of medical devices fall under Annex II, point 5(a) of Directive (EU) 2022/2555. The Directive applies to them from medium enterprise size upwards (Art. 2(1)), and they are important entities (Art. 3(2)). In Germany, the BSI Act (BSIG) applies as amended by the German NIS2 Implementation Act (NIS2UmsuCG) of 2025-12-02 (BGBl. 2025 I No. 301, in force since 2025-12-06): Annex 2, No. 5.1.1 and § 28(2) No. 3 (assumption A11).
- **Risk management (§ 30 BSIG).** The measures must be documented (para. 1). Minimum content under para. 2 and the implementation in Cohors:

| No. | Measure (abridged) | Implementation in Cohors |
|---|---|---|
| 1 | Risk analysis, security concepts | Threat model and protection layers ([section 4.4](llm-security.md)) |
| 2 | Handling of security incidents | Sentinel, SOC, playbooks, runbooks |
| 3 | Business continuity, backup, recovery, crisis management | Sections [6.5](variant-a-azure-sql.md) and [7.5](variant-b-fabric-only.md), WORM storage, exercises |
| 4 | Supply chain security | Assessment of Microsoft and of the provider of the access point; SBOM, signed images |
| 5 | Acquisition, development and maintenance, handling of vulnerabilities | Pipeline with four-eyes review, scans, Defender for Cloud |
| 6 | Assessing effectiveness | Exercises, red-teaming suite in the eval gate, recommendations of Defender for Cloud |
| 7 | Training and awareness | Training of the on-call team, RA/PRRC and business roles [assumption] |
| 8 | Cryptography | Key Vault Premium with HSM-protected keys, TLS and mTLS |
| 9 | Personnel security, access control, IT management | Entra ID, PIM, access reviews, registry in Agent 365 |
| 10 | Multi-factor authentication, secured communication | Conditional Access with MFA; secured emergency channel of the on-call team [assumption] |

- **Reporting obligation (§ 32 BSIG).** Significant security incidents go to the joint reporting office of BSI and BBK:
  - early warning without undue delay, at the latest 24 hours after becoming aware;
  - incident notification at the latest 72 hours after becoming aware;
  - final report at the latest one month after the incident notification; if the incident is ongoing, a progress report instead.
  - The obligation applies at the earliest from the establishment of the reporting route. The organisation defines the reporting route and roles [open].
- **Registration (§ 33 BSIG).** At the latest three months after the company qualifies as an important entity. The organisation does this, not Cohors.
- **Separate processes.** NIS2 reports run separately from vigilance; a cyber incident does not stop any deadline under the MDR. The controller reports personal data breaches under GDPR Art. 33 to the supervisory authority without undue delay and, where feasible, within 72 hours, supported by the data protection officer.

**Load test [assumption].**

- **Profile.** Peak hour in year 6 with 815 cases plus 25 % headroom, i.e. about 1,019 cases per hour. In addition, a 24-hour run with the peak day of year 6, about 5,431 cases (2,700 × 2.0114; [section 5](sizing-and-costs.md)).
- **Environment.** Pre-production with real models on test deployments with a production-equivalent quota. According to [section 5](sizing-and-costs.md), the model costs are about €0.39 per case.
- **Metrics.** Processing time p95 ≤ 15 minutes; deadline alarm ≤ 1 minute under load; replicas as in [section 5](sizing-and-costs.md); capacity utilisation below 80 % without throttling; probe p99 ≤ 2 seconds.
- **Decisions.** The load test sets the WAF thresholds. It clarifies whether `llm-token-limit` captures the consumption of the Responses calls, whether `llm-content-safety` is used, and whether standard quota (TPM) or provisioned throughput (PTU) is chosen (sections [4.4](llm-security.md) and [5](sizing-and-costs.md)).
- **Variant B** is additionally tested under deliberate throttling of the SoR capacity; this is an exit criterion (sections [7.3](variant-b-fabric-only.md) and [7.7](variant-b-fabric-only.md)).

**Open in this section** (collected in [section 10](open-points.md)):

- Method and thresholds of the eval gate.
- Support status of fabric-cicd; Git integration under tenant-level Private Link with public access blocked (variant B).
- Timely availability of successor models as Data Zone Standard (EU), so that the eval gate is completed before the retirement.
- SOC model; organisation of the round-the-clock on-call duty of RA/PRRC.
- NIS2 reporting route and roles.
- Anonymisation procedure for pre-production with a data protection impact assessment.
- Load profile and headroom of the load test.
- Emergency runbook for a Gold outage, including how long a trend evaluation may wait for Gold.

## Related

- [Monitoring](monitoring.md)
- [Security against prompt injection and other LLM risks](llm-security.md)
- [EUDAMED integration](eudamed-integration.md)
- [Variant A: Azure SQL as system of record](variant-a-azure-sql.md)
- [Variant B: Fabric-only solution](variant-b-fabric-only.md)
- [Regulatory requirements](../regulatory-requirements.md)
