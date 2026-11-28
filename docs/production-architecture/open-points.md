# Open points

> Part of the [production architecture concept](README.md) (section 10). Status: concept, not implemented. As of 2026-11-28.

## What this page answers

- Which points does the concept leave open, and which of them are the most important?
- Who clarifies or decides each point, and which sections describe it?
- In which order are the points clarified before the go-live and before the start of the EUDAMED route?

This section collects all places that the document marks with [open] and all "Open in this section" lists; duplicate points are merged. Each row names who clarifies or decides the point and the sections in which it is described. The numbers O1 to O121 serve for reference only. Points that concerned only the rejected design variant stay as rows marked "Not applicable since ADR-013", so that the numbers stay stable; their original wording is archived in [extracts](../rejected-designs/fabric-only/extracts.md) ([ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md)). Once a point is clarified, the result is added with source and date in the affected section, and the [open] marker is removed there.

**Most important points ([section 0](README.md)).** Date of the EUDAMED vigilance module (O13), operating location and certificate of the AS4 access point (O17, O18), EUDAMED retry and duplicate rules (O19, O20), ledger on Hyperscale (O59), `sp_wait_for_database_copy_sync` on Hyperscale (O60), licence requirements for Agent 365 (O8) and region (O10).

**Sequence.** Points are clarified before the go-live unless the row names a different time. The three conditions before the go-live ([section 6.9](target-architecture.md)) are O59, O60 and O10. O16 to O24 are excepted: they concern only the EUDAMED route and are clarified before it starts, at the latest by the mandatory date of the vigilance module (O13); the route to the NCA does not need them. O41 is no condition for the go-live: without the approval, the ledger digests stay in the immutable storage ([ADR-014](../decisions/ADR-014-sql-ledger-for-tamper-evidence.md)). The points of the data and identity change (section 10.12) are clarified before the implementation step that names them ([section 12.15](data-and-identity-change-concept.md)); O88 is decided after the change concept is completed and on its basis.

**Terms.** "Clarifies or decides" names a role, a query or a test. The eval gate and the load test are described in [section 4.6](operations-and-validation.md), the acceptance tests before go-live in [section 6.9](target-architecture.md), and the region switch exercise and the restore tests in [section 6.5](target-architecture.md).

## 10.1 Law, organisation and licences

| No. | Open point | Clarifies or decides | Section |
|---|---|---|---|
| O1 | Whether and how Regulation (EEC, Euratom) No. 1182/71 applies to the 2-day deadline; regardless of this, reporting follows the operational deadline | Legal department, RA | [2.2](requirements-and-assumptions.md) |
| O2 | Retention of the vigilance records; as for the technical documentation, 15 years are applied [assumption] | RA, legal department | [2.1](requirements-and-assumptions.md) |
| O3 | NIS2 reporting route under § 32 BSIG and roles (A11) | Legal department, security organisation | [4.6](operations-and-validation.md) |
| O4 | Round-the-clock SOC, as an in-house team or as a service provider | Security organisation | [4.6](operations-and-validation.md) |
| O5 | Organisation of round-the-clock on-call duty of RA/PRRC for deadline alarms and acknowledgement errors | RA/PRRC, business unit | [2.2](requirements-and-assumptions.md), [4.6](operations-and-validation.md) |
| O6 | Data protection impact assessment (DPIA, GDPR Art. 35) for the pseudonymisation before prompts with the mapping in the SoR and for the telemetry to Agent 365, also covering the case where `a365LoggingEnabled=false` does not take effect (EU Data Boundary, retention 30 days) | Controller, with the advice of the data protection officer | [4.2](identity-and-agent-365.md), [4.4](llm-security.md), [9](ga-preview-status.md) |
| O7 | Approved procedure by which pre-production receives anonymised data, including a data protection impact assessment | Controller, with the advice of the data protection officer; QA | [4.6](operations-and-validation.md) |
| O8 | Licence requirements and licence costs for Agent 365; licensing is per user, not per agent | Procurement, tenant administration | [4.2](identity-and-agent-365.md) |
| O9 | Additional licences from the source system vendors for replication services | Procurement with the owners of the source systems | [4.1](onelake-integration.md) |

## 10.2 Region (A3)

| No. | Open point | Clarifies or decides | Section |
|---|---|---|---|
| O10 | Region pair with primary and secondary region. Checklist: models as Data Zone Standard (EU), capacity of AI Search, premium-series for Hyperscale, Fabric features, target of the Log Analytics workspace replication (in the Europe region group, not Sweden South); in addition, the home region of the tenant with the metadata of the VNet Data Gateway and with Data Engineering for Spark | Architecture board | [1.3](requirements-and-assumptions.md), [6.4](target-architecture.md), [6.5](target-architecture.md), [6.7](target-architecture.md) |
| O11 | Backup of Key Vault: according to Learn, restore only within the same subscription and geography. If the secondary region lies in a different geography, key access and disaster recovery must be redefined | Architecture board, security organisation | [1.3](requirements-and-assumptions.md), [4](shared-building-blocks.md), [6.5](target-architecture.md), [6.7](target-architecture.md) |
| O12 | Region of the Content Safety resource if Germany West Central becomes the primary region (then Sweden Central or West Europe), and region of PII detection (Azure Language) | Architecture board | [4.4](llm-security.md) |

## 10.3 Reporting routes, EUDAMED and AS4 access point

| No. | Open point | Clarifies or decides | Section |
|---|---|---|---|
| O13 | Mandatory date of the vigilance module: six months after the notice under MDR Art. 34(3). As of the retrieval on 2026-11-24, no notice could be found in the Official Journal; the Commission's timeline gives Q4 2026 for the notice and Q2 2027 for the obligation | European Commission; RA monitors the Official Journal | [4.5](eudamed-integration.md) |
| O14 | Channel per NCA for the MIR form and required national routes | RA | [3](system-context.md), [4.5](eudamed-integration.md) |
| O15 | Legally decisive time of the report per channel, for EUDAMED: sending, AS4 receipt or business acknowledgement | RA/PRRC | [4.5](eudamed-integration.md) |
| O16 | Emergency procedure for reports when EUDAMED is not available | European Commission and NCAs; RA implements it | [4.5](eudamed-integration.md) |
| O17 | Operating location of the access point: does operation in Azure or at a service provider meet the requirement "on specific hardware on premises"? | Query to DIGIT and SANTE | [4](shared-building-blocks.md), [4.5](eudamed-integration.md) |
| O18 | Certificate type and issuer | Query to DIGIT | [4.5](eudamed-integration.md) |
| O19 | PMode: push or pull, parameters for retries and duplicate detection ("implementation-dependent" in the eDelivery AS4 1.15 profile), required algorithms and their fit with the AS4 product | Query to DIGIT; IT architecture | [4.5](eudamed-integration.md) |
| O20 | EUDAMED rules on duplicate messageIDs, retries, timeouts and message sizes | Query to DIGIT | [4.5](eudamed-integration.md) |
| O21 | Threshold for the alert when the business acknowledgement is missing; EUDAMED publishes no commitment | RA/PRRC, operations | [4.3](monitoring.md), [4.5](eudamed-integration.md) |
| O22 | Mapping of follow-up and final reports to dossier actions, transition of a dossier to "Submitted", search criteria of GET | Query to DIGIT; IT architecture | [4.5](eudamed-integration.md) |
| O23 | Integration of the access point's key (key operations in Key Vault or a local keystore, depending on the AS4 product) and region of the access point (A3) | IT architecture, security organisation | [4.5](eudamed-integration.md) |
| O24 | Second access point as a backup; an economic operator may have up to two | Query to DIGIT | [4.5](eudamed-integration.md), [6.5](target-architecture.md) |
| O25 | Procedure for a failed pre-check before sending; a failure does not stop any deadline, Cohors escalates immediately to RA/PRRC | RA/PRRC | [4.5](eudamed-integration.md) |

## 10.4 Integration via OneLake

| No. | Open point | Clarifies or decides | Section |
|---|---|---|---|
| O26 | Not applicable since [ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md); the text concerned the rejected design variant and is archived in [extracts](../rejected-designs/fabric-only/extracts.md#open-points-o26-and-o27). | – | – |
| O27 | Not applicable since [ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md); the text concerned the rejected design variant and is archived in [extracts](../rejected-designs/fabric-only/extracts.md#open-points-o26-and-o27). | – | – |
| O28 | Replaced by O79 (section 10.12). Previously: Direct Lake via the Managed Private Endpoint from the "Analytics" workspace to the "Integration" workspace | see O79 | [6.4](target-architecture.md), [12.6](data-and-identity-change-concept.md) |
| O29 | Switching the mirroring connection to the second VNet Data Gateway after a failover | Region switch exercise | [6.4](target-architecture.md) |

## 10.5 Agents, models and Agent 365

| No. | Open point | Clarifies or decides | Section |
|---|---|---|---|
| O30 | Access reviews for agents via access packages; the licensing overview of Entra ID Governance does not list them as an agent feature | Tenant administration; acceptance test | [4.2](identity-and-agent-365.md), [9](ga-preview-status.md) |
| O31 | Availability of each model in the Agent Service with the required reasoning level | Eval gate per model profile | [4.2](identity-and-agent-365.md) |
| O32 | Microsoft OpenTelemetry Distro without an explicit GA statement; the fallback is the Azure Monitor OpenTelemetry Distro | Platform team before go-live | [4.2](identity-and-agent-365.md), [9](ga-preview-status.md) |
| O33 | MCP tools in the Foundry Agent Service without a preview option. Met for REST API v1 on 2026-11-26: its examples contain no preview option ([section 9](ga-preview-status.md), point 10). O33 therefore no longer blocks stage 2 of the Data MCP; it does not release stage 2 either (O88) | Platform team per release | [4.2](identity-and-agent-365.md), [9](ga-preview-status.md), [12.7](data-and-identity-change-concept.md) |
| O34 | AI Search in the secondary region; Entra Agent IDs of the standby agents | Architecture board (A3); region switch exercise | [6.5](target-architecture.md), [6.7](target-architecture.md) |
| O35 | Timely availability of successor models as Data Zone Standard (EU), so that the eval gate is completed before the retirement | Platform team; eval gate | [4.6](operations-and-validation.md) |

## 10.6 Security, keys and network

| No. | Open point | Clarifies or decides | Section |
|---|---|---|---|
| O36 | Content filter set to Off for outputs: only with approved "modified Guardrails" and after the eval gate has measured the false blocks on a medical corpus | Eval gate; approval by Microsoft | [4.4](llm-security.md) |
| O37 | Use of `llm-content-safety` in API Management as an additional layer | Load test | [4.4](llm-security.md) |
| O38 | Token overhead and effect of spotlighting on quality | Eval gate | [4.4](llm-security.md) |
| O39 | Method and thresholds of the eval gate, including the red-teaming suite | QA | [4.4](llm-security.md), [4.6](operations-and-validation.md) |
| O40 | Not applicable since [ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md); the text concerned the rejected design variant and is archived in [extracts](../rejected-designs/fabric-only/extracts.md#open-points-o40-to-o44). | – | – |
| O41 | Approval of the public endpoint of Azure Confidential Ledger as the storage location of the ledger digests; it would be the only exception to "no public access". Without the approval, the digests stay in the immutable storage ([ADR-014](../decisions/ADR-014-sql-ledger-for-tamper-evidence.md)) | Security organisation | [6.3](target-architecture.md) |
| O42 | Not applicable since [ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md); the text concerned the rejected design variant and is archived in [extracts](../rejected-designs/fabric-only/extracts.md#open-points-o40-to-o44). | – | – |
| O43 | Not applicable since [ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md); the text concerned the rejected design variant and is archived in [extracts](../rejected-designs/fabric-only/extracts.md#open-points-o40-to-o44). | – | – |
| O44 | Not applicable since [ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md); the text concerned the rejected design variant and is archived in [extracts](../rejected-designs/fabric-only/extracts.md#open-points-o40-to-o44). | – | – |

## 10.7 Operations, monitoring and deployment

| No. | Open point | Clarifies or decides | Section |
|---|---|---|---|
| O45 | Whether `llm-token-limit` can read the token consumption of the Responses calls of the Agent Service | Load test | [4.4](llm-security.md) |
| O46 | Not applicable since [ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md); the text concerned the rejected design variant and is archived in [extracts](../rejected-designs/fabric-only/extracts.md#open-points-o46-and-o48). | – | – |
| O47 | Support status of fabric-cicd | Platform team; query to Microsoft | [4.6](operations-and-validation.md), [9](ga-preview-status.md) |
| O48 | Not applicable since [ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md); the text concerned the rejected design variant and is archived in [extracts](../rejected-designs/fabric-only/extracts.md#open-points-o46-and-o48). | – | – |
| O49 | Load profile and headroom of the load test | Business unit, operations | [4.6](operations-and-validation.md) |

## 10.8 Sizing, quotas and costs

| No. | Open point | Clarifies or decides | Section |
|---|---|---|---|
| O50 | Tier 3 or an approved quota increase for gpt-6.1-sol from year 1; Data Zone quota per model; whether Foundry already tracks the quota for gpt-6.x per subscription | Platform team; request to Microsoft | [5.3](sizing-and-costs.md) |
| O51 | Usage tier for gpt-6.x (Learn gives no value); consumption of the same model by other applications in the tenant | Query to Microsoft; tenant administration | [5.3](sizing-and-costs.md) |
| O52 | Data Zone Standard or provisioned throughput for gpt-6.1-sol and its price; provisioned throughput is not priced in | Load test; procurement | [5.3](sizing-and-costs.md) |
| O53 | Production-equivalent quota in the pre-production subscription | Platform team; request to Microsoft | [5.3](sizing-and-costs.md) |
| O54 | Token profile of production and cache share (A8); [table T4](sizing-and-costs.md) calculates without the cache discount | Eval gate, load test | [5.4](sizing-and-costs.md) |
| O55 | Measure for the vector storage of AI Search from 70 % fill level: second partition, quantisation or fewer dimensions, optionally a time window for the similarity index. Each measure passes through the eval gate with a renewed check of SIMILAR_CASE at 0.80 and above | Architecture board; QA for the time window; eval gate | [5.5](sizing-and-costs.md) |
| O56 | Upper limit of the replicas (16 planned; the load profile of the load test would need 20 at a utilisation of at most 75 %), lower and upper limit of the nodes and time for scaling up during bursts | Load test | [5.2](sizing-and-costs.md) |
| O57 | Messaging units of Service Bus and units of API Management | Load test | [5.6](sizing-and-costs.md) |
| O58 | Separate billing of the Guardrails at Content Safety prices for the deployments used | Query to Microsoft before go-live | [4.4](llm-security.md) |

## 10.9 Disaster recovery and tamper evidence

| No. | Open point | Clarifies or decides | Section |
|---|---|---|---|
| O59 | Ledger on Hyperscale: automatic digests and `sp_verify_database_ledger_from_digest_storage`; if the result is negative, the fallback from [section 6.3](target-architecture.md) applies | Acceptance test (condition 1 in [section 6.9](target-architecture.md)) | [6.3](target-architecture.md), [6.9](target-architecture.md), [9](ga-preview-status.md) |
| O60 | Effect of `sp_wait_for_database_copy_sync` on Hyperscale for intake, approval, acknowledgement and send attempt | Acceptance test (condition 2 in [section 6.9](target-architecture.md)) | [6.5](target-architecture.md), [6.9](target-architecture.md) |
| O61 | Behaviour of the ledger when the digest storage is not reachable | Acceptance test; query to Microsoft | [6.5](target-architecture.md), [6.7](target-architecture.md) |
| O62 | Replication of scheduled messages in the geo-replication of Service Bus; the deadline path does not depend on it | Region switch exercise | [6.5](target-architecture.md) |
| O63 | Switchover of the entry points Application Gateway and API Management: DNS with a short TTL or Traffic Manager | IT architecture | [6.5](target-architecture.md) |
| O64 | GZRS for the working account with the attachments | Architecture board | [6.5](target-architecture.md) |
| O65 | Copy of the deadline export outside Azure as protection against an outage of both regions; it contains no health data | RA/PRRC, operations | [6.5](target-architecture.md) |

## 10.10 Capacity, disaster recovery and archive (not applicable since ADR-013)

| No. | Open point | Clarifies or decides | Section |
|---|---|---|---|
| O66 | Not applicable since [ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md); the text concerned the rejected design variant and is archived in [extracts](../rejected-designs/fabric-only/extracts.md#open-points-o66-to-o72). | – | – |
| O67 | Not applicable since [ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md); the text concerned the rejected design variant and is archived in [extracts](../rejected-designs/fabric-only/extracts.md#open-points-o66-to-o72). | – | – |
| O68 | Not applicable since [ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md); the text concerned the rejected design variant and is archived in [extracts](../rejected-designs/fabric-only/extracts.md#open-points-o66-to-o72). | – | – |
| O69 | Not applicable since [ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md); the text concerned the rejected design variant and is archived in [extracts](../rejected-designs/fabric-only/extracts.md#open-points-o66-to-o72). | – | – |
| O70 | Not applicable since [ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md); the text concerned the rejected design variant and is archived in [extracts](../rejected-designs/fabric-only/extracts.md#open-points-o66-to-o72). | – | – |
| O71 | Not applicable since [ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md); the text concerned the rejected design variant and is archived in [extracts](../rejected-designs/fabric-only/extracts.md#open-points-o66-to-o72). | – | – |
| O72 | Not applicable since [ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md); the text concerned the rejected design variant and is archived in [extracts](../rejected-designs/fabric-only/extracts.md#open-points-o66-to-o72). | – | – |

## 10.11 Migration (not applicable since ADR-013)

| No. | Open point | Clarifies or decides | Section |
|---|---|---|---|
| O73 | Not applicable since [ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md); the text concerned the rejected design variant and is archived in [extracts](../rejected-designs/fabric-only/extracts.md#open-points-o73-to-o76). | – | – |
| O74 | Not applicable since [ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md); the text concerned the rejected design variant and is archived in [extracts](../rejected-designs/fabric-only/extracts.md#open-points-o73-to-o76). | – | – |
| O75 | Not applicable since [ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md); the text concerned the rejected design variant and is archived in [extracts](../rejected-designs/fabric-only/extracts.md#open-points-o73-to-o76). | – | – |
| O76 | Not applicable since [ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md); the text concerned the rejected design variant and is archived in [extracts](../rejected-designs/fabric-only/extracts.md#open-points-o73-to-o76). | – | – |

## 10.12 Data and identity change

From the [data and identity change concept](data-and-identity-change-concept.md) (section 12). O77 to O87 come from the review on which the change concept is based; O88 to O91 were added with the change concept. O92 to O120 come from addendum 1 (section 12.27); O121 was added with its merge. O105, O106 and O110 are go-live prerequisites; DI13 closed O107, and O108 no longer applies.

| No. | Open point | Clarifies or decides | Section |
|---|---|---|---|
| O77 | Rounding rule and method version of the metrics under MDR Art. 88; in the pilot, Python and DAX differ for ties | RA, QA | [4.1](onelake-integration.md), [4.6](operations-and-validation.md), [12.5](data-and-identity-change-concept.md) |
| O78 | Materialized lake views or notebooks per metric table; refresh cadence per data product; compute load on F64; refresh path under Workspace Private Link, where the refresh of materialized lake views is in preview | Data platform team; load test | [4.1](onelake-integration.md), [5.6](sizing-and-costs.md), [9](ga-preview-status.md), [12.6](data-and-identity-change-concept.md) |
| O79 | Direct Lake on OneLake from the "Analytics" workspace via a shortcut to Gold under Workspace Private Link; replaces O28 | Acceptance test | [4.1](onelake-integration.md), [6.4](target-architecture.md), [12.6](data-and-identity-change-concept.md) |
| O80 | OneLake security in user identity mode with managed identities as role members (Learn does not state whether they can be members); time of the switch; the security sync fails if the lakehouse owner is a service principal, and OneLake security isn't applied to the SQL analytics endpoint unless the owner is Admin, Member or Contributor of the workspace | Data platform team; test before go-live | [4.1](onelake-integration.md), [4.2](identity-and-agent-365.md), [12.6](data-and-identity-change-concept.md), [12.7](data-and-identity-change-concept.md) |
| O81 | Business acceptance of the tool contract of the Data MCP (parameters, limits, budget, case scope) and of contract v1 | RA, QA, architecture board | [4.1](onelake-integration.md), [4.2](identity-and-agent-365.md), [12.3](data-and-identity-change-concept.md), [12.4](data-and-identity-change-concept.md) |
| O82 | Criteria of the A/B test for correlation in the evaluation gate, fixed before it runs: pair precision, the tolerance by which recall may drop, the minimum number of true pairs with structural context, the test procedure and no increase in ratings that are too lax; costs and number of queries are recorded. "Recall not lower" alone isn't a criterion. The evaluation gate of section 12.24 tests the arms A, S, B and C with tables T35 to T37. Measurement of round 2, before the 0.80 threshold (O90): pair precision 27.3 % (35 of 128, 95 % confidence interval 19.8–35.9 %), recall 97.2 % (35 of 36, 95 % confidence interval 85.5–99.9 %), both exact; one more missed pair gives 94.4 % [pilot measurement] | QA; evaluation gate in step 6 of section 12.15 | [4.2](identity-and-agent-365.md), [4.6](operations-and-validation.md), [12.1](data-and-identity-change-concept.md), [12.10](data-and-identity-change-concept.md), [12.15](data-and-identity-change-concept.md), [12.24](data-and-identity-change-concept.md) |
| O83 | Stage 2: MCP connection with sign-in via the Agent ID in the Standard Setup with its own virtual network; reachability of the dedicated MCP subnet | Platform team; acceptance test | [4.2](identity-and-agent-365.md), [6.4](target-architecture.md), [12.7](data-and-identity-change-concept.md) |
| O84 | Trust tier per field, above all for free text from PLM, QMS and LIMS; false-block rate for T1 in German | Data owners, security organisation; eval gate | [4.1](onelake-integration.md), [4.4](llm-security.md), [12.8](data-and-identity-change-concept.md) |
| O85 | Review of the Fabric IQ tool: GA, sign-in with the Agent ID without a person, no processing outside the compliance boundary, private reachability | Architecture board, every six months | [4.2](identity-and-agent-365.md), [9](ga-preview-status.md), [12.9](data-and-identity-change-concept.md) |
| O86 | Data Agent for business units: sources, instructions and example questions from the data contract; capacity in the same region | Business units, data platform team | [4.1](onelake-integration.md), [12.9](data-and-identity-change-concept.md) |
| O87 | Storage of the query results as evidence (SoR or WORM storage), retention and volume | Architecture board, data protection | [4.1](onelake-integration.md), [4.3](monitoring.md), [5.5](sizing-and-costs.md), [12.3](data-and-identity-change-concept.md) |
| O88 | Whether agents use MCP servers directly or only through the case worker; this also covers live access to satellite systems and write access. Release of stage 2 of the Data MCP | Decision owner, after the change concept is completed and on its basis | [4.2](identity-and-agent-365.md), [12.7](data-and-identity-change-concept.md), [12.12](data-and-identity-change-concept.md) |
| O89 | Data protection impact assessment (DPIA, GDPR Art. 35) for the Data MCP: audit with case reference and stored query results | Controller, with the advice of the data protection officer; before step 5 of section 12.15 | [12.3](data-and-identity-change-concept.md), [12.12](data-and-identity-change-concept.md), [12.15](data-and-identity-change-concept.md) |
| O90 | New baseline for correlation with the display threshold of 0.80 for SIMILAR_CASE links: the pair precision of 27.3 % was measured before the threshold was introduced. In round 2, 5 of 83 links below 0.80 were correct; with the threshold, 30 of 36 links would be correct (83.3 %), estimated on the data from which the threshold was chosen and therefore not independent ([test results](../evaluation/test-results.md)) [pilot measurement] | QA; evaluation gate in step 6 of section 12.15, before the A/B comparison | [12.1](data-and-identity-change-concept.md), [12.10](data-and-identity-change-concept.md), [12.15](data-and-identity-change-concept.md) |
| O91 | Ontology experience of the pilot ontology `PmsOntology`: according to Learn, the previous ontology experience retires on 2027-01-31; which experience `PmsOntology` uses decides whether the pilot ontology can stay until the review O85 ([pilot change plan](../pilot-change-plan-data-and-identity.md)) [pilot state] | Data platform team; before 2027-01-31 | [9](ga-preview-status.md), [12.9](data-and-identity-change-concept.md) |
| O92 | Structural check: checks K1 to K7, result values, which LINKs reach the reviewer, owner of the method version | RA, QA | [12.19](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O93 | Mapping from IMDRF codes to hazards as contract data: owner, coverage per family (A0102 and A0103 for Gelvaro Pro), effect of a recode on the PMS plan indicators | Risk management, RA | [12.20](data-and-identity-change-concept.md), [12.22](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O94 | Contract 1.1.0 against 1.0.1: duplicates, names and reverse names of relationships, bridges | Data owners | [12.22](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O95 | Case scope as structural neighbourhood: period, maximum number of objects, data protection | RA, data protection | [12.22](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O96 | Second round: triggers R1 to R4, maximum rounds, profile `medical_plausibility` (model, prompt, evaluation), amendment of ADR-002 | Architecture, medical | [12.20](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O97 | Supplements to decided and reported cases: workflow, roles, check for a follow-up report | RA, PRRC | [12.20](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O98 | Weekly search: cohorts, reference, method, level q, minimum count and spread, cadence; part of the PMS plan | RA, QA | [12.21](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O99 | When a candidate with serious incidents makes the manufacturer aware under Art. 87(4) | RA, PRRC | [12.21](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O100 | Synthetic ERP genealogy, LIMS and MES data for the scenarios; generator; held-out markers | Architecture | [12.24](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O101 | Physician's expected judgement per scenario | Medical | [12.24](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O102 | Optional agent dossier for scan candidates, with a scan ticket | Architecture | [12.21](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O103 | MES as a source: which actual values, their provenance and trust tiers, and which values and limits may enter Gold | QA, data owners | [12.22](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O104 | Whether the change counters on eight tables stay | Architecture; step 2 of section 12.15 | [12.15](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O105 | Emergency runbook for a Gold outage, including how long a trend evaluation may wait for Gold; go-live prerequisite | RA, QA, operations; step 2 of section 12.15 | [4.6](operations-and-validation.md), [12.15](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O106 | Whether a rate criterion that can't be evaluated because the worker computation of the case rate context fails counts as open, with the 2-day protection until the medical reviewer decides, or only flags the case; go-live prerequisite | RA, QA; step 2 of section 12.15 | [4.1](onelake-integration.md), [4.3](monitoring.md), [4.6](operations-and-validation.md), [12.5](data-and-identity-change-concept.md), [12.15](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O107 | How the case rate context accounts for the signal being assessed and for the signals since the last Gold refresh; closed by DI13 (2026-11-27) | RA, QA; step 2 of section 12.15 | [12.15](data-and-identity-change-concept.md), [12.25](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O108 | Which Gold table holds the case rate context; no longer applies (DI13) | Architecture; step 2 of section 12.15 | [12.15](data-and-identity-change-concept.md), [12.25](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O109 | How long Delta keeps old versions, compared with the snapshots in the case file | Architecture, QA; step 2 of section 12.15 | [12.15](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O110 | Snapshots with a hash for the rest of what an agent sees: the case context from the worker and the results of the worker's function tools; go-live prerequisite | Architecture; steps 2 and 5 of section 12.15 | [12.15](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O111 | The migration that drops `pms.mirror_heartbeat` | Architecture; step 2 of section 12.15 | [12.15](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O112 | Counting rule of the periodic reports, and an FSCA metric | RA, QA; step 2 of section 12.15 | [12.15](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O113 | Jobs that need workspace rights | Operations; step 4 of section 12.15 | [12.15](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O114 | Inventory of the agent identities | Operations; step 4 of section 12.15 | [12.15](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O115 | Decided on 2026-11-27: agents get no index rights; the worker runs `search_knowledge_base` and `find_similar_signals` with Search Index Data Reader; the hosted tool isn't used. In the pilot, the app identity keeps Search Index Data Contributor for the index writes of the backend; target: a write identity of its own [assumption] | Architecture; steps 4 and 7 of section 12.15 | [4.2](identity-and-agent-365.md), [4.4](llm-security.md), [12.7](data-and-identity-change-concept.md), [12.10](data-and-identity-change-concept.md), [12.15](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O116 | Pair metrics in the evaluation tooling, now with the measures of table T37 | Architecture; step 6 of section 12.15 | [12.15](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O117 | Loading the PLM landing zone and the synthetic ERP genealogy into Gold, for the structural check and the evaluation gate | Architecture; steps 2 and 6 of section 12.15 | [12.15](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O118 | Status values of the contract beyond `draft` | Data owners; step 1 of section 12.15 | [12.15](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O119 | Decided on 2026-11-27: the Data MCP checks its own free-text results in both stages; the worker checks the free text from its function tools; API Management isn't the check point, though the call may run through the dedicated API in API Management [assumption]; `llm-content-safety` stays an additional layer (O37) | Architecture; step 7 of section 12.15 | [4.4](llm-security.md), [12.3](data-and-identity-change-concept.md), [12.8](data-and-identity-change-concept.md), [12.15](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O120 | Which engines `FOUNDRY_IQ_RETRIEVAL` keeps | Architecture; step 7 of section 12.15 | [12.15](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| O121 | Medical stages on the Responses API: a model for medical assessment and medical reconciliation that passes the evaluation gate, or the ADR-010 exception stays | Architecture, medical; step 7 of section 12.15 | [4.2](identity-and-agent-365.md), [4.4](llm-security.md), [12.10](data-and-identity-change-concept.md), [12.15](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |

## Related

- [Target architecture: Azure SQL as system of record, Fabric for analysis](target-architecture.md)
- [ADR-013: Azure SQL stays the system of record in production](../decisions/ADR-013-azure-sql-as-production-system-of-record.md)
- [ADR-014: SQL Ledger for tamper evidence in production](../decisions/ADR-014-sql-ledger-for-tamper-evidence.md)
- [Archive of the rejected design variant](../rejected-designs/fabric-only/README.md)
- [EUDAMED integration](eudamed-integration.md)
- [GA and preview status](ga-preview-status.md)
- [Data and identity change concept](data-and-identity-change-concept.md)
- [Architecture decisions](../decisions/README.md)
