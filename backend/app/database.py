"""Database engine/session handling.

* SQLite (default for local dev/tests): tables created via SQLAlchemy, schema ``pms`` translated away,
  ledger emulated through the SHA-256 hash chain in ``audit_event``.
* SQL Server 2022 / Azure SQL: schema ``pms`` with ledger tables, created from ``app.db_schema`` (same DDL as
  ``backend/db/schema.sql``).
"""
from __future__ import annotations

import logging
import struct
from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from .config import get_settings

log = logging.getLogger(__name__)

_engine: Engine | None = None
_SessionLocal: sessionmaker | None = None

# ---------------------------------------------------------------------------------------------- write tracking
# Tables a session has written in its open transaction. The Fabric freshness gate (fabric_analytics.call) needs it:
# the mirror can never contain uncommitted rows, so reads for such a transaction must stay on Azure SQL.
_WRITTEN = "pms_written_tables"


def _note_written(session: Session, names) -> None:
    names = {n for n in names if n}
    if names:
        session.info.setdefault(_WRITTEN, set()).update(names)


@event.listens_for(Session, "after_flush")
def _track_flush(session, _flush_context):  # new/dirty/deleted still show the pre-flush state here
    _note_written(session, (getattr(o, "__tablename__", None) for o in (*session.new, *session.dirty, *session.deleted)))


@event.listens_for(Session, "do_orm_execute")
def _track_bulk_dml(state):
    if state.is_insert or state.is_update or state.is_delete:
        _note_written(state.session, (getattr(getattr(state.statement, "table", None), "name", None),))


@event.listens_for(Session, "after_transaction_end")
def _reset_written(session, transaction):
    if transaction.parent is None:  # root transaction committed, rolled back or closed; savepoints keep the marker
        session.info.pop(_WRITTEN, None)


def uncommitted_writes(session: Session) -> set[str]:
    """Tables ``session`` has written (flushed or still pending) in its open transaction. Raw SQL text is not tracked;
    the replication watermark then still differs from the mirror, which is the conservative result."""
    names = set(session.info.get(_WRITTEN, ()))
    names.update(getattr(o, "__tablename__", None) for o in (*session.new, *session.dirty, *session.deleted))
    names.discard(None)
    return names


def _mssql_token_provider(engine: Engine) -> None:
    """Use an Entra token (DefaultAzureCredential) when DATABASE_URL carries no Authentication= keyword."""

    @event.listens_for(engine, "do_connect")
    def provide_token(dialect, conn_rec, cargs, cparams):  # pragma: no cover - requires Azure
        from azure.identity import DefaultAzureCredential

        token = DefaultAzureCredential().get_token("https://database.windows.net/.default").token.encode("utf-16-le")
        cparams["attrs_before"] = {1256: struct.pack(f"<I{len(token)}s", len(token), token)}
        if cargs and isinstance(cargs[0], str):  # access token is incompatible with Trusted_Connection / UID
            cargs[0] = ";".join(p for p in cargs[0].split(";")
                                if p and not p.lower().startswith(("trusted_connection=", "uid=", "pwd=")))


def build_engine(url: str | None = None) -> Engine:
    settings = get_settings()
    url = url or settings.database_url
    if url.startswith("sqlite"):
        if ":memory:" not in url:
            from pathlib import Path

            Path(url.split("///", 1)[1]).parent.mkdir(parents=True, exist_ok=True)
        from sqlalchemy.pool import StaticPool

        kwargs = {"connect_args": {"check_same_thread": False}}
        if ":memory:" in url:
            kwargs["poolclass"] = StaticPool
        engine = create_engine(url, execution_options={"schema_translate_map": {"pms": None}}, **kwargs)

        @event.listens_for(engine, "connect")
        def _fk_on(dbapi_conn, _):
            dbapi_conn.execute("PRAGMA foreign_keys=ON")

        return engine
    engine = create_engine(url, pool_pre_ping=True, fast_executemany=True) if url.startswith("mssql") else create_engine(url)
    if url.startswith("mssql") and "authentication=" not in url.lower() and engine.url.password is None:
        _mssql_token_provider(engine)
    return engine


def get_engine() -> Engine:
    global _engine, _SessionLocal
    if _engine is None:
        _engine = build_engine()
        _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def reset_engine(url: str | None = None) -> Engine:
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = build_engine(url)
    _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def session_factory() -> sessionmaker:
    get_engine()
    assert _SessionLocal is not None
    return _SessionLocal


@contextmanager
def session_scope() -> Iterator[Session]:
    session = session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_db() -> Iterator[Session]:
    """FastAPI dependency. Use with Depends(get_db, scope="function") so the commit happens before the response is sent
    (FastAPI >= 0.118 otherwise runs yield-teardown after the response, letting clients read stale state)."""
    session = session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _ensure_local_database(engine: Engine) -> None:
    """docker-compose SQL Server 2022 starts without the application database – create it (never in Azure)."""
    name = engine.url.database
    if not name:
        return
    master = create_engine(engine.url.set(database="master"), isolation_level="AUTOCOMMIT")
    try:
        with master.connect() as conn:
            if conn.execute(text("SELECT DB_ID(:n)"), {"n": name}).scalar() is None:
                log.info("Creating local database %s", name)
                conn.execute(text(f"CREATE DATABASE [{name.replace(']', '')}]"))
            # sp_verify_database_ledger requires snapshot isolation (default on Azure SQL, off on SQL Server 2022)
            conn.execute(text(f"ALTER DATABASE [{name.replace(']', '')}] SET ALLOW_SNAPSHOT_ISOLATION ON"))
            # Azure SQL default; avoids readers blocking on writers in the local SQL Server container
            conn.execute(text(f"ALTER DATABASE [{name.replace(']', '')}] SET READ_COMMITTED_SNAPSHOT ON WITH ROLLBACK IMMEDIATE"))
    finally:
        master.dispose()


def init_db() -> None:
    from . import models
    from .db_schema import migration_statements, mssql_statements

    engine = get_engine()
    if engine.dialect.name == "mssql" and get_settings().app_env != "azure":
        _ensure_local_database(engine)
    if engine.dialect.name == "mssql":
        insp = inspect(engine)
        if insp.has_table("audit_event", schema="pms"):
            existing = {t: {c["name"] for c in insp.get_columns(t, schema="pms")}
                        for t in insp.get_table_names(schema="pms")}
            stmts = migration_statements(existing)
            if stmts:
                log.info("Migrating schema pms: %d additive statements", len(stmts))
                with engine.begin() as conn:
                    for stmt in stmts:
                        conn.execute(text(stmt))
            return
        log.info("Creating schema pms incl. ledger tables")
        with engine.begin() as conn:
            for stmt in mssql_statements():
                conn.execute(text(stmt))
    else:
        models.Base.metadata.create_all(engine)
        # additive column migration for existing local SQLite files (new nullable columns)
        insp = inspect(engine)
        with engine.begin() as conn:
            for table in models.Base.metadata.sorted_tables:
                cols = {c["name"] for c in insp.get_columns(table.name)}
                for col in table.columns:
                    if col.name not in cols:
                        conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" '
                                          f'{col.type.compile(dialect=engine.dialect)}'))
