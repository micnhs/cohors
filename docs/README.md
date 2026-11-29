<p align="center"><img src="../frontend/public/brand/cohors-logo-full.png" alt="Cohors" width="220"></p>

# Cohors documentation

> **Phase:** all · **Status:** varies by phase · **As of:** 2026-11-28

## What this page answers

- Where to start if you are an Azure architect, a developer, or in a PMS, RA or QA team.
- Which phases the documentation separates, and what the status of each phase is.
- Which pages and code folders belong to each phase, what each covers and what its status is.
- Which conventions the pages follow for language, evidence, code references, diagrams and phase banners.

Cohors supports [post-market surveillance](glossary.md#post-market-surveillance-pms) (PMS) of medical devices under the EU MDR (Art. 83–92), with a focus on [vigilance](glossary.md#vigilance) (Art. 87): from an incoming [signal](glossary.md#signal) to an approved report, within the legal periods. It serves the medical reviewers, RA reviewers, QA and the [person responsible for regulatory compliance (PRRC)](glossary.md#person-responsible-for-regulatory-compliance-prrc) who carry this duty, and the architects who build their systems. [Agents](glossary.md#agent) propose; the [deterministic core](glossary.md#deterministic-core) and people decide; the [ledger](glossary.md#ledger) records every decision. The process is described in [Post-market surveillance with Cohors](case-study/README.md).

> [!IMPORTANT]
> Cohors is a prototype. It is not a medical device and has not been validated under ISO 13485 or IEC 62304. This page is not legal advice. Cases, people, clinics, the manufacturer and its products in the examples are fictional. IMDRF codes and terms, references to the MDR and MDCG guidance (paraphrased) and the MHRA and ANSM excerpts in the connector test fixtures are real public content; see [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

## Phases

The documentation separates the case from the pilot as built and from three kinds of plan: the pilot target, the production target and the extensions. A banner below the title of each page names its phase and its status; the [status terms](decisions/phase-register.md#status-terms) are defined in the phase register. The [phase register](decisions/phase-register.md) also shows which decision holds in which phase, when it was taken and whether it is implemented, and where the assumptions and open items of each phase are recorded.

| Area | Phase | Content | Status | Folder |
|---|---|---|---|---|
| Case | Context for all phases | Problem, MDR process, use case, scenarios A to C, roles, signal sources, regulatory context | – | [`case-study/`](case-study/README.md) |
| Pilot | As built | Architecture, agents, data, security, connectors, EUDAMED gateway, API contract, test cases, demo | Implemented, v1.0.x; profiles L, C and F, H experimental | [`pilot/`](pilot/README.md) |
| Pilot installation | As built | Deployment per profile, configuration, operations, costs | Implemented | [`pilot/installation/`](pilot/installation/README.md) |
| Pilot target | Next planned step | Pilot target architecture, change plan for data and identity, lessons learned | Adopted concept, not implemented, start open | [`pilot-target/`](pilot-target/README.md) |
| Production | Target | Azure SQL as the system of record plus Fabric ([ADR-013](decisions/ADR-013-azure-sql-as-production-system-of-record.md)), SQL Ledger ([ADR-014](decisions/ADR-014-sql-ledger-for-tamper-evidence.md)) | Adopted concept, not implemented | [`production-architecture/`](production-architecture/README.md) |
| Extensions | Beyond the targets | PLM and ERP access layer, Agent 365, fine-tuning trial | Planned, not decided | [`extensions/`](extensions/README.md) |
| Rejected | – | Fabric-only variant | Rejected on 2026-11-27 | [`rejected-designs/`](rejected-designs/fabric-only/README.md) |
| History | – | Architecture concept v0.9 of 2026-11-19 | Superseded by the pilot as built | [`history/`](history/architecture-concept-v0.9.md) |

The [evaluation](evaluation/README.md) belongs to the pilot. It stays in `docs/evaluation/`, because the publication manifest pins the paths of its files. The [architecture decisions](decisions/README.md) span all phases.

## Reading paths

**Azure architect**

1. [Cohors README](../README.md): problem, benefit, PMS use case, architecture overview, design principles and phase map on one page.
2. [System overview](pilot/architecture/system-overview.md): components, deployment profiles, failure domains, scaling path.
3. [Agent orchestration](pilot/architecture/agent-orchestration.md): agents propose, the core decides; the [deadline clock](glossary.md#deadline-clock) and the [blinded verifier](glossary.md#blinded-verifier).
4. [Data architecture](pilot/architecture/data-architecture.md): ledger, [hash chain](glossary.md#hash-chain), learning loop and the [Fabric add-on](glossary.md#fabric-add-on).
5. [Security and compliance](pilot/architecture/security-and-compliance.md): threat model, identities, network; the hardening before production is in [section 10.13 of the open points](production-architecture/open-points.md#1013-hardening-before-production).
6. [Architecture decisions](decisions/README.md): each major choice with its alternatives; the [phase register](decisions/phase-register.md) shows the phase and the status of each decision.
7. [Cost model](pilot/installation/cost-model.md): estimated costs.
8. [Pilot target architecture](pilot-target/README.md) and [production architecture concept](production-architecture/README.md): the next planned step and the production target; both are concepts, not implemented.

**Developer**

1. [Quickstart](pilot/installation/README.md#quickstart): run profile L locally with mock agents.
2. [Deployment guide](pilot/installation/README.md): profiles L, C and F step by step.
3. [Configuration reference](pilot/installation/configuration-reference.md): environment variables and switches.
4. [Agent orchestration](pilot/architecture/agent-orchestration.md): pipeline, case state machine, agent isolation and the [eval gate](glossary.md#eval-gate).
5. [Data architecture](pilot/architecture/data-architecture.md): tables, ledger writes and the statistics snapshot.
6. [API contract v1.6](pilot/api-contract.md) and the [OpenAPI document](openapi.json): the endpoints.
7. [Adapting Cohors](adapting-cohors.md): what to change for another manufacturer, device class or market.

**PMS, RA and QA teams**

1. [Post-market surveillance with Cohors](case-study/README.md): obligations, roles, signal sources and three scenarios of a fictional manufacturer.
2. [The Cohors pilot](pilot/README.md): how far the pilot supports each obligation, and one case from signal to report.
3. [Compliance traceability](pilot/compliance-traceability.md): each obligation traced to mechanism, code and tests, plus the known gaps.
4. [Glossary](glossary.md): MDR terms and Cohors terms in plain language.
5. [Deadline clock](pilot/architecture/agent-orchestration.md#deadline-clock): how deadlines are computed, protected and escalated.
6. [Ledger](pilot/architecture/data-architecture.md#ledger): what an auditor can verify, and how.
7. [Limitations](evaluation/limitations.md): what is not validated or not yet measured.
8. [Adapting Cohors](adapting-cohors.md): [rule packs](glossary.md#rule-pack), reporting channels and the PMS plan.

## Page index

The pages by area, each with the status from its banner. Stubs at old paths are not listed; each one names the new place of its page. The production architecture concept and the rejected variant consist of several pages; their first pages list all of them.

| Area | Page | What it covers | Status |
|---|---|---|---|
| All phases | [Cohors README](../README.md) | Problem, benefit, PMS use case, architecture overview, design principles, phase map, limits | Varies by phase |
| All phases | [Project description](README.de.md) (German) | The original project README: case study, requirements and processes, deadline principle, architecture and implementation status | Varies by phase |
| All phases | [Adapting Cohors](adapting-cohors.md) | Reuse for another manufacturer, device class or market | Varies by phase |
| Case | [Post-market surveillance with Cohors](case-study/README.md) | The process at a glance, obligations, roles, signal sources, three scenarios of a fictional manufacturer, the assumption of the case | Context for all phases |
| Case | [Regulatory context](case-study/regulatory-context.md) | EUDAMED and its gradual roll-out; where reports go until the vigilance module is mandatory | Context for all phases |
| Pilot | [The Cohors pilot](pilot/README.md) | What is built, obligations and signal sources in the pilot, one case from signal to report, from MDR duty to architecture duty, scope, where reports go today, assumptions | Implemented |
| Pilot | [Compliance traceability](pilot/compliance-traceability.md) | Traceability matrix for MDR, MDCG and EN ISO 13485; deadlines; known gaps | Implemented |
| Pilot | [PMS pilot architecture diagram](pilot/architecture/README.md) | Solution architecture of the pilot with official Microsoft icons: components, communication flows, network and sizing | Implemented |
| Pilot | [System overview](pilot/architecture/system-overview.md) | Components, runtime, deployment profiles, failure domains, scaling, repository map | Implemented |
| Pilot | [Agent orchestration](pilot/architecture/agent-orchestration.md) | Agents, pipeline, case state machine, deadline clock, blinded verifier, evaluation | Implemented |
| Pilot | [Data architecture](pilot/architecture/data-architecture.md) | Data model, ledger, statistics, learning loop, analytics layer | Implemented |
| Pilot | [Security and compliance](pilot/architecture/security-and-compliance.md) | Threat model, identities, network, data protection; hardening before production in [open points, section 10.13](production-architecture/open-points.md#1013-hardening-before-production) | Implemented |
| Pilot | [AI agents: tasks, methods and data basis](pilot/agents.md) | Tasks, methods and data basis of the agents | Implemented |
| Pilot | [Connectors for FSN, EUDAMED and literature](pilot/connectors.md) | Field safety notices, EUDAMED master data, literature monitoring | Implemented |
| Pilot | [Learning loop and precedents](pilot/learning-loop.md) | Precedents, correction patterns and the growing gold set | Implemented |
| Pilot | [EUDAMED gateway](pilot/eudamed-gateway.md) | Reports, channels, status model, retries, evidence and the way to production | Implemented |
| Pilot | [EUDAMED gateway component](../eudamed-gateway/README.md) | Gateway, simulator and channels | Implemented |
| Pilot | [EUDAMED registration and certificates](pilot/eudamed-registration.md) | Registrations, certificates and machine-to-machine (M2M) access before the first submission | Implemented |
| Pilot | [API contract v1.6](pilot/api-contract.md) | API contract for vigilance under MDR Art. 87 | Implemented |
| Pilot | [OpenAPI document](openapi.json) | Machine-readable API description | Implemented |
| Pilot | [Test cases](pilot/test-cases.md) | Generated signals with matching product data, expected results and the coverage matrix | Implemented |
| Pilot | [Fabric add-on (profile F): Fabric and Foundry IQ](pilot/fabric-add-on.md) | The optional Fabric add-on as built: switches, one calculation basis, network, identities and rights, costs, activation, known limitations | Implemented |
| Pilot | [Fabric set-up](../fabric/README.md) | Fabric data basis of the optional add-on: ontology, semantic model, data agent | Implemented |
| Pilot | [Demo script](pilot/demo-script.md) | Preparation, ten demo scenarios, observability and the next planned step | Implemented |
| Pilot installation | [Deployment guide](pilot/installation/README.md) | Quickstart; profiles L, C and F step by step | Implemented |
| Pilot installation | [Configuration reference](pilot/installation/configuration-reference.md) | Environment variables and switches | Implemented |
| Pilot installation | [Operations](pilot/installation/operations.md) | Operating Cohors after deployment | Implemented |
| Pilot installation | [Cost model](pilot/installation/cost-model.md) | Estimated costs | Implemented |
| Pilot evaluation | [Evaluation of the pilot](evaluation/README.md) | Which documents hold the numbers, the method and the limits of the evaluation; the SHA-pinned files | Implemented |
| Pilot evaluation | [Methodology](evaluation/methodology.md) | How the evaluation was run | Implemented |
| Pilot evaluation | [Test results](evaluation/test-results.md) | Measured values with their status date | Implemented |
| Pilot evaluation | [Limitations](evaluation/limitations.md) | What is not validated or not yet measured | Implemented |
| Pilot evaluation | [Cleanroom evaluation r10 and r11](evaluation/agent-quality-r10-r11.md) | Report of the cleanroom evaluation r10 and r11, completed on 2026-11-27 | Implemented |
| Pilot target | [Pilot target architecture (concept)](pilot-target/README.md) | The next planned step: the pilot after all steps of the change plan, with building blocks, data flows, identities and rights, prompt protection and the prerequisites before go-live | Adopted concept, not implemented, start open |
| Pilot target | [Pilot change plan: data and identity](pilot-target/change-plan-data-and-identity.md) | Steps 1 to 8 (with steps 5a and 5b) with acceptance criteria, risks and open items for the data and identity architecture of the pilot | Adopted concept, not implemented, start open |
| Pilot target | [Lessons learned: data and identity architecture](pilot-target/lessons-learned.md) | Findings of the review of the data and identity architecture: observation, consequence and measure per finding | Adopted concept, not implemented, start open |
| Pilot target | [Data contract](../contracts/README.md) | Draft 1.0.2: trust tiers, systems, entities, relationships, metrics, the planned Data MCP and the agent roles; checked by a test | Draft; no effect at runtime |
| Production | [Production architecture concept](production-architecture/README.md) | The production target architecture with Azure SQL as the system of record and Fabric for analysis: summary, relation to the pilot, reading guide to its sections, diagrams and icons | Adopted concept, not implemented |
| Production | [Open points](production-architecture/open-points.md) | Section 10 of the concept: open points O1 to O146 with the phase each one blocks; the hardening before production in section 10.13 | Adopted concept, not implemented |
| Production | [Change concept: data and identity architecture](production-architecture/data-and-identity-change-concept.md) | Section 12 of the concept: two tracks, Data MCP, data contract as code, one metrics engine in Gold, OneLake security, identity chain, trust tiers, evaluation gate | Adopted concept, not implemented |
| Extensions | [Extensions beyond the targets](extensions/README.md) | PLM and ERP in the case analysis, Microsoft Agent 365 for the pilot, a fine-tuning trial | Planned, not decided |
| Extensions | [Fabric as a shared access layer for PLM and ERP](extensions/plm-erp-access-layer.md) | Fabric as a shared access layer, PLM as the first source, an ERP sketch | Planned, not decided |
| Extensions | [PLM simulation](../extensions/plm/README.md) | Synthetic PLM landing zone for OneLake, an upload script that defaults to a dry run, an ontology draft; not used by the pilot | Planned, not decided |
| Rejected | [Rejected design: Fabric only](rejected-designs/fabric-only/README.md) | Rejected design variant, kept for traceability and not maintained; production keeps Azure SQL as the system of record ([ADR-013](decisions/ADR-013-azure-sql-as-production-system-of-record.md)) | Rejected on 2026-11-27 |
| History | [Architecture and implementation concept of the PMS pilot](history/architecture-concept-v0.9.md) | Version 0.9 of 2026-11-19, the concept the pilot is based on | Superseded by the pilot as built |
| Decisions | [Architecture decisions](decisions/README.md) | Index of the architecture decision records (ADRs), with phase, status and dates | Varies by phase |
| Decisions | [Phase register](decisions/phase-register.md) | Decisions, assumptions and open items by phase; the status terms | Varies by phase |
| Decisions | [ADR-001: Multi-agent design](decisions/ADR-001-multi-agent-design.md) | Specialised agents that only propose | Pilot (as built): implemented |
| Decisions | [ADR-002: Orchestration](decisions/ADR-002-orchestration.md) | A fixed pipeline in code, not an LLM planner or a group chat | Pilot (as built): implemented |
| Decisions | [ADR-003: Human in the loop](decisions/ADR-003-human-in-the-loop.md) | Where a person decides | Pilot (as built): implemented |
| Decisions | [ADR-004: Ledger architecture](decisions/ADR-004-ledger-architecture.md) | The tamper-evident ledger | Pilot (as built): implemented |
| Decisions | [ADR-005: Fabric and OneLake extension](decisions/ADR-005-fabric-onelake-extension.md) | Optional analytics layer with SQL fallback | Pilot (as built): implemented |
| Decisions | [ADR-006: EUDAMED integration](decisions/ADR-006-eudamed-integration.md) | Gateway, simulator and reporting channels | Pilot (as built): implemented |
| Decisions | [ADR-007: Deadline clock](decisions/ADR-007-deadline-clock.md) | Deadlines from awareness, protected against relaxation | Pilot (as built): implemented |
| Decisions | [ADR-008: Blinded verifier](decisions/ADR-008-blinded-verifier.md) | A second medical opinion without seeing the first; a person resolves dissent | Pilot (as built): implemented |
| Decisions | [ADR-010: Model selection and evaluation gate](decisions/ADR-010-model-selection-and-eval-gate.md) | A model profile per agent; learned changes need four-eyes approval and a passed evaluation gate | Pilot (as built): implemented |
| Decisions | [ADR-012: One metrics engine in Gold](decisions/ADR-012-one-metrics-engine-in-gold.md) | The trend indicators under MDR Art. 88 are computed once in Gold, and every consumer reads the same metric tables | Pilot target and production: adopted, not implemented |
| Decisions | [ADR-013: Azure SQL as the production system of record](decisions/ADR-013-azure-sql-as-production-system-of-record.md) | Azure SQL stays the system of record in production and Fabric serves analysis; the switch to Fabric only is rejected | Production: adopted, not implemented |
| Decisions | [ADR-014: SQL Ledger for tamper evidence](decisions/ADR-014-sql-ledger-for-tamper-evidence.md) | SQL Ledger, not a hash chain anchored in Azure Confidential Ledger, makes the production records tamper-evident | Production: adopted, not implemented |
| Reference | [Glossary](glossary.md) | PMS, vigilance and Cohors terms; roles; abbreviations | Varies by phase |
| Reference | [References](references.md) | Legal texts, guidance, standards and Microsoft documentation, with retrieval dates | Varies by phase |

## Code folders

The code, the deployment files and the sample data belong to the pilot; `contracts/` belongs to the pilot target and `extensions/plm/` to the extensions. The [repository map](../README.md#repository-map) also lists the documentation folders by phase.

| Phase | Folder | What it contains | Main entry |
|---|---|---|---|
| Pilot | [`backend/`](../backend/) | API, deterministic core, agent clients, connectors, jobs, learning loop, tests | [`app/main.py`](../backend/app/main.py) |
| Pilot | [`frontend/`](../frontend/) | React app for the six roles | [`src/main.tsx`](../frontend/src/main.tsx) |
| Pilot | [`eudamed-gateway/`](../eudamed-gateway/) | Gateway with pre-check, mapping and the EUDAMED simulator | [`app/main.py`](../eudamed-gateway/app/main.py) |
| Pilot | [`foundry/`](../foundry/) | Agent definitions, prompts, evaluation data and scripts | [`create_or_update_agents.py`](../foundry/scripts/create_or_update_agents.py) |
| Pilot | [`infra/`](../infra/) | Bicep modules, Entra app roles, deployment scripts | [`main.bicep`](../infra/main.bicep) |
| Pilot | Root files | azd project (profile C) and local stack (profile L) | [`azure.yaml`](../azure.yaml), [`docker-compose.yml`](../docker-compose.yml) |
| Pilot | `scripts/` | Preflight and helper scripts | [`preflight.py`](../scripts/preflight.py) |
| Pilot | [`fabric/`](../fabric/) | Fabric add-on (profile F), optional: mirroring, SQL views, semantic model, ontology, data agent | [`setup_fabric.py`](../fabric/scripts/setup_fabric.py) |
| Pilot | [`samples/`](../samples/) | Demo signals, documents and scenarios with fictional cases, seed and knowledge data | [`inject.py`](../samples/inject.py), [`scenarios.json`](../samples/scenarios.json) |
| Pilot target | [`contracts/`](../contracts/README.md) | Data contract, draft 1.0.2, checked by a test; no effect at runtime | [`cohors-data-contract.yaml`](../contracts/cohors-data-contract.yaml) |
| Extensions | [`extensions/plm/`](../extensions/plm/) | PLM simulation with synthetic data; not used by the pilot | [`README.md`](../extensions/plm/README.md) |

Diagrams are in [`diagrams/`](diagrams/), screenshots of the pilot in [`screenshots/`](screenshots/). More detail: [Repository map of the pilot](pilot/architecture/system-overview.md#repository-map).

## Conventions

- **Language.** English pages use British spelling. A link to a German document carries "(German)" after the link text.
- **Evidence labels.** Every number carries a label and a source. *Measured* values come from [Test results](evaluation/test-results.md) with their status date; *estimated* values come from the [Cost model](pilot/installation/cost-model.md). *Observed* values were seen in a deployment or a run but not measured systematically; they cite their source, such as a report or a run, with its date. *Configured* values are settings in code or infrastructure and cite the file; where a page gives the file and line of a code constant, that reference stands in for the label. *Public statistics* are figures published by an authority; they cite the publisher and the page's status date, with the full source in [References](references.md#public-statistics-and-cases). PENDING marks evidence that waits for a planned deployment or proof; *open* marks a check that is not planned before publication. Both terms mean the same as in [Test results](evaluation/test-results.md#how-to-read-this-page). The [architecture decisions](decisions/README.md) also label a decided follow-up that is not implemented before publication as *open*. Legal periods carry an article reference instead.
- **Measured scope.** Measurements with deployed models exist for the backend of [evaluation round 2](evaluation/test-results.md#2-agent-quality-round-2-measured) (21 November 2026) and in the cleanroom follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before any human decision ([Test results §2.16](evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)). Mechanisms added later are marked as implemented and covered by tests with mock agents (status 2026-11-23). The cleanroom follow-up observed some of them: the protective deadline, the agent-only SPHT proposal, the direction of dissent, pending dissent resolutions and awareness clarifications, and the visible correlation links after the similarity threshold. The other mechanisms and every human decision are not measured with deployed models.
- **Code references.** Paths are relative links into the repository. Tests are named as `file.py::test_name`; unless stated otherwise they are in [`backend/tests/`](../backend/tests/).
- **Diagrams.** The diagrams of the English pages are Mermaid sources in [`diagrams/`](diagrams/), embedded in the pages, each with a source link and a legend of the shapes it uses.
- **Phase banners.** Every page in `docs/` and the READMEs of the repository root, `infra/`, `fabric/` and `foundry/` carry a banner below the title with phase, status and date; overview pages say "Phase: all". Stubs at old paths carry none, and neither do the SHA-pinned evaluation files; [Evaluation of the pilot](evaluation/README.md#sha-pinned-files) carries the banner for them. The [status terms](decisions/phase-register.md#status-terms) are defined in the phase register.

## Related

- [Cohors README](../README.md): the entry point with the use case, the design principles and the phase map.
- [Post-market surveillance with Cohors](case-study/README.md): the PMS process every page serves.
- [System overview](pilot/architecture/system-overview.md): the architecture of the pilot in one picture.
- [Phase register](decisions/phase-register.md): decisions, assumptions and open items by phase.
- [Glossary](glossary.md): the terms used on every page.
- [References](references.md): all sources with retrieval dates.
