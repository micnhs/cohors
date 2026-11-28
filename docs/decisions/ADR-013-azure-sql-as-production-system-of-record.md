# ADR-013: Azure SQL stays the system of record in production; Fabric serves analysis

> **Phase:** Production · **Status:** Adopted, not implemented · **As of:** 2026-11-28

## What this page answers

- Which variant of the production target architecture goes into production: Azure SQL as the system of record with
  Microsoft Fabric for analysis (variant A), or Fabric only (variant B)?
- Which reasons decided it, and what happens to the switch to Fabric only that ADR-005 planned?
- What does the decision cost, which conditions apply before go-live, and when should it be revisited?

**PMS link.** Process steps: intake and awareness date of a complaint, the deadline clock and the deadline watch, the
submission of manufacturer incident reports (MIR) to EUDAMED, the evidence of case decisions, and the signal and
trend analysis. Serious incidents are reported within the deadlines of MDR Art. 87, which run from the date on which
the manufacturer becomes aware of the incident. For implantable devices, the technical documentation stays available
for at least 15 years after the last device has been placed on the market (Art. 10(8)). Records stay legible and
retrievable, changes to them stay identifiable, and software used in the quality management system is validated for
its intended use (ISO 13485 §4.2.5 and §4.1.6, paraphrased). Health data are a special category of personal data
(GDPR Art. 9). They are processed only as far as necessary (Art. 5(1)(c)) and kept no longer than necessary
(Art. 5(1)(e)), and processing that is likely to result in a high risk needs a data protection impact assessment
(DPIA) (Art. 35). Accountable roles: regulatory affairs (RA) and the person responsible for regulatory
compliance (PRRC) decide on reports, and the PRRC ensures that the PMS and reporting obligations are met (MDR
Art. 15(3)(c) and (d)); quality assurance (QA) owns the records and their validation; the agents only read.
See [Post-market surveillance](../case-study/README.md).

| Field | Value |
|---|---|
| Status | Accepted |
| Phase | Production; status per phase: [phase register](phase-register.md) |
| Decided | 2026-11-27 |
| Implemented | — (not implemented before publication, *open*) |
| Last amended | not amended |
| Priority | Should |
| Decision owner | Project owner |

## Context

The pilot keeps cases, decisions, deadlines and reports in Azure SQL, protects the evidence with ledger tables
([ADR-004](ADR-004-ledger-architecture.md)) and runs the deadline clock there ([ADR-007](ADR-007-deadline-clock.md)).
Fabric and OneLake are an optional, read-only analysis layer with a fallback to Azure SQL
([ADR-005](ADR-005-fabric-onelake-extension.md), option 1). ADR-005 planned a complete switch to Fabric only, its
option 2, as future development. It named three points to decide before the switch: where the record and its tamper
evidence live, where the deadline clock runs, and how deadlines stay on time while the Fabric capacity is throttled
([Planned: Fabric only](ADR-005-fabric-onelake-extension.md#planned-fabric-only)).

The [production architecture concept](../production-architecture/README.md) of 2026-11-27 worked out both options
for production. Variant A keeps Azure SQL Database Hyperscale as the system of record (SoR) and mirrors a
pseudonymised analysis schema into OneLake ([section 6](../production-architecture/target-architecture.md)).
Variant B moves the SoR into SQL database in Fabric
([section 7](../rejected-designs/fabric-only/variant-b-fabric-only.md)). According to Microsoft Learn, ledger tables
cannot be created in SQL database in Fabric; the concept also records that it has no geo-replication, no failover
groups and no geo-restore. Variant B therefore answers the three points of ADR-005 with substitutes: tamper evidence
in four layers with an anchor in Azure Confidential Ledger, a deadline mirror outside Fabric, and an event journal
and a daily base export for the region switch. The comparison rated 16 criteria. A met 14 and B met 4; the others
were partly met. It recommended A for the first go-live and B as the target state once six exit criteria were met
([section 8](../rejected-designs/fabric-only/comparison-and-recommendation.md)).

Variant A was chosen on 2026-11-27, for the reasons in the decision drivers. Variant B is kept separately as a
rejected design, so that the documentation of the production target architecture is
unambiguous. The pilot pauses its Fabric capacity on a schedule (`infra/modules/fabric-schedule.bicep`); that is a
cost measure of the pilot and plays no part in the ratings below.

## Decision drivers

| ID | Driver | Origin |
|---|---|---|
| D1 | Tamper evidence through SQL Ledger, instead of rebuilding the tamper protection outside the database from a hash chain, Azure Confidential Ledger and WORM storage | Decision of 2026-11-27; ISO 13485 §4.2.5; [ADR-004](ADR-004-ledger-architecture.md) |
| D2 | After a failover, intakes that were lost are recorded again with the earliest documented awareness date, under the four-eyes principle, without importing the latest base export and replaying an event journal from its point in time | Decision of 2026-11-27; MDR Art. 87; [ADR-007](ADR-007-deadline-clock.md) |
| D3 | Only pseudonymised tables leave the database; no full replica in OneLake and no event journal with health data in two further storage accounts make the DPIA and the deletion concept more extensive | Decision of 2026-11-27; GDPR Art. 5(1)(c) and (e), Art. 9 and Art. 35 |
| D4 | Costs do not decide: the two variants are very close and differ by an estimated less than 3 %, which is negligible | Decision of 2026-11-27; [section 5.7, totals per variant (archived)](../rejected-designs/fabric-only/extracts.md#sizing-totals-per-variant) |

## Considered options

1. **Variant A: Azure SQL as the system of record, Fabric for analysis.** Option 1 of
   [ADR-005](ADR-005-fabric-onelake-extension.md), built out for production
   ([section 6](../production-architecture/target-architecture.md)) (chosen)
2. **Variant B: Fabric only.** Option 2 of [ADR-005](ADR-005-fabric-onelake-extension.md), with SQL database in
   Fabric as the system of record ([section 7](../rejected-designs/fabric-only/variant-b-fabric-only.md))

| Driver | 1 Variant A | 2 Variant B, Fabric only |
|---|---|---|
| D1 Tamper evidence through SQL Ledger | Strong | Partial |
| D2 Lost intakes recorded again after a failover | Strong | Partial |
| D3 Only pseudonymised tables leave the database | Strong | Partial |
| D4 Costs negligible | Strong | Strong |

Rating scale: **Strong** meets the driver as built. **Partial** meets it only with extra effort or workarounds.
**Weak** does not meet it. **Not permissible** conflicts with a legal obligation and excludes the option.

Notes on the ratings:

- **Both options are rated as designed, not as built.** Neither exists in production. The ratings follow the concept
  and its table T10 ([section 8.1](../rejected-designs/fabric-only/comparison-and-recommendation.md#81-criteria)).
- **Option 1, D1 Strong:** the ledger is a capability of Azure SQL. Microsoft Learn lists it for Azure SQL Database
  without naming a service tier, but makes no statement on ledger for Hyperscale. The acceptance test "ledger on
  Hyperscale" confirms it before go-live. If the test fails, the fallback of
  [section 6.3](../production-architecture/target-architecture.md#63-tamper-evidence) applies, and D1 is then only
  Partial for option 1 as well.
- **Option 2, D1 Partial:** the hash chain per case file and the evidence store in WORM storage exist in both
  options. What B rebuilds outside the database is the part that the ledger covers in A: append-only event tables
  with INSERT permissions only, a trigger against UPDATE and DELETE, an hourly audit export, and an anchor job that
  writes a Merkle root over the changed chain heads to Azure Confidential Ledger
  ([section 7.3](../rejected-designs/fabric-only/variant-b-fabric-only.md#73-answers-to-adr-005-planned-fabric-only)).
  Until the next anchor, at most 5 minutes later, only permissions, trigger and audit protect the records. Whether
  the four layers are equivalent to the ledger is open; QA and an external review would assess it (exit criterion 1).
  [ADR-014](ADR-014-sql-ledger-for-tamper-evidence.md) compares the two mechanisms.
- **D2:** in A, the geo-secondary replica of the failover group takes over. Intake, approval, acknowledgement and
  send attempt call `sp_wait_for_database_copy_sync` after the commit. After a forced failover, runbook 1 reconciles
  the intake records with their sources and records a lost intake again with the earliest documented awareness date,
  under the four-eyes principle
  ([section 6.5](../production-architecture/target-architecture.md#65-disaster-recovery-region-outage-and-deadlines)).
  In B, the secondary region imports the latest base export and replays the event journal from its point in time.
  Whether the RPO stays at 5 minutes or less under load is open, and at 2.5 TB the RTO of 4 hours is questionable
  (exit criterion 2,
  [section 7.5](../rejected-designs/fabric-only/variant-b-fabric-only.md#75-disaster-recovery-region-outage-and-archive)).
- **D3:** in A, the case worker writes a pseudonymised copy of the fields relevant for analysis into separate tables,
  and only these are mirrored. The case file, the ledger tables and the mapping of the pseudonyms stay in the SoR
  ([section 6.6](../production-architecture/target-architecture.md#66-scaling-and-operations)). In B, the
  replication to OneLake covers the whole SoR. The full replica stays in the workspace "SoR" with restricted access,
  and whether tables can be excluded is open. The event journal holds health data in two ZRS accounts, one in each
  region; the daily base export also keeps three exports of the database in the secondary region
  ([section 7.5](../rejected-designs/fabric-only/variant-b-fabric-only.md#75-disaster-recovery-region-outage-and-archive)).
  The decision names the replica and the event journal; the base export is a third store of this kind.
- **D3, scope:** "only pseudonymised tables" refers to the analysis path. Two stores outside the database exist in
  both options and do not separate them: the evidence store in WORM storage with the submitted reports, and the
  deadline export, which contains no health data. The geo-secondary replica of A is a replica of the same database,
  managed by Azure SQL.
- **Option 2, D3 Partial, not Weak:** B can protect the additional stores with restricted access, Private Endpoints,
  a customer-managed key and the deletion of journal blocks after 35 days, but only with extra effort; the DPIA and
  the deletion concept become more extensive. This matches table T10 of the concept (D6 least privilege, partly met).
- **D4:** at pay-as-you-go prices A is about 2.6 % cheaper than B; with a one-year reservation of the Fabric capacity
  B is about 2.3 % cheaper ([section 5.7, totals per variant](../rejected-designs/fabric-only/extracts.md#sizing-totals-per-variant), calculated from
  the monthly totals). The direction depends on the price model. The comparison is also not like for like: A
  includes a geo-secondary replica with 8 vCores, while B has no SQL compute in the secondary region
  ([section 8.1](../rejected-designs/fabric-only/comparison-and-recommendation.md#81-criteria)).

## Decision

Variant A goes into production. Azure SQL Database Hyperscale stays the system of record; Microsoft Fabric and
OneLake serve analysis and the docking of PLM, ERP and satellite systems. Nothing of it is implemented yet (*open*);
the pilot keeps its state as described in [ADR-004](ADR-004-ledger-architecture.md),
[ADR-005](ADR-005-fabric-onelake-extension.md) and [ADR-007](ADR-007-deadline-clock.md).

1. **System of record.** Azure SQL Database Hyperscale holds the case file, the deadline clock, the outbox, the audit
   and the alarm log, with a failover group to a secondary region. Only the core services write: portal and API,
   case worker, deadline watch, relay and gateway. No agent writes
   ([section 6.1](../production-architecture/target-architecture.md#61-scope-and-principles)).
2. **Tamper evidence with SQL Ledger.** The ledger of [ADR-004](ADR-004-ledger-architecture.md) stays the mechanism
   of tamper evidence in production: ledger tables with automatic digests in storage with a locked immutability
   policy, the hash chain per case file and the evidence store in WORM storage
   ([section 6.3](../production-architecture/target-architecture.md#63-tamper-evidence)). Why SQL Ledger and not
   the substitute with Azure Confidential Ledger: [ADR-014](ADR-014-sql-ledger-for-tamper-evidence.md).
3. **Fabric is read-only.** Only the pseudonymised analysis schema is mirrored into OneLake, and nothing writes back
   from Fabric to the SoR. Deadlines and case processing do not depend on Fabric; throttling of the Fabric capacity
   affects only analysis and serving.
4. **Conditions before go-live.** The acceptance test "ledger on Hyperscale" (automatic digests and
   `sp_verify_database_ledger_from_digest_storage`), the acceptance test of `sp_wait_for_database_copy_sync` for
   intake, approval, acknowledgement and send attempt, and the region pair (A3), which the architecture board decides
   ([section 6.9](../production-architecture/target-architecture.md#69-conditions-before-go-live-and-review)).
5. **One production target architecture.** The documentation of the production target architecture describes variant A only.
   Variant B is kept separately as a [rejected design](../rejected-designs/fabric-only/README.md) and is no longer
   maintained.
6. **ADR-005.** The planned switch to Fabric only, option 2 of [ADR-005](ADR-005-fabric-onelake-extension.md), is
   rejected. ADR-005 stays in force for the pilot.

Why: option 1 is Strong on D1 to D3, option 2 only Partial, and D4 does not separate them. Option 2 would rebuild
the tamper evidence and the recovery after a region outage from building blocks that Cohors builds and validates
itself, and their proofs are outstanding (exit criteria 1 and 2 of the concept). It would also keep health data in
further stores. Option 1 keeps the record, its tamper evidence and its recovery in the database service, subject to
the acceptance tests, and uses Fabric where the concept needs it: analysis and the docking of PLM, ERP and satellite
systems. Its price is a second data platform with mirroring between the two; the single-platform target state of
ADR-005 is given up.

```mermaid
flowchart LR
  subgraph PROD["Decided: variant A, Azure SQL as system of record"]
    CORE["Core services<br/>the only writers"]
    SOR[("Azure SQL Database Hyperscale<br/>SQL Ledger and hash chain")]
    GEO[("Geo-secondary replica<br/>failover group")]
    DIG[("Ledger digests<br/>immutable storage")]
    FAB["Fabric and OneLake<br/>analysis only"]
  end
  subgraph REJ["Rejected: variant B, Fabric only"]
    FSQL[("SQL database in Fabric<br/>no ledger tables,<br/>no geo-replication")]
    ACL["Azure Confidential Ledger<br/>anchor of the hash chain"]
    REP[("Full replica<br/>in OneLake")]
    JRN[("Event journal and base export<br/>with health data")]
  end
  CORE --> SOR
  SOR -->|"D1: automatic digests"| DIG
  SOR -->|"D2: failover group"| GEO
  SOR -->|"D3: pseudonymised<br/>analysis schema only"| FAB
  FAB -.-x|"no write-back"| SOR
  FSQL -->|"D1: rebuilt outside<br/>the database"| ACL
  FSQL -->|"D2: journal and export<br/>for the region switch"| JRN
  FSQL -->|"D3: whole database"| REP
```

*Source: [adr-production-sor.mmd](../diagrams/adr-production-sor.mmd).*

## Consequences

**Positive**

- The SQL engine protects the records: a ledger table cannot be turned back into a normal table, and the history of
  ledger tables cannot be deleted or truncated ([ADR-014](ADR-014-sql-ledger-for-tamper-evidence.md)).
- After a region outage, the geo-secondary replica takes over. An intake lost in a forced failover is recorded again
  with the earliest documented awareness date, without importing an export or replaying a journal.
- Health data stay in the database service. Only the pseudonymised analysis schema is mirrored, so the DPIA and the
  deletion concept cover no full replica in OneLake, no event journal and no base export.
- Throttling of the Fabric capacity never reaches the record, the deadlines or case processing.
- Hyperscale holds up to 128 TB. After 15 years, the SoR holds 2,517.7 GB including growth, about 2 % (estimated,
  [section 5.5](../production-architecture/sizing-and-costs.md#55-storage-and-retention)).
- Fewer own building blocks to validate (ISO 13485 §4.1.6): no anchor job, check job, audit export, deadline mirror,
  event journal or base export as in B.
- The documentation of the production target architecture describes variant A only.

**Negative**

- Two data platforms with mirroring between them stay in operation, and the single-platform target state of
  ADR-005 is given up (table T10 of the concept: D7 and "Target state and platform strategy", both partly met for
  A).
- Go-live depends on two acceptance tests and the region pair. Microsoft Learn has no statement on ledger for
  Hyperscale. If the ledger test fails, the fallback of section 6.3 applies, D1 is only Partial for A as well, and
  this record is revisited.
- Ledger tables and a ledger database cannot be converted back, and the history of ledger tables cannot be deleted.
  Personal data that end up in a ledger table cannot be erased. Free texts with personal data are therefore kept
  outside the ledger tables, which hold only their hashes (section 6.3, assumption of the concept).
- On a forced failover, the latest transactions that have not yet been replicated can be lost (Microsoft Learn).
  Lost intakes are recorded again by hand, under the four-eyes principle (runbook 1).
- The exit criteria for B and the migration path from A to B are no longer maintained. If a revisit trigger fires,
  they have to be checked again.
- With a one-year reservation of the Fabric capacity, A costs about 2.3 % more than B
  ([section 5.7, totals per variant](../rejected-designs/fabric-only/extracts.md#sizing-totals-per-variant)).
- Nothing of the decision is implemented; the pilot keeps its state (*open*).

## Evidence

| What it shows | Kind | Where | Date |
|---|---|---|---|
| Variant A: SoR on Azure SQL Database Hyperscale, tamper evidence, network, disaster recovery with runbook 1, analysis schema, scaling and risks | Design document | [Production architecture concept, section 6](../production-architecture/target-architecture.md) | 2026-11-27 |
| Variant B: SoR in SQL database in Fabric, the answers to the three points of ADR-005, event journal, base export, exit criteria | Design document | [Rejected design variant Fabric only, section 7](../rejected-designs/fabric-only/variant-b-fabric-only.md) | 2026-11-27 |
| Comparison against 16 criteria (A 14 met, B 4 met), recommendation, go-live conditions and review triggers | Design document | [Rejected design variant Fabric only, section 8](../rejected-designs/fabric-only/comparison-and-recommendation.md) | 2026-11-27 |
| Monthly list prices of both variants; the percentages in this record are calculated from the monthly totals | Design document | [Rejected design variant Fabric only, extracts from section 5.7](../rejected-designs/fabric-only/extracts.md#sizing-totals-per-variant) | 2026-11-27 |
| Storage of the SoR after 15 years (estimated) and the size limits of both variants | Design document | [Production architecture concept, section 5.5](../production-architecture/sizing-and-costs.md#55-storage-and-retention); limits of variant B: [extracts from section 5.5](../rejected-designs/fabric-only/extracts.md#sizing-limits-of-the-sor) | 2026-11-27 |
| Decision for variant A with four reasons, archiving of variant B and the two revisit triggers | Decision owner's statement | Decision of 2026-11-27 | 2026-11-27 |
| Scheduled pause of the Fabric capacity, a cost measure | Infrastructure code | `infra/modules/fabric-schedule.bicep` | 2026-11-23 to 2026-11-24 |

## Revisit when

- Microsoft Learn lists ledger tables as supported in SQL database in Fabric (decided on 2026-11-27).
- The failover capabilities of SQL database in Fabric improve for this scenario, for example through geo-replication
  or failover groups (decided on 2026-11-27).
- The acceptance test "ledger on Hyperscale" fails. The fallback of section 6.3 then applies, and D1 is only Partial
  for A as well.
- The acceptance test of `sp_wait_for_database_copy_sync` fails for intake, approval, acknowledgement or send
  attempt.
- At the latest at the review of the architecture board every six months (assumption of the concept).

A revisit of variant B also checks the other features that the concept tracked for B: Workspace Private Link for
SQL database, the recovery of deleted databases, Workspace Monitoring and a Defender plan for SQL database in Fabric.

## Sources

- Regulation (EU) 2017/745 on medical devices (MDR), consolidated version of 10 January 2025, Art. 10(8),
  Art. 15(3) and Art. 87.
  <https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110>. Retrieved 2026-11-26.
- Regulation (EU) 2016/679 (GDPR), Art. 5(1)(c) and (e), Art. 9 and Art. 35.
  <https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32016R0679>. Retrieved 2026-11-24.
- ISO 13485:2016, clauses 4.1.6 and 4.2.5, cited by number with own paraphrase.
- Limitations for SQL database - Microsoft Fabric, Microsoft Learn, page dated 2026-08-24.
  <https://learn.microsoft.com/en-us/fabric/database/sql/limitations>. Retrieved 2026-11-28.
- Compare SQL Database Engine Features - Azure SQL Database & Azure SQL Managed Instance, Microsoft Learn, page dated
  2026-10-30. <https://learn.microsoft.com/en-us/azure/azure-sql/database/features-comparison>.
  Retrieved 2026-11-28.
- Ledger considerations and limitations, Microsoft Learn, page dated 2026-02-25.
  <https://learn.microsoft.com/en-us/sql/relational-databases/security/ledger/ledger-limits>. Retrieved 2026-11-28.
- Digest management, Microsoft Learn, page dated 2025-07-09.
  <https://learn.microsoft.com/en-us/sql/relational-databases/security/ledger/ledger-digest-management>.
  Retrieved 2026-11-28.

## Related

- [Decision index](README.md)
- [ADR-004: Ledger](ADR-004-ledger-architecture.md),
  [ADR-005: Fabric and OneLake extension](ADR-005-fabric-onelake-extension.md) (partly superseded by this record),
  [ADR-007: Deadline clock](ADR-007-deadline-clock.md),
  [ADR-014: SQL Ledger for tamper evidence](ADR-014-sql-ledger-for-tamper-evidence.md)
- [Production architecture concept](../production-architecture/README.md),
  [Post-market surveillance](../case-study/README.md)
