# PLM simulation (planned extension) – SYNTHETIC DATA

> **Status: planned / simulation.** This directory belongs to the planned extension from
> [docs/extensions/plm-erp-access-layer.md](../../docs/extensions/plm-erp-access-layer.md).
> It is **not** part of the running pilot: the backend, agents, Fabric setup and the infrastructure do not access it.
> All data is **synthetic and fictional** (`data_origin = SYNTHETIC`). It does not come from any real PLM system.

## Purpose

A vendor-neutral PLM extract for **Gelvaro Pro (GLVR-STEM-12)** is generated as an
**Open Mirroring landing zone** for OneLake. This makes it possible to play through the first additional source of the extension
without a real PLM system. The goal is the test question
"Was there an effective design or process change for lot **GLVR-2025-015** to a feature
that controls the hazard *stem fatigue fracture* (HAZ-GLVR-02)?"

The data makes this hypothesis **testable**. It **does not prove it**. Whether a causal relationship exists
is assessed by Medical/RA and the QM system (CAPA-2025-0117), not by the data.

## Contents

| File | Purpose |
|---|---|
| `generate_plm_testdata.py` | Generates the data set deterministically (standard library only; `--seed`, default 20251114). Writes `landing_zone_out/`. |
| `landing_zone_out/` | Generated landing zone (27 files, 85 rows, approx. 32 KB), including `manifest.json` with SHA-256 per file. Is checked in; a test checks that it matches the generator. |
| `upload_landing_zone.py` | Upload to OneLake. **The default is a dry run**; files are uploaded only with `--execute`. Never overwrites; manifest and checksum verification. |
| [`UPLOAD.md`](UPLOAD.md) | Quick guide for the platform team: upload only after a green Fabric proof. |
| `tests/test_plm_testdata.py` | 16 integrity tests (format, referential integrity, effectivity, negative controls, determinism, upload protection). |
| [`ontology/`](ontology/README.md) | Draft of the ontology extension (Part, PartRevision, ChangeOrder …) and its relationships to Lot/Device/Signal. |

```powershell
python extensions\plm\generate_plm_testdata.py           # regenerate the landing zone
python -m pytest extensions\plm\tests -q                 # integrity tests
python extensions\plm\upload_landing_zone.py --workspace-id <GUID> --mirrored-db-id <GUID>   # dry run
```

## Vendor-neutral PLM model (schema `plm`)

| Table | Key | Content |
|---|---|---|
| `part` | `part_id` | Parts, assemblies, features and process plans (`part_type` ASSEMBLY/COMPONENT/FEATURE/PROCESS_PLAN), material, supplier, drawing; `basic_udi_di` only for ASSEMBLY as a bridge to `DeviceMaster` |
| `part_revision` | `revision_id` | Revisions with life cycle (IN_REVIEW → RELEASED → SUPERSEDED), release date, releasing change |
| `bom_line` | `bom_line_id` | eBOM (design) and mBOM (manufacturing with operations M10–M40) |
| `process_parameter` | `parameter_id` | Nominal values and limits per process plan revision, e.g. transition radius 2.00 mm (1.80–2.20), tool change 1000 parts, alpha case ≤ 5 µm |
| `change_item` | `change_id` | ECR, ECO, temporary deviation (DEVIATION), supplier change (SUPPLIER_CHANGE); status, CAPA reference |
| `change_effectivity` | `effectivity_id` | Effectivity by **lot** (`lot_number`) or **date** (`date_from`/`date_to`, relative to the manufacturing date of the lot) |
| `change_affected_item` | `affected_id` | Affected parts, revisions and parameters of a change |
| `material`, `supplier` | `material_id`, `supplier_id` | Materials (standard reference) and suppliers (qualification status) |
| `design_verification` | `dv_result_id` | Results of the design verification (DV-GLVR-01 stem fatigue ISO 7206-4, DV-GLVR-02 neck region ISO 7206-6) and retained-sample test |
| `document_ref` | `doc_ref_id` | References to the technical documentation TD-GLVR-01…06 (MDR Annex II/III); document contents remain in the document system |
| `risk_ref` | `risk_ref_id` | References to the risk management file (ISO 14971, TD-GLVR-03): which part, which parameter and which change controls or affects which hazard |

All tables have the columns `data_origin` (always `SYNTHETIC`) and `source_modified_at`.
This column carries the source timestamp for the freshness contract.

## Scenario and controls

The fictional IDs from the Cohors seed are reused (`backend/app/seed_data/devices.json`, `technical_data.json`):
lots, manufacturing dates, hazards HAZ-GLVR-02/-07, DV tests, TD documents and CAPA-2025-0117.
A test checks that they match the seed.

| Lot / device | PLM finding (synthetic) | Role in the test |
|---|---|---|
| **GLVR-2025-015** | `DEV-GLVR-2025-002`: temporary deviation (tool change M20 after 1400 instead of 1000 parts), effective only for this lot; affects parameter `PP-GLVR-B-04`, which controls HAZ-GLVR-02. Retained-sample test FAIL (fracture at 4.1 million cycles). | Hypothesis **testable** |
| GLVR-2024-077 | no effective change | Negative control (clean lot) |
| GLVR-2025-033 | `CR-GLVR-2025-012`: plasma torch change for the coating; concerns HAZ-GLVR-07 (loosening), not HAZ-GLVR-02 | Confounder/negative control for the fracture hypothesis |
| Lorvinta LRV-CR-4 (3 lots) | Parts and revisions, no changes | Negative control (device without change) |
| `ECO-GLVR-2025-011` (CAPA follow-up) | Process plan Rev. C, effective from 2025-12-01 | Checks that the CAPA change does **not retroactively** affect old lots |

The shortened pickling time mentioned in the seed is deliberately **not** in the PLM extract.
The actual process data belongs to ERP/MES (see the ERP sketch in the concept). This shows that PLM alone does not fully prove the cause.

The landing zone contains an initial load `00000000000000000001.csv`, without `__rowMarker__`; according to Learn, the file is then treated as an insert.
For `change_item` and `part_revision`, an incremental file `00000000000000000002.csv` follows, with `__rowMarker__ = 1` (update) as the last column.
It represents the release of ECO-GLVR-2025-011.

## Mapping to commercial PLM systems `[verify]`

This mapping is for orientation only and is **not checked against a specific installation**.
Object names depend on version, data model customisation and licence. Before a real connection, the following applies:
Verify the mapping with the PLM team and the vendor documentation.

| Neutral | Siemens Teamcenter | PTC Windchill | Dassault 3DEXPERIENCE | Aras Innovator |
|---|---|---|---|---|
| `part` / `part_revision` | Item / Item Revision `[verify]` | WTPart (Iteration/Version) `[verify]` | Physical Product / VPMReference `[verify]` | Part (Generation/Revision) `[verify]` |
| `bom_line` | BOM Line (BOM View Revision) `[verify]` | WTPartUsageLink `[verify]` | Instance (Product Structure) `[verify]` | Part BOM `[verify]` |
| `change_item` (ECR/ECO) | Change Request / Change Notice `[verify]` | Change Request / Change Notice / Change Task `[verify]` | Change Request / Change Order / Change Action `[verify]` | ECR / ECN / Express ECO `[verify]` |
| `change_item` (Deviation) | Deviation/Waiver (configuration-dependent) `[verify]` | Variance (Deviation/Waiver) `[verify]` | configuration-dependent `[verify]` | configuration-dependent `[verify]` |
| `change_effectivity` | Effectivity (Unit/Date) `[verify]` | Effectivity (Date/Lot/Serial) `[verify]` | Effectivity (Configuration) `[verify]` | Effectivity (solution-dependent) `[verify]` |
| `document_ref` | Dataset / Document Revision `[verify]` | WTDocument `[verify]` | Document `[verify]` | Document `[verify]` |

## Limitations

- Synthetic data only. No IP protection needed, but **real PLM data** needs classification,
  an access model and labels in Fabric (see the concept, Governance section).
- The CSV format and `_metadata.json` follow
  [Open mirroring landing zone requirements](https://learn.microsoft.com/fabric/mirroring/open-mirroring-landing-zone-format).
  Not yet checked live (`[verify]` at the first upload):
  - Acceptance of the CSV variant with `SchemaDefinition`.
  - Column order of the initial load without `__rowMarker__`.
  - Type mapping `IDate`/`DateTime`.
- No agent and no backend path uses this data. For any use, the principles of the concept apply:
  - Snapshot in SQL.
  - No PLM access for the Medical Verifier.
  - Deadlines never dependent on PLM.
