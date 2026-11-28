"""Rule packs (EU/IE/GB/NI), deterministic statistics, ledger tamper detection and SQL Server ledger verification."""
import json
from datetime import datetime
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from app import audit, rules, stats
from conftest import as_user


@pytest.mark.parametrize("country,jur,channel", [
    ("DE", "EU", "EUDAMED"), ("IE", "IE", "HPRA"), ("GB", "GB", "MHRA_MORE"), ("XI", "NI", "MHRA_MORE"), ("GB-NIR", "NI", "MHRA_MORE"),
])
def test_channel_routing(country, jur, channel):
    assert rules.jurisdiction_for_country(country) == jur
    assert rules.channel_for(jur) == channel


@pytest.mark.parametrize("jur", ["EU", "IE", "GB", "NI"])
def test_psur_channel_and_trend(jur):
    assert rules.channel_for(jur, "TREND") in ("EUDAMED", "MHRA_MORE")
    assert rules.load_pack(jur)["version"]


@pytest.mark.parametrize("jur", ["EU", "IE", "GB", "NI"])
@pytest.mark.parametrize("key,days", [("SPHT", 2), ("DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION", 10), ("OTHER_SERIOUS_INCIDENT", 15)])
def test_deadlines_from_awareness(jur, key, days):
    start = datetime(2026, 11, 1, 9, 0)
    due, spec = rules.deadline_for(jur, key, start)
    assert (due - start).days == days
    assert spec["legal_basis"]


def _classify(**kw):
    base = dict(jurisdiction="EU", device_related=True, outcomes=[], unanticipated=False)
    return rules.classify(**{**base, **kw})


def test_classification_categories():
    assert _classify(outcomes=["DEATH"])["category"] == "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION"
    assert _classify(outcomes=["HOSPITALISATION"])["category"] == "OTHER_SERIOUS_INCIDENT"
    assert _classify(outcomes=["HOSPITALISATION"], same_lot_cluster=3)["category"] == "SPHT"
    assert _classify(outcomes=["DEATH"], device_related=False)["category"] == "NOT_DEVICE_RELATED"
    assert _classify(outcomes=[])["category"] == "NON_SERIOUS_INCIDENT"
    assert _classify(individual_incident=False)["category"] == "NO_INDIVIDUAL_INCIDENT"
    assert _classify(information_sufficient=False)["category"] == "INSUFFICIENT_INFORMATION"


# verbatim review note produced by gpt-6.2-astra for S02 on Azure (it wrongly triggered SPHT / 2 days)
S02_ASTRA_NOTE = ("Prüfhinweis auf Produktebene: In den acht abgeschlossenen Quartalen liegt die rohe Ereignisrate über dem "
                  "RMF-Vergleichswert. Die aggregierten Daten belegen weder einen akuten Anstieg noch eine Häufung in Lot JLD-2025-139.")


@pytest.mark.parametrize("note", [
    S02_ASTRA_NOTE,
    "Keine Hinweise auf mehrere Patienten; Häufung in Lot JLD-2025-139 zu prüfen",
    "No evidence of a same-lot cluster so far",
    "Cluster not yet confirmed by correlation agent",
])
def test_spht_review_notes_do_not_trigger_spht(note):
    crit = _classify(outcomes=["DEATH"], spht_indicators=[note])
    assert crit["category"] == "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION" and crit["deadline_days"] == 10
    assert crit["spht_indicators"] == [] and crit["spht_review_notes"] == [note]


def test_positive_spht_indicator_triggers_spht_and_notes_are_kept():
    crit = _classify(outcomes=["DEATH"], spht_indicators=["Drei Patienten mit Stentthrombose aus derselben Charge JLD-2025-139"],
                     spht_review_notes=["Lot-Freigabedaten anfordern"])
    assert crit["category"] == "SPHT" and crit["deadline_days"] == 2
    assert crit["spht_review_notes"] == ["Lot-Freigabedaten anfordern"]
    # review notes alone never trigger SPHT
    assert _classify(outcomes=["DEATH"], spht_review_notes=["Chargenhäufung prüfen"])["category"] != "SPHT"


def test_rate_ci_and_poisson():
    r = stats.rate_per_1000(5, 10_000)
    assert r["rate_per_1000"] == 0.5 and r["ci_low"] < 0.5 < r["ci_high"]
    # Garwood exact CI for k=5: [1.6235, 11.6683]
    lo, hi = stats.poisson_ci(5)
    assert lo == pytest.approx(1.6235, abs=1e-3) and hi == pytest.approx(11.6683, abs=1e-3)
    assert stats.poisson_exact_test(12, 10_000, 0.5)["p_value"] < 0.01   # 12 vs. expected 5
    assert stats.poisson_exact_test(5, 10_000, 0.5)["p_value"] > 0.3
    assert stats.rate_per_1000(1, 0)["rate_per_1000"] is None


def test_cusum_alarm():
    assert not stats.cusum([5, 4, 6, 5], [5, 5, 5, 5])["alarm"]
    res = stats.cusum([5, 5, 12, 14, 15], [5, 5, 5, 5, 5])
    assert res["alarm"] and res["alarm_index"] == 3  # S_2 = 2.63, S_3 = 6.07 > h=4


def test_ledger_tamper_detected(db):
    audit.record(db, "TEST", "case", "x", actor="tester", actor_type="USER", payload={"a": 1})
    audit.record(db, "TEST", "case", "y", actor="tester", actor_type="USER", payload={"a": 2})
    db.commit()
    assert audit.verify(db)["valid"] is True
    if db.get_bind().dialect.name == "mssql":
        # real append-only ledger table: the engine itself rejects the tampering attempt
        with pytest.raises(Exception, match="(?i)append.only"):
            db.execute(text("UPDATE pms.audit_event SET payload = N'{}' WHERE audit_event_id = (SELECT max(audit_event_id) FROM pms.audit_event)"))
        db.rollback()
        return
    last = db.execute(text("SELECT max(audit_event_id) FROM audit_event")).scalar()
    db.execute(text("UPDATE audit_event SET payload = :p WHERE audit_event_id = :i"), {"p": '{"a": 999}', "i": last})
    db.commit()
    db.expire_all()
    res = audit.verify(db)
    assert res["valid"] is False
    assert any(i["audit_event_id"] == last for i in res["hash_chain"]["issues"])


_DIGEST_LOCATIONS = json.dumps([{"path": "https://digests.example/sqldbledgerdigests/pmsdb/2026-11-01T00:00:00Z",
                                 "last_digest_block_id": 41, "is_current": True}])
_FRESH_DIGEST = json.dumps({"database_name": "pmsdb", "block_id": 42, "hash": "0x" + "ab" * 32,
                            "last_transaction_commit_time": "2026-11-24T16:00:00", "digest_time": "2026-11-24T16:00:05"})


class _FakeLedgerConnection:
    """Stands in for the autocommit SQL Server connection: records each statement, raises on ``fail_on``."""

    def __init__(self, locations=None, fail_on=None, error=""):
        self.locations, self.fail_on, self.error = locations, fail_on, error
        self.statements: list[str] = []

    def execute(self, stmt, params=None):
        sql = str(stmt)
        self.statements.append(sql)
        if self.fail_on and self.fail_on in sql:
            raise RuntimeError(f"{self.error}\n[SQL: {sql}]")
        if "sys.database_ledger_digest_locations" in sql:
            value = self.locations
        elif "sp_generate_database_ledger_digest" in sql:
            value = _FRESH_DIGEST
        else:
            value = None
        return SimpleNamespace(scalar=lambda: value)

    def ran(self, fragment: str) -> bool:
        return any(fragment in s for s in self.statements)


def _verify_with_sql_ledger(client, monkeypatch, conn) -> tuple[dict, dict]:
    """GET /api/audit/verify with the SQL Server ledger branch answered by ``conn`` (the tests run on SQLite)."""
    real_verify, seen = audit.verify, {}

    def verify(db):
        r = real_verify(db)
        r["ledger"] = seen["ledger"] = audit._run_sql_ledger_verification(
            conn, SimpleNamespace(ledger_digest_container="sqldbledgerdigests"), {"method": None, "valid": False})
        r["valid"] = bool(r["hash_chain"]["valid"] and r["ledger"]["valid"])
        return r

    monkeypatch.setattr(audit, "verify", verify)
    body = client.get("/api/audit/verify", headers=as_user("k.becker")).json()
    return seen["ledger"], body


@pytest.mark.parametrize("fail_on,error", [
    ("sp_verify_database_ledger_from_digest_storage",
     "The hash of block 41 in the database ledger doesn't match the hash provided in the digest for this block."),
    ("sys.database_ledger_digest_locations", "The SELECT permission was denied on the object 'database_ledger_digest_locations'."),
])
def test_sql_ledger_digest_storage_failure_is_not_verified(client, monkeypatch, fail_on, error):
    """The procedure also reports tampering as an error: no fallback to a fresh digest, the ledger is not verified."""
    conn = _FakeLedgerConnection(locations=_DIGEST_LOCATIONS, fail_on=fail_on, error=error)
    ledger, body = _verify_with_sql_ledger(client, monkeypatch, conn)
    assert ledger == {"method": "sp_verify_database_ledger_from_digest_storage", "valid": False, "error": error}
    assert not conn.ran("sp_generate_database_ledger_digest") and not conn.ran("@digests")
    assert body["verified"] is False and body["freshDigest"] is False and body["error"] == error
    assert body["message"].startswith("Ledger nicht verifiziert.") and body["message"].endswith(error)


def test_sql_ledger_without_digest_storage_is_flagged_as_fresh_digest(client, monkeypatch):
    conn = _FakeLedgerConnection(locations=None)
    ledger, body = _verify_with_sql_ledger(client, monkeypatch, conn)
    assert ledger == {"method": "sp_verify_database_ledger", "valid": True, "fresh_digest": True,
                      "digest": json.loads(_FRESH_DIGEST)}
    assert conn.ran("sp_generate_database_ledger_digest") and conn.ran("sp_verify_database_ledger @digests")
    assert not conn.ran("sp_verify_database_ledger_from_digest_storage")
    assert body["verified"] is True and body["freshDigest"] is True and body["error"] is None
    assert "frisch erzeugten Digest" in body["message"] and "kein externer Anker" in body["message"]
    assert body["lastDigest"] == "0x" + "ab" * 32


def test_sql_ledger_fresh_digest_failure_is_not_verified(client, monkeypatch):
    error = "The hash of block 42 in the database ledger doesn't match the hash provided in the digest for this block."
    conn = _FakeLedgerConnection(locations=None, fail_on="sp_verify_database_ledger @digests", error=error)
    ledger, body = _verify_with_sql_ledger(client, monkeypatch, conn)
    assert ledger == {"method": "sp_verify_database_ledger", "valid": False, "fresh_digest": True, "error": error}
    assert body["verified"] is False and body["freshDigest"] is True and body["error"] == error
    assert body["message"] == f"Ledger nicht verifiziert. Die Prüfung gegen einen frisch erzeugten Digest ist fehlgeschlagen: {error}"


def test_sql_ledger_verified_against_digest_storage(client, monkeypatch):
    conn = _FakeLedgerConnection(locations=_DIGEST_LOCATIONS)
    ledger, body = _verify_with_sql_ledger(client, monkeypatch, conn)
    assert ledger == {"method": "sp_verify_database_ledger_from_digest_storage", "valid": True,
                      "digest_locations": json.loads(_DIGEST_LOCATIONS), "digest_container": "sqldbledgerdigests"}
    assert not conn.ran("sp_generate_database_ledger_digest")
    assert body["verified"] is True and body["freshDigest"] is False and body["error"] is None
    assert body["digestCount"] == 1
    assert body["message"] == (f"Ledger konsistent: {body['checkedEvents']} Audit-Events, Hash-Kette und "
                               "sp_verify_database_ledger_from_digest_storage erfolgreich geprüft.")


def test_legacy_certificate_precheck_art120(db):
    """Same rule as the gateway: expired legacy certificate -> ERROR unless a running Art. 120(2) extension covers it."""
    from datetime import timedelta

    from sqlalchemy import select

    from app.models import Certificate, RegulatoryReport
    from app.services.submissions import _now, precheck

    today = _now().date()  # the UTC date precheck uses; the local date.today() can differ around midnight
    rep = RegulatoryReport(payload={"devices": [{"udiDi": "05391234500079"}]})
    cert_items = lambda r: [i for i in r["items"] if i["entity"] == "CERTIFICATE"]  # noqa: E731
    res = precheck(db, rep, today=today)
    assert res["ok"] is False and cert_items(res)[0]["status"] == "ERROR"
    cert = db.scalar(select(Certificate).where(Certificate.certificate_number == "NB9901-MDD-2019-0042"))
    cert.transition_extended_until = today + timedelta(days=365)
    res = precheck(db, rep, today=today)
    assert cert_items(res)[0]["status"] == "WARNING" and "Art. 120(2)" in cert_items(res)[0]["message"]
    cert.transition_extended_until = today - timedelta(days=1)
    assert cert_items(precheck(db, rep, today=today))[0]["status"] == "ERROR"