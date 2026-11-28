# Extracts on variant B from the concept pages

> **Phase:** Rejected · **Status:** Rejected on 2026-11-27 · **As of:** 2026-11-28

> **Rejected design variant, not part of the production target architecture.** Passages on variant B from the pages of the [production architecture concept](../../production-architecture/README.md), removed from them on 2026-11-28 after [ADR-013](../../decisions/ADR-013-azure-sql-as-production-system-of-record.md) rejected the variant. Status: concept, not implemented and no longer maintained. As of 2026-11-27; see the [archive overview](README.md).

## What this page answers

- Which passages on variant B (Fabric only) did the other pages of the production architecture concept contain on 2026-11-27?
- From which page and section does each passage come?

Each passage is copied verbatim as it stood on 2026-11-27 and names its source page and section; only its links were adjusted to this folder. Table rows are shown with the header row of their table. A heading that ends in "before clause removal" shows a row or sentence as it stood before a clause on variant B was removed from it; the production page keeps the rest. Section, table and O-numbers refer to the concept of 2026-11-27. Links lead to the current pages, which describe the production target architecture only.

## Sections 1 and 2: requirements and assumptions

### Requirements scope of variant B

Source: [requirements-and-assumptions.md](../../production-architecture/requirements-and-assumptions.md), 1.2 Scope of the variants.

**Variant B** implements option 2 of ADR-005 ("Fabric as the system of record"). In this concept, "Fabric only" means: the **data platform** lies entirely in Microsoft Fabric. This includes the system of record, the integration of the enterprise systems, analysis, serving to satellite systems and the operational data of the data platform. Application, agent, integration, security and evidence services remain in place where Fabric has no equivalent GA service:

### Requirements building block integrity anchor

Source: [requirements-and-assumptions.md](../../production-architecture/requirements-and-assumptions.md), 1.2 Scope of the variants.

| Building block | Service in both variants | Why not in Fabric |
|---|---|---|
| Integrity anchor (B only) | Azure Confidential Ledger | SQL database in Fabric offers no ledger ([section 9](../../production-architecture/ga-preview-status.md)) |

### Requirements access target exception

Source: [requirements-and-assumptions.md](../../production-architecture/requirements-and-assumptions.md), 2.4 Non-functional targets [assumption].

| Target | Value | Remark |
|---|---|---|
| Access | No public access to data PaaS; MFA and Conditional Access for all persons; a separate identity per agent | Sections [4.2](../../production-architecture/identity-and-agent-365.md) and [4.4](../../production-architecture/llm-security.md); the only exception is Azure Confidential Ledger in variant B (hash values only, [section 7.4](variant-b-fabric-only.md)) |

### Requirements ADR adoption rows

Source: [requirements-and-assumptions.md](../../production-architecture/requirements-and-assumptions.md), 2.5 Architecture principles from the ADRs.

| ADR | Decision in the pilot | Adoption in production |
|---|---|---|
| ADR-004 | Tamper-evident ledger for PMS records | A: ledger, hash chain and digests; B: hash chain, Confidential Ledger and WORM |
| ADR-005 | Fabric and OneLake as the extension layer | A corresponds to option 1, B corresponds to option 2 |

## Section 3: system context

### System context S9 row

Source: [system-context.md](../../production-architecture/system-context.md), 3 System context.

| No. | Interface | Direction | Technology | Content |
|---|---|---|---|---|
| S9 | SoR – OneLake | outbound | A: mirroring; B: automatic replication of the SQL database | Case and report data for analysis and serving |

## Section 4: shared building blocks

### Shared building blocks intro paragraph

Source: [shared-building-blocks.md](../../production-architecture/shared-building-blocks.md), 4 Shared building blocks of both variants.

The building blocks in this section are the same in variants A and B. The variants differ only in the data layer: system of record, integrity anchor, connection of the SoR to OneLake, disaster recovery and network of the data layer (sections [6](../../production-architecture/target-architecture.md) and [7](variant-b-fabric-only.md)). A later migration from A to B therefore affects only this layer ([section 8.3](comparison-and-recommendation.md)).

### Shared building blocks evidence and network rows

Source: [shared-building-blocks.md](../../production-architecture/shared-building-blocks.md), 4 Shared building blocks of both variants.

| Building block | Service and design | Task |
|---|---|---|
| Attachments and evidence | Azure Blob Storage: attachments of open cases in a working account (Hot, ZRS), after case closure in an archive account (Cold, RA-GZRS), because lifecycle rules change only the access tier, not the redundancy; evidence in containers with a locked immutability policy (WORM, RA-GZRS) | Reports, acknowledgements, hashes, signed chain heads and the public signing keys; in A also the ledger digests, in B the receipts from Azure Confidential Ledger |
| Network | Hub-and-spoke per region: Azure Firewall Premium, ExpressRoute and VPN gateways (VPN as backup path), DNS Private Resolver, Azure Bastion, DDoS Network Protection; Private Endpoints for all data and AI services, except Azure Confidential Ledger in variant B, which offers no Private Link ([section 7.4](variant-b-fabric-only.md)) | Private application traffic, controlled egress via the firewall; differences of the data layer in sections [6.4](../../production-architecture/target-architecture.md) and [7.4](variant-b-fabric-only.md) |

### Shared building blocks Fabric CMK sentence

Source: [shared-building-blocks.md](../../production-architecture/shared-building-blocks.md), 4 Shared building blocks of both variants, paragraph Key management.

Fabric is missing from the list; its access to the CMK must be tested before the migration [open] ([section 7.6](variant-b-fabric-only.md)).

### OneLake gateway row

Source: [onelake-integration.md](../../production-architecture/onelake-integration.md), 4.1 Integration via OneLake, paragraph Ingestion patterns.

| Pattern | Suitable for | Properties | Status |
|---|---|---|---|
| VNet data gateway, on-premises data gateway | on-premises or privately connected sources | Default in A and B: VNet data gateway in a delegated subnet, managed by Fabric; it reaches on-premises sources via ExpressRoute, and the return path to Fabric runs through an internal Microsoft tunnel on the Azure backbone; 2 cores and 8 GB per instance, cluster for high availability. An on-premises data gateway cannot be registered with tenant-level Private Link; it would only be needed for shortcuts to on-premises storage and is omitted in B (sections [6.4](../../production-architecture/target-architecture.md) and [7.4](variant-b-fabric-only.md)) | GA† |

### OneLake capacity variant B sentence

Source: [onelake-integration.md](../../production-architecture/onelake-integration.md), 4.1 Integration via OneLake, paragraph Capacity and network.

In variant B, the SoR runs on an additional, dedicated capacity ([section 7.3](variant-b-fabric-only.md)).

### OneLake related link variant B

Source: [onelake-integration.md](../../production-architecture/onelake-integration.md), Related.

- [Variant B: Fabric-only solution](variant-b-fabric-only.md)

### Monitoring probe variant B sentence

Source: [monitoring.md](../../production-architecture/monitoring.md), 4.3 Monitoring, paragraph Availability and probe.

In variant B, it thereby also measures the SoR capacity ([section 7.3](variant-b-fabric-only.md)).

### EUDAMED SoR sentence

Source: [eudamed-integration.md](../../production-architecture/eudamed-integration.md), 4.5 EUDAMED integration.

The requirements apply to both variants; only the SoR differs (A: Azure SQL Database, B: SQL database in Fabric).

### EUDAMED outbox step 2

Source: [eudamed-integration.md](../../production-architecture/eudamed-integration.md), 4.5 EUDAMED integration, paragraph Outbox and inbox.

2. Report version, approval and outbox entry are created in one transaction in the SoR (A: Azure SQL Database; B: SQL database in Fabric).

### EUDAMED evidence hashes bullet

Source: [eudamed-integration.md](../../production-architecture/eudamed-integration.md), 4.5 EUDAMED integration, paragraph Evidence.

- The hashes are in the SoR (A: ledger tables with digests; B: hash chain with chain heads, anchored in Azure Confidential Ledger, [section 7.3](variant-b-fabric-only.md)).

### EUDAMED fallback routes bullet

Source: [eudamed-integration.md](../../production-architecture/eudamed-integration.md), 4.5 EUDAMED integration, paragraph Fallback routes.

- The fallback routes work from WORM storage and do not need the SoR (important for variant B, [section 7.3](variant-b-fabric-only.md)).

### Operations intro paragraph

Source: [operations-and-validation.md](../../production-architecture/operations-and-validation.md), 4.6 Operations, environments and validation.

This section applies to both variants. Whatever concerns only one variant, such as region outage and SoR capacity, is in sections [6.5](../../production-architecture/target-architecture.md), [7.3](variant-b-fabric-only.md) and [7.5](variant-b-fabric-only.md).

### Operations Git integration under tenant Private Link

Source: [operations-and-validation.md](../../production-architecture/operations-and-validation.md), 4.6 Operations, environments and validation, paragraph Change control and deployment.

Learn does not say whether Git integration works under tenant-level Private Link with public access blocked (variant B) [open].

### Operations database schema bullet

Source: [operations-and-validation.md](../../production-architecture/operations-and-validation.md), 4.6 Operations, environments and validation, paragraph Change control and deployment.

- **Database schema.** The schema is a SQL project (A: Azure SQL; B: SQL database in Fabric via Git integration). Changes follow the expand/contract pattern: first expand, then switch over, finally remove the old parts. The deadline clock and the deadline watch keep running throughout. If an update fails with SQL database in Fabric, it must be reverted by hand in source control; every schema change therefore runs in pre-production first.

### Operations runbook 2 row

Source: [operations-and-validation.md](../../production-architecture/operations-and-validation.md), 4.6 Operations, environments and validation, paragraph Runbooks.

| No. | Trigger | Key steps | Responsible | Section |
|---|---|---|---|---|
| 2 | Fabric capacity overloaded or throttled; capacity paused in production | Postpone background jobs, scale up (B: SoR capacity F32 → F64), resume a paused capacity, check freshness | On-call team, data team | [4.1](../../production-architecture/onelake-integration.md), [7.3](variant-b-fabric-only.md) |

### Operations load test variant B bullet

Source: [operations-and-validation.md](../../production-architecture/operations-and-validation.md), 4.6 Operations, environments and validation, paragraph Load test.

- **Variant B** is additionally tested under deliberate throttling of the SoR capacity; this is an exit criterion (sections [7.3](variant-b-fabric-only.md) and [7.7](variant-b-fabric-only.md)).

### Operations open point Git integration

Source: [operations-and-validation.md](../../production-architecture/operations-and-validation.md), 4.6 Operations, environments and validation, paragraph Open in this section.

- Support status of fabric-cicd; Git integration under tenant-level Private Link with public access blocked (variant B).

### Operations related link variant B

Source: [operations-and-validation.md](../../production-architecture/operations-and-validation.md), Related.

- [Variant B: Fabric-only solution](variant-b-fabric-only.md)

## Section 5: sizing, scaling and costs

### Sizing limits of the SoR

Source: [sizing-and-costs.md](../../production-architecture/sizing-and-costs.md), 5.5 Storage and retention.

- **Limits of the SoR.**
  - Variant B: SQL database in Fabric holds up to 4 TB. After 15 years with growth, 2,517.7 GB are occupied, about 63 % (calculated in decimal units).
  - From year 6, the SoR grows by 188.56 GB per year. 80 % of the 4 TB is reached in year 19, the limit in year 23.
  - Variant B therefore needs an archive concept ([section 7.5](variant-b-fabric-only.md)) [open].

### Sizing capacity SQL database in Fabric

Source: [sizing-and-costs.md](../../production-architecture/sizing-and-costs.md), 5.6 Capacity of the platform services.

**Design of the platform services**

| Building block | Design and behaviour |
|---|---|
| SQL database in Fabric (B, capacity F32) | 1 CU corresponds to 0.383 vCores, so F32 to about 12.26 vCores; the database scales automatically up to 32 vCores, and load above the capacity goes into smoothing. SQL load counts as interactive with 5 minutes of smoothing. Overload of up to 10 minutes is not throttled; from 10 to 60 minutes, interactive requests are delayed by 20 s, and from 60 minutes they are rejected; from 24 hours, the capacity also rejects background jobs (`CapacityLimitExceeded`). Up to 4 TB. The database pauses after 15 minutes without activity; the probe (every minute) and the backstop of the deadline watch (every 5 minutes) keep it active. Scaling up F32 → F64 follows runbook 2 ([section 4.6](../../production-architecture/operations-and-validation.md)). |

### Sizing table T6 rows

Source: [sizing-and-costs.md](../../production-architecture/sizing-and-costs.md), 5.7 Costs.

**Table T6 – Monthly list prices (pay-as-you-go, 730 h)**

| Group | Item | Product / SKU / meter | Quantity | Hours | List price | Unit | €/month |
|---|---|---|---:|---:|---:|---|---:|
| Variant B | Fabric capacity for SoR F32 (dedicated) | Fabric Capacity / Compute Pool Capacity Usage / Compute Pool Capacity Usage CU | 32 | 730 | 0.1706 | 1 Hour | 3,985.22 |
| Variant B | Azure Confidential Ledger Standard (integrity anchor) | Azure confidential ledger / Standard / Standard Instance | 1 | 730 | 0.1447 | 1 Hour | 105.63 |

### Sizing totals per variant

Source: [sizing-and-costs.md](../../production-architecture/sizing-and-costs.md), 5.7 Costs.

- Variant A total (PAYG, including models): €34,107.13
- Variant B total (PAYG, including models): €35,010.94
- Fabric reservation for 1 year: F64 at €4,739.89/month, F32 at €2,369.94/month (meter Fabric Capacity Reservation / Fabric Capacity / Fabric Capacity CU, €888.7293 per CU and year)
- Variant A with F64 reservation: €30,876.58; variant B with F64 and F32 reservation: €30,165.13

**Data layer per variant (€/month).** A: 3,187.03 (Hyperscale 3,160.61, Defender for SQL 26.43). B: 4,090.85 (Fabric capacity F32 3,985.22, Azure Confidential Ledger 105.63).

**Totals per variant (€/month)**

| Variant | Pay-as-you-go | With Fabric reservation | Pay-as-you-go + T7 (example year 1) | With reservation + T7 (example year 1) |
|---|---:|---:|---:|---:|
| A | 34,107.13 | 30,876.58 | 36,626.48 | 33,395.94 |
| B | 35,010.94 | 30,165.13 | 37,505.37 | 32,659.56 |

**Caveat.** B has no SQL compute in the secondary region, whereas A has a geo-secondary replica with 8 vCores. The comparison is therefore not like for like, and the costs are not the deciding factor ([section 8](comparison-and-recommendation.md)).

### Sizing Data MCP share per variant

Source: [sizing-and-costs.md](../../production-architecture/sizing-and-costs.md), 5.7 Costs.

Together €671.75 per month in both variants, 1.97 % of the pay-as-you-go total of variant A and 1.92 % of variant B.

### Sizing table T7 rows

Source: [sizing-and-costs.md](../../production-architecture/sizing-and-costs.md), 5.7 Costs.

**Table T7 – Consumption-based items (formula and example)**

| Item | Meter | List price | Formula | Example (assumption) | €/month or €/year |
|---|---|---:|---|---|---:|
| SQL database in Fabric – storage | OneLake / SQL Storage / SQL Storage Data Stored | €0.1985/GB-month | GB × price | SoR gross year 1 / 15 years with growth | €18.61 / €499.77/month |
| SQL database in Fabric – backup | OneLake / SQL Backup Storage / SQL Backup Storage Data Stored | €0.0794/GB-month | GB × price | – | – |

### Sizing example year 1 row

Source: [sizing-and-costs.md](../../production-architecture/sizing-and-costs.md), 5.7 Costs.

**Example year 1 from table T7 (€/month)**

| Item | €/month |
|---|---:|
| Variant B: plus storage of the SQL database in Fabric 18.61 | 2,494.43 |

### Sizing not priced in items

Source: [sizing-and-costs.md](../../production-architecture/sizing-and-costs.md), 5.7 Costs.

**Not priced in.**

- Backup of Hyperscale and of the SQL database in Fabric.
- Compute and hub in the secondary region, as well as the disaster recovery of variant B ([section 7.5](variant-b-fabric-only.md)).

### Sizing open in this section item

Source: [sizing-and-costs.md](../../production-architecture/sizing-and-costs.md), 5.7 Costs.

**Open in this section** (collected in [section 10](../../production-architecture/open-points.md)):

- Archive concept for the 4 TB limit in variant B.

## Section 6: variant A, now the production target architecture

### Production target architecture notes on variant B

Source: [target-architecture.md](../../production-architecture/target-architecture.md), 6.1 Scope and principles and 6.5 Disaster recovery, region outage and deadlines.

- **Same core as B.** The application's hash chain, outbox, deadline clock and deadline watch are the same in A and B; A adds the database ledger. A later migration to B affects only the data layer ([section 8.3](comparison-and-recommendation.md)).

**Regular path of the deadline alarms [assumption].** It is the same in A and B.

## Section 9: GA and preview status

### GA status page questions

Source: [ga-preview-status.md](../../production-architecture/ga-preview-status.md), 9 GA and preview status, What this page answers.

- Which features does variant B lack, and which renamings and deprecations does the concept take into account?

### GA status GA dates

Source: [ga-preview-status.md](../../production-architecture/ga-preview-status.md), 9 GA and preview status, Overview.

- **GA dates.** From announcements by Microsoft: Microsoft Agent 365 on 2026-05-01, SQL database in Fabric on 2025-11-18, materialized lake views on 2026-03-18 (Learn What's New lists them under September 2026; point 12).

### GA status table T11 rows

Source: [ga-preview-status.md](../../production-architecture/ga-preview-status.md), 9 GA and preview status, table T11 – Microsoft Fabric.

**Table T11 – Microsoft Fabric**

| Service or feature | Status | Section | Evidence (Learn) |
|---|---|---|---|
| **SQL database in Fabric** | | | |
| SQL database in Fabric | GA according to the announcement of 2025-11-18; the Learn page contains no GA statement | [5.5](../../production-architecture/sizing-and-costs.md), [7.1](variant-b-fabric-only.md), [7.3](variant-b-fabric-only.md) | [fabric/database/sql/overview](https://learn.microsoft.com/en-us/fabric/database/sql/overview) |
| Ledger, Always Encrypted, SQL Server Agent, Change Data Capture, geo-replication, geo-restore, failover groups, long-term retention (LTR); at most 4 TB and 32 vCores | Limitation | [7.3](variant-b-fabric-only.md), [7.5](variant-b-fabric-only.md), [7.6](variant-b-fabric-only.md) | [fabric/database/sql/limitations](https://learn.microsoft.com/en-us/fabric/database/sql/limitations) (as of 2026-10-03) |
| Autoscale | GA†; limit for vCores Preview | [5.6](../../production-architecture/sizing-and-costs.md), [7.6](variant-b-fabric-only.md) | [fabric/database/sql/usage-reporting](https://learn.microsoft.com/en-us/fabric/database/sql/usage-reporting) |
| Backup and point-in-time restore (1 to 35 days) | GA† | [7.5](variant-b-fabric-only.md) | [fabric/database/sql/backup](https://learn.microsoft.com/en-us/fabric/database/sql/backup), [fabric/database/sql/restore](https://learn.microsoft.com/en-us/fabric/database/sql/restore) |
| Recovery of deleted items | Preview | [7.3](variant-b-fabric-only.md) | [fabric/admin/retention-recovery](https://learn.microsoft.com/en-us/fabric/admin/retention-recovery) |
| Auditing | GA† | [7.3](variant-b-fabric-only.md), [7.6](variant-b-fabric-only.md) | [fabric/database/sql/auditing](https://learn.microsoft.com/en-us/fabric/database/sql/auditing) |
| Customer-managed keys with TDE | contradictory [open] | [7.5](variant-b-fabric-only.md), [7.6](variant-b-fabric-only.md) | [fabric/database/sql/encryption](https://learn.microsoft.com/en-us/fabric/database/sql/encryption) (as of 2026-03-18), [fabric/security/workspace-customer-managed-keys](https://learn.microsoft.com/en-us/fabric/security/workspace-customer-managed-keys) (as of 2026-11-24), [fabric/database/sql/limitations](https://learn.microsoft.com/en-us/fabric/database/sql/limitations) (as of 2026-10-03) |
| Replication to OneLake | GA† | [7.2](variant-b-fabric-only.md), [7.6](variant-b-fabric-only.md) | [fabric/database/sql/mirroring-overview](https://learn.microsoft.com/en-us/fabric/database/sql/mirroring-overview) |
| Source control | GA† | [4.6](../../production-architecture/operations-and-validation.md), [7.4](variant-b-fabric-only.md) | [fabric/database/sql/source-control](https://learn.microsoft.com/en-us/fabric/database/sql/source-control) |
| Private Link | Tenant level GA†; workspace level Preview | [7.4](variant-b-fabric-only.md) | [fabric/security/security-workspace-level-private-links-support](https://learn.microsoft.com/en-us/fabric/security/security-workspace-level-private-links-support) (as of 2026-11-24) |
| Copy Job with Change Data Capture from Azure SQL Database | Preview | [8.3](comparison-and-recommendation.md) | [fabric/data-factory/cdc-copy-job-azure-sql-database](https://learn.microsoft.com/en-us/fabric/data-factory/cdc-copy-job-azure-sql-database) |
| Exception for trusted Azure resources for Real-Time Events under tenant-level Private Link | Preview | [7.2](variant-b-fabric-only.md) | [fabric/real-time-hub/private-links-real-time-events](https://learn.microsoft.com/en-us/fabric/real-time-hub/private-links-real-time-events) |
| Tenant-level Private Link | GA† | [7.2](variant-b-fabric-only.md), [7.4](variant-b-fabric-only.md) | [fabric/security/security-private-links-overview](https://learn.microsoft.com/en-us/fabric/security/security-private-links-overview) (as of 2026-11-24) |

### GA status table T11 rows before clause removal

Source: [ga-preview-status.md](../../production-architecture/ga-preview-status.md), 9 GA and preview status, table T11 – Microsoft Fabric.

**Table T11 – Microsoft Fabric**

| Service or feature | Status | Section | Evidence (Learn) |
|---|---|---|---|
| Connectors | GA†; individual connectors Beta or Preview, including SQL database in Fabric (Beta) | [4.1](../../production-architecture/onelake-integration.md), [8.3](comparison-and-recommendation.md) | [fabric/data-factory/connector-overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) (as of 2026-11-25) |
| Workspace Private Link | GA†; SQL database and refresh of materialized lake views Preview; Deployment Pipelines and semantic models not supported; Dataflow Gen2 only via the VNet Data Gateway | [6.4](../../production-architecture/target-architecture.md), [7.4](variant-b-fabric-only.md), [12.6](../../production-architecture/data-and-identity-change-concept.md) | [fabric/security/security-workspace-level-private-links-overview](https://learn.microsoft.com/en-us/fabric/security/security-workspace-level-private-links-overview), [fabric/security/security-workspace-level-private-links-support](https://learn.microsoft.com/en-us/fabric/security/security-workspace-level-private-links-support) (as of 2026-11-24) |

### GA status table T12 row before clause removal

Source: [ga-preview-status.md](../../production-architecture/ga-preview-status.md), 9 GA and preview status, table T12 – Azure platform services.

**Table T12 – Azure platform services**

| Service or feature | Status | Section | Evidence (Learn) |
|---|---|---|---|
| Exception for trusted Microsoft services in the Key Vault firewall | GA†; Fabric not in the list [open] | [4](../../production-architecture/shared-building-blocks.md), [7.6](variant-b-fabric-only.md) | [azure/key-vault/general/overview-vnet-service-endpoints](https://learn.microsoft.com/en-us/azure/key-vault/general/overview-vnet-service-endpoints) (as of 2026-10-09), [azure/key-vault/general/network-security](https://learn.microsoft.com/en-us/azure/key-vault/general/network-security) (as of 2026-10-06) |

### GA status table T14 rows

Source: [ga-preview-status.md](../../production-architecture/ga-preview-status.md), 9 GA and preview status, table T14 – Preview features and fallbacks.

**Table T14 – Preview features and fallbacks**

| Feature | Section | Handling | Fallback |
|---|---|---|---|
| Workspace Private Link for SQL database in Fabric | [7.4](variant-b-fabric-only.md), [7.7](variant-b-fabric-only.md) | not used | Tenant-level Private Link with "Block Public Internet Access" (sections [7.2](variant-b-fabric-only.md) and [7.4](variant-b-fabric-only.md)); switch only after GA (exit criterion 3, [section 7.7](variant-b-fabric-only.md)) |
| Recovery of deleted items | [7.3](variant-b-fabric-only.md) | not used | Delete permissions only via PIM with approval, alert on every delete event; a deleted database is considered unrecoverable: runbook 1 for B (sections [7.3](variant-b-fabric-only.md) and [7.5](variant-b-fabric-only.md)) |
| Limit for vCores per database | [7.6](variant-b-fabric-only.md) | not used | Automatic scaling up to 32 vCores; alerts at over 70 % (Sev 2) and over 80 % (Sev 1) capacity utilisation; under sustained overload, runbook 2 to F64 (sections [7.3](variant-b-fabric-only.md) and [7.6](variant-b-fabric-only.md)) |
| Exception for trusted Azure resources for Real-Time Events under tenant-level Private Link | [7.2](variant-b-fabric-only.md) | not used | No Azure events into Fabric; data via open mirroring, Copy Jobs or pipelines with the VNet Data Gateway, or via shortcuts ([section 7.2](variant-b-fabric-only.md)) |
| Automatic table creation of the Copy Job | [8.3](comparison-and-recommendation.md) | not used | Schema from a dedicated SQL project via SqlPackage ([section 8.3](comparison-and-recommendation.md), step 2) |
| Copy Job with Change Data Capture from Azure SQL Database | [8.3](comparison-and-recommendation.md) | not used | Increments based on a watermark column, deleted rows via the reconciliation job [assumption] ([section 8.3](comparison-and-recommendation.md), step 3) |
| Connector "SQL database in Fabric (Beta)" | [8.3](comparison-and-recommendation.md) | not used while in beta; clarify the status before the migration [open] | Custom load job on the runner in the VNet with BCP, increments based on the same watermark column [assumption] ([section 8.3](comparison-and-recommendation.md)) |

### GA status table T14 row before clause removal

Source: [ga-preview-status.md](../../production-architecture/ga-preview-status.md), 9 GA and preview status, table T14 – Preview features and fallbacks.

**Table T14 – Preview features and fallbacks**

| Feature | Section | Handling | Fallback |
|---|---|---|---|
| Workspace Monitoring | [4.3](../../production-architecture/monitoring.md), [7.6](variant-b-fabric-only.md) | not used | Probe, Capacity Overview Events and DMVs ([section 7.6](variant-b-fabric-only.md)) |

### GA status point 1

Source: [ga-preview-status.md](../../production-architecture/ga-preview-status.md), 9 GA and preview status, Contradictory and incomplete information, point 1.

1. **Customer-managed keys and TDE in SQL database in Fabric.** The limitations page says: "Customer-managed keys are not supported. Transparent Data Encryption (TDE) is not supported." ([fabric/database/sql/limitations](https://learn.microsoft.com/en-us/fabric/database/sql/limitations) (as of 2026-10-03)). The encryption page, by contrast, describes operation with a customer-managed key ([fabric/database/sql/encryption](https://learn.microsoft.com/en-us/fabric/database/sql/encryption) (as of 2026-03-18)), and the Fabric CMK page lists "SQL Database" among the supported items ([fabric/security/workspace-customer-managed-keys](https://learn.microsoft.com/en-us/fabric/security/workspace-customer-managed-keys) (as of 2026-11-24)). The two pages also differ on key loss: if access returns within 30 minutes, the database heals itself according to the encryption page ("the SQL database automatically heals within the next hour"); according to the CMK page, by contrast: "you must manually revalidate the CMK to restore access". Planning: CMK with TDE in the workspace "SoR", RSA-HSM with 2048 bits in the vault "Platform" ([section 7.6](variant-b-fabric-only.md)) [assumption]. After every restoration of key access, the on-call team revalidates the CMK manually, also within the 30 minutes; according to Learn, this takes effect for all SQL databases of the workspace (runbook 1 for B, [section 7.5](variant-b-fabric-only.md)). If the limitations page is correct, the security organisation decides before the migration whether B is operated without CMK; a test clarifies this [open].

### GA status point 2

Source: [ga-preview-status.md](../../production-architecture/ga-preview-status.md), 9 GA and preview status, Contradictory and incomplete information, point 2.

2. **Fabric access to the vault.** The Fabric CMK page allows vaults with a firewall and the exception "Allow Trusted Microsoft Services to bypass this firewall" ([fabric/security/workspace-customer-managed-keys](https://learn.microsoft.com/en-us/fabric/security/workspace-customer-managed-keys) (as of 2026-11-24)). The Key Vault list of trusted services names neither Fabric nor Power BI ([azure/key-vault/general/overview-vnet-service-endpoints](https://learn.microsoft.com/en-us/azure/key-vault/general/overview-vnet-service-endpoints) (as of 2026-10-09)), and the network security page says: "Services that aren't in that table are blocked by the firewall whether or not the bypass option is enabled." ([azure/key-vault/general/network-security](https://learn.microsoft.com/en-us/azure/key-vault/general/network-security) (as of 2026-10-06)). According to the same page, the exception also applies when public access is disabled; a Network Security Perimeter overrides it as long as no access rule of the perimeter allows the service. Planning: exception on the vault "Platform", no Network Security Perimeter (sections [4](../../production-architecture/shared-building-blocks.md) and [7.6](variant-b-fabric-only.md)) [assumption]; a test before the migration clarifies the access [open]. If it fails, the decision from point 1 applies.

### GA status point 3

Source: [ga-preview-status.md](../../production-architecture/ga-preview-status.md), 9 GA and preview status, Contradictory and incomplete information, point 3.

3. **Connector for SQL database in Fabric.** SQL database in Fabric has been GA since 2025-11-18 ([section 11.2](../../production-architecture/sources-and-icons.md)). The Data Factory connector overview, however, lists the connector as "SQL database in Fabric (Beta)", for Dataflow Gen2, the Copy activity of the pipelines and the Copy Job ([fabric/data-factory/connector-overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) (as of 2026-11-25)); the Copy Job page lists it among the destinations with automatic table creation as "SQL database in Fabric (Preview)" ([fabric/data-factory/what-is-copy-job](https://learn.microsoft.com/en-us/fabric/data-factory/what-is-copy-job) (as of 2026-11-09)). Planning: as long as this label applies, the migration loads with a custom load job via BCP ([section 8.3](comparison-and-recommendation.md), table T14). The Copy activity of the pipelines uses the same connector and is not a replacement. The status is clarified before the migration [open].

### GA status point 4

Source: [ga-preview-status.md](../../production-architecture/ga-preview-status.md), 9 GA and preview status, Contradictory and incomplete information, point 4.

4. **Deleted database.** The retention and recovery page lists "SQL database (preview)" among the item types that can be recovered after deletion ([fabric/admin/retention-recovery](https://learn.microsoft.com/en-us/fabric/admin/retention-recovery) (as of 2026-11-18)). The backup and restore pages of the database, by contrast, say: "If you delete a workspace, all databases on that workspace are also deleted and can't be recovered." ([fabric/database/sql/backup](https://learn.microsoft.com/en-us/fabric/database/sql/backup) (as of 2026-02-17)) and "You can't recover the data from deleted database." ([fabric/database/sql/restore](https://learn.microsoft.com/en-us/fabric/database/sql/restore) (as of 2026-10-29)). Planning: a deleted database is considered unrecoverable ([section 7.3](variant-b-fabric-only.md), table T14).

### GA status point 6 B part

Source: [ga-preview-status.md](../../production-architecture/ga-preview-status.md), 9 GA and preview status, Contradictory and incomplete information, point 6.

Planning: GA according to the announcement; Cohors uses the feature only on the analytics capacity, not on the capacity of the SoR (sections [4.1](../../production-architecture/onelake-integration.md) and [7.3](variant-b-fabric-only.md)).

### GA status point 7

Source: [ga-preview-status.md](../../production-architecture/ga-preview-status.md), 9 GA and preview status, Contradictory and incomplete information, point 7.

7. **Mirroring under tenant-level Private Link.** The Private Link overview names six mirroring sources that continue to run under "Block Public Internet Access", including open mirroring, Azure Cosmos DB, Azure SQL Managed Instance and SQL Server 2025, but not Azure SQL Database; for all others: "For other types of database mirroring, if the Block public Internet access tenant setting is enabled, active mirrored databases enter a paused state, and mirroring can't be started." ([fabric/security/security-private-links-overview](https://learn.microsoft.com/en-us/fabric/security/security-private-links-overview) (as of 2026-11-24)). The page on workspace-level Private Link lists "Azure SQL Database mirroring" as supported ([fabric/security/security-workspace-level-private-links-support](https://learn.microsoft.com/en-us/fabric/security/security-workspace-level-private-links-support) (as of 2026-11-24)); there is no such statement for the tenant level. The information is therefore incomplete, not contradictory. Planning: stricter reading. Mirroring of Azure SQL Database is considered paused under tenant-level Private Link until a test shows otherwise [open]. Such sources deliver via Copy Jobs or pipelines with the VNet Data Gateway ([section 7.2](variant-b-fabric-only.md)); in parallel operation, a Copy Job supplies the analyses of A ([section 8.3](comparison-and-recommendation.md)).

### GA status missing features

Source: [ga-preview-status.md](../../production-architecture/ga-preview-status.md), 9 GA and preview status, Missing features in variant B.

**Missing features in variant B.** Some Azure SQL features that A uses are missing in SQL database in Fabric or in OneLake. B replaces them (sections [7.3](variant-b-fabric-only.md), [7.5](variant-b-fabric-only.md) and [7.6](variant-b-fabric-only.md)):

- **Ledger.** "Currently, in-memory, ledger, ledger history, and Always Encrypted tables cannot be created in SQL database in Microsoft Fabric." ([fabric/database/sql/limitations](https://learn.microsoft.com/en-us/fabric/database/sql/limitations) (as of 2026-10-03)). The T-SQL surface area of Fabric Data Warehouse names neither ledger nor immutable tables ([fabric/data-warehouse/tsql-surface-area](https://learn.microsoft.com/en-us/fabric/data-warehouse/tsql-surface-area) (as of 2026-10-14)). Replacement: four layers with an external anchor ([section 7.3](variant-b-fabric-only.md)).
- **SQL Server Agent and Change Data Capture.** According to the same page, both are missing; for the agent, it refers to "scheduled Data Factory pipelines or Apache Airflow jobs". Replacement: Container Apps jobs ([section 7.6](variant-b-fabric-only.md)) and increments based on a watermark column ([section 8.3](comparison-and-recommendation.md)).
- **Geo-replication, failover groups, geo-restore and long-term retention.** Not available according to the same page; the backup page adds: "There are no geo-replicated backups." and "No long-term retention backups support." ([fabric/database/sql/backup](https://learn.microsoft.com/en-us/fabric/database/sql/backup) (as of 2026-02-17)). Replacement: event journal and daily base export ([section 7.5](variant-b-fabric-only.md)).
- **Size.** At most 32 vCores and 4 TB per database (sections [5.5](../../production-architecture/sizing-and-costs.md) and [5.6](../../production-architecture/sizing-and-costs.md)). Replacement: archive concept ([section 7.5](variant-b-fabric-only.md)) [open].
- **WORM and legal hold.** For OneLake and Fabric, a search on Learn on 2026-11-25 found neither immutable storage nor legal hold. Retention is no protection against modification: soft delete in OneLake keeps deleted files for seven days by default, configurable from 1 to 365 days ([fabric/onelake/soft-delete](https://learn.microsoft.com/en-us/fabric/onelake/soft-delete) (as of 2026-11-02), [fabric/onelake/configure-soft-delete](https://learn.microsoft.com/en-us/fabric/onelake/configure-soft-delete) (as of 2026-11-05)). Data retention in Fabric Data Warehouse is in preview and not used ([fabric/data-warehouse/data-retention](https://learn.microsoft.com/en-us/fabric/data-warehouse/data-retention) (as of 2026-08-31)). VACUUM removes files that are no longer referenced after the retention threshold, by default after seven days ([fabric/data-engineering/lakehouse-table-maintenance](https://learn.microsoft.com/en-us/fabric/data-engineering/lakehouse-table-maintenance) (as of 2026-09-09)). Replacement: WORM storage in Azure Blob Storage with anchors in Azure Confidential Ledger ([section 7.3](variant-b-fabric-only.md)).

### GA status open items

Source: [ga-preview-status.md](../../production-architecture/ga-preview-status.md), 9 GA and preview status, Open in this section.

- Interaction of CMK and TDE in SQL database in Fabric and, if applicable, operation of B without CMK (point 1; sections [7.6](variant-b-fabric-only.md) and [7.7](variant-b-fabric-only.md)).
- Fabric access to the vault "Platform" via the exception for trusted Microsoft services (point 2; [section 7.6](variant-b-fabric-only.md)).
- Status of the connector "SQL database in Fabric" before the migration (point 3; [section 8.3](comparison-and-recommendation.md)).
- Mirroring of Azure SQL Database under tenant-level Private Link (point 7; sections [7.2](variant-b-fabric-only.md) and [8.3](comparison-and-recommendation.md)).

## Section 10: open points

### Open points introduction

Source: [open-points.md](../../production-architecture/open-points.md), section 10 introduction ("What this page answers", "Most important points", "Sequence" and "Terms").

- In which order are the points clarified before the go-live of variant A, the start of the EUDAMED route and the switch to variant B?

This section collects all places that the document marks with [open] and all "Open in this section" lists; duplicate points are merged. Each row names the affected variant, who clarifies or decides the point, and the sections in which it is described. The numbers O1 to O121 serve for reference only. Once a point is clarified, the result is added with source and date in the affected section, and the [open] marker is removed there.

**Most important points ([section 0](../../production-architecture/README.md)).** Date of the EUDAMED vigilance module (O13), operating location and certificate of the AS4 access point (O17, O18), EUDAMED retry and duplicate rules (O19, O20), network connectivity of Azure Confidential Ledger (O41), ledger on Hyperscale (O59), RPO and backup duration in variant B (O68, O69), licence requirements for Agent 365 (O8) and region (O10).

**Sequence.** Points for A or for both variants are clarified before the go-live of A unless the row names a different time. The three conditions before the go-live of A ([section 8.2](comparison-and-recommendation.md)) are O59, O60 and O10. O16 to O24 are excepted: they concern only the EUDAMED route and are clarified before it starts, at the latest by the mandatory date of the vigilance module (O13); the route to the NCA does not need them. Points only for B are clarified before the decision on the switch, at the latest with the exit criteria ([section 7.7](variant-b-fabric-only.md)): criterion 2 depends on O68 and O69, criterion 3 on O41 and O42, criterion 4 on O66 and criterion 5 on O72. The points on the migration (section 10.11) are clarified before the switchover. The points of the data and identity change (section 10.12) are clarified before the implementation step that names them ([section 12.15](../../production-architecture/data-and-identity-change-concept.md)); O88 is decided after the change concept is completed and on its basis.

**Terms.** "Clarifies or decides" names a role, a query or a test. The eval gate and the load test are described in [section 4.6](../../production-architecture/operations-and-validation.md), the acceptance tests before go-live in [section 8.2](comparison-and-recommendation.md), the region switch exercise and the restore tests in sections [6.5](../../production-architecture/target-architecture.md) and [7.5](variant-b-fabric-only.md), and the migration and the rehearsal in pre-production in [section 8.3](comparison-and-recommendation.md). "A in shadow run" means: the point concerns A only as long as A and B run in parallel during the migration.

### Open points O26 and O27

Source: [open-points.md](../../production-architecture/open-points.md), 10.4 Integration via OneLake.

| No. | Open point | Variant | Clarifies or decides | Section |
|---|---|---|---|---|
| O26 | Mirroring of Azure SQL Database under tenant-level Private Link: Learn lists the source for workspace Private Link, not for tenant-level Private Link. Until a test shows otherwise, the mirroring is considered paused | B; A in shadow run | Test before the migration | [7.2](variant-b-fabric-only.md), [8.3](comparison-and-recommendation.md), [9](../../production-architecture/ga-preview-status.md) |
| O27 | Exclusion of individual tables from the replication of the SoR to OneLake | B | Test before the migration | [7.2](variant-b-fabric-only.md), [7.7](variant-b-fabric-only.md), [8.1](comparison-and-recommendation.md) |

### Open points O40 to O44

Source: [open-points.md](../../production-architecture/open-points.md), 10.6 Security, keys and network.

| No. | Open point | Variant | Clarifies or decides | Section |
|---|---|---|---|---|
| O40 | Equivalent replacement for Defender for SQL; Learn names no Defender plan for SQL database in Fabric | B | Security organisation | [8.1](comparison-and-recommendation.md), [8.3](comparison-and-recommendation.md) |
| O41 | Approval of the public endpoint of Azure Confidential Ledger, the only exception to "no public access" | B | Security organisation; exit criterion 3 | [7.4](variant-b-fabric-only.md), [7.7](variant-b-fabric-only.md) |
| O42 | Tenant-level Private Link with "Block Public Internet Access"; the setting applies to the whole tenant | B; A in shadow run | Tenant administration; exit criterion 3 | [7.4](variant-b-fabric-only.md), [7.7](variant-b-fabric-only.md), [8.3](comparison-and-recommendation.md) |
| O43 | Interplay of CMK and TDE in SQL database in Fabric (Learn is contradictory); if the restriction applies, operation of B without CMK where necessary | B | Test before the migration; security organisation | [7.5](variant-b-fabric-only.md), [7.6](variant-b-fabric-only.md), [7.7](variant-b-fabric-only.md), [9](../../production-architecture/ga-preview-status.md) |
| O44 | Access from Fabric to the "Platform" vault via the exception for trusted Microsoft services; Fabric is missing from their list | B | Test before the migration; if it fails, the security organisation decides on operation without CMK | [4](../../production-architecture/shared-building-blocks.md), [7.6](variant-b-fabric-only.md), [9](../../production-architecture/ga-preview-status.md) |

### Open points O46 and O48

Source: [open-points.md](../../production-architecture/open-points.md), 10.7 Operations, monitoring and deployment.

| No. | Open point | Variant | Clarifies or decides | Section |
|---|---|---|---|---|
| O46 | Capacity Metrics App under tenant-level Private Link; the replacements are Capacity Overview Events in the Eventhouse and the probe | B | Test before the migration | [7.6](variant-b-fabric-only.md), [7.7](variant-b-fabric-only.md), [8.1](comparison-and-recommendation.md) |
| O48 | Git integration under tenant-level Private Link with public access blocked; fallback: REST API and dacpac via SqlPackage | B | Test before the migration | [4.6](../../production-architecture/operations-and-validation.md), [7.4](variant-b-fabric-only.md) |

### Open points O66 to O72

Source: [open-points.md](../../production-architecture/open-points.md), 10.10 Variant B: capacity, disaster recovery and archive.

| No. | Open point | Variant | Clarifies or decides | Section |
|---|---|---|---|---|
| O66 | Effect of scaling the capacity on ongoing throttling | B | Load test; exit criterion 4 | [7.3](variant-b-fabric-only.md) |
| O67 | Size of the secondary capacity with a prepared "SoR" workspace; not priced in | B | Load test, architecture board | [5.7](../../production-architecture/sizing-and-costs.md), [7.4](variant-b-fabric-only.md) |
| O68 | RPO of the event journal under load, target ≤ 5 min (A5) | B | Load test; exit criterion 2 | [7.5](variant-b-fabric-only.md), [8.1](comparison-and-recommendation.md) |
| O69 | Load, duration and replication of the daily base export at 2.5 TB; the RTO of 4 hours is questionable in this case | B | Load test, restore test; exit criterion 2 | [7.5](variant-b-fabric-only.md), [7.7](variant-b-fabric-only.md), [8.1](comparison-and-recommendation.md) |
| O70 | Behaviour of Azure Confidential Ledger in the event of a region outage | B | Query to Microsoft; region switch exercise | [7.5](variant-b-fabric-only.md) |
| O71 | OneLake disaster recovery (BCDR) for the analytics capacity; it does not protect the SoR | B | Architecture board | [7.5](variant-b-fabric-only.md) |
| O72 | Archive concept for the 4 TB limit of the database (80 % in year 19, limit in year 23): archive database per period or signed export to the WORM storage | B | Architecture board, RA; exit criterion 5 | [5.5](../../production-architecture/sizing-and-costs.md), [7.5](variant-b-fabric-only.md), [9](../../production-architecture/ga-preview-status.md) |

### Open points O73 to O76

Source: [open-points.md](../../production-architecture/open-points.md), 10.11 Migration from A to B.

| No. | Open point | Variant | Clarifies or decides | Section |
|---|---|---|---|---|
| O73 | Length of the switchover window; duration of the initial load and the shadow run at the data volume reached by then (up to 2.5 TB after 15 years, [table T5](../../production-architecture/sizing-and-costs.md)) | A → B | Rehearsal in pre-production | [8.3](comparison-and-recommendation.md) |
| O74 | Rollback to A | A → B | Rehearsal in pre-production; operations, QA | [8.3](comparison-and-recommendation.md) |
| O75 | Form, duration and costs of retaining A after the switch, e.g. less compute without a geo-secondary replica; not priced | A → B | RA, architecture board | [8.3](comparison-and-recommendation.md) |
| O76 | Status of the Data Factory connector "SQL database in Fabric" (connector overview: Beta; Copy Job page: Preview); until clarified, a custom load job via BCP | A → B | Platform team before the migration | [8.3](comparison-and-recommendation.md), [9](../../production-architecture/ga-preview-status.md) |

## Section 12: data and identity change concept

### Change concept table T28 rows

Source: [data-and-identity-change-concept.md](../../production-architecture/data-and-identity-change-concept.md), 12.16 Pilot and changed sections.

**Table T28 – Sections changed by this concept**

| Section | Change |
|---|---|
| [7 Variant B](variant-b-fabric-only.md) | data flows as in variant A, including the case rate context; diagram 04 |
| [8 Comparison and recommendation](comparison-and-recommendation.md) | table T10: D1, context snapshot and semantic layer; exception DI13 in D1 and in the semantic layer |

## Related

- [Archive overview: rejected design variant Fabric only](README.md)
- [Variant B: Fabric-only solution](variant-b-fabric-only.md)
- [Comparison and recommendation](comparison-and-recommendation.md)
- [ADR-013: Azure SQL stays the system of record in production; Fabric serves analysis](../../decisions/ADR-013-azure-sql-as-production-system-of-record.md)
- [Production architecture concept](../../production-architecture/README.md)
