# Variant B: Fabric-only solution

> **Phase:** Rejected · **Status:** Rejected on 2026-11-27 · **As of:** 2026-11-28

> **Rejected design variant, not part of the production target architecture.** Formerly section 7 of the [production architecture concept](../../production-architecture/README.md), rejected by [ADR-013](../../decisions/ADR-013-azure-sql-as-production-system-of-record.md) on 2026-11-27. Status: concept, not implemented and no longer maintained. As of 2026-11-27; see the [archive overview](README.md).

## What this page answers

- How does variant B place the system of record in Fabric, and which services stay outside Fabric?
- How does variant B protect the records without a ledger, and how do deadline alarms stay on time when the capacity is throttled?
- How is the network isolated, and how does disaster recovery work without geo-replication?
- Which risks remain, and which exit criteria must be met before variant B goes into production?

## 7.1 Scope and principles

Variant B builds out option 2 of [ADR-005](../../decisions/ADR-005-fabric-onelake-extension.md) ("Fabric as the system of record") for production. "Fabric only" means here: the entire data platform, including the SoR, lives in Fabric. Application, agent, integration and security services stay where Fabric has no equivalent GA service: Container Apps, Service Bus, API Management, Microsoft Foundry, Key Vault, Storage and Azure Monitor. They are the same in A and B ([section 4](../../production-architecture/shared-building-blocks.md)).

- **System of record.** SQL database in Fabric (GA†) in its own workspace "SoR" on a dedicated capacity F32 [assumption] ([table T6](../../production-architecture/sizing-and-costs.md)) holds the case file, deadline clock, outbox, audit, alarm log and hash chain. Only the core services of the application (portal and API, case worker, deadline watch, relay and gateway) may write, never an agent.
- **Agents deliver, the worker takes over.** As in A ([ADR-002](../../decisions/ADR-002-orchestration.md)).
- **Analysis kept separate.** The analytics capacity F64 carries integration and analytics ([section 4.1](../../production-architecture/onelake-integration.md)). Mirroring is replaced by the automatic replication of the database to OneLake; analysis reads via shortcuts. Nothing writes back from Fabric into the SoR (ADR-005, D4 and D5).
- **No ledger.** According to Learn, neither ledger tables nor Always Encrypted tables can be created in SQL database in Fabric. Tamper evidence is therefore carried by the hash chain, Azure Confidential Ledger and WORM storage (section 7.3).
- **Same deadline path as A.** The regular path of the deadline alarms from [section 6.5](../../production-architecture/target-architecture.md) applies unchanged. Activator is ruled out for deadlines: according to Learn, its latency can be up to 10 minutes, Learn describes no calendar-based rule type, and its definitions are not replicated to the secondary region.
- **Active-passive without a geo-replica.** According to Learn, SQL database in Fabric has no geo-replication, no failover groups and no geo-restore. The secondary region rebuilds the SoR from the base export and the event journal (section 7.5).

## 7.2 Architecture and data flows

![Overview of variant B: SQL database in Fabric as system of record on a dedicated capacity, the analytics capacity, application and orchestration with the Data MCP in stage 1 (called only by the case worker, reads only Gold), Microsoft Foundry, the reporting route with Azure Confidential Ledger and WORM storage, and the data flows 1 to 12; flow 4 splits into the decision track (context snapshot with SHA-256) and the investigation track (Gold, read only, through the Data MCP)](diagrams/04-variant-b-overview.png)

*Diagram 04 – Variant B, overview with the data flows 1 to 12; flow 4 comprises the decision track and the investigation track through the Data MCP (stage 1). Source: [04-variant-b-overview.drawio](diagrams/04-variant-b-overview.drawio), [SVG](diagrams/04-variant-b-overview.svg).*

| No. | Flow | Content |
|---|---|---|
| 1 | Users → Application Gateway with WAF → portal | as in A; network in section 7.4 |
| 2 | Portal → SoR | TDS via the tenant-level Private Endpoint. Intake with receipt time and awareness date; the same transaction creates the deadline clock, the deadlines, the outbox entries for the deadline thresholds, the journal record and the first link of the hash chain (sections [6.5](../../production-architecture/target-architecture.md), 7.3 and 7.5). Requests for missing information run in parallel and do not stop any deadline (MDR Art. 87(6) and (7)). If the SoR rejects the intake, the intake buffer accepts it (section 7.3) |
| 3 | Portal → Service Bus → case worker | as in A |
| 4 | Gold → case worker | Decision track as in A: materialized Gold via the SQL analytics endpoint in user identity mode; the SHA-256 of the context snapshot becomes a link in the hash chain ([section 4.1](../../production-architecture/onelake-integration.md)). Investigation track via the Data MCP as in A ([section 12.2](../../production-architecture/data-and-identity-change-concept.md)); case rate context as in A: signals counted on the SoR, exposure from Gold ([section 4.1](../../production-architecture/onelake-integration.md)) |
| 5 | Case worker and Data MCP → API Management | as in A |
| 6 | API Management → Agent Service → Foundry Models | as in A |
| 7 | Case worker ↔ SoR | checked results with Agent ID, model and prompt version and trace ID; every event becomes a link in the hash chain (section 7.3) |
| 8 | Business units ↔ portal | as in A ([ADR-003](../../decisions/ADR-003-human-in-the-loop.md)) |
| 9 | SoR ↔ EUDAMED gateway | as in A ([section 4.5](../../production-architecture/eudamed-integration.md)) |
| 10 | SoR → analysis | automatic replication to OneLake, according to Learn "near real time". The complete replica stays in the workspace "SoR" with restricted access; analysis reads via shortcuts only the tables of the pseudonymised analysis schema (section 7.6). According to Learn, OneLake transactions and compute load are borne by the capacity holding the shortcut, i.e. F64, not by the SoR capacity. Whether tables can be excluded from replication is [open]. From there as in A: Gold materialized with the one metrics engine, semantic model on Direct Lake on OneLake ([section 12.6](../../production-architecture/data-and-identity-change-concept.md)) |
| 11 | Deadline watch ↔ SoR | Regular path as in [section 6.5](../../production-architecture/target-architecture.md), plus deadline mirror and capacity probe (section 7.3) |
| 12 | SoR → Confidential Ledger | Every 5 minutes [assumption] and at every approval and every send attempt, the anchor job writes a Merkle root over the changed chain heads (section 7.3) |

The deadline mirror, the event journal and the base export are storage accounts; diagram 04 does not show them individually (sections 7.3 and 7.5).

PLM, ERP and satellite systems deliver to OneLake as in A ([section 4.1](../../production-architecture/onelake-integration.md)), with one restriction: under tenant-level Private Link with "Block Public Internet Access", according to Learn only the mirroring sources listed there work, among them Open Mirroring, Azure Cosmos DB, Azure SQL Managed Instance and SQL Server 2025; other sources pause. Azure SQL Database is missing from this list but is in the list for Workspace Private Link; a test clarifies this [open]. Other sources come in via Open Mirroring over Private Link, via Copy Jobs or pipelines with the VNet Data Gateway, or via shortcuts. An On-premises Data Gateway cannot be registered under tenant-level Private Link. According to Learn, Azure events, for example from Blob Storage, are already discarded at the Azure source and do not reach Fabric; the exception via trusted resources is in preview and is not used. Fabric events are not affected. The pattern list from [section 4.1](../../production-architecture/onelake-integration.md) applies to B only with this restriction.

## 7.3 Answers to ADR-005 "Planned: Fabric only"

ADR-005 names three points that must be decided anew before the switch to Fabric. The answers at a glance:

| Question from ADR-005 | Answer in variant B | Evidence |
|---|---|---|
| "Record and ledger": Where do the record and the tamper evidence live, and how does the protection from [ADR-004](../../decisions/ADR-004-ledger-architecture.md) carry over? | Record in SQL database in Fabric; protection in four layers: permissions and audit in the database, hash chain of the application, external anchor in Azure Confidential Ledger, WORM storage | daily three-way reconciliation SoR–WORM–Confidential Ledger; exit criterion 1 (section 7.7) |
| "Deadline clock": Where do the deadline clock and the deadline watch from [ADR-007](../../decisions/ADR-007-deadline-clock.md) run? | Deadline clock in the SoR, deadline watch in Container Apps Jobs as in A, plus the deadline mirror outside Fabric | Load test and region switch exercise; exit criterion 6 |
| "Deadlines independent of capacity throttling": How do deadlines and alarms stay on time when the capacity is throttled? | Deadline path independent of the SoR, dedicated capacity, Overage as a safety net, early warning, intake buffer, emergency route | Load test under throttling; exit criterion 4 |

**Question 1: Record and tamper evidence.** According to Learn, SQL database in Fabric offers no ledger. Variant B therefore protects the records in four layers [assumption]:

| Layer | Mechanism | Check |
|---|---|---|
| Database | Event tables append-only: the application roles have INSERT permissions only, a trigger rejects UPDATE and DELETE. Temporal tables hold the current state; RLS and dynamic data masking protect read access. According to Learn, the audit (GA†) is immutable but is deleted together with the item; a job therefore exports it hourly to the WORM storage and to Log Analytics | daily check job over permissions, trigger and audit configuration; alert on every change to them |
| Application | Hash chain per case file as in A ([section 6.3](../../production-architecture/target-architecture.md)). As in A, the chain heads are signed with the signing key in the vault "Signing" of Key Vault Premium and stored in an append-only table and in the WORM storage | daily reconciliation of the chain heads in the SoR with the WORM storage and verification of the signatures |
| External anchor | The anchor job forms a Merkle root over the changed chain heads, chains it to the previous root and writes it to Azure Confidential Ledger (GA†). The transaction ID and the receipt of the ledger go to the WORM storage and to the SoR | daily three-way reconciliation SoR–WORM–Confidential Ledger and verification of the receipts |
| Evidence store | as in A ([section 6.3](../../production-architecture/target-architecture.md)) | as in A |

- **Check fails.** Runbook 10 and immediate notification of RA/PRRC; the deadlines keep running.
- **Signing key.** As in A ([section 6.3](../../production-architecture/target-architecture.md)); in case of compromise, the chain heads are checked against the WORM storage and the anchors in Azure Confidential Ledger.
- **Window between two anchors.** Until the next anchor (at most 5 minutes, immediately on approval and send attempt), only permissions, trigger and audit provide protection. Whether the four layers are equivalent to the ledger from ADR-004 is assessed by QA and an external review; this is exit criterion 1 (section 7.7).
- **Confidential Ledger.** The service offers no Private Link; the anchor job transfers only hash values (section 7.4). According to Learn, a ledger runs on at least three instances, each in an attested TEE, and replicates to the paired region; this cannot be switched off.
- **Start of the chain.** When switching from A, the first link is the last verified ledger digest of A ([section 8.3](comparison-and-recommendation.md)).
- **Deletion of workspace or database.** According to Learn, this deletes the database together with its audit logs; the recovery of deleted databases is in preview. Delete permissions are therefore granted only via PIM with approval, every deletion event raises an alert, and Cohors treats a deleted database as unrecoverable: runbook 1 for B (section 7.5).
- **Deletability [assumption].** Free texts with personal data are kept in normal tables; chain and anchors contain only hash values, and the event journal is deleted after 35 days (section 7.5). Deletions after the retention period has expired affect only these tables.

**Question 2: Deadline clock and deadline watch.** The deadline clock stays in the SoR; the deadline watch runs in Container Apps Jobs following the regular path from [section 6.5](../../production-architecture/target-architecture.md). Because B has no readable geo-replica, the deadline mirror is added.

- **Deadline mirror [assumption].** One storage table (ZRS) per region without health data: case ID, report type, awareness date, thresholds and their due times, version, alarm status and fulfilment. The relay writes every threshold and every fulfilment or change to both tables, the deadline watch writes every alarm. The backstop reconciles the mirror with the SoR every 5 minutes and reads it when the SoR rejects requests.
- **Probe.** The capacity and SoR probe writes to the SoR every minute ([section 4.3](../../production-architecture/monitoring.md)) and writes a heartbeat row with its result to the deadline mirror.
- **Secondary delivery [assumption].** As in A, but it reads the table of its own region every 10 seconds instead of a geo-replica. The 40-second rule and the label "Secondary delivery, data as of …" apply unchanged. If the latest heartbeat row reports a failure of the SoR check or is older than 2 minutes, it raises Sev 0 "SoR or probe disrupted".
- **Deadline export.** It is generated hourly from the deadline mirror ([section 4.6](../../production-architecture/operations-and-validation.md)).

**Question 3: Deadlines under throttled capacity.** Under overload, Fabric delays interactive requests and later rejects them ([section 5.6](../../production-architecture/sizing-and-costs.md)); according to Learn, the usage of SQL database in Fabric counts as interactive. According to Learn, Microsoft can change the throttling rules. Variant B therefore applies seven measures [assumption]:

1. **Deadline path independent of the SoR.** Deadline messages in Service Bus and the deadline mirror carry the alarms even when the SoR delays or rejects requests; the deadline watch then raises alarms labelled "status not verifiable" ([section 6.5](../../production-architecture/target-architecture.md)).
2. **Dedicated capacity.** The SoR has its own capacity, as Learn recommends for critical workloads ("isolate them in a designated capacity"). Cohors uses Surge Protection at workspace level (GA) only on the analytics capacity ([section 4.1](../../production-architecture/onelake-integration.md)).
3. **Overage as a safety net.** Overage (GA) bills load above the capacity at €0.5117 per CU hour ([table T7](../../production-architecture/sizing-and-costs.md)), according to Learn three times the pay-as-you-go price. The limit is a rolling 24-hour value, 25 % by default, and not a hard limit: according to Learn, the actual costs can exceed it. Overage does not override Surge Protection; changes to the setting take effect after up to 5 minutes. According to Learn, Overage starts as soon as the percentage of the delay threshold exceeds 100 %, i.e. at the same threshold as the delay; the Capacity Overview Events report this percentage as `interactiveDelayThresholdPercentage`. At that point, the check job raises a Sev 1 alert and starts runbook 2 (item 4). Cost Management shows the billed quantity via a separate meter ([table T7](../../production-architecture/sizing-and-costs.md)).
4. **Early warning.**
   - The probe measures the response time of the SoR every minute (SLO p99 ≤ 2 s, [section 4.3](../../production-architecture/monitoring.md)).
   - According to Learn, Capacity Overview Events (GA) arrive every 30 seconds on a best-effort basis; they go to the Eventhouse ([section 4.3](../../production-architecture/monitoring.md)). They must come from the same region. The Eventhouse is in the workspace "Operations" without Outbound Access Protection, because according to Learn the connector "Real-Time Events" is in preview under Outbound Access Protection ([section 4.3](../../production-architecture/monitoring.md)). Because Activator is not supported as a destination under tenant-level Private Link, the check job reads the Eventhouse. According to Learn, the Capacity Metrics App does not support Private Link.
   - Thresholds: above 70 % utilisation Sev 2, above 80 % Sev 1; delay stage Sev 1 and runbook 2; rejection Sev 0.
   - According to Learn, scaling below F64 takes effect almost immediately. How it affects ongoing throttling is [open].
5. **Intake buffer.** If the SoR rejects write access, the portal accepts intakes into a Service Bus queue, with the original receipt time and awareness date. A buffer list in the deadline mirror contains no health data. Until it is recorded, a buffered intake is subject to the shortest possible deadline ("shortest wins", ADR-007, D3). If an intake stays in the buffer for longer than 15 minutes, this is Sev 0. On recording, the original times apply; thresholds already reached raise alarms immediately.
6. **Emergency route.** Deadline export, fallback routes from the WORM storage ([section 4.5](../../production-architecture/eudamed-integration.md)) and manual reporting; if in doubt, a timely, incomplete initial report with a later follow-up report.
7. **Evidence.** The load test checks three stages (delay, rejection, outage) and demonstrates alarms within 1 minute ([section 4.6](../../production-architecture/operations-and-validation.md)); this is exit criterion 4.

## 7.4 Network

![Network of variant B: hub-and-spoke with Azure Firewall, Fabric reached via tenant-level Private Link, Azure PaaS services only via Private Endpoints, and controlled outbound access to the public endpoint of Azure Confidential Ledger; the Data MCP has its own subnet snet-aca-mcp as in variant A, receives tool calls from the case worker, reaches Prompt Shields through API Management and reads Gold over the tenant-level Private Link](diagrams/05-variant-b-network.png)

*Diagram 05 – Variant B, network with tenant-level Private Link and the Data MCP in its own subnet; the secondary region has the same structure. Source: [05-variant-b-network.drawio](diagrams/05-variant-b-network.drawio), [SVG](diagrams/05-variant-b-network.svg).*

- **Hub-and-spoke as in A** ([section 6.4](../../production-architecture/target-architecture.md)), without a Private Endpoint for Azure SQL and without a failover group. The subnet `snet-pe-fabric` contains the tenant-level Private Endpoint of Fabric; through it, applications reach the SoR (TDS) and Gold, and users reach Fabric and OneLake.
- **Tenant-level Private Link (GA†) with "Block Public Internet Access".** The setting applies to the whole tenant, not only to Cohors; the decision lies with tenant administration [open]. According to Learn, it takes effect after about 15 minutes; for a new capacity, DNS resolution can take up to 24 hours. According to Learn, the unsupported features include the On-premises Data Gateway, trial capacities, cross-tenant shortcuts, e-mail subscriptions, direct ingestion into an Eventhouse, Activator as a destination and cross-region Private Link access to SQL sources. The Capacity Metrics App does not support Private Link. Spark jobs fail if the home region of the tenant does not offer Data Engineering (A3).
- **Workspace Private Link.** According to Learn, it is in preview for SQL database in Fabric; tenant-level Private Link is listed for SQL database without a preview label (as of 2026-11-24). B therefore requires tenant-level Private Link; as soon as Workspace Private Link is GA for SQL database, B can switch to it (exit criterion 3, section 7.7).
- **Outbound Access Protection (GA†)** on the workspaces "SoR", "Integration" and "Analytics". According to Learn, SQL database in Fabric covers it only through connection rules; Cohors does not use outbound functions of the database [assumption]. The workspace "Operations" contains only operational data and has no Outbound Access Protection ([section 4.3](../../production-architecture/monitoring.md)).
- **Managed Private Endpoints and Trusted Workspace Access** as in A ([section 6.4](../../production-architecture/target-architecture.md)).
- **Azure Confidential Ledger.** The service offers no Private Link. The anchor job reaches it through the firewall with FQDN rules only for `<ledger>.confidential-ledger.azure.com` and `identity.confidential-ledger.core.azure.com`. According to Learn, TLS 1.3 terminates in the TEE of the ledger node. The anchor job checks the service certificate and fetches it again from the identity endpoint after a rotation; the check job additionally checks the attestation of the nodes. Only hash values are transferred. The anchor job has the Contributor role, the check job the Reader role. This is the only exception to "no public access" ([section 2.4](../../production-architecture/requirements-and-assumptions.md)); approval by the security organisation is [open].
- **VNet Data Gateway.** As in A ([section 6.4](../../production-architecture/target-architecture.md)); its metadata reside in the home region of the tenant. An On-premises Data Gateway is not possible in B; on-premises sources come in via Open Mirroring or via the VNet Data Gateway with ExpressRoute ([section 4.1](../../production-architecture/onelake-integration.md)).
- **Deployment.** Git integration (GA†; Preview for semantic models, [section 9](../../production-architecture/ga-preview-status.md)), fabric-cicd and a SQL project for the schema [assumption]. Whether Git integration works under Private Link with public access blocked is [open] ([section 4.6](../../production-architecture/operations-and-validation.md)). Fallback: REST API (the create call returns no status; the job polls for it) and dacpac via SqlPackage. Deployment Pipelines are not used.
- **Secondary capacity.** A small capacity with a prepared workspace "SoR" exists in the secondary region, because DNS resolution for a new capacity can take up to 24 hours. Its size is [open]; it is not priced in ([section 5.7](../../production-architecture/sizing-and-costs.md)).

## 7.5 Disaster recovery, region outage and archive

The targets are the same as in A: RPO ≤ 5 min and RTO ≤ 4 h for the SoR (A5), deadline alarms at most 1 minute after the threshold is reached ([section 6.5](../../production-architecture/target-architecture.md)). No step in this section stops a deadline.

**What SQL database in Fabric provides (according to Learn).** Automatic backups on ZRS storage (full weekly, differential every 12 hours, log about every 10 minutes) and point-in-time restore (PITR) within 1 to 35 days, default 7; B sets 35 days [assumption]. A restore goes only to the same workspace and the same region, as a new database, and it can take several hours. Geo-redundant backups, geo-replication and geo-restore do not exist. For a region outage, Learn recommends a regular export as `.bacpac`. OneLake disaster recovery (BCDR) replicates asynchronously, without a guaranteed RPO and without a point-in-time-consistent copy; it does not protect the SoR. For the analytics capacity it is optional [open].

**Event journal [assumption].** It closes the gap between two base exports.

- Every SoR transaction writes a journal record to an outbox table in the same transaction; CDC does not exist in SQL database in Fabric. The journal contains health data and is therefore kept behind Private Endpoints with a customer-managed key.
- Every 30 seconds, the relay writes the records in blocks to two ZRS accounts, one each in the primary and the secondary region. A block only counts as transferred when both accounts confirm it; otherwise this is Sev 1.
- The accounts keep the blocks immutable for at least 35 days (WORM); after that, a lifecycle rule deletes them.
- The RPO equals the lag of the relay; whether it stays ≤ 5 min under load is shown by the load test [open].
- GZRS with Geo Priority Replication is not sufficient: according to Learn, the Last Sync Time of at most 15 minutes applies only 99.0 % of the time; this misses A5.

**Base export [assumption].** Every day, a job creates a copy of the database in the workspace "SoR" via PITR, exports it with SqlPackage as `.bacpac` to an account in the secondary region and deletes the copy; three exports are retained. Load on the capacity, duration at 2.5 TB and the replication of the copy to OneLake are [open]. At 2.5 TB, the RTO of 4 hours is questionable; this is exit criterion 2 (section 7.7).

**Table T9 – Regional distribution in variant B** [assumption]

| Building block | Primary region | Secondary region | Switchover |
|---|---|---|---|
| SoR (SQL database in Fabric) | Workspace "SoR" on F32, backups ZRS | prepared workspace "SoR" on a small capacity | Scale the capacity to F32, import the base export, replay the journal (runbook 1 for B) |
| Event journal | ZRS account, WORM | ZRS account, WORM | none; every block is confirmed by both |
| Base export | – | ZRS account, three exports | Import on region switch |
| Deadline mirror | Storage table, ZRS | Storage table, ZRS | none; active-active |
| Integrity anchor | Azure Confidential Ledger | Replica in the paired region, cannot be switched off according to Learn | Behaviour in a region outage [open]; reconciliation after the switch |
| Deadline watch | Jobs for the regular path, backstop and deadline export | Secondary delivery from the deadline mirror | no switchover needed |
| Analytics capacity F64 | Workspaces "Integration", "Analytics" and "Operations" | no capacity | rebuild after the switch; analysis waits (D5) |
| other building blocks | as in [T8](../../production-architecture/target-architecture.md) | as in [T8](../../production-architecture/target-architecture.md) | as in [T8](../../production-architecture/target-architecture.md) |

**Runbook 1 for variant B** [assumption]. The trigger is a failure of the primary region, the SoR capacity or the database.

1. Detect and decide: Sev 0 from the probe or the secondary delivery; the on-call team checks Service Health and decides on the switchover together with RA/PRRC.
2. Capacity: scale the secondary capacity to F32; the workspace "SoR" is prepared.
3. Service Bus: promotion of the geo-replica.
4. Storage: unplanned failover of the RA-GZRS accounts, reactivate GZRS, create a new working account.
5. Database: import the latest base export and replay the event journal from its point in time.
6. Reconciliation: chain heads against the WORM storage and Confidential Ledger, deadlines against the deadline mirror, intakes against their sources and the intake buffer.
7. Scale up the applications; the connection string comes from Key Vault; switch the entry points; in a longer outage, switch over the Sentinel workspace.
8. The relay reschedules the deadline messages and reconciles the deadline mirror.
9. Clarify reports in state UNKNOWN via GET (runbook 3), then switch on the EUDAMED gateway.
10. Start up the agent platform in standby; rebuild replication, shortcuts and analysis; create a new base export; write an entry about the region switch to the Confidential Ledger.
11. Switch back as planned in a maintenance window.

The secondary delivery raises alarms throughout the entire switchover; RA/PRRC additionally have the deadline export.

**Loss of the key.** If only the customer-managed key is unreachable (section 7.6), Cohors does not switch region at first. The on-call team restores key access and revalidates the CMK manually; according to Learn, this applies to all SQL databases of the workspace. It then reconciles as in step 6 and clarifies reports in state UNKNOWN (runbook 3) [assumption]. Whether the database heals itself within 30 minutes when access returns is described inconsistently by the Learn pages ([section 9](../../production-architecture/ga-preview-status.md)). If access returns later, according to Learn recovery can take a long time depending on the size of the database; if it threatens to exceed the RTO of 4 h, the on-call team decides on the switch as in step 1.

**Exercise.** Every six months the region switch as in A ([section 6.5](../../production-architecture/target-architecture.md)), plus two restore tests every quarter: PITR into the workspace "SoR" with a check and subsequent deletion of the copy; import of the base export with replay of the journal into an isolated workspace in the secondary region with the same protective measures as in production. Measured are RPO, RTO per step (total ≤ 4 h), alarm delay and duration of the import. The results are evidence for NIS2 ([section 4.6](../../production-architecture/operations-and-validation.md)).

**Archive concept [open].** The database holds 4 TB ([section 5.5](../../production-architecture/sizing-and-costs.md)). After 15 years the SoR occupies about 63 %, reaches 80 % in year 19 and the limit in year 23 ([table T5](../../production-architecture/sizing-and-costs.md)). The options are an archive database per period or a signed export (Parquet with hash and signature) to the WORM storage. Retention under MDR Art. 10(8) applies to both routes. The decision and the test take place before the start of production; this is exit criterion 5.

## 7.6 Scaling and operations

- **Growth.** After 15 years the SoR holds 2,517.7 GB, about 63 % of the maximum size of 4 TB ([table T5](../../production-architecture/sizing-and-costs.md)); archive concept in section 7.5.
- **Compute.** F32 corresponds to about 12.26 vCores; according to Learn, the database scales automatically up to 32 vCores ([section 5.6](../../production-architecture/sizing-and-costs.md)). The vCore limit per database is in preview and is not used. Sustained overload leads to F64 via runbook 2. Probe and backstop prevent the automatic pause after 15 minutes; the capacity is therefore billed continuously ([table T6](../../production-architecture/sizing-and-costs.md)). Cohors avoids frequent rescaling, as Learn recommends.
- **Replication to OneLake.** According to Learn, it is always active and pauses with the database. Restrictions according to Learn: computed columns are skipped; the types image, text, ntext, xml, rowversion, sql_variant, user-defined types, geometry, geography and hierarchyid are not supported; `datetime2(7)` loses the seventh decimal place; a primary key of type `datetime2(7)`, `datetimeoffset(7)` or `time(7)` prevents the replication of the table; LOBs over 1 MB are truncated; rules apply to column names. The analysis schema therefore follows the same rules as in A ([section 6.6](../../production-architecture/target-architecture.md)) and uses `datetime2(6)`. Replication is monitored via the "Replication" tab, the DMVs `sys.dm_change_feed_log_scan_sessions` and `sys.dm_change_feed_errors`, and `sp_help_change_feed`; errors are Sev 2 and are handled through runbook 9.
- **Customer-managed key.** The workspace "SoR" uses a customer-managed key: RSA-HSM with 2048 bits in the vault "Platform" ([section 4](../../production-architecture/shared-building-blocks.md), key management) [assumption]. According to Learn, 2048 and 3072 bits are permitted for SQL database in Fabric. According to Learn, the database is no longer accessible about 10 minutes after the loss of the key; read and write access to the workspace fails within 60 minutes after the revocation. In a failover of the Fabric region, such workspaces are read-only according to Learn. The Learn pages describe inconsistently how CMK and TDE of the database interact [open]. After key access has been restored, the on-call team revalidates the CMK manually (runbook 1 for B, section 7.5).
- **Access to the vault.** According to the CMK page of Fabric, Fabric reaches the vault "Platform" via the exception "Allow Trusted Microsoft Services to bypass this firewall" ([section 4](../../production-architecture/shared-building-blocks.md), key management). However, the list of trusted services of Key Vault does not name Fabric, and according to Learn the firewall blocks unlisted services even with this exception. A test before the migration clarifies this [open]; if it fails, the security organisation decides whether B is operated without CMK ([section 9](../../production-architecture/ga-preview-status.md)).
- **Audit.** According to Learn, the logs are in the folder `Audit/sqldbauditlogs/` in OneLake; a job exports them hourly to the WORM storage and to Log Analytics (section 7.3).
- **Jobs instead of SQL Agent.** SQL Agent and CDC are not available in SQL database in Fabric. The anchor job, check job, base export and audit export therefore run as Container Apps Jobs.
- **Monitoring.** According to Learn, Workspace Monitoring is in preview, not available in Germany West Central and not supported with Workspace Private Link. Monitoring of the SoR therefore relies on the probe, Capacity Overview Events and the DMVs ([section 4.3](../../production-architecture/monitoring.md)). How the Capacity Metrics App can be used under tenant-level Private Link is [open].
- **Soft delete.** According to Learn, OneLake keeps deleted files for 7 days by default (configurable from 1 to 365). This is no protection against modification; the WORM storage and Confidential Ledger provide that.

## 7.7 Risks and exit criteria

| Risk | Effect | Measure |
|---|---|---|
| No ledger in SQL database in Fabric | The database layer of the evidence from ADR-004 is missing | four layers with an external anchor (section 7.3); exit criterion 1 |
| No geo-replication | RPO and RTO depend on the journal and the base export | Event journal, daily base export, exercises (section 7.5); exit criterion 2 |
| Deletion of workspace or database | Database and audit logs are gone | Delete permissions only via PIM with approval, alert on deletion events, runbook 1 for B |
| Throttling of the SoR capacity | Intakes and case processing delayed or rejected | seven measures from section 7.3; exit criterion 4 |
| Microsoft changes the throttling rules | Thresholds and load test lose their basis | Early warning, Overage, load test after every change to the rules |
| Workspace Private Link for SQL database only in preview | B needs tenant-level Private Link | Exit criterion 3 |
| Blocking of public access applies to the whole tenant | other Fabric uses in the tenant lose features | documented decision of tenant administration [open]; exit criterion 3 |
| Limit of 4 TB | SoR grows beyond the limit | Archive concept (section 7.5); exit criterion 5 |
| Public endpoint of Confidential Ledger | Exception to "no public access" | only hash values, FQDN rules, check of the nodes; approval by the security organisation [open]; exit criterion 3 |
| Confidential Ledger not reachable | Anchors missing for the outage period | Anchor job catches up, chain heads in the WORM storage, Sev 2 after 15 minutes [assumption] |
| Deadline mirror deviates from the SoR | wrong or missing secondary delivery | Reconciliation every 5 minutes by the backstop, Sev 1 on deviation |
| Base export puts load on the capacity | Throttling caused by the export | Export at times of low load; measurement in the load test [open] |
| Git integration under Private Link | Deployment not possible | REST API and dacpac as fallback |
| Replication to OneLake pauses or excludes columns | Analysis stale or incomplete | Freshness contract, runbook 9, analysis schema according to section 7.6 |
| Complete replica of the SoR in OneLake | Health data outside the database | Access to the workspace "SoR" restricted, analysis only via shortcuts to the analysis schema; exclusion of individual tables [open] |
| Loss of the customer-managed key | Database not accessible after about 10 minutes | Key with purge protection, alert on key events, runbook 1 for B with manual revalidation (section 7.5) |
| Features missing in a region | Disaster recovery or Spark incomplete | Region choice (A3) with checklist [open] |
| Capacity Metrics App without Private Link | Capacity analysis restricted | Capacity Overview Events in the Eventhouse, probe [open] |

**Exit criteria.** Variant B goes into production only when all six criteria are met and accepted with evidence:

1. **Tamper evidence validated.** QA and an external review confirm that the four layers from section 7.3 meet the requirements from ADR-004, or Learn lists the ledger for SQL database in Fabric as GA.
2. **Disaster recovery demonstrated.** RPO ≤ 5 min and RTO ≤ 4 h are achieved in an exercise with a production-like data volume, or Learn lists geo-replication for SQL database in Fabric as GA.
3. **Network isolation with GA features.** Workspace Private Link for SQL database is GA, or tenant administration has decided on tenant-level Private Link with "Block Public Internet Access" and documented the decision. In addition, the security organisation has approved access to the public endpoint of Azure Confidential Ledger (section 7.4).
4. **Load test under throttling passed.** In all three stages, every deadline alarm arrives at most 1 minute after the threshold is reached ([section 4.6](../../production-architecture/operations-and-validation.md)).
5. **Archive concept decided and tested** (section 7.5).
6. **Deadline path independent.** Exercises show that deadline alarms depend neither on the capacity nor on the region switch.

**Open in this section** (collected in [section 10](../../production-architecture/open-points.md)):

- Azure SQL Database as a mirroring source under tenant-level Private Link.
- Exclusion of individual tables from replication to OneLake.
- Effect of scaling on ongoing throttling.
- Decision on tenant-level Private Link with "Block Public Internet Access".
- Approval of the public endpoint of Azure Confidential Ledger by the security organisation.
- Behaviour of Azure Confidential Ledger in a region outage.
- Git integration under Private Link with public access blocked.
- Size of the secondary capacity.
- RPO of the event journal under load.
- Load, duration and replication of the base export at 2.5 TB.
- OneLake disaster recovery for the analytics capacity.
- Interaction of CMK and TDE in SQL database in Fabric.
- Access from Fabric to the vault "Platform" via the exception for trusted Microsoft services.
- Capacity Metrics App under tenant-level Private Link.
- Archive concept.
- Region (A3), including Data Engineering in the home region of the tenant.

## Related

- [Archive overview: rejected design variant Fabric only](README.md)
- [ADR-013: Azure SQL stays the system of record in production; Fabric serves analysis](../../decisions/ADR-013-azure-sql-as-production-system-of-record.md)
- [Production target architecture (variant A): Azure SQL as system of record, Fabric for analysis](../../production-architecture/target-architecture.md)
- [Comparison and recommendation](comparison-and-recommendation.md)
- [Sizing, scaling and costs](../../production-architecture/sizing-and-costs.md)
- [Integration via OneLake](../../production-architecture/onelake-integration.md)
- [Open points](../../production-architecture/open-points.md)
- [ADR-005: Fabric and OneLake as the extension layer for external systems](../../decisions/ADR-005-fabric-onelake-extension.md)
