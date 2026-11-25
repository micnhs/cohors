"""Helpers shared by the canonical -> pms-pilot-v0 XML mappers."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Iterable

from lxml import etree

from ..config import SCHEMA_VERSION

NS = "urn:eu:pms-pilot:v0"
M2M_NS = "urn:eu:pms-pilot:v0:m2m"
NSMAP = {"pms": NS}


class MappingError(ValueError):
    """Raised when the canonical payload lacks data required for the target XML."""

    def __init__(self, message: str, field: str | None = None):
        super().__init__(message)
        self.field = field


def q(name: str) -> str:
    return f"{{{NS}}}{name}"


def _camel(key: str) -> str:
    if "_" not in key:
        return key
    head, *tail = key.split("_")
    return head + "".join(t[:1].upper() + t[1:] for t in tail)


def normalize_keys(value: Any) -> Any:
    """Accept snake_case and camelCase canonical JSON alike (backend may serialize either)."""
    if isinstance(value, dict):
        return {_camel(str(k)): normalize_keys(v) for k, v in value.items()}
    if isinstance(value, list):
        return [normalize_keys(v) for v in value]
    return value


def first(d: dict | None, *keys: str, default: Any = None) -> Any:
    if not d:
        return default
    for key in keys:
        value = d.get(key)
        if value not in (None, "", [], {}):
            return value
    return default


def as_date(value: Any) -> str | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", text)
    if not m:
        raise MappingError(f"invalid date {text!r} (expected ISO 8601)")
    return m.group(1)


def enum(value: Any, allowed: Iterable[str], aliases: dict[str, str] | None = None) -> str | None:
    if value in (None, ""):
        return None
    key = re.sub(r"[\s-]+", "_", str(value).strip()).upper()
    if aliases and key in aliases:
        key = aliases[key]
    return key if key in allowed else None


def text(parent: etree._Element, name: str, value: Any) -> etree._Element | None:
    """Append ``<pms:name>value</pms:name>`` unless value is empty."""
    if value is None or value == "" or value == []:
        return None
    node = etree.SubElement(parent, q(name))
    if isinstance(value, bool):
        node.text = "true" if value else "false"
    else:
        node.text = str(value)
    return node


def root(name: str, **attrs: str) -> etree._Element:
    node = etree.Element(q(name), nsmap=NSMAP)
    node.set(q("schemaVersion"), SCHEMA_VERSION)
    for key, value in attrs.items():
        if value is not None:
            node.set(key, value)
    return node


def to_bytes(node: etree._Element) -> bytes:
    return etree.tostring(node, xml_declaration=True, encoding="UTF-8", pretty_print=True)


def country(value: Any) -> str | None:
    if value in (None, ""):
        return None
    code = str(value).strip().upper()
    # Northern Ireland: ISO-like code XI (UK(NI)) is used where a separate country code is needed.
    return {"NI": "XI", "UK": "GB", "EL": "GR"}.get(code, code)


def int_or_none(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
