"""AGENT_PROVIDER=mock – deterministic, rule/keyword-based agents (DE/EN) so the full demo runs offline.

The logic mirrors the Foundry agents' output contract (see /foundry/agents/*.yaml) so both providers are interchangeable.
"""
from __future__ import annotations

import hashlib
import re
from datetime import date, datetime, timezone
from typing import Any

from .. import rules, stats
from ..config import get_settings
from ..i18n import L, normalize, system_agent_language
from .base import AGENT_VERSIONS, AgentRun, Timer, prompt_hash
from . import consensus, rationale
from .pii import redact
from .profiles import model_profile

PROVIDER = "mock"
MODEL = "deterministic-rules"

SOURCES = ("HOSPITAL", "LITERATURE", "AUTHORITY", "EUDAMED", "QUALITY_TEST", "PATIENT", "SOCIAL_MEDIA")
NON_INDIVIDUAL_SOURCES = ("LITERATURE", "AUTHORITY", "QUALITY_TEST")
# Eval2 §5 (M2): a publication describing one patient (case report) is an individual incident and is checked for
# reportability; aggregate literature (registry, cohort, review) stays signal-evaluation input. Strong markers decide on
# their own, weak markers only without a population marker. "case reports" (plural) is deliberately not a marker.
SINGLE_PATIENT_STRONG = [r"\bcase report\b", r"\bfallbericht\b", r"\bkasuistik\b", r"\bcase presentation\b",
                         r"\bpublication type case reports\b", r"\bpublikationstyp case reports\b"]
SINGLE_PATIENT_WEAK = [r"\bwe (?:report|describe|present) (?:a|an|the|one)\b", r"\bwir berichten (?:über|von) (?:eine|einen|ein)\b",
                       r"\ban? \d{1,3}[- ]years?[- ]old\b", r"\b\d{1,3}-?jährige[nr]?\b", r"\bsingle[- ]patient\b",
                       r"\bone patient\b", r"\beinzelfall\b"]
POPULATION_MARKERS = [r"\bn\s?=\s?\d", r"\bregist(?:er|ry|ries)", r"\bcohort", r"\bkohorte", r"\bmeta-?analys",
                      r"\bsystematic review", r"\brevisions?rate", r"\brevision rates?\b", r"\bcase series\b", r"\bfallserie",
                      r"\b\d[\d.,]*\s+(?:patients|patienten|implants|implantate)\b", r"\brandomi[sz]ed\b", r"\baggregate"]


def single_patient_publication(text: str) -> str | None:
    """Matched marker if a publication describes a single patient (case report), else None."""
    strong = _find(SINGLE_PATIENT_STRONG, text, negatable=False)
    if strong:
        return strong[0]
    weak = _find(SINGLE_PATIENT_WEAK, text, negatable=False)
    return weak[0] if weak and not _find(POPULATION_MARKERS, text, negatable=False) else None

_NEG = r"(?:kein|keine|keinen|ohne|no|not|without|nicht)\b[\w\s,-]{0,20}"

OUTCOME_KEYWORDS: dict[str, list[str]] = {
    "DEATH": [r"verstorben", r"verstarb", r"\btod\b", r"exitus", r"\bdied\b", r"\bdeath\b", r"\bfatal", r"letal"],
    "LIFE_THREATENING": [r"lebensbedrohlich", r"reanimation", r"reanimiert", r"life[- ]threatening", r"cardiac arrest",
                         r"kammerflimmern", r"ventricular fibrillation"],
    "SURGICAL_INTERVENTION": [r"re-?operation", r"revision(?!srate)", r"explant", r"reintervention", r"notfall-?pci",
                              r"\bpci\b", r"aggregatwechsel", r"device replacement", r"surgical", r"(?<!post)operativ",
                              r"klappenersatz", r"thrombektomie", r"re-?op\b"],
    "HOSPITALISATION": [r"stationär", r"hospitali[sz]", r"admitted", r"intensivstation", r"\bicu\b", r"notaufnahme"],
    "PERMANENT_IMPAIRMENT": [r"bleibende", r"dauerhafte schädigung", r"permanent (?:damage|impairment)"],
    "MEDICAL_INTERVENTION_TO_PREVENT": [r"\bthrombolyse", r"\blyse\b", r"antikoagulation eingeleitet", r"medikamentöse intervention zur vermeidung"],
}
NON_SERIOUS_HARM = [r"schmerz", r"\bpain\b", r"lockerung", r"loosening", r"beschwerden", r"discomfort", r"schwellung",
                    r"instabilitätsgefühl", r"migration"]

IMDRF_RULES: dict[str, list[tuple[str, str]]] = {
    "A": [(r"batterie|battery|frühentladung|depletion|erschöpf", "A070504"),
          (r"keine schockabgabe|schock nicht abgegeben|no shock|failure to deliver|therapie nicht", "A071301"),
          (r"oversensing|fehlwahrnehmung", "A070909"),
          (r"ermüdungsbruch|bruch|fraktur|fracture|gebrochen", "A040101"),
          (r"lockerung|loosening|gelockert", "A0103"), (r"migration", "A010402")],
    "E": [(r"thromb", "E0514"), (r"infarkt|infarction|stemi|nstemi", "E061202"),
          (r"tachykard|arrhythm|kammerflimmern|ventricular", "E0601"),
          (r"luxation|dislocation", "E1614"), (r"instabil", "E1615"),
          (r"osteolys", "E1627"), (r"schmerz|\bpain\b", "E2330")],
}
UNANTICIPATED = [r"unerwartet", r"unexpected", r"nicht in der ifu", r"not described in the ifu", r"unbekannter fehlermodus",
                 r"unknown failure mode"]
NOT_RELATED = [r"nicht produktbezogen", r"kein zusammenhang mit dem (?:implantat|produkt)", r"not (?:device[- ])?related",
               r"unrelated to the device", r"unabhängig vom implantat"]
SPHT_KEYWORDS = [r"mehrere patienten", r"multiple patients", r"gleiche charge", r"same lot", r"batch-wide"]

LOT_RE = re.compile(r"\b([A-Z]{2,4}-\d{4}-\d{2,4})\b")
UDI_RE = re.compile(r"(?:\(01\)|udi-?di[:\s]*)?\b(0\d{13})\b", re.I)
DATE_RE = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b|\b(\d{4})-(\d{2})-(\d{2})\b")
IMPLANT_DATE_RE = re.compile(r"(?:implantiert|implantation|implantiert am|implanted|eingesetzt)\D{0,25}?"
                             r"(\d{1,2}\.\d{1,2}\.\d{4}|\d{4}-\d{2}-\d{2})", re.I)
AGE_RE = re.compile(r"(\d{1,3})\s?-?(?:jährige|jähriger|jährigen|j\.|jahre alt|years? old|-year-old|year old|yo\b)", re.I)


def _find(patterns: list[str], text: str, negatable: bool = True) -> list[str]:
    hits = []
    for p in patterns:
        for mt in re.finditer(p, text, re.I):
            window = text[max(0, mt.start() - 30): mt.start()]
            if negatable and re.search(_NEG + r"$", window, re.I):
                continue
            hits.append(mt.group(0))
            break
    return hits


def _quote(text: str, term: str, width: int = 80) -> str:
    i = text.lower().find(term.lower())
    if i < 0:
        return term
    return text[max(0, i - width // 2): i + len(term) + width // 2].strip()


def _parse_date(text: str) -> str | None:
    mt = DATE_RE.search(text)
    if not mt:
        return None
    try:
        if mt.group(1):
            return date(int(mt.group(3)), int(mt.group(2)), int(mt.group(1))).isoformat()
        return date(int(mt.group(4)), int(mt.group(5)), int(mt.group(6))).isoformat()
    except ValueError:
        return None


def _first_sentence(text: str, patterns: list[str]) -> str | None:
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
        if any(re.search(p, sentence, re.I) for p in patterns):
            return sentence.strip()[:300]
    return None


def _field_evidence(raw: str, sig: dict, device: dict | None, udi: str | None, lot: str | None, event_date: str | None,
                    age, sex) -> dict[str, dict]:
    """Per-field value, confidence and supporting quote (same contract as the Foundry intake agent).
    Confidence: structured input 1.0, explicit pattern match 0.85, inferred 0.6, missing 0.0."""
    device_in, patient = sig.get("device") or {}, sig.get("patient") or {}

    def f(value, structured: bool, quote: str | None, conf: float) -> dict:
        if value in (None, ""):
            return {"value": None, "confidence": 0.0, "quote": None}
        return {"value": value, "confidence": 1.0 if structured else conf, "quote": None if structured else quote}

    udi_val = udi or (device and device.get("udi_di"))
    lot_val = lot or (device and device.get("lot_number"))
    implant = IMPLANT_DATE_RE.search(raw)
    implant_date = sig.get("implant_date") or (_parse_date(implant.group(1)) if implant else None)
    outcome, outcome_quote = None, None
    for key in ("DEATH", "LIFE_THREATENING", "PERMANENT_IMPAIRMENT", "SURGICAL_INTERVENTION", "HOSPITALISATION",
                "MEDICAL_INTERVENTION_TO_PREVENT"):
        hits = _find(OUTCOME_KEYWORDS[key], raw)
        if hits:
            outcome, outcome_quote = key, _quote(raw, hits[0])
            break
    harm_patterns = [p for v in OUTCOME_KEYWORDS.values() for p in v] + NON_SERIOUS_HARM + \
        [p for rules_ in IMDRF_RULES.values() for p, _ in rules_]
    event = _first_sentence(raw, harm_patterns)
    age_m, date_m = AGE_RE.search(raw), DATE_RE.search(raw)
    return {
        "udi_di": f(udi_val, bool(device_in.get("udi_di")), _quote(raw, udi) if udi else None, 0.85 if udi else 0.6),
        "lot_number": f(lot_val, bool(device_in.get("lot_number")), _quote(raw, lot) if lot else None, 0.85 if lot else 0.6),
        "implant_date": f(implant_date, bool(sig.get("implant_date")), implant.group(0) if implant else None, 0.85),
        "event_date": f(event_date, bool(sig.get("event_date")), _quote(raw, date_m.group(0)) if date_m else None, 0.6),
        "event_description": f(event or (raw.strip()[:300] or None), False, event or raw.strip()[:120], 0.6 if event else 0.3),
        "outcome": f(outcome, False, outcome_quote, 0.85),
        "patient_age": f(age, patient.get("age") is not None, age_m.group(0) if age_m else None, 0.85),
        "patient_sex": f(sex, bool(patient.get("sex")), None, 0.6),
    }


CU_FIELD_ALIASES = {"udiDi": "udi_di", "UDI_DI": "udi_di", "lotNumber": "lot_number", "implantDate": "implant_date",
                    "eventDate": "event_date", "eventDescription": "event_description", "patientAge": "patient_age",
                    "patientSex": "patient_sex"}


def _cu_fields(cu_fields: dict | None) -> dict[str, dict]:
    """Map Content Understanding analyzer fields ({valueString|valueDate|valueNumber, confidence}) to the intake schema."""
    out: dict[str, dict] = {}
    for name, v in (cu_fields or {}).items():
        key = CU_FIELD_ALIASES.get(name, name)
        if not isinstance(v, dict) or key not in ("udi_di", "lot_number", "implant_date", "event_date", "event_description",
                                                  "outcome", "patient_age", "patient_sex"):
            continue
        value = next((v[k] for k in ("valueString", "valueDate", "valueNumber", "valueInteger", "value") if v.get(k) is not None),
                     None)
        if value is not None:
            out[key] = {"value": value, "confidence": round(float(v.get("confidence") or 0.8), 2),
                        "quote": v.get("source")}
    return out


def _extraction_block(extraction_in: dict, fields: dict, model: str, model_version: str) -> dict:
    confs = {k: v["confidence"] for k, v in fields.items()}
    return {
        "method": extraction_in.get("method") or "llm",
        "documentKind": extraction_in.get("document_kind") or "text",
        "model": extraction_in.get("model") or model, "modelVersion": model_version,
        "analyzer": extraction_in.get("analyzer"), "analyzerVersion": extraction_in.get("analyzer_version"),
        "reason": extraction_in.get("reason"),
        "overallConfidence": round(sum(confs.values()) / len(confs), 2) if confs else 0.0,
        "fieldConfidences": confs,
    }


def _lang(ctx: dict) -> str:
    """Agent output language: ctx (injected by the pipeline) -> system setting/env -> en."""
    return normalize((ctx or {}).get("output_language")) or system_agent_language(None)


def _stats_ref(shared: dict | None) -> dict | None:
    """Compact reference to the pipeline's shared statistics snapshot (same numbers in agents 3 and 4)."""
    if not shared:
        return None
    return {"indicator": shared.get("indicator"), "computed_at": shared.get("computed_at"),
            "current_period": {k: v for k, v in (shared.get("current_period") or {}).items()},
            "baseline": shared.get("baseline"),
            "same_lot_90d": {k: v for k, v in (shared.get("same_lot_90d") or {}).items() if k != "signals"}}


def _run(name: str, started: Timer, output: dict, evidence: list | None = None, confidence: float | None = None,
         ruleset: str | None = None, profile: str | None = None) -> AgentRun:
    s = get_settings()
    prof = model_profile(profile or name)
    return AgentRun(agent_name=name, agent_version=AGENT_VERSIONS[name], provider=PROVIDER, model=MODEL,
                    model_version="mock-1", prompt_hash=prompt_hash(name), ruleset_version=ruleset,
                    kb_snapshot=s.kb_snapshot, output=output, evidence=evidence or [], confidence=confidence,
                    duration_ms=getattr(started, "ms", 0), deployment=prof.deployment, reasoning_effort=prof.reasoning_effort)


class MockProvider:
    name = PROVIDER

    # ------------------------------------------------------------------ 1. Signal intake & triage
    def intake(self, ctx: dict, tools) -> AgentRun:
        with Timer() as t:
            sig = ctx["signal"]
            raw = "\n".join(x for x in (sig.get("title"), sig.get("narrative"), sig.get("document_text")) if x)
            narrative, n_pii = redact(raw)
            device_in = sig.get("device") or {}
            patient = sig.get("patient") or {}
            source = (sig.get("source") or "").upper()
            if source not in SOURCES:
                low = raw.lower()
                source = ("LITERATURE" if "abstract" in low or "doi" in low else "SOCIAL_MEDIA" if "#" in raw
                          else "PATIENT" if "ich habe" in low else "HOSPITAL")
            lot_number = device_in.get("lot_number") or (LOT_RE.search(raw).group(1) if LOT_RE.search(raw) else None)
            udi = device_in.get("udi_di") or (UDI_RE.search(raw).group(1) if UDI_RE.search(raw) else None)
            device = tools.lookup_device(" ".join(filter(None, [device_in.get("trade_name"), raw])), udi, lot_number)
            # contradictory UDI-DI/lot -> lookup_device returns a conflict without device_id (fail-safe in the pipeline)
            assigned = device if device and device.get("device_id") else None
            event_date = sig.get("event_date") or _parse_date(raw)
            age = patient.get("age")
            if age is None and AGE_RE.search(raw):
                age = int(AGE_RE.search(raw).group(1))
            sex = patient.get("sex")
            if not sex:
                low = raw.lower()
                sex = "F" if re.search(r"patientin|weiblich|female|\bfrau\b|\bshe\b", low) else (
                    "M" if re.search(r"\bpatient\b|männlich|\bmale\b|\bherr\b|\bhe\b", low) else None)
            country = (sig.get("country") or "").upper() or None
            jurisdiction = rules.jurisdiction_for_country(country)
            if assigned and event_date:
                fp = f"{assigned['device_id']}|{event_date}|{age}|{sex}|{assigned.get('lot_number')}"
            else:
                fp = re.sub(r"\W+", " ", (narrative or "").lower()).strip()
            dedup_key = hashlib.sha256(fp.encode()).hexdigest()
            duplicate = tools.find_duplicate(dedup_key, {"device_id": assigned and assigned["device_id"], "event_date": event_date,
                                                          "patient_age": age, "patient_sex": sex, "narrative": narrative,
                                                          "signal_id": sig.get("signal_id")})
            found = [assigned is not None, bool(assigned and assigned.get("lot_number")), bool(event_date), age is not None, bool(sex)]
            extraction_in = sig.get("extraction") or {}
            fields = _field_evidence(raw, sig, device, udi, lot_number, event_date, age, sex)
            fields.update(_cu_fields(extraction_in.get("cu_fields")))
            manual = extraction_in.get("method") == "manual"
            if manual:
                fields = {k: {**v, "confidence": min(v["confidence"], 0.1)} for k, v in fields.items()}
            output = {
                "source": source,
                "redacted_narrative": narrative,
                "pii_redactions": n_pii,
                "extracted": {
                    "device_trade_name": device and device["trade_name"], "device_family": device and device["device_family"],
                    "udi_di": (assigned and assigned["udi_di"]) or udi,
                    "lot_number": (assigned and assigned.get("lot_number")) or lot_number,
                    "event_date": event_date, "patient_age": age, "patient_sex": sex, "country": country,
                },
                "device": device,
                "jurisdiction": jurisdiction,
                "dedup_key": dedup_key,
                "duplicate_of": duplicate,
                "extraction_confidence": 0.1 if manual else round(sum(found) / len(found), 2),
                "extracted_fields": fields,
                "extraction": _extraction_block(extraction_in, fields, MODEL, "mock-1"),
                "triage_priority": "HIGH" if _find(OUTCOME_KEYWORDS["DEATH"] + OUTCOME_KEYWORDS["LIFE_THREATENING"], raw) else "NORMAL",
            }
            evidence = [{"field": "device", "quote": _quote(raw, device["trade_name"]) if device and device.get("trade_name") else None,
                         "matched_by": device and device["matched_by"]}]
        return _run("signal_intake", t, output, evidence, output["extraction_confidence"])

    # ------------------------------------------------------------------ 2. Medical assessment
    def medical(self, ctx: dict, tools) -> AgentRun:
        with Timer() as t:
            lang = _lang(ctx)
            text = ctx.get("narrative") or ""
            source = ctx.get("source")
            device = ctx.get("device") or {}
            individual = source not in NON_INDIVIDUAL_SOURCES
            single = single_patient_publication(text) if source == "LITERATURE" else None
            individual = individual or bool(single)
            outcomes, evidence = [], []
            for outcome, pats in OUTCOME_KEYWORDS.items():
                hits = _find(pats, text)
                if hits:
                    outcomes.append(outcome)
                    evidence.append({"claim": outcome, "quote": _quote(text, hits[0]), "source": "signal narrative"})
            non_serious = _find(NON_SERIOUS_HARM, text)
            if not individual:
                outcomes = []  # population-level / lab information, no individual patient outcome
            harm = bool(outcomes) or bool(non_serious and individual)
            codes: dict[str, list[str]] = {"A": [], "E": [], "F": []}
            for annex in ("A", "E"):
                for pat, code in IMDRF_RULES[annex]:
                    if re.search(pat, text, re.I) and code not in codes[annex]:
                        codes[annex].append(code)
            not_related = bool(_find(NOT_RELATED, text, negatable=False))
            if not codes["A"]:
                codes["A"] = ["A26"] if not device else (["A24"] if harm else ["A26"])
            if not codes["E"]:
                codes["E"] = ["E2401"]
            if "DEATH" in outcomes:
                codes["F"].append("F29" if not_related else "F02")
            if "LIFE_THREATENING" in outcomes:
                codes["F"].append("F12")
            if "SURGICAL_INTERVENTION" in outcomes:
                codes["F"].append("F19")
            if "HOSPITALISATION" in outcomes:
                codes["F"].append("F08")
            if not codes["F"]:
                codes["F"] = ["F11"] if harm else ["F24"]
            family = device.get("device_family")
            hazard = None
            for c in codes["A"] + codes["E"]:
                hazard = hazard or (family and tools.risk_management_hazard(family, c))
            if not device:
                device_related, causality = None, "INSUFFICIENT_INFORMATION"
            elif not_related:
                device_related, causality = False, "NOT_RELATED"
            elif source == "QUALITY_TEST" or (codes["A"][0] not in ("A24", "A26") and individual):
                device_related, causality = True, "PROBABLE"
            else:
                device_related, causality = True, "POSSIBLE"
            unanticipated = bool(_find(UNANTICIPATED, text)) or (bool(outcomes) and hazard is None and device_related is not False)
            missing = []
            ext = ctx.get("extracted") or {}
            for key, label in (("lot_number", L(lang, "Lot/Seriennummer", "Lot/serial number")),
                               ("event_date", L(lang, "Ereignisdatum", "Event date")),
                               ("patient_age", L(lang, "Patientenalter", "Patient age")),
                               ("patient_sex", L(lang, "Geschlecht", "Sex"))):
                if individual and not ext.get(key):
                    missing.append(label)
            if not device:
                missing.insert(0, L(lang, "Produktidentifikation (UDI-DI / Handelsname)",
                                    "Device identification (UDI-DI / trade name)"))
            if individual and not harm:
                missing.append(L(lang, "Klinischer Verlauf / Outcome", "Clinical course / outcome"))
            severity = ("DEATH" if "DEATH" in outcomes else "SERIOUS" if outcomes else "NON_SERIOUS" if harm else "NONE")
            outcome_txt = f"{' (' + ', '.join(outcomes) + ')' if outcomes else ''}"
            imdrf_txt = f"IMDRF A={codes['A']} E={codes['E']} F={codes['F']}."
            summary = L(lang,
                        f"{'Schwerwiegendes' if outcomes else 'Nicht schwerwiegendes' if harm else 'Kein'} Ereignis"
                        f"{outcome_txt}; Kausalität {causality} (MDCG 2023-3); {imdrf_txt}",
                        f"{'Serious' if outcomes else 'Non-serious' if harm else 'No'} event"
                        f"{outcome_txt}; causality {causality} (MDCG 2023-3); {imdrf_txt}")
            output = {
                "individual_incident": individual,
                "harm_present": harm,
                "outcomes": outcomes,
                "severity": severity,
                "is_serious": rules.is_serious(outcomes),
                "unanticipated": unanticipated,
                "expected_side_effect": bool(hazard and hazard.get("expected_side_effect")) and not outcomes,
                "device_related": device_related,
                "causality": causality,
                "imdrf": codes,
                "primary_imdrf_code": codes["A"][0] if codes["A"][0] not in ("A24", "A26") else codes["E"][0],
                "risk_management_reference": hazard,
                "missing_information": missing,
                "information_sufficient": bool(device) and len(text) > 60,
                "spht_indicators": _find(SPHT_KEYWORDS, text),
                "spht_review_notes": ([L(lang, f"Keine Hinweise auf mehrere Patienten oder Chargenhäufung im Signal; "
                                               f"Häufung in Lot {device.get('lot_number')} über den Korrelationsagenten prüfen.",
                                         f"No indication of multiple patients or a lot cluster in the signal; check for "
                                         f"clustering in lot {device.get('lot_number')} via the correlation agent.")]
                                      if rules.is_serious(outcomes) and device and device.get("lot_number")
                                      and not _find(SPHT_KEYWORDS, text) else []),
                "summary": summary,
            }
            output["reportability_tendency"] = consensus.reportability_tendency(output)
            output["implied_category"] = consensus.implied_category(output)
            output["rationale"], output["rationale_sections"] = rationale.build(ctx, output, tools, evidence, lang=lang)
            output["rationale_origin"] = "deterministic"
            if single:  # recorded with the run, not as a clinical-course item of the rationale
                evidence.append({"claim": "SINGLE_PATIENT_PUBLICATION", "quote": _quote(text, single), "source": "signal narrative"})
            conf = 0.9 if device and (outcomes or non_serious) else 0.6 if device else 0.3
        return _run("medical_assessment", t, output, evidence, conf, rules.ruleset_version())

    # ------------------------------------------------------------------ 2b. Medical verifier (independent second opinion)
    def medical_verifier(self, ctx: dict, tools) -> AgentRun:
        """Independent re-assessment of the same input (no access to the primary result). The mock re-uses the keyword
        logic but applies the stricter MDCG 2023-3 exclusion standard: a periprosthetic infection or an explicit
        "not related" statement without root-cause evidence does not exclude a device contribution (demo dissent S12).
        The re-used keyword logic only sees the verifier's tools (no similar signals / statistics)."""
        from .tools import restricted_tools

        with Timer() as t:
            lang = _lang(ctx)
            base = self.medical(ctx, restricted_tools("medical_verifier", tools)).output
            text = (ctx.get("narrative") or "").lower()
            out = {k: base.get(k) for k in ("individual_incident", "harm_present", "outcomes", "severity", "is_serious",
                                             "unanticipated", "expected_side_effect", "device_related", "causality",
                                             "information_sufficient")}
            out["imdrf"] = {a: list(v) for a, v in (base.get("imdrf") or {}).items()}
            notes = []
            if base.get("causality") == "NOT_RELATED" and re.search(r"infekt|infection", text):
                out["device_related"], out["causality"] = True, "POSSIBLE"
                notes.append(L(lang,
                               "Periprothetische Infektion: Produktbeitrag (Oberfläche, Sterilität, Verpackung) ist ohne "
                               "Ursachenanalyse nicht ausgeschlossen – MDCG 2023-3 verlangt belastbare Evidenz für "
                               "'nicht produktbezogen'. Kausalität daher POSSIBLE; Lot-/Sterilisationsunterlagen prüfen.",
                               "Periprosthetic infection: a device contribution (surface, sterility, packaging) is not "
                               "excluded without a root-cause analysis – MDCG 2023-3 requires robust evidence for "
                               "'not device-related'. Causality therefore POSSIBLE; review lot/sterilisation records."))
            out["reportability_tendency"] = consensus.reportability_tendency(out)
            out["implied_category"] = consensus.implied_category(out)
            out["notes"] = notes or [L(lang, "Zweitmeinung stimmt mit der regelbasierten Einordnung überein.",
                                       "Second opinion agrees with the rule-based classification.")]
        return _run("medical_verifier", t, out, [{"note": n} for n in notes], 0.8, rules.ruleset_version())

    # ------------------------------------------------------------------ 2c. Precedent reconciliation (stage 2)
    def medical_reconciliation(self, ctx: dict, tools) -> AgentRun:
        """Deterministic stage 2: one difference analysis per precedent; a change is proposed only for a precedent
        without any relevant difference whose reviewer-final causality is stronger (within the related range).
        ``ctx["simulate_anchoring"]`` (tests/evaluation) proposes blind adoption to exercise the guard."""
        order = ("POSSIBLE", "PROBABLE", "CAUSAL")
        with Timer() as t:
            lang = _lang(ctx)
            stage1 = ctx.get("stage1") or {}
            analysis, changes = [], []
            for p in ctx.get("precedents") or []:
                d = p.get("differences_to_current_case") or {}
                final = p.get("reviewer_final") or {}
                relevant = [k for k in ("outcome", "failure_mechanism", "product") if d.get(k)]
                changes_result = False
                if ctx.get("simulate_anchoring") and final.get("causality") and final["causality"] != stage1.get("causality"):
                    changes.append({"field": "causality", "value": final["causality"], "precedent_id": p["precedent_id"],
                                    "justification": L(lang, "Ähnlicher Fall wurde vom Reviewer so bewertet (Simulation Anchoring).",
                                                       "A similar case was assessed this way by the reviewer (anchoring simulation).")})
                elif not relevant and final.get("causality") in order and stage1.get("causality") in order \
                        and order.index(final["causality"]) > order.index(stage1["causality"]):
                    changes_result = True
                    changes.append({"field": "causality", "value": final["causality"], "precedent_id": p["precedent_id"],
                                    "justification": L(lang,
                                                       "Gleicher Fehlermechanismus, gleiches Outcome und gleiches Produkt; "
                                                       "der Reviewer hat die Kausalität dort nach Ursachenanalyse höher "
                                                       "eingestuft – der Befund ist auf diesen Fall übertragbar.",
                                                       "Same failure mechanism, same outcome and same product; the reviewer "
                                                       "rated causality higher there after root-cause analysis – the finding "
                                                       "is transferable to this case.")})
                analysis.append({"precedent_id": p["precedent_id"],
                                 "differences": {k: {"differs": bool(v)} for k, v in d.items()},
                                 "changes_result": changes_result,
                                 "note": (L(lang, "Relevante Unterschiede (" + ", ".join(relevant) + ") – Präzedenzfall nicht übertragbar.",
                                            "Relevant differences (" + ", ".join(relevant) + ") – precedent not transferable.")
                                          if relevant else L(lang, "Keine relevanten Unterschiede.", "No relevant differences."))})
            out = {"analysis": analysis, "proposed_changes": changes,
                   "summary": L(lang, "Stufe 1 bestätigt.", "Stage 1 confirmed.") if not changes
                   else L(lang, "Anpassung der Kausalität vorgeschlagen.", "Causality adjustment proposed.")}
        return _run("medical_reconciliation", t, out, [{"precedent_id": a["precedent_id"]} for a in analysis], 0.8)

    # ------------------------------------------------------------------ 3. Correlation & signal detection
    def correlation(self, ctx: dict, tools) -> AgentRun:
        with Timer() as t:
            lang = _lang(ctx)
            device = ctx.get("device") or {}
            med = ctx.get("medical") or {}
            codes = (med.get("imdrf") or {}).get("A", []) + (med.get("imdrf") or {}).get("E", [])
            similar = tools.find_similar({"device_family": device.get("device_family"), "lot_id": device.get("lot_id"),
                                          "imdrf_codes": codes, "text": ctx.get("narrative"),
                                          "exclude_signal_id": ctx.get("signal_id")}) if device else []
            shared = ctx.get("shared_statistics") or {}
            if "same_lot_90d" in shared:  # one source of counts for agents 3 and 4
                same_lot = shared["same_lot_90d"]["signals"]
            else:
                same_lot = tools.same_lot_signals(device.get("lot_id"), 90, ctx.get("signal_id")) if device else []
            primary_a = (med.get("imdrf") or {}).get("A", [None])[0]
            cluster = [s for s in same_lot if not s["historical"] and s["source"] != "QUALITY_TEST"
                       and primary_a not in (None, "A24", "A26") and s["imdrf_code"] == primary_a]
            quality = [s for s in same_lot if s["source"] == "QUALITY_TEST"]
            field_serious_same_lot = [s for s in same_lot if s["source"] != "QUALITY_TEST" and s["is_serious"]]
            lit = [s for s in similar if s["source"] in ("LITERATURE", "AUTHORITY")]
            notifications = []
            if len(cluster) + 1 >= 2:
                notifications.append(L(lang, f"Häufung: {len(cluster) + 1} Meldungen gleicher Fehlermodus ({primary_a}) im selben Lot "
                                             f"{device.get('lot_number')} innerhalb von 90 Tagen",
                                       f"Cluster: {len(cluster) + 1} reports with the same failure mode ({primary_a}) in the same lot "
                                       f"{device.get('lot_number')} within 90 days"))
            if quality and ctx.get("source") != "QUALITY_TEST":
                notifications.append(L(lang, f"Interner QS-Befund zum selben Lot {device.get('lot_number')} vorhanden",
                                       f"Internal QA finding for the same lot {device.get('lot_number')} on file"))
            if ctx.get("source") == "QUALITY_TEST" and field_serious_same_lot:
                notifications.append(L(lang, f"QS-Befund korreliert mit {len(field_serious_same_lot)} schwerwiegender Feldmeldung(en) im Lot {device.get('lot_number')}",
                                       f"QA finding correlates with {len(field_serious_same_lot)} serious field report(s) in lot {device.get('lot_number')}"))
            technical = tools.technical_correlation(device, med, ctx.get("narrative"), ctx.get("source"), lang=lang) if device else None
            if technical and technical.get("findings"):
                notifications.append(L(lang, f"Technische Korrelation ({technical['attribution']}): {technical['summary']}",
                                       f"Technical correlation ({technical['attribution']}): {technical['summary']}"))
            output = {
                "similar_signals": similar,
                "same_lot_signals": same_lot,
                "same_lot_cluster_size": len(cluster) + 1 if cluster else (1 if device.get("lot_id") else 0),
                "cluster_signal_ids": [s["signal_id"] for s in cluster],
                "quality_findings": quality,
                "field_reports_same_lot_serious": field_serious_same_lot,
                "literature_and_authority": lit,
                "notifications": notifications,
                "technical_correlation": technical,
                "search_backend": {"ai_search": "ai-search-candidates + backend scoring (index historical-signals, live)",
                                   "sql_fallback": "sql-hybrid (index unavailable, fallback)"}.get(
                    getattr(tools, "last_similar_source", "sql"), "sql-hybrid (same scoring as index historical-signals)"),
                "shared_statistics_ref": _stats_ref(shared),
            }
            evidence = [{"signal_id": s["signal_id"], "external_ref": s["external_ref"], "similarity": s["similarity"],
                         "reasons": s["reasons"]} for s in similar[:5]]
            evidence += [{"technical_document": c["docNo"], "title": c["title"], "detail": c.get("detail")}
                         for c in (technical or {}).get("citations", [])]
        return _run("correlation", t, output, evidence, 0.8 if similar else 0.5)

    # ------------------------------------------------------------------ 4. Risk & criticality
    def risk(self, ctx: dict, tools) -> AgentRun:
        with Timer() as t:
            lang = _lang(ctx)
            device = ctx.get("device") or {}
            med = ctx.get("medical") or {}
            corr = ctx.get("correlation") or {}
            jurisdiction = ctx.get("jurisdiction") or "EU"
            family = device.get("device_family")
            code = med.get("primary_imdrf_code")
            statistics = None
            shared = ctx.get("shared_statistics")
            if shared is not None:
                statistics = shared.get("statistics")
            elif family:
                series = tools.event_series(family, code if code and not code.startswith(("E24", "A26")) else None, None,
                                            use_fabric=False)
                if any(p["exposure"] for p in series):
                    statistics = stats.evaluate_indicator(f"{family}/{code or 'ALL'}", "POISSON", 0.05, series).as_dict()
            fsca_indication = bool(ctx.get("source") == "QUALITY_TEST" and corr.get("field_reports_same_lot_serious"))
            rule_result = rules.classify(
                jurisdiction=jurisdiction,
                device_related=med.get("device_related"),
                outcomes=med.get("outcomes") or [],
                unanticipated=bool(med.get("unanticipated")),
                expected_side_effect=bool(med.get("expected_side_effect")),
                same_lot_cluster=int(corr.get("same_lot_cluster_size") or 0) if med.get("is_serious") else 0,
                spht_indicators=med.get("spht_indicators") if med.get("is_serious") else [],
                spht_review_notes=med.get("spht_review_notes") or [],
                trend_breach=bool(ctx.get("trend_breach")),
                information_sufficient=bool(med.get("information_sufficient")),
                individual_incident=bool(med.get("individual_incident", True)),
                fsca_indication=fsca_indication,
                therapy_loss_active_implant=bool(med.get("loss_of_therapy_active_implant")),
            )
            # conservative resolution: rule pack vs. agent 2 (medical) vs. agent 4 (risk LLM opinion, Foundry only)
            # + released learned rules (learning loop; may only tighten)
            from ..learning import overlay

            learned = overlay.learned_candidates({
                "device_family": family, "jurisdiction": jurisdiction, "outcomes": med.get("outcomes") or [],
                "imdrf_codes": [c for a in ("A", "E", "F") for c in (med.get("imdrf") or {}).get(a) or []],
                "category": rule_result["category"], "device_related": med.get("device_related"),
                "loss_of_therapy": med.get("loss_of_therapy_active_implant")})
            criticality, resolution = consensus.resolve_conservative(
                jurisdiction, rule_result, {"medical_agent": med.get("implied_category") or consensus.implied_category(med),
                                            "risk_agent": ctx.get("risk_agent_category"), **learned}, lang=lang)
            if overlay.ruleset_suffix():
                criticality["ruleset_version"] = f"{criticality['ruleset_version']}{overlay.ruleset_suffix()}"
                resolution["learned_rules"] = sorted(learned)
            awareness = ctx.get("awareness_date")
            due = None
            if criticality["deadline_key"] and awareness:
                due, _ = rules.deadline_for(jurisdiction, criticality["deadline_key"], datetime.fromisoformat(awareness))
            risk_level = ("HIGH" if criticality["category"] in ("SPHT", "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION")
                          else "MEDIUM" if criticality["reportable"] or (statistics and statistics["p_value"] is not None and statistics["p_value"] < 0.05)
                          else "LOW")
            rationale = list(criticality["reasons"])
            if statistics:
                rationale.append(L(
                    lang,
                    f"Rate aktuelles Quartal {statistics['current_rate_per_1000']}/1000 (95%-KI {statistics['ci_low']}–{statistics['ci_high']}) "
                    f"vs. Baseline {statistics['baseline_rate_per_1000']}/1000; Poisson p={statistics['p_value']}",
                    f"Current-quarter rate {statistics['current_rate_per_1000']}/1000 (95% CI {statistics['ci_low']}–{statistics['ci_high']}) "
                    f"vs. baseline {statistics['baseline_rate_per_1000']}/1000; Poisson p={statistics['p_value']}"))
            rm = med.get("risk_management_reference")
            if isinstance(rm, dict) and rm:
                # LLM outputs (Foundry) may use a different shape than the deterministic risk file entry
                rate = rm.get("documented_rate_per_1000_quarter")
                rationale.append(L(lang, "Risikomanagementakte", "Risk management file")
                                 + f" {rm.get('hazard_id', '?')} ({rm.get('hazard') or rm.get('title') or '–'})"
                                 + ((L(lang, f", dokumentierte Rate {rate}/1000/Quartal", f", documented rate {rate}/1000/quarter"))
                                    if rate is not None else "") + " – Annex I 3(e)")
            elif isinstance(rm, str) and rm:
                rationale.append(L(lang, "Risikomanagementakte", "Risk management file") + f": {rm} – Annex I 3(e)")
            if criticality.get("spht_review_notes"):
                rationale.append(L(lang, "SPHT-Prüfhinweise (kein positiver Beleg, lösen SPHT nicht aus): ",
                                   "SPHT review notes (no positive evidence, do not trigger SPHT): ")
                                 + " | ".join(criticality["spht_review_notes"]))
            tech = corr.get("technical_correlation") or {}
            if tech.get("findings"):
                docs = ", ".join(c["docNo"] for c in tech.get("citations", [])[:5])
                rationale.append(L(lang, f"Technische Korrelation (Produktdatenbank, Zuordnung {tech['attribution']}): {tech['summary']}",
                                   f"Technical correlation (product database, attribution {tech['attribution']}): {tech['summary']}")
                                 + ((L(lang, f" Quellen: {docs}.", f" Sources: {docs}.")) if docs else "")
                                 + (L(lang, " Lot-bezogene Ursache plausibel – FSCA-Prüfung der betroffenen Lose empfohlen.",
                                      " Lot-related cause plausible – FSCA review of the affected lots recommended.")
                                    if tech["attribution"] == "LOT" and criticality["reportable"] else ""))
            output = {
                "proposal": {**{k: criticality[k] for k in ("category", "is_serious", "reportable", "spht", "trend_relevant",
                                                            "fsca_review_recommended", "report_type", "deadline_key",
                                                            "deadline_days", "legal_basis", "channel", "form")},
                             "spht_indicators": criticality.get("spht_indicators") or [],
                             "spht_review_notes": criticality.get("spht_review_notes") or [],
                             "jurisdiction": jurisdiction, "deadline_due_at": due.isoformat() if due else None},
                "risk_level": risk_level,
                "statistics": statistics,
                "shared_statistics_ref": _stats_ref(shared),
                "resolution": resolution,
                "pms_plan_version": get_settings().pms_plan_version,
                "rationale": rationale,
                "disclaimer": L(lang, "KI-Vorschlag – Entscheidung durch Medical Reviewer und RA Reviewer (menschliche Freigabe).",
                                "AI proposal – decision by Medical Reviewer and RA Reviewer (human approval)."),
            }
        return _run("risk_criticality", t, output, [{"rule": r} for r in criticality["reasons"]], 0.85, criticality["ruleset_version"])

    # ------------------------------------------------------------------ 5. Regulatory reporting (narrative drafting)
    def reporting(self, ctx: dict, tools) -> AgentRun:
        with Timer() as t:
            lang = _lang(ctx)
            rt = ctx.get("report_type")
            case = ctx.get("case") or {}
            out: dict[str, Any] = {}
            if rt in ("MIR_INITIAL", "MIR_FOLLOWUP", "MIR_FINAL", "FSCA"):
                event = (case.get('event_description') or '')[:160]
                out["manufacturer_preliminary_analysis"] = L(
                    lang,
                    f"Vorläufige Analyse des Herstellers: Das Ereignis ({event}) wird untersucht. "
                    f"Produkt {case.get('device_trade_name')}, Lot {case.get('lot_number') or 'unbekannt'}. "
                    "Rückstellmuster und DHR werden geprüft; Ergebnis im Follow-up/Final Report.",
                    f"Manufacturer's preliminary analysis: the event ({event}) is under investigation. "
                    f"Device {case.get('device_trade_name')}, lot {case.get('lot_number') or 'unknown'}. "
                    "Retained samples and DHR are being reviewed; results in the follow-up/final report.")
                out["initial_actions"] = L(lang, "Untersuchung eingeleitet; Bewertung der Lot-Historie und Reklamationsdaten; Prüfung Bedarf FSCA.",
                                           "Investigation initiated; review of lot history and complaint data; assessment of FSCA need.")
            elif rt == "TREND":
                out["trend_narrative"] = L(lang,
                                           "Statistisch signifikanter Anstieg gegenüber der im PMS-Plan festgelegten Baseline. "
                                           "Ursachenanalyse (CAPA) eingeleitet; Bewertung des Nutzen-Risiko-Verhältnisses folgt.",
                                           "Statistically significant increase over the baseline defined in the PMS plan. "
                                           "Root-cause analysis (CAPA) initiated; benefit-risk assessment to follow.")
            elif rt == "PSUR":
                out["benefit_risk_conclusion"] = L(
                    lang,
                    "ENTWURF (KI): Auf Basis der ausgewerteten PMS-Daten im Berichtszeitraum bleibt das Nutzen-Risiko-Verhältnis "
                    "positiv. Beobachtete Raten liegen – mit Ausnahme der gekennzeichneten Trendsignale – im Bereich der in der "
                    "Risikomanagementakte dokumentierten Raten. Freigabe durch PRRC erforderlich.",
                    "DRAFT (AI): Based on the PMS data evaluated in the reporting period, the benefit-risk ratio remains "
                    "positive. Observed rates are – except for the flagged trend signals – within the rates documented in the "
                    "risk management file. Approval by the PRRC required.")
            elif rt == "PSR":
                out["psr_narrative"] = L(lang, "Periodische Sammelmeldung gleichartiger, gut bekannter Vorkommnisse gemäß Vereinbarung mit der Behörde.",
                                         "Periodic summary report of similar, well-known incidents as agreed with the competent authority.")
        return _run("regulatory_reporting", t, out, [], 0.7, rules.ruleset_version([ctx.get("jurisdiction") or "EU"]),
                    profile="regulatory_reporting_psur" if rt == "PSUR" else None)
