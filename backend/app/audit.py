"""Audit trail (append-only ledger table ``audit_event``) incl. SHA-256 hash chain and ledger verification."""
from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .config import get_settings
from .models import APPEND_ONLY_LEDGER_TABLES, UPDATABLE_LEDGER_TABLES, AuditEvent, utcnow
from .observability import current_trace_id

log = logging.getLogger(__name__)
GENESIS = "0" * 64
_chain_lock = threading.Lock()


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def sha256(value: str | bytes) -> str:
    if isinstance(value, str):
        value = value.encode("utf-8")
    return hashlib.sha256(value).hexdigest()


def _ts(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")


def _record_material(ev: AuditEvent) -> str:
    fields = [
        _ts(ev.event_time), ev.event_type, ev.object_type, ev.object_id or "", str(ev.case_id or ""), ev.actor,
        ev.actor_type, ev.actor_role or "", ev.from_status or "", ev.to_status or "", ev.agent_name or "",
        ev.agent_version or "", ev.model or "", ev.prompt_hash or "", ev.ruleset_version or "",
        ev.justification or "", ev.payload_hash, ev.prev_hash, ev.trace_id or "",
    ]
    return "|".join(fields)


@contextlib.contextmanager
def _chain_guard(db: Session):
    """Serialise hash-chain appends.

    SQL Server: transaction-scoped application lock, released on commit/rollback. It serialises across threads and
    processes (backend + deadline job) and cannot deadlock against row locks of the same transaction, unlike a Python
    lock held while another thread's open transaction blocks the chain head.
    SQLite (single process, dev/tests): in-process lock.
    """
    if db.get_bind().dialect.name == "mssql":
        # sp_getapplock signals timeouts/deadlocks via its return code (<0), not via an error -> check it, otherwise
        # the append would read a stale chain head and fork the chain.
        rc = db.execute(text(
            "SET NOCOUNT ON; DECLARE @rc int; EXEC @rc = sp_getapplock @Resource = 'pms.audit_event.chain', "
            "@LockMode = 'Exclusive', @LockOwner = 'Transaction', @LockTimeout = 60000; SELECT @rc")).scalar()
        # NOCOUNT is connection-scoped: left ON, later ORM UPDATEs report rowcount -1 -> StaleDataError.
        db.execute(text("SET NOCOUNT OFF"))
        if rc is None or int(rc) < 0:
            raise RuntimeError(f"audit chain lock not acquired (sp_getapplock rc={rc})")
        yield
    else:
        with _chain_lock:
            yield


def record(
    db: Session,
    event_type: str,
    object_type: str,
    object_id: Any = None,
    *,
    case_id: uuid.UUID | None = None,
    actor: str = "system",
    actor_type: str = "SYSTEM",
    actor_role: str | None = None,
    from_status: str | None = None,
    to_status: str | None = None,
    payload: dict | None = None,
    justification: str | None = None,
    agent: dict | None = None,
) -> AuditEvent:
    """Append an audit event. ``agent`` carries agent_name/agent_version/model/model_version/prompt_hash/
    ruleset_version/kb_snapshot of an agent run."""
    agent = agent or {}
    payload = payload or {}
    with _chain_guard(db):
        db.flush()
        prev = db.execute(select(AuditEvent.record_hash).order_by(AuditEvent.audit_event_id.desc()).limit(1)).scalar()
        ev = AuditEvent(
            event_time=utcnow(),
            event_type=event_type,
            object_type=object_type,
            object_id=str(object_id) if object_id is not None else None,
            case_id=case_id,
            actor=actor,
            actor_type=actor_type,
            actor_role=actor_role,
            from_status=from_status,
            to_status=to_status,
            agent_name=agent.get("agent_name"),
            agent_version=agent.get("agent_version"),
            model=agent.get("model"),
            model_version=agent.get("model_version"),
            prompt_hash=agent.get("prompt_hash"),
            ruleset_version=agent.get("ruleset_version"),
            kb_snapshot=agent.get("kb_snapshot"),
            justification=justification,
            payload=payload,
            payload_hash=sha256(canonical_json(payload)),
            prev_hash=prev or GENESIS,
            trace_id=current_trace_id(),
        )
        ev.record_hash = sha256(_record_material(ev))
        db.add(ev)
        db.flush()
    return ev


def verify_hash_chain(db: Session) -> dict:
    """Verify payload/record hashes and chain linkage.

    A *fork* (prev_hash points to an existing earlier, intact record instead of the immediate predecessor) is caused
    by concurrent appends (pre-fix lock race), not by deletion or tampering - every record still links to a real
    predecessor. Forks are reported as ``warnings``; deletions/reorders/tampering remain ``issues``.
    """
    prev = GENESIS
    count = 0
    issues: list[dict] = []
    warnings: list[dict] = []
    seen: set[str] = {GENESIS}
    for ev in db.execute(select(AuditEvent).order_by(AuditEvent.audit_event_id)).scalars():
        count += 1
        record_ok = sha256(_record_material(ev)) == ev.record_hash
        if ev.prev_hash != prev:
            if ev.prev_hash in seen and record_ok:
                warnings.append({"audit_event_id": ev.audit_event_id,
                                 "issue": "chain fork: prev_hash references an earlier intact event (concurrent append)"})
            else:
                issues.append({"audit_event_id": ev.audit_event_id, "issue": "prev_hash mismatch (deleted/reordered event)"})
        if sha256(canonical_json(ev.payload or {})) != ev.payload_hash:
            issues.append({"audit_event_id": ev.audit_event_id, "issue": "payload_hash mismatch (payload tampered)"})
        if not record_ok:
            issues.append({"audit_event_id": ev.audit_event_id, "issue": "record_hash mismatch (record tampered)"})
        seen.add(ev.record_hash)
        prev = ev.record_hash
    return {"events": count, "head_hash": prev, "valid": not issues, "issues": issues[:50], "warnings": warnings[:50]}


def _verify_sql_ledger(db: Session) -> dict:
    """SQL Server / Azure SQL ledger verification.

    1. Azure SQL with automatic digest storage -> sys.sp_verify_database_ledger_from_digest_storage.
       If that check fails, the ledger counts as not verified (``valid`` False, ``error`` set); there is no
       fallback to a fresh digest, because the procedure also reports a hash mismatch as an error.
    2. No digest storage (SQL Server 2022 container) -> generate a digest and verify against it. The result is
       flagged with ``fresh_digest``: it shows internal consistency only, there is no external anchor.
    """
    settings = get_settings()
    result: dict[str, Any] = {"method": None, "valid": False}
    # the ledger procedures refuse to run inside a user transaction -> dedicated autocommit connection
    with db.get_bind().connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        return _run_sql_ledger_verification(conn, settings, result)


def _run_sql_ledger_verification(conn, settings, result: dict[str, Any]) -> dict[str, Any]:
    try:
        locations = conn.execute(
            text("SELECT path, last_digest_block_id, is_current FROM sys.database_ledger_digest_locations FOR JSON AUTO")
        ).scalar()
        if locations:
            conn.execute(text("EXEC sys.sp_verify_database_ledger_from_digest_storage @locations = :loc"), {"loc": locations})
            result.update(method="sp_verify_database_ledger_from_digest_storage", valid=True,
                          digest_locations=json.loads(locations), digest_container=settings.ledger_digest_container)
            return result
    except Exception as exc:
        # Also covers a failed lookup of the digest locations: without it we cannot rule out an external anchor.
        result.update(method="sp_verify_database_ledger_from_digest_storage", valid=False,
                      error=str(exc).splitlines()[0][:300])
        return result
    result.update(method="sp_verify_database_ledger", fresh_digest=True)
    try:
        digest = conn.execute(text("EXEC sys.sp_generate_database_ledger_digest")).scalar()
        conn.execute(text("EXEC sys.sp_verify_database_ledger @digests = :d"), {"d": f"[{digest}]" if digest and not digest.startswith("[") else digest})
        result.update(valid=True, digest=json.loads(digest) if digest else None)
    except Exception as exc:
        result.update(valid=False, error=str(exc).splitlines()[0][:500])
    return result


def verify(db: Session) -> dict:
    chain = verify_hash_chain(db)
    dialect = db.get_bind().dialect.name
    if dialect == "mssql":
        ledger = _verify_sql_ledger(db)
    else:
        ledger = {"method": "sqlite-hash-chain-emulation", "valid": chain["valid"]}
    return {
        "verified_at": utcnow().isoformat(),
        "database": dialect,
        "valid": bool(chain["valid"] and ledger.get("valid")),
        "ledger": ledger,
        "hash_chain": chain,
        "warnings": chain.get("warnings", []),
        "ledger_tables": {"updatable": list(UPDATABLE_LEDGER_TABLES), "append_only": list(APPEND_ONLY_LEDGER_TABLES)},
    }
