"""Localisation of server-generated notification texts (alerts, escalations, EUDAMED deltas, connector runs,
pre-checks, re-run hints).

The ledger/DB keeps the text as generated (German, language-neutral codes alongside). API views localise at read
time for the request language (``Accept-Language`` / ``?lang=``), so existing rows are shown in English as well.
"""
from __future__ import annotations

import contextvars
import re
from datetime import datetime

from .i18n import DEFAULT_LANG, normalize

_UI_LANG: contextvars.ContextVar[str] = contextvars.ContextVar("ui_lang", default=DEFAULT_LANG)


def set_ui_lang(lang: str | None) -> contextvars.Token:
    return _UI_LANG.set(normalize(lang) or DEFAULT_LANG)


def ui_lang() -> str:
    return _UI_LANG.get()


# ------------------------------------------------------------------------------------------ deadline watch
ROLE_EN = {"MedicalReviewer": "Medical Reviewer", "RAReviewer": "RA Reviewer", "PRRC": "PRRC", "Admin": "Admin"}


def deadline_alert_code(level: int) -> str:
    return "DEADLINE_OVERDUE" if level >= 100 else "DEADLINE_ESCALATION"


def deadline_alert_text(lang: str, *, level: int, deadline_type: str | None, jurisdiction: str | None, case_ref: str,
                        due_at: datetime | None, consumed_pct: float | None = None, remaining_h: float | None = None,
                        target_role: str | None = None) -> str:
    due_de = f"{due_at:%d.%m.%Y %H:%M} UTC" if due_at else "–"
    due_en = f"{due_at:%d %b %Y %H:%M} UTC" if due_at else "–"
    dt, j = deadline_type or "–", jurisdiction or "–"
    if level >= 100:
        if normalize(lang) == "de":
            return f"Frist überschritten: {dt} ({j}) für {case_ref} war fällig am {due_de}"
        return f"Deadline overdue: {dt} ({j}) for {case_ref} was due on {due_en}"
    pct = f"{consumed_pct:.0f}" if consumed_pct is not None else str(level)
    rem = f"{remaining_h:.0f}" if remaining_h is not None else "–"
    if normalize(lang) == "de":
        return (f"Frist {dt} ({j}) für {case_ref}: {pct} % verbraucht, noch {rem} h bis {due_de} – "
                f"Eskalation an {target_role or '–'}")
    return (f"Deadline {dt} ({j}) for {case_ref}: {pct} % consumed, {rem} h left until {due_en} – "
            f"escalated to {ROLE_EN.get(target_role or '', target_role or '–')}")


# ------------------------------------------------------------------------------------------ generic DE -> EN
_D = r"(\d{4}-\d{2}-\d{2})"
_PATTERNS: list[tuple[re.Pattern, str]] = [(re.compile(p), en) for p, en in [
    # EUDAMED master-data deltas
    (r"^Hersteller-SRN (\S+) ist in den öffentlichen EUDAMED-Daten nicht auffindbar\.$",
     r"Manufacturer SRN \1 cannot be found in the public EUDAMED data."),
    (r"^Name des Wirtschaftsakteurs weicht von EUDAMED ab\.$", "Economic operator name differs from EUDAMED."),
    (r"^Status des Wirtschaftsakteurs weicht von EUDAMED ab\.$", "Economic operator status differs from EUDAMED."),
    (r"^Land des Wirtschaftsakteurs weicht ab\.$", "Economic operator country differs."),
    (r"^(.+): UDI-DI lokal als registriert markiert, in EUDAMED nicht gefunden\.$",
     r"\1: UDI-DI marked as registered locally, not found in EUDAMED."),
    (r"^(.+): in EUDAMED registriert\.$", r"\1: registered in EUDAMED."),
    (r"^Handelsname weicht von EUDAMED ab\.$", "Trade name differs from EUDAMED."),
    (r"^Basic UDI-DI weicht von EUDAMED ab\.$", "Basic UDI-DI differs from EUDAMED."),
    (r"^Risikoklasse weicht von EUDAMED ab\.$", "Risk class differs from EUDAMED."),
    (r"^Rechtsgrundlage in EUDAMED (.+), lokal Legacy – Art\.-120-Einstufung prüfen\.$",
     r"Legal basis in EUDAMED \1, locally legacy – check Art. 120 classification."),
    (r"^Rechtsgrundlage in EUDAMED (.+), lokal MDR – Art\.-120-Einstufung prüfen\.$",
     r"Legal basis in EUDAMED \1, locally MDR – check Art. 120 classification."),
    (r"^(.+): EUDAMED-Marktstatus (\S+)\.$", r"\1: EUDAMED market status \2."),
    (r"^(.+): UDI-DI-Datensatz in EUDAMED inaktiv\.$", r"\1: UDI-DI record inactive in EUDAMED."),
    (r"^(.+): Legacy-Zertifikat (\S+) abgelaufen \(" + _D + r"\) ohne gültige Übergangsverlängerung nach "
     r"Art\. 120 Abs\. 2 MDR / VO \(EU\) 2023/607\.$",
     r"\1: legacy certificate \2 expired (\3) without a valid transition extension under Art. 120(2) MDR / "
     r"Regulation (EU) 2023/607."),
    (r"^(.+): Legacy-Zertifikat läuft am " + _D + r" ab\.$", r"\1: legacy certificate expires on \2."),
    (r"^(.+): Zertifikat (\S+) abgelaufen \(" + _D + r"\)\.$", r"\1: certificate \2 expired (\3)."),
    (r"^(.+): Zertifikat (\S+) läuft ab \(" + _D + r"\)\.$", r"\1: certificate \2 expires (\3)."),
    (r"^UDI-DI (\S+) \((.*)\) ist in EUDAMED registriert, lokal unbekannt\.$",
     r"UDI-DI \1 (\2) is registered in EUDAMED but unknown locally."),
    (r"^EUDAMED: weiter in Verkehr$", "EUDAMED: still on the market"),
    (r"^kein EUDAMED-Datensatz$", "no EUDAMED record"),
    (r"^vorhanden$", "present"),
    # connector runs
    (r"^(\d+) Einträge über FSN_MAX_ITEMS_PER_RUN – nächster Lauf$", r"\1 entries above FSN_MAX_ITEMS_PER_RUN – next run"),
    (r"^Ein (\S+)-Abruf läuft bereits$", r"A \1 fetch is already running"),
    # submission master-data pre-check
    (r"^Hersteller-SRN (\S+) unbekannt$", r"Manufacturer SRN \1 unknown"),
    (r"^Hersteller (\S+) Status (\S+)$", r"Manufacturer \1 status \2"),
    (r"^Hersteller (\S+) aktiv$", r"Manufacturer \1 active"),
    (r"^Produkt noch nicht identifiziert – freigegebene unvollständige Meldung \(Art\. 87\(6\) MDR\); UDI-DI- und "
     r"Registrierungsprüfung mit der Folge- bzw\. Abschlussmeldung$",
     "Device not yet identified – approved incomplete report (Art. 87(6) MDR); UDI-DI and registration check with the "
     "follow-up or final report"),
    (r"^UDI-DI (\S+) nicht in den Stammdaten$", r"UDI-DI \1 not in master data"),
    (r"^(.+): nicht in EUDAMED registriert \(Legacy-Produkt\)$", r"\1: not registered in EUDAMED (legacy device)"),
    (r"^(.+): nicht in EUDAMED registriert$", r"\1: not registered in EUDAMED"),
    (r"^(.+) \((\S+)\) registriert$", r"\1 (\2) registered"),
    (r"^(.+): kein Zertifikat hinterlegt$", r"\1: no certificate on file"),
    (r"^Zertifikat (\S+) abgelaufen \((\S+)\) – Legacy-Produkt, Übergangsverlängerung nach Art\. 120\(2\) MDR bis (\S+)$",
     r"Certificate \1 expired (\2) – legacy device, transition extension under Art. 120(2) MDR until \3"),
    (r"^Zertifikat (\S+) (\S+)/abgelaufen \((\S+)\) – Legacy-Produkt ohne Übergangsverlängerung nach Art\. 120\(2\) MDR$",
     r"Certificate \1 \2/expired (\3) – legacy device without transition extension under Art. 120(2) MDR"),
    (r"^Zertifikat (\S+) (\S+)/abgelaufen \((\S+)\)$", r"Certificate \1 \2/expired (\3)"),
    (r"^Zertifikat (\S+) läuft am (\S+) ab$", r"Certificate \1 expires on \2"),
    (r"^Zertifikat (\S+) gültig bis (\S+)$", r"Certificate \1 valid until \2"),
    # re-run hints / fail-safe
    (r"^(\d+) Folgedokument\(e\) seit dem letzten KI-Lauf hochgeladen – Extraktion neu starten, damit die "
     r"Folgeinformation in die Bewertung eingeht\.$",
     r"\1 follow-up document(s) uploaded since the last AI run – restart extraction so the follow-up information is "
     r"included in the assessment."),
    (r"^Content Understanding ist aktiv – das Dokument ohne Textebene kann jetzt extrahiert werden\.$",
     "Content Understanding is active – the document without a text layer can now be extracted."),
    (r"^Kein Text extrahiert \(Scan ohne Textebene, Content Understanding aus\)\.$",
     "No text extracted (scan without text layer, Content Understanding off)."),
    (r"^Felder manuell korrigiert \((.+)\) – KI-Bewertung neu starten; die Korrekturen bleiben maßgeblich\.$",
     r"Fields corrected manually (\1) – restart the AI assessment; the corrections remain authoritative."),
    (r"^KI-Analyse fehlgeschlagen – Fehlerdetails prüfen und KI-Bewertung neu starten oder manuell bewerten\.$",
     "AI analysis failed – check the error details and restart the AI assessment or assess manually."),
    (r"^KI-Analyse fehlgeschlagen – KI-Analyse erneut ausführen oder manuell bewerten \(fail-safe\)$",
     "AI analysis failed – re-run the AI analysis or assess manually (fail-safe)"),
    (r"^Kein extrahierbarer Text \(Scan/Bild\) – manuelle Prüfung des Originaldokuments erforderlich \(fail-safe\)$",
     "No extractable text (scan/image) – manual review of the original document required (fail-safe)"),
    (r"^Produktzuordnung widersprüchlich \(UDI-DI/Lot\) – UDI-DI/Lot in den Falldaten korrigieren und KI-Bewertung neu "
     r"starten oder manuell bewerten\.$",
     "Contradictory device assignment (UDI-DI/lot) – correct UDI-DI/lot in the case data and restart the AI assessment "
     "or assess manually."),
    (r"^Widersprüchliche Produktzuordnung \((.+)\) – keine automatische Zuordnung; UDI-DI/Lot in den Falldaten korrigieren "
     r"und die KI-Analyse erneut ausführen oder manuell bewerten \(fail-safe\)$",
     r"Contradictory device assignment (\1) – no automatic assignment; correct UDI-DI/lot in the case data and re-run "
     r"the AI analysis or assess manually (fail-safe)"),
    # deadline-watch alerts stored before structured localisation (fallback when the deadline row is gone)
    (r"^Frist überschritten: (\S+) \((\S+)\) für (\S+) war fällig am (.+) UTC$",
     r"Deadline overdue: \1 (\2) for \3 was due on \4 UTC"),
    (r"^Frist (\S+) \((\S+)\) für (\S+): (\d+) % verbraucht, noch (-?\d+) h bis (.+) UTC – Eskalation an (\S+)$",
     r"Deadline \1 (\2) for \3: \4 % consumed, \5 h left until \6 UTC – escalated to \7"),
    # learning loop (reason catalogue, gold set, precedents, change proposals)
    (r"^Begründung erforderlich\.$", "Justification required."),
    (r"^Korrekturgrund erforderlich für: (.+) \(Pflichtangabe aus dem Korrekturgrund-Katalog\)\.$",
     r"Correction reason required for: \1 (mandatory entry from the correction-reason catalogue)."),
    (r"^Für den Korrekturgrund 'Sonstiges' ist ein Freitext erforderlich\.$",
     "The correction reason 'Other' requires a free-text explanation."),
    (r"^Nur QA, Medical oder RA Reviewer können Gold-Kandidaten vorschlagen\.$",
     "Only QA, Medical or RA reviewers can propose gold candidates."),
    (r"^Nur abgeschlossene Fälle können in das Gold-Set übernommen werden\.$", "Only closed cases can be added to the gold set."),
    (r"^Fall ist bereits Gold-Kandidat\.$", "Case is already a gold candidate."),
    (r"^Zwillingsfälle legt QA an\.$", "Twin cases are created by QA."),
    (r"^Begründung/Notiz erforderlich \(worin unterscheidet sich der Zwilling\?\)\.$",
     "Justification/note required (how does the twin differ?)."),
    (r"^Freigegebene Gold-Fälle sind eingefroren – neuen Kandidaten anlegen\.$",
     "Approved gold cases are frozen – create a new candidate."),
    (r"^Freigabe des Gold-Sets erfordert die Rolle QA\.$", "Approving the gold set requires the QA role."),
    (r"^Gold-Fall ist bereits (\S+)\.$", r"Gold case is already \1."),
    (r"^Vor der Freigabe Pseudonymisierung bestätigen\.$", "Confirm pseudonymisation before approval."),
    (r"^Keine Änderung seit Version (\S+)\.$", r"No change since version \1."),
    (r"^Nur QA, Medical oder RA Reviewer können Präzedenzfälle vorschlagen\.$",
     "Only QA, Medical or RA reviewers can propose precedents."),
    (r"^Nur abgeschlossene Fälle \(geschlossen/nicht meldepflichtig/ACK\) können Präzedenzfall werden\.$",
     "Only closed cases (closed/not reportable/ACK) can become precedents."),
    (r"^Fall ist bereits Präzedenzfall (\S+)\.$", r"Case is already precedent \1."),
    (r"^Evaluationsdaten \(Held-out-/Eval-Lauf\) können kein Präzedenzfall werden\.$",
     "Evaluation data (held-out/eval run) cannot become a precedent."),
    (r"^Freigabe von Präzedenzfällen erfordert die Rolle QA\.$", "Approving precedents requires the QA role."),
    (r"^Präzedenzfall ist (\S+), nur Kandidaten können freigegeben werden\.$",
     r"Precedent is \1; only candidates can be approved."),
    (r"^Vier-Augen-Prinzip: Vorschlagende Person darf den Präzedenzfall nicht freigeben\.$",
     "Four-eyes principle: the proposer must not approve the precedent."),
    (r"^Präzedenzfall ist nicht pseudonymisiert\.$", "Precedent is not pseudonymised."),
    (r"^Nur freigegebene Präzedenzfälle können verlängert werden\.$", "Only approved precedents can be extended."),
    (r"^Änderungsvorschläge bearbeiten QA, RA Reviewer oder Admin\.$", "Change proposals are handled by QA, RA reviewers or Admin."),
    (r"^Freigabe erst nach Prüfung \(Status UNDER_REVIEW\)\.$", "Approval only after review (status UNDER_REVIEW)."),
    (r"^Freigabe nur durch QA oder RA Reviewer\.$", "Approval only by QA or RA reviewers."),
    (r"^Vier-Augen-Prinzip: Freigabe durch eine andere Person als Ersteller/Prüfer\.$",
     "Four-eyes principle: approval by a person other than the creator/reviewer."),
    (r"^Nur freigegebene Vorschläge können ausgerollt werden\.$", "Only approved proposals can be released."),
    (r"^Release nur durch QA oder RA Reviewer\.$", "Release only by QA or RA reviewers."),
    (r"^Evaluation-Gate muss vor dem Release bestanden sein \(letzter Lauf: keiner\)\.$",
     "The evaluation gate must be passed before release (last run: none)."),
    (r"^Evaluation-Gate muss vor dem Release bestanden sein \(letzter Lauf: (.+)\)\.$",
     r"The evaluation gate must be passed before release (last run: \1)."),
    (r"^Nur ausgerollte Vorschläge können zurückgenommen werden\.$", "Only released proposals can be retired."),
    (r"^Rücknahme nur durch QA oder RA Reviewer\.$", "Retirement only by QA or RA reviewers."),
    (r"^Schattenmodus steuern QA, RA Reviewer oder Admin\.$", "Shadow mode is controlled by QA, RA reviewers or Admin."),
    (r"^Schattenmodus nur für Vorschläge in Prüfung oder freigegeben \(noch nicht ausgerollt\)\.$",
     "Shadow mode only for proposals under review or approved (not yet released)."),
]]


def to_english(text: str | None) -> str | None:
    """Translate a known German server text to English (unknown texts are returned unchanged)."""
    if not text:
        return text
    for pat, en in _PATTERNS:
        if pat.match(text):
            return pat.sub(en, text)
    return text


def localize(text: str | None, lang: str | None = None) -> str | None:
    """Text in the given (or current request) language; multi-line texts are translated per line."""
    if not text or normalize(lang or ui_lang()) == "de":
        return text
    return "\n".join(to_english(line) or "" for line in text.split("\n"))
