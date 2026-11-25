"""XSD validation of pms-pilot-v0 documents."""

from __future__ import annotations

from functools import lru_cache

from lxml import etree

from ..config import SCHEMA_DIR

ROOT_SCHEMAS = {
    "ManufacturerIncidentReport": "pms-pilot-v0-mir.xsd",
    "FieldSafetyCorrectiveActionReport": "pms-pilot-v0-fsca.xsd",
    "TrendReport": "pms-pilot-v0-trend.xsd",
    "PeriodicSummaryReport": "pms-pilot-v0-psr.xsd",
    "PeriodicSafetyUpdateReport": "pms-pilot-v0-psur.xsd",
    "Actor": "pms-pilot-v0-masterdata.xsd",
    "Device": "pms-pilot-v0-masterdata.xsd",
    "Certificate": "pms-pilot-v0-masterdata.xsd",
    "Push": "pms-pilot-v0-m2m-message.xsd",
    "PullRequest": "pms-pilot-v0-m2m-message.xsd",
    "PullResponse": "pms-pilot-v0-m2m-message.xsd",
    "Acknowledge": "pms-pilot-v0-m2m-message.xsd",
}


class SchemaValidationError(ValueError):
    def __init__(self, root: str, errors: list[str]):
        super().__init__(f"{root}: XSD validation failed: " + "; ".join(errors[:5]))
        self.root = root
        self.errors = errors


@lru_cache(maxsize=None)
def _schema(filename: str) -> etree.XMLSchema:
    return etree.XMLSchema(etree.parse(str(SCHEMA_DIR / filename)))


def _parse(xml: bytes | etree._Element) -> etree._Element:
    if isinstance(xml, (bytes, str)):
        parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False)
        return etree.fromstring(xml.encode() if isinstance(xml, str) else xml, parser)
    return xml


def validation_errors(xml: bytes | etree._Element) -> list[str]:
    try:
        node = _parse(xml)
    except etree.XMLSyntaxError as exc:
        return [f"XML not well-formed: {exc}"]
    name = etree.QName(node).localname
    filename = ROOT_SCHEMAS.get(name)
    if not filename:
        return [f"no pms-pilot-v0 schema for root element {name!r}"]
    schema = _schema(filename)
    if schema.validate(node):
        return []
    return [f"line {e.line}: {e.message}" for e in schema.error_log]


def validate(xml: bytes | etree._Element) -> None:
    errors = validation_errors(xml)
    if errors:
        node_name = "document"
        try:
            node_name = etree.QName(_parse(xml)).localname
        except Exception:
            pass
        raise SchemaValidationError(node_name, errors)
