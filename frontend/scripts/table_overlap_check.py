"""Layout regression check: no table cell content may spill into a neighbouring column.

Opens every list page at 1920 px and 1366 px, measures the rendered text of each table cell (Range rects)
and fails if any text extends beyond its own cell. Run against a running UI (demo auth):

    python scripts/table_overlap_check.py http://localhost:5173 [--shots <dir>]

Requires ``pip install playwright`` and an installed Edge or Chromium. Against a live gateway, the EUDAMED mailbox page
(``/eudamed-sim``) shows its message table only with ``SIM_ADMIN_ENABLED=true`` (off by default); the mock UI always does.
"""
from __future__ import annotations

import argparse
import sys

from playwright.sync_api import sync_playwright

PAGES = ["/", "/cases", "/signals", "/deadlines", "/pms-reports", "/master-data", "/learning/dashboard",
         "/learning/proposals", "/learning/gold", "/eudamed-sim", "/products", "/fsn", "/eudamed-deltas", "/literature",
         "/literature/profiles"]
WIDTHS = [1920, 1366]

MEASURE = """() => {
  const bad = [];
  for (const td of document.querySelectorAll('table td')) {
    const cell = td.getBoundingClientRect();
    if (!cell.width) continue;
    const walker = document.createTreeWalker(td, NodeFilter.SHOW_TEXT);
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      if (!n.textContent.trim()) continue;
      const el = n.parentElement;
      if (el.closest('[aria-hidden="true"]')) continue;
      const r = document.createRange(); r.selectNodeContents(n);
      for (const rect of r.getClientRects()) {
        // clipped text (ellipsis / line clamp) is fine as long as the clipping box stays inside the cell
        let box = rect, p = el;
        while (p && p !== td) { const cs = getComputedStyle(p); if (cs.overflow !== 'visible' || cs.overflowX !== 'visible') { const b = p.getBoundingClientRect(); box = {left: Math.max(rect.left, b.left), right: Math.min(rect.right, b.right)}; break; } p = p.parentElement; }
        if (box.right > cell.right + 1 || box.left < cell.left - 1) {
          bad.push({text: n.textContent.trim().slice(0, 60), over: Math.round(Math.max(box.right - cell.right, cell.left - box.left))});
          break;
        }
      }
    }
  }
  return bad;
}"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("base", nargs="?", default="http://localhost:5173")
    ap.add_argument("--user", default="dr.mueller")
    ap.add_argument("--shots")
    a = ap.parse_args()
    failures = 0
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge")
        except Exception:  # noqa: BLE001
            browser = p.chromium.launch()
        for width in WIDTHS:
            ctx = browser.new_context(viewport={"width": width, "height": 1000}, locale="en-GB")
            ctx.add_init_script(f"localStorage.setItem('pms.demoUser', '{a.user}'); localStorage.setItem('cohors.lang', 'en');")
            page = ctx.new_page()
            for path in PAGES:
                page.goto(a.base.rstrip("/") + path)
                page.wait_for_load_state("networkidle")
                page.wait_for_timeout(600)
                tabs = page.locator('[role="tab"]')
                rounds = range(max(1, tabs.count()))
                for i in rounds:
                    if tabs.count():
                        tabs.nth(i).click()
                        page.wait_for_timeout(500)
                    bad = page.evaluate(MEASURE)
                    label = f"{width}px {path}" + (f" tab {i + 1}" if tabs.count() else "")
                    if bad:
                        failures += len(bad)
                        print(f"FAIL {label}: {bad[:5]}")
                    else:
                        print(f"ok   {label}")
                    if a.shots:
                        name = (path.strip("/").replace("/", "_") or "dashboard") + (f"_t{i + 1}" if tabs.count() else "")
                        page.screenshot(path=f"{a.shots}/{width}_{name}.png", full_page=False)
            ctx.close()
        browser.close()
    print(f"{failures} overlapping cell(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
