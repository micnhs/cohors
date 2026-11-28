"""EUDAMED master-data sync via the official public data API (no scraping of the EUDAMED website).

API facts (verified, see docs/connectors-fsn-eudamed-literature.md):
* ``GET {base}/actors`` and ``GET {base}/udi`` (+ ``/reference``), ``api-version=v1.0`` and ``format=json`` required,
  no auth, max. 1000 rows per call, ``nextLink`` (``$after``) for paging.
* Unknown parameters -> HTTP 400/500. That is an ERROR, never "no rows".
* There is no certificates endpoint and no FSN/vigilance data. The Art. 120 MDR legacy check therefore combines the
  remote device data (legislation, market status) with the local certificate data.
* Actor rows contain personal data (PRRC name, email, phone, address) -> stripped before anything is stored.
* Production ``/udi`` currently answers 404 -> automatic fallback to the acceptance (tst) API, reported in the run.

Deltas are review items (``masterdata_delta``): nothing is overwritten silently. Accepting an *applicable* delta writes
the EUDAMED value into the local master data and records the before/after in the ledger.
"""
from __future__ import annotations

import hashlib
import logging
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..models import Actor, Certificate, DeviceMaster, utcnow
from .http import PoliteClient
from .models import MasterdataDelta
from .runs import finish_run, start_run
from .settings import connector_settings

log = logging.getLogger(__name__)

PII_FIELDS = {"ACT_EMAIL", "ACT_TELEPHONE", "PRRC_FIRST_NAME", "PRRC_FAMILY_NAME", "ACT_ADDR_BUILDING_NUMBER",
              "ACT_ADDR_STREET_NAME", "ACT_ADDR_POST_BOX", "ACT_ADDR_POSTAL_ZONE", "ACT_ADDR_CITY_NAME", "EUROPEAN_VAT_NUMBER",
              "PRRC_EMAIL", "PRRC_TELEPHONE", "CONTACT_EMAIL", "CONTACT_PHONE"}
PII_MARKERS = ("EMAIL", "TELEPHONE", "PHONE", "PRRC", "FIRST_NAME", "FAMILY_NAME", "STREET", "POSTAL", "POST_BOX", "BUILDING")
RISK_CLASS = {-10: "III", -205: "IIb", -204: "IIa", -203: "I", -154: "AIMD"}
LEGISLATION = {-197: "MDR", -53: "MDD", -54: "AIMDD", -198: "IVDR", -55: "IVDD"}
DEVICE_STATUS = {-11: "ON_THE_MARKET", -12: "NO_LONGER_PLACED", -790: "NOT_INTENDED_FOR_EU"}
EXPIRY_WARNING_DAYS = 90
UDI_FIELDS = "PRIMARY_DI,BASIC_UDI,TRADE_NAME,REFERENCE,RISK_CLASS_ID,APPLICABLE_LEGISLATION_ID,DEVICE_STATUS_TYPE_ID,STATUS_ID,MF_SRN,MF_NAME,NOMENCLATURE_CODE,IMPLANTABLE,LATEST_VERSION,VERSION_NUMBER"


class EudamedApiError(RuntimeError):
    pass


def strip_pii(row: dict) -> dict:
    return {k: v for k, v in row.items() if k not in PII_FIELDS and not any(m in k.upper() for m in PII_MARKERS)}


class EudamedClient:
    def __init__(self, client: PoliteClient):
        s = connector_settings()
        self.client, self.base, self.fallback, self.version = client, s.eudamed_api_base, s.eudamed_api_fallback, s.eudamed_api_version
        self.notes: list[str] = []
        self.used_bases: dict[str, str] = {}

    def _get(self, base: str, path: str, params: dict) -> dict:
        r = self.client.get(f"{base}{path}", params={"api-version": self.version, "format": "json", **params},
                            accept="application/json")
        if r.status_code == 404:
            raise FileNotFoundError(f"{base}{path}: HTTP 404")
        if r.status_code >= 400:
            raise EudamedApiError(f"{base}{path} {params}: HTTP {r.status_code} {r.text[:200]}")
        try:
            return r.json()
        except ValueError as exc:
            raise EudamedApiError(f"{base}{path}: keine JSON-Antwort") from exc

    def query(self, path: str, params: dict, max_pages: int = 5) -> list[dict]:
        bases = [self.base] + ([self.fallback] if self.fallback and self.fallback != self.base else [])
        last: Exception | None = None
        for base in bases:
            try:
                rows, p = [], dict(params)
                for _ in range(max_pages):
                    data = self._get(base, path, p)
                    rows += data.get("value") or []
                    nxt = data.get("nextLink") or data.get("@odata.nextLink")
                    after = None
                    if nxt and "$after=" in nxt:
                        after = nxt.split("$after=", 1)[1].split("&", 1)[0]
                    if not after:
                        break
                    p = {**params, "$after": after}
                if base != self.base:
                    self.notes.append(f"{path}: Produktiv-API antwortet 404 – Fallback auf {base}")
                self.used_bases[path] = base
                return [strip_pii(r) for r in rows]
            except FileNotFoundError as exc:
                last = exc
                continue
        raise EudamedApiError(str(last))


def _fp(*parts) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:64]


def _num(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def compute_deltas(db: Session, actors: list[dict], udis: list[dict], today: date, srn: str) -> list[dict]:
    """Pure comparison -> list of delta dicts (not yet persisted)."""
    out: list[dict] = []

    def add(entity, key, field, local, remote, severity, rule, message, *, local_id=None, applicable=False, snapshot=None):
        out.append({"entity": entity, "local_key": key, "local_id": local_id, "field": field,
                    "local_value": None if local is None else str(local)[:500],
                    "remote_value": None if remote is None else str(remote)[:500], "severity": severity, "rule": rule,
                    "message": message, "applicable": applicable, "remote_snapshot": snapshot})

    # ---- actor
    local_actor = db.scalar(select(Actor).where(Actor.srn == srn))
    remote_actor = next((a for a in actors if a.get("ACTOR_ID") == srn), None)
    if not remote_actor:
        add("ACTOR", srn, "registration", "vorhanden", None, "WARNING", "ACTOR_NOT_IN_EUDAMED",
            f"Hersteller-SRN {srn} ist in den öffentlichen EUDAMED-Daten nicht auffindbar.", local_id=local_actor and local_actor.actor_id)
    elif local_actor:
        if (remote_actor.get("NAME") or "").strip() and remote_actor["NAME"].strip() != local_actor.name:
            add("ACTOR", srn, "name", local_actor.name, remote_actor["NAME"].strip(), "INFO", "ACTOR_NAME",
                "Name des Wirtschaftsakteurs weicht von EUDAMED ab.", local_id=local_actor.actor_id, applicable=True, snapshot=remote_actor)
        rstatus = (remote_actor.get("STATUS") or "").upper()
        if rstatus and rstatus != (local_actor.status or "").upper():
            add("ACTOR", srn, "status", local_actor.status, rstatus, "CRITICAL" if rstatus != "ACTIVE" else "WARNING",
                "ACTOR_STATUS", "Status des Wirtschaftsakteurs weicht von EUDAMED ab.", local_id=local_actor.actor_id,
                applicable=True, snapshot=remote_actor)
        rc = remote_actor.get("ACT_COUNTRY_ISO2_CODE")
        if rc and local_actor.country and rc != local_actor.country:
            add("ACTOR", srn, "country", local_actor.country, rc, "WARNING", "ACTOR_COUNTRY",
                "Land des Wirtschaftsakteurs weicht ab.", local_id=local_actor.actor_id, applicable=True, snapshot=remote_actor)

    # ---- devices
    by_di = {(u.get("PRIMARY_DI") or "").strip(): u for u in udis if u.get("PRIMARY_DI")}
    local_devices = list(db.scalars(select(DeviceMaster)))
    certs = {c.certificate_id: c for c in db.scalars(select(Certificate))}
    for d in local_devices:
        u = by_di.get(d.udi_di)
        legacy_remote = None
        if not u:
            if d.registered_in_eudamed:
                add("DEVICE", d.udi_di, "registered_in_eudamed", True, False, "WARNING", "DEVICE_NOT_IN_EUDAMED",
                    f"{d.trade_name}: UDI-DI lokal als registriert markiert, in EUDAMED nicht gefunden.", local_id=d.device_id,
                    applicable=True)
        else:
            snap = {k: u.get(k) for k in UDI_FIELDS.split(",")}
            if not d.registered_in_eudamed:
                add("DEVICE", d.udi_di, "registered_in_eudamed", False, True, "INFO", "DEVICE_REGISTERED",
                    f"{d.trade_name}: in EUDAMED registriert.", local_id=d.device_id, applicable=True, snapshot=snap)
            if (u.get("TRADE_NAME") or "").strip() and u["TRADE_NAME"].strip() != d.trade_name:
                add("DEVICE", d.udi_di, "trade_name", d.trade_name, u["TRADE_NAME"].strip(), "INFO", "DEVICE_TRADE_NAME",
                    "Handelsname weicht von EUDAMED ab.", local_id=d.device_id, applicable=True, snapshot=snap)
            if (u.get("BASIC_UDI") or "").strip() and u["BASIC_UDI"].strip() != d.basic_udi_di:
                add("DEVICE", d.udi_di, "basic_udi_di", d.basic_udi_di, u["BASIC_UDI"].strip(), "WARNING", "DEVICE_BASIC_UDI",
                    "Basic UDI-DI weicht von EUDAMED ab.", local_id=d.device_id, applicable=True, snapshot=snap)
            rc = RISK_CLASS.get(_num(u.get("RISK_CLASS_ID")))
            if rc and rc != d.risk_class:
                add("DEVICE", d.udi_di, "risk_class", d.risk_class, rc, "CRITICAL", "DEVICE_RISK_CLASS",
                    "Risikoklasse weicht von EUDAMED ab.", local_id=d.device_id, applicable=True, snapshot=snap)
            leg = LEGISLATION.get(_num(u.get("APPLICABLE_LEGISLATION_ID")))
            legacy_remote = leg in ("MDD", "AIMDD") if leg else None
            if legacy_remote is not None and legacy_remote != bool(d.legacy_flag):
                add("DEVICE", d.udi_di, "legacy_flag", d.legacy_flag, legacy_remote, "CRITICAL", "ART120_LEGISLATION",
                    f"Rechtsgrundlage in EUDAMED {leg}, lokal {'Legacy' if d.legacy_flag else 'MDR'} – Art.-120-Einstufung prüfen.",
                    local_id=d.device_id, applicable=True, snapshot=snap)
            st = DEVICE_STATUS.get(_num(u.get("DEVICE_STATUS_TYPE_ID")))
            if st and st != "ON_THE_MARKET":
                add("DEVICE", d.udi_di, "market_status", "ON_THE_MARKET", st, "WARNING", "DEVICE_MARKET_STATUS",
                    f"{d.trade_name}: EUDAMED-Marktstatus {st}.", local_id=d.device_id, snapshot=snap)
            if _num(u.get("STATUS_ID")) == -1307:
                add("DEVICE", d.udi_di, "udi_status", "Active", "Inactive", "WARNING", "DEVICE_UDI_INACTIVE",
                    f"{d.trade_name}: UDI-DI-Datensatz in EUDAMED inaktiv.", local_id=d.device_id, snapshot=snap)

        # ---- certificate / Art. 120 MDR (local certificates; the public API has no certificate endpoint)
        cert = certs.get(d.certificate_id)
        legacy = bool(d.legacy_flag) or bool(legacy_remote)
        if not cert:
            continue
        valid_until = cert.valid_until
        extended = cert.transition_extended_until
        on_market = not u or DEVICE_STATUS.get(_num(u.get("DEVICE_STATUS_TYPE_ID"))) in (None, "ON_THE_MARKET")
        if legacy:
            effective = max(x for x in (valid_until, extended) if x) if (valid_until or extended) else None
            if effective and effective < today and on_market:
                add("CERTIFICATE", cert.certificate_number, "art120_validity", effective.isoformat(),
                    "EUDAMED: weiter in Verkehr" if u else "kein EUDAMED-Datensatz", "CRITICAL", "ART120_CERT_EXPIRED",
                    f"{d.trade_name}: Legacy-Zertifikat {cert.certificate_number} abgelaufen ({effective}) ohne gültige "
                    f"Übergangsverlängerung nach Art. 120 Abs. 2 MDR / VO (EU) 2023/607.", local_id=cert.certificate_id)
            elif effective and effective <= today + timedelta(days=EXPIRY_WARNING_DAYS):
                add("CERTIFICATE", cert.certificate_number, "art120_validity", effective.isoformat(), None, "WARNING",
                    "ART120_CERT_EXPIRING", f"{d.trade_name}: Legacy-Zertifikat läuft am {effective} ab.", local_id=cert.certificate_id)
        elif valid_until and valid_until <= today + timedelta(days=EXPIRY_WARNING_DAYS):
            add("CERTIFICATE", cert.certificate_number, "valid_until", valid_until.isoformat(), None,
                "CRITICAL" if valid_until < today else "WARNING", "CERT_EXPIRED" if valid_until < today else "CERT_EXPIRING",
                f"{d.trade_name}: Zertifikat {cert.certificate_number} {'abgelaufen' if valid_until < today else 'läuft ab'} ({valid_until}).",
                local_id=cert.certificate_id)

    known = {d.udi_di for d in local_devices}
    for di, u in by_di.items():
        if di not in known and u.get("MF_SRN") == srn:
            add("DEVICE", di, "existence", None, u.get("TRADE_NAME"), "INFO", "DEVICE_ONLY_IN_EUDAMED",
                f"UDI-DI {di} ({u.get('TRADE_NAME')}) ist in EUDAMED registriert, lokal unbekannt.",
                snapshot={k: u.get(k) for k in UDI_FIELDS.split(",")})
    return out


def run_masterdata(db: Session, *, trigger: str = "SCHEDULE", actor: str = "system", today: date | None = None,
                   srn: str | None = None) -> dict:
    s = connector_settings()
    srn = srn or s.own_srn
    today = today or date.today()
    run = start_run(db, "MASTERDATA", "EUDAMED", trigger, actor, None)
    stats = {"actors": 0, "udi_rows": 0, "deltas_detected": 0, "deltas_new": 0, "deltas_resolved": 0, "requests": 0}
    with PoliteClient() as client:
        api = EudamedClient(client)
        try:
            actors = api.query("/actors", {"ACTOR_ID": srn}, max_pages=1)
            udis = api.query("/udi", {"MF_SRN": srn})
        except Exception as exc:  # noqa: BLE001
            stats["requests"] = client.requests
            finish_run(db, run, "FAILED", stats, f"{type(exc).__name__}: {exc}", None, actor)
            db.commit()
            return {"source": "EUDAMED", "status": "FAILED", "stats": stats, "error": str(exc), "runId": str(run.run_id)}
        stats["requests"] = client.requests
    stats.update(actors=len(actors), udi_rows=len(udis), api_bases=api.used_bases, notes=api.notes,
                 certificates="lokal (öffentliche EUDAMED-API bietet keine Zertifikatsdaten)")
    deltas = compute_deltas(db, actors, udis, today, srn)
    stats["deltas_detected"] = len(deltas)
    seen = set()
    for d in deltas:
        fp = _fp(d["entity"], d["local_key"], d["field"], d["remote_value"], d["rule"])
        seen.add(fp)
        existing = db.scalar(select(MasterdataDelta).where(MasterdataDelta.fingerprint == fp))
        if existing:
            existing.last_seen_at = utcnow()
            if existing.status == "RESOLVED":
                existing.status = "OPEN"
            continue
        row = MasterdataDelta(**d, fingerprint=fp, run_id=run.run_id)
        db.add(row)
        db.flush()
        stats["deltas_new"] += 1
        audit.record(db, "MASTERDATA_DELTA_DETECTED", "masterdata_delta", row.delta_id, actor=actor, actor_type="SYSTEM",
                     payload={k: d[k] for k in ("entity", "local_key", "field", "local_value", "remote_value", "severity", "rule")})
    for old in db.scalars(select(MasterdataDelta).where(MasterdataDelta.status == "OPEN")):
        if old.fingerprint not in seen:
            old.status = "RESOLVED"
            stats["deltas_resolved"] += 1
            audit.record(db, "MASTERDATA_DELTA_RESOLVED", "masterdata_delta", old.delta_id, actor=actor, actor_type="SYSTEM",
                         from_status="OPEN", to_status="RESOLVED", payload={"reason": "nicht mehr festgestellt"})
    status = "OK" if not api.notes else "PARTIAL"
    finish_run(db, run, status, stats, "; ".join(api.notes) or None, None, actor)
    db.commit()
    return {"source": "EUDAMED", "status": status, "stats": stats, "error": None, "runId": str(run.run_id)}


APPLY = {("DEVICE", "trade_name"): ("trade_name", str), ("DEVICE", "basic_udi_di"): ("basic_udi_di", str),
         ("DEVICE", "risk_class"): ("risk_class", str), ("DEVICE", "legacy_flag"): ("legacy_flag", lambda v: v == "True"),
         ("DEVICE", "registered_in_eudamed"): ("registered_in_eudamed", lambda v: v == "True"),
         ("ACTOR", "name"): ("name", str), ("ACTOR", "status"): ("status", str), ("ACTOR", "country"): ("country", str)}


def decide(db: Session, delta: MasterdataDelta, *, accept: bool, comment: str | None, actor: str, actor_role: str | None) -> MasterdataDelta:
    if delta.status not in ("OPEN",):
        raise ValueError(f"Delta ist bereits {delta.status}")
    applied = None
    if accept and delta.applicable and (delta.entity, delta.field) in APPLY:
        attr, conv = APPLY[(delta.entity, delta.field)]
        model = DeviceMaster if delta.entity == "DEVICE" else Actor
        obj = db.get(model, delta.local_id) if delta.local_id else None
        if obj is None:
            raise ValueError("Lokaler Stammdatensatz nicht gefunden")
        before = getattr(obj, attr)
        setattr(obj, attr, conv(delta.remote_value))
        obj.source = "EUDAMED"
        obj.updated_at = utcnow()
        applied = {"field": attr, "before": before, "after": getattr(obj, attr)}
    delta.status = "ACCEPTED" if accept else "REJECTED"
    delta.decided_by, delta.decided_at, delta.decision_comment = actor, utcnow(), comment
    audit.record(db, "MASTERDATA_DELTA_ACCEPTED" if accept else "MASTERDATA_DELTA_REJECTED", "masterdata_delta",
                 delta.delta_id, actor=actor, actor_type="USER", actor_role=actor_role, from_status="OPEN",
                 to_status=delta.status, justification=comment,
                 payload={"entity": delta.entity, "local_key": delta.local_key, "field": delta.field, "rule": delta.rule,
                          "remote_value": delta.remote_value, "applied": applied})
    return delta
