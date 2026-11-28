"""Fabric setup for the PMS pilot: idempotent, gated, every write verified by a readback.

Data path (mirroring is the only way data gets into Fabric):
    Azure SQL (schema pms, ledger tables) --continuous mirroring--> mirrored database mdb_pms_sql
    -> views pms_analytics.* and pms_ontology.* in its SQL analytics endpoint (fabric/sql-endpoint/*.sql)
    -> semantic model PmsAnalytics (Direct Lake, DAX measures): single calculation basis for figures
    -> ontology PmsOntology (Fabric IQ, TMDL), bound live to the views pms_ontology.*
    -> data agent pms-data-agent with three sources: PmsAnalytics (figures), the mirrored database restricted to
       the views pms_ontology.* (records, with few-shot queries) and PmsOntology as context source

Steps (a step counts as done only after its readback):
     0 config             fabric/config.json complete (no <placeholders>, GUIDs where required)
     1 workspace          find or create; assign the capacity and wait for capacityAssignmentProgress = Completed
     2 mirroring-item     create mirroring.json, or update it only if source, target or table list differ
     3 sql-mi-permission  the system-assigned identity of the Azure SQL server needs Read and Write on the mirrored
                          database before mirroring may start (gate)
     4 start-mirroring    getMirroringStatus; startMirroring at most once per run; wait for Running
     5 table-status       every table in sourceTables must be Replicating (Failed stops the run)
     6 sql-endpoint       SQL analytics endpoint provisioned (connection string and id)
     7 views              pms_analytics.sql, then pms_ontology.sql; every defined view must be created
     8 semantic-model     PmsAnalytics (TMDL); readback of the declared tables
     9 ontology           PmsOntology (TMDL, item-relative parts); readback of tables, entities, relationships, rules
    10 data-agent         draft instructions and the two scripted sources: PmsAnalytics and the mirrored database with
                          exactly the views pms_ontology.* selected (element tree 1:1 in the data agent UI's layout,
                          data-agent/elements.ontology-views.json), data source instructions and few-shot queries;
                          parts added in the portal (ontology source, table selection of PmsAnalytics, a view selection
                          made in the UI that selects the same views, published stage) are kept, orphaned top-level
                          schema nodes of runs before 23.11.2026 are dropped; readback of the draft
    11 ontology-context   the published agent lists PmsOntology and both scripted sources with the expected table and
                          view selection (no orphaned schema nodes), and the ontology context it received names every
                          entity type, relationship type and bound view

Gates (exit code 3) stop the run and name the manual action in "gate"; rerun afterwards, every step is idempotent:
    sql-mi-permission     Fabric portal: mirrored database -> Manage permissions -> add the SQL server identity with
                          Read and Write; rerun with --sql-mi-item-permission-confirmed until mirroring runs (item
                          permissions are not readable with workspace rights). Alternatively let the script give the
                          identity the workspace role Contributor: --grant-sql-mi-workspace-role.
    workspace, start-mirroring, table-status, sql-endpoint   not finished within --wait-seconds.
    ontology-context      Fabric portal, data agent: Sources -> Add sources -> Add an ontology -> PmsOntology; keep the
                          mirrored database source (the ontology's underlying source, mounted by step 10 with data
                          source instructions and example queries); select all PmsAnalytics tables; Publish. Then
                          PmsOntology -> more options -> Download ontology context and rerun with
                          --verify-ontology-context FILE (the agent reloads the ontology context every 10 minutes,
                          Refresh forces it).

Exit codes: 0 complete, 1 error ("failedStep", "error", "httpStatus", "operationState"), 3 gate pending.
The result is one JSON document on stdout; progress is logged to stderr.

Usage:
    pip install -r fabric/scripts/requirements.txt
    az login   (or another DefaultAzureCredential source; the principal needs the workspace role Admin)
    python fabric/scripts/setup_fabric.py --config fabric/config.json [--skip-views] [--wait-seconds 900]
        [--poll-interval 15] [--sql-mi-item-permission-confirmed | --grant-sql-mi-workspace-role]
        [--verify-ontology-context downloaded-ontology-context-file]

Only Fabric REST API v1 and the documented item definitions are used (mirrored database, semantic model TMDL,
ontology TMDL, data agent). If mirroring cannot be set up the backend keeps computing on Azure SQL
(calc_source = sql_fallback); the ledger history stays in Azure SQL as audit evidence.
"""
from __future__ import annotations

import argparse
import base64
import functools
import importlib.util
import json
import logging
import math
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote

API = "https://api.fabric.microsoft.com/v1"
SCOPE = "https://api.fabric.microsoft.com/.default"
ROOT = Path(__file__).resolve().parents[1]
ANALYTICS_SQL = ROOT / "sql-endpoint" / "pms_analytics.sql"
ONTOLOGY_SQL = ROOT / "sql-endpoint" / "pms_ontology.sql"
MIRROR_TEMPLATE = ROOT / "mirroring" / "mirroring.template.json"
DATA_AGENT_DIR = ROOT / "data-agent"

EXIT_OK, EXIT_ERROR, EXIT_GATE = 0, 1, 3
THROTTLE_RETRIES = 8
WRITE_ROLES = {"Admin", "Member", "Contributor"}
UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")
CONFIG_PLACEHOLDER = re.compile(r"<[^<>]+>")
VIEW_RE = re.compile(r"CREATE OR ALTER VIEW\s+([\w.]+)", re.I)  # same pattern as deploy_sql_views.deploy
DECL_RE = re.compile(r"^(entity|entityRelationship|relationship|table|rule)\s+('(?:[^']|'')+'|[^\s=]+)", re.M)

# ontology definition: TMDL only, parts relative to the item root
# (https://learn.microsoft.com/rest/api/fabric/articles/item-management/definitions/ontology-definition)
ONTOLOGY_TOP_PARTS = {".platform", "database.tmdl", "model.tmdl", "relationships.tmdl", "expressions.tmdl",
                      "entityRelationships.tmdl"}
ONTOLOGY_FOLDERS = {"tables", "metrics", "entities", "namespaces", "rules"}
# Source annotations the portal writes on every partition when an ontology is built from a data source. The data
# agent only accepts an ontology as source if every partition carries all six (live probe 23.11.2026). The values
# depend on the run (workspace, mirrored database item, pin time); step 9 injects them, the repository TMDL has none.
ONT_KEYS = ("ONT_WorkspaceId", "ONT_ItemId", "ONT_ItemKind", "ONT_ItemName", "ONT_WorkspaceName", "ONT_PinnedAtUtc")
ONT_ITEM_KIND = "MirroredDatabase"
PIN_FORMAT = "%Y-%m-%dT%H:%M:%S.000Z"
PARTITION_RE = re.compile(r"^(\t*)partition\s+('(?:[^']|'')+'|[^\s=]+)")
ANNOTATION_RE = re.compile(r"^(\t*)annotation\s+([^\s=]+)\s*=\s*(.*?)\s*$")

# data agent definition (https://learn.microsoft.com/rest/api/fabric/articles/item-management/definitions/data-agent-definition);
# an ontology can only be added as context source in the portal
# (https://learn.microsoft.com/fabric/data-science/data-agent-ontology-sources)
AGENT_CONFIG = "Files/Config"
DATA_AGENT_JSON = {"$schema": "2.1.0"}
STAGE_SCHEMA = "1.0.0"
# Element types counted as selected tables. The data agent UI lists the views of a mirrored database as
# mirrored_database.view below schema_grouping -> mirrored_database.schema -> view_grouping (types the Learn enum
# does not list), hence the element tree of that source is the UI's own (data-agent/elements.ontology-views.json).
SELECTABLE = {"mirrored_database": ("mirrored_database.table", "mirrored_database.view"),
              "semantic_model": ("semantic_model.table",)}
VIEW_ELEMENTS_FILE = "elements.ontology-views.json"

ENV_KEYS = ("FABRIC_WORKSPACE_ID", "FABRIC_MIRRORED_DATABASE_ID", "FABRIC_SQL_ENDPOINT", "FABRIC_SQL_ENDPOINT_ID",
            "FABRIC_SQL_DATABASE", "FABRIC_ANALYTICS_MODEL_ID", "FABRIC_ONTOLOGY_ID", "FABRIC_DATA_AGENT_ID")

log = logging.getLogger("setup_fabric")


class FabricApiError(Exception):
    """Fabric REST call failed (HTTP status >= 400, failed or timed-out long-running operation, invalid JSON)."""

    def __init__(self, method: str, url: str, status: int | None, body: Any, state: str | None = None) -> None:
        self.method, self.url, self.status, self.body, self.state = method, url, status, body, state
        super().__init__(f"{method} {url} -> HTTP {status}" + (f" [{state}]" if state else "") + f": {str(body)[:800]}")


class SetupError(Exception):
    """A documented precondition or a readback failed; the message names the cause."""


class GatePending(Exception):
    """A manual action or more time is needed; the run stops with exit code 3 and can be repeated."""

    def __init__(self, step: str, action: str, details: dict | None = None) -> None:
        super().__init__(f"{step}: {action}")
        self.step, self.action, self.details = step, action, details or {}


@dataclass
class Options:
    skip_views: bool = False
    wait_seconds: int = 900
    poll_interval: int = 15
    grant_sql_mi_workspace_role: bool = False
    sql_mi_item_permission_confirmed: bool = False
    verify_ontology_context: str | None = None


class Fabric:
    """Minimal Fabric REST v1 client: token refresh, throttling, long-running operations, pagination."""

    def __init__(self, session: Any = None, credential: Any = None, sleep: Callable[[float], None] = time.sleep,
                 lro_timeout: int = 1800) -> None:
        if session is None:
            import requests
            session = requests.Session()
        if credential is None:
            from azure.identity import DefaultAzureCredential
            credential = DefaultAzureCredential()
        self.s, self._cred, self._token = session, credential, None
        self.sleep, self.lro_timeout = sleep, lro_timeout

    def _headers(self) -> dict[str, str]:
        if self._token is None or self._token.expires_on - time.time() < 300:
            self._token = self._cred.get_token(SCOPE)
        return {"Authorization": f"Bearer {self._token.token}", "Content-Type": "application/json"}

    @staticmethod
    def _retry_after(r: Any, default: int) -> int:
        try:
            return max(1, int(float(r.headers.get("Retry-After", default))))
        except (TypeError, ValueError):
            return default

    def _send(self, method: str, url: str, body: Any = None) -> Any:
        for _ in range(THROTTLE_RETRIES):
            r = self.s.request(method, url, headers=self._headers(), json=body, timeout=120)
            if r.status_code != 429:
                return r
            self.sleep(self._retry_after(r, 10))
        raise FabricApiError(method, url, 429, f"throttled, {THROTTLE_RETRIES} attempts")

    @staticmethod
    def _json(method: str, url: str, r: Any) -> Any:
        if not r.content:
            return None
        try:
            return r.json()
        except ValueError:
            raise FabricApiError(method, url, r.status_code, f"invalid JSON: {r.text[:300]}") from None

    def call(self, method: str, path: str, body: Any = None, ok_404: bool = False) -> Any:
        url = path if path.startswith("http") else f"{API}{path}"
        r = self._send(method, url, body)
        if ok_404 and r.status_code == 404:
            return None
        if r.status_code >= 400:
            raise FabricApiError(method, url, r.status_code, r.text)
        if r.status_code == 202:
            return self._wait(method, url, r)
        return self._json(method, url, r)

    def _wait(self, method: str, url: str, r: Any) -> Any:
        """Follow a long-running operation. Without operation headers the caller verifies by readback."""
        op, loc = r.headers.get("x-ms-operation-id"), r.headers.get("Location")
        if not op and not loc:
            return None
        poll = f"{API}/operations/{op}" if op else loc
        waited, delay = 0, self._retry_after(r, 5)
        while True:
            if waited + delay > self.lro_timeout:
                raise FabricApiError(method, url, 202, f"operation {poll} not finished after {waited}s", state="Timeout")
            self.sleep(delay)
            waited += delay
            p = self._send("GET", poll)
            if p.status_code >= 400:
                raise FabricApiError("GET", poll, p.status_code, p.text)
            doc = self._json("GET", poll, p) or {}
            state = doc.get("status")
            if state == "Succeeded":
                res = self._send("GET", f"{poll}/result")
                return self._json("GET", f"{poll}/result", res) if res.status_code == 200 else None
            if state in ("Failed", "Undefined", "Cancelled"):
                raise FabricApiError(method, url, p.status_code, json.dumps(doc.get("error") or doc), state=state)
            delay = self._retry_after(p, delay)

    def list_paged(self, path: str, key: str = "value", method: str = "GET") -> list[dict]:
        out: list[dict] = []
        url: str | None = path
        seen: set[str] = set()
        while url:
            page = self.call(method, url) or {}
            out += page.get(key) or []
            nxt = page.get("continuationUri")
            if not nxt and page.get("continuationToken"):
                nxt = f"{path}{'&' if '?' in path else '?'}continuationToken={quote(page['continuationToken'], safe='')}"
            if nxt in seen:
                raise SetupError(f"pagination repeats {nxt}")
            if nxt:
                seen.add(nxt)
            url = nxt
        return out

    def list_items(self, ws: str, item_type: str | None = None) -> list[dict]:
        return self.list_paged(f"/workspaces/{ws}/items" + (f"?type={item_type}" if item_type else ""))

    def find_item(self, ws: str, item_type: str, name: str) -> dict | None:
        return next((i for i in self.list_items(ws, item_type) if i.get("displayName") == name), None)

    def get_definition(self, ws: str, item_id: str, fmt: str | None = None) -> dict[str, str]:
        res = self.call("POST", f"/workspaces/{ws}/items/{item_id}/getDefinition" + (f"?format={fmt}" if fmt else ""))
        parts = ((res or {}).get("definition") or {}).get("parts") or []
        if not parts:
            raise SetupError(f"getDefinition of item {item_id} returned no parts")
        return decode_parts(parts)

    def create_item(self, ws: str, item_type: str, name: str, parts: list[dict] | None, fmt: str | None = None,
                    description: str = "") -> dict:
        body: dict[str, Any] = {"displayName": name, "type": item_type, "description": description}
        if parts is not None:
            body["definition"] = {"parts": parts, **({"format": fmt} if fmt else {})}
        created = self.call("POST", f"/workspaces/{ws}/items", body)
        item = created if isinstance(created, dict) and created.get("id") else self.find_item(ws, item_type, name)
        if not item:
            raise SetupError(f"{item_type} '{name}' not found after create")
        return item

    def update_definition(self, ws: str, item_id: str, parts: list[dict], fmt: str | None = None) -> None:
        # .platform is only accepted together with ?updateMetadata=true; the item metadata stays as created
        definition = {"parts": [p for p in parts if p["path"] != ".platform"], **({"format": fmt} if fmt else {})}
        self.call("POST", f"/workspaces/{ws}/items/{item_id}/updateDefinition", {"definition": definition})

    def upsert_item(self, ws: str, item_type: str, name: str, parts: list[dict], fmt: str | None = None,
                    description: str = "") -> tuple[dict, str]:
        item = self.find_item(ws, item_type, name)
        if item is None:
            return self.create_item(ws, item_type, name, parts, fmt, description), "created"
        self.update_definition(ws, item["id"], parts, fmt)
        return item, "updated"


# --------------------------------------------------------------------------------------------------- pure helpers

def b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def part(path: str, text: str) -> dict:
    return {"path": path, "payload": b64(text), "payloadType": "InlineBase64"}


def parts_of(files: dict[str, str]) -> list[dict]:
    return [part(p, t) for p, t in sorted(files.items())]


def decode_parts(parts: list[dict]) -> dict[str, str]:
    out = {}
    for p in parts:
        if p.get("payloadType") != "InlineBase64":
            raise SetupError(f"definition part {p.get('path')}: unsupported payloadType {p.get('payloadType')!r}")
        out[p["path"]] = base64.b64decode(p.get("payload") or "").decode("utf-8")
    return out


def jesc(value: str) -> str:
    """Escape a value for insertion into a JSON string literal of a template."""
    return json.dumps(value)[1:-1]


def render(text: str, repl: dict[str, str], origin: str) -> str:
    out = PLACEHOLDER.sub(lambda m: repl.get(m.group(1), m.group(0)), text)
    left = sorted(set(PLACEHOLDER.findall(out)))
    if left:
        raise SetupError(f"{origin}: unresolved placeholders {left}")
    return out


def _loads(text: str | None, origin: str) -> Any:
    if text is None:
        return None
    try:
        return json.loads(text)
    except ValueError as e:
        raise SetupError(f"{origin}: invalid JSON ({e})") from None


def _dump(doc: Any) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False)


def _norm(text: str | None) -> str:
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return "\n".join(line.rstrip() for line in lines).strip()


def folder_files(folder: Path, repl: dict[str, str]) -> dict[str, str]:
    if not folder.is_dir():
        raise SetupError(f"definition folder {folder} not found")
    return {f.relative_to(folder).as_posix(): render(f.read_text(encoding="utf-8"), repl, f.relative_to(ROOT).as_posix())
            for f in sorted(folder.rglob("*")) if f.is_file() and "__pycache__" not in f.parts}


def ontology_layout_problems(files: dict[str, str]) -> list[str]:
    problems = []
    prefixed = sorted(p for p in files if p.startswith("definition/"))
    if prefixed:
        problems.append("parts must be item-relative (no 'definition/' prefix): " + ", ".join(prefixed[:3])
                        + (f" and {len(prefixed) - 3} more" if len(prefixed) > 3 else ""))
    for p in sorted(set(files) - set(prefixed)):
        segs = p.split("/")
        if len(segs) == 1 and p not in ONTOLOGY_TOP_PARTS:
            problems.append(f"{p}: not an ontology definition part")
        elif len(segs) > 1 and (len(segs) != 2 or segs[0] not in ONTOLOGY_FOLDERS or not p.endswith(".tmdl")):
            problems.append(f"{p}: allowed folders are {sorted(ONTOLOGY_FOLDERS)} with *.tmdl files")
    for required in (".platform", "database.tmdl"):
        if required not in files:
            problems.append(f"{required}: required part missing")
    if "database.tmdl" in files and not re.search(r"compatibilityLevel:\s*1000000\b", files["database.tmdl"]):
        problems.append("database.tmdl: compatibilityLevel must be 1000000")
    return problems


def tmdl_names(files: dict[str, str]) -> dict[str, list[str]]:
    """Declared names per kind (entity, entityRelationship, relationship, table, rule) of TMDL parts."""
    out: dict[str, set[str]] = {}
    for path, text in files.items():
        if not path.endswith(".tmdl"):
            continue
        for kind, raw in DECL_RE.findall(text):
            name = raw[1:-1].replace("''", "'") if raw.startswith("'") else raw
            out.setdefault(kind, set()).add(name.removeprefix("default#"))
    return {k: sorted(v) for k, v in out.items()}


def ontology_view_names(files: dict[str, str]) -> list[str]:
    """Views the ontology tables are bound to (partition source schemaName/entityName), e.g. pms_ontology.fact_case."""
    out = set()
    for path, text in files.items():
        if path.startswith("tables/") and path.endswith(".tmdl"):
            entity = re.search(r"^\s*entityName:\s*(\S+)", text, re.M)
            schema = re.search(r"^\s*schemaName:\s*(\S+)", text, re.M)
            if entity and schema:
                out.add(f"{schema.group(1)}.{entity.group(1)}")
    return sorted(out)


def _tmdl_lines(text: str) -> list[str]:
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def _depth(line: str) -> int:
    return len(line) - len(line.lstrip("\t"))


def _is_table_part(path: str) -> bool:
    return path.startswith("tables/") and path.endswith(".tmdl")


def _partitions(lines: list[str]) -> list[tuple[str, int, int, int]]:
    """(name, start, end, depth) per partition: lines[start] declares it, lines[start + 1:end] is its body without
    trailing blank lines."""
    out = []
    for start, line in enumerate(lines):
        m = PARTITION_RE.match(line)
        if not m:
            continue
        depth, end = len(m.group(1)), start + 1
        for i in range(start + 1, len(lines)):
            if lines[i].strip():
                if _depth(lines[i]) <= depth:
                    break
                end = i + 1
        out.append((m.group(2), start, end, depth))
    return out


def partition_annotations(text: str) -> dict[str, dict[str, str]]:
    """Annotations declared directly on each partition of a TMDL table, by partition name (in any order)."""
    lines, out = _tmdl_lines(text), {}
    for name, start, end, depth in _partitions(lines):
        found = (ANNOTATION_RE.match(line) for line in lines[start + 1:end])
        out[name] = {m.group(2): m.group(3) for m in found if m and len(m.group(1)) == depth + 1}
    return out


def ontology_source_annotations(files: dict[str, str], ann: dict[str, str],
                                pins: dict[str, str] | None = None) -> dict[str, str]:
    """The ontology parts with the six ONT_* annotations on every table partition, laid out as the portal writes
    them: one level below the partition, a blank line before each, after the partition's source. ONT_* annotations
    already present are replaced, so a second call returns the same text. pins: ONT_PinnedAtUtc to keep per part."""
    lacking = [k for k in ONT_KEYS if not str(ann.get(k) or "").strip()]
    if lacking:
        raise SetupError(f"ontology source annotations without value: {lacking}")
    out = {}
    for path, text in files.items():
        if not _is_table_part(path):
            out[path] = text
            continue
        lines: list[str] = []
        for line in _tmdl_lines(text):
            m = ANNOTATION_RE.match(line)
            if m and m.group(2).startswith("ONT_"):
                if lines and not lines[-1].strip():
                    lines.pop()
                continue
            lines.append(line)
        found = _partitions(lines)
        if not found:
            raise SetupError(f"ontology {path}: no partition, the table is not bound to a view")
        values = {**ann, "ONT_PinnedAtUtc": (pins or {}).get(path) or ann["ONT_PinnedAtUtc"]}
        for name, start, end, depth in reversed(found):
            if not any(re.match(r"\s*expressionSource:", line) for line in lines[start + 1:end]):
                raise SetupError(f"ontology {path}: partition {name} has no expressionSource")
            lines[end:end] = [x for k in ONT_KEYS for x in ("", "\t" * (depth + 1) + f"annotation {k} = {values[k]}")]
        out[path] = "\n".join(lines)
    return out


def ontology_pins(files: dict[str, str], item_id: str) -> dict[str, str]:
    """ONT_PinnedAtUtc per table part of the live definition whose partitions are all pinned to item_id. Step 9 keeps
    it; a new pin time on every run would rewrite the ontology on every run."""
    out = {}
    for path, text in files.items():
        if _is_table_part(path):
            anns = list(partition_annotations(text).values())
            pins = {a.get("ONT_PinnedAtUtc") for a in anns}
            if anns and len(pins) == 1 and None not in pins and \
                    all(str(a.get("ONT_ItemId", "")).lower() == item_id.lower() for a in anns):
                out[path] = pins.pop()
    return out


def ontology_annotation_problems(files: dict[str, str], ws_id: str, item_id: str) -> list[str]:
    """Table partitions whose source annotations are incomplete or name another workspace or item. The data agent
    cannot add such an ontology as source."""
    problems = []
    for path, text in sorted(files.items()):
        if not _is_table_part(path):
            continue
        anns = partition_annotations(text)
        if not anns:
            problems.append(f"{path}: no partition")
        for name, ann in anns.items():
            lacking = [k for k in ONT_KEYS if not ann.get(k)]
            if lacking:
                problems.append(f"{path}: partition {name} lacks {', '.join(lacking)}")
            elif ann["ONT_ItemId"].lower() != item_id.lower() or ann["ONT_WorkspaceId"].lower() != ws_id.lower():
                problems.append(f"{path}: partition {name} is pinned to item {ann['ONT_ItemId']} in workspace "
                                f"{ann['ONT_WorkspaceId']}, not to the mirrored database {item_id} in {ws_id}")
    return problems


TMDL_DEFAULTS = {"directLakeBehavior: automatic"}  # TOM default values the service omits on readback


def tmdl_canonical(text: str) -> tuple:
    """Order-insensitive form of a TMDL document: blank lines and TMDL_DEFAULTS dropped, the children of every line
    sorted. The service returns properties and annotations in its own order (e.g. sourceLineageTag before
    sourceColumn). The body of a multi-line expression (a line ending in "=", e.g. the M query of an expression) keeps
    its line order: swapping let/in lines changes the query."""
    root: list = []
    stack: list[tuple[int, list]] = [(-1, root)]
    lines = [raw.rstrip() for raw in _tmdl_lines(text)]
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if not line.strip() or line.strip() in TMDL_DEFAULTS:
            continue
        depth = _depth(line)
        while stack[-1][0] >= depth:
            stack.pop()
        children: list = []
        node = line.strip()
        if node.endswith("="):
            body = []
            nxt = next((x for x in lines[i:] if x.strip()), "")
            body_depth = _depth(nxt)
            while body_depth > depth and i < len(lines) and (not lines[i].strip() or _depth(lines[i]) >= body_depth):
                if lines[i].strip():
                    body.append(lines[i][body_depth:])
                i += 1
            node = (node, tuple(body))
        stack[-1][1].append((node, children))
        stack.append((depth, children))

    def canon(nodes: list) -> tuple:
        return tuple(sorted(((n, canon(c)) for n, c in nodes), key=repr))
    return canon(root)


def same_tmdl_definition(ours: dict[str, str], live: dict[str, str]) -> bool:
    """True if the live definition has exactly our parts with the same content apart from order and line endings
    (.platform is not compared: updateDefinition does not write it)."""
    a, b = ({p: t for p, t in d.items() if p != ".platform"} for d in (ours, live))
    return set(a) == set(b) and all(tmdl_canonical(a[p]) == tmdl_canonical(b[p]) for p in a)


def context_names(files: dict[str, str]) -> list[str]:
    """Names the ontology context of the data agent has to contain: entity types, relationship types and the
    views the entities are bound to (without schema, the context may qualify them differently)."""
    names = tmdl_names(files)
    views = {v.split(".", 1)[-1] for v in ontology_view_names(files)}
    return sorted(set(names.get("entity", [])) | set(names.get("entityRelationship", [])) | views)


def check_ontology_context(text: str, names: list[str]) -> list[str]:
    """Names missing in the downloaded ontology context (case-insensitive; words may be separated by blanks,
    underscores or hyphens or written together, e.g. "Case Based On Signal" or CaseBasedOnSignal)."""
    missing = []
    for name in names:
        words = re.split(r"[\s_\-]+", name.strip())
        # "_" counts as part of an identifier: fact_case must not match inside fact_case_signal.
        pattern = r"(?<![A-Za-z0-9_])" + r"[\s_\-]*".join(re.escape(w) for w in words) + r"(?![A-Za-z0-9_])"
        if not re.search(pattern, text, re.I):
            missing.append(name)
    return missing


def _is_orphan(el: Any) -> bool:
    """Top-level mirrored_database.schema element: the layout setup_fabric wrote before 23.11.2026. The data agent UI
    groups schemas below schema_grouping "Schemas", shows such a node as orphan and queries nothing from it."""
    return isinstance(el, dict) and el.get("type") == "mirrored_database.schema"


def orphan_schemas(elements: Any) -> list[str]:
    return sorted(str(el.get("display_name")) for el in elements if _is_orphan(el)) if isinstance(elements, list) else []


def ontology_view_elements(text: str, views: list[str]) -> list[dict]:
    """Element tree of the mirrored database source exactly as the data agent UI writes it (read back via
    getDefinition after selecting the views in the UI): schema_grouping "Schemas" -> mirrored_database.schema ->
    table_grouping/view_grouping -> mirrored_database.table/.view -> mirrored_database.column. It has to select
    exactly the views the ontology binds; the unselected schemas pms and pms_analytics stay as the UI lists them."""
    elements = _loads(text, VIEW_ELEMENTS_FILE)
    if not isinstance(elements, list) or orphan_schemas(elements):
        raise SetupError(f"{VIEW_ELEMENTS_FILE}: the elements list of the UI layout (one schema_grouping) expected")
    have, want = selected_tables(elements, SELECTABLE["mirrored_database"]), {v.lower() for v in views}
    if have != want:
        raise SetupError(
            f"{VIEW_ELEMENTS_FILE} selects {sorted(have - want) or 'no'} additional and lacks "
            f"{sorted(want - have) or 'no'} views bound by the ontology: select exactly these views in the data agent "
            "(Schemas -> pms_ontology -> Views), then replace the file with the elements of the mirrored database "
            "source read back via getDefinition")
    return elements


def selected_tables(elements: Any, types: tuple[str, ...], schema: str | None = None) -> set[str]:
    """Selected elements of the given types (tables, for a mirrored database also views), lower case, as
    schema.table below a *.schema element, else as table name. Grouping nodes in between are transparent."""
    out: set[str] = set()
    for el in elements if isinstance(elements, list) else []:
        if not isinstance(el, dict):
            continue
        name, kind = str(el.get("display_name", "")), str(el.get("type", ""))
        if kind in types and el.get("is_selected") is True:
            out.add((f"{schema}.{name}" if schema else name).lower())
        out |= selected_tables(el.get("children"), types, name if kind.endswith(".schema") else schema)
    return out


def _with_service_schema(ours: dict, have: Any) -> dict:
    """ours, keeping the service's notation of the same "$schema" version: the service writes the schema URL
    (.../dataSource/1.0.0/schema.json) where the repository has "1.0.0", so a rerun does not rewrite it."""
    theirs, version = have.get("$schema") if isinstance(have, dict) else None, ours.get("$schema")
    if isinstance(theirs, str) and isinstance(version, str) and theirs.endswith(f"/{version}/schema.json"):
        return {**ours, "$schema": theirs}
    return ours


def _source_folders(sources: dict[str, dict], artifact_id: str) -> list[str]:
    return sorted(f for f, d in sources.items() if str(d.get("artifactId", "")).lower() == artifact_id.lower())


def fewshot_problems(doc: Any) -> list[str]:
    if not isinstance(doc, dict) or not doc.get("$schema") or not isinstance(doc.get("fewShots"), list):
        return ["few-shot file needs $schema and a fewShots list"]
    problems, ids = [], set()
    for i, shot in enumerate(doc["fewShots"]):
        if not UUID_RE.match(str(shot.get("id", ""))) or shot["id"] in ids:
            problems.append(f"fewShots[{i}]: id must be a unique GUID")
        if not str(shot.get("question", "")).strip() or not str(shot.get("query", "")).strip():
            problems.append(f"fewShots[{i}]: question and query required")
        ids.add(shot.get("id"))
    return problems


def _stage_sources(files: dict[str, str], stage: str) -> dict[str, dict]:
    prefix = f"{AGENT_CONFIG}/{stage}/"
    out = {}
    for path, text in files.items():
        if path.startswith(prefix) and path.endswith("/datasource.json"):
            folder = path[len(prefix):-len("/datasource.json")]
            if "/" not in folder:
                out[folder] = _loads(text, path) or {}
    return out


def _stage_ontologies(files: dict[str, str], stage: str) -> dict[str, dict]:
    """Ontology sources added in the portal, keyed "ontologies/<name>": the portal stores them as
    Files/Config/<stage>/ontologies/<name>/ontology.json (artifactId, workspaceId, displayName, elements), not as a
    datasource.json."""
    prefix = f"{AGENT_CONFIG}/{stage}/ontologies/"
    out = {}
    for path, text in files.items():
        if path.startswith(prefix) and path.endswith("/ontology.json"):
            name = path[len(prefix):-len("/ontology.json")]
            if "/" not in name:
                out[f"ontologies/{name}"] = _loads(text, path) or {}
    return out


def _same_files(a: dict[str, str], b: dict[str, str]) -> bool:
    if set(a) != set(b):
        return False
    for key in a:
        try:
            if json.loads(a[key]) != json.loads(b[key]):
                return False
        except ValueError:
            if a[key] != b[key]:
                return False
    return True


def merge_agent_parts(existing: dict[str, str], data_agent_json: dict, stage_config: dict,
                      sources: list[tuple[str, dict, dict | None]]) -> dict[str, str]:
    """Data agent definition with our draft instructions and sources.

    Everything else stays byte-identical: data_agent.json, unknown stage_config keys, sources added in the portal
    (the ontology), other files of a source folder, the published stage and publish_info.json. A scripted source
    goes into the draft folder with the same artifactId (keeping the service's folder name), else into its own
    folder. Its datasource.json keeps the keys we do not set (e.g. "elements" = table selection of PmsAnalytics
    made in the portal, "metadata") and the service's "$schema" notation. Scripted "elements" replace the existing
    ones unless these select exactly the same tables/views (then the portal's tree with its ids, column selection and
    descriptions survives, without orphaned top-level schema nodes of earlier runs). fewshots.json is replaced (the
    repository is the source of truth; only the "$schema" notation of the service stays).
    """
    files = {k: v for k, v in existing.items() if k != ".platform"}
    files.setdefault(f"{AGENT_CONFIG}/data_agent.json", _dump(data_agent_json))
    stage_key = f"{AGENT_CONFIG}/draft/stage_config.json"
    have_stage = _loads(files.get(stage_key), stage_key) or {}
    files[stage_key] = _dump(_with_service_schema({**have_stage, **stage_config}, have_stage))
    draft = _stage_sources(files, "draft")
    for folder, datasource, fewshots in sources:
        target = next(iter(_source_folders(draft, datasource["artifactId"])), folder)
        have = draft.get(target, {})
        merged = _with_service_schema({**have, **datasource}, have)
        types = SELECTABLE.get(datasource["type"], ())
        if "elements" in datasource and "elements" in have and types:
            kept = [el for el in have["elements"] if not _is_orphan(el)] if isinstance(have["elements"], list) else []
            if selected_tables(kept, types) == selected_tables(datasource["elements"], types):
                merged["elements"] = kept
        prefix = f"{AGENT_CONFIG}/draft/{target}/"
        files[f"{prefix}datasource.json"] = _dump(merged)
        if fewshots is not None:
            path = f"{prefix}fewshots.json"
            try:
                have_shots = _loads(files.get(path), path)
            except SetupError:
                have_shots = None  # replaced anyway
            files[path] = _dump(_with_service_schema(fewshots, have_shots))
    return dict(sorted(files.items()))


def _fewshot_ids(files: dict[str, str], stage: str, folders: list[str]) -> set[str]:
    ids: set[str] = set()
    for folder in folders:
        path = f"{AGENT_CONFIG}/{stage}/{folder}/fewshots.json"
        ids |= {str(s.get("id")) for s in (_loads(files.get(path), path) or {}).get("fewShots") or []}
    return ids


def draft_problems(files: dict[str, str], sources: list[tuple[str, dict, dict | None]], instructions: str) -> list[str]:
    problems = []
    if f"{AGENT_CONFIG}/data_agent.json" not in files:
        problems.append(f"{AGENT_CONFIG}/data_agent.json missing")
    draft = _stage_sources(files, "draft")
    for folder, datasource, fewshots in sources:
        hits = _source_folders(draft, datasource["artifactId"])
        if not hits:
            problems.append(f"draft source {folder} (artifactId {datasource['artifactId']}) missing")
            continue
        for hit in hits:
            if draft[hit].get("type") != datasource["type"]:
                problems.append(f"draft source {hit}: type {draft[hit].get('type')!r}, expected {datasource['type']!r}")
        types = SELECTABLE.get(datasource["type"], ())
        if "elements" in datasource:
            elements = draft[hits[0]].get("elements")
            want, have = selected_tables(datasource["elements"], types), selected_tables(elements, types)
            if have != want:
                problems.append(f"draft source {hits[0]}: selected {sorted(have)}, expected {sorted(want)}")
            if orphan_schemas(elements):
                problems.append(f"draft source {hits[0]}: orphaned top-level schema nodes {orphan_schemas(elements)}")
        if fewshots is not None:
            lacking = sorted({s["id"] for s in fewshots["fewShots"]} - _fewshot_ids(files, "draft", hits[:1]))
            if lacking:
                problems.append(f"draft source {hits[0]}: few-shots missing {lacking}")
    stage_key = f"{AGENT_CONFIG}/draft/stage_config.json"
    if _norm((_loads(files.get(stage_key), stage_key) or {}).get("aiInstructions")) != _norm(instructions):
        problems.append("draft aiInstructions differ from data-agent/instructions.md")
    return problems


def _ontology_source(sources: dict[str, dict], onto_id: str, onto_name: str) -> str | None:
    """Folder of the ontology source added in the portal (sources: _stage_sources plus _stage_ontologies). The
    documented datasource types have no ontology value, so it is found by artifactId, else by displayName or the
    folder name <type>-<name> / ontologies/<name>."""
    hits = _source_folders(sources, onto_id)
    if hits:
        return hits[0]
    name = onto_name.lower()
    for folder, datasource in sorted(sources.items()):
        if str(datasource.get("displayName", "")).lower() == name or folder.lower().endswith((f"-{name}", f"/{name}")):
            return folder
    return None


def _context_sources(files: dict[str, str], stage: str) -> dict[str, dict]:
    return {**_stage_sources(files, stage), **_stage_ontologies(files, stage)}


def agent_publication_problems(files: dict[str, str], onto_id: str, onto_name: str, instructions: str,
                               sources: list[tuple[str, dict, dict | None]], analytics_tables: list[str]) -> list[str]:
    """Why the published data agent does not (yet) have the ontology as context and the query sources it needs:
    PmsOntology, PmsAnalytics with every table selected, the mirrored database with exactly the views
    pms_ontology.* selected (every published folder of it) and our few-shots, the current instructions."""
    problems = []
    if f"{AGENT_CONFIG}/publish_info.json" not in files:
        problems.append("data agent is not published (publish_info.json missing)")
    for stage in ("draft", "published"):
        if _ontology_source(_context_sources(files, stage), onto_id, onto_name) is None:
            others = sorted(str(d.get("displayName") or f) for f, d in _stage_ontologies(files, stage).items())
            problems.append(f"{stage}: ontology {onto_name} ({onto_id}) is not a source"
                            + (f"; the agent takes one ontology and has {others}, remove it first" if others else ""))
    stage_key = f"{AGENT_CONFIG}/published/stage_config.json"
    if _norm((_loads(files.get(stage_key), stage_key) or {}).get("aiInstructions")) != _norm(instructions):
        problems.append("published aiInstructions differ from data-agent/instructions.md (publish the current draft)")
    published = _stage_sources(files, "published")
    for folder, datasource, fewshots in sources:
        hits = _source_folders(published, datasource["artifactId"])
        if not hits:
            problems.append(f"published stage lacks the source {folder} ({datasource['artifactId']}); publish the "
                            "current draft")
            continue
        types = SELECTABLE.get(datasource["type"], ())
        if "elements" in datasource:
            want = selected_tables(datasource["elements"], types)
            for hit in hits:
                have = selected_tables(published[hit].get("elements"), types)
                if have != want:
                    problems.append(f"published source {hit}: selects {sorted(have - want) or 'no'} additional and "
                                    f"lacks {sorted(want - have) or 'no'} tables; publish the current draft")
                orphans = orphan_schemas(published[hit].get("elements"))
                if orphans:
                    problems.append(f"published source {hit}: orphaned top-level schema nodes {orphans} of an earlier "
                                    "run; publish the current draft")
        if datasource["type"] == "semantic_model":
            have = set().union(*(selected_tables(published[h].get("elements"), types) for h in hits))
            lacking = sorted(t for t in analytics_tables if t.lower() not in have)
            if lacking:
                problems.append(f"published source {hits[0]}: tables not selected {lacking}; select every table of "
                                f"{datasource['displayName']} in the explorer, then publish")
        if fewshots is not None:
            lacking = sorted({s["id"] for s in fewshots["fewShots"]} - _fewshot_ids(files, "published", hits))
            if lacking:
                problems.append(f"published source {hits[0]}: few-shots missing {lacking}; publish the current draft")
    return problems


def mirroring_definition(cfg: dict) -> str:
    m = cfg["mirroring"]
    template = MIRROR_TEMPLATE.read_text(encoding="utf-8")
    token = '"{{mountedTables}}"'
    if token not in template:
        raise SetupError(f"{MIRROR_TEMPLATE.name}: {token} missing")
    mounted = [{"source": {"typeProperties": {"schemaName": m["schema"], "tableName": t}}} for t in cfg["sourceTables"]]
    text = render(template.replace(token, json.dumps(mounted)),
                  {"connectionId": jesc(m["connectionId"]), "database": jesc(m["database"]), "schema": jesc(m["schema"])},
                  MIRROR_TEMPLATE.name)
    _loads(text, MIRROR_TEMPLATE.name)
    return text


def mirror_signature(doc: dict) -> dict:
    """The parts of mirroring.json this script manages, normalised for comparison."""
    props = (doc or {}).get("properties") or {}
    src, tgt = props.get("source") or {}, props.get("target") or {}
    sp, tp = src.get("typeProperties") or {}, tgt.get("typeProperties") or {}
    tables = set()
    for t in props.get("mountedTables") or []:
        tprops = (t.get("source") or {}).get("typeProperties") or {}
        tables.add(f"{tprops.get('schemaName', '')}.{tprops.get('tableName', '')}".lower())
    return {"sourceType": src.get("type"), "connection": str(sp.get("connection") or "").lower(),
            "database": str(sp.get("database") or "").lower(), "targetType": tgt.get("type"),
            "defaultSchema": str(tp.get("defaultSchema") or "").lower(), "format": tp.get("format"),
            "mountedTables": sorted(tables)}


def _diff(want: dict, have: dict) -> dict:
    return {k: {"expected": want[k], "actual": have.get(k)} for k in want if want[k] != have.get(k)}


def sql_mi_decision(assignments: list[dict], principal: str, confirmed: bool, grant: bool,
                    running: bool = False) -> tuple[str, str]:
    """ok | grant | pending | pending-role for the SQL server identity before startMirroring."""
    if not principal or not UUID_RE.match(principal):
        raise SetupError("mirroring.sqlServerPrincipalId must be the object id (GUID) of the system-assigned identity "
                         "of the Azure SQL server (azd env: AZURE_SQL_SERVER_PRINCIPAL_ID)")
    roles = sorted({a.get("role") for a in assignments
                    if str((a.get("principal") or {}).get("id", "")).lower() == principal.lower() and a.get("role")})
    if any(r in WRITE_ROLES for r in roles):
        return "ok", f"workspace role {', '.join(roles)}"
    if confirmed:
        return "ok", "item permission Read and Write confirmed by the operator (--sql-mi-item-permission-confirmed)"
    if running:
        return "ok", "mirroring already Running; startMirroring is not sent, replication is verified by table-status"
    if roles:
        return "pending-role", f"existing workspace role {', '.join(roles)} without write access"
    if grant:
        return "grant", "no workspace role yet"
    return "pending", "no workspace role and no confirmed item permission"


def mirroring_action(status: str, started: bool) -> str:
    """start | wait | done for the mirroring status (getMirroringStatus)."""
    if status == "Running":
        return "done"
    if status in ("Initialized", "Stopped"):
        return "wait" if started else "start"
    if status in ("Initializing", "Starting", "Stopping"):
        return "wait"
    if status == "Paused":
        raise SetupError("mirroring is Paused: resume the replication in the Fabric portal (mirrored database), "
                         "then rerun; the script does not resume it implicitly")
    raise SetupError(f"unexpected mirroring status {status!r}")


def _parse_ts(value: Any) -> datetime | None:
    m = re.match(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(\.\d+)?(Z|[+-]\d{2}:\d{2})?$", str(value or "").strip())
    if not m:
        return None
    tz = m.group(3) or "Z"
    try:
        return datetime.fromisoformat(m.group(1) + (m.group(2) or "")[:7] + ("+00:00" if tz == "Z" else tz))
    except ValueError:
        return None


def evaluate_table_status(required: list[str], items: list[dict], schema: str, now: datetime) -> dict:
    """Replication state of the configured tables (getTablesMirroringStatus)."""
    by_name = {(str(i.get("sourceSchemaName", "")).lower(), str(i.get("sourceTableName", "")).lower()): i for i in items}
    res: dict[str, Any] = {"replicating": [], "failed": [], "pending": [], "missing": [], "lastSync": {},
                           "maxLastSyncAgeSeconds": None}
    ages = []
    for table in required:
        item = by_name.get((schema.lower(), table.lower()))
        if item is None:
            res["missing"].append(table)
            continue
        status = item.get("status")
        if status == "Replicating":
            res["replicating"].append(table)
        elif status == "Failed":
            res["failed"].append({"table": table, **{k: v for k, v in item.items()
                                                     if k not in ("sourceSchemaName", "sourceTableName", "metrics")}})
        else:
            res["pending"].append({"table": table, "status": status})
        synced = _parse_ts((item.get("metrics") or {}).get("lastSyncDateTime"))
        if synced:
            res["lastSync"][table] = synced.isoformat()
            ages.append((now - synced).total_seconds())
    if ages:
        res["maxLastSyncAgeSeconds"] = round(max(ages))
    return res


def _poll(fab: Fabric, check: Callable[[], tuple[bool, Any]], wait: int, interval: int) -> tuple[bool, Any]:
    attempts = max(1, math.ceil(wait / interval)) if interval > 0 else 1
    info = None
    for i in range(attempts):
        done, info = check()
        if done:
            return True, info
        if i < attempts - 1:
            fab.sleep(interval)
    return False, info


def validate_config(cfg: dict) -> list[str]:
    problems: list[str] = []

    def walk(value: Any, path: str) -> None:
        if isinstance(value, dict):
            for k, v in value.items():
                if not k.startswith("$"):
                    walk(v, f"{path}.{k}" if path else k)
        elif isinstance(value, list):
            for i, v in enumerate(value):
                walk(v, f"{path}[{i}]")
        elif isinstance(value, str) and CONFIG_PLACEHOLDER.search(value):
            problems.append(f"{path}: placeholder {value!r} not replaced")

    walk(cfg, "")
    m = cfg.get("mirroring") if isinstance(cfg.get("mirroring"), dict) else {}
    for key in ("displayName", "connectionId", "database", "schema", "sqlServerPrincipalId"):
        if not m.get(key):
            problems.append(f"mirroring.{key} missing")
    tables = cfg.get("sourceTables")
    if not isinstance(tables, list) or not tables or not all(isinstance(t, str) and t for t in tables):
        problems.append("sourceTables must be a non-empty list of table names")
    for key in ("analyticsModelName", "ontologyName", "dataAgentName"):
        if not cfg.get(key):
            problems.append(f"{key} missing")
    if not cfg.get("workspaceId") and not cfg.get("workspaceName"):
        problems.append("workspaceId or workspaceName required")
    for path, value in (("mirroring.sqlServerPrincipalId", m.get("sqlServerPrincipalId")),
                        ("mirroring.connectionId", m.get("connectionId")),
                        ("capacityId", cfg.get("capacityId")), ("workspaceId", cfg.get("workspaceId"))):
        if value and not CONFIG_PLACEHOLDER.search(str(value)) and not UUID_RE.match(str(value)):
            problems.append(f"{path}: {value!r} is not a GUID")
    return problems


@functools.lru_cache(maxsize=1)
def _views_module() -> Any:
    path = Path(__file__).with_name("deploy_sql_views.py")
    spec = importlib.util.spec_from_file_location("deploy_sql_views", path)
    if spec is None or spec.loader is None:
        raise SetupError(f"{path} cannot be loaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def defined_views(text: str) -> list[str]:
    """Views a SQL file creates, split into batches exactly like deploy_sql_views."""
    return [m.group(1) for b in _views_module().batches(text) if (m := VIEW_RE.search(b))]


def _deploy_views_default(server: str, database: str, sql_file: Path) -> list[str]:
    return _views_module().deploy(server, database, sql_file)  # needs pyodbc and ODBC Driver 18


def activation(env: dict[str, str]) -> dict:
    """Activation commands, one block per gate (fabric/README.md step 5, docs/pilot/fabric-add-on.md sections 1 and 8).

    "activation" only writes IDs and switches nothing on. Each further block may run only after its precondition
    is proven; the data agent endpoint is always set together with the client ID of the app registration."""
    ids = [f"azd env set {k} {env[k]}" for k in ("FABRIC_WORKSPACE_ID", "FABRIC_SQL_ENDPOINT", "FABRIC_SQL_DATABASE",
                                                  "FABRIC_MIRRORED_DATABASE_ID", "FABRIC_DATA_AGENT_ID") if env.get(k)]
    return {
        "activation": ids + ["azd provision"],
        "analyticsActivation": {
            "precondition": "SELECT by the app MI (id-pms-apps-<token>) on the SQL endpoint proven",
            "commands": ["azd env set FABRIC_ANALYTICS_ENABLED true", "azd provision"]},
        "dataAgentActivation": {
            "precondition": "gate 11 (ontology-context) verified and data agent test with the app registration "
                            "(service principal) succeeded",
            "commands": ["azd env set FABRIC_DATA_AGENT_ENDPOINT <published data agent URL from the portal>",
                         "azd env set FABRIC_DATA_AGENT_CLIENT_ID <app ID of the app registration>",
                         "azd env set FABRIC_DATA_AGENT_ENABLED true", "azd provision"]},
    }


# --------------------------------------------------------------------------------------------------- steps

class Setup:
    def __init__(self, fab: Fabric, cfg: dict, opts: Options, now: datetime | None = None,
                 deploy_views: Callable[[str, str, Path], list[str]] | None = None) -> None:
        self.fab, self.cfg, self.opts = fab, cfg, opts
        self.clock = (lambda: now) if now else (lambda: datetime.now(timezone.utc))
        self.deploy_views = deploy_views or _deploy_views_default
        self.env: dict[str, str] = {}
        self.ws = self.ws_name = ""
        self.mirror: dict = {}
        self.analytics: dict = {}
        self.analytics_tables: list[str] = []
        self.endpoint = self.endpoint_id = ""
        self.onto: dict = {}
        self.onto_files: dict[str, str] = {}
        self.agent: dict = {}
        self.agent_sources: list[tuple[str, dict, dict | None]] = []
        self.instructions = ""

    def steps(self) -> list[tuple[str, Callable[[], dict]]]:
        return [("config", self.config), ("workspace", self.workspace), ("mirroring-item", self.mirroring_item),
                ("sql-mi-permission", self.sql_mi_permission), ("start-mirroring", self.start_mirroring),
                ("table-status", self.table_status), ("sql-endpoint", self.sql_endpoint), ("views", self.views),
                ("semantic-model", self.semantic_model), ("ontology", self.ontology),
                ("data-agent", self.data_agent), ("ontology-context", self.ontology_context)]

    def _mirror_path(self, suffix: str = "") -> str:
        return f"/workspaces/{self.ws}/mirroredDatabases/{self.mirror['id']}{suffix}"

    def _mirroring_status(self) -> str:
        status = (self.fab.call("POST", self._mirror_path("/getMirroringStatus")) or {}).get("status")
        if not status:
            raise SetupError("getMirroringStatus returned no status")
        return status

    def _poll(self, check: Callable[[], tuple[bool, Any]]) -> tuple[bool, Any]:
        return _poll(self.fab, check, self.opts.wait_seconds, self.opts.poll_interval)

    def config(self) -> dict:
        problems = validate_config(self.cfg)
        if problems:
            raise SetupError("config: " + "; ".join(problems))
        return {"action": "validated"}

    def workspace(self) -> dict:
        cap = str(self.cfg.get("capacityId") or "").strip()
        action = "found"
        if self.cfg.get("workspaceId"):
            ws = self.fab.call("GET", f"/workspaces/{self.cfg['workspaceId']}", ok_404=True)
            if ws is None:
                raise SetupError(f"workspace {self.cfg['workspaceId']} not found")
        else:
            name = self.cfg["workspaceName"]
            hit = next((w for w in self.fab.list_paged("/workspaces") if w.get("displayName") == name), None)
            if hit is None:
                body = {"displayName": name, "description": "PMS pilot - Class III implants (EU/IE/GB/NI)",
                        **({"capacityId": cap} if cap else {})}
                hit = self.fab.call("POST", "/workspaces", body) or {}
                if not hit.get("id"):
                    raise SetupError(f"workspace '{name}' create returned no id")
                action = "created"
            ws = self.fab.call("GET", f"/workspaces/{hit['id']}")
        self.ws = ws["id"]
        self.ws_name = str(ws.get("displayName") or self.cfg.get("workspaceName") or "")
        self.env["FABRIC_WORKSPACE_ID"] = self.ws
        assign = bool(cap) and str(ws.get("capacityId") or "").lower() != cap.lower()
        if assign:
            self.fab.call("POST", f"/workspaces/{self.ws}/assignToCapacity", {"capacityId": cap})
            action += ", capacity assigned"
        if assign or ws.get("capacityAssignmentProgress") in ("InProgress", "Failed"):
            def check() -> tuple[bool, dict]:
                w = self.fab.call("GET", f"/workspaces/{self.ws}")
                info = {"capacityId": w.get("capacityId"), "capacityAssignmentProgress": w.get("capacityAssignmentProgress")}
                if info["capacityAssignmentProgress"] == "Failed":
                    raise SetupError(f"capacity assignment of workspace {self.ws} Failed: {info}")
                ok_cap = not cap or str(w.get("capacityId") or "").lower() == cap.lower()
                return ok_cap and info["capacityAssignmentProgress"] in (None, "Completed"), info
            done, info = self._poll(check)
            if not done:
                raise GatePending("workspace", "The capacity assignment has not completed yet; rerun later.", info)
            ws = {**ws, **info}
        if not ws.get("capacityId"):
            raise SetupError("the workspace has no capacity; set capacityId (Fabric capacity F2) in the config")
        return {"action": action, "workspaceId": self.ws, "capacityId": ws.get("capacityId")}

    def _mirror_signature(self, item_id: str) -> dict:
        files = self.fab.get_definition(self.ws, item_id)
        if "mirroring.json" not in files:
            raise SetupError("mirrored database definition has no mirroring.json")
        return mirror_signature(_loads(files["mirroring.json"], "mirroring.json"))

    def mirroring_item(self) -> dict:
        m = self.cfg["mirroring"]
        text = mirroring_definition(self.cfg)
        want = mirror_signature(json.loads(text))
        item = self.fab.find_item(self.ws, "MirroredDatabase", m["displayName"])
        if item is None:
            item = self.fab.create_item(self.ws, "MirroredDatabase", m["displayName"], [part("mirroring.json", text)],
                                        description="Azure SQL pmsdb (schema pms), continuous mirroring")
            action = "created"
        else:
            self.mirror = item
            changed = sorted(_diff(want, self._mirror_signature(item["id"])))
            fixed = [k for k in changed if k != "mountedTables"]
            if fixed:
                status = self._mirroring_status()
                if status not in ("Initialized", "Stopped"):
                    raise SetupError(f"mirroring.json differs in {fixed}; these settings can only change while mirroring "
                                     f"is Initialized or Stopped (current status {status}). Stop mirroring in the "
                                     "Fabric portal, then rerun.")
            if changed:
                self.fab.update_definition(self.ws, item["id"], [part("mirroring.json", text)])
            action = f"updated ({', '.join(changed)})" if changed else "unchanged"
        self.mirror = item
        back = self._mirror_signature(item["id"])
        if back != want:
            raise SetupError(f"mirroring.json readback differs: {json.dumps(_diff(want, back))}")
        self.env["FABRIC_MIRRORED_DATABASE_ID"] = item["id"]
        return {"action": action, "id": item["id"], "tables": len(want["mountedTables"])}

    def sql_mi_permission(self) -> dict:
        m = self.cfg["mirroring"]
        principal, path = m["sqlServerPrincipalId"], f"/workspaces/{self.ws}/roleAssignments"
        decision, basis = sql_mi_decision(self.fab.list_paged(path), principal, self.opts.sql_mi_item_permission_confirmed,
                                          self.opts.grant_sql_mi_workspace_role, self._mirroring_status() == "Running")
        if decision == "ok":
            return {"action": "verified", "basis": basis}
        if decision == "grant":
            self.fab.call("POST", path, {"principal": {"id": principal, "type": "ServicePrincipal"}, "role": "Contributor"})
            decision, basis = sql_mi_decision(self.fab.list_paged(path), principal, False, False)
            if decision != "ok":
                raise SetupError(f"workspace role Contributor of the SQL server identity {principal} is not visible "
                                 "after the role assignment")
            return {"action": "granted", "basis": basis}
        action = (f"Give the system-assigned identity of the Azure SQL server (object id {principal}) Read and Write "
                  f"on the mirrored database '{m['displayName']}' (Fabric portal: mirrored database -> Manage "
                  "permissions -> Add user), then rerun with --sql-mi-item-permission-confirmed until mirroring runs "
                  "(item permissions are not readable with workspace rights).")
        action += (" Its existing workspace role is not changed by this script." if decision == "pending-role" else
                   " Alternative: rerun with --grant-sql-mi-workspace-role (workspace role Contributor).")
        raise GatePending("sql-mi-permission", action, {"principalId": principal, "reason": basis,
                                                        "mirroredDatabase": m["displayName"]})

    def start_mirroring(self) -> dict:
        started = False

        def check() -> tuple[bool, dict]:
            nonlocal started
            status = self._mirroring_status()
            if mirroring_action(status, started) == "start":
                self.fab.call("POST", self._mirror_path("/startMirroring"))
                started = True
                return False, {"status": status, "startRequested": True}
            return status == "Running", {"status": status, "startRequested": started}

        done, info = self._poll(check)
        if not done:
            raise GatePending("start-mirroring", f"Mirroring is not Running after {self.opts.wait_seconds}s; rerun "
                                                 "later (or with a larger --wait-seconds).", info)
        return {"action": "started" if started else "running", "status": info["status"]}

    def table_status(self) -> dict:
        required, schema = self.cfg["sourceTables"], self.cfg["mirroring"]["schema"]

        def check() -> tuple[bool, dict]:
            items = self.fab.list_paged(self._mirror_path("/getTablesMirroringStatus"), key="data", method="POST")
            ev = evaluate_table_status(required, items, schema, self.clock())
            if ev["failed"]:
                raise SetupError("mirroring Failed for tables: " + json.dumps(ev["failed"], ensure_ascii=False))
            return not ev["pending"] and not ev["missing"], ev

        done, ev = self._poll(check)
        if not done:
            raise GatePending("table-status", f"Not every table in sourceTables is Replicating yet; rerun later. Missing "
                                              f"tables must exist in Azure SQL (schema {schema}) and be mirrorable. If "
                                              "tables stay pending, check the tenant setting 'Users can access data "
                                              "stored in OneLake with apps external to Fabric' (required for mirroring "
                                              "Azure SQL Database).",
                              {k: ev[k] for k in ("pending", "missing", "replicating")})
        return {"action": "verified", "replicating": len(ev["replicating"]),
                "maxLastSyncAgeSeconds": ev["maxLastSyncAgeSeconds"]}

    def sql_endpoint(self) -> dict:
        def check() -> tuple[bool, dict]:
            props = ((self.fab.call("GET", self._mirror_path()) or {}).get("properties") or {}).get(
                "sqlEndpointProperties") or {}
            info = {"provisioningStatus": props.get("provisioningStatus"),
                    "connectionString": props.get("connectionString"), "id": props.get("id")}
            if info["provisioningStatus"] == "Failed":
                raise SetupError("SQL analytics endpoint of the mirrored database: provisioningStatus Failed")
            return info["provisioningStatus"] == "Success" and bool(info["connectionString"] and info["id"]), info

        done, info = self._poll(check)
        if not done:
            raise GatePending("sql-endpoint", "The SQL analytics endpoint is not provisioned yet; rerun later.", info)
        self.endpoint, self.endpoint_id = info["connectionString"], info["id"]
        self.env.update(FABRIC_SQL_ENDPOINT=self.endpoint, FABRIC_SQL_ENDPOINT_ID=self.endpoint_id,
                        FABRIC_SQL_DATABASE=self.cfg["mirroring"]["displayName"])
        return {"action": "verified", "endpoint": self.endpoint, "id": self.endpoint_id}

    def views(self) -> dict:
        if self.opts.skip_views:
            return {"action": "skipped"}
        created = {}
        for sql_file in (ANALYTICS_SQL, ONTOLOGY_SQL):  # pms_ontology.fact_signal reads pms_analytics.v_signal_countable
            expected = defined_views(sql_file.read_text(encoding="utf-8"))
            got = {v.lower() for v in self.deploy_views(self.endpoint, self.cfg["mirroring"]["displayName"], sql_file) or []}
            missing = [v for v in expected if v.lower() not in got]
            if missing:
                raise SetupError(f"{sql_file.name}: views not created: {missing}")
            created[sql_file.name] = len(expected)
        return {"action": "deployed", "views": created}

    def _repl(self) -> dict[str, str]:
        return {"MIRROR_SQL_ENDPOINT": self.endpoint, "MIRROR_SQL_ENDPOINT_ID": self.endpoint_id}

    def semantic_model(self) -> dict:
        name = self.cfg["analyticsModelName"]
        files = folder_files(ROOT / "semantic-model" / f"{name}.SemanticModel", self._repl())
        if "definition.pbism" not in files:
            raise SetupError(f"{name}.SemanticModel: definition.pbism missing")
        item, action = self.fab.upsert_item(self.ws, "SemanticModel", name, parts_of(files), fmt="TMDL",
                                            description="PMS analytics (Art. 88 trends, rates per 1,000, KPIs) - "
                                                        "Direct Lake on the mirrored Azure SQL")
        want = tmdl_names({k: v for k, v in files.items() if k.startswith("definition/")}).get("table", [])
        missing = sorted(set(want) - set(tmdl_names(self.fab.get_definition(self.ws, item["id"], fmt="TMDL")).get("table", [])))
        if missing:
            raise SetupError(f"semantic model {name}: readback lacks tables {missing}")
        self.analytics, self.analytics_tables = item, want
        self.env["FABRIC_ANALYTICS_MODEL_ID"] = item["id"]
        return {"action": action, "id": item["id"], "tables": len(want)}

    def _source_annotations(self) -> dict[str, str]:
        now = self.clock()
        now = now.replace(tzinfo=timezone.utc) if now.tzinfo is None else now.astimezone(timezone.utc)
        return {"ONT_WorkspaceId": self.ws, "ONT_ItemId": self.mirror["id"], "ONT_ItemKind": ONT_ITEM_KIND,
                "ONT_ItemName": self.cfg["mirroring"]["displayName"], "ONT_WorkspaceName": self.ws_name,
                "ONT_PinnedAtUtc": now.strftime(PIN_FORMAT)}

    def ontology(self) -> dict:
        name = self.cfg["ontologyName"]
        files = folder_files(ROOT / "ontology" / f"{name}.Ontology", self._repl())
        problems = ontology_layout_problems(files)
        if problems:
            raise SetupError("ontology definition: " + "; ".join(problems))
        item = self.fab.find_item(self.ws, "Ontology", name)
        live = self.fab.get_definition(self.ws, item["id"]) if item else {}
        files = ontology_source_annotations(files, self._source_annotations(), ontology_pins(live, self.mirror["id"]))
        if item is None:
            item, action = self.fab.create_item(self.ws, "Ontology", name, parts_of(files),
                                                description="PMS ontology (Fabric IQ), live on the views "
                                                            "pms_ontology.*"), "created"
        elif same_tmdl_definition(files, live):
            action = "unchanged"
        else:
            self.fab.update_definition(self.ws, item["id"], parts_of(files))
            action = "updated"
        readback = live if action == "unchanged" else self.fab.get_definition(self.ws, item["id"])
        want, have = tmdl_names(files), tmdl_names(readback)
        missing = {k: sorted(set(v) - set(have.get(k, []))) for k, v in want.items() if set(v) - set(have.get(k, []))}
        if missing:
            raise SetupError(f"ontology {name}: readback lacks {json.dumps(missing)}")
        problems = ontology_annotation_problems(readback, self.ws, self.mirror["id"])
        if problems:
            raise SetupError(f"ontology {name}: readback lacks the source annotations the data agent needs: "
                             + "; ".join(problems))
        extra = {k: sorted(set(v) - set(want.get(k, []))) for k, v in have.items() if set(v) - set(want.get(k, []))}
        self.onto, self.onto_files = item, files
        self.env["FABRIC_ONTOLOGY_ID"] = item["id"]
        pins = sorted({a["ONT_PinnedAtUtc"] for p, t in readback.items() if _is_table_part(p)
                       for a in partition_annotations(t).values()})
        return {"action": action, "id": item["id"], "declared": {k: len(v) for k, v in want.items()},
                "sourceAnnotations": {"itemId": self.mirror["id"], "pinnedAtUtc": pins},
                **({"extraInService": extra} if extra else {})}

    def _agent_file(self, name: str, repl: dict[str, str]) -> str:
        path = DATA_AGENT_DIR / name
        if not path.is_file():
            raise SetupError(f"{path} missing")
        return render(path.read_text(encoding="utf-8"), repl, f"data-agent/{name}")

    def data_agent(self) -> dict:
        m, name = self.cfg["mirroring"], self.cfg["dataAgentName"]
        instructions = self._agent_file("instructions.md", {
            "SEMANTIC_MODEL_NAME": self.cfg["analyticsModelName"], "MIRRORED_DATABASE_NAME": m["displayName"],
            "ONTOLOGY_NAME": self.cfg["ontologyName"]})
        analytics = _loads(self._agent_file("datasource.analytics-model.json", {
            "SEMANTIC_MODEL_ID": jesc(self.analytics["id"]), "WORKSPACE_ID": jesc(self.ws),
            "SEMANTIC_MODEL_NAME": jesc(self.cfg["analyticsModelName"])}), "datasource.analytics-model.json")
        views = _loads(self._agent_file("datasource.ontology-views.json", {
            "MIRRORED_DATABASE_ID": jesc(self.mirror["id"]), "WORKSPACE_ID": jesc(self.ws),
            "MIRRORED_DATABASE_NAME": jesc(m["displayName"])}), "datasource.ontology-views.json")
        views["elements"] = ontology_view_elements(self._agent_file(VIEW_ELEMENTS_FILE, {}),
                                                   ontology_view_names(self.onto_files))
        fewshots = _loads(self._agent_file("fewshots.ontology-views.json", {}), "fewshots.ontology-views.json")
        problems = fewshot_problems(fewshots)
        if problems:
            raise SetupError("fewshots.ontology-views.json: " + "; ".join(problems))
        sources = [(f"semantic_model-{self.cfg['analyticsModelName']}", analytics, None),
                   (f"mirrored_database-{m['displayName']}", views, fewshots)]
        stage = {"$schema": STAGE_SCHEMA, "aiInstructions": instructions}
        item = self.fab.find_item(self.ws, "DataAgent", name)
        if item is None:
            item = self.fab.create_item(self.ws, "DataAgent", name,
                                        parts_of(merge_agent_parts({}, DATA_AGENT_JSON, stage, sources)),
                                        description="PMS data agent: figures from PmsAnalytics, records from the "
                                                    "views pms_ontology.*, context from PmsOntology")
            action = "created"
        else:
            existing = {k: v for k, v in self.fab.get_definition(self.ws, item["id"]).items() if k != ".platform"}
            merged = merge_agent_parts(existing, DATA_AGENT_JSON, stage, sources)
            action = "unchanged" if _same_files(merged, existing) else "updated"
            if action == "updated":
                self.fab.update_definition(self.ws, item["id"], parts_of(merged))
        problems = draft_problems(self.fab.get_definition(self.ws, item["id"]), sources, instructions)
        if problems:
            raise SetupError("data agent draft readback: " + "; ".join(problems))
        self.agent, self.agent_sources, self.instructions = item, sources, instructions
        self.env["FABRIC_DATA_AGENT_ID"] = item["id"]
        return {"action": action, "id": item["id"], "draftSources": [s[0] for s in sources]}

    def ontology_context(self) -> dict:
        files = self.fab.get_definition(self.ws, self.agent["id"])
        agent, onto_name = self.cfg["dataAgentName"], self.cfg["ontologyName"]
        model, mirror = self.cfg["analyticsModelName"], self.cfg["mirroring"]["displayName"]
        problems = agent_publication_problems(files, self.onto["id"], onto_name, self.instructions,
                                              self.agent_sources, self.analytics_tables)
        if problems:
            published = [{"folder": f, "type": d.get("type"), "artifactId": d.get("artifactId")}
                         for f, d in sorted(_context_sources(files, "published").items())]
            raise GatePending(
                "ontology-context",
                f"Fabric portal, data agent '{agent}' (preview runtime recommended): Sources -> Add sources -> Add an "
                f"ontology -> '{onto_name}'. Its underlying source, the mirrored database '{mirror}', is already "
                f"mounted by this run with instructions and example queries; keep that source as it is. Select every "
                f"table of '{model}'. Publish (this also publishes the draft written by this run), then rerun.",
                {"problems": problems, "publishedSources": published})
        names = context_names(self.onto_files)
        if not self.opts.verify_ontology_context:
            raise GatePending(
                "ontology-context",
                f"Data agent '{agent}': '{onto_name}' -> more options -> Download ontology context (select Refresh "
                "first if the ontology changed within the last 10 minutes), then rerun with "
                "--verify-ontology-context <downloaded file>.", {"expectedNames": names})
        path = Path(self.opts.verify_ontology_context)
        if not path.is_file():
            raise SetupError(f"--verify-ontology-context: {path} not found")
        missing = check_ontology_context(path.read_text(encoding="utf-8-sig", errors="replace"), names)
        if missing:
            raise GatePending(
                "ontology-context",
                "The downloaded ontology context lacks entity types, relationship types or bound views, so the "
                f"agent does not have the current '{onto_name}' as context. Refresh the context in the data agent, "
                "download it again and rerun.", {"missing": missing, "file": str(path)})
        return {"action": "verified", "names": len(names), "file": str(path)}


def run(fab: Fabric, cfg: dict, opts: Options, now: datetime | None = None,
        deploy_views: Callable[[str, str, Path], list[str]] | None = None) -> tuple[int, dict]:
    setup = Setup(fab, cfg, opts, now=now, deploy_views=deploy_views)
    out: dict[str, Any] = {"status": None, "steps": [], "env": setup.env, "gate": None, "failedStep": None,
                           "error": None, "httpStatus": None, "operationState": None, "next": None}
    name = None
    try:
        for name, step in setup.steps():
            log.info("step %s", name)
            out["steps"].append({"step": name, **step()})
    except GatePending as g:
        out.update(status="gate_pending", gate={"step": g.step, "action": g.action, "details": g.details})
        return EXIT_GATE, out
    except FabricApiError as e:
        out.update(status="error", failedStep=name, error=str(e), httpStatus=e.status, operationState=e.state)
        return EXIT_ERROR, out
    except SetupError as e:
        out.update(status="error", failedStep=name, error=str(e))
        return EXIT_ERROR, out
    except Exception as e:  # e.g. pyodbc errors of the view deployment: reported, never treated as success
        out.update(status="error", failedStep=name, error=f"{type(e).__name__}: {e}")
        return EXIT_ERROR, out
    out.update(status="complete", next=activation(setup.env))
    return EXIT_OK, out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Idempotent Fabric setup for the PMS pilot (see module docstring).")
    ap.add_argument("--config", default=str(ROOT / "config.json"))
    ap.add_argument("--skip-views", action="store_true", help="do not (re)deploy the pms_analytics/pms_ontology views")
    ap.add_argument("--wait-seconds", type=int, default=900, help="wait per polling step before a gate (default 900)")
    ap.add_argument("--poll-interval", type=int, default=15)
    ap.add_argument("--grant-sql-mi-workspace-role", action="store_true",
                    help="give the SQL server identity the workspace role Contributor if it has no role yet")
    ap.add_argument("--sql-mi-item-permission-confirmed", action="store_true",
                    help="the SQL server identity has Read and Write on the mirrored database (set in the portal)")
    ap.add_argument("--verify-ontology-context", metavar="FILE",
                    help="ontology context downloaded from the published data agent (PmsOntology -> more options -> "
                         "Download ontology context)")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stderr)
    try:
        cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
        fab = Fabric()
    except (OSError, ValueError, ImportError) as e:
        print(json.dumps({"status": "error", "failedStep": "config", "error": f"{type(e).__name__}: {e}"}, indent=2))
        return EXIT_ERROR
    opts = Options(skip_views=args.skip_views, wait_seconds=args.wait_seconds, poll_interval=args.poll_interval,
                   grant_sql_mi_workspace_role=args.grant_sql_mi_workspace_role,
                   sql_mi_item_permission_confirmed=args.sql_mi_item_permission_confirmed,
                   verify_ontology_context=args.verify_ontology_context)
    code, out = run(fab, cfg, opts)
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
