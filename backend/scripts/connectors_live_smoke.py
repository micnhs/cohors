"""Manual live smoke test for the FSN / EUDAMED / literature connectors (NOT run in CI).

Calls the real public endpoints once per source with the production adapters (robots.txt, rate limits and
User-Agent apply) and prints what came back. It writes nothing to the database.

    cd backend
    python scripts/connectors_live_smoke.py              # everything
    python scripts/connectors_live_smoke.py --kind fsn   # fsn | eudamed | literature
    CONNECTOR_CONTACT_EMAIL=you@example.org NCBI_API_KEY=... python scripts/connectors_live_smoke.py --kind literature
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.connectors.eudamed import EudamedClient  # noqa: E402
from app.connectors.fsn_adapters import ADAPTERS  # noqa: E402
from app.connectors.http import PoliteClient  # noqa: E402
from app.connectors.literature_sources import SOURCES, Query, make_client  # noqa: E402
from app.connectors.settings import connector_settings  # noqa: E402

results: list[tuple[str, str, str]] = []


def report(name: str, ok: bool, detail: str) -> None:
    results.append((name, "OK" if ok else "FEHLER", detail))
    print(f"[{'OK' if ok else 'FEHLER':6}] {name}: {detail}", flush=True)


def smoke_fsn(days: int) -> None:
    today = date.today()
    with PoliteClient() as client:
        for code, cls in ADAPTERS.items():
            t0 = time.monotonic()
            try:
                adapter = cls()
                entries, cursor = adapter.list_entries(client, None, today - timedelta(days=days), today)
                detail = f"{len(entries)} Einträge in {days} Tagen, Cursor={cursor!r}"
                if entries:
                    e = adapter.enrich(client, entries[0])
                    detail += f" | erster: {(e.get('title') or e.get('trade_name') or '')[:80]!r}"
                    doc = adapter.fetch_document(client, e)
                    detail += f" | Dokument: {doc[1]} {len(doc[2])} B" if doc else " | Dokument: nur Link"
                report(f"FSN {code}", True, f"{detail} ({time.monotonic() - t0:.1f}s)")
            except Exception as exc:  # noqa: BLE001
                report(f"FSN {code}", False, f"{type(exc).__name__}: {str(exc)[:300]}")


def smoke_eudamed() -> None:
    s = connector_settings()
    with PoliteClient() as client:
        api = EudamedClient(client)
        for path, params in (("/actors", {"ACTOR_ID": s.own_srn}), ("/udi", {"MF_SRN": s.own_srn})):
            try:
                rows = api.query(path, params, max_pages=1)
                pii = [k for r in rows for k in r if any(x in k.lower() for x in ("email", "prrc", "phone"))]
                report(f"EUDAMED {path}", True, f"{len(rows)} Zeilen via {api.used_bases.get(path)}; "
                       f"PII-Felder nach Strip: {pii or 'keine'}; Hinweise: {api.notes or '-'}")
            except Exception as exc:  # noqa: BLE001
                report(f"EUDAMED {path}", False, f"{type(exc).__name__}: {str(exc)[:300]}")


def smoke_literature(days: int) -> None:
    q = Query(terms=["stent graft"], hazards=["thrombosis"], kind="CLASS")
    since = date.today() - timedelta(days=days)
    with make_client() as client:
        for code, src in SOURCES.items():
            t0 = time.monotonic()
            try:
                recs = src.search(client, q, since, 5)
                first = recs[0] if recs else {}
                report(f"Literatur {code}", True, f"{len(recs)} Treffer seit {since} | erster: "
                       f"{(first.get('title') or '')[:80]!r} ({time.monotonic() - t0:.1f}s)")
            except Exception as exc:  # noqa: BLE001
                report(f"Literatur {code}", False, f"{type(exc).__name__}: {str(exc)[:300]}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kind", choices=["all", "fsn", "eudamed", "literature"], default="all")
    ap.add_argument("--days", type=int, default=60, help="Zeitfenster für FSN/Literatur")
    a = ap.parse_args()
    if a.kind in ("all", "fsn"):
        smoke_fsn(a.days)
    if a.kind in ("all", "eudamed"):
        smoke_eudamed()
    if a.kind in ("all", "literature"):
        smoke_literature(max(a.days, 365))
    failed = [r for r in results if r[1] != "OK"]
    print(f"\n{len(results) - len(failed)}/{len(results)} Quellen erreichbar.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
