"""PII redaction (pilot regex): names after salutations are masked, clinical words are not."""
from app.agents.pii import redact


def test_patient_name_redacted_but_lowercase_clinical_words_kept():
    text, n = redact("Patient verstorben. Patientin Erika Musterfrau, Herr Meier mit Fieber, patient died.")
    assert "Patient verstorben" in text and "patient died" in text
    assert "Erika Musterfrau" not in text and "Meier" not in text and n == 2
