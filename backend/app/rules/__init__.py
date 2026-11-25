"""Versioned jurisdictional rule packs (EU / IE / GB / NI) and the deterministic MDR criticality engine."""
from __future__ import annotations

import copy
import re
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

PACK_DIR = Path(__file__).parent / "packs"
JURISDICTIONS = ("EU", "IE", "GB", "NI")
EU_MEMBER_STATES = {
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IT", "LV", "LT", "LU", "MT",
    "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE",
}


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


@lru_cache(maxsize=None)
def load_pack(jurisdiction: str) -> dict:
    jurisdiction = (jurisdiction or "EU").upper()
    if jurisdiction not in JURISDICTIONS:
        raise ValueError(f"Unknown jurisdiction {jurisdiction}")
    raw = yaml.safe_load((PACK_DIR / f"{jurisdiction}.yaml").read_text(encoding="utf-8"))
    parent = raw.pop("extends", None)
    return _merge(load_pack(parent), raw) if parent else raw


def all_packs() -> dict[str, dict]:
    return {j: load_pack(j) for j in JURISDICTIONS}


def ruleset_version(jurisdictions: list[str] | None = None) -> str:
    return "+".join(load_pack(j)["version"] for j in (jurisdictions or ["EU"]))


def jurisdiction_for_country(country: str | None) -> str:
    """Map an ISO country (or region code) to the rule-pack jurisdiction."""
    c = (country or "").upper()
    if c in ("IE",):
        return "IE"
    if c in ("GB", "UK", "GB-ENG", "GB-SCT", "GB-WLS"):
        return "GB"
    if c in ("NI", "GB-NIR", "XI"):
        return "NI"
    return "EU"


def channel_for(jurisdiction: str, report_type: str | None = None) -> str:
    pack = load_pack(jurisdiction)
    if report_type in ("PSUR", "PSR", "TREND"):
        return pack["periodic"][report_type]["channel"]
    return pack["reporting"]["channel"]


def deadline_for(jurisdiction: str, deadline_key: str, start: datetime) -> tuple[datetime, dict]:
    spec = load_pack(jurisdiction)["deadlines"][deadline_key]
    if "hours" in spec:
        return start + timedelta(hours=spec["hours"]), spec
    return start + timedelta(days=spec["days"]), spec


def is_serious(outcomes: list[str], jurisdiction: str = "EU") -> bool:
    serious = set(load_pack(jurisdiction)["seriousness"]["serious_outcomes"])
    return any(o in serious for o in outcomes or [])


# Phrases that mark an entry as a review note / negative finding rather than positive SPHT evidence
# (e.g. "Prüfhinweis ... belegen weder einen Anstieg noch eine Häufung"). Conservative on purpose: only explicit
# negations of evidence or open to-do wording are moved; anything else stays a positive indicator.
_SPHT_NOTE_PATTERN = re.compile(
    r"(?i)(prüfhinweis|prüfauftrag|\bzu prüfen\b|\bprüfen,? ob\b|\bunklar,? ob\b|\bausstehend\b"
    r"|\bkein(e|en|er)?\s+(hinweis|hinweise|beleg|belege|evidenz|anhalt|häufung|cluster|anstieg)"
    r"|\b(weder|nicht)\b[^.;]{0,80}\b(beleg|belegt|belegen|nachgewiesen|bestätigt|erkennbar)"
    r"|\bno (evidence|indication|cluster|increase)\b|\bnot (yet )?(confirmed|established|evidenced|demonstrated)\b"
    r"|\bto be (checked|verified|confirmed)\b|\bpending\b|\breview note\b)"
)


def split_spht_indicators(indicators: list[str] | None, notes: list[str] | None = None) -> tuple[list[str], list[str]]:
    """Separate positively evidenced SPHT criteria from review notes. Only the first list may trigger SPHT."""
    positive: list[str] = []
    review = [n for n in (notes or []) if isinstance(n, str) and n.strip()]
    for item in indicators or []:
        if not isinstance(item, str) or not item.strip():
            continue
        (review if _SPHT_NOTE_PATTERN.search(item) else positive).append(item)
    return positive, review


# Narrative evidence of a lost therapeutic function (shock / pacing) of an active implant
_THERAPY_LOSS_PATTERN = re.compile(
    r"(?i)(loss of (shock |pacing |defibrillation |anti-?tachycardia )?(therapy|pacing|capture|function)"
    r"|no shock (was )?(delivered|therapy)|failure to (deliver|pace)|unable to (deliver|pace)"
    r"|therapieverlust|verlust der (schock|stimulations|defibrillations)?(therapie|funktion|abgabe)"
    r"|ausfall der (stimulation|therapie|schockabgabe)|kein(e)? (schock|schockabgabe|stimulation)\b"
    r"|keine therapie(abgabe)? (möglich|abgegeben))"
)
_NEGATED_THERAPY_LOSS = re.compile(r"(?i)(kein(en)? therapieverlust|no loss of (therapy|function))")


def therapy_loss_active_implant(device_family: str | None, imdrf: dict | None, *, flag: bool | None = None,
                                narrative: str | None = None, jurisdiction: str = "EU") -> bool:
    """True if an active implant (ICD/pacemaker family per rule pack) lost its therapeutic function: explicit agent flag,
    a 'failure to deliver therapy' IMDRF code or narrative evidence (not negated)."""
    cfg = load_pack(jurisdiction)["seriousness"].get("therapy_loss") or {}
    if not device_family or device_family not in (cfg.get("active_implant_families") or []):
        return False
    if flag:
        return True
    a_codes = set((imdrf or {}).get("A") or [])
    if a_codes & set(cfg.get("imdrf_codes") or []):
        return True
    text = narrative or ""
    return bool(_THERAPY_LOSS_PATTERN.search(text)) and not _NEGATED_THERAPY_LOSS.search(text)


def classify(
    *,
    jurisdiction: str,
    device_related: bool | None,
    outcomes: list[str],
    unanticipated: bool,
    expected_side_effect: bool = False,
    same_lot_cluster: int = 0,
    spht_indicators: list[str] | None = None,
    spht_review_notes: list[str] | None = None,
    trend_breach: bool = False,
    information_sufficient: bool = True,
    individual_incident: bool = True,
    fsca_indication: bool = False,
    therapy_loss_active_implant: bool = False,
) -> dict[str, Any]:
    """Deterministic MDR criticality proposal (Art. 2(58)/(64)/(65)/(66), Art. 87, Art. 88).

    Returns a *proposal*; the reportability decision is always taken by the RA reviewer (human gate).
    """
    pack = load_pack(jurisdiction)
    reasons: list[str] = []
    serious = is_serious(outcomes, jurisdiction)
    therapy_loss = bool(therapy_loss_active_implant) and device_related is not False and individual_incident
    if therapy_loss and not serious:
        serious = True
        reasons.append("Loss of therapy of an active implant – serious deterioration (no protection against "
                       "life-threatening arrhythmia), Art. 2(58)/(65) MDR")
    spht_cfg = pack["seriousness"]["spht_triggers"]
    # only positively evidenced criteria count; review notes are documented but never trigger SPHT
    spht_indicators, spht_review_notes = split_spht_indicators(spht_indicators, spht_review_notes)
    spht = bool(spht_indicators) or same_lot_cluster >= spht_cfg["min_cluster_same_lot"]

    if not individual_incident and not trend_breach:
        category = "NO_INDIVIDUAL_INCIDENT"
        serious = False
        reasons.append("No individual patient incident (aggregate literature / authority notice / internal test without patient) "
                       "– signal evaluation input")
    elif trend_breach and not serious:
        category = "TREND"
        reasons.append("Statistically significant increase per PMS plan indicator (Art. 88)")
    elif device_related is False:
        category = "NOT_DEVICE_RELATED"
        reasons.append("Causal relationship with the device excluded by assessment")
    elif not serious:
        if expected_side_effect and pack["seriousness"].get("expected_side_effects_excluded"):
            category = "EXPECTED_SIDE_EFFECT"
            reasons.append("Documented expected side effect – trend input (Art. 88)")
        elif not information_sufficient and not outcomes:
            category = "INSUFFICIENT_INFORMATION"
            reasons.append("Insufficient information – request information, deadline keeps running")
        else:
            category = "NON_SERIOUS_INCIDENT"
            reasons.append("No serious outcome per Art. 2(58) – trend input")
    elif spht and serious:
        category = "SPHT"
        reasons.append(
            f"Potential serious public health threat (cluster same lot: {same_lot_cluster}; indicators: {spht_indicators or []})"
        )
    elif "DEATH" in outcomes or unanticipated:
        category = "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION"
        reasons.append("Death" if "DEATH" in outcomes else "Unanticipated serious deterioration in state of health")
    elif therapy_loss:
        category = (pack["seriousness"].get("therapy_loss") or {}).get("category") or "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION"
        reasons.append("Loss of therapy of an active implant (ICD/pacemaker) – serious deterioration, 10-day deadline "
                       "(Art. 87(5) MDR)")
    else:
        category = "OTHER_SERIOUS_INCIDENT"
        reasons.append(f"Serious incident – outcomes {sorted(set(outcomes))}")

    cat = pack["categories"][category]
    deadline_key = cat.get("deadline")
    deadline_spec = pack["deadlines"].get(deadline_key) if deadline_key else None
    return {
        "category": category,
        "is_serious": serious,
        "reportable": bool(cat.get("reportable")),
        "spht": category == "SPHT",
        "trend_relevant": bool(cat.get("trend_input")) or category == "TREND",
        "fsca_review_recommended": bool(cat.get("fsca_review")) or fsca_indication,
        "report_type": cat.get("report_type"),
        "deadline_key": deadline_key,
        "deadline_days": deadline_spec.get("days") if deadline_spec else None,
        "legal_basis": deadline_spec.get("legal_basis") if deadline_spec else None,
        "channel": pack["reporting"]["channel"],
        "form": pack["reporting"]["form"],
        "competent_authority": pack["competent_authority"],
        "ruleset_version": pack["version"],
        "reasons": reasons,
        "spht_indicators": spht_indicators,
        "spht_review_notes": spht_review_notes,
        "therapy_loss_active_implant": therapy_loss,
    }
