"""Data contract (contracts/cohors-data-contract.yaml) against the pilot ontology, its views and the backend.

Nothing reads the contract at runtime in the pilot. These checks keep it aligned with the pilot, so that Gold, the
Data MCP tool schemas and the semantic model descriptions can later be derived from it (ADR-012, contracts/README.md).
"""
from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "contracts" / "cohors-data-contract.yaml"
ONTOLOGY = ROOT / "fabric" / "ontology" / "PmsOntology.Ontology"
ONTOLOGY_SQL = ROOT / "fabric" / "sql-endpoint" / "pms_ontology.sql"
AGENT_DEFINITIONS = ROOT / "foundry" / "agents"
IMDRF_SEED = ROOT / "backend" / "app" / "seed_data" / "imdrf_codes.json"

TIERS = {"T0", "T1", "T2"}
TYPES = {"string", "boolean", "date", "datetime", "int64", "double"}
TMDL_TYPES = {"string": "string", "boolean": "boolean", "dateTime": "datetime", "int64": "int64", "double": "double"}
CARDINALITIES = {"one_to_one", "one_to_many", "many_to_one", "many_to_many"}
REMOVED_AGENT_DEFINITIONS = {"deadline_watch"}
ART88_METHODS = {"THRESHOLD", "POISSON", "CUSUM"}


class _UniqueKeyLoader(yaml.SafeLoader):
    """Safe loader that rejects duplicate keys; PyYAML would silently keep the last one."""


def _construct_mapping(loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False) -> dict:
    seen = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise yaml.constructor.ConstructorError(None, None, f"duplicate key {key!r}", key_node.start_mark)
        seen.add(key)
    return loader.construct_mapping(node, deep)


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping)


@pytest.fixture(scope="module")
def contract() -> dict:
    with CONTRACT.open(encoding="utf-8") as fh:
        return yaml.load(fh, Loader=_UniqueKeyLoader)


# --- pilot ontology (TMDL) -------------------------------------------------------------------------------------------

def _tmdl_objects(text: str, kind: str) -> dict[str, list[str]]:
    """Top-level TMDL objects of one kind (``entity``, ``table`` ...) with their indented lines."""
    objects: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        if line.startswith(f"{kind} "):
            current = line[len(kind) + 1:].strip().strip("'")
            objects[current] = []
        elif line and not line[0].isspace():
            current = None
        elif current is not None:
            objects[current].append(line)
    return objects


def _tmdl_value(lines: list[str], key: str, level: int = 1) -> str | None:
    prefix = "\t" * level + f"{key}: "
    return next((line[len(prefix):].strip().strip("'") for line in lines if line.startswith(prefix)), None)


def _tmdl_children(lines: list[str], child: str) -> dict[str, str | None]:
    """Child objects one level down (``column`` or ``property``) with their data type."""
    children: dict[str, str | None] = {}
    name = None
    for line in lines:
        match = re.match(rf"^\t{child} (.+)$", line)
        if match:
            name = match.group(1).strip().strip("'")
            children[name] = None
        elif line.startswith("\t") and not line.startswith("\t\t"):
            name = None
        elif name is not None and line.startswith("\t\tdataType: "):
            children[name] = line.split(": ", 1)[1].strip()
    return children


def _read_tmdl_dir(folder: str, kind: str) -> dict[str, list[str]]:
    objects: dict[str, list[str]] = {}
    for path in sorted((ONTOLOGY / folder).glob("*.tmdl")):
        objects.update(_tmdl_objects(path.read_text(encoding="utf-8"), kind))
    return objects


@pytest.fixture(scope="module")
def ontology() -> dict:
    return {
        "entities": _read_tmdl_dir("entities", "entity"),
        "tables": _read_tmdl_dir("tables", "table"),
        "entity_relationships": _tmdl_objects((ONTOLOGY / "entityRelationships.tmdl").read_text(encoding="utf-8"),
                                              "entityRelationship"),
        "relationships": _tmdl_objects((ONTOLOGY / "relationships.tmdl").read_text(encoding="utf-8"), "relationship"),
    }


def _gold_tables(contract: dict) -> set[str]:
    tables = contract["gold"]["tables"]
    return set(tables["from_change_concept"]) | set(tables["added_by_this_contract"])


def _all_fields(contract: dict):
    for name, entity in contract["entities"].items():
        for field_name, spec in entity["fields"].items():
            yield f"entities.{name}.{field_name}", spec
    for name, rel in contract["relationships"].items():
        for field_name, spec in (rel.get("attributes") or {}).items():
            yield f"relationships.{name}.{field_name}", spec
    for field_name, spec in contract["metrics"]["columns"].items():
        yield f"metrics.columns.{field_name}", spec


# --- structure -------------------------------------------------------------------------------------------------------

def test_contract_has_the_required_sections_and_header(contract):
    assert {"contract", "trust_tiers", "systems", "gold", "entities", "relationships", "dimensions", "metrics",
            "data_mcp", "agent_roles"} <= set(contract)
    header = contract["contract"]
    for key in ("name", "version", "status", "date", "decision_owner", "change_control", "derived_artifacts", "sources"):
        assert header.get(key), key
    assert re.fullmatch(r"\d+\.\d+\.\d+", str(header["version"]))
    assert set(header["change_control"]["versioning"]) == {"major", "minor", "patch"}
    for source in header["sources"]:
        assert (ROOT / source).exists(), source


def test_every_field_has_a_known_type_and_a_trust_tier(contract):
    tiers = contract["trust_tiers"]
    assert set(tiers["tiers"]) == TIERS
    assert tiers["default"] == "T2"
    for tier in tiers["tiers"].values():
        assert tier["definition"] and tier["check"] and tier["on_hit"]
    for path, spec in _all_fields(contract):
        assert spec.get("type") in TYPES, path
        assert spec.get("tier") in TIERS, path
        if "values" in spec:
            assert spec["values"] and len(spec["values"]) == len(set(spec["values"])), path


def test_entities_have_keys_owners_and_known_systems(contract):
    systems = set(contract["systems"])
    gold_tables = _gold_tables(contract)
    entity_tables = [entity["gold_table"] for entity in contract["entities"].values()]
    assert len(entity_tables) == len(set(entity_tables))
    for name, entity in contract["entities"].items():
        assert entity["status"] in {"pilot", "target"}, name
        assert entity["data_owner"] and entity["description"], name
        assert entity["gold_table"] in gold_tables, name
        assert set(entity["systems"]) <= systems, name
        assert len(entity["key"]) == 1 and entity["key"][0] in entity["fields"], name
        assert entity["fields"][entity["key"][0]]["tier"] == "T0", name
        if entity["status"] == "target":
            assert "pilot_entity" not in entity and "pilot_view" not in entity, name
        for cross_key in entity.get("cross_system_keys", []):
            assert cross_key["system"] in entity["systems"], name
            assert set(cross_key["fields"]) <= set(entity["fields"]), name


def test_relationships_point_to_declared_entities_and_keys(contract):
    entities = contract["entities"]
    gold_tables = _gold_tables(contract)
    entity_tables = {entity["gold_table"] for entity in entities.values()}
    for name, rel in contract["relationships"].items():
        assert rel["from"] in entities and rel["to"] in entities, name
        assert rel["cardinality"] in CARDINALITIES, name
        assert rel["status"] in {"pilot", "target", "derived"}, name
        source, target = entities[rel["from"]], entities[rel["to"]]
        if rel["status"] == "pilot":
            assert source["status"] == target["status"] == "pilot", name
        if rel["status"] == "derived":
            assert "join" not in rel and rel["derived_from"], name
            continue
        from_key, to_key = rel["join"]["from_key"], rel["join"]["to_key"]
        assert [to_key] == target["key"], name
        if "via" in rel:
            assert rel["cardinality"] == "many_to_many", name
            assert rel["via"] in gold_tables and rel["via"] not in entity_tables, name
            assert [from_key] == source["key"], name
        else:
            assert from_key in source["fields"], name
            assert source["fields"][from_key]["type"] == target["fields"][to_key]["type"], name


# --- alignment with the pilot ontology and its views -----------------------------------------------------------------

def test_pilot_views_cover_the_13_ontology_views(contract, ontology):
    sql_views = set(re.findall(r"CREATE OR ALTER VIEW pms_ontology\.(\w+)", ONTOLOGY_SQL.read_text(encoding="utf-8")))
    assert len(sql_views) == 13
    contract_views = [spec["pilot_view"] for spec in (*contract["entities"].values(), *contract["relationships"].values())
                      if "pilot_view" in spec]
    assert len(contract_views) == len(set(contract_views))
    assert set(contract_views) == sql_views == set(ontology["tables"])


def test_pilot_entities_match_the_ontology_entities(contract, ontology):
    pilot = {entity["pilot_entity"]: (name, entity) for name, entity in contract["entities"].items()
             if "pilot_entity" in entity}
    assert set(pilot) == set(ontology["entities"])
    for tmdl_name, lines in ontology["entities"].items():
        name, entity = pilot[tmdl_name]
        assert _tmdl_value(lines, "backingTable") == entity["pilot_view"], name
        assert [_tmdl_value(lines, "keyProperty")] == entity["key"], name
        for prop, tmdl_type in _tmdl_children(lines, "property").items():
            assert prop in entity["fields"], f"{name}.{prop}"
            assert entity["fields"][prop]["type"] == TMDL_TYPES[tmdl_type], f"{name}.{prop}"


def test_pilot_fields_match_the_view_columns(contract, ontology):
    for name, entity in contract["entities"].items():
        if "pilot_view" not in entity:
            continue
        columns = _tmdl_children(ontology["tables"][entity["pilot_view"]], "column")
        in_gold = {f: spec for f, spec in entity["fields"].items() if spec.get("in_gold", True)}
        assert set(in_gold) == set(columns), name
        for column, tmdl_type in columns.items():
            assert in_gold[column]["type"] == TMDL_TYPES[tmdl_type], f"{name}.{column}"
    for name, rel in contract["relationships"].items():
        if "pilot_view" not in rel:
            continue
        columns = _tmdl_children(ontology["tables"][rel["pilot_view"]], "column")
        attributes = rel.get("attributes") or {}
        assert set(columns) == {rel["join"]["from_key"], rel["join"]["to_key"], *attributes}, name
        for attribute, spec in attributes.items():
            assert spec["type"] == TMDL_TYPES[columns[attribute]], f"{name}.{attribute}"


def test_pilot_relationships_match_the_ontology_relationships(contract, ontology):
    entities = contract["entities"]
    by_pilot_entity = {entity["pilot_entity"]: name for name, entity in entities.items() if "pilot_entity" in entity}
    by_pilot_name = {rel["pilot_name"]: rel for rel in contract["relationships"].values() if "pilot_name" in rel}
    assert set(by_pilot_name) == set(ontology["entity_relationships"])
    columns = {name: (_tmdl_value(lines, "fromColumn"), _tmdl_value(lines, "toColumn"))
               for name, lines in ontology["relationships"].items()}
    for pilot_name, lines in ontology["entity_relationships"].items():
        rel = by_pilot_name[pilot_name]
        assert by_pilot_entity[_tmdl_value(lines, "fromEntity")] == rel["from"], pilot_name
        assert by_pilot_entity[_tmdl_value(lines, "toEntity")] == rel["to"], pilot_name
        source_view, target_view = entities[rel["from"]]["pilot_view"], entities[rel["to"]]["pilot_view"]
        from_key, to_key = rel["join"]["from_key"], rel["join"]["to_key"]
        if _tmdl_value(lines, "type", level=2) == "table":
            bridge = _tmdl_value(lines, "table", level=2)
            assert bridge == rel["pilot_view"], pilot_name
            assert columns[_tmdl_value(lines, "fromRelationship", level=2)] == (
                f"{bridge}.{from_key}", f"{source_view}.{entities[rel['from']]['key'][0]}"), pilot_name
            assert columns[_tmdl_value(lines, "toRelationship", level=2)] == (
                f"{bridge}.{to_key}", f"{target_view}.{to_key}"), pilot_name
        else:
            assert columns[_tmdl_value(lines, "relationship", level=2)] == (
                f"{source_view}.{from_key}", f"{target_view}.{to_key}"), pilot_name


# --- dimensions, metrics and backend constants -----------------------------------------------------------------------

def test_imdrf_dimension_is_a_hierarchy_over_the_annexes(contract):
    dimension = contract["dimensions"]["imdrf_code"]
    hierarchy = contract["relationships"][dimension["hierarchy"]["relationship"]]
    assert hierarchy["from"] == hierarchy["to"] == dimension["entity"]
    assert hierarchy["join"]["from_key"] == dimension["hierarchy"]["parent_field"]
    annexes = dimension["annexes"]
    assert list(annexes) == contract["entities"][dimension["entity"]]["fields"]["annex"]["values"]
    seed_annexes = {code["annex"] for code in json.loads(IMDRF_SEED.read_text(encoding="utf-8"))}
    assert {letter for letter, annex in annexes.items() if annex["in_pilot"]} == seed_annexes


def test_metric_definitions_match_the_statistics_oracle(contract):
    from app import stats

    metrics = contract["metrics"]
    assert metrics["stats_version"] == stats.STATS_VERSION
    assert metrics["gold_table"] in _gold_tables(contract)
    definitions = metrics["definitions"]
    for name, definition in definitions.items():
        assert set(definition["allowed_dimensions"]) <= set(contract["dimensions"]), name
    rate = definitions["incident_rate_per_1000"]
    assert rate["numerator"] in definitions and rate["denominator"] in definitions
    methods = set(definitions["art88_indicator_result"]["methods"])
    assert methods == ART88_METHODS
    for entity in ("PmsPlanIndicator", "TrendSignal"):
        assert set(contract["entities"][entity]["fields"]["method"]["values"]) == methods
    series = [{"period": "2026-Q1", "events": 2, "exposure": 1000}, {"period": "2026-Q2", "events": 3, "exposure": 900}]
    for method in methods:
        stats.evaluate_indicator("contract-check", method, 4.0, series)
    oracle_fields = {f.name for f in dataclasses.fields(stats.IndicatorResult)}
    for column, spec in metrics["columns"].items():
        if "oracle_field" in spec:
            assert spec["oracle_field"] in oracle_fields, column
    from app.services import spht

    context = definitions["case_rate_context"]
    assert context["method"] in methods and context["alpha"] == spht.RATE_SIGNAL_ALPHA
    assert set(context["fields_read_by_spht_check"]) <= oracle_fields


def test_similarity_threshold_matches_the_backend_default(contract, monkeypatch):
    monkeypatch.delenv("CORRELATION_SIMILARITY_THRESHOLD", raising=False)
    from app.config import Settings

    similar = contract["relationships"]["case_similar_to_case"]
    assert similar["status"] == "derived"
    assert similar["traversable_by_data_mcp"] is False
    assert similar["min_similarity"] == Settings().correlation_similarity_threshold == 0.80


def test_value_lists_match_the_backend(contract):
    from app.reporting import CASE_REPORT_TYPES, PERIODIC_REPORT_TYPES
    from app.schemas import SIGNAL_SOURCES

    fields = contract["entities"]
    assert set(fields["Signal"]["fields"]["source"]["values"]) == set(SIGNAL_SOURCES)
    assert set(fields["Report"]["fields"]["report_type"]["values"]) == set(CASE_REPORT_TYPES) | set(PERIODIC_REPORT_TYPES)


# --- agent roles -----------------------------------------------------------------------------------------------------

def test_agent_roles_match_the_agent_definitions(contract):
    definitions = {path.stem for path in AGENT_DEFINITIONS.glob("*.yaml")}
    roles = contract["agent_roles"]
    assert set(roles) == definitions - REMOVED_AGENT_DEFINITIONS
    tools = set(contract["data_mcp"]["tools"])
    app_roles = [role["app_role"] for role in roles.values() if "app_role" in role]
    assert len(app_roles) == len(set(app_roles))
    for name, role in roles.items():
        assert set(role["data_mcp_tools"]) <= tools, name
        assert set(role["gold_entities"]) <= set(contract["entities"]), name
        assert set(role["free_text_tiers"]) <= TIERS - {"T2"}, name
        if role["data_mcp_tools"]:
            assert "investigation" in role["tracks"] and role["app_role"], name
        else:
            assert "app_role" not in role and not role["gold_entities"] and not role["metrics"], name
    verifier = roles["medical_verifier"]
    assert verifier["blinded"] is True and not verifier["data_mcp_tools"]
