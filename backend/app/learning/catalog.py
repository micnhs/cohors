"""Correction-reason catalogue (mandatory for every human override of an AI result and every field correction)."""
from __future__ import annotations

from ..services.workflow import WorkflowError

# code -> (German label, counts as AI error for pattern detection)
REASONS: dict[str, tuple[str, bool]] = {
    "DEADLINE_WRONG": ("Frist falsch", True),
    "CATEGORY_WRONG": ("Kategorie/Kritikalität falsch", True),
    "REPORTABILITY_WRONG": ("Meldepflicht falsch eingeschätzt", True),
    "CAUSALITY_OVERESTIMATED": ("Kausalität überschätzt", True),
    "CAUSALITY_UNDERESTIMATED": ("Kausalität unterschätzt", True),
    "SEVERITY_WRONG": ("Schweregrad falsch", True),
    "IMDRF_WRONG": ("IMDRF-Code falsch", True),
    "EXTRACTION_WRONG": ("Extraktion falsch (Feld/Produkt/Lot/Datum)", True),
    "DUPLICATE_MISSED": ("Duplikat nicht erkannt", True),
    "DUPLICATE_WRONG": ("Fälschlich als Duplikat erkannt", True),
    "RATIONALE_INCOMPLETE": ("Begründung unvollständig/fehlerhaft", True),
    "NEW_INFORMATION": ("Neue Information (kein KI-Fehler)", False),
    "OTHER": ("Sonstiges (Freitext erforderlich)", True),
}

# field -> suggested reason (UI pre-selection only; the reviewer must confirm it)
FIELD_SUGGESTION = {
    "category": "CATEGORY_WRONG", "deadline_days": "DEADLINE_WRONG", "serious": "SEVERITY_WRONG",
    "spht": "CATEGORY_WRONG", "harm_severity": "SEVERITY_WRONG", "imdrf_codes": "IMDRF_WRONG",
    "summary": "RATIONALE_INCOMPLETE", "rationale": "RATIONALE_INCOMPLETE", "trend_relevant": "CATEGORY_WRONG",
    "reportability": "REPORTABILITY_WRONG", "report_type": "REPORTABILITY_WRONG",
}

FIELD_LABELS_DE = {
    "category": "Kategorie", "deadline_days": "Frist", "serious": "Schwerwiegend", "spht": "SPHT",
    "harm_severity": "Schweregrad", "causality": "Kausalität", "imdrf_codes": "IMDRF-Codes", "summary": "Zusammenfassung",
    "rationale": "Begründung", "trend_relevant": "Trendrelevanz", "reportability": "Meldepflicht",
    "report_type": "Berichtstyp",
}

FIELD_LABELS_EN = {
    "category": "category", "deadline_days": "deadline", "serious": "serious", "spht": "SPHT",
    "harm_severity": "severity", "causality": "causality", "imdrf_codes": "IMDRF codes", "summary": "summary",
    "rationale": "rationale", "trend_relevant": "trend relevance", "reportability": "reportability",
    "report_type": "report type",
}


def catalogue() -> list[dict]:
    return [{"code": k, "label": v[0], "aiError": v[1]} for k, v in REASONS.items()]


def is_ai_error(code: str | None) -> bool:
    return bool(code and REASONS.get(code, ("", True))[1])


def resolve_reasons(fields: list[str], reason_codes: dict | None, reason_code: str | None, reason_text: str | None,
                    *, labels: dict | None = None) -> dict[str, str]:
    """Return field -> reason code. Raises 422 (German) if a changed field has no (valid) reason or OTHER lacks text."""
    reason_codes = {k: (v or "").strip().upper() for k, v in (reason_codes or {}).items() if v}
    default = (reason_code or "").strip().upper() or None
    out, missing = {}, []
    for f in fields:
        code = reason_codes.get(f) or default
        if not code:
            missing.append(f)
            continue
        if code not in REASONS:
            raise WorkflowError(f"Unbekannter Korrekturgrund {code}.", 422)
        out[f] = code
    if missing:
        names = ", ".join((labels or FIELD_LABELS_DE).get(f, f) for f in missing)
        raise WorkflowError(f"Korrekturgrund erforderlich für: {names} (Pflichtangabe aus dem Korrekturgrund-Katalog).", 422)
    if "OTHER" in out.values() and not (reason_text or "").strip():
        raise WorkflowError("Für den Korrekturgrund 'Sonstiges' ist ein Freitext erforderlich.", 422)
    return out
