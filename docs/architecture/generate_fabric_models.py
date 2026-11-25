"""Erzeugt zwei Diagramme (SVG + PNG) aus den Fabric-Artefakten in /fabric:

* pms-ontology.svg/.png        – Fabric-IQ-Ontologie "PmsOntology" (Entitäten, Beziehungen, Regeln, Live-Bindung)
* pms-semantic-model.svg/.png  – Semantisches Modell "PmsAnalytics" (Tabellen, Beziehungen, Measures)

Entitäten, Eigenschaften, Beziehungen, Regeln, Tabellen, Spalten, Quellen und Measures werden direkt aus
fabric/ontology/PmsOntology.Ontology und fabric/semantic-model/PmsAnalytics.SemanticModel gelesen. Hier stehen nur
Layout und deutsche Beschriftungen. Fehlt dafür ein Eintrag (z. B. neue Entität oder neues Measure), bricht das Skript
mit einer Meldung ab, damit das Diagramm nicht still vom Modell abweicht.
Aufruf: python docs/architecture/generate_fabric_models.py
"""
from __future__ import annotations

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
ROOT = OUT.parents[1]
ONTO_DEF = ROOT / "fabric" / "ontology" / "PmsOntology.Ontology"
SEM_DEF = ROOT / "fabric" / "semantic-model" / "PmsAnalytics.SemanticModel" / "definition"
MIRROR = "mdb_pms_sql"

esc = html.escape
FONT = "Segoe UI, Arial, sans-serif"
ROW = 19          # Zeilenhöhe Eigenschaften
HEAD = 50         # Kopf (Name + Untertitel)
TAG = 22          # Bindungsleiste
MAX_ROWS = 10     # sichtbare Eigenschaften je Box, Rest als „… +n weitere“


def text_w(s: str, size: float = 12) -> float:
    return len(s) * size * 0.56


# ----------------------------------------------------------------------------------------------
# TMDL lesen (nur die hier benötigten Objekte)
# ----------------------------------------------------------------------------------------------

def _name(raw: str) -> str:
    raw = raw.strip()
    return raw[1:-1] if len(raw) > 1 and raw[0] == raw[-1] == "'" else raw


def _value(line: str) -> str:
    return line.split(":", 1)[1].strip()


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def read_tables(def_dir: Path) -> dict[str, dict]:
    """tables/*.tmdl: Spalten, Measures (mit displayFolder) und Partitionsquelle."""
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
        raise SystemExit(f"{what}: Layout/Beschriftung passt nicht zum Modell – fehlt: {missing or '-'}, veraltet: {stale or '-'}")


# ----------------------------------------------------------------------------------------------
# Generische Bausteine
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
        """Schnittpunkt der Linie Mittelpunkt→(tx,ty) mit dem Rechteckrand."""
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
            o.append(f'<text x="{self.x + 38}" y="{y}" font-size="11.5" font-style="italic" fill="#8A8886">… +{self.more} weitere</text>')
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
    words, lines, cur = s.split(), [], ""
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
        print("Kein Edge/Chrome gefunden – PNG übersprungen.")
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
                print("Warnung: Headless-Browser wurde nicht sauber beendet.")
    return png_path.exists()


# ----------------------------------------------------------------------------------------------
# 1) Ontologie PmsOntology
# ----------------------------------------------------------------------------------------------

C_MASTER = {"head": "#0F6CBD", "stroke": "#0F6CBD", "text": "#FFFFFF"}
C_VIG = {"head": "#CA5010", "stroke": "#CA5010", "text": "#FFFFFF"}
C_REP = {"head": "#107C10", "stroke": "#107C10", "text": "#FFFFFF"}
C_PLAN = {"head": "#5C2E91", "stroke": "#5C2E91", "text": "#FFFFFF"}

ENTITY_LAYOUT = {  # Entität: (x, y, Untertitel, Domäne)
    "Actor": (60, 130, "Wirtschaftsakteur (SRN)", C_MASTER),
    "Certificate": (520, 130, "Zertifikat der Benannten Stelle", C_MASTER),
    "RegulatoryReport": (1000, 130, "MIR · FSCA · Trend/MTR · PSR · PSUR", C_REP),
    "Submission": (1480, 130, "Übermittlung EUDAMED/MHRA", C_REP),
    "DeviceMaster": (60, 560, "Produktstamm Klasse III", C_MASTER),
    "Case": (1000, 560, "Vigilanzfall / Vorkommnis", C_VIG),
    "TrendSignal": (1480, 560, "Statistisches Trendsignal", C_VIG),
    "PmsPlanIndicator": (1930, 560, "Indikator aus dem PMS-Plan", C_PLAN),
    "Lot": (60, 1010, "Charge / Serie (UDI-PI)", C_MASTER),
    "Signal": (520, 1010, "Eingangssignal (Klinik, Literatur, …)", C_VIG),
    "ImdrfCode": (1480, 1010, "IMDRF-Code (Annex A/E/F)", C_MASTER),
}
RELATIONSHIP_LABELS = {  # entityRelationship: (Beschriftung, Optionen)
    "Certificate Issued To Actor": ("ausgestellt für", {}),
    "Device Manufactured By": ("hergestellt von", {}),
    "Device Covered By Certificate": ("abgedeckt durch", {}),
    "Lot Of Device": ("Charge von", {}),
    "Signal About Device": ("betrifft Produkt", {"lab_t": 0.45}),
    "Signal About Lot": ("betrifft Charge", {}),
    "Case Concerns Device": ("betrifft Produkt", {"lab_t": 0.55}),
    "Case Concerns Lot": ("betrifft Charge", {"lab_t": 0.3}),
    "Case Based On Signal": ("basiert auf", {"lab_t": 0.55}),
    "Case Coded As": ("kodiert als", {"lab_t": 0.4}),
    "Report For Case": ("Bericht zu", {}),
    "Submission Of Report": ("übermittelt", {}),
    "Trend Signal For Indicator": ("misst Indikator", {}),
    "Trend Signal For Code": ("für Code", {}),
    "Trend Signal Raised Case": ("löst Fall aus", {"lab_t": 0.62}),
}
RULE_ORDER = ["IncidentRateDenominator", "SeriousIncidentReportingDeadline", "TrendBreachRequiresCase"]


def pk(n):
    return (n, "key")


def fk(n):
    return (n, "fk")


def plain(n):
    return (n, "")


def ontology():
    entities, relationships, rules, tables = read_ontology()
    require(ENTITY_LAYOUT, entities, "Ontologie-Entitäten")
    require(RELATIONSHIP_LABELS, [r["name"] for r in relationships], "Ontologie-Beziehungen")
    require(dict.fromkeys(RULE_ORDER), [r["name"] for r in rules], "Ontologie-Regeln")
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

    # Legende Domänen
    lx, ly = 60, 1370
    body.append(f'<text x="{lx}" y="{ly}" font-size="15" font-weight="600" fill="#201F1E">Legende</text>')
    items = [(C_MASTER, "Stammdaten (Produkt, Akteur, Code)"), (C_VIG, "Vigilanz (Signal, Fall, Trend)"),
             (C_REP, "Regulatorisches Reporting"), (C_PLAN, "PMS-Plan")]
    for i, (c, t) in enumerate(items):
        body.append(legend_box(lx, ly + 18 + i * 26, c, t))
    y = ly + 18 + 4 * 26
    body.append(f'<text x="{lx}" y="{y + 13}" font-size="12" font-weight="700" fill="#A4262C">PK</text>'
                f'<text x="{lx + 32}" y="{y + 13}" font-size="12.5" fill="#323130">Schlüsseleigenschaft (keyProperty)   </text>'
                f'<text x="{lx + 260}" y="{y + 13}" font-size="12" font-weight="700" fill="#5C2E91">FK</text>'
                f'<text x="{lx + 290}" y="{y + 13}" font-size="12.5" fill="#323130">Verweis auf andere Entität</text>')
    y += 26
    body.append(f'<rect x="{lx}" y="{y}" width="172" height="18" fill="#E6F4F1"/><text x="{lx + 8}" y="{y + 13}" font-size="11" '
                f'font-weight="600" fill="#0B6A5B">⇄ pms_ontology.&lt;view&gt;</text>'
                f'<text x="{lx + 184}" y="{y + 13}" font-size="12.5" fill="#323130">Bindung (backingTable) an View am Mirror {MIRROR}</text>')
    y += 26
    body.append(f'<text x="{lx}" y="{y + 13}" font-size="12.5" fill="#323130">Pfeil = entityRelationship (from → to), Kardinalität n → 1 '
                'bzw. n : m über Verknüpfungs-View</text>')

    # Regeln (Text und Bezüge direkt aus rules/*.tmdl)
    rx, ry = 720, 1350
    body.append(f'<text x="{rx}" y="{ry + 20}" font-size="15" font-weight="600" fill="#201F1E">Ontologie-Regeln (rules/*.tmdl)</text>')
    rw = (W - rx - 40 - 2 * 18) / 3
    for i, r in enumerate(rules):
        x = rx + i * (rw + 18)
        refs = [f"{e}.{', '.join(props)}" if props else e for e, props in r["entities"].items()]
        refs += [f"Beziehung „{RELATIONSHIP_LABELS[rel][0]}“" for rel in r["relationships"]]
        lines = wrap(r["statement"], rw - 24, 12)
        refl = wrap("Bezug: " + " · ".join(refs), rw - 24, 11)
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
            body.append(f'<text x="{x + 12}" y="{ty + 4}" font-size="11" font-style="italic" fill="#8A3B82">{esc(s)}</text>')
            ty += 16
        H = max(H, ty + 40)  # the canvas grows with the rule text, which comes verbatim from rules/*.tmdl

    # Live-Bindung an den Mirror (rechte untere Ecke)
    by_table = {e["table"]: name for name, e in entities.items()}
    by_table.update({r["table"]: f"„{RELATIONSHIP_LABELS[r['name']][0]}“ (n:m)" for r in relationships if r.get("table")})
    missing = [t for t in tables if t not in by_table]
    if missing:
        raise SystemExit(f"Ontologie-Tabellen ohne Entität/Beziehung: {missing}")
    gx, gy, gw = 1930, 1010, 340
    gh = 58 + 19 * len(tables) + 8
    body.append(f'<rect x="{gx}" y="{gy}" width="{gw}" height="{gh}" rx="8" fill="#fff" stroke="#0B6A5B" stroke-width="1.6"/>'
                f'<rect x="{gx}" y="{gy}" width="{gw}" height="44" rx="8" fill="#0B6A5B"/><rect x="{gx}" y="{gy + 30}" width="{gw}" height="14" fill="#0B6A5B"/>'
                f'<text x="{gx + 12}" y="{gy + 20}" font-size="14.5" font-weight="700" fill="#fff">Mirror {MIRROR} · SQL-Endpoint</text>'
                f'<text x="{gx + 12}" y="{gy + 37}" font-size="11.5" fill="#fff">View pms_ontology.* → Entität / Beziehung</text>')
    y = gy + 62
    for t in tables:
        body.append(f'<text x="{gx + 12}" y="{y}" font-size="12" fill="#0B6A5B" font-weight="600">{t}</text>'
                    f'<text x="{gx + 185}" y="{y}" font-size="12" fill="#323130">→ {esc(by_table[t])}</text>')
        y += 19

    title = "Fabric IQ Ontologie „PmsOntology“ – Entitäten, Beziehungen, Regeln und Live-Bindung"
    sub = (f"Quelle: fabric/ontology/PmsOntology.Ontology ({len(entities)} Entitäten, {len(relationships)} Beziehungen, {len(rules)} Regeln) · "
           f"Daten: Views pms_ontology.* am SQL-Analytics-Endpoint des Mirrors {MIRROR} (kontinuierliches Mirroring werktags, Wochenend-Pause Fr 20:00–Mo 06:00) · "
           "Nutzung: Fabric Data Agent → Foundry-Agenten 3/4")
    return W, H, svg_doc(W, H, "".join(body), title, sub)


# ----------------------------------------------------------------------------------------------
# 2) Semantisches Modell PmsAnalytics
# ----------------------------------------------------------------------------------------------

C_MIRROR = {"head": "#0F6CBD", "stroke": "#0F6CBD", "text": "#FFFFFF"}
C_TREND = {"head": "#5C2E91", "stroke": "#5C2E91", "text": "#FFFFFF"}
C_KPI = {"head": "#CA5010", "stroke": "#CA5010", "text": "#FFFFFF"}
C_STATE = {"head": "#038387", "stroke": "#038387", "text": "#FFFFFF"}

TABLE_LAYOUT = {  # Tabelle: (x, y, Breite, Untertitel)
    "plan_indicator": (60, 160, 300, "Indikatoren des PMS-Plans"),
    "indicator": (520, 160, 330, "Ergebnis je Indikator (aktuelles Quartal)"),
    "indicator_series": (1010, 130, 310, "Quartalsreihe je Indikator"),
    "indicator_cusum": (1010, 470, 310, "Erwartung und CUSUM je Quartal"),
    "family_rate": (1400, 130, 300, "Rate je Produktfamilie und Quartal"),
    "kpi_open_cases": (60, 820, 330, "offene Fälle je Status"),
    "kpi_ai_override": (470, 820, 330, "Entscheidungen und KI-Übersteuerungen"),
    "kpi_submissions": (880, 820, 330, "Übermittlungen je Ack-Code"),
    "kpi_reports": (60, 1030, 330, "Berichte je Typ und Status"),
    "kpi_reportability": (470, 1030, 330, "Meldeentscheidungen je Kategorie"),
    "kpi_submission_timing": (880, 1030, 330, "Übermittlungen und Ack-Zeit je Kanal"),
    "data_freshness": (1290, 1030, 330, "Datenstand: replizierter Heartbeat"),
}
MEASURE_DE = {
    "Family Events": "Ereignisse je Produktfamilie",
    "Family Implants": "Implantate (Exposure) je Familie",
    "Family Rate per 1000": "Ereignisse × 1000 / Implantate",
    "Current Events": "Ereignisse im aktuellen Quartal",
    "Current Implants": "Implantate im aktuellen Quartal",
    "Baseline Events": "Ereignisse der Baseline-Quartale",
    "Baseline Implants": "Implantate der Baseline-Quartale",
    "Rate per 1000": "aktuelle Rate je 1000 Implantate",
    "Baseline Rate per 1000": "Baseline-Rate je 1000 Implantate",
    "Expected Events": "Baseline-Rate × aktuelle Implantate",
    "Observed to Expected Ratio": "beobachtet / erwartet (O/E)",
    "Poisson p-Value": "1 − POISSON.DIST(n − 1; λ; kumulativ)",
    "Plan Threshold": "Schwelle aus dem PMS-Plan",
    "Trend Flag": "Regel je Methode, Rundung wie Backend",
    "CUSUM S": "oberer CUSUM (k = 0,5) mit Reset",
    "CUSUM Earlier Max": "max. CUSUM vor dem aktuellen Quartal",
    "Indicators": "Anzahl Indikatoren",
    "Indicators in Breach": "Indikatoren mit Trend Flag",
    "Consistency Deviations": "DAX ↔ View-Ergebnis, Soll 0",
    "Open Cases": "offene Fälle",
    "AI Override Rate %": "Anteil übersteuerter KI-Vorschläge",
    "Submission Count": "Übermittlungen",
    "Submissions Acknowledged": "Übermittlungen mit Ack-Code",
    "Report Count": "Berichte",
    "Approved Reports": "freigegebene Berichte",
    "MIR Reports": "MIR (alle Berichtsstufen)",
    "FSCA Reports": "FSCA",
    "Trend Reports (MTR)": "Trendberichte (MTR)",
    "PSR Reports": "PSR (Sammelmeldungen)",
    "PSUR Reports": "PSUR",
    "Reportability Decisions": "Meldeentscheidungen",
    "Reportable Share %": "Anteil meldepflichtig",
    "Submissions per Channel": "Übermittlungen je Kanal",
    "Acknowledged Submissions": "bestätigte Übermittlungen",
    "Avg Ack Time (h)": "Ø Zeit bis zur Bestätigung",
    "Data As Of": "letzter replizierter Heartbeat (UTC)",
    "Data Lag Seconds": "Sekunden seit diesem Heartbeat",
    "Data Freshness": "current / delayed / unverified",
    "Last Change Replicated": "letzte replizierte Fachänderung (nur Info)",
}
FOLDER_COLORS = {"0 Data State": "#038387", "1 Rates": "#0F6CBD", "2 Trend (Art. 88)": "#5C2E91", "3 Operations": "#CA5010",
                 "4 Reporting": "#107C10", "9 Consistency": "#605E5C"}


def semantic_model():
    tables = read_tables(SEM_DEF)
    rels = read_relationships(SEM_DEF / "relationships.tmdl")
    require(TABLE_LAYOUT, tables, "Tabellen des semantischen Modells")
    measures = [(m, t) for t in tables.values() for m in t["measures"]]
    require(MEASURE_DE, [m["name"] for m, _ in measures], "Measures des semantischen Modells")
    unknown = sorted({m["folder"] for m, _ in measures} - set(FOLDER_COLORS))
    if unknown:
        raise SystemExit(f"displayFolder ohne Farbe: {unknown}")

    W, H = 2330, 1330
    to_cols = {r["to"] for r in rels}
    from_cols = {r["from"] for r in rels}
    T = {}
    for name, t in tables.items():
        x, y, w, sub = TABLE_LAYOUT[name]
        if t["mode"] != "directLake" or not t["schema"]:
            raise SystemExit(f"Tabelle {name}: erwartet Direct-Lake-Partition mit Quelle, gefunden mode={t['mode']!r}")
        rows = [pk(c) if (name, c) in to_cols else fk(c) if (name, c) in from_cols else plain(c) for c in t["columns"]]
        rows.sort(key=lambda r: {"key": 0, "fk": 1}.get(r[1], 2))
        rows, more = limit_rows(rows)
        n = len(t["measures"])
        col = (C_MIRROR if t["schema"] == "pms" else C_KPI if name.startswith("kpi_")
               else C_STATE if name == "data_freshness" else C_TREND)
        T[name] = Box(name, x, y, w, name, f"{sub} · {n} Measures" if n else sub, f"⇄ {t['schema']}.{t['entity']}", rows, col, more)

    body = ['<text x="60" y="118" font-size="15" font-weight="600" fill="#201F1E">Trend nach MDR Art. 88: Raten, Baseline, Poisson, CUSUM</text>',
            '<text x="60" y="800" font-size="15" font-weight="600" fill="#201F1E">Betriebs- und Reporting-KPIs, Datenstand (eigenständige Tabellen ohne Beziehungen)</text>']
    for r in rels:
        a, b = T[r["from"][0]], T[r["to"][0]]
        label = r["from"][1] + ("\nbeidseitige Filterung" if r["both"] else "")
        # Kurze waagerechte Kante: Beschriftung oberhalb, damit Pfeil und Kardinalitäten sichtbar bleiben
        offset = (0, -34) if abs(a.cy - b.cy) < 40 else (0, 0)
        body.append(edge_svg(a, b, label, end_a="*", end_b="1", offset=offset))
    body += [t.svg() for t in T.values()]

    # Measures nach displayFolder
    mx, my, mw = 1760, 100, 530
    folders = sorted({m["folder"] for m, _ in measures})
    mh = 64 + len(measures) * 19 + len(folders) * 34 + 10
    body.append(f'<rect x="{mx}" y="{my}" width="{mw}" height="{mh}" rx="8" fill="#fff" stroke="#5C2E91" stroke-width="1.6"/>'
                f'<text x="{mx + 14}" y="{my + 26}" font-size="16" font-weight="700" fill="#201F1E">Measures ({len(measures)})</text>'
                f'<text x="{mx + 14}" y="{my + 46}" font-size="11.5" fill="#605E5C">gruppiert nach displayFolder · Anzahl je Heimattabelle im Tabellenkopf</text>')
    y = my + 64
    for folder in folders:
        body.append(f'<rect x="{mx + 10}" y="{y}" width="{mw - 20}" height="24" rx="4" fill="{FOLDER_COLORS[folder]}"/>'
                    f'<text x="{mx + 20}" y="{y + 17}" font-size="13" font-weight="700" fill="#fff">{esc(folder)}</text>')
        y += 34
        for m, t in measures:
            if m["folder"] != folder:
                continue
            body.append(f'<text x="{mx + 22}" y="{y + 9}" font-size="12" font-weight="600" fill="#201F1E">{esc(m["name"])}</text>'
                        f'<text x="{mx + 250}" y="{y + 9}" font-size="11.5" fill="#605E5C">{esc(MEASURE_DE[m["name"]])}</text>')
            y += 19
    if my + mh > H:
        raise SystemExit(f"Measure-Liste passt nicht ins Diagramm (H={H}).")

    # Legende / Hinweise
    lx, ly = 60, 1235
    body.append(f'<text x="{lx}" y="{ly}" font-size="15" font-weight="600" fill="#201F1E">Legende</text>')
    notes = [(C_MIRROR, "gespiegelte Tabelle pms.* (Direct Lake)"), (C_TREND, "View pms_analytics.* zum Trend"),
             (C_KPI, "View pms_analytics.* für KPIs"), (C_STATE, "View pms_analytics.v_data_freshness")]
    for i, (c, t) in enumerate(notes):
        body.append(legend_box(lx + i * 380, ly + 14, c, t))
    body.append(f'<text x="{lx}" y="{ly + 56}" font-size="12.5" fill="#323130">'
                f'Speichermodus: Direct Lake on SQL am SQL-Analytics-Endpoint des Mirrors {MIRROR} (directLakeBehavior: automatic). '
                'Views fallen automatisch auf DirectQuery zurück. Beziehungen: * : 1, Beschriftung = Schlüsselspalte.</text>')
    body.append(f'<text x="{lx}" y="{ly + 78}" font-size="12.5" fill="#323130">'
                'Nutzung: Power-BI-Berichte (MTR, PSR, PSUR), Fabric Data Agent (datasource.analytics-model.json) → Foundry-Agenten 3/4. '
                'Das Backend liest dieselben Views per TDS, nur wenn v_replication_watermark mit Azure SQL übereinstimmt; '
                'sonst oder bei Ausfall rechnet es auf Azure SQL (calc_source = sql_fallback).</text>')

    title = "Semantisches Modell „PmsAnalytics“ – Tabellen, Beziehungen und Measures"
    sub = (f"Quelle: fabric/semantic-model/PmsAnalytics.SemanticModel ({len(tables)} Tabellen, {len(rels)} Beziehungen, "
           f"{len(measures)} Measures) · Daten: Views pms_analytics.* und Tabelle pms.pms_plan_indicator am Mirror {MIRROR}")
    return W, H, svg_doc(W, H, "".join(body), title, sub)


def main():
    for name, fn in (("pms-ontology", ontology), ("pms-semantic-model", semantic_model)):
        w, h, svg = fn()
        sp = OUT / f"{name}.svg"
        sp.write_text(svg, encoding="utf-8")
        ok = render_png(sp, OUT / f"{name}.png", w, h)
        print(f"{sp.name} ({w}x{h}) – PNG {'ok' if ok else 'fehlt'}")


if __name__ == "__main__":
    main()
