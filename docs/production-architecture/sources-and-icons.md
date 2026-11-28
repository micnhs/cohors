# Sources, icons and files

> **Phase:** Production (target) · **Status:** Adopted concept, not implemented · **As of:** 2026-11-28 · **Part of:** [production architecture concept](README.md), section 11

## What this page answers

- Which pilot documents and architecture decisions does the concept draw on, and where are they used?
- Which external sources does the concept cite, and when were they retrieved and re-checked?
- Which official Microsoft icons do the diagrams use, under which terms, and what do they stand for?
- Which files make up the concept, and how are the diagram files produced?

## 11.1 Pilot documents

The documents were read up to 2026-11-27 from several active working versions of the pilot; they may have changed since then. ADR-012, the lessons learned, the data contract and the pilot change plan were written at the same time as section 12; the concept refers to them by their fixed paths. The concept adopts rules, decisions and measured values, but no environment data. The links point to the pilot documents in this repository.

| Document | Used for |
|---|---|
| [`docs/history/architecture-concept-v0.9.md`](../history/architecture-concept-v0.9.md) | Baseline architecture of the pilot |
| [`docs/extensions/plm-erp-access-layer.md`](../extensions/plm-erp-access-layer.md) | Fabric access layer and connection of PLM and ERP ([section 4.1](onelake-integration.md)) |
| [`docs/pilot/agents.md`](../pilot/agents.md) | Agent overview: tasks, methods and data basis of the agents ([section 4.2](identity-and-agent-365.md)) |
| [`docs/pilot/compliance-traceability.md`](../pilot/compliance-traceability.md) | Classification of Cohors as QMS software ([section 1.4](requirements-and-assumptions.md)) |
| [`docs/references.md`](../references.md) | Title and address of the IMDRF terminology (section 11.2) |
| [`docs/pilot/architecture/system-overview.md`](../pilot/architecture/system-overview.md), [`docs/pilot/architecture/data-architecture.md`](../pilot/architecture/data-architecture.md), [`docs/pilot/architecture/security-and-compliance.md`](../pilot/architecture/security-and-compliance.md) | Background on system structure, data storage and security |
| [`docs/decisions/`](../decisions/README.md) | Architecture decisions (table below) |
| [`backend/app/agents/profiles.py`](../../backend/app/agents/profiles.py), [`infra/main.bicep`](../../infra/main.bicep) | Model profiles of the agents ([section 4.2](identity-and-agent-365.md)) |
| [`infra/fabric-addon.bicep`](../../infra/fabric-addon.bicep), `infra/modules/` | Background on the set-up; no environment values adopted |
| [`foundry/README.md`](../../foundry/README.md), [`fabric/README.md`](../../fabric/README.md) | Background on Foundry and Fabric in the pilot |
| [`eudamed-gateway/README.md`](../../eudamed-gateway/README.md) | Gateway, simulator and authentication (sections [2.5](requirements-and-assumptions.md) and [4.5](eudamed-integration.md)) |
| [`extensions/plm/`](../../extensions/plm/README.md) | PLM simulation ([section 4.1](onelake-integration.md)) |
| [`docs/pilot/installation/cost-model.md`](../pilot/installation/cost-model.md) | Cost model of the pilot |
| [`docs/evaluation/test-results.md`](../evaluation/test-results.md) | Evaluation round 2 (runs r7 and r8 of 2026-11-21, 86 cases): source of the figures marked [pilot measurement] |
| [`docs/evaluation/limitations.md`](../evaluation/limitations.md) | Limitations of the pilot measurements |
| [`docs/pilot-target/lessons-learned.md`](../pilot-target/lessons-learned.md), [`docs/pilot-target/change-plan-data-and-identity.md`](../pilot-target/change-plan-data-and-identity.md) | Findings of the review as lessons learned, and the changes to the pilot ([section 12](data-and-identity-change-concept.md)) |
| [`contracts/cohors-data-contract.yaml`](../../contracts/cohors-data-contract.yaml) | Data contract of the pilot, draft, patch 1.0.2 of 2026-11-28 ([section 12](data-and-identity-change-concept.md)) |
| [`fabric/sql-endpoint/pms_ontology.sql`](../../fabric/sql-endpoint/pms_ontology.sql), [`backend/app/stats.py`](../../backend/app/stats.py), [`backend/app/config.py`](../../backend/app/config.py), [`foundry/scripts/create_or_update_agents.py`](../../foundry/scripts/create_or_update_agents.py) | Ontology views, reference statistics and data-path settings of the pilot ([section 12](data-and-identity-change-concept.md)) |

**Architecture decisions.** ADR-001 to ADR-012 are decisions of the pilot, with their titles in English as in the pilot; ADR-013 and ADR-014 record the decisions of 2026-11-27 for production.

| ADR | Title | Sections |
|---|---|---|
| [ADR-001](../decisions/ADR-001-multi-agent-design.md) | One specialised agent per PMS step | [2.5](requirements-and-assumptions.md) |
| [ADR-002](../decisions/ADR-002-orchestration.md) | Deterministic orchestration in the backend | [2.3](requirements-and-assumptions.md), [2.5](requirements-and-assumptions.md), [4](shared-building-blocks.md), [4.6](operations-and-validation.md), [5.2](sizing-and-costs.md), [6.1](target-architecture.md), [9](ga-preview-status.md), [10.12](open-points.md), [12.20](data-and-identity-change-concept.md), [12.26](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| [ADR-003](../decisions/ADR-003-human-in-the-loop.md) | Mandatory human gates with four-eyes approval | [2.3](requirements-and-assumptions.md), [2.5](requirements-and-assumptions.md), [4.2](identity-and-agent-365.md), [4.6](operations-and-validation.md), [6.2](target-architecture.md), [12.1](data-and-identity-change-concept.md) |
| [ADR-004](../decisions/ADR-004-ledger-architecture.md) | Tamper-evident ledger for PMS records | [1.2](requirements-and-assumptions.md), [2.5](requirements-and-assumptions.md), [6.3](target-architecture.md) |
| [ADR-005](../decisions/ADR-005-fabric-onelake-extension.md) | Fabric and OneLake as the extension layer for external systems | [0](README.md), [1.2](requirements-and-assumptions.md), [2.3](requirements-and-assumptions.md), [2.5](requirements-and-assumptions.md), [4.1](onelake-integration.md), [4.4](llm-security.md), [4.6](operations-and-validation.md), [6.1](target-architecture.md), [6.9](target-architecture.md), [12.1](data-and-identity-change-concept.md) |
| [ADR-006](../decisions/ADR-006-eudamed-integration.md) | EUDAMED integration through a separate gateway, simulator first | [2.5](requirements-and-assumptions.md), [4.5](eudamed-integration.md) |
| [ADR-007](../decisions/ADR-007-deadline-clock.md) | The deadline clock starts at the awareness date and is guarded against relaxation | [1.2](requirements-and-assumptions.md), [2.1](requirements-and-assumptions.md), [2.2](requirements-and-assumptions.md), [2.3](requirements-and-assumptions.md), [2.5](requirements-and-assumptions.md), [4.3](monitoring.md), [4.5](eudamed-integration.md), [6.5](target-architecture.md) |
| [ADR-008](../decisions/ADR-008-blinded-verifier.md) | A blinded verifier gives a second medical opinion, and a person resolves the dissent | [2.3](requirements-and-assumptions.md), [2.5](requirements-and-assumptions.md), [4.1](onelake-integration.md), [4.2](identity-and-agent-365.md), [4.4](llm-security.md), [6.8](target-architecture.md), [12.1](data-and-identity-change-concept.md), [12.2](data-and-identity-change-concept.md), [12.7](data-and-identity-change-concept.md), [12.19](data-and-identity-change-concept.md), [12.20](data-and-identity-change-concept.md) |
| [ADR-010](../decisions/ADR-010-model-selection-and-eval-gate.md) | Each agent has its own model profile; learned changes need four-eyes approval and a passed evaluation gate | [0](README.md), [2.3](requirements-and-assumptions.md), [2.5](requirements-and-assumptions.md), [4](shared-building-blocks.md), [4.2](identity-and-agent-365.md), [4.4](llm-security.md), [4.6](operations-and-validation.md), [5.3](sizing-and-costs.md), [5.4](sizing-and-costs.md), [10.12](open-points.md), [12.10](data-and-identity-change-concept.md), [12.20](data-and-identity-change-concept.md), [12.26](data-and-identity-change-concept.md), [12.27](data-and-identity-change-concept.md) |
| [ADR-012](../decisions/ADR-012-one-metrics-engine-in-gold.md) | One metrics engine in Gold; every consumer reads the same metric tables | [0](README.md), [2.5](requirements-and-assumptions.md), [4.1](onelake-integration.md), [6.2](target-architecture.md), [6.8](target-architecture.md), [12.1](data-and-identity-change-concept.md), [12.5](data-and-identity-change-concept.md), [12.10](data-and-identity-change-concept.md), [12.11](data-and-identity-change-concept.md), [12.16](data-and-identity-change-concept.md), [12.19](data-and-identity-change-concept.md), [12.21](data-and-identity-change-concept.md), [12.25](data-and-identity-change-concept.md) |
| [ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md) | Azure SQL stays the system of record in production; Fabric serves analysis | [0](README.md), [1.1](requirements-and-assumptions.md), [1.2](requirements-and-assumptions.md), [2.5](requirements-and-assumptions.md), [5.7](sizing-and-costs.md), [6.1](target-architecture.md), [6.3](target-architecture.md), [6.7](target-architecture.md), [6.9](target-architecture.md), [9](ga-preview-status.md), [10](open-points.md), [10.4](open-points.md), [10.6](open-points.md), [10.7](open-points.md), [10.10](open-points.md), [10.11](open-points.md), [10.12](open-points.md) |
| [ADR-014](../decisions/ADR-014-sql-ledger-for-tamper-evidence.md) | SQL Ledger, not a hash chain anchored in Azure Confidential Ledger, for tamper evidence in production | [0](README.md), [2.5](requirements-and-assumptions.md), [6.1](target-architecture.md), [6.3](target-architecture.md), [6.7](target-architecture.md), [6.9](target-architecture.md), [9](ga-preview-status.md), [10](open-points.md), [10.6](open-points.md), [10.12](open-points.md) |

ADR-009 and ADR-011 are not among the decisions of the pilot; their numbers are not reassigned ([`docs/decisions/README.md`](../decisions/README.md)).

**Style template.** The pilot's diagrams [`docs/diagrams/cohors-architecture.drawio`](../diagrams/cohors-architecture.drawio), [`cohors-network.drawio`](../diagrams/cohors-network.drawio) and [`cohors-agents-dataflow.drawio`](../diagrams/cohors-agents-dataflow.drawio) served only as a style template. Their content and environment data were not adopted.

## 11.2 External sources

Learn pages are cited in the text with their path and as-of date; [section 9](ga-preview-status.md) collects the status evidence. This section lists the other sources, retrieved from 2026-11-22 to 2026-11-27. All addresses were checked again on 2026-11-25, the sources added for section 12 on 2026-11-26, and those added for sections 12.18 to 12.27 on 2026-11-27 (notes at the end of this section). Quotations remain in English. The column "Section" states where the source is used.

**Law and guidance**

| Source | Link | Section |
|---|---|---|
| Regulation (EU) 2017/745 on medical devices (MDR) of 2017-04-05, OJ L 117 of 2017-05-05; consolidated version of 2026-11-09 | [CELEX 02017R0745-20261109](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20261109) | [2.1](requirements-and-assumptions.md), [2.2](requirements-and-assumptions.md), [2.3](requirements-and-assumptions.md), [2.4](requirements-and-assumptions.md), [3](system-context.md), [4.1](onelake-integration.md), [4.3](monitoring.md), [4.5](eudamed-integration.md), [4.6](operations-and-validation.md), [5.5](sizing-and-costs.md), [6.2](target-architecture.md), [10.3](open-points.md), [12.21](data-and-identity-change-concept.md), [12.26](data-and-identity-change-concept.md) |
| Regulation (EU) 2024/1860 of 2024-06-13, OJ L of 2024-07-09: "amending Regulations (EU) 2017/745 and (EU) 2017/746 as regards a gradual roll-out of Eudamed, the obligation to inform in case of interruption or discontinuation of supply, and transitional provisions for certain in vitro diagnostic medical devices" | [ELI reg/2024/1860](http://data.europa.eu/eli/reg/2024/1860/oj) | [4.5](eudamed-integration.md) |
| Council Regulation (EEC, Euratom) No. 1182/71 of 1971-06-03, OJ L 124 of 1971-06-08: "determining the rules applicable to periods, dates and time limits" | [CELEX 31971R1182](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:31971R1182) | [2.2](requirements-and-assumptions.md), [10.1](open-points.md) |
| Commission Decision (EU) 2025/2371 of 2025-11-26, OJ L of 2025-11-27: "on the notice regarding the functionality and the fulfilment of the functional specifications of certain electronic systems included in the European Database on Medical Devices referred to in Article 34(1) of Regulation (EU) 2017/745" | [ELI dec/2025/2371](http://data.europa.eu/eli/dec/2025/2371/oj) | [4.5](eudamed-integration.md) |
| Regulation (EU) 2024/1689 (AI Act) of 2024-06-13, OJ L of 2024-07-12 | [ELI reg/2024/1689](http://data.europa.eu/eli/reg/2024/1689/oj) | [1.4](requirements-and-assumptions.md) |
| Regulation (EU) 2026/1744 of 2026-07-08, OJ L of 2026-07-24: "amending Regulations (EU) 2024/1689, (EU) 2018/1139 and (EU) 2023/1230 as regards the simplification of the implementation of harmonised rules on artificial intelligence (Digital Omnibus on AI)" | [CELEX 32026R1744](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32026R1744) | [1.4](requirements-and-assumptions.md) |
| Directive (EU) 2022/2555 (NIS2) of 2022-12-14, OJ L 333 of 2022-12-27 | [CELEX 32022L2555](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32022L2555) | [1.3](requirements-and-assumptions.md), [2.1](requirements-and-assumptions.md), [4.3](monitoring.md), [4.6](operations-and-validation.md), [6.5](target-architecture.md), [10.1](open-points.md) |
| German BSI Act (BSIG) as amended by the German NIS2 Implementation Act (NIS2UmsuCG) of 2025-12-02, BGBl. 2025 I No. 301 of 2025-12-05, in force since 2025-12-06 | [BGBl. 2025 I No. 301](https://www.recht.bund.de/bgbl/1/2025/301/VO.html); unofficial version: [BSIG](https://www.gesetze-im-internet.de/bsig_2025/), [Annex 2](https://www.gesetze-im-internet.de/bsig_2025/anlage_2.html) | [1.3](requirements-and-assumptions.md), [2.1](requirements-and-assumptions.md), [4.6](operations-and-validation.md), [10.1](open-points.md) |
| Regulation (EU) 2016/679 (GDPR) of 2016-04-27, OJ L 119 of 2016-05-04 | [ELI reg/2016/679](http://data.europa.eu/eli/reg/2016/679/oj) | [2.1](requirements-and-assumptions.md), [4.6](operations-and-validation.md), [10.1](open-points.md) |
| MDCG 2023-3 Rev.2 (January 2025): "Questions and Answers on vigilance terms and concepts as outlined in the Regulation (EU) 2017/745 on medical devices", questions 14 and 15 | [document](https://health.ec.europa.eu/document/download/af1433fd-ed64-4c53-abc7-612a7f16f976_en) | [2.1](requirements-and-assumptions.md), [2.2](requirements-and-assumptions.md) |
| MDCG 2021-1 Rev.1 (May 2021): "Guidance on harmonised administrative practices and alternative technical solutions until EUDAMED is fully functional" | [document](https://health.ec.europa.eu/document/download/ea0369a7-d86c-465e-9a54-0c0dfb01bc84_en) | [2.1](requirements-and-assumptions.md), [4.5](eudamed-integration.md) |

**EUDAMED and eDelivery**

| Source | Link | Section |
|---|---|---|
| Commission announcement of 2025-11-27: "The EUDAMED four first modules will be mandatory to use as from 28 May 2026" | [announcement](https://health.ec.europa.eu/latest-updates/eudamed-four-first-modules-will-be-mandatory-use-28-may-2026-2025-11-27_en) | [4.5](eudamed-integration.md) |
| EUDAMED overview of the Commission | [overview](https://health.ec.europa.eu/medical-devices-eudamed/overview_en) | [4.5](eudamed-integration.md) |
| Commission Q&A on the gradual roll-out (2025-12-05), questions 7, 12 and 13 | [PDF](https://health.ec.europa.eu/document/download/0e7327c7-0e06-4fbd-90d3-8ab7bb30fe9f_en?filename=eudamed-qa_en.pdf) | [4.5](eudamed-integration.md) |
| Commission timeline (November 2025) | [PDF](https://health.ec.europa.eu/document/download/04ce2012-97df-4dd0-8a39-d4f6993b9e16_en?filename=md_eudamed_roadmap_en.pdf) | [4.5](eudamed-integration.md), [10.3](open-points.md) |
| Secondary source: Emergo by UL, "Mandatory Use of EUDAMED Vigilance Module Delayed Until 2028" (2026-10-27); not verified against any primary source | [news item](https://www.emergobyul.com/news/mandatory-use-eudamed-vigilance-module-delayed-until-2028) | [4.5](eudamed-integration.md) |
| Commission page "PMSV reporting forms" (as of 2026-05-07; SB 10781) | [page](https://health.ec.europa.eu/medical-devices-sector/new-regulations/guidance-mdcg-endorsed-documents-and-other-guidance/pmsv-reporting-forms_en) | [4.5](eudamed-integration.md) |
| MIR form 7.3.1 | [PDF](https://health.ec.europa.eu/document/download/e8ce9f53-82cb-44c8-a06e-91ad71c16b01_en?filename=md_new-reg_mir-form-v7.3.1_en.pdf) | [3](system-context.md), [4.5](eudamed-integration.md) |
| EUDAMED Information Centre, production (version 2.27.0 of 2026-07-24): "Machine-to-machine" with prerequisites, Party ID, security key per module and onboarding | [page](https://webgate.ec.europa.eu/eudamed-help/en/data-exchange/machine-to-machine.html) | [3](system-context.md), [4.5](eudamed-integration.md), [4.6](operations-and-validation.md) |
| EUDAMED Information Centre, production: "M2M – user guide" (PDF, 2026-08-27) | [PDF](https://webgate.ec.europa.eu/eudamed-help/en/files/M2M%20-%20user%20guide.pdf) | [4.5](eudamed-integration.md) |
| EUDAMED Information Centre, production: "Technical documentation" (XSD 3.0.30, without vigilance content) | [page](https://webgate.ec.europa.eu/eudamed-help/en/documentation/technical-documentation.html) | [4.5](eudamed-integration.md) |
| EUDAMED Information Centre, production: "Requirements for the different modes of data input"; source of the quotations on the access point ("on specific hardware on premises", Domibus, "most complex and costly") | [page](https://webgate.ec.europa.eu/eudamed-help/en/data-exchange/guidelines-on-data-exchange/requirements-for-the-different-modes-of-data-input.html) | [4.5](eudamed-integration.md), [10.3](open-points.md) |
| EUDAMED Information Centre, production: "Bulk upload" | [page](https://webgate.ec.europa.eu/eudamed-help/en/data-exchange/bulk-uploading-downloading/bulk-upload.html) | [4.5](eudamed-integration.md), [4.6](operations-and-validation.md) |
| EUDAMED Information Centre, Playground (version 3.36.2 of 2026-11-12): "Technical documentation", XSD schemas 3.0.36.1 and "DTX for Vigilance – services definition" (2026-11-12) | [page](https://webgate.ec.europa.eu/eudamed-play-help/en/documentation/technical-documentation.html), [XSD](https://webgate.ec.europa.eu/eudamed-play-help/en/files/XSD%20schemas.zip), [PDF](https://webgate.ec.europa.eu/eudamed-play-help/en/files/DTX%20for%20Vigilance%20-%20services%20definition.pdf) | [2.5](requirements-and-assumptions.md), [4.5](eudamed-integration.md), [4.6](operations-and-validation.md) |
| eDelivery AS4 – 1.15 of the Commission | [page](https://ec.europa.eu/digital-building-blocks/sites/spaces/DIGITAL/pages/467117638/eDelivery+AS4+-+1.15) | [3](system-context.md), [4.5](eudamed-integration.md), [10.3](open-points.md) |
| PKI service of the Commission for eDelivery (CommisSign-2) | [page](https://ec.europa.eu/digital-building-blocks/sites/spaces/DIGITAL/pages/467118576/PKI+service) | [4.5](eudamed-integration.md) |

**Standards, terminology and security**

| Source | Link | Section |
|---|---|---|
| ISO 13485:2016 "Medical devices — Quality management systems — Requirements for regulatory purposes", clauses 4.1.6, 4.2.5, 7.4 and 8.4 | subject to a fee, no link | [2.1](requirements-and-assumptions.md), [4.5](eudamed-integration.md), [4.6](operations-and-validation.md), [12.21](data-and-identity-change-concept.md) |
| ISO/TR 80002-2:2017 "Medical device software — Part 2: Validation of software for medical device quality systems" | subject to a fee, no link | [4.6](operations-and-validation.md) |
| IMDRF/AE WG/N43 FINAL:2020 with Annexes A to G: "IMDRF terminologies for categorized adverse event reporting: terms, terminology structure and codes". Title and address according to the pilot's reference list; the concept does not claim endorsement by the IMDRF. Annexes A to G, consolidated release 2025 (terms A0102, A010202 and A0103), retrieved on 2026-11-27 for addendum 1 (note at the end of this section) | [page](https://www.imdrf.org/documents/terminologies-categorized-adverse-event-reporting-aer-terms-terminology-and-codes), [release 2025](https://www.imdrf.org/sites/default/files/2025-03/Annexes%20A-G%20consolidated%20Release2025.xlsx) | [2.3](requirements-and-assumptions.md), [4.2](identity-and-agent-365.md), [4.4](llm-security.md), [4.6](operations-and-validation.md), [12.18](data-and-identity-change-concept.md), [12.20](data-and-identity-change-concept.md), [12.22](data-and-identity-change-concept.md), [12.23](data-and-identity-change-concept.md), [12.24](data-and-identity-change-concept.md) |
| W3C Trace Context, W3C Recommendation of 2021-11-23 | [page](https://www.w3.org/TR/trace-context/) | [4.3](monitoring.md) |
| OWASP Top 10 for LLM Applications 2026 (published 2026-10-27, modified 2026-11-03) | [page](https://genai.owasp.org/top-10-for-llm-applications-2026/) | [4.4](llm-security.md) |
| OWASP Top 10 for LLM Applications 2025 (PDF of 2025-03-12) | [page](https://genai.owasp.org/llm-top-10/) | [4.4](llm-security.md) |
| OWASP Top 10 for Agentic Applications 2026 (published 2026-10-28, modified 2026-11-16) | [page](https://genai.owasp.org/top-10-for-agentic-applications-2026/) | [4.4](llm-security.md) |
| Hines, Lopez, Hall, Zarfati, Zunger and Kiciman: "Defending Against Indirect Prompt Injection Attacks With Spotlighting", arXiv:2403.14720 (2024-03-20) | [arXiv](https://arxiv.org/abs/2403.14720) | [4.4](llm-security.md) |
| Sequeda, Allemang and Jacob: "A Benchmark to Understand the Role of Knowledge Graphs on Large Language Model's Accuracy for Question Answering on Enterprise SQL Databases", arXiv:2311.07509 (2023-11-13) | [arXiv](https://arxiv.org/abs/2311.07509) | [12.4](data-and-identity-change-concept.md) |
| Benjamini and Hochberg: "Controlling the false discovery rate: a practical and powerful approach to multiple testing", Journal of the Royal Statistical Society, Series B, 57(1), 289–300 (1995) | no link | [12.21](data-and-identity-change-concept.md) |
| Clopper and Pearson: "The use of confidence or fiducial limits illustrated in the case of the binomial", Biometrika, 26(4), 404–413 (1934) | no link | [12.24](data-and-identity-change-concept.md) |
| Microsoft Service Trust Portal; introduction on Learn: [compliance/assurance/stp-get-started](https://learn.microsoft.com/en-us/compliance/assurance/stp-get-started) (as of 2026-04-06) | [portal](https://servicetrust.microsoft.com/) | [4.6](operations-and-validation.md) |

**Announcements from Microsoft**

| Source | Link | Section |
|---|---|---|
| Microsoft Security Blog: "Microsoft Agent 365, now generally available, expands capabilities and integrations" (2026-05-01) | [post](https://www.microsoft.com/en-us/security/blog/2026/05/01/microsoft-agent-365-now-generally-available-expands-capabilities-and-integrations/) | [4.2](identity-and-agent-365.md), [9](ga-preview-status.md) |
| Microsoft Fabric Blog: announcement of the general availability of SQL database in Fabric (2025-11-18): "SQL database in Microsoft Fabric is officially Generally Available!" | [post](https://blog.fabric.microsoft.com/en-us/blog/announcing-sql-database-in-fabric-is-now-generally-available-ga) | [9](ga-preview-status.md) |
| Microsoft Fabric Blog: "Materialized Lake Views in Microsoft Fabric (Generally Available)" (2026-03-18); title, date and address from search results only (note at the end of this section) | [post](https://blog.fabric.microsoft.com/en-us/blog/materialized-lake-views-in-microsoft-fabric-generally-available) | [9](ga-preview-status.md) |
| Microsoft Agent Framework Blog: "Microsoft Agent Framework Version 1.0" (2026-04-03), "production-ready" | [post](https://devblogs.microsoft.com/agent-framework/microsoft-agent-framework-version-1-0/) | [9](ga-preview-status.md) |

**Prices and terms**

| Source | Link | Section |
|---|---|---|
| Azure Retail Prices API, endpoint `https://prices.azure.com/api/retail/prices`; description on Learn: [rest/api/cost-management/retail-prices/azure-retail-prices](https://learn.microsoft.com/en-us/rest/api/cost-management/retail-prices/azure-retail-prices) (as of 2026-01-06). Retrieved 2026-11-24 and 2026-11-25, the meters of the Data MCP on 2026-11-26; parameters as in [section 5.7](sizing-and-costs.md) | API | [4.4](llm-security.md), [5.7](sizing-and-costs.md), [9](ga-preview-status.md), [12.15](data-and-identity-change-concept.md) |
| Azure Key Vault pricing page (retrieved 2026-11-25): "Only actively used HSM protected keys (used in prior 30-day period) are charged, and each version of an HSM protected key is counted as a separate key." | [page](https://azure.microsoft.com/en-us/pricing/details/key-vault/) | [5.7](sizing-and-costs.md) |
| Supplemental Terms of Use for Microsoft Azure Previews | [page](https://azure.microsoft.com/en-us/support/legal/preview-supplemental-terms/) | [9](ga-preview-status.md) |

The Microsoft Product Terms were not retrieved first-hand. The statement in [section 4.2](identity-and-agent-365.md) that Agent 365 is not yet a Core Online Service comes from [microsoft-agent-365/admin/data-residency-protection-compliance](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/data-residency-protection-compliance) ([section 9](ga-preview-status.md)).

**Reachability on 2026-11-25.** recht.bund.de and blog.fabric.microsoft.com rejected automated retrieval (HTTP 403); the retrievals from 2026-11-22 to 2026-11-24 apply. imdrf.org did not respond; title and address follow the pilot's reference list, which confirmed them by web search on 2026-11-24. iso.org was not reachable; the standards are cited without a link. The W3C page rejected the scripted retrieval (HTTP 403) and was confirmed with a fetch tool.

**Reachability on 2026-11-26.** arxiv.org and the Azure Retail Prices API were retrieved directly. blog.fabric.microsoft.com again rejected automated retrieval (HTTP 403); the post on materialized lake views was not opened, and its title, date and address come from search results ([section 9](ga-preview-status.md), point 12).

**Reachability on 2026-11-27.** imdrf.org again did not respond; the annex file of release 2025 and its terms A0102, A010202 and A0103 follow addendum 1, which retrieved them on 2026-11-27. The paraphrases of MDR Art. 83(3), 87(4) and 88(1) and Annex III, Section 1(b) in sections 12.21 and 12.26 refer to the consolidated version of 2026-11-09; addendum 1 checked the wording of Annex III, Section 1(b) on 2026-11-27 against a version record outside EUR-Lex. ISO 13485:2016 clause 8.4 is cited by number with an own paraphrase; the two statistics papers are cited without a link.

## 11.3 Icons

The diagrams use official icons from Microsoft. The terms are worded identically on all four Learn pages apart from one word (the Entra page has "might", the Microsoft 365 page "may" instead of "can"): "Microsoft permits the use of these icons in architectural diagrams, training materials, or documentation. You can copy, distribute, and display the icons only for the permitted use unless granted explicit permission by Microsoft. Microsoft reserves all other rights." The FAQ for the Azure icons additionally requires that the icons are not cropped, flipped, rotated or distorted and that the product name is placed next to the icon.

| Set | Source | Package | Used |
|---|---|---|---|
| Azure Architecture Icons V25 | [azure/architecture/icons](https://learn.microsoft.com/en-us/azure/architecture/icons/) (as of 2026-11-05) | `Azure_Public_Service_Icons_V25.zip` (2026-11-05) with Terms of Use and FAQ | 32 icons |
| Microsoft Fabric | [fabric/fundamentals/icons](https://learn.microsoft.com/en-us/fabric/fundamentals/icons) (as of 2026-02-17) | npm package `@fabric-msft/svg-icons` 6.1.0 (MIT) | 7 item icons (64 px), 4 colour icons (48 px) |
| Microsoft Entra | [entra/architecture/architecture-icons](https://learn.microsoft.com/en-us/entra/architecture/architecture-icons) (as of 2026-06-15) | "Microsoft Entra architecture icons – Oct 2023" | 1 icon |
| Microsoft 365 | [previous-versions/microsoft-365/solutions/architecture-icons-templates](https://learn.microsoft.com/en-us/previous-versions/microsoft-365/solutions/architecture-icons-templates) (as of 2026-03-13, archived) | Content Icons 2024, variant "Microsoft Blue / 48x48 Dark Blue Icon" | 27 icons |

The counts cover the eleven diagrams of the production target architecture. The archived diagrams 04 and 05 of the [rejected design variant](../rejected-designs/fabric-only/README.md) use the same sets under the same terms, plus two icons that the production target architecture no longer shows: "Confidential Ledgers" from the Azure set and "SQL database" from the Fabric set.

**Implementation.**

- The icons are graphically unchanged and embedded in the .drawio files as SVG data URIs. Only the XML declaration, DOCTYPE and comments were removed; missing xmlns or viewBox declarations were added.
- All 71 icons are square and are displayed with a fixed aspect ratio; none is rotated, flipped or cropped.
- Every icon carries a label. For icons from the Azure, Fabric and Entra sets, the label (for a group icon, the group header) names the product, for Fabric also the item or feature such as Lakehouse or Mirroring, and where useful the function of the building block. There are no invented logos; boxes without a suitable icon carry text only.
- The icons from the Microsoft 365 set are concept symbols, not product logos.
- The Azure set V25 contains no icons for Microsoft Purview and Microsoft Teams. Purview therefore appears with the Microsoft 365 icon "Document Lock" (diagrams [02](target-architecture.md), [07](identity-and-agent-365.md) and [09](llm-security.md)) and in [diagram 06](onelake-integration.md) with the colour icon "purview" from the Fabric set, Teams with the Microsoft 365 icon "Chat" (diagrams [01](system-context.md) and [07](identity-and-agent-365.md)).

**Icons from the Fabric and Entra sets**

| Icon | Set | Diagrams |
|---|---|---|
| Mirrored database | Fabric, item | 02, 03, 06 |
| Lakehouse | Fabric, item | 02, 03, 06, 11, 12, 13 |
| Semantic model | Fabric, item | 02, 06, 11 |
| Data agent | Fabric, item | 02, 06, 11 |
| Shortcuts (icon "links") | Fabric, item | 06 |
| Copy job | Fabric, item | 06 |
| Eventhouse | Fabric, item | 08 |
| Fabric | Fabric, colour | 02, 03, 08 |
| OneLake | Fabric, colour | 01, 06, 11 |
| Data Factory | Fabric, colour | 06 |
| Purview | Fabric, colour | 06 |
| Microsoft Entra ID | Entra | 02, 03, 07, 09, 12 |

**Icons from the Azure set.** The column "Shown as" is filled only where the package name differs from the service or building block shown.

| Icon (package name) | Diagrams | Shown as |
|---|---|---|
| API Management Services | 02, 03, 09 | |
| Alerts | 08, 10 | Azure Monitor alerts; in 10 for acknowledgement monitoring |
| Application Gateways | 02, 03, 09 | |
| Application Insights | 02, 07, 08 | |
| Azure Cosmos DB | 03 | |
| Azure Sentinel | 02, 07, 08, 09 | Microsoft Sentinel |
| Azure Service Bus | 02, 03, 10 | |
| Azure Workbooks | 08 | Dashboards: Azure Workbooks, Azure Managed Grafana and Real-Time Dashboard |
| Bastions | 03 | |
| Cognitive Search | 02, 03, 09 | Azure AI Search |
| Conditional Access | 07 | |
| Container Apps Environments | 01, 02, 03, 07, 08 | Azure Container Apps: portal and API; in 03 and 08 the environment with portal, workers, jobs and EUDAMED gateway |
| Container Registries | 09 | Azure Container Registry with signed images, in the box "Only approved models and tools" |
| Content Safety | 02, 09 | |
| Cost Budgets | 09 | Quotas and Cost Management budgets |
| Cost Management | 08 | |
| DDoS Protection Plans | 03 | |
| DNS Private Resolver | 03 | |
| Firewalls | 03 | |
| Foundry Agent Service | 01, 02, 03, 07, 08, 09, 11, 12, 13 | |
| Foundry Models | 02, 03, 13 | in 03 together with Content Safety |
| Identity Governance | 07 | Microsoft Entra ID Governance |
| Key Vaults | 02, 03, 10 | |
| Log Analytics Workspaces | 02 | |
| Microsoft Defender for Cloud | 02, 07, 08, 09 | |
| Monitor | 03 | |
| Policy | 02 | |
| Private Endpoints | 03, 09 | |
| SQL Database | 01, 02, 03, 06, 08, 10, 11 | Azure SQL Database Hyperscale as the system of record |
| Storage Accounts | 02, 03, 09, 10 | Azure Blob Storage as WORM evidence store; in 10 also the integrity anchor with the SQL Ledger digests |
| Virtual Network Gateways | 03 | |
| Worker Container App | 01, 02, 03, 06, 07, 08, 09, 10, 11, 12, 13 | Azure Container Apps (apps and jobs): case worker, Data MCP, deadline watch, EUDAMED gateway and Submission Port, capacity and SoR probe, weekly search job |

**Concept symbols from the Microsoft 365 set**

| Icon | Stands for | Diagrams |
|---|---|---|
| Globe | EUDAMED | 01, 02, 03, 10 |
| Building | Example Hospital and reporters; NCA | 01, 02, 03, 10 |
| Database | PLM, ERP and satellites; in 06 also the consumers | 01, 02, 03, 06, 11 |
| Bot | Agent 365 | 01, 02, 07 |
| Chat | Microsoft Teams | 01, 07 |
| Document Lock | Microsoft Purview | 02, 07, 09 |
| Certificate | Notified body (01); signature, schema and idempotency (09); AS4 access point (10) | 01, 09, 10 |
| People Team | Business units, vigilance, RA/PRRC; medical review and triage (13) | 01, 02, 03, 07, 08, 10, 13 |
| Person | RA/PRRC | 01 |
| Signature | Four-eyes approval by QA and comparable approvals | 01, 08, 09, 10 |
| Heart Pulse | medical assessment (01); SLO of the SoR (08); medical plausibility (13) | 01, 08, 13 |
| People | Patients | 01 |
| Headset | Sales and customer service (01); round-the-clock on-call team (08) | 01, 08 |
| Document Text | Literature and registries (01); submission ID (08); visible rationale (09); scan candidates (13) | 01, 08, 09, 13 |
| Clock Alarm | Freshness contract (06, 11); deadlines (08, 09); deadline guard (13) | 06, 08, 09, 11, 13 |
| Clipboard Task List | Registry (07); case ID (08); supplements to linked cases (13) | 07, 08, 13 |
| Data Trending | Observability (07); FinOps (08) | 07, 08 |
| Lock Shield | Access policies | 07 |
| Person Settings | Agent sponsor | 07 |
| Shield Error | SOC | 08 |
| Mail Alert | Signal ID (08); field signal (13) | 08, 13 |
| Code | Trace ID (08); spotlighting and structured outputs (09); data contract as code (11) | 08, 09, 11 |
| Arrow Sync | Data as-of time, AS4 MessageId | 08 |
| Receipt | Acknowledgements | 08 |
| Checkmark Circle | Agent quality (08); eval gate and precedents by QA (09); acknowledgement check (10); structural check (13) | 08, 09, 10, 13 |
| Task List Square | Rules and catalogue binding | 09, 13 |
| Calculator | Metrics engine, ADR-012 (11); statistics snapshot (13) | 11, 13 |

## 11.4 Files

The concept consists of the 16 pages in `docs/production-architecture/` (entry: [README](README.md)) and the `diagrams/` folder with 33 files: one editable source (.drawio), one vector graphic (.svg) and one raster graphic (.png) per diagram.

| File (without extension) | Title | Embedded in section |
|---|---|---|
| `01-system-context` | System context | [3](system-context.md) |
| `02-target-overview` | Production target architecture, overview | [6.2](target-architecture.md) |
| `03-target-network` | Production target architecture, network | [6.4](target-architecture.md) |
| `06-onelake-integration` | Integration via OneLake | [4.1](onelake-integration.md) |
| `07-agent-365` | Agent 365 and agent identities | [4.2](identity-and-agent-365.md) |
| `08-monitoring` | Monitoring | [4.3](monitoring.md) |
| `09-security-layers` | Security layers | [4.4](llm-security.md) |
| `10-eudamed` | EUDAMED integration | [4.5](eudamed-integration.md) |
| `11-two-tracks` | Two tracks of data access | [12.2](data-and-identity-change-concept.md) |
| `12-identity-chain` | Identity chain of the Data MCP | [12.7](data-and-identity-change-concept.md) |
| `13-structural-check-second-round` | Structural check, second round and weekly search | [12.20](data-and-identity-change-concept.md) |

Diagrams 04 and 05 showed the rejected Fabric-only variant. They are kept with the [rejected design variant](../rejected-designs/fabric-only/README.md) in `docs/rejected-designs/fabric-only/diagrams/`, and their numbers are not reassigned.

**Origin.** All three formats are generated from the same diagram definition by a script that is not part of the repository. The .drawio file is the editable source in draw.io format. The script produces the .svg with its own renderer; the .png is rendered from the .svg at double resolution (diagram 01: 3000 × 1760 pixels). Whoever changes a .drawio file re-exports .svg and .png with draw.io afterwards.

## Related

- [Production architecture concept](README.md)
- [GA and preview status](ga-preview-status.md)
- [Open points](open-points.md)
- [Architecture decisions](../decisions/README.md)
- [Architecture concept of the pilot](../history/architecture-concept-v0.9.md)
