"""Generate two diagrams (SVG + PNG) from the Fabric artifacts in /fabric:

* pms-ontology.svg/.png        – Fabric IQ ontology "PmsOntology" (entities, relationships, rules, live binding)
* pms-semantic-model.svg/.png  – Semantic model "PmsAnalytics" (tables, relationships, measures)

Entities, properties, relationships, rules, tables, columns, sources and measures are read directly from
fabric/ontology/PmsOntology.Ontology and fabric/semantic-model/PmsAnalytics.SemanticModel. This script holds only
the layout and the English labels. If an entry is missing (e.g. a new entity or measure), the script aborts
with a message so that the diagram does not silently drift from the model. The rule statements in rules/*.tmdl are
German model text: the diagram shows their English translations from RULE_STATEMENTS, marked as translated, and the
script aborts as soon as a statement no longer matches the SHA-256 stored with its translation.
Usage: python docs/pilot/architecture/generate_fabric_models.py
"""
from __future__ import annotations

import hashlib
import html
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from generate_architecture import find_browser  # noqa: E402

import shutil  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402

OUT = Path(__file__).parent
ROOT = next(p for p in Path(__file__).resolve().parents if (p / "fabric" / "ontology").is_dir())  # repository root
ONTO_DEF = ROOT / "fabric" / "ontology" / "PmsOntology.Ontology"
SEM_DEF = ROOT / "fabric" / "semantic-model" / "PmsAnalytics.SemanticModel" / "definition"
MIRROR = "mdb_pms_sql"

esc = html.escape
FONT = "Segoe UI, Arial, sans-serif"
ROW = 19          # row height (properties)
HEAD = 50         # header (name + subtitle)
TAG = 22          # binding bar
MAX_ROWS = 10     # visible properties per box, the rest as "… +n more"


def text_w(s: str, size: float = 12) -> float:
    return len(s) * size * 0.56


# ----------------------------------------------------------------------------------------------
# Read TMDL (only the objects needed here)
# ----------------------------------------------------------------------------------------------

def _name(raw: str) -> str:
    raw = raw.strip()
    return raw[1:-1] if len(raw) > 1 and raw[0] == raw[-1] == "'" else raw


def _value(line: str) -> str:
    return line.split(":", 1)[1].strip()


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def read_tables(def_dir: Path) -> dict[str, dict]:
    """tables/*.tmdl: columns, measures (with displayFolder) and partition source."""
    tables = {}
    for fp in sorted((def_dir / "tables").glob("*.tmdl")):
        t = {"columns": [], "measures": [], "mode": "", "schema": "", "entity": ""}
        measure = None
        for line in _lines(fp):
            s = line.strip()
            if line.startswith("table "):
                t["name"] = _name(line[6:])
            elif line.startswith("\tcolumn "):
                t["columns"].append(_name(s[7:]))
                measure = None
            elif line.startswith("\tmeasure "):
                measure = {"name": _name(s[8:].split("=", 1)[0]), "folder": ""}
                t["measures"].append(measure)
            elif line.startswith("\tpartition "):
                measure = None
            elif s.startswith("displayFolder:") and measure is not None:
                measure["folder"] = _value(s)
            elif s.startswith("mode:"):
                t["mode"] = _value(s)
            elif s.startswith("schemaName:"):
                t["schema"] = _value(s)
            elif s.startswith("entityName:"):
                t["entity"] = _value(s)
        tables[t["name"]] = t
    return tables


def read_relationships(path: Path) -> list[dict]:
    rels, cur = [], None
    for line in _lines(path):
        s = line.strip()
        if line.startswith("relationship "):
            cur = {"name": _name(line[13:]), "both": False}
            rels.append(cur)
        elif cur is not None and s.startswith(("fromColumn:", "toColumn:")):
            table, column = _value(s).rsplit(".", 1)
            cur["from" if s.startswith("from") else "to"] = (_name(table), _name(column))
        elif cur is not None and s.startswith("crossFilteringBehavior:"):
            cur["both"] = _value(s) == "bothDirections"
    return rels


def read_ontology() -> tuple[dict, list, list, list]:
    entities = {}
    for fp in sorted((ONTO_DEF / "entities").glob("*.tmdl")):
        e = {"props": []}
        for line in _lines(fp):
            s = line.strip()
            if line.startswith("entity "):
                e["name"] = _name(line[7:])
            elif s.startswith("backingTable:"):
                e["table"] = _value(s)
            elif s.startswith("keyProperty:"):
                e["key"] = _value(s)
            elif line.startswith("\tproperty "):
                e["props"].append(_name(s[9:]))
        entities[e["name"]] = e
    relationships, cur = [], None
    for line in _lines(ONTO_DEF / "entityRelationships.tmdl"):
        s = line.strip()
        if line.startswith("entityRelationship "):
            cur = {"name": _name(line[19:])}
            relationships.append(cur)
        elif cur is not None and s.startswith(("fromEntity:", "toEntity:", "table:")):
            cur[s.split(":", 1)[0]] = _value(s)
    rules = []
    for fp in sorted((ONTO_DEF / "rules").glob("*.tmdl")):
        r, ent = {"entities": {}, "relationships": []}, None
        for line in _lines(fp):
            s = line.strip()
            if line.startswith("rule "):
                r["name"] = _name(line[5:])
            elif s.startswith("statement:"):
                r["statement"] = _value(s)
            elif s.startswith("ruleReferencedEntity "):
                ent = _name(s[21:])
                r["entities"][ent] = []
            elif s.startswith("ruleReferencedProperty ") and ent:
                r["entities"][ent].append(_name(s[23:]))
            elif s.startswith("ruleReferencedRelationship "):
                r["relationships"].append(_name(s[27:]))
        rules.append(r)
    tables = [_name(line[10:]) for line in _lines(ONTO_DEF / "model.tmdl") if line.startswith("ref table ")]
    return entities, relationships, rules, tables


def require(mapping: dict, keys, what: str) -> None:
    missing = sorted(set(keys) - set(mapping))
    stale = sorted(set(mapping) - set(keys))
    if missing or stale:
        raise SystemExit(f"{what}: layout/labels do not match the model – missing: {missing or '-'}, stale: {stale or '-'}")


# ----------------------------------------------------------------------------------------------
# Generic building blocks
# ----------------------------------------------------------------------------------------------

class Box:
    def __init__(self, key, x, y, w, title, subtitle, tag, rows, color, more=0, badges=()):
        self.key, self.x, self.y, self.w = key, x, y, w
        self.title, self.subtitle, self.tag, self.rows = title, subtitle, tag, rows
        self.color, self.more, self.badges = color, more, badges
        self.h = HEAD + TAG + ROW * (len(rows) + (1 if more else 0)) + 10

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def cy(self):
        return self.y + self.h / 2

    def border_point(self, tx, ty):
        """Intersection of the line center→(tx,ty) with the rectangle border."""
        dx, dy = tx - self.cx, ty - self.cy
        if dx == 0 and dy == 0:
            return self.cx, self.cy
        sx = (self.w / 2) / abs(dx) if dx else math.inf
        sy = (self.h / 2) / abs(dy) if dy else math.inf
        s = min(sx, sy)
        return self.cx + dx * s, self.cy + dy * s

    def svg(self) -> str:
        c = self.color
        o = [f'<g><rect x="{self.x + 3}" y="{self.y + 4}" width="{self.w}" height="{self.h}" rx="8" fill="#000" opacity="0.07"/>',
             f'<rect x="{self.x}" y="{self.y}" width="{self.w}" height="{self.h}" rx="8" fill="#fff" stroke="{c["stroke"]}" stroke-width="1.6"/>',
             f'<path d="M{self.x},{self.y + HEAD} v-{HEAD - 8} a8,8 0 0 1 8,-8 h{self.w - 16} a8,8 0 0 1 8,8 v{HEAD - 8} z" fill="{c["head"]}"/>',
             f'<text x="{self.x + 12}" y="{self.y + 22}" font-size="15.5" font-weight="700" fill="{c["text"]}">{esc(self.title)}</text>',
             f'<text x="{self.x + 12}" y="{self.y + 40}" font-size="11.5" fill="{c["text"]}" opacity="0.92">{esc(self.subtitle)}</text>',
             f'<rect x="{self.x}" y="{self.y + HEAD}" width="{self.w}" height="{TAG}" fill="#E6F4F1"/>',
             f'<text x="{self.x + 12}" y="{self.y + HEAD + 15}" font-size="11" fill="#0B6A5B" font-weight="600">{esc(self.tag)}</text>']
        y = self.y + HEAD + TAG + 16
        for name, kind in self.rows:
            if kind == "key":
                o.append(f'<text x="{self.x + 12}" y="{y}" font-size="11" font-weight="700" fill="#A4262C">PK</text>')
                o.append(f'<text x="{self.x + 38}" y="{y}" font-size="12" font-weight="700" fill="#201F1E">{esc(name)}</text>')
            elif kind == "fk":
                o.append(f'<text x="{self.x + 12}" y="{y}" font-size="11" font-weight="700" fill="#5C2E91">FK</text>')
                o.append(f'<text x="{self.x + 38}" y="{y}" font-size="12" fill="#201F1E">{esc(name)}</text>')
            else:
                o.append(f'<text x="{self.x + 38}" y="{y}" font-size="12" fill="#3B3A39">{esc(name)}</text>')
            y += ROW
        if self.more:
            o.append(f'<text x="{self.x + 38}" y="{y}" font-size="11.5" font-style="italic" fill="#8A8886">… +{self.more} more</text>')
        for i, b in enumerate(self.badges):
            bx = self.x + self.w - 22 - i * 34
            o.append(f'<rect x="{bx - 14}" y="{self.y - 11}" width="30" height="20" rx="10" fill="#C239B3"/>'
                     f'<text x="{bx + 1}" y="{self.y + 3}" font-size="11" font-weight="700" text-anchor="middle" fill="#fff">{b}</text>')
        o.append('</g>')
        return "".join(o)


def limit_rows(rows: list) -> tuple[list, int]:
    return rows[:MAX_ROWS], max(0, len(rows) - MAX_ROWS)


def edge_svg(a: Box, b: Box, label: str, color="#605E5C", end_a="", end_b="", badge="", dashed=False, offset=(0, 0), lab_t=0.5):
    x1, y1 = a.border_point(b.cx, b.cy)
    x2, y2 = b.border_point(a.cx, a.cy)
    dash = ' stroke-dasharray="7 5"' if dashed else ""
    o = [f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" stroke-width="1.8"{dash} marker-end="url(#arr)"/>']
    ux, uy = (x2 - x1), (y2 - y1)
    ln = math.hypot(ux, uy) or 1
    ux, uy = ux / ln, uy / ln
    nx, ny = -uy, ux
    for (px, py, txt, sgn) in ((x1, y1, end_a, 1), (x2, y2, end_b, -1)):
        if txt:
            tx = px + sgn * ux * 16 + nx * 11
            ty = py + sgn * uy * 16 + ny * 11 + 4
            o.append(f'<text x="{tx:.1f}" y="{ty:.1f}" font-size="13" font-weight="700" text-anchor="middle" fill="{color}">{esc(txt)}</text>')
    if label:
        mx, my = x1 + (x2 - x1) * lab_t + offset[0], y1 + (y2 - y1) * lab_t + offset[1]
        lines = label.split("\n")
        wmax = max(text_w(s, 11.5) for s in lines) + 14
        hh = 16 * len(lines) + 4
        o.append(f'<rect x="{mx - wmax / 2:.1f}" y="{my - hh / 2:.1f}" width="{wmax:.1f}" height="{hh}" rx="4" fill="#fff" stroke="{color}" stroke-width="0.8"/>')
        for i, s in enumerate(lines):
            style = ' font-style="italic"' if i else ""
            o.append(f'<text x="{mx:.1f}" y="{my - hh / 2 + 15 + 16 * i:.1f}" font-size="11.5" text-anchor="middle" fill="#201F1E"'
                     f'{style}>{esc(s)}</text>')
        if badge:
            bx = mx + wmax / 2 + 4
            o.append(f'<rect x="{bx:.1f}" y="{my - 10:.1f}" width="30" height="20" rx="10" fill="#C239B3"/>'
                     f'<text x="{bx + 15:.1f}" y="{my + 4:.1f}" font-size="11" font-weight="700" text-anchor="middle" fill="#fff">{badge}</text>')
    return "".join(o)


def svg_doc(w, h, body, title, subtitle) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{FONT}">'
            '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" orient="auto-start-reverse">'
            '<path d="M0,0 L10,5 L0,10 z" fill="#605E5C"/></marker></defs>'
            f'<rect width="{w}" height="{h}" fill="#FAF9F8"/>'
            f'<text x="30" y="44" font-size="26" font-weight="600" fill="#201F1E">{esc(title)}</text>'
            f'<text x="30" y="70" font-size="14" fill="#605E5C">{esc(subtitle)}</text>'
            + body + '</svg>')


def wrap(s: str, width_px: float, size: float = 12) -> list[str]:
    words, lines, cur = s.split(" "), [], ""  # plain spaces only: "\u00a0" keeps words together
    for wd in words:
        cand = (cur + " " + wd).strip()
        if text_w(cand, size) > width_px and cur:
            lines.append(cur)
            cur = wd
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


def legend_box(x, y, color, text) -> str:
    return (f'<rect x="{x}" y="{y}" width="22" height="16" rx="3" fill="{color["head"]}"/>'
            f'<text x="{x + 32}" y="{y + 13}" font-size="12.5" fill="#323130">{esc(text)}</text>')


def render_png(svg_path: Path, png_path: Path, w: int, h: int, scale: float = 1.5) -> bool:
    browser = find_browser()
    if not browser:
        print("No Edge/Chrome found – PNG skipped.")
        return False
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        page = Path(tmp) / "render.html"
        page.write_text(f'<html><body style="margin:0"><img src="{svg_path.as_uri()}" width="{w}" height="{h}"></body></html>', encoding="utf-8")
        if png_path.exists():
            png_path.unlink()
        proc = subprocess.Popen([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                                 f"--user-data-dir={Path(tmp) / 'profile'}", f"--force-device-scale-factor={scale}",
                                 f"--window-size={w},{h}", f"--screenshot={png_path}", page.as_uri()],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline, last = time.monotonic() + 120, -1
        while time.monotonic() < deadline and proc.poll() is None:
            size = png_path.stat().st_size if png_path.exists() else -1
            if size > 0 and size == last:
                break
            last = size
            time.sleep(1)
        if proc.poll() is None:
            if shutil.which("taskkill"):
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
            proc.kill()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                print("Warning: headless browser did not exit cleanly.")
    return png_path.exists()


# ----------------------------------------------------------------------------------------------
# 1) Ontology PmsOntology
# ----------------------------------------------------------------------------------------------

C_MASTER = {"head": "#0F6CBD", "stroke": "#0F6CBD", "text": "#FFFFFF"}
C_VIG = {"head": "#CA5010", "stroke": "#CA5010", "text": "#FFFFFF"}
C_REP = {"head": "#107C10", "stroke": "#107C10", "text": "#FFFFFF"}
C_PLAN = {"head": "#5C2E91", "stroke": "#5C2E91", "text": "#FFFFFF"}

ENTITY_LAYOUT = {  # entity: (x, y, subtitle, domain)
    "Actor": (60, 130, "Economic operator (SRN)", C_MASTER),
    "Certificate": (520, 130, "Notified body certificate", C_MASTER),
    "RegulatoryReport": (1000, 130, "MIR · FSCA · Trend/MTR · PSR · PSUR", C_REP),
    "Submission": (1480, 130, "Submission to EUDAMED/MHRA", C_REP),
    "DeviceMaster": (60, 560, "Class III device master data", C_MASTER),
    "Case": (1000, 560, "Vigilance case / incident", C_VIG),
    "TrendSignal": (1480, 560, "Statistical trend signal", C_VIG),
    "PmsPlanIndicator": (1930, 560, "Indicator from the PMS plan", C_PLAN),
    "Lot": (60, 1010, "Lot / serial number (UDI-PI)", C_MASTER),
    "Signal": (520, 1010, "Incoming signal (hospital, literature, …)", C_VIG),
    "ImdrfCode": (1480, 1010, "IMDRF code (Annex A/E/F)", C_MASTER),
}
RELATIONSHIP_LABELS = {  # entityRelationship: (label, options)
    "Certificate Issued To Actor": ("issued to", {}),
    "Device Manufactured By": ("manufactured by", {}),
    "Device Covered By Certificate": ("covered by", {}),
    "Lot Of Device": ("lot of", {}),
    "Signal About Device": ("concerns device", {"lab_t": 0.45}),
    "Signal About Lot": ("concerns lot", {}),
    "Case Concerns Device": ("concerns device", {"lab_t": 0.55}),
    "Case Concerns Lot": ("concerns lot", {"lab_t": 0.3}),
    "Case Based On Signal": ("based on", {"lab_t": 0.55}),
    "Case Coded As": ("coded as", {"lab_t": 0.4}),
    "Report For Case": ("report for", {}),
    "Submission Of Report": ("submits", {}),
    "Trend Signal For Indicator": ("for indicator", {}),
    "Trend Signal For Code": ("for code", {}),
    "Trend Signal Raised Case": ("raises case", {"lab_t": 0.62}),
}
RULE_ORDER = ["IncidentRateDenominator", "SeriousIncidentReportingDeadline", "TrendBreachRequiresCase"]
# rules/*.tmdl state the rules in German (deployed model text, unchanged). The diagram shows these English
# translations; the SHA-256 of the German statement makes the script abort as soon as the model text changes.
RULE_STATEMENTS = {  # rule: (SHA-256 of the German statement, English translation)
    "IncidentRateDenominator": (
        "5104b74c8e73def559475675969e7a5d202ba88d2fa61d12baecb396fa1105f3",
        "The incidence rate per 1,000 implants of a PMS plan indicator counts countable signals (Signal.is_countable = 1: "
        "no duplicate, no evaluation data, source HOSPITAL, PATIENT or EUDAMED, event date and device known) in the "
        "quarter of the event date (event_quarter) per device family, optionally filtered by IMDRF code, market "
        "(= jurisdiction) and serious_only (true = serious only, false = non-serious only). The denominator is the number "
        "of units implanted in the same quarter (lot_exposure.period_start in the quarter, not cumulative; from "
        "pms_analytics). Cases are not the counting unit. Rates are reported to 4 decimal places; baseline = the "
        "preceding baseline_quarters quarters, pooled (sum of events / sum of implants)."),
    "SeriousIncidentReportingDeadline": (
        "b9666ad91a1a533d081c3cf89f254c02868ce06783db5e19bc27a86b00a30759",
        "A serious incident (Case.is_serious) must be reported no later than 15 days after awareness_date; 2 days in the "
        "event of a serious public health threat, 10 days in the event of death or an unanticipated serious "
        "deterioration in a person's state of health (Art. 87 MDR)."),
    "TrendBreachRequiresCase": (
        "e190e71dfefc0cb439bfb2a2553191e656fd51497321821b58b650974704df62",
        "A trend signal with is_breach = true must raise a case (Trend Signal Raised Case) and leads to a trend report "
        "under Art. 88 MDR."),
}


def pk(n):
    return (n, "key")


def fk(n):
    return (n, "fk")


def plain(n):
    return (n, "")


def ontology():
    entities, relationships, rules, tables = read_ontology()
    require(ENTITY_LAYOUT, entities, "Ontology entities")
    require(RELATIONSHIP_LABELS, [r["name"] for r in relationships], "Ontology relationships")
    require(dict.fromkeys(RULE_ORDER), [r["name"] for r in rules], "Ontology rules")
    require(RULE_STATEMENTS, [r["name"] for r in rules], "Ontology rule translations")
    for r in rules:
        digest, english = RULE_STATEMENTS[r["name"]]
        actual = hashlib.sha256(r["statement"].encode("utf-8")).hexdigest()
        if actual != digest:
            raise SystemExit(f"Ontology rule {r['name']}: the statement in rules/*.tmdl has changed (SHA-256 {actual}) – "
                             "update the English translation and its hash in RULE_STATEMENTS.")
        r["statement"] = english
    rules.sort(key=lambda r: RULE_ORDER.index(r["name"]))
    rule_id = {r["name"]: f"R{i + 1}" for i, r in enumerate(rules)}
    ent_badges = {e: [] for e in entities}
    rel_badge = {}
    for r in rules:
        for e in r["entities"]:
            ent_badges[e].append(rule_id[r["name"]])
        for rel in r["relationships"]:
            rel_badge[rel] = rule_id[r["name"]]

    W, H = 2330, 1590
    BW = 300
    keys = {e["key"] for e in entities.values()}
    E = {}
    for name, e in entities.items():
        x, y, sub, col = ENTITY_LAYOUT[name]
        rows = [pk(e["key"])] + [fk(p) if p in keys else plain(p) for p in e["props"] if p != e["key"]]
        rows, more = limit_rows(rows)
        E[name] = Box(name, x, y, BW, name, sub, f"⇄ pms_ontology.{e['table']}", rows, col, more, tuple(ent_badges[name]))

    body = []
    for r in relationships:
        label, kw = RELATIONSHIP_LABELS[r["name"]]
        link = r.get("table")
        if link:
            label += f"\nn:m · {link}"
        badge = rel_badge.get(r["name"], "")
        body.append(edge_svg(E[r["fromEntity"]], E[r["toEntity"]], label, end_a="n", end_b="m" if link else "1", badge=badge, **kw))
    body += [e.svg() for e in E.values()]

    # Legend: domains
    lx, ly = 60, 1370
    body.append(f'<text x="{lx}" y="{ly}" font-size="15" font-weight="600" fill="#201F1E">Legend</text>')
    items = [(C_MASTER, "Master data (device, actor, code)"), (C_VIG, "Vigilance (signal, case, trend)"),
             (C_REP, "Regulatory reporting"), (C_PLAN, "PMS plan")]
    for i, (c, t) in enumerate(items):
        body.append(legend_box(lx, ly + 18 + i * 26, c, t))
    y = ly + 18 + 4 * 26
    body.append(f'<text x="{lx}" y="{y + 13}" font-size="12" font-weight="700" fill="#A4262C">PK</text>'
                f'<text x="{lx + 32}" y="{y + 13}" font-size="12.5" fill="#323130">Key property (keyProperty)   </text>'
                f'<text x="{lx + 260}" y="{y + 13}" font-size="12" font-weight="700" fill="#5C2E91">FK</text>'
                f'<text x="{lx + 290}" y="{y + 13}" font-size="12.5" fill="#323130">Reference to another entity</text>')
    y += 26
    body.append(f'<rect x="{lx}" y="{y}" width="172" height="18" fill="#E6F4F1"/><text x="{lx + 8}" y="{y + 13}" font-size="11" '
                f'font-weight="600" fill="#0B6A5B">⇄ pms_ontology.&lt;view&gt;</text>'
                f'<text x="{lx + 184}" y="{y + 13}" font-size="12.5" fill="#323130">Binding (backingTable) to a view on mirror {MIRROR}</text>')
    y += 26
    body.append(f'<text x="{lx}" y="{y + 13}" font-size="12.5" fill="#323130">Arrow = entityRelationship (from → to), cardinality n → 1 '
                'or n : m via link view</text>')

    # Rules (references straight from rules/*.tmdl, statements from RULE_STATEMENTS)
    rx, ry = 720, 1350
    body.append(f'<text x="{rx}" y="{ry + 20}" font-size="15" font-weight="600" fill="#201F1E">Ontology rules (rules/*.tmdl)'
                '<tspan font-size="12.5" font-weight="400" fill="#605E5C"> – statements translated from the German model text</tspan></text>')
    rw = (W - rx - 40 - 2 * 18) / 3
    for i, r in enumerate(rules):
        x = rx + i * (rw + 18)
        refs = [f"{e}.{', '.join(props)}" if props else e for e, props in r["entities"].items()]
        refs += [f'relationship "{RELATIONSHIP_LABELS[rel][0]}"'.replace(" ", "\u00a0") for rel in r["relationships"]]
        lines = wrap(r["statement"], rw - 24, 12)
        refl = wrap("Refs: " + " · ".join(refs), rw - 24, 11)
        hh = 46 + 17 * len(lines) + 16 * len(refl) + 10
        y = ry + 34
        body.append(f'<rect x="{x}" y="{y}" width="{rw:.0f}" height="{hh}" rx="6" fill="#FDF3FB" stroke="#C239B3" stroke-width="1.4"/>'
                    f'<rect x="{x + 10}" y="{y + 10}" width="30" height="20" rx="10" fill="#C239B3"/>'
                    f'<text x="{x + 25}" y="{y + 24}" font-size="11" font-weight="700" text-anchor="middle" fill="#fff">{rule_id[r["name"]]}</text>'
                    f'<text x="{x + 50}" y="{y + 25}" font-size="13.5" font-weight="700" fill="#201F1E">{esc(r["name"])}</text>')
        ty = y + 48
        for s in lines:
            body.append(f'<text x="{x + 12}" y="{ty}" font-size="12" fill="#323130">{esc(s)}</text>')
            ty += 17
        for s in refl:
            s = s.replace("\u00a0", " ")
            body.append(f'<text x="{x + 12}" y="{ty + 4}" font-size="11" font-style="italic" fill="#8A3B82">{esc(s)}</text>')
            ty += 16
        H = max(H, ty + 40)  # the canvas grows with the rule text (the English translations in RULE_STATEMENTS)

    # Live binding to the mirror (bottom right corner)
    by_table = {e["table"]: name for name, e in entities.items()}
    by_table.update({r["table"]: f'"{RELATIONSHIP_LABELS[r["name"]][0]}" (n:m)' for r in relationships if r.get("table")})
    missing = [t for t in tables if t not in by_table]
    if missing:
        raise SystemExit(f"Ontology tables without entity/relationship: {missing}")
    gx, gy, gw = 1930, 1010, 340
    gh = 58 + 19 * len(tables) + 8
    body.append(f'<rect x="{gx}" y="{gy}" width="{gw}" height="{gh}" rx="8" fill="#fff" stroke="#0B6A5B" stroke-width="1.6"/>'
                f'<rect x="{gx}" y="{gy}" width="{gw}" height="44" rx="8" fill="#0B6A5B"/><rect x="{gx}" y="{gy + 30}" width="{gw}" height="14" fill="#0B6A5B"/>'
                f'<text x="{gx + 12}" y="{gy + 20}" font-size="14.5" font-weight="700" fill="#fff">Mirror {MIRROR} · SQL endpoint</text>'
                f'<text x="{gx + 12}" y="{gy + 37}" font-size="11.5" fill="#fff">View pms_ontology.* → entity / relationship</text>')
    y = gy + 62
    for t in tables:
        body.append(f'<text x="{gx + 12}" y="{y}" font-size="12" fill="#0B6A5B" font-weight="600">{t}</text>'
                    f'<text x="{gx + 185}" y="{y}" font-size="12" fill="#323130">→ {esc(by_table[t])}</text>')
        y += 19

    title = 'Fabric IQ ontology "PmsOntology" – entities, relationships, rules and live binding'
    sub = (f"Source: fabric/ontology/PmsOntology.Ontology ({len(entities)} entities, {len(relationships)} relationships, {len(rules)} rules) · "
           f"Data: views pms_ontology.* at the SQL analytics endpoint of mirror {MIRROR} (continuous mirroring on weekdays, weekend pause Fri 20:00–Mon 06:00) · "
           "Used by: Fabric Data Agent → Foundry agents 3/4")
    return W, H, svg_doc(W, H, "".join(body), title, sub)


# ----------------------------------------------------------------------------------------------
# 2) Semantic model PmsAnalytics
# ----------------------------------------------------------------------------------------------

C_MIRROR = {"head": "#0F6CBD", "stroke": "#0F6CBD", "text": "#FFFFFF"}
C_TREND = {"head": "#5C2E91", "stroke": "#5C2E91", "text": "#FFFFFF"}
C_KPI = {"head": "#CA5010", "stroke": "#CA5010", "text": "#FFFFFF"}
C_STATE = {"head": "#038387", "stroke": "#038387", "text": "#FFFFFF"}

TABLE_LAYOUT = {  # table: (x, y, width, subtitle)
    "plan_indicator": (60, 160, 300, "Indicators of the PMS plan"),
    "indicator": (520, 160, 330, "Result per indicator (current quarter)"),
    "indicator_series": (1010, 130, 310, "Quarterly series per indicator"),
    "indicator_cusum": (1010, 470, 310, "Expectation and CUSUM per quarter"),
    "family_rate": (1400, 130, 300, "Rate per device family and quarter"),
    "kpi_open_cases": (60, 820, 330, "Open cases per status"),
    "kpi_ai_override": (470, 820, 330, "Decisions and AI overrides"),
    "kpi_submissions": (880, 820, 330, "Submissions per ack code"),
    "kpi_reports": (60, 1030, 330, "Reports per type and status"),
    "kpi_reportability": (470, 1030, 330, "Reportability decisions per category"),
    "kpi_submission_timing": (880, 1030, 330, "Submissions and ack time per channel"),
    "data_freshness": (1290, 1030, 330, "Data state: replicated heartbeat"),
}
MEASURE_LABELS = {
    "Family Events": "Events per device family",
    "Family Implants": "Implants (exposure) per family",
    "Family Rate per 1000": "Events × 1000 / implants",
    "Current Events": "Events in the current quarter",
    "Current Implants": "Implants in the current quarter",
    "Baseline Events": "Events in the baseline quarters",
    "Baseline Implants": "Implants in the baseline quarters",
    "Rate per 1000": "Current rate per 1000 implants",
    "Baseline Rate per 1000": "Baseline rate per 1000 implants",
    "Expected Events": "Baseline rate × current implants",
    "Observed to Expected Ratio": "Observed / expected (O/E)",
    "Poisson p-Value": "1 − POISSON.DIST(n − 1, λ, cumulative)",
    "Plan Threshold": "Threshold from the PMS plan",
    "Trend Flag": "Rule per method, rounding as in the backend",
    "CUSUM S": "Upper CUSUM (k = 0.5) with reset",
    "CUSUM Earlier Max": "Max. CUSUM before the current quarter",
    "Indicators": "Number of indicators",
    "Indicators in Breach": "Indicators with Trend Flag",
    "Consistency Deviations": "DAX ↔ view result, target 0",
    "Open Cases": "Open cases",
    "AI Override Rate %": "Share of overridden AI proposals",
    "Submission Count": "Submissions",
    "Submissions Acknowledged": "Submissions with ack code",
    "Report Count": "Reports",
    "Approved Reports": "Approved reports",
    "MIR Reports": "MIR (all report stages)",
    "FSCA Reports": "FSCA",
    "Trend Reports (MTR)": "Trend reports (MTR)",
    "PSR Reports": "PSR (periodic summary reports)",
    "PSUR Reports": "PSUR",
    "Reportability Decisions": "Reportability decisions",
    "Reportable Share %": "Share of reportable decisions",
    "Submissions per Channel": "Submissions per channel",
    "Acknowledged Submissions": "Acknowledged submissions",
    "Avg Ack Time (h)": "Average time to acknowledgement",
    "Data As Of": "Last replicated heartbeat (UTC)",
    "Data Lag Seconds": "Seconds since this heartbeat",
    "Data Freshness": "current / delayed / unverified",
    "Last Change Replicated": "Last replicated business change (info only)",
}
FOLDER_COLORS = {"0 Data State": "#038387", "1 Rates": "#0F6CBD", "2 Trend (Art. 88)": "#5C2E91", "3 Operations": "#CA5010",
                 "4 Reporting": "#107C10", "9 Consistency": "#605E5C"}


def semantic_model():
    tables = read_tables(SEM_DEF)
    rels = read_relationships(SEM_DEF / "relationships.tmdl")
    require(TABLE_LAYOUT, tables, "Semantic model tables")
    measures = [(m, t) for t in tables.values() for m in t["measures"]]
    require(MEASURE_LABELS, [m["name"] for m, _ in measures], "Semantic model measures")
    unknown = sorted({m["folder"] for m, _ in measures} - set(FOLDER_COLORS))
    if unknown:
        raise SystemExit(f"displayFolder without color: {unknown}")

    W, H = 2330, 1330
    to_cols = {r["to"] for r in rels}
    from_cols = {r["from"] for r in rels}
    T = {}
    for name, t in tables.items():
        x, y, w, sub = TABLE_LAYOUT[name]
        if t["mode"] != "directLake" or not t["schema"]:
            raise SystemExit(f"Table {name}: expected a Direct Lake partition with a source, found mode={t['mode']!r}")
        rows = [pk(c) if (name, c) in to_cols else fk(c) if (name, c) in from_cols else plain(c) for c in t["columns"]]
        rows.sort(key=lambda r: {"key": 0, "fk": 1}.get(r[1], 2))
        rows, more = limit_rows(rows)
        n = len(t["measures"])
        col = (C_MIRROR if t["schema"] == "pms" else C_KPI if name.startswith("kpi_")
               else C_STATE if name == "data_freshness" else C_TREND)
        T[name] = Box(name, x, y, w, name, f"{sub} · {n} measure{'s' if n != 1 else ''}" if n else sub, f"⇄ {t['schema']}.{t['entity']}", rows, col, more)

    body = ['<text x="60" y="118" font-size="15" font-weight="600" fill="#201F1E">Trend under Art. 88 MDR: rates, baseline, Poisson, CUSUM</text>',
            '<text x="60" y="800" font-size="15" font-weight="600" fill="#201F1E">Operations and reporting KPIs, data state (standalone tables without relationships)</text>']
    for r in rels:
        a, b = T[r["from"][0]], T[r["to"][0]]
        label = r["from"][1] + ("\nbidirectional filtering" if r["both"] else "")
        # Short horizontal edge: label above it so that the arrow and cardinalities stay visible
        offset = (0, -34) if abs(a.cy - b.cy) < 40 else (0, 0)
        body.append(edge_svg(a, b, label, end_a="*", end_b="1", offset=offset))
    body += [t.svg() for t in T.values()]

    # Measures by displayFolder
    mx, my, mw = 1760, 100, 530
    folders = sorted({m["folder"] for m, _ in measures})
    mh = 64 + len(measures) * 19 + len(folders) * 34 + 10
    body.append(f'<rect x="{mx}" y="{my}" width="{mw}" height="{mh}" rx="8" fill="#fff" stroke="#5C2E91" stroke-width="1.6"/>'
                f'<text x="{mx + 14}" y="{my + 26}" font-size="16" font-weight="700" fill="#201F1E">Measures ({len(measures)})</text>'
                f'<text x="{mx + 14}" y="{my + 46}" font-size="11.5" fill="#605E5C">grouped by displayFolder · count per home table in the table header</text>')
    y = my + 64
    for folder in folders:
        body.append(f'<rect x="{mx + 10}" y="{y}" width="{mw - 20}" height="24" rx="4" fill="{FOLDER_COLORS[folder]}"/>'
                    f'<text x="{mx + 20}" y="{y + 17}" font-size="13" font-weight="700" fill="#fff">{esc(folder)}</text>')
        y += 34
        for m, t in measures:
            if m["folder"] != folder:
                continue
            body.append(f'<text x="{mx + 22}" y="{y + 9}" font-size="12" font-weight="600" fill="#201F1E">{esc(m["name"])}</text>'
                        f'<text x="{mx + 250}" y="{y + 9}" font-size="11.5" fill="#605E5C">{esc(MEASURE_LABELS[m["name"]])}</text>')
            y += 19
    if my + mh > H:
        raise SystemExit(f"Measure list does not fit into the diagram (H={H}).")

    # Legend / notes
    lx, ly = 60, 1235
    body.append(f'<text x="{lx}" y="{ly}" font-size="15" font-weight="600" fill="#201F1E">Legend</text>')
    notes = [(C_MIRROR, "Mirrored table pms.* (Direct Lake)"), (C_TREND, "View pms_analytics.* for trend"),
             (C_KPI, "View pms_analytics.* for KPIs"), (C_STATE, "View pms_analytics.v_data_freshness")]
    for i, (c, t) in enumerate(notes):
        body.append(legend_box(lx + i * 380, ly + 14, c, t))
    body.append(f'<text x="{lx}" y="{ly + 56}" font-size="12.5" fill="#323130">'
                f'Storage mode: Direct Lake on SQL at the SQL analytics endpoint of mirror {MIRROR} (directLakeBehavior: automatic). '
                'Views fall back to DirectQuery automatically. Relationships: * : 1, label = key column.</text>')
    body.append(f'<text x="{lx}" y="{ly + 78}" font-size="12.5" fill="#323130">'
                'Used by: Power BI reports (MTR, PSR, PSUR), Fabric Data Agent (datasource.analytics-model.json) → Foundry agents 3/4. '
                'The backend reads the same views via TDS only if v_replication_watermark matches Azure SQL; '
                'otherwise, or during an outage, it computes on Azure SQL (calc_source = sql_fallback).</text>')

    title = 'Semantic model "PmsAnalytics" – tables, relationships and measures'
    sub = (f"Source: fabric/semantic-model/PmsAnalytics.SemanticModel ({len(tables)} tables, {len(rels)} relationships, "
           f"{len(measures)} measures) · Data: views pms_analytics.* and table pms.pms_plan_indicator on mirror {MIRROR}")
    return W, H, svg_doc(W, H, "".join(body), title, sub)


def main():
    for name, fn in (("pms-ontology", ontology), ("pms-semantic-model", semantic_model)):
        w, h, svg = fn()
        sp = OUT / f"{name}.svg"
        sp.write_text(svg, encoding="utf-8")
        ok = render_png(sp, OUT / f"{name}.png", w, h)
        print(f"{sp.name} ({w}x{h}) – PNG {'ok' if ok else 'missing'}")


if __name__ == "__main__":
    main()
