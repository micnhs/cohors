"""Canonical JSON (concept section 5) -> pms-pilot-v0 report XML (MIR, FSCA/FSN, Trend, PSR, PSUR)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from lxml import etree

from . import common as c
from .common import MappingError, first, text
from .validation import validate

REPORT_TYPES = ("MIR_INITIAL", "MIR_FOLLOWUP", "MIR_FINAL", "FSCA", "TREND", "PSR", "PSUR")
SRN_RE = re.compile(r"^[A-Z]{2}-(MF|AR|IM|PR|SP)-\d{9}$")
IMDRF_RE = re.compile(r"^[A-G]\d{2,6}$")
# MHRA fallback codes when no specific IMDRF code is available (GB MIR 7.2.1 requires Annex A-G)
GB_IMDRF_FALLBACKS = {"A": "A27", "B": "B21", "C": "C22", "D": "D15", "E": "E2401", "F": "F24", "G": "G07001"}
SERIOUSNESS = ("DEATH", "SERIOUS_DETERIORATION", "SERIOUS_PUBLIC_HEALTH_THREAT", "OTHER_SERIOUS", "NON_SERIOUS")
SERIOUSNESS_ALIASES = {
    "SPHT": "SERIOUS_PUBLIC_HEALTH_THREAT",
    "SERIOUS_PUBLIC_HEALTH": "SERIOUS_PUBLIC_HEALTH_THREAT",
    "PUBLIC_HEALTH_THREAT": "SERIOUS_PUBLIC_HEALTH_THREAT",
    "UNEXPECTED_SERIOUS_DETERIORATION": "SERIOUS_DETERIORATION",
    "SERIOUS_DETERIORATION_IN_HEALTH": "SERIOUS_DETERIORATION",
    "SERIOUS": "OTHER_SERIOUS",
    "SERIOUS_INCIDENT": "OTHER_SERIOUS",
    "OTHER": "OTHER_SERIOUS",
    "NOT_SERIOUS": "NON_SERIOUS",
    "NONSERIOUS": "NON_SERIOUS",
}
CAUSALITY = ("NOT_RELATED", "POSSIBLE", "PROBABLE", "CAUSAL_RELATIONSHIP", "UNDER_INVESTIGATION")
CAUSALITY_ALIASES = {"UNRELATED": "NOT_RELATED", "CAUSAL": "CAUSAL_RELATIONSHIP", "CAUSAL_RELATION": "CAUSAL_RELATIONSHIP", "UNKNOWN": "UNDER_INVESTIGATION", "UNCLASSIFIABLE": "UNDER_INVESTIGATION"}
FSCA_ACTIONS = ("RECALL", "DEVICE_MODIFICATION", "DEVICE_EXCHANGE", "DEVICE_DESTRUCTION", "RETROFIT", "ADVICE_ON_USE", "PATIENT_FOLLOW_UP", "OTHER")
FSCA_ALIASES = {"MODIFICATION": "DEVICE_MODIFICATION", "EXCHANGE": "DEVICE_EXCHANGE", "ADVICE": "ADVICE_ON_USE", "SOFTWARE_UPDATE": "DEVICE_MODIFICATION", "FOLLOW_UP": "PATIENT_FOLLOW_UP"}
RECIPIENT = {"IE": "HPRA", "GB": "MHRA", "NI": "MHRA"}


@dataclass
class MappingContext:
    report_type: str
    jurisdiction: str
    channel: str
    correlation_id: str | None = None
    default_manufacturer: dict[str, Any] = field(default_factory=dict)
    today: str = field(default_factory=lambda: datetime.now(UTC).date().isoformat())

    @property
    def gb_form(self) -> bool:
        return self.jurisdiction == "GB" and self.channel == "MHRA_MORE"


@dataclass
class MappingResult:
    xml: bytes
    root: str
    entity_type: str
    entity_id: str
    report_version: int
    service_id: str
    service_operation: str
    form_variant: str | None
    manufacturer_srn: str | None
    devices: list[dict[str, Any]]
    certificate_number: str | None = None
    warnings: list[str] = field(default_factory=list)
    # set when an approved incomplete initial/follow-up MIR is accepted (Art. 87(6) MDR): the missing fields
    incomplete_fields: list[str] | None = None


# ----------------------------------------------------------------------------- building blocks


def _actor(parent: etree._Element, tag: str, data: dict | None, role: str) -> None:
    data = data or {}
    node = etree.SubElement(parent, c.q(tag))
    code = first(data, "srn", "actorCode", "code", "number")
    name = first(data, "name", "legalName")
    if not name:
        raise MappingError(f"{tag}.name is required", field=f"{tag}.name")
    if code and SRN_RE.match(str(code)):
        text(node, "srn", code)
    else:
        text(node, "actorCode", code)
    text(node, "role", first(data, "role", default=role) if first(data, "role") in ("MF", "AR", "IM", "PR", "NB", "UKRP") else role)
    text(node, "name", name)
    address = data.get("address") if isinstance(data.get("address"), dict) else {}
    ctry = c.country(first(address, "country") or first(data, "country"))
    if ctry:
        a = etree.SubElement(node, c.q("address"))
        text(a, "street", first(address, "street", "line1"))
        text(a, "city", first(address, "city"))
        text(a, "postalCode", first(address, "postalCode", "zip"))
        text(a, "country", ctry)
    text(node, "email", first(data, "email"))


def _device(parent: etree._Element, tag: str, d: dict, ctx: MappingContext, warnings: list[str], lot: str | None = None,
            allow_unidentified: bool = False) -> dict:
    node = etree.SubElement(parent, c.q(tag))
    basic = first(d, "basicUdiDi", "basicUdi")
    udi = first(d, "udiDi", "udi", "primaryDi")
    eudamed_di = first(d, "eudamedDi", "eudamedId")
    legacy = bool(first(d, "legacy", "legacyDevice", "legacyFlag", default=False))
    trade = first(d, "tradeName", "name", "deviceName")
    identified = bool(basic or udi or eudamed_di)
    if not identified:
        if not allow_unidentified:
            raise MappingError("device requires basicUdiDi, udiDi or eudamedDi (MIR 7.3.1 section 2)", field="device.basicUdiDi")
        warnings.append("device not identified yet (no Basic UDI-DI, UDI-DI or EUDAMED DI) - approved incomplete report "
                        "(Art. 87(6) MDR); the identification is due with the follow-up or final report")
    if not trade:
        if basic or udi:
            trade = basic or udi
            warnings.append(f"device tradeName missing; identifier {trade} used instead")
        elif not allow_unidentified:
            raise MappingError("device.tradeName is required", field="device.tradeName")
    text(node, "basicUdiDi", basic)
    text(node, "udiDi", udi)
    if not ctx.gb_form:
        text(node, "eudamedDi", eudamed_di)
    issuing = (first(d, "udiIssuingEntity", "issuingEntity") or ("GS1" if udi else None))
    text(node, "udiIssuingEntity", str(issuing).upper() if issuing and str(issuing).upper() in ("GS1", "HIBCC", "ICCBBA", "IFA") else None)
    text(node, "tradeName", trade)
    text(node, "model", first(d, "model", "modelNumber", "catalogueNumber"))
    text(node, "deviceFamily", first(d, "deviceFamily", "family"))
    risk = first(d, "riskClass", "class", "deviceClass")
    risk = {"3": "III", "IIA": "IIa", "IIB": "IIb", "CLASS_III": "III"}.get(str(risk).upper(), risk) if risk else None
    text(node, "riskClass", risk if risk in ("I", "IIa", "IIb", "III") else None)
    if not ctx.gb_form:
        text(node, "emdnCode", first(d, "emdnCode", "emdn"))
    text(node, "gmdnCode", first(d, "gmdnCode", "gmdn"))
    if ctx.gb_form and not first(d, "gmdnCode", "gmdn"):
        warnings.append("GB form: GMDN code missing (GB MIR/FSCA accept GMDN only)")
    text(node, "legacyDevice", legacy)
    text(node, "lotNumber", lot or first(d, "lotNumber", "lot", "batch"))
    text(node, "serialNumber", first(d, "serialNumber", "serial"))
    text(node, "udiPi", first(d, "udiPi"))
    text(node, "manufactureDate", c.as_date(first(d, "manufactureDate", "manufacturingDate")))
    text(node, "implantDate", c.as_date(first(d, "implantDate", "implantationDate")))
    text(node, "explantDate", c.as_date(first(d, "explantDate", "explantationDate")))
    text(node, "notifiedBodyNumber", first(d, "notifiedBodyNumber", "nbNumber", "notifiedBody"))
    cert = first(d, "certificateNumber", "certificate")
    text(node, "certificateNumber", cert)
    if ctx.gb_form:
        text(node, "ukApprovedBodyNumber", first(d, "ukApprovedBodyNumber", "ukabNumber"))
    return {"basicUdiDi": basic, "udiDi": udi, "eudamedDi": eudamed_di, "legacy": legacy, "certificateNumber": cert, "tradeName": trade,
            "identified": identified}


def _admin(parent: etree._Element, p: dict, ctx: MappingContext, recipient: str | None = None,
           incomplete_fields: list[str] | None = None) -> tuple[str, int]:
    node = etree.SubElement(parent, c.q("administrativeInformation"))
    report_id = str(first(p, "reportId", "id", default="") or f"RPT-{(ctx.correlation_id or 'unknown')[:8]}")
    version = c.int_or_none(first(p, "reportVersion", "version")) or 1
    text(node, "reportId", report_id)
    text(node, "reportVersion", version)
    text(node, "manufacturerReference", first(p, "manufacturerReference", "caseNumber", "caseId"))
    text(node, "previousReference", first(p, "previousReference", "eudamedReference", "authorityReference"))
    text(node, "jurisdiction", ctx.jurisdiction)
    text(node, "recipientAuthority", recipient or first(p, "recipientAuthority") or RECIPIENT.get(ctx.jurisdiction, "NCA"))
    text(node, "dateOfReport", c.as_date(first(p, "dateOfReport", "reportDate")) or ctx.today)
    role = c.enum(first(p, "submitterRole"), ("MANUFACTURER", "AUTHORISED_REPRESENTATIVE", "UK_RESPONSIBLE_PERSON"), {"MF": "MANUFACTURER", "AR": "AUTHORISED_REPRESENTATIVE", "UKRP": "UK_RESPONSIBLE_PERSON"})
    if not role:
        role = "UK_RESPONSIBLE_PERSON" if ctx.gb_form and p.get("ukResponsiblePerson") else "MANUFACTURER"
    text(node, "submitterRole", role)
    text(node, "correlationId", ctx.correlation_id)
    if incomplete_fields is not None:
        inc = etree.SubElement(node, c.q("incompleteReport"))
        for name in incomplete_fields:
            text(inc, "missingField", name)
    return report_id, version


# MIR forms that may be sent incomplete (Art. 87(6) MDR): the initial report and interim follow-ups. The final report, the
# combined initial/final report and the final non-reportable report are "the complete report" and stay strict.
INCOMPLETE_MIR_TYPES = ("INITIAL", "FOLLOWUP")


def incomplete_signal(p: dict) -> list[str] | None:
    """Backend signal ``incompleteReport: {acknowledged: true, missingFields: [...]}`` -> list of missing fields, else None."""
    sig = first(p, "incompleteReport", "incomplete_report")
    if not isinstance(sig, dict) or first(sig, "acknowledged") is not True:
        return None
    fields = first(sig, "missingFields", "missing_fields") or []
    return [str(f) for f in fields] if isinstance(fields, list) else [str(fields)]


def _manufacturer_block(parent: etree._Element, p: dict, ctx: MappingContext) -> str | None:
    manufacturer = {**ctx.default_manufacturer, **(p.get("manufacturer") or {})}
    _actor(parent, "manufacturer", manufacturer, "MF")
    if p.get("authorisedRepresentative"):
        _actor(parent, "authorisedRepresentative", p["authorisedRepresentative"], "AR")
    return first(manufacturer, "srn", "actorCode")


def parse_imdrf(value: Any, warnings: list[str]) -> list[tuple[str, str, str | None]]:
    items: list[tuple[str, str, str | None]] = []

    def add(code: Any, annex: Any = None, term: Any = None) -> None:
        code_s = str(code or "").strip().upper()
        if not IMDRF_RE.match(code_s):
            warnings.append(f"IMDRF code {code!r} ignored (invalid format)")
            return
        annex_s = str(annex or code_s[0]).strip().upper()
        annex_s = annex_s.removeprefix("ANNEX").strip() or code_s[0]
        items.append((annex_s[:1], code_s, str(term) if term else None))

    if isinstance(value, dict):
        for key, codes in value.items():
            annex = str(key).upper().removeprefix("ANNEX")
            for code in codes if isinstance(codes, list) else [codes]:
                if isinstance(code, dict):
                    add(first(code, "code"), annex, first(code, "term", "label"))
                else:
                    add(code, annex)
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                add(first(item, "code"), first(item, "annex"), first(item, "term", "label", "description"))
            else:
                add(item)
    elif value:
        add(value)
    seen: set[str] = set()
    return [i for i in items if not (i[1] in seen or seen.add(i[1]))]


def _imdrf(parent: etree._Element, tag: str, codes: list[tuple[str, str, str | None]]) -> None:
    if not codes:
        return
    node = etree.SubElement(parent, c.q(tag))
    for annex, code, term in sorted(codes, key=lambda x: (x[0], x[1])):
        e = etree.SubElement(node, c.q("imdrfCode"), annex=annex)
        if term:
            e.set("term", term)
        e.text = code


def _gb_fill_imdrf(codes: list[tuple[str, str, str | None]], warnings: list[str]) -> list[tuple[str, str, str | None]]:
    present = {a for a, _, _ in codes}
    for annex, fallback in GB_IMDRF_FALLBACKS.items():
        if annex not in present:
            codes.append((annex, fallback, "MHRA fallback code"))
            warnings.append(f"GB form: no IMDRF Annex {annex} code supplied, fallback {fallback} used")
    return codes


def _countries(parent: etree._Element, tag: str, values: Any) -> None:
    values = [c.country(v) for v in (values or []) if v]
    if values:
        node = etree.SubElement(parent, c.q(tag))
        for v in dict.fromkeys(values):
            text(node, "country", v)


def _period(parent: etree._Element, tag: str, data: dict, start_keys: tuple[str, ...], end_keys: tuple[str, ...], field_name: str) -> None:
    period = data.get("reportingPeriod") or data.get("period") or data.get("observationWindow") or {}
    start = c.as_date(first(period, "start", "from") or first(data, *start_keys))
    end = c.as_date(first(period, "end", "to") or first(data, *end_keys))
    if not (start and end):
        raise MappingError(f"{field_name} start and end dates are required", field=field_name)
    node = etree.SubElement(parent, c.q(tag))
    text(node, "start", start)
    text(node, "end", end)


def _device_list(p: dict, section: dict | None) -> list[dict]:
    devices = first(section or {}, "devices") or first(p, "devices")
    if not devices and p.get("device"):
        devices = [p["device"]]
    if not devices and section and section.get("basicUdiDis"):
        devices = [{"basicUdiDi": b} for b in section["basicUdiDis"]]
    if not devices:
        raise MappingError("at least one device is required", field="devices")
    return devices if isinstance(devices, list) else [devices]


# ----------------------------------------------------------------------------- report mappers


def map_mir(p: dict, ctx: MappingContext) -> MappingResult:
    warnings: list[str] = []
    mir_type = {"MIR_INITIAL": "INITIAL", "MIR_FOLLOWUP": "FOLLOWUP", "MIR_FINAL": "FINAL"}[ctx.report_type]
    override = c.enum(first(p, "mirReportType"), ("INITIAL", "FOLLOWUP", "COMBINED_INITIAL_FINAL", "FINAL", "FINAL_NON_REPORTABLE"))
    mir_type = override or mir_type
    variant = "GB_7.2.1" if ctx.gb_form else "EU_7.3.1"
    doc = c.root("ManufacturerIncidentReport", reportType=mir_type, formVariant=variant)
    incomplete = incomplete_signal(p)
    if incomplete is not None and mir_type not in INCOMPLETE_MIR_TYPES:
        warnings.append(f"incompleteReport signal ignored: a {mir_type} MIR must be complete (Art. 87(6) MDR)")
        incomplete = None
    report_id, version = _admin(doc, p, ctx, incomplete_fields=incomplete)
    srn = _manufacturer_block(doc, p, ctx)
    if ctx.gb_form and p.get("ukResponsiblePerson"):
        _actor(doc, "ukResponsiblePerson", p["ukResponsiblePerson"], "UKRP")
    if p.get("contact"):
        contact = etree.SubElement(doc, c.q("contact"))
        text(contact, "name", first(p["contact"], "name"))
        text(contact, "role", first(p["contact"], "role"))
        text(contact, "email", first(p["contact"], "email"))
    device = p.get("device") or (p.get("devices") or [None])[0]
    if not device:
        raise MappingError("device is required for a MIR", field="device")
    dev_info = _device(doc, "deviceInformation", device, ctx, warnings, allow_unidentified=incomplete is not None)

    inc = p.get("incident") or {}
    node = etree.SubElement(doc, c.q("incidentInformation"))
    awareness = c.as_date(first(inc, "awarenessDate") or first(p, "awarenessDate"))
    if not awareness:
        raise MappingError("incident.awarenessDate is required", field="incident.awarenessDate")
    text(node, "awarenessDate", awareness)
    text(node, "incidentDate", c.as_date(first(inc, "incidentDate", "eventDate", "dateOfIncident")))
    ctry = c.country(first(inc, "countryOfIncident", "country") or first(p, "countryOfIncident"))
    if not ctry:
        ctry = {"IE": "IE", "GB": "GB", "NI": "XI"}.get(ctx.jurisdiction)
    if not ctry:
        raise MappingError("incident.countryOfIncident is required for jurisdiction EU", field="incident.countryOfIncident")
    text(node, "countryOfIncident", ctry)
    timeline = c.int_or_none(first(inc, "reportingTimelineDays", "deadlineDays", "reportingDeadlineDays") or first(p, "deadlineDays"))
    seriousness = c.enum(first(inc, "seriousness", "severity", "reportCategory") or first(p, "seriousness"), SERIOUSNESS, SERIOUSNESS_ALIASES)
    if not seriousness:
        seriousness = {2: "SERIOUS_PUBLIC_HEALTH_THREAT", 10: "SERIOUS_DETERIORATION", 15: "OTHER_SERIOUS"}.get(timeline or 0)
        if not seriousness:
            raise MappingError("incident.seriousness is required", field="incident.seriousness")
        warnings.append(f"seriousness derived from reporting timeline ({timeline} days)")
    if timeline is None:
        timeline = {"SERIOUS_PUBLIC_HEALTH_THREAT": 2, "DEATH": 10, "SERIOUS_DETERIORATION": 10, "OTHER_SERIOUS": 15}.get(seriousness)
    text(node, "seriousness", seriousness)
    text(node, "reportingTimelineDays", timeline if timeline in (2, 10, 15) else None)
    description = first(inc, "eventDescription", "description", "narrative") or first(p, "eventDescription", "summary")
    if not description:
        raise MappingError("incident.eventDescription is required", field="incident.eventDescription")
    text(node, "eventDescription", description)
    text(node, "patientOutcome", first(inc, "patientOutcome", "outcome"))
    text(node, "numberOfPatientsAffected", c.int_or_none(first(inc, "numberOfPatientsAffected", "patientsAffected")))
    patient = inc.get("patient") or p.get("patient")
    if isinstance(patient, dict):
        pn = etree.SubElement(node, c.q("patient"))
        text(pn, "pseudonym", first(patient, "pseudonym", "patientPseudonym", "id"))
        text(pn, "ageYears", c.int_or_none(first(patient, "ageYears", "age")))
        sex = str(first(patient, "sex", "gender", default="")).upper()[:1]
        text(pn, "sex", sex if sex in ("M", "F", "U") else None)
        text(pn, "weightKg", first(patient, "weightKg", "weight"))
    text(node, "healthcareFacilityCountry", c.country(first(inc, "healthcareFacilityCountry")))
    codes = parse_imdrf(first(inc, "imdrfCodes", "imdrf") or first(p, "imdrfCodes"), warnings)
    if ctx.gb_form:
        codes = _gb_fill_imdrf(codes, warnings)
    elif not any(a == "A" for a, _, _ in codes):
        warnings.append("no IMDRF Annex A (device problem) code supplied")
    _imdrf(node, "imdrfCodes", codes)

    inv = first(p, "investigation", "manufacturerInvestigation", "manufacturerAnalysis")
    if isinstance(inv, dict):
        n = etree.SubElement(doc, c.q("manufacturerInvestigation"))
        status = c.enum(first(inv, "investigationStatus", "status"), ("ONGOING", "COMPLETED"))
        text(n, "investigationStatus", status or ("COMPLETED" if mir_type.startswith("FINAL") or mir_type == "COMBINED_INITIAL_FINAL" else "ONGOING"))
        text(n, "preliminaryResults", first(inv, "preliminaryResults", "findings", "results"))
        text(n, "rootCause", first(inv, "rootCause"))
        text(n, "causality", c.enum(first(inv, "causality", "causalityCategory"), CAUSALITY, CAUSALITY_ALIASES))
        text(n, "similarIncidentsCount", c.int_or_none(first(inv, "similarIncidentsCount", "similarIncidents")))
        text(n, "correctiveAction", first(inv, "correctiveAction", "correctiveActions", "capa"))
        text(n, "fscaReference", first(inv, "fscaReference"))
        text(n, "expectedFinalReportDate", c.as_date(first(inv, "expectedFinalReportDate")))
    text(doc, "generalComments", first(p, "generalComments", "comments"))
    validate(doc)
    return MappingResult(
        xml=c.to_bytes(doc), root="ManufacturerIncidentReport", entity_type="MIR", entity_id=report_id,
        report_version=version, service_id="VIGILANCE", service_operation="POST" if mir_type in ("INITIAL", "COMBINED_INITIAL_FINAL") else "PUT",
        form_variant=variant, manufacturer_srn=srn, devices=[dev_info], certificate_number=dev_info.get("certificateNumber"), warnings=warnings,
        incomplete_fields=incomplete,
    )


def map_fsca(p: dict, ctx: MappingContext) -> MappingResult:
    warnings: list[str] = []
    f = p.get("fsca") or {}
    rtype = c.enum(first(f, "reportType", "fscaReportType") or first(p, "fscaReportType"), ("INITIAL", "FOLLOWUP", "FINAL")) or "INITIAL"
    variant = "GB_FSCA_2.8" if ctx.gb_form else "EU_FSCA"
    doc = c.root("FieldSafetyCorrectiveActionReport", reportType=rtype, formVariant=variant)
    report_id, version = _admin(doc, p, ctx)
    srn = _manufacturer_block(doc, p, ctx)
    if ctx.gb_form and p.get("ukResponsiblePerson"):
        _actor(doc, "ukResponsiblePerson", p["ukResponsiblePerson"], "UKRP")
    devs_node = etree.SubElement(doc, c.q("devices"))
    infos = []
    for d in _device_list(p, f):
        lots = d.get("lots") or f.get("lots") if isinstance(d, dict) else None
        for lot in (lots or [None]):
            infos.append(_device(devs_node, "device", d, ctx, warnings, lot=lot))
    text(doc, "fscaReference", first(f, "fscaReference", "reference"))
    action = c.enum(first(f, "actionType", "type", "fscaType"), FSCA_ACTIONS, FSCA_ALIASES)
    if not action:
        warnings.append("FSCA actionType missing or unknown; OTHER used")
        action = "OTHER"
    text(doc, "actionType", action)
    text(doc, "startDate", c.as_date(first(f, "startDate")))
    reason = first(f, "reasonForFsca", "reason") or first(p, "summary")
    if not reason:
        raise MappingError("fsca.reasonForFsca is required", field="fsca.reasonForFsca")
    text(doc, "reasonForFsca", reason)
    text(doc, "riskDescription", first(f, "riskDescription", "risk"))
    action_desc = first(f, "actionDescription", "description", "actions")
    if not action_desc:
        raise MappingError("fsca.actionDescription is required", field="fsca.actionDescription")
    text(doc, "actionDescription", action_desc)
    related = first(f, "relatedIncidentReferences", "relatedIncidents")
    if related:
        r = etree.SubElement(doc, c.q("relatedIncidentReferences"))
        for ref in related:
            text(r, "reference", ref)
    codes = parse_imdrf(first(f, "imdrfCodes") or first(p, "imdrfCodes"), warnings)
    if ctx.gb_form:
        codes = _gb_fill_imdrf(codes, warnings)
    _imdrf(doc, "imdrfCodes", codes)
    countries = first(f, "countriesAffected", "countries") or [{"EU": None, "NI": "XI"}.get(ctx.jurisdiction, ctx.jurisdiction)]
    countries = [x for x in countries if x]
    if not countries:
        raise MappingError("fsca.countriesAffected is required for jurisdiction EU", field="fsca.countriesAffected")
    _countries(doc, "countriesAffected", countries)
    text(doc, "numberOfDevicesAffected", c.int_or_none(first(f, "numberOfDevicesAffected", "devicesAffected")))
    text(doc, "estimatedUsersAffected", c.int_or_none(first(f, "estimatedUsersAffected", "usersAffected")))
    fsn = f.get("fsn") or f.get("fieldSafetyNotice")
    if isinstance(fsn, dict):
        n = etree.SubElement(doc, c.q("fieldSafetyNotice"))
        text(n, "fsnReference", first(fsn, "fsnReference", "reference"))
        text(n, "title", first(fsn, "title", default="Urgent Field Safety Notice"))
        text(n, "dateOfIssue", c.as_date(first(fsn, "dateOfIssue", "issueDate")))
        summary = first(fsn, "summary", "text", "body")
        if not summary:
            raise MappingError("fsca.fsn.summary is required when an FSN is supplied", field="fsca.fsn.summary")
        text(n, "summary", summary)
        text(n, "actionsForUsers", first(fsn, "actionsForUsers"))
        text(n, "draft", bool(first(fsn, "draft", default=False)))
    elif rtype == "INITIAL":
        warnings.append("no Field Safety Notice (FSN) supplied with initial FSCA report")
    text(doc, "generalComments", first(p, "generalComments", "comments"))
    validate(doc)
    return MappingResult(
        xml=c.to_bytes(doc), root="FieldSafetyCorrectiveActionReport", entity_type="FSCA", entity_id=report_id,
        report_version=version, service_id="VIGILANCE", service_operation="POST" if rtype == "INITIAL" else "PUT",
        form_variant=variant, manufacturer_srn=srn, devices=infos, warnings=warnings,
    )


def map_trend(p: dict, ctx: MappingContext) -> MappingResult:
    warnings: list[str] = []
    t = p.get("trend") or {}
    doc = c.root("TrendReport")
    report_id, version = _admin(doc, p, ctx)
    srn = _manufacturer_block(doc, p, ctx)
    devs_node = etree.SubElement(doc, c.q("devices"))
    infos = [_device(devs_node, "device", d, ctx, warnings) for d in _device_list(p, t)]
    indicators = first(t, "indicators") or ([t["indicator"]] if isinstance(t.get("indicator"), dict) else [t])
    for ind in indicators:
        n = etree.SubElement(doc, c.q("indicator"))
        text(n, "indicatorId", first(ind, "indicatorId", "id"))
        name = first(ind, "name", "indicatorName", "indicator")
        if not name or isinstance(name, dict):
            raise MappingError("trend indicator name is required", field="trend.indicator.name")
        text(n, "name", name)
        code = parse_imdrf(first(ind, "imdrfCode"), warnings)
        if code:
            e = etree.SubElement(n, c.q("imdrfCode"), annex=code[0][0])
            e.text = code[0][1]
        method = c.enum(first(ind, "method"), ("POISSON_EXACT", "CUSUM", "THRESHOLD", "OTHER"), {"POISSON": "POISSON_EXACT", "POISSON_EXACT_TEST": "POISSON_EXACT"}) or "OTHER"
        text(n, "method", method)
        threshold = first(ind, "threshold")
        observed = first(ind, "observedRate", "rate", "value")
        count = c.int_or_none(first(ind, "eventCount", "events", "count"))
        if threshold is None or observed is None or count is None:
            raise MappingError("trend indicator requires threshold, observedRate and eventCount", field="trend.indicator")
        text(n, "threshold", threshold)
        _period(n, "observationWindow", ind, ("windowStart", "periodStart"), ("windowEnd", "periodEnd"), "trend.indicator.observationWindow")
        text(n, "baselineRate", first(ind, "baselineRate", "baseline"))
        text(n, "observedRate", observed)
        text(n, "rateUnit", first(ind, "rateUnit", default="per 1000 implants"))
        text(n, "eventCount", count)
        text(n, "exposure", c.int_or_none(first(ind, "exposure", "denominator")))
        text(n, "pValue", first(ind, "pValue"))
        ci = first(ind, "confidenceInterval", "ci")
        lower = first(ind, "confidenceIntervalLower", "ciLower") or (ci[0] if isinstance(ci, list) and len(ci) == 2 else None)
        upper = first(ind, "confidenceIntervalUpper", "ciUpper") or (ci[1] if isinstance(ci, list) and len(ci) == 2 else None)
        text(n, "confidenceIntervalLower", lower)
        text(n, "confidenceIntervalUpper", upper)
        text(n, "pmsPlanVersion", first(ind, "pmsPlanVersion") or first(t, "pmsPlanVersion"))
    text(doc, "trendScope", "GB_44ZN" if ctx.jurisdiction == "GB" else "EU_ART88")
    desc = first(t, "trendDescription", "description", "summary") or first(p, "summary")
    if not desc:
        raise MappingError("trend.trendDescription is required", field="trend.trendDescription")
    text(doc, "trendDescription", desc)
    text(doc, "riskAssessment", first(t, "riskAssessment"))
    text(doc, "actionsTaken", first(t, "actionsTaken", "actions"))
    _countries(doc, "countriesConcerned", first(t, "countriesConcerned", "countries"))
    text(doc, "lineageTag", first(t, "lineageTag") or first(p, "lineageTag"))
    text(doc, "generalComments", first(p, "generalComments", "comments"))
    validate(doc)
    return MappingResult(
        xml=c.to_bytes(doc), root="TrendReport", entity_type="TREND", entity_id=report_id, report_version=version,
        service_id="VIGILANCE", service_operation="POST", form_variant=None, manufacturer_srn=srn, devices=infos, warnings=warnings,
    )


def map_psr(p: dict, ctx: MappingContext) -> MappingResult:
    warnings: list[str] = []
    s = p.get("psr") or {}
    doc = c.root("PeriodicSummaryReport")
    report_id, version = _admin(doc, p, ctx)
    srn = _manufacturer_block(doc, p, ctx)
    devs_node = etree.SubElement(doc, c.q("devices"))
    infos = [_device(devs_node, "device", d, ctx, warnings) for d in _device_list(p, s)]
    text(doc, "psrReference", first(s, "psrReference", "reference"))
    agreement = first(s, "agreementReference", "agreement")
    if not agreement:
        raise MappingError("psr.agreementReference is required (PSR only by agreement with the authority)", field="psr.agreementReference")
    text(doc, "agreementReference", agreement)
    text(doc, "coordinatingAuthority", first(s, "coordinatingAuthority", "authority"))
    _countries(doc, "participatingCountries", first(s, "participatingCountries", "countries"))
    _period(doc, "reportingPeriod", s, ("periodStart",), ("periodEnd",), "psr.reportingPeriod")
    desc = first(s, "eventDescription", "description")
    if not desc:
        raise MappingError("psr.eventDescription is required", field="psr.eventDescription")
    text(doc, "eventDescription", desc)
    _imdrf(doc, "imdrfCodes", parse_imdrf(first(s, "imdrfCodes"), warnings))
    cases = first(s, "cases") or []
    text(doc, "numberOfEvents", c.int_or_none(first(s, "numberOfEvents", "eventCount")) if first(s, "numberOfEvents", "eventCount") is not None else len(cases))
    if cases:
        cn = etree.SubElement(doc, c.q("cases"))
        for case in cases:
            e = etree.SubElement(cn, c.q("case"))
            text(e, "caseReference", first(case, "caseReference", "caseId", "id", default="n/a"))
            text(e, "eventDate", c.as_date(first(case, "eventDate", "incidentDate")))
            text(e, "countryOfIncident", c.country(first(case, "countryOfIncident", "country")))
            text(e, "lotNumber", first(case, "lotNumber", "lot"))
            _imdrf(e, "imdrfCodes", parse_imdrf(first(case, "imdrfCodes"), warnings))
    text(doc, "analysis", first(s, "analysis"))
    text(doc, "generalComments", first(p, "generalComments", "comments"))
    validate(doc)
    return MappingResult(
        xml=c.to_bytes(doc), root="PeriodicSummaryReport", entity_type="PSR", entity_id=report_id, report_version=version,
        service_id="VIGILANCE", service_operation="POST", form_variant=None, manufacturer_srn=srn, devices=infos, warnings=warnings,
    )


def map_psur(p: dict, ctx: MappingContext) -> MappingResult:
    warnings: list[str] = []
    s = p.get("psur") or {}
    doc = c.root("PeriodicSafetyUpdateReport")
    nb = s.get("notifiedBody") if isinstance(s.get("notifiedBody"), dict) else {"number": first(s, "notifiedBodyNumber", "notifiedBody")}
    nb_number = first(nb, "number", "nbNumber", "actorCode", "code")
    if not nb_number:
        raise MappingError("psur.notifiedBody.number is required (PSUR is submitted to the notified body)", field="psur.notifiedBody")
    report_id, version = _admin(doc, p, ctx, recipient=f"NB {nb_number}")
    srn = _manufacturer_block(doc, p, ctx)
    _actor(doc, "notifiedBody", {"actorCode": nb_number, "name": first(nb, "name", default=f"Notified Body {nb_number}")}, "NB")
    cert = first(s, "certificateNumber")
    text(doc, "certificateNumber", cert)
    text(doc, "psurReference", first(s, "psurReference", "reference") or first(p, "previousReference"))
    devices = _device_list(p, s)
    leading = first(s, "leadingBasicUdiDi") or first(devices[0], "basicUdiDi")
    if not leading:
        raise MappingError("psur.leadingBasicUdiDi is required", field="psur.leadingBasicUdiDi")
    text(doc, "leadingBasicUdiDi", leading)
    devs_node = etree.SubElement(doc, c.q("devices"))
    infos = [_device(devs_node, "device", d, ctx, warnings) for d in devices]
    _period(doc, "reportingPeriod", s, ("periodStart",), ("periodEnd",), "psur.reportingPeriod")
    sales = first(s, "salesVolume", "sales")
    if sales:
        rows = sales.items() if isinstance(sales, dict) else [(first(r, "country", "market"), first(r, "units", "quantity")) for r in sales]
        sn = etree.SubElement(doc, c.q("salesVolume"))
        for ctry, units in rows:
            if ctry and c.int_or_none(units) is not None:
                etree.SubElement(sn, c.q("market"), country=c.country(ctry), units=str(c.int_or_none(units)))
    text(doc, "populationEstimate", first(s, "populationEstimate", "population"))
    summary = first(s, "incidentSummary", "incidentTable")
    if summary:
        isn = etree.SubElement(doc, c.q("incidentSummary"))
        for row in summary:
            attrs = {"imdrfCode": str(first(row, "imdrfCode", "code", default="n/a"))}
            for key in ("term", "serious", "nonSerious", "ratePer1000"):
                if row.get(key) is not None:
                    attrs[key] = str(row[key])
            etree.SubElement(isn, c.q("row"), **attrs)
    for key in ("trendSummary", "fscaSummary", "capaSummary", "literatureSummary", "pmcfSummary"):
        text(doc, key, first(s, key))
    conclusion = first(s, "benefitRiskConclusion", "conclusion", "conclusions")
    if not conclusion:
        raise MappingError("psur.benefitRiskConclusion is required", field="psur.benefitRiskConclusion")
    text(doc, "benefitRiskConclusion", conclusion)
    approver = s.get("approvedBy")
    if isinstance(approver, dict):
        a = etree.SubElement(doc, c.q("approvedBy"))
        text(a, "name", first(approver, "name"))
        text(a, "role", first(approver, "role"))
        text(a, "email", first(approver, "email"))
    text(doc, "lineageTag", first(s, "lineageTag") or first(p, "lineageTag"))
    validate(doc)
    result = MappingResult(
        xml=c.to_bytes(doc), root="PeriodicSafetyUpdateReport", entity_type="PSUR", entity_id=report_id, report_version=version,
        service_id="PSUR", service_operation="POST" if version == 1 else "PUT", form_variant=None, manufacturer_srn=srn,
        devices=infos, certificate_number=cert, warnings=warnings,
    )
    return result


MAPPERS = {
    "MIR_INITIAL": map_mir,
    "MIR_FOLLOWUP": map_mir,
    "MIR_FINAL": map_mir,
    "FSCA": map_fsca,
    "TREND": map_trend,
    "PSR": map_psr,
    "PSUR": map_psur,
}


def map_report(payload: dict[str, Any], ctx: MappingContext) -> MappingResult:
    if ctx.report_type not in MAPPERS:
        raise MappingError(f"unsupported reportType {ctx.report_type}", field="reportType")
    return MAPPERS[ctx.report_type](c.normalize_keys(payload or {}), ctx)
