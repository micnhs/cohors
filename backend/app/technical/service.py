"""Read model + deterministic technical correlation for the product database (fictional demo data).

``technical_correlation`` links a signal (device/lot, IMDRF codes, narrative) to the technical file:
risk-file hazard -> affected BOM components (supplier, component lot) -> design-verification tests -> lot QA records
(NEAR_LIMIT / OOS) and deviation references (NCR/CAPA/change request/supplier change notice). It returns findings
with document citations and an attribution of the plausible root-cause domain (DESIGN / LOT / USE / UNDETERMINED).
The result is a *hypothesis for the human reviewer*, never a root-cause determination.
"""
from __future__ import annotations

import logging
import re
import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import models as m
from ..config import get_settings
from . import models as t

log = logging.getLogger(__name__)

TECH_DOC_TYPES = ("TECH_SPEC", "DESIGN_VERIFICATION", "RMF", "BATCH_RECORD", "PMS_PLAN", "IFU", "DESIGN_DESCRIPTION")
_WORD = re.compile(r"[a-zäöüß0-9][a-zäöüß0-9\-]{2,}")
_DV = re.compile(r"\b(DV-[A-Z]+-\d+|BIO-[A-Z]+-\d+)\b")

# narrative keywords -> hazard keywords in the risk file (DE/EN/FR), used in addition to IMDRF code matching
HAZARD_KEYWORDS: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
    (("thromb",), ("thromb",)),
    (("batter", "eri", "entlad", "depletion", "erschöpf", "pile"), ("batter",)),
    (("migration", "migrat", "dislok", "disloc", "embolisation", "verrutsch"), ("migration",)),
    (("bruch", "fraktur", "fracture", "rupture", "gebrochen"), ("bruch", "fraktur", "fracture")),
    (("lockerung", "loosening", "debond", "descellement", "osteolys"), ("lockerung", "debond", "osteolyse")),
    (("infekt", "infection"), ("infekt",)),
    (("leck", "paravalv", "leak"), ("leck", "paravalv")),
    (("sensing", "inadäquat", "inappropriate", "schock"), ("sensing", "schock")),
    (("verschleiß", "abrieb", "wear"), ("verschleiß", "abrieb")),
]
USE_KEYWORDS = ("bedienfehler", "anwendungsfehler", "user error", "off-label", "nicht leitliniengerecht", "falsche größe",
                "falsch dimensioniert", "malposition", "non-compliance", "nicht eingenommen", "abgesetzt", "sturz", "trauma",
                "fall ", "unfall", "gebrauchsanweisung nicht", "kein produktbezug", "nicht produktbezogen",
                "not device related", "not device-related", "hygiene", "asepsis", "aseptik")
# the technical file is German; map frequent English query terms so SQL fallback search finds them
SEARCH_SYNONYMS = {"battery": "batterie", "capacity": "kapazität", "fatigue": "ermüdung", "fracture": "bruch",
                   "stem": "schaft", "coating": "beschichtung", "thrombosis": "thrombose", "radial": "radialkraft",
                   "wear": "verschleiß", "leaflet": "segel", "release": "freigabe", "current": "strom",
                   "corrosion": "korrosion", "loosening": "lockerung", "infection": "infektion", "drug": "wirkstoff"}


def _uuid(v) -> uuid.UUID | None:
    if v in (None, ""):
        return None
    try:
        return v if isinstance(v, uuid.UUID) else uuid.UUID(str(v))
    except ValueError:
        return None


def _f(v):
    return None if v is None else round(float(v), 4)


# --------------------------------------------------------------------------------------------- resolution
def resolve_product(db: Session, product: str | None) -> tuple[t.ProductTechnical, m.DeviceMaster] | None:
    """Accepts device_id, UDI-DI, Basic UDI-DI, model, trade name, product code or slug (case-insensitive)."""
    if not product:
        return None
    key = str(product).strip()
    pt = None
    did = _uuid(key)
    if did:
        pt = db.scalar(select(t.ProductTechnical).where(t.ProductTechnical.device_id == did))
    if pt is None:
        low = key.lower()
        pt = db.scalar(select(t.ProductTechnical).where(or_(t.ProductTechnical.product_code == key.upper(),
                                                            t.ProductTechnical.slug == low)).order_by(t.ProductTechnical.is_primary.desc()))
    if pt is None:
        dev = db.scalar(select(m.DeviceMaster).where(or_(m.DeviceMaster.udi_di == key, m.DeviceMaster.basic_udi_di == key,
                                                         m.DeviceMaster.model == key)))
        if dev is None:
            for d in db.scalars(select(m.DeviceMaster).order_by(m.DeviceMaster.legacy_flag)):
                if d.trade_name.lower() == key.lower() or d.trade_name.lower() in key.lower():
                    dev = d
                    break
        if dev is not None:
            pt = db.scalar(select(t.ProductTechnical).where(t.ProductTechnical.device_id == dev.device_id))
    if pt is None:
        return None
    return pt, db.get(m.DeviceMaster, pt.device_id)


def _primary(db: Session, code: str) -> t.ProductTechnical:
    return db.scalar(select(t.ProductTechnical).where(t.ProductTechnical.product_code == code, t.ProductTechnical.is_primary == True))  # noqa: E712


def _docs(db: Session, device_id) -> dict[str, t.TechnicalDocument]:
    return {d.doc_no: d for d in db.scalars(select(t.TechnicalDocument).where(t.TechnicalDocument.device_id == device_id))}


def _cite(docs: dict, ref: str | None, detail: str | None = None) -> dict | None:
    if not ref:
        return None
    d = docs.get(ref)
    return {"docNo": ref, "title": d.title if d else ref, "docType": d.doc_type if d else None,
            "path": d.path if d else None, "detail": detail}


# --------------------------------------------------------------------------------------------- read model
def component_view(c: t.DesignComponent) -> dict:
    return {"componentId": str(c.component_id), "parentId": str(c.parent_id) if c.parent_id else None, "item": c.item_no,
            "name": c.name, "material": c.material, "standard": c.standard, "dimensions": c.dimensions,
            "supplier": c.supplier, "process": c.process, "lotKey": c.lot_key, "hazardIds": c.hazard_ids or [],
            "testRefs": c.test_refs or [], "sourceDoc": c.source_doc}


def qa_view(r: t.LotQaRecord) -> dict:
    return {"testKey": r.test_key, "test": r.test, "method": r.method, "n": r.n, "value": _f(r.value),
            "textValue": r.text_value, "lower": _f(r.lower_limit), "upper": _f(r.upper_limit), "nominal": _f(r.nominal),
            "unit": r.unit, "status": r.status, "marginPct": r.margin_pct, "recordRef": r.record_ref}


def lot_qa(db: Session, lot: str) -> dict | None:
    lo = db.scalar(select(m.Lot).where(m.Lot.lot_number == lot))
    if lo is None and _uuid(lot):
        lo = db.get(m.Lot, _uuid(lot))
    if lo is None:
        return None
    rel = db.scalar(select(t.LotRelease).where(t.LotRelease.lot_id == lo.lot_id))
    if rel is None:
        return None
    dev = db.get(m.DeviceMaster, lo.device_id)
    pt = db.scalar(select(t.ProductTechnical).where(t.ProductTechnical.device_id == lo.device_id))
    comps = {c.component_id: c for c in db.scalars(select(t.DesignComponent).where(
        t.DesignComponent.device_id == (_primary(db, pt.product_code).device_id if pt else lo.device_id)))}
    docs = _docs(db, _primary(db, pt.product_code).device_id) if pt else {}
    records = list(db.scalars(select(t.LotQaRecord).where(t.LotQaRecord.lot_id == lo.lot_id).order_by(t.LotQaRecord.sort_order)))
    lcs = list(db.scalars(select(t.LotComponent).where(t.LotComponent.lot_id == lo.lot_id)))
    doc = docs.get(rel.record_ref)
    return {
        "lotNumber": lo.lot_number, "lotId": str(lo.lot_id), "deviceId": str(lo.device_id),
        "tradeName": dev.trade_name if dev else None, "model": dev.model if dev else None,
        "productCode": pt.product_code if pt else None,
        "manufacturingDate": lo.manufacturing_date.isoformat() if lo.manufacturing_date else None,
        "releaseDate": rel.release_date.isoformat() if rel.release_date else None, "quantity": rel.quantity,
        "recordRef": rel.record_ref, "recordDocument": _cite(docs, rel.record_ref) if doc else None, "legacy": rel.legacy,
        "remarks": rel.remarks or [], "deviationRefs": rel.deviation_refs or [],
        "results": [qa_view(r) for r in records],
        "anomalies": [qa_view(r) for r in records if r.status in ("NEAR_LIMIT", "OOS")],
        "components": [{"entry": c.entry, "componentLot": c.component_lot, "supplier": c.supplier,
                        "item": comps[c.component_id].item_no if c.component_id in comps else None,
                        "component": comps[c.component_id].name if c.component_id in comps else None} for c in lcs],
        "disclaimer": "FIKTIV – nur für Demo/Test.",
    }


def product_technical(db: Session, product: str, lot: str | None = None) -> dict | None:
    hit = resolve_product(db, product)
    if hit is None:
        return None
    pt, dev = hit
    prim = _primary(db, pt.product_code) or pt
    did = prim.device_id
    variants = [db.get(m.DeviceMaster, p.device_id) for p in db.scalars(
        select(t.ProductTechnical).where(t.ProductTechnical.product_code == pt.product_code))]
    lots = []
    for v in variants:
        for lo in db.scalars(select(m.Lot).where(m.Lot.device_id == v.device_id).order_by(m.Lot.lot_number)):
            rel = db.scalar(select(t.LotRelease).where(t.LotRelease.lot_id == lo.lot_id))
            if rel is None:
                continue
            anomalies = db.scalars(select(t.LotQaRecord).where(t.LotQaRecord.lot_id == lo.lot_id,
                                                              t.LotQaRecord.status.in_(("NEAR_LIMIT", "OOS")))).all()
            lots.append({"lotNumber": lo.lot_number, "model": v.model, "recordRef": rel.record_ref, "legacy": rel.legacy,
                         "releaseDate": rel.release_date.isoformat() if rel.release_date else None, "quantity": rel.quantity,
                         "anomalyCount": len(anomalies), "deviationRefs": rel.deviation_refs or []})
    docs = _docs(db, did)
    out = {
        "productCode": pt.product_code, "slug": pt.slug, "deviceId": str(dev.device_id), "primaryDeviceId": str(did),
        "tradeName": dev.trade_name, "model": dev.model, "udiDi": dev.udi_di, "basicUdiDi": dev.basic_udi_di,
        "deviceFamily": dev.device_family, "riskClass": dev.risk_class, "legacy": dev.legacy_flag,
        "variants": [{"deviceId": str(v.device_id), "model": v.model, "udiDi": v.udi_di, "legacy": v.legacy_flag,
                      "regulation": "MDD" if v.legacy_flag else "MDR"} for v in variants],
        "summary": prim.summary, "constructionRef": prim.construction_ref,
        "assembly": prim.assembly or [], "interfaces": prim.interfaces or [], "clinical": prim.clinical or [],
        "specs": [{"attribute": s.attribute, "value": s.value, "unit": s.unit, "tolerance": s.tolerance, "sourceDoc": s.source_doc}
                  for s in db.scalars(select(t.ProductSpec).where(t.ProductSpec.device_id == did).order_by(t.ProductSpec.sort_order))],
        "components": [component_view(c) for c in db.scalars(select(t.DesignComponent).where(t.DesignComponent.device_id == did)
                                                              .order_by(t.DesignComponent.item_no))],
        "verificationTests": [
            {"testId": v.test_id, "title": v.title, "standard": v.standard, "n": v.n, "nText": v.n_text, "feature": v.feature,
             "criterion": v.criterion, "measured": v.measured, "min": _f(v.value_min), "mean": _f(v.value_mean),
             "max": _f(v.value_max), "sd": _f(v.value_sd), "result": v.result, "reportRef": v.report_ref,
             "conclusion": v.conclusion}
            for v in db.scalars(select(t.VerificationTest).where(t.VerificationTest.device_id == did))],
        "hazards": [hazard_view(h) for h in db.scalars(select(t.RiskHazard).where(t.RiskHazard.device_id == did)
                                                        .order_by(t.RiskHazard.hazard_id))],
        "lots": lots,
        "documents": [{"docNo": d.doc_no, "docType": d.doc_type, "title": d.title, "path": d.path,
                       "lotNumber": next((lo["lotNumber"] for lo in lots if lo["recordRef"] == d.doc_no), None)}
                      for d in sorted(docs.values(), key=lambda d: d.doc_no)],
        "disclaimer": "FIKTIV – nur für Demo/Test. Technische Dokumentation generiert für den Pilot.",
    }
    if lot:
        out["lotQa"] = lot_qa(db, lot)
    return out


def hazard_view(h: t.RiskHazard) -> dict:
    return {"hazardId": h.hazard_id, "hazard": h.hazard, "harm": h.harm, "imdrfCodes": h.imdrf_codes or [],
            "severity": h.severity, "probabilityBefore": h.probability_before, "probabilityAfter": h.probability_after,
            "expectedSideEffect": h.expected_side_effect, "ratePer1000Quarter": h.rate_per_1000_quarter,
            "sequence": h.sequence, "controls": h.controls, "verification": h.verification, "residualRisk": h.residual_risk,
            "componentItems": h.component_items or [], "reportRef": h.report_ref}


def list_products(db: Session) -> list[dict]:
    out = []
    for pt in db.scalars(select(t.ProductTechnical).where(t.ProductTechnical.is_primary == True)  # noqa: E712
                         .order_by(t.ProductTechnical.product_code)):
        dev = db.get(m.DeviceMaster, pt.device_id)
        out.append({"productCode": pt.product_code, "slug": pt.slug, "deviceId": str(pt.device_id), "tradeName": dev.trade_name,
                    "model": dev.model, "udiDi": dev.udi_di, "deviceFamily": dev.device_family,
                    "componentCount": len(db.scalars(select(t.DesignComponent.component_id).where(t.DesignComponent.device_id == pt.device_id)).all()),
                    "documentCount": len(db.scalars(select(t.TechnicalDocument.technical_document_id).where(t.TechnicalDocument.device_id == pt.device_id)).all())})
    return out


# --------------------------------------------------------------------------------------------- search
def _ai_search(query: str, product: str | None, top: int) -> list[dict] | None:
    s = get_settings()
    if not s.search_endpoint or s.agent_provider == "mock":
        return None
    try:  # pragma: no cover - requires Azure
        import httpx
        from azure.identity import DefaultAzureCredential

        token = DefaultAzureCredential().get_token("https://search.azure.com/.default").token
        flt = " or ".join(f"documentType eq '{d}'" for d in TECH_DOC_TYPES)
        r = httpx.post(f"{s.search_endpoint.rstrip('/')}/indexes/product-knowledge/docs/search?api-version=2024-07-01",
                       headers={"Authorization": f"Bearer {token}"}, timeout=10,
                       json={"search": f"{query} {product or ''}".strip(), "filter": flt, "top": top,
                             "select": "id,title,content,url,documentType,deviceFamily"})
        r.raise_for_status()
        return [{"id": d["id"], "title": d["title"], "docType": d.get("documentType"), "path": d.get("url"),
                 "snippet": (d.get("content") or "")[:400], "score": d.get("@search.score"), "backend": "ai-search"}
                for d in r.json().get("value", [])]
    except Exception as exc:  # noqa: BLE001
        log.warning("AI Search technical-doc search failed, falling back to SQL: %s", exc)
        return None


def search_technical_docs(db: Session, query: str, product: str | None = None, top: int = 8) -> list[dict]:
    """AI Search (index product-knowledge, technical document types) when configured; otherwise SQL keyword search over
    the product database rows (DV tests, hazards, components, lot QA, documents)."""
    hits = _ai_search(query, product, top)
    if hits is not None:
        return hits
    words = set(_WORD.findall((query or "").lower()))
    words |= {SEARCH_SYNONYMS[w] for w in words if w in SEARCH_SYNONYMS}
    if not words:
        return []
    device_ids = None
    if product:
        hit = resolve_product(db, product)
        if hit:
            device_ids = {p.device_id for p in db.scalars(select(t.ProductTechnical).where(t.ProductTechnical.product_code == hit[0].product_code))}
    rows: list[dict] = []

    def add(device_id, ref, kind, title, text, extra=None):
        if device_ids is not None and device_id not in device_ids:
            return
        low = f"{title} {text}".lower()
        score = sum(2 if w in title.lower() else 1 for w in words if w in low)
        if score:
            rows.append({"id": f"{kind}:{ref}:{title[:40]}", "title": title, "docType": kind, "docNo": ref,
                         "snippet": text[:400], "score": score, "backend": "sql", **(extra or {})})

    for v in db.scalars(select(t.VerificationTest)):
        add(v.device_id, v.report_ref, "DESIGN_VERIFICATION", f"{v.test_id} {v.title} – {v.feature}",
            f"{v.standard}; n={v.n_text or v.n}; Kriterium {v.criterion}; Messwert {v.measured}; {v.result}. {v.conclusion or ''}")
    for h in db.scalars(select(t.RiskHazard)):
        add(h.device_id, h.report_ref, "RMF", f"{h.hazard_id} {h.hazard}",
            f"Schaden: {h.harm}; Sequenz: {h.sequence}; Maßnahmen: {h.controls}; Rest: {h.residual_risk}")
    for c in db.scalars(select(t.DesignComponent)):
        add(c.device_id, c.source_doc, "DESIGN_DESCRIPTION", f"Pos. {c.item_no} {c.name}",
            f"{c.material}; {c.standard}; {c.dimensions}; Lieferant {c.supplier}; Prozess {c.process}")
    lot_dev = {lo.lot_id: (lo.device_id, lo.lot_number) for lo in db.scalars(select(m.Lot))}
    for r in db.scalars(select(t.LotQaRecord).where(t.LotQaRecord.status != "PASS")):
        dev_id, lot_no = lot_dev.get(r.lot_id, (None, None))
        add(dev_id, r.record_ref, "BATCH_RECORD", f"{lot_no} {r.test}",
            f"Messwert {r.value if r.value is not None else r.text_value} {r.unit or ''}; Grenzen {r.lower_limit}–{r.upper_limit}; "
            f"Status {r.status}", {"lotNumber": lot_no})
    for d in db.scalars(select(t.TechnicalDocument)):
        add(d.device_id, d.doc_no, d.doc_type, f"{d.doc_no} {d.title}", d.path, {"path": d.path})
    rows.sort(key=lambda r: -r["score"])
    return rows[:top]


# --------------------------------------------------------------------------------------------- correlation
def _codes(medical: dict) -> set[str]:
    im = medical.get("imdrf") or {}
    codes = {c for k in ("A", "E", "F", "G") for c in (im.get(k) or [])}
    if medical.get("primary_imdrf_code"):
        codes.add(medical["primary_imdrf_code"])
    return codes


def _code_match(code: str, hazard_codes: list[str]) -> bool:
    return any(code == h or (len(h) >= 5 and code.startswith(h)) or (len(code) >= 5 and h.startswith(code)) for h in hazard_codes)


def technical_correlation(db: Session, device: dict | None, medical: dict | None, narrative: str | None,
                          source: str | None = None, lang: str | None = None) -> dict | None:
    """Deterministic technical correlation (see module docstring). Returns None if the product has no technical file.
    Generated texts (findings, attribution basis, summary) follow ``lang``; document content is quoted as stored."""
    from ..i18n import L, normalize, system_agent_language

    lang = normalize(lang) or system_agent_language(db)
    device, medical = device or {}, medical or {}
    hit = resolve_product(db, device.get("device_id") or device.get("udi_di") or device.get("trade_name"))
    if hit is None:
        return None
    pt, dev = hit
    prim = _primary(db, pt.product_code) or pt
    did = prim.device_id
    docs = _docs(db, did)
    text = (narrative or "").lower()
    codes = _codes(medical)
    hazards = list(db.scalars(select(t.RiskHazard).where(t.RiskHazard.device_id == did)))
    matched: dict[str, tuple[t.RiskHazard, list[str]]] = {}
    for h in hazards:
        why = [f"IMDRF {c}" for c in sorted(codes) if _code_match(c, h.imdrf_codes or [])]
        hl = h.hazard.lower()
        for keys, hkeys in HAZARD_KEYWORDS:
            if any(k in text for k in keys) and any(k in hl for k in hkeys):
                why.append(L(lang, "Schlüsselwort", "keyword"))
                break
        if why:
            matched[h.hazard_id] = (h, why)
    ranked = sorted(matched.values(), key=lambda x: (-len([w for w in x[1] if w.startswith("IMDRF")]) - len(x[1]),
                                                     -(x[0].severity or 0)))
    comps = {c.item_no: c for c in db.scalars(select(t.DesignComponent).where(t.DesignComponent.device_id == did))}
    tests = list(db.scalars(select(t.VerificationTest).where(t.VerificationTest.device_id == did)))

    lot = None
    if device.get("lot_id"):
        lot = db.get(m.Lot, _uuid(device["lot_id"]))
    if lot is None and device.get("lot_number"):
        lot = db.scalar(select(m.Lot).where(m.Lot.lot_number == device["lot_number"]))
    qa = lot_qa(db, lot.lot_number) if lot else None

    findings: list[dict] = []
    citations: dict[str, dict] = {}

    def cite(ref, detail=None):
        c = _cite(docs, ref, detail)
        if c and ref not in citations:
            citations[ref] = c

    affected_items: list[str] = []
    test_keys: set[str] = set()
    dv_ids: set[str] = set()
    for h, why in ranked[:3]:
        cite(h.report_ref, h.hazard_id)
        items = [i for i in (h.component_items or []) if i in comps]
        affected_items += [i for i in items if i not in affected_items]
        for i in items:
            for ref in comps[i].test_refs or []:
                (dv_ids if _DV.match(ref) else test_keys).add(ref)
        dv_ids.update(_DV.findall(h.verification or ""))
        findings.append({"type": "HAZARD", "ref": h.hazard_id, "docNo": h.report_ref,
                         "text": f"{h.hazard_id} „{h.hazard}“ (S{h.severity}, P {h.probability_before}→{h.probability_after}, "
                                 + L(lang, f"dokumentierte Rate {h.rate_per_1000_quarter}/1000/Quartal) – Treffer: {', '.join(why)}",
                                     f"documented rate {h.rate_per_1000_quarter}/1000/quarter) – matched by: {', '.join(why)}"),
                         "matchedBy": why})
    component_rows = []
    lot_components = {c["item"]: c for c in (qa or {}).get("components", []) if c.get("item")}
    for i in affected_items:
        c = comps[i]
        lc = lot_components.get(i) or next((v for k, v in lot_components.items() if i.startswith(k + ".")), None)
        component_rows.append({"item": i, "name": c.name, "material": c.material, "supplier": c.supplier,
                               "componentLot": lc["componentLot"] if lc else None, "testRefs": c.test_refs or []})
    if component_rows:
        cite(prim.construction_ref, L(lang, "Stückliste/Komponentenbaum", "Bill of materials/component tree"))
        findings.append({"type": "COMPONENT", "docNo": prim.construction_ref,
                         "text": L(lang, "Betroffene Komponenten: ", "Affected components: ") + "; ".join(
                             f"Pos. {c['item']} {c['name']} ({c['material']}, {c['supplier']}"
                             + (L(lang, f", Komponentenlos {c['componentLot']}", f", component lot {c['componentLot']}")
                                if c["componentLot"] else "") + ")" for c in component_rows)})
    dv_rows = []
    for v in tests:
        if v.test_id in dv_ids:
            note = (v.conclusion or "") if any(k in (v.conclusion or "").lower() for k in ("hinweis", "grenz", "marge", "nicht erkannt", "requalif")) else ""
            dv_rows.append({"testId": v.test_id, "title": v.title, "feature": v.feature, "standard": v.standard,
                            "criterion": v.criterion, "measured": v.measured, "result": v.result, "reportRef": v.report_ref,
                            "note": note or None})
            cite(v.report_ref, v.test_id)
    seen_dv = set()
    for r in dv_rows:
        if r["testId"] in seen_dv and not r["note"]:
            continue
        seen_dv.add(r["testId"])
        findings.append({"type": "DESIGN_VERIFICATION", "ref": r["testId"], "docNo": r["reportRef"],
                         "text": f"{r['testId']} {r['feature']}: {r['measured']} ({L(lang, 'Kriterium', 'criterion')} {r['criterion']}, {r['standard']}) – {r['result']}"
                                 + (f". {r['note']}" if r["note"] else "")})
    related_qa, other_qa = [], []
    if qa:
        cite(qa["recordRef"], f"Lot {qa['lotNumber']}")
        for a in qa["anomalies"]:
            (related_qa if a["testKey"] in test_keys else other_qa).append(a)
        for a in related_qa + other_qa:
            val = a["value"] if a["value"] is not None else a["textValue"]
            lim = " – ".join(str(x) for x in (a["lower"], a["upper"]) if x is not None)
            findings.append({"type": "LOT_QA", "ref": a["testKey"], "docNo": qa["recordRef"],
                             "relatedToHazard": a in related_qa,
                             "text": f"Lot {qa['lotNumber']}: {a['test']} = {val} {a['unit'] or ''} ({L(lang, 'Grenze', 'limit')} {lim}; "
                                     f"Status {a['status']}"
                                     + ((L(lang, f", Abstand {a['marginPct']} % des Toleranzbands", f", margin {a['marginPct']} % of the tolerance band"))
                                        if a['marginPct'] is not None else "") + ")"
                                     + ("" if a in related_qa else L(lang, " – nicht direkt der Gefährdung zugeordnet",
                                                                     " – not directly linked to the hazard"))})
        for ref in qa["deviationRefs"]:
            findings.append({"type": "DEVIATION", "ref": ref, "docNo": qa["recordRef"], "text": L(lang, f"Abweichungs-/Änderungsreferenz im Chargenprotokoll: {ref}",
                                                                                                 f"Deviation/change reference in the batch record: {ref}")})
        for rem in qa["remarks"]:
            if any(k in rem.lower() for k in ("grenze", "verdacht", "abweich", "ncr", "capa", "änderung", "trend", "nahe")):
                findings.append({"type": "LOT_REMARK", "docNo": qa["recordRef"], "text": rem})

    use_hits = [k.strip() for k in USE_KEYWORDS if k in text]
    if source == "QUALITY_TEST" and qa:
        attribution, basis = "LOT", L(lang, "interner QS-Befund an Rückstellmustern des Loses",
                                      "internal QA finding on retained samples of the lot")
    elif related_qa or (qa and qa["deviationRefs"] and ranked):
        attribution, basis = "LOT", L(lang, "grenzwertnahe/abweichende Chargenprüfwerte bzw. Abweichungsreferenzen zu den betroffenen Komponenten",
                                      "near-limit/deviating batch test values or deviation references for the affected components")
    elif use_hits:
        attribution, basis = "USE", L(lang, f"Hinweise auf anwendungs-/patientenbedingte Ursache ({', '.join(use_hits)})",
                                      f"indications of a use-/patient-related cause ({', '.join(use_hits)})")
    elif ranked and any(r["note"] for r in dv_rows):
        attribution, basis = "DESIGN", L(lang, "Chargenwerte unauffällig; Designverifizierung dokumentiert begrenzte Marge/Restrisiko für diese Gefährdung",
                                         "batch values unremarkable; design verification documents limited margin/residual risk for this hazard")
    elif ranked and qa and not qa["anomalies"]:
        attribution, basis = "DESIGN", L(lang, "Chargenwerte unauffällig; Gefährdung im Design-Risikomanagement dokumentiert",
                                         "batch values unremarkable; hazard documented in design risk management")
    else:
        attribution, basis = "UNDETERMINED", L(lang, "keine ausreichenden technischen Anhaltspunkte", "insufficient technical evidence")
    if use_hits and attribution != "USE":
        basis += L(lang, f"; zusätzlich Anwendungsfaktoren im Bericht ({', '.join(use_hits)})",
                   f"; additionally use-related factors in the report ({', '.join(use_hits)})")
    if not ranked and not (qa and qa["anomalies"]):
        return {"product_code": pt.product_code, "trade_name": dev.trade_name, "lot_number": qa["lotNumber"] if qa else None,
                "hazards": [], "components": [], "findings": [], "citations": list(citations.values()),
                "attribution": "UNDETERMINED",
                "attribution_basis": L(lang, "Keine Gefährdung der Risikomanagementakte zuordenbar",
                                       "No hazard of the risk management file can be assigned"),
                "summary": L(lang, f"Keine technische Korrelation für {dev.trade_name} ableitbar (keine passende Gefährdung, keine Chargenauffälligkeit).",
                             f"No technical correlation derivable for {dev.trade_name} (no matching hazard, no batch anomaly)."),
                "source": "product-database", "disclaimer": _disclaimer(lang)}
    label = ({"LOT": "chargenbezogen", "DESIGN": "designbezogen", "USE": "anwendungsbezogen", "UNDETERMINED": "nicht bestimmbar"}
             if lang == "de" else {"LOT": "lot-related", "DESIGN": "design-related", "USE": "use-related",
                                   "UNDETERMINED": "undetermined"})[attribution]
    head = ranked[0][0] if ranked else None
    parts = [f"{dev.trade_name}" + (f" Lot {qa['lotNumber']}" if qa else "")]
    if head:
        parts.append(L(lang, "Gefährdung", "Hazard") + f" {head.hazard_id} ({head.hazard})")
    if component_rows:
        c0 = component_rows[0] if len(component_rows) == 1 else next((c for c in component_rows if c["componentLot"]), component_rows[0])
        parts.append(L(lang, "Komponente", "Component") + f" Pos. {c0['item']} {c0['name']}"
                     + (L(lang, f" (Lieferant {c0['supplier']}, Komponentenlos {c0['componentLot']})",
                          f" (supplier {c0['supplier']}, component lot {c0['componentLot']})") if c0["componentLot"] else ""))
    if related_qa:
        parts.append(L(lang, "grenzwertnah: ", "near limit: ") + ", ".join(f"{a['test']} {a['value'] if a['value'] is not None else a['textValue']} {a['unit'] or ''}".strip() for a in related_qa))
    summary = "; ".join(parts) + L(lang, f". Ursache plausibel {label} – {basis}. Hypothese zur Prüfung durch QA/Medical Reviewer.",
                                   f". Cause plausibly {label} – {basis}. Hypothesis for review by QA/Medical Reviewer.")
    return {
        "product_code": pt.product_code, "trade_name": dev.trade_name, "lot_number": qa["lotNumber"] if qa else None,
        "hazards": [{"hazard_id": h.hazard_id, "hazard": h.hazard, "imdrf": h.imdrf_codes, "matched_by": why,
                     "report_ref": h.report_ref} for h, why in ranked[:3]],
        "components": component_rows,
        "verification_tests": dv_rows,
        "lot_anomalies": related_qa + other_qa,
        "deviation_refs": (qa or {}).get("deviationRefs", []),
        "findings": findings,
        "citations": list(citations.values()),
        "attribution": attribution,
        "attribution_basis": basis,
        "summary": summary,
        "source": "product-database",
        "disclaimer": _disclaimer(lang),
    }


def _disclaimer(lang: str) -> str:
    from ..i18n import L

    return L(lang, "FIKTIV – nur für Demo/Test. Hypothese, keine Ursachenfeststellung.",
             "FICTITIOUS – demo/test only. Hypothesis, not a root-cause determination.")
