# Architecture decision records

> **Phase:** all · **Status:** varies by phase · **As of:** 2026-11-28

## What this page answers

- Which architecture decisions shape Cohors, and which post-market surveillance (PMS) obligation drives each one?
- What status, phase, decision date, implementation date and priority does each decision have?
- How is each decision evidenced, and how should the evidence be read?

**PMS link.** Post-market surveillance under the EU Medical Device Regulation (MDR) obliges a manufacturer to gather
and analyse field data on its devices (Art. 83), to report serious incidents and field safety corrective actions
(FSCA) within fixed deadlines (Art. 87), to report trends (Art. 88) and to keep the resulting records under the
control of its quality management system (Art. 10(9); ISO 13485 §4.2.5). The person responsible for regulatory
compliance (PRRC) must ensure that the PMS and reporting obligations are met (Art. 15(3)(c) and (d)). Every record
below names the PMS step it serves, the obligation that drives it and the role that is accountable.

The records document decisions that were already taken and implemented in the pilot, with three exceptions that are
not implemented before publication (*open*). [ADR-012](ADR-012-one-metrics-engine-in-gold.md) records a decision of
2026-11-26; the [pilot change plan](../pilot-target/change-plan-data-and-identity.md) describes its steps.
[ADR-013](ADR-013-azure-sql-as-production-system-of-record.md) and [ADR-014](ADR-014-sql-ledger-for-tamper-evidence.md)
record two decisions of 2026-11-27 for production: Azure SQL stays the system of record and Fabric serves analysis,
and SQL Ledger makes the records tamper-evident. The
[production architecture concept](../production-architecture/README.md) describes the production target architecture that
follows from them. [ADR-010](ADR-010-model-selection-and-eval-gate.md) also names new work: the follow-up
decided on 2026-11-24 (a candidate mode for the gate, an A/A series for its tolerance, four-eyes
approval of twin cases), marked as such and *open*. The records follow one line of argument:

> Compliance by construction in post-market surveillance: the model proposes, a deterministic core decides, the
> ledger proves.

The [phase register](phase-register.md) shows for each decision whether it holds in the pilot as built, the pilot
target and production, and lists the assumptions and open items of each phase.

## Index

| ADR | Decision | PMS step and driving obligation | Phase | Status | Decided | Implemented | Priority |
|---|---|---|---|---|---|---|---|
| [ADR-001](ADR-001-multi-agent-design.md) | One specialised agent per PMS step, not one generalist agent | Signal intake to report drafting; MDR Art. 83, 87 | Pilot (as built) | Accepted | not recorded | 2026-11-19 | Must |
| [ADR-002](ADR-002-orchestration.md) | Deterministic orchestration in the backend; agents never steer the case flow | Case lifecycle from receipt to acknowledgement; ISO 13485 §4.1.6 | Pilot (as built) | Accepted | not recorded | 2026-11-19 | Must |
| [ADR-003](ADR-003-human-in-the-loop.md) | Human gates and four-eyes approval for every regulatory decision | Reportability decision, submission, precedent approval; MDR Art. 15(3), 87 | Pilot (as built) | Accepted | not recorded | 2026-11-19 | Must |
| [ADR-004](ADR-004-ledger-architecture.md) | Append-only SQL ledger with hash chain and WORM-protected digests | Records of every PMS step; ISO 13485 §4.2.5, MDR Art. 10(8) | Pilot (as built) | Accepted | not recorded | 2026-11-19 | Must |
| [ADR-005](ADR-005-fabric-onelake-extension.md) | Fabric and OneLake as optional analytics and extension layer; Azure SQL stays the system of record; the planned switch to Fabric only was rejected by ADR-013 | Trend analysis, periodic safety update report (PSUR) inputs, product lifecycle management (PLM) and enterprise resource planning (ERP) context; MDR Art. 86, 88 | Pilot (as built) | Accepted | not recorded | 2026-11-21 | Must |
| [ADR-006](ADR-006-eudamed-integration.md) | EUDAMED through a separate AS4 gateway with pre-check and simulator | Submission of manufacturer incident reports (MIR), FSCA and trend reports; MDR Art. 87(1), 92, 123(3)(ec) | Pilot (as built) | Accepted | not recorded | 2026-11-19 | Must |
| [ADR-007](ADR-007-deadline-clock.md) | Deadline clock starts at the awareness date and is guarded against relaxation | Reportability decision and initial report; MDR Art. 87(3) to (7) | Pilot (as built) | Accepted | not recorded | 2026-11-19 | Must |
| [ADR-008](ADR-008-blinded-verifier.md) | A blinded verifier gives a second medical opinion; a person resolves the dissent | Medical assessment of serious incidents; MDR Art. 87(1) and (7), ISO 13485 §8.2.2 | Pilot (as built) | Accepted | not recorded | 2026-11-20 | Should |
| [ADR-010](ADR-010-model-selection-and-eval-gate.md) | Model profile per agent; learned rule and prompt changes released only after four-eyes approval and an evaluation gate | Change control of the AI components; MDR Art. 10(9), Annex III Section 1(b), ISO 13485 §4.1.6, §7.3.9 | Pilot (as built) | Accepted | not recorded | 2026-11-20 | Should |
| [ADR-012](ADR-012-one-metrics-engine-in-gold.md) | One metrics engine in Gold: the indicators are computed once, and every consumer reads the same metric tables | Trend reporting, PSUR inputs, rate context of the correlation and risk agents; MDR Art. 86(1), 88(1), Annex III Section 1(b) | Pilot target and production | Accepted | 2026-11-26 | — | Should |
| [ADR-013](ADR-013-azure-sql-as-production-system-of-record.md) | Azure SQL stays the system of record in production; Fabric serves analysis | Intake and awareness date, deadline clock, MIR submission, evidence of case decisions, signal and trend analysis; MDR Art. 10(8), 87, GDPR Art. 9, 35 | Production | Accepted | 2026-11-27 | — | Should |
| [ADR-014](ADR-014-sql-ledger-for-tamper-evidence.md) | SQL Ledger, not a hash chain anchored in Azure Confidential Ledger, for tamper evidence in production | Intake and awareness date, case decisions, report approval, send attempts and acknowledgements, deadline evidence; ISO 13485 §4.2.5, §4.1.6, MDR Art. 10(8), 87 | Production | Accepted | 2026-11-27 | — | Should |

"Decided" is the day of the decision. ADR-001 to ADR-010 record only the day of their first implementation, so
their decision date is "not recorded". "—" means not implemented before publication (*open*). Later amendments
are listed in each record.
Must and Should follow the agreed scope of the artifact: ADR-001 to ADR-007 are mandatory; ADR-008, ADR-010, ADR-012,
ADR-013 and ADR-014 deepen it. ADR-009 and ADR-011 are not part of this artifact; their numbers are not reused.

## Decision map

The map groups the decisions by the part of the line of argument they carry; ADR-013 and ADR-014 take the record
and its tamper evidence into production.

```mermaid
flowchart LR
  subgraph proposes["The model proposes"]
    A1["ADR-001<br/>Agents per PMS step"]
    A8["ADR-008<br/>Blinded verifier"]
    A10["ADR-010<br/>Model routing, eval gate"]
  end
  subgraph decides["A deterministic core decides"]
    A2["ADR-002<br/>Deterministic orchestration"]
    A3["ADR-003<br/>Human gates, four-eyes"]
    A7["ADR-007<br/>Deadline clock"]
  end
  subgraph proves["The ledger proves"]
    A4["ADR-004<br/>Ledger"]
    A6["ADR-006<br/>EUDAMED gateway"]
  end
  A5["ADR-005<br/>Fabric analytics extension"]
  A12["ADR-012<br/>One metrics engine in Gold"]
  subgraph production["In production"]
    A13["ADR-013<br/>Azure SQL stays system of record"]
    A14["ADR-014<br/>SQL Ledger for tamper evidence"]
  end
  proposes -->|proposals| decides
  decides -->|decisions and evidence| proves
  proves -->|read-only mirror| A5
  A5 -->|metrics once, in Gold| A12
  A5 -->|record stays in Azure SQL| A13
  A4 -->|carried into production| A14
```

*Source: [adr-decision-map.mmd](../diagrams/adr-decision-map.mmd).*

## How to read the evidence

- **Files, tests and dates.** Each record cites files, tests and measurements in this repository, each with the date
  of the change. The published snapshot is a single commit and the development history of the pilot is private, so
  the records cite no commit hashes or branch names; a cited change description belongs to that private history.
  "As of 2026-11-24" marks the state of the artifact on that day; "pilot deployment of 2026-11-21" marks the backend
  revision that was deployed and measured in evaluation round 2.
- **Numbers carry a label.** *measured*, *estimated*, *observed*, *configured*, `PENDING` or *open*, each with source
  and date. Canonical evaluation values are in [test results](../evaluation/test-results.md); records copy them
  verbatim. Costs are only linked: [cost model](../pilot/installation/cost-model.md).
- **Measured means evaluation round 2.** Measured evaluation values come from evaluation round 2: two repeated runs over
  43 synthetic signals on 2026-11-21 against one deployed backend revision (pilot deployment of 2026-11-21). Later
  changes, among them the protective deadline, the human resolution of AI dissent, serious public health threats (SPHT)
  raised by agents alone as a proposal only, and the inherited evaluation-data flag, are implemented and tested with
  mock agents. Their effect with the deployed models is open; it needs a new evaluation run. As of 2026-11-27, values
  labelled measured with [test results, section 2.16](../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)
  come from observations in the cleanroom follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before any human
  decision. That follow-up observed the protective deadline and the SPHT proposal with deployed models; the human
  resolution of AI dissent and the inherited evaluation-data flag are not measured with deployed models.
- **Two markers.** An `AUTHOR-INPUT` comment marks a rationale or judgement that the repository does not evidence;
  the decision owner supplies the text, which replaces the comment and carries its date.
  `PENDING` marks a value or an effect that waits for a planned deployment or proof;
  a check not planned before publication is labelled *open*, as in the test results. A decided follow-up that is not
  implemented before publication is also labelled *open*.
- **Legal sources** were checked against EUR-Lex or the European Commission website; the retrieval date is given in
  each record. ISO clauses are cited by number with a paraphrase, never as standard text.
- **German source documents** are marked "(German)".

## Scope and disclaimer

Cohors is a prototype, not a medical device and not a validated computerised system (no
installation, operational or performance qualification has been performed). It runs on synthetic case data for a
fictional manufacturer. Nothing here is legal advice; a manufacturer's own quality management system, procedures and
notified body remain decisive.

## Writing a new record

Copy [adr-template.md](adr-template.md), give it the next number and add a row to the index and to the
[phase register](phase-register.md). A record that replaces another one sets the old record to "Superseded by
ADR-NNN" instead of editing its decision.

## Related

- [Phase register](phase-register.md)
- [Documentation overview](../README.md)
- [Post-market surveillance with Cohors](../case-study/README.md)
- [Regulatory context](../case-study/regulatory-context.md)
- [Compliance traceability](../pilot/compliance-traceability.md)
- [System overview](../pilot/architecture/system-overview.md)
- [Test results](../evaluation/test-results.md)
- [Glossary](../glossary.md)
- [Architecture concept of the PMS pilot](../history/architecture-concept-v0.9.md)
- [API contract Eval2 / MDR Art. 87](../pilot/api-contract.md)
