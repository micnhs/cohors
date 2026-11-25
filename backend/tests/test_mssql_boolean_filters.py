"""Boolean filters must compile for SQL Server too: the suite runs on SQLite, which also accepts ``col IS 1``."""
from __future__ import annotations

from contextlib import nullcontext

from sqlalchemy import event
from sqlalchemy.dialects import mssql

from app.connectors import literature_profiles
from app.learning import proposals


def test_boolean_filters_compile_for_sql_server(db):
    """``col.is_(True)`` renders as ``col IS 1`` on SQL Server: error 42000 "Incorrect syntax near '1'"."""
    from app.connectors.models import ensure_tables

    ensure_tables()
    profile = literature_profiles.ensure_default_profiles(db)[0]
    rendered: list[str] = []

    def capture(state):
        rendered.append(str(state.statement.compile(dialect=mssql.dialect())))

    event.listen(db, "do_orm_execute", capture)
    assert profile in literature_profiles.current_profiles(db)
    assert literature_profiles.get_profile(db, profile.profile_key) is profile
    proposals.shadow_cycle(lambda: nullcontext(db))

    sql = "\n".join(rendered)
    assert " IS 1" not in sql
    assert sql.count("literature_profile.is_current = 1") == 2
    assert "change_proposal.shadow = 1" in sql
