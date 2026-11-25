"""Classification of pipeline/agent failures into a "Fehlerdetails"/"error details" view (type, missing field,
explanation, recommended action) in German (``messageDe``/``recommendationDe``, kept for backward compatibility) and
English (``messageEn``/``recommendationEn``). The same structure is written to the ledger (AGENT_FAILED) and shown in the
case/signal view."""
from __future__ import annotations

import re

STEP_LABELS = {"EXTRACTION": "Extraktion", "INTAKE": "Intake/Triage", "MEDICAL": "Medizinische Bewertung",
               "VERIFIER": "Verifier (Zweitmeinung)", "CORRELATION": "Korrelation/Statistik", "RISK": "Risiko/Kritikalität"}
STEP_AGENT = {"INTAKE": "signal_intake", "MEDICAL": "medical_assessment", "VERIFIER": "medical_verifier",
              "CORRELATION": "correlation", "RISK": "risk_criticality"}
AGENT_STEP = {v: k for k, v in STEP_AGENT.items()}

TYPE_LABELS = {
    "SCHEMA_VALIDATION": "Schema-Validierung", "TIMEOUT": "Zeitüberschreitung", "CONTENT_FILTER": "Inhaltsfilter",
    "RATE_LIMIT": "Kontingent/Rate-Limit", "AUTH": "Authentifizierung/Berechtigung", "NO_TEXT_LAYER": "Kein Text extrahierbar",
    "NO_SIGNAL": "Kein Signal", "JOB_LOST": "Hintergrundjob verloren", "SERVICE_ERROR": "Dienst-/Modellfehler",
    "UPSTREAM_FAILED": "Vorheriger Schritt fehlgeschlagen", "UNKNOWN": "Unbekannter Fehler",
}

STEP_LABELS_EN = {"EXTRACTION": "Extraction", "INTAKE": "Intake/triage", "MEDICAL": "Medical assessment",
                  "VERIFIER": "Verifier (second opinion)", "CORRELATION": "Correlation/statistics", "RISK": "Risk/criticality"}

TYPE_LABELS_EN = {
    "SCHEMA_VALIDATION": "Schema validation", "TIMEOUT": "Timeout", "CONTENT_FILTER": "Content filter",
    "RATE_LIMIT": "Quota/rate limit", "AUTH": "Authentication/authorisation", "NO_TEXT_LAYER": "No extractable text",
    "NO_SIGNAL": "No signal", "JOB_LOST": "Background job lost", "SERVICE_ERROR": "Service/model error",
    "UPSTREAM_FAILED": "Previous step failed", "UNKNOWN": "Unknown error",
}

_TEXT_EN = {
    "SCHEMA_VALIDATION": ("The model response did not match the expected JSON schema{field}.",
                          "Restart the AI assessment. If the error recurs, add the missing data manually "
                          "(correct master data) or assess manually."),
    "TIMEOUT": ("The model did not respond in time (timeout).",
                "Restart the AI assessment – usually a transient problem."),
    "CONTENT_FILTER": ("The Azure content filter blocked the request or response (medical content can be "
                       "misclassified as harmful).",
                       "Review the original document and assess manually; have the content filter configuration checked if needed."),
    "RATE_LIMIT": ("The model quota (tokens/requests per minute) was exhausted.",
                   "Wait a few minutes and restart the AI assessment."),
    "AUTH": ("The service rejected the request due to missing authorisation/authentication.",
             "Inform the administrator (check managed identity/roles); assess manually in the meantime."),
    "NO_TEXT_LAYER": ("The document has no text layer (scan/image) and Content Understanding or LLM vision was not "
                      "available – no text was extracted.",
                      "Enable Content Understanding and \"Restart extraction\", upload a document with a text layer as a "
                      "follow-up document or enter the fields manually."),
    "NO_SIGNAL": ("There is no primary signal for this case.", "Add a follow-up document or assess manually."),
    "JOB_LOST": ("The background job was interrupted (restart/deployment) and did not complete.",
                 "Restart the AI assessment."),
    "SERVICE_ERROR": ("The model/agent service reported an error.",
                      "Restart the AI assessment; if the error recurs, assess manually."),
    "UPSTREAM_FAILED": ("This step was not executed because a previous step failed.",
                        "Fix the error of the previous step and restart the AI assessment."),
    "UNKNOWN": ("Unexpected error during processing.", "Restart the AI assessment; if the error recurs, assess manually "
                                                       "and inform the administrator."),
}

_TEXT = {
    "SCHEMA_VALIDATION": ("Die Modellantwort entsprach nicht dem erwarteten JSON-Schema{field}.",
                          "KI-Bewertung neu starten. Tritt der Fehler erneut auf, fehlende Angaben manuell ergänzen "
                          "(Stammdaten korrigieren) oder manuell bewerten.", "RERUN_AI"),
    "TIMEOUT": ("Das Modell hat nicht rechtzeitig geantwortet (Zeitüberschreitung).",
                "KI-Bewertung neu starten – in der Regel ein vorübergehendes Problem.", "RERUN_AI"),
    "CONTENT_FILTER": ("Der Azure-Inhaltsfilter hat die Anfrage oder Antwort blockiert (medizinische Inhalte können "
                       "fälschlich als schädlich eingestuft werden).",
                       "Originaldokument sichten und manuell bewerten; ggf. Content-Filter-Konfiguration prüfen lassen.",
                       "MANUAL_ASSESSMENT"),
    "RATE_LIMIT": ("Das Modell-Kontingent (Tokens/Anfragen pro Minute) war ausgeschöpft.",
                   "Einige Minuten warten und KI-Bewertung neu starten.", "RERUN_AI"),
    "AUTH": ("Der Dienst hat die Anfrage wegen fehlender Berechtigung/Authentifizierung abgelehnt.",
             "Administrator informieren (Managed Identity/Rollen prüfen); bis dahin manuell bewerten.", "MANUAL_ASSESSMENT"),
    "NO_TEXT_LAYER": ("Das Dokument hat keine Textebene (Scan/Bild) und Content Understanding bzw. LLM-Vision war nicht "
                      "verfügbar – es wurde kein Text extrahiert.",
                      "Content Understanding aktivieren und „Extraktion neu starten“, ein Dokument mit Textebene als "
                      "Folgedokument hochladen oder Felder manuell erfassen.", "RERUN_EXTRACTION"),
    "NO_SIGNAL": ("Zum Fall ist kein Primärsignal vorhanden.", "Folgedokument hinzufügen oder manuell bewerten.", "ADD_DOCUMENT"),
    "JOB_LOST": ("Der Hintergrundjob wurde unterbrochen (Neustart/Deployment) und nicht abgeschlossen.",
                 "KI-Bewertung neu starten.", "RERUN_AI"),
    "SERVICE_ERROR": ("Der Modell-/Agentendienst hat einen Fehler gemeldet.",
                      "KI-Bewertung neu starten; bei wiederholtem Fehler manuell bewerten.", "RERUN_AI"),
    "UPSTREAM_FAILED": ("Dieser Schritt wurde nicht ausgeführt, weil ein vorheriger Schritt fehlgeschlagen ist.",
                        "Fehler des vorherigen Schritts beheben und KI-Bewertung neu starten.", "RERUN_AI"),
    "UNKNOWN": ("Unerwarteter Fehler bei der Verarbeitung.", "KI-Bewertung neu starten; bei wiederholtem Fehler manuell "
                                                             "bewerten und Administrator informieren.", "RERUN_AI"),
}

_MISSING = re.compile(r"misses keys \[([^\]]*)\]|missing (?:required )?(?:key|field|property)s? '?\"?([\w.]+)", re.I)


def classify(message: str | None, *, exc_type: str | None = None) -> str:
    m = (message or "").lower()
    t = (exc_type or "").lower()
    if "background job lost" in m or "job lost" in m:
        return "JOB_LOST"
    if "no primary signal" in m:
        return "NO_SIGNAL"
    if "content_filter" in m or "content filter" in m or "responsibleaipolicyviolation" in m or "content management policy" in m:
        return "CONTENT_FILTER"
    if "timeout" in m or "timed out" in m or "deadline exceeded" in m or "timeout" in t:
        return "TIMEOUT"
    if "429" in m or "rate limit" in m or "ratelimit" in m or "too many requests" in m or "quota" in m:
        return "RATE_LIMIT"
    if "401" in m or "403" in m or "unauthorized" in m or "forbidden" in m or "credential" in m or "permission" in m:
        return "AUTH"
    if ("misses keys" in m or "invalid json" in m or "no json object" in m or "validation error" in m or "schema" in m
            or "keyerror" in t or "validationerror" in t or "jsondecodeerror" in t):
        return "SCHEMA_VALIDATION"
    if "finish_reason length" in m:
        return "SCHEMA_VALIDATION"
    if "failed" in m or "status" in m or "error" in m:
        return "SERVICE_ERROR"
    return "UNKNOWN"


def missing_field(message: str | None) -> str | None:
    mt = _MISSING.search(message or "")
    if not mt:
        return None
    raw = mt.group(1) if mt.group(1) is not None else mt.group(2)
    names = [x.strip(" '\"") for x in (raw or "").split(",") if x.strip(" '\"")]
    return ", ".join(names) or None


def error_info(message: str | None, *, exc_type: str | None = None, error_type: str | None = None) -> dict:
    et = error_type or classify(message, exc_type=exc_type)
    field = missing_field(message) if et == "SCHEMA_VALIDATION" else None
    msg, rec, action = _TEXT[et]
    msg_en, rec_en = _TEXT_EN[et]
    return {"type": et, "typeLabel": TYPE_LABELS[et], "typeLabelEn": TYPE_LABELS_EN[et], "field": field,
            "messageDe": msg.format(field=f" – fehlendes/ungültiges Feld: {field}" if field else ""),
            "recommendationDe": rec,
            "messageEn": msg_en.format(field=f" – missing/invalid field: {field}" if field else ""),
            "recommendationEn": rec_en, "recommendedAction": action,
            "technical": (f"{exc_type}: {message}" if exc_type and message and not message.startswith(exc_type) else message or None)}


def ledger_payload(info: dict) -> dict:
    return {"error_type": info["type"], "error_field": info.get("field"), "message_de": info["messageDe"],
            "recommendation_de": info["recommendationDe"], "message_en": info.get("messageEn"),
            "recommendation_en": info.get("recommendationEn"), "recommended_action": info.get("recommendedAction")}


def extraction_error(meta: dict | None, cu_enabled: bool) -> dict | None:
    """The extraction step itself has no agent; a 'manual' method means no text could be obtained (scan without CU)."""
    if not meta or meta.get("method") != "manual":
        return None
    info = error_info(meta.get("reason"), error_type="NO_TEXT_LAYER")
    if cu_enabled:
        info["recommendationDe"] = ("Content Understanding ist inzwischen aktiv – „Extraktion neu starten“. Alternativ "
                                    "Folgedokument mit Textebene hochladen oder Felder manuell erfassen.")
        info["recommendationEn"] = ("Content Understanding is now active – \"Restart extraction\". Alternatively upload a "
                                    "follow-up document with a text layer or enter the fields manually.")
    else:
        info["recommendedAction"] = "ENABLE_CU"
    return info
