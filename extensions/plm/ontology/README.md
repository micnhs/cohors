# Draft: PLM ontology extension (planned, not bound)

> **Status:** Draft only.
> - None of this is bound to the live ontology `PmsOntology`.
> - This draft does not change `fabric/**`. Core decides on and carries out the adoption, after Phase 2 of the [planned extension](../../../docs/fabric-access-layer-plm-erp.md).
> - Data basis: the **synthetic** landing zone in [`../landing_zone_out/`](../landing_zone_out/).

## 1. Goal

The existing chain *Signal/Case → Lot → DeviceMaster* is extended with the design and change status. This makes it possible to ask:

- Which changes and deviations were effective for the affected lot?
- Which process parameters, parts and risk management file entries does this concern?
- Which verification results exist for this?

The answers are **hypothesis hints** for Correlation and Risk. They are **not proof of cause**.

## 2. Entities (proposed)

| Entity | Backing view (draft) | Key | Source in the landing zone schema `plm` |
|---|---|---|---|
| `Part` | `dim_plm_part` | `part_id` | `part` |
| `PartRevision` | `dim_plm_part_revision` | `revision_id` | `part_revision` |
| `Material` | `dim_plm_material` | `material_id` | `material` |
| `Supplier` | `dim_plm_supplier` | `supplier_id` | `supplier` |
| `ProcessParameter` | `dim_plm_process_parameter` | `parameter_id` | `process_parameter` |
| `ChangeItem` (ECR/ECO/deviation/supplier change) | `dim_plm_change` | `change_id` | `change_item` |
| `ChangeEffectivity` | `fact_plm_change_lot` *(resolved per lot, see §4)* | `effectivity_id` + `lot_id` | `change_effectivity` + `dim_lot` |
| `DesignVerification` | `fact_plm_design_verification` | `dv_result_id` | `design_verification` |
| `TechDocRef` | `dim_plm_document_ref` | `doc_ref_id` | `document_ref` (MDR Annex II/III) |
| `RiskRef` | `dim_plm_risk_ref` | `risk_ref_id` | `risk_ref` (ISO 14971, hazard ID) |

## 3. Relationships

| Relationship | From → To | Join |
|---|---|---|
| `Part Realizes Device` | Part → DeviceMaster | `part.basic_udi_di = dim_device.basic_udi_di`, only for `part_type = 'ASSEMBLY'` |
| `Revision Of Part` | PartRevision → Part | `part_id` |
| `BOM Child` | PartRevision → Part | `bom_line.parent_revision_id` → `child_part_id` |
| `Part Made Of` | Part → Material | `material_id` |
| `Part Supplied By` | Part → Supplier | `supplier_id` |
| `Parameter Of Plan` | ProcessParameter → PartRevision | `process_parameter.revision_id` |
| `Change Affects` | ChangeItem → Part / ProcessParameter | `change_affected_item.part_id` / `affected_parameter_id` |
| **`Change Effective For Lot`** | ChangeItem → **Lot** (existing) | §4 |
| `Linked To Hazard` | ChangeItem / Part → RiskRef | `risk_ref.object_type` + `object_id` |
| `DV Tested Lot` | DesignVerification → Lot | `design_verification.lot_number = dim_lot.lot_number` (retained samples only) |
| `Documented In` | Part / ChangeItem → TechDocRef | `document_ref.object_type` + `object_id` |

Existing edges remain unchanged: `Signal About Lot`, `Case Concerns Lot`, `Lot Of Device`. This gives the path
**Signal → Lot → (Change Effective For Lot) → ChangeItem → ProcessParameter/RiskRef**.

## 4. Resolving effectivity per lot (draft view)

Effectivity is **materialised in advance or resolved as a view** and not left to the ontology at runtime:

- Lot: `effectivity_type = 'LOT'` with equality on the lot number.
- Date: `effectivity_type = 'DATE'` with `manufacturing_date` in the interval `[date_from, date_to)`.
- Only changes in status `RELEASED` (ECO) or `CLOSED` (implemented deviation or supplier change) are effective. `APPROVED` (ECR) and `IN_REVIEW` do not yet apply to a lot or date.

```sql
-- Draft; cross-item query in the same workspace [verify: three-part names between
-- SQL analytics endpoint mdb_pms_sql and PlmSimulation, or a shortcut into a shared lakehouse]
CREATE VIEW pms_ontology.fact_plm_change_lot AS
SELECT e.effectivity_id, c.change_id, l.lot_id, l.lot_number, c.change_type, c.status,
       e.effectivity_type, e.date_from, e.date_to
FROM   PlmSimulation.plm.change_effectivity AS e
JOIN   PlmSimulation.plm.change_item        AS c ON c.change_id = e.change_id
JOIN   PlmSimulation.plm.part               AS p ON p.device_model = e.device_model
                                               AND p.part_type = 'ASSEMBLY'
JOIN   pms_ontology.dim_device              AS d ON d.basic_udi_di = p.basic_udi_di
JOIN   pms_ontology.dim_lot                 AS l ON l.device_id = d.device_id
WHERE  c.status IN ('RELEASED', 'CLOSED')
  AND  (   ( e.effectivity_type = 'LOT'  AND l.lot_number = e.lot_number )
        OR ( e.effectivity_type = 'DATE' AND l.manufacturing_date >= e.date_from
             AND (e.date_to IS NULL OR l.manufacturing_date < e.date_to) ) );
```

Expectation with the synthetic data. The tests in `../tests/` check the same at file level.

| Lot | Effective PLM entries |
|---|---|
| GLVR-2025-015 | `DEV-GLVR-2025-002` (tool change after 1400 instead of 1000 parts → `HAZ-GLVR-02`), DV-005 FAIL |
| GLVR-2025-033 | `CR-GLVR-2025-012` (supplier change for the coating → `HAZ-GLVR-07`, confounder) |
| GLVR-2024-077 | none (negative control) |
| LRV-* | none (negative control) |
| future lots from 2025-12-01 (none in the seed) | `ECO-GLVR-2025-011` (CAPA action, not retroactive) |

## 5. Example questions for the data agent (after binding)

1. "Which released changes or deviations were effective for lot GLVR-2025-015, and which process parameters do they affect?"
2. "Are there design verifications with the result FAIL for lots that have signals with an IMDRF code for fracture?"
3. "Which hazards from the risk management file are linked to changes that are effective for lots with open cases?"
4. Negative check: "Which changes affect Lorvinta LRV-CR-4?" → expected **none**.

## 6. Guardrails

- **Verifier without PLM:** `medical_verifier` gets neither ontology nor PLM access. Isolation is a target requirement here; Core is responsible for the technical enforcement via the tool scope (see [agent overview §3.5](../../../docs/ai-agents-tasks-methods-data-basis.md#35-microsoft-fabric-ontology-semantic-model-data-agent-optional)).
- **Snapshot in SQL:** If PLM evidence feeds into a case decision, the backend stores it in SQL as a snapshot with source ID, revision, `source_modified_at` and retrieval time (ISO 13485 §4.2.5, MDR Art. 10(13)). The ontology is **not** the place of record.
- **No deadline dependency:** Deadline Watch and deadline calculation never use PLM/Fabric.
- **IP protection:** Drawings and documents are only referenced (`drawing_ref`, `doc_ref_id`); there are no file contents in the landing zone.
