# Phase register: decisions, assumptions and open items by phase

> **Phase:** all · **Status:** varies by phase · **As of:** 2026-11-28

## What this page answers

- Which decision holds in which phase: the pilot as built, the pilot target and production?
- When was each decision taken, and is it implemented?
- Where are the assumptions and the open items of each phase recorded?

The register decides nothing. Each decision text stays in its source: an architecture decision record (ADR), the
change concept, the API contract or a concept page. A row here states only the status per phase and the dates, and
links the source. The [documentation overview](../README.md) describes the phases.

## Status terms

| Status | Meaning | Dates shown |
|---|---|---|
| Implemented | Built; in the pilot or one of its profiles | Decided, implemented |
| Adopted | Decided, not implemented | Decided |
| Planned | Intended, not decided | — |
| Open | Question recorded, not decided | O-number |
| Interim | Rule in force until a named decision replaces it | Set |
| Rejected | Considered and decided against | Decided, with source |
| Superseded | Replaced by a later decision | Decided, with link to the successor |

- **Not recorded:** the source gives no date for the decision itself. For ADR-001 to ADR-010 only the day of the
  first implementation is recorded, and the register doesn't infer a decision date from it.
- **Not stated:** no document says whether the decision holds in that phase.
- ***open*:** a decided follow-up that is not implemented before publication, or a question that is checked later.
- **—** in the column "Implemented": decided, not implemented before publication (*open*).

The ADR field "Status" (Accepted, Superseded) describes the record. The status per phase in this register is a
separate statement.

## Architecture decisions

The decision texts are in the [ADRs](README.md#index). Production adopts the pilot decisions as described in
[Architecture principles from the ADRs](../production-architecture/requirements-and-assumptions.md#25-architecture-principles-from-the-adrs).

| ADR | Decision | Pilot (as built) | Pilot target | Production | Decided | Implemented |
|---|---|---|---|---|---|---|
| [ADR-001](ADR-001-multi-agent-design.md) | One specialised agent per PMS step | Implemented | Stays; whether `deadline_watch` stays an agent is to be checked ([below](#deadline_watch)) | Adopted: nine agents, each with its own Entra Agent ID and tool allowlist | not recorded | 2026-11-19 |
| [ADR-002](ADR-002-orchestration.md) | Deterministic orchestration in the backend | Implemented | Stays; the second round (DI10) needs an amendment of ADR-002, open (O96) | Adopted: the case worker orchestrates; no orchestration by a language model and no Foundry Workflows | not recorded | 2026-11-19 |
| [ADR-003](ADR-003-human-in-the-loop.md) | Human gates and four-eyes approval | Implemented; amended for E7 on 2026-11-23 | Stays | Adopted: approvals only in the portal, with strong authentication | not recorded | 2026-11-19 |
| [ADR-004](ADR-004-ledger-architecture.md) | Append-only SQL ledger with hash chain and WORM-protected digests | Implemented; anchoring of the digests in Azure Confidential Ledger at go-live made conditional on 2026-11-27 | Stays | Adopted; [ADR-014](ADR-014-sql-ledger-for-tamper-evidence.md) decides the mechanism (SQL Ledger) | not recorded | 2026-11-19 |
| [ADR-005](ADR-005-fabric-onelake-extension.md) | Fabric optional; Azure SQL stays the system of record | Implemented; profile F optional | Partly superseded by [ADR-012](ADR-012-one-metrics-engine-in-gold.md) | Adopted as option 1 of [ADR-013](ADR-013-azure-sql-as-production-system-of-record.md) | not recorded | 2026-11-21 |
| [ADR-006](ADR-006-eudamed-integration.md) | EUDAMED through a separate AS4 gateway | Implemented with the EUDAMED simulator; no real submission | No change stated | Adopted: Submission Port with adapters, Playground as the test environment, replay protection | not recorded | 2026-11-19 |
| [ADR-007](ADR-007-deadline-clock.md) | Deadline clock from the awareness date, guarded against relaxation | Implemented | Stays | Adopted: deadlines in the system of record, scheduled messages plus a backstop query | not recorded | 2026-11-19 |
| [ADR-008](ADR-008-blinded-verifier.md) | Blinded verifier; a person resolves the dissent | Implemented | Stays | Adopted unchanged; the worker enforces the isolation boundary | not recorded | 2026-11-20 |
| [ADR-010](ADR-010-model-selection-and-eval-gate.md) | Model profile per agent; evaluation gate | Implemented; the follow-up of 2026-11-24 (candidate mode, A/A series, four-eyes approval of twin cases) is adopted, not implemented (*open*) | The gate decides which parts of the investigation track are switched on ([step 6](../pilot-target/change-plan-data-and-identity.md#step-6-evaluation-gate-with-structural-context-arms-a-s-b-and-c), arms A, S, B and C); one call path or a recorded exception for the medical stages is open (O121) | Adopted: evaluation gate as the release criterion, extended by red teaming | not recorded | 2026-11-20 |
| [ADR-012](ADR-012-one-metrics-engine-in-gold.md) | One metrics engine in Gold | Not implemented | Adopted (steps 2 and 3); exception DI13 | Adopted; exception DI13 | 2026-11-26 | — |
| [ADR-013](ADR-013-azure-sql-as-production-system-of-record.md) | Azure SQL stays the system of record in production; Fabric serves analysis | Holds already | Binding: the system of record stays in Azure SQL | Adopted | 2026-11-27 | — |
| [ADR-014](ADR-014-sql-ledger-for-tamper-evidence.md) | SQL Ledger for tamper evidence | Not applicable; the pilot keeps ADR-004 | Not applicable; the target keeps ADR-004 | Adopted | 2026-11-27 | — |

## Data and identity decisions

- The decision items DI1 to DI8 are recorded in [12.11 Decisions](../production-architecture/data-and-identity-change-concept.md#1211-decisions),
  DI9 to DI13 in [12.25 Decisions DI9 to DI13](../production-architecture/data-and-identity-change-concept.md#1225-decisions-di9-to-di13)
  of the change concept.
- In the pilot as built, no decision item is implemented. Only the data contract
  ([`contracts/`](../../contracts/README.md)) and its test exist, and they have no effect at runtime
  ([pilot change plan](../pilot-target/change-plan-data-and-identity.md)).
- In production, all decision items are part of the adopted concept.
- The column "Pilot target" names the [steps of the pilot change plan](../pilot-target/change-plan-data-and-identity.md#steps).

| DI | Decision (short) | Pilot target | Production | Decided |
|---|---|---|---|---|
| DI1 | Fixed decision track and bounded investigation track | Adopted (5, 6) | Adopted | 2026-11-26 |
| DI2 | Domain model as a versioned data contract with trust tiers | Adopted (1) | Adopted | 2026-11-26 |
| DI3 | MDR Art. 88 metrics computed once, in Gold | Adopted (2, 3) | Adopted | 2026-11-26 |
| DI4 | Gold materialized, Direct Lake on OneLake, OneLake security; subject to O79 and O80 | Adopted (2, 3, 4) | Adopted | 2026-11-26 |
| DI5 | Agents query structured data through the Data MCP with four typed tools | Stage 1 adopted (4, 5); stage 2 open (O88) | Stage 1 adopted; stage 2 open (O88) | 2026-11-26 |
| DI6 | Prompt protection by trust tier | Adopted (1, 7) | Adopted | 2026-11-26 |
| DI7 | Foundry: one call path, strict schemas, versions from CI | Adopted (7) | Adopted | 2026-11-26 |
| DI8 | Fabric IQ outside the case path, reviewed every six months | Adopted (7) | Adopted | 2026-11-26 |
| DI9 | Fixed structural check per case | Adopted (5a, 6) | Adopted | 2026-11-27 |
| DI10 | Conditional second round by rule; only tightens | Adopted (5b, 6) | Adopted | 2026-11-27 |
| DI11 | Weekly case-independent search on exploratory Gold metrics; candidates go to QA and RA | Adopted (8) | Adopted | 2026-11-27 |
| DI12 | Contract 1.1.0; structural neighbourhood as case scope | Adopted (1, 2, 5); not implemented before publication | Adopted | 2026-11-27 |
| DI13 | Exception to ADR-012: the worker computes the rate context at assessment time | Adopted (2) | Adopted | 2026-11-27 |

## Domain decisions

- The binding text of the domain decisions E1 to E8 is in
  [API contract, section 10](../pilot/api-contract.md#10-domain-decisions-open-e5-and-e7-decided-on-2026-11-23). An
  interim rule applies until a decision replaces it.
- Whether E1 to E8 hold for the pilot target and production is not stated in any document. The register says so
  until it is decided.

| E | Question (short) | Pilot (as built) | Pilot target, production |
|---|---|---|---|
| E1 | May RA confirm a deadline relaxation after a medical downgrade? | Interim: yes, with justification, PROVISIONAL | Not stated |
| E2 | May a field correction extend a running deadline? | Interim: blocked (422) | Not stated |
| E3 | Does `NOT_AWARE` end the deadline guard? | Interim: no; only `NOT_REPORTABLE` (four-eyes) | Not stated |
| E4 | Is a pure rate increase an SPHT criterion? | Interim: yes, leads to `REVIEW_REQUIRED` | Not stated |
| E5 | Threshold for SIMILAR_CASE | Implemented: 0.80, configurable; decided 2026-11-23 | Not stated |
| E6 | Reliability per source type | Interim: rule-set table, PROVISIONAL | Not stated |
| E7 | Approval of precedent candidates | Implemented: QA only, after case closure, four-eyes; decided 2026-11-23 | Not stated |
| E8 | Relaxation target after an SPHT rejection | Interim: 10 days | Not stated |

## Other decisions

| Item | Status | Phase | Decided | Source |
|---|---|---|---|---|
| Fabric as the system of record (Fabric-only variant) | Rejected | Production | 2026-11-27 | [ADR-013](ADR-013-azure-sql-as-production-system-of-record.md), [rejected design](../rejected-designs/fabric-only/README.md) |
| Separate HSM | Rejected; keys, certificates and secrets only in Azure Key Vault Premium with HSM-protected keys | Production | 2026-11-25 | [Shared building blocks](../production-architecture/shared-building-blocks.md), paragraph "Key management" |
| Fine-tuned model per step | Rejected: excluded; option 3 of ADR-010, not built | All | not recorded | [ADR-010](ADR-010-model-selection-and-eval-gate.md), [learning loop, section 8](../pilot/learning-loop.md#8-regulatory-context) |
| Fine-tuning trial | Planned, not decided; needs a change of ADR-010 and passes the evaluation gate | Extensions | — | [Extensions](../extensions/README.md#fine-tuning-trial) |
| PLM and ERP in the case analysis (access layer) | Planned, not decided | Extensions | — | [Extensions](../extensions/README.md#plm-and-erp-in-the-case-analysis), [planned extension](../extensions/plm-erp-access-layer.md) |
| Microsoft Agent 365 | Planned, not decided, for the pilot; part of the adopted production concept, with open points | Extensions; production | — | [Extensions](../extensions/README.md#microsoft-agent-365), [production section 4.2](../production-architecture/identity-and-agent-365.md), [open points 10.5](../production-architecture/open-points.md#105-agents-models-and-agent-365) |
| Prompt Shields on a dedicated, privately connected Content Safety resource with Microsoft Entra ID access | Adopted | Pilot target | 2026-11-27 | [Pilot target, prompt protection](../pilot-target/README.md#prompt-protection); O119 |
| Agent access to the Data MCP: directly or only through the worker (stage 2) | Open (O88); decided after the production change concept is complete and on its basis | Pilot target, production | — | [Open points](../production-architecture/open-points.md), [pilot target](../pilot-target/README.md#not-part-of-the-target) |

### `deadline_watch`

The documents differ on `deadline_watch`:

- The [overview table](../pilot/agents.md#12-overview-table) of the agent overview lists it as Foundry agent 1.1.0.
- The job `caj-pms-deadline-watch` runs deterministically and calls no language model
  ([agent overview, 2.8](../pilot/agents.md#28-deadline_watch-deadline-monitoring);
  [Deadline Watch](../pilot/architecture/agent-orchestration.md#deadline-watch)).
- [Step 7](../pilot-target/change-plan-data-and-identity.md#step-7-foundry-adjustments-and-prompt-protection) of the
  pilot change plan removes its agent definition and prompts.

Whether ADR-001 needs an amendment is *open*; it is checked when step 7 is implemented.

## Assumptions by phase

| Phase | Register | Content |
|---|---|---|
| Case | [Case study, assumptions](../case-study/README.md#assumptions-c-a) | C-A1: 250,000 signals per year in the example scenario |
| Pilot (as built) | [Pilot, assumptions](../pilot/README.md#assumptions-p-a) | P-A1 to P-A10, the assumptions of the [cost model](../pilot/installation/cost-model.md#22-assumptions); P-A11, the latency at pilot load; P-A12, operation on working days |
| Pilot target | [Pilot target, assumptions](../pilot-target/README.md#assumptions-t-a) | Reserved; no numbered assumptions yet |
| Production | [Requirements and assumptions, 1.3](../production-architecture/requirements-and-assumptions.md#13-assumptions) | A1 to A12 |
| History | [Architecture concept v0.9](../history/architecture-concept-v0.9.md) | A1 to A11 are requirements of the concept, cited as "concept requirement A9" |

## Open items by phase

This section links the lists; it copies none of them.

| Phase | Where the open items are |
|---|---|
| Pilot (as built) | [Limitations](../evaluation/limitations.md); [known gaps](../pilot/compliance-traceability.md#known-gaps) of the compliance traceability; [pending and open values](../evaluation/test-results.md#7-pending-and-open) of the test results; known differences in the [installation guide](../pilot/installation/README.md#known-differences) and the [configuration reference](../pilot/installation/configuration-reference.md#known-differences) |
| Pilot target | [Open points](../production-architecture/open-points.md) with "Blocks" = "pilot target", all in [10.12](../production-architecture/open-points.md#1012-data-and-identity-change); the [open points of the pilot target](../pilot-target/README.md#open-points) also cite O33 (met), O37 (blocks production) and O88 (not part of the target) |
| Production | [Open points](../production-architecture/open-points.md) with "Blocks" = "production"; [10.13 Hardening before production](../production-architecture/open-points.md#1013-hardening-before-production) takes in the former lists of the pilot pages |
| Extensions | [Extensions](../extensions/README.md): a list of its own, without O-numbers while nothing is decided |

## Related

- [Architecture decision records](README.md)
- [Documentation overview](../README.md)
- [Case study](../case-study/README.md)
- [Pilot](../pilot/README.md)
- [Pilot target architecture](../pilot-target/README.md)
- [Production architecture](../production-architecture/README.md)
- [Extensions](../extensions/README.md)
- [Rejected design: Fabric only](../rejected-designs/fabric-only/README.md)
- [Architecture concept v0.9](../history/architecture-concept-v0.9.md)
