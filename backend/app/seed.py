"""Idempotent seed of fictional master data, exposure (per lot/market/quarter) and 8 quarters of historical signals.

All data is fictional (manufacturer SRN IE-MF-000012345). Historical signal counts are fixed lists (no randomness),
dates are relative to the current quarter so the demo baselines always line up with "now".
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m
from .config import get_settings
from .stats import previous_quarters, quarter_bounds, quarter_of

SEED_DIR = Path(__file__).parent / "seed_data"
MARKET_SHARE = {"EU": 0.70, "IE": 0.05, "GB": 0.20, "NI": 0.05}
MARKET_COUNTRY = {"EU": "DE", "IE": "IE", "GB": "GB", "NI": "NI"}

# Historical (baseline) signal counts for the 8 quarters before the current one, oldest first, plus the
# number already seeded in the current quarter. (family, imdrf_code, serious, source, narrative)
HISTORY = [
    ("Hip", "A0103", False, "HOSPITAL", "Aseptische Lockerung des Hüftschafts in Verlaufskontrolle, Beobachtung.",
     [2, 1, 3, 2, 2, 1, 2, 3], 1),
    ("Hip", "A040101", True, "HOSPITAL", "Schaftfraktur, Revisionsoperation erforderlich.", [0, 1, 0, 0, 1, 0, 0, 1], 0),
    ("Knee", "E2330", False, "PATIENT", "Anhaltende Knieschmerzen nach TKA, keine Revision.", [3, 4, 3, 2, 4, 3, 3, 4], 1),
    ("Knee", "E1615", True, "HOSPITAL", "Instabilität des Kniegelenks, Revision mit Inlaywechsel.", [1, 0, 1, 1, 0, 1, 1, 0], 0),
    ("ICD", "A070504", True, "HOSPITAL", "Vorzeitige Batterieerschöpfung, elektiver Aggregatwechsel.", [0, 1, 0, 0, 1, 0, 0, 0], 0),
    ("ICD", "A070909", False, "HOSPITAL", "Oversensing ohne inadäquate Therapie, Umprogrammierung.", [1, 1, 0, 2, 1, 1, 0, 1], 0),
    ("Stent", "E0514", True, "HOSPITAL", "Späte Stentthrombose, PCI erforderlich.", [1, 1, 2, 1, 1, 0, 1, 1], 0),
    ("Stent", "A24", False, "HOSPITAL", "In-Stent-Restenose ohne akute Symptomatik.", [4, 5, 3, 4, 4, 5, 3, 4], 2),
    ("Heart Valve", "E0514", True, "HOSPITAL", "Subklinische Klappenthrombose, Antikoagulation eingeleitet.", [1, 0, 1, 1, 0, 1, 1, 0], 0),
    ("Heart Valve", "A24", False, "HOSPITAL", "Leichte paravalvuläre Leckage ohne klinische Relevanz.", [3, 2, 3, 4, 2, 3, 3, 2], 1),
    ("Spine", "A010402", False, "HOSPITAL", "Geringe Migration der Bandscheibenprothese radiologisch, asymptomatisch.", [0, 1, 0, 1, 0, 0, 1, 0], 0),
]


def _load(name: str):
    return json.loads((SEED_DIR / f"{name}.json").read_text(encoding="utf-8"))


def _d(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _stable_uuid(*parts: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, "pms-pilot:" + ":".join(parts))


def current_quarter(today: date | None = None) -> str:
    return quarter_of(today or datetime.now(timezone.utc).date())


def seed_quarters(today: date | None = None) -> list[str]:
    cur = current_quarter(today)
    return previous_quarters(cur, 8) + [cur]


def is_seeded(db: Session) -> bool:
    return db.scalar(select(m.Actor).where(m.Actor.srn == "IE-MF-000012345")) is not None


def seed(db: Session, today: date | None = None, force: bool = False) -> dict:
    if is_seeded(db) and not force:
        return {"seeded": False, "reason": "already seeded"}
    settings = get_settings()
    counts: dict[str, int] = {}

    actors = {}
    for a in _load("actors"):
        actors[a["srn"]] = m.Actor(actor_id=_stable_uuid("actor", a["srn"]), **a)
        db.add(actors[a["srn"]])
    mf = actors["IE-MF-000012345"]
    counts["actor"] = len(actors)

    certs = {}
    ref_day = today or datetime.now(timezone.utc).date()
    for c in _load("certificates"):
        valid_until = _d(c.get("valid_until"))
        if c.get("valid_until_days_from_today") is not None:
            valid_until = ref_day + timedelta(days=c["valid_until_days_from_today"])
        certs[c["certificate_number"]] = m.Certificate(
            certificate_id=_stable_uuid("cert", c["certificate_number"]),
            nb_number=c["nb_number"], nb_name=c["nb_name"], certificate_number=c["certificate_number"],
            certificate_type=c["certificate_type"], valid_from=_d(c["valid_from"]), valid_until=valid_until,
            transition_extended_until=_d(c.get("transition_extended_until")),
            status=c["status"], basic_udi_dis=c["basic_udi_dis"], actor_id=mf.actor_id,
        )
        db.add(certs[c["certificate_number"]])
    counts["certificate"] = len(certs)

    for row in _load("imdrf_codes"):
        db.add(m.ImdrfCode(**row))
    for ind in _load("pms_plan_indicators"):
        db.add(m.PmsPlanIndicator(indicator_id=_stable_uuid("ind", ind["code"]), plan_version=settings.pms_plan_version,
                                  observation_window="QUARTER", baseline_quarters=8, **ind))
    db.flush()

    quarters = seed_quarters(today)
    lots_by_family: dict[str, list[m.Lot]] = {}
    devices_by_family: dict[str, m.DeviceMaster] = {}
    n_exp = 0
    for dev in _load("devices"):
        d = m.DeviceMaster(
            device_id=_stable_uuid("device", dev["udi_di"]), basic_udi_di=dev["basic_udi_di"], udi_di=dev["udi_di"],
            trade_name=dev["trade_name"], model=dev["model"], device_family=dev["device_family"], risk_class="III",
            markets=list(MARKET_SHARE), emdn_code=dev["emdn_code"], psr_agreements=dev["psr_agreements"],
            keywords=dev["keywords"], actor_id=mf.actor_id, certificate_id=certs[dev["certificate"]].certificate_id,
            legacy_flag=bool(dev.get("legacy")),
        )
        db.add(d)
        if not d.legacy_flag:
            devices_by_family.setdefault(d.device_family, d)
        lots = []
        for lot in dev["lots"]:
            lo = m.Lot(lot_id=_stable_uuid("lot", lot["lot_number"]), device_id=d.device_id, lot_number=lot["lot_number"],
                       udi_pi=f"(10){lot['lot_number']}", manufacturing_date=_d(lot["manufacturing_date"]))
            db.add(lo)
            lots.append(lo)
        if d.legacy_flag:
            continue
        lots_by_family[d.device_family] = lots
        per_lot = dev["quarterly_implants"] / len(lots)
        for qi, q in enumerate(quarters):
            start, end = quarter_bounds(q)
            growth = 1 + 0.01 * qi  # mild, deterministic volume growth
            for lo in lots:
                for market, share in MARKET_SHARE.items():
                    implanted = round(per_lot * share * growth)
                    db.add(m.LotExposure(exposure_id=_stable_uuid("exp", lo.lot_number, market, q), lot_id=lo.lot_id,
                                         market=market, period_start=start, period_end=end - timedelta(days=1),
                                         units_sold=round(implanted * 1.08), units_implanted=implanted))
                    n_exp += 1
    counts["device_master"] = len(_load("devices"))
    counts["lot_exposure"] = n_exp
    db.flush()

    n_hist = 0
    markets = list(MARKET_SHARE)
    for family, code, serious, source, text, baseline, current in HISTORY:
        dev = devices_by_family[family]
        lots = lots_by_family[family]
        for qi, q in enumerate(quarters):
            n = baseline[qi] if qi < 8 else current
            start, end = quarter_bounds(q)
            span = (min(end, (today or datetime.now(timezone.utc).date()) + timedelta(days=1)) - start).days or 1
            for k in range(n):
                event = start + timedelta(days=(k * 17 + qi * 5) % max(span - 3, 1))
                market = markets[(k + qi) % len(markets)]
                lot = lots[(k + qi) % len(lots)]
                ref = f"HIST-{family[:3].upper()}-{code}-{q}-{k + 1}"
                db.add(m.Signal(
                    signal_id=_stable_uuid("hist", ref), external_ref=ref, source=source,
                    reporter_type="HCP" if source == "HOSPITAL" else "PATIENT",
                    title=f"[Historisch] {dev.trade_name}: {text[:60]}", narrative=text,
                    awareness_date=datetime.combine(event + timedelta(days=2), datetime.min.time(), timezone.utc),
                    event_date=event, jurisdiction=market, country=MARKET_COUNTRY[market], device_id=dev.device_id,
                    lot_id=lot.lot_id, imdrf_code=code, is_serious=serious,
                    dedup_key=hashlib.sha256(ref.encode()).hexdigest(), is_historical=True, status="ARCHIVED",
                    extracted_fields={"device_family": family, "lot_number": lot.lot_number, "imdrf_code": code},
                ))
                n_hist += 1
    counts["historical_signal"] = n_hist
    db.flush()
    from .technical.seed import seed_technical

    counts.update(seed_technical(db))
    db.commit()
    return {"seeded": True, "counts": counts, "quarters": quarters}


def export(target: Path) -> None:
    """Write the seed master data (+ generated exposure/historical summary) to ``samples/seed``."""
    target.mkdir(parents=True, exist_ok=True)
    for name in ("actors", "certificates", "devices", "pms_plan_indicators", "imdrf_codes"):
        (target / f"{name}.json").write_text((SEED_DIR / f"{name}.json").read_text(encoding="utf-8"), encoding="utf-8")
    quarters = seed_quarters()
    hist = [{"device_family": f, "imdrf_code": c, "is_serious": s, "source": src, "narrative": t,
             "counts_per_quarter": dict(zip(quarters, b + [cur]))} for f, c, s, src, t, b, cur in HISTORY]
    (target / "historical_signals_profile.json").write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")
    exposure = {dev["trade_name"]: {"device_family": dev["device_family"], "implants_per_quarter_total": dev["quarterly_implants"],
                                     "market_share": MARKET_SHARE, "lots": [lo["lot_number"] for lo in dev["lots"]]}
                for dev in _load("devices")}
    (target / "exposure_profile.json").write_text(json.dumps(exposure, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":  # python -m app.seed [--export ../samples/seed]
    import sys

    from .database import init_db, session_scope

    if "--export" in sys.argv:
        export(Path(sys.argv[sys.argv.index("--export") + 1]))
        print("exported")
    else:
        init_db()
        with session_scope() as s:
            print(seed(s, force="--force" in sys.argv))
