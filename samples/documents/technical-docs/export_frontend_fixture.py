#!/usr/bin/env python3
"""Export the product database (API shape) plus the technical correlations of all demo signals as a frontend fixture
for the in-memory mock (VITE_USE_MOCK=true): frontend/src/technical/mockTechnical.json.

Runs the real backend in-process (SQLite in-memory, mock agents), so mock UI and backend show identical data:

    python samples/documents/technical-docs/export_frontend_fixture.py      (Python env with backend requirements)
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
os.environ.update({"DATABASE_URL": "sqlite:///:memory:", "AUTH_MODE": "demo", "AGENT_PROVIDER": "mock", "APP_ENV": "local",
                   "SEED_ON_STARTUP": "true", "DEADLINE_SCHEDULER_ENABLED": "false"})
os.environ.pop("APPLICATIONINSIGHTS_CONNECTION_STRING", None)
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "samples")]

from fastapi.testclient import TestClient  # noqa: E402

import inject  # noqa: E402
from app.main import create_app  # noqa: E402

H = {"X-Demo-User": "dr.mueller"}
OUT = ROOT / "frontend" / "src" / "technical" / "mockTechnical.json"


def main() -> None:
    with TestClient(create_app()) as c:
        products = c.get("/api/products", headers=H).json()
        technical, lot_qa = {}, {}
        for p in products:
            t = c.get(f"/api/products/{p['deviceId']}/technical", headers=H).json()
            t.pop("lotQa", None)
            technical[p["productCode"]] = t
            for lot in t["lots"]:
                lot_qa[lot["lotNumber"]] = c.get(f"/api/lots/{lot['lotNumber']}/qa", headers=H).json()
        correlations = {}
        for name, sample in inject.load_samples().items():
            sig = c.post("/api/signals", json=inject.build_signal(sample, date.today()), headers=H).json()
            if not sig.get("caseId"):
                continue
            case = c.get(f"/api/cases/{sig['caseId']}", headers=H).json()
            tc = (case.get("correlations") or {}).get("technicalCorrelation")
            if tc and tc.get("lotNumber"):
                correlations.setdefault(tc["lotNumber"], {})[(sample.get("signal") or {}).get("sourceType") or "OTHER"] = tc
    OUT.write_text(json.dumps({"products": products, "technical": technical, "lotQa": lot_qa, "correlations": correlations},
                              ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{OUT.relative_to(ROOT)}: {len(products)} products, {len(lot_qa)} lots, {len(correlations)} correlated lots, "
          f"{OUT.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
