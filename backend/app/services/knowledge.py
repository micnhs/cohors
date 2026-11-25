"""Documents / knowledge base search (Dokumente & Wissensbasis).

Full-text search over historical and current signals, cases and uploaded documents (SQL) plus the knowledge base
(literature, FSN/MIR, regulatory corpus, IFU/RMF product knowledge). With ``AZURE_SEARCH_ENDPOINT`` configured, the
knowledge base is queried semantically in Azure AI Search (same indexes as Foundry IQ); otherwise the local JSONL corpus
is searched lexically. Snippets keep the pseudonymisation tokens ([PATIENT], [NAME], [DATUM] …); for users without a
review role (e.g. Auditor) ages are additionally masked.
"""
from __future__ import annotations

import json
import logging
import re
import uuid
from functools import lru_cache
from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..config import BACKEND_DIR, get_settings
from ..models import Case, CaseSignal, DeviceMaster, Lot, Signal
from . import periodic

log = logging.getLogger(__name__)
REVIEW_ROLES = ("MedicalReviewer", "RAReviewer", "PRRC", "Admin")
KB_FILES = {"literature": "KB_LITERATURE", "regulatory-corpus": "KB_REGULATORY", "product-knowledge": "KB_PRODUCT",
            "historical-signals": "KB_HISTORICAL"}
_AGE = re.compile(r"\b(\d{1,3})\s*(-?\s?(?:jährig\w*|Jahre?\w*|J\.|years?[- ]old|y/o|yo))", re.I)
_AGE2 = re.compile(r"\b(age[d]?|Alter)\s*:?\s*(\d{1,3})\b", re.I)
_AGE3 = re.compile(r"\((\d{1,3})(\s*,\s*[mwfdMWFD]\b[^)]*)\)")  # "Patient (78, m)"


def _kb_dirs() -> list[Path]:
    return [BACKEND_DIR / "app" / "seed_data" / "knowledge", BACKEND_DIR.parent / "samples" / "knowledge"]


@lru_cache(maxsize=1)
def kb_items() -> tuple[dict, ...]:
    out: list[dict] = []
    for base in _kb_dirs():
        if not base.exists():
            continue
        for stem, src in KB_FILES.items():
            p = base / f"{stem}.jsonl"
            if not p.exists():
                continue
            for line in p.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    d = json.loads(line)
                    d["_kb"], d["_index"] = src, stem
                    out.append(d)
        if out:
            break
    return tuple(out)


def mask_pii(text: str | None, mask_ages: bool) -> str:
    if not text:
        return ""
    if mask_ages:
        text = _AGE.sub(lambda m: "[ALTER]", text)
        text = _AGE2.sub(lambda m: f"{m[1]} [ALTER]", text)
        text = _AGE3.sub(lambda m: f"([ALTER]{m[2]})", text)
    return text


def _terms(q: str) -> list[str]:
    return [t for t in re.findall(r"[\wÄÖÜäöüß\-\.]{2,}", (q or "").lower())]


def _score(text: str, terms: list[str]) -> float:
    if not terms:
        return 1.0
    t = text.lower()
    hits = [t.count(x) for x in terms]
    if not all(hits):
        return 0.0
    return round(sum(min(h, 5) for h in hits) / (5 * len(terms)), 3) + 0.1


def _snippet(text: str, terms: list[str], width: int = 240) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    pos = min((text.lower().find(t) for t in terms if text.lower().find(t) >= 0), default=0)
    start = max(0, pos - width // 3)
    s = text[start:start + width]
    return ("…" if start else "") + s + ("…" if start + width < len(text) else "")


def _in_period(d: str | None, date_from: str | None, date_to: str | None) -> bool:
    if not (date_from or date_to):
        return True
    if not d:
        return False
    d = d[:10]
    return (not date_from or d >= date_from[:10]) and (not date_to or d <= date_to[:10])


def _family(v: str | None) -> str | None:
    return periodic.family_name(v) if v else None


def _signal_hit(db: Session, s: Signal, dev, lt, kind: str, terms: list[str], mask: bool, sc: float, d: str | None) -> dict:
    link = db.scalar(select(CaseSignal).where(CaseSignal.signal_id == s.signal_id))
    case = db.get(Case, link.case_id) if link else None
    return {"kind": kind, "id": str(s.signal_id), "title": s.title or s.external_ref or f"Signal {s.source}",
            "snippet": mask_pii(_snippet(s.narrative or "", terms), mask), "score": sc + (0.05 if s.raw_document_ref else 0),
            "source": s.source, "documentType": s.content_type if s.raw_document_ref else "SIGNAL",
            "deviceFamily": dev.device_family if dev else None, "lot": lt.lot_number if lt else None,
            "udiDi": dev.udi_di if dev else None, "jurisdiction": s.jurisdiction, "date": d,
            "caseId": str(case.case_id) if case else None, "caseReference": case.case_number if case else None,
            "signalId": str(s.signal_id), "hasDocument": bool(s.raw_document_ref), "piiMasked": mask,
            "reference": s.external_ref, "historical": s.is_historical}


def search(db: Session, user, *, q: str = "", kinds: list[str] | None = None, device_family: str | None = None,
           lot: str | None = None, source: str | None = None, jurisdiction: str | None = None, date_from: str | None = None,
           date_to: str | None = None, limit: int = 50) -> dict:
    kinds = [k.upper() for k in (kinds or ["SIGNAL", "CASE", "DOCUMENT", "KB"])]
    mask = not any(r in REVIEW_ROLES for r in user.roles)
    terms = _terms(q)
    fam = _family(device_family)
    src = (source or "").upper() or None
    juris = (jurisdiction or "").upper() or None
    hits: list[dict] = []
    devices = {d.device_id: d for d in db.scalars(select(DeviceMaster))}
    lots = {x.lot_id: x for x in db.scalars(select(Lot))}

    if {"SIGNAL", "DOCUMENT"} & set(kinds) and not (src or "").startswith("KB_"):
        stmt = select(Signal)
        if terms:
            stmt = stmt.where(or_(*[or_(Signal.narrative.ilike(f"%{t}%"), Signal.title.ilike(f"%{t}%"),
                                        Signal.external_ref.ilike(f"%{t}%")) for t in terms]))
        if src:
            stmt = stmt.where(Signal.source == src)
        if juris:
            stmt = stmt.where(Signal.jurisdiction == juris)
        for s in db.scalars(stmt.order_by(Signal.created_at.desc()).limit(2000)):
            dev, lt = devices.get(s.device_id), lots.get(s.lot_id)
            kind = "DOCUMENT" if s.raw_document_ref else "SIGNAL"
            if kind not in kinds and not ("SIGNAL" in kinds and kind == "DOCUMENT"):
                continue
            if fam and (dev is None or dev.device_family != fam):
                continue
            if lot and (lt is None or lt.lot_number.lower() != lot.lower()):
                continue
            d = (s.event_date or s.awareness_date)
            d = d.isoformat() if d else None
            if not _in_period(d, date_from, date_to):
                continue
            text = " ".join(x for x in (s.title, s.external_ref, s.narrative) if x)
            sc = _score(text, terms)
            if not sc:
                continue
            hits.append(_signal_hit(db, s, dev, lt, kind, terms, mask, sc, d))

    if "CASE" in kinds and not (src or "").startswith("KB_"):
        stmt = select(Case)
        if terms:
            stmt = stmt.where(or_(*[or_(Case.case_number.ilike(f"%{t}%"), Case.title.ilike(f"%{t}%"),
                                        Case.event_description.ilike(f"%{t}%")) for t in terms]))
        if juris:
            stmt = stmt.where(Case.jurisdiction == juris)
        if fam:
            stmt = stmt.where(Case.device_family == fam)
        for c in db.scalars(stmt.order_by(Case.created_at.desc()).limit(1000)):
            lt, dev = lots.get(c.lot_id), devices.get(c.device_id)
            if lot and (lt is None or lt.lot_number.lower() != lot.lower()):
                continue
            d = (c.event_date or c.awareness_date)
            d = d.isoformat() if d else None
            if not _in_period(d, date_from, date_to):
                continue
            text = " ".join(x for x in (c.case_number, c.title, c.event_description) if x)
            sc = _score(text, terms)
            if not sc:
                continue
            hits.append({"kind": "CASE", "id": str(c.case_id), "title": f"{c.case_number} – {c.title or ''}".strip(" –"),
                         "snippet": mask_pii(_snippet(c.event_description or "", terms), mask), "score": sc + 0.05,
                         "source": "CASE", "documentType": c.case_type, "deviceFamily": c.device_family,
                         "lot": lt.lot_number if lt else None, "udiDi": dev.udi_di if dev else None, "jurisdiction": c.jurisdiction,
                         "date": d, "caseId": str(c.case_id), "caseReference": c.case_number, "signalId": None,
                         "hasDocument": False, "piiMasked": mask, "reference": c.case_number, "status": c.status})

    engine, semantic = "sql+local-kb", False
    if "KB" in kinds and (not src or src.startswith("KB_")):
        kb, engine_used = _kb_search(q, terms, fam, lot, src, juris, date_from, date_to, limit)
        if engine_used == "ai-search":
            engine, semantic = "ai-search", True
        for h in kb:
            h["snippet"] = mask_pii(h["snippet"], mask)
            h["piiMasked"] = mask
        hits.extend(kb)

    hits.sort(key=lambda h: (h["score"], h.get("date") or ""), reverse=True)
    return {"items": hits[:limit], "total": len(hits), "semantic": semantic, "engine": engine}


def _kb_hit(d: dict, terms: list[str], score: float) -> dict:
    return {"kind": "KB", "id": d["id"], "title": d.get("title") or d["id"], "snippet": _snippet(d.get("content") or "", terms),
            "score": score, "source": d.get("_kb") or KB_FILES.get(d.get("_index", ""), "KB"),
            "documentType": d.get("documentType") or d.get("regulation") or d.get("source"),
            "deviceFamily": d.get("deviceFamily"), "lot": d.get("lotNumber"), "udiDi": d.get("udiDi"),
            "jurisdiction": d.get("jurisdiction") or ("/".join(d.get("markets") or []) or None),
            "date": (d.get("lastUpdated") or "")[:10] or (str(d["publicationYear"]) if d.get("publicationYear") else None),
            "caseId": None, "caseReference": None, "signalId": None, "hasDocument": False, "piiMasked": False,
            "reference": d.get("doi") or d.get("article") or d.get("url")}


def _kb_filter(d: dict, fam, lot, src, juris, date_from, date_to) -> bool:
    if src and d.get("_kb") != src:
        return False
    if fam and d.get("deviceFamily") and d["deviceFamily"] != fam:
        return False
    if fam and not d.get("deviceFamily") and d.get("_kb") != "KB_REGULATORY":
        return False
    if lot and lot.lower() not in (d.get("content") or "").lower() and d.get("lotNumber") != lot:
        return False
    if juris and d.get("markets") and juris not in d["markets"] and d.get("jurisdiction") not in (juris, None):
        return False
    return _in_period((d.get("lastUpdated") or "")[:10] or None, date_from, date_to) if (date_from or date_to) else True


def _kb_search(q, terms, fam, lot, src, juris, date_from, date_to, limit) -> tuple[list[dict], str]:
    s = get_settings()
    if s.search_endpoint and q:
        try:
            return _ai_search(q, terms, fam, lot, src, juris, date_from, date_to, limit), "ai-search"
        except Exception as exc:  # noqa: BLE001
            log.warning("AI Search query failed, using local KB: %s", exc)
    out = []
    for d in kb_items():
        if not _kb_filter(d, fam, lot, src, juris, date_from, date_to):
            continue
        sc = _score(" ".join(str(d.get(k) or "") for k in ("title", "content", "doi", "article", "udiDi")), terms)
        if sc:
            out.append(_kb_hit(d, terms, sc))
    return out, "local"


def _ai_search(q, terms, fam, lot, src, juris, date_from, date_to, limit) -> list[dict]:
    import httpx
    from azure.identity import DefaultAzureCredential

    s = get_settings()
    token = DefaultAzureCredential().get_token("https://search.azure.com/.default").token
    out = []
    for index, kb in KB_FILES.items():
        if src and src != kb:
            continue
        body = {"search": q, "top": min(limit, 20), "queryType": "semantic", "semanticConfiguration": "default",
                "select": "*", "captions": "extractive"}
        url = f"{s.search_endpoint.rstrip('/')}/indexes/{index}/docs/search?api-version=2024-07-01"
        r = httpx.post(url, json=body, headers={"Authorization": f"Bearer {token}"}, timeout=15)
        if r.status_code == 400:  # index without semantic configuration
            body.pop("semanticConfiguration"); body.pop("captions"); body["queryType"] = "simple"
            r = httpx.post(url, json=body, headers={"Authorization": f"Bearer {token}"}, timeout=15)
        if r.status_code == 404:
            continue
        r.raise_for_status()
        for d in r.json().get("value", []):
            d["_kb"], d["_index"] = kb, index
            if not _kb_filter(d, fam, lot, None, juris, date_from, date_to):
                continue
            score = float(d.get("@search.rerankerScore") or d.get("@search.score") or 0)
            h = _kb_hit(d, terms, round(score / 4 if d.get("@search.rerankerScore") else min(score / 10, 1.0), 3))
            caps = d.get("@search.captions") or []
            if caps:
                h["snippet"] = caps[0].get("text") or h["snippet"]
            out.append(h)
    return out


def item(db: Session, user, kind: str, item_id: str) -> dict | None:
    kind = kind.upper()
    mask = not any(r in REVIEW_ROLES for r in user.roles)
    if kind in ("SIGNAL", "DOCUMENT"):
        try:
            s = db.get(Signal, uuid.UUID(item_id))
        except ValueError:
            s = None
        if s is None:
            return None
        d = s.event_date or s.awareness_date
        hit = _signal_hit(db, s, db.get(DeviceMaster, s.device_id) if s.device_id else None,
                          db.get(Lot, s.lot_id) if s.lot_id else None, "DOCUMENT" if s.raw_document_ref else "SIGNAL",
                          [], mask, 1.0, d.isoformat() if d else None)
        return {**hit, "content": mask_pii(s.narrative or "", mask),
                "metadata": {"externalRef": s.external_ref, "reporterType": s.reporter_type, "country": s.country,
                             "status": s.status, "historical": s.is_historical, "contentType": s.content_type,
                             "awarenessDate": s.awareness_date.isoformat() if s.awareness_date else None,
                             "imdrfCode": s.imdrf_code, "serious": s.is_serious, "submitted": s.submitted_fields}}
    if kind == "CASE":
        try:
            c = db.get(Case, uuid.UUID(item_id))
        except ValueError:
            c = None
        if c is None:
            return None
        return {"kind": "CASE", "id": item_id, "title": f"{c.case_number} – {c.title or ''}".strip(" –"),
                "snippet": "", "score": 1.0, "caseId": item_id, "caseReference": c.case_number, "deviceFamily": c.device_family,
                "jurisdiction": c.jurisdiction, "date": (c.event_date or c.awareness_date).isoformat(), "piiMasked": mask,
                "content": mask_pii(c.event_description or "", mask),
                "metadata": {"status": c.status, "category": c.final_category or c.ai_category, "caseType": c.case_type}}
    if kind == "KB":
        d = next((x for x in kb_items() if x["id"] == item_id), None)
        if d is None:
            return None
        meta = {k: v for k, v in d.items() if not k.startswith("_") and k not in ("content", "contentVector")}
        return {**_kb_hit(d, [], 1.0), "content": mask_pii(d.get("content") or "", mask), "metadata": meta}
    return None

