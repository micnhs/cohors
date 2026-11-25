"""API errors: stable machine-readable ``code`` + localized ``message`` (Accept-Language / ``?lang=``, en|de).

Response body: ``detail`` (technical English, unchanged), ``code``, ``message`` + ``lang`` (localized for the caller),
``detailEn`` and ``detailDe`` (both variants), plus optional extra fields (e.g. ``deadlineImpact``)."""
from __future__ import annotations

import re

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

STATUS_DE = {
    "RECEIVED": "Eingegangen", "TRIAGED": "KI-Analyse läuft", "AI_ASSESSED": "KI-Analyse läuft",
    "AI_FAILED": "KI-Analyse fehlgeschlagen", "MEDICAL_REVIEW": "Medical Review", "DEFERRED": "Zurückgestellt",
    "INFO_REQUESTED": "Informationen angefordert", "RA_REVIEW": "RA Review", "CLOSED_NOT_REPORTABLE": "Geschlossen – nicht meldepflichtig",
    "REPORT_DRAFTED": "Bericht entworfen", "SUBMISSION_APPROVED": "Einreichung freigegeben", "SUBMITTED": "Übermittelt",
    "ACKNOWLEDGED": "Bestätigt", "SUBMISSION_FAILED": "Übermittlung fehlgeschlagen", "CLOSED": "Geschlossen",
}


def _st(s: str) -> str:
    return STATUS_DE.get(s, s)


_RULES: list[tuple[str, re.Pattern, object]] = [
    ("MANUAL_ASSESSMENT_REQUIRED", re.compile(r"^manual assessment required"), "Manuelle Bewertung erforderlich: Es liegt keine KI-Bewertung vor (Fail-safe). "
                                                 "Bitte „Ändern + Annehmen“ wählen und eine Kritikalitätskategorie setzen."),
    ("JUSTIFICATION_REQUIRED", re.compile(r"^justification required for changes"), "Für Änderungen ist eine Begründung erforderlich."),
    ("JUSTIFICATION_REQUIRED", re.compile(r"^justification required"), "Eine Begründung ist erforderlich."),
    ("INVALID_TRANSITION", re.compile(r"^transition (\w+) -> (\w+) not allowed"),
     lambda m: f"Statuswechsel von „{_st(m[1])}“ nach „{_st(m[2])}“ ist nicht zulässig."),
    ("HUMAN_GATE_ROLE_REQUIRED", re.compile(r"^human gate (\w+) -> (\w+) requires role (.+)$"),
     lambda m: f"Für den Schritt „{_st(m[1])}“ → „{_st(m[2])}“ ist die Rolle {m[3]} erforderlich."),
    ("INVALID_STATUS_FOR_MEDICAL_REVIEW", re.compile(r"^case is (\w+), medical review only possible in MEDICAL_REVIEW"),
     lambda m: f"Der Fall ist im Status „{_st(m[1])}“ – Medical Review ist nur im Status „Medical Review“ möglich."),
    ("INVALID_STATUS_FOR_RA_REVIEW", re.compile(r"^case is (\w+), RA review only possible in RA_REVIEW"),
     lambda m: f"Der Fall ist im Status „{_st(m[1])}“ – RA Review ist nur im Status „RA Review“ möglich."),
    ("RERUN_NOT_ALLOWED", re.compile(r"^re-run not allowed in status (\w+)"),
     lambda m: f"Erneute KI-Analyse ist im Status „{_st(m[1])}“ nicht möglich."),
    ("RERUN_ONLY_INCIDENT", re.compile(r"^re-run is only possible for incident cases"), "Erneute KI-Analyse ist nur für Vorkommnisfälle möglich."),
    ("ROLE_REQUIRED", re.compile(r"requires role ([\w/ ]+)"), lambda m: f"Diese Aktion erfordert die Rolle {m[1].strip()}."),
    ("FOUR_EYES_VIOLATION", re.compile(r"^four-eyes principle"), "Vier-Augen-Prinzip: Freigebende Person muss sich vom Autor/letzten Bearbeiter unterscheiden."),
    ("UNKNOWN_CATEGORY", re.compile(r"^unknown category (\S+)"), lambda m: f"Unbekannte Kategorie {m[1]}."),
    ("UNKNOWN_JURISDICTION", re.compile(r"^unknown jurisdiction (\S+)"), lambda m: f"Unbekannte Jurisdiktion {m[1]}."),
    ("MASTER_DATA_PRECHECK_FAILED", re.compile(r"^master-data pre-check failed: (.*)"), lambda m: f"Stammdaten-Vorprüfung fehlgeschlagen: {m[1]}"),
    ("CASE_NOT_FOUND", re.compile(r"^case (.+) not found"), lambda m: f"Fall {m[1]} nicht gefunden."),
    ("NOT_FOUND", re.compile(r"not found"), "Nicht gefunden."),
    ("FILE_TOO_LARGE", re.compile(r"^file too large"), "Datei zu groß (max. 20 MB)."),
    ("NO_TEXT_EXTRACTED", re.compile(r"^no text could be extracted"), "Aus dem Dokument konnte kein Text extrahiert werden."),
    ("NOT_AUTHENTICATED", re.compile(r"^Not authenticated|^missing bearer token", re.I), "Nicht angemeldet."),
    ("FORBIDDEN", re.compile(r"^role required|^insufficient role|^forbidden", re.I), "Keine Berechtigung für diese Aktion."),
]


def classify(detail: str) -> tuple[str | None, str | None]:
    """(stable code, German message) for a known English backend message."""
    for code, pattern, repl in _RULES:
        m = pattern.search(detail)
        if m:
            return code, (repl(m) if callable(repl) else repl)  # type: ignore[operator]
    return None, None


def german(detail: str) -> str | None:
    return classify(detail)[1]


def english(detail: str) -> str:
    """User-facing English message: the technical detail, sentence-cased and terminated."""
    d = (detail or "").strip()
    if not d:
        return d
    d = d[0].upper() + d[1:]
    return d if d[-1] in ".!?)" else d + "."


STATUS_CODES = {400: "BAD_REQUEST", 401: "NOT_AUTHENTICATED", 403: "FORBIDDEN", 404: "NOT_FOUND", 409: "CONFLICT",
                413: "PAYLOAD_TOO_LARGE", 415: "UNSUPPORTED_MEDIA_TYPE", 422: "VALIDATION_ERROR", 429: "RATE_LIMITED"}


class ApiError(HTTPException):
    """HTTPException with German message, code and extra response fields (e.g. ``deadlineImpact``)."""

    def __init__(self, status_code: int, detail: str, *, detail_de: str | None = None, code: str | None = None, **extra):
        super().__init__(status_code, detail)
        self.detail_de, self.code, self.extra = detail_de, code, extra


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    from .i18n import request_lang

    detail = exc.detail
    body: dict = {"detail": detail}
    code = getattr(exc, "code", None)
    if isinstance(detail, str):
        from .server_texts import to_english

        rule_code, rule_de = classify(detail)
        de = getattr(exc, "detail_de", None) or rule_de
        en_tx = to_english(detail)
        if en_tx != detail:  # German server text (e.g. learning-loop WorkflowError): keep it as detailDe
            de = de or detail
        en = english(en_tx or detail)
        code = code or rule_code
        if de:
            body["detailDe"] = de
        body["detailEn"] = en
        lang = request_lang(request)
        body["message"], body["lang"] = (de, "de") if lang == "de" and de else (en, "en")
    code = code or STATUS_CODES.get(exc.status_code) or ("INTERNAL_ERROR" if exc.status_code >= 500 else f"HTTP_{exc.status_code}")
    body["code"] = code
    body.update(getattr(exc, "extra", None) or {})
    return JSONResponse(body, status_code=exc.status_code, headers=getattr(exc, "headers", None))
