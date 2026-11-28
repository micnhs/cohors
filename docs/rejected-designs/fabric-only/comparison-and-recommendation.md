# Comparison and recommendation

> **Phase:** Rejected · **Status:** Rejected on 2026-11-27 · **As of:** 2026-11-28

> **Rejected design variant, not part of the production target architecture.** Formerly section 8 of the [production architecture concept](../../production-architecture/README.md), rejected by [ADR-013](../../decisions/ADR-013-azure-sql-as-production-system-of-record.md) on 2026-11-27. Status: concept, not implemented and no longer maintained. As of 2026-11-27; see the [archive overview](README.md).

## What this page answers

- How do variant A and variant B compare against the decision drivers of ADR-005 and the further criteria of production operation?
- How do the variants differ in security and governance, and how do the agents access data and the semantic layer?
- Which variant is recommended for the first go-live, under which conditions, and when does variant B take over?
- How does Cohors switch from A to B without stopping a deadline?

Section 8.1 compares A and B against the decision drivers from [ADR-005](../../decisions/ADR-005-fabric-onelake-extension.md) and further criteria of production operation. Section 8.2 derives the recommendation from this, and section 8.3 describes the switch from A to B.

## 8.1 Criteria

**Scale.** It corresponds to Strong, Partial and Weak from ADR-005:

- **met:** as planned with GA features; at most an acceptance test of the configuration is outstanding.
- **partly met:** only with additional effort or substitute solutions whose equivalence or effectiveness has yet to be demonstrated.
- **not met:** not even with additional effort.

**Reading of the drivers.** ADR-005 formulates the drivers D1 to D7 for the pilot. This comparison reads two of them platform-neutrally: D3 as "evidence in the SoR reproducible and tamper-protected", because the wording "Azure SQL stays the system of record" would exclude B by definition, and D7 as "effort and cost appropriate for production operation" instead of "proportionate to a pilot".

**Table T10 – Criteria**

| Criterion | Variant A | Variant B |
|---|---|---|
| D1 One calculation basis (MDR Art. 88) | **met:** one metrics calculation in the Gold layer; case worker, Data MCP, semantic model and reports read the same metric tables; only the case rate context is computed by the case worker at assessment time, from the signals in the SoR and the exposure in Gold, with the same method library `stats.py` that is the reference of Gold in CI (DI13, [section 12.5](../../production-architecture/data-and-identity-change-concept.md)); the semantic model contains no business logic of its own ([section 4.1](../../production-architecture/onelake-integration.md)) | **met:** as in A |
| D2 New sources without core change | **met:** shortcuts, mirroring, Open Mirroring and pipelines; an On-premises Data Gateway is possible for local data stores ([section 6.4](../../production-architecture/target-architecture.md)) | **partly met:** under tenant-level Private Link, mirroring sources that are not listed pause, and an On-premises Data Gateway cannot be registered; substitutes via Open Mirroring, Copy Jobs with the VNet Data Gateway and shortcuts ([section 7.2](variant-b-fabric-only.md)) |
| D3 Evidence in the SoR reproducible and tamper-protected | **met:** ledger with automatic digests in immutable storage, plus the hash chain ([section 6.3](../../production-architecture/target-architecture.md)); acceptance test "ledger on Hyperscale"; if it fails, the fallback applies and D3 is only partly met | **partly met:** four layers with an external anchor; until the next anchor (at most 5 minutes), only permissions, trigger and audit protect; equivalence is exit criterion 1 ([section 7.3](variant-b-fabric-only.md)) |
| D4 Deadlines and case steps independent of Fabric | **met:** the deadline path and case processing do not depend on Fabric; without Fabric, case processing continues with a labelled data as-of time (sections [1.2](../../production-architecture/requirements-and-assumptions.md) and [6.1](../../production-architecture/target-architecture.md)) | **partly met:** deadline alarms run independently via Service Bus and the deadline mirror; intakes and case processing depend on the SoR capacity; intake buffer and emergency route; exit criteria 4 and 6 ([section 7.3](variant-b-fabric-only.md)) |
| D5 No silent stale data | **met:** freshness contracts and labelling of the data as-of time ([section 4.1](../../production-architecture/onelake-integration.md)) | **met:** as in A |
| D6 Least privilege | **met:** only the pseudonymised analysis schema is mirrored ([section 6.6](../../production-architecture/target-architecture.md)) | **partly met:** the replication to OneLake covers the whole SoR; the replica stays in the workspace "SoR", and the analysis reads only the analysis schema via shortcuts; whether tables can be excluded from the replication is [open] ([section 7.2](variant-b-fabric-only.md), flow 10) |
| D7 Effort and cost appropriate for production operation | **partly met:** two data platforms with mirroring between them | **partly met:** one data platform, but additional building blocks (Confidential Ledger, deadline mirror, event journal, base export, intake buffer, anchor, check and export jobs) and more evidence |
| GA status of the data layer | **met:** only GA and GA† features ([section 9](../../production-architecture/ga-preview-status.md)) | **partly met:** ledger and geo-replication are missing; Workspace Private Link for SQL database and the recovery of deleted databases are in preview; substitute solutions as described in [section 7](variant-b-fabric-only.md) |
| Disaster recovery (A5: RPO ≤ 5 min, RTO ≤ 4 h) | **met:** failover group, `sp_wait_for_database_copy_sync` for critical transactions with an acceptance test ([section 6.5](../../production-architecture/target-architecture.md)) | **partly met:** event journal and daily base export; RPO under load [open], RTO at 2.5 TB questionable; exit criterion 2 ([section 7.5](variant-b-fabric-only.md)) |
| Network isolation of the SoR | **met:** Private Endpoint of the database, Workspace Private Link for "Integration" ([section 6.4](../../production-architecture/target-architecture.md)) | **partly met:** tenant-level Private Link as a decision for the whole tenant, public endpoint of the Confidential Ledger; exit criterion 3 ([section 7.4](variant-b-fabric-only.md)) |
| Size of the SoR over the retention period | **met:** up to 128 TB; after 15 years, about 2 % used including growth ([section 5.5](../../production-architecture/sizing-and-costs.md)) | **partly met:** up to 4 TB; after 15 years about 63 %, 80 % in year 19; the archive concept is exit criterion 5 ([section 5.5](../../production-architecture/sizing-and-costs.md)) |
| Throttling of the Fabric capacity | **met:** affects only analysis and serving ([section 6.6](../../production-architecture/target-architecture.md)) | **partly met:** affects the SoR; seven measures and a load test; exit criterion 4 ([section 7.3](variant-b-fabric-only.md)) |
| Scaling for 250,000 signals per year [assumption of the example scenario] and growth | **met:** 8 vCores in the primary replica, online scaling ([section 5.6](../../production-architecture/sizing-and-costs.md)) | **met:** F32, automatic scaling of the database up to 32 vCores, F64 via runbook 2 ([section 5.6](../../production-architecture/sizing-and-costs.md)) |
| Security monitoring of the SoR | **met:** Defender for SQL (GA†) | **partly met:** Learn names no Defender plan for SQL database in Fabric; detection via audit export, Log Analytics and Sentinel; equivalence [open] |
| Monitoring of the data platform | **met:** platform metrics and resource logs of the database in Azure Monitor, probe ([section 4.3](../../production-architecture/monitoring.md)) | **partly met:** Workspace Monitoring is in preview and is not used; according to Learn, the Capacity Metrics App does not support Private Link, and its use under tenant-level Private Link is [open]; substitute via the probe, Capacity Overview Events and DMVs ([section 7.6](variant-b-fabric-only.md)) |
| Target state and platform strategy | **partly met:** two data platforms | **met:** one data platform; the target state "Fabric only" planned in ADR-005 |
| Costs ([section 5.7](../../production-architecture/sizing-and-costs.md)) | not rated (below) | not rated (below) |

**Costs.** At pay-as-you-go prices, A costs €34,107.13 and B €35,010.94 per month; with a one-year reservation of the Fabric capacity, €30,876.58 and €30,165.13 respectively ([section 5.7](../../production-architecture/sizing-and-costs.md)). The difference is below 3 % and reverses with the reservation. B has no SQL compute in the secondary region, whereas A has a geo-secondary replica with 8 vCores; the comparison is therefore not like for like and remains unrated.

**Result.**

- A meets 14 of the 16 rated criteria, B meets 4; the others are partly met, and none is not met.
- Compared with the rating of option 2 in ADR-005, B lifts the drivers D3 and D4 from "Weak" to "partly met": through the four layers of tamper evidence and the deadline path outside the SoR.
- For B, the exit criteria from [section 7.7](variant-b-fabric-only.md) cover D3, D4, disaster recovery, network isolation, size and throttling. D2, D6, D7, the GA status and security and platform monitoring remain partly met even then, until Learn lists the missing features as GA or the open points are clarified.

The two following subsections bring together, from sections 4 to 7, what table T10 condenses into single rows: the differences in security and governance, and the data access of the agents.

### Differences in security and governance

- **Tamper evidence.**
  - Variant A: three layers ([section 6.3](../../production-architecture/target-architecture.md)). The ledger in the database sends its automatic digests to storage with a locked immutability policy; the application keeps a hash chain per case file; the evidence store keeps reports, acknowledgements and dispatch records in the WORM storage. Whether the ledger works on Hyperscale is shown by the acceptance test before go-live (section 8.2, condition 1).
  - Variant B: according to Learn, SQL database in Fabric offers no ledger. B therefore uses four layers ([section 7.3](variant-b-fabric-only.md)): in the database, append-only event tables with INSERT permissions only, a trigger against UPDATE and DELETE and an audit that a job exports hourly to the WORM storage; the same hash chain and the same evidence store as in A; and, in addition, an external anchor in Azure Confidential Ledger. Until the next anchor, at most 5 minutes later, only permissions, trigger and audit protect the records. Whether the four layers are equivalent to the ledger from [ADR-004](../../decisions/ADR-004-ledger-architecture.md) is assessed by QA and an external review; this is exit criterion 1.
  - In both variants, the chain heads are signed with an HSM-protected key in the vault "Signing" of Key Vault Premium ([section 4](../../production-architecture/shared-building-blocks.md), key management).
- **Network and Private Link.**
  - Variant A: the public access of the SoR is disabled; it is reachable only via Private Endpoints, one per region. In Fabric, the workspace "Integration" uses Workspace Private Link ([section 6.4](../../production-architecture/target-architecture.md)).
  - Variant B: Workspace Private Link for SQL database is in preview, so B requires tenant-level Private Link with "Block Public Internet Access". The setting applies to the whole tenant, the decision lies with tenant administration, and according to Learn, features such as the On-premises Data Gateway are then not supported. Azure Confidential Ledger offers no Private Link; the anchor job reaches its public endpoint through the firewall with FQDN rules and transfers only hash values. This is the only exception to "no public access", and its approval by the security organisation is still outstanding (O41, [section 7.4](variant-b-fabric-only.md)). Both points belong to exit criterion 3.
- **Least privilege in replication.**
  - Variant A: as assumed in [section 6.6](../../production-architecture/target-architecture.md), the case worker writes a pseudonymised copy of the fields relevant for analysis into separate tables, and only these are mirrored. The case file, the ledger tables and the mapping of the pseudonyms stay in the SoR.
  - Variant B: the replication to OneLake is always active and covers the whole SoR. The complete replica stays in the workspace "SoR" with restricted access, and the analysis reads only the analysis schema via shortcuts. Whether individual tables can be excluded from the replication is still to be tested (O27, [section 7.2](variant-b-fabric-only.md)).
- **Security monitoring and Defender.**
  - Variant A: Defender for SQL protects the SoR; platform metrics and resource logs of the database go to Azure Monitor, together with the probe ([section 4.3](../../production-architecture/monitoring.md)).
  - Variant B: Learn names no Defender plan for SQL database in Fabric. Detection runs via the audit export, Log Analytics and Sentinel; the security organisation assesses whether this is equivalent (O40). Workspace Monitoring is in preview and is not used, so the monitoring of the SoR relies on the probe, Capacity Overview Events and DMVs ([section 7.6](variant-b-fabric-only.md)).
- **Deletion and restore.**
  - Variant A: according to Learn, the history of ledger tables cannot be deleted. [Section 6.3](../../production-architecture/target-architecture.md) therefore assumes that free texts with personal data are kept outside the ledger tables, which contain only their hashes. After a region outage, the geo-replica of the failover group takes over; after a forced failover, the PITR retention is set on the new primary replica ([section 6.5](../../production-architecture/target-architecture.md)).
  - Variant B: according to Learn, deleting the workspace or the database deletes the database together with its audit logs, and the recovery of deleted databases is in preview. Delete permissions are therefore granted only via PIM with approval, every deletion event raises an alert, and Cohors treats a deleted database as unrecoverable (runbook 1 for B, [section 7.5](variant-b-fabric-only.md)). As in A, free texts with personal data are kept in normal tables; chain and anchors contain only hash values ([section 7.3](variant-b-fabric-only.md)). The soft delete of OneLake is no protection against modification; the WORM storage and Confidential Ledger provide it ([section 7.6](variant-b-fabric-only.md)).
- **Maturity.**
  - Variant A: the data layer uses only features with an explicit GA statement or at least without a preview label ([section 9](../../production-architecture/ga-preview-status.md)).
  - Variant B: ledger and geo-replication are missing, and Workspace Private Link for SQL database, the recovery of deleted databases and Workspace Monitoring are in preview; B replaces them with the substitute solutions from [section 7](variant-b-fabric-only.md). The review in section 8.2 tracks these features and a Defender plan for SQL database in Fabric.

### Data access of the agents and the semantic layer

The agents access data in the same way in both variants. What differs is only the path by which the analysis schema reaches OneLake and, in B, the routes open to satellite data.

- **No direct database access.** Agents never access databases directly and receive no permissions on the SoR, OneLake or the reporting route. Data access follows two tracks ([section 12.2](../../production-architecture/data-and-identity-change-concept.md)):
  - **Decision track.** What enters decisions, the case worker retrieves itself with read-only function tools (master data, time series, context snapshot from Gold), with its own managed identity and only within the scope of the current case; the pilot already works this way ([section 4.2](../../production-architecture/identity-and-agent-365.md)).
  - **Investigation track.** The agents with an analysis task (correlation, risk and criticality, PSUR) query Gold through the internal Data MCP with four typed read tools ([section 12.3](../../production-architecture/data-and-identity-change-concept.md)). Stage 1 runs through the case worker. Stage 2, in which Foundry Agent Service calls the Data MCP with the Agent ID of the agent and the Agent ID holds only an app role on the Data MCP, is the target path and is not released (O88).
  - **Not used.** Cohors does not use the Fabric IQ tool in Foundry Agent Service (Preview): according to Learn, data can leave the Azure compliance boundary, and Private Link support depends on the Fabric item type ([section 9](../../production-architecture/ga-preview-status.md)).
- **Context snapshot.** The case worker reads context via the SQL analytics endpoint in user identity mode, with its own identity and only from approved, materialized Gold tables. It stores source, object, revision or version, change time in the source, retrieval time, the result of the freshness check and a SHA-256 hash over the canonically serialised content in the case file; the hash goes into the tamper evidence of the respective variant ([section 4.1](../../production-architecture/onelake-integration.md)). Results of the Data MCP enter the case file only when the case worker adopts them by query ID; it verifies hash and data state and stores them as a snapshot in the same way ([section 12.3](../../production-architecture/data-and-identity-change-concept.md)).
- **Semantic layer.** In both variants, the metrics under MDR Art. 88 are calculated exactly once, deterministically, in the metrics engine of the Gold layer ([ADR-012](../../decisions/ADR-012-one-metrics-engine-in-gold.md)); the case worker, the Data MCP, the semantic model and the reports read the same metric tables (D1 in table T10). As the only exception, the case worker computes the case rate context of a case at assessment time with `stats.py`, from the signals in the SoR and the exposure in Gold (DI13, [section 12.5](../../production-architecture/data-and-identity-change-concept.md)). The semantic model runs on Direct Lake on OneLake and contains no business logic of its own. The agent only explains, and every result states the data as-of time of all inputs. The Fabric Data Agent serves business units for exploration only, on behalf of the signed-in person, read-only and outside the decision path; the case processing agents do not use it. The blinded verifier receives no OneLake context ([ADR-008](../../decisions/ADR-008-blinded-verifier.md)).
- **What differs.** In A, the pseudonymised analysis schema reaches OneLake through mirroring of the SoR ([section 6.6](../../production-architecture/target-architecture.md)); in B, through the replication of the SoR to OneLake and shortcuts to the analysis schema ([section 7.2](variant-b-fabric-only.md), flow 10). After a switch from A to B, the Gold layer with its metrics engine, the semantic model, the Data Agent and the Data MCP are reconnected (section 8.3, step 6).
- **Satellite data in B.** If B runs under tenant-level Private Link with "Block Public Internet Access" (exit criterion 3), only the mirroring sources listed on Learn work, among them Open Mirroring, Azure Cosmos DB, Azure SQL Managed Instance and SQL Server 2025; other sources pause. Azure SQL Database is missing from this list; a test clarifies whether its mirroring works (O26). Other sources come in via Open Mirroring over Private Link, via Copy Jobs or pipelines with the VNet Data Gateway, or via shortcuts. An On-premises Data Gateway cannot be registered, and Azure events, for example from Blob Storage, are discarded at the Azure source; the exception via trusted resources is in preview and is not used ([section 7.2](variant-b-fabric-only.md)). In A, the patterns from [section 4.1](../../production-architecture/onelake-integration.md) apply without this restriction, and an On-premises Data Gateway is possible for local data stores ([section 6.4](../../production-architecture/target-architecture.md)); during the shadow run of a migration, the restriction also applies to A (section 8.3).

## 8.2 Recommendation

**Variant A for the first go-live.** The deciding criteria are those on which records and deadlines depend: tamper evidence (D3), disaster recovery, network isolation and an SoR that no throttling of the Fabric capacity affects. A achieves them with GA features, B only with substitute solutions whose proof is outstanding. Conditions before go-live:

1. **Acceptance test "ledger on Hyperscale":** automatic digests and `sp_verify_database_ledger_from_digest_storage` ([section 6.3](../../production-architecture/target-architecture.md)). If it fails, the fallback from [section 6.3](../../production-architecture/target-architecture.md) applies, D3 is then only partly met for A as well, and the recommendation is reviewed again.
2. **Acceptance test of `sp_wait_for_database_copy_sync`** for intake, approval, acknowledgement and send attempt ([section 6.5](../../production-architecture/target-architecture.md)).
3. **Region pair (A3)**, decided by the architecture board.

**Variant B as the target state.** B goes into production as soon as all six exit criteria are met and accepted ([section 7.7](variant-b-fabric-only.md)). If they are already met before the first go-live, Cohors can start directly with B; the recommendation does not decide this in advance.

**Review.** The architecture board reviews the recommendation every six months [assumption] and whenever Learn changes the status of one of these features:

- ledger in SQL database in Fabric (exit criterion 1);
- geo-replication or failover groups for SQL database in Fabric (exit criterion 2);
- Workspace Private Link for SQL database (exit criterion 3);
- recovery of deleted databases;
- Workspace Monitoring;
- a Defender plan for SQL database in Fabric.

**Not part of the recommendation.** The costs do not decide (section 8.1). The region (A3), the operating location of the access point ([section 4.5](../../production-architecture/eudamed-integration.md)) and the licence requirements for Agent 365 ([section 4.2](../../production-architecture/identity-and-agent-365.md)) affect both variants equally and are decided separately.

**Seam for the switch.** A and B share the Submission Port, the deadline clock library, the outbox with relay, the scheduled messages in Service Bus, the hash chain, the freshness contracts and the rules of the analysis schema ([section 6.6](../../production-architecture/target-architecture.md)). The application accesses the SoR via its own data access layer [assumption]. A switch replaces this layer and the data platform, not the business logic (section 8.3).

## 8.3 Migration from A to B

**Framework.**

- **Prerequisite.** All six exit criteria are met and accepted ([section 7.7](variant-b-fabric-only.md)).
- **Validation.** The switch is a change that requires validation ([section 4.6](../../production-architecture/operations-and-validation.md)). The validation plan covers steps 1 to 8; the rehearsal runs in pre-production with a production-like data volume; a reconciliation report and approval by QA conclude it.
- **Tools.** For a migration from Azure SQL Database to SQL database in Fabric with minimal downtime, Learn names a `.bacpac` file with SqlPackage followed by a Copy Job. Cohors uses SqlPackage and the Copy Job but does not take over the schema from A (step 2). The connector overview of Data Factory currently lists the connector for SQL database in Fabric as Beta ([section 9](../../production-architecture/ga-preview-status.md)). If this is still the case at the time of the migration, a custom load job on the self-hosted runner in the VNet (step 2) replaces the Copy Job: it writes directly into the database with BCP (supported according to Learn) and loads increments by the watermark column from step 3 [assumption].
- **Deadlines.** No step stops a deadline (MDR Art. 87(6) and (7)). RA/PRRC are involved in every step that touches intakes, deadlines or reports.
- **Tenant-level Private Link.** If tenant administration chooses tenant-level Private Link with "Block Public Internet Access" for B (exit criterion 3, [section 7.7](variant-b-fabric-only.md)), the setting applies to the whole tenant and therefore also to A during the shadow run. It must be active before the initial load brings data into B (step 3). Whatever Learn lists as not supported under it ([section 7.4](variant-b-fabric-only.md)), such as the On-premises Data Gateway, then also ceases to be available to A; A then uses the same routes as B ([sections 7.2 and 7.3](variant-b-fabric-only.md)). Whether the mirroring of A's SoR continues is clarified by the test from [section 7.2](variant-b-fabric-only.md) [open]; if it pauses, a Copy Job via the VNet Data Gateway supplies the analyses of A until the switchover [assumption]. This does not affect deadlines, because the deadline path of A does not depend on Fabric ([section 6.6](../../production-architecture/target-architecture.md)).

**Steps.**

1. **Preparation in A.** Deadline mirror, intake buffer and event journal ([sections 7.3 and 7.5](variant-b-fabric-only.md)) already run in A; the backstop reconciles the mirror with the SoR every 5 minutes as in B, and the probe additionally writes its heartbeat row into the mirror. As soon as the reconciliation runs without deviations, the secondary delivery reads the deadline mirror as in B ([section 7.3](variant-b-fabric-only.md)); the geo-replica remains for runbook 1 for A. At the switchover, only the data layer then changes. A continues not to use Azure Confidential Ledger, except optionally in the fallback ([section 6.3](../../production-architecture/target-architecture.md)); the anchor chain of B starts at the switchover (step 5). Before that, Cohors tries out the anchor job only in pre-production, with a separate ledger instance [assumption].
2. **Schema.** B gets its own SQL project with the protection mechanisms from [section 7.3](variant-b-fabric-only.md): append-only event tables, INSERT permissions, triggers, temporal tables and hash chain. A self-hosted runner in the VNet publishes it with SqlPackage, as Learn recommends for SQL database in Fabric; according to Learn, `/p:ExcludeObjectTypes=Logins;Users` excludes object types that can cause problems in the process. A dacpac from A is ruled out: according to Learn, SQL database in Fabric offers no ledger, and ledger tables cannot be converted back into normal tables. The automatic table creation of the Copy Job is in preview and is not used.
3. **Data.**
   - According to Learn, a Copy Job via the VNet Data Gateway loads all data in the first run and afterwards only new or changed rows, based on a watermark column, e.g. ROWVERSION. According to Learn, this method does not detect deleted rows; the reconciliation in step 4 reveals them, and a reconciliation job transfers them [assumption].
   - The CDC mode of the Copy Job is in preview for Azure SQL Database and is not used. The fallback for the Copy Job is the custom load job (framework, tools); the copy activity of a pipeline is ruled out because it uses the same connector.
   - The initial load runs before B is in production; throttling of the SoR capacity then affects no deadlines.
   - The history of the ledger tables goes via the ledger views as data into append-only archive tables in B [assumption]. It keeps its evidential value only together with A and the digests (step 7).
4. **Shadow run** [assumption: at least four weeks]. B receives the increments and checks row counts per table, chain heads per case file (recalculated in B, against A and the WORM storage) as well as deadlines and thresholds per case. Deviations are Sev 2 and are clarified before the switchover. B raises no alarms and sends nothing.
5. **Switchover window** [assumption: at most 2 hours].
   - Beforehand: cases whose deadline ends within the window or in the 24 hours after it are reported, if in doubt as a timely, incomplete initial report; otherwise the window is postponed. Reports in the state UNKNOWN are clarified by GET (runbook 3).
   - A becomes read-only. The portal accepts intakes into the intake buffer, with the original receipt time and awareness date; until they are recorded, "shortest wins" applies ([section 7.3](variant-b-fabric-only.md)).
   - The gateway does not send during the window. Afterwards it reads only the outbox of B, never both.
   - Deadline alarms continue via the scheduled messages in Service Bus, the deadline mirror and the secondary delivery.
   - Last increment and reconciliation as in step 4. Then `sp_verify_database_ledger_from_digest_storage` checks A one last time; the last verified digest becomes the first link of the anchor chain of B and the first entry in Azure Confidential Ledger ([section 7.3](variant-b-fabric-only.md)). If the fallback from [section 6.3](../../production-architecture/target-architecture.md) applies in A, the reconciliation of the chain heads with the WORM storage replaces this check; the last verified chain head becomes the first link, and B continues an existing anchor chain.
   - Portal, case worker, deadline watch and gateway switch over to B. The intake buffer is recorded with the original times; thresholds already reached raise alarms immediately.
6. **After the switchover.**
   - The relay reschedules the deadline messages from B; duplicate messages are caught by the MessageId scheme and the idempotency of the job ([section 6.5](../../production-architecture/target-architecture.md)).
   - Runbook 1 applies in the version for B ([section 7.5](variant-b-fabric-only.md)).
   - Replication to OneLake and shortcuts to the analysis schema replace the mirroring ([section 7.2](variant-b-fabric-only.md)). The Gold layer with its metrics engine, the semantic model, the Data Agent and the Data MCP are reconnected; until the freshness contracts are met again, Cohors labels the data as-of time (D5).
7. **A after the switch.** A is kept read-only together with the digest storage until the retention period under MDR Art. 10(8) ends, so that the ledger history can still be verified against the digests. Until the end of the rollback period (step 8), A remains unchanged, including the geo-secondary replica. Form and costs afterwards, e.g. less compute without a geo-secondary replica, are [open] and not priced.
8. **Rollback** [assumption]. Up to 30 days after the switchover, Cohors can return to A: A becomes writable again, and the event journal of B (35 days, [section 7.5](variant-b-fabric-only.md)) is replayed into A; ledger and hash chain record the entries as new transactions. The rollback is rehearsed in pre-production [open].

**Open in this section** (collected in [section 10](../../production-architecture/open-points.md)):

- Equivalent replacement for Defender for SQL in SQL database in Fabric.
- Length of the switchover window; duration of the initial load and the shadow run at the data volume reached by then (up to 2.5 TB after 15 years, [table T5](../../production-architecture/sizing-and-costs.md)).
- Rehearsal of the rollback to A in pre-production.
- Form, duration and costs of retaining A after the switch.
- Mirroring of the SoR of A under tenant-level Private Link during the shadow run (test from [section 7.2](variant-b-fabric-only.md)).
- Status of the Data Factory connector for SQL database in Fabric, which the connector overview lists as Beta ([section 9](../../production-architecture/ga-preview-status.md)).

## Related

- [Archive overview: rejected design variant Fabric only](README.md)
- [ADR-013: Azure SQL stays the system of record in production; Fabric serves analysis](../../decisions/ADR-013-azure-sql-as-production-system-of-record.md)
- [Production target architecture (variant A): Azure SQL as system of record, Fabric for analysis](../../production-architecture/target-architecture.md)
- [Variant B: Fabric-only solution](variant-b-fabric-only.md)
- [Sizing, scaling and costs](../../production-architecture/sizing-and-costs.md)
- [GA and preview status](../../production-architecture/ga-preview-status.md)
- [Open points](../../production-architecture/open-points.md)
- [ADR-005: Fabric and OneLake as the extension layer for external systems](../../decisions/ADR-005-fabric-onelake-extension.md)
