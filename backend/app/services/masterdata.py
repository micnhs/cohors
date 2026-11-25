"""EUDAMED master-data sync (actor / device / certificate) via the gateway (concept 7, 11.2)."""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..auth import User
from ..models import Actor, Certificate, DeviceMaster, utcnow
from . import deadlines, gateway

ENTITIES = ("ACTOR", "DEVICE", "CERTIFICATE")


def _d(v) -> date | None:
    if not v:
        return None
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def _set(obj, changes: list, field: str, value) -> None:
    if value is None:
        return
    old = getattr(obj, field)
    if old != value:
        changes.append({"field": field, "before": old if not isinstance(old, date) else old.isoformat(),
                        "after": value if not isinstance(value, date) else value.isoformat()})
        setattr(obj, field, value)


def _apply(db: Session, entity: str, item: dict) -> tuple[str, list]:
    changes: list = []
    if entity == "ACTOR":
        key = item.get("actorCode") or item.get("srn")
        obj = db.scalar(select(Actor).where(Actor.srn == key))
        if obj is None:
            obj = Actor(srn=key, role=item.get("role") or "MF", name=item.get("name") or key, country=(key or "")[:2])
            db.add(obj)
            changes.append({"field": "*", "before": None, "after": "created"})
        _set(obj, changes, "name", item.get("name"))
        _set(obj, changes, "role", item.get("role"))
        _set(obj, changes, "status", item.get("status"))
    elif entity == "DEVICE":
        key = item.get("udiDi")
        obj = db.scalar(select(DeviceMaster).where(DeviceMaster.udi_di == key))
        if obj is None:
            obj = DeviceMaster(udi_di=key, basic_udi_di=item.get("basicUdiDi") or key, trade_name=item.get("tradeName") or key,
                               device_family=item.get("deviceFamily") or "Unknown", registered_in_eudamed=True)
            db.add(obj)
            changes.append({"field": "*", "before": None, "after": "created"})
        _set(obj, changes, "basic_udi_di", item.get("basicUdiDi"))
        _set(obj, changes, "trade_name", item.get("tradeName"))
        _set(obj, changes, "model", item.get("model"))
        if not obj.registered_in_eudamed and not obj.legacy_flag:
            _set(obj, changes, "registered_in_eudamed", True)
        certs = item.get("certificateNumbers") or []
        if certs:
            cert = db.scalar(select(Certificate).where(Certificate.certificate_number == certs[0]))
            if cert is not None:
                _set(obj, changes, "certificate_id", cert.certificate_id)
    else:
        key = item.get("certificateNumber")
        obj = db.scalar(select(Certificate).where(Certificate.certificate_number == key))
        if obj is None:
            obj = Certificate(certificate_number=key, nb_number=item.get("notifiedBodyNumber") or "", certificate_type="EU-QMS")
            db.add(obj)
            changes.append({"field": "*", "before": None, "after": "created"})
        _set(obj, changes, "nb_number", item.get("notifiedBodyNumber"))
        _set(obj, changes, "nb_name", item.get("notifiedBodyName"))
        _set(obj, changes, "valid_until", _d(item.get("expiryDate")))
        _set(obj, changes, "transition_extended_until", _d(item.get("transitionExtendedUntil")))
        _set(obj, changes, "status", item.get("status"))
        _set(obj, changes, "basic_udi_dis", item.get("basicUdiDis"))
    obj.source = "EUDAMED"
    obj.updated_at = utcnow()
    return key, changes


def sync(db: Session, entity: str, user: User, criteria: dict | None = None) -> dict:
    entities = ENTITIES if entity in (None, "ALL") else (entity,)
    pulled = updated = 0
    message_ids: list[str] = []
    changed: list[dict] = []
    for ent in entities:
        resp = gateway.masterdata_pull(ent, criteria)
        if resp.get("messageId"):
            message_ids.append(resp["messageId"])
        for item in resp.get("items") or []:
            pulled += 1
            key, changes = _apply(db, ent, item)
            if changes:
                updated += 1
                changed.append({"entity": ent, "key": key, "changes": changes})
    db.flush()
    audit.record(db, "MASTERDATA_SYNC", "masterdata", entity, actor=user.user_id, actor_type="USER", actor_role=user.primary_role(),
                 payload={"entity": entity, "pulled": pulled, "updated": updated, "message_ids": message_ids, "changes": changed[:50]})
    # Art. 31/29 MDR: registered data must be updated within 30 days after a change
    if any(c["entity"] in ("ACTOR", "DEVICE") and c["changes"][0]["field"] != "*" for c in changed):
        deadlines.create_deadline(db, None, "MASTERDATA_UPDATE", "EU", utcnow(), actor=user.user_id)
    return {"entity": entity, "pulled": pulled, "updated": updated, "messageIds": message_ids, "syncedAt": utcnow().isoformat(),
            "changes": changed}
