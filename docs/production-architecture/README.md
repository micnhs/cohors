# Production architecture concept

## What this page answers

- What does the concept for running Cohors in production cover, what is its status, and how does it relate to the pilot and to ADR-005?
- Which page holds which section, table and diagram of the concept?
- How do the two variants differ, what do they cost, and which one does the concept recommend?
- Under which terms do the diagrams use Microsoft icons?

Architecture concept for running Cohors in production, in two variants: **A** – Azure SQL as system of record, Microsoft Fabric for analysis and serving; **B** – Fabric-only solution with Fabric as system of record.

| Field | Content |
|---|---|
| Status | Concept, not implemented; draft for expert review |
| As of | 2026-11-27 |
| Purpose | Documentation of the production architecture. The concept is not implemented for now. (The original assignment also excluded integration into the repository; on 2026-11-25 Michael Niehues decided to add the concept to the repository documentation, still without implementation.) It contains no IaC and no environment data of the pilot and describes requirements for production, not pilot operation. |
| Assignment and decision | Michael Niehues |
| References | [ADR-001 to ADR-008, ADR-010 and ADR-012](../decisions/README.md) of the pilot, the [architecture concept of the pilot](../architecture-concept-pms-pilot.md), the extension stage [Fabric access layer, PLM and ERP](../fabric-access-layer-plm-erp.md), the [agent overview](../ai-agents-tasks-methods-data-basis.md), and the [cost model](../implementation/cost-model.md) and [test results](../evaluation/test-results.md) of the pilot ([section 11.1](sources-and-icons.md)) |
| Diagrams | thirteen diagrams in `diagrams/`, each as editable source (.drawio) and as .svg and .png; index under "Diagrams and icons" below |

> [!IMPORTANT]
> Cohors is a prototype. It is not a medical device and has not been validated under ISO 13485 or IEC 62304. This page is not legal advice. Cases, people, clinics, the manufacturer and its products in the examples are fictional. IMDRF codes and terms, references to the MDR and MDCG guidance (paraphrased) and the MHRA and ANSM excerpts in the connector test fixtures are real public content; see [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).

## Labels in the text

| Label | Meaning |
|---|---|
| [assumption] | Planning assumption of this concept; to be confirmed by load test, business unit or decision before implementation |
| [pilot measurement] | Measured in the pilot, unless stated otherwise in evaluation round 2 (runs r7 and r8 of 2026-11-21, 86 cases); not validated for production |
| [pilot state] | Rule or behaviour of the pilot according to ADR, code or agent overview; adopted unless stated otherwise |
| GA, GA†, Preview | Status according to Microsoft Learn, retrieved from 2026-11-24 to 2026-11-27. GA means: an explicit GA statement on Learn or in a Microsoft announcement. GA† means: no preview label on Learn, but no explicit GA statement found. Individual evidence in [section 9](ga-preview-status.md) |
| [open] | To be clarified before implementation; collected in [section 10](open-points.md) |

## Reading guide

The concept is split into one page per section. Headings keep the section numbers of the concept, and cross-references use them: "section 6.5", "table T8", "diagram 03" or "O26" refer to the page that holds this section, table, diagram or open point. Building blocks that apply to both variants are described once, in section 4 and its subsections. Sections 6 and 7 describe each variant on its own; section 8 compares them. Section 12 records the decisions on the data and identity architecture (DI1–DI13) with their reasons; the other sections describe the resulting target state and link there for the reasons.

| Section | Page | Content |
|---|---|---|
| 0 | this page | Summary |
| 1, 2 | [Requirements and assumptions](requirements-and-assumptions.md) | Assignment, scope of the variants, assumptions, out of scope; regulatory requirements, round-the-clock operation, business rules, non-functional targets, architecture principles from the ADRs |
| 3 | [System context](system-context.md) | Interfaces S1–S12 with the neighbouring systems; diagram 01 |
| 4 | [Shared building blocks of both variants](shared-building-blocks.md) | Shared core of both variants; key management |
| 4.1 | [Integration via OneLake](onelake-integration.md) | Ingestion patterns, medallion architecture with materialized Gold and one metrics engine, freshness contracts, context snapshot, use in signal analysis, serving to satellite systems, governance; diagram 06 |
| 4.2 | [Agent 365 and agent identities](identity-and-agent-365.md) | Role of Agent 365, one identity per agent, collaboration with RA and PRRC, observability, Defender and Purview, data access of the agents in two tracks with the Data MCP; diagram 07 |
| 4.3 | [Monitoring](monitoring.md) | Correlation from the signal to the acknowledgement, monitoring levels, deadline alarms, alerting, dashboards, business SLOs; diagram 08 |
| 4.4 | [Security against prompt injection and other LLM risks](llm-security.md) | Threat landscape, six protection layers and two cross-cutting areas, mapping to the OWASP Top 10 for LLM Applications and the OWASP Top 10 for Agentic Applications 2026; diagram 09 |
| 4.5 | [EUDAMED integration](eudamed-integration.md) | Status of the vigilance module, routes, outbox and inbox, acknowledgements, retries, replay protection, access point, certificates and keys, evidence; diagram 10 |
| 4.6 | [Operations, environments and validation](operations-and-validation.md) | Environments, change control and deployment, eval gate, computerised system validation, round-the-clock operation, runbooks, exercises, NIS2, load test |
| 5 | [Sizing, scaling and costs](sizing-and-costs.md) | Load assumptions, throughput, model quotas, tokens and model costs, storage and retention, platform capacity, costs; tables T1–T7 |
| 6 | [Variant A: Azure SQL as system of record](variant-a-azure-sql.md) | Scope, architecture and data flows, tamper evidence, network, disaster recovery, scaling and operations, risks; table T8, diagrams 02 and 03 |
| 7 | [Variant B: Fabric-only solution](variant-b-fabric-only.md) | Scope, architecture and data flows, answers to [ADR-005](../decisions/ADR-005-fabric-onelake-extension.md) "Planned: Fabric only", network, disaster recovery and archive, scaling and operations, risks and exit criteria; table T9, diagrams 04 and 05 |
| 8 | [Comparison and recommendation](comparison-and-recommendation.md) | Criteria (table T10), differences in security and governance, data access of the agents, recommendation, migration from A to B |
| 9 | [GA and preview status](ga-preview-status.md) | Status of the services and features used, with evidence from Microsoft Learn; tables T11–T14 |
| 10 | [Open points](open-points.md) | Open points O1–O121 by topic, each with who clarifies or decides it |
| 11 | [Sources, icons and files](sources-and-icons.md) | Pilot documents, external sources, icons, files |
| 12 | [Data and identity change concept](data-and-identity-change-concept.md) | Reason and findings, two tracks of data access, Data MCP, data contract as code, one metrics engine in Gold, Direct Lake on OneLake and OneLake security, identity chain in two stages, trust tiers T0–T2, Fabric IQ, Foundry adjustments, structural check, second round and weekly search, decisions DI1–DI13, entry criteria, simplification, risks, implementation steps and costs; tables T15–T42, diagrams 11 to 13 |

## 0 Summary

- **Assignment.** Two production variants for Cohors, designed for 250,000 signals per year [assumption of the example scenario] with peak load and growth to about 503,000 signals per year from year 6 [assumption]. Both variants connect PLM, ERP and further satellite systems via OneLake and use their data for signal analysis. They govern the agents through Agent 365, each with its own Entra Agent ID, monitor end to end from the signal to the EUDAMED acknowledgement and protect themselves against prompt injection in several layers. Reports go out through a Submission Port: today to the competent authority, in future to EUDAMED (target route M2M via AS4).
- **Shared core ([section 4](shared-building-blocks.md)).** Azure Container Apps for portal and API, case worker with deterministic core, deadline watch, EUDAMED gateway and the internal Data MCP; Azure Service Bus Premium; Azure API Management as AI gateway; Microsoft Foundry Agent Service with nine agents on Foundry Models (Data Zone Standard, EU); Azure AI Content Safety; Blob Storage with WORM; Key Vault Premium with HSM-protected keys; Azure Monitor, Defender for Cloud, Microsoft Sentinel, Microsoft Purview, Microsoft Agent 365 and Microsoft Entra Agent ID. Humans decide. Agents prepare, give reasons and cite; they approve nothing and have no access to the reporting route.
- **Variant A ([section 6](variant-a-azure-sql.md)).** Azure SQL Database Hyperscale is the system of record (SoR) with ledger, the application's hash chain and automatic digests in immutable storage. Fabric reads the SoR via mirroring and serves the OneLake data. Disaster recovery uses a failover group into a second EU region. A is option 1 of [ADR-005](../decisions/ADR-005-fabric-onelake-extension.md), built out for production.
- **Variant B ([section 7](variant-b-fabric-only.md)).** The entire data platform including the SoR lives in Fabric: SQL database in Fabric on a dedicated capacity. Because SQL database in Fabric offers no ledger, the application's hash chain provides tamper evidence, anchored periodically in Azure Confidential Ledger and mirrored to WORM storage. Deadlines are also held as scheduled messages in Service Bus and in a deadline mirror outside Fabric, so that alarms arrive on time even when the capacity is throttled or has failed. [Section 7.3](variant-b-fabric-only.md) thereby answers the three questions of ADR-005, section "Planned: Fabric only".
- **Costs ([section 5.7](sizing-and-costs.md)).** List prices pay-as-you-go, region Sweden Central, EUR, 730 operating hours, retrieved 2026-11-24 and 2026-11-25: A €34,107.13 and B €35,010.94 per month including models in year 1; with a one-year reservation of the Fabric capacity €30,876.58 and €30,165.13 respectively. This includes €4,901.33 for the hub network with firewall, Bastion and DDoS plan, Private Endpoints and Container Registry; if a landing zone provides the hub and the DDoS plan centrally, this share decreases. On top come the consumption-based items of [table T7](sizing-and-costs.md), in the year-1 example about €2,519 (A) and €2,494 (B) per month. Not included are licences, support, network traffic, compute and hub network in the disaster recovery region, non-production environments and discounts; the figures are neither an offer nor a budget. The cost difference is not decisive.
- **Recommendation ([section 8](comparison-and-recommendation.md)).** Variant A for the first go-live: it achieves tamper evidence (ledger, to be confirmed on Hyperscale in the acceptance test), geographic disaster recovery with a short RPO and private network isolation with GA features. Variant B is the target state once six verifiable exit criteria are met ([section 7.7](variant-b-fabric-only.md)), among them validated tamper evidence, geo disaster recovery with proven RPO and RTO, network isolation of the SoR with GA features and a passed load test under throttling. The shared core is cut so that a later switch affects only the data layer ([section 8.3](comparison-and-recommendation.md)).
- **Data and identity architecture ([section 12](data-and-identity-change-concept.md)).** The case worker selects the data for each case step and stores it with a hash as a context snapshot (decision track). The correlation, risk and PSUR agents ask their own questions through an internal Data MCP with four typed read tools (investigation track); it reads only Gold, accepts no SQL text and audits every query with a query ID and SHA-256 hash. The data contract in the repository is the term model of Gold: entities, keys, relationships, metrics and trust tiers T0–T2, versioned and changed through a pull request with four-eyes review; it is a draft (patch 1.0.1 of 2026-11-27), and version 1.1.0 is step 1 of the pilot change plan and not implemented. Gold is the only computation of the PMS plan indicators ([ADR-012](../decisions/ADR-012-one-metrics-engine-in-gold.md)); as the only exception (DI13), the case worker computes the case rate context at assessment time with `stats.py`, counting the signals on the SoR and reading the exposure from Gold. Gold is materialized, and the semantic model uses Direct Lake on OneLake with OneLake security. Foundry gets one call path, strict output schemas and versions from CI; until a model passes the evaluation gate on the Responses API, the medical stages run through Chat Completions without tools ([ADR-010](../decisions/ADR-010-model-selection-and-eval-gate.md)). Agents have no rights on the AI Search indexes: the case worker reads them, and only the indexing pipeline writes, under a write identity of its own [assumption]. Stage 1 runs the Data MCP through the case worker from go-live. Stage 2, in which each agent signs in with its own Agent ID, is the target path but not released; it is decided in O88. Section 12 records the decisions DI1 to DI13 and their reasons.
- **Most important open points ([section 10](open-points.md)).** Date of the EUDAMED vigilance module, operating location and certificate of the AS4 access point, retry and duplicate rules of EUDAMED, network connectivity of Azure Confidential Ledger, ledger on Hyperscale (acceptance test), RPO and backup duration in variant B, licence requirements for Agent 365, the choice of region, and whether agents use MCP servers directly or only through the case worker (O88).

## Relation to the pilot and ADR-005

- **Variant A** extends option 1 of ADR-005 for production. Azure SQL remains the system of record with ledger protection ([ADR-004](../decisions/ADR-004-ledger-architecture.md)) and deadline clock ([ADR-007](../decisions/ADR-007-deadline-clock.md)); Fabric and OneLake are the read-only analysis, integration and serving layer ([section 1.2](requirements-and-assumptions.md)).
- **Variant B** implements option 2 of ADR-005 ("Fabric as the system of record"). ADR-005 plans the complete switch to Fabric only as future development. Its section "Planned: Fabric only" names three points to be decided before the switch: where the record and its tamper evidence live and how the protection of ADR-004 carries over; where the deadline clock and the deadline watch of ADR-007 run; and how deadlines and their alerts stay on time while the capacity is throttled. [Section 7.3](variant-b-fabric-only.md) answers them.
- **Capacity pause.** The pause of the Fabric capacity in the pilot is only a cost measure of the pilot; production does not need it. No building block in the deadline path may pause or depend on a planned pause ([section 2.2](requirements-and-assumptions.md)).
- **Pilot decisions.** The architecture principles that the concept takes from the ADRs of the pilot are set out in [section 2.5](requirements-and-assumptions.md); the pilot documents used are listed in [section 11.1](sources-and-icons.md).

## Diagrams and icons

| No. | Diagram | Shown on | Files |
|---|---|---|---|
| 01 | System context | [System context](system-context.md) | [.drawio](diagrams/01-system-context.drawio), [.svg](diagrams/01-system-context.svg), [.png](diagrams/01-system-context.png) |
| 02 | Variant A, overview | [Variant A: Azure SQL as system of record](variant-a-azure-sql.md) | [.drawio](diagrams/02-variant-a-overview.drawio), [.svg](diagrams/02-variant-a-overview.svg), [.png](diagrams/02-variant-a-overview.png) |
| 03 | Variant A, network | [Variant A: Azure SQL as system of record](variant-a-azure-sql.md) | [.drawio](diagrams/03-variant-a-network.drawio), [.svg](diagrams/03-variant-a-network.svg), [.png](diagrams/03-variant-a-network.png) |
| 04 | Variant B, overview | [Variant B: Fabric-only solution](variant-b-fabric-only.md) | [.drawio](diagrams/04-variant-b-overview.drawio), [.svg](diagrams/04-variant-b-overview.svg), [.png](diagrams/04-variant-b-overview.png) |
| 05 | Variant B, network | [Variant B: Fabric-only solution](variant-b-fabric-only.md) | [.drawio](diagrams/05-variant-b-network.drawio), [.svg](diagrams/05-variant-b-network.svg), [.png](diagrams/05-variant-b-network.png) |
| 06 | Integration via OneLake | [Integration via OneLake](onelake-integration.md) | [.drawio](diagrams/06-onelake-integration.drawio), [.svg](diagrams/06-onelake-integration.svg), [.png](diagrams/06-onelake-integration.png) |
| 07 | Agent 365 and agent identities | [Agent 365 and agent identities](identity-and-agent-365.md) | [.drawio](diagrams/07-agent-365.drawio), [.svg](diagrams/07-agent-365.svg), [.png](diagrams/07-agent-365.png) |
| 08 | Monitoring | [Monitoring](monitoring.md) | [.drawio](diagrams/08-monitoring.drawio), [.svg](diagrams/08-monitoring.svg), [.png](diagrams/08-monitoring.png) |
| 09 | Security layers | [Security against prompt injection and other LLM risks](llm-security.md) | [.drawio](diagrams/09-security-layers.drawio), [.svg](diagrams/09-security-layers.svg), [.png](diagrams/09-security-layers.png) |
| 10 | EUDAMED integration | [EUDAMED integration](eudamed-integration.md) | [.drawio](diagrams/10-eudamed.drawio), [.svg](diagrams/10-eudamed.svg), [.png](diagrams/10-eudamed.png) |
| 11 | Two tracks of data access | [Data and identity change concept](data-and-identity-change-concept.md) | [.drawio](diagrams/11-two-tracks.drawio), [.svg](diagrams/11-two-tracks.svg), [.png](diagrams/11-two-tracks.png) |
| 12 | Identity chain of the Data MCP | [Data and identity change concept](data-and-identity-change-concept.md) | [.drawio](diagrams/12-identity-chain.drawio), [.svg](diagrams/12-identity-chain.svg), [.png](diagrams/12-identity-chain.png) |
| 13 | Structural check, second round and weekly search | [Data and identity change concept](data-and-identity-change-concept.md) | [.drawio](diagrams/13-structural-check-second-round.drawio), [.svg](diagrams/13-structural-check-second-round.svg), [.png](diagrams/13-structural-check-second-round.png) |

All three formats of a diagram come from the same diagram definition. The .drawio file is the editable source in draw.io format; anyone who changes it exports the .svg and .png again with draw.io ([section 11.4](sources-and-icons.md)).

**Icons.** The diagrams use official Microsoft icons from four sets: Azure Architecture Icons V25, Microsoft Fabric (from the npm package `@fabric-msft/svg-icons` 6.1.0, MIT), Microsoft Entra and Microsoft 365. The icons belong to Microsoft and are used under Microsoft's terms for architecture icons, which read the same on all four Learn pages apart from one word (the Entra page has "might", the Microsoft 365 page "may" instead of "can"): "Microsoft permits the use of these icons in architectural diagrams, training materials, or documentation. You can copy, distribute, and display the icons only for the permitted use unless granted explicit permission by Microsoft. Microsoft reserves all other rights." The icons are not covered by the MIT License of this repository; see [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md). The FAQ of the Azure icons also asks not to crop, flip, rotate or distort the icons and to put the product name next to the icon; changes to the diagrams keep to this. There are no invented logos; boxes without a matching icon carry text only. Sources, packages and the icon used for each building block are listed in [section 11.3](sources-and-icons.md).

## Related

- [Cohors documentation](../README.md)
- [Architecture decision records](../decisions/README.md)
- [ADR-005: Fabric and OneLake as the extension layer for external systems](../decisions/ADR-005-fabric-onelake-extension.md)
- [Architecture concept of the pilot](../architecture-concept-pms-pilot.md)
- [System overview](../architecture/system-overview.md)
- [Glossary](../glossary.md)
