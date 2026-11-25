"""„Bereits gemeldet?“ – ``CaseDetail.alreadyReported`` (API contract Eval2 §5/§18, M2).

Informational only: the check never changes a category, deadline or status and never submits anything. Matching is
against the manufacturer's own submitted MIRs (report status SUBMITTED/ACKNOWLEDGED, EUDAMED reference of the chain);
EUDAMED vigilance data is not public and is not queried.

* ``CONFIRMED_DUPLICATE``: an ACTIVE, human-confirmed ``DUPLICATE_OF`` link of this case to a case with a submitted MIR.
  ``followUpCheckRequired``: no MIR of that case was submitted after the link was confirmed and this case is still open,
  so RA checks whether the new information requires a follow-up report on the reported case.
* ``POSSIBLE_MATCH``: a ``SIMILAR_CASE`` correlation link at or above the similarity threshold (§6) to a case with a
  submitted MIR. The reviewer confirms it with ``DUPLICATE_OF`` or rejects it with a ``RELATED`` link between the cases.
* ``publicationClaim`` (literature only): a sentence stating that this event was reported to the manufacturer, an
  authority or EUDAMED. A claim is never a confirmation; without a match the status is ``UNKNOWN``.
* ``UNKNOWN`` also when the device is not identified and for a confirmed duplicate of a case without a submitted MIR
  (yet); the basis then names the link (``ALREADY_REPORTED_DUPLICATE_LINK`` without EUDAMED reference), not
  ``ALREADY_REPORTED_NO_MATCH``.
* ``None`` for trend cases, cases without an individual incident and non-literature cases without a duplicate link.
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..models import Case, CaseLink, CaseSignal, RegulatoryReport, Submission
from .casefields import primary_signal
from .correlation_links import similar_kind, strong_links
from .deadlines import message
from .evaldata import production_links
from .submissions import MIR_TYPES, chain_root_id, initial_eudamed_reference
from .workflow import CLOSED_STATES

SENT = ("SUBMITTED", "ACKNOWLEDGED")
MAX_CANDIDATES = 3
CLAIM_MAX_CHARS = 300

_RECIPIENT = (r"(?:manufacturer|(?:(?:national|relevant|responsible|local)\s+)?(?:(?:competent|regulatory)\s+)?"
              r"authorit(?:y|ies)|regulators?|FDA|MHRA|HPRA|BfArM|ANSM|AIFA|Swissmedic|EUDAMED|MAUDE|notified\s+body|"
              r"vigilance\s+(?:system|database|authority))")
_CLAIM_EN = [
    # "was reported (by the surgeon) to the manufacturer", "reported to the FDA MAUDE database"
    re.compile(r"\breported\b(?:\s+(?!to\b|in\b|into\b)[\w'’-]+){0,6}?\s+(?:to|in|into|with)\s+(?:both\s+)?(?:the\s+)?"
               r"(?:FDA\s+)?" + _RECIPIENT, re.I),
    re.compile(r"\b(?:notified|informed|alerted)\s+(?:both\s+)?(?:the\s+)?" + _RECIPIENT, re.I),
    re.compile(_RECIPIENT + r"(?:\s+[\w'’-]+){0,6}?\s+(?:was|were|has\s+been|have\s+been|had\s+been)\s+(?:\w+\s+)?"
               r"(?:notified|informed|alerted)\b", re.I),
]
_RECIPIENTS_DE = r"hersteller\w*|behörde\w*|bfarm|bundesinstitut\w*|hpra|mhra|eudamed|meldestelle\w*|zuständige\w*|vigilanz\w*"
_RECIPIENT_DE = f"(?:{_RECIPIENTS_DE})"
_CLAIM_DE = [
    # "wurde dem Hersteller und dem BfArM gemeldet", "bereits gemeldet"
    (re.compile(r"(?:\b(?:wurde|wurden|ist|sind|war|waren|hat|haben|hatte|hatten)\b|\bbereits\b|\bschon\b)"
                r"[^.!?;\n]{0,100}?\bgemeldet\b", re.I),
     re.compile(rf"\b(?:bereits|schon|{_RECIPIENTS_DE})\b", re.I)),
    # "der Hersteller wurde informiert"
    (re.compile(r"\b" + _RECIPIENT_DE + r"[^.!?;\n]{0,60}?\b(?:wurde|wurden|ist|sind|war|waren)\b[^.!?;\n]{0,30}?"
                r"\b(?:informiert|benachrichtigt|unterrichtet)\b", re.I), None),
]
_NEGATION = re.compile(r"\b(?:not|never|no|neither|nor|nicht|nie|niemals|kein\w*|weder)\b|n['’]t\b", re.I)
# obligations, appeals and hedges are no statement that this event was reported
_HEDGE = re.compile(
    r"\b(?:should|must|shall|needs?\s+to|ought\s+to|ha(?:ve|s)\s+to|required\s+to|encouraged\s+to|recommend\w*|please|"
    r"could|would|(?-i:may)|might|whether|if|unclear|unknown|uncertain|"
    r"sollte\w*|soll|sollen|muss|müssen|empfehl\w*|bitte|könnte\w*|ob|unklar|unbekannt)\b", re.I)
# statements about other events ("similar cases have been reported to the FDA")
_OTHER_EVENTS = re.compile(
    r"\b(?:similar|such|other|several|numerous|many|multiple|comparable|further|additional)\s+(?:[\w-]+\s+)?"
    r"(?:cases?|events?|incidents?|complications?|failures?|reports?)\b|"
    r"\b(?:ähnliche\w*|solche\w*|weitere\w*|andere\w*|mehrere\w*|zahlreiche\w*|vergleichbare\w*)\s+(?:[\w-]+\s+)?"
    r"(?:fälle|fall|ereignisse|vorkommnisse|komplikationen|berichte|meldungen)\b", re.I)
_SENTENCES = re.compile(r"(?<=[.!?;])\s+|\n+")


def _utc(v: datetime | None) -> datetime:
    if v is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    return v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v.astimezone(timezone.utc)


def _clip(sentence: str, start: int, end: int) -> str:
    s = sentence.strip()
    if len(s) <= CLAIM_MAX_CHARS:
        return s
    lo = max(0, min(start - 40, len(s) - CLAIM_MAX_CHARS))
    return ("…" if lo else "") + s[lo:lo + CLAIM_MAX_CHARS].strip() + "…"


def publication_claim(text: str | None) -> str | None:
    """First sentence of a publication stating that this event was reported (manufacturer, authority, EUDAMED).

    Deterministic and conservative: negated, hedged or modal statements ("should be reported", "unclear whether …")
    and statements about other events ("similar cases were reported to the FDA") are not a claim."""
    for sentence in _SENTENCES.split(text or ""):
        hits = [m for p in _CLAIM_EN for m in p.finditer(sentence)]
        for pattern, required in _CLAIM_DE:
            hits += [m for m in pattern.finditer(sentence) if required is None or required.search(m.group(0))]
        for m in sorted(hits, key=lambda x: x.start()):
            before = sentence[:m.start()]
            scope = before + m.group(0)
            if _NEGATION.search(before[-25:] + m.group(0)) or _HEDGE.search(scope) or _OTHER_EVENTS.search(scope):
                continue
            return _clip(sentence, m.start(), m.end())
    return None


def _sent_mirs(db: Session, case_id) -> list[tuple[RegulatoryReport, datetime]]:
    """Submitted MIRs (SUBMITTED/ACKNOWLEDGED) of a case with their latest submission time, oldest first."""
    out = []
    for rep in db.scalars(select(RegulatoryReport).where(RegulatoryReport.case_id == case_id,
                                                        RegulatoryReport.report_type.in_(MIR_TYPES),
                                                        RegulatoryReport.status.in_(SENT))):
        sub = db.scalars(select(Submission).where(Submission.report_id == rep.report_id, Submission.status != "FAILED")
                         .order_by(Submission.submitted_at.desc())).first()
        out.append((rep, _utc(sub.submitted_at if sub else (rep.approved_at or rep.created_at))))
    return sorted(out, key=lambda x: (x[1], x[0].chain_sequence or 0))


def _reference(db: Session, rep: RegulatoryReport) -> str | None:
    return initial_eudamed_reference(db, chain_root_id(rep)) or initial_eudamed_reference(db, rep.report_id)


def _case(db: Session, case_id) -> Case | None:
    try:
        return db.get(Case, case_id if isinstance(case_id, uuid.UUID) else uuid.UUID(str(case_id)))
    except ValueError:
        return None


def _duplicate_targets(db: Session, case: Case) -> list[tuple[CaseLink, Case]]:
    """Cases this case is a confirmed duplicate of (ACTIVE ``DUPLICATE_OF`` links, oldest first)."""
    out = []
    for ln in db.scalars(select(CaseLink).where(CaseLink.case_id == case.case_id, CaseLink.link_type == "DUPLICATE_OF",
                                                CaseLink.target_type == "CASE", CaseLink.status == "ACTIVE")
                         .order_by(CaseLink.created_at)):
        other = _case(db, ln.target_id)
        if other is not None and all(o.case_id != other.case_id for _l, o in out):
            out.append((ln, other))
    return out


def _rejected_cases(db: Session, case: Case) -> set:
    """Cases a reviewer marked as related but not identical (ACTIVE ``RELATED`` link in either direction, target case or
    a signal of that case)."""
    out, signals = set(), []
    for ln in db.scalars(select(CaseLink).where(CaseLink.link_type == "RELATED", CaseLink.status == "ACTIVE",
                                                or_(CaseLink.case_id == case.case_id,
                                                    (CaseLink.target_type == "CASE") & (CaseLink.target_id == str(case.case_id))))):
        if ln.case_id != case.case_id:
            out.add(ln.case_id)
        elif ln.target_type == "CASE":
            other = _case(db, ln.target_id)
            if other is not None:
                out.add(other.case_id)
        elif ln.target_type == "SIGNAL":
            try:
                signals.append(uuid.UUID(ln.target_id))
            except ValueError:
                pass
    if signals:
        out |= set(db.scalars(select(CaseSignal.case_id).where(CaseSignal.signal_id.in_(signals))))
    return out


def _candidates(db: Session, case: Case, corr_out: dict | None, excluded: set) -> list[tuple[Case, list]]:
    """Reported cases behind strong ``SIMILAR_CASE`` correlation links (highest similarity first). Unscored links stay
    visible in ``correlations`` (§6) but are no possible match."""
    items, _hidden = production_links(db, (corr_out or {}).get("similar_signals"), case)
    kept, _weak = strong_links(items)
    out, seen = [], set(excluded) | {case.case_id}
    for it in sorted(kept, key=lambda i: -(i.get("similarity") or 0)):
        if similar_kind(it) != "SIMILAR_CASE" or not it.get("signal_id") or it.get("similarity") is None:
            continue
        try:
            sid = uuid.UUID(str(it["signal_id"]))
        except ValueError:
            continue
        for case_id in db.scalars(select(CaseSignal.case_id).where(CaseSignal.signal_id == sid)):
            if case_id in seen:
                continue
            seen.add(case_id)
            other, sent = db.get(Case, case_id), _sent_mirs(db, case_id)
            if other is not None and sent:
                out.append((other, sent))
    return out[:MAX_CANDIDATES]


def _individual(case: Case, med: dict | None) -> bool:
    if case.case_type == "TREND":
        return False
    cat = case.final_category or case.ai_category
    if cat == "NO_INDIVIDUAL_INCIDENT":
        return False
    # the medical agent saw no individual incident and no human changed the category
    return not ((med or {}).get("individual_incident") is False and cat == case.ai_category)


def view(db: Session, case: Case, med: dict | None, corr_out: dict | None) -> dict | None:
    sig = primary_signal(db, case)
    literature = sig is not None and sig.source == "LITERATURE"
    duplicates = _duplicate_targets(db, case)
    if case.case_type == "TREND" or (not duplicates and not (literature and _individual(case, med))):
        return None
    claim = publication_claim(sig.narrative) if literature else None
    res = {"status": "NO_MATCH", "matchedCaseId": None, "matchedCaseNumber": None, "matchedReportId": None,
           "eudamedReference": None, "basis": [], "publicationClaim": claim, "followUpCheckRequired": False}

    def matched(other: Case, sent: list) -> None:
        rep = sent[-1][0] if sent else None
        res.update(matchedCaseId=str(other.case_id), matchedCaseNumber=other.case_number,
                   matchedReportId=str(rep.report_id) if rep else None, eudamedReference=_reference(db, rep) if rep else None)

    for link, other in duplicates:
        sent = _sent_mirs(db, other.case_id)
        if not sent:
            continue
        matched(other, sent)
        res["status"] = "CONFIRMED_DUPLICATE"
        res["basis"].append(message("ALREADY_REPORTED_DUPLICATE_LINK", caseNumber=other.case_number,
                                    eudamedReference=res["eudamedReference"]))
        if case.status not in CLOSED_STATES and sent[-1][1] < _utc(link.created_at):
            res["followUpCheckRequired"] = True
            res["basis"].append(message("ALREADY_REPORTED_FOLLOW_UP_CHECK", caseNumber=other.case_number))
        return res

    excluded = _rejected_cases(db, case) | {o.case_id for _ln, o in duplicates}
    candidates = _candidates(db, case, corr_out, excluded)
    if candidates:
        matched(*candidates[0])
        res["status"] = "POSSIBLE_MATCH"
        res["basis"] = [message("ALREADY_REPORTED_POSSIBLE_MATCH", caseNumber=o.case_number) for o, _s in candidates]
    else:
        if duplicates:  # confirmed duplicate of a case without a submitted MIR (yet): reporting is decided there
            matched(duplicates[0][1], [])
            res["basis"].append(message("ALREADY_REPORTED_DUPLICATE_LINK", caseNumber=res["matchedCaseNumber"],
                                        eudamedReference=None))
        else:
            res["basis"].append(message("ALREADY_REPORTED_NO_MATCH"))
        if duplicates or claim or case.device_id is None:
            res["status"] = "UNKNOWN"
    if claim:
        res["basis"].append(message("ALREADY_REPORTED_PUBLICATION_CLAIM_UNVERIFIED"))
    return res
