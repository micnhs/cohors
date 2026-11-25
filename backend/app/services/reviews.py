"""Human gates: medical review and RA review (concept 4.1 / 4.2). Every decision -> ledger incl. diff vs. AI proposal."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, rules
from ..auth import User
from ..models import Case, CaseImdrf, ReportabilityDecision, ReviewDecision, utcnow
from ..observability import ai_override_total, current_trace_id, signal_to_decision_seconds
from ..schemas import DAYS_TO_RULE, MedicalReviewIn, RaReviewIn, rule_category
from . import deadlines, workflow
from . import dissent as dissent_svc
from . import spht as spht_svc
from .workflow import WorkflowError

SERIOUS_CATEGORIES = {"SPHT", "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION", "OTHER_SERIOUS_INCIDENT"}
FIELD_AGENT = {"category": "risk_criticality", "deadline_days": "risk_criticality", "serious": "risk_criticality",
               "spht": "risk_criticality", "trend_relevant": "risk_criticality", "harm_severity": "medical_assessment",
               "causality": "medical_assessment", "imdrf_codes": "medical_assessment", "summary": "medical_assessment",
               "rationale": "medical_assessment"}


def _category_spec(jurisdiction: str, category: str) -> dict:
    pack = rules.load_pack(jurisdiction)
    cat = pack["categories"].get(category)
    if cat is None:
        raise WorkflowError(f"unknown category {category}", 422)
    key = cat.get("deadline")
    spec = pack["deadlines"].get(key) if key else None
    return {"category": category, "reportable": bool(cat.get("reportable")), "deadline_key": key,
            "deadline_days": spec.get("days") if spec else None, "legal_basis": spec.get("legal_basis") if spec else None,
            "report_type": cat.get("report_type"), "spht": category == "SPHT", "is_serious": category in SERIOUS_CATEGORIES,
            "trend_relevant": bool(cat.get("trend_input")) or category == "TREND",
            "ruleset_version": pack["version"]}


def _ai_medical(db: Session, case: Case) -> dict:
    from .pipeline import effective_medical, latest_assessments

    return effective_medical(latest_assessments(db, case.case_id)) or {}


# fields that follow automatically from a category change inherit its correction reason
DERIVED_FROM_CATEGORY = ("deadline_days", "serious", "spht")


def _reasons_for(diff: list[dict], codes: dict | None, code: str | None, text: str | None) -> dict[str, str]:
    from ..learning import catalog

    fields = [d["field"] for d in diff if d.get("before") is not None]
    codes = dict(codes or {})
    if codes.get("category"):
        for f in DERIVED_FROM_CATEGORY:
            codes.setdefault(f, codes["category"])
    return catalog.resolve_reasons(fields, codes, code, text)


def _norm_codes(codes: list) -> list[str]:
    out = []
    for c in codes or []:
        code = c.get("code") if isinstance(c, dict) else str(c)
        if code and code not in out:
            out.append(code.strip().upper())
    return out


def _changed_category(ch, current: str | None, proposal: dict | None = None, med: dict | None = None) -> str | None:
    """Category implied by the reviewer's ``changes`` (category, SPHT, deadline days or seriousness); None = unchanged."""
    if ch is None:
        return None
    new_cat = rule_category(ch.category)
    if new_cat is None and ch.spht:
        new_cat = "SPHT"
    if new_cat is None and ch.deadline_days in DAYS_TO_RULE and DAYS_TO_RULE[ch.deadline_days] != current:
        new_cat = DAYS_TO_RULE[ch.deadline_days]
    if new_cat is None and ch.spht is False and current == "SPHT":
        # M4: withdrawing SPHT keeps the seriousness – strictest serious non-SPHT category
        new_cat = spht_svc.non_spht_category(proposal, med)
    if new_cat is None and ch.serious is False and current in SERIOUS_CATEGORIES:
        new_cat = "NON_SERIOUS_INCIDENT"
    if new_cat is None and ch.serious is True and current not in SERIOUS_CATEGORIES:
        new_cat = "OTHER_SERIOUS_INCIDENT"
    return new_cat


def _spht_decision(case: Case, body: MedicalReviewIn, ch) -> str | None:
    """Validate ``sphtDecision`` (API contract section 4): required while an agent-only SPHT proposal awaits the expert
    decision (``decisionRequired``), not allowed otherwise, never contradicting the reviewer's own changes."""
    decision = body.spht_decision
    required = spht_svc.review_required(case)
    if decision is None:
        if required:
            raise WorkflowError("SPHT decision required (sphtDecision CONFIRM or REJECT)", 422, code="SPHT_DECISION_REQUIRED",
                                detail_de="SPHT wurde nur von KI-Agenten bzw. einem Ratensignal vorgeschlagen: Bitte SPHT "
                                          "bestätigen oder ablehnen (mit Begründung).")
        return None
    if not required:
        raise WorkflowError("sphtDecision is only allowed while an agent-only SPHT proposal awaits the decision", 422,
                            code="VALIDATION_ERROR",
                            detail_de="Eine SPHT-Entscheidung ist nur bei einem offenen SPHT-Vorschlag ohne Regelkriterium "
                                      "zulässig. Eine regelbestätigte SPHT bitte über „Ändern + Annehmen“ abweichend bewerten.")
    if not (body.justification or "").strip():
        raise WorkflowError("justification required for the SPHT decision", 422, code="JUSTIFICATION_REQUIRED",
                            detail_de="Für die SPHT-Entscheidung ist eine Begründung erforderlich.")
    cat = rule_category(ch.category) if ch is not None else None
    days = DAYS_TO_RULE.get(ch.deadline_days) if ch is not None and ch.deadline_days is not None else None
    if decision == "REJECT" and ch is not None and (ch.spht or "SPHT" in (cat, days)):
        raise WorkflowError("sphtDecision REJECT contradicts the SPHT change", 422, code="VALIDATION_ERROR",
                            detail_de="SPHT abgelehnt, die Änderungen setzen aber SPHT (Kategorie, 2-Tage-Frist oder SPHT).")
    if decision == "CONFIRM" and ch is not None and (
            ch.spht is False or ch.serious is False or (cat is not None and cat != "SPHT")
            or (ch.deadline_days is not None and days != "SPHT")):
        raise WorkflowError("sphtDecision CONFIRM contradicts the category change", 422, code="VALIDATION_ERROR",
                            detail_de="SPHT bestätigt, die Änderungen setzen aber eine andere Kategorie bzw. Frist.")
    return decision


def medical_review(db: Session, case: Case, body: MedicalReviewIn, user: User) -> Case:
    role = "MedicalReviewer"
    if not user.has(role):
        raise WorkflowError("medical review requires role MedicalReviewer", 403)
    action = body.action
    if action == "REACTIVATE":
        if case.status not in ("DEFERRED", "INFO_REQUESTED"):
            raise WorkflowError(f"case is {case.status}; only DEFERRED/INFO_REQUESTED can be reactivated")
        _decision(db, case, "MEDICAL_REVIEW", action, None, [], False, body.justification, user, role)
        workflow.transition(db, case, "MEDICAL_REVIEW", actor=user.user_id, actor_type="USER", actor_role=role,
                            justification=body.justification, payload={"action": action})
        return case
    if case.status != "MEDICAL_REVIEW":
        raise WorkflowError(f"case is {case.status}, medical review only possible in MEDICAL_REVIEW")
    if action != "ACCEPT" and not (body.justification or "").strip():
        raise WorkflowError("justification required", 422)

    if action == "DEFER":
        _decision(db, case, "MEDICAL_REVIEW", action, None, [], False, body.justification, user, role)
        workflow.transition(db, case, "DEFERRED", actor=user.user_id, actor_type="USER", actor_role=role,
                            justification=body.justification, payload={"action": action,
                                                                       "note": "reactivated by new trend information"})
        return case
    if action == "REQUEST_INFO":
        from . import infogaps

        valid, labels = infogaps.known_keys(db, case)
        items = infogaps.check_keys(infogaps.normalize_keys(body.requested_items), valid)
        recipient = (body.recipient or "").strip() or None
        changes = {"requestedItems": items, "recipient": recipient,
                   "itemLabels": {k: v for k, v in labels.items() if k in items}}
        _decision(db, case, "MEDICAL_REVIEW", action, changes, [], False, body.justification, user, role)
        workflow.transition(db, case, "INFO_REQUESTED", actor=user.user_id, actor_type="USER", actor_role=role,
                            justification=body.justification,
                            payload={"action": action, "note": "reporting deadline keeps running (Art. 87 MDR)",
                                     "hint": deadlines.message("INFO_REQUEST_DEADLINE_RUNNING"),
                                     "requested_items": items, "recipient": recipient})
        return case

    # ---- ACCEPT / ACCEPT_WITH_CHANGES
    from .pipeline import effective_medical, latest_assessments

    ch = body.changes
    proposal = dict(case.proposal or {})
    asm = latest_assessments(db, case.case_id)
    med = effective_medical(asm) or {}
    jurisdiction = case.jurisdiction or "EU"
    current = case.final_category or case.ai_category
    diff: list[dict] = []
    overrides: dict = dict(proposal.get("human_overrides") or {})

    # M1: a decision-relevant verifier dissent needs an explicit human resolution – validated before any change
    dis = dissent_svc.current(case, asm.get("medical_verifier"), med)
    resolution = body.dissent_resolution if dis else None
    own_changes = ch is not None and any(getattr(ch, f) is not None for f in ("category", "deadline_days", "serious", "spht"))
    # M4: an agent-only SPHT proposal needs the expert decision; CONFIRM sets the category SPHT (like changes.spht)
    decision = _spht_decision(case, body, ch)
    changed = _changed_category(ch, current, proposal, med)
    if decision == "CONFIRM":
        # CONFIRM is an own SPHT change (counts as ACCEPT_WITH_CHANGES, also for dissentResolution OWN_ASSESSMENT)
        changed, own_changes = "SPHT", True
    new_cat = dissent_svc.target_category(dis, resolution, action="ACCEPT_WITH_CHANGES" if decision == "CONFIRM" else action,
                                          justification=body.justification, current=current, changed=changed,
                                          own_changes=own_changes, jurisdiction=jurisdiction,
                                          resolved=bool(proposal.get("dissent_resolution")))
    if decision == "REJECT" and new_cat == "SPHT":
        raise WorkflowError("sphtDecision REJECT contradicts the dissent resolution (verifier category SPHT)", 422,
                            code="DISSENT_RESOLUTION_CONFLICT",
                            detail_de="SPHT abgelehnt, die gewählte Dissens-Auflösung übernimmt aber SPHT.")
    if ch is not None:
        for fld, ai_val in (("harm_severity", med.get("severity")), ("causality", med.get("causality")),
                            ("summary", med.get("summary")), ("rationale", med.get("rationale")),
                            ("trend_relevant", proposal.get("trend_relevant"))):
            val = getattr(ch, fld)
            if val is not None and val != ai_val:
                overrides[fld] = val
                diff.append({"field": fld, "before": ai_val, "after": val})
        if ch.imdrf_codes is not None:
            codes = _norm_codes(ch.imdrf_codes)
            ai_codes = [c for v in (med.get("imdrf") or {}).values() for c in v]
            if sorted(codes) != sorted(ai_codes):
                diff.append({"field": "imdrf_codes", "before": ai_codes, "after": codes})
                overrides["imdrf_codes"] = codes
                for r in db.scalars(select(CaseImdrf).where(CaseImdrf.case_id == case.case_id, CaseImdrf.origin == "HUMAN")):
                    db.delete(r)
                for c in codes:
                    db.add(CaseImdrf(case_id=case.case_id, imdrf_code=c, annex=c[:1], origin="HUMAN"))

    if case.manual_assessment_required and not (new_cat or current):
        raise WorkflowError("manual assessment required: please set a category (agent fail-safe)", 422)
    if new_cat and new_cat != current:
        spec = _category_spec(jurisdiction, new_cat)
        diff.append({"field": "category", "before": current, "after": new_cat})
        if spec["deadline_days"] != proposal.get("deadline_days"):
            diff.append({"field": "deadline_days", "before": proposal.get("deadline_days"), "after": spec["deadline_days"]})
        if spec["is_serious"] != bool(proposal.get("is_serious")):
            diff.append({"field": "serious", "before": proposal.get("is_serious"), "after": spec["is_serious"]})
        proposal.update({k: spec[k] for k in ("category", "reportable", "deadline_key", "deadline_days", "legal_basis",
                                              "report_type", "spht", "is_serious", "trend_relevant")})
        case.final_category = new_cat
        case.is_serious = spec["is_serious"]
    else:
        case.final_category = current
    if overrides.get("trend_relevant") is not None:
        proposal["trend_relevant"] = overrides["trend_relevant"]
    proposal["human_overrides"] = overrides
    proposal["manual_assessment_required"] = False if case.final_category else proposal.get("manual_assessment_required")
    if resolution:
        proposal["dissent_resolution"] = {"value": resolution, "by": user.user_id, "by_name": user.name,
                                          "at": utcnow().isoformat(), "justification": body.justification,
                                          "direction": dis.get("direction")}
    # deadline guard R1: shorter deadlines apply at once and confirm the provisional one; the medical review never
    # relaxes a running deadline – a later or no deadline waits as pending relaxation for the RA review (four-eyes)
    key, provisional = proposal.get("deadline_key"), False
    if not key and case.final_category == "INSUFFICIENT_INFORMATION" and med.get("individual_incident", True) is not False:
        key, provisional = deadlines.INSUFFICIENT_DEFAULT, True
    # M4 SPHT outcome: explicit decision, manual upgrade to SPHT or deviation from a rule-confirmed SPHT
    spht_status = spht_svc.DECISION_STATUS[decision] if decision else None
    if decision is None and case.final_category == "SPHT" and current != "SPHT":
        decision, spht_status = "CONFIRM", "CONFIRMED_BY_REVIEWER"
    elif decision is None and current == "SPHT" and case.final_category != "SPHT":
        decision, spht_status = "REJECT", "REJECTED_BY_REVIEWER"
    if decision == "REJECT" and not (new_cat and new_cat != current):
        # no own category (section 4, target 2): deadline of the category without SPHT, bounded below by the remaining
        # protection hints; nothing derivable -> conservative 10 days (E8, VORLÄUFIG)
        target = spht_svc.reject_target(jurisdiction, proposal, med, dis)
        if target["type"]:
            key, provisional = target["type"], bool(target["applied"])
        else:
            key, provisional = spht_svc.FALLBACK_KEY, True
            prot = proposal.get("deadline_protection") or {}
            proposal["deadline_protection"] = {**prot, "reasons": [
                *(prot.get("reasons") or []), deadlines.message("DEADLINE_RELAXATION_SPHT_REJECT_FALLBACK")]}
    if spht_status:
        proposal["spht_check"] = {**spht_svc.check(case), "status": spht_status, "decision": decision,
                                  "decided_by": user.user_id, "decided_by_name": user.name,
                                  "decided_at": utcnow().isoformat(), "justification": body.justification,
                                  **({"reject_deadline_key": key} if decision == "REJECT" else {})}
    case.proposal = proposal
    eff_action = "ACCEPT_WITH_CHANGES" if diff else action
    if eff_action == "ACCEPT_WITH_CHANGES" and not (body.justification or "").strip():
        raise WorkflowError("justification required for changes", 422)
    # set_reporting_deadline re-reads case.proposal (pending relaxation): do not assign case.proposal afterwards
    deadlines.set_reporting_deadline(db, case, key, [jurisdiction] if key else [], provisional=provisional,
                                     actor=user.user_id, mode="PROPOSE",
                                     source="SPHT_REJECTED" if decision == "REJECT" else
                                     "DISSENT_RESOLUTION" if resolution else "MEDICAL_REVIEW",
                                     justification=body.justification, actor_name=user.name)
    for d in diff:
        ai_override_total.add(1, {"agent": FIELD_AGENT.get(d["field"], "risk_criticality"), "field": d["field"]})
    codes = dict(body.reason_codes or {})
    if resolution == "ADOPT_VERIFIER" and not body.reason_code:
        # adopting the verifier category corrects the first assessment; the UI sends no reason with plain ACCEPT
        codes.setdefault("category", "CATEGORY_WRONG")
    if body.spht_decision == "CONFIRM" and not body.reason_code:
        # confirming an agent SPHT proposal is the expert decision the agents asked for, not an AI error
        codes.setdefault("category", "NEW_INFORMATION")
    reasons = _reasons_for(diff, codes, body.reason_code, body.reason_text)
    for d in diff:
        if d["field"] in reasons:
            d["reason_code"] = reasons[d["field"]]
    changes = ch.model_dump(exclude_none=True) if ch else None
    dissent_record = None
    if resolution:
        dissent_record = {k: dis.get(k) for k in ("direction", "fields", "fieldDirections", "primary", "verifier",
                                                  "underReportingRisk", "resolutionRequired")}
        changes = {**(changes or {}), "dissentResolution": resolution, "dissent": dissent_record}
    if decision:
        changes = {**(changes or {}), "sphtDecision": decision}
    rd = _decision(db, case, "MEDICAL_REVIEW", eff_action, changes, diff, bool(diff), body.justification, user, role)
    if decision:
        chk = (case.proposal or {}).get("spht_check") or {}
        audit.record(db, "SPHT_DECISION", "case", case.case_id, case_id=case.case_id, actor=user.user_id,
                     actor_type="USER", actor_role=role, justification=body.justification,
                     payload={"decision": decision, "status": spht_status, "explicit": body.spht_decision is not None,
                              "proposedBy": chk.get("proposed_by") or [], "category_before": current,
                              "category_after": case.final_category, "deadline_key": key,
                              "review_decision_id": str(rd.review_decision_id)})
    if resolution:
        audit.record(db, "DISSENT_RESOLVED", "case", case.case_id, case_id=case.case_id, actor=user.user_id,
                     actor_type="USER", actor_role=role, justification=body.justification,
                     payload={"resolution": resolution, **dissent_record,
                              "primaryRationale": dis.get("primaryRationale"),
                              "verifierRationale": dis.get("verifierRationale"),
                              "verifierNotes": dis.get("verifierNotes") or [],
                              "category_before": current, "category_after": case.final_category,
                              "review_decision_id": str(rd.review_decision_id)})
    from ..learning import feedback

    feedback.record_corrections(db, case, source="MEDICAL_REVIEW", diff=[d for d in diff if d["field"] in reasons],
                                reasons=reasons, reason_text=body.reason_text, justification=body.justification, user=user,
                                role=role, review_decision_id=rd.review_decision_id)
    workflow.transition(db, case, "RA_REVIEW", actor=user.user_id, actor_type="USER", actor_role=role,
                        justification=body.justification,
                        payload={"action": eff_action, "diff": diff, "ai_overridden": bool(diff), "final_category": case.final_category})
    return case


def _decision(db: Session, case: Case, review_type: str, action: str, changes, diff, overridden: bool, justification, user: User,
              role: str, report_id=None) -> ReviewDecision:
    rd = ReviewDecision(case_id=case.case_id if case else None, report_id=report_id, review_type=review_type, action=action,
                        changes=changes, diff=diff, ai_overridden=overridden, justification=justification, user_id=user.user_id,
                        role=role, trace_id=current_trace_id())
    db.add(rd)
    db.flush()
    audit.record(db, f"{review_type}_DECISION", "review_decision", rd.review_decision_id,
                 case_id=case.case_id if case else None, actor=user.user_id, actor_type="USER", actor_role=role,
                 justification=justification, payload={"action": action, "changes": changes, "diff": diff,
                                                       "ai_overridden": overridden,
                                                       "report_id": str(report_id) if report_id else None})
    return rd


record_review_decision = _decision


def ra_review(db: Session, case: Case, body: RaReviewIn, user: User) -> Case:
    if not user.has("RAReviewer", "PRRC"):
        raise WorkflowError("RA review requires role RAReviewer or PRRC", 403)
    role = user.primary_role("RAReviewer", "PRRC")
    if case.status != "RA_REVIEW":
        raise WorkflowError(f"case is {case.status}, RA review only possible in RA_REVIEW")
    if not (body.justification or "").strip():
        raise WorkflowError("justification required", 422)
    proposal = case.proposal or {}
    category = case.final_category or case.ai_category or "OTHER_SERIOUS_INCIDENT"
    reportable = body.decision == "REPORTABLE"
    is_trend = case.case_type == "TREND"
    report_type = (body.report_type or proposal.get("report_type") or ("TREND" if is_trend else "MIR_INITIAL")).upper()
    jurisdictions = [j.upper() for j in (body.jurisdictions or [case.jurisdiction or "EU"])]
    for j in jurisdictions:
        if j not in rules.JURISDICTIONS:
            raise WorkflowError(f"unknown jurisdiction {j}", 422)
    channels = [c.upper() for c in body.channels] if body.channels and len(body.channels) == len(jurisdictions) else \
        [rules.channel_for(j, report_type) for j in jurisdictions]
    overridden = bool(proposal.get("reportable")) != reportable or (reportable and proposal.get("report_type")
                                                                    and proposal.get("report_type") != report_type)
    ra_diff: list[dict] = []
    if overridden:
        if bool(proposal.get("reportable")) != reportable:
            ra_diff.append({"field": "reportability", "before": bool(proposal.get("reportable")), "after": reportable})
        elif proposal.get("report_type") != report_type:
            ra_diff.append({"field": "report_type", "before": proposal.get("report_type"), "after": report_type})
    from ..learning import catalog

    ra_reasons = catalog.resolve_reasons([d["field"] for d in ra_diff], None, body.reason_code, body.reason_text)
    spec = None
    try:
        spec = _category_spec(jurisdictions[0], category)
    except WorkflowError:
        pass
    # ---- deadline guard R1 (API contract section 1.2): all checks before any write
    medical_by = deadlines.medical_decider(db, case)
    pending = proposal.get("pending_relaxation") or {}
    key, mode, kept = None, "REPLACE", []
    if not reportable and medical_by == user.user_id:
        raise _four_eyes("the RA decision must be taken by a different person than the medical review")
    if not reportable:
        from . import infogaps

        infogaps.not_reportable_lock(db, case)
    if reportable:
        # M4: after an SPHT rejection the RA review continues with the target the medical review proposed (E8 fallback)
        chk = proposal.get("spht_check") or {}
        key = (chk.get("reject_deadline_key") if chk.get("status") == "REJECTED_BY_REVIEWER" else None) \
            or proposal.get("deadline_key") or (spec or {}).get("deadline_key") or ("TREND" if is_trend else "OTHER_SERIOUS_INCIDENT")
        if key == "FSCA":
            key = "OTHER_SERIOUS_INCIDENT"
        plan = deadlines.plan_reporting_deadline(db, case, key, jurisdictions)
        if plan["relaxed"]:
            if body.confirm_deadline_change is None:
                raise WorkflowError(
                    "the decision would relax an open reporting deadline: confirmDeadlineChange (true/false) required", 409,
                    code="DEADLINE_CHANGE_CONFIRMATION_REQUIRED", extra={"deadlineImpact": plan["impact"]},
                    detail_de="Die Entscheidung würde eine laufende Meldefrist lockern. Bitte ausdrücklich bestätigen "
                              "(Lockerung im Vier-Augen-Prinzip) oder die strengere Frist beibehalten.")
            if body.confirm_deadline_change:
                if user.user_id in {pending.get("proposed_by"), medical_by} - {None}:
                    raise _four_eyes("a deadline relaxation must be confirmed by a different person than the medical "
                                     "decision")
            else:  # the stricter deadlines stay open – a jurisdiction that would lose its deadline stays reportable
                mode = "KEEP_STRICTER"
                kept = [i["jurisdiction"] for i in plan["items"] if i["effect"] == "REMOVED"]
    report_jurisdictions = jurisdictions + kept
    channels = channels + [rules.channel_for(j, report_type) for j in kept]
    now = utcnow()
    dec = ReportabilityDecision(
        case_id=case.case_id, ai_category=case.ai_category, final_category=category, is_reportable=reportable,
        deadline_days=(spec or {}).get("deadline_days") if reportable else None, ai_overridden=bool(overridden),
        report_type=report_type if reportable else None, jurisdictions=report_jurisdictions if reportable else None,
        channels=channels if reportable else None, ai_proposal=proposal, justification=body.justification,
        decided_by=user.user_id, decided_by_role=role, trace_id=current_trace_id(), decided_at=now)
    db.add(dec)
    db.flush()
    if overridden:
        ai_override_total.add(1, {"agent": "risk_criticality", "field": "reportability"})
    if case.first_decision_at is None:
        case.first_decision_at = now
        signal_to_decision_seconds.record((now - case.awareness_date).total_seconds(),
                                          {"decision": body.decision, "category": category})
    audit.record(db, "REPORTABILITY_DECISION", "reportability_decision", dec.decision_id, case_id=case.case_id,
                 actor=user.user_id, actor_type="USER", actor_role=role, justification=body.justification,
                 payload={"decision": body.decision, "report_type": dec.report_type, "jurisdictions": report_jurisdictions,
                          "channels": channels, "ai_proposal": {k: proposal.get(k) for k in ("category", "reportable", "report_type",
                                                                                             "deadline_days")},
                          "ai_overridden": bool(overridden), **({"reason_codes": ra_reasons} if ra_reasons else {}),
                          **({"confirm_deadline_change": body.confirm_deadline_change}
                             if body.confirm_deadline_change is not None else {})})
    if ra_diff:
        from ..learning import feedback

        feedback.record_corrections(db, case, source="RA_REVIEW", diff=ra_diff, reasons=ra_reasons,
                                    reason_text=body.reason_text, justification=body.justification, user=user, role=role)
    # the RA decision settles a pending relaxation (confirmed, rejected or closed as not reportable)
    case.proposal = {k: v for k, v in (case.proposal or {}).items() if k != "pending_relaxation"}
    if not reportable:
        deadlines.cancel_open(db, case, "not reportable (RA decision)", user.user_id)
        workflow.transition(db, case, "CLOSED_NOT_REPORTABLE", actor=user.user_id, actor_type="USER", actor_role=role,
                            justification=body.justification, payload={"decision": body.decision})
        return case
    deadlines.set_reporting_deadline(db, case, key, jurisdictions, actor=user.user_id, mode=mode, source="RA_REVIEW",
                                     justification=body.justification, actor_name=user.name)
    from .submissions import draft_case_reports

    draft_case_reports(db, case, report_type, report_jurisdictions, channels, user)
    workflow.transition(db, case, "REPORT_DRAFTED", actor=user.user_id, actor_type="USER", actor_role=role,
                        justification=body.justification,
                        payload={"decision": body.decision, "report_type": report_type,
                                 "jurisdictions": report_jurisdictions})
    return case


def _four_eyes(message: str) -> WorkflowError:
    return WorkflowError(f"four-eyes violation: {message}", 403, code="FOUR_EYES_VIOLATION",
                         detail_de="Vier-Augen-Prinzip: Die RA-Entscheidung bzw. Bestätigung einer Fristlockerung muss "
                                   "von einer anderen Person getroffen werden als die medizinische Bewertung.")
