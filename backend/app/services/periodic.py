"""Periodic PMS reports (concept section 8): trend report (MTR, Art. 88), PSR, PSUR (Art. 86)."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import reporting, stats
from ..auth import User
from ..models import (DeviceMaster, ImdrfCode, Lot, LotExposure, PmsPlanIndicator, RegulatoryReport, Signal, utcnow)
from ..seed import current_quarter
from .submissions import _narrative, _store_report
from .trend import evaluate_trends
from .workflow import WorkflowError

FAMILY_ALIASES = {"HEART_VALVE": "Heart Valve", "STENT": "Stent", "HIP": "Hip", "KNEE": "Knee", "SPINE": "Spine", "ICD": "ICD"}


def family_name(value: str | None) -> str:
    if not value:
        return "Hip"
    v = value.strip()
    return FAMILY_ALIASES.get(v.upper().replace(" ", "_"), v)


def _period(pf: date | None, pt: date | None, quarters: int = 1) -> tuple[date, date]:
    if pf and pt:
        return pf, pt
    q = current_quarter()
    start, end = stats.quarter_bounds(q)
    if quarters > 1:
        start = stats.quarter_bounds(stats.previous_quarters(q, quarters - 1)[0])[0]
    return pf or start, pt or (end - timedelta(days=1))


def _signals(db: Session, family: str, pf: date, pt: date) -> list[Signal]:
    stmt = (select(Signal).join(DeviceMaster, DeviceMaster.device_id == Signal.device_id)
            .where(DeviceMaster.device_family == family, Signal.status.notin_(("DUPLICATE", "FOLLOW_UP")),
                   or_(Signal.is_eval_data.is_(None), Signal.is_eval_data == False)))  # noqa: E712
    out = []
    for s in db.scalars(stmt):
        d = s.event_date or s.awareness_date.date()
        if pf <= d <= pt:
            out.append(s)
    return out


def _exposure(db: Session, family: str, pf: date, pt: date) -> dict[str, int]:
    rows = db.execute(select(LotExposure.market, func.sum(LotExposure.units_implanted))
                      .join(Lot, Lot.lot_id == LotExposure.lot_id).join(DeviceMaster, DeviceMaster.device_id == Lot.device_id)
                      .where(DeviceMaster.device_family == family, LotExposure.period_start >= pf, LotExposure.period_start <= pt)
                      .group_by(LotExposure.market))
    return {m: int(n or 0) for m, n in rows}


def generate_trend_report(db: Session, family: str, pf: date | None, pt: date | None, indicator: str | None, user: User
                          ) -> RegulatoryReport:
    family = family_name(family)
    pf, pt = _period(pf, pt)
    results = evaluate_trends(db, family, create_cases=True, actor=user.user_id)
    if indicator:
        results = [r for r in results if r["indicator"] == indicator] or results
    if not results:
        raise WorkflowError(f"no PMS-plan indicators for device family {family}", 422)
    inds = {i.code: i for i in db.scalars(select(PmsPlanIndicator).where(PmsPlanIndicator.device_family == family))}
    narrative = _narrative(db, "TREND", None, "EU") if any(r["result"]["breach"] for r in results) else {}
    payload = reporting.build_trend_report(db, family, pf, pt, results, inds, narrative)
    return _store_report(db, case=None, report_type="TREND", jurisdiction="EU", channel="EUDAMED", payload=payload,
                         user=user.user_id, title=f"Trendbericht (MTR) {family} {pf}–{pt}", family=family, period=(pf, pt))


def generate_psr(db: Session, family: str, pf: date | None, pt: date | None, jurisdiction: str | None, user: User
                 ) -> RegulatoryReport:
    family = family_name(family)
    pf, pt = _period(pf, pt)
    devs = list(db.scalars(select(DeviceMaster).where(DeviceMaster.device_family == family)))
    agreements = sorted({a for d in devs for a in (d.psr_agreements or [])})
    if not agreements:
        raise WorkflowError(f"no PSR agreement for device family {family} (PSR requires an agreement with the CA, Art. 87(9))", 422)
    j = (jurisdiction or agreements[0]).upper()
    if j not in agreements:
        raise WorkflowError(f"no PSR agreement for {family} in {j}; agreements: {agreements}", 422)
    sigs = [s for s in _signals(db, family, pf, pt) if s.is_serious is not False or s.imdrf_code]
    sigs = [s for s in sigs if (s.jurisdiction or "EU") == j or j == "EU"]
    narrative = _narrative(db, "PSR", None, j)
    payload = reporting.build_psr(db, family, pf, pt, j, sigs)
    if narrative.get("psr_narrative"):
        payload["psr"]["analysis"] = narrative["psr_narrative"] + " " + payload["psr"]["analysis"]
    from .. import rules

    return _store_report(db, case=None, report_type="PSR", jurisdiction=j, channel=rules.channel_for(j, "PSR"), payload=payload,
                         user=user.user_id, title=f"PSR {family} {j} {pf}–{pt}", family=family, period=(pf, pt))


def generate_psur(db: Session, family: str, pf: date | None, pt: date | None, user: User) -> RegulatoryReport:
    family = family_name(family)
    pf, pt = _period(pf, pt, quarters=4)
    sigs = _signals(db, family, pf, pt)
    sales = _exposure(db, family, pf, pt)
    terms = {c.imdrf_code: c.term for c in db.scalars(select(ImdrfCode))}
    by_code = Counter((s.imdrf_code or "n/a", bool(s.is_serious)) for s in sigs)
    rows = [{"imdrfCode": code, "term": terms.get(code), "serious": serious, "count": n}
            for (code, serious), n in sorted(by_code.items(), key=lambda x: -x[1])]
    results = evaluate_trends(db, family, create_cases=False)
    breached = [r["indicator"] for r in results if r["result"]["breach"]]
    trend_summary = (f"Trendsignale: {', '.join(breached)} (siehe Trendbericht)" if breached
                     else "Keine statistisch signifikanten Trends im Berichtszeitraum.")
    fscas = db.scalar(select(func.count()).select_from(RegulatoryReport).where(RegulatoryReport.report_type == "FSCA",
                                                                               RegulatoryReport.device_family == family)) or 0
    narrative = _narrative(db, "PSUR", None, "EU", {"family": family, "signals": len(sigs), "trend_breaches": breached})
    payload = reporting.build_psur(
        db, family, pf, pt, sales=sales, incident_rows=rows, trend_summary=trend_summary,
        fsca_summary=f"{fscas} FSCA im Berichtszeitraum" if fscas else "Keine FSCA im Berichtszeitraum",
        capa_summary="CAPA-Status aus QMS (Pilot-Platzhalter)",
        benefit_risk=narrative.get("benefit_risk_conclusion") or "ENTWURF – Nutzen-Risiko-Bewertung durch PRRC zu ergänzen.",
        approved_by=None)
    return _store_report(db, case=None, report_type="PSUR", jurisdiction="EU", channel="EUDAMED", payload=payload,
                         user=user.user_id, title=f"PSUR {family} {pf}–{pt}", family=family, period=(pf, pt))


def periodic_view(db: Session, rep: RegulatoryReport) -> dict:
    """Frontend PeriodicReport shape (titles/columns in the request UI language)."""
    from .. import i18n
    from ..server_texts import ui_lang

    lang = ui_lang()
    L = lambda de, en: i18n.L(lang, de, en)  # noqa: E731
    yes, no = L("ja", "yes"), L("nein", "no")
    names = i18n.user_names(db, [rep.created_by, rep.approved_by])
    p = rep.payload or {}
    block = p.get("trend") or p.get("psr") or p.get("psur") or {}
    lineage = rep.lineage or block.get("lineageTag") or {}
    out = {
        "id": str(rep.report_id), "type": rep.report_type, "deviceFamily": (rep.device_family or "").upper().replace(" ", "_"),
        "deviceFamilyName": rep.device_family, "periodFrom": rep.period_start.isoformat() if rep.period_start else None,
        "periodTo": rep.period_end.isoformat() if rep.period_end else None, "status": rep.status,
        "generatedAt": rep.created_at.isoformat(), "pmsPlanVersion": lineage.get("pmsPlanVersion"),
        "lineageTag": " · ".join(f"{k}={v}" for k, v in lineage.items()) if isinstance(lineage, dict) else str(lineage),
        "lineage": lineage, "jurisdiction": rep.jurisdiction, "channel": rep.channel, "version": rep.version,
        "createdBy": rep.created_by, "approvedBy": rep.approved_by,
        "createdByName": names.get(rep.created_by), "approvedByName": names.get(rep.approved_by) if rep.approved_by else None,
        "summary": "", "indicator": None, "method": None, "breach": False, "series": [], "tables": [], "sections": [],
        "markdown": rep.rendered_markdown,
    }
    if rep.report_type == "TREND":
        inds = block.get("indicators") or []
        main = next((i for i in inds if i.get("breach")), inds[0] if inds else {})
        out.update(summary=block.get("riskAssessment") or "", indicator=main.get("indicatorId"),
                   method={"POISSON": "POISSON_EXACT"}.get(main.get("method"), main.get("method")),
                   breach=any(i.get("breach") for i in inds))
        thr = main.get("threshold")
        base = main.get("baselineRate")
        out["series"] = [{"period": s.get("period"), "value": s.get("rate_per_1000"), "baseline": base,
                          "threshold": thr if main.get("method") == "THRESHOLD" else None,
                          "breach": bool(main.get("breach")) and idx == len(main.get("series") or []) - 1}
                         for idx, s in enumerate(main.get("series") or [])]
        out["tables"] = [{"title": L("Indikatoren (PMS-Plan)", "Indicators (PMS plan)"),
                          "columns": [L("Indikator", "Indicator"), L("Methode", "Method"), L("Ereignisse", "Events"),
                                      L("Exposition", "Exposure"), "Rate/1000", "Baseline/1000", L("p-Wert", "p-value"),
                                      L("95%-KI", "95% CI"), "Signal"],
                          "rows": [[i.get("indicatorId"), i.get("method"), i.get("eventCount"), i.get("exposure"), i.get("observedRate"),
                                    i.get("baselineRate"), i.get("pValue"),
                                    f"{i.get('confidenceIntervalLower')}–{i.get('confidenceIntervalUpper')}", yes.upper() if i.get("breach") else no]
                                   for i in inds]}]
        out["sections"] = [{"title": L("Trendbeschreibung", "Trend description"), "content": block.get("trendDescription") or ""},
                           {"title": L("Maßnahmen", "Actions taken"), "content": block.get("actionsTaken") or ""}]
    elif rep.report_type == "PSR":
        out["summary"] = L(f"{block.get('numberOfEvents', 0)} Ereignisse – Vereinbarung {block.get('agreementReference')}",
                           f"{block.get('numberOfEvents', 0)} events – agreement {block.get('agreementReference')}")
        out["tables"] = [{"title": L("Fälle", "Cases"), "columns": [L("Referenz", "Reference"), L("Datum des Vorkommnisses", "Date of incident"),
                                                                       L("Land", "Country"), L("Lot-/Chargennummer", "Lot / batch number"),
                                                                       L("IMDRF-Codes", "IMDRF codes")],
                          "rows": [[c.get("caseReference"), c.get("eventDate"), c.get("countryOfIncident"), c.get("lotNumber"),
                                    ", ".join(c.get("imdrfCodes") or [])] for c in block.get("cases") or []]}]
        out["sections"] = [{"title": L("Analyse", "Analysis"), "content": block.get("analysis") or ""}]
    elif rep.report_type == "PSUR":
        out["summary"] = block.get("benefitRiskConclusion") or ""
        out["tables"] = [
            {"title": L("Verkaufsvolumen / Implantationen", "Sales volume / implantations"),
             "columns": [L("Markt", "Market"), L("Implantationen", "Implantations")],
             "rows": [[m, n] for m, n in (block.get("salesVolume") or {}).items()]},
            {"title": L("Vorkommnisse nach IMDRF-Code", "Incidents by IMDRF code"),
             "columns": [L("IMDRF-Code", "IMDRF code"), L("Begriff", "Term"), L("schwerwiegend", "serious"), L("Anzahl", "Count")],
             "rows": [[r.get("imdrfCode"), r.get("term"), yes if r.get("serious") else no, r.get("count")]
                      for r in block.get("incidentSummary") or []]}]
        out["sections"] = [{"title": t, "content": block.get(k) or ""} for t, k in (
            ("Trends", "trendSummary"), ("FSCA", "fscaSummary"), ("CAPA", "capaSummary"),
            (L("Literatur", "Literature"), "literatureSummary"), ("PMCF", "pmcfSummary"),
            (L("Nutzen-Risiko-Schlussfolgerung", "Benefit-risk conclusion"), "benefitRiskConclusion"))]
    return out


def list_periodic(db: Session, report_type: str) -> list[RegulatoryReport]:
    return list(db.scalars(select(RegulatoryReport).where(RegulatoryReport.report_type == report_type,
                                                          RegulatoryReport.case_id.is_(None))
                           .order_by(RegulatoryReport.created_at.desc())))


__all__ = ["generate_trend_report", "generate_psr", "generate_psur", "periodic_view", "list_periodic", "family_name",
           "defaultdict", "utcnow"]
