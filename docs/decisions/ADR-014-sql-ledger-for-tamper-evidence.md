# ADR-014: SQL Ledger, not a hash chain anchored in Azure Confidential Ledger, for tamper evidence in production

> **Phase:** Production · **Status:** Adopted, not implemented · **As of:** 2026-11-28

## What this page answers

- Which mechanism makes the records of the production system of record tamper-evident: SQL Ledger in Azure SQL, or
  a hash chain with an external anchor in Azure Confidential Ledger and WORM storage?
- What does each mechanism protect against, where is each ahead, and what follows for PMS?
- When does production use Azure Confidential Ledger, which follow-ups apply, and when should the decision be
  revisited?

**PMS link.** Process steps: intake and awareness date of a complaint, case decisions, the approval of a report, each
send attempt to EUDAMED and its acknowledgement, and the evidence that deadlines were met. Serious incidents are
reported within the deadlines of MDR Art. 87, which run from the date on which the manufacturer becomes aware of the
incident, so a later change of the awareness date or of a step must not go unnoticed. Quality records stay legible
and retrievable, are protected against unauthorised change and keep every change identifiable (ISO 13485 §4.2.5,
paraphrased). Software used in the quality management system is validated before its first use and, as appropriate,
after changes, with an effort proportionate to the risk of its use (ISO 13485 §4.1.6, paraphrased). PMS documentation
is part of the technical documentation (MDR Annex III), which is kept for at least 15 years for implantable devices
(Art. 10(8)); personal data are kept no longer than necessary (GDPR Art. 5(1)(e)). Accountable roles: quality
assurance (QA) owns record control and the validation; regulatory affairs (RA) and the person responsible for
regulatory compliance (PRRC) rely on the deadline evidence; the security organisation decides on exceptions to "no
public access". See [Compliance traceability](../pilot/compliance-traceability.md).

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

[ADR-004](ADR-004-ledger-architecture.md) decided how the pilot keeps its evidence: ledger tables in Azure SQL, an
application hash chain per case and automatic digests in immutable storage. It placed Azure Confidential Ledger,
its option 2, where that service is strong: as an anchor for digests, planned for go-live.

The [production architecture concept](../production-architecture/README.md) of 2026-11-27 designed the tamper
evidence of the production system of record (SoR) twice. Variant A protects the records in three layers: ledger
tables with automatic digests, the hash chain per case file with signed chain heads, and an evidence store in WORM
storage. It does not use Azure Confidential Ledger, because the concept records that the service offers no Private
Link ([section 6.3](../production-architecture/target-architecture.md#63-tamper-evidence)). According to Microsoft
Learn, ledger tables cannot be created in SQL database in Fabric. Variant B therefore replaces the ledger with four
layers, among them an external anchor in Azure Confidential Ledger
([section 7.3](../rejected-designs/fabric-only/variant-b-fabric-only.md#73-answers-to-adr-005-planned-fabric-only)).
[ADR-013](ADR-013-azure-sql-as-production-system-of-record.md) chose variant A, with SQL Ledger as its first reason.

This record decides the mechanism of tamper evidence for the production SoR and when Azure Confidential Ledger is
used. It does not repeat the options of ADR-004, which compared stores for the evidence of the pilot; it compares the
two mechanisms that the concept worked out for production.

In summary, the two mechanisms compare as follows. In variant B there is no ledger in the database: according
to Learn, ledger and ledger history tables still cannot be created in SQL database in Fabric. The concept therefore
uses a substitute of four layers with an external anchor in Azure Confidential Ledger. The main difference: in A,
the database engine protects every row, also against administrators; in B, a manipulation is noticed only through
the hash chain of the application. B is ahead for evidence towards third parties, for restore and migration, and for
deletion. The subsections under "Considered options" render this comparison. Each statement is checked against the
concept or Microsoft Learn; where Learn qualifies a statement, the qualification is added.

## Decision drivers

| ID | Driver | Origin |
|---|---|---|
| D1 | SQL Ledger is a capability of the SQL service; the solution with Azure Confidential Ledger would have to be rebuilt outside it from a hash chain, Azure Confidential Ledger and WORM storage | Decision of 2026-11-27; ISO 13485 §4.1.6 |
| D2 | With SQL Ledger, the SQL engine protects the database at row level against manipulation, also by administrators; with the Azure Confidential Ledger solution, a manipulation would only be detected | Decision of 2026-11-27; ISO 13485 §4.2.5; [ADR-004](ADR-004-ledger-architecture.md) D1 |
| D3 | Azure Confidential Ledger allows an external verification of the ledger; this function is not mandatory and therefore not decisive | Decision of 2026-11-27; [ADR-004](ADR-004-ledger-architecture.md) D5 |
| D4 | In an audit, an integrated ledger function is easier to accept, and the operating effort of SQL Ledger is much smaller | Decision of 2026-11-27; ISO 13485 §4.1.6 |

## Considered options

1. **SQL Ledger in Azure SQL.** Ledger tables with automatic digests in immutable storage, together with the hash
   chain per case file and the evidence store, as designed for variant A
   ([section 6.3](../production-architecture/target-architecture.md#63-tamper-evidence)) (chosen)
2. **Hash chain with an external anchor in Azure Confidential Ledger.** Permissions, a trigger and audit in the
   database, the hash chain per case file, an anchor in Azure Confidential Ledger and the evidence store in WORM
   storage, as designed for variant B
   ([section 7.3](../rejected-designs/fabric-only/variant-b-fabric-only.md#73-answers-to-adr-005-planned-fabric-only))

| Driver | 1 SQL Ledger | 2 Hash chain with Azure Confidential Ledger |
|---|---|---|
| D1 Capability of the SQL service | Strong | Partial |
| D2 Engine protection at row level, also against administrators | Strong | Weak |
| D3 External verification, not decisive | Partial | Strong |
| D4 Audit acceptance and operating effort | Strong | Partial |

Rating scale: **Strong** meets the driver as built. **Partial** meets it only with extra effort or workarounds.
**Weak** does not meet it. **Not permissible** conflicts with a legal obligation and excludes the option.

Notes on the ratings:

- **Both options are rated as designed, not as built.** Neither exists in production. The pilot runs ledger tables
  and the hash chain ([ADR-004](ADR-004-ledger-architecture.md)); locking the immutability policy of its digest
  storage is planned for go-live.
- **Option 1 on Hyperscale:** Microsoft Learn lists the ledger for Azure SQL Database without naming a service tier,
  but makes no statement on ledger for Hyperscale. The acceptance test "ledger on Hyperscale" confirms it before
  go-live. If the test fails, the fallback of
  [section 6.3](../production-architecture/target-architecture.md#63-tamper-evidence) applies: the hash chain carries
  the evidence alone, and this record is revisited.
- **Option 2, D1 Partial:** the hash chain per case file and the evidence store in WORM storage exist in both
  options. What option 2 builds itself is the substitute for the ledger: event tables with INSERT permissions only, a
  trigger against UPDATE and DELETE, an hourly audit export, a check job, and an anchor job that writes a Merkle root
  over the changed chain heads to Azure Confidential Ledger.
- **Option 1, D2 Strong, qualified by Learn:** according to Learn, a ledger table cannot be reverted to a table that
  is not a ledger table, older data in append-only ledger tables and in the history of updatable ledger tables cannot
  be deleted, and TRUNCATE TABLE is not supported. Privileged users such as database administrators cannot change
  append-only ledger tables through DML. Learn also states the limit: an attacker or system administrator who
  controls the machine can bypass all system checks and change the data directly. The ledger cannot prevent this,
  but guarantees that the change is detected when the ledger is verified, provided the digests are protected. The
  protection by the engine therefore covers every change made through the database; below the engine, option 1 also
  only detects.
- **Option 2, D2 Weak:** the INSERT permissions and the trigger stop the application roles, not administrators
  (see "Four points that make the difference", point 1). Against administrators, option 2 only detects, through the
  hash chain and the anchor. The driver asks for protection, so option 2 does not meet it.
- **D3:** option 2 returns a receipt for every anchor, a cryptographic Merkle proof that the entry was committed
  (Learn). An authority or a notified body can check it without access to the database. Option 1 is verified against
  the digests, which needs access to the database, or the digests go to Azure Confidential Ledger
  (Decision, item 2). External verification is rated as not mandatory, so D3 does not decide.
- **D4:** option 1 relies on a documented function of the database. Option 2 has to explain its own construction and
  pass an external review (exit criterion 1 of the concept), and it adds jobs, triggers and checks that are
  validated and operated as software of the quality management system (ISO 13485 §4.1.6).

### How option 2 protects the records

The concept designed option 2 for variant B in four layers
([section 7.3](../rejected-designs/fabric-only/variant-b-fabric-only.md#73-answers-to-adr-005-planned-fabric-only)):

| Layer | Mechanism | Check |
|---|---|---|
| Database | Event tables: the application roles have INSERT permissions only, and a trigger rejects UPDATE and DELETE. Temporal tables hold the current state. The audit is immutable but is deleted together with the item, so a job exports it hourly to WORM storage and Log Analytics | Daily check job over permissions, trigger and audit configuration; alert on every change |
| Application | Hash chain per case file as in option 1; the chain heads are signed and kept in an append-only table and in WORM storage | Daily reconciliation of the chain heads with WORM storage; check of the signatures |
| External anchor | A Merkle root over the changed chain heads, chained to the previous root, in Azure Confidential Ledger. The transaction ID and the receipt go to WORM storage and to the SoR | Daily three-way reconciliation SoR–WORM–Azure Confidential Ledger; check of the receipts |
| Evidence store | as in option 1 | as in option 1 |

- **Cadence.** The anchor job writes every 5 minutes and on every approval and every send attempt. Until the next
  anchor, only permissions, trigger and audit protect the records.
- **Trust anchor.** According to Learn, one ledger in Azure Confidential Ledger spans three or more instances, each
  in a dedicated, fully attested trusted execution environment (TEE), and the service replicates the data to the
  paired region; this replication cannot be modified or disabled. Learn names AMD SEV-SNP as the TEE of the ledger
  nodes.
- **Network.** The concept records that the service offers no Private Link; only hash values are transferred
  ([section 7.4](../rejected-designs/fabric-only/variant-b-fabric-only.md#74-network)). This is the only exception to
  "no public access", and the approval by the security organisation is open. The Learn pages on Azure Confidential
  Ledger and on Private Link checked on 2026-11-28 name no Private Link for the service.
- **Migration.** When switching from variant A, the first link of the chain is the last verified ledger digest of A.
- **Acceptance.** Whether the four layers are equivalent to the ledger of ADR-004 is assessed by QA and an external
  review; this is exit criterion 1 of the concept
  ([section 7.7](../rejected-designs/fabric-only/variant-b-fabric-only.md#77-risks-and-exit-criteria)).

### Comparison of the two options

| Criterion | 1 SQL Ledger in Azure SQL | 2 Substitute with Azure Confidential Ledger | Ahead |
|---|---|---|---|
| Protection in the database | Rules of the engine: ledger tables cannot be reverted, older data cannot be deleted, TRUNCATE TABLE is not supported | Permissions and trigger, which administrators can bypass | 1 |
| Current state | Updatable ledger tables | Temporal tables without tamper evidence | 1 |
| Detection | The verification recomputes the SHA-256 hashes of all rows | Only through the hash chain | 1 |
| Window until the anchor | A digest every 30 seconds if transactions occurred | Up to 5 minutes; immediately on approval and send attempt | 1 |
| Network | Fully private; the concept does not use Azure Confidential Ledger, because it offers no Private Link | Public endpoint; approval open | 1 |
| Own building blocks | Platform function plus hash chain | Anchor job, check job and audit export as separate Container Apps Jobs, plus triggers and the check of the ledger's service certificate | 1 |
| Trust anchor | WORM storage with a locked immutability policy | Azure Confidential Ledger plus WORM storage. For Azure Confidential Ledger, Learn names the stronger integrity guarantee against privileged administrators | 2 |
| Evidence for third parties | Verification of the database against the digests | Receipt as a cryptographic Merkle proof that the entry was committed | 2 |
| Outage of the anchor | Behaviour of the ledger is open | The anchor job catches up; Sev 2 after 15 minutes | 2 |
| Failover and restore | After a forced failover, the latest transactions and digests can be missing; a restore creates a new ledger incarnation | The chain continues across the rebuild | 2 |
| Deletion after the retention period | The ledger history cannot be deleted; a ledger database cannot be converted back | Chain and anchor contain only hash values; deletion is possible through a controlled path | 2 |
| Open proof | Ledger on Hyperscale, to be confirmed in the acceptance test | Equivalence through QA and an external review | 1, if the test passes |

Qualifications from Microsoft Learn and the concept:

- **Failover and restore.** Learn states that after a geographic failover, the latest data that have not yet been
  replicated are lost, and that the ledger issues automatic digests only for data already replicated to the
  geo-secondary, so that no digest refers to data that can be lost. Learn does not say that digests go missing.
  After a restore, Learn keeps the digests of every incarnation and lets the verification use all of them.
- **Outage of the anchor, option 1.** How the ledger behaves while the digest storage is unreachable is an open point
  of the concept (O61). Learn recommends alerts on failed digest uploads (Decision, item 4).
- **Network.** "No Private Link" is the statement of the concept; see "How option 2 protects the records".
- **Trust anchor.** Learn makes the statement on the stronger integrity guarantee on its page on digest management,
  where Azure Confidential Ledger is a storage location for the digests of the ledger. Option 1 can use it there too
  (Decision, item 2).

### Four points that make the difference

1. **Administrators.** According to Learn, the workspace roles Admin, Member and Contributor have full administrative
   access and full data access to SQL database in Fabric, and TRUNCATE TABLE cannot activate a trigger, because it
   does not log individual row deletions. The protection of option 2 in the database therefore stops the application
   roles, but not administrators; against them, only chain and anchor help. So far, the concept provides PIM with
   approval only for delete permissions. In option 1, the ledger rules are part of the engine and do not depend on
   permissions; Learn's limit for an attacker who controls the machine applies (notes on the ratings, D2).
2. **The chain must be recomputed.** In option 2, the hash chain is the only place where a changed event row can be
   noticed. The concept describes a daily reconciliation of the chain heads with WORM storage and a check of the
   signatures, but not that the chain is recomputed from the event rows. Without this step, a changed row stays
   undetected as long as the stored chain head is unchanged. The same applies to the fallback of option 1.
3. **Current state.** In option 2, the processing state of a case file has no tamper evidence. The deadline mirror
   partly compensates for this. It holds case ID, report type, awareness date, thresholds and their due times,
   version, alarm status and fulfilment, and the backstop reconciles it with the SoR every 5 minutes and raises Sev 1
   on a deviation. A direct change of the awareness date in the SoR would thus be noticed within minutes, if the
   reconciliation compares this field. That would be faster than the daily verification of option 1. It does not
   apply to fields outside the mirror.
4. **One receipt per report.** Option 2 sets an anchor on every approval and every send attempt and stores the
   transaction ID and the receipt in WORM storage and in the SoR. Each report thus has its own receipt that can be
   checked independently. It can be shown to an authority or a notified body without giving them access to the
   database.

### Consequences for PMS

- **Deadline evidence.** Awareness date, report type, approval, send attempt and acknowledgement are events in the
  hash chain in both options. In option 1, every later change is noticed at the next verification, also when an
  administrator makes it, as long as the digests are stored protected. In option 2, a workspace administrator
  remains the gap until the check recomputes the chain.
- **Audit.** Option 1 points to a documented function of the database once the acceptance test passes. Option 2 has
  to explain its own construction and pass an external review, but provides a receipt for every report.
- **Data protection.** In option 1, a mistake in the data model is permanent: personal data that end up in a ledger
  table cannot be deleted. In option 2, such a mistake can be corrected.
- **Validation.** Software of the quality management system is validated before its first use and after changes,
  with an effort proportionate to the risk (ISO 13485 §4.1.6). Option 2 brings considerably more own building blocks
  to validate.

### Recommendation of the comparison

The comparison rates option 1 as the stronger solution, provided the acceptance test confirms the ledger on
Hyperscale, and recommends follow-ups. This record takes them up where they apply:

| Recommendation | Applies to | Taken up in |
|---|---|---|
| A check job confirms that no privileged user has moved the digest storage location to unprotected storage | Option 1 | Decision, item 4 |
| A rotating verification plan: the verification recomputes all hashes, is resource-intensive for large databases and can be restricted to individual tables or subsets; the SoR reaches 2,517.7 GB after 15 years | Option 1 | Decision, item 4 |
| The daily check recomputes the chain from the event rows, outside peak load, because access to SQL database in Fabric counts as interactive | Option 2 and the fallback of option 1 | Decision, item 5 |
| Every chain link contains a hash of the current state | Option 2 and the fallback of option 1 | Decision, item 5 |
| The roles Admin, Member and Contributor on the workspace "SoR" are granted only through PIM with approval, and the audit raises alerts on disabled triggers, ALTER and TRUNCATE | Option 2 and the fallback of option 1 | Audit alerts: Decision, item 5. PIM on the workspace: variant B only, item 6 |
| The anchor job is idempotent. With the preview option that responds only after the commit, a retry after a dropped connection can create a duplicate entry; in the default flow, the ledger returns the transaction ID at once, and its status is polled until it is Committed | Every anchor in Azure Confidential Ledger | Decision, item 5 |
| Alternative for option 2: anchor the Merkle roots in a small Azure SQL Database with an append-only ledger table instead of Azure Confidential Ledger. It stays private, needs no security exception and fits the rule of variant B to run services outside Fabric where Fabric has no GA counterpart; the TEE receipts are lost | Option 2 | Variant B only, item 6 |
| Strengthen option 1: if the security organisation approves the endpoint of Azure Confidential Ledger anyway, option 1 writes its digests there. The storage location can be changed during the lifecycle, for example from immutable storage to Azure Confidential Ledger | Option 1 | Decision, item 2 |

## Decision

SQL Ledger is the mechanism of tamper evidence for the production SoR. Nothing of it is implemented yet (*open*); the
pilot keeps its state as described in [ADR-004](ADR-004-ledger-architecture.md).

1. **SQL Ledger with hash chain and evidence store.** Events (intake, decision, approval, send attempt,
   acknowledgement, alarm log) go into append-only ledger tables, the current state into updatable ledger tables.
   Automatic digests go to storage with a locked immutability policy. The hash chain per case file with signed chain
   heads and the evidence store in WORM storage stay as designed
   ([section 6.3](../production-architecture/target-architecture.md#63-tamper-evidence)).
2. **Azure Confidential Ledger only after approval.** Production uses Azure Confidential Ledger only if the security
   organisation approves access to its public endpoint. Then the digests of the ledger go there. According to Learn,
   the storage location of the digests can be changed during the lifecycle of the ledger tables, for example from
   immutable storage to Azure Confidential Ledger. This replaces the unconditional anchoring at go-live that
   [ADR-004](ADR-004-ledger-architecture.md) planned.
3. **Condition before go-live.** The acceptance test "ledger on Hyperscale" (automatic digests and
   `sp_verify_database_ledger_from_digest_storage`). If it fails, the fallback of section 6.3 applies, and this record
   is revisited.
4. **Follow-ups for option 1 (*open*).**
   - A check job confirms that no privileged user has moved the digest storage to a location without a configured
     and locked immutability policy: it inspects `digest_locations`, as Learn recommends. Alerts fire on failed
     digest uploads and when the number of successful uploads drops to zero, because Learn does not count explicitly
     disabled uploads as failures.
   - A rotating verification plan replaces the daily full verification of the concept. According to Learn, the
     verification recomputes the hashes of all rows, is resource-intensive for databases with large amounts of data,
     can be restricted to individual ledger tables or a subset, and runs best in a maintenance window or off-peak.
     After 15 years, the SoR holds 2,517.7 GB (estimated,
     [section 5.5](../production-architecture/sizing-and-costs.md#55-storage-and-retention)). The verification
     after every failover and every restore stays.
5. **Follow-ups for the fallback of option 1 (*open*).** If the hash chain carries the evidence alone:
   - The daily check recomputes the chain from the event rows, outside peak load.
   - Every chain link contains a hash of the current state of the case file.
   - The audit raises alerts on disabled triggers, ALTER and TRUNCATE.
   - If the fallback anchors in Azure Confidential Ledger (item 2), the anchor job is idempotent and uses the default
     flow: the ledger returns the transaction ID at once, and the job polls its status until it is Committed. The
     preview option that responds only after the commit is not used.
6. **What applies to option 2 only** stays with variant B: PIM with approval for the roles Admin, Member and
   Contributor on the workspace "SoR", and the anchor in a small Azure SQL Database with an append-only ledger table
   as an alternative to Azure Confidential Ledger
   ([section 7.3](../rejected-designs/fabric-only/variant-b-fabric-only.md#73-answers-to-adr-005-planned-fabric-only)).

Why: option 1 is Strong on D1, D2 and D4; option 2 is Partial on D1 and D4 and Weak on D2. D3 favours option 2, but
external verification is rated as not mandatory, so it does not decide. Option 1 keeps the
protection in the database engine, where it does not depend on permissions, and relies on a documented function
that is easier to accept in an audit and leaves fewer own building blocks to validate and operate. Its price: personal
data in a ledger table cannot be deleted, there is no receipt per report unless the digests go to Azure Confidential
Ledger, and go-live depends on the acceptance test on Hyperscale.

```mermaid
flowchart LR
  subgraph PROD["Decided: SQL Ledger in Azure SQL"]
    CORE["Core services<br/>the only writers"]
    LT[("Ledger tables and<br/>hash chain per case file")]
    DIG[("Ledger digests<br/>immutable storage,<br/>locked policy")]
    VER["Verification<br/>recomputes the row hashes"]
    ACL1["Azure Confidential Ledger<br/>as digest location"]
  end
  subgraph REJ["Rejected: hash chain with an external anchor"]
    EVT[("Event tables<br/>INSERT only, trigger,<br/>temporal tables")]
    HEAD["Signed chain heads<br/>append-only table and WORM"]
    ANC["Anchor job<br/>Merkle root every 5 min,<br/>on approval and send attempt"]
    ACL2["Azure Confidential Ledger<br/>public endpoint, receipts"]
    ADM["Workspace roles<br/>Admin, Member, Contributor"]
  end
  CORE --> LT
  LT -->|"digest every 30 s<br/>if transactions occurred"| DIG
  DIG --> VER
  LT -.->|"only if Security<br/>approves the endpoint"| ACL1
  EVT --> HEAD
  HEAD --> ANC
  ANC --> ACL2
  ADM -.->|"bypass permissions<br/>and trigger"| EVT
```

*Source: [adr-tamper-evidence.mmd](../diagrams/adr-tamper-evidence.mmd).*

## Consequences

**Positive**

- The SQL engine protects the records against every change made through the database: ledger tables cannot be
  reverted, their history cannot be deleted, and TRUNCATE TABLE is not supported (Learn).
- The verification recomputes the hashes of all rows, so a change below the engine is detected as well, as long as
  the digests are protected.
- In an audit, option 1 points to a documented function of the database instead of an own construction that needs an
  external review.
- Fewer own building blocks to validate and operate (ISO 13485 §4.1.6): no anchor job, no audit export and no
  triggers as in option 2.
- No exception to "no public access" is needed unless the security organisation approves Azure Confidential Ledger.

**Negative**

- Personal data that end up in a ledger table cannot be deleted, and a ledger database cannot be converted back.
  Free texts with personal data are therefore kept outside the ledger tables, which hold only their hashes
  (section 6.3, assumption of the concept).
- No receipt per report for third parties, unless the digests go to Azure Confidential Ledger (item 2). External
  verification needs access to the database and the digests.
- Go-live depends on the acceptance test "ledger on Hyperscale"; Microsoft Learn has no statement on ledger for
  Hyperscale.
- A privileged user can move the digest storage location, and disabled digest uploads do not count as failures; the
  check job of item 4 covers this.
- The verification is resource-intensive at the size of the SoR and needs a rotating plan.
- How the ledger behaves while the digest storage is unreachable is still open (O61).
- Nothing of the decision is implemented; the pilot keeps its state (*open*).

## Evidence

| What it shows | Kind | Where | Date |
|---|---|---|---|
| Option 1: three layers of tamper evidence, signing key, failover and restore, deletability and fallback | Design document | [Production architecture concept, section 6.3](../production-architecture/target-architecture.md#63-tamper-evidence) | 2026-11-27 |
| Option 2: four layers with an anchor in Azure Confidential Ledger, cadence, start of the chain, deadline mirror | Design document | [Rejected design variant Fabric only, section 7.3](../rejected-designs/fabric-only/variant-b-fabric-only.md#73-answers-to-adr-005-planned-fabric-only) | 2026-11-27 |
| Network access to Azure Confidential Ledger, exit criterion 1, outage of the anchor, reconciliation of the deadline mirror | Design document | [Rejected design variant Fabric only, sections 7.4 and 7.7](../rejected-designs/fabric-only/variant-b-fabric-only.md#77-risks-and-exit-criteria) | 2026-11-27 |
| Open points: approval of the endpoint of Azure Confidential Ledger, ledger on Hyperscale, ledger behaviour while the digest storage is unreachable | Design document | [Open points O41, O59 and O61](../production-architecture/open-points.md) | 2026-11-27 |
| Storage of the SoR after 15 years (estimated) | Design document | [Production architecture concept, section 5.5](../production-architecture/sizing-and-costs.md#55-storage-and-retention) | 2026-11-27 |
| Ledger of the pilot and its go-live plan | Decision record | [ADR-004](ADR-004-ledger-architecture.md) | 2026-11-19 to 2026-11-27 |
| Comparison of both mechanisms and decision for SQL Ledger with four reasons | Decision owner's statement | Decision of 2026-11-27 | 2026-11-27 |

## Revisit when

- The security organisation approves access to the public endpoint of Azure Confidential Ledger. The digests then go
  there (item 2).
- Microsoft Learn names Private Link for Azure Confidential Ledger; the exception to "no public access" would then no
  longer be needed.
- Microsoft Learn lists ledger tables as supported in SQL database in Fabric (decided on 2026-11-27, as in
  [ADR-013](ADR-013-azure-sql-as-production-system-of-record.md)).
- The acceptance test "ledger on Hyperscale" fails. The fallback of section 6.3 then applies, with the follow-ups of
  item 5.
- An authority, a notified body or an auditor requires a verification of the records without access to the database.
  D3 would then decide.
- Microsoft changes the ledger limits or the options for digest storage.

## Sources

- Regulation (EU) 2017/745 on medical devices (MDR), consolidated version of 10 January 2025, Art. 10(8), Art. 87
  and Annex III.
  <https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110>. Retrieved 2026-11-26.
- Regulation (EU) 2016/679 (GDPR), Art. 5(1)(e).
  <https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32016R0679>. Retrieved 2026-11-24.
- ISO 13485:2016, clauses 4.1.6 and 4.2.5, cited by number with own paraphrase.
- Ledger overview, Microsoft Learn, page dated 2025-08-07.
  <https://learn.microsoft.com/en-us/sql/relational-databases/security/ledger/ledger-overview>. Retrieved 2026-11-28.
- Ledger considerations and limitations, Microsoft Learn, page dated 2026-02-25.
  <https://learn.microsoft.com/en-us/sql/relational-databases/security/ledger/ledger-limits>. Retrieved 2026-11-28.
- Append-only ledger tables, Microsoft Learn, page dated 2022-05-24.
  <https://learn.microsoft.com/en-us/sql/relational-databases/security/ledger/ledger-append-only-ledger-tables>.
  Retrieved 2026-11-28.
- Digest management, Microsoft Learn, page dated 2025-07-09.
  <https://learn.microsoft.com/en-us/sql/relational-databases/security/ledger/ledger-digest-management>.
  Retrieved 2026-11-28.
- Database verification, Microsoft Learn, page dated 2023-11-14.
  <https://learn.microsoft.com/en-us/sql/relational-databases/security/ledger/ledger-database-verification>.
  Retrieved 2026-11-28.
- Monitor digest uploads, Microsoft Learn, page dated 2023-11-14.
  <https://learn.microsoft.com/en-us/sql/relational-databases/security/ledger/ledger-monitor-digest-uploads>.
  Retrieved 2026-11-28.
- Compare SQL Database Engine Features - Azure SQL Database & Azure SQL Managed Instance, Microsoft Learn, page dated
  2026-10-30. <https://learn.microsoft.com/en-us/azure/azure-sql/database/features-comparison>.
  Retrieved 2026-11-28.
- Limitations for SQL database - Microsoft Fabric, Microsoft Learn, page dated 2026-08-24.
  <https://learn.microsoft.com/en-us/fabric/database/sql/limitations>. Retrieved 2026-11-28.
- Authorization in SQL database - Microsoft Fabric, Microsoft Learn, page dated 2024-10-11.
  <https://learn.microsoft.com/en-us/fabric/database/sql/authorization>. Retrieved 2026-11-28.
- Billing and Utilization Reporting - Microsoft Fabric, Microsoft Learn, page dated 2026-06-15.
  <https://learn.microsoft.com/en-us/fabric/database/sql/usage-reporting>. Retrieved 2026-11-28.
- TRUNCATE TABLE (Transact-SQL), Microsoft Learn, page dated 2025-02-14.
  <https://learn.microsoft.com/en-us/sql/t-sql/statements/truncate-table-transact-sql>. Retrieved 2026-11-28.
- About Azure confidential ledger, Microsoft Learn, page dated 2026-11-24.
  <https://learn.microsoft.com/en-us/azure/confidential-ledger/overview>. Retrieved 2026-11-28.
- Data residency for Azure confidential ledger, Microsoft Learn, page dated 2025-10-21.
  <https://learn.microsoft.com/en-us/azure/confidential-ledger/data-residency>. Retrieved 2026-11-28.
- Azure confidential ledger write transaction receipts, Microsoft Learn, page dated 2026-11-24.
  <https://learn.microsoft.com/en-us/azure/confidential-ledger/write-transaction-receipts>. Retrieved 2026-11-28.
- Establish trust on Azure confidential ledger, Microsoft Learn, page dated 2026-11-23.
  <https://learn.microsoft.com/en-us/azure/confidential-ledger/verify-node-quotes>. Retrieved 2026-11-28.

## Related

- [Decision index](README.md)
- [ADR-004: Ledger](ADR-004-ledger-architecture.md) (its anchoring in Azure Confidential Ledger at go-live is made
  conditional by this record),
  [ADR-013: Azure SQL as production system of record](ADR-013-azure-sql-as-production-system-of-record.md)
- [Production architecture concept](../production-architecture/README.md),
  [Compliance traceability](../pilot/compliance-traceability.md)
