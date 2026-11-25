#!/usr/bin/env python3
"""Synthetic PLM test data for the planned Cohors expansion stage (SYNTHETIC, fictional).

Generates a vendor-neutral PLM extract for Gelvaro Pro (GLVR-STEM-12) and the negative-control
product Lorvinta (LRV-CR-4) and writes it as an Open Mirroring landing zone (CSV + _metadata.json).

Nothing here is real product data. All rows carry data_origin = 'SYNTHETIC'. Device, lot,
document, hazard, test and CAPA identifiers reuse the fictional Cohors seed
(backend/app/seed_data/devices.json, technical_data.json) so that the PLM data can be joined to
the mirrored SQL dimensions in Fabric. The data makes the stem-fracture hypothesis for lot
GLVR-2025-015 *testable*; it does not prove it.

Standard library only. Deterministic for a given --seed.

Usage:
    python generate_plm_testdata.py                      # writes ./landing_zone_out
    python generate_plm_testdata.py --out DIR --seed 20251114
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import random
from pathlib import Path

GENERATOR_VERSION = "0.1.0"
DEFAULT_SEED = 20251114
SCHEMA = "plm"
ORIGIN = "SYNTHETIC"
AS_OF_INITIAL = "2025-11-14T18:00:00"
AS_OF_INCREMENTAL = "2025-11-17T09:30:00"

# --------------------------------------------------------------------------------------
# Table definitions: name -> (key columns, [(column, open-mirroring data type, nullable)])
# Open-mirroring CSV data types: String, Int32, Int64, Double, Boolean, IDate, DateTime.
# --------------------------------------------------------------------------------------
S, D, DT, DTT = "String", "Double", "IDate", "DateTime"

TABLES: dict[str, tuple[list[str], list[tuple[str, str, bool]]]] = {
    "supplier": (["supplier_id"], [
        ("supplier_id", S, False), ("name", S, False), ("country", S, False),
        ("qualification_status", S, False), ("data_origin", S, False),
        ("source_modified_at", DTT, False)]),
    "material": (["material_id"], [
        ("material_id", S, False), ("name", S, False), ("standard", S, True),
        ("data_origin", S, False), ("source_modified_at", DTT, False)]),
    "part": (["part_id"], [
        ("part_id", S, False), ("part_number", S, False), ("part_name", S, False),
        ("part_type", S, False), ("device_model", S, False), ("basic_udi_di", S, True), ("bom_item", S, True),
        ("material_id", S, True), ("supplier_id", S, True), ("drawing_ref", S, True),
        ("data_origin", S, False), ("source_modified_at", DTT, False)]),
    "part_revision": (["revision_id"], [
        ("revision_id", S, False), ("part_id", S, False), ("revision", S, False),
        ("lifecycle_state", S, False), ("released_on", DT, True), ("superseded_on", DT, True),
        ("released_by_change_id", S, True), ("data_origin", S, False),
        ("source_modified_at", DTT, False)]),
    "bom_line": (["bom_line_id"], [
        ("bom_line_id", S, False), ("bom_type", S, False), ("parent_revision_id", S, False),
        ("child_part_id", S, False), ("find_number", S, False), ("quantity", D, False),
        ("uom", S, False), ("operation_step", S, True), ("data_origin", S, False),
        ("source_modified_at", DTT, False)]),
    "process_parameter": (["parameter_id"], [
        ("parameter_id", S, False), ("revision_id", S, False), ("operation_step", S, False),
        ("parameter_name", S, False), ("nominal", D, True), ("lower_limit", D, True),
        ("upper_limit", D, True), ("unit", S, False), ("linked_part_id", S, True),
        ("data_origin", S, False), ("source_modified_at", DTT, False)]),
    "change_item": (["change_id"], [
        ("change_id", S, False), ("change_type", S, False), ("title", S, False),
        ("reason", S, False), ("status", S, False), ("created_on", DT, False),
        ("approved_on", DT, True), ("parent_change_id", S, True), ("capa_ref", S, True),
        ("data_origin", S, False), ("source_modified_at", DTT, False)]),
    "change_effectivity": (["effectivity_id"], [
        ("effectivity_id", S, False), ("change_id", S, False), ("effectivity_type", S, False),
        ("device_model", S, False), ("lot_number", S, True), ("date_from", DT, True),
        ("date_to", DT, True), ("data_origin", S, False), ("source_modified_at", DTT, False)]),
    "change_affected_item": (["affected_id"], [
        ("affected_id", S, False), ("change_id", S, False), ("part_id", S, False),
        ("from_revision_id", S, True), ("to_revision_id", S, True),
        ("affected_parameter_id", S, True), ("description", S, False),
        ("data_origin", S, False), ("source_modified_at", DTT, False)]),
    "design_verification": (["dv_result_id"], [
        ("dv_result_id", S, False), ("test_id", S, False), ("revision_id", S, False),
        ("title", S, False), ("standard", S, False), ("criterion", S, False),
        ("measured", S, False), ("result", S, False), ("specimen_source", S, False),
        ("lot_number", S, True), ("report_ref", S, False), ("data_origin", S, False),
        ("source_modified_at", DTT, False)]),
    "document_ref": (["doc_ref_id"], [
        ("doc_ref_id", S, False), ("object_type", S, False), ("object_id", S, False),
        ("document_id", S, False), ("title", S, False), ("mdr_annex", S, True),
        ("data_origin", S, False), ("source_modified_at", DTT, False)]),
    "risk_ref": (["risk_ref_id"], [
        ("risk_ref_id", S, False), ("object_type", S, False), ("object_id", S, False),
        ("hazard_id", S, False), ("relation", S, False), ("risk_file_ref", S, False),
        ("data_origin", S, False), ("source_modified_at", DTT, False)]),
}

# Reference values reused from the fictional Cohors seed (checked by tests/test_plm_testdata.py).
SEED_LOTS = {
    "GLVR-STEM-12": {"GLVR-2024-077": "2024-11-05", "GLVR-2025-015": "2025-04-22",
                    "GLVR-2025-033": "2025-09-09"},
    "LRV-CR-4": {"LRV-2025-014": "2025-01-28", "LRV-2025-029": "2025-06-17",
                "LRV-2025-044": "2025-10-30"},
}
SEED_BASIC_UDI = {"GLVR-STEM-12": "B-UDI-IEMF-GLVR", "LRV-CR-4": "B-UDI-IEMF-LRV"}
SEED_HAZARDS = {"HAZ-GLVR-02", "HAZ-GLVR-07"}
SEED_DOCS = {f"TD-GLVR-0{i}" for i in range(1, 7)}


def _ts(rng: random.Random, base: str) -> str:
    """Deterministic jitter of the source timestamp (minutes), keeps rows distinguishable."""
    hh, mm = int(base[11:13]), int(base[14:16])
    total = hh * 60 + mm - rng.randint(0, 240)
    return f"{base[:10]}T{total // 60:02d}:{total % 60:02d}:00"


def build_dataset(seed: int = DEFAULT_SEED) -> dict[str, dict[str, list]]:
    """Return {table: {"initial": [row, ...], "incremental": [(row_marker, row), ...]}}."""
    rng = random.Random(seed)
    data: dict[str, dict[str, list]] = {t: {"initial": [], "incremental": []} for t in TABLES}

    def add(table: str, **row):
        row.setdefault("data_origin", ORIGIN)
        row.setdefault("source_modified_at", _ts(rng, AS_OF_INITIAL))
        data[table]["initial"].append(row)

    # Suppliers and materials (names from seed, all fictional)
    add("supplier", supplier_id="SUP-EXCO-GAL", name="Example Cardio-Ortho Ltd, Werk Galway",
        country="IE", qualification_status="INTERNAL")
    add("supplier", supplier_id="SUP-EXAMPLE-TIFORGE", name="Example Titanium Forgings Ltd", country="GB",
        qualification_status="QUALIFIED")
    add("supplier", supplier_id="SUP-EXAMPLE-COAT", name="Example Surface Coatings GmbH", country="DE",
        qualification_status="QUALIFIED")
    add("supplier", supplier_id="SUP-EXAMPLE-BEARING", name="Example Bearing Inserts BV", country="NL",
        qualification_status="QUALIFIED")
    add("material", material_id="MAT-TI64ELI", name="Ti-6Al-4V ELI", standard="ASTM F136; ISO 5832-3")
    add("material", material_id="MAT-CPTI-G2", name="Reintitanpulver Grade 2 (VPS)", standard="ASTM F1580")
    add("material", material_id="MAT-HA", name="Hydroxylapatit, plasmagespritzt", standard="ISO 13779-2/-3")
    add("material", material_id="MAT-COCRMO", name="CoCrMo-Gusslegierung", standard="ISO 5832-4")
    add("material", material_id="MAT-UHMWPE-X", name="UHMWPE, hochvernetzt", standard="ISO 5834-2")

    # Gelvaro Pro – eBOM (seed BOM items) and process plan (mBOM routing)
    glvr = "GLVR-STEM-12"
    parts = [
        ("P-GLVR-1", "GLVR-STEM-12-ASM", "Hüftschaft GLVR-STEM-12 (zementfrei)", "ASSEMBLY", "1", None, "SUP-EXCO-GAL", "GLVR-Z-0010"),
        ("P-GLVR-1.1", "GLVR-STEM-12-BODY", "Schaftkörper", "COMPONENT", "1.1", "MAT-TI64ELI", "SUP-EXAMPLE-TIFORGE", "GLVR-Z-0012"),
        ("P-GLVR-1.1.1", "GLVR-STEM-12-RAD", "Hals-Schaft-Übergangsradius", "FEATURE", "1.1.1", "MAT-TI64ELI", "SUP-EXCO-GAL", "GLVR-Z-0012"),
        ("P-GLVR-1.2", "GLVR-STEM-12-VPS", "Proximale Beschichtung VPS-Titan", "COMPONENT", "1.2", "MAT-CPTI-G2", "SUP-EXAMPLE-COAT", "GLVR-Z-0015"),
        ("P-GLVR-1.3", "GLVR-STEM-12-HA", "Hydroxylapatit-Deckschicht", "COMPONENT", "1.3", "MAT-HA", "SUP-EXAMPLE-COAT", "GLVR-Z-0015"),
        ("P-GLVR-1.4", "GLVR-STEM-12-TAPER", "Konus 12/14", "FEATURE", "1.4", "MAT-TI64ELI", "SUP-EXCO-GAL", "GLVR-Z-0012"),
        ("P-GLVR-PP", "GLVR-STEM-12-PP", "Arbeitsplan Schaftfertigung (M10–M50)", "PROCESS_PLAN", None, None, "SUP-EXCO-GAL", "GLVR-AP-0001"),
    ]
    for pid, pn, name, ptype, item, mat, sup, drw in parts:
        add("part", part_id=pid, part_number=pn, part_name=name, part_type=ptype, device_model=glvr,
                    basic_udi_di=SEED_BASIC_UDI[glvr] if ptype == "ASSEMBLY" else None, bom_item=item, material_id=mat, supplier_id=sup, drawing_ref=drw)
    for pid, *_ in parts:
        add("part_revision", revision_id=f"{pid}/B", part_id=pid, revision="B", lifecycle_state="RELEASED",
            released_on="2024-03-18", superseded_on=None, released_by_change_id=None)
    # Process plan rev C (CAPA follow-up) is still in review in the initial extract
    add("part_revision", revision_id="P-GLVR-PP/C", part_id="P-GLVR-PP", revision="C", lifecycle_state="IN_REVIEW",
        released_on=None, superseded_on=None, released_by_change_id="ECO-GLVR-2025-011")

    for n, child in enumerate(["P-GLVR-1.1", "P-GLVR-1.2", "P-GLVR-1.3"], 1):
        add("bom_line", bom_line_id=f"EBOM-GLVR-{n:03d}", bom_type="EBOM", parent_revision_id="P-GLVR-1/B",
            child_part_id=child, find_number=f"{n * 10}", quantity=1.0, uom="EA", operation_step=None)
    for n, child in enumerate(["P-GLVR-1.1.1", "P-GLVR-1.4"], 1):
        add("bom_line", bom_line_id=f"EBOM-GLVR-1.1-{n:03d}", bom_type="EBOM", parent_revision_id="P-GLVR-1.1/B",
            child_part_id=child, find_number=f"{n * 10}", quantity=1.0, uom="EA", operation_step=None)
    for n, (child, step) in enumerate([("P-GLVR-1.1", "M10"), ("P-GLVR-1.1", "M20"), ("P-GLVR-1.1", "M30"),
                                       ("P-GLVR-1.2", "M40"), ("P-GLVR-1.3", "M40")], 1):
        add("bom_line", bom_line_id=f"MBOM-GLVR-{n:03d}", bom_type="MBOM", parent_revision_id="P-GLVR-PP/B",
            child_part_id=child, find_number=f"{n * 10}", quantity=1.0, uom="EA", operation_step=step)

    # Process parameters of plan rev B (radius and alpha-case limits from seed; others synthetic)
    pparams = [
        ("PP-GLVR-B-01", "M10", "Glühtemperatur", 700.0, 690.0, 710.0, "°C", "P-GLVR-1.1"),
        ("PP-GLVR-B-02", "M10", "Beizzeit nach Wärmebehandlung", 12.0, 12.0, 15.0, "min", "P-GLVR-1.1"),
        ("PP-GLVR-B-03", "M10", "Alpha-Case-Tiefe", None, None, 5.0, "µm", "P-GLVR-1.1"),
        ("PP-GLVR-B-04", "M20", "Werkzeugwechselintervall Radiusfräser", 1000.0, None, 1000.0, "Teile", "P-GLVR-1.1.1"),
        ("PP-GLVR-B-05", "M20", "Übergangsradius Hals-Schaft", 2.00, 1.80, 2.20, "mm", "P-GLVR-1.1.1"),
        ("PP-GLVR-B-06", "M30", "Almen-Intensität Kugelstrahlen", None, 0.15, 0.25, "mmA", "P-GLVR-1.1.1"),
        ("PP-GLVR-B-07", "M40", "Plasmabrenner-Standzeit", 120.0, None, 120.0, "h", "P-GLVR-1.2"),
    ]
    for pid, step, name, nom, lo, hi, unit, linked in pparams:
        add("process_parameter", parameter_id=pid, revision_id="P-GLVR-PP/B", operation_step=step,
            parameter_name=name, nominal=nom, lower_limit=lo, upper_limit=hi, unit=unit, linked_part_id=linked)
    add("process_parameter", parameter_id="PP-GLVR-C-08", revision_id="P-GLVR-PP/C", operation_step="M20",
        parameter_name="Radiusprüfung Umfang (100 %) mit Standzeit-Verriegelung", nominal=100.0, lower_limit=100.0,
        upper_limit=None, unit="%", linked_part_id="P-GLVR-1.1.1")

    # Changes: deviation for GLVR-2025-015 (hypothesis), CAPA follow-up ECR/ECO, coating change (confounder)
    add("change_item", change_id="DEV-GLVR-2025-002", change_type="DEVIATION",
        title="Befristete Abweichung: Werkzeugwechsel M20 nach 1400 statt 1000 Teilen",
        reason="Lieferengpass Radiusfräser (synthetisch)", status="CLOSED", created_on="2025-04-09",
        approved_on="2025-04-14", parent_change_id=None, capa_ref=None)
    add("change_item", change_id="ECR-GLVR-2025-006", change_type="ECR",
        title="Hals-Schaft-Radius: 100-%-Prüfung und Werkzeugstandzeit-Verriegelung",
        reason="CAPA-Folgemaßnahme nach Rückstellmuster-Ermüdungsbruch", status="APPROVED",
        created_on="2025-10-20", approved_on="2025-10-31", parent_change_id=None, capa_ref="CAPA-2025-0117")
    add("change_item", change_id="ECO-GLVR-2025-011", change_type="ECO",
        title="Arbeitsplan Rev. C: Radiusprüfung 100 %, Standzeit-Verriegelung M20",
        reason="Umsetzung ECR-GLVR-2025-006", status="IN_REVIEW", created_on="2025-11-03",
        approved_on=None, parent_change_id="ECR-GLVR-2025-006", capa_ref="CAPA-2025-0117")
    add("change_item", change_id="CR-GLVR-2025-012", change_type="SUPPLIER_CHANGE",
        title="Lieferantenänderung: Plasmabrennerwechsel VPS-Beschichtung",
        reason="Brennerwechsel bei Example Surface Coatings (Beschichtung nahe Grenzwert)", status="CLOSED",
        created_on="2025-08-25", approved_on="2025-09-01", parent_change_id=None, capa_ref=None)

    add("change_effectivity", effectivity_id="EFF-001", change_id="DEV-GLVR-2025-002", effectivity_type="LOT",
        device_model=glvr, lot_number="GLVR-2025-015", date_from=None, date_to=None)
    add("change_effectivity", effectivity_id="EFF-002", change_id="ECO-GLVR-2025-011", effectivity_type="DATE",
        device_model=glvr, lot_number=None, date_from="2025-12-01", date_to=None)
    add("change_effectivity", effectivity_id="EFF-003", change_id="CR-GLVR-2025-012", effectivity_type="LOT",
        device_model=glvr, lot_number="GLVR-2025-033", date_from=None, date_to=None)

    add("change_affected_item", affected_id="AFF-001", change_id="DEV-GLVR-2025-002", part_id="P-GLVR-1.1.1",
        from_revision_id="P-GLVR-PP/B", to_revision_id=None, affected_parameter_id="PP-GLVR-B-04",
        description="Werkzeugwechselintervall befristet 1400 Teile (Sollwert 1000)")
    add("change_affected_item", affected_id="AFF-002", change_id="ECO-GLVR-2025-011", part_id="P-GLVR-PP",
        from_revision_id="P-GLVR-PP/B", to_revision_id="P-GLVR-PP/C", affected_parameter_id="PP-GLVR-C-08",
        description="Neue 100-%-Radiusprüfung und Standzeit-Verriegelung")
    add("change_affected_item", affected_id="AFF-003", change_id="CR-GLVR-2025-012", part_id="P-GLVR-1.2",
        from_revision_id="P-GLVR-1.2/B", to_revision_id=None, affected_parameter_id="PP-GLVR-B-07",
        description="Neuer Plasmabrenner, Parameter-Requalifizierung")

    # Design verification (seed DV-GLVR-01/-02; retained-sample result for GLVR-2025-015 from seed)
    dv = [
        ("DV-001", "DV-GLVR-01", "Schaftermüdung (distal eingebettet)", "ISO 7206-4:2010+A1", "6/6 ohne Bruch",
         "6/6 (beide Größen)", "PASS", "DESIGN", None),
        ("DV-002", "DV-GLVR-01", "Schaftermüdung – Sicherheitsfaktor", "ISO 7206-4:2010+A1", ">= 1,3 (Design-Input)",
         "1,48", "PASS", "DESIGN", None),
        ("DV-003", "DV-GLVR-02", "Ermüdung Halsbereich", "ISO 7206-6:2013", "6/6 ohne Bruch", "6/6", "PASS",
         "DESIGN", None),
        ("DV-004", "DV-GLVR-02", "Ermüdung Halsbereich – Worst Case", "ISO 7206-6:2013", ">= 1,15 (Worst Case)",
         "1,19", "PASS_MARGINAL", "DESIGN", None),
        ("DV-005", "DV-GLVR-01", "Rückstellmuster-Ermüdung Los GLVR-2025-015", "ISO 7206-4:2010+A1",
         "Durchläufer 5 Mio. Zyklen", "Bruch bei 4,1 Mio. Zyklen", "FAIL", "RETAINED_SAMPLE", "GLVR-2025-015"),
    ]
    for rid, tid, title, std, crit, meas, res, src, lot in dv:
        add("design_verification", dv_result_id=rid, test_id=tid, revision_id="P-GLVR-1.1/B", title=title,
            standard=std, criterion=crit, measured=meas, result=res, specimen_source=src, lot_number=lot,
            report_ref="TD-GLVR-02" if src == "DESIGN" else "CAPA-2025-0117")

    docs = [
        ("DOC-001", "PART", "P-GLVR-1", "TD-GLVR-01", "Produktspezifikation", "II"),
        ("DOC-002", "DV", "DV-GLVR-01", "TD-GLVR-02", "Design-Verifikation", "II"),
        ("DOC-003", "DV", "DV-GLVR-02", "TD-GLVR-02", "Design-Verifikation", "II"),
        ("DOC-004", "PART", "P-GLVR-1", "TD-GLVR-03", "Risikomanagement-Auszug (ISO 14971)", "II"),
        ("DOC-005", "PART", "P-GLVR-1", "TD-GLVR-04", "PMS-/PMCF-Plan", "III"),
        ("DOC-006", "PART", "P-GLVR-1", "TD-GLVR-05", "Gebrauchsanweisung", "II"),
        ("DOC-007", "PART", "P-GLVR-PP", "TD-GLVR-06", "Konstruktion/Stückliste", "II"),
    ]
    for did, otype, oid, doc, title, annex in docs:
        add("document_ref", doc_ref_id=did, object_type=otype, object_id=oid, document_id=doc, title=title,
            mdr_annex=annex)

    risks = [
        ("RR-001", "PART", "P-GLVR-1.1.1", "HAZ-GLVR-02", "CONTROL_FEATURE"),
        ("RR-002", "PROCESS_PARAMETER", "PP-GLVR-B-04", "HAZ-GLVR-02", "CONTROL_PARAMETER"),
        ("RR-003", "PROCESS_PARAMETER", "PP-GLVR-B-02", "HAZ-GLVR-02", "CONTROL_PARAMETER"),
        ("RR-004", "CHANGE", "DEV-GLVR-2025-002", "HAZ-GLVR-02", "AFFECTS_CONTROL"),
        ("RR-005", "CHANGE", "ECO-GLVR-2025-011", "HAZ-GLVR-02", "ADDS_CONTROL"),
        ("RR-006", "PART", "P-GLVR-1.2", "HAZ-GLVR-07", "CONTROL_FEATURE"),
        ("RR-007", "CHANGE", "CR-GLVR-2025-012", "HAZ-GLVR-07", "AFFECTS_CONTROL"),
    ]
    for rid, otype, oid, haz, rel in risks:
        add("risk_ref", risk_ref_id=rid, object_type=otype, object_id=oid, hazard_id=haz, relation=rel,
            risk_file_ref="TD-GLVR-03")

    # Negative-control product Lorvinta: parts and revisions only, no change items
    lrv = "LRV-CR-4"
    for pid, pn, name, ptype, mat, sup in [
        ("P-LRV-1", "LRV-CR-4-ASM", "Knieendoprothese LRV-CR-4", "ASSEMBLY", None, "SUP-EXCO-GAL"),
        ("P-LRV-1.1", "LRV-CR-4-FEM", "Femurkomponente", "COMPONENT", "MAT-COCRMO", "SUP-EXCO-GAL"),
        ("P-LRV-1.2", "LRV-CR-4-TIB", "Tibiaplateau", "COMPONENT", "MAT-TI64ELI", "SUP-EXAMPLE-TIFORGE"),
        ("P-LRV-1.3", "LRV-CR-4-INS", "Inlay", "COMPONENT", "MAT-UHMWPE-X", "SUP-EXAMPLE-BEARING"),
    ]:
        add("part", part_id=pid, part_number=pn, part_name=name, part_type=ptype, device_model=lrv,
                    basic_udi_di=SEED_BASIC_UDI[lrv] if ptype == "ASSEMBLY" else None,
            bom_item=pid.split("-", 2)[2], material_id=mat, supplier_id=sup, drawing_ref=f"LRV-Z-{pid[-1]}")
        add("part_revision", revision_id=f"{pid}/A", part_id=pid, revision="A", lifecycle_state="RELEASED",
            released_on="2024-06-10", superseded_on=None, released_by_change_id=None)
    for n, child in enumerate(["P-LRV-1.1", "P-LRV-1.2", "P-LRV-1.3"], 1):
        add("bom_line", bom_line_id=f"EBOM-LRV-{n:03d}", bom_type="EBOM", parent_revision_id="P-LRV-1/A",
            child_part_id=child, find_number=f"{n * 10}", quantity=1.0, uom="EA", operation_step=None)

    # Incremental extract: ECO released, plan rev C released (effective 2025-12-01), rev B superseded
    def upd(table: str, key: str, marker: int, **changes):
        keycol = TABLES[table][0][0]
        base = next(r for r in data[table]["initial"] if r[keycol] == key)
        row = {**base, **changes, "source_modified_at": AS_OF_INCREMENTAL}
        data[table]["incremental"].append((marker, row))

    upd("change_item", "ECO-GLVR-2025-011", 1, status="RELEASED", approved_on="2025-11-17")
    upd("part_revision", "P-GLVR-PP/C", 1, lifecycle_state="RELEASED", released_on="2025-11-17")
    upd("part_revision", "P-GLVR-PP/B", 1, superseded_on="2025-12-01")
    return data


def _fmt(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return repr(value)
    return str(value)


def _csv_bytes(columns: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    writer.writerow(columns)
    for r in rows:
        writer.writerow([_fmt(v) for v in r])
    return buf.getvalue().encode("utf-8")


def metadata_for(table: str) -> dict:
    keys, cols = TABLES[table]
    return {
        "keyColumns": keys,
        "SchemaDefinition": {"Columns": [
            {"Name": n, "DataType": t, "IsNullable": nullable} for n, t, nullable in cols]},
        "FileFormat": "DelimitedText",
        "FileExtension": "csv",
        "FileFormatTypeProperties": {
            "FirstRowAsHeader": True, "RowSeparator": "\n", "ColumnSeparator": ",",
            "QuoteCharacter": "\"", "EscapeCharacter": "\"", "NullValue": "", "Encoding": "UTF-8"},
    }


def write_landing_zone(out_dir: Path, seed: int = DEFAULT_SEED) -> dict:
    """Write LandingZone/<schema>.schema/<table>/{_metadata.json, 0000...1.csv[, 0000...2.csv]}."""
    data = build_dataset(seed)
    lz = out_dir / "LandingZone"
    files: dict[str, str] = {}

    def put(path: Path, payload: bytes):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        files[path.relative_to(out_dir).as_posix()] = hashlib.sha256(payload).hexdigest()

    partner = {"partnerName": "Cohors-PLM-Simulator",
               "sourceInfo": {"sourceType": "PLM (synthetic, vendor-neutral)", "sourceVersion": GENERATOR_VERSION,
                              "additionalInformation": {"dataOrigin": ORIGIN, "seed": str(seed)}}}
    put(lz / "_partnerEvents.json", (json.dumps(partner, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))

    counts = {}
    for table, (_keys, cols) in TABLES.items():
        names = [c[0] for c in cols]
        tdir = lz / f"{SCHEMA}.schema" / table
        put(tdir / "_metadata.json",
            (json.dumps(metadata_for(table), indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
        # Initial load without __rowMarker__ (Learn: whole file treated as INSERT; marker not recommended)
        initial = [[r.get(n) for n in names] for r in data[table]["initial"]]
        put(tdir / f"{1:020d}.csv", _csv_bytes(names, initial))
        inc = data[table]["incremental"]
        if inc:
            rows = [[row.get(n) for n in names] + [marker] for marker, row in inc]
            put(tdir / f"{2:020d}.csv", _csv_bytes(names + ["__rowMarker__"], rows))
        counts[table] = {"initial": len(initial), "incremental": len(inc)}

    manifest = {"generator": "extensions/plm/generate_plm_testdata.py", "version": GENERATOR_VERSION,
                "seed": seed, "dataOrigin": ORIGIN, "schema": SCHEMA,
                "asOf": {"initial": AS_OF_INITIAL, "incremental": AS_OF_INCREMENTAL},
                "rowCounts": counts, "files": dict(sorted(files.items()))}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                           encoding="utf-8")
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate SYNTHETIC PLM open-mirroring landing zone files.")
    ap.add_argument("--out", type=Path, default=Path(__file__).parent / "landing_zone_out")
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = ap.parse_args()
    manifest = write_landing_zone(args.out, args.seed)
    total = sum(c["initial"] + c["incremental"] for c in manifest["rowCounts"].values())
    print(f"SYNTHETIC PLM landing zone written to {args.out} ({len(manifest['files'])} files, {total} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
