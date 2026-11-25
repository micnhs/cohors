import uuid

from app.jobs.sql_setup import DEFAULT_SCRIPT, render_batches, sid_literal


def test_sql_setup_renders_grants_with_entra_sid():
    cid = "12345678-90ab-cdef-1234-567890abcdef"
    sid = sid_literal(cid)
    assert sid == "0x" + uuid.UUID(cid).bytes_le.hex().upper() and sid.startswith("0x78563412")
    batches = render_batches(DEFAULT_SCRIPT.read_text(encoding="utf-8"), {"APP_IDENTITY_NAME": "id-app", "APP_IDENTITY_SID": sid})
    joined = "\n".join(batches)
    assert f"CREATE USER [id-app] WITH SID = {sid}, TYPE = E;" in joined
    assert "$(" not in joined and "GRANT VIEW LEDGER CONTENT TO [id-app]" in joined
    assert all(b.strip().upper() != "GO" for b in batches)
