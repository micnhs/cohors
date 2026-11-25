"""Integrity tests for the SYNTHETIC PLM test data and its open-mirroring landing zone.

Run:  python -m pytest extensions/plm/tests -q
"""
from __future__ import annotations

import csv
import io
import json
import re
import sys
from datetime import date
from pathlib import Path

import pytest

PLM_DIR = Path(__file__).resolve().parents[1]
REPO = PLM_DIR.parents[1]
sys.path.insert(0, str(PLM_DIR))

import generate_plm_testdata as gen  # noqa: E402
import upload_landing_zone as up  # noqa: E402

FRACTURE = "HAZ-GLVR-02"
LOOSENING = "HAZ-GLVR-07"


@pytest.fixture(scope="module")
def lz(tmp_path_factory):
    out = tmp_path_factory.mktemp("lz")
    manifest = gen.write_landing_zone(out)
    return out, manifest


def _read_csv(path: Path) -> tuple[list[str], list[dict]]:
    text = path.read_text(encoding="utf-8")
    reader = csv.DictReader(io.StringIO(text))
    return reader.fieldnames, list(reader)


def _mirror(out: Path) -> dict[str, dict[str, dict]]:
    """Apply landing-zone files like open mirroring: file 1 = inserts, later files by __rowMarker__."""
    state: dict[str, dict[str, dict]] = {}
    for table, (keys, _cols) in gen.TABLES.items():
        tdir = out / "LandingZone" / f"{gen.SCHEMA}.schema" / table
        rows: dict[str, dict] = {}
        for f in sorted(p for p in tdir.iterdir() if p.suffix == ".csv"):
            _, data = _read_csv(f)
            for r in data:
                marker = int(r.pop("__rowMarker__", 0))
                k = "|".join(r[c] for c in keys)
                if marker == 2:
                    rows.pop(k, None)
                else:
                    rows[k] = r
        state[table] = rows
    return state


def _effective_lots(state, change_id: str) -> set[str]:
    lots = set()
    for eff in state["change_effectivity"].values():
        if eff["change_id"] != change_id:
            continue
        model_lots = gen.SEED_LOTS[eff["device_model"]]
        if eff["effectivity_type"] == "LOT":
            lots.add(eff["lot_number"])
        else:
            start = date.fromisoformat(eff["date_from"])
            end = date.fromisoformat(eff["date_to"]) if eff["date_to"] else date.max
            lots |= {lot for lot, mfg in model_lots.items() if start <= date.fromisoformat(mfg) <= end}
    return lots


def _hazards_effective_per_lot(state) -> dict[str, set[str]]:
    result = {lot: set() for model in gen.SEED_LOTS.values() for lot in model}
    for rr in state["risk_ref"].values():
        if rr["object_type"] != "CHANGE":
            continue
        change = state["change_item"][rr["object_id"]]
        if change["status"] not in {"CLOSED", "RELEASED"}:
            continue
        for lot in _effective_lots(state, rr["object_id"]):
            result[lot].add(rr["hazard_id"])
    return result


# ---------------------------------------------------------------- landing-zone format
def test_every_table_has_metadata_with_valid_key_columns(lz):
    out, _ = lz
    for table, (keys, cols) in gen.TABLES.items():
        meta = json.loads((out / "LandingZone" / "plm.schema" / table / "_metadata.json").read_text("utf-8"))
        assert meta["keyColumns"] == keys
        names = [c["Name"] for c in meta["SchemaDefinition"]["Columns"]]
        assert names == [c[0] for c in cols]
        assert set(keys) <= set(names)
        assert meta["FileExtension"] == "csv" and meta["FileFormatTypeProperties"]["FirstRowAsHeader"] is True
        assert "__rowMarker__" not in names


def test_file_names_and_row_marker_position(lz):
    out, _ = lz
    for table, (_keys, cols) in gen.TABLES.items():
        tdir = out / "LandingZone" / "plm.schema" / table
        data_files = sorted(p for p in tdir.iterdir() if p.suffix == ".csv")
        assert data_files and all(re.fullmatch(r"\d{20}\.csv", p.name) for p in data_files)
        assert [int(p.stem) for p in data_files] == list(range(1, len(data_files) + 1))
        for p in data_files:
            header, rows = _read_csv(p)
            expected = [c[0] for c in cols]
            if "__rowMarker__" in header:
                assert header[-1] == "__rowMarker__" and header[:-1] == expected
                assert all(r["__rowMarker__"] in {"0", "1", "2", "4"} for r in rows)
            else:
                assert p.stem == f"{1:020d}" and header == expected


def test_partner_events_at_landing_zone_root(lz):
    out, _ = lz
    ev = json.loads((out / "LandingZone" / "_partnerEvents.json").read_text("utf-8"))
    assert ev["sourceInfo"]["additionalInformation"]["dataOrigin"] == "SYNTHETIC"


def test_all_rows_marked_synthetic_and_keys_unique(lz):
    out, _ = lz
    for table, (keys, _cols) in gen.TABLES.items():
        _, rows = _read_csv(out / "LandingZone" / "plm.schema" / table / f"{1:020d}.csv")
        assert rows and all(r["data_origin"] == "SYNTHETIC" for r in rows)
        ks = ["|".join(r[k] for k in keys) for r in rows]
        assert len(ks) == len(set(ks)), table


def test_non_nullable_columns_filled(lz):
    out, _ = lz
    state = _mirror(out)
    for table, (_keys, cols) in gen.TABLES.items():
        for name, _t, nullable in cols:
            if not nullable:
                assert all(r[name] != "" for r in state[table].values()), f"{table}.{name}"


# ---------------------------------------------------------------- referential integrity
def test_referential_integrity(lz):
    out, _ = lz
    s = _mirror(out)
    parts, revs = s["part"], s["part_revision"]
    for p in parts.values():
        assert not p["material_id"] or p["material_id"] in s["material"]
        assert not p["supplier_id"] or p["supplier_id"] in s["supplier"]
        assert p["device_model"] in gen.SEED_LOTS
    for r in revs.values():
        assert r["part_id"] in parts
        assert not r["released_by_change_id"] or r["released_by_change_id"] in s["change_item"]
    for b in s["bom_line"].values():
        assert b["parent_revision_id"] in revs and b["child_part_id"] in parts
    for pp in s["process_parameter"].values():
        assert pp["revision_id"] in revs and (not pp["linked_part_id"] or pp["linked_part_id"] in parts)
    for c in s["change_item"].values():
        assert not c["parent_change_id"] or c["parent_change_id"] in s["change_item"]
    for e in s["change_effectivity"].values():
        assert e["change_id"] in s["change_item"]
        if e["effectivity_type"] == "LOT":
            assert e["lot_number"] in gen.SEED_LOTS[e["device_model"]]
        else:
            assert e["effectivity_type"] == "DATE" and e["date_from"]
    for a in s["change_affected_item"].values():
        assert a["change_id"] in s["change_item"] and a["part_id"] in parts
        assert not a["affected_parameter_id"] or a["affected_parameter_id"] in s["process_parameter"]
    for dv in s["design_verification"].values():
        assert dv["revision_id"] in revs
        assert not dv["lot_number"] or dv["lot_number"] in gen.SEED_LOTS["GLVR-STEM-12"]
    for d in s["document_ref"].values():
        assert d["document_id"] in gen.SEED_DOCS
    objects = {"PART": parts, "CHANGE": s["change_item"], "PROCESS_PARAMETER": s["process_parameter"]}
    for rr in s["risk_ref"].values():
        assert rr["hazard_id"] in gen.SEED_HAZARDS and rr["object_id"] in objects[rr["object_type"]]


def test_seed_consistency_with_cohors_seed_data():
    devices = json.loads((REPO / "backend" / "app" / "seed_data" / "devices.json").read_text("utf-8"))
    seed_lots = {d["model"]: {l["lot_number"]: l["manufacturing_date"] for l in d["lots"]} for d in devices}
    for model, lots in gen.SEED_LOTS.items():
        assert seed_lots[model] == lots
    seed_udi = {d["model"]: d["basic_udi_di"] for d in devices}
    for model, udi in gen.SEED_BASIC_UDI.items():
        assert seed_udi[model] == udi
    parts = gen.build_dataset()["part"]["initial"]
    assert {(p["device_model"], p["basic_udi_di"]) for p in parts if p["part_type"] == "ASSEMBLY"} == set(
        gen.SEED_BASIC_UDI.items())
    tech = json.loads((REPO / "backend" / "app" / "seed_data" / "technical_data.json").read_text("utf-8"))
    glvr = next(p for p in tech["products"] if p["code"] == "GLVR")
    assert gen.SEED_HAZARDS <= {h["id"] for h in glvr["hazards"]}
    assert {"DV-GLVR-01", "DV-GLVR-02"} <= {t["test_id"] for t in glvr["tests"]}


# ---------------------------------------------------------------- scenario and negative controls
def test_fracture_hypothesis_is_testable_only_for_glvr_2025_015(lz):
    out, _ = lz
    hazards = _hazards_effective_per_lot(_mirror(out))
    assert {lot for lot, h in hazards.items() if FRACTURE in h} == {"GLVR-2025-015"}


def test_negative_controls(lz):
    out, _ = lz
    s = _mirror(out)
    hazards = _hazards_effective_per_lot(s)
    assert hazards["GLVR-2024-077"] == set()                    # clean lot
    assert hazards["GLVR-2025-033"] == {LOOSENING}               # confounder: coating, not fracture
    assert all(not hazards[lot] for lot in gen.SEED_LOTS["LRV-CR-4"])   # product without changes
    lrv_parts = {p["part_id"] for p in s["part"].values() if p["device_model"] == "LRV-CR-4"}
    assert not any(a["part_id"] in lrv_parts for a in s["change_affected_item"].values())


def test_capa_eco_not_retroactive(lz):
    out, _ = lz
    s = _mirror(out)
    assert _effective_lots(s, "ECO-GLVR-2025-011") == set()      # effective from 2025-12-01, after all seed lots
    assert s["change_item"]["ECO-GLVR-2025-011"]["capa_ref"] == "CAPA-2025-0117"


def test_incremental_file_updates_state(lz):
    out, _ = lz
    s = _mirror(out)
    assert s["change_item"]["ECO-GLVR-2025-011"]["status"] == "RELEASED"
    assert s["part_revision"]["P-GLVR-PP/C"]["lifecycle_state"] == "RELEASED"
    assert s["part_revision"]["P-GLVR-PP/B"]["superseded_on"] == "2025-12-01"


def test_retained_sample_failure_is_lot_bound(lz):
    out, _ = lz
    fails = [d for d in _mirror(out)["design_verification"].values() if d["result"] == "FAIL"]
    assert [(d["lot_number"], d["specimen_source"]) for d in fails] == [("GLVR-2025-015", "RETAINED_SAMPLE")]


# ---------------------------------------------------------------- determinism and upload guard
def test_deterministic_for_same_seed(tmp_path):
    a = gen.write_landing_zone(tmp_path / "a")
    b = gen.write_landing_zone(tmp_path / "b")
    assert a["files"] == b["files"]
    c = gen.write_landing_zone(tmp_path / "c", seed=gen.DEFAULT_SEED + 1)
    assert c["rowCounts"] == a["rowCounts"]


def test_upload_plan_order_and_tamper_detection(lz, tmp_path):
    out, manifest = lz
    order = up.plan_upload(out)
    assert order[0] == "LandingZone/_partnerEvents.json" and sorted(order) == sorted(manifest["files"])
    for i, rel in enumerate(order):
        if rel.endswith(f"{1:020d}.csv"):
            assert order[i - 1].endswith("_metadata.json")
    copy = tmp_path / "copy"
    gen.write_landing_zone(copy)
    target = copy / "LandingZone" / "plm.schema" / "part" / f"{1:020d}.csv"
    target.write_text(target.read_text("utf-8") + "X\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        up.plan_upload(copy)


def test_upload_dry_run_is_default(lz, capsys, monkeypatch):
    out, _ = lz
    monkeypatch.setattr(up, "execute_upload", lambda *a, **k: pytest.fail("must not upload in dry run"))
    monkeypatch.setattr(sys, "argv", ["upload_landing_zone.py", "--src", str(out),
                                      "--workspace-id", "00000000-0000-0000-0000-000000000001",
                                      "--mirrored-db-id", "00000000-0000-0000-0000-000000000002"])
    assert up.main() == 0
    assert "DRY RUN" in capsys.readouterr().out


def test_committed_output_matches_generator(tmp_path):
    committed = PLM_DIR / "landing_zone_out" / "manifest.json"
    if not committed.exists():
        pytest.skip("landing_zone_out not generated")
    fresh = gen.write_landing_zone(tmp_path)
    assert json.loads(committed.read_text("utf-8"))["files"] == fresh["files"]
