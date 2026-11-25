"""Idempotent seeding of the product database from app/seed_data/technical_data.json (fictional demo data)."""
from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m
from . import models as t

log = logging.getLogger(__name__)
SEED_FILE = Path(__file__).resolve().parent.parent / "seed_data" / "technical_data.json"


def _id(*parts: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, "cohors-technical:" + ":".join(parts))


def _imdrf(value: str | None) -> list[str]:
    return [c.strip() for c in (value or "").replace(",", "/").split("/") if c.strip()]


def _margin(r: dict) -> float | None:
    """Distance to the nearest limit as % of the tolerance band (nominal-to-limit band for one-sided limits)."""
    v, lo, hi, nom = r.get("value"), r.get("lower"), r.get("upper"), r.get("nominal")
    if not isinstance(v, (int, float)):
        return None
    if lo is not None and hi is not None and hi > lo:
        return round(100 * min(v - lo, hi - v) / (hi - lo), 1)
    ref = nom if isinstance(nom, (int, float)) else None
    if lo is not None:
        band = (ref - lo) if ref is not None and ref > lo else abs(lo) or 1.0
        return round(100 * (v - lo) / band, 1)
    if hi is not None:
        band = (hi - ref) if ref is not None and hi > ref else abs(hi) or 1.0
        return round(100 * (hi - v) / band, 1)
    return None


def load() -> dict:
    return json.loads(SEED_FILE.read_text(encoding="utf-8"))


def source_version() -> str:
    return hashlib.sha256(SEED_FILE.read_bytes()).hexdigest()[:16]


def seed_technical(db: Session) -> dict:
    """Create the product-database tables if missing and load the seed once (requires seeded devices/lots)."""
    t_tables = t.TABLES
    m.Base.metadata.create_all(db.connection(), tables=t_tables, checkfirst=True)
    if db.scalar(select(t.ProductTechnical.product_technical_id).limit(1)) is not None:
        return {"technical": "already seeded"}
    data = load()
    devices = {d.udi_di: d for d in db.scalars(select(m.DeviceMaster))}
    lots = {lo.lot_number: lo for lo in db.scalars(select(m.Lot))}
    if not devices:
        return {"technical": "skipped (no devices)"}
    version = source_version()
    counts = dict.fromkeys(("products", "specs", "components", "tests", "lots", "qa", "lot_components", "hazards", "documents"), 0)
    product_device: dict[str, uuid.UUID] = {}
    trade_device: dict[str, uuid.UUID] = {}
    for p in data["products"]:
        code = p["code"]
        devs = [devices[u] for u in p["udi_dis"] if u in devices]
        if not devs:
            continue
        primary = devs[0]
        product_device[code] = primary.device_id
        trade_device[primary.trade_name] = primary.device_id
        for i, dev in enumerate(devs):
            db.add(t.ProductTechnical(product_technical_id=_id("pt", dev.udi_di), device_id=dev.device_id, product_code=code,
                                      slug=p["slug"], is_primary=i == 0, summary=p.get("summary"),
                                      assembly=p.get("assembly"), interfaces=p.get("interfaces"), clinical=p.get("clinical"),
                                      construction_ref=p.get("construction_ref"), source_version=version))
            counts["products"] += 1
        did = primary.device_id
        for i, s in enumerate(p.get("spec") or []):
            db.add(t.ProductSpec(spec_id=_id("spec", code, str(i)), device_id=did, sort_order=i, attribute=s["attribute"],
                                 value=s["value"], unit=s.get("unit"), tolerance=s.get("tolerance"), source_doc=s.get("source")))
            counts["specs"] += 1
        comp_ids: dict[str, uuid.UUID] = {}
        for c in p.get("components") or []:  # parents precede children in the export
            cid = comp_ids[c["item"]] = _id("comp", code, c["item"])
            db.add(t.DesignComponent(component_id=cid, device_id=did, parent_id=comp_ids.get(c.get("parent") or ""),
                                     item_no=c["item"], name=c["name"], material=c.get("material"), standard=c.get("standard"),
                                     dimensions=c.get("dims"), supplier=c.get("supplier"), process=c.get("process"),
                                     lot_key=c.get("lot_key"), hazard_ids=c.get("hazards") or [], test_refs=c.get("tests") or [],
                                     source_doc=p.get("construction_ref")))
            counts["components"] += 1
        db.flush()
        for i, v in enumerate(p.get("tests") or []):
            db.add(t.VerificationTest(verification_id=_id("dv", code, str(i)), device_id=did, test_id=v["test_id"],
                                      title=v["title"], standard=v.get("standard"), n=v.get("n") if isinstance(v.get("n"), int) else None,
                                      n_text=v.get("n_text"), feature=v.get("feature") or v["title"], criterion=v.get("criterion"),
                                      measured=v.get("measured"), value_min=v.get("min"), value_mean=v.get("mean"),
                                      value_max=v.get("max"), value_sd=v.get("sd"), result=v.get("result"),
                                      report_ref=v.get("report_ref"), conclusion=v.get("conclusion")))
            counts["tests"] += 1
        for h in p.get("hazards") or []:
            db.add(t.RiskHazard(risk_hazard_id=_id("haz", h["id"]), device_id=did, hazard_id=h["id"], hazard=h["hazard"],
                                harm=h.get("harm"), imdrf_codes=_imdrf(h.get("imdrf")), severity=h.get("S"),
                                probability_before=h.get("P0"), probability_after=h.get("P1"),
                                expected_side_effect=bool(h.get("expected")), rate_per_1000_quarter=h.get("rate"),
                                sequence=h.get("seq"), controls=h.get("controls"), verification=h.get("verif"),
                                residual_risk=h.get("residual"), component_items=h.get("components") or [],
                                report_ref=h.get("report_ref")))
            counts["hazards"] += 1
        for lot_number, lo in (p.get("lots") or {}).items():
            lot = lots.get(lot_number)
            if lot is None:
                continue
            db.add(t.LotRelease(lot_release_id=_id("lr", lot_number), lot_id=lot.lot_id, record_ref=lo["record_ref"],
                                quantity=lo.get("qty"), release_date=date.fromisoformat(lo["release_date"]) if lo.get("release_date") else None,
                                legacy=bool(lo.get("legacy")), remarks=lo.get("remarks") or [], deviation_refs=lo.get("refs") or []))
            counts["lots"] += 1
            for i, r in enumerate(lo.get("results") or []):
                num = isinstance(r.get("value"), (int, float))
                db.add(t.LotQaRecord(qa_id=_id("qa", lot_number, str(i)), lot_id=lot.lot_id, sort_order=i, test_key=r.get("key"),
                                     test=r["test"], method=r.get("method"), n=r.get("n"),
                                     value=r["value"] if num else None, text_value=None if num else (str(r.get("value")) if r.get("value") is not None else None),
                                     lower_limit=r.get("lower"), upper_limit=r.get("upper"), nominal=r.get("nominal"), unit=r.get("unit"),
                                     status=r.get("status") or "INFO", margin_pct=_margin(r), record_ref=lo["record_ref"]))
                counts["qa"] += 1
            for i, c in enumerate(lo.get("components") or []):
                db.add(t.LotComponent(lot_component_id=_id("lc", lot_number, str(i)), lot_id=lot.lot_id,
                                      component_id=comp_ids.get(c.get("item") or ""), entry=c["entry"],
                                      component_lot=c.get("component_lot"), supplier=c.get("supplier")))
                counts["lot_components"] += 1
    for d in data.get("documents") or []:
        did = trade_device.get(d["product"])
        if did is None:
            continue
        lot = lots.get(d.get("lot") or "")
        db.add(t.TechnicalDocument(technical_document_id=_id("doc", d["docno"]), device_id=did, lot_id=lot.lot_id if lot else None,
                                   doc_no=d["docno"], doc_type=d["type"], title=d.get("title") or d["docno"], path=d["path"]))
        counts["documents"] += 1
    db.flush()
    log.info("technical product database seeded: %s", counts)
    return {"technical": counts}
