"""Ontology context proof via the Fabric IQ ontology MCP endpoint (no notebook, no portal).

Runs with the signed-in user identity (az login) and is read-only:
  1. MCP initialize + tools/list on the ontology endpoint of PmsOntology
  2. list_ontology_entities, list_ontology_rules
  3. ask_ontology for a few domain questions
  4. cross-check of every answer: DAX against PmsAnalytics (executeQueries) and SQL against pms_ontology.* views

Usage:
  python fabric/scripts/ontology_mcp_proof.py --config fabric/config.json [--out proof.json] [--skip-sql]

Config keys used (same file as setup_fabric.py): workspaceId / ontologyId / semanticModelId / sqlEndpoint /
sqlDatabase; the IDs can also be passed as arguments. Exit 0 = every call answered, 1 = an MCP call failed.
The comparison of numbers is reported, not judged: ask_ontology answers in natural language.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

FABRIC_SCOPE = "https://api.fabric.microsoft.com/.default"
PBI_SCOPE = "https://analysis.windows.net/powerbi/api/.default"
SQL_SCOPE = "https://database.windows.net/.default"

QUESTIONS = [
    {
        "id": "cases-by-status",
        "question": "Wie viele Fälle gibt es je Status?",
        "dax": "EVALUATE SUMMARIZECOLUMNS(kpi_open_cases[status], \"cases\", [Open Cases])",
        "daxNote": "PmsAnalytics kpi_open_cases enthält nur offene Status (KPI-Definition)",
        "sql": "SELECT status, COUNT(*) AS cases FROM pms_ontology.fact_case GROUP BY status ORDER BY status",
    },
    {
        "id": "reports-by-type",
        "question": "Wie viele regulatorische Berichte gibt es je Berichtstyp?",
        "dax": "EVALUATE SUMMARIZECOLUMNS(kpi_reports[report_type], \"reports\", [Report Count])",
        "sql": "SELECT report_type, COUNT(*) AS reports FROM pms_ontology.fact_report GROUP BY report_type "
               "ORDER BY report_type",
    },
    {
        "id": "indicators-by-family",
        "question": "Wie viele PMS-Plan-Indikatoren gibt es je Produktfamilie?",
        "dax": "EVALUATE SUMMARIZECOLUMNS(indicator[device_family], \"indicators\", [Indicators])",
        "sql": "SELECT device_family, COUNT(*) AS indicators FROM pms_ontology.dim_pms_plan_indicator GROUP BY device_family "
               "ORDER BY device_family",
    },
]


def credential():
    from azure.identity import AzureCliCredential
    return AzureCliCredential(process_timeout=180)


class Mcp:
    def __init__(self, cred, workspace: str, ontology: str):
        self.cred = cred
        self.url = (f"https://api.fabric.microsoft.com/v1/mcp/dataPlane/workspaces/{workspace}"
                    f"/items/{ontology}/ontologyEndpoint")
        self.seq = 0

    def call(self, method: str, params: dict | None = None, timeout: int = 300) -> dict:
        self.seq += 1
        body = {"jsonrpc": "2.0", "id": self.seq, "method": method, "params": params or {}}
        req = urllib.request.Request(self.url, data=json.dumps(body).encode(), method="POST", headers={
            "Authorization": "Bearer " + self.cred.get_token(FABRIC_SCOPE).token,
            "Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
        t0 = time.monotonic()
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8")
            ctype = r.headers.get("Content-Type", "")
        msg = _parse(raw, ctype)
        msg["_seconds"] = round(time.monotonic() - t0, 1)
        if "error" in msg:
            raise RuntimeError(f"{method}: {msg['error']}")
        return msg


def _parse(raw: str, ctype: str) -> dict:
    if "text/event-stream" not in ctype:
        return json.loads(raw)
    last = None
    for line in raw.splitlines():
        if line.startswith("data:") and line[5:].strip():
            last = json.loads(line[5:].strip())
    if last is None:
        raise RuntimeError(f"empty event stream: {raw[:200]}")
    return last


def tool_text(msg: dict) -> str:
    content = msg.get("result", {}).get("content", [])
    return "\n".join(c.get("text", "") for c in content if c.get("type") == "text") or json.dumps(msg.get("result"))


def question_arg(tools: list[dict]) -> str:
    """Name of the question parameter of ask_ontology, taken from its input schema."""
    schema = next(t for t in tools if t["name"] == "ask_ontology").get("inputSchema", {})
    props = schema.get("properties", {})
    for name in schema.get("required", []) + list(props):
        if props.get(name, {}).get("type") == "string":
            return name
    raise RuntimeError(f"ask_ontology: no string parameter in {schema}")


def dax(cred, workspace: str, model: str, query: str) -> list[dict]:
    req = urllib.request.Request(
        f"https://api.powerbi.com/v1.0/myorg/groups/{workspace}/datasets/{model}/executeQueries",
        data=json.dumps({"queries": [{"query": query}], "serializerSettings": {"includeNulls": True}}).encode(),
        method="POST", headers={"Authorization": "Bearer " + cred.get_token(PBI_SCOPE).token,
                                "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)["results"][0]["tables"][0]["rows"]


def sql_rows(cred, server: str, database: str, query: str) -> list[dict]:
    import pyodbc
    tok = cred.get_token(SQL_SCOPE).token.encode("utf-16-le")
    drv = sorted(d for d in pyodbc.drivers() if "ODBC Driver" in d and "SQL Server" in d)[-1]
    with pyodbc.connect(f"Driver={{{drv}}};Server={server},1433;Database={database};Encrypt=yes",
                        attrs_before={1256: struct.pack(f"<I{len(tok)}s", len(tok), tok)}, timeout=60) as cn:
        cur = cn.cursor().execute(query)
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=str(Path(__file__).resolve().parents[1] / "config.json"))
    ap.add_argument("--workspace-id")
    ap.add_argument("--ontology-id")
    ap.add_argument("--model-id")
    ap.add_argument("--sql-endpoint")
    ap.add_argument("--sql-database")
    ap.add_argument("--skip-sql", action="store_true", help="no SQL cross-check (e.g. without ODBC driver)")
    ap.add_argument("--out", help="also write the JSON result to this file")
    args = ap.parse_args(argv)
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8")) if Path(args.config).exists() else {}
    ws = args.workspace_id or cfg.get("workspaceId")
    onto = args.ontology_id or cfg.get("ontologyId")
    model = args.model_id or cfg.get("semanticModelId")
    server = args.sql_endpoint or cfg.get("sqlEndpoint")
    db = args.sql_database or cfg.get("sqlDatabase", "mdb_pms_sql")
    if not (ws and onto):
        ap.error("workspace and ontology id required (config or --workspace-id/--ontology-id)")

    cred = credential()
    mcp = Mcp(cred, ws, onto)
    out: dict = {"endpoint": mcp.url, "steps": [], "questions": []}
    code = 0
    try:
        init = mcp.call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                       "clientInfo": {"name": "pms-ontology-proof", "version": "1"}})
        out["server"] = init.get("result", {}).get("serverInfo")
        tools = mcp.call("tools/list")["result"]["tools"]
        out["tools"] = [t["name"] for t in tools]
        for name in ("list_ontology_entities", "list_ontology_rules"):
            msg = mcp.call("tools/call", {"name": name, "arguments": {}})
            out["steps"].append({"tool": name, "seconds": msg["_seconds"], "text": tool_text(msg)})
            print(f"== {name} ({msg['_seconds']} s)\n{tool_text(msg)[:3000]}\n", file=sys.stderr)
        qarg = question_arg(tools)
    except (urllib.error.URLError, RuntimeError, KeyError, StopIteration) as e:
        out.update(status="error", error=f"{type(e).__name__}: {e}")
        print(json.dumps(out, indent=2, ensure_ascii=False, default=str))
        return 1

    for q in QUESTIONS:
        entry = {"id": q["id"], "question": q["question"]}
        try:
            msg = mcp.call("tools/call", {"name": "ask_ontology", "arguments": {qarg: q["question"]}})
            entry.update(seconds=msg["_seconds"], answer=tool_text(msg))
        except (urllib.error.URLError, RuntimeError) as e:
            entry["error"] = f"{type(e).__name__}: {e}"
            code = 1
        if model:
            try:
                entry["pmsAnalytics"] = dax(cred, ws, model, q["dax"])
                if q.get("daxNote"):
                    entry["pmsAnalyticsNote"] = q["daxNote"]
            except Exception as e:  # cross-check only, reported
                entry["pmsAnalyticsError"] = f"{type(e).__name__}: {e}"
        if server and not args.skip_sql:
            try:
                entry["sqlEndpoint"] = sql_rows(cred, server, db, q["sql"])
            except Exception as e:  # cross-check only, reported
                entry["sqlEndpointError"] = f"{type(e).__name__}: {str(e)[:300]}"
        out["questions"].append(entry)
        print(f"== ask_ontology: {q['question']} ({entry.get('seconds')} s)\n{entry.get('answer', entry.get('error'))}"
              f"\n-- PmsAnalytics: {entry.get('pmsAnalytics', entry.get('pmsAnalyticsError'))}"
              f"\n-- SQL endpoint: {entry.get('sqlEndpoint', entry.get('sqlEndpointError'))}\n", file=sys.stderr)

    out["status"] = "complete" if code == 0 else "partial"
    text = json.dumps(out, indent=2, ensure_ascii=False, default=str)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
