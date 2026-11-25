"""Match external notices / publications against own master data (manufacturer, products, UDI-DI, lots, EMDN/type).

OWN_PRODUCT        own UDI-DI / Basic UDI-DI / lot, own manufacturer, or own trade name -> vigilance/FSCA workflow
COMPETITOR_SIMILAR same device type (EMDN group / family terms) of another manufacturer -> transferability review
IRRELEVANT         everything else (stored + logged, filtered from the inbox)
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Actor, DeviceMaster, Lot

LEGAL_SUFFIXES = {"gmbh", "ltd", "limited", "inc", "llc", "ag", "sa", "sas", "srl", "bv", "nv", "co", "kg", "corp",
                  "corporation", "plc", "spa", "ab", "as", "oy", "the", "und", "and", "&", "group", "company", "usa", "us",
                  "uk", "ireland", "deutschland", "germany", "europe", "medical", "medizin", "international", "fiktiv"}
# Words that open synthetic company names ("Example ...", "Beispiel ..."); too generic to identify a manufacturer alone.
PLACEHOLDER_TOKENS = {"example", "beispiel", "fictional", "demo", "sample"}

# device family -> (EMDN prefixes, type terms (regex, word-boundary)). Used for COMPETITOR_SIMILAR and search profiles.
FAMILY_TERMS: dict[str, tuple[tuple[str, ...], list[str]]] = {
    "Heart Valve": (("P0702",), [r"heart valves?", r"herzklappe\w*", r"aortic valves?", r"aortenklappe\w*", r"tavi", r"tavr",
                                  r"transcatheter (?:aortic )?valve", r"valve prosthes\w*", r"valve cardiaque", r"bioprosthe\w+ valve",
                                  r"mitral valve", r"valve implant\w*"]),
    "Stent": (("P0704", "P0703"), [r"stents?", r"stent[- ]?grafts?", r"stentgraft\w*", r"endoproth[eè]s\w*", r"scaffolds?",
                                   r"drug[- ]eluting", r"koronarstent\w*", r"coronary stent\w*", r"\bdes\b"]),
    "Hip": (("P0908",), [r"hip (?:stem|system|prosthes\w*|implant\w*|replacement|arthroplasty|cup)", r"h[üu]ft\w*", r"hueft\w*",
                         r"femoral stem\w*", r"acetabul\w+", r"proth[eè]se de hanche", r"\bhip\b", r"total hip"]),
    "Knee": (("P0909",), [r"knee (?:system|prosthes\w*|implant\w*|replacement|arthroplasty)", r"knie\w*", r"tibial (?:tray|insert|component)",
                          r"proth[eè]se (?:totale )?de genou", r"\bknee\b", r"\btka\b"]),
    "Spine": (("P0912",), [r"(?:cervical |lumbar )?(?:disc|disk) prosthes\w*", r"bandscheib\w*", r"intervertebral\w*", r"spinal (?:implant|fusion|cage)\w*",
                           r"wirbels[äa]ule\w*", r"rachis", r"cervical disc\w*", r"artificial disc"]),
    "ICD": (("J0105", "J0101", "J01"), [r"defibrillat\w+", r"\bicds?\b", r"pacemakers?", r"herzschrittmacher\w*", r"schrittmacher\w*",
                                        r"stimulateur\w* cardiaque\w*", r"d[ée]fibrillateur\w*", r"implantable (?:pulse generator|cardiac)",
                                        r"crt-?d", r"kardioverter\w*", r"neurostimulat\w+", r"spinal cord stimulat\w+",
                                        r"implantable (?:analgesic|stimulator)"]),
}
IMPLANT_CONTEXT = [r"implant", r"prothes", r"proth[eè]s", r"endoproth", r"stent", r"valve", r"defibrillat", r"pacemaker",
                   r"stimulat", r"nichtaktive implantate", r"aktive implantate", r"\bimplantable\b"]
NON_IMPLANT_CONTEXT = [r"in[- ]vitro", r"\bivd\b", r"diagnostic", r"reagen[tz]", r"analy[sz]er", r"\bassay", r"software only",
                       r"catheter", r"cath[ée]ter", r"guidewire", r"ultrasound", r"bed\b", r"lift\b", r"commode", r"handbike"]


def fold(text: str | None) -> str:
    text = unicodedata.normalize("NFKD", (text or "").lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def significant_tokens(name: str | None) -> list[str]:
    return [t for t in fold(name).split() if len(t) >= 2 and t not in LEGAL_SUFFIXES]


def manufacturer_key(name: str | None) -> list[str]:
    """Tokens that identify a manufacturer: the first significant token, or all of them if that one is a placeholder."""
    toks = significant_tokens(name)
    return toks if toks and toks[0] in PLACEHOLDER_TOKENS else toks[:1]


def dedup_key(manufacturer: str | None, device: str | None) -> str | None:
    """Manufacturer + device key for cross-authority duplicate detection (same notice at BfArM <-> HPRA)."""
    m = significant_tokens(manufacturer)[:1]
    d = [t for t in significant_tokens(device) if t not in ("field", "safety", "notice", "system", "systems", "device", "devices")][:2]
    if not m or not d:
        return None
    return hashlib.sha256(("|".join(m) + "#" + " ".join(d)).encode()).hexdigest()[:40]


@dataclass
class OwnCatalogue:
    manufacturers: list[tuple[str, list[str], str]] = field(default_factory=list)  # (name, key tokens, srn)
    devices: list[DeviceMaster] = field(default_factory=list)
    brands: dict[str, DeviceMaster] = field(default_factory=dict)  # folded brand/trade name -> device
    udis: dict[str, DeviceMaster] = field(default_factory=dict)
    lots: dict[str, DeviceMaster] = field(default_factory=dict)
    families: set[str] = field(default_factory=set)
    emdn: dict[str, str] = field(default_factory=dict)  # emdn code -> family

    @classmethod
    def load(cls, db: Session) -> "OwnCatalogue":
        cat = cls()
        for a in db.scalars(select(Actor).where(Actor.role.in_(("MF", "MANUFACTURER")))):
            cat.manufacturers.append((a.name, manufacturer_key(a.name), a.srn))
        for d in db.scalars(select(DeviceMaster)):
            cat.devices.append(d)
            cat.families.add(d.device_family)
            if d.emdn_code:
                cat.emdn[d.emdn_code] = d.device_family
            for u in (d.udi_di, d.basic_udi_di):
                if u:
                    cat.udis[fold(u).replace(" ", "")] = d
            base = re.sub(r"\(.*?\)", "", d.trade_name).strip()
            cat.brands.setdefault(fold(base), d)
            first = fold(base).split()[0] if fold(base) else ""
            if len(first) >= 5:
                cat.brands.setdefault(first, d)
        for lot in db.scalars(select(Lot)):
            dev = next((d for d in cat.devices if d.device_id == lot.device_id), None)
            if dev:
                cat.lots[fold(lot.lot_number).replace(" ", "")] = dev
        return cat

    def own_manufacturer(self, manufacturer: str | None) -> tuple[str, str] | None:
        toks = set(significant_tokens(manufacturer))
        for name, mt, srn in self.manufacturers:
            if mt and all(t in toks for t in mt):
                return name, srn
        return None


def family_for(text: str) -> tuple[str | None, list[str]]:
    """Best matching device family by type terms (most distinct hits)."""
    folded = text.lower()
    best, best_hits = None, []
    for fam, (_, terms) in FAMILY_TERMS.items():
        hits = sorted({m.group(0) for t in terms for m in re.finditer(rf"\b(?:{t})\b", folded, re.I)})
        if len(hits) > len(best_hits):
            best, best_hits = fam, hits
    return best, best_hits


def classify(cat: OwnCatalogue, *, manufacturer: str | None, device_name: str | None, title: str | None,
             device_type: str | None = None, text: str | None = None, udi_dis: list[str] | None = None,
             lots: list[str] | None = None, models: list[str] | None = None, emdn: str | None = None,
             implantable: bool | None = None) -> dict:
    """Return {match_class, device_id, device_family, reasons[], score}."""
    reasons: list[str] = []
    for u in udi_dis or []:
        d = cat.udis.get(fold(u).replace(" ", ""))
        if d:
            return {"match_class": "OWN_PRODUCT", "device_id": d.device_id, "device_family": d.device_family, "score": 1.0,
                    "reasons": [f"UDI-DI {u} = eigenes Produkt {d.trade_name}"]}
    for lot in lots or []:
        d = cat.lots.get(fold(lot).replace(" ", ""))
        if d:
            return {"match_class": "OWN_PRODUCT", "device_id": d.device_id, "device_family": d.device_family, "score": 1.0,
                    "reasons": [f"Charge {lot} = eigene Charge ({d.trade_name})"]}
    device_text = " ".join(x for x in (device_name, title, " ".join(models or [])) if x)
    brand_dev = None
    folded = f" {fold(device_text)} "
    for brand, d in sorted(cat.brands.items(), key=lambda kv: -len(kv[0])):
        if f" {brand} " in folded:
            brand_dev = d
            break
    own_mf = cat.own_manufacturer(manufacturer)
    if own_mf:
        reasons.append(f"Hersteller '{manufacturer}' = eigener Hersteller {own_mf[0]} ({own_mf[1]})")
        if brand_dev:
            reasons.append(f"Handelsname = {brand_dev.trade_name}")
        return {"match_class": "OWN_PRODUCT", "device_id": brand_dev.device_id if brand_dev else None,
                "device_family": brand_dev.device_family if brand_dev else None, "score": 0.95, "reasons": reasons}
    if brand_dev and not manufacturer:
        return {"match_class": "OWN_PRODUCT", "device_id": brand_dev.device_id, "device_family": brand_dev.device_family,
                "score": 0.8, "reasons": [f"Handelsname {brand_dev.trade_name} genannt (Hersteller unbekannt)"]}
    if brand_dev:
        reasons.append(f"Handelsname ähnlich {brand_dev.trade_name}, aber anderer Hersteller '{manufacturer}'")

    if emdn and any(emdn.strip().startswith(p) for fam in cat.families for p in FAMILY_TERMS.get(fam, ((),))[0]):
        fam = next(f for f in cat.families if any(emdn.strip().startswith(p) for p in FAMILY_TERMS.get(f, ((),))[0]))
        return {"match_class": "COMPETITOR_SIMILAR", "device_id": None, "device_family": fam, "score": 0.9,
                "reasons": reasons + [f"EMDN {emdn.strip()} = gleiche Produktgruppe wie {fam}"]}
    type_text = " ".join(x for x in (device_name, title, device_type) if x)
    fam, hits = family_for(type_text)
    doc_hits: list[str] = []
    if not fam and text:
        fam, doc_hits = family_for(text[:2500])
    if fam and fam in cat.families:
        ctx = f"{type_text} {(text or '')[:2500]}".lower()
        implant = implantable or any(re.search(p, ctx) for p in IMPLANT_CONTEXT)
        non_implant = any(re.search(p, type_text.lower()) for p in NON_IMPLANT_CONTEXT)
        if implant and not non_implant:
            score = 0.75 if hits else 0.55
            return {"match_class": "COMPETITOR_SIMILAR", "device_id": None, "device_family": fam, "score": score,
                    "reasons": reasons + [f"Produkttyp {fam}: {', '.join((hits or doc_hits)[:4])}"]}
        reasons.append(f"Begriffe {', '.join((hits or doc_hits)[:3])} ohne Implantatbezug")
    return {"match_class": "IRRELEVANT", "device_id": None, "device_family": None, "score": 0.0,
            "reasons": reasons or ["kein eigenes Produkt, kein vergleichbarer Produkttyp"]}
