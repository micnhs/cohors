"""Server-side PDF rendering of regulatory reports (MIR, FSCA, MTR/Trend, PSR, PSUR) with ReportLab.

Contents: Cohors branding, report type/reference/version/status, all sections in the order of the respective template,
approvals (author, four-eyes approver), submission/ACK reference, ledger hash of the version, page numbers and a
"DRAFT" watermark until the report is approved.
Language: English or German (``lang``); MIR/FSCA (EUDAMED) default to English, periodic reports follow the
system report language (``app.i18n.system_report_language``).
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)
from xml.sax.saxutils import escape

from . import SECTION_TITLES
from . import labels as _labels

NAVY = colors.HexColor("#13224A")
ORANGE = colors.HexColor("#C0612E")
GREY = colors.HexColor("#5B6475")
LIGHT = colors.HexColor("#EEF1F6")
ASSETS = Path(__file__).resolve().parent.parent / "assets"

TEMPLATES = {  # German titles (legacy name, kept for callers)
    "MIR_INITIAL": ("Manufacturer Incident Report (MIR) – Erstmeldung", "MIR-Formular 7.3.1 (EU-Kommission, MDCG 2023-3)"),
    "MIR_FOLLOWUP": ("Manufacturer Incident Report (MIR) – Folgemeldung", "MIR-Formular 7.3.1 (EU-Kommission)"),
    "MIR_FINAL": ("Manufacturer Incident Report (MIR) – Abschlussmeldung", "MIR-Formular 7.3.1 (EU-Kommission)"),
    "FSCA": ("Field Safety Corrective Action (FSCA) / FSN", "FSCA-Meldeformular, Art. 89 MDR"),
    "TREND": ("Trendmeldung (MTR)", "Art. 88 MDR – Manufacturer Trend Report"),
    "PSR": ("Periodische Sammelmeldung (PSR)", "Art. 87(9) MDR – Periodic Summary Report"),
    "PSUR": ("Periodic Safety Update Report (PSUR)", "Art. 86 MDR – Struktur nach MDCG 2022-21"),
}
TEMPLATES_EN = {
    "MIR_INITIAL": ("Manufacturer Incident Report (MIR) – Initial report", "MIR form 7.3.1 (European Commission, MDCG 2023-3)"),
    "MIR_FOLLOWUP": ("Manufacturer Incident Report (MIR) – Follow-up report", "MIR form 7.3.1 (European Commission)"),
    "MIR_FINAL": ("Manufacturer Incident Report (MIR) – Final report", "MIR form 7.3.1 (European Commission)"),
    "FSCA": ("Field Safety Corrective Action (FSCA) / FSN", "FSCA notification form, Art. 89 MDR"),
    "TREND": ("Manufacturer Trend Report (MTR)", "Art. 88 MDR – Manufacturer Trend Report"),
    "PSR": ("Periodic Summary Report (PSR)", "Art. 87(9) MDR – Periodic Summary Report"),
    "PSUR": ("Periodic Safety Update Report (PSUR)", "Art. 86 MDR – structure per MDCG 2022-21"),
}
SECTION_TITLES_EN = {
    "manufacturer": "Manufacturer", "authorisedRepresentative": "Authorised representative", "device": "Device",
    "devices": "Devices", "incident": "Incident", "investigation": "Manufacturer investigation", "fsca": "FSCA / FSN",
    "trend": "Trend analysis", "psr": "Periodic summary report", "psur": "PSUR", "general": "General",
}
# fixed texts of the PDF frame (en|de); report type names, MDR/MDCG references and codes are not translated
T = {
    "tagline": ("PMS-Prototyp Klasse-III-Implantate", "PMS prototype for Class III implants"),
    "generated": ("Erzeugt", "Generated"), "fictitious": ("Pilot – fiktive Daten", "Pilot – fictitious data"),
    "ledgerHash": ("Ledger-Hash", "Ledger hash"), "draft": ("ENTWURF / DRAFT", "DRAFT"),
    "reportType": ("Berichtstyp", "Report type"), "refVersion": ("Referenz / Version", "Reference / version"),
    "status": ("Status", "Status"), "jurChannel": ("Jurisdiktion / Kanal", "Jurisdiction / channel"),
    "period": ("Berichtszeitraum", "Reporting period"), "family": ("Produktfamilie", "Device family"),
    "approvals": ("Freigaben (Vier-Augen-Prinzip)", "Approvals (four-eyes principle)"),
    "createdBy": ("Erstellt von", "Created by"), "updatedBy": ("Zuletzt bearbeitet von", "Last edited by"),
    "approvedBy": ("Freigegeben von (PRRC)", "Approved by (PRRC)"),
    "notApproved": ("– noch nicht freigegeben (Entwurf) –", "– not yet approved (draft) –"),
    "submission": ("Übermittlung / Empfangsbestätigung", "Submission / acknowledgement"),
    "channel": ("Kanal", "Channel"), "jurisdiction": ("Jurisdiktion", "Jurisdiction"), "reference": ("Referenz", "Reference"),
    "submitted": ("Übermittelt", "Submitted"), "acknowledged": ("Bestätigt", "Acknowledged"),
    "notSubmitted": ("Noch nicht übermittelt.", "Not yet submitted."),
    "integrity": ("Integrität", "Integrity"), "sha": ("SHA-256 Berichtsinhalt (Version)", "SHA-256 of report content (version)"),
    "lastLedger": ("Ledger-Hash (letztes Audit-Ereignis)", "Ledger hash (latest audit event)"),
    "reportId": ("Bericht-ID", "Report ID"), "generatedBy": ("Erzeugt durch", "Generated by"),
    "disclaimer": ("Pilotsystem mit fiktiven Daten – kein regulatorisches Dokument. Der SHA-256 dieses PDFs ist im "
                   "Audit-Trail (Ereignis „PDF heruntergeladen“) protokolliert.",
                   "Pilot system with fictitious data – not a regulatory document. The SHA-256 of this PDF is recorded "
                   "in the audit trail (event \"PDF downloaded\")."),
    "page": ("Seite {n} von {total}", "Page {n} of {total}"),
    "yes": ("ja", "yes"), "no": ("nein", "no"),
}
DEFAULT_EN_TYPES = ("MIR", "FSCA")  # EUDAMED forms are English by default


def default_pdf_language(report_type: str, system_lang: str) -> str:
    """MIR/FSCA (EUDAMED) default to English; periodic reports follow the system report language."""
    return "en" if (report_type or "").startswith(DEFAULT_EN_TYPES) else (system_lang or "en")


def _t(key: str, lang: str) -> str:
    de, en = T[key]
    return de if lang == "de" else en
# section order per template (remaining keys are appended in payload order)
ORDER = {
    "MIR": ["general", "manufacturer", "authorisedRepresentative", "device", "incident", "investigation"],
    "FSCA": ["general", "manufacturer", "device", "devices", "fsca"],
    "TREND": ["general", "manufacturer", "device", "trend"],
    "PSR": ["general", "manufacturer", "device", "psr"],
    "PSUR": ["general", "manufacturer", "devices", "device", "psur"],
}
PSUR_TITLES_EN = {
    "salesVolume": "Sales volume and population (MDCG 2022-21 sect. 4)", "populationEstimate": "Estimated user population",
    "seriousIncidents": "Serious incidents (sect. 5)", "nonSeriousIncidents": "Non-serious incidents",
    "trendSummary": "Trend reports (sect. 6)", "fscaSummary": "FSCA (sect. 7)", "capaSummary": "CAPA (sect. 8)",
    "literatureSummary": "Literature (sect. 9)", "pmcfSummary": "PMCF (sect. 10)",
    "benefitRiskConclusion": "Benefit-risk conclusion (sect. 11)", "actionsTaken": "Actions taken",
}
PSUR_TITLES = {  # MDCG 2022-21 headings for the PSUR payload keys
    "salesVolume": "Verkaufsvolumen und Population (MDCG 2022-21 Abschn. 4)", "populationEstimate": "Geschätzte Anwenderpopulation",
    "seriousIncidents": "Schwerwiegende Vorkommnisse (Abschn. 5)", "nonSeriousIncidents": "Nicht schwerwiegende Vorkommnisse",
    "trendSummary": "Trendberichte (Abschn. 6)", "fscaSummary": "FSCA (Abschn. 7)", "capaSummary": "CAPA (Abschn. 8)",
    "literatureSummary": "Literatur (Abschn. 9)", "pmcfSummary": "PMCF (Abschn. 10)",
    "benefitRiskConclusion": "Schlussfolgerung Nutzen-Risiko (Abschn. 11)", "actionsTaken": "Ergriffene Maßnahmen",
}
_UNSUPPORTED = {"→": "->", "←": "<-", "≤": "<=", "≥": ">=", "≈": "~", "✓": "OK", "✗": "x", "≠": "!=", "‑": "-", "\u202f": " ",
                "Δ": "Delta", "λ": "lambda", "χ": "chi", "²": "2", "α": "alpha"}


def _txt(v: Any) -> str:
    s = "" if v is None else str(v)
    for a, b in _UNSUPPORTED.items():
        s = s.replace(a, b)
    s = s.encode("cp1252", "replace").decode("cp1252")
    return escape(s).replace("\n", "<br/>")


_LANG = {"v": "de"}  # render-time language (rendering is synchronous, one report at a time per call)
_TERMS: dict[str, str] = {}  # IMDRF catalogue terms of the report being rendered


def _label(key: str) -> str:
    """Readable field label (same label map as the report editor, ``reporting.labels``)."""
    return _labels.field_label(key, _LANG["v"])


def _md(text: str) -> str:
    """Minimal Markdown (headings, bullets, bold) -> ReportLab paragraph markup."""
    out = []
    for line in str(text).splitlines():
        s = line.strip()
        m = re.match(r"^(#{1,6})\s+(.*)$", s)
        if m:
            out.append(f"<b>{_txt(m.group(2))}</b>")
            continue
        bullet = re.match(r"^[-*]\s+(.*)$", s)
        body = _txt(bullet.group(1) if bullet else s)
        body = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", body)
        out.append(("• " + body) if bullet else body)
    return "<br/>".join(out)


def _enum_text(field: str, v: Any) -> str | None:
    leaf = field.split(".")[-1]
    if leaf in _labels.ENUM_LIST and isinstance(v, str):
        return ", ".join(_labels.enum_label(leaf, c.strip(), _LANG["v"]) for c in v.split(",") if c.strip())
    if leaf in _labels.ENUMS and isinstance(v, str):
        return _labels.enum_label(leaf, v, _LANG["v"])
    return None


def _codes_text(codes: Any) -> str:
    codes = codes if isinstance(codes, list) else [codes] if codes else []
    return "<br/>".join(_txt(f"{c} – {_TERMS[c]}" if c in _TERMS else c) for c in codes) or "–"


def _styles():
    ss = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=ss["Title"], textColor=NAVY, fontSize=17, leading=21, alignment=TA_LEFT, spaceAfter=2),
        "sub": ParagraphStyle("s", parent=ss["Normal"], textColor=GREY, fontSize=9, leading=12),
        "h2": ParagraphStyle("h2", parent=ss["Heading2"], textColor=NAVY, fontSize=12, leading=15, spaceBefore=10, spaceAfter=4),
        "lbl": ParagraphStyle("l", parent=ss["Normal"], fontName="Helvetica-Bold", fontSize=8.5, leading=11, textColor=NAVY),
        "val": ParagraphStyle("v", parent=ss["Normal"], fontSize=8.5, leading=11),
        "small": ParagraphStyle("sm", parent=ss["Normal"], fontSize=7.5, leading=9.5, textColor=GREY),
    }


def _value_flow(v: Any, st, field: str = "") -> Any:
    leaf = field.split(".")[-1]
    if leaf in _labels.MAP_FIELDS and isinstance(v, dict):
        v = [{"market": k, "count": x} for k, x in v.items()]
    if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
        cols = list(dict.fromkeys(k for x in v for k in x.keys() if k != "series"))[:7]
        data = [[Paragraph(_txt("Markt" if c == "market" and _LANG["v"] == "de" else "Market" if c == "market" else _label(c)),
                           st["lbl"]) for c in cols]]
        for x in v[:200]:
            data.append([Paragraph(_txt(_enum_text(c, x.get(c)) or _scalar(x.get(c))), st["val"]) for c in cols])
        t = Table(data, repeatRows=1, hAlign="LEFT", splitInRow=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), LIGHT), ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return t
    if leaf == "imdrfCodes" and isinstance(v, dict):
        return Paragraph("<br/>".join(f"<b>{_txt(_label(k))}:</b><br/>{_codes_text(x)}" for k, x in v.items()) or "–", st["val"])
    if isinstance(v, list):
        return Paragraph("<br/>".join("• " + _txt(_scalar(x)) for x in v) or "–", st["val"])
    if isinstance(v, dict):
        return Paragraph("<br/>".join(f"<b>{_txt(_label(k))}:</b> {_txt(_enum_text(k, x) or _scalar(x)) or '–'}"
                                      for k, x in v.items()) or "–", st["val"])
    if leaf in _labels.MARKDOWN and isinstance(v, str):
        return Paragraph(_md(v) or "–", st["val"])
    return Paragraph(_txt(_enum_text(leaf, v) or _scalar(v)) or "–", st["val"])


def _scalar(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return _t("yes" if v else "no", _LANG["v"])
    if isinstance(v, dict):
        if set(v) <= {"start", "end"}:
            return " – ".join(str(x) for x in (v.get("start"), v.get("end")) if x)
        return "; ".join(f"{_label(k)}: {_scalar(x)}" for k, x in v.items() if x not in (None, "", [], {}))
    if isinstance(v, list):
        return ", ".join(_scalar(x) for x in v)
    return str(v)


def _kv_table(rows: list[tuple], st, widths=(55 * mm, 125 * mm)) -> Table:
    data = [[Paragraph(_txt(r[0]), st["lbl"]), _value_flow(r[1], st, r[2] if len(r) > 2 else "")] for r in rows]
    t = Table(data, colWidths=widths, hAlign="LEFT", splitInRow=1)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                           ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    return t


def _is_table(v: Any) -> bool:
    return isinstance(v, list) and bool(v) and all(isinstance(x, dict) for x in v)


def _kv_block(rows: list[tuple], st) -> list:
    """Key/value table; lists of records are rendered full-width below their label."""
    out, simple = [], []
    for row in rows:
        k, v, field = (row + ("",))[:3]
        if _is_table(v) or (field.split(".")[-1] in _labels.MAP_FIELDS and isinstance(v, dict)):
            if simple:
                out.append(_kv_table(simple, st))
                simple = []
            out += [Spacer(1, 2 * mm), Paragraph(_txt(k), st["lbl"]), Spacer(1, 1 * mm), _value_flow(v, st, field), Spacer(1, 2 * mm)]
        else:
            simple.append((k, v, field))
    if simple:
        out.append(_kv_table(simple, st))
    return out


def _ordered_sections(rep_type: str, payload: dict) -> list[tuple[str, str, list[tuple[str, Any]]]]:
    general = [(k, v) for k, v in payload.items() if not isinstance(v, dict)]
    blocks = {k: v for k, v in payload.items() if isinstance(v, dict)}
    family = "MIR" if rep_type.startswith("MIR") else rep_type
    order = [k for k in ORDER.get(family, ["general"]) if k == "general" or k in blocks]
    order += [k for k in blocks if k not in order]
    out = []
    for i, k in enumerate(order, 1):
        items = general if k == "general" else list(blocks[k].items())
        if k == "psur":
            rank = {key: i for i, key in enumerate(PSUR_TITLES)}
            items.sort(key=lambda kv: rank.get(kv[0], len(rank)))
        if not items:
            continue
        out.append((k, f"{i}. {_labels.section_title(k, _LANG['v'])}", [(_label(fk), fv, fk) for fk, fv in items]))
    return out


def payload_sha256(payload: dict | None) -> str:
    return hashlib.sha256(json.dumps(payload or {}, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def render_report_pdf(rep, *, case_number: str | None = None, submissions: list | None = None, ledger_hash: str | None = None,
                      generated_by: str = "", lang: str = "de", terms: dict[str, str] | None = None,
                      names: dict[str, str] | None = None) -> bytes:
    names = names or {}
    nm = lambda u: names.get(u, u) if u else "–"  # noqa: E731
    lang = "de" if lang == "de" else "en"
    _LANG["v"] = lang
    _TERMS.clear()
    _TERMS.update(terms or {})
    st = _styles()
    title, template = (TEMPLATES if lang == "de" else TEMPLATES_EN).get(rep.report_type, (rep.report_type, ""))
    draft = rep.approved_at is None
    reference = f"{case_number + ' / ' if case_number else ''}{rep.report_type}-{str(rep.report_id)[:8].upper()} v{rep.version}"
    buf = BytesIO()
    now = datetime.now(timezone.utc)

    def on_page(canvas, doc):
        canvas.saveState()
        w, h = A4
        icon = ASSETS / "cohors-icon.png"
        if icon.exists():
            canvas.drawImage(str(icon), 15 * mm, h - 19 * mm, width=10 * mm, height=11 * mm, preserveAspectRatio=True, mask="auto")
        canvas.setFillColor(NAVY)
        canvas.setFont("Helvetica-Bold", 12)
        canvas.drawString(27 * mm, h - 13 * mm, "COHORS")
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(GREY)
        canvas.drawString(27 * mm, h - 17 * mm, _t("tagline", lang))
        canvas.drawRightString(w - 15 * mm, h - 13 * mm, _plain(reference))
        canvas.drawRightString(w - 15 * mm, h - 17 * mm, f"{_t('status', lang)}: {_labels.enum_label('reportStatus', rep.status, lang)}")
        canvas.setStrokeColor(ORANGE)
        canvas.setLineWidth(1.2)
        canvas.line(15 * mm, h - 21 * mm, w - 15 * mm, h - 21 * mm)
        canvas.setFont("Helvetica", 7)
        canvas.drawString(15 * mm, 10 * mm, f"{_t('generated', lang)} {now:%Y-%m-%d %H:%M} UTC · {_t('fictitious', lang)} · {_t('ledgerHash', lang)} {(ledger_hash or '')[:16]}…")
        if draft:
            canvas.setFillColor(colors.Color(0.75, 0.38, 0.18, alpha=0.13))
            canvas.setFont("Helvetica-Bold", 70)
            canvas.translate(w / 2, h / 2)
            canvas.rotate(40)
            canvas.drawCentredString(0, 0, _t("draft", lang))
        canvas.restoreState()

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=27 * mm, bottomMargin=17 * mm,
                            title=f"Cohors – {title}", author="Cohors PMS prototype", subject=reference)
    story: list = []
    logo = ASSETS / "cohors-logo.png"
    head = [Paragraph(_txt(title), st["title"]), Paragraph(_txt(template), st["sub"]),
            Paragraph(_txt(rep.title or ""), st["sub"])]
    if logo.exists():
        t = Table([[head, Image(str(logo), width=30 * mm, height=26.5 * mm)]], colWidths=(140 * mm, 40 * mm))
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT")]))
        story.append(t)
    else:
        story.extend(head)
    story.append(Spacer(1, 4 * mm))
    meta = [(_t("reportType", lang), _labels.enum_label("reportType", rep.report_type, lang)), (_t("refVersion", lang), reference),
            (_t("status", lang), _labels.enum_label("reportStatus", rep.status, lang)),
            (_t("jurChannel", lang), f"{rep.jurisdiction or '–'} / {rep.channel or '–'}")]
    if rep.period_start or rep.period_end:
        meta.append((_t("period", lang), f"{rep.period_start or ''} – {rep.period_end or ''}"))
    if rep.device_family:
        meta.append((_t("family", lang), rep.device_family))
    story.append(_kv_table(meta, st))

    for _, heading, rows in _ordered_sections(rep.report_type, rep.payload or {}):
        story.append(Paragraph(_txt(heading), st["h2"]))
        story.extend(_kv_block(rows, st))

    story.append(Paragraph(_t("approvals", lang), st["h2"]))
    appr = [(_t("createdBy", lang), f"{nm(rep.created_by)} – {_dt(rep.created_at)}"),
            (_t("updatedBy", lang), f"{nm(rep.updated_by or rep.created_by)} – {_dt(rep.updated_at)}"),
            (_t("approvedBy", lang), f"{nm(rep.approved_by)} – {_dt(rep.approved_at)}" if rep.approved_at
             else _t("notApproved", lang))]
    story.append(_kv_table(appr, st))

    story.append(Paragraph(_t("submission", lang), st["h2"]))
    subs = submissions or []
    if subs:
        # column keys are labels; _label() would re-case them, so keep them as display strings
        rows = [{_t("channel", lang): s.channel, _t("jurisdiction", lang): s.jurisdiction, "Status": s.status,
                 "ACK": s.ack_code, _t("reference", lang): s.eudamed_reference, _t("submitted", lang): _dt(s.submitted_at),
                 _t("acknowledged", lang): _dt(s.acknowledged_at)}
                for s in subs]
        story.append(_value_flow(rows, st))
    else:
        story.append(Paragraph(_t("notSubmitted", lang), st["val"]))

    story.append(Paragraph(_t("integrity", lang), st["h2"]))
    story.append(KeepTogether(_kv_table([
        (_t("sha", lang), payload_sha256(rep.payload)),
        (_t("lastLedger", lang), ledger_hash or "–"),
        (_t("reportId", lang), str(rep.report_id)), (_t("generatedBy", lang), generated_by or "–"),
    ], st)))
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph(_t("disclaimer", lang), st["small"]))
    page_fmt = _t("page", lang)
    canvas_cls = type("_Canvas", (_NumberedCanvas,), {"page_fmt": page_fmt})
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page, canvasmaker=canvas_cls)
    return buf.getvalue()


class _NumberedCanvas(rl_canvas.Canvas):
    """Adds "Page x of y" / "Seite x von y" after layout (total page count is only known at the end)."""

    page_fmt = "Seite {n} von {total}"

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._pages: list[dict] = []

    def showPage(self):
        self._pages.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._pages)
        for state in self._pages:
            self.__dict__.update(state)
            self.setFont("Helvetica", 7)
            self.setFillColor(GREY)
            self.drawRightString(A4[0] - 15 * mm, 10 * mm, self.page_fmt.format(n=self._pageNumber, total=total))
            super().showPage()
        super().save()


def _dt(v) -> str:
    if not v:
        return "–"
    if isinstance(v, datetime):
        return f"{v:%Y-%m-%d %H:%M} UTC"
    return str(v)


def _plain(s: str) -> str:
    return s.encode("cp1252", "replace").decode("cp1252")
