"""IMDRF code catalogue binding (provider independent).

Agents may only use codes of the app catalogue ``seed_data/imdrf_codes.json``. LLM output is bound after generation:

* Annex A/E: catalogue codes are kept; a more specific unknown code is mapped to its longest catalogue prefix
  (``A070501`` -> ``A07``); anything else is dropped and reported in ``imdrf_binding.dropped``.
* Annex F (health impact / consequence) is derived **deterministically** from the outcomes, so the same outcome always
  gets the same code (death -> ``F02``, or ``F29`` if the device is excluded as cause). LLM F proposals are kept only
  for transparency (``imdrf_binding.llm_f``).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

CATALOG_FILE = Path(__file__).parent / "seed_data" / "imdrf_codes.json"
ANNEXES = ("A", "E", "F")

# outcome (MDR Art. 2(58) wording used by the agents) -> Annex F code; order = output order
OUTCOME_TO_F = (
    ("DEATH", "F02"),
    ("LIFE_THREATENING", "F12"),
    ("PERMANENT_IMPAIRMENT", "F12"),
    ("SURGICAL_INTERVENTION", "F19"),
    ("HOSPITALISATION", "F08"),
    ("PROLONGED_HOSPITALISATION", "F08"),
    ("MEDICAL_INTERVENTION_TO_PREVENT", "F28"),
    ("CHRONIC_DISEASE", "F28"),
    ("FOETAL_DISTRESS", "F28"),
)
DEATH_NOT_RELATED_F = "F29"
NON_SERIOUS_HARM_F = "F11"
NO_HARM_F = "F24"
NON_SPECIFIC_A = ("A24", "A26", "A27")
NON_SPECIFIC_E = ("E2401", "E2402")


@lru_cache(maxsize=1)
def catalog() -> dict[str, dict[str, str]]:
    """annex -> {code: term}"""
    out: dict[str, dict[str, str]] = {a: {} for a in ANNEXES}
    for row in json.loads(CATALOG_FILE.read_text(encoding="utf-8")):
        out.setdefault(row["annex"], {})[row["imdrf_code"]] = row["term"]
    return out


def catalog_version() -> str:
    import hashlib

    return "imdrf-catalog-" + hashlib.sha256(CATALOG_FILE.read_bytes()).hexdigest()[:12]


def term(code: str) -> str | None:
    return next((t[code] for t in catalog().values() if code in t), None)


def prompt_table() -> str:
    """Markdown list of the allowed codes per annex (used to verify the prompts list the full catalogue)."""
    return "\n".join(f"- {a}: " + ", ".join(f"`{c}` {t}" for c, t in catalog()[a].items()) for a in ANNEXES)


def _bind_code(annex: str, raw: Any) -> tuple[str | None, str | None]:
    """Return (catalogue code or None, original if changed)."""
    if not isinstance(raw, str):
        return None, str(raw)
    code = raw.strip().upper().split()[0] if raw.strip() else ""
    known = catalog()[annex]
    if code in known:
        return code, None
    prefixes = [c for c in known if code.startswith(c)]
    if prefixes:
        return max(prefixes, key=len), code
    return None, code


def f_codes_for(outcomes: list[str] | None, *, harm: bool, device_related: bool | None) -> list[str]:
    outcomes = list(outcomes or [])
    codes: list[str] = []
    for outcome, code in OUTCOME_TO_F:
        if outcome in outcomes:
            if outcome == "DEATH" and device_related is False:
                code = DEATH_NOT_RELATED_F
            if code not in codes:
                codes.append(code)
    if not codes:
        codes = [NON_SERIOUS_HARM_F if harm else NO_HARM_F]
    return codes


def bind(assessment: dict) -> dict:
    """Bind ``assessment['imdrf']`` to the catalogue in place; returns the binding report."""
    raw = assessment.get("imdrf") if isinstance(assessment.get("imdrf"), dict) else {}
    harm = bool(assessment.get("harm_present") or assessment.get("outcomes"))
    codes: dict[str, list[str]] = {}
    mapped, dropped = [], []
    for annex in ("A", "E"):
        vals = raw.get(annex) or []
        if isinstance(vals, str):
            vals = [vals]
        out: list[str] = []
        for v in vals:
            code, original = _bind_code(annex, v)
            if code is None:
                dropped.append({"annex": annex, "code": original})
            else:
                if original:
                    mapped.append({"annex": annex, "from": original, "to": code})
                if code not in out:
                    out.append(code)
        codes[annex] = out
    if not codes["A"]:
        codes["A"] = ["A24" if harm and assessment.get("device_related") is not None else "A26"]
    if not codes["E"]:
        codes["E"] = ["E2402" if harm else "E2401"]
    llm_f = raw.get("F") or []
    codes["F"] = f_codes_for(assessment.get("outcomes"), harm=harm, device_related=assessment.get("device_related"))
    assessment["imdrf"] = codes
    primary = assessment.get("primary_imdrf_code")
    if primary not in {c for a in ANNEXES for c in codes[a]}:
        specific_a = [c for c in codes["A"] if c not in NON_SPECIFIC_A]
        assessment["primary_imdrf_code"] = specific_a[0] if specific_a else codes["E"][0]
    report = {"catalogVersion": catalog_version(), "mapped": mapped, "dropped": dropped,
              "llmF": llm_f if isinstance(llm_f, list) else [llm_f], "fDerivedFromOutcomes": True}
    assessment["imdrf_binding"] = report
    return report
