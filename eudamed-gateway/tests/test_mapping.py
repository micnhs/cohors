import pytest
from lxml import etree

from app.mapping.common import MappingError
from app.mapping.reports import MappingContext, map_report
from app.mapping.validation import SchemaValidationError, validate, validation_errors


def ctx(report_type: str, jurisdiction: str = "EU", channel: str = "EUDAMED") -> MappingContext:
    return MappingContext(report_type=report_type, jurisdiction=jurisdiction, channel=channel,
                          correlation_id="6f1c2d3e-0000-4000-8000-000000000001", today="2026-11-19")


@pytest.mark.parametrize("report_type,root,service", [
    ("MIR_INITIAL", "ManufacturerIncidentReport", "VIGILANCE"),
    ("FSCA", "FieldSafetyCorrectiveActionReport", "VIGILANCE"),
    ("TREND", "TrendReport", "VIGILANCE"),
    ("PSR", "PeriodicSummaryReport", "VIGILANCE"),
    ("PSUR", "PeriodicSafetyUpdateReport", "PSUR"),
])
def test_all_report_types_map_to_schema_valid_xml(payloads, report_type, root, service):
    result = map_report(payloads[report_type](), ctx(report_type))
    assert result.root == root and result.service_id == service
    assert validation_errors(result.xml) == []
    assert etree.QName(etree.fromstring(result.xml)).localname == root


def test_mir_eu_form_content(payloads):
    result = map_report(payloads["MIR_INITIAL"](), ctx("MIR_INITIAL"))
    xml = result.xml.decode()
    assert result.form_variant == "EU_7.3.1" and result.service_operation == "POST"
    assert "<m:reportingTimelineDays>10</m:reportingTimelineDays>" in xml or ">10<" in xml
    assert "B-UDI-IEMF-AVTX" in xml and "A0401" in xml
    assert result.certificate_number == "NB9901-TD-2024-0101"


def test_mir_followup_uses_put(payloads):
    p = payloads["MIR_INITIAL"]()
    p.update(reportVersion=2, previousReference="MIR-IE-2026-000001")
    result = map_report(p, ctx("MIR_FOLLOWUP"))
    assert result.service_operation == "PUT" and result.report_version == 2


def test_gb_form_uses_mhra_variant_and_imdrf_fallbacks(payloads):
    p = payloads["MIR_INITIAL"]()
    p["incident"]["countryOfIncident"] = "GB"
    result = map_report(p, ctx("MIR_INITIAL", "GB", "MHRA_MORE"))
    assert result.form_variant == "GB_7.2.1"
    assert any("fallback" in w for w in result.warnings)
    assert b"eudamedDi" not in result.xml and b"emdnCode" not in result.xml


def test_ni_uses_eu_form_and_xi_country(payloads):
    p = payloads["MIR_INITIAL"]()
    del p["incident"]["countryOfIncident"]
    result = map_report(p, ctx("MIR_INITIAL", "NI", "MHRA_MORE"))
    assert result.form_variant == "EU_7.3.1"
    assert b">XI<" in result.xml


def test_gb_fsca_variant(payloads):
    result = map_report(payloads["FSCA"](), ctx("FSCA", "GB", "MHRA_MORE"))
    assert result.form_variant == "GB_FSCA_2.8"
    assert validation_errors(result.xml) == []


def test_fsca_expands_lots(payloads):
    result = map_report(payloads["FSCA"](), ctx("FSCA"))
    assert len(result.devices) == 2


@pytest.mark.parametrize("report_type,mutate,field", [
    ("MIR_INITIAL", lambda p: p["incident"].pop("awarenessDate"), "incident.awarenessDate"),
    ("MIR_INITIAL", lambda p: p.pop("device"), "device"),
    ("PSR", lambda p: p["psr"].pop("agreementReference"), "psr.agreementReference"),
    ("PSUR", lambda p: p["psur"].pop("notifiedBody"), "psur.notifiedBody"),
    ("PSUR", lambda p: p["psur"].pop("benefitRiskConclusion"), "psur.benefitRiskConclusion"),
    ("TREND", lambda p: p["trend"]["indicators"][0].pop("threshold"), "trend.indicator"),
])
def test_missing_mandatory_fields_raise(payloads, report_type, mutate, field):
    p = payloads[report_type]()
    mutate(p)
    with pytest.raises(MappingError) as exc:
        map_report(p, ctx(report_type))
    assert exc.value.field == field


def test_invalid_imdrf_code_is_ignored_with_warning(payloads):
    p = payloads["MIR_INITIAL"]()
    p["incident"]["imdrf"] = ["A0401", "not-a-code"]
    result = map_report(p, ctx("MIR_INITIAL"))
    assert any("not-a-code" in w for w in result.warnings)


def test_xsd_rejects_tampered_report(payloads):
    doc = etree.fromstring(map_report(payloads["MIR_INITIAL"](), ctx("MIR_INITIAL")).xml)
    adm = doc[0]
    adm.remove(adm[0])  # drop reportId
    assert validation_errors(doc)
    with pytest.raises(SchemaValidationError):
        validate(doc)
