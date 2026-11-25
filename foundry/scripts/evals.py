"""Eval datasets for the PMS agents.

  python foundry/scripts/evals.py build                       # regenerate foundry/evals/*.jsonl from /samples (mock, in-process)
  python foundry/scripts/evals.py run --base-url http://localhost:8000/api [--agent medical_assessment]

``build`` runs every demo signal through the backend in-process with AGENT_PROVIDER=mock and SQLite and records the
golden expectations per agent; ``expected`` values from the sample files (concept chapter 12) take precedence.
``run`` injects the same signals into a running backend (mock or foundry provider) and scores each agent output
against the golden set. Exit code 1 if the pass rate is below ``--min-pass`` (default 0.8).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVALS = ROOT / "foundry" / "evals"
sys.path.insert(0, str(ROOT / "samples"))
import inject  # noqa: E402

RATIONALE_KEYWORDS = ["Fallzusammenfassung", "Produkt", "Klinischer Verlauf", "Schadensbewertung", "IMDRF",
                      "Kausalität", "IFU", "Evidenz", "Fehlende Informationen"]
# OUTPUT_LANGUAGE=en: same sections with English headings (backend/app/agents/rationale.py)
RATIONALE_KEYWORDS_EN = {"Fallzusammenfassung": "Case summary", "Produkt": "Device and lot", "Klinischer Verlauf": "Clinical course",
                         "Schadensbewertung": "Harm assessment", "Kausalität": "Causality", "Evidenz": "evidence",
                         "Fehlende Informationen": "Missing information"}


def _golden(sample: dict, sig: dict, case: dict | None) -> dict[str, dict]:
    exp = sample.get("expected", {})
    s = sample["signal"]
    g: dict[str, dict] = {"signal_intake": {
        "sourceType": s["sourceType"], "jurisdiction": s["jurisdiction"],
        "deviceUdiDi": sig.get("deviceUdiDi"), "lot": sig.get("lot"),
        "duplicate": sig["status"] == "DUPLICATE",
        "mustNotContain": [s.get("reporterName")] if s.get("reporterName") else [],
    }}
    if case and sig["status"] != "DUPLICATE":
        med = case.get("medicalAssessment") or {}
        crit = case.get("criticalityProposal") or {}
        g["medical_assessment"] = {
            "harm": med.get("harm"), "individualIncident": med.get("individualIncident"),
            "deviceRelated": med.get("deviceRelated"), "causality": med.get("causality"),
            "imdrfAnnexes": sorted({c["annex"] for c in med.get("imdrfCodes", [])}),
            "rationaleMinChars": 400, "rationaleKeywords": RATIONALE_KEYWORDS,
        }
        g["risk_criticality"] = {
            "criticality": exp.get("criticality") or case.get("criticality"),
            "deadlineDays": exp.get("deadlineDays", crit.get("deadlineDays")),
            "channel": exp.get("channel") or crit.get("channel"), "spht": crit.get("spht"),
        }
        g["correlation"] = {"signalCount": case.get("signalCount"),
                            "minCorrelations": 1 if case.get("correlations") else 0}
    return g


def build() -> None:
    os.environ.update(AGENT_PROVIDER="mock", AUTH_MODE="demo", APP_ENV="local",
                      DATABASE_URL="sqlite:///" + tempfile.mktemp(suffix=".db"))
    sys.path.insert(0, str(ROOT / "backend"))
    from fastapi.testclient import TestClient
    from app.main import create_app

    rows: dict[str, list[dict]] = {}
    with TestClient(create_app()) as c:
        h = {"X-Demo-User": "dr.mueller"}
        for name, sample in inject.load_samples().items():
            sig = c.post("/api/signals", json=inject.build_signal(sample, date.today()), headers=h).json()
            case = c.get(f"/api/cases/{sig['caseId']}", headers=h).json() if sig.get("caseId") else None
            for agent, expected in _golden(sample, sig, case).items():
                rows.setdefault(agent, []).append({"id": name, "sample": f"samples/signals/{name}.json",
                                                   "input": sample["signal"], "expected": expected})
    EVALS.mkdir(parents=True, exist_ok=True)
    for agent, items in rows.items():
        with (EVALS / f"{agent}.jsonl").open("w", encoding="utf-8", newline="\n") as f:
            for it in items:
                f.write(json.dumps(it, ensure_ascii=False) + "\n")
        print(f"{agent}: {len(items)} cases")


def score(agent: str, exp: dict, sig: dict, case: dict | None) -> list[str]:
    """Return a list of failed checks (empty = pass)."""
    fails: list[str] = []

    def chk(label: str, ok: bool) -> None:
        if not ok:
            fails.append(label)

    if agent == "signal_intake":
        chk("duplicate", (sig["status"] == "DUPLICATE") == exp["duplicate"])
        chk("udiDi", exp["deviceUdiDi"] is None or sig.get("deviceUdiDi") == exp["deviceUdiDi"])
        chk("lot", exp["lot"] is None or sig.get("lot") == exp["lot"])
        chk("pii", not any(x and x in (sig.get("narrative") or "") for x in exp["mustNotContain"]))
        return fails
    if case is None:
        return ["no case"]
    if agent == "medical_assessment":
        med = case.get("medicalAssessment") or {}
        for k in ("harm", "individualIncident", "deviceRelated", "causality"):
            chk(k, med.get(k) == exp[k])
        chk("imdrfAnnexes", set(exp["imdrfAnnexes"]) <= {c["annex"] for c in med.get("imdrfCodes", [])})
        text = med.get("rationale") or ""
        chk("rationaleLength", len(text) >= exp["rationaleMinChars"])
        missing = [k for k in exp["rationaleKeywords"] if k not in text and RATIONALE_KEYWORDS_EN.get(k, k) not in text]
        chk(f"rationaleSections missing {missing}", not missing)
    elif agent == "risk_criticality":
        crit = case.get("criticalityProposal") or {}
        chk("criticality", case.get("criticality") == exp["criticality"])
        chk("deadlineDays", crit.get("deadlineDays") == exp["deadlineDays"])
        chk("channel", crit.get("channel") == exp["channel"])
    elif agent == "correlation":
        chk("correlations", len(case.get("correlations") or []) >= exp["minCorrelations"])
    return fails


def run(base_url: str, agents: list[str], user: str, min_pass: float, out: str | None = None, label: str | None = None) -> int:
    import time

    import httpx

    h = {"X-Demo-User": user}
    if os.getenv("PMS_API_TOKEN"):
        h = {"Authorization": f"Bearer {os.environ['PMS_API_TOKEN']}"}
    datasets = {a: [json.loads(line) for line in (EVALS / f"{a}.jsonl").read_text(encoding="utf-8").splitlines() if line]
                for a in agents if (EVALS / f"{a}.jsonl").exists()}
    samples = inject.load_samples()
    results: dict[str, tuple] = {}
    runs: dict[str, dict] = {}
    with httpx.Client(base_url=base_url.rstrip("/"), headers=h, timeout=300, verify=not os.getenv("PMS_INSECURE")) as c:
        for name in sorted({it["id"] for items in datasets.values() for it in items}):
            t0 = time.perf_counter()
            sig = c.post("/signals", json=inject.build_signal(samples[name], date.today())).json()
            case = c.get(f"/cases/{sig['caseId']}").json() if sig.get("caseId") else None
            results[name] = (sig, case)
            runs[name] = {"caseId": sig.get("caseId"), "wallMs": int((time.perf_counter() - t0) * 1000),
                          "agentRuns": _agent_runs(c.get(f"/cases/{sig['caseId']}/audit").json()) if case else []}
    total = passed = 0
    per_sample: dict[str, dict] = {}
    for agent, items in datasets.items():
        ok = 0
        for it in items:
            fails = score(agent, it["expected"], *results[it["id"]])
            ok += not fails
            per_sample.setdefault(it["id"], {"fails": {}})["fails"][agent] = fails
            if fails:
                print(f"  FAIL {agent} {it['id']}: {', '.join(fails)}")
        print(f"{agent}: {ok}/{len(items)}")
        total += len(items)
        passed += ok
    rate = passed / total if total else 0.0
    print(f"pass rate {rate:.0%} (min {min_pass:.0%})")
    if out:
        risk = {it["id"]: it for it in datasets.get("risk_criticality", [])}
        for name, r in runs.items():
            gold = risk.get(name)
            per_sample.setdefault(name, {"fails": {}}).update(
                r, expectedEvidence=sorted(expected_evidence(gold["input"], gold["expected"])) if gold else [])
        Path(out).write_text(json.dumps({"label": label, "baseUrl": base_url, "date": date.today().isoformat(),
                                         "passRate": rate, "samples": per_sample}, ensure_ascii=False, indent=1),
                             encoding="utf-8")
        print(f"results -> {out}")
    return 0 if rate >= min_pass else 1


# ------------------------------------------------------------------ Foundry IQ A/B (FOUNDRY_IQ_TOOLS_ENABLED off vs. on)
_IFU = {"AortaValve TX": "ifu-b-udi-iemf-avtx", "Jelmoran DES": "ifu-b-udi-iemf-jldes", "Gelvaro Pro": "ifu-b-udi-iemf-glvr",
        "Lorvinta": "ifu-b-udi-iemf-lrv", "SpinaDisc C": "ifu-b-udi-iemf-sdc", "Dunvoral ICD": "ifu-b-udi-iemf-dvlicd"}
_SERIOUS = {"DEATH_OR_SERIOUS_DETERIORATION", "SERIOUS_INCIDENT", "SPHT"}


def expected_evidence(signal: dict, exp: dict) -> set[str]:
    """Normative/product documents a well-grounded assessment of this gold case should rest on (KB ids)."""
    ids = {"mdr-art2-64-65", "mdcg-2023-3-causality"}
    if exp.get("criticality") in _SERIOUS:
        ids.add("mdr-art87")
    jur = signal.get("jurisdiction")
    ids |= {"GB": {"uk-mdr-pms-2024"}, "NI": {"ni-windsor"}, "IE": {"ie-hpra"}}.get(jur, set())
    trade = (signal.get("device") or {}).get("tradeName") or ""
    ids |= {v for k, v in _IFU.items() if trade.startswith(k)}
    if "MDD" in json.dumps(signal, ensure_ascii=False) or "legacy" in json.dumps(signal, ensure_ascii=False).lower():
        ids.add("mdr-art120")
    return ids


def _agent_runs(audit: list[dict]) -> list[dict]:
    out = []
    for e in audit:
        if e.get("eventType") != "AGENT_RUN":
            continue
        p = e.get("payload") or {}
        kb = p.get("kb_retrieval") or {}
        fab = p.get("fabric_retrieval") or {}
        fq = fab.get("queries") or []
        u = p.get("usage") or {}
        out.append({"agent": e.get("actor"), "durationMs": p.get("duration_ms"),
                    "inputTokens": u.get("input_tokens") or u.get("prompt_tokens") or 0,
                    "outputTokens": u.get("output_tokens") or u.get("completion_tokens") or 0,
                    "kbMode": kb.get("mode"), "kbQueries": len(kb.get("queries") or []),
                    "kbRetrieved": sorted({h["citation"][3:] for q in kb.get("queries") or [] for h in q.get("hits") or []}),
                    "kbCited": [c[3:] for c in kb.get("cited") or []],
                    "kbUnresolved": [c[3:] for c in kb.get("citations_unresolved") or []],
                    "fabricMode": fab.get("mode"), "fabricQueries": len(fq),
                    "fabricEngines": sorted({q.get("engine") or "error" for q in fq}),
                    "fabricFallbacks": sum(len(q.get("fallbacks") or []) for q in fq),
                    "fabricMs": sum(q.get("duration_ms") or 0 for q in fq),
                    "fabricCited": len(fab.get("cited") or []),
                    "fabricUnresolved": len(fab.get("citations_unresolved") or [])})
    return out


def summarize(res: dict, price_in: float, price_out: float, price_kb: float) -> dict:
    samples = res["samples"].values()
    runs = [r for s in samples for r in s.get("agentRuns", [])]
    decisions = [s for s in samples if "risk_criticality" in s.get("fails", {})]
    med = [s for s in samples if "medical_assessment" in s.get("fails", {})]
    recall_r, recall_c, cited, unresolved = [], [], 0, 0
    for s in samples:
        exp = set(s.get("expectedEvidence") or [])
        if not exp:
            continue
        got = {d for r in s.get("agentRuns", []) for d in r["kbRetrieved"]}
        cit = {d for r in s.get("agentRuns", []) for d in r["kbCited"]}
        recall_r.append(len(exp & got) / len(exp))
        recall_c.append(len(exp & cit) / len(exp))
    for r in runs:
        cited += len(r["kbCited"])
        unresolved += len(r["kbUnresolved"])
    tin, tout, kbq = (sum(r[k] for r in runs) for k in ("inputTokens", "outputTokens", "kbQueries"))
    fq, fcit, func = (sum(r.get(k) or 0 for r in runs) for k in ("fabricQueries", "fabricCited", "fabricUnresolved"))
    fms = sorted(r.get("fabricMs") or 0 for r in runs if r.get("fabricQueries"))
    dur = sorted(r["durationMs"] or 0 for r in runs)
    walls = sorted(s.get("wallMs") or 0 for s in samples)
    avg = lambda xs: round(sum(xs) / len(xs), 3) if xs else None  # noqa: E731
    return {
        "label": res.get("label"), "passRate": round(res["passRate"], 3),
        "decisionAccuracy": avg([0.0 if s["fails"]["risk_criticality"] else 1.0 for s in decisions]),
        "medicalAccuracy": avg([0.0 if s["fails"]["medical_assessment"] else 1.0 for s in med]),
        "evidenceRecallRetrieved": avg(recall_r), "evidenceRecallCited": avg(recall_c),
        "citationPrecision": round((cited - unresolved) / cited, 3) if cited else None, "citations": cited,
        "kbQueries": kbq, "agentRunMsP50": dur[len(dur) // 2] if dur else None,
        "agentRunMsP95": dur[int(len(dur) * 0.95) - 1] if dur else None, "caseWallMsP50": walls[len(walls) // 2] if walls else None,
        "fabricQueries": fq, "fabricFallbacks": sum(r.get("fabricFallbacks") or 0 for r in runs),
        "fabricEngines": ",".join(sorted({e for r in runs for e in r.get("fabricEngines") or []})) or None,
        "fabricCitationPrecision": round((fcit - func) / fcit, 3) if fcit else None,
        "fabricToolMsP50": fms[len(fms) // 2] if fms else None,
        "tokensIn": tin, "tokensOut": tout,
        "costUsd": round(tin / 1e6 * price_in + tout / 1e6 * price_out + kbq * price_kb, 4),
    }


def compare(a_path: str, b_path: str, price_in: float, price_out: float, price_kb: float, out: str | None) -> dict:
    a, b = (summarize(json.loads(Path(p).read_text(encoding="utf-8")), price_in, price_out, price_kb) for p in (a_path, b_path))
    print(f"{'metric':28}{a['label'] or 'A':>14}{b['label'] or 'B':>14}{'delta':>12}")
    for k in a:
        if k == "label":
            continue
        d = round(b[k] - a[k], 4) if isinstance(a[k], (int, float)) and isinstance(b[k], (int, float)) else ""
        print(f"{k:28}{str(a[k]):>14}{str(b[k]):>14}{str(d):>12}")
    report = {"A": a, "B": b}
    if out:
        Path(out).write_text(json.dumps(report, indent=1), encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    r = sub.add_parser("run")
    r.add_argument("--base-url", default=os.getenv("PMS_API_URL", "http://localhost:8000/api"))
    r.add_argument("--agent", action="append", choices=["signal_intake", "medical_assessment", "correlation", "risk_criticality"])
    r.add_argument("--user", default="dr.mueller")
    r.add_argument("--min-pass", type=float, default=0.8)
    r.add_argument("--out", help="write per-sample results (decision, KB queries/citations, tokens, latency) as JSON")
    r.add_argument("--label", help="run label, e.g. iq-off / iq-on")
    cp = sub.add_parser("compare", help="A/B summary of two --out files (e.g. FOUNDRY_IQ_TOOLS_ENABLED false vs. true)")
    cp.add_argument("a")
    cp.add_argument("b")
    cp.add_argument("--price-in", type=float, default=float(os.getenv("EVAL_PRICE_IN_PER_M", "2.0")), help="USD / 1M input tokens")
    cp.add_argument("--price-out", type=float, default=float(os.getenv("EVAL_PRICE_OUT_PER_M", "8.0")), help="USD / 1M output tokens")
    cp.add_argument("--price-kb-query", type=float, default=float(os.getenv("EVAL_PRICE_KB_QUERY", "0.0")),
                    help="USD per KB retrieve call (minimal effort: AI Search query/semantic ranker cost)")
    cp.add_argument("--out")
    a = ap.parse_args()
    if a.cmd == "build":
        build()
    elif a.cmd == "compare":
        compare(a.a, a.b, a.price_in, a.price_out, a.price_kb_query, a.out)
    else:
        sys.exit(run(a.base_url, a.agent or ["signal_intake", "medical_assessment", "correlation", "risk_criticality"],
                     a.user, a.min_pass, a.out, a.label))


if __name__ == "__main__":
    main()
