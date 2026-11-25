"""FSN field normalisation (DE/EN/FR) from listing hints + document text.

Deterministic regex extraction with a quote per field (``extraction.fields``) – the same contract as the signal
extraction. The full document text is kept so a reviewer (and, for OWN_PRODUCT notices, the regular intake agent
with its LLM/CU extraction) can verify every value against the original.
"""
from __future__ import annotations

import html
import re
from datetime import date, timedelta

MONTHS = {
    # en
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8,
    "september": 9, "october": 10, "november": 11, "december": 12,
    # de
    "januar": 1, "jänner": 1, "februar": 2, "märz": 3, "maerz": 3, "mai": 5, "juni": 6, "juli": 7, "oktober": 10,
    "dezember": 12,
    # fr
    "janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4, "juin": 6, "juillet": 7, "août": 8, "aout": 8,
    "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12, "decembre": 12,
}
_MONTH_RE = "|".join(sorted(MONTHS, key=len, reverse=True))
DATE_PATTERNS = [
    re.compile(r"\b(\d{1,2})\.\s?(\d{1,2})\.\s?(\d{4})\b"),
    re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b"),
    re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"),
    re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th|er)?\.?\s*({_MONTH_RE})\s+(\d{{4}})\b", re.I),
]

ACTION_RULES: list[tuple[str, list[str]]] = [
    ("RECALL", [r"r[üu]ckruf", r"\brecall", r"device removal", r"removal of the device", r"\brappel\b", r"\bretrait\b",
                r"zur[üu]ckzusenden", r"return (?:all|the) (?:affected )?(?:devices|units|product)", r"quarant[äa]ne"]),
    ("SOFTWARE_UPDATE", [r"software[- ]?(?:update|upgrade|version)", r"firmware", r"mise [àa] jour (?:du )?logiciel",
                         r"\blogiciel\b", r"softwareaktualisierung"]),
    ("IFU_CHANGE", [r"instructions? for use", r"\bIFU\b", r"gebrauchsanweisung", r"notice d['’]utilisation",
                    r"labell?ing (?:update|change)", r"kennzeichnung"]),
    ("ADVISORY", [r"advice regarding the use", r"device modification", r"information aux utilisateurs",
                  r"sicherheitsinformation", r"field safety notice", r"advisory", r"hinweis"]),
]
IMPLANT_TERMS = [r"implant", r"prothes", r"prothès", r"\bstent", r"endoproth", r"herzklappe", r"heart valve",
                 r"pacemaker", r"schrittmacher", r"defibrillator", r"défibrillateur", r"stimulateur cardiaque",
                 r"neurostimulat", r"\bICD\b", r"spinal cord stim", r"knee system", r"hip system"]
IMPLANTED_NOT_AFFECTED = [
    r"(?:bereits )?implantierte\w*\s+(?:\w+\s+){0,6}(?:sind|ist)\s+(?:\w+\s+){0,4}nicht\s+(?:\w+\s+){0,3}betroffen",
    r"implanted (?:devices|products|stents|units)\s+(?:\w+\s+){0,4}(?:are|is) not (?:\w+\s+){0,2}affected",
    r"no (?:action|impact) (?:is )?(?:required|on) (?:for )?(?:patients|already implanted)",
    r"(?:dispositifs|produits) (?:déjà )?implantés\s+(?:\w+\s+){0,4}ne sont pas (?:\w+\s+){0,2}concernés",
    r"keine (?:maßnahmen|massnahmen) (?:bei|für) (?:bereits )?implantierten",
]
IMPLANTED_AFFECTED = [
    r"(?:patients?|patienten) (?:with|mit) (?:an? |einem |einer )?(?:implanted|implantierten)",
    r"implanted (?:devices|patients)\s+(?:\w+\s+){0,4}(?:are|may be) affected",
    r"bereits implantierte\w*\s+(?:\w+\s+){0,6}(?:sind|ist|können)\s+(?:\w+\s+){0,3}betroffen",
    r"follow[- ]up of (?:implanted )?patients", r"patientennachsorge", r"suivi des patients",
]
UDI_RE = re.compile(r"(?:UDI[- ]?DI|Basic[- ]UDI(?:-DI)?|GTIN)[\s:#]*\(?(?:01\))?\s*([0-9A-Z][0-9A-Z+*./-]{7,40})", re.I)
GS1_RE = re.compile(r"\(01\)\s?(\d{14})")
MODEL_RE = re.compile(r"(?:\bREF\b|\bModel(?:l|e)?(?:s|nummer| number| no\.?)?\b|\bArt(?:ikel)?[.-]?\s?Nr\.?|\bCatalog(?:ue)? (?:no|number)\.?|\bréférence)[\s:#.]*"
                      r"([A-Z0-9][A-Z0-9./-]{2,30}(?:\s*,\s*[A-Z0-9][A-Z0-9./-]{2,30})*)", re.I)
LOT_RE = re.compile(r"(?:\bLOT\b|\bLos(?:nummer|-Nr\.?)?\b|\bCharge(?:n(?:nummer)?)?\b|\bBatch\b|\bn° de lot\b|\bSerial(?: number)?s?\b|\bSN\b)"
                    r"[\s:#.]*([A-Z0-9][A-Z0-9./-]{3,30}(?:\s*,\s*[A-Z0-9][A-Z0-9./-]{3,30})*)", re.I)
TABLE_ROW_RE = re.compile(r"^\s*([0-9A-Z][0-9A-Z./-]{3,24})\s+([0-9A-Z][0-9A-Z-]{3,24})\s*$", re.M)
DEADLINE_RE = re.compile(
    r"(?:bis (?:sp[äa]testens )?(?:zum )?|no later than |by |before |avant le |au plus tard le |response (?:due|deadline)[:\s]*|"
    r"frist[:\s]*|deadline[:\s]*)"
    rf"(\d{{1,2}}[./]\s?(?:\d{{1,2}}|(?:{_MONTH_RE}))[./\s]\s?\d{{4}}|\d{{1,2}}(?:st|nd|rd|th)?\.?\s*(?:{_MONTH_RE})\s+\d{{4}}|\d{{4}}-\d{{2}}-\d{{2}})",
    re.I)
WITHIN_DAYS_RE = re.compile(r"(?:within|innerhalb (?:von )?|sous|dans un délai de)\s+(\d{1,3})\s+(?:\w+\s+)?(?:days|tagen|tage|jours)", re.I)
SECTION_HEADS = {
    "problem": [r"beschreibung des problems", r"problembeschreibung", r"grund für (?:den|die|diese)", r"problem(?: description)?",
                r"description of (?:the )?(?:problem|issue)", r"reason for (?:the )?(?:action|recall)", r"issue description",
                r"description du problème", r"motif", r"was ist (?:das|passiert)", r"what is the (?:problem|issue)"],
    "risk": [r"risiko(?:bewertung)?(?: für (?:patienten|anwender))?", r"(?:potential |health )?risks?(?: to (?:health|patients))?",
             r"hazard", r"risque(?:s)?(?: pour (?:la santé|les patients))?", r"gef[äa]hrdung"],
    "actions": [r"(?:erforderliche |zu ergreifende )?ma(?:ß|ss)nahmen(?: (?:der|für) anwender)?", r"actions? (?:to be taken|required)(?: by the user)?",
                r"what (?:you|users) (?:should|must) do", r"action requise", r"actions à mener", r"mesures à prendre"],
}


def clean_html(fragment: str) -> str:
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", fragment, flags=re.S | re.I)
    text = re.sub(r"<br\s*/?>|</p>|</h\d>|</li>|</tr>|</div>", "\n", text, flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = re.sub(r"[ \t\xa0]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n", text).strip()


def parse_date(text: str | None) -> date | None:
    if not text:
        return None
    for i, rx in enumerate(DATE_PATTERNS):
        m = rx.search(text)
        if not m:
            continue
        try:
            if i == 2:
                return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            if i == 3:
                return date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except (ValueError, KeyError):
            continue
    m = re.search(rf"\b({_MONTH_RE})\s+(\d{{4}})\b", text, re.I)
    if m:
        return date(int(m.group(2)), MONTHS[m.group(1).lower()], 1)
    return None


def _quote(text: str, start: int, end: int, width: int = 60) -> str:
    return re.sub(r"\s+", " ", text[max(0, start - width): min(len(text), end + width)]).strip()


def _first(patterns: list[str], text: str) -> re.Match | None:
    best = None
    for p in patterns:
        m = re.search(p, text, re.I)
        if m and (best is None or m.start() < best.start()):
            best = m
    return best


def action_type(*texts: str | None) -> tuple[str, str | None]:
    joined = "\n".join(t for t in texts if t)
    for kind, patterns in ACTION_RULES:
        m = _first(patterns, joined)
        if m:
            return kind, _quote(joined, m.start(), m.end())
    return "OTHER", None


def _section(text: str, key: str, limit: int = 700) -> tuple[str | None, str | None]:
    heads = SECTION_HEADS[key]
    rx = re.compile(r"(?:^|\n)\s*(?:\d+[.)]\s*)?(?:" + "|".join(heads) + r")\s*[:\n]", re.I)
    m = rx.search(text)
    if m:
        body = text[m.end():]
        stop = re.compile(r"\n\s*(?:\d+[.)]\s*)?(?:" + "|".join(h for k, hs in SECTION_HEADS.items() if k != key for h in hs)
                          + r"|kontakt|contact|ansprechpartner|weitergabe|transmission|mit freundlichen|sincerely|cordialement)\s*[:\n]", re.I)
        s = stop.search(body)
        body = body[: s.start()] if s else body
        val = re.sub(r"\s+", " ", body).strip()[:limit]
        return (val or None), _quote(text, m.start(), m.end())
    return None, None


def _sentence(text: str, patterns: list[str], limit: int = 400) -> str | None:
    m = _first(patterns, text)
    if not m:
        return None
    start = max(text.rfind(".", 0, m.start()), text.rfind("\n", 0, m.start())) + 1
    end_dot = text.find(".", m.end())
    end = end_dot + 1 if end_dot > 0 else min(len(text), m.end() + limit)
    return re.sub(r"\s+", " ", text[start:end]).strip()[:limit]


def _split_list(value: str) -> list[str]:
    return [v.strip(" .;") for v in re.split(r"\s*,\s*", value) if len(v.strip(" .;")) >= 3]


def normalize(entry: dict, text: str | None) -> dict:
    """Return the normalised FSN fields + per-field quotes. ``entry`` holds the adapter's listing hints."""
    text = text or ""
    fields: dict[str, dict] = {}

    def put(name: str, value, quote: str | None, source: str):
        fields[name] = {"value": value, "quote": quote, "source": source}
        return value

    hint_text = " ".join(str(entry.get(k) or "") for k in ("title", "action_hint", "category", "device_type"))
    kind, q = action_type(entry.get("action_hint"), entry.get("category"), entry.get("title"))
    src = "listing"
    if kind in ("OTHER", "ADVISORY") and text:
        k2, q2 = action_type(text[:4000])
        if k2 not in ("OTHER",):
            kind, q, src = k2, q2, "document"
    put("action_type", kind, q, src)

    udis = sorted({m.group(1).rstrip(".-") for m in UDI_RE.finditer(text)} | {m.group(1) for m in GS1_RE.finditer(text)})
    put("udi_dis", udis, _quote(text, *UDI_RE.search(text).span()) if udis and UDI_RE.search(text) else None, "document")

    models = list(entry.get("models") or [])
    for m in MODEL_RE.finditer(text):
        for v in _split_list(m.group(1)):
            if v.upper() not in ("LOT", "UDI", "NUMBER", "NO") and v not in models and not re.fullmatch(r"[A-Za-z]+", v):
                models.append(v)
    lots: list[str] = []
    for m in LOT_RE.finditer(text):
        for v in _split_list(m.group(1)):
            if re.search(r"\d", v) and v not in lots:
                lots.append(v)
    # REF / LOT tables (one pair per line after a header containing both)
    hdr = re.search(r"REF\W{1,20}(?:LOT|Los|Charge|Batch)", text, re.I)
    if hdr:
        for m in TABLE_ROW_RE.finditer(text[hdr.end(): hdr.end() + 6000]):
            ref, lot = m.group(1), m.group(2)
            if re.search(r"\d", ref) and re.search(r"\d", lot):
                models.append(ref) if ref not in models else None
                lots.append(lot) if lot not in lots else None
    put("models", models[:50], None, "document" if text else "listing")
    put("lots", lots[:200], None, "document")

    problem, pq = _section(text, "problem")
    if not problem:
        problem = _sentence(text, [r"problem", r"fehler", r"defect", r"issue", r"défaut", r"anomalie", r"toleranz", r"tolerance"])
        pq = problem
    put("problem", problem or entry.get("summary"), pq, "document" if problem else "listing")
    risk, rq = _section(text, "risk")
    if not risk:
        risk = _sentence(text, [r"\brisk", r"risiko", r"risque", r"verletzung", r"injury", r"serious", r"schwerwiegend"])
        rq = risk
    put("risk", risk, rq, "document")
    actions, aq = _section(text, "actions", 900)
    put("required_actions", actions, aq, "document")

    m = DEADLINE_RE.search(text)
    deadline = parse_date(m.group(1)) if m else None
    dq = _quote(text, *m.span()) if m else None
    if not deadline:
        w = WITHIN_DAYS_RE.search(text)
        pub = entry.get("published")
        if w and isinstance(pub, date):
            deadline, dq = pub + timedelta(days=int(w.group(1))), _quote(text, *w.span())
    put("response_deadline", deadline.isoformat() if deadline else None, dq, "document")

    implantable_m = _first(IMPLANT_TERMS, f"{hint_text} {entry.get('device_name') or ''} {text[:3000]}")
    implantable = bool(implantable_m) or bool(re.search(r"implantat", entry.get("device_type") or "", re.I))
    put("implantable", implantable, None, "listing+document")
    neg = _first(IMPLANTED_NOT_AFFECTED, text)
    pos = _first(IMPLANTED_AFFECTED, text)
    affected = False if neg else (True if pos else None)
    put("implanted_devices_affected", affected, _quote(text, *(neg or pos).span()) if (neg or pos) else None, "document")
    return {
        "action_type": kind, "udi_dis": udis, "models": models[:50], "lots": lots[:200], "problem": problem or entry.get("summary"),
        "risk": risk, "required_actions": actions, "response_deadline": deadline, "implantable": implantable if implantable else None,
        "implanted_devices_affected": affected,
        "extraction": {"method": "rules", "fields": fields, "languages": ["de", "en", "fr"]},
    }
