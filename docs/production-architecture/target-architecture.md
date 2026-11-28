# Production target architecture: Azure SQL as system of record, Fabric for analysis

> **Phase:** Production (target) · **Status:** Adopted concept, not implemented · **As of:** 2026-11-28 · **Part of:** [production architecture concept](README.md), section 6

## What this page answers

- How is the production target architecture built, and which data flows connect the portal, the system of record, the agents, EUDAMED and Fabric?
- How does the production target architecture make PMS records tamper-evident?
- How do deadline alarms stay on time when the system of record or the primary region fails, and how does the switchover to the secondary region work?
- How does the production target architecture scale, and which risks remain?
- How do the agents access data, and which conditions must be met before go-live?

## 6.1 Scope and principles

The production target architecture builds out option 1 of [ADR-005](../decisions/ADR-005-fabric-onelake-extension.md) for production: Azure SQL is the system of record, Fabric serves analysis ([ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md)). SQL Ledger provides the tamper evidence ([ADR-014](../decisions/ADR-014-sql-ledger-for-tamper-evidence.md)).

- **System of record.** Azure SQL Database Hyperscale holds the case file, deadline clock, outbox, audit and alarm log. Only the core services of the application (portal and API, case worker, deadline watch, relay and gateway) may write to it, never an agent.
- **Agents deliver, the worker takes over.** Agents return structured results; the case worker validates them against the JSON schema and writes them to the SoR ([ADR-002](../decisions/ADR-002-orchestration.md)).
- **Fabric only reads (ADR-005, D4 and D5).** A pseudonymised analysis schema is mirrored (section 6.6); nothing writes back from Fabric to the SoR. If Fabric fails, case processing continues, with the data as-of time labelled.
- **One active region.** The SoR has exactly one writable primary replica. The production target architecture therefore works active-passive: the secondary region holds the replicas, a standby environment and the secondary delivery of the deadline alarms (section 6.5).

## 6.2 Architecture and data flows

![Production target architecture, overview with data flows 1 to 11: Application Gateway with WAF and portal, system of record in Azure SQL Database Hyperscale, case worker with the Data MCP in stage 1 (called only by the worker, reads only Gold), agents behind API Management, deadline watch, EUDAMED gateway and mirroring to Fabric; flow 4 splits into the decision track (context snapshot with SHA-256) and the investigation track (Gold, read only, through the Data MCP)](diagrams/02-target-overview.png)

*Diagram 02 – Production target architecture, overview with data flows 1 to 11; flow 4 comprises the decision track and the investigation track through the Data MCP (stage 1). Source: [02-target-overview.drawio](diagrams/02-target-overview.drawio), [SVG](diagrams/02-target-overview.svg).*

| No. | Flow | Content |
|---|---|---|
| 1 | Users → Application Gateway with WAF → portal | HTTPS. Reporters come in over the internet, business units via ExpressRoute and a private listener (section 6.4) |
| 2 | Portal → SoR | Intake with receipt time and awareness date. The same transaction creates the deadline clock, the deadlines and the outbox entries for the deadline thresholds (section 6.5). Requests for missing information run in parallel and do not stop any deadline (MDR Art. 87(6) and (7)) |
| 3 | Portal → Service Bus → case worker | Case event and task; KEDA scales the workers by queue length ([section 5.2](sizing-and-costs.md)) |
| 4 | Gold → case worker | Decision track: the worker reads materialized Gold via the SQL analytics endpoint in user identity mode and stores the context as a snapshot with SHA-256 in the case file ([section 4.1](onelake-integration.md)). Investigation track: the correlation, risk and PSUR agents query Gold through the Data MCP; the worker adopts only evidence whose query ID, hash and data state it has checked ([section 12.2](data-and-identity-change-concept.md)). Case rate context: the worker computes it at assessment time with `stats.py`, counting the signals on the SoR and reading the exposure from Gold, whose data state it checks (DI13, [section 4.1](onelake-integration.md)) |
| 5 | Case worker and Data MCP → API Management | AI gateway with token limits; route for the Prompt Shields calls of the worker and the Data MCP, which evaluate the results themselves; `llm-content-safety` only as an additional layer ([section 4.4](llm-security.md), O37) |
| 6 | API Management → Agent Service → Foundry Models | Nine agents, each with its own Entra Agent ID; the calls of `medical_assessment` and `medical_reconciliation` run through Chat Completions without tools and carry no Agent ID until a model for these stages passes the evaluation gate on the Responses API ([section 4.2](identity-and-agent-365.md)); models as Data Zone Standard (EU); threads in Cosmos DB; the knowledge index in AI Search is read only by the case worker, through function tools ([section 12.7](data-and-identity-change-concept.md)) |
| 7 | Case worker ↔ SoR | Validated results with Agent ID, model and prompt version and trace ID; hash chain and ledger (section 6.3) |
| 8 | Business units ↔ portal | Medical assessment, RA decision, four-eyes approval by the PRRC ([ADR-003](../decisions/ADR-003-human-in-the-loop.md)) |
| 9 | SoR ↔ EUDAMED gateway | Outbox via relay and Service Bus, acknowledgements back into the SoR, evidence into WORM storage; today MIR to the NCA, target route AS4 to EUDAMED ([section 4.5](eudamed-integration.md)) |
| 10 | SoR → Fabric | Mirroring into a mirrored database, lakehouse Bronze to Gold; Gold materialized with the one metrics engine ([ADR-012](../decisions/ADR-012-one-metrics-engine-in-gold.md)); semantic model "Trend Art. 88" on Direct Lake on OneLake; Data Agent for exploration by the business units only ([section 4.1](onelake-integration.md)) |
| 11 | Deadline watch | Scheduled deadline messages from Service Bus, check against the SoR, alarm log; escalation via portal, Teams and e-mail (section 6.5) |

PLM, ERP and satellite systems deliver to OneLake via mirroring, shortcuts and pipelines ([section 4.1](onelake-integration.md)). The cross-cutting services in the bottom bar of the diagram are described in sections [4.2](identity-and-agent-365.md) to [4.4](llm-security.md). A correlation ID links every step from the signal to the EUDAMED acknowledgement ([section 4.3](monitoring.md)).

## 6.3 Tamper evidence

[ADR-004](../decisions/ADR-004-ledger-architecture.md) requires tamper-evident PMS records. The production target architecture protects them in three layers, with SQL Ledger in the database ([ADR-014](../decisions/ADR-014-sql-ledger-for-tamper-evidence.md)):

| Layer | Mechanism | Verification |
|---|---|---|
| Database | Ledger (GA†; to be confirmed on Hyperscale in the acceptance test [open]). Append-only ledger tables for events (intake, decision, approval, send attempt, acknowledgement, alarm log), updatable ledger tables for the current state. Automatic digests, according to Learn every 30 seconds if transactions occurred, go to the container `sqldbledgerdigests` of an RA-GZRS account with a locked immutability policy | `sp_verify_database_ledger_from_digest_storage` according to the rotating verification plan (below) and after every failover and every restore |
| Application | Hash chain per case file over all events, including the hashes of context snapshots and report evidence. The chain heads are signed with an HSM-protected EC key P-384 (ES384) in the region's "Signing" vault ([section 4](shared-building-blocks.md), key management); the key ID with version is stored with each signature. Chain heads and signatures are kept in a ledger table and in WORM storage, the public keys of all versions also in WORM storage [assumption] | Daily reconciliation of the chain heads in the SoR with WORM storage and verification of the signatures against the archived public keys |
| Evidence store | Report, approval hash, acknowledgements and dispatch records in WORM storage, at least 15 years ([section 4.5](eudamed-integration.md)) | Hash check on reading and in the annual restore exercise ([section 4.6](operations-and-validation.md)) |

- **Signing key [assumption].** Each region signs with its own key; verification knows the public keys of both regions. Learn recommends performing public-key operations such as verification locally; verification is therefore done against the archived public keys, not via Key Vault. The key is rotated annually; an old version is deactivated only once its public key is in WORM storage. In the event of compromise, runbook 5 applies ([section 4.6](operations-and-validation.md)): the chain heads since the suspected time, if in doubt since the key was created, are checked against WORM storage and the ledger digests and re-signed with the new key; the new signatures are additionally stored in WORM storage.
- **Check fails.** Runbook 10 and immediate notification of RA/PRRC; the deadlines keep running.
- **Failover and restore.** Geo-replication is asynchronous. According to Learn, data not yet replicated are lost after a geographic failover, and the ledger issues automatic digests only for data already replicated to the geo-secondary, so that no digest refers to data that can be lost. According to Learn, both servers of the failover group write to the same digest path; both managed identities need Storage Blob Data Contributor for this. A restore creates a new incarnation of the database; according to Learn, the digests of every incarnation are kept, and the verification uses all relevant digests across the incarnations.
- **Azure Confidential Ledger only after approval.** According to Learn, Azure Confidential Ledger can be the storage location of the digests, and the location can be changed during the lifecycle of the ledger tables, for example from immutable storage to Azure Confidential Ledger. The Learn pages on Azure Confidential Ledger and on Private Link checked on 2026-11-28 name no Private Link for the service. The production target architecture therefore uses it only if the security organisation approves access to its public endpoint (O41); the digests then go there. Until then, they stay in the immutable storage ([ADR-014](../decisions/ADR-014-sql-ledger-for-tamper-evidence.md), item 2).
- **Digest storage and verification.** A check job inspects `digest_locations`, as Learn recommends, and confirms that no privileged user has moved the digest storage to a location without a configured and locked immutability policy. Alerts fire on failed digest uploads and when the number of successful uploads drops to zero, because Learn does not count explicitly disabled uploads as failures. According to Learn, the verification recomputes the hashes of all rows, is resource-intensive for databases with large amounts of data and can be restricted to individual ledger tables or a subset. A rotating verification plan therefore checks the ledger tables in turn, outside peak load or in a maintenance window. The verification after every failover and every restore stays ([ADR-014](../decisions/ADR-014-sql-ledger-for-tamper-evidence.md), item 4).
- **Deletability [assumption].** According to Learn, the history of ledger tables cannot be deleted. Free texts with personal data are therefore kept outside the ledger tables in normal or temporal tables; the ledger contains only their hashes. Deletions after the retention period expires affect only these tables.
- **Fallback.** If the acceptance test does not confirm the ledger on Hyperscale (section 6.9), the hash chain carries the evidence alone: signed chain heads in WORM storage, anchored in Azure Confidential Ledger only after the approval (O41). The daily check then recomputes the chain from the event rows outside peak load, every chain link contains a hash of the current state of the case file, and the audit raises alerts on disabled triggers, ALTER and TRUNCATE. An anchor job for Azure Confidential Ledger is idempotent and uses the default flow: the ledger returns the transaction ID at once, and the job polls its status until it is Committed. ADR-013 and ADR-014 are then revisited ([ADR-014](../decisions/ADR-014-sql-ledger-for-tamper-evidence.md), items 3 and 5).

## 6.4 Network

![Production target architecture, network: hub-and-spoke per region with VNet Gateway, Azure Firewall Premium and Azure Bastion in the hub, Application Gateway with WAF as the only public entry point, and application, agent and data services behind Private Endpoints in the spoke; the Data MCP has its own subnet snet-aca-mcp, receives tool calls from the case worker, reaches Prompt Shields through API Management and reads Gold over the Private Endpoints and Workspace Private Link; both regions built the same way](diagrams/03-target-network.png)

*Diagram 03 – Production target architecture, network with the Data MCP in its own subnet; both regions are built the same way. Source: [03-target-network.drawio](diagrams/03-target-network.drawio), [SVG](diagrams/03-target-network.svg).*

- **Hub-and-spoke per region.** The hub contains the VNet Gateway for ExpressRoute and VPN, Azure Firewall Premium, DNS Private Resolver, Azure Bastion (administration only via PIM) and DDoS protection. The spoke has one subnet each for Application Gateway, API Management, Container Apps, the Data MCP (`snet-aca-mcp`: its own Container Apps environment with internal ingress only, delegated to Container Apps; [section 12.3](data-and-identity-change-concept.md)), the Agent Service (own VNet, delegated), Private Endpoints and the VNet Data Gateway. The address ranges come from the landing zone.
- **Ingress.** Application Gateway with WAF is the only public entry point. Business units reach the portal via ExpressRoute and a private listener (A12). API Management Premium v2 is injected into the VNet.
- **Data PaaS private only.** All data PaaS services are connected via Private Endpoints, and their public access is disabled: Azure SQL (access via the read-write listener of the failover group, one Private Endpoint per region), Service Bus (Private Endpoint and DNS zone per region), Storage, Key Vault, Foundry and Content Safety, AI Search, Cosmos DB and Azure Monitor via AMPLS.
- **Egress.** Outbound traffic runs through the firewall (default route), including Entra, Microsoft 365, Agent 365 and the AS4 connection to EUDAMED with mTLS.
- **VNet Data Gateway (GA†).** It runs in its own subnet and mirrors the SoR via the SoR's Private Endpoint and the listener of the failover group. According to Learn, the gateway runs in the region of its VNet. Its metadata (name, data sources, encrypted credentials) are always stored in the home region of the tenant; the region, subscription and resource group of the VNet cannot be changed afterwards. A second gateway in the secondary region is planned [assumption]. Whether the mirroring connection can be switched over to it after a failover is [open]; the region switch exercise will show this.
- **Workspaces in Fabric [assumption].**
  - **"Integration":** Mirrored Database, Lakehouses, Notebooks, Pipelines, Copy Jobs and Dataflow Gen2 (CI/CD); Workspace Private Link (GA†) with restricted inbound access and Outbound Access Protection (GA†). According to Learn, dataflows under Workspace Private Link need a connection via the VNet Data Gateway, also for the destination (as of 2026-11-24).
  - **"Analytics":** semantic model, reports and Data Agent. According to Learn, semantic models and reports do not support Workspace Private Link. This workspace therefore has no Workspace Private Link and contains only pseudonymised or aggregated Gold data; access only with Entra ID and Conditional Access. The semantic model uses Direct Lake on OneLake and reads Gold of the "Integration" workspace through a shortcut; whether this works under Workspace Private Link of the "Integration" workspace is [open] (O79, replaces O28; [section 12.6](data-and-identity-change-concept.md)).
  - **"Operations":** Eventstream and Eventhouse for capacity events, operational data only, without Workspace Private Link and without Outbound Access Protection ([section 4.3](monitoring.md)).
- **Further Fabric points.** Trusted Workspace Access (GA) reaches ADLS accounts behind a firewall. NSP and the autoscaling of the gateway are in preview and are not used. According to Learn, Workspace Private Link does not protect the admin APIs; they are secured via Conditional Access and PIM [assumption]. Deployment Pipelines are not supported under Workspace Private Link; deployment is done via the Git integration and fabric-cicd [assumption]. An On-premises Data Gateway is possible because the production target architecture does not require tenant-level Private Link; it serves only local data stores ([section 4.1](onelake-integration.md)).
- **Global services.** Entra, Microsoft 365 and Agent 365 are global services; they are reached via the firewall.

## 6.5 Disaster recovery, region outage and deadlines

The targets are RPO ≤ 5 min and RTO ≤ 4 h for the SoR (A5), and deadline alarms at most 1 minute after the threshold is reached, even if the SoR or the primary region fails ([section 2.4](requirements-and-assumptions.md)). No step in this section stops a deadline. The secondary region is the paired region of the primary region because GZRS storage replicates there [assumption]; which services are available there is clarified by A3 [open].

**Regular path of the deadline alarms [assumption].** It runs in the primary region.

1. The SoR transaction that creates a case or changes its report type writes one outbox entry of type "deadline threshold" per threshold (50, 75, 90 and 100 %): case ID, report type, awareness date, threshold, due time and version. If the report type changes under the rules of [ADR-007](../decisions/ADR-007-deadline-clock.md), a new version is created. If a threshold already lies in the past at intake, it is delivered and its alarm raised immediately.
2. The relay schedules the entry as a scheduled message in Service Bus: `ScheduledEnqueueTimeUtc` is the due time minus 2 minutes, and the MessageId is composed of case ID, threshold and version. The lead time covers the polling interval of the scaling rule (30 seconds according to Learn) and the start of the job.
3. An event-driven Container Apps job receives the message and checks the case in the SoR: open, version current, no alarm yet for the threshold. It waits until the due time and raises the alarm via portal, Teams and e-mail (Microsoft Graph), from 75 % also to the PRRC. The alarm states case ID, report type, threshold and end of the deadline, but no health data.
4. The job writes the alarm log in the SoR and discards outdated versions. It is idempotent: each threshold and version is logged only once. If the SoR cannot be read, it raises the alarm anyway, labelled "status not verifiable".
5. A scheduled job runs every minute and sends the heartbeat ([section 4.3](monitoring.md)). Every 5 minutes it runs the backstop query: for thresholds that have been reached but not logged, it raises the alarm immediately, reports an incident and reschedules missing messages. Every hour it writes the deadline export ([section 4.6](operations-and-validation.md)).
6. The load test demonstrates that every deadline alarm arrives at most 1 minute after the threshold is reached ([section 4.6](operations-and-validation.md)).

**Secondary delivery from the secondary region [assumption].** It covers an outage of the primary region.

- A permanently running Container App with one replica checks the open deadlines in the secondary region every 10 seconds.
- It reads the geo-replica via the secondary server's own name with `ApplicationIntent=ReadOnly` and via the Private Endpoint of its region, not via the listener of the failover group. It uses the same deadline clock library as the deadline watch.
- For every threshold that has been reached for at least 40 seconds and has no entry in the alarm log in the replica, it raises the alarm via Teams and e-mail. The alarm is labelled "Secondary delivery, data as of …" with the time of the latest replicated probe row. With a replication lag of more than 40 seconds, Cohors accepts duplicate alarms.
- It logs its alarms in a storage table in the secondary region; after a failover, the backstop query transfers them into the SoR.
- If the latest replicated probe row is older than 2 minutes, it reports Sev 0 "SoR or replication disrupted". The on-call team checks Service Health and decides on runbook 1.
- Its own heartbeat goes to Application Insights in the secondary region; if it is missing, that is Sev 1.
- If only the primary region fails, RA/PRRC read the deadline export via the readable secondary endpoint of RA-GZRS. Against an outage of both regions, only a copy of the deadline export outside Azure helps [open]; it contains no health data.

**Critical transactions.**

- Intake, approval, acknowledgement and send attempt call `sp_wait_for_database_copy_sync` after the commit, with an application timeout [assumption]. According to Learn, the procedure waits until the last committed transaction has been hardened in the log of the geo-replica; it applies per geo-replication link and can cause a noticeable delay. According to Learn, Hyperscale supports geo-replication and failover groups; whether the procedure works there as described will be shown by the acceptance test [open].
- If the timeout expires, the application confirms anyway, labels the operation "geo confirmation pending" and counts it. Deadlines are never delayed by this.
- A replication lag of more than 60 seconds (`replication_lag_sec` in `sys.dm_geo_replication_link_status`) is Sev 1 [assumption].
- After a forced failover, runbook 1 reconciles the intake records with their sources: mailbox, sent confirmations of receipt and partner interfaces. A lost intake record is recorded again with the earliest documented awareness date, under the four-eyes principle.

**Service Bus.** Geo-replication (GA†) runs asynchronously with a maximum lag [assumption]; according to Learn, the synchronous mode would have RPO 0 but couples the regions. After every promotion, the relay reschedules all open deadline messages from the SoR and resends unconfirmed outbox entries. Duplicate deadline messages are caught by the idempotency of the deadline watch, duplicate reports by the inbox of the gateway and the unique keys in the SoR ([section 4.5](eudamed-integration.md)). This way the deadline path does not depend on whether scheduled messages are replicated; Learn does not describe this [open].

**Zone redundancy in the primary region.** A zone outage does not trigger a region switchover. According to Learn, the following are zone-redundant: Hyperscale (only at creation, with at least one HA replica and zone-redundant backup), Container Apps (at creation, with a VNet and at least two replicas), Service Bus Premium (automatically), API Management Premium v2 (at creation, at least two units), Container Registry (by default) and Storage with ZRS or GZRS. Cosmos DB and Application Gateway run across availability zones [assumption].

**Table T8 – Regional distribution** [assumption]

| Building block | Primary region | Secondary region | Switchover |
|---|---|---|---|
| SoR (Hyperscale) | Primary replica and HA replica, zone-redundant | Readable geo-replica in the failover group | Customer-managed failover policy; forced failover in an outage. Afterwards set the PITR retention on the new primary replica; according to Learn, it is not replicated |
| Ledger digests | Container `sqldbledgerdigests`, RA-GZRS, locked | Shared path of both servers | None; behaviour if the digest storage fails [open] |
| Service Bus Premium | Primary namespace | Geo-replica | Promotion (according to Learn under 2 minutes plus DNS); then reschedule the deadline messages |
| Deadline watch | Jobs for the regular path, backstop and deadline export | Secondary delivery | No switchover needed |
| Portal and API, case worker, relay, probe | Active, zone-redundant | Same environment from the same IaC with 0 replicas | Scale up |
| EUDAMED gateway | Active | 0 replicas | Switch on only after the reconciliation; never active in both regions |
| Application Gateway, API Management | Active | Own instances at minimum size | DNS with short TTL or Traffic Manager [open] |
| Agent platform | Foundry Agent Service, AI Search, Cosmos DB | Foundry resource on standby, Data Zone Standard (EU) | Recreate the agents from version control; according to Learn at least 30 minutes, new IDs, threads are lost. AI Search in the secondary region [open]; Entra Agent IDs of the standby agents [open]. Cosmos DB with continuous backup |
| Key Vault | Vaults per domain ([section 4](shared-building-blocks.md), key management), zone-redundant | Own vaults with their own signing key; CMK, certificates and secrets via backup and restore (according to Learn only within the same subscription and geography; otherwise [open], A3) | None; the applications use the vaults of their region. During a prolonged region outage, Microsoft can initiate a failover, according to Learn probably only after a significant delay and only on a best-effort basis; afterwards the vault is read-only (reading, Sign, Verify, Wrap and Unwrap remain possible). Cohors does not rely on this |
| Container Registry | Premium, zone-redundant | Geo-replica | None |
| WORM storage, archive, deadline export | RA-GZRS | Readable secondary endpoint | Customer-managed unplanned failover; afterwards the account is LRS, re-enable GZRS; repeat policy changes made after the Last Sync Time |
| Working account (attachments) | Hot ZRS | – | Attachments not available during a region outage; new working account in the secondary region; GZRS for the working account [open] |
| Monitoring | Log Analytics, Application Insights, alerts, Action Group | Own workspace, Application Insights, alerts, Action Group | Workspace replication (GA†) for Sentinel, limitations below |
| Fabric | F64 capacity, workspaces | No capacity | Analysis waits (D5); second VNet Data Gateway; stop and start mirroring |
| AS4 access point | Operation as described in [section 4.5](eudamed-integration.md) | Reserve [open] | – |

Entra, Agent 365 and Microsoft 365 are global services and need no switchover.

**Workspace replication and Sentinel (according to Learn).** Sentinel is compatible with the switchover. Watchlists and threat intelligence data are refreshed every 12 days, the DNS switchover is manual, and at least 24 hours must pass after enabling. Application Insights is only partially compatible; data collection rules must be associated with the workspace endpoint. In the Europe region group, only France Central, Germany West Central, North Europe, UK South, West Europe and UK West can be the target, so not Sweden South (A3).

**Runbook 1** [assumption]. The trigger is an outage of the primary region or of the SoR.

1. Detect and decide: Sev 0 from the probe or the secondary delivery; the on-call team checks Service Health and decides on the switchover together with RA/PRRC.
2. Failover group: forced failover; set the PITR retention on the new primary replica.
3. Service Bus: promotion of the geo-replica.
4. Storage: unplanned failover of the RA-GZRS accounts, re-enable GZRS, create a new working account.
5. Scale up the applications and switch over the entry points; in a prolonged outage, switch over the Sentinel workspace.
6. The relay reschedules the deadline messages.
7. Reconciliation: reports in state UNKNOWN via GET (runbook 3), intake records with their sources, chain heads in the SoR against WORM storage, ledger verification.
8. Switch on the EUDAMED gateway.
9. Start up the standby agent platform, in parallel from step 5. Until then, the business units assess manually by urgency; the deadlines remain unchanged.
10. Stop and start mirroring (full reseed); until the freshness contract is met again, the data as-of time is labelled.
11. Planned switchback in a maintenance window.

The secondary delivery raises alarms throughout the entire switchover; RA/PRRC additionally have the deadline export.

**Exercise.** Every six months ([section 4.6](operations-and-validation.md)): the forced variant in pre-production, the planned variant in production with labelled synthetic cases. Measured are the alarm delay, RTO per step (total ≤ 4 h), RPO and replication lag, the number of reports in state UNKNOWN and the time until the agent standby is ready. The results are evidence for NIS2 ([section 4.6](operations-and-validation.md)).

## 6.6 Scaling and operations

- **Growth.** After 15 years, the SoR holds 2,517.7 GB ([table T5](sizing-and-costs.md)), about 2 % of the maximum size of Hyperscale (128 TB).
- **Compute.** 8 vCores per replica ([section 5.6](sizing-and-costs.md)). Hyperscale scales online; during the final switchover, connections drop, and the application retries with backoff. Read load goes with `ApplicationIntent=ReadOnly` to HA replicas (up to 4) or to named replicas (up to 30, in the same region) [assumption]. According to Learn, named replicas are not disconnected when the primary replica is scaled.
- **Analysis schema [assumption].** On every status change, the case worker writes a pseudonymised copy of the fields relevant for analysis into separate, normal tables of the SoR. Only these tables are mirrored; the case file, the ledger tables and the mapping of the pseudonyms stay in the SoR.
- **Mirroring.**
  - At most 1,000 tables per mirrored database.
  - According to Learn, the items that cannot be mirrored include history tables of ledger and temporal tables, Always Encrypted, in-memory tables, JSON and vector columns, computed columns and clustered columnstore indexes. `datetime2(7)` loses precision, and LOBs over 1 MB are truncated. The analysis schema therefore uses `datetime2(6)` and none of these features [assumption].
  - Row-level and column-level security, dynamic data masking and labels are not transferred. Pseudonymisation therefore happens before mirroring; in Fabric, OneLake security provides the protection.
  - DDL on a mirrored table reseeds it; schema changes run in maintenance windows. A reseed puts load on the CPU and IOPS of the SoR.
  - Long transactions hold up log truncation; an alert monitors log utilisation.
  - The lag is covered by the freshness contract of the data product "Case and report data" ([section 4.1](onelake-integration.md)).
- **Maintenance.** According to Learn, CHECKDB is not possible on Hyperscale; CHECKTABLE or CHECKFILEGROUP with TABLOCK run on a rolling basis [assumption]. If the primary and secondary regions do not form a pair, they get different maintenance windows. The ledger verification follows the rotating verification plan (section 6.3). Premium-series is only available in selected regions (A3).
- **Fabric.** The F64 analytics capacity carries mirroring, integration and analytics ([section 4.1](onelake-integration.md)). Throttling delays only analysis and serving; the deadline path does not depend on Fabric.

## 6.7 Risks

| Risk | Impact | Measure |
|---|---|---|
| Data loss during a forced failover | The last transactions are missing, including intake records | `sp_wait_for_database_copy_sync` for critical transactions; reconciliation of the intake records with their sources; alert on lag over 60 s |
| Ledger on Hyperscale not confirmed | Database layer of the tamper evidence is missing | Acceptance test (section 6.9); fallback hash chain (section 6.3); ADR-013 and ADR-014 are revisited |
| Digest storage not reachable | Digests are missing for the outage period [open] | RA-GZRS; alerts on failed digest uploads and when successful uploads drop to zero (section 6.3); a check job compares the latest digest with the latest ledger transaction [assumption]; hash chain as the second layer |
| Mirroring switched off or reseeded | Analysis and satellites out of date | Freshness contract, labelling (D5), runbook 9 |
| Row-level security, masking and labels are not mirrored | Data in OneLake without the protection of the SoR | Mirror only the pseudonymised analysis schema; OneLake security, Purview |
| Replication of scheduled messages not described | Deadline messages missing after a promotion | Rescheduling from the SoR after every promotion; backstop; secondary delivery |
| Agent standby takes at least 30 minutes, with new IDs | AI assessment delayed | Manual assessment by urgency, deadlines unchanged; Agent IDs on standby [open] |
| API Management Premium v2 without multi-region | Second instance needed | Own instance in the secondary region from the same IaC |
| Services or features are missing in the secondary region (premium-series, target of the workspace replication, models, home region of the gateway) or are in a different geography (restore of Key Vault) | Disaster recovery incomplete | Region selection (A3) with checklist [open] |
| Long transactions | Log grows, mirroring is delayed | Short transactions; alert on log utilisation |
| Duplicate alarms from the secondary delivery | Alarm fatigue | Label "Secondary delivery", counting, threshold of 40 s |
| Dropped connections during scaling | Errors in running requests | Retries with backoff, idempotent steps; named replicas for read load |
| Ledger history cannot be deleted | Conflict with deletion obligations after the retention period expires | Free texts with personal data outside the ledger tables, only hashes in the ledger (section 6.3) |

## 6.8 Data access of the agents and the semantic layer

- **No direct database access.** Agents never access databases directly and receive no permissions on the SoR, OneLake or the reporting route. Data access follows two tracks ([section 12.2](data-and-identity-change-concept.md)):
  - **Decision track.** What enters decisions, the case worker retrieves itself with read-only function tools (master data, time series, context snapshot from Gold), with its own managed identity and only within the scope of the current case; the pilot already works this way ([section 4.2](identity-and-agent-365.md)).
  - **Investigation track.** The agents with an analysis task (correlation, risk and criticality, PSUR) query Gold through the internal Data MCP with four typed read tools ([section 12.3](data-and-identity-change-concept.md)). Stage 1 runs through the case worker. Stage 2, in which Foundry Agent Service calls the Data MCP with the Agent ID of the agent and the Agent ID holds only an app role on the Data MCP, is the target path and is not released (O88).
  - **Not used.** Cohors does not use the Fabric IQ tool in Foundry Agent Service (Preview): according to Learn, data can leave the Azure compliance boundary, and Private Link support depends on the Fabric item type ([section 9](ga-preview-status.md)).
- **Context snapshot.** The case worker reads context via the SQL analytics endpoint in user identity mode, with its own identity and only from approved, materialized Gold tables. It stores source, object, revision or version, change time in the source, retrieval time, the result of the freshness check and a SHA-256 hash over the canonically serialised content in the case file; the hash goes into the tamper evidence (section 6.3, [section 4.1](onelake-integration.md)). Results of the Data MCP enter the case file only when the case worker adopts them by query ID; it verifies hash and data state and stores them as a snapshot in the same way ([section 12.3](data-and-identity-change-concept.md)).
- **Semantic layer.** The metrics under MDR Art. 88 are calculated exactly once, deterministically, in the metrics engine of the Gold layer ([ADR-012](../decisions/ADR-012-one-metrics-engine-in-gold.md)); the case worker, the Data MCP, the semantic model and the reports read the same metric tables. As the only exception, the case worker computes the case rate context of a case at assessment time with `stats.py`, from the signals in the SoR and the exposure in Gold (DI13, [section 12.5](data-and-identity-change-concept.md)). The semantic model runs on Direct Lake on OneLake and contains no business logic of its own. The agent only explains, and every result states the data as-of time of all inputs. The Fabric Data Agent serves business units for exploration only, on behalf of the signed-in person, read-only and outside the decision path; the case processing agents do not use it. The blinded verifier receives no OneLake context ([ADR-008](../decisions/ADR-008-blinded-verifier.md)).
- **Path into OneLake.** The pseudonymised analysis schema reaches OneLake through mirroring of the SoR (section 6.6). PLM, ERP and satellite systems deliver with the patterns from [section 4.1](onelake-integration.md); an On-premises Data Gateway is possible for local data stores (section 6.4).

## 6.9 Conditions before go-live and review

[ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md) makes this architecture the production target, and [ADR-014](../decisions/ADR-014-sql-ledger-for-tamper-evidence.md) chooses SQL Ledger for the tamper evidence. Conditions before go-live:

1. **Acceptance test "ledger on Hyperscale":** automatic digests and `sp_verify_database_ledger_from_digest_storage` (section 6.3). If it fails, the fallback from section 6.3 applies, the database layer of the tamper evidence is missing, and ADR-013 and ADR-014 are revisited.
2. **Acceptance test of `sp_wait_for_database_copy_sync`** for intake, approval, acknowledgement and send attempt (section 6.5).
3. **Region pair (A3)**, decided by the architecture board.

**Review.** The architecture board reviews ADR-013 and ADR-014 every six months [assumption] and whenever one of their revisit triggers occurs, among them Microsoft Learn listing ledger tables as supported in SQL database in Fabric, or the failover capabilities of SQL database in Fabric improving for this scenario ([ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md), "Revisit when"). The approval of the public endpoint of Azure Confidential Ledger (O41) changes only the storage location of the digests (section 6.3), not the decision.

**Decided separately.** The costs did not decide ([ADR-013](../decisions/ADR-013-azure-sql-as-production-system-of-record.md)); the costs of the production target architecture are in [section 5.7](sizing-and-costs.md). The region (A3), the operating location of the access point ([section 4.5](eudamed-integration.md)) and the licence requirements for Agent 365 ([section 4.2](identity-and-agent-365.md)) are decided separately.

**Rejected design variant.** ADR-013 rejected the design with SQL database in Fabric as the system of record (option 2 of ADR-005). Its description, the comparison and the migration path are archived [separately](../rejected-designs/fabric-only/README.md) and are no longer maintained.

**Open in this section** (collected in [section 10](open-points.md)):

- Ledger on Hyperscale and effect of `sp_wait_for_database_copy_sync` (acceptance test).
- Behaviour of the ledger if the digest storage fails.
- Approval of the public endpoint of Azure Confidential Ledger as the storage location of the digests (O41).
- Replication of scheduled messages in Service Bus geo-replication.
- Switchover of the entry points: DNS or Traffic Manager.
- AI Search in the secondary region; Entra Agent IDs of the standby agents.
- GZRS for the working account.
- Reserve for the AS4 access point.
- Direct Lake on OneLake from the "Analytics" workspace via a shortcut to Gold (O79).
- Mirroring via the second VNet Data Gateway after a failover.
- Copy of the deadline export outside Azure.
- Region (A3), including the secondary region and the target of the workspace replication, and the same geography for the Key Vault backup.

## Related

- [ADR-013: Azure SQL stays the system of record in production; Fabric serves analysis](../decisions/ADR-013-azure-sql-as-production-system-of-record.md)
- [ADR-014: SQL Ledger for tamper evidence in production](../decisions/ADR-014-sql-ledger-for-tamper-evidence.md)
- [Shared building blocks](shared-building-blocks.md)
- [Sizing, scaling and costs](sizing-and-costs.md)
- [Operations, environments and validation](operations-and-validation.md)
- [Data architecture of the pilot](../pilot/architecture/data-architecture.md)
- [Archive of the rejected design variant](../rejected-designs/fabric-only/README.md)
