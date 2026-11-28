# Rejected design variant: Fabric only

> **Phase:** Rejected · **Status:** Rejected on 2026-11-27 · **As of:** 2026-11-28

> **Rejected design variant, not part of the production target architecture.** [ADR-013](../../decisions/ADR-013-azure-sql-as-production-system-of-record.md) decided on 2026-11-27 that Azure SQL stays the system of record in production and that Microsoft Fabric serves analysis. This folder keeps the rejected Fabric-only variant for traceability. It is not maintained.

## What this page answers

- What did the Fabric-only variant propose, and why was it rejected?
- Which documents does this folder keep, and where did they stand in the production architecture concept?
- What applies to the content, and when does it become relevant again?

## The variant

The requirements of the [production architecture concept](../../production-architecture/README.md) included two designs for running Cohors in production: one with the previous architecture (Azure SQL and Fabric) and a Fabric-only solution. The concept of 2026-11-27 called them variant A and variant B. Variant B corresponds to option 2 of [ADR-005](../../decisions/ADR-005-fabric-onelake-extension.md), "Fabric as the system of record", and moves the system of record into SQL database in Fabric. According to Microsoft Learn as of 2026-11-27, SQL database in Fabric supports no ledger tables and has no geo-replication, no failover groups and no geo-restore ([section 7.1](variant-b-fabric-only.md#71-scope-and-principles)). Variant B therefore needed substitutes outside the database: tamper evidence in four layers with an external anchor in Azure Confidential Ledger and WORM storage, a deadline mirror and a deadline path independent of the system of record against capacity throttling ([section 7.3](variant-b-fabric-only.md#73-answers-to-adr-005-planned-fabric-only)), and an event journal with a daily base export for a region outage ([section 7.5](variant-b-fabric-only.md#75-disaster-recovery-region-outage-and-archive)).

## Why it was rejected

Variant A was chosen on 2026-11-27 for four reasons ([ADR-013](../../decisions/ADR-013-azure-sql-as-production-system-of-record.md)):

1. **Tamper evidence.** Variant A uses SQL Ledger. Variant B would have to rebuild the tamper protection outside the database from a hash chain, Azure Confidential Ledger and WORM storage; [ADR-014](../../decisions/ADR-014-sql-ledger-for-tamper-evidence.md) compares the two mechanisms.
2. **Recovery after a failover.** Variant A records intakes lost in a failover again with the earliest documented awareness date, under the four-eyes principle. Variant B would have to import the latest base export and replay the event journal from its point in time.
3. **Data protection.** In variant A only pseudonymised tables leave the database. Variant B would also keep the full replica in OneLake and the event journal with health data in two further storage accounts, which makes the data protection impact assessment (DPIA) and the deletion concept more extensive.
4. **Costs do not decide.** The two variants differ by an estimated less than 3 % ([totals per variant](extracts.md#sizing-totals-per-variant)).

## Contents

| Document | In the concept of 2026-11-27 | Content |
|---|---|---|
| [Variant B: Fabric-only solution](variant-b-fabric-only.md) | Section 7 | Scope and principles, architecture and data flows, the answers to ADR-005 "Planned: Fabric only", network, disaster recovery, scaling and operations, risks and exit criteria |
| [Comparison and recommendation](comparison-and-recommendation.md) | Section 8 | Comparison of variant A and variant B against 16 criteria (table T10), recommendation and migration from A to B |
| [Extracts on variant B from the concept pages](extracts.md) | Parts of sections 1 to 6, 9, 10 and 12 | Passages on variant B that were removed from the production pages on 2026-11-28, each with its source |
| [Overview of variant B](diagrams/04-variant-b-overview.png) ([SVG](diagrams/04-variant-b-overview.svg), [draw.io](diagrams/04-variant-b-overview.drawio)) | Diagram 04 | System of record in Fabric, the analytics capacity, application and agents, the reporting route and the data flows |
| [Network of variant B](diagrams/05-variant-b-network.png) ([SVG](diagrams/05-variant-b-network.svg), [draw.io](diagrams/05-variant-b-network.drawio)) | Diagram 05 | Hub-and-spoke network with tenant-level Private Link for Fabric |

## Status of the content

- The content is the concept as of 2026-11-27 and is not maintained. Prices, GA status and sources keep their retrieval dates.
- On 2026-11-28 the two pages and the diagrams were moved here unchanged; only their links were adjusted, and the banners, the links to this page and the extracts were added.
- Section, table and O-numbers refer to the concept as of 2026-11-27. Sections 7 and 8 no longer exist in the production concept. The open points that concerned only variant B are marked "Not applicable" in the [open points](../../production-architecture/open-points.md); their text is kept in the [extracts](extracts.md#section-10-open-points).
- Links to the production pages lead to their current version, which describes the production target architecture only.
- The exit criteria for variant B (section 7.7) and the migration path from A to B (section 8.3) are not maintained. If ADR-013 is revisited, they have to be checked again.
- The diagrams use icons from the same icon sets, under the same terms, as the diagrams of the production concept ([section 11.3](../../production-architecture/sources-and-icons.md#113-icons)).

## When it becomes relevant again

ADR-013 is revisited when Microsoft Learn lists ledger tables as supported in SQL database in Fabric, or when the failover capabilities of SQL database in Fabric improve for this scenario ([ADR-013](../../decisions/ADR-013-azure-sql-as-production-system-of-record.md#revisit-when)). A revisit also checks the other features that the concept tracked for variant B: Workspace Private Link for SQL database, the recovery of deleted databases, Workspace Monitoring and a Defender plan for SQL database in Fabric.

## Related

- [ADR-013: Azure SQL stays the system of record in production; Fabric serves analysis](../../decisions/ADR-013-azure-sql-as-production-system-of-record.md)
- [ADR-014: SQL Ledger, not a hash chain anchored in Azure Confidential Ledger, for tamper evidence in production](../../decisions/ADR-014-sql-ledger-for-tamper-evidence.md)
- [ADR-005: Fabric and OneLake as the extension layer for external systems](../../decisions/ADR-005-fabric-onelake-extension.md)
- [Production architecture concept](../../production-architecture/README.md)
- [Production target architecture: Azure SQL as system of record, Fabric for analysis](../../production-architecture/target-architecture.md)
