"""SQL setup job: applies database grants (backend/db/grants.sql) as the Entra SQL admin.

Run inside the Container Apps VNet (SQL has no public endpoint):  python -m app.jobs.sql_setup
Env: AZURE_SQL_SERVER, AZURE_SQL_DATABASE, AZURE_CLIENT_ID (SQL admin identity),
     APP_IDENTITY_NAME, APP_IDENTITY_CLIENT_ID (identity that receives the grants).
"""
from __future__ import annotations

import logging
import os
import re
import sys
import time
import uuid
from pathlib import Path

log = logging.getLogger("app.jobs.sql_setup")
DEFAULT_SCRIPT = Path(__file__).resolve().parents[2] / "db" / "grants.sql"
_GO = re.compile(r"^\s*GO\s*$", re.IGNORECASE | re.MULTILINE)
_VAR = re.compile(r"\$\(([A-Za-z_][A-Za-z0-9_]*)\)")


def sid_literal(client_id: str) -> str:
    """Entra SID of a service principal / managed identity = client id as little-endian varbinary."""
    return "0x" + uuid.UUID(client_id).bytes_le.hex().upper()


def render_batches(script: str, variables: dict[str, str]) -> list[str]:
    def sub(m: re.Match) -> str:
        if m.group(1) not in variables:
            raise KeyError(f"missing script variable {m.group(1)}")
        return variables[m.group(1)]

    return [b.strip() for b in _GO.split(_VAR.sub(sub, script)) if b.strip() and not _only_comments(b)]


def _only_comments(batch: str) -> bool:
    return all(not ln.strip() or ln.strip().startswith("--") for ln in batch.splitlines())


def _connect():  # pragma: no cover - requires Azure SQL
    from sqlalchemy import create_engine

    from ..database import _mssql_token_provider

    url = (f"mssql+pyodbc://{os.environ['AZURE_SQL_SERVER']}:1433/{os.environ['AZURE_SQL_DATABASE']}"
           "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no")
    engine = create_engine(url, isolation_level="AUTOCOMMIT")
    _mssql_token_provider(engine)
    return engine


def main() -> int:  # pragma: no cover - requires Azure SQL
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    from sqlalchemy import text

    script = Path(os.getenv("SQL_SETUP_SCRIPT", str(DEFAULT_SCRIPT))).read_text(encoding="utf-8")
    variables = {
        "APP_IDENTITY_NAME": os.environ["APP_IDENTITY_NAME"],
        "APP_IDENTITY_SID": sid_literal(os.environ["APP_IDENTITY_CLIENT_ID"]),
    }
    batches = render_batches(script, variables)
    engine = _connect()
    for attempt in range(1, 7):  # serverless DB may be resuming from auto-pause
        try:
            with engine.connect() as conn:
                for i, batch in enumerate(batches, 1):
                    conn.execute(text(batch))
                    log.info("batch %d/%d applied", i, len(batches))
            log.info("SQL setup complete for %s", variables["APP_IDENTITY_NAME"])
            return 0
        except Exception as exc:  # noqa: BLE001
            log.warning("attempt %d failed: %s", attempt, exc)
            time.sleep(20)
    return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
