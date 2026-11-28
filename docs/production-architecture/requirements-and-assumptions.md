# Requirements and assumptions

> Part of the [production architecture concept](README.md) (sections 1 and 2). Status: concept, not implemented. As of 2026-11-27.

## What this page answers

- What did the assignment ask for, and how do variants A and B differ in scope?
- Which assumptions does the concept rest on, and who has to confirm them?
- Which regulatory requirements, business rules and non-functional targets shape the architecture?
- Which decisions from the pilot's ADRs carry over into production?

## 1 Assignment, scope and assumptions

### 1.1 Assignment

Michael Niehues commissioned an architecture concept with architecture diagrams (Azure icons) for a future move to production. The requirements from the assignment:

1. Two variants: the existing architecture (Azure SQL and Fabric) and a Fabric-only solution.
2. Scalability for 250,000 signals; this concept reads this as 250,000 signals per year, an assumption of the example scenario.
3. Connection to the product management system (referred to as PLM in the repository), to ERP systems and to further satellite systems, provided via OneLake; the data is evaluated and used for the analysis of the signals.
4. Agent 365 with an end-to-end monitoring concept.
5. Security measures against prompt injection and related risks.
6. Connection to EUDAMED.
7. Documentation only: no implementation. (The original assignment also excluded integration into the repository; on 2026-11-25 Michael Niehues decided to add the concept to the repository documentation, still without implementation.)

### 1.2 Scope of the variants

**Variant A** expands option 1 of [ADR-005](../decisions/ADR-005-fabric-onelake-extension.md) for production. Azure SQL remains the system of record with ledger protection ([ADR-004](../decisions/ADR-004-ledger-architecture.md)) and the deadline clock ([ADR-007](../decisions/ADR-007-deadline-clock.md)). Fabric and OneLake are the read-only analysis, integration and serving layer. If Fabric fails, case processing continues with a labelled data as-of time; no deadline depends on Fabric (ADR-005, D4 and D5).

**Variant B** implements option 2 of ADR-005 ("Fabric as the system of record"). In this concept, "Fabric only" means: the **data platform** lies entirely in Microsoft Fabric. This includes the system of record, the integration of the enterprise systems, analysis, serving to satellite systems and the operational data of the data platform. Application, agent, integration, security and evidence services remain in place where Fabric has no equivalent GA service:

| Building block | Service in both variants | Why not in Fabric |
|---|---|---|
| Portal and API, case worker, deadline watch, EUDAMED gateway, Data MCP | Azure Container Apps (apps and jobs) | Fabric is a data platform and offers no hosting for web applications and permanently running services with their own controlled network egress (AS4) |
| Work items, scheduled deadline messages, ordered reports | Azure Service Bus Premium | Fabric has no message broker with scheduled messages, sessions and duplicate detection. Activator has up to 10 minutes of latency and no alerts from the SQL endpoint (GA, [section 9](ga-preview-status.md)) |
| AI gateway | Azure API Management | No counterpart with token limits and a content safety policy in Fabric |
| Agents and models | Microsoft Foundry Agent Service, Foundry Models, Azure AI Content Safety | The Fabric Data Agent only answers data questions, read-only; it is not a runtime for case processing |
| Knowledge index, agent threads | Azure AI Search, Azure Cosmos DB, Azure Storage | Prerequisite of the Standard Agent Setup in Foundry Agent Service |
| Keys and certificates | Azure Key Vault Premium with HSM-protected keys | Fabric CMK also uses Key Vault |
| Immutable evidence | Azure Blob Storage with an immutability policy (WORM) | WORM and legal hold are not documented for OneLake and Fabric items ([section 9](ga-preview-status.md)) |
| Integrity anchor (B only) | Azure Confidential Ledger | SQL database in Fabric offers no ledger ([section 9](ga-preview-status.md)) |
| Identity, monitoring, security | Microsoft Entra, Agent 365, Azure Monitor, Defender for Cloud, Microsoft Sentinel, Microsoft Purview | Cross-platform; Fabric contributes data (capacity events, audit) |
| Network | Hub-and-spoke with Azure Firewall, ExpressRoute, DNS Private Resolver | Fabric is connected via Private Link |

### 1.3 Assumptions

| No. | Assumption | Value | Effect | To be confirmed by |
|---|---|---|---|---|
| A1 | Signal volume | 250,000 signals per year (example scenario); 90 % on 250 working days, peak day factor 3, peak hour 15 % of the peak day | Sizing ([section 5](sizing-and-costs.md)) | Business unit, PMS plan |
| A2 | Growth | 15 % per year up to year 6, constant thereafter | Headroom, storage | Product management |
| A3 | Region | One EU region pair; prices for Sweden Central, alternatives Germany West Central and West Europe | Models, AI Search capacity, Fabric features, Key Vault backup (restore only in the same geography) | Architecture board [open] |
| A4 | Availability | 99.9 % per month for portal, intake and case processing | Zone redundancy | Business unit, operations |
| A5 | Disaster recovery of the SoR | RPO ≤ 5 min, RTO ≤ 4 h; deadline alarms continue during the RTO | Geo-replication, second region | Business unit, QA |
| A6 | Latency | Signal to case ready p95 ≤ 15 min in the peak hour | Worker scaling | Business unit |
| A7 | Concurrency | 4 cases at a time per worker replica, at least 3 replicas (one per availability zone) | [Table T2](sizing-and-costs.md) | Load test |
| A8 | Token profile | As in evaluation round 2 of the pilot, without cache discount | [Tables T3 and T4](sizing-and-costs.md) | Eval gate, load test |
| A9 | Data volumes per signal | 250 KB net in the SoR (factor 1.5 gross), 0.6 MB attachments, 10 KB report evidence | [Table T5](sizing-and-costs.md) | Sample from the pilot |
| A10 | Telemetry | 10 GB per day in Log Analytics, 2 GB per day in Sentinel | [Table T7](sizing-and-costs.md) | Operations after three months |
| A11 | NIS2 | The manufacturer is an "important entity" under § 28(2) No. 3 BSIG | Reporting process under § 32 BSIG | Legal department |
| A12 | Access | Business units via the corporate network (ExpressRoute), reporters via the internet | Network | IT architecture |

### 1.4 Out of scope

- Implementation, IaC, migration scripts and deployment. The concept is part of the repository documentation only.
- Environment data of the pilot (address ranges, resource names, identifiers).
- Licence costs (Agent 365, Microsoft 365 E5 or E7, Entra ID P1 or P2, Purview), support, network traffic, non-production environments, discounts and contracts, as well as compute and the hub network in the disaster recovery region; only the data replicas are priced in there ([section 5.7](sizing-and-costs.md)).
- Legal assessment: the legal sources serve only to derive technical requirements. The classification under the AI Act (Regulation (EU) 2024/1689, as amended by Regulation (EU) 2026/1744) remains with the operator. The pilot's overview of regulatory requirements ([regulatory requirements](../regulatory-requirements.md), section 11.1) lists Cohors as QMS software without a medical intended purpose for individual patients.
- Business content of the agents (prompts, rule sets) beyond the pilot state.

## 2 Requirements

### 2.1 Regulatory requirements and their effect

| Requirement | Source | Effect on the architecture |
|---|---|---|
| Reporting of serious incidents no later than 15 days after awareness; 2 days in the event of a serious public health threat; 10 days in the event of death or an unanticipated serious deterioration in a person's state of health | MDR Art. 87(3) to (5) | Deterministic deadline clock from the awareness date (ADR-007), deadline watch around the clock, alarm chain up to RA/PRRC |
| Incomplete initial report permitted, complete report follows; if in doubt, report on time | MDR Art. 87(6) and (7) | Requests for missing information and deadline watch run in parallel; report versions (initial, follow-up and final report) update the same dossier |
| Deadlines in calendar days; awareness is the first receipt by a person at the manufacturer or at a contracted service provider | MDCG 2023-3 Rev.2, Q14 and Q15 | Receipt time recorded automatically and immutably; round-the-clock operation (section 2.2) |
| Trend report for a statistically significant increase in non-serious incidents or expected undesirable side-effects; methodology in the PMS plan | MDR Art. 88 and Art. 84 | Denominator (sales, implantations) from the ERP via OneLake; deterministic, versioned statistics |
| PSUR for class III at least annually, to the notified body | MDR Art. 86(1) and (2); MDCG 2021-1 Rev.1 | Figures from the metric tables of the one metrics engine in Gold; the semantic model only displays them ([section 4.1](onelake-integration.md)); until EUDAMED becomes mandatory, to the notified body "by appropriate means" |
| EUDAMED vigilance module; device registration for reports via the module | MDR Art. 92 and Art. 123(3)(d) and (ec) | Submission Port with a configurable cut-over date; registration check before sending |
| Retention for at least 15 years after the last implantable device has been placed on the market (technical documentation) | MDR Art. 10(8) | SoR and WORM evidence for at least 15 years; 15 years also set for vigilance records [assumption] [open] |
| Validation of the software used in the QMS; control of records | ISO 13485:2016, clauses 4.1.6 and 4.2.5 | Risk-based computer system validation, change control, eval gate ([section 4.6](operations-and-validation.md)) |
| Risk management measures, reporting of significant security incidents after 24 h, 72 h and one month, registration | NIS2 Directive; §§ 30, 32 and 33 BSIG | Sentinel and an incident response process, separate from MDR vigilance ([section 4.6](operations-and-validation.md)) |
| Protection of health data | GDPR Art. 9, 25, 32 and 35 | Pseudonymisation before prompts, EU data residency, data protection impact assessment |

### 2.2 Round-the-clock operation

The deadlines under MDR Art. 87 run in calendar days, including weekends and public holidays (MDCG 2023-3 Rev.2, Q14). Awareness exists from the first receipt by a person at the manufacturer or at a contracted service provider (Q15), so also at weekends. With the 2-day deadline under MDR Art. 87(4), an unattended weekend would almost use up the deadline. It follows that:

- Intake, deadline clock, deadline watch, alarms and reporting route run without planned interruption; maintenance is done on a rolling basis.
- Operations and RA/PRRC maintain on-call duty; PRRC is involved from 75 % of a deadline [pilot state ADR-007].
- No building block in the deadline path may pause or rely on a planned pause. Pausing the Fabric capacity in the pilot is only a cost measure of the pilot; production does not need it.

Cohors calculates deadlines conservatively: awareness date plus N × 24 hours in UTC, without moving to the next working day [pilot state ADR-007]. This **operational deadline** drives alarms and escalation. In addition, production displays the **latest legal deadline** according to MDCG 2023-3 Rev.2, Q14: the end of day N or, if the deadline ends on a weekend or public holiday, where applicable the next working day; whether and how Regulation (EEC, Euratom) No. 1182/71 also applies to the 2-day deadline is [open]. The public holiday calendar is configurable per Member State. Reporting follows the operational deadline.

### 2.3 Guiding business rules

1. **MDR Art. 87(6) and (7).** Requests for missing information and deadline watch run in parallel. Missing information never stops a deadline, never restarts it and never delays its start. Receipt time, awareness date and missing information are documented traceably. RA/PRRC clarifies vague communications; if in doubt, an incomplete initial report goes out on time and the follow-up report follows.
2. **Humans decide ([ADR-003](../decisions/ADR-003-human-in-the-loop.md)).** The medical assessment confirms or corrects the agent results, RA decides on reportability, PRRC approves under the four-eyes principle, and only the gateway submits reports. Agents have no write access to EUDAMED or other reporting routes.
3. **Deterministic core ([ADR-002](../decisions/ADR-002-orchestration.md), ADR-007).** Deadlines, categories, statistics and the binding to the IMDRF catalogue come from versioned rules and code, never from the model. An agent can only tighten a classification [pilot state].
4. **Similar cases.** SIMILAR_CASE applies only from a similarity of 0.80; the threshold is configurable. Precedents never arise automatically, only through QA with four-eyes approval after case closure.
5. **Blinded verifier ([ADR-008](../decisions/ADR-008-blinded-verifier.md)).** The verifier assesses with its own model and without the results of the medical stages, precedents, similar signals, statistics and Fabric context. A person resolves dissent.
6. **Fail-safe.** If the AI assessment aborts (timeout, invalid JSON, more than eight tool rounds), the case goes to manual assessment as AI_FAILED with a provisional 10-day deadline [pilot state].
7. **Data as-of time (ADR-005).** Case decisions are reproducible (D3), no deadline depends on an optional component (D4), stale data is never used silently (D5), and every access follows least privilege; PLM supplies only metadata, and the blinded verifier receives no context data (D6).
8. **Eval gate ([ADR-010](../decisions/ADR-010-model-selection-and-eval-gate.md)).** Every change to model, reasoning effort, agent definition, system prompt or learned rules passes the eval gate, including the red-teaming suite, and a four-eyes approval before production.
9. **IMDRF terminology.** Codes are bound to a versioned catalogue: Annex A (Medical Device Problem), Annex E (Health Effects – Clinical Signs and Symptoms or Conditions) and Annex F (Health Effects – Health Impact). The terms stay in their original English; the source is the "IMDRF Adverse Event Terminology" (IMDRF/AE WG/N43). No endorsement by the IMDRF is claimed.

### 2.4 Non-functional targets [assumption]

| Target | Value | Remark |
|---|---|---|
| Availability of portal, intake, case processing | 99.9 % per month | Zone-redundant in the primary region |
| Deadline alarm | At most 1 minute after the threshold is reached (50, 75, 90, 100 %), even if the SoR or the primary region fails | Sections [6.5](variant-a-azure-sql.md), [7.3](variant-b-fabric-only.md) and [7.5](variant-b-fabric-only.md) |
| Signal to case ready | p95 ≤ 15 min in the peak hour | Pilot: p95 726 s with serial processing including waiting time [pilot measurement]. The pilot's own target of p95 ≤ 1 hour at pilot load was set retrospectively on 2026-11-24, after the measurement ([test results](../evaluation/test-results.md)). |
| RPO / RTO of the SoR | ≤ 5 min / ≤ 4 h | Deadline alarms continue during the RTO |
| Retention | At least 15 years | MDR Art. 10(8) |
| Data residency | EU | EU Data Boundary; models as Data Zone Standard (EU) |
| Scaling | Peak hour 405 cases in year 1 and 815 from year 6, without architecture change | [Table T2](sizing-and-costs.md) |
| Access | No public access to data PaaS; MFA and Conditional Access for all persons; a separate identity per agent | Sections [4.2](identity-and-agent-365.md) and [4.4](llm-security.md); the only exception is Azure Confidential Ledger in variant B (hash values only, [section 7.4](variant-b-fabric-only.md)) |

### 2.5 Architecture principles from the ADRs

| ADR | Decision in the pilot | Adoption in production |
|---|---|---|
| [ADR-001](../decisions/ADR-001-multi-agent-design.md) | One specialised agent per PMS step | Nine agents, each with its own Entra Agent ID and its own tool allowlist |
| ADR-002 | Deterministic orchestration in the backend | The case worker orchestrates; no orchestration by a language model and no Foundry Workflows |
| ADR-003 | Mandatory human gates with four-eyes approval | Approvals only in the portal, with strong authentication |
| ADR-004 | Tamper-evident ledger for PMS records | A: ledger, hash chain and digests; B: hash chain, Confidential Ledger and WORM |
| ADR-005 | Fabric and OneLake as the extension layer | A corresponds to option 1, B corresponds to option 2 |
| [ADR-006](../decisions/ADR-006-eudamed-integration.md) | Separate EUDAMED gateway, simulator first | Submission Port with adapters; Playground as the test environment; replay protection and plausibility of the acknowledgement time (addition of 2026-11-24) |
| ADR-007 | Deadline clock from the awareness date, guarded against relaxation | Deadlines in the SoR; monitoring via scheduled messages and a backstop query |
| ADR-008 | Blinded verifier, a person resolves dissent | Unchanged; the worker enforces the isolation boundary |
| ADR-010 | Model profile per agent; learned changes only with four-eyes approval and a passed eval gate | Eval gate as the release criterion for every change to model, prompt and agent definition, extended by red teaming |
| [ADR-012](../decisions/ADR-012-one-metrics-engine-in-gold.md) | One metrics engine in Gold; every consumer reads the same metric tables | Adopted in both variants: Gold is the only computation of the PMS plan indicators; exception DI13: the worker computes the case rate context at assessment time from the signals on the SoR and the exposure in Gold, with `stats.py`, which stays the reference in CI (sections [12.5](data-and-identity-change-concept.md) and [12.25](data-and-identity-change-concept.md)) |

## Related

- [System context](system-context.md)
- [Shared building blocks of both variants](shared-building-blocks.md)
- [Sizing, scaling and costs](sizing-and-costs.md)
- [Open points](open-points.md)
- [Regulatory requirements](../regulatory-requirements.md)
- [Architecture decisions](../decisions/README.md)
