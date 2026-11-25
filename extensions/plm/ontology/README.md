# Entwurf: Ontologie-Erweiterung PLM (geplant, nicht gebunden)

> **Status:** Nur Entwurf.
> - Nichts davon ist an die Live-Ontologie `PmsOntology` gebunden.
> - Dieser Entwurf ändert `fabric/**` nicht. Die Übernahme entscheidet und erledigt Core, nach Phase 2 der [Ausbaustufe](../../../docs/Ausbaustufe_Fabric_Zugriffsschicht_PLM_ERP.md).
> - Datenbasis: die **synthetische** Landing Zone in [`../landing_zone_out/`](../landing_zone_out/).

## 1. Ziel

Die bestehende Kette *Signal/Case → Lot → DeviceMaster* wird um den Konstruktions- und Änderungsstand erweitert. Damit lässt sich fragen:

- Welche Änderungen und Abweichungen waren für die betroffene Charge wirksam?
- Welche Prozessparameter, Bauteile und Risikoakten-Einträge betrifft das?
- Welche Verifikationsergebnisse liegen dazu vor?

Die Antworten sind **Hypothesen-Hinweise** für Correlation und Risk. Sie sind **kein Ursachennachweis**.

## 2. Entitäten (vorgeschlagen)

| Entität | Backing-View (Entwurf) | Schlüssel | Quelle im Landing-Zone-Schema `plm` |
|---|---|---|---|
| `Part` | `dim_plm_part` | `part_id` | `part` |
| `PartRevision` | `dim_plm_part_revision` | `revision_id` | `part_revision` |
| `Material` | `dim_plm_material` | `material_id` | `material` |
| `Supplier` | `dim_plm_supplier` | `supplier_id` | `supplier` |
| `ProcessParameter` | `dim_plm_process_parameter` | `parameter_id` | `process_parameter` |
| `ChangeItem` (ECR/ECO/Abweichung/Lieferantenwechsel) | `dim_plm_change` | `change_id` | `change_item` |
| `ChangeEffectivity` | `fact_plm_change_lot` *(aufgelöst je Charge, s. §4)* | `effectivity_id` + `lot_id` | `change_effectivity` + `dim_lot` |
| `DesignVerification` | `fact_plm_design_verification` | `dv_result_id` | `design_verification` |
| `TechDocRef` | `dim_plm_document_ref` | `doc_ref_id` | `document_ref` (MDR Anhang II/III) |
| `RiskRef` | `dim_plm_risk_ref` | `risk_ref_id` | `risk_ref` (ISO 14971, Hazard-ID) |

## 3. Beziehungen

| Beziehung | Von → Nach | Join |
|---|---|---|
| `Part Realizes Device` | Part → DeviceMaster | `part.basic_udi_di = dim_device.basic_udi_di`, nur bei `part_type = 'ASSEMBLY'` |
| `Revision Of Part` | PartRevision → Part | `part_id` |
| `BOM Child` | PartRevision → Part | `bom_line.parent_revision_id` → `child_part_id` |
| `Part Made Of` | Part → Material | `material_id` |
| `Part Supplied By` | Part → Supplier | `supplier_id` |
| `Parameter Of Plan` | ProcessParameter → PartRevision | `process_parameter.revision_id` |
| `Change Affects` | ChangeItem → Part / ProcessParameter | `change_affected_item.part_id` / `affected_parameter_id` |
| **`Change Effective For Lot`** | ChangeItem → **Lot** (bestehend) | §4 |
| `Linked To Hazard` | ChangeItem / Part → RiskRef | `risk_ref.object_type` + `object_id` |
| `DV Tested Lot` | DesignVerification → Lot | `design_verification.lot_number = dim_lot.lot_number` (nur Rückstellmuster) |
| `Documented In` | Part / ChangeItem → TechDocRef | `document_ref.object_type` + `object_id` |

Bestehende Kanten bleiben unverändert: `Signal About Lot`, `Case Concerns Lot`, `Lot Of Device`. Damit ergibt sich der Pfad
**Signal → Lot → (Change Effective For Lot) → ChangeItem → ProcessParameter/RiskRef**.

## 4. Wirksamkeit je Charge auflösen (Entwurf-View)

Die Wirksamkeit wird **vorab materialisiert bzw. als View aufgelöst** und nicht der Ontologie zur Laufzeit überlassen:

- Charge: `effectivity_type = 'LOT'` mit Gleichheit auf der Losnummer.
- Datum: `effectivity_type = 'DATE'` mit `manufacturing_date` im Intervall `[date_from, date_to)`.
- Wirksam sind nur Änderungen im Status `RELEASED` (ECO) oder `CLOSED` (umgesetzte Abweichung bzw. Lieferantenwechsel). `APPROVED` (ECR) und `IN_REVIEW` gelten noch nicht für Charge oder Datum.

```sql
-- Entwurf; Cross-Item-Abfrage im selben Workspace [verify: Drei-Teil-Namen zwischen
-- SQL-Analyseendpunkt PmsMirror und PlmSimulation bzw. Shortcut in ein gemeinsames Lakehouse]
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

Erwartung mit den synthetischen Daten. Die Tests in `../tests/` prüfen dasselbe auf Dateiebene.

| Charge | Wirksame PLM-Einträge |
|---|---|
| GLVR-2025-015 | `DEV-GLVR-2025-002` (Werkzeugwechsel nach 1400 statt 1000 Teilen → `HAZ-GLVR-02`), DV-005 FAIL |
| GLVR-2025-033 | `CR-GLVR-2025-012` (Lieferantenwechsel Beschichtung → `HAZ-GLVR-07`, Störgröße) |
| GLVR-2024-077 | keine (Negativkontrolle) |
| LRV-* | keine (Negativkontrolle) |
| künftige Chargen ab 2025-12-01 (im Seed keine) | `ECO-GLVR-2025-011` (CAPA-Maßnahme, nicht rückwirkend) |

## 5. Beispielfragen für den Data Agent (nach Bindung)

1. „Welche freigegebenen Änderungen oder Abweichungen waren für Charge GLVR-2025-015 wirksam, und welche Prozessparameter betreffen sie?“
2. „Gibt es Design-Verifikationen mit Ergebnis FAIL für Chargen, zu denen Signale mit IMDRF-Code für Bruch vorliegen?“
3. „Welche Hazards aus der Risikoakte sind mit Änderungen verknüpft, die für Chargen mit offenen Fällen wirksam sind?“
4. Negativprobe: „Welche Änderungen betreffen Lorvinta LRV-CR-4?“ → erwartet **keine**.

## 6. Leitplanken

- **Verifier ohne PLM:** `medical_verifier` erhält weder Ontologie- noch PLM-Zugriff. Isolation ist hier eine Soll-Anforderung; die technische Durchsetzung über den Tool-Scope liegt bei Core (siehe [KI-Agenten §3.5](../../../docs/KI_Agenten_Aufgaben_Methoden_Datenbasis.md#35-microsoft-fabric-ontologie-semantisches-modell-data-agent-optional)).
- **Snapshot in SQL:** Geht PLM-Evidenz in eine Fallentscheidung ein, legt das Backend sie als Snapshot mit Quell-ID, Revision, `source_modified_at` und Abrufzeit in SQL ab (ISO 13485 §4.2.5, MDR Art. 10 Abs. 13). Die Ontologie ist **nicht** der Nachweisort.
- **Keine Fristabhängigkeit:** Deadline Watch und Fristberechnung nutzen PLM/Fabric nie.
- **IP-Schutz:** Zeichnungen und Dokumente werden nur referenziert (`drawing_ref`, `doc_ref_id`); es gibt keine Dateiinhalte in der Landing Zone.
