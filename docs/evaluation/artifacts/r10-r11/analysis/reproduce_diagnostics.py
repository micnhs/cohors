"""Offline report supplements; never modify the frozen observations or scores."""
import hashlib
import io
import json
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

from pypdf import PdfReader


REPO = Path.cwd()
ROOT = REPO / "evals" / "results" / "crd-20261126-night-a4"
SOURCE = "e0e5b50092abd11f33ecee6aedad42454523a0b5"
sys.path.insert(0, str(REPO / "evals"))

from analyze_cleanroom import scored_rows  # noqa: E402
from judge_citations import _verbatim, norm  # noqa: E402
from metrics import load_runs  # noqa: E402
from run_eval import load_gold  # noqa: E402


def blob(path):
    return subprocess.run(
        ["git", "show", SOURCE + ":" + path],
        capture_output=True, check=True,
    ).stdout


def count_score(rows, field):
    values = [r[field] for r in rows if field in r]
    return {"correct": sum(values), "n": len(values)}


def main():
    output = ROOT / "diagnostics_r1011.json"
    if output.exists():
        raise RuntimeError("Do not overwrite an existing report supplement")
    records, _ = load_runs(ROOT, [10, 11])
    gold = {g["id"]: g for g in load_gold(REPO / "evals" / "gold")}
    if Counter(r["run"] for r in records) != {10: 46, 11: 46}:
        raise RuntimeError("The report requires exactly both complete cohorts")
    proposed = scored_rows(records, gold)
    active_records = []
    for record in records:
        case = record.get("case") or {}
        active_records.append(dict(record, case=dict(
            case, criticalityProposal=dict(
                case.get("criticalityProposal") or {},
                deadlineDays=(case.get("nextDeadline") or {}).get("days"),
            ),
        )))
    active = scored_rows(active_records, gold)
    active_cases = [r for r in active if r.get("observed_outcome") == "CASE"]
    proposal_by = {(r["run"], r["id"]): r for r in proposed}
    differences = []
    for row in active_cases:
        previous = proposal_by[(row["run"], row["id"])]
        if row["observed_deadline"] != previous["observed_deadline"]:
            differences.append({
                "run": row["run"], "id": row["id"],
                "proposed_days": previous["observed_deadline"],
                "active_days": row["observed_deadline"],
                "gold_days": row["expected_deadline"],
                "gold_tolerant_match": row["deadline_ok"],
                "direction": row.get("deadline_direction"),
            })
    paired = defaultdict(list)
    for row in active_cases:
        paired[row["id"]].append(row)
    active_summary = {
        "definition": "Same gold and scoring rules; only deadlineDays is replaced by the captured nextDeadline.days.",
        "strict": count_score(active_cases, "deadline_strict"),
        "tolerant": count_score(active_cases, "deadline_ok"),
        "directions": dict(Counter(r.get("deadline_direction") or "match" for r in active_cases)),
        "paired_consistency": {
            "same": sum(p[0]["observed_deadline"] == p[1]["observed_deadline"] for p in paired.values()),
            "n": len(paired),
        },
        "proposal_differences": differences,
    }
    cases = [r for r in records if (r.get("signal") or {}).get("status") != "DUPLICATE" and r.get("case")]
    binding = []
    false_use = []
    for record in cases:
        case, signal = record["case"], record["signal"]
        corr = case.get("correlations") or {}
        technical = corr.get("technicalCorrelation") or {}
        expected = gold[record["id"]]["expected"]
        if expected.get("cluster_with") or expected.get("correlate_with"):
            binding.append({
                "run": record["run"], "id": record["id"],
                "reported_lot": signal.get("lot"), "bound_lot": case.get("lot"),
                "matched_device": case.get("deviceName"),
                "cluster_size": corr.get("clusterSize"),
                "hidden_eval_links": corr.get("evalLinksHidden"),
                "weak_links_filtered": corr.get("weakLinksFiltered"),
                "threshold": corr.get("similarityThreshold"),
            })
        if record["id"] in ("S09a", "S09b", "S09c", "S09d"):
            false_use.append({
                "run": record["run"], "id": record["id"],
                "source": signal.get("narrative"),
                "attribution": technical.get("attribution"),
                "basis": technical.get("attributionBasis"),
                "model_qualification": corr.get("summary"),
            })
    code_consistency = {}
    primary_pairs = defaultdict(list)
    for row in proposed:
        if row.get("observed_outcome") == "CASE":
            primary_pairs[row["id"]].append(row)
    for annex in "AEF":
        code_consistency[annex] = {
            "same": sum(
                sorted((p[0].get("imdrf") or {}).get(annex, []))
                == sorted((p[1].get("imdrf") or {}).get(annex, []))
                for p in primary_pairs.values()
            ),
            "n": len(primary_pairs),
        }
    discrepancies = [
        {k: r.get(k) for k in (
            "run", "id", "imdrf", "imdrf_E_exact", "imdrf_E_partial",
            "imdrf_F_exact", "imdrf_F_partial",
        )}
        for r in proposed if r.get("imdrf_E_exact") is False or r.get("imdrf_F_exact") is False
    ]
    citations = [json.loads(line) for line in (ROOT / "citations_r1011.jsonl").read_text(encoding="utf-8").splitlines()]
    checks = []
    source_documents = json.loads(blob("backend/app/seed_data/technical_data.json"))["documents"]
    plans = [
        ("S03b", "Bei Anzeige ERI", "TD-DVL-05", "Bei Anzeige ERI"),
        ("UT2-03", "Lebensdauer / Auslegung", "TD-DVL-01", "Lebensdauer / Auslegung"),
        ("S09c", "Fehlende Osseointegration", "TD-GLVR-03", "Fehlende Osseointegration"),
        ("S09a", "Aseptische Lockerung,", "TD-GLVR-05", "Aseptische Lockerung"),
        ("S02", "Erwartete Nebenwirkung laut IFU", "TD-JLD-03", "Erwartete Nebenwirkung laut IFU"),
    ]
    for gid, prefix, docno, needle in plans:
        citation = next(c for c in citations if c["run"] == 10 and c["id"] == gid and c["quote"].startswith(prefix))
        document = next(d for d in source_documents if d["docno"] == docno)
        raw = blob(document["path"])
        passages = []
        for page_number, page in enumerate(PdfReader(io.BytesIO(raw)).pages, 1):
            text = page.extract_text() or ""
            position = text.find(needle)
            if position >= 0:
                passages.append({
                    "page": page_number,
                    "excerpt": text[max(0, position - 90):position + 500],
                })
        if not passages:
            raise RuntimeError(f"Expected manual source passage missing: {docno}")
        record = next(r for r in cases if r["run"] == 10 and r["id"] == gid)
        checks.append({
            "run": 10, "id": gid, "kind": citation["kind"], "quote": citation["quote"],
            "legacy_judge": citation.get("judge"), "document": docno,
            "source_path": document["path"], "source_commit": SOURCE,
            "source_pdf_sha256": hashlib.sha256(raw).hexdigest(),
            "passages": passages,
            "verifier_notes": record["case"]["medicalAssessment"]["verifier"]["notes"],
            "review": "Located in the cited technical source. Support and applicability must be read with the verifier's qualifications, not as proof of the reported implant's identity or root cause.",
        })
    for gid, needle in (("S03a", "Routineabfrage"), ("UT2-13", "chest pain")):
        citation = next(c for c in citations if c["run"] == 10 and c["id"] == gid and c["kind"] == "medical_quote" and needle in c["quote"])
        record = next(r for r in cases if r["run"] == 10 and r["id"] == gid)
        source = record["signal"]["narrative"]
        if not _verbatim(norm(citation["quote"]), norm(source)):
            raise RuntimeError(f"Clinical quote is not found in the source: {gid}")
        checks.append({
            "run": 10, "id": gid, "kind": citation["kind"],
            "quote": citation["quote"], "source_path": "run10.jsonl: signal.narrative",
            "review": "Located verbatim; supports the reported clinical observation, not an independently verified diagnosis or technical root cause.",
        })
    structured = next(c for c in citations if c["run"] == 10 and c["id"] == "S09c" and c["quote"].startswith('"trade_name"'))
    checks.append({
        "run": 10, "id": "S09c", "kind": structured["kind"], "quote": structured["quote"],
        "legacy_judge": structured.get("judge"),
        "review": "Unresolved verbatim-source check: the exact lookup_device response was not archived. The case DTO confirms Gelvaro Pro and a null bound lot, but is not the original tool-response serialization.",
    })
    result = {
        "raw_sha256": {f"run{run}.jsonl": hashlib.sha256((ROOT / f"run{run}.jsonl").read_bytes()).hexdigest() for run in (10, 11)},
        "method": "Offline supplement only. No new API/model calls; original observations, primary scores and judge results remain unchanged.",
        "active_deadlines": active_summary,
        "cluster_binding_observations": binding,
        "german_case_label_attribution": false_use,
        "code_set_consistency": code_consistency,
        "coding_disagreements": discrepancies,
        "manual_source_checks": checks,
    }
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "active_deadlines": {k: v for k, v in active_summary.items() if k != "proposal_differences"},
        "proposal_deadline_differences": len(differences),
        "case_label_use_count": sum(r["attribution"] == "USE" for r in false_use),
        "manual_source_checks": len(checks),
    }))


if __name__ == "__main__":
    main()
