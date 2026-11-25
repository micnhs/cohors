"""Versioned literature search profiles per product (from master data + risk management file, editable by Admin)."""
from __future__ import annotations

from sqlalchemy import select, true
from sqlalchemy.orm import Session

from .. import audit
from ..models import Actor, DeviceMaster
from .literature_sources import SOURCES, Query
from .models import LiteratureProfile

# Device type synonyms (EN, as indexed by PubMed/Europe PMC) and hazard terms per device family. Hazards mirror the
# risk management file (agents/tools.RISK_MANAGEMENT) in the terms used in the literature.
FAMILY_DEFAULTS: dict[str, dict] = {
    "Heart Valve": {"device_terms": ["transcatheter aortic valve", "TAVI", "TAVR"],
                    "hazard_terms": ["valve thrombosis", "leaflet thrombosis", "valve migration", "paravalvular leak"]},
    "Stent": {"device_terms": ["drug-eluting stent", "coronary stent"],
              "hazard_terms": ["stent thrombosis", "stent fracture", "in-stent restenosis"]},
    "Hip": {"device_terms": ["total hip arthroplasty", "hip prosthesis", "femoral stem"],
            "hazard_terms": ["stem fracture", "aseptic loosening", "periprosthetic fracture"]},
    "Knee": {"device_terms": ["total knee arthroplasty", "knee prosthesis"],
             "hazard_terms": ["tibial debonding", "aseptic loosening", "instability", "revision"]},
    "Spine": {"device_terms": ["cervical disc arthroplasty", "cervical disc prosthesis"],
              "hazard_terms": ["disc migration", "prosthesis migration", "heterotopic ossification", "subsidence"]},
    "ICD": {"device_terms": ["implantable cardioverter defibrillator", "implantable cardioverter-defibrillator"],
            "hazard_terms": ["battery depletion", "premature battery depletion", "oversensing", "inappropriate shock"]},
}


def profile_view(p: LiteratureProfile) -> dict:
    return {"profileKey": p.profile_key, "version": p.version, "isCurrent": p.is_current, "active": p.active, "name": p.name,
            "deviceId": str(p.device_id) if p.device_id else None, "deviceFamily": p.device_family, "emdnCode": p.emdn_code,
            "tradeNames": p.trade_names or [], "manufacturer": p.manufacturer, "deviceTerms": p.device_terms or [],
            "hazardTerms": p.hazard_terms or [], "sources": p.sources or list(SOURCES), "changeNote": p.change_note,
            "createdBy": p.created_by, "createdAt": p.created_at.isoformat() if p.created_at else None}


def current_profiles(db: Session, active_only: bool = False) -> list[LiteratureProfile]:
    q = select(LiteratureProfile).where(LiteratureProfile.is_current == true()).order_by(LiteratureProfile.name)
    rows = list(db.scalars(q))
    return [p for p in rows if p.active] if active_only else rows


def get_profile(db: Session, key: str, version: int | None = None) -> LiteratureProfile | None:
    q = select(LiteratureProfile).where(LiteratureProfile.profile_key == key)
    q = q.where(LiteratureProfile.version == version) if version else q.where(LiteratureProfile.is_current == true())
    return db.scalars(q).first()


def history(db: Session, key: str) -> list[LiteratureProfile]:
    return list(db.scalars(select(LiteratureProfile).where(LiteratureProfile.profile_key == key)
                           .order_by(LiteratureProfile.version.desc())))


def _clean_list(v) -> list[str]:
    out = []
    for x in v or []:
        x = str(x).strip()
        if x and x.lower() not in {o.lower() for o in out}:
            out.append(x[:120])
    return out[:30]


def save_profile(db: Session, key: str, data: dict, *, actor: str, actor_role: str | None = None,
                 change_note: str | None = None) -> LiteratureProfile:
    """New version of a profile (previous version stays for traceability, ``is_current=False``)."""
    old = get_profile(db, key)
    base = profile_view(old) if old else {}
    merged = {**base, **{k: v for k, v in data.items() if v is not None}}
    sources = [s for s in _clean_list(merged.get("sources")) if s.upper() in SOURCES] or list(SOURCES)
    if old:
        old.is_current = False
        db.flush()
    p = LiteratureProfile(
        profile_key=key[:60], version=(old.version + 1) if old else 1, is_current=True, active=bool(merged.get("active", True)),
        name=(merged.get("name") or key)[:200], device_id=old.device_id if old else data.get("device_id"),
        device_family=merged.get("deviceFamily") or merged.get("device_family"),
        emdn_code=merged.get("emdnCode") or merged.get("emdn_code"),
        trade_names=_clean_list(merged.get("tradeNames") or merged.get("trade_names")),
        manufacturer=merged.get("manufacturer"), device_terms=_clean_list(merged.get("deviceTerms") or merged.get("device_terms")),
        hazard_terms=_clean_list(merged.get("hazardTerms") or merged.get("hazard_terms")),
        sources=[s.upper() for s in sources], change_note=(change_note or ("Initial aus Stammdaten" if not old else None)),
        created_by=actor)
    db.add(p)
    db.flush()
    audit.record(db, "LITERATURE_PROFILE_SAVED", "literature_profile", p.profile_row_id, actor=actor,
                 actor_type="USER" if actor_role else "SYSTEM", actor_role=actor_role, to_status=f"v{p.version}",
                 payload={"profile_key": p.profile_key, "version": p.version, "previous_version": old.version if old else None,
                          "change_note": p.change_note, "profile": profile_view(p)})
    return p


def ensure_default_profiles(db: Session, actor: str = "system") -> list[LiteratureProfile]:
    """One profile per device family of the own portfolio (trade names, manufacturer, EMDN, synonyms, hazards)."""
    existing = {p.profile_key for p in db.scalars(select(LiteratureProfile))}
    created = []
    families: dict[str, list[DeviceMaster]] = {}
    for d in db.scalars(select(DeviceMaster).order_by(DeviceMaster.trade_name)):
        families.setdefault(d.device_family, []).append(d)
    for fam, devices in families.items():
        key = f"family-{fam.lower().replace(' ', '-')}"
        if key in existing:
            continue
        names = []
        for d in devices:
            n = d.trade_name.split("(")[0].strip()
            if n and n not in names:
                names.append(n)
        actor_row = db.get(Actor, devices[0].actor_id) if devices[0].actor_id else None
        defaults = FAMILY_DEFAULTS.get(fam, {"device_terms": [fam.lower()], "hazard_terms": []})
        created.append(save_profile(db, key, {
            "name": f"{' / '.join(names)} ({fam})", "device_family": fam, "emdn_code": devices[0].emdn_code,
            "trade_names": names, "manufacturer": actor_row.name if actor_row else None, "device_id": devices[0].device_id,
            "device_terms": defaults["device_terms"], "hazard_terms": defaults["hazard_terms"], "sources": list(SOURCES)},
            actor=actor))
    return created


def queries_for(p: LiteratureProfile) -> list[Query]:
    """OWN: trade names (+ manufacturer) without hazard restriction; CLASS: device type AND hazard terms."""
    out = []
    own = list(p.trade_names or [])
    if own:
        out.append(Query(terms=own, kind="OWN"))
    if p.device_terms:
        out.append(Query(terms=list(p.device_terms), hazards=list(p.hazard_terms or []) or None, kind="CLASS"))
    return out
