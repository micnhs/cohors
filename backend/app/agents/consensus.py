"""Deterministic cross-checks between agents (provider independent).

* ``reportability_tendency`` / ``implied_category``: what a medical assessment implies for MDR reportability.
* ``compare_medical``: primary medical assessment (agent 2) vs. independent verifier (second opinion). A difference in
  reportability tendency, implied MDR category, deadline or causality is a ``dissent`` (ledger MEDICAL_DISSENT,
  HUMAN_REVIEW); differences only in IMDRF codes / severity wording are a low-severity ``code_mismatch`` (no escalation).
  ``dissent_directions`` adds the direction of the verifier (stricter / laxer, API contract M1).
* ``normalize_medical``: catalogue-bound IMDRF codes, active-implant therapy loss, implied category (both agents).
* ``resolve_conservative``: if the rule pack, agent 2 and agent 4 disagree on the MDR category, the stricter category
  and the shorter deadline apply (fail-safe). An agent-only SPHT is a proposal for the medical review (M4 ``sphtCheck``,
  2-day protective deadline), not a category.
"""
from __future__ import annotations

import math
import re
from typing import Any

from .. import imdrf, rules

# strictest first (shorter deadline / reportable before trend-only / not reportable)
CATEGORY_STRICTNESS = (
    "SPHT",
    "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION",
    "OTHER_SERIOUS_INCIDENT",
    "TREND",
    "INSUFFICIENT_INFORMATION",
    "NON_SERIOUS_INCIDENT",
    "EXPECTED_SIDE_EFFECT",
    "NOT_DEVICE_RELATED",
    "NO_INDIVIDUAL_INCIDENT",
)
DISSENT_FIELDS = ("reportability_tendency", "category", "deadline", "causality")
MINOR_FIELDS = ("severity", "imdrf")
# a dissent in these fields needs an explicit human resolution (causality alone stays a hint)
DECISION_FIELDS = ("reportability_tendency", "category", "deadline")
# direction of a dissent: lower rank = stricter, i.e. more protective (reportable, stronger causality)
TENDENCY_RANK = {"REPORTABLE": 0, "UNCLEAR": 1, "TREND_ONLY": 2, "NOT_REPORTABLE": 3, "NO_INDIVIDUAL_INCIDENT": 3}
CAUSALITY_RANK = {"CAUSAL": 0, "CAUSAL_RELATIONSHIP": 0, "PROBABLE": 1, "POSSIBLE": 2, "INSUFFICIENT_INFORMATION": 3,
                  "UNLIKELY": 4, "NOT_RELATED": 5}
# categories that trigger an action (deadline, trend input, clarification). "No implied category" (individual event,
# device relation not excluded, no harm) ranks below them and above the categories that exclude a device-related
# individual incident; it is not comparable with the harm categories (non-serious incident, expected side effect).
_ACTION_CATEGORIES = CATEGORY_STRICTNESS[:5]
_BELOW_NO_CATEGORY = ("NOT_DEVICE_RELATED", "NO_INDIVIDUAL_INCIDENT")
_SECTION_NO = re.compile(r"\s*(?:#+\s*)?(\d+)\b")


def reportability_tendency(med: dict) -> str:
    if not med.get("individual_incident", True):
        return "NO_INDIVIDUAL_INCIDENT"
    if med.get("device_related") is False:
        return "NOT_REPORTABLE"
    if med.get("device_related") is None:
        return "UNCLEAR"
    if med.get("is_serious"):
        return "REPORTABLE"
    if med.get("harm_present"):
        return "TREND_ONLY"
    return "NOT_REPORTABLE"


def implied_category(med: dict) -> str | None:
    """Category implied by the medical assessment alone (without correlation/statistics)."""
    if not med:
        return None
    if not med.get("individual_incident", True):
        return "NO_INDIVIDUAL_INCIDENT"
    if med.get("device_related") is False:
        return "NOT_DEVICE_RELATED"
    if med.get("loss_of_therapy_active_implant"):
        return "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION"
    if med.get("is_serious"):
        if med.get("severity") == "DEATH" or med.get("unanticipated"):
            return "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION"
        return "OTHER_SERIOUS_INCIDENT"
    if med.get("device_related") is None and not med.get("information_sufficient", True):
        return "INSUFFICIENT_INFORMATION"
    if med.get("harm_present"):
        return "EXPECTED_SIDE_EFFECT" if med.get("expected_side_effect") else "NON_SERIOUS_INCIDENT"
    return None


def _norm_imdrf(v: Any) -> dict[str, list[str]]:
    v = v or {}
    return {a: sorted(set(v.get(a) or [])) for a in ("A", "E", "F")}


def normalize_medical(out: dict, *, device_family: str | None, narrative: str | None, jurisdiction: str = "EU") -> dict:
    """Provider-independent post-processing of agent 2 / 2b output (in place): bind IMDRF codes to the app catalogue
    (deterministic Annex F from outcomes), detect loss of therapy of an active implant (rule pack) and recompute the
    implied category / reportability tendency from the normalised fields."""
    imdrf.bind(out)
    loss = rules.therapy_loss_active_implant(device_family, out.get("imdrf"), flag=out.get("loss_of_therapy"),
                                             narrative=narrative, jurisdiction=jurisdiction)
    out["loss_of_therapy_active_implant"] = bool(loss and out.get("device_related") is not False
                                                 and out.get("individual_incident", True))
    if out["loss_of_therapy_active_implant"]:
        if not out.get("is_serious"):
            out["is_serious"] = True
            out["harm_present"] = True
        if out.get("severity") in (None, "NONE", "NON_SERIOUS"):
            out["severity"] = "SERIOUS"
        out["reportability_tendency"] = reportability_tendency(out)
    out.setdefault("reportability_tendency", reportability_tendency(out))
    out["implied_category"] = implied_category(out)
    return out


def _deadline_key(category: str | None, jurisdiction: str) -> str | None:
    if not category:
        return None
    return (rules.load_pack(jurisdiction)["categories"].get(category) or {}).get("deadline")


def _value(med: dict, f: str, jurisdiction: str = "EU"):
    if f == "imdrf":
        return _norm_imdrf(med.get("imdrf"))
    if f == "reportability_tendency":
        return med.get("reportability_tendency") or reportability_tendency(med)
    if f == "category":
        return med.get("implied_category") or implied_category(med)
    if f == "deadline":
        return _deadline_key(_value(med, "category", jurisdiction), jurisdiction)
    return med.get(f)


def compare_medical(primary: dict, verifier: dict, jurisdiction: str = "EU") -> tuple[dict | None, dict | None]:
    """Return ``(dissent, code_mismatch)``.

    * ``dissent``: decision-relevant difference (reportability, category, deadline, causality) -> MEDICAL_DISSENT,
      resolution HUMAN_REVIEW.
    * ``code_mismatch``: only IMDRF codes and/or severity wording differ without changing category/deadline ->
      low-severity hint (CODE_MISMATCH), no escalation.
    """
    def diff(fields):
        return [f for f in fields if _value(primary, f, jurisdiction) != _value(verifier, f, jurisdiction)]

    def block(fields):
        return {"fields": fields, "primary": {f: _value(primary, f, jurisdiction) for f in fields},
                "verifier": {f: _value(verifier, f, jurisdiction) for f in fields}}

    notes = verifier.get("notes") or verifier.get("verifier_notes") or []
    dissent_fields, minor_fields = diff(DISSENT_FIELDS), diff(MINOR_FIELDS)
    dissent = None
    if dissent_fields:
        dissent = {**block(dissent_fields), "verifierNotes": notes, "severity": "HIGH", "resolution": "HUMAN_REVIEW"}
        dissent.update(dissent_directions(dissent_fields, dissent["primary"], dissent["verifier"], jurisdiction))
        dissent.update(primaryRationale=primary_rationale(primary), verifierRationale=verifier_rationale(verifier))
    mismatch = {**block(minor_fields), "verifierNotes": [] if dissent else notes, "severity": "LOW",
                "resolution": "INFO"} if minor_fields else None
    return dissent, mismatch


def _deadline_days(key: str | None, jurisdiction: str) -> float | None:
    if key is None:
        return math.inf  # no reporting deadline
    spec = rules.load_pack(jurisdiction)["deadlines"].get(key)
    if not spec:
        return None
    return spec["hours"] / 24 if "hours" in spec else spec.get("days")


def field_direction(field: str, primary: Any, verifier: Any, jurisdiction: str = "EU") -> str:
    """Direction of the verifier against the primary assessment for one differing dissent field: ``STRICTER`` (more
    protective: stricter category, shorter deadline, reportable, stronger causality), ``LAXER`` or ``DIFFERENT`` (not
    comparable, e.g. another deadline type of the same length)."""
    if field == "category":
        if primary is None or verifier is None:
            other = verifier if primary is None else primary
            if other not in _ACTION_CATEGORIES and other not in _BELOW_NO_CATEGORY:
                return "DIFFERENT"
            other_stricter = other in _ACTION_CATEGORIES
            return "STRICTER" if other_stricter == (primary is None) else "LAXER"
        p = CATEGORY_STRICTNESS.index(primary) if primary in CATEGORY_STRICTNESS else None
        v = CATEGORY_STRICTNESS.index(verifier) if verifier in CATEGORY_STRICTNESS else None
    elif field == "deadline":
        p, v = _deadline_days(primary, jurisdiction), _deadline_days(verifier, jurisdiction)
    elif field == "reportability_tendency":
        p, v = TENDENCY_RANK.get(primary), TENDENCY_RANK.get(verifier)
    elif field == "causality":
        p, v = CAUSALITY_RANK.get(primary), CAUSALITY_RANK.get(verifier)
    else:
        return "DIFFERENT"
    if p is None or v is None or p == v:
        return "DIFFERENT"
    return "STRICTER" if v < p else "LAXER"


def dissent_directions(fields: list[str], primary: dict | None, verifier: dict | None, jurisdiction: str = "EU") -> dict:
    """Server-side direction of a dissent (API contract M1): ``fieldDirections`` per dissent field (internal field keys),
    ``direction`` over the decision fields (the causality decides if no decision field is comparable),
    ``underReportingRisk`` (verifier stricter with a reporting effect: reportability, deadline or an action category)
    and ``resolutionRequired`` (dissent in a decision field, whatever the direction)."""
    dirs = {f: field_direction(f, (primary or {}).get(f), (verifier or {}).get(f), jurisdiction) for f in fields}
    decision = [f for f in fields if f in DECISION_FIELDS]
    seen = {dirs[f] for f in decision} - {"DIFFERENT"}
    if not seen:
        seen = {dirs[f] for f in fields if f == "causality"} - {"DIFFERENT"}
    direction = ("MIXED" if len(seen) == 2 else "VERIFIER_STRICTER" if seen == {"STRICTER"}
                 else "VERIFIER_LAXER" if seen == {"LAXER"} else "NONE")
    v_category = (verifier or {}).get("category")
    under = any(dirs[f] == "STRICTER" and (f != "category" or v_category in _ACTION_CATEGORIES) for f in decision)
    return {"direction": direction, "fieldDirections": dirs, "underReportingRisk": under,
            "resolutionRequired": bool(decision)}


def primary_rationale(med: dict | None) -> str | None:
    """Rationale of the primary assessment for the dissent comparison: harm/severity and causality sections (4 and 6 of
    ``rationale_sections``), else the one-line summary, else the full rationale."""
    med = med or {}
    secs = [s for s in med.get("rationale_sections") or [] if isinstance(s, dict)
            and (m := _SECTION_NO.match(str(s.get("title") or ""))) and m.group(1) in ("4", "6")]
    if secs:
        return "\n\n".join(f"{s.get('title')}\n{s.get('content') or ''}".strip() for s in secs)
    return med.get("summary") or med.get("rationale") or None


def verifier_rationale(ver: dict | None) -> str | None:
    """Rationale of the verifier: its ``rationale`` if given, else its notes (the verifier prompt only asks for notes)."""
    ver = ver or {}
    notes = ver.get("notes") or ver.get("verifier_notes") or []
    return ver.get("rationale") or "; ".join(str(n) for n in notes if n) or None


def is_rule_source(key: str) -> bool:
    """Deterministic category sources (rule pack, released learned rules); only they may set the category SPHT."""
    return key == "rules" or key.startswith("learned_rule:")


AGENT_PROPOSERS = {"medical_agent": "MEDICAL_AGENT", "risk_agent": "RISK_AGENT"}


def resolve_conservative(jurisdiction: str, rule_result: dict, candidates: dict[str, str | None],
                         awareness_iso: str | None = None, lang: str | None = None) -> tuple[dict, dict]:
    """Return (criticality, resolution). ``rule_result`` is ``rules.classify`` output; ``candidates`` maps the source
    (``medical_agent``, ``risk_agent``, ``learned_rule:<id>``) to its category. The strictest category and the shortest
    deadline win, except that an agent's SPHT is only a proposal (API contract M4): it does not set the category; the
    medical review decides it (``resolution.spht_proposed_by`` -> ``sphtCheck``)."""
    pack = rules.load_pack(jurisdiction)
    all_cats = {"rules": rule_result["category"], **{k: v for k, v in candidates.items() if v in CATEGORY_STRICTNESS}}
    spht_agents = sorted(AGENT_PROPOSERS.get(k, k.upper()) for k, v in all_cats.items()
                         if v == "SPHT" and not is_rule_source(k))
    binding = {k: v for k, v in all_cats.items() if v != "SPHT" or is_rule_source(k)}
    applied = min(binding.values(), key=CATEGORY_STRICTNESS.index)
    crit = dict(rule_result)
    if applied != rule_result["category"]:
        cat = pack["categories"][applied]
        crit.update({"category": applied, "reportable": bool(cat.get("reportable")) or rule_result["reportable"],
                     "spht": applied == "SPHT", "report_type": cat.get("report_type") or rule_result.get("report_type"),
                     "is_serious": rule_result["is_serious"] or applied in CATEGORY_STRICTNESS[:3],
                     "deadline_key": cat.get("deadline") or rule_result.get("deadline_key"),
                     "trend_relevant": rule_result.get("trend_relevant") or bool(cat.get("trend_input")) or applied == "TREND",
                     "fsca_review_recommended": rule_result.get("fsca_review_recommended") or bool(cat.get("fsca_review"))})
        crit["channel"] = rules.channel_for(jurisdiction, crit.get("report_type"))
        from ..i18n import L, normalize, system_agent_language

        cats = ", ".join(f"{k}={v}" for k, v in all_cats.items())
        crit["reasons"] = list(rule_result["reasons"]) + [
            L(normalize(lang) or system_agent_language(None), f"Konservative Auflösung: {cats} -> strengere Kategorie {applied}",
              f"Conservative resolution: {cats} -> stricter category {applied}")]
    if spht_agents:
        from ..i18n import L, normalize, system_agent_language

        who = ", ".join(spht_agents)
        crit["reasons"] = list(crit.get("reasons") or []) + [
            L(normalize(lang) or system_agent_language(None),
              f"SPHT-Vorschlag ({who}) ohne Regelkriterium – setzt die Kategorie nicht; fachliche Entscheidung im "
              f"Medical Review, 2-Tage-Schutzfrist bis dahin",
              f"SPHT proposal ({who}) without a rule criterion – does not set the category; expert decision in the "
              f"medical review, 2-day protective deadline until then")]
    # shortest deadline among the binding candidate categories (an agent-only SPHT is protected by the deadline guard)
    keys = [pack["categories"][c].get("deadline") for c in binding.values() if pack["categories"].get(c, {}).get("deadline")]
    if keys:
        def days(k: str) -> float:
            spec = pack["deadlines"][k]
            return spec["hours"] / 24 if "hours" in spec else spec["days"]

        shortest = min(keys, key=days)
        if not crit.get("deadline_key") or days(shortest) < days(crit["deadline_key"]):
            crit["deadline_key"] = shortest
    spec = pack["deadlines"].get(crit["deadline_key"]) if crit.get("deadline_key") else None
    crit["deadline_days"] = spec.get("days") if spec else None
    crit["legal_basis"] = spec.get("legal_basis") if spec else None
    resolution = {"candidates": all_cats, "applied": applied, "deadline_key": crit.get("deadline_key"),
                  "conservative_override": applied != rule_result["category"]
                  or crit.get("deadline_key") != rule_result.get("deadline_key"),
                  "agreement": len(set(all_cats.values())) == 1, "spht_proposed_by": spht_agents}
    return crit, resolution
