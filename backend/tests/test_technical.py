"""Product database (technical documentation): read-only API and technical correlation in the case (mock agents)."""
import sys
from datetime import date
from pathlib import Path

from conftest import as_user

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
sys.path.insert(0, str(SAMPLES))
import inject  # noqa: E402

H = as_user("dr.mueller")


def test_product_technical_api(client):
    products = client.get("/api/products", headers=H).json()
    icd = next(p for p in products if p["productCode"] == "DVL")
    tech = client.get(f"/api/products/{icd['deviceId']}/technical", params={"lot": "DVL-2507-018"}, headers=H).json()
    assert {"specs", "components", "verificationTests", "hazards", "documents", "lotQa"} <= tech.keys()
    assert any(v["legacy"] for v in tech["variants"])
    battery = next(c for c in tech["components"] if c["item"] == "1.3")
    assert battery["parentId"] and "Example Battery Industries" in battery["supplier"]
    qa = client.get("/api/lots/DVL-2507-018/qa", headers=H).json()
    cap = next(r for r in qa["anomalies"] if r["testKey"] == "cap")
    assert cap["status"] == "NEAR_LIMIT" and cap["value"] >= cap["lower"] and cap["marginPct"] < 10
    assert any(c["componentLot"] == "VC-2506-22" for c in qa["components"])
    assert client.get("/api/lots/NOPE-1/qa", headers=H).status_code == 404
    hits = client.get("/api/technical-docs/search", params={"q": "battery capacity", "product": "Dunvoral ICD"}, headers=H).json()
    assert hits and all("DVL" in h["docNo"] for h in hits)


def test_signals_get_technical_correlation(client):
    samples = inject.load_samples()
    cases = {}
    for name in ("S02-STENT-TOD", "S03a-ICD-BATTERIE", "S03b-ICD-BATTERIE", "S03c-ICD-BATTERIE",
                 "S04a-HIP-QS-ERMUEDUNG", "S04b-HIP-FELD-BRUCH"):
        sig = client.post("/api/signals", json=inject.build_signal(samples[name], date.today()), headers=H).json()
        cases[name] = client.get(f"/api/cases/{sig['caseId']}", headers=H).json()

    expected = {"S02-STENT-TOD": ("HAZ-JLD-01", "LR-JLD-2025-139"), "S03c-ICD-BATTERIE": ("HAZ-DVL-01", "LR-DVL-2505-033"),
                "S04a-HIP-QS-ERMUEDUNG": ("HAZ-GLVR-02", "LR-GLVR-2025-015"), "S04b-HIP-FELD-BRUCH": ("HAZ-GLVR-02", "LR-GLVR-2025-015")}
    for name, (hazard, record) in expected.items():
        tc = cases[name]["correlations"]["technicalCorrelation"]
        assert tc, name
        assert tc["attribution"] == "LOT", (name, tc["attribution"])
        assert hazard in [h["hazardId"] for h in tc["hazards"]], name
        assert record in [c["docNo"] for c in tc["citations"]], name
        assert any(n.startswith("Technische Korrelation") for n in cases[name]["correlations"]["notifications"]), name
    assert any("VC-2504-17" in (c["componentLot"] or "") for c in
               cases["S03c-ICD-BATTERIE"]["correlations"]["technicalCorrelation"]["components"])
