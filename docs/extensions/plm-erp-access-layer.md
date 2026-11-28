# Planned extension: Fabric as a shared analytical access layer, PLM as the first additional source, ERP sketch

> **Phase:** Extensions (beyond the targets) · **Status:** Planned, not decided · **As of:** 2026-11-28

> Nothing in this document is implemented live in the pilot.
>
> Only the following exist:
> - this concept;
> - the **synthetic** PLM simulation under [`extensions/plm/`](../../extensions/plm/README.md): generator, landing zone files, upload script with dry run and tests;
> - the ontology draft under [`extensions/plm/ontology/`](../../extensions/plm/ontology/README.md).
>
> Code base: integration state of 2026-11-23, with the Fabric review findings B1–B6 and deadline guard R1. The current pilot state is described in [README](../README.de.md) (German) and the [Deployment guide](../pilot/installation/README.md). The Fabric add-on (profile F) is described in [fabric-add-on.md](../pilot/fabric-add-on.md).

## Contents

1. [Starting point and goal](#1-starting-point-and-goal)
2. [Target picture](#2-target-picture)
3. [Guiding principles](#3-guiding-principles)
4. [Why PLM as the first additional source](#4-why-plm-as-the-first-additional-source)
5. [Connection patterns and status](#5-connection-patterns-and-status)
6. [PLM data model (vendor-neutral)](#6-plm-data-model-vendor-neutral)
7. [Simulated PLM connection in OneLake](#7-simulated-plm-connection-in-onelake)
8. [ERP sketch](#8-erp-sketch)
9. [Governance and IP protection](#9-governance-and-ip-protection)
10. [Freshness contracts per source](#10-freshness-contracts-per-source)
11. [Consequences of working-day operation](#11-consequences-of-working-day-operation)
12. [Measurement plan without paid evals](#12-measurement-plan-without-paid-evals)
13. [Phase plan](#13-phase-plan)
14. [Open decisions](#14-open-decisions)
15. [Sources](#15-sources)

---

## 1. Starting point and goal

### Today

- **Azure SQL (Ledger)** is the operational system and the audit system: cases, signals, decisions, deadlines, reports.
- **Fabric** is optional. It mirrors this SQL data via mirroring and provides on top of it:
  - SQL views (`pms_ontology`);
  - a semantic model;
  - a virtual ontology;
  - a data agent.
- Only **Correlation** and **Risk/Criticality** may query Fabric directly via `query_pms_analytics`. If Fabric fails or is stale, the backend computes on Azure SQL (`sql_fallback`).

### Gap

The agents see signals, cases and lots. They do not see what has changed in the **design, process and supply chain** of a lot. Root-cause hypotheses therefore remain without technical evidence, for example a stem fracture caused by a process deviation.

### Goal of the extension

1. Fabric becomes the **shared analytical access layer** for all sources: one place for queries, ontology and data agent.
2. **PLM** is connected as the first additional source, with a clearly delimited benefit (section 4).
3. **ERP** is only sketched. Implementation will be decided based on the measurement results of the PLM stage.

## 2. Target picture

![Target picture of the extension](../diagrams/extension/extension-overview.svg)

*Source: [`diagrams/extension/extension-overview.mmd`](../diagrams/extension/extension-overview.mmd). PNG: [`extension-overview.png`](../diagrams/extension/extension-overview.png).*

| Layer | Responsibility | Stays / new |
|---|---|---|
| **Azure SQL (Ledger)** | Operational system and audit system: case state, decisions, deadlines, **evidence snapshots** | stays; snapshot table new (backend) |
| **Fabric / OneLake** | Read-only copies per source; views, semantic model, ontology, data agent | stays; extended by PLM item and PLM views |
| **PLM source** | Parts, revisions, bills of materials, changes with effectivity, verification, references to technical documentation and risk management file | new (simulated at first) |
| **ERP source** | Lots, production orders, genealogy, shipments, QM/CAPA | sketch |
| **Agents** | Correlation and Risk read PLM context via Fabric; the Medical Verifier does not | extend tool scope (backend) |

Fabric holds **no operational case state**. Mirrored case and source data exist there only as a read-only copy.

## 3. Guiding principles

| # | Principle | Rationale |
|---|---|---|
| P1 | **SQL remains the system of record.** If PLM or ERP evidence feeds into a case decision, the backend stores it as a **snapshot in SQL**: source, object ID, revision, `source_modified_at`, retrieval time, hash. | ISO 13485 §4.2.5 (control of records); MDR Art. 10(8) (retention of documentation). A Fabric query cannot be reproduced later because mirrors and retention change. |
| P2 | **Each source has its own freshness contract** (section 10). | "Fabric is running" does not mean "data is fresh". A stale PLM state must not silently appear as current. |
| P3 | **The Medical Verifier gets no PLM access.** | The independent second opinion should judge clinically, not on the basis of root-cause hypotheses. In the pilot, the backend enforces the isolation with a tool allowlist per agent and a context filter ([agent orchestration](../pilot/architecture/agent-orchestration.md#isolation-and-the-blinded-verifier)). |
| P4 | **Deadlines never depend on Fabric, PLM or ERP.** | MDR Art. 87: deadlines run from awareness. Deadline Watch computes exclusively on SQL, even if Fabric is unavailable or throttled or the mirror lags behind; MDR deadlines count calendar days. |
| P5 | **A hint, not proof.** PLM hits are hypothesis hints for Correlation and Risk. | An effective deviation per lot shows temporal and structural proximity, but no causality. Assessment and decision remain with Medical, RA and PRRC. |
| P6 | **Data minimisation.** From PLM only metadata and references, no CAD files and no document contents. | IP protection (section 9). |

## 4. Why PLM as the first additional source

Business benefit in the example case Gelvaro Pro (fictional):

- Cluster of stem fractures in lot **GLVR-2025-015**.
- Today, Correlation only sees the signal cluster per lot.
- With PLM, the following becomes visible:
  - A **deviation** applied to exactly this lot: tool change at the neck-stem radius only after 1400 instead of after 1000 parts.
  - It concerns the process parameter and the hazard **fatigue fracture** in the risk management file.
  - A **retained-sample test** of this lot failed.
  - An **ECO** (CAPA action) only takes effect for later lots.

| Question | Without PLM | With PLM |
|---|---|---|
| What distinguishes the conspicuous lot? | signal rate only | effective changes and deviations, affected parameters |
| Does the deviation concern a known hazard? | search the risk management file manually | `RiskRef` per change |
| Is the corrective action already effective? | ask manufacturing | effectivity by date or lot |
| Other lots affected? | unclear | confounder visible (supplier change in GLVR-2025-033) |

ERP only follows afterwards. Many ERP questions (shipments, genealogy) concern the **scope** of actions (FSCA scope), not the cause. In addition, the connection effort is higher (section 8).

## 5. Connection patterns and status

Checked against Microsoft Learn: November 2026. Re-check before any implementation.

| Pattern | How it works | Status (Learn) | Suitability |
|---|---|---|---|
| **Database Mirroring** (e.g. Azure SQL, SQL Server, Oracle, SAP via Datasphere) | Continuous replication into Delta tables, changes from approx. 15 s | Azure SQL, SQL Server, Oracle and SAP without preview label; individual sources (e.g. MySQL) preview | Pilot SQL (existing); ERP databases; PLM, if its database is supported and accessible |
| **Open Mirroring** | Your own application or a partner writes change files (Parquet/CSV with `_metadata.json`, `__rowMarker__`) to a landing zone | without preview label; partner ecosystem e.g. CData | **PLM simulation** and PLM connection via export/API if no mirroring connector exists |
| **Metadata Mirroring / Shortcuts** | No copy; reference to data in ADLS, S3, Databricks Unity Catalog, among others | Shortcuts GA; individual catalogues preview (e.g. Dremio) | PLM or ERP exports already reside in the lake as Delta/Parquet, e.g. Dynamics 365 *Link to Fabric* |
| **Copy Job** (Data Factory) | Scheduled full or incremental copy; CDC per connector | Copy Job GA; CDC for individual sources preview | Master data with a low rate of change; sources without mirroring |

**Choice for PLM in this stage:** Open Mirroring.

- Can be simulated without operating a PLM system.
- The same pattern that partner connectors or a custom exporter will use later.
- Upsert and delete via `__rowMarker__` represent PLM life cycles. Example: ECO from `IN_REVIEW` to `RELEASED`.

Cross-connection: Fabric allows queries across items in the same workspace with three-part names, e.g. `PlmSimulation.plm.change_item` with `pms_ontology.dim_lot` ([Learn: Cross-database queries](https://learn.microsoft.com/fabric/mirroring/overview#cross-database-queries)). Whether the ontology binds such views via Direct Lake or via a shortcut is `[verify]` in phase 2 of this extension (section 13).

## 6. PLM data model (vendor-neutral)

Twelve tables in the schema `plm`. Details and columns: [`extensions/plm/README.md`](../../extensions/plm/README.md).

| Area | Tables | Purpose |
|---|---|---|
| Structure | `part`, `part_revision`, `bom_line` | Parts and assemblies with revision and lifecycle; eBOM and mBOM/process plan |
| Process | `process_parameter` | Nominal values and limits per operation, e.g. tool life |
| Materials, supply chain | `material`, `supplier` | Material standards, suppliers and qualification status |
| Changes | `change_item`, `change_effectivity`, `change_affected_item` | ECR, ECO, deviation, supplier change; effectivity **by lot or date**; affected parts and parameters |
| Verification | `design_verification` | e.g. stem fatigue test, including retained-sample test per lot |
| References | `document_ref`, `risk_ref` | Technical documentation (MDR Annex II/III) and risk management file (ISO 14971, hazard ID); **references only** |

**Bridges to the existing model:**

| Target | Join |
|---|---|
| `DeviceMaster` | via `part.basic_udi_di` = `dim_device.basic_udi_di` (assemblies only) |
| `Lot` | via `change_effectivity.lot_number` or the date interval against `dim_lot.manufacturing_date` |

**Vendor mapping:** Teamcenter, Windchill, 3DEXPERIENCE and Aras are mapped in [`extensions/plm/README.md`](../../extensions/plm/README.md#mapping-to-commercial-plm-systems-verify) for orientation only. All mappings are `[verify]`. They will only be substantiated once a system is chosen.

## 7. Simulated PLM connection in OneLake

![PLM detail](../diagrams/extension/extension-plm-detail.svg)

*Source: [`diagrams/extension/extension-plm-detail.mmd`](../diagrams/extension/extension-plm-detail.mmd). PNG: [`extension-plm-detail.png`](../diagrams/extension/extension-plm-detail.png).*

| Component | File | Status |
|---|---|---|
| Generator (seed 20251114, standard library only) | [`generate_plm_testdata.py`](../../extensions/plm/generate_plm_testdata.py) | done, deterministic |
| Landing zone files | [`landing_zone_out/`](../../extensions/plm/landing_zone_out/) | 27 files, 85 rows (initial load plus 3 updates), SHA-256 in the manifest |
| Upload with dry run | [`upload_landing_zone.py`](../../extensions/plm/upload_landing_zone.py) | dry run by default; `--execute` required; never overwrites |
| Tests | [`tests/test_plm_testdata.py`](../../extensions/plm/tests/test_plm_testdata.py) | 16 tests: format, references, seed consistency, scenario, negative controls, upload plan |
| Upload guide | [`UPLOAD.md`](../../extensions/plm/UPLOAD.md) | for the platform team |
| Ontology draft | [`ontology/README.md`](../../extensions/plm/ontology/README.md) | draft, not bound |

**What the data delivers:**

- They make the hypothesis "process deviation → stem fracture in GLVR-2025-015" **testable**: deviation, parameter, hazard and retained-sample FAIL are linked via effectivity per lot.
- They **do not prove it**. The shortened pickling time deliberately does not belong to PLM; it would be ERP or MES evidence.

**Controls:**

| Control | Expectation |
|---|---|
| Negative control GLVR-2024-077 | no effective change |
| Negative control Lorvinta (all lots) | no changes |
| Confounder | Supplier change of the coating only affects GLVR-2025-033, with a different hazard (loosening) |
| CAPA ECO | effective only from 2025-12-01, **not retroactive** |
| Increment | ECO is set from `IN_REVIEW` to `RELEASED` via `__rowMarker__ = 1` |

**Uploading:** only by the platform team, and only once the pilot workspace is in place and the Fabric proof for Wednesday is green. The target is a **separate** item "Mirrored Database (Open mirroring)" `PlmSimulation`. It has no dependency on the backend, agents or SQL.

## 8. ERP sketch

| ERP object | Business benefit for PMS | Bridge |
|---|---|---|
| Lot / batch master | Manufacturing date, status, release; reconciliation with `dim_lot` | `lot_number` |
| Production order with actual data | Actual process data, e.g. pickling time (MES or ERP confirmation) | Order → lot |
| Genealogy | Component lots → finished-product lot; affected lots in the case of supplier defects | Lot ↔ lot |
| Shipments | Quantities per market and customer → **denominator** for rates and **FSCA scope** (countries, customers) | Lot → delivery |
| QM notifications / CAPA | Internal complaints, CAPA status; reconciliation with `capa_ref` from PLM | CAPA number |

| ERP path | Pattern | Notes |
|---|---|---|
| **SAP S/4HANA, ECC, BW** | Mirroring for SAP via SAP Datasphere (replication flow → ADLS Gen2 → Mirrored SAP) | Requires Datasphere with Premium Outbound Integration (SAP licence). Load Type "Initial and Delta" or "Initial Only". Alternative: Open Mirroring partner. |
| **Dynamics 365 Finance & Operations / SCM** | *Link to Fabric* (Dataverse → OneLake, shortcuts) | F&O tables must have **Change Tracking** enabled, otherwise they are missing. |
| Other ERP | Database Mirroring (if the DB is supported), Open Mirroring or Copy Job | depending on the access options |

ERP data contains personal data, such as customer and delivery addresses and contact persons. Before any connection, a **column selection** (only market, country, quantity, date) and a GDPR review are required.

## 9. Governance and IP protection

PLM data is intellectual property with a high protection requirement: design, process windows, suppliers.

| Topic | Requirement |
|---|---|
| **What mirroring does not carry over** | Permissions of the source (PLM roles, project and export control) and sensitivity labels of the source are **not** carried over. RLS, OLS and DDM do not take effect automatically in the mirrored copy. Access must be defined anew in Fabric. |
| Workspace separation | PLM item in its own workspace or with its own item sharing (*Share* at item level). Agent or data agent identity only with read permission on the required views. |
| Minimisation | Only metadata and references (`drawing_ref`, `document_id`). No drawings, CAD files or document contents in OneLake. |
| Agent access | Only Correlation and Risk via `query_pms_analytics`, with extension of the tool scope in the backend. **No** access for the Medical Verifier, Intake and Regulatory Reporting. |
| Labels | Apply a dedicated sensitivity label to Fabric items and the semantic model (e.g. "Confidential – Design"), selected by information security. |
| Records | Decision-relevant evidence is stored as a snapshot in SQL (P1). OneLake retention (default 1 day for new mirrored databases) is **not** a record-keeping location. |
| Synthetic data | Every row carries `data_origin = SYNTHETIC`. The upload script rejects data without this marking. |

## 10. Freshness contracts per source

| Source | Freshness signal | Threshold (proposal) | Behaviour on violation |
|---|---|---|---|
| Azure SQL → Fabric (existing), backend | Replication watermark of the source tables (row count plus the sum of `change_count`) against `pms_analytics.v_replication_watermark`, before every read | Exact match, no tolerance (implemented) | Backend computes on Azure SQL and marks the result `calc_source = sql_fallback` with the reason, for example `mirror_stale`. Already implemented (B1–B6). |
| Azure SQL → Fabric (existing), display | Heartbeat (`FABRIC_HEARTBEAT_SECONDS`, off by default, 300 s in the pilot) and report staleness (`FABRIC_REPORT_STALE_SECONDS` = 300) | Heartbeat interval plus 5 min (pilot value, not an agreed SLO) | `Data Freshness` in Power BI and the data agent shows `delayed`, or `unverified` without a heartbeat. No effect on the backend, which compares the watermark exactly. Already implemented (B1–B6). |
| PLM → Fabric | `max(source_modified_at)` per table against the export time; replication status of the item | 24 h on working days (PLM changes are rare and subject to release) | No fallback: Correlation and Risk receive "PLM context not available / as of <date>". No silent use of stale data. |
| ERP → Fabric | Replication status; `max(changed_at)` | 4 h on working days (shipments) | as for PLM |

The backend implements the contracts. The prompt alone is not enough for this. Until then, PLM context can only be used manually in the data agent.

## 11. Consequences of working-day operation

The F2 capacity is paused **Fri 20:00 – Mon 06:00 (Europe/Berlin)** (see [Operations, Fabric capacity pause](../pilot/installation/operations.md#fabric-capacity-pause)).

| Area | Consequence | Countermeasure |
|---|---|---|
| PLM Open Mirroring | While the capacity is paused, nothing replicates. Files placed at the weekend are only processed after resuming. On Mondays, the item may be in **Paused** state. | The exporter or the platform team uploads only on working days. The schedule resumes the capacity Mon–Fri at 06:00 and idempotently starts only the mirrored Azure SQL database from `FABRIC_MIRRORED_DATABASE_ID` ([fabric/README](../../fabric/README.md#operations-weekend-pause-and-restart)). For Open Mirroring items such as PlmSimulation, choose "Resume replication" after the resume or extend the schedule. |
| Azure SQL mirroring (`mdb_pms_sql`) | During the pause, Azure SQL cannot truncate the transaction log; it grows. Before it reaches the maximum size and write operations fail, an automatic reseed truncates the log and sets up mirroring again with a new initial snapshot, instead of resuming where it stopped. During the reseed, the backend reports `mirror_stale` and computes on Azure SQL. | After the restart, check `reseed_state` and `log_reuse_wait_desc` (queries in [fabric/README](../../fabric/README.md#operations-weekend-pause-and-restart), "Transaction log and reseed"). |
| Agents at the weekend | No PLM context; Fabric metrics come from SQL | Note in the agent context; case work remains possible |
| Deadlines | **no** impact (P4) | – |
| Costs | Capacity is dropped for around 58 of 168 hours; OneLake storage continues to be charged | Estimate, not a budget |
| Additional load on F2 | One more mirrored item; replication itself consumes no CUs, queries do | Measurement in phase 2 of this extension (section 12) |

## 12. Measurement plan without paid evals

No LLM eval runs. Measurement is deterministic or uses built-in tools.

| # | Metric | Method | Target |
|---|---|---|---|
| M1 | Data integrity of the simulation | `python -m pytest extensions\plm\tests -q` | 16/16 green (met) |
| M2 | Upload completeness | Rows per table in the SQL analytics endpoint against `manifest.json`; spot check ECO `RELEASED` | 100% match |
| M3 | Effectivity resolution | Query of the draft view `fact_plm_change_lot` against the expectation table in the ontology draft | Hits exactly for GLVR-2025-015 and GLVR-2025-033; **0** for the negative controls |
| M4 | Freshness | Time from upload to visibility in the SQL endpoint; restart on Mondays | documented; Monday < 30 min after resume |
| M5 | Capacity load | Fabric Capacity Metrics App: CU consumption with and without PLM queries | F2 without sustained throttling |
| M6 | Data agent answers | The four example questions from the ontology draft, checked manually. Costs capacity CUs, but no eval runs. | correct lots, negative check without hits |
| M7 | Verifier isolation | Configuration and code review of the tool scope (static) | no PLM or Fabric tool for the Verifier |

## 13. Phase plan

| Phase | Content | Responsible | Prerequisite | Result |
|---|---|---|---|---|
| **0** (done) | Concept, data model, synthetic data, upload script, ontology draft | Documentation | – | this document, `extensions/plm/` |
| **1** | Create item `PlmSimulation`, upload, clarify `[verify]` points, M2 and M4 | Platform team | Fabric proof Wednesday green; working day | Log with row counts |
| **2** | PLM views and ontology binding, data agent source, tool scope for Correlation/Risk, freshness contract, snapshot table in SQL; M3, M5–M7 | Backend team | Phase 1 green | measurable PLM context for two agents |
| **3** | Assessment and decision: real PLM system, connection path, IP approval | Business department, information security | Phase 2 measurements | Go/No-Go real PLM |
| **4** (option) | ERP: first shipments and genealogy (FSCA scope, denominator) | Backend team, platform team | Decision in Phase 3 | ERP item |

## 14. Open decisions

The identifiers A1–A8 apply only to this extension. They are not to be confused with the interim rules E1–E8 on reporting deadlines in [README](../README.de.md) (German) and [API contract](../pilot/api-contract.md).

| # | Decision | Options | Who |
|---|---|---|---|
| A1 | Which PLM system (real) | Teamcenter, Windchill, 3DEXPERIENCE, Aras, other | Business department |
| A2 | Connection path for the real PLM | Partner Open Mirroring, own exporter, Database Mirroring of the PLM database | Architecture |
| A3 | Schema of the evidence snapshots in SQL | own table vs. extension of the existing evidence store | Backend team |
| A4 | Freshness thresholds per source | Proposals in section 10 | Business department, backend team |
| A5 | Automated weekend pause | **no longer an open decision:** automated via IaC (state of 2026-11-23: Logic Apps with managed identity, additive template `infra/fabric-addon.bicep`); rollout pending | Platform team |
| A6 | Is F2 sufficient with a PLM item and queries? | measure (M5), only then decide | Platform team |
| A7 | Workspace separation for PLM | own workspace vs. item sharing | Information security |
| A8 | ERP scope and GDPR column selection | shipments/genealogy first vs. QM/CAPA | Business department, data protection |

## 15. Sources

**Microsoft Learn** (checked November 2026):
- [Mirroring overview](https://learn.microsoft.com/fabric/mirroring/overview): types, costs, pause, cross-database queries, retention
- [Open Mirroring](https://learn.microsoft.com/fabric/mirroring/open-mirroring), [Landing zone format](https://learn.microsoft.com/fabric/mirroring/open-mirroring-landing-zone-format), [Partners](https://learn.microsoft.com/fabric/mirroring/open-mirroring-partners-ecosystem)
- [Mirroring SAP](https://learn.microsoft.com/fabric/mirroring/sap), [SAP Datasphere tutorial](https://learn.microsoft.com/fabric/mirroring/sap-datasphere-tutorial)
- [Copy Job](https://learn.microsoft.com/fabric/data-factory/what-is-copy-job), [CDC in Copy Job](https://learn.microsoft.com/fabric/data-factory/cdc-copy-job)
- [Dynamics 365 Link to Fabric](https://learn.microsoft.com/power-apps/maker/data-platform/azure-synapse-link-view-in-fabric)
- [OneLake shortcuts](https://learn.microsoft.com/fabric/onelake/onelake-shortcuts)
- [Pausing and resuming the capacity](https://learn.microsoft.com/fabric/enterprise/pause-resume), [Mirroring troubleshooting](https://learn.microsoft.com/fabric/mirroring/troubleshooting#changes-to-fabric-capacity)
- [Automatic reseed for Azure SQL Database](https://learn.microsoft.com/fabric/mirroring/azure-sql-database-automatic-reseed): page dated 2025-10-15, retrieved 2026-11-24

**Regulatory:**
- Regulation (EU) 2017/745 (MDR), Art. 10(8) and (13), Art. 87, Annex II/III: [EUR-Lex](https://eur-lex.europa.eu/eli/reg/2017/745/oj)
- ISO 13485:2016 §4.2.5; ISO 14971:2019 (standard texts subject to charge, not linked)
