# Cohors documentation

## What this page answers

- Where to start if you are an Azure architect, a developer, or in a PMS, RA or QA team.
- Which pages exist, what each covers, and which documents go deeper.
- How the folders group into source, deployment and examples, without moving any folder.
- Which conventions the pages follow for language, evidence, code references and diagrams.

Cohors supports [post-market surveillance](glossary.md#post-market-surveillance-pms) (PMS) of medical devices under the EU MDR (Art. 83–92), with a focus on [vigilance](glossary.md#vigilance) (Art. 87): from an incoming [signal](glossary.md#signal) to an approved report, within the legal periods. It serves the medical reviewers, RA reviewers, QA and the [person responsible for regulatory compliance (PRRC)](glossary.md#person-responsible-for-regulatory-compliance-prrc) who carry this duty, and the architects who build their systems. [Agents](glossary.md#agent) propose; the [deterministic core](glossary.md#deterministic-core) and people decide; the [ledger](glossary.md#ledger) records every decision. The process is described in [Post-market surveillance with Cohors](post-market-surveillance.md).

> [!IMPORTANT]
> Cohors is a prototype. It is not a medical device and has not been validated under ISO 13485 or IEC 62304. This page is not legal advice. Cases, people, clinics, the manufacturer and its products in the examples are fictional. IMDRF codes and terms, references to the MDR and MDCG guidance (paraphrased) and the MHRA and ANSM excerpts in the connector test fixtures are real public content; see [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

## Reading paths

**Azure architect**

1. [Cohors README](../README.md): problem, benefit, PMS use case, architecture overview and quickstart on one page.
2. [System overview](architecture/system-overview.md): components, deployment profiles, failure domains, scaling path.
3. [Agent orchestration](architecture/agent-orchestration.md): agents propose, the core decides; the [deadline clock](glossary.md#deadline-clock) and the [blinded verifier](glossary.md#blinded-verifier).
4. [Data architecture](architecture/data-architecture.md): ledger, [hash chain](glossary.md#hash-chain), learning loop and the [Fabric add-on](glossary.md#fabric-add-on).
5. [Security and compliance](architecture/security-and-compliance.md): threat model, identities, network, checklist before production.
6. [Architecture decisions](decisions/README.md): each major choice with its alternatives.
7. [Cost model](implementation/cost-model.md): estimated costs.

**Developer**

1. [Cohors README](../README.md): run profile L locally with mock agents.
2. [Deployment guide](implementation/deployment-guide.md): profiles L, C and F step by step.
3. [Configuration reference](implementation/configuration-reference.md): environment variables and switches.
4. [Agent orchestration](architecture/agent-orchestration.md): pipeline, case state machine, agent isolation and the [eval gate](glossary.md#eval-gate).
5. [Data architecture](architecture/data-architecture.md): tables, ledger writes and the statistics snapshot.
6. [API contract v1.6](api-contract-eval2-mdr87.md) and the [OpenAPI document](openapi.json): the endpoints.
7. [Adapting Cohors](adapting-cohors.md): what to change for another manufacturer, device class or market.

**PMS, RA and QA teams**

1. [Post-market surveillance with Cohors](post-market-surveillance.md): obligations, roles, signal sources and one case from signal to report.
2. [Regulatory requirements](regulatory-requirements.md): each obligation traced to mechanism, code and tests, plus the known gaps.
3. [Glossary](glossary.md): MDR terms and Cohors terms in plain language.
4. [Deadline clock](architecture/agent-orchestration.md#deadline-clock): how deadlines are computed, protected and escalated.
5. [Ledger](architecture/data-architecture.md#ledger): what an auditor can verify, and how.
6. [Limitations](evaluation/limitations.md): what is not validated or not yet measured.
7. [Adapting Cohors](adapting-cohors.md): [rule packs](glossary.md#rule-pack), reporting channels and the PMS plan.

## Page index

| Group | Page | What it covers |
|---|---|---|
| Start | [Cohors README](../README.md) | Problem, benefit, PMS use case, architecture overview, quickstart, limits |
| Start | [Adapting Cohors](adapting-cohors.md) | Reuse for another manufacturer, device class or market |
| PMS and regulation | [Post-market surveillance with Cohors](post-market-surveillance.md) | Obligations, roles, signal sources, one case end to end, use case, scope |
| PMS and regulation | [Regulatory requirements](regulatory-requirements.md) | Traceability matrix for MDR, MDCG and EN ISO 13485; deadlines; known gaps |
| Architecture | [System overview](architecture/system-overview.md) | Components, runtime, deployment profiles, failure domains, scaling, repository map |
| Architecture | [Agent orchestration](architecture/agent-orchestration.md) | Agents, pipeline, case state machine, deadline clock, blinded verifier, evaluation |
| Architecture | [Security and compliance](architecture/security-and-compliance.md) | Threat model, identities, network, data protection, checklist before production |
| Architecture | [Data architecture](architecture/data-architecture.md) | Data model, ledger, statistics, learning loop, analytics layer |
| Architecture | [Production architecture (concept)](production-architecture/README.md) | Concept, not implemented: the target architecture with Azure SQL as the system of record and Fabric for analysis, and the [change concept for data and identity](production-architecture/data-and-identity-change-concept.md) (section 12) |
| Architecture | [Pilot change plan: data and identity](pilot-change-plan-data-and-identity.md) | Not implemented: steps 1 to 8 (with steps 5a and 5b) with acceptance criteria, risks and open items for the data and identity architecture of the pilot |
| Architecture | [Lessons learned: data and identity architecture](lessons-learned.md) | Findings of the review of the data and identity architecture: observation, consequence and measure per finding |
| Architecture | [Pilot target architecture (concept)](pilot-target-architecture.md) | Concept, not implemented, and the next planned step: the pilot after all steps of the change plan, with building blocks, data flows, identities and rights, prompt protection and the prerequisites before go-live |
| Architecture | [Rejected design: Fabric only](rejected-designs/fabric-only/README.md) | Rejected design variant, kept for traceability and not maintained; production keeps Azure SQL as the system of record ([ADR-013](decisions/ADR-013-azure-sql-as-production-system-of-record.md)) |
| Decisions | [Architecture decisions](decisions/README.md) | Index of the architecture decision records (ADRs) |
| Decisions | [ADR-001: Multi-agent design](decisions/ADR-001-multi-agent-design.md) | Specialised agents that only propose |
| Decisions | [ADR-002: Orchestration](decisions/ADR-002-orchestration.md) | A fixed pipeline in code, not an LLM planner or a group chat |
| Decisions | [ADR-003: Human in the loop](decisions/ADR-003-human-in-the-loop.md) | Where a person decides |
| Decisions | [ADR-004: Ledger architecture](decisions/ADR-004-ledger-architecture.md) | The tamper-evident ledger |
| Decisions | [ADR-005: Fabric and OneLake extension](decisions/ADR-005-fabric-onelake-extension.md) | Optional analytics layer with SQL fallback |
| Decisions | [ADR-006: EUDAMED integration](decisions/ADR-006-eudamed-integration.md) | Gateway, simulator and reporting channels |
| Decisions | [ADR-007: Deadline clock](decisions/ADR-007-deadline-clock.md) | Deadlines from awareness, protected against relaxation |
| Decisions | [ADR-008: Blinded verifier](decisions/ADR-008-blinded-verifier.md) | A second medical opinion without seeing the first; a person resolves dissent |
| Decisions | [ADR-010: Model selection and evaluation gate](decisions/ADR-010-model-selection-and-eval-gate.md) | A model profile per agent; learned changes need four-eyes approval and a passed evaluation gate |
| Decisions | [ADR-012: One metrics engine in Gold](decisions/ADR-012-one-metrics-engine-in-gold.md) | The trend indicators under MDR Art. 88 are computed once in Gold, and every consumer reads the same metric tables; not implemented yet |
| Decisions | [ADR-013: Azure SQL as the production system of record](decisions/ADR-013-azure-sql-as-production-system-of-record.md) | Azure SQL stays the system of record in production and Fabric serves analysis; the switch to Fabric only is rejected; not implemented yet |
| Decisions | [ADR-014: SQL Ledger for tamper evidence](decisions/ADR-014-sql-ledger-for-tamper-evidence.md) | SQL Ledger, not a hash chain anchored in Azure Confidential Ledger, makes the production records tamper-evident; not implemented yet |
| Evaluation | [Methodology](evaluation/methodology.md) | How the evaluation was run |
| Evaluation | [Test results](evaluation/test-results.md) | Measured values with their status date |
| Evaluation | [Limitations](evaluation/limitations.md) | What is not validated or not yet measured |
| Evaluation | [Cost model](implementation/cost-model.md) | Estimated costs |
| Implementation and operation | [Deployment guide](implementation/deployment-guide.md) | Profiles L, C and F step by step |
| Implementation and operation | [Configuration reference](implementation/configuration-reference.md) | Environment variables and switches |
| Implementation and operation | [Operations](implementation/operations.md) | Operating Cohors after deployment |
| Implementation and operation | [Test cases](implementation/test-cases.md) | Generated signals with matching product data, expected results and the coverage matrix |
| Implementation and operation | [EUDAMED gateway](implementation/eudamed-gateway.md) | Reports, channels, status model, retries, evidence and the way to production |
| Implementation and operation | [EUDAMED registration and certificates](implementation/eudamed-registration.md) | Registrations, certificates and machine-to-machine (M2M) access before the first submission |
| Reference | [Glossary](glossary.md) | PMS, vigilance and Cohors terms; roles; abbreviations |
| Reference | [References](references.md) | Legal texts, guidance, standards and Microsoft documentation, with retrieval dates |
| Reference | [OpenAPI document](openapi.json) | Machine-readable API description |

**Deep-dive documents.** These documents go into more detail than the pages above.

| Document | What it covers |
|---|---|
| [Project description](README.de.md) (German) | The original project README: case study, requirements and processes, deadline principle, architecture and implementation status |
| [Architecture and implementation concept of the PMS pilot](architecture-concept-pms-pilot.md) | Architecture and implementation concept of the pilot |
| [API contract v1.6](api-contract-eval2-mdr87.md) | API contract for vigilance under MDR Art. 87 |
| [Installation and deployment](Installation.md) | Installation and deployment of the prototype |
| [Connectors for FSN, EUDAMED and literature](connectors-fsn-eudamed-literature.md) | Field safety notices, EUDAMED master data, literature monitoring |
| [Learning loop and precedents](learning-loop-precedents.md) | Precedents, correction patterns and the growing gold set |
| [Fabric and Foundry IQ target architecture](fabric-foundry-iq-target-architecture.md) | Target architecture with Fabric and Foundry IQ |
| [Fabric as a shared access layer for PLM and ERP](fabric-access-layer-plm-erp.md) | Planned extension: Fabric as a shared access layer, PLM as the first source, an ERP sketch |
| [AI agents: tasks, methods and data basis](ai-agents-tasks-methods-data-basis.md) | Tasks, methods and data basis of the agents |
| [EUDAMED gateway](../eudamed-gateway/README.md) | Gateway, simulator and channels |
| [Fabric set-up](../fabric/README.md) | Fabric data basis: ontology, semantic model, data agent |

## Logical repository grouping

The repository groups its folders into three logical areas. No folder is moved; the grouping only helps you find your way.

| Group | Folder | What it contains | Main entry |
|---|---|---|---|
| src | [`backend/`](../backend/) | API, deterministic core, agent clients, connectors, jobs, learning loop, tests | [`app/main.py`](../backend/app/main.py) |
| src | [`frontend/`](../frontend/) | React app for the six roles | [`src/main.tsx`](../frontend/src/main.tsx) |
| src | [`eudamed-gateway/`](../eudamed-gateway/) | Gateway with pre-check, mapping and the EUDAMED simulator | [`app/main.py`](../eudamed-gateway/app/main.py) |
| src | [`foundry/`](../foundry/) | Agent definitions, prompts, evaluation data and scripts | [`create_or_update_agents.py`](../foundry/scripts/create_or_update_agents.py) |
| deployment | [`infra/`](../infra/) | Bicep modules, Entra app roles, deployment scripts | [`main.bicep`](../infra/main.bicep) |
| deployment | [`fabric/`](../fabric/) | Fabric add-on: mirroring, SQL views, semantic model, ontology, data agent | [`setup_fabric.py`](../fabric/scripts/setup_fabric.py) |
| deployment | Root files | azd project (profile C) and local stack (profile L) | [`azure.yaml`](../azure.yaml), [`docker-compose.yml`](../docker-compose.yml) |
| deployment | `scripts/` | Preflight and helper scripts | [`preflight.py`](../scripts/preflight.py) |
| examples | [`samples/`](../samples/) | Demo signals, documents and scenarios with fictional cases, seed and knowledge data | [`inject.py`](../samples/inject.py), [`scenarios.json`](../samples/scenarios.json) |
| examples | [`extensions/plm/`](../extensions/plm/) | Planned PLM extension with synthetic data; not used by the running pilot | [`README.md`](../extensions/plm/README.md) |

The documentation lives in `docs/`, diagrams in [`diagrams/`](diagrams/). More detail: [Repository map](architecture/system-overview.md#repository-map).

## Conventions

- **Language.** English pages use British spelling. A link to a German document carries "(German)" after the link text.
- **Evidence labels.** Every number carries a label and a source. *Measured* values come from [Test results](evaluation/test-results.md) with their status date; *estimated* values come from the [Cost model](implementation/cost-model.md). *Observed* values were seen in a deployment or a run but not measured systematically; they cite their source, such as a report or a run, with its date. *Configured* values are settings in code or infrastructure and cite the file; where a page gives the file and line of a code constant, that reference stands in for the label. *Public statistics* are figures published by an authority; they cite the publisher and the page's status date, with the full source in [References](references.md#public-statistics-and-cases). PENDING marks evidence that waits for a planned deployment or proof; *open* marks a check that is not planned before publication. Both terms mean the same as in [Test results](evaluation/test-results.md#how-to-read-this-page). The [architecture decisions](decisions/README.md) also label a decided follow-up that is not implemented before publication as *open*. Legal periods carry an article reference instead.
- **Measured scope.** Measurements with deployed models exist for the backend of [evaluation round 2](evaluation/test-results.md#2-agent-quality-round-2-measured) (21 November 2026) and in the cleanroom follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before any human decision ([Test results §2.16](evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)). Mechanisms added later are marked as implemented and covered by tests with mock agents (status 2026-11-23). The cleanroom follow-up observed some of them: the protective deadline, the agent-only SPHT proposal, the direction of dissent, pending dissent resolutions and awareness clarifications, and the visible correlation links after the similarity threshold. The other mechanisms and every human decision are not measured with deployed models.
- **Code references.** Paths are relative links into the repository. Tests are named as `file.py::test_name`; unless stated otherwise they are in [`backend/tests/`](../backend/tests/).
- **Diagrams.** The diagrams of the English pages are Mermaid sources in [`diagrams/`](diagrams/), embedded in the pages, each with a source link and a legend of the shapes it uses.

## Related

- [Cohors README](../README.md): the entry point with the use case and the quickstart.
- [Post-market surveillance with Cohors](post-market-surveillance.md): the PMS process every page serves.
- [System overview](architecture/system-overview.md): the architecture in one picture.
- [Glossary](glossary.md): the terms used on every page.
- [References](references.md): all sources with retrieval dates.
