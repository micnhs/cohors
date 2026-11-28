# Changelog

## What this page answers

- Which capabilities each tagged version of Cohors contains.
- Where the security policy and the known limitations of a version are described.
- How the version identifiers are formed.

Cohors supports post-market surveillance (PMS) and vigilance for class III implants. It covers the path from an incoming signal through the medical assessment and the reportability decision to the deadline for a serious incident and the manufacturer incident report (MIR) or trend report that a PRRC approves. This changelog records which of these steps a version supports, so that medical reviewers, regulatory affairs (RA), quality assurance (QA) and the PRRC can see what changed before they rely on a version.

> **Not a medical device. No real data.** All data in this repository is fictitious. EUDAMED, HPRA and MHRA are simulated.

The format follows [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/). Version identifiers use the syntax of [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html); the suffix `-capstone` marks the release submitted for the capstone review, and later releases have no suffix.

## v1.0.3 – 2026-11-29

Documentation release that orders the documentation by phase. The case study describes the problem, the PMS process and the use case; the pilot describes the prototype as built, with its installation and its evaluation; the pilot target, the production architecture and the extensions are concepts and plans; the architecture concept v0.9 is kept as history. Banners and a phase register show which assumptions and decisions apply in which phase and whether they are implemented, planned or rejected. The prototype behaves as in v1.0.2: outside Markdown, only document paths and names change, in comments, docstrings, strings, Mermaid sources, the OpenAPI description and the data contract, and the diagram generators move with the pages that embed their diagrams.

### Added

**Documentation**

- [Phase register](docs/decisions/phase-register.md): for every decision its status in the pilot as built, the pilot target and production, the date of the decision and of its implementation, and its source; it also shows where the [assumptions](docs/decisions/phase-register.md#assumptions-by-phase) and the [open items](docs/decisions/phase-register.md#open-items-by-phase) of each phase are recorded. The register decides nothing: each decision text stays in its source, a decision date that the source doesn't give is "not recorded", a phase about which no document says anything is "not stated", and a follow-up that is decided but not implemented is *open*.
- A banner below the title of 75 pages, the ADR template and the German project description included, names the phase, the status in that phase and the date: `> **Phase:** … · **Status:** … · **As of:** 2026-11-28`.
- [The Cohors pilot](docs/pilot/README.md), the entry page of the pilot as built: what is built, the MDR obligations and the signal sources with their status in the pilot, one case from signal to report, the step from MDR duty to architecture duty, the scope, where reports go today, implementation notes and the assumptions of the pilot.
- [Evaluation of the pilot](docs/evaluation/README.md), the entry page to the evaluation documents, with the list of the SHA-pinned files.
- [Extensions beyond the targets](docs/extensions/README.md): PLM and ERP in the case analysis, Microsoft Agent 365 for the pilot, which the production concept already includes, and a fine-tuning trial, all planned and not decided. The Agent 365 rows of the [references](docs/references.md) link this page.
- Assumptions per phase: C-A1 in the [case study](docs/case-study/README.md#assumptions-c-a), the planning volume of 250,000 signals per year in the example scenario; P-A1 to P-A12 in the [pilot](docs/pilot/README.md#assumptions-p-a), where P-A1 to P-A10 are the former assumptions A1 to A10 of the [cost model](docs/pilot/installation/cost-model.md#22-assumptions), P-A11 is the latency target of p95 ≤ 1 hour from signal to case ready at pilot load, set retrospectively on 2026-11-24, and P-A12 is the operation on working days, with the weekend pause of the Fabric capacity as a cost measure of the pilot; the [pilot target](docs/pilot-target/README.md#assumptions-t-a) reserves T-A. The production assumptions A1 to A12 keep their numbers.
- Section [10.13 Hardening before production](docs/production-architecture/open-points.md#1013-hardening-before-production) of the open points, O122 to O146: the "Before production" checklist of the pilot's [security and compliance](docs/pilot/architecture/security-and-compliance.md) page and the list "Phase 2: Hardening for production use" of the [infrastructure README](infra/README.md#production-hardening), merged into one list. A part that duplicates an existing point keeps that number (O2, O10, O14, O18, O23 and O41), and a row names the steps of the pilot target that already plan a measure, such as steps 1, 5 and 7 for the delimiting of untrusted content and the prompt-attack detection with Prompt Shields (O135).
- Where the former lists differed from the production concept, section 10.13 follows the concept. Microsoft Purview provides sensitivity labels, DLP and audit, and the catalogue and the lineage are in Fabric; the former list named Purview as the data catalogue (O143). The system of record runs on Azure SQL Hyperscale, zone-redundant with a high-availability replica and a geo-replica in the failover group in the disaster recovery region ([ADR-013](docs/decisions/ADR-013-azure-sql-as-production-system-of-record.md)), instead of SQL Business Critical or zone-redundant SQL with geo-backup (O144). The model lifecycle names successor models instead of gpt-5.x; the evaluation gate runs in Cohors' own pipeline because the CI/CD evaluation of Foundry is in preview, and continuous evaluation in Foundry monitors the quality; the concept doesn't name drift monitoring (O146). For the production connection to EUDAMED, the concept uses Key Vault Premium with HSM-protected keys and no separate HSM, instead of "Key Vault HSM"; whether connection option (a), key operations in Key Vault, or (b), a local keystore, applies to the AS4 access point stays open and is decided with the AS4 product (O126, O23).
- A column "Blocks" in all 13 tables of the [open points](docs/production-architecture/open-points.md) names the next phase that waits for a point: "pilot target", "production", or "–" for points that are closed, decided, replaced or not applicable.

### Changed

**Documentation**

- Moved to the pilot: the pilot architecture `docs/architecture/` with its diagrams and the generators `generate_architecture.py` and `generate_fabric_models.py` to [`docs/pilot/architecture/`](docs/pilot/architecture/README.md); `docs/ai-agents-tasks-methods-data-basis.md` to [`docs/pilot/agents.md`](docs/pilot/agents.md), `docs/api-contract-eval2-mdr87.md` to [`docs/pilot/api-contract.md`](docs/pilot/api-contract.md), `docs/connectors-fsn-eudamed-literature.md` to [`docs/pilot/connectors.md`](docs/pilot/connectors.md), `docs/demo-script.md` to [`docs/pilot/demo-script.md`](docs/pilot/demo-script.md), `docs/fabric-foundry-iq-target-architecture.md` to [`docs/pilot/fabric-add-on.md`](docs/pilot/fabric-add-on.md) and `docs/learning-loop-precedents.md` to [`docs/pilot/learning-loop.md`](docs/pilot/learning-loop.md); `eudamed-gateway.md`, `eudamed-registration.md` and `test-cases.md` from `docs/implementation/` to [`docs/pilot/`](docs/pilot/README.md).
- Moved to the pilot installation: `docs/implementation/deployment-guide.md` to [`docs/pilot/installation/README.md`](docs/pilot/installation/README.md), and `configuration-reference.md`, `cost-model.md` and `operations.md` from `docs/implementation/` to [`docs/pilot/installation/`](docs/pilot/installation/README.md).
- Moved to the pilot target: `docs/pilot-target-architecture.md` to [`docs/pilot-target/README.md`](docs/pilot-target/README.md), `docs/pilot-change-plan-data-and-identity.md` to [`docs/pilot-target/change-plan-data-and-identity.md`](docs/pilot-target/change-plan-data-and-identity.md), and `docs/lessons-learned.md` and the generator `docs/architecture/generate_pilot_target_architecture.py` to [`docs/pilot-target/`](docs/pilot-target/README.md).
- Moved to the extensions and the history: `docs/fabric-access-layer-plm-erp.md` to [`docs/extensions/plm-erp-access-layer.md`](docs/extensions/plm-erp-access-layer.md), and the architecture concept `docs/architecture-concept-pms-pilot.md` to [`docs/history/architecture-concept-v0.9.md`](docs/history/architecture-concept-v0.9.md).
- Split: the PMS page `docs/post-market-surveillance.md` becomes the [case study](docs/case-study/README.md), with the problem, the process, the obligations, the roles, the signal sources and the use case. The pilot status of the signal sources (column "Cohors") and of the obligations (columns "Cohors" and "How", with the legend Covered, Partial and Out of scope), and the sections on one case from signal to report, on the scope and on where reports go today, move to [the Cohors pilot](docs/pilot/README.md); the case study links the pilot tables.
- Split: `docs/regulatory-requirements.md` becomes the [regulatory context](docs/case-study/regulatory-context.md), EUDAMED and the reporting route until the vigilance module is mandatory, and the [compliance traceability](docs/pilot/compliance-traceability.md) of the pilot: the traceability matrix, EN ISO 13485 and the ledger, how Cohors counts deadlines and the known gaps.
- Split: the README sections "From MDR duty to architecture duty" and "Implementation notes" move to [the Cohors pilot](docs/pilot/README.md), and "One case end to end" becomes "How the pilot handles the case". Section "Phase 2: Hardening for production use" of the infrastructure README becomes [Production hardening](infra/README.md#production-hardening), and section "Limitations and phase 2" of the Fabric README becomes [Limitations and follow-ups of the Fabric add-on](fabric/README.md#limitations-and-follow-ups-of-the-fabric-add-on); the hardening lists are in section 10.13 of the open points.
- `docs/Installation.md` is merged into the [deployment guide](docs/pilot/installation/README.md). Its statements that the deployment guide, the [configuration reference](docs/pilot/installation/configuration-reference.md) and [operations](docs/pilot/installation/operations.md) didn't contain yet were checked against the code and added there, with the subnet names `appgw`, `aca` and `pe`. Operations adds the Azure CLI commands that pause and resume the Fabric capacity (`az fabric capacity suspend` and `az fabric capacity resume`). The known differences that compared these pages with the former installation page are resolved.
- Each of the 25 old Markdown paths and `docs/Installation.md` keeps a short stub that links the new page. Five stubs stay permanently, because SHA-pinned or frozen files name their paths: `docs/api-contract-eval2-mdr87.md`, `docs/demo-script.md`, `docs/implementation/cost-model.md`, `docs/learning-loop-precedents.md` and `docs/regulatory-requirements.md`. The other stubs stay for at least one release.
- The [README](README.md) follows the phases: the problem, the PMS process and use case, how the pilot handles the case, the architecture with the five design principles, a [phase map](README.md#phase-map) and a repository map by phase; the quickstart points to Profile L of the deployment guide. The [documentation overview](docs/README.md) lists the pages by phase, with reading paths and the code folders.
- The README, the [demo script](docs/pilot/demo-script.md#next-planned-step-pilot-target-architecture) and the German project description name the [pilot target architecture](docs/pilot-target/README.md) as the next planned step, with its start open and a short reason. Prompt Shields runs there on a separate Azure AI Content Safety resource that is connected privately and called with Microsoft Entra ID.
- The [German project description](docs/README.de.md) corrects statuses that were out of date: the measures M1 to M6 are implemented (partial deliveries R2a to R4 of 2026-11-23); the isolation of the medical verifier was implemented on 2026-11-23 and is tested with mocks only; the app role QA comes from `infra/scripts/entra-app-roles.json`; the weekend pause of the Fabric capacity runs through two Logic Apps and is a cost measure of the pilot; and the private endpoints and the firewall are planned before production instead of in "phase 2".
- The [decision index](docs/decisions/README.md) has the columns Phase, Status, Decided and Implemented instead of Status and Date, and each ADR and the ADR template replace the field "Date" with "Phase", "Decided" and "Implemented". For ADR-001 to ADR-010 the decision date is "not recorded", and their former date, the day of the first implementation, moves to "Implemented".
- The [Fabric add-on](docs/pilot/fabric-add-on.md) (Profile F), formerly "Target architecture Fabric + Foundry IQ", states its status: provisioned in the pilot environment on 2026-11-23 and deployed there on 2026-11-24, the analytics path checked manually, and the proof of the Data Agent PENDING because a first test with the service principal returned 401. "Fabric add-on" replaces "Fabric extension" and "target architecture" as its name, also in `scripts/preflight.py`, the Mermaid sources and code comments.
- The [API contract](docs/pilot/api-contract.md) marks sections 11 to 18 as its change history.
- Data contract 1.0.2 of 2026-11-28, still a draft, changes only document paths in [`contracts/cohors-data-contract.yaml`](contracts/cohors-data-contract.yaml) and the [contracts README](contracts/README.md).
- The generators of the pilot diagrams produce the same SVG and draw.io files as before; `generate_fabric_models.py` now finds the repository root itself. The [pilot target diagram](docs/diagrams/pilot-target-architecture.svg) is rendered again, because its footer names the document paths.
- Names are unified across the pages, notes about the work process are removed, and references to line numbers of other documents are replaced by links to sections.
- Release metadata: `CITATION.cff` names version 1.0.3 and the [security policy](SECURITY.md) lists `v1.0.3` as supported; the [test results](docs/evaluation/test-results.md) state what v1.0.3 changes outside the documentation.

## v1.0.2 – 2026-11-28

Documentation follow-up release to v1.0.1: the production decisions ADR-013 and ADR-014, one target architecture in the production architecture concept, the rejected Fabric-only variant as a separate rejected design and consistency fixes in the change concept for data and identity.

### Added

**Decisions (not implemented)**

- [ADR-013](docs/decisions/ADR-013-azure-sql-as-production-system-of-record.md): Azure SQL stays the system of record in production, and Fabric serves analysis; the switch to Fabric only that ADR-005 planned is rejected. Accepted on 2026-11-27, not implemented.
- [ADR-014](docs/decisions/ADR-014-sql-ledger-for-tamper-evidence.md): SQL Ledger, not a hash chain anchored in Azure Confidential Ledger with WORM storage, makes the production records tamper-evident. Accepted on 2026-11-27, not implemented.

### Changed

**Documentation**

- The [production architecture concept](docs/production-architecture/README.md) describes one target architecture: Azure SQL as the system of record and Fabric for analysis. Variant B (Fabric only), the comparison and recommendation, and diagrams 04 and 05 moved to [`docs/rejected-designs/fabric-only/`](docs/rejected-designs/fabric-only/README.md); they are marked as a rejected design and are not maintained, and text of the production pages that applied only to variant B is kept there as verbatim extracts. The page on variant A is now `target-architecture.md`, and diagrams 02 and 03 are now `02-target-overview` and `03-target-network`.
- The other production diagrams no longer distinguish variants A and B. Diagram 10 shows Azure SQL Database Hyperscale as the system of record and the SQL Ledger digests in Azure Blob Storage with a locked immutability policy as the integrity anchor; Azure Confidential Ledger follows only after approval by the security organisation.
- ADR-004 and ADR-005 are amended on 2026-11-27: ADR-004 anchors the digests in Azure Confidential Ledger at go-live only if the security organisation approves its endpoint (ADR-014), and ADR-005 records that ADR-013 rejected its planned switch to Fabric only.
- The limitations page and phase 2 of the infrastructure README follow ADR-014 and the amended ADR-004: the SQL Ledger digests in Azure Blob Storage with a locked immutability policy are the integrity anchor, and anchoring in Azure Confidential Ledger follows only if the security organisation approves its endpoint.
- Next step 2 of the README no longer plans a switch to Fabric only; it keeps PLM and ERP in the case analysis. The pilot target architecture names the switch as rejected.
- The decision index, its decision map and the documentation index list ADR-013 and ADR-014; the documentation index and the repository map of the README also list the rejected design.
- The change concept for data and identity (section 12) and the OneLake integration page follow the data contract: the correlation role receives T1 free text only on explicit request (table T18); read rights are set per agent role in the section `agent_roles` of the contract, not per entity; a freshness contract per entity is marked as an assumption of the target, not as content of the contract; and the derived artefacts are listed as in the contract, including the agent and Data Agent instructions.
- The notice for the Microsoft architecture icons counts the 73 icons per diagram set: 71 in the eleven diagrams of the target architecture and two more in the two diagrams of the rejected variant.
- The documentation describes decisions and approvals with their date, without naming individuals, and measurements, test runs and deployments without referring to a person; the production architecture concept is framed by its purpose and scope and, like the ADRs and the ADR template, names the role "Project owner".
- Release metadata: `CITATION.cff` names version 1.0.2 and the [security policy](SECURITY.md) lists `v1.0.2` as supported. In the [test results](docs/evaluation/test-results.md) and [limitations](docs/evaluation/limitations.md), measured and dated statements about v1.0.1 name v1.0.1 instead of "this release"; the test results state that v1.0.2 changes only documentation.
- The [publication manifest](docs/evaluation/artifacts/r10-r11/publication_manifest.json) keeps the SHA-256 of the v1.0.1 version of the [r10/r11 report](docs/evaluation/agent-quality-r10-r11.md); v1.0.2 removes only the approver's name from that report.

## v1.0.1 – 2026-11-28

Follow-up release to v1.0.0-capstone: English agent instructions and documentation, the production architecture as a concept, corrected IMDRF codes in the gold set and a cleanroom evaluation of the agents with the prompts of this release.

### Added

**Concepts (not implemented)**

- [Production architecture concept](docs/production-architecture/README.md): variant A with Azure SQL as the system of record and Fabric for analysis and serving, variant B with Fabric only, their comparison and a recommendation. Variant A is recommended for the first go-live and variant B as the target state once its six exit criteria are met. The concept is a draft for expert review.
- [Change concept for data and identity](docs/production-architecture/data-and-identity-change-concept.md), section 12 of the production architecture: a fixed decision track and a bounded investigation track, an internal Data MCP with four typed tools, a data contract as code, one metrics engine in Gold and an agent identity chain in two stages. Stage 2, in which agents call the Data MCP under their own agent identity, is a target path and not released. Addendum 1 of 2026-11-27 adds sections 12.18 to 12.27 with decision items DI9 to DI13 and diagram 13: a fixed structural check per case (DI9), a conditional second analysis round (DI10), a weekly case-independent search (DI11) and contract 1.1.0 with the case scope of the Data MCP (DI12). DI13 is an exception to ADR-012 for the rate context of a case: the worker computes it at assessment time, with the signals counted on the system of record and, in production, the exposure read from Gold; Gold stays the only computation of the PMS plan indicators. The other pages of the production architecture now describe the target data and identity state directly and link to the change concept for the reasons. Like the rest of the concept, addendum 1 is not implemented.
- [ADR-012](docs/decisions/ADR-012-one-metrics-engine-in-gold.md): one metrics engine in Gold; every consumer reads the same metric tables. Accepted, not implemented.
- Draft 1.0.0 of the [data contract](contracts/README.md). `backend/tests/test_data_contract.py` checks it against the pilot ontology, the SQL views and the backend; it has no effect at runtime.
- Patch 1.0.1 of the data contract of 2026-11-27, still a draft, changes descriptions and notes: the worker checks free text from its function tools and the Data MCP checks free text in its own results, and the worker computes the rate context of a case on the system of record (DI13, an exception to ADR-012). The contract records decision items DI2, DI3, DI5, DI6 and DI13 and open items O81, O84 and O106. Contract 1.1.0 (DI12) is planned and not part of this release.
- [Pilot change plan for data and identity](docs/pilot-target/change-plan-data-and-identity.md) in steps 1 to 8, with steps 5a and 5b; for the agent identity it covers stage 1 only. Nothing in it is implemented.
- [Pilot target architecture](docs/pilot-target/README.md): the pilot after all steps of the pilot change plan, with a target diagram; the README and the demo script name it as the next planned step. Nothing in it is implemented; its start date is open.
- [Lessons learned](docs/pilot-target/lessons-learned.md) from the review of the data and identity architecture.

**Evaluation**

- [Cleanroom evaluation r10/r11](docs/evaluation/agent-quality-r10-r11.md) of the agents with the prompts of this release: two runs, 92 accepted inputs and 88 case observations. Resolved category and reportability proposals each agreed with tolerant gold in 86/88 observations (97.7%), the captured active deadlines in 67/88 (76.1%); no discrepancy is lax. All signals are synthetic, agreement with the project gold is not clinical or regulatory validation, and expert grading is open. The 34 artifact files are in `docs/evaluation/artifacts/r10-r11/`; the test results, methodology and limitations are updated.
- In the published r10/r11 report and artifacts, retired fixture labels (product, lot and device-model labels, one organization and one clinic) are replaced by neutral `[FIXTURE_...]` placeholders, as described in the [projection mapping](docs/evaluation/artifacts/r10-r11/projection-mapping.md). The measured numbers are unchanged.

**Repository**

- Notices for the Microsoft architecture icons in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md#microsoft-architecture-icons) and the MIT license of the `@fabric-msft/svg-icons` package in `licenses/MIT-fabric-msft-svg-icons.txt`.
- Eleven screenshots in `docs/screenshots/`, newly added on 2026-11-27 and captured with the Foundry agents, the English user interface, English AI texts and fictitious personas.

### Changed

**Agents**

- The instructions of the Foundry agents (the nine prompt files `foundry/prompts/*.md`, synced to `backend/app/agents/prompts/`) are now in English. The translation is faithful: structure, rules, JSON keys, enum values, tool names, thresholds and the IMDRF code catalogue are unchanged. Language directives say "in the output language", so the `agent_output_language` setting alone decides the language of free-text fields. MDR citations use the style `Art. 2(65) MDR`.
- Further German model inputs (the JSON response instruction, tool-result and retrieval labels, the Foundry IQ and Fabric retrieval instructions, the released learning-note suffix, the vision transcription instruction and the Foundry agent descriptions) are now in English; RMF hazard names, counting rules and some tool error texts remain German.
- Prompt versions in this release: `signal_intake` 1.3.0, `medical_assessment` 1.6.0, `medical_verifier` 1.4.0, `medical_reconciliation` 1.1.0, `correlation` 1.4.0, `risk_criticality` 1.5.0, `regulatory_reporting` 1.2.0 (also for PSUR drafts), `deadline_watch` 1.1.0 and `literature_screening` 1.1.0. The cleanroom runs r10 and r11 used these prompts.

**Gold set**

- The IMDRF codes of three gold samples now match the case content: GS-S01 (A0103, A010402, A0601, A06 and E05 removed, A01 added), GS-S02 (A01 added) and GS-S13 (A071301 removed). The correction was approved under the four-eyes principle on 2026-11-25. The seed version stays 1.0.0; the change note `1.0.0+imdrf2026-s01-s13` in `backend/app/seed_data/gold_seed.json` records the correction.

**Documentation**

- All Markdown files except `docs/README.de.md` are in English.
- The comments and placeholders in `fabric/config.sample.json` are in English.
- Seven German-named documents in `docs/` have English file names: `API_Vertrag_Eval2_MDR87.md` → `api-contract-eval2-mdr87.md`, `Architekturkonzept_PMS_Pilot.md` → `architecture-concept-pms-pilot.md`, `Ausbaustufe_Fabric_Zugriffsschicht_PLM_ERP.md` → `fabric-access-layer-plm-erp.md`, `Connectors_FSN_EUDAMED_Literatur.md` → `connectors-fsn-eudamed-literature.md`, `Fabric_FoundryIQ_Zielarchitektur.md` → `fabric-foundry-iq-target-architecture.md`, `KI_Agenten_Aufgaben_Methoden_Datenbasis.md` → `ai-agents-tasks-methods-data-basis.md`, `Lernkreislauf_Praezedenzfaelle.md` → `learning-loop-precedents.md`.
- Diagram references use the English diagram names.
- Agent version statements refer to the English prompts of this release.
- The test results and limitations assign the test counts of 2026-11-25 to v1.0.0-capstone, add the local test counts of this release of 2026-11-27 (566 tests: 565 passed, 0 failed, 1 skipped) and name the parts of this release that the cleanroom runs did not include.
- Statements that only round 2 was measured with deployed models are aligned with the cleanroom follow-up r10/r11.
- The installation guide shows `AZURE_TOKEN_CREDENTIALS=AzureDeveloperCliCredential` for when `postprovision` stops at the 10-second timeout of `AzureCliCredential`.
- The production architecture concept is linked from the README and the documentation index.
- The diagrams have English labels, and the diagram files and their `.mmd` and `.drawio` sources have English names.
- Pilot diagrams: the product name stands at every icon, repurposed Azure icons are replaced, the mirrored database carries the Fabric icon and the Azure Developer CLI the generic developer console icon, and the Foundry frame is named Microsoft Foundry. The production diagrams also name the product at every icon.
- README.md, including its opening note, and docs/README.de.md state that Cohors is not an official Microsoft product and is not supported by Microsoft.
- Cohors is called a prototype in the documentation and in user-facing strings: the web app title, brand, header, footer and dashboard, the OpenAPI titles, the report PDF, and the gateway description and two of its limit messages. Identifiers such as `pms-pilot-v0` are unchanged, and "pilot" still names the operated environment.
- README.md, `docs/README.de.md` and further documents are revised editorially.
- The five design principles in the README are restated: each gives the rule, then what Cohors implements, where it differs and what is not built.
- The README title, introduction, case study and roles follow `docs/README.de.md`.
- The Fabric documentation describes the data path as mirroring into OneLake and uses the item names of the Fabric code, such as the semantic model `PmsAnalytics` and the mirrored database `mdb_pms_sql`.

### Fixed

- A failed master-data pre-check now lists its findings in English in the API error, with the German text kept in `detailDe`; the manufacturer and unidentified-device findings now have English translations.
- WAF: Signal titles quoting text in single quotes (e.g. a social-media rumour, sample S08) are no longer blocked; the policy exempts only rules 942110 (SQLI) and 99031001 (MS-ThreatIntel-SQLI) for the request argument `title` (infra/modules/appgw.bicep).
- The test of the Art. 120(2) certificate pre-check takes the UTC date, as the pre-check does, so it no longer fails between 00:00 and 01:00 CET. The production code is unchanged.
- Line citations of `backend/app/services/submissions.py` in six documents point to the current lines again.

### Known limitations

See [Limitations](docs/evaluation/limitations.md), which now include the limits of the cleanroom evaluation, and the known gaps in the [security policy](SECURITY.md#known-gaps-in-the-demo-configuration). The technical limits of v1.0.0-capstone remain: acknowledgement callbacks have no replay protection within their 5-minute window, the backend takes the acknowledgement time without a plausibility check, and on SQL Server the audit chain lock is held while a literature import runs the agent pipeline and while a submission calls the gateway ([Technical limits](docs/evaluation/limitations.md#3-technical-limits)).

Known issue: the agent definitions `foundry/agents/correlation.yaml` and `foundry/agents/risk_criticality.yaml` still contain hosted `fabric_dataagent` tool entries, although the Data Agent tool in Foundry Agent Service is deprecated from 6 November 2026. They remain in this release and are off by default (`fabricDataAgentOboEnabled` = false); the [pilot change plan](docs/pilot-target/change-plan-data-and-identity.md#step-7-foundry-adjustments-and-prompt-protection) removes them as its first change, before step 2; its start date is open.

## v1.0.0-capstone – 2026-11-25

First tagged release of the pilot.

### Added

**Workflow and human oversight**

- Case workflow with human gates: medical review, reportability decision by RA, and report approval by a PRRC under the four-eyes principle. The approver must differ from the author and the last editor of the report.
- Mandatory justification for decisions and corrections.
- Fail-safe: if an agent fails, the case goes to `AI_FAILED` and needs a manual assessment or a re-run, so a reviewer never receives an empty review.
- Process stepper per case, derived from the state machine and the ledger.
- Master data correction with justification; shortening a deadline needs an explicit confirmation.
- Follow-up documents arrive as `FOLLOW_UP` signals and return the case to medical review.
- Similar-case links; confirmed duplicates are not counted twice.
- Already-reported check against the manufacturer's own submitted MIRs. It is informational only and never changes a category, deadline or status.

**Deadlines and rules**

- Rule packs for the EU, Ireland, Great Britain and Northern Ireland.
- Deadline clock: deterministic deadlines from the awareness date and the rule pack, tracked by the Deadline Watch job, which escalates to the responsible role as a deadline approaches. Automatic paths may shorten a running deadline but never relax it.
- Protective deadline: at first assessment, the shortest period that any source indicates (agent proposal, medical assessment, verifier, default for insufficient information) applies until a human decision resolves it.

**Agents**

- LLM agents in Microsoft Foundry for signal intake, medical assessment, correlation, risk and criticality, regulatory reporting including PSUR drafts, and literature screening. A mock provider runs the same workflow locally without Azure.
- Blinded verifier: by default, a second medical agent assesses each case independently; disagreement is recorded in the ledger as dissent.
- Deterministic statistics and trend analysis.
- Prompt versions in this release: `medical_assessment` 1.5.1 and `medical_verifier` 1.3.1, whose prompts carry the updated IMDRF code list. The pilot deployment of 2026-11-24 uses 1.5.0 and 1.3.0 with the previous code list. No evaluation run is recorded for either pair ([Limits of the evaluation](docs/evaluation/limitations.md#1-limits-of-the-evaluation)).

**Learning loop**

- Mandatory correction reasons, a precedent index with an anti-anchoring guard, change proposals with four-eyes approval and an eval gate, a versioned gold set and a shadow mode. No fine-tuning.

**Audit trail**

- Audit trail on Azure SQL ledger tables, ledger digests in blob storage with an immutability (WORM) policy that is not locked in the pilot, and a ledger verification API.
- Ledger verification fails closed: if the check against the stored digests fails or their locations cannot be looked up, the verification API reports the ledger as not verified, with the error, and does not fall back to a fresh digest. Without digest storage, as in the local stack, it verifies against a freshly generated digest and flags the result, because such a check has no external anchor.
- PDF export of reports with a draft watermark until approval; each export's SHA-256 hash is written to the audit trail.

**Market sources and submissions**

- Connectors for field safety notices (FSN), EUDAMED master data and literature.
- EUDAMED gateway with an AS4 access point simulator and simulated national channels for HPRA and MHRA, including acknowledgements.
- Service-to-service authentication between backend and EUDAMED gateway: the gateway's routes and the simulator's AS4 endpoint require a shared API key, and the backend accepts acknowledgements only with an HMAC-SHA256 signature over timestamp and body, at most 5 minutes off. Without a configured secret, both refuse every request.
- The simulator's admin API, which the web app's EUDAMED mailbox page calls, is off by default and is switched on deliberately for demos (`SIM_ADMIN_ENABLED`).

**Platform**

- Web app (React, Vite). User interface, agent outputs and reports in English (default) or German.
- Local stack with Docker Compose, without default passwords and with ports published on `127.0.0.1` only; Azure deployment with Bicep and the Azure Developer CLI.
- Optional Fabric add-on (mirroring, SQL views, semantic model, ontology, data agent). It is off by default; this version of the Fabric code has not been verified in a live deployment.

**Repository**

- MIT license, third-party notices, security policy, citation metadata, and a CI workflow that runs the backend, gateway, PLM extension and frontend tests, an offline link check and a secret scan.
- Documentation entry point in [docs/README.md](docs/README.md).

### Known limitations

See [Limitations](docs/evaluation/limitations.md) and the known gaps in the [security policy](SECURITY.md#known-gaps-in-the-demo-configuration). Among them, acknowledgement callbacks have no replay protection within their 5-minute window, and the backend takes the acknowledgement time without a plausibility check; both checks are planned after this release ([Technical limits](docs/evaluation/limitations.md#3-technical-limits)).

Audit chain lock on SQL Server: importing a literature hit (`POST /api/literature/hits/{hit_id}/decide`) keeps the lock while the agent pipeline runs, and submitting a report keeps it during the call to the gateway. Other audit writers wait meanwhile, and a writer that waits longer than 60 seconds fails. A fix is planned after this release ([Technical limits](docs/evaluation/limitations.md#3-technical-limits)).

## Related

- [Documentation overview](docs/README.md)
- [Security policy](SECURITY.md)
- [Limitations](docs/evaluation/limitations.md)
- [Test results](docs/evaluation/test-results.md)
- [Glossary](docs/glossary.md)
- [Citation metadata](CITATION.cff)
- [License](LICENSE)
- [Third-party notices](THIRD_PARTY_NOTICES.md)
