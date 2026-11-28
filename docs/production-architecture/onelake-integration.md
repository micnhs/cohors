# Integration via OneLake

> **Phase:** Production (target) · **Status:** Adopted concept, not implemented · **As of:** 2026-11-28 · **Part of:** [production architecture concept](README.md), section 4.1

## What this page answers

- Which ingestion patterns bring PLM, ERP and satellite data into OneLake?
- How do freshness contracts and context snapshots prevent the silent use of stale data and keep case decisions reproducible?
- How does Cohors use OneLake data in signal analysis, and how does it serve data to satellite systems?
- Where are the metrics computed, and how do the case worker and the agents read Gold?
- Which governance, capacity and network rules apply?

![Integration via OneLake: PLM, ERP and satellite systems deliver data through mirroring, open mirroring, shortcuts, Copy Job and pipelines into the Bronze, Silver and Gold layers of OneLake; Gold is materialized and holds the metric tables; Gold data products feed the semantic model on Direct Lake on OneLake, the Fabric Data Agent of the business units, satellite systems, the Data MCP of the investigation track and the case worker of the decision track, which stores a context snapshot in the case file](diagrams/06-onelake-integration.png)

*Diagram 06 – Integration via OneLake. Source: [06-onelake-integration.drawio](diagrams/06-onelake-integration.drawio), [SVG](diagrams/06-onelake-integration.svg).*

OneLake is the shared layer through which PLM, ERP and other satellite systems provide data and through which Cohors returns results to satellites. The principles of [ADR-005](../decisions/ADR-005-fabric-onelake-extension.md) apply: Fabric reads, case processing decides. All context that goes into a case decision is stored in the case file as a snapshot with a hash (D3). No deadline depends on Fabric (D4). Stale data is never used silently (D5). Every access follows least privilege; PLM provides metadata only, and the blinded verifier receives no context data (D6).

**Ingestion patterns.** The pattern depends on the source. Third-party products are deliberately named generically; additional licences from the source vendors for replication services are possible [open].

| Pattern | Suitable for | Properties | Status |
|---|---|---|---|
| Mirroring | supported databases, e.g. Azure SQL Database, SQL Server, Azure Database for PostgreSQL, Azure Cosmos DB and further databases according to the Learn list; among them the Cohors SoR in Azure SQL Database Hyperscale | near real time, change latency from about 15 seconds; replication compute is free, and 1 TB of mirroring storage per CU is free (F64: 64 TB); latency depends on change volume, bandwidth and gateway | GA or GA† depending on the source |
| Open mirroring | Sources with their own change data capture (CDC), e.g. QMS or LIMS satellites | the source writes Parquet or CSV into a landing zone; `_metadata.json` with `keyColumns` (immutable once first set) and `__rowMarker__` for insert, update and delete | GA† |
| Shortcuts | Data that already resides in a data lake or object storage (ADLS Gen2, Blob Storage, S3-compatible, Dataverse, Iceberg), and Gold tables in other workspaces | Access without a copy; caching 1 to 28 days; at most 100,000 shortcuts and 100 connections per item | GA† |
| Copy Job, pipelines, Dataflow Gen2 | Sources without mirroring, files, APIs, master data exports | incremental or scheduled; transformation in dataflows | GA† (individual connectors Beta or Preview) |
| VNet data gateway, on-premises data gateway | on-premises or privately connected sources | Default: VNet data gateway in a delegated subnet, managed by Fabric; it reaches on-premises sources via ExpressRoute, and the return path to Fabric runs through an internal Microsoft tunnel on the Azure backbone; 2 cores and 8 GB per instance, cluster for high availability. An on-premises data gateway is possible because the production target architecture does not require tenant-level Private Link; it would only be needed for shortcuts to on-premises storage ([section 6.4](target-architecture.md)) | GA† |

**Medallion architecture.**

- **Bronze:** Raw data unchanged, with load time and source.
- **Silver:** cleansed, typed and linked via keys (UDI-DI, lot, material, change number); notebooks or dataflows.
- **Gold:** materialized Delta tables as business data products with owner, description, schema version, freshness contract and data-state stamp; the metric tables of the one metrics engine ([section 12.5](data-and-identity-change-concept.md)).

| Gold data product (example) | Source | Use in Cohors |
|---|---|---|
| Metric tables under MDR Art. 88 (numerator, denominator, rate, threshold, threshold result, method version, data state) | metrics engine in Gold, from SoR and ERP data | Trend and PSUR; the case worker, the Data MCP, the semantic model and the reports read the same tables ([ADR-012](../decisions/ADR-012-one-metrics-engine-in-gold.md)); only the case rate context is computed by the worker at assessment time with `stats.py`, from the signals on the SoR and the exposure in Gold `fact_exposure` (DI13, [section 12.5](data-and-identity-change-concept.md)) |
| Sales and implantations per product (UDI-DI), country and month | ERP; implantation registry, where available | Denominator for rates in the trend analysis under MDR Art. 88 and in the PSUR, and for the case rate context of the worker (`fact_exposure`) |
| Lots and supply chain (lot, component lot, supplier identifier) | ERP | `correlation`: affected lots and component deliveries; scope of a possible field safety corrective action (FSCA) |
| Change and revision history (revision, change order, effective date) | PLM, metadata only (D6) | `correlation` and `risk_criticality`: event before or after a change |
| Complaints and CAPA | QMS satellite | Linking with open CAPAs, detection of duplicate entries |
| Test results | LIMS | technical assessment by `correlation` |
| Case and report data, pseudonymised | Cohors SoR | Trend, PSUR, metrics and serving to satellites |

**Data contract.** The data contract in the repository ([`contracts/cohors-data-contract.yaml`](../../contracts/cohors-data-contract.yaml)) is the term model of Gold: the entities with their keys, the relationships between them, among them the hierarchy of the IMDRF codes, the metric definitions and a trust tier T0 to T2 for every field. For each entity it names the key, source, Gold table, fields with type and trust tier, and the owner; read rights are set per agent role in its section `agent_roles` ([table T18](data-and-identity-change-concept.md#127-identity-chain-di5)). A freshness contract per entity is a target and not part of the file [assumption]. Every change goes through a pull request that RA, QA and the data owner of each changed entity review (four-eyes principle), and raises the version: major for removing or renaming an entity, field or relationship and for a changed key or trust tier, minor for additions, patch for descriptions, synonyms and notes ([change process](../../contracts/README.md#change-process)). Every snapshot and every audit entry of the Data MCP records the contract version [assumption], and the tool schemas of the Data MCP, the Gold contract tests, the descriptions and synonyms of the semantic model, the agent instructions and Data Agent instructions, and the Gold documentation are derived from the contract [assumption]. Current state: draft, patch 1.0.1 of 2026-11-27 [pilot state]; trust tiers, owners and target entities stay proposals until O81 and O84 are closed, and the derived artefacts are described for release 1.0.1 but not generated. Contract 1.1.0 (DI12) is step 1 of the pilot change plan and not implemented. The reasons are in sections [12.4](data-and-identity-change-concept.md) and [12.22](data-and-identity-change-concept.md).

**Freshness contract.** For each Gold data product, a contract specifies the maximum age and the minimum completeness of the data and which schema version applies. The case worker checks the contract before every use, against the data-state stamp that each Gold data product carries ([section 12.6](data-and-identity-change-concept.md)). In the event of a violation, monitoring raises an alert ([section 4.3](monitoring.md)), and the worker uses the data only labelled or not at all (D5). Example:

```yaml
data_product: gold.sales_implantations_month
source: ERP
owner: Example Team Sales Controlling
schema_version: 3
max_age: P2D                   # updated no later than two days after month-end close
completeness:
  required_fields: [udi_di, country, month, quantity]
  countries: all markets of the product
on_violation:
  alert: data owners and operations
  usage: labelled only; no trend analysis without approval by RA
```

**Context snapshot (D3).** When the case worker reads context from OneLake, it stores the following in the case file: source, object (table and key), revision or version, change time in the source, retrieval time, result of the freshness check and a SHA-256 hash over the canonically serialised content. This keeps every case decision reproducible, even if the source changes later. The hash goes into the tamper evidence ([section 6.3](target-architecture.md)). The worker reads via the SQL analytics endpoint in user identity mode, with its own identity and only from approved, materialized Gold tables; a OneLake security role defines which tables, rows and columns it sees.

**Investigation track.** `correlation`, `risk_criticality` and `regulatory_reporting_psur` may also ask their own questions of Gold through the internal Data MCP: four typed tools, no SQL text, records only in the case scope and a budget per agent step. Their results are hypotheses with evidence. Evidence enters the case file only through the worker, which fetches the stored result by query ID, verifies hash and data state and stores it as a context snapshot (D3). Sections [4.2](identity-and-agent-365.md) and [12.2](data-and-identity-change-concept.md) describe the identities and the two tracks.

The structural check of the worker (decision track) reads the Gold structural tables and bridges; the weekly search job reads `gold.kpi_structural_scan` with its own managed identity ([sections 12.19 and 12.21](data-and-identity-change-concept.md)).

**Use in signal analysis.**

- **Trend under MDR Art. 88:** The numerator comes from the SoR, the denominator (sales, implantations) from the ERP. Method, observation period and threshold are set out in the versioned PMS plan (MDR Art. 84). The calculation is deterministic and runs exactly once, in the metrics engine of the Gold layer; the case worker, the Data MCP, the semantic model and the reports read the same metric tables ([ADR-012](../decisions/ADR-012-one-metrics-engine-in-gold.md)). The only exception is the case rate context of a case (DI13, [section 12.5](data-and-identity-change-concept.md)): the worker computes it at assessment time with `stats.py`; it counts the signals on the SoR and reads the exposure from Gold `fact_exposure`, whose data state it checks against the freshness contract. The statistics snapshot names both sources, the SoR with its data state and `fact_exposure` with its Delta table version. If the exposure is missing or stale, the rate criterion counts as not evaluated, never as not met (O106). The exposure isn't copied into the SoR, and nothing is written from Gold to the SoR. The agent only explains. Every result states the data as-of time of all inputs.
- **Lots and changes:** Which lots are affected, do they share a component lot, and was a product change effective before the event? On the investigation track, `correlation` follows these relationships itself through the Data MCP (`follow_relationships`).
- **PSUR (MDR Art. 86):** annual aggregation. The figures come from the metric tables in Gold; the semantic model displays them and only sums numerators and denominators. `regulatory_reporting_psur` receives them as a snapshot from the worker and can query them through the Data MCP; the agent writes the free-text sections.
- **Fabric Data Agent:** only for exploratory use by business units, on behalf of the signed-in person, read-only and not in the decision path. It reads Gold and the semantic model; its instructions and sample questions come from the data contract (O86). It does not query sources on capacities in other regions, and Private Link is not supported for external integrations such as Foundry or Microsoft 365. The case processing agents do not use it.
- **Blinded verifier:** receives no OneLake context ([ADR-008](../decisions/ADR-008-blinded-verifier.md), D6).

**Serving to satellites.** Satellite systems read Gold data products via a shortcut into their own workspace, via the SQL analytics endpoint or via the OneLake API (ADLS Gen2 compatible). Every data product has an owner, a freshness contract and a schema version; changes are announced in advance. Case and report data leave Cohors only pseudonymised and only through approved Gold tables.

**Governance.**

- OneLake catalog: data products with owner, description and certification.
- Lineage view in Fabric (GA†): provenance from the source to the Gold product. Cohors does not use the data governance features of Microsoft Purview; they are deprecated ([section 4.6](operations-and-validation.md)).
- Microsoft Purview: sensitivity labels and DLP for Delta tables. Mandatory labels are not technically enforced for lakehouses, pipelines and warehouses; a check step in the release process ensures this.
- OneLake security: roles with row-level and column-level security. They take effect only for people and services with the Viewer role or read permission, not for Admin, Member or Contributor. Consumers therefore receive read permissions only; only the data platform teams have write roles, time-limited via PIM. The case worker and the Data MCP read through the SQL analytics endpoint in user identity mode, so the roles apply to them as well; each agent role of the Data MCP has its own managed identity in exactly one role (sections [4.2](identity-and-agent-365.md) and [12.6](data-and-identity-change-concept.md), O80). A contract test checks the OneLake roles against the Gold tables, because renaming a table breaks the association with its roles (step 4 in [section 12.26](data-and-identity-change-concept.md)).

**Capacity and network.**

- Integration and analysis run on a separate F64 capacity [assumption, [table T6](sizing-and-costs.md)].
- Surge protection at workspace level limits individual workspaces so that exploratory queries do not crowd out integration. Overage is active when a capacity is created and costs three times the pay-as-you-go rate ([table T7](sizing-and-costs.md)).
- The materialization of Gold and the queries of the Data MCP run on the same capacity; the budget per agent step, surge protection and the load test limit their load (O78).
- Mirroring needs a running capacity. Production does not pause any capacity.
- [Section 6.4](target-architecture.md) describes the network.

## Related

- [Shared building blocks](shared-building-blocks.md)
- [Change concept: data and identity architecture](data-and-identity-change-concept.md)
- [ADR-012: One metrics engine in Gold; every consumer reads the same metric tables](../decisions/ADR-012-one-metrics-engine-in-gold.md)
- [Monitoring](monitoring.md)
- [Production target architecture: Azure SQL as system of record, Fabric for analysis](target-architecture.md)
- [Fabric access layer, PLM and ERP extension](../extensions/plm-erp-access-layer.md)
- [Fabric](../../fabric/README.md)
