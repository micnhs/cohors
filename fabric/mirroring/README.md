# Azure SQL → Fabric mirroring (PMS prototype)

The operational system of record is Azure SQL (database `pmsdb`, schema `pms`, ledger). Fabric replicates the
operational tables continuously via **mirroring** as Delta tables into OneLake. On the SQL analytics endpoint
of the mirrored database are the views `pms_analytics.*` (metrics, with the semantic model `PmsAnalytics` on top) and
`pms_ontology.*` (binding of the ontology `PmsOntology` and record source of the data agent), both in `../sql-endpoint/`.
Mirroring is the only data path into Fabric: no separate ETL pipeline, no batch schedule (setup: `../scripts/setup_fabric.py`).
On working days it runs continuously; at the weekend it is idle while the capacity is paused.

## Prerequisites

| Item | Implementation in the pilot |
|---|---|
| System-assigned managed identity (SAMI) of the SQL server | Is enabled in `infra/modules/sql.bicep` and strictly required for mirroring. Its object ID is the azd output `AZURE_SQL_SERVER_PRINCIPAL_ID` (`config.json → mirroring.sqlServerPrincipalId`). |
| Right of the SAMI on the mirrored database | The SAMI needs **Read and Write** on the mirrored database before mirroring starts. When the item is created in the portal, Fabric grants the right automatically; when it is created via the REST API, it does not. `setup_fabric.py` therefore stops at the gate `sql-mi-permission`: item permission in the portal (*Manage permissions*) and a new call with `--sql-mi-item-permission-confirmed`, alternatively workspace role Contributor via `--grant-sql-mi-workspace-role`. Do not revoke the right afterwards. |
| Tenant settings | *Service principals can call Fabric public APIs* (old name *Service principals can use Fabric APIs*) and *Users can access data stored in OneLake with apps external to Fabric*. If the second one is missing, the tables never reach the status *Replicating*. As of 2026-11-23, the OneLake setting (`OneLakeForThirdParty`) is enabled for the entire organisation; for the service principal setting, no status is available. |
| Connection from Fabric | Create a Fabric connection of type *Azure SQL Database* with the **workspace identity** or a service principal. The ID goes into `config.json → mirroring.connectionId`. |
| Database user | Create a user for the workspace identity, see the commented-out block in `infra/scripts/sql-grant.sql`. It needs `CONTROL` on the database (alternatively `ALTER ANY EXTERNAL MIRROR`, `VIEW DATABASE SECURITY STATE`, `VIEW DATABASE PERFORMANCE STATE`, `SELECT`). |
| Network | Azure SQL has **no public access** (private endpoint only). Mirroring runs through a **VNet data gateway** in the delegated subnet `fabric-gw` (`FABRIC_GATEWAY_SUBNET_PREFIX`, delegation `Microsoft.PowerPlatform/vnetaccesslinks`), which resolves the private endpoint through the private DNS zone. The Fabric connection is created with this gateway. Managed private endpoints are not needed; they cannot be used for the mirroring connection. |
| Capacity operation | The capacity runs on working days from Mon 06:00 to Fri 20:00 (Europe/Berlin) and is paused at the weekend; schedule via Logic Apps in `infra/modules/fabric-schedule.bicep`. During the pause, mirroring is idle. After the resume, the mirrored database is *Paused*; the Logic App resumes replication via `startMirroring` (fallback: portal *Resume replication* or REST `startMirroring`). Azure SQL can truncate the transaction log only after replication; a long pause makes the log grow and can trigger a reseed ([Troubleshooting](https://learn.microsoft.com/fabric/mirroring/troubleshooting#changes-to-fabric-capacity)). Runbook: `../README.md`, [Operations: weekend pause and restart](../README.md#operations-weekend-pause-and-restart). |
| Capacity | Fabric F2 or higher, or trial. Replication compute is free of charge, and so is mirroring storage up to 1 TB per CU (F2: 2 TB). While the capacity is paused, the storage is charged as OneLake storage ([Cost](https://learn.microsoft.com/fabric/mirroring/overview#cost-of-mirroring)). |

## Limitations (important because of the ledger)

According to the mirroring documentation for Azure SQL, the following, among others, are **not** mirrored:

- **Ledger history tables** and the ledger system views (`sys.database_ledger_*`). Updatable ledger *main tables* are
  mirrored, and so are **append-only** ledger tables, but not their history data.
- Temporal history tables and views.
- Columns of the types `json`, `vector`, `xml`, `sql_variant`, `geometry`/`geography`, `hierarchyid`, `image`, `text`/`ntext`
  and `rowversion`. Primary keys with `datetime2(7)` are not supported either.
- Tables without a primary key only with limitations.
- `datetime2(7)` values arrive in OneLake with 6 decimal places; the seventh digit is dropped.

**Consequence for the backend:** Operational tables get a `uniqueidentifier` or `bigint` PK. JSON payloads
are stored as `nvarchar(max)`, not as the native `json` type. Because `rowversion` is not mirrored, the
changeable tables from which the views compute count every change of a row in `change_count`; from this the backend detects
whether the mirror is current (`../README.md`, "Data freshness"). The audit evidence (ledger verification, digests) stays
**in Azure SQL**, because Fabric is purely an analysis sink and not an audit store.

## Mirroring outage

There is no export or batch substitute path. If Fabric is unreachable (weekend pause, capacity, throttling, network), or if the
mirror is readable but not yet up to date with Azure SQL (`fabric_fallback_reason = mirror_stale`), the
backend keeps computing via the existing SQL fallback (`calc_source = sql_fallback`, the same formulas as the views). Power BI
and the data agent show, until it resumes, the last mirrored state and flag it (`Data As Of`,
`Data Freshness`). While the capacity is paused, they are unreachable. Deadlines and alerts never depend on Fabric.

The **ledger history** is not exported to Fabric. It stays in Azure SQL as audit evidence (ledger views,
`sys.database_ledger_transactions`, digests in WORM storage).

## Files

- `mirroring.template.json`: template of the item definition (`MirroredDatabase`). `setup_fabric.py` replaces the placeholders `{{…}}` and the table list.
