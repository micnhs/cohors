"""Regulatory report builders (concept section 8) – canonical JSON in the gateway's camelCase format (contract 11.2).

MIR 7.3.1 (pilot schema pms-pilot-v0), FSCA, TREND (MTR, Art. 88), PSR, PSUR (Art. 86).
Numbers come from deterministic SQL/Python; narrative parts from the reporting agent (draft, human approval).
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import rules, stats
from ..config import get_settings
from . import labels as _labels
from ..models import (Actor, AgentAssessment, Case, CaseImdrf, CaseSignal, Certificate, DeviceMaster, ImdrfCode, Lot,
                      Signal, utcnow)

SCHEMA_VERSION = "pms-pilot-v0"
MANUFACTURER_SRN = "IE-MF-000012345"
CASE_REPORT_TYPES = ("MIR_INITIAL", "MIR_FOLLOWUP", "MIR_FINAL", "FSCA", "TREND")
PERIODIC_REPORT_TYPES = ("TREND", "PSR", "PSUR")

SERIOUSNESS = {
    "SPHT": "SERIOUS_PUBLIC_HEALTH_THREAT",
    "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION": "SERIOUS_DETERIORATION",
    "OTHER_SERIOUS_INCIDENT": "OTHER_SERIOUS",
}
CAUSALITY = {"NOT_RELATED": "NOT_RELATED", "POSSIBLE": "POSSIBLE", "PROBABLE": "PROBABLE",
             "CAUSAL_RELATIONSHIP": "CAUSAL_RELATIONSHIP"}


def lineage_tag(db: Session | None = None) -> dict:
    s = get_settings()
    return {"dataAsOf": utcnow().isoformat(), "pmsPlanVersion": s.pms_plan_version, "statsVersion": stats.STATS_VERSION,
            "rulesetVersion": rules.ruleset_version(list(rules.JURISDICTIONS)), "kbSnapshot": s.kb_snapshot,
            "schemaVersion": SCHEMA_VERSION}


def _manufacturer(db: Session) -> dict:
    mf = db.scalar(select(Actor).where(Actor.srn == MANUFACTURER_SRN))
    return {"srn": MANUFACTURER_SRN, "name": mf.name if mf else "Example Cardio-Ortho Ltd",
            "country": mf.country if mf else "IE"}


def _ar(db: Session) -> dict | None:
    ar = db.scalar(select(Actor).where(Actor.role == "AR", Actor.status == "ACTIVE"))
    return {"srn": ar.srn, "name": ar.name, "country": ar.country} if ar else None


def _device(db: Session, dev: DeviceMaster | None, lot: Lot | None = None) -> dict:
    if dev is None:
        return {"riskClass": "III", "tradeName": None}
    cert = db.get(Certificate, dev.certificate_id) if dev.certificate_id else None
    return {"basicUdiDi": dev.basic_udi_di, "udiDi": dev.udi_di, "tradeName": dev.trade_name, "model": dev.model,
            "deviceFamily": dev.device_family, "riskClass": dev.risk_class, "emdnCode": dev.emdn_code,
            "legacyDevice": bool(dev.legacy_flag), "lotNumber": lot.lot_number if lot else None,
            "notifiedBodyNumber": cert.nb_number if cert else None,
            "certificateNumber": cert.certificate_number if cert else None}


def _family_devices(db: Session, family: str) -> list[DeviceMaster]:
    return list(db.scalars(select(DeviceMaster).where(DeviceMaster.device_family == family).order_by(DeviceMaster.udi_di)))


def imdrf_terms(db: Session, codes: list[str]) -> dict[str, str]:
    if not codes:
        return {}
    return {c.imdrf_code: c.term for c in db.scalars(select(ImdrfCode).where(ImdrfCode.imdrf_code.in_(codes)))}


def case_imdrf(db: Session, case: Case) -> dict[str, list[str]]:
    rows = list(db.scalars(select(CaseImdrf).where(CaseImdrf.case_id == case.case_id)))
    human = [r for r in rows if r.origin == "HUMAN"]
    out: dict[str, list[str]] = {"A": [], "E": [], "F": []}
    for r in human or rows:
        out.setdefault(r.annex, [])
        if r.imdrf_code not in out[r.annex]:
            out[r.annex].append(r.imdrf_code)
    return out


def _medical(db: Session, case: Case) -> dict:
    from ..services.pipeline import effective_medical, latest_assessments

    return effective_medical(latest_assessments(db, case.case_id)) or {}


def _common(db: Session, report_type: str, case: Case | None, version: int) -> dict:
    return {"schemaVersion": SCHEMA_VERSION, "reportType": report_type, "reportVersion": version,
            "caseNumber": case.case_number if case else None, "manufacturer": _manufacturer(db),
            "authorisedRepresentative": _ar(db), "generalComments": None}


# --------------------------------------------------------------------------------------------- case reports
def build_case_report(db: Session, report_type: str, case: Case, jurisdiction: str, narrative: dict | None = None,
                      version: int = 1) -> dict:
    narrative = narrative or {}
    dev = db.get(DeviceMaster, case.device_id) if case.device_id else None
    lot = db.get(Lot, case.lot_id) if case.lot_id else None
    proposal = case.proposal or {}
    category = case.final_category or case.ai_category
    payload = _common(db, report_type, case, version)
    payload["device"] = _device(db, dev, lot)
    payload["jurisdiction"] = jurisdiction
    if report_type.startswith("MIR"):
        med = _medical(db, case)
        human = proposal.get("human_overrides") or {}
        outcomes = med.get("outcomes") or []
        seriousness = SERIOUSNESS.get(category, "NON_SERIOUS")
        if seriousness == "SERIOUS_DETERIORATION" and "DEATH" in outcomes:
            seriousness = "DEATH"
        sig = db.scalar(select(Signal).join(CaseSignal, CaseSignal.signal_id == Signal.signal_id)
                        .where(CaseSignal.case_id == case.case_id, CaseSignal.link_type == "PRIMARY"))
        ext = (sig.extracted_fields if sig else None) or {}
        from ..services.correlation_links import strong_links
        from ..services.evaldata import production_links

        # Eval2 §6 (M5): weak SIMILAR_CASE links (below CORRELATION_SIMILARITY_THRESHOLD) are not similar incidents
        n_similar = len(strong_links(production_links(db, _corr(db, case).get("similar_signals"), case)[0])[0])
        payload["incident"] = {
            "awarenessDate": case.awareness_date.date().isoformat(),
            "incidentDate": case.event_date.isoformat() if case.event_date else None,
            "countryOfIncident": (sig.country if sig and sig.country else None) or _country(jurisdiction),
            "seriousness": seriousness,
            "reportingTimelineDays": proposal.get("deadline_days"),
            "eventDescription": human.get("summary") or case.event_description,
            "patientOutcome": ", ".join(outcomes) or med.get("severity"),
            "numberOfPatientsAffected": 1,
            "patient": {"pseudonym": case.patient_pseudonym, "ageYears": ext.get("patient_age"), "sex": ext.get("patient_sex")},
            "imdrfCodes": case_imdrf(db, case),
        }
        payload["investigation"] = {
            "preliminaryResults": narrative.get("manufacturer_preliminary_analysis"),
            "causality": CAUSALITY.get(human.get("causality") or med.get("causality"), "UNDER_INVESTIGATION"),
            "similarIncidentsCount": n_similar,
            "correctiveAction": narrative.get("initial_actions"),
            "medicalTechnicalRationale": human.get("rationale") or med.get("rationale"),
        }
        payload["form"] = rules.load_pack(jurisdiction)["reporting"]["form"]
    elif report_type == "FSCA":
        lots = [lot.lot_number] if lot else []
        payload["devices"] = [payload.pop("device")]
        payload["fsca"] = {
            "actionType": "RECALL", "reasonForFsca": case.event_description,
            "actionDescription": narrative.get("initial_actions") or "Rückruf der betroffenen Lots (Entwurf)",
            "countriesAffected": sorted({_country(jurisdiction) or jurisdiction}), "lots": lots,
            "fsn": {"summary": f"Field Safety Notice (Entwurf) zu {dev.trade_name if dev else 'Produkt'} Lot(s) {', '.join(lots) or 'n/a'}",
                    "language": "en"},
            "imdrfCodes": case_imdrf(db, case),
        }
    elif report_type == "TREND":
        payload["devices"] = [payload.pop("device")] if dev else [_device(db, d) for d in _family_devices(db, case.device_family or "")]
        stats_ = proposal.get("statistics") or {}
        payload["trend"] = {
            "indicators": [_indicator_entry(proposal.get("indicator") or "CASE", case.device_family, stats_, None)],
            "trendDescription": narrative.get("trend_narrative") or case.event_description,
            "riskAssessment": "; ".join(proposal.get("rationale") or []),
            "actionsTaken": "CAPA-Bewertung eingeleitet (Entwurf)",
            "countriesConcerned": [_country(jurisdiction) or jurisdiction],
            "lineageTag": lineage_tag(db),
        }
    return payload


def _corr(db: Session, case: Case) -> dict:
    a = db.scalar(select(AgentAssessment).where(AgentAssessment.case_id == case.case_id,
                                                AgentAssessment.agent_name == "correlation",
                                                AgentAssessment.status == "OK").order_by(AgentAssessment.created_at.desc()))
    return (a.output if a else {}) or {}


def _country(jurisdiction: str | None) -> str | None:
    return {"IE": "IE", "GB": "GB", "NI": "GB", "EU": "DE"}.get(jurisdiction or "", None)


def _indicator_entry(code: str, family: str | None, r: dict, ind: Any) -> dict:
    series = r.get("series") or []
    return {
        "indicatorId": code, "name": getattr(ind, "name", code), "imdrfCode": getattr(ind, "imdrf_code", None),
        "method": {"POISSON": "POISSON_EXACT"}.get(r.get("method") or getattr(ind, "method", "POISSON"),
                                                   r.get("method") or getattr(ind, "method", "POISSON")),
        "threshold": getattr(ind, "threshold", None),
        "observationWindow": {"start": series[-1]["period"] if series else None, "end": series[-1]["period"] if series else None},
        "baselineRate": r.get("baseline_rate_per_1000"), "observedRate": r.get("current_rate_per_1000"),
        "eventCount": r.get("current_events"), "exposure": r.get("current_exposure"), "pValue": r.get("p_value"),
        "confidenceIntervalLower": r.get("ci_low"), "confidenceIntervalUpper": r.get("ci_high"),
        "breach": r.get("breach"), "pmsPlanVersion": getattr(ind, "plan_version", get_settings().pms_plan_version),
        "series": series,
    }


# --------------------------------------------------------------------------------------------- periodic reports
def build_trend_report(db: Session, family: str, period_from: date, period_to: date, results: list[dict], indicators: dict,
                       narrative: dict | None = None) -> dict:
    payload = _common(db, "TREND", None, 1)
    payload["devices"] = [_device(db, d) for d in _family_devices(db, family) if not d.legacy_flag]
    entries = [_indicator_entry(r["indicator"], family, {**r["result"], "method": r["method"]}, indicators.get(r["indicator"]))
               for r in results]
    for e in entries:
        e["observationWindow"] = {"start": period_from.isoformat(), "end": period_to.isoformat()}
    breached = [e for e in entries if e["breach"]]
    payload["trend"] = {
        "indicators": entries,
        "trendDescription": ((narrative or {}).get("trend_narrative") if breached else
                             "Kein statistisch signifikanter Anstieg gegenüber der Baseline (8 Quartale)."),
        "riskAssessment": (f"{len(breached)} Indikator(en) mit signifikantem Anstieg: " + ", ".join(e["indicatorId"] for e in breached))
        if breached else "Raten innerhalb der im PMS-Plan festgelegten Grenzen.",
        "actionsTaken": "CAPA-Bewertung eingeleitet" if breached else "Keine Maßnahmen erforderlich",
        "countriesConcerned": ["IE", "DE", "GB"], "lineageTag": lineage_tag(db),
    }
    return payload


def build_psr(db: Session, family: str, period_from: date, period_to: date, agreement_jurisdiction: str, signals: list[Signal]) -> dict:
    payload = _common(db, "PSR", None, 1)
    devs = [d for d in _family_devices(db, family) if agreement_jurisdiction in (d.psr_agreements or [])]
    payload["devices"] = [_device(db, d) for d in devs]
    codes = sorted({s.imdrf_code for s in signals if s.imdrf_code})
    lots = {lo.lot_id: lo.lot_number for lo in db.scalars(select(Lot))}
    payload["psr"] = {
        "agreementReference": f"PSR-{agreement_jurisdiction}-{family.upper().replace(' ', '')}-2025-01",
        "coordinatingAuthority": {"IE": "HPRA", "GB": "MHRA", "NI": "MHRA"}.get(agreement_jurisdiction, "BfArM"),
        "participatingCountries": [_country(agreement_jurisdiction) or agreement_jurisdiction],
        "reportingPeriod": {"start": period_from.isoformat(), "end": period_to.isoformat()},
        "eventDescription": f"Gleichartige, gut bekannte Vorkommnisse {family} ({', '.join(codes) or 'n/a'})",
        "imdrfCodes": {"A": [c for c in codes if c.startswith("A")], "E": [c for c in codes if c.startswith("E")]},
        "numberOfEvents": len(signals),
        "cases": [{"caseReference": s.external_ref or str(s.signal_id)[:8], "eventDate": s.event_date.isoformat() if s.event_date else None,
                   "countryOfIncident": s.country or _country(s.jurisdiction), "lotNumber": lots.get(s.lot_id),
                   "imdrfCodes": [s.imdrf_code] if s.imdrf_code else []} for s in signals],
        "analysis": "Keine Änderung des Risikoprofils; Raten innerhalb der dokumentierten Bandbreite (Entwurf).",
        "lineageTag": lineage_tag(db),
    }
    return payload


def build_psur(db: Session, family: str, period_from: date, period_to: date, *, sales: dict, incident_rows: list[dict],
               trend_summary: str, fsca_summary: str, capa_summary: str, benefit_risk: str, approved_by: dict | None) -> dict:
    payload = _common(db, "PSUR", None, 1)
    devs = [d for d in _family_devices(db, family)]
    lead = next((d for d in devs if not d.legacy_flag), devs[0] if devs else None)
    cert = db.get(Certificate, lead.certificate_id) if lead and lead.certificate_id else None
    payload["devices"] = [_device(db, d) for d in devs]
    payload["psur"] = {
        "notifiedBody": {"number": cert.nb_number if cert else "9901", "name": cert.nb_name if cert else None},
        "certificateNumber": cert.certificate_number if cert else None,
        "leadingBasicUdiDi": lead.basic_udi_di if lead else None,
        "reportingPeriod": {"start": period_from.isoformat(), "end": period_to.isoformat()},
        "salesVolume": sales, "populationEstimate": sum(sales.values()),
        "incidentSummary": incident_rows, "trendSummary": trend_summary, "fscaSummary": fsca_summary,
        "capaSummary": capa_summary,
        "literatureSummary": "Literaturrecherche im Berichtszeitraum ausgewertet (siehe Signale Quelle LITERATURE).",
        "pmcfSummary": "PMCF-Studie läuft planmäßig; keine neuen Risiken identifiziert (Pilot-Platzhalter).",
        "benefitRiskConclusion": benefit_risk, "approvedBy": approved_by, "lineageTag": lineage_tag(db),
    }
    return payload


# --------------------------------------------------------------------------------------------- rendering & sections
TITLES = {
    "MIR_INITIAL": "Manufacturer Incident Report (MIR 7.3.1) – Initial", "MIR_FOLLOWUP": "Manufacturer Incident Report – Follow-up",
    "MIR_FINAL": "Manufacturer Incident Report – Final", "FSCA": "Field Safety Corrective Action Report",
    "TREND": "Trend Report (Art. 88 MDR, MTR)", "PSR": "Periodic Summary Report (PSR)",
    "PSUR": "Periodic Safety Update Report (Art. 86 MDR)",
}
SECTION_TITLES = {k: v[1] for k, v in _labels.SECTION_TITLES.items()}  # German titles (legacy name, used by the PDF)
MULTILINE = _labels.MULTILINE | _labels.MARKDOWN


def _fmt(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v)


def _cell(v: Any, lang: str) -> str:
    """Compact display text of a table cell (no raw JSON)."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return _labels.bool_label(v, lang)
    if isinstance(v, dict):
        if set(v) <= {"start", "end"}:
            return " – ".join(str(x) for x in (v.get("start"), v.get("end")) if x)
        return "; ".join(f"{_labels.field_label(k, lang)}: {_cell(x, lang)}" for k, x in v.items() if x not in (None, "", [], {}))
    if isinstance(v, list):
        if v and isinstance(v[0], dict):
            return f"{len(v)} " + ("Einträge" if _labels.lang_of(lang) else "entries")
        return ", ".join(str(x) for x in v)
    return str(v)


def _field_type(path: str, leaf: str, v: Any) -> str:
    if leaf in _labels.MARKDOWN:
        return "markdown"
    if leaf in _labels.ENUM_LIST:
        return "enumList"
    if leaf in _labels.ENUMS:
        return "enum"
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, (int, float)):
        return "number"
    if leaf in _labels.DATES:
        return "date"
    if leaf in _labels.MULTILINE:
        return "multiline"
    return "text"


def _options(leaf: str, lang: str) -> list[dict]:
    return [{"value": c, "label": t[_labels.lang_of(lang)]} for c, t in _labels.ENUMS.get(leaf, {}).items()]


def _table(path: str, leaf: str, rows: list[dict], lang: str, group: str | None, readonly: bool) -> dict:
    cols: list[str] = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    return {"key": path, "label": _labels.field_label(leaf, lang), "value": _fmt(rows), "multiline": True, "type": "table",
            "group": group, "readOnly": readonly,
            "columns": [{"key": c, "label": _labels.field_label(c, lang)} for c in cols],
            "rows": [{c: (_labels.enum_label(c, r.get(c), lang) if c in _labels.ENUMS and isinstance(r.get(c), str)
                          else _cell(r.get(c), lang)) for c in cols} for r in rows]}


def _fields(prefix: str, obj: dict, lang: str, terms: dict, group: str | None, readonly: bool) -> list[dict]:
    out: list[dict] = []
    for k, v in obj.items():
        path = f"{prefix}.{k}" if prefix else k
        ro = readonly or k == "lineageTag"
        sub_group = " · ".join(x for x in (group, _labels.field_label(k, lang)) if x)
        if isinstance(v, dict) and (k in _labels.MAP_FIELDS):
            rows = [{"market": m, "count": n} for m, n in v.items()]
            f = _table(path, k, rows, lang, group, ro)
            f["columns"] = [{"key": "market", "label": "Markt" if _labels.lang_of(lang) else "Market"},
                            {"key": "count", "label": _labels.field_label("count", lang)}]
            out.append(f)
        elif isinstance(v, dict) and k == "imdrfCodes":
            for annex, codes in v.items():
                codes = codes if isinstance(codes, list) else [codes] if codes else []
                out.append({"key": f"{path}.{annex}", "label": _labels.field_label(annex, lang), "value": ", ".join(codes),
                            "multiline": False, "type": "imdrf", "group": sub_group, "readOnly": ro,
                            "terms": {c: terms[c] for c in codes if c in terms}})
        elif isinstance(v, dict):
            out.extend(_fields(path, v, lang, terms, sub_group, ro))
        elif isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
            out.append(_table(path, k, v, lang, group, ro))
        elif isinstance(v, list):
            out.append({"key": path, "label": _labels.field_label(k, lang), "value": ", ".join(str(x) for x in v),
                        "multiline": False, "type": "list", "group": group, "readOnly": ro})
        else:
            ftype = _field_type(path, k, v)
            f = {"key": path, "label": _labels.field_label(k, lang), "value": _fmt(v),
                 "multiline": ftype in ("multiline", "markdown"), "type": ftype, "group": group, "readOnly": ro}
            if ftype in ("enum", "enumList"):
                f["enum"] = k
                f["options"] = _options(k, lang)
                codes = [c.strip() for c in _fmt(v).split(",") if c.strip()] if ftype == "enumList" else [_fmt(v)]
                f["display"] = ", ".join(_labels.enum_label(k, c, lang) for c in codes if c)
            elif ftype == "boolean":
                f["display"] = _labels.bool_label(bool(v), lang)
            out.append(f)
    return out


def payload_codes(payload: Any) -> list[str]:
    """All IMDRF codes in a payload (for catalogue term lookup)."""
    out: list[str] = []
    if isinstance(payload, dict):
        for k, v in payload.items():
            if k in ("imdrfCodes", "imdrfCode"):
                vals = v.values() if isinstance(v, dict) else [v]
                for x in vals:
                    out.extend([c for c in (x if isinstance(x, list) else [x]) if isinstance(c, str)])
            else:
                out.extend(payload_codes(v))
    elif isinstance(payload, list):
        for x in payload:
            out.extend(payload_codes(x))
    return sorted(set(out))


def to_sections(payload: dict, lang: str | None = None, terms: dict[str, str] | None = None) -> list[dict]:
    """Flatten the canonical payload into editable sections (frontend ReportSection[]).

    Field key = dotted path (list items with their index, e.g. ``devices.0.tradeName``); nested objects such as
    ``incident.patient`` become individual fields with a ``group``; lists of objects become read-only ``table`` fields
    (rows formatted for display, ``value`` keeps the JSON for editing). Labels, section titles and enum options are
    localised (``lang``, default = request UI language); the payload codes stay unchanged.
    """
    if lang is None:
        from ..server_texts import ui_lang

        lang = ui_lang()
    terms = terms or {}
    general = {"key": "general", "title": _labels.section_title("general", lang), "fields": []}
    sections = [general]
    for k, v in payload.items():
        ro = k in READONLY_KEYS
        if isinstance(v, dict):
            sections.append({"key": k, "title": _labels.section_title(k, lang), "fields": _fields(k, v, lang, terms, None, ro)})
        elif isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
            fields = []
            for i, item in enumerate(v):
                name = item.get("tradeName") or item.get("name") or str(i + 1)
                grp = f"{_labels.field_label('tradeName' if 'tradeName' in item else k, lang)}: {name}" if len(v) > 1 else None
                fields.extend(_fields(f"{k}.{i}", item, lang, terms, grp, ro))
            sections.append({"key": k, "title": _labels.section_title(k, lang), "fields": fields})
        else:
            general["fields"].extend(_fields("", {k: v}, lang, terms, None, ro))
    return sections


def _coerce(old: Any, new: str) -> Any:
    if isinstance(old, bool):
        return new.strip().lower() in ("true", "1", "ja", "yes")
    if isinstance(old, int) and not isinstance(old, bool):
        try:
            return int(new)
        except ValueError:
            return new
    if isinstance(old, float):
        try:
            return float(new)
        except ValueError:
            return new
    if isinstance(old, (dict, list)) or (old is None and new.strip()[:1] in ("{", "[")):
        try:
            return json.loads(new)
        except ValueError:
            return new
    return new if new != "" or old not in (None,) else None


READONLY_KEYS = {"schemaVersion", "reportType", "reportVersion", "reportId", "caseNumber", "manufacturer", "previousReference"}


def _coerce_field(old: Any, new: str) -> Any:
    if isinstance(old, list) and not (old and isinstance(old[0], dict)) and not new.strip().startswith("["):
        return [x.strip() for x in re.split(r"[,\n;]", new) if x.strip()]
    return _coerce(old, new)


def apply_sections(payload: dict, sections: list[dict]) -> tuple[dict, list[dict]]:
    """Apply edited sections to a payload. Returns (new_payload, diff[{field,before,after}]).

    Field keys are dotted paths (``incident.patient.ageYears``, ``devices.0.lotNumber``); read-only parts
    (``READONLY_KEYS``, ``lineageTag``) and unknown paths are ignored."""
    new = json.loads(json.dumps(payload))
    diff = []
    for sec in sections:
        for f in sec.get("fields", []):
            key = f.get("key") or ""
            parts = key.split(".")
            if parts[0] in READONLY_KEYS or "lineageTag" in parts:
                continue
            container: Any = new
            for part in parts[:-1]:
                if isinstance(container, list) and part.isdigit() and int(part) < len(container):
                    container = container[int(part)]
                elif isinstance(container, dict):
                    container = container.get(part)
                else:
                    container = None
                if not isinstance(container, (dict, list)):
                    break
            leaf = parts[-1]
            if not isinstance(container, dict) or leaf not in container:
                continue
            old = container[leaf]
            val = _coerce_field(old, "" if f.get("value") is None else str(f.get("value")))
            if _fmt(val) != _fmt(old):
                container[leaf] = val
                diff.append({"field": key, "before": old, "after": val})
    return new, diff


def diff_payload(old: dict, new: dict, prefix: str = "") -> list[dict]:
    out = []
    for k in sorted(set(old) | set(new)):
        a, b = old.get(k), new.get(k)
        path = f"{prefix}{k}"
        if isinstance(a, dict) and isinstance(b, dict):
            out.extend(diff_payload(a, b, path + "."))
        elif a != b:
            out.append({"field": path, "before": a, "after": b})
    return out


def render_markdown(report_type: str, payload: dict, *, status: str = "DRAFT", channel: str | None = None,
                    jurisdiction: str | None = None, lang: str = "en") -> str:
    de = _labels.lang_of(lang) == 1
    L = lambda d, e: d if de else e  # noqa: E731
    lines = [f"# {TITLES.get(report_type, report_type)}", "",
             f"**Status:** {status} · **{L('Kanal', 'Channel')}:** {channel or '-'} · "
             f"**{L('Jurisdiktion', 'Jurisdiction')}:** {jurisdiction or '-'} · "
             f"**Schema:** {payload.get('schemaVersion')} · **Version:** {payload.get('reportVersion')}", ""]
    if payload.get("caseNumber"):
        lines += [f"{L('Fallnummer', 'Case number')}: `{payload['caseNumber']}`", ""]
    for sec in to_sections(payload, lang):
        if sec["key"] == "general":
            continue
        lines += [f"## {sec['title']}", "", f"| {L('Feld', 'Field')} | {L('Wert', 'Value')} |", "|---|---|"]
        for f in sec["fields"]:
            if f.get("type") == "table":
                shown = "; ".join(" / ".join(v for v in r.values() if v) for r in f.get("rows") or [])
            else:
                shown = f.get("display") or f["value"]
            val = shown.replace("|", "\\|").replace("\n", " ")
            label = f"{f['group']} – {f['label']}" if f.get("group") else f["label"]
            lines.append(f"| {label} | {val[:1500]} |")
        lines.append("")
    lines += ["---", L("_KI-gestützter Entwurf. Freigabe im Vier-Augen-Prinzip erforderlich (PRRC, Art. 15 MDR)._",
                       "_AI-assisted draft. Four-eyes approval required (PRRC, Art. 15 MDR)._")]
    return "\n".join(lines)


def render_html(markdown: str) -> str:
    """Minimal Markdown → HTML for the report preview (tables/headings only, no external dependency)."""
    import html as _h

    out, in_table = [], False
    for line in markdown.splitlines():
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if set("".join(cells)) <= {"-"}:
                continue
            if not in_table:
                out.append("<table>")
                in_table = True
            out.append("<tr>" + "".join(f"<td>{_h.escape(c)}</td>" for c in cells) + "</tr>")
            continue
        if in_table:
            out.append("</table>")
            in_table = False
        if line.startswith("## "):
            out.append(f"<h2>{_h.escape(line[3:])}</h2>")
        elif line.startswith("# "):
            out.append(f"<h1>{_h.escape(line[2:])}</h1>")
        elif line.strip() == "---":
            out.append("<hr/>")
        elif line.strip():
            out.append(f"<p>{_h.escape(line).replace('**', '')}</p>")
    if in_table:
        out.append("</table>")
    return "<html><body>" + "\n".join(out) + "</body></html>"


def to_date(v: Any, default: date) -> date:
    if not v:
        return default
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v)[:10])
