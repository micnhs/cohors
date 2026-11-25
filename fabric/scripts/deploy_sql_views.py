"""Deploy fabric/sql-endpoint/pms_analytics.sql (and pms_ontology.sql) to a SQL endpoint (idempotent, CREATE OR ALTER).

Targets:
  * Fabric: SQL analytics endpoint of the mirrored database mdb_pms_sql (default).
  * Azure SQL: the same views on the source DB (SQL fallback / consistency check against the live data).

Usage:
    python fabric/scripts/deploy_sql_views.py --server <endpoint>.datawarehouse.fabric.microsoft.com --database mdb_pms_sql
    python fabric/scripts/deploy_sql_views.py --server <sql>.database.windows.net --database pmsdb

Auth: Entra token from DefaultAzureCredential (scope https://database.windows.net/.default), ODBC Driver 18.
"""
from __future__ import annotations

import argparse
import logging
import re
import struct
import sys
from pathlib import Path

SQL_FILE = Path(__file__).resolve().parents[1] / "sql-endpoint" / "pms_analytics.sql"
ONTOLOGY_SQL_FILE = SQL_FILE.with_name("pms_ontology.sql")
SQL_COPT_SS_ACCESS_TOKEN = 1256
log = logging.getLogger("deploy_sql_views")


def batches(text: str) -> list[str]:
    return [b.strip() for b in re.split(r"^\s*GO\s*$", text, flags=re.M | re.I) if b.strip()]


def connect(server: str, database: str):
    import pyodbc
    from azure.identity import DefaultAzureCredential

    token = DefaultAzureCredential().get_token("https://database.windows.net/.default").token.encode("utf-16-le")
    conn_str = (f"Driver={{ODBC Driver 18 for SQL Server}};Server=tcp:{server},1433;Database={database};"
                "Encrypt=yes;TrustServerCertificate=no;Connection Timeout=60")
    return pyodbc.connect(conn_str, attrs_before={SQL_COPT_SS_ACCESS_TOKEN: struct.pack(f"<I{len(token)}s", len(token), token)},
                          autocommit=True)


def deploy(server: str, database: str, sql_file: Path = SQL_FILE) -> list[str]:
    views: list[str] = []
    con = connect(server, database)
    try:
        cur = con.cursor()
        for batch in batches(sql_file.read_text(encoding="utf-8")):
            m = re.search(r"CREATE OR ALTER VIEW\s+([\w.]+)", batch, re.I)
            log.info("%s", m.group(1) if m else batch.splitlines()[0][:80])
            cur.execute(batch)
            if m:
                views.append(m.group(1))
    finally:
        con.close()
    return views


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", required=True, help="SQL endpoint host (Fabric SQL analytics endpoint or Azure SQL)")
    ap.add_argument("--database", required=True)
    ap.add_argument("--sql-file", action="append", help="default: pms_analytics.sql and pms_ontology.sql")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    views = [v for f in (args.sql_file or [SQL_FILE, ONTOLOGY_SQL_FILE]) for v in deploy(args.server, args.database, Path(f))]
    log.info("deployed %d views", len(views))
    return 0


if __name__ == "__main__":
    sys.exit(main())
