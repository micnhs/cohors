"""Deadline handling (concept 4 agent 6 + rule packs). Deadlines run from the awareness date (calendar days).

Deadline guard (MDR Art. 87(6)/(7), docs/api-contract-eval2-mdr87.md section 1). ``set_reporting_deadline`` compares the
target deadline per jurisdiction with the open reporting deadlines (due date first, then type strictness) and applies it
according to ``mode``:

* ``REPLACE``       – full replacement: RA decision without relaxation or with a confirmed relaxation (four-eyes).
* ``PROTECT``       – automatic paths (AI run/re-run, fail-safe, system): shortenings and new jurisdictions apply at once,
                      a relaxation or removal is never applied but audited as ``DEADLINE_RELAXATION_BLOCKED``.
* ``PROPOSE``       – medical review: like ``PROTECT``; a relaxation is stored as ``pending_relaxation`` for the RA review.
* ``KEEP_STRICTER`` – RA rejected the relaxation: the stricter deadlines stay open, shortenings still apply.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, rules
from ..models import Case, Deadline, ReviewDecision, utcnow

REPORTING_TYPES = ("SPHT", "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION", "OTHER_SERIOUS_INCIDENT", "TREND", "FSCA")
# strictest first – decides between deadlines with the same due date
DEADLINE_TYPE_STRICTNESS = ("FSCA", "SPHT", "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION", "OTHER_SERIOUS_INCIDENT", "TREND")
PROVISIONAL_PREFIX = "PROVISORISCH – "
# one EU vigilance regime: a deadline is carried over between "EU" and IE/NI on a jurisdiction refinement, never to GB
EU_FAMILY = ("EU", "IE", "NI")
MODES = ("REPLACE", "PROTECT", "PROPOSE", "KEEP_STRICTER")
RELAXING = ("RELAXED", "REMOVED")


def _utc(v: datetime | None) -> datetime | None:
    if v is None:
        return None
    return v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v.astimezone(timezone.utc)


def _iso(v: datetime | None) -> str | None:
    v = _utc(v)
    return v.isoformat() if v else None


def _actor_type(actor: str) -> str:
    return "SYSTEM" if actor == "system" else "USER"


def type_rank(deadline_type: str | None) -> int:
    """0 = strictest deadline type; None/unknown = least strict."""
    if deadline_type in DEADLINE_TYPE_STRICTNESS:
        return DEADLINE_TYPE_STRICTNESS.index(deadline_type)
    return len(DEADLINE_TYPE_STRICTNESS)


def type_days(jurisdiction: str, deadline_type: str | None) -> int | None:
    if not deadline_type:
        return None
    return (rules.load_pack(jurisdiction)["deadlines"].get(deadline_type) or {}).get("days")


def compare(due_a: datetime, type_a: str | None, due_b: datetime, type_b: str | None) -> int:
    """< 0: a is stricter than b, 0: equivalent, > 0: a is less strict. Due dates less than 1 s apart count as equal."""
    diff = (_utc(due_a) - _utc(due_b)).total_seconds()
    if abs(diff) >= 1:
        return -1 if diff < 0 else 1
    return type_rank(type_a) - type_rank(type_b)


def is_provisional(dl: Deadline) -> bool:
    return bool(dl.legal_basis and dl.legal_basis.startswith("PROVISORISCH"))


def _strip_provisional(dls: list[Deadline]) -> None:
    for d in dls:
        if is_provisional(d):
            d.legal_basis = d.legal_basis.replace(PROVISIONAL_PREFIX, "", 1)


def deadline_ref(deadline_type: str, jurisdiction: str, days: int | None, due: datetime | None) -> dict:
    """``DeadlineRef`` of the API contract."""
    return {"deadlineType": deadline_type, "jurisdiction": jurisdiction, "days": days, "dueDate": _iso(due)}


def _ref(d: Deadline) -> dict:
    return deadline_ref(d.deadline_type, d.jurisdiction, d.days, d.due_at)


def _representative(dls: list[Deadline]) -> Deadline:
    return min(dls, key=lambda d: (_utc(d.due_at), type_rank(d.deadline_type)))


def open_deadlines(db: Session, case_id) -> list[Deadline]:
    return list(db.scalars(select(Deadline).where(Deadline.case_id == case_id, Deadline.status == "OPEN")))


def open_reporting(db: Session, case: Case) -> dict[str, list[Deadline]]:
    """Open reporting deadlines of a case per jurisdiction."""
    out: dict[str, list[Deadline]] = {}
    for d in open_deadlines(db, case.case_id):
        if d.deadline_type in REPORTING_TYPES:
            out.setdefault(d.jurisdiction or case.jurisdiction or "EU", []).append(d)
    return out


def current_refs(db: Session, case: Case) -> list[dict]:
    """The governing (earliest) open reporting deadline per jurisdiction."""
    by_j = open_reporting(db, case)
    return [_ref(_representative(by_j[j])) for j in sorted(by_j)]


def medical_decider(db: Session, case: Case) -> str | None:
    """User of the latest accepting medical review decision (four-eyes reference for the RA review)."""
    return db.scalar(select(ReviewDecision.user_id).where(
        ReviewDecision.case_id == case.case_id, ReviewDecision.review_type == "MEDICAL_REVIEW",
        ReviewDecision.action.in_(("ACCEPT", "ACCEPT_WITH_CHANGES"))).order_by(ReviewDecision.created_at.desc()).limit(1))


def create_deadline(db: Session, case: Case | None, deadline_type: str, jurisdiction: str, start: datetime, *,
                    report_id=None, provisional: bool = False, actor: str = "system") -> Deadline:
    due, spec = rules.deadline_for(jurisdiction, deadline_type, start)
    dl = Deadline(case_id=case.case_id if case else None, report_id=report_id, deadline_type=deadline_type,
                  jurisdiction=jurisdiction, days=spec.get("days"), start_date=start, due_at=due,
                  legal_basis=((PROVISIONAL_PREFIX if provisional else "") + spec.get("legal_basis", ""))[:200])
    db.add(dl)
    db.flush()
    audit.record(db, "DEADLINE_CREATED", "deadline", dl.deadline_id, case_id=dl.case_id, actor=actor,
                 actor_type=_actor_type(actor),
                 payload={"deadline_type": deadline_type, "jurisdiction": jurisdiction, "start": start.isoformat(),
                          "due_at": due.isoformat(), "provisional": provisional, "legal_basis": spec.get("legal_basis")},
                 agent={"ruleset_version": rules.ruleset_version([jurisdiction])})
    return dl


def _cancel(db: Session, case: Case, dls: list[Deadline], reason: str, actor: str) -> int:
    n = 0
    for dl in dls:
        if dl.status != "OPEN":
            continue
        dl.status = "CANCELLED"
        n += 1
        audit.record(db, "DEADLINE_CANCELLED", "deadline", dl.deadline_id, case_id=case.case_id, actor=actor,
                     actor_type=_actor_type(actor), payload={"reason": reason, "deadline_type": dl.deadline_type})
    return n


def cancel_open(db: Session, case: Case, reason: str, actor: str = "system", only_types: tuple[str, ...] | None = None) -> int:
    return _cancel(db, case, [d for d in open_deadlines(db, case.case_id) if not only_types or d.deadline_type in only_types],
                   reason, actor)


def _relabel(db: Session, case: Case, dls: list[Deadline], jurisdiction: str, actor: str) -> None:
    """Jurisdiction refinement (EU <-> IE/NI): the open deadline keeps due date and type and gets the new jurisdiction
    (submissions mark deadlines met per jurisdiction)."""
    for d in dls:
        if d.jurisdiction == jurisdiction:
            continue
        old, d.jurisdiction = d.jurisdiction, jurisdiction
        audit.record(db, "DEADLINE_JURISDICTION_CHANGED", "deadline", d.deadline_id, case_id=case.case_id, actor=actor,
                     actor_type=_actor_type(actor),
                     payload={"from": old, "to": jurisdiction, "deadline_type": d.deadline_type, "due_at": _iso(d.due_at)})


# ------------------------------------------------------------------------------------------ protective deadline (R1)
INSUFFICIENT_DEFAULT = "OTHER_SERIOUS_INCIDENT"  # 15-day default while the information is insufficient


def message(code: str, **params) -> dict:
    """``Message`` of the API contract: the UI renders the text from ``messageCode``/``messageParams``."""
    return {"messageCode": code, "messageParams": params}


def spec_days(jurisdiction: str, deadline_type: str | None) -> float | None:
    """Length of a deadline type in days (hour-based specs as fractions); None if the pack does not define it."""
    spec = rules.load_pack(jurisdiction)["deadlines"].get(deadline_type) if deadline_type else None
    if not spec:
        return None
    return spec["hours"] / 24 if "hours" in spec else spec.get("days")


def _spht_proposer(proposal: dict, med: dict) -> str | None:
    if rules.split_spht_indicators(med.get("spht_indicators"), med.get("spht_review_notes"))[0]:
        return "MEDICAL_AGENT"
    cands = (proposal.get("resolution") or {}).get("candidates") or {}
    src = next((s for s, cat in cands.items() if cat == "SPHT"), None)
    return {"rules": "RULES", "medical_agent": "MEDICAL_AGENT", "risk_agent": "RISK_AGENT"}.get(src, src.upper()) if src else None


def protection_target(jurisdiction: str, proposal: dict | None, med: dict | None, dissent: dict | None = None, *,
                      base_key: str | None = None, base_reason: str | None = None) -> dict:
    """Protective deadline of a first assessment (API contract section 1.1 no. 3): the shortest of the proposal deadline
    (or ``base_key``, e.g. the fail-safe), the 15-day default for INSUFFICIENT_INFORMATION, SPHT / death or unanticipated
    serious deterioration / therapy-loss hints of the medical assessment and a stricter verifier deadline.

    The hints only tighten an existing base deadline (cases without an individual device-related reportable incident get
    no deadline from a keyword); the verifier deadline always counts (independent second opinion). The category is never
    changed. Returns ``{proposal_type, type, days, applied, reasons}``; ``applied`` = stricter than the proposal alone.

    With an SPHT check (M4, ``services.spht``) an open agent-only SPHT proposal (``REVIEW_REQUIRED``) is a deadline base
    of its own until the medical reviewer decides; the SPHT hint of the medical assessment is part of that check."""
    proposal, med = proposal or {}, med or {}
    proposal_type = None if base_key else proposal.get("deadline_key")
    chk = proposal.get("spht_check")
    cands: list[tuple[str, dict | None]] = []
    base = base_key or proposal_type
    if base:
        cands.append((base, message(base_reason) if base_reason else None))
    elif proposal.get("category") == "INSUFFICIENT_INFORMATION" and med.get("individual_incident", True) is not False:
        base = INSUFFICIENT_DEFAULT
        cands.append((base, message("DEADLINE_PROTECTION_INSUFFICIENT_INFORMATION")))
    if base:
        if chk is None and proposal.get("category") != "SPHT" and (by := _spht_proposer(proposal, med)):
            cands.append(("SPHT", message("DEADLINE_PROTECTION_SPHT_PROPOSED", proposedBy=by)))
        if "DEATH" in (med.get("outcomes") or []) or med.get("severity") == "DEATH" or (
                med.get("unanticipated") and med.get("is_serious")):
            cands.append(("DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION",
                          message("DEADLINE_PROTECTION_DEATH_OR_UNANTICIPATED")))
        if med.get("loss_of_therapy_active_implant"):
            cat = (rules.load_pack(jurisdiction)["seriousness"].get("therapy_loss") or {}).get("category")
            key = (rules.load_pack(jurisdiction)["categories"].get(cat) or {}).get("deadline") if cat else None
            cands.append((key or "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION",
                          message("DEADLINE_PROTECTION_THERAPY_LOSS")))
    if isinstance(chk, dict) and chk.get("status") == "REVIEW_REQUIRED":
        by = ",".join(p for p in chk.get("proposed_by") or [] if p != "RULES")
        cands.append(("SPHT", message("DEADLINE_PROTECTION_SPHT_PROPOSED", proposedBy=by)))
    v_key = ((dissent or {}).get("verifier") or {}).get("deadline")
    if v_key:
        cands.append((v_key, message("DEADLINE_PROTECTION_VERIFIER_STRICTER", days=type_days(jurisdiction, v_key))))
    cands = [(k, m) for k, m in cands if spec_days(jurisdiction, k) is not None]
    if not cands:
        return {"proposal_type": proposal_type, "type": None, "days": None, "applied": False, "reasons": []}

    def rank(k: str) -> tuple[float, int]:
        return spec_days(jurisdiction, k), type_rank(k)

    winner = min((k for k, _ in cands), key=rank)
    applied = proposal_type is None or rank(winner) < rank(proposal_type)
    reasons = [m for k, m in cands if m and applied and rank(k) == rank(winner)]
    return {"proposal_type": proposal_type, "type": winner, "days": type_days(jurisdiction, winner), "applied": applied,
            "reasons": list({m["messageCode"]: m for m in reasons}.values())}


def _pair(existing: list[str], targets: list[str], pairs: dict[str, str] | None) -> dict[str, str | None]:
    """Target jurisdiction -> open jurisdiction it continues (None = new): exact match, explicit ``pairs``, then EU <-> IE/NI."""
    mapping: dict[str, str | None] = {}
    used: set[str] = set()
    for t in targets:
        if t in existing:
            mapping[t] = t
            used.add(t)
    for t, old in (pairs or {}).items():
        if t in targets and t not in mapping and old in existing and old not in used:
            mapping[t] = old
            used.add(old)
    for t in targets:
        if t in mapping:
            continue
        old = next((j for j in existing if j not in used and t in EU_FAMILY and j in EU_FAMILY
                    and (j == "EU") != (t == "EU")), None)
        mapping[t] = old
        if old:
            used.add(old)
    return mapping


def _plan(db: Session, case: Case, deadline_key: str | None, jurisdictions: list[str],
          pairs: dict[str, str] | None) -> tuple[dict, list[tuple[dict, list[Deadline]]]]:
    start = case.awareness_date or utcnow()
    existing = open_reporting(db, case)
    targets = list(dict.fromkeys(str(j).upper() for j in jurisdictions or [] if j)) if deadline_key else []
    mapping = _pair(sorted(existing), targets, pairs)
    items: list[dict] = []
    ops: list[tuple[dict, list[Deadline]]] = []
    after: list[dict] = []
    before_dues: list[tuple[datetime, str]] = []
    after_dues: list[datetime] = []
    for t in targets:
        old_j = mapping.get(t)
        olds = existing.get(old_j, []) if old_j else []
        rep = _representative(olds) if olds else None
        due, spec = rules.deadline_for(t, deadline_key, start)
        after.append(deadline_ref(deadline_key, t, spec.get("days"), due))
        after_dues.append(_utc(due))
        if rep is None:
            effect = "NEW"
        else:
            before_dues.append((_utc(rep.due_at), rep.deadline_type))
            c = compare(due, deadline_key, rep.due_at, rep.deadline_type)
            effect = "SHORTENED" if c < 0 else "RELAXED" if c > 0 else "UNCHANGED"
        item = {"jurisdiction": t, "previousJurisdiction": old_j if old_j and old_j != t else None,
                "deadlineType": rep.deadline_type if rep else None, "targetDeadlineType": deadline_key,
                "before": _iso(rep.due_at) if rep else None, "after": _iso(due), "effect": effect}
        items.append(item)
        ops.append((item, olds))
    for j in sorted(set(existing) - {m for m in mapping.values() if m}):
        rep = _representative(existing[j])
        before_dues.append((_utc(rep.due_at), rep.deadline_type))
        item = {"jurisdiction": j, "previousJurisdiction": None, "deadlineType": rep.deadline_type,
                "targetDeadlineType": None, "before": _iso(rep.due_at), "after": None, "effect": "REMOVED"}
        items.append(item)
        ops.append((item, existing[j]))
    relaxed = any(i["effect"] in RELAXING for i in items)
    impact = None
    if any(i["effect"] != "UNCHANGED" for i in items):
        b = min(before_dues, key=lambda x: (x[0], type_rank(x[1]))) if before_dues else None
        a = min(after_dues) if after_dues else None
        impact = {"before": _iso(b[0]) if b else None, "after": _iso(a), "shortened": bool(a and b and a < b[0]),
                  "deadlineType": b[1] if b else deadline_key, "relaxed": relaxed, "items": items}
    plan = {"deadlineKey": deadline_key, "items": items, "relaxed": relaxed, "impact": impact,
            "before": [_ref(_representative(existing[j])) for j in sorted(existing)], "after": after}
    return plan, ops


def plan_reporting_deadline(db: Session, case: Case, deadline_key: str | None, jurisdictions: list[str], *,
                            pairs: dict[str, str] | None = None) -> dict:
    """Effect of setting ``deadline_key`` for ``jurisdictions`` on the open reporting deadlines, per jurisdiction:
    ``NEW``, ``SHORTENED``, ``UNCHANGED``, ``RELAXED`` (later due, or same due with a less strict type) or ``REMOVED``.
    ``impact`` is the ``deadlineImpact`` of the API contract (None if nothing changes)."""
    return _plan(db, case, deadline_key, jurisdictions, pairs)[0]


def set_reporting_deadline(db: Session, case: Case, deadline_key: str | None, jurisdictions: list[str], *,
                           provisional: bool = False, actor: str = "system", mode: str = "REPLACE",
                           source: str | None = None, pairs: dict[str, str] | None = None,
                           justification: str | None = None, actor_name: str | None = None) -> dict:
    """Set the reporting deadline of a case according to ``mode`` (module docstring). Returns the plan plus ``blocked``
    (relaxing items that were not applied) and ``keptJurisdictions`` (KEEP_STRICTER: removed jurisdictions kept open)."""
    if mode not in MODES:
        raise ValueError(f"unknown deadline mode {mode}")
    plan, ops = _plan(db, case, deadline_key, jurisdictions, pairs)
    start = case.awareness_date or utcnow()
    reason = f"reclassified to {deadline_key}"
    blocked: list[dict] = []
    kept: list[str] = []
    for item, olds in ops:
        effect, target, moved_from = item["effect"], item["jurisdiction"], item["previousJurisdiction"]
        if effect == "NEW":
            create_deadline(db, case, deadline_key, target, start, provisional=provisional, actor=actor)
        elif effect == "SHORTENED" or (effect in RELAXING and mode == "REPLACE"):
            _cancel(db, case, olds, reason, actor)
            if effect != "REMOVED":
                create_deadline(db, case, deadline_key, target, start, provisional=provisional, actor=actor)
        elif effect == "UNCHANGED":
            if moved_from:
                _relabel(db, case, olds, target, actor)
            if not provisional:
                _strip_provisional(olds)
        elif effect == "REMOVED" and mode == "KEEP_STRICTER":
            kept.append(target)
            if not provisional:
                _strip_provisional(olds)
        else:  # relaxation not applied: the stricter deadline stays open (PROTECT/PROPOSE block, KEEP_STRICTER keeps)
            if moved_from:  # jurisdiction refinement: the stricter deadline moves along with due date and type
                _relabel(db, case, olds, target, actor)
            if mode == "KEEP_STRICTER":
                if not provisional:
                    _strip_provisional(olds)
            else:
                blocked.append(item)
    payload = {"source": source, "deadline_key": deadline_key, "before": plan["before"], "after": plan["after"]}
    if blocked and mode == "PROTECT":
        audit.record(db, "DEADLINE_RELAXATION_BLOCKED", "case", case.case_id, case_id=case.case_id, actor=actor,
                     actor_type=_actor_type(actor), payload={**payload, "source": source or "SYSTEM", "items": blocked})
    elif mode == "PROPOSE":
        prop = dict(case.proposal or {})
        prop.pop("pending_relaxation", None)
        if blocked:
            db.flush()
            prop["pending_relaxation"] = {
                "status": "PENDING_RA_CONFIRMATION", "source": source or "MEDICAL_REVIEW", "proposed_by": actor,
                "proposed_by_name": actor_name, "proposed_at": utcnow().isoformat(), "justification": justification,
                "before": current_refs(db, case), "after": plan["after"], "items": blocked}
            audit.record(db, "DEADLINE_RELAXATION_PROPOSED", "case", case.case_id, case_id=case.case_id, actor=actor,
                         actor_type=_actor_type(actor), justification=justification,
                         payload={**payload, "source": source or "MEDICAL_REVIEW", "items": blocked})
        case.proposal = prop
    elif plan["relaxed"] and mode in ("REPLACE", "KEEP_STRICTER"):
        event = "DEADLINE_RELAXATION_CONFIRMED" if mode == "REPLACE" else "DEADLINE_RELAXATION_REJECTED"
        audit.record(db, event, "case", case.case_id, case_id=case.case_id, actor=actor, actor_type=_actor_type(actor),
                     justification=justification,
                     payload={**payload, "items": [i for i in plan["items"] if i["effect"] in RELAXING],
                              "confirmed_by" if mode == "REPLACE" else "rejected_by": actor,
                              "confirmed_by_name" if mode == "REPLACE" else "rejected_by_name": actor_name,
                              "at": utcnow().isoformat(), **({"kept_jurisdictions": kept} if kept else {})})
    return {**plan, "blocked": blocked, "keptJurisdictions": kept}


def mark_met(db: Session, case: Case, jurisdiction: str | None, when: datetime | None = None, report_id=None) -> list[Deadline]:
    when = when or utcnow()
    met = []
    for dl in open_deadlines(db, case.case_id):
        if dl.deadline_type in ("FOLLOW_UP", "PSUR_CYCLE", "MASTERDATA_UPDATE", "FSN_COMMENT"):
            continue
        if jurisdiction and dl.jurisdiction and dl.jurisdiction != jurisdiction:
            continue
        dl.status = "MET" if when <= dl.due_at else "MISSED"
        dl.met_at = when
        dl.report_id = dl.report_id or report_id
        met.append(dl)
        audit.record(db, "DEADLINE_" + dl.status, "deadline", dl.deadline_id, case_id=case.case_id,
                     payload={"deadline_type": dl.deadline_type, "due_at": dl.due_at.isoformat(), "met_at": when.isoformat()})
    return met


def mark_follow_up_met(db: Session, case: Case, jurisdiction: str | None, when: datetime | None, chain_report_ids) -> list[Deadline]:
    """ACK of a follow-up/final MIR: the open FOLLOW_UP deadline of its report chain is met (or missed)."""
    when = _utc(when or utcnow())
    ids = set(chain_report_ids or ())
    met = []
    for dl in open_deadlines(db, case.case_id):
        if dl.deadline_type != "FOLLOW_UP":
            continue
        if dl.report_id is not None:
            if dl.report_id not in ids:
                continue
        elif jurisdiction and dl.jurisdiction and dl.jurisdiction != jurisdiction:
            continue
        dl.status = "MET" if when <= _utc(dl.due_at) else "MISSED"
        dl.met_at = when
        met.append(dl)
        audit.record(db, "DEADLINE_" + dl.status, "deadline", dl.deadline_id, case_id=case.case_id,
                     payload={"deadline_type": dl.deadline_type, "due_at": _iso(dl.due_at), "met_at": when.isoformat(),
                              "report_id": str(dl.report_id) if dl.report_id else None})
    return met


def consumed_fraction(dl: Deadline, now: datetime | None = None) -> float:
    now = now or utcnow()
    total = (dl.due_at - dl.start_date).total_seconds()
    if total <= 0:
        return 1.0 if now >= dl.due_at else 0.99
    return max(0.0, (now - dl.start_date).total_seconds() / total)


def deadline_view(dl: Deadline, now: datetime | None = None) -> dict:
    now = now or utcnow()
    frac = consumed_fraction(dl, now) if dl.status == "OPEN" else None
    return {
        "deadline_id": str(dl.deadline_id), "case_id": str(dl.case_id) if dl.case_id else None,
        "report_id": str(dl.report_id) if dl.report_id else None, "deadline_type": dl.deadline_type,
        "jurisdiction": dl.jurisdiction, "days": dl.days, "legal_basis": dl.legal_basis, "provisional": is_provisional(dl),
        "start_date": dl.start_date.isoformat(), "due_at": dl.due_at.isoformat(), "status": dl.status,
        "escalation_level": dl.escalation_level, "met_at": dl.met_at.isoformat() if dl.met_at else None,
        "consumed_pct": round(frac * 100, 1) if frac is not None else None,
        "remaining_hours": round((dl.due_at - now).total_seconds() / 3600, 1) if dl.status == "OPEN" else None,
    }
