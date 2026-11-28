"""Local regression for fabric/scripts/setup_fabric.py (review findings B1-B3).

B1: the data agent gets PmsOntology as context source next to its query sources (PmsAnalytics, the mirrored database
restricted to the views pms_ontology.*), verified against the published definition and the downloaded context.
B2: ontology parts are item-relative; Fabric errors are reported as they are (no guessed cause).
B3: the SQL server identity needs write access to the mirrored database before startMirroring.

The Fabric REST API is replaced by an in-memory fake that follows the documented contracts (paging with
continuationToken/continuationUri, long-running operations via x-ms-operation-id or Location, item definitions as
InlineBase64 parts, getMirroringStatus, startMirroring, getTablesMirroringStatus). The tests prove the script's logic
against these contracts. They are no evidence that the live service behaves that way; that needs the live activation
run (docs/fabric-foundry-iq-target-architecture.md, section 8).
"""
from __future__ import annotations

import copy
import importlib.util
import json
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "fabric" / "scripts" / "setup_fabric.py"


def _load():
    spec = importlib.util.spec_from_file_location("setup_fabric", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["setup_fabric"] = module  # dataclasses resolve the module of Options via sys.modules
    spec.loader.exec_module(module)
    return module


sf = _load()
API = sf.API


def _guid(name: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"pms-test/{name}"))


WS, DECOY_WS = _guid("workspace"), _guid("workspace-decoy")
CAP, OTHER_CAP = _guid("capacity"), _guid("capacity-other")
CONN, SQL_MI, OPERATOR = _guid("connection"), _guid("sql-server-identity"), _guid("operator")
ENDPOINT_ID = _guid("sql-endpoint")
ENDPOINT = "abcdefgh12345678-ijklmnop.datawarehouse.fabric.microsoft.com"
REPL = {"MIRROR_SQL_ENDPOINT": ENDPOINT, "MIRROR_SQL_ENDPOINT_ID": ENDPOINT_ID}
NOW = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)
LAST_SYNC = "2026-11-20T09:59:30.1234567Z"  # 30 s before NOW, seven fractional digits like the service

MODEL_DIR = REPO / "fabric" / "semantic-model" / "PmsAnalytics.SemanticModel"
ONTOLOGY_DIR = REPO / "fabric" / "ontology" / "PmsOntology.Ontology"
AGENT_DIR = REPO / "fabric" / "data-agent"
SAMPLE = json.loads((REPO / "fabric" / "config.sample.json").read_text(encoding="utf-8"))
ONTO_FILES = sf.folder_files(ONTOLOGY_DIR, REPL)
MODEL_FILES = sf.folder_files(MODEL_DIR, REPL)
MODEL_TABLES = sf.tmdl_names({p: t for p, t in MODEL_FILES.items() if p.startswith("definition/")})["table"]
FEWSHOTS = json.loads((AGENT_DIR / "fewshots.ontology-views.json").read_text(encoding="utf-8"))
VIEW_ELEMENTS_TEXT = (AGENT_DIR / sf.VIEW_ELEMENTS_FILE).read_text(encoding="utf-8")
MIRROR_TYPES = sf.SELECTABLE["mirrored_database"]
DRAFT, PUBLISHED = f"{sf.AGENT_CONFIG}/draft", f"{sf.AGENT_CONFIG}/published"
MODEL_SOURCE, MIRROR_SOURCE = "semantic_model-PmsAnalytics", "mirrored_database-mdb_pms_sql"


def _cfg(**over) -> dict:
    cfg = copy.deepcopy(SAMPLE)
    cfg["capacityId"] = CAP
    cfg["mirroring"].update(connectionId=CONN, sqlServerPrincipalId=SQL_MI)
    cfg.update(over)
    return cfg


class R:
    """requests.Response stand-in."""

    def __init__(self, status: int = 200, body=None, headers: dict | None = None, raw: str | None = None):
        self.status_code, self.headers = status, dict(headers or {})
        self.text = raw if raw is not None else ("" if body is None else json.dumps(body))
        self.content = self.text.encode("utf-8")

    def json(self):
        return json.loads(self.text)


class Token:
    def __init__(self, token: str, expires_on: float):
        self.token, self.expires_on = token, expires_on


class FakeCredential:
    def __init__(self, lifetime: int = 3600):
        self.lifetime, self.calls = lifetime, 0

    def get_token(self, scope: str) -> Token:
        assert scope == sf.SCOPE
        self.calls += 1
        return Token(f"tok-{self.calls}", time.time() + self.lifetime)


class Scripted:
    """Session that answers with the given responses in order and records the requests."""

    def __init__(self, *responses: R):
        self.responses, self.calls = list(responses), []

    def request(self, method, url, headers=None, timeout=None, **kw):
        assert headers["Authorization"].startswith("Bearer tok-") and timeout == 120
        self.calls.append((method, url, kw.get("json")))
        return self.responses.pop(0)


class FakeFabricService:
    """In-memory Fabric REST v1 along the documented contracts; records every request."""

    def __init__(self, tables: list[str] | None = None):
        self.tables = list(tables or SAMPLE["sourceTables"])
        self.workspaces: dict[str, dict] = {}
        self.roles: list[dict] = []
        self.items: dict[str, dict] = {}
        self.ops: dict[str, dict] = {}
        self.calls: list[tuple[str, str, object]] = []
        self.sleeps: list[float] = []
        self.create_error: dict[str, tuple[int, dict]] = {}
        self.assign_progress: list[str] = []
        self.table_override: dict[str, dict | None] = {}
        self.mirror_status: str | None = None
        self.stuck_starting = False
        self.starts = 0
        mirror = r"/workspaces/([^/]+)/mirroredDatabases/([^/]+)"
        self.routes = [
            (r"GET /workspaces", self._list_workspaces),
            (r"POST /workspaces", self._create_workspace),
            (r"GET /workspaces/([^/]+)", self._get_workspace),
            (r"POST /workspaces/([^/]+)/assignToCapacity", self._assign),
            (r"GET /workspaces/([^/]+)/roleAssignments", self._list_roles),
            (r"POST /workspaces/([^/]+)/roleAssignments", self._add_role),
            (r"GET /workspaces/([^/]+)/items", self._list_items),
            (r"POST /workspaces/([^/]+)/items", self._create_item),
            (r"POST /workspaces/([^/]+)/items/([^/]+)/getDefinition", self._get_definition),
            (r"POST /workspaces/([^/]+)/items/([^/]+)/updateDefinition", self._update_definition),
            (rf"GET {mirror}", self._get_mirror),
            (rf"POST {mirror}/getMirroringStatus", self._mirroring_status),
            (rf"POST {mirror}/startMirroring", self._start_mirroring),
            (rf"POST {mirror}/getTablesMirroringStatus", self._table_status),
            (r"GET /operations/([^/]+)", self._operation),
            (r"GET /operations/([^/]+)/result", self._operation_result),
        ]

    # ---- transport and inspection
    def request(self, method, url, headers=None, timeout=None, **kw):
        assert headers["Authorization"].startswith("Bearer tok-") and timeout == 120, (headers, timeout)
        assert url.startswith(API + "/"), url
        path, _, query = url[len(API):].partition("?")
        self.calls.append((method, url[len(API):], copy.deepcopy(kw.get("json"))))
        for pattern, handler in self.routes:
            m = re.fullmatch(pattern, f"{method} {path}")
            if m:
                return handler(kw.get("json"), query, *m.groups())
        raise AssertionError(f"unexpected request {method} {url}")

    def called(self, method: str, suffix: str) -> list[tuple[str, str, object]]:
        return [c for c in self.calls if c[0] == method and c[1].split("?")[0].endswith(suffix)]

    def item(self, item_type: str, name: str) -> dict | None:
        return next((i for i in self.items.values() if i["type"] == item_type and i["displayName"] == name), None)

    def add_workspace(self, ws_id: str, name: str, capacity: str | None) -> dict:
        ws = {"id": ws_id, "displayName": name, "description": "", "type": "Workspace"}
        if capacity:
            ws.update(capacityId=capacity, capacityAssignmentProgress="Completed")
        self.workspaces[ws_id] = ws
        return ws

    # ---- workspaces and role assignments
    def _list_workspaces(self, body, query):
        if query == "continuationToken=page2":
            return R(200, {"value": [{k: v for k, v in w.items() if not k.startswith("_")}
                                     for w in self.workspaces.values()]})
        assert query == "", query
        return R(200, {"value": [{"id": DECOY_WS, "displayName": "ws-pms-pilot-archive", "type": "Workspace"}],
                       "continuationToken": "page2", "continuationUri": f"{API}/workspaces?continuationToken=page2"})

    def _create_workspace(self, body, query):
        assert body["displayName"] not in {w["displayName"] for w in self.workspaces.values()}
        ws = self.add_workspace(WS, body["displayName"], body.get("capacityId"))
        return R(201, ws)

    def _get_workspace(self, body, query, ws_id):
        ws = self.workspaces.get(ws_id)
        if ws is None:
            return R(404, {"errorCode": "WorkspaceNotFound", "message": "The requested workspace was not found"})
        if ws.get("_pending") and self.assign_progress:
            ws["capacityAssignmentProgress"] = self.assign_progress.pop(0)
            if ws["capacityAssignmentProgress"] == "Completed":
                ws["capacityId"] = ws.pop("_pending")
        return R(200, {k: v for k, v in ws.items() if not k.startswith("_")})

    def _assign(self, body, query, ws_id):
        self.workspaces[ws_id].update(_pending=body["capacityId"], capacityAssignmentProgress="InProgress")
        return R(202)

    def _list_roles(self, body, query, ws_id):
        return R(200, {"value": copy.deepcopy(self.roles)})

    def _add_role(self, body, query, ws_id):
        assert body == {"principal": {"id": SQL_MI, "type": "ServicePrincipal"}, "role": "Contributor"}, body
        self.roles.append({"id": SQL_MI, **copy.deepcopy(body)})
        return R(201, self.roles[-1])

    # ---- items and definitions
    @staticmethod
    def _summary(item: dict) -> dict:
        return {k: item[k] for k in ("id", "type", "displayName", "description", "workspaceId")}

    def _list_items(self, body, query, ws_id):
        item_type = query.removeprefix("type=") if query else None
        return R(200, {"value": [self._summary(i) for i in self.items.values()
                                 if i["workspaceId"] == ws_id and item_type in (None, i["type"])]})

    def _create_item(self, body, query, ws_id):
        item_type, name = body["type"], body["displayName"]
        if item_type in self.create_error:
            return R(*self.create_error[item_type])
        assert self.item(item_type, name) is None, f"{item_type} {name} exists (the service answers 409)"
        definition = body.get("definition") or {}
        item = {"id": _guid(f"item/{item_type}/{name}"), "type": item_type, "displayName": name,
                "description": body.get("description", ""), "workspaceId": ws_id, "updates": 0,
                "format": definition.get("format"), "files": sf.decode_parts(definition.get("parts") or [])}
        self.items[item["id"]] = item
        if item_type == "MirroredDatabase":
            self.mirror_status = "Initialized"
            return R(201, self._summary(item))
        if item_type == "SemanticModel":
            op = self._start_operation(["Running", "Succeeded"], self._summary(item))
            return R(202, headers={"Location": f"{API}/operations/{op}", "Retry-After": "1"})
        if item_type == "Ontology":  # operation without result: the script has to find the item by name
            op = self._start_operation(["Succeeded"], None)
            return R(202, headers={"x-ms-operation-id": op, "Retry-After": "1"})
        return R(202)  # accepted without operation headers: the script verifies by readback

    @staticmethod
    def _definition(item: dict) -> dict:
        files = {".platform": json.dumps({"metadata": {"type": item["type"], "displayName": item["displayName"]}}),
                 **item["files"]}
        return {"definition": {"parts": sf.parts_of(files), **({"format": item["format"]} if item["format"] else {})}}

    def _get_definition(self, body, query, ws_id, item_id):
        item = self.items.get(item_id)
        if item is None:
            return R(404, {"errorCode": "ItemNotFound"})
        if item["type"] == "SemanticModel":
            assert query == "format=TMDL", query
            op = self._start_operation(["Succeeded"], self._definition(item))
            return R(202, headers={"x-ms-operation-id": op, "Retry-After": "1"})
        assert query == "", query
        return R(200, self._definition(item))

    def _update_definition(self, body, query, ws_id, item_id):
        assert query == "", "updateMetadata must not be requested"
        files = sf.decode_parts(body["definition"]["parts"])
        assert ".platform" not in files, ".platform is only accepted with updateMetadata=true"
        item = self.items[item_id]
        keep = {".platform": item["files"][".platform"]} if ".platform" in item["files"] else {}
        item.update(files={**keep, **files}, format=body["definition"].get("format"), updates=item["updates"] + 1)
        return R(200)

    # ---- mirroring
    def _get_mirror(self, body, query, ws_id, item_id):
        item = self.items[item_id]
        assert item["type"] == "MirroredDatabase"
        return R(200, {**self._summary(item), "properties": {"sqlEndpointProperties": {
            "provisioningStatus": "Success", "connectionString": ENDPOINT, "id": ENDPOINT_ID}}})

    def _mirroring_status(self, body, query, ws_id, item_id):
        status = self.mirror_status
        if status == "Starting" and not self.stuck_starting:
            self.mirror_status = "Running"
        return R(200, {"status": status})

    def _start_mirroring(self, body, query, ws_id, item_id):
        assert self.mirror_status in ("Initialized", "Stopped"), self.mirror_status
        self.starts += 1
        self.mirror_status = "Starting"
        return R(200)

    def _table_status(self, body, query, ws_id, item_id):
        rows = []
        for table in self.tables:
            row = {"sourceObjectType": "Table", "sourceSchemaName": "pms", "sourceTableName": table,
                   "status": "Replicating", "metrics": {"processedBytes": 4096, "processedRows": 12,
                                                         "lastSyncDateTime": LAST_SYNC, "lastSyncLatencyInSeconds": 4}}
            if table in self.table_override:
                if self.table_override[table] is None:
                    continue
                row.update(self.table_override[table])
            rows.append(row)
        if query == "":
            return R(200, {"data": rows[:10], "continuationToken": "tok/1"})
        assert query == "continuationToken=tok%2F1", query
        return R(200, {"data": rows[10:]})

    # ---- long-running operations
    def _start_operation(self, states: list[str], result) -> str:
        op = f"op-{len(self.ops) + 1}"
        self.ops[op] = {"states": list(states), "result": result}
        return op

    def _operation(self, body, query, op):
        states = self.ops[op]["states"]
        state = states.pop(0) if len(states) > 1 else states[0]
        return R(200, {"status": state, "percentComplete": 100 if state == "Succeeded" else 50})

    def _operation_result(self, body, query, op):
        result = self.ops[op]["result"]
        return R(200, result) if result is not None else R(404, {"errorCode": "OperationHasNoResult"})


def _run(svc: FakeFabricService, cfg: dict | None = None, deploy=None, now: datetime = NOW,
         **opts) -> tuple[int, dict, list[str]]:
    """One setup run against the fake: (exit code, result document, deployed SQL files)."""
    deployed: list[str] = []

    def deploy_views(server, database, sql_file):
        assert (server, database) == (ENDPOINT, "mdb_pms_sql")
        deployed.append(sql_file.name)
        return sf.defined_views(sql_file.read_text(encoding="utf-8"))

    options = sf.Options(**{"wait_seconds": 3, "poll_interval": 1, **opts})
    fab = sf.Fabric(session=svc, credential=FakeCredential(), sleep=svc.sleeps.append)
    code, out = sf.run(fab, cfg or _cfg(), options, now=now, deploy_views=deploy or deploy_views)
    json.dumps(out)  # the result is one JSON document
    return code, out, deployed


def _step(out: dict, name: str) -> dict:
    return next(s for s in out["steps"] if s["step"] == name)


STEPS = ["config", "workspace", "mirroring-item", "sql-mi-permission", "start-mirroring", "table-status",
         "sql-endpoint", "views", "semantic-model", "ontology", "data-agent", "ontology-context"]


def _svc(**kw) -> FakeFabricService:
    svc = FakeFabricService(**kw)
    svc.add_workspace(WS, "ws-pms-pilot", CAP)
    return svc


def _instructions() -> str:
    return sf.render((AGENT_DIR / "instructions.md").read_text(encoding="utf-8"),
                     {"SEMANTIC_MODEL_NAME": "PmsAnalytics", "MIRRORED_DATABASE_NAME": "mdb_pms_sql",
                      "ONTOLOGY_NAME": "PmsOntology"}, "instructions.md")


def _sources(model_id: str, mirror_id: str) -> list[tuple[str, dict, dict | None]]:
    """The two scripted sources exactly as setup_fabric.data_agent builds them."""
    def load(name: str, repl: dict[str, str]) -> dict:
        return json.loads(sf.render((AGENT_DIR / name).read_text(encoding="utf-8"), repl, name))

    analytics = load("datasource.analytics-model.json", {"SEMANTIC_MODEL_ID": model_id, "WORKSPACE_ID": WS,
                                                          "SEMANTIC_MODEL_NAME": "PmsAnalytics"})
    views = load("datasource.ontology-views.json", {"MIRRORED_DATABASE_ID": mirror_id, "WORKSPACE_ID": WS,
                                                     "MIRRORED_DATABASE_NAME": "mdb_pms_sql"})
    views["elements"] = sf.ontology_view_elements(VIEW_ELEMENTS_TEXT, sf.ontology_view_names(ONTO_FILES))
    return [(MODEL_SOURCE, analytics, None), (MIRROR_SOURCE, views, FEWSHOTS)]


def _ont(pinned: datetime = NOW, ws_name: str = "ws-pms-pilot") -> dict[str, str]:
    return {"ONT_WorkspaceId": WS, "ONT_ItemId": _guid("item/MirroredDatabase/mdb_pms_sql"),
            "ONT_ItemKind": "MirroredDatabase", "ONT_ItemName": "mdb_pms_sql", "ONT_WorkspaceName": ws_name,
            "ONT_PinnedAtUtc": pinned.strftime(sf.PIN_FORMAT)}


PORTAL_ONTOLOGY = REPO / "backend" / "tests" / "fixtures" / "agent_published_ontology_pmsontology.json"
LIVE_ONTOLOGY_ID = "00000000-0000-4000-8000-000000000101"  # synthetic artifactId of the fixture


def _portal_ontology(onto_id: str, name: str = "PmsOntology") -> str:
    """Ontology source as the portal stores it in the data agent: the fixture is the live published
    ontologies/PmsOntology/ontology.json of pms-data-agent (23.11.2026, 13:30) with synthetic artifact
    and workspace ids; here they are replaced by the test's ids."""
    doc = json.loads(PORTAL_ONTOLOGY.read_text(encoding="utf-8"))
    doc.update(artifactId=onto_id, workspaceId=WS, displayName=name)
    return json.dumps(doc, indent=2, ensure_ascii=False)


def _publish(files: dict[str, str], onto_id: str, folder: str | None = None,
             datasource: dict | None = None) -> dict[str, str]:
    """What the operator does in the portal: add PmsOntology as source, select every PmsAnalytics table, publish.
    Without folder the ontology is stored as the portal does (ontologies/<name>/ontology.json)."""
    files = {k: v for k, v in files.items() if k != ".platform"}
    if folder is None:
        files[f"{DRAFT}/ontologies/PmsOntology/ontology.json"] = _portal_ontology(onto_id)
    else:
        files[f"{DRAFT}/{folder}/datasource.json"] = json.dumps(
            datasource or {"artifactId": onto_id, "workspaceId": WS, "displayName": "PmsOntology"})
    key = f"{DRAFT}/{MODEL_SOURCE}/datasource.json"
    model = json.loads(files[key])
    model["elements"] = [{"id": _guid(f"portal/{t}"), "is_selected": True, "display_name": t,
                          "type": "semantic_model.table"} for t in MODEL_TABLES]
    files[key] = json.dumps(model)
    for path in [p for p in files if p.startswith(f"{DRAFT}/")]:
        files[PUBLISHED + path[len(DRAFT):]] = files[path]
    files[f"{sf.AGENT_CONFIG}/publish_info.json"] = json.dumps({"$schema": "1.0.0", "description": "portal"})
    return files


def _portal_publish(svc: FakeFabricService) -> None:
    agent = svc.item("DataAgent", "pms-data-agent")
    agent["files"] = _publish(agent["files"], svc.item("Ontology", "PmsOntology")["id"])


def _context_text(skip: tuple[str, ...] = ()) -> str:
    """A downloaded ontology context: entity types, relationship types written together, schema-qualified views."""
    decl = sf.tmdl_names(ONTO_FILES)
    lines = ["# Ontology PmsOntology", "## Entity types"] + [f"- {e}" for e in decl["entity"] if e not in skip]
    lines += ["## Relationship types"] + ["- " + "".join(w[:1].upper() + w[1:] for w in r.split())
                                          for r in decl["entityRelationship"] if r not in skip]
    lines += ["## Bindings"] + [f"- {v}" for v in sf.ontology_view_names(ONTO_FILES) if v.split(".")[-1] not in skip]
    return "\n".join(lines) + "\n"


def test_setup_gates_until_the_published_agent_has_the_ontology_as_context(tmp_path):
    """B1-B3 end to end against the fake service: permission gate before startMirroring, item-relative ontology
    parts, the data agent with both query sources, then the portal gate until PmsOntology is a published source and
    the downloaded context names every entity, relationship and bound view."""
    svc, n_tables = _svc(), len(SAMPLE["sourceTables"])

    # run 1: the SQL server identity has no write access yet -> gate before startMirroring
    code, out, deployed = _run(svc)
    assert (code, out["status"], out["gate"]["step"]) == (sf.EXIT_GATE, "gate_pending", "sql-mi-permission")
    assert [s["step"] for s in out["steps"]] == STEPS[:3] and deployed == []
    mirror = svc.item("MirroredDatabase", "mdb_pms_sql")
    assert _step(out, "mirroring-item") == {"step": "mirroring-item", "action": "created", "id": mirror["id"],
                                            "tables": n_tables}
    assert json.loads(mirror["files"]["mirroring.json"])["properties"]["source"]["typeProperties"] == {
        "connection": CONN, "database": "pmsdb"}
    assert out["gate"]["details"] == {"principalId": SQL_MI, "mirroredDatabase": "mdb_pms_sql",
                                      "reason": "no workspace role and no confirmed item permission"}
    assert "--sql-mi-item-permission-confirmed" in out["gate"]["action"]
    assert "--grant-sql-mi-workspace-role" in out["gate"]["action"]
    assert not svc.called("POST", "/startMirroring") and svc.mirror_status == "Initialized"

    # run 2: grant the workspace role, start once, deploy, create the items -> gate: ontology not yet a source
    code, out, deployed = _run(svc, grant_sql_mi_workspace_role=True)
    assert (code, out["gate"]["step"]) == (sf.EXIT_GATE, "ontology-context")
    assert [s["step"] for s in out["steps"]] == STEPS[:-1]
    assert _step(out, "sql-mi-permission") == {"step": "sql-mi-permission", "action": "granted",
                                               "basis": "workspace role Contributor"}
    (grant,), (start,) = svc.called("POST", "/roleAssignments"), svc.called("POST", "/startMirroring")
    assert svc.calls.index(grant) < svc.calls.index(start) and svc.starts == 1
    assert _step(out, "start-mirroring") == {"step": "start-mirroring", "action": "started", "status": "Running"}
    assert _step(out, "table-status") == {"step": "table-status", "action": "verified", "replicating": n_tables,
                                          "maxLastSyncAgeSeconds": 30}
    assert deployed == ["pms_analytics.sql", "pms_ontology.sql"]
    model, onto = svc.item("SemanticModel", "PmsAnalytics"), svc.item("Ontology", "PmsOntology")
    assert model["format"] == "TMDL" and model["files"] == MODEL_FILES
    assert not any("{{" in text for text in model["files"].values())
    assert onto["format"] is None and onto["files"] == sf.ontology_source_annotations(ONTO_FILES, _ont())
    assert "entities/Case.tmdl" in onto["files"] and not any("ONT_" in t for t in ONTO_FILES.values())
    assert _step(out, "ontology")["sourceAnnotations"] == {"itemId": mirror["id"],
                                                           "pinnedAtUtc": ["2026-11-20T10:00:00.000Z"]}
    assert sf.ontology_annotation_problems(onto["files"], WS, mirror["id"]) == []
    assert not any(p.startswith("definition/") for p in onto["files"])
    agent = svc.item("DataAgent", "pms-data-agent")
    files = agent["files"]
    assert set(files) == {f"{sf.AGENT_CONFIG}/data_agent.json", f"{DRAFT}/stage_config.json",
                          f"{DRAFT}/{MODEL_SOURCE}/datasource.json", f"{DRAFT}/{MIRROR_SOURCE}/datasource.json",
                          f"{DRAFT}/{MIRROR_SOURCE}/fewshots.json"}
    draft = sf._stage_sources(files, "draft")
    assert draft[MODEL_SOURCE]["artifactId"] == model["id"] and "elements" not in draft[MODEL_SOURCE]
    assert draft[MIRROR_SOURCE]["artifactId"] == mirror["id"]
    assert [e["type"] for e in draft[MIRROR_SOURCE]["elements"]] == ["schema_grouping"]
    views = sf.selected_tables(draft[MIRROR_SOURCE]["elements"], MIRROR_TYPES)
    assert views == set(sf.ontology_view_names(ONTO_FILES)) and len(views) == 13
    assert all(v.startswith("pms_ontology.") for v in views)
    assert json.loads(files[f"{DRAFT}/{MIRROR_SOURCE}/fewshots.json"]) == FEWSHOTS and len(FEWSHOTS["fewShots"]) == 6
    assert json.loads(files[f"{DRAFT}/stage_config.json"])["aiInstructions"] == _instructions()
    problems = out["gate"]["details"]["problems"]
    assert problems[:3] == ["data agent is not published (publish_info.json missing)",
                            f"draft: ontology PmsOntology ({onto['id']}) is not a source",
                            f"published: ontology PmsOntology ({onto['id']}) is not a source"]
    assert out["gate"]["details"]["publishedSources"] == []
    assert out["next"] is None

    # the operator adds the ontology, selects every PmsAnalytics table and publishes
    _portal_publish(svc)
    code, out, _ = _run(svc)
    assert (code, out["gate"]["step"]) == (sf.EXIT_GATE, "ontology-context")
    assert out["gate"]["details"] == {"expectedNames": sf.context_names(ONTO_FILES)}
    assert _step(out, "mirroring-item")["action"] == "unchanged"
    assert _step(out, "sql-mi-permission")["action"] == "verified"
    assert _step(out, "start-mirroring") == {"step": "start-mirroring", "action": "running", "status": "Running"}
    assert svc.starts == 1
    assert _step(out, "data-agent")["action"] == "unchanged" and agent["updates"] == 0
    assert _step(out, "ontology")["action"] == "unchanged" and onto["updates"] == 0

    # downloaded context (BOM, relationship names written together, schema-qualified views) -> complete
    ctx = tmp_path / "ontology-context.md"
    ctx.write_text(_context_text(), encoding="utf-8-sig")
    code, out, _ = _run(svc, verify_ontology_context=str(ctx))
    assert (code, out["status"], out["gate"]) == (sf.EXIT_OK, "complete", None)
    assert _step(out, "ontology-context") == {"step": "ontology-context", "action": "verified",
                                              "names": len(sf.context_names(ONTO_FILES)), "file": str(ctx)}
    assert set(out["env"]) == set(sf.ENV_KEYS) and out["env"]["FABRIC_SQL_ENDPOINT"] == ENDPOINT
    nxt = out["next"]
    assert f"azd env set FABRIC_WORKSPACE_ID {WS}" in nxt["activation"]
    assert nxt["activation"][-1] == "azd provision"
    assert not any("ENABLED" in c or "FABRIC_DATA_AGENT_ENDPOINT" in c for c in nxt["activation"])
    assert nxt["analyticsActivation"]["commands"] == ["azd env set FABRIC_ANALYTICS_ENABLED true", "azd provision"]
    agent_cmds = nxt["dataAgentActivation"]["commands"]
    assert [c.split()[3] for c in agent_cmds[:3]] == ["FABRIC_DATA_AGENT_ENDPOINT", "FABRIC_DATA_AGENT_CLIENT_ID",
                                                      "FABRIC_DATA_AGENT_ENABLED"]
    assert "gate 11" in nxt["dataAgentActivation"]["precondition"]

    # a context without one bound view is not accepted
    ctx.write_text(_context_text(skip=("dim_pms_plan_indicator",)), encoding="utf-8")
    code, out, _ = _run(svc, verify_ontology_context=str(ctx))
    assert (code, out["gate"]["details"]) == (sf.EXIT_GATE, {"missing": ["dim_pms_plan_indicator"], "file": str(ctx)})
    code, out, _ = _run(svc, verify_ontology_context=str(tmp_path / "missing.md"))
    assert (code, out["failedStep"]) == (sf.EXIT_ERROR, "ontology-context") and "not found" in out["error"]

    # draft drift (instructions edited in the portal): restored from the repository, portal parts survive
    published = {k: v for k, v in agent["files"].items() if k.startswith(f"{PUBLISHED}/")}
    stage_key = f"{DRAFT}/stage_config.json"
    portal_ontology = agent["files"][f"{DRAFT}/ontologies/PmsOntology/ontology.json"]
    agent["files"][stage_key] = json.dumps({**json.loads(agent["files"][stage_key]), "aiInstructions": "edited"})
    ctx.write_text(_context_text(), encoding="utf-8")
    code, out, _ = _run(svc, verify_ontology_context=str(ctx))
    assert code == sf.EXIT_OK and _step(out, "data-agent")["action"] == "updated" and agent["updates"] == 1
    assert json.loads(agent["files"][stage_key])["aiInstructions"] == _instructions()
    assert agent["files"][f"{DRAFT}/ontologies/PmsOntology/ontology.json"] == portal_ontology
    assert {k: v for k, v in agent["files"].items() if k.startswith(f"{PUBLISHED}/")} == published
    assert f"{sf.AGENT_CONFIG}/publish_info.json" in agent["files"]


def test_workspace_created_on_the_configured_capacity():
    svc = FakeFabricService()
    code, out, _ = _run(svc)
    assert code == sf.EXIT_GATE
    assert _step(out, "workspace") == {"step": "workspace", "action": "created", "workspaceId": WS, "capacityId": CAP}
    assert [c[1] for c in svc.called("GET", "/workspaces")] == ["/workspaces", "/workspaces?continuationToken=page2"]
    (create,) = svc.called("POST", "/workspaces")
    assert create[2]["displayName"] == "ws-pms-pilot" and create[2]["capacityId"] == CAP


@pytest.mark.parametrize("progress, expected", [
    (["InProgress", "Completed"], ("found, capacity assigned", None)),
    ([], ("workspace", {"capacityId": OTHER_CAP, "capacityAssignmentProgress": "InProgress"})),
    (["Failed"], ("error", "capacity assignment of workspace")),
])
def test_workspace_capacity_assignment(progress, expected):
    svc = FakeFabricService()
    svc.add_workspace(WS, "ws-pms-pilot", OTHER_CAP)
    svc.assign_progress = list(progress)
    code, out, _ = _run(svc)
    assert [c[2] for c in svc.called("POST", "/assignToCapacity")] == [{"capacityId": CAP}]
    if expected[0] == "error":
        assert (code, out["failedStep"]) == (sf.EXIT_ERROR, "workspace") and expected[1] in out["error"]
        assert "Failed" in out["error"]
    elif expected[0] == "workspace":
        assert (code, out["gate"]["step"], out["gate"]["details"]) == (sf.EXIT_GATE, "workspace", expected[1])
        assert svc.sleeps == [1, 1]
    else:
        assert _step(out, "workspace")["action"] == expected[0] and _step(out, "workspace")["capacityId"] == CAP


def test_unknown_workspace_id_is_an_error():
    unknown = _guid("workspace-unknown")
    code, out, _ = _run(_svc(), _cfg(workspaceId=unknown))
    assert (code, out["failedStep"], out["error"]) == (sf.EXIT_ERROR, "workspace", f"workspace {unknown} not found")


def test_fabric_errors_are_reported_as_they_are():
    """B2: a failing ontology create is reported with HTTP status and service body; no guessed cause."""
    svc = _svc()
    svc.create_error["Ontology"] = (403, {"errorCode": "InsufficientPrivileges", "message": "Caller lacks access"})
    code, out, _ = _run(svc, grant_sql_mi_workspace_role=True)
    assert (code, out["status"], out["failedStep"], out["httpStatus"]) == (sf.EXIT_ERROR, "error", "ontology", 403)
    assert "InsufficientPrivileges" in out["error"] and "tenant" not in out["error"].lower()
    assert out["operationState"] is None and out["next"] is None and "FABRIC_ONTOLOGY_ID" not in out["env"]


def test_mirror_settings_change_only_while_stopped():
    svc = _svc()
    assert _run(svc, grant_sql_mi_workspace_role=True)[0] == sf.EXIT_GATE and svc.mirror_status == "Running"
    mirror_id = svc.item("MirroredDatabase", "mdb_pms_sql")["id"]
    cfg = _cfg()
    cfg["mirroring"]["database"] = "pmsdb_copy"
    code, out, _ = _run(svc, cfg)
    assert (code, out["failedStep"]) == (sf.EXIT_ERROR, "mirroring-item")
    assert "['database']" in out["error"] and "Stop mirroring in the Fabric portal" in out["error"]
    assert not svc.called("POST", f"/items/{mirror_id}/updateDefinition")
    # the table list may change while mirroring runs
    code, out, _ = _run(svc, _cfg(sourceTables=SAMPLE["sourceTables"][:-1]))
    assert code == sf.EXIT_GATE and len(svc.called("POST", f"/items/{mirror_id}/updateDefinition")) == 1
    assert _step(out, "mirroring-item")["action"] == "updated (mountedTables)"
    assert _step(out, "mirroring-item")["tables"] == len(SAMPLE["sourceTables"]) - 1


@pytest.mark.parametrize("role, expected", [("Viewer", "pending-role"), ("Member", "verified")])
def test_existing_workspace_role_of_the_sql_identity(role, expected):
    """B3: an existing role is matched case-insensitively and never replaced; only write roles count."""
    svc = _svc()
    svc.roles = [{"id": "ra-1", "principal": {"id": SQL_MI.upper(), "type": "ServicePrincipal"}, "role": role}]
    code, out, _ = _run(svc, grant_sql_mi_workspace_role=True)
    assert not svc.called("POST", "/roleAssignments")
    if expected == "verified":
        assert _step(out, "sql-mi-permission")["basis"] == "workspace role Member" and svc.starts == 1
        return
    assert (code, out["gate"]["step"]) == (sf.EXIT_GATE, "sql-mi-permission") and svc.starts == 0
    assert out["gate"]["details"]["reason"] == "existing workspace role Viewer without write access"
    assert out["gate"]["action"].endswith("Its existing workspace role is not changed by this script.")
    code, out, _ = _run(svc, sql_mi_item_permission_confirmed=True)
    assert _step(out, "sql-mi-permission") == {"step": "sql-mi-permission", "action": "verified", "basis": (
        "item permission Read and Write confirmed by the operator (--sql-mi-item-permission-confirmed)")}
    assert svc.starts == 1


def test_start_mirroring_is_sent_once():
    svc = _svc()
    svc.stuck_starting = True
    code, out, _ = _run(svc, sql_mi_item_permission_confirmed=True, wait_seconds=2)
    assert (code, out["gate"]["step"]) == (sf.EXIT_GATE, "start-mirroring")
    assert out["gate"]["details"] == {"status": "Starting", "startRequested": True}
    assert svc.sleeps == [1] and svc.starts == 1
    svc.stuck_starting = False
    code, out, _ = _run(svc, sql_mi_item_permission_confirmed=True)
    assert _step(out, "start-mirroring") == {"step": "start-mirroring", "action": "running", "status": "Running"}
    assert svc.starts == 1


def test_table_status_failed_pending_and_missing():
    tables = SAMPLE["sourceTables"]
    svc = _svc()
    svc.table_override = {tables[11]: {"status": "Failed"}}
    code, out, _ = _run(svc, grant_sql_mi_workspace_role=True)
    assert (code, out["failedStep"]) == (sf.EXIT_ERROR, "table-status")
    assert out["error"] == "mirroring Failed for tables: " + json.dumps(
        [{"table": tables[11], "sourceObjectType": "Table", "status": "Failed"}])
    svc.table_override = {tables[0]: {"status": "Snapshotting"}, tables[12]: None}
    code, out, _ = _run(svc)
    assert (code, out["gate"]["step"]) == (sf.EXIT_GATE, "table-status")
    assert out["gate"]["details"] == {"pending": [{"table": tables[0], "status": "Snapshotting"}],
                                      "missing": [tables[12]], "replicating": [t for t in tables[1:] if t != tables[12]]}


def test_views_skipped_incomplete_or_failing():
    svc = _svc()
    code, out, deployed = _run(svc, grant_sql_mi_workspace_role=True, skip_views=True)
    assert code == sf.EXIT_GATE and deployed == [] and _step(out, "views") == {"step": "views", "action": "skipped"}

    first = sf.defined_views(sf.ANALYTICS_SQL.read_text(encoding="utf-8"))[0]
    code, out, _ = _run(svc, deploy=lambda s, d, f: sf.defined_views(f.read_text(encoding="utf-8"))[1:])
    assert (code, out["failedStep"], out["error"]) == (sf.EXIT_ERROR, "views",
                                                       f"pms_analytics.sql: views not created: [{first!r}]")

    def unreachable(server, database, sql_file):
        raise RuntimeError("Login timeout expired")

    code, out, _ = _run(svc, deploy=unreachable)
    assert (code, out["failedStep"], out["error"]) == (sf.EXIT_ERROR, "views", "RuntimeError: Login timeout expired")


# --------------------------------------------------------------------------------------------- Fabric REST client

def _client(*responses: R, lifetime: int = 3600, lro_timeout: int = 1800):
    session, sleeps, cred = Scripted(*responses), [], FakeCredential(lifetime)
    fab = sf.Fabric(session=session, credential=cred, sleep=sleeps.append, lro_timeout=lro_timeout)
    return fab, session, sleeps, cred


def test_throttling_follows_retry_after_within_the_retry_budget():
    fab, session, sleeps, _ = _client(R(429, headers={"Retry-After": "7"}), R(429, headers={"Retry-After": "soon"}),
                                      R(200, {"ok": 1}))
    assert fab.call("GET", "/workspaces") == {"ok": 1} and sleeps == [7, 10] and len(session.calls) == 3
    fab, _, sleeps, _ = _client(*[R(429, headers={"Retry-After": "0.2"})] * sf.THROTTLE_RETRIES)
    with pytest.raises(sf.FabricApiError) as err:
        fab.call("GET", "/workspaces")
    assert (err.value.status, sleeps) == (429, [1] * sf.THROTTLE_RETRIES)


def test_long_running_operations():
    op = f"{API}/operations/op1"
    fab, session, sleeps, _ = _client(R(202, headers={"x-ms-operation-id": "op1", "Retry-After": "2"}),
                                      R(200, {"status": "Running"}, {"Retry-After": "3"}),
                                      R(200, {"status": "Succeeded"}), R(200, {"id": "item"}))
    assert fab.call("POST", "/workspaces/w/items", {"displayName": "x"}) == {"id": "item"} and sleeps == [2, 3]
    assert [c[1] for c in session.calls[1:]] == [op, op, f"{op}/result"]

    loc = f"{API}/operations/op2"
    error = {"errorCode": "InvalidDefinition", "message": "bad part"}
    fab, session, sleeps, _ = _client(R(202, headers={"Location": loc}), R(200, {"status": "Failed", "error": error}))
    with pytest.raises(sf.FabricApiError) as err:
        fab.call("POST", "/workspaces/w/items/i/updateDefinition", {})
    assert (err.value.state, json.loads(err.value.body), sleeps, session.calls[1][1]) == ("Failed", error, [5], loc)

    fab, _, sleeps, _ = _client(R(202, headers={"x-ms-operation-id": "op3", "Retry-After": "1"}),
                                *[R(200, {"status": "Running"})] * 3, lro_timeout=3)
    with pytest.raises(sf.FabricApiError) as err:
        fab.call("POST", "/x")
    assert (err.value.status, err.value.state, sleeps) == (202, "Timeout", [1, 1, 1])

    fab, _, _, _ = _client(R(202, headers={"x-ms-operation-id": "op4"}), R(500, raw="boom"))
    with pytest.raises(sf.FabricApiError, match=r"^GET \S+/operations/op4 -> HTTP 500: boom$"):
        fab.call("POST", "/x")
    fab, _, _, _ = _client(R(202, headers={"x-ms-operation-id": "op5"}), R(200, {"status": "Succeeded"}), R(404, raw=""))
    assert fab.call("POST", "/x") is None  # no result document: the caller verifies by readback
    fab, session, sleeps, _ = _client(R(202))
    assert fab.call("POST", "/x") is None and sleeps == [] and len(session.calls) == 1


def test_status_handling_and_token_refresh():
    fab, _, _, cred = _client(R(404, raw="gone"), R(404, raw="gone"), R(200, raw="<html>"), R(204, raw=""), lifetime=100)
    assert fab.call("GET", "/a", ok_404=True) is None
    with pytest.raises(sf.FabricApiError) as err:
        fab.call("GET", "/a")
    assert str(err.value) == f"GET {API}/a -> HTTP 404: gone"
    with pytest.raises(sf.FabricApiError, match="invalid JSON: <html>"):
        fab.call("GET", "/a")
    assert fab.call("DELETE", "/a") is None
    assert cred.calls == 4  # lifetime below the 300 s refresh margin: a fresh token per request
    fab, _, _, cred = _client(R(200, {}), R(200, {}))
    assert fab.call("GET", "/a") == {} and fab.call("GET", "/b") == {} and cred.calls == 1


def test_pagination_quotes_the_token_and_stops_on_repeats():
    fab, session, _, _ = _client(R(200, {"value": [1], "continuationToken": "a/b c"}),
                                 R(200, {"value": [2], "continuationUri": f"{API}/items?page=3"}), R(200, {"value": [3]}))
    assert fab.list_paged("/workspaces/w/items?type=Ontology") == [1, 2, 3]
    assert [c[1] for c in session.calls] == [f"{API}/workspaces/w/items?type=Ontology",
                                             f"{API}/workspaces/w/items?type=Ontology&continuationToken=a%2Fb%20c",
                                             f"{API}/items?page=3"]
    fab, _, _, _ = _client(R(200, {"value": [1], "continuationToken": "t"}), R(200, {"value": [2], "continuationToken": "t"}))
    with pytest.raises(sf.SetupError, match="pagination repeats"):
        fab.list_paged("/workspaces")


# --------------------------------------------------------------------------------------------------- pure helpers

def test_ontology_layout_problems():
    assert sf.ontology_layout_problems(ONTO_FILES) == []
    legacy = {(p if p == ".platform" else f"definition/{p}"): t for p, t in ONTO_FILES.items()}
    prefixed = sorted(p for p in legacy if p != ".platform")
    assert sf.ontology_layout_problems(legacy) == [
        f"parts must be item-relative (no 'definition/' prefix): {', '.join(prefixed[:3])} and {len(prefixed) - 3} more",
        "database.tmdl: required part missing"]
    bad = {**ONTO_FILES, "README.md": "", "entities/Case.json": "{}", "tables/sub/x.tmdl": "", "views/v.tmdl": "",
           "database.tmdl": ONTO_FILES["database.tmdl"].replace("1000000", "1600")}
    del bad[".platform"]
    folders = sorted(sf.ONTOLOGY_FOLDERS)
    assert sf.ontology_layout_problems(bad) == (
        ["README.md: not an ontology definition part"]
        + [f"{p}: allowed folders are {folders} with *.tmdl files" for p in ("entities/Case.json", "tables/sub/x.tmdl",
                                                                              "views/v.tmdl")]
        + [".platform: required part missing", "database.tmdl: compatibilityLevel must be 1000000"])


@pytest.mark.parametrize("text, missing", [
    ("CASE-BASED-ON-SIGNAL", ["fact_case"]),
    ("fact_case_signal CaseBasedOnSignal", ["Case", "fact_case"]),  # no match inside a longer identifier
    ("pms_ontology.fact_case, Case", ["Case Based On Signal"]),
])
def test_ontology_context_matches_whole_names(text, missing):
    assert sf.check_ontology_context(text, ["Case", "Case Based On Signal", "fact_case"]) == missing


def _role(principal: str, role: str) -> dict:
    return {"principal": {"id": principal, "type": "ServicePrincipal"}, "role": role}


@pytest.mark.parametrize("assignments, confirmed, grant, running, expected", [
    ([_role(SQL_MI.upper(), "Contributor"), _role(SQL_MI, "Viewer")], False, False, False,
     ("ok", "workspace role Contributor, Viewer")),
    ([_role(OPERATOR, "Admin")], True, False, False,
     ("ok", "item permission Read and Write confirmed by the operator (--sql-mi-item-permission-confirmed)")),
    ([], False, False, True,
     ("ok", "mirroring already Running; startMirroring is not sent, replication is verified by table-status")),
    ([_role(SQL_MI, "Viewer")], False, True, False, ("pending-role", "existing workspace role Viewer without write access")),
    ([_role(OPERATOR, "Admin")], False, True, False, ("grant", "no workspace role yet")),
    ([_role(OPERATOR, "Admin")], False, False, False, ("pending", "no workspace role and no confirmed item permission")),
])
def test_sql_mi_decision(assignments, confirmed, grant, running, expected):
    assert sf.sql_mi_decision(assignments, SQL_MI, confirmed, grant, running) == expected


@pytest.mark.parametrize("principal", ["", "<sql-server-principal-id>", "sql-server"])
def test_sql_mi_decision_needs_the_identity_object_id(principal):
    with pytest.raises(sf.SetupError, match="AZURE_SQL_SERVER_PRINCIPAL_ID"):
        sf.sql_mi_decision([], principal, True, True)


@pytest.mark.parametrize("status, started, expected", [
    ("Running", False, "done"), ("Initialized", False, "start"), ("Stopped", False, "start"), ("Stopped", True, "wait"),
    ("Initializing", False, "wait"), ("Starting", True, "wait"), ("Stopping", False, "wait")])
def test_mirroring_action(status, started, expected):
    assert sf.mirroring_action(status, started) == expected


@pytest.mark.parametrize("status, message", [("Paused", "resume the replication"),
                                             (None, "unexpected mirroring status None")])
def test_mirroring_action_never_resumes_or_guesses(status, message):
    with pytest.raises(sf.SetupError, match=message):
        sf.mirroring_action(status, False)


def test_table_status_parses_service_timestamps():
    def item(table: str, ts: str, schema: str = "pms") -> dict:
        return {"sourceSchemaName": schema, "sourceTableName": table, "status": "Replicating",
                "metrics": {"lastSyncDateTime": ts}}

    res = sf.evaluate_table_status(["case", "signal", "lot"], [item("CASE", "2026-11-20T09:58:00Z", "PMS"),
                                                               item("signal", "2026-11-20T10:59:00.1234567+01:00"),
                                                               item("lot", "yesterday")], "pms", NOW)
    assert res["replicating"] == ["case", "signal", "lot"] and res["maxLastSyncAgeSeconds"] == 120
    assert res["lastSync"] == {"case": "2026-11-20T09:58:00+00:00", "signal": "2026-11-20T10:59:00.123456+01:00"}
    assert sf.evaluate_table_status(["case"], [], "pms", NOW)["maxLastSyncAgeSeconds"] is None


SOURCE_SCHEMA_URL = ("https://developer.microsoft.com/json-schemas/fabric/item/dataAgent/definition/dataSource/1.0.0/"
                     "schema.json")


def _nodes(elements: list[dict]):
    for el in elements:
        yield el
        yield from _nodes(el.get("children") or [])


def _set_selected(elements: list[dict], schema: str, name: str, on: bool) -> None:
    """(De)select the table or view schema.name in an element tree of the UI layout (Schemas -> schema -> ...)."""
    (container,) = [s for s in elements[0]["children"] if s["display_name"] == schema]
    (leaf,) = [n for n in _nodes(container["children"]) if n["type"] in MIRROR_TYPES and n["display_name"] == name]
    leaf["is_selected"] = on


def _orphan(selected: bool = False) -> dict:
    """The top-level node setup_fabric wrote before 23.11.2026; the UI shows it as orphan next to "Schemas"."""
    return {"id": _guid("orphan/pms_ontology"), "is_selected": True, "display_name": "pms_ontology",
            "type": "mirrored_database.schema", "description": None,
            "children": [{"id": _guid(f"orphan/{v}"), "is_selected": selected, "display_name": v.split(".")[1],
                          "type": "mirrored_database.table", "description": None, "children": []}
                         for v in sf.ontology_view_names(ONTO_FILES)]}


def test_publication_problems_name_the_portal_action():
    svc = _svc()
    _run(svc, grant_sql_mi_workspace_role=True)
    _portal_publish(svc)
    base = svc.item("DataAgent", "pms-data-agent")["files"]
    ids = {t: svc.item(t, n)["id"] for t, n in (("SemanticModel", "PmsAnalytics"), ("MirroredDatabase", "mdb_pms_sql"),
                                                 ("Ontology", "PmsOntology"))}

    def problems(path: str | None = None, edit=None) -> list[str]:
        files = copy.deepcopy(base)
        if path and edit is None:
            del files[path]
        elif path:
            doc = json.loads(files[path])
            edit(doc)
            files[path] = json.dumps(doc)
        return sf.agent_publication_problems(files, ids["Ontology"], "PmsOntology", _instructions(),
                                             _sources(ids["SemanticModel"], ids["MirroredDatabase"]), MODEL_TABLES)

    assert problems() == []
    assert problems(f"{PUBLISHED}/{MODEL_SOURCE}/datasource.json", lambda d: d["elements"].pop(0)) == [
        f"published source {MODEL_SOURCE}: tables not selected {[MODEL_TABLES[0]]}; select every table of "
        "PmsAnalytics in the explorer, then publish"]
    mirror_path = f"{PUBLISHED}/{MIRROR_SOURCE}/datasource.json"
    assert problems(mirror_path, lambda d: _set_selected(d["elements"], "pms", "case", True)) == [
        f"published source {MIRROR_SOURCE}: selects ['pms.case'] additional and lacks no tables; publish the current draft"]
    assert problems(mirror_path, lambda d: d["elements"].append(_orphan())) == [
        f"published source {MIRROR_SOURCE}: orphaned top-level schema nodes ['pms_ontology'] of an earlier run; "
        "publish the current draft"]
    assert problems(f"{PUBLISHED}/stage_config.json", lambda d: d.update(aiInstructions="old")) == [
        "published aiInstructions differ from data-agent/instructions.md (publish the current draft)"]
    first = FEWSHOTS["fewShots"][0]["id"]
    assert problems(f"{PUBLISHED}/{MIRROR_SOURCE}/fewshots.json", lambda d: d["fewShots"].pop(0)) == [
        f"published source {MIRROR_SOURCE}: few-shots missing ['{first}']; publish the current draft"]
    # the portal stores the ontology source as ontologies/<name>/ontology.json: found by artifactId, else display name
    onto_path = f"{PUBLISHED}/ontologies/PmsOntology/ontology.json"
    assert json.loads(base[onto_path]) == json.loads(_portal_ontology(ids["Ontology"]))
    assert problems(onto_path, lambda d: d.update(artifactId=_guid("x"))) == []
    assert problems(onto_path) == [f"published: ontology PmsOntology ({ids['Ontology']}) is not a source"]
    probe = copy.deepcopy(base)
    del probe[onto_path]
    probe[f"{PUBLISHED}/ontologies/PmsOntoProbe_UI/ontology.json"] = _portal_ontology(_guid("probe"), "PmsOntoProbe_UI")
    assert sf.agent_publication_problems(probe, ids["Ontology"], "PmsOntology", _instructions(),
                                         _sources(ids["SemanticModel"], ids["MirroredDatabase"]), MODEL_TABLES) == [
        f"published: ontology PmsOntology ({ids['Ontology']}) is not a source; the agent takes one ontology and "
        "has ['PmsOntoProbe_UI'], remove it first"]
    # a datasource folder <type>-<name> (earlier layout) still counts
    legacy = _publish(svc.item("DataAgent", "pms-data-agent")["files"], _guid("x"), folder="ontology-PmsOntology",
                      datasource={"artifactId": _guid("x"), "displayName": "other"})
    legacy = {k: v for k, v in legacy.items() if "/ontologies/" not in k}
    assert sf.agent_publication_problems(legacy, ids["Ontology"], "PmsOntology", _instructions(),
                                         _sources(ids["SemanticModel"], ids["MirroredDatabase"]), MODEL_TABLES) == []


def test_live_published_ontology_source_is_recognised_as_is():
    raw = PORTAL_ONTOLOGY.read_text(encoding="utf-8")
    files = {f"{PUBLISHED}/ontologies/PmsOntology/ontology.json": raw}
    sources = sf._context_sources(files, "published")
    assert list(sources) == ["ontologies/PmsOntology"]
    assert len([e for e in sources["ontologies/PmsOntology"]["elements"] if e["type"] == "ontology.entity"]) == 11
    assert sf._ontology_source(sources, LIVE_ONTOLOGY_ID, "PmsOntology") == "ontologies/PmsOntology"
    assert sf._ontology_source(sources, _guid("recreated"), "PmsOntology") == "ontologies/PmsOntology"
    assert sf._ontology_source(sources, _guid("recreated"), "Other") is None


def test_merge_keeps_the_portal_ontology_source_byte_identical():
    svc = _svc()
    _run(svc, grant_sql_mi_workspace_role=True)
    _portal_publish(svc)
    files = svc.item("DataAgent", "pms-data-agent")["files"]
    ids = svc.item("SemanticModel", "PmsAnalytics")["id"], svc.item("MirroredDatabase", "mdb_pms_sql")["id"]
    raw = _portal_ontology(svc.item("Ontology", "PmsOntology")["id"]).replace("\n", "\r\n") + "\r\n"
    keys = [f"{stage}/ontologies/PmsOntology/ontology.json" for stage in (DRAFT, PUBLISHED)]
    for key in keys:
        files[key] = raw
    stage = json.loads(files[f"{DRAFT}/stage_config.json"])
    merged = sf.merge_agent_parts(files, json.loads(files[f"{sf.AGENT_CONFIG}/data_agent.json"]),
                                  {**stage, "aiInstructions": "changed"}, _sources(*ids))
    assert [merged[k] for k in keys] == [raw, raw]
    assert set(sf._stage_ontologies(merged, "draft")) == {"ontologies/PmsOntology"}


def test_view_elements_are_the_ui_tree_with_exactly_the_bound_views():
    """data-agent/elements.ontology-views.json is the tree the data agent UI writes (getDefinition, 23.11.2026): one
    container "Schemas", the bound views selected as mirrored_database.view with their columns. When a bound view
    changes, this test fails until the tree is exported from the UI again."""
    elements, views = json.loads(VIEW_ELEMENTS_TEXT), sf.ontology_view_names(ONTO_FILES)
    assert sf.ontology_view_elements(VIEW_ELEMENTS_TEXT, views) == elements
    assert [(e["type"], e["display_name"]) for e in elements] == [("schema_grouping", "Schemas")]
    ids = [n["id"] for n in _nodes(elements)]
    assert len(ids) == len(set(ids)) and all(sf.UUID_RE.match(i) for i in ids)
    assert sf.selected_tables(elements, ("mirrored_database.view",)) == set(views) and len(views) == 13
    assert sf.selected_tables(elements, ("mirrored_database.table",)) == set()
    (bound,) = [s for s in elements[0]["children"] if s["display_name"] == "pms_ontology"]
    assert {n["display_name"]: {c["display_name"] for c in n["children"]} for n in _nodes([bound])
            if n["type"] == "mirrored_database.view"} == _view_columns()

    lacking = copy.deepcopy(elements)
    _set_selected(lacking, "pms_ontology", views[0].split(".")[1], False)
    with pytest.raises(sf.SetupError, match=re.escape(f"lacks {[views[0]]} views")):
        sf.ontology_view_elements(json.dumps(lacking), views)
    with pytest.raises(sf.SetupError, match="one schema_grouping"):
        sf.ontology_view_elements(json.dumps(elements + [_orphan()]), views)


def test_rerun_keeps_the_view_selection_made_in_the_ui():
    """Live state of 23.11.2026: after the first run the views were selected in the UI (Schemas -> pms_ontology ->
    Views) and published. The UI wrote its own tree with schema URLs and kept the orphaned node of the earlier layout.
    A rerun keeps that selection and drops only the orphan; gate 11 asks for one more publish."""
    svc = _svc()
    _run(svc, grant_sql_mi_workspace_role=True)
    agent, key = svc.item("DataAgent", "pms-data-agent"), f"{DRAFT}/{MIRROR_SOURCE}/datasource.json"
    stage_key, shots_key = f"{DRAFT}/stage_config.json", f"{DRAFT}/{MIRROR_SOURCE}/fewshots.json"
    ui = json.loads(agent["files"][key])
    tree = ui["elements"]
    for node in _nodes(tree):
        node["id"] = _guid(f"ui/{node['id']}")
    next(n for n in _nodes(tree) if n["type"] == "mirrored_database.view" and n["is_selected"])["description"] = "UI"
    agent["files"][key] = json.dumps({**ui, "$schema": SOURCE_SCHEMA_URL, "elements": tree + [_orphan()]})
    for path, kind in ((stage_key, "stageConfiguration"), (shots_key, "fewShots")):
        agent["files"][path] = json.dumps({**json.loads(agent["files"][path]),
                                           "$schema": SOURCE_SCHEMA_URL.replace("dataSource", kind)})
    ids = svc.item("SemanticModel", "PmsAnalytics")["id"], svc.item("MirroredDatabase", "mdb_pms_sql")["id"]
    assert sf.draft_problems(agent["files"], _sources(*ids), _instructions()) == [
        f"draft source {MIRROR_SOURCE}: orphaned top-level schema nodes ['pms_ontology']"]
    _portal_publish(svc)
    published, updates = {k: v for k, v in agent["files"].items() if k.startswith(f"{PUBLISHED}/")}, agent["updates"]

    code, out, _ = _run(svc)
    assert _step(out, "data-agent")["action"] == "updated" and agent["updates"] == updates + 1
    assert json.loads(agent["files"][key]) == {**ui, "$schema": SOURCE_SCHEMA_URL, "elements": tree}
    assert [json.loads(agent["files"][p])["$schema"] for p in (stage_key, shots_key)] == [
        SOURCE_SCHEMA_URL.replace("dataSource", kind) for kind in ("stageConfiguration", "fewShots")]
    assert {k: v for k, v in agent["files"].items() if k.startswith(f"{PUBLISHED}/")} == published
    assert (code, out["gate"]["step"]) == (sf.EXIT_GATE, "ontology-context")
    assert out["gate"]["details"]["problems"] == [
        f"published source {MIRROR_SOURCE}: orphaned top-level schema nodes ['pms_ontology'] of an earlier run; "
        "publish the current draft"]
    code, out, _ = _run(svc)
    assert _step(out, "data-agent")["action"] == "unchanged" and agent["updates"] == updates + 1
    _portal_publish(svc)
    code, out, _ = _run(svc)
    assert (code, out["gate"]["details"]) == (sf.EXIT_GATE, {"expectedNames": sf.context_names(ONTO_FILES)})

    # a selection without one bound view, or the earlier layout alone, is replaced by the repository's tree
    lacking = copy.deepcopy(tree)
    _set_selected(lacking, "pms_ontology", "dim_actor", False)
    for elements in (lacking, [_orphan(selected=True)]):
        agent["files"][key] = json.dumps({**ui, "elements": elements})
        code, out, _ = _run(svc)
        assert _step(out, "data-agent")["action"] == "updated"
        assert json.loads(agent["files"][key])["elements"] == json.loads(VIEW_ELEMENTS_TEXT)


# ------------------------------------------------------------------- step 9: source annotations of the ontology

LATER = datetime(2026, 11, 24, 15, 30, tzinfo=timezone.utc)
ONT_STRIP = re.compile(r"\r?\n\r?\n\t\tannotation ONT_[^\r\n]*")


def _service_readback(text: str) -> str:
    """How getDefinition returns a part written by updateDefinition: CRLF, annotations reversed, sourceLineageTag
    before sourceColumn, the TOM default directLakeBehavior omitted, a trailing blank line."""
    lines = text.replace("\tdirectLakeBehavior: automatic\n", "").split("\n")
    for i in range(len(lines) - 1):
        if lines[i].strip().startswith("sourceColumn:") and lines[i + 1].strip().startswith("sourceLineageTag:"):
            lines[i], lines[i + 1] = lines[i + 1], lines[i]
    text = "\n".join(lines)
    anns = re.findall(r"\n\n\t\tannotation ONT_[^\n]*", text)
    text = ONT_STRIP.sub("", text, count=len(anns)).rstrip("\n") + "".join(reversed(anns)) + "\n\n"
    return text.replace("\n", "\r\n")


def test_source_annotations_follow_the_partition_source_like_the_portal():
    ann = _ont()
    files = sf.ontology_source_annotations(ONTO_FILES, ann)
    assert files == sf.ontology_source_annotations(files, ann)  # idempotent, ONT_* replaced
    assert {p: t for p, t in files.items() if not sf._is_table_part(p)} == \
        {p: t for p, t in ONTO_FILES.items() if not sf._is_table_part(p)}
    table = files["tables/dim_imdrf_code.tmdl"]
    block = "".join(f"\n\n\t\tannotation {k} = {v}" for k, v in ann.items())
    assert table.endswith("\t\t\texpressionSource: DatabaseQuery" + block + "\n")
    tables = [p for p in files if sf._is_table_part(p)]
    assert len(tables) == 13 and sf.ontology_annotation_problems(files, WS, ann["ONT_ItemId"]) == []
    assert sorted(sf.ontology_annotation_problems(ONTO_FILES, WS, ann["ONT_ItemId"])) == sorted(
        f"{p}: partition {p[len('tables/'):-len('.tmdl')]} lacks {', '.join(sf.ONT_KEYS)}" for p in tables)
    other = sf.ontology_source_annotations(ONTO_FILES, {**ann, "ONT_ItemId": ENDPOINT_ID})
    assert len(sf.ontology_annotation_problems(other, WS, ann["ONT_ItemId"])) == 13  # SQL endpoint is not the item
    # pins of the live definition survive; a part pinned to another item gets the new pin
    live = {p: _service_readback(t) for p, t in files.items()}
    live["tables/fact_case.tmdl"] = _service_readback(other["tables/fact_case.tmdl"])
    pins = sf.ontology_pins(live, ann["ONT_ItemId"].upper())
    assert set(pins) == set(tables) - {"tables/fact_case.tmdl"} and set(pins.values()) == {ann["ONT_PinnedAtUtc"]}
    with pytest.raises(sf.SetupError, match="without value"):
        sf.ontology_source_annotations(ONTO_FILES, {**ann, "ONT_WorkspaceName": ""})
    no_source = {"tables/x.tmdl": "table x\n\tpartition x = entity\n\t\tmode: directLake\n\t\tsource\n\t\t\tentityName: x\n"}
    with pytest.raises(sf.SetupError, match="no expressionSource"):
        sf.ontology_source_annotations(no_source, ann)


def test_definition_compare_tolerates_the_service_notation_only():
    files = sf.ontology_source_annotations(ONTO_FILES, _ont())
    live = {".platform": "{}", **{p: _service_readback(t) for p, t in files.items()}}
    assert "directLakeBehavior" not in live["model.tmdl"] and "\r\n" in live["tables/dim_actor.tmdl"]
    assert sf.same_tmdl_definition(files, live)
    changed = dict(live, **{"tables/dim_actor.tmdl": live["tables/dim_actor.tmdl"].replace("2026-11-20T10", "2026-11-21T10")})
    assert not sf.same_tmdl_definition(files, changed)
    assert not sf.same_tmdl_definition(files, {p: t for p, t in live.items() if p != "entities/Case.tmdl"})
    expr = files["expressions.tmdl"]
    swapped = expr.replace("\t\tlet\n\t\t\tdatabase", "\t\tin\n\t\t\tdatabase", 1).replace("\t\tin\n\t\t\tdatabase\n\t",
                                                                                        "\t\tlet\n\t\t\tdatabase\n\t")
    assert swapped != expr and sorted(swapped.split("\n")) == sorted(expr.split("\n"))
    assert not sf.same_tmdl_definition(files, dict(live, **{"expressions.tmdl": swapped}))
    assert not sf.same_tmdl_definition(files, dict(live, **{"model.tmdl": live["model.tmdl"].replace(
        "model Model", "model Model\r\n\tdirectLakeBehavior: directLakeOnly")}))


def test_ontology_step_pins_once_and_rewrites_only_on_change():
    svc = _svc()
    _run(svc, grant_sql_mi_workspace_role=True)
    onto, mirror_id = svc.item("Ontology", "PmsOntology"), svc.item("MirroredDatabase", "mdb_pms_sql")["id"]
    assert onto["updates"] == 0

    # live state before the patch of 23.11.2026: no annotations -> updated with the pin of this run
    onto["files"] = {p: ONT_STRIP.sub("", t) for p, t in onto["files"].items()}
    code, out, _ = _run(svc, now=LATER)
    step = _step(out, "ontology")
    assert (step["action"], onto["updates"]) == ("updated", 1)
    assert step["sourceAnnotations"] == {"itemId": mirror_id, "pinnedAtUtc": ["2026-11-24T15:30:00.000Z"]}
    assert onto["files"] == {".platform": onto["files"][".platform"],
                             **sf.ontology_source_annotations(ONTO_FILES, _ont(LATER))}

    # the service's notation of the same definition, a later run: unchanged, the pin stays
    onto["files"] = {p: (t if p == ".platform" else _service_readback(t)) for p, t in onto["files"].items()}
    code, out, _ = _run(svc, now=LATER.replace(day=25))
    assert (_step(out, "ontology")["action"], onto["updates"]) == ("unchanged", 1)
    assert _step(out, "ontology")["sourceAnnotations"]["pinnedAtUtc"] == ["2026-11-24T15:30:00.000Z"]

    # a service that drops the annotations fails the readback check instead of passing silently
    original = svc._update_definition

    def dropping(body, query, ws_id, item_id):
        res = original(body, query, ws_id, item_id)
        svc.items[item_id]["files"] = {p: ONT_STRIP.sub("", t) for p, t in svc.items[item_id]["files"].items()}
        return res

    svc.routes = [(p, dropping if h == original else h) for p, h in svc.routes]
    onto["files"]["tables/dim_actor.tmdl"] = ONT_STRIP.sub("", onto["files"]["tables/dim_actor.tmdl"])
    code, out, _ = _run(svc, now=LATER)
    assert (code, out["failedStep"]) == (sf.EXIT_ERROR, "ontology")
    assert "readback lacks the source annotations" in out["error"] and "ONT_ItemId" in out["error"]


# ------------------------------------------------------------------------------------- agent artefacts (static)

SQL_KEYWORDS = {"ON", "WHERE", "GROUP", "ORDER", "LEFT", "RIGHT", "INNER", "JOIN"}


def _model_objects() -> tuple[set[str], dict[str, set[str]]]:
    """Measures and columns per table of the semantic model PmsAnalytics."""
    measures, columns = set(), {}
    for path, text in MODEL_FILES.items():
        if m := re.fullmatch(r"definition/tables/(\w+)\.tmdl", path):
            columns[m.group(1)] = {a or b for a, b in re.findall(r"^\s*column\s+(?:'([^']+)'|(\S+))", text, re.M)}
            measures |= {a or b for a, b in re.findall(r"^\s*measure\s+(?:'([^']+)'|([^\s=]+))\s*=", text, re.M)}
    return measures, columns


def _view_columns() -> dict[str, set[str]]:
    return {p[len("tables/"):-len(".tmdl")]: set(re.findall(r"^\s*column\s+(\w+)", t, re.M))
            for p, t in ONTO_FILES.items() if p.startswith("tables/")}


def test_fewshots_query_only_the_bound_ontology_views():
    assert sf.fewshot_problems(FEWSHOTS) == []
    bound, cols = set(sf.ontology_view_names(ONTO_FILES)), _view_columns()
    for shot in FEWSHOTS["fewShots"]:
        q, label = shot["query"], shot["question"]
        assert not re.search(r"\b(pms|pms_analytics|dbo)\.", q), label
        aliases = {}
        for target, alias in re.findall(r"\b(?:FROM|JOIN)\s+([\w.]+)(?:\s+(?:AS\s+)?(\w+))?", q, re.I):
            assert target in bound, f"{label}: {target}"
            alias = alias if alias and alias.upper() not in SQL_KEYWORDS else target.split(".")[-1]
            aliases[alias] = target.split(".")[-1]
        refs = [(a, c) for a, c in re.findall(r"\b(\w+)\.(\w+)\b", q) if a != "pms_ontology"]
        assert refs and all(c in cols[aliases[a]] for a, c in refs), [f"{a}.{c}" for a, c in refs
                                                                     if c not in cols.get(aliases.get(a), set())]


def test_agent_instructions_and_examples_reference_existing_objects():
    """Every name the instructions and the DAX examples use exists (measures and columns of PmsAnalytics, columns of
    the bound views, ontology rules); every ontology rule is named."""
    measures, columns = _model_objects()
    rules = set(sf.tmdl_names(ONTO_FILES)["rule"])
    allowed = (measures | set(columns) | set().union(*columns.values()) | set().union(*_view_columns().values()) | rules
               | {"query_pms_analytics", "2025-Q3", "pms_analytics.*", "pms_ontology.*"})
    tokens = set(re.findall(r"`([^`]+)`", (AGENT_DIR / "instructions.md").read_text(encoding="utf-8")))
    assert {t for t in tokens if t not in allowed and not t.startswith("{{")} == set()
    assert rules <= tokens
    dax = " ".join(re.findall(r"`(EVALUATE[^`]+)`", (AGENT_DIR / "example-queries.md").read_text(encoding="utf-8")))
    assert [f"{t}[{c}]" for t, c in re.findall(r"(\w+)\[([^\]]+)\]", dax) if c not in columns.get(t, set())] == []
    used = set(re.findall(r"(?<![\w\]])\[([^\]]+)\]", dax))
    assert used and used - measures == set()


def test_measure_names_are_unique_and_never_a_column_name():
    """Fabric rejects the import of the semantic model (Dataset_Import_FailedToImportDataset: "The 'X' measure cannot
    be created because a column with the same name already exists"). Measures are model-wide and names are
    case-insensitive, so a measure may share its name neither with another measure nor with any column."""
    measures, columns = [], set()
    for path, text in MODEL_FILES.items():
        if re.fullmatch(r"definition/tables/\w+\.tmdl", path):
            measures += [(a or b).lower() for a, b in re.findall(r"^\s*measure\s+(?:'([^']+)'|([^\s=]+))\s*=", text, re.M)]
            columns |= {(a or b).lower() for a, b in re.findall(r"^\s*column\s+(?:'([^']+)'|(\S+))", text, re.M)}
    assert measures and columns
    assert sorted({m for m in measures if measures.count(m) > 1}) == []
    assert sorted(set(measures) & columns) == []


# --------------------------------------------------------------------- few-shots executed on the views (SQLite)

def test_fewshots_run_on_the_ontology_views(client, db):
    """Every few-shot runs on the pms_ontology views (SQLite emulation of the SQL analytics endpoint) and answers
    its question for a submitted MIR case; the case literal is replaced by the local case number."""
    from sqlalchemy import text

    from app import database
    from app.models import Case
    from test_fabric_consistency import ONTOLOGY_SQL_FILE, _install_views, _submitted_mir

    case = db.get(Case, uuid.UUID(_submitted_mir(client, "FEWSHOT-MIR", "AVTX-2025-047", 61, "2026-10-05")))
    _install_views(database.get_engine())
    _install_views(database.get_engine(), ONTOLOGY_SQL_FILE)
    rows = {}
    with database.get_engine().connect() as con:
        for shot in FEWSHOTS["fewShots"]:
            q = shot["query"].replace("pms_ontology.", "").replace("PMS-2026-00040", case.case_number)
            rows[shot["id"]] = [dict(r._mapping) for r in con.execute(text(q))]
    lots, _, reports, certificate, _, _ = (rows[s["id"]] for s in FEWSHOTS["fewShots"])
    assert lots and {r["case_number"] for r in lots} == {case.case_number}
    assert [r["lot_number"] for r in lots if r["link_type"] == "PRIMARY"] == ["AVTX-2025-047"]
    assert reports and all(r["report_type"].startswith("MIR") and r["submitted_at"] for r in reports)
    assert {"Gelvaro Pro", "Lorvinta"} <= {r["trade_name"] for r in certificate}
