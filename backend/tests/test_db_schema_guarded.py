"""Guarded live-delta DDL (db/migrations): generated from the ORM, same DDL as the startup migration, runnable by the
SQL setup job (GO batches, no script variables)."""
from pathlib import Path

from app.db_schema import VIEW_STATEMENTS, migration_statements, render_guarded
from app.jobs.sql_setup import render_batches
from app.models import Base

MIGRATIONS = Path(__file__).resolve().parents[1] / "db" / "migrations"


def _scripts():
    files = sorted(MIGRATIONS.glob("*.sql"))
    assert files
    return [(f, f.read_text(encoding="utf-8").replace("\r\n", "\n")) for f in files]


def _selection(script: str) -> list[str]:
    line = next(ln for ln in script.splitlines() if ln.startswith("-- python -m app.db_schema --guarded "))
    return line.split("--guarded", 1)[1].split()


def test_committed_deltas_are_generated_from_orm():
    for path, script in _scripts():
        assert script == render_guarded(_selection(script)), f"{path.name}: regenerate with python -m app.db_schema"


def test_guarded_ddl_is_the_startup_migration_for_the_selection():
    for _, script in _scripts():
        selection = _selection(script)
        existing = {t.name: {c.name for c in t.columns} for t in Base.metadata.sorted_tables}
        for item in selection:
            table, _, col = item.partition(".")
            if col:
                existing[table].discard(col)
            else:
                del existing[table]
        expected = [s for s in migration_statements(existing) if s not in VIEW_STATEMENTS]
        batches = render_batches(script, {})
        assert len(batches) == len(selection) == len(expected)
        for batch in batches:
            assert next(ln for ln in batch.splitlines() if ln.strip() and not ln.startswith("--")).startswith("IF ")
        flat = [b.replace("\n", "").replace(";", "") for b in batches]
        for stmt in expected:
            assert sum(stmt.replace("\n", "") in b for b in flat) == 1, stmt
