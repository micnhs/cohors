"""Minimal, dependency-free PDF writer with a real text layer, headings, paragraphs and ruled tables (Helvetica, WinAnsi).

Used by generate_technical_docs.py. Output is deterministic (no timestamps), so regenerating does not change git blobs.
"""
from __future__ import annotations

# Helvetica AFM widths (1/1000 em) for ASCII 32..126; other characters default to 556.
_W = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556, 556,
      556, 556, 556, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833,
      722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556,
      556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334,
      260, 334, 584]
_SUBST = {"≥": ">=", "≤": "<=", "→": "->", "←": "<-", "≈": "ca. ", "−": "-", "⁻": "-", "‑": "-", "Δ": "Delta ",
          "≙": "entspr. ", "✓": "OK", "Ω": "Ohm", "•": "-", "\u2009": " ", "\u202f": " "}
PAGE_W, PAGE_H, ML, MR, TOP, BOTTOM = 595, 842, 50, 545, 790, 62
CONTENT_W = MR - ML


def clean(s: str) -> str:
    for k, v in _SUBST.items():
        s = s.replace(k, v)
    return s.encode("cp1252", errors="replace").decode("cp1252")


def text_w(s: str, size: float, bold: bool = False) -> float:
    w = sum(_W[ord(c) - 32] if 32 <= ord(c) <= 126 else 556 for c in s) * size / 1000
    return w * (1.07 if bold else 1.0)


def wrap(s: str, width: float, size: float, bold: bool = False) -> list[str]:
    out: list[str] = []
    for para in s.split("\n"):
        cur = ""
        for word in para.split(" "):
            while text_w(word, size, bold) > width:  # hard split of over-long tokens
                k = len(word)
                while k > 1 and text_w(word[:k], size, bold) > width:
                    k -= 1
                if cur:
                    out.append(cur)
                    cur = ""
                out.append(word[:k])
                word = word[k:]
            cand = f"{cur} {word}" if cur else word
            if text_w(cand, size, bold) <= width:
                cur = cand
            else:
                out.append(cur)
                cur = word
        out.append(cur)
    return out


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class Doc:
    """Flow layout: banner / title / heading / paragraph / bullets / table / key-value block. Collects plain text."""

    def __init__(self, title: str, header_left: str, header_right: str, footer: str):
        self.title, self.header_left = clean(title), clean(header_left)
        self.header_right, self.footer = clean(header_right), clean(footer)
        self.pages: list[list[str]] = [[]]
        self.y = TOP
        self.plain: list[str] = []

    # ------------------------------------------------------------------ primitives
    def _ops(self) -> list[str]:
        return self.pages[-1]

    def _new_page(self) -> None:
        self.pages.append([])
        self.y = TOP

    def _need(self, h: float) -> None:
        if self.y - h < BOTTOM:
            self._new_page()

    def _text(self, x: float, y: float, s: str, size: float, bold: bool = False, rgb: tuple | None = None) -> None:
        color = f"{rgb[0]} {rgb[1]} {rgb[2]} rg " if rgb else ""
        reset = " 0 0 0 rg" if rgb else ""
        self._ops().append(f"{color}BT /{'F2' if bold else 'F1'} {size} Tf {x:.1f} {y:.1f} Td ({_esc(s)}) Tj ET{reset}")

    # ------------------------------------------------------------------ blocks
    def banner(self, s: str) -> None:
        s = clean(s)
        self._need(24)
        self._ops().append(f"0.99 0.92 0.80 rg {ML} {self.y - 18:.1f} {CONTENT_W} 18 re f 0 0 0 rg")
        self._text(ML + 6, self.y - 13, s, 9.5, True, (0.65, 0.25, 0.0))
        self.y -= 26
        self.plain.append(s)

    def title_block(self, s: str, sub: str | None = None) -> None:
        for ln in wrap(clean(s), CONTENT_W, 15, True):
            self._need(20)
            self.y -= 19
            self._text(ML, self.y, ln, 15, True)
        self.plain.append(clean(s))
        if sub:
            for ln in wrap(clean(sub), CONTENT_W, 10):
                self._need(14)
                self.y -= 14
                self._text(ML, self.y, ln, 10, False, (0.3, 0.3, 0.3))
            self.plain.append(clean(sub))
        self.y -= 8

    def h(self, s: str, level: int = 1) -> None:
        s = clean(s)
        size = 12 if level == 1 else 10.5
        self._need(size + 40)
        self.y -= 10 if level == 1 else 6
        for ln in wrap(s, CONTENT_W, size, True):
            self.y -= size + 4
            self._text(ML, self.y, ln, size, True, (0.05, 0.2, 0.4) if level == 1 else None)
        self.y -= 3
        self.plain.append(s)

    def drawing(self, shapes: list[tuple], height: float, caption: str, scale: float = 1.0) -> None:
        """Schematic vector sketch in a framed box. Coordinates are in pt relative to the box origin (bottom left),
        multiplied by ``scale``. Shapes: ("line", x1, y1, x2, y2), ("rect", x, y, w, h[, fill_grey]),
        ("circle", cx, cy, r), ("poly", [(x, y), ...]), ("label", x, y, text[, size]),
        ("dim", x1, y1, x2, y2, text) dimension line with arrows, ("leader", x1, y1, x2, y2, text) callout."""
        box_h = height * scale + 22
        self._need(box_h + 8)
        x0, y0 = ML, self.y - box_h
        ops = self._ops()
        ops.append(f"0.6 0.6 0.6 RG 0.6 w {x0} {y0:.1f} {CONTENT_W} {box_h:.1f} re S")
        bx, by = x0 + 10, y0 + 18

        def P(x, y):
            return bx + x * scale, by + y * scale

        def arrow(xa, ya, xb, yb):
            import math
            ang = math.atan2(yb - ya, xb - xa)
            for d in (2.6, -2.6):
                ops.append(f"{xb:.1f} {yb:.1f} m {xb - 5 * math.cos(ang + d / 6):.1f} {yb - 5 * math.sin(ang + d / 6):.1f} l S")

        labels: list[str] = []
        for s in shapes:
            k = s[0]
            if k == "line":
                (a, b), (c, d) = P(s[1], s[2]), P(s[3], s[4])
                ops.append(f"0 0 0 RG 0.9 w {a:.1f} {b:.1f} m {c:.1f} {d:.1f} l S")
            elif k == "rect":
                a, b = P(s[1], s[2])
                fill = f"{s[5]} g " if len(s) > 5 else ""
                ops.append(f"0 0 0 RG 0.9 w {fill}{a:.1f} {b:.1f} {s[3] * scale:.1f} {s[4] * scale:.1f} re {'B' if fill else 'S'} 0 g")
            elif k == "circle":
                cx, cy = P(s[1], s[2])
                r, kk = s[3] * scale, 0.5523 * s[3] * scale
                ops.append(f"0 0 0 RG 0.9 w {cx + r:.1f} {cy:.1f} m "
                           f"{cx + r:.1f} {cy + kk:.1f} {cx + kk:.1f} {cy + r:.1f} {cx:.1f} {cy + r:.1f} c "
                           f"{cx - kk:.1f} {cy + r:.1f} {cx - r:.1f} {cy + kk:.1f} {cx - r:.1f} {cy:.1f} c "
                           f"{cx - r:.1f} {cy - kk:.1f} {cx - kk:.1f} {cy - r:.1f} {cx:.1f} {cy - r:.1f} c "
                           f"{cx + kk:.1f} {cy - r:.1f} {cx + r:.1f} {cy - kk:.1f} {cx + r:.1f} {cy:.1f} c S")
            elif k == "poly":
                pts = [P(x, y) for x, y in s[1]]
                ops.append("0 0 0 RG 0.9 w " + f"{pts[0][0]:.1f} {pts[0][1]:.1f} m "
                           + " ".join(f"{x:.1f} {y:.1f} l" for x, y in pts[1:]) + " S")
            elif k == "label":
                a, b = P(s[1], s[2])
                self._text(a, b, clean(s[3]), s[4] if len(s) > 4 else 7.2)
                labels.append(clean(s[3]))
            elif k in ("dim", "leader"):
                (a, b), (c, d) = P(s[1], s[2]), P(s[3], s[4])
                col = "0.75 0.1 0.1" if k == "dim" else "0.1 0.25 0.55"
                ops.append(f"{col} RG 0.6 w {a:.1f} {b:.1f} m {c:.1f} {d:.1f} l S")
                arrow(a, b, c, d) if k == "leader" else (arrow(c, d, a, b), arrow(a, b, c, d))
                ops.append("0 0 0 RG")
                tx, ty = ((a + c) / 2 + 2, (b + d) / 2 + 2) if k == "dim" else (a + (2 if c <= a else -2 - text_w(clean(s[5]), 7)), b + 1)
                self._text(tx, ty, clean(s[5]), 7, False, (0.75, 0.1, 0.1) if k == "dim" else (0.1, 0.25, 0.55))
                labels.append(clean(s[5]))
        self._text(x0 + 6, y0 + 5, clean(caption), 7.6, True, (0.3, 0.3, 0.3))
        self.y = y0 - 8
        self.plain.append(clean(caption) + " – Beschriftungen: " + "; ".join(labels))

    def p(self, s: str, size: float = 9.5) -> None:
        s = clean(s)
        for ln in wrap(s, CONTENT_W, size):
            self._need(size + 3.5)
            self.y -= size + 3.5
            self._text(ML, self.y, ln, size)
        self.y -= 4
        self.plain.append(s)

    def bullets(self, items: list[str], size: float = 9.5) -> None:
        for it in items:
            it = clean(it)
            for i, ln in enumerate(wrap(it, CONTENT_W - 14, size)):
                self._need(size + 3.5)
                self.y -= size + 3.5
                if i == 0:
                    self._text(ML + 2, self.y, "-", size)
                self._text(ML + 14, self.y, ln, size)
            self.plain.append(f"- {it}")
        self.y -= 4

    def table(self, headers: list[str] | None, rows: list[list], widths: list[float], size: float = 8.2,
              first_col_bold: bool = False) -> None:
        pad, lh = 3.0, size + 2.4
        cols = [w * CONTENT_W / sum(widths) for w in widths]
        hdr = [clean(h) for h in headers] if headers else None

        def layout(cells, bold_row=False):
            wrapped = [wrap(clean(str(c)), cw - 2 * pad, size, bold_row or (first_col_bold and i == 0))
                       for i, (c, cw) in enumerate(zip(cells, cols))]
            return wrapped, max(len(w) for w in wrapped) * lh + 2 * pad

        def draw(wrapped, h, fill=None, bold_row=False):
            x = ML
            ops = self._ops()
            if fill is not None:
                ops.append(f"{fill} g {ML} {self.y - h:.1f} {CONTENT_W} {h:.1f} re f 0 g")
            for i, (lines, cw) in enumerate(zip(wrapped, cols)):
                ops.append(f"0.5 w 0.55 G {x:.1f} {self.y - h:.1f} {cw:.1f} {h:.1f} re S 0 G")
                joined = " ".join(lines)
                rgb = (0.8, 0.4, 0.0) if "grenzwertnah" in joined else (0.75, 0.0, 0.0) if "n.i.O." in joined else None
                for k, ln in enumerate(lines):
                    self._text(x + pad, self.y - pad - (k + 1) * lh + 2.4, ln, size,
                               bold_row or (first_col_bold and i == 0), rgb)
                x += cw
            self.y -= h

        self.y -= 2
        if hdr:
            hw, hh = layout(hdr, True)
            self._need(hh + lh * 2 + 2 * pad)
            draw(hw, hh, 0.86, True)
            self.plain.append(" | ".join(hdr))
        for r in rows:
            rw, rh = layout(r)
            if self.y - rh < BOTTOM:
                self._new_page()
                if hdr:
                    draw(hw, hh, 0.86, True)
            draw(rw, rh)
            self.plain.append(" | ".join(clean(str(c)) for c in r))
        self.y -= 8

    def kv(self, pairs: list[tuple[str, str]], size: float = 8.6) -> None:
        self.table(None, [[k, v] for k, v in pairs], [0.3, 0.7], size, first_col_bold=True)

    # ------------------------------------------------------------------ output
    def text(self) -> str:
        return "\n".join(x for x in self.plain if x)

    def render(self) -> bytes:
        n = len(self.pages)
        objs: list[bytes] = [b"<< /Type /Catalog /Pages 2 0 R >>",
                             ("<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join(f"{5 + 2 * i} 0 R" for i in range(n)), n)).encode(),
                             b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
                             b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
        for i, pg in enumerate(self.pages):
            page_no = clean(f"Seite {i + 1} von {n}")
            chrome = [
                f"BT /F2 8 Tf {ML} 812 Td ({_esc(self.header_left)}) Tj ET",
                f"BT /F1 8 Tf {MR - text_w(self.header_right, 8):.1f} 812 Td ({_esc(self.header_right)}) Tj ET",
                f"0.6 w 0.3 0.3 0.3 RG {ML} 806 m {MR} 806 l S 0 G",
                f"0.6 w 0.3 0.3 0.3 RG {ML} 50 m {MR} 50 l S 0 G",
                f"0.65 0.25 0 rg BT /F2 7.5 Tf {ML} 38 Td ({_esc(self.footer)}) Tj ET 0 0 0 rg",
                f"BT /F1 7.5 Tf {MR - text_w(page_no, 7.5):.1f} 38 Td ({_esc(page_no)}) Tj ET",
            ]
            stream = "\n".join(chrome + pg).encode("cp1252", errors="replace")
            objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] /Contents {6 + 2 * i} 0 R "
                        f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >>".encode())
            objs.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        objs.append(f"<< /Title ({_esc(self.title)}) /Author (Example Cardio-Ortho Ltd - fiktiv) "
                    f"/Producer (PMS-Pilot technical-docs generator) >>".encode("cp1252", errors="replace"))
        out, offs = bytearray(b"%PDF-1.4\n"), []
        for i, o in enumerate(objs, 1):
            offs.append(len(out))
            out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
        xref = len(out)
        out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
        for o in offs:
            out += b"%010d 00000 n \n" % o
        out += b"trailer\n<< /Size %d /Root 1 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, len(objs), xref)
        return bytes(out)
