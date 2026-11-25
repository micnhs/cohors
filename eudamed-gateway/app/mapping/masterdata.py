"""Master data (Actor, Device/UDI, Certificate) <-> pms-pilot-v0 XML, used by PullResponse."""

from __future__ import annotations

from typing import Any

from lxml import etree

from . import common as c

ENTITY_ROOT = {"ACTOR": "Actor", "DEVICE": "Device", "CERTIFICATE": "Certificate"}
ROOT_ENTITY = {v: k for k, v in ENTITY_ROOT.items()}

# field name -> (child element name for lists | "address" | None for scalar)
FIELDS: dict[str, list[tuple[str, str | None]]] = {
    "Actor": [
        ("actorCode", None), ("role", None), ("name", None), ("status", None), ("address", "address"),
        ("email", None), ("competentAuthority", None), ("mandates", "mandatorActorCode"), ("lastUpdate", None),
    ],
    "Device": [
        ("basicUdiDi", None), ("udiDi", None), ("issuingEntity", None), ("tradeName", None), ("model", None),
        ("deviceFamily", None), ("riskClass", None), ("implantable", None), ("emdnCode", None), ("gmdnCode", None),
        ("manufacturerSrn", None), ("authorisedRepresentativeSrn", None), ("legacyDevice", None),
        ("registrationStatus", None), ("marketStatus", None), ("markets", "country"),
        ("certificateNumbers", "certificateNumber"), ("lastUpdate", None),
    ],
    "Certificate": [
        ("certificateNumber", None), ("notifiedBodyNumber", None), ("notifiedBodyName", None),
        ("certificateType", None), ("legislation", None), ("manufacturerSrn", None), ("issueDate", None),
        ("expiryDate", None), ("transitionExtendedUntil", None), ("status", None), ("basicUdiDis", "basicUdiDi"),
    ],
}
BOOLEAN_FIELDS = {"implantable", "legacyDevice"}
ADDRESS_FIELDS = ("street", "city", "postalCode", "country")


def entity_id(entity: str, data: dict[str, Any]) -> str:
    return str({"ACTOR": data.get("actorCode"), "DEVICE": data.get("udiDi"), "CERTIFICATE": data.get("certificateNumber")}[entity])


def to_element(entity: str, data: dict[str, Any]) -> etree._Element:
    root_name = ENTITY_ROOT[entity]
    node = c.root(root_name)
    for name, child in FIELDS[root_name]:
        value = data.get(name)
        if value in (None, "", []):
            continue
        if child == "address":
            a = etree.SubElement(node, c.q("address"))
            for f in ADDRESS_FIELDS:
                c.text(a, f, value.get(f))
        elif child:
            lst = etree.SubElement(node, c.q(name))
            for item in value:
                c.text(lst, child, item)
        else:
            c.text(node, name, value)
    return node


def from_element(node: etree._Element) -> tuple[str, dict[str, Any]]:
    root_name = etree.QName(node).localname
    entity = ROOT_ENTITY[root_name]
    kinds = dict(FIELDS[root_name])
    data: dict[str, Any] = {}
    for child in node:
        if not isinstance(child.tag, str):
            continue
        name = etree.QName(child).localname
        kind = kinds.get(name)
        if kind == "address":
            data[name] = {etree.QName(x).localname: x.text for x in child if isinstance(x.tag, str)}
        elif kind:
            data[name] = [x.text for x in child if isinstance(x.tag, str)]
        elif name in BOOLEAN_FIELDS:
            data[name] = (child.text or "").strip() == "true"
        else:
            data[name] = child.text
    return entity, data
