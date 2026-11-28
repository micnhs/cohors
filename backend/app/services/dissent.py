"""M1 directed verifier dissent (API contract docs/api-contract-eval2-mdr87.md section 2).

* ``current`` / ``for_case``: the decision-relevant dissent of a case (latest successful verifier run, else the one
  stored in the proposal), with direction and rationales also for runs before these were computed at run time.
* ``target_category``: validation and category effect of ``dissentResolution`` in the medical review. There is no
  "second model wins": the Medical Reviewer decides, the deadline guard (R1) applies the deadline effect.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from .. import rules
from ..agents import consensus
from ..models import AgentAssessment, Case
from ..schemas import DAYS_TO_RULE
from .workflow import WorkflowError

RESOLUTIONS = ("ADOPT_VERIFIER", "KEEP_PRIMARY", "OWN_ASSESSMENT")
# statuses in which the medical review (and therefore the dissent resolution) is still to come
OPEN_STATES = ("AI_ASSESSED", "AI_FAILED", "MEDICAL_REVIEW", "DEFERRED", "INFO_REQUESTED")


def legacy_split(ver_out: dict) -> tuple[dict | None, dict | None]:
    """(dissent, code_mismatch) of a verifier output. Runs before v2026.11.2 stored IMDRF/severity differences as
    dissent; those are shown as code mismatch now (only category/deadline/reportability/causality are dissent)."""
    d, cm = ver_out.get("dissent"), ver_out.get("code_mismatch")
    if not d or "code_mismatch" in ver_out:
        return d, cm
    minor = [f for f in d.get("fields") or [] if f in ("imdrf", "severity")]
    major = [f for f in d.get("fields") or [] if f not in minor]
    pick = lambda fs, extra: {"fields": fs, "primary": {f: (d.get("primary") or {}).get(f) for f in fs},  # noqa: E731
                              "verifier": {f: (d.get("verifier") or {}).get(f) for f in fs}, **extra}
    return (pick(major, {"verifierNotes": d.get("verifierNotes") or [], "severity": "HIGH", "resolution": "HUMAN_REVIEW"})
            if major else None,
            pick(minor, {"verifierNotes": [] if major else d.get("verifierNotes") or [], "severity": "LOW",
                         "resolution": "INFO"}) if minor else None)


def enrich(d: dict | None, jurisdiction: str, med: dict | None = None, ver_out: dict | None = None) -> dict | None:
    """Add the M1 fields to a dissent stored before they were computed at run time (same server-side ranks)."""
    if not d:
        return d
    d = dict(d)
    if "direction" not in d:
        d.update(consensus.dissent_directions(list(d.get("fields") or []), d.get("primary"), d.get("verifier"),
                                              jurisdiction))
    if "primaryRationale" not in d:
        d["primaryRationale"] = consensus.primary_rationale(med) if med else None
    if "verifierRationale" not in d:
        d["verifierRationale"] = (consensus.verifier_rationale(ver_out) if ver_out
                                  else "; ".join(str(n) for n in d.get("verifierNotes") or [] if n) or None)
    return d


def current(case: Case, ver_a: AgentAssessment | None, med: dict | None = None) -> dict | None:
    ok = ver_a is not None and ver_a.status == "OK"
    d = legacy_split(ver_a.output or {})[0] if ok else (case.proposal or {}).get("dissent")
    return enrich(d, case.jurisdiction or "EU", med, (ver_a.output or {}) if ok else None)


def for_case(db: Session, case: Case) -> dict | None:
    from .pipeline import effective_medical, latest_assessments

    asm = latest_assessments(db, case.case_id)
    med_a = asm.get("medical_assessment")
    return current(case, asm.get("medical_verifier"),
                   effective_medical(asm) if med_a is not None and med_a.status == "OK" else None)


def pending(case: Case) -> bool:
    """List flag without an assessment query: stored dissent that needs a resolution in the coming medical review."""
    prop = case.proposal or {}
    d = prop.get("dissent")
    if not d or prop.get("dissent_resolution") or case.status not in OPEN_STATES:
        return False
    if "resolutionRequired" in d:
        return bool(d["resolutionRequired"])
    return any(f in consensus.DECISION_FIELDS for f in d.get("fields") or [])


def adopted_category(d: dict, jurisdiction: str) -> str | None:
    """Verifier category to adopt (None = the verifier agrees on the category, nothing to change); 422
    DISSENT_ADOPT_NOT_DERIVABLE if the verifier implies neither a category nor a deadline."""
    fields = d.get("fields") or []
    if "category" not in fields and "deadline" not in fields:
        return None
    ver = d.get("verifier") or {}
    if ver.get("category"):
        return ver["category"]
    spec = rules.load_pack(jurisdiction)["deadlines"].get(ver.get("deadline") or "") or {}
    days = spec["hours"] / 24 if "hours" in spec else spec.get("days")
    derived = DAYS_TO_RULE.get(int(days)) if days else None
    if derived:
        return derived
    raise WorkflowError("dissent resolution ADOPT_VERIFIER: no category derivable from the verifier assessment", 422,
                        code="DISSENT_ADOPT_NOT_DERIVABLE",
                        detail_de="Aus der Verifier-Bewertung lässt sich keine Kategorie ableiten – bitte "
                                  "„Eigene Einstufung“ (OWN_ASSESSMENT) mit eigener Kategorie verwenden.")


def target_category(d: dict | None, value: str | None, *, action: str, justification: str | None, current: str | None,
                    changed: str | None, own_changes: bool, jurisdiction: str, resolved: bool) -> str | None:
    """Validate ``dissentResolution`` (422 codes of contract section 2) and return the category of the medical review
    (None = keep ``current``). ``changed`` is the category implied by ``changes``; without a dissent the resolution has
    no effect."""
    if not d:
        return changed
    if value is None:
        if d.get("resolutionRequired") and not resolved:
            raise WorkflowError("dissent resolution required", 422, code="DISSENT_RESOLUTION_REQUIRED",
                                detail_de="Dissens zwischen Erstbewertung und Verifier: Bitte die Auflösung wählen "
                                          "(Verifier übernehmen, Erstbewertung beibehalten oder eigene Einstufung).")
        return changed
    if value not in RESOLUTIONS:
        raise WorkflowError(f"unknown dissent resolution {value}", 422, code="VALIDATION_ERROR")
    if not (justification or "").strip():
        raise WorkflowError("justification required for the dissent resolution", 422, code="JUSTIFICATION_REQUIRED",
                            detail_de="Für die Auflösung des Dissenses ist eine Begründung erforderlich.")
    conflict = WorkflowError(f"dissent resolution {value} contradicts the category change", 422,
                             code="DISSENT_RESOLUTION_CONFLICT",
                             detail_de="Die gewählte Dissens-Auflösung widerspricht der geänderten Kategorie.")
    if value == "ADOPT_VERIFIER":
        target = adopted_category(d, jurisdiction)
        if changed is not None and changed != (target or current):
            raise conflict
        return target if target != current else None
    if value == "KEEP_PRIMARY":
        if changed is not None and changed != current:
            raise conflict
        return None
    if action != "ACCEPT_WITH_CHANGES" or not own_changes:
        raise WorkflowError("dissent resolution OWN_ASSESSMENT requires own category, deadline, seriousness or SPHT", 422,
                            code="DISSENT_OWN_ASSESSMENT_CHANGES_REQUIRED",
                            detail_de="„Eigene Einstufung“ erfordert „Ändern + Annehmen“ mit eigener Kategorie, Frist, "
                                      "Schwere oder SPHT.")
    return changed
