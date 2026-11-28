# Extensions beyond the targets

> **Phase:** Extensions (beyond the targets) · **Status:** Planned, not decided · **As of:** 2026-11-28

## What this page answers

- Which extensions are planned beyond the pilot target architecture and the production target architecture?
- What exists of each one today, and what would it need before a decision?

Nothing on this page is decided or built in the pilot. The list has no O-numbers while nothing is decided. The [phase register](../decisions/phase-register.md) shows the status of every item.

| Extension | Status | Exists today |
|---|---|---|
| [PLM and ERP in the case analysis](#plm-and-erp-in-the-case-analysis) | Planned, not decided | A concept, a PLM simulation with synthetic data and an ontology draft |
| [Microsoft Agent 365](#microsoft-agent-365) | Planned, not decided, for the pilot; part of the adopted production concept, with open points | The production concept and its open points |
| [Fine-tuning trial](#fine-tuning-trial) | Planned, not decided; needs a change of ADR-010 and passes the evaluation gate | A feedback dataset; no training takes place |

## PLM and ERP in the case analysis

Today Azure SQL holds the case record and the ledger, and Microsoft Fabric is an optional add-on that mirrors the database read-only ([Fabric add-on (profile F)](../pilot/fabric-add-on.md)). In production, too, Azure SQL stays the system of record and Fabric serves analysis ([ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md)). The Fabric integration is to grow and bring satellite systems into the case analysis, product lifecycle management (PLM) first and enterprise resource planning (ERP) later, because they hold what changed in design, process and supply chain. Today Cohors detects clusters of signals from the same lot ([`tools.py`](../../backend/app/agents/tools.py) l. 228–239, 257, 266–267) and sees the deviation and change references in the lot release record ([`models.py`](../../backend/app/technical/models.py) l. 86–97), but not what changed and from which lot onwards. Change effectivity exists only in the PLM simulation with synthetic data ([`extensions/plm/`](../../extensions/plm/)), and ERP is only sketched. Every PLM or ERP record that enters a case decision needs a reproducible snapshot and a freshness contract. A PLM match remains a hint, not proof; assessment and decision stay with the medical reviewer, the RA reviewer and the PRRC.

The pilot target architecture loads the synthetic PLM landing zone and a synthetic ERP genealogy into Gold for its structural check and its evaluation gate ([pilot target architecture](../pilot-target/README.md)). Connecting a real PLM or ERP system goes beyond it and is not decided.

Concept, phase plan and open decisions: [Fabric as a shared analytical access layer, PLM as the first additional source, ERP sketch](plm-erp-access-layer.md).

## Microsoft Agent 365

Cohors is to register and govern its agents in Microsoft Agent 365, Microsoft's control plane for AI agents. Foundry prompt agents, the type Cohors uses, support registry sync and activity data collection. Agent 365 adds an inventory of all agents with their owners, agent identities in Microsoft Entra Agent ID with access control through Microsoft Entra, and protection with Microsoft Defender and Microsoft Purview. Data residency needs a check first: Agent 365 keeps agent inventory, analytics and governance data in the geography of the Microsoft Entra tenant, not in the Azure region of the Foundry resource, and individual Foundry resources can be opted out of the data collection ([Agent 365 integration with Foundry](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/agent-365-integration), [Agent 365 overview](https://learn.microsoft.com/en-us/microsoft-agent-365/overview), both retrieved 2026-11-24). Agent 365 governs the agents; it does not replace the human gates in the case API ([principle 5](../../README.md#five-design-principles)).

For the pilot, Agent 365 is planned, not decided; the pilot target architecture does not include it. The production target architecture includes it in its adopted concept ([Agent 365 and agent identities](../production-architecture/identity-and-agent-365.md)), and its open questions are in [open points 10.5](../production-architecture/open-points.md#105-agents-models-and-agent-365).

## Fine-tuning trial

Agent quality is to improve further, and every change passes the existing evaluation gate; this includes a trial of fine-tuning. Reviewers' corrections already form a feedback dataset that is suitable for fine-tuning, but no training takes place ([`feedback.py`](../../backend/app/learning/feedback.py) l. 1–3, [learning loop](../pilot/learning-loop.md)). [ADR-010](../decisions/ADR-010-model-selection-and-eval-gate.md) has excluded fine-tuning so far, because a fine-tuned model needs its own validation and change control, so a trial needs a change of ADR-010 first. In a trial, a fine-tuned model would be a candidate like any other change: compared with the production overlay in use on the versioned gold set in a dry run behind the pipeline's isolation boundary, with four-eyes approval and optional shadow mode before release. The blinded verifier stays its own agent with its own model profile ([ADR-008](../decisions/ADR-008-blinded-verifier.md)).

## Related

- [Phase register](../decisions/phase-register.md)
- [Pilot target architecture](../pilot-target/README.md)
- [Production architecture concept](../production-architecture/README.md)
- [PLM simulation with synthetic data](../../extensions/plm/README.md)
- [Documentation index](../README.md)
