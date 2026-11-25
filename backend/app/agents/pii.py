"""Lightweight PII redaction for incoming narratives (pilot). Phase 2: Azure AI Language PII detection."""
from __future__ import annotations

import re

_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("PHONE", re.compile(r"(?<!\w)(?:\+|00)\d[\d \-/]{7,}\d")),
    ("IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}\b")),
    ("DOB", re.compile(r"(?i)\b(?:geb\.|geboren am|born|dob|geburtsdatum)[:\s]*\d{1,2}[./-]\d{1,2}[./-]\d{2,4}")),
    # case-insensitive only for the salutation; the name itself must be capitalised (else "Patient verstorben" is redacted)
    ("PATIENT_NAME", re.compile(r"\b(?i:patient(?:in)?|herr|frau|mr\.?|mrs\.?|ms\.?)\s+(?!(?i:mit|with|wurde|was|ist|is|verstarb|verstorben|erlitt|zeigte|klagte|hatte|died|had|presented|developed|underwent)\b)([A-ZÄÖÜ][a-zäöüß]+(?:[ -][A-ZÄÖÜ][a-zäöüß]+)?)")),
    ("HANDLE", re.compile(r"(?<!\w)@[A-Za-z0-9_]{3,}")),
    ("INSURANCE_NO", re.compile(r"(?i)\b(?:versichertennummer|kv-nr\.?|nhs number|ppsn)[:\s]*[A-Z0-9 ]{6,}")),
]


def redact(text: str | None) -> tuple[str | None, int]:
    if not text:
        return text, 0
    count = 0
    for label, pattern in _PATTERNS:
        if label == "PATIENT_NAME":
            def _sub(mt):
                return mt.group(0).replace(mt.group(1), "[PATIENT]")
            text, n = pattern.subn(_sub, text)
        else:
            text, n = pattern.subn(f"[{label}]", text)
        count += n
    return text, count
