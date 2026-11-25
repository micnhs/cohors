"""National interim channels (simulated send).

* HPRA (IE): e-mail package to the HPRA vigilance mailbox with HTML summary, PDF form and the XML report.
* MHRA MORE (GB/NI): MORE portal submission - GB MIR form for GB, EU MIR form for NI (Windsor Framework).

The pilot never sends real e-mails or portal submissions; the generated package is stored as evidence
and a simulated acknowledgement with a national reference is produced.
"""

from __future__ import annotations

import html
import json
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid
from typing import Any

from lxml import etree

from ..mapping.reports import MappingResult

HPRA_MAILBOX = "hpra-vigilance@example.org"  # placeholder on a reserved domain (RFC 2606): the send is only simulated


def _escape_pdf(text: str) -> str:
    text = text.encode("latin-1", "replace").decode("latin-1")
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def minimal_pdf(title: str, lines: list[str]) -> bytes:
    """Hand-built single-page PDF (Helvetica, no external dependency)."""
    content = ["BT", "/F1 14 Tf", "50 800 Td", f"({_escape_pdf(title)}) Tj", "/F1 9 Tf"]
    for line in lines[:70]:
        content += ["0 -11 Td", f"({_escape_pdf(line[:110])}) Tj"]
    content.append("ET")
    stream = "\n".join(content).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def summary_lines(sub: dict[str, Any], mapping: MappingResult) -> list[str]:
    root = etree.fromstring(mapping.xml)
    lines = [
        f"Report type: {sub['reportType']}   Jurisdiction: {sub['jurisdiction']}   Channel: {sub['channel']}",
        f"Report ID: {mapping.entity_id}   Version: {mapping.report_version}   Form: {mapping.form_variant or '-'}",
        f"Manufacturer SRN: {mapping.manufacturer_srn or '-'}   Correlation ID: {sub.get('correlationId') or '-'}",
        f"Gateway submission: {sub['submissionId']}   Message ID: {sub['messageId']}",
        "",
    ]
    for d in mapping.devices:
        lines.append(f"Device: {d.get('tradeName') or '-'}  Basic UDI-DI {d.get('basicUdiDi') or '-'}  UDI-DI {d.get('udiDi') or '-'}")
    lines.append("")
    for el in root.iter():
        if isinstance(el.tag, str) and len(el) == 0 and (el.text or "").strip():
            lines.append(f"{etree.QName(el).localname}: {el.text.strip()}")
    return lines


def build_hpra_package(sub: dict[str, Any], mapping: MappingResult, sender: str) -> bytes:
    lines = summary_lines(sub, mapping)
    subject = f"[{mapping.entity_type}] {mapping.entity_id} v{mapping.report_version} - {mapping.manufacturer_srn or ''}".strip()
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = HPRA_MAILBOX
    msg["Subject"] = f"Vigilance report {subject}"
    msg["Date"] = format_datetime(datetime.now(UTC))
    msg["Message-ID"] = make_msgid(domain="pms-pilot.example")
    msg["X-PMS-Submission-Id"] = sub["submissionId"]
    msg["X-PMS-Correlation-Id"] = sub.get("correlationId") or ""
    msg.set_content("\n".join(lines))
    rows = "".join(f"<li>{html.escape(line)}</li>" for line in lines if line)
    msg.add_alternative(f"<html><body><h2>{html.escape(subject)}</h2><p>SIMULATED interim submission to HPRA "
                        f"(EUDAMED vigilance module not yet mandatory).</p><ul>{rows}</ul></body></html>", subtype="html")
    base = f"{mapping.entity_type}_{mapping.entity_id}_v{mapping.report_version}"
    msg.add_attachment(minimal_pdf(f"HPRA {mapping.entity_type} {mapping.entity_id}", lines), maintype="application",
                       subtype="pdf", filename=f"{base}.pdf")
    msg.add_attachment(mapping.xml, maintype="application", subtype="xml", filename=f"{base}.xml")
    return bytes(msg)


def build_mhra_more_submission(sub: dict[str, Any], mapping: MappingResult) -> bytes:
    form = "GB MIR (MHRA form 7.2.1)" if mapping.form_variant == "GB_7.2.1" else "EU MIR (MDCG 7.3.1, NI)"
    if mapping.entity_type != "MIR":
        form = f"{mapping.entity_type} (MORE upload)"
    doc = {
        "portal": "MHRA MORE (Manufacturer's On-line Reporting Environment)",
        "simulated": True,
        "form": form,
        "jurisdiction": sub["jurisdiction"],
        "reportType": sub["reportType"],
        "reportId": mapping.entity_id,
        "reportVersion": mapping.report_version,
        "manufacturerSrn": mapping.manufacturer_srn,
        "devices": mapping.devices,
        "warnings": mapping.warnings,
        "attachment": {"filename": f"{mapping.entity_id}_v{mapping.report_version}.xml", "contentType": "application/xml"},
        "xml": mapping.xml.decode("utf-8"),
    }
    return json.dumps(doc, indent=2).encode("utf-8")


def national_reference(channel: str, seq: int, now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    if channel == "HPRA":
        return f"HPRA-VIG-{now.year}-{seq:06d}"
    return f"{now:%Y/%m/%d}/{seq // 1000:03d}/{seq % 1000:03d}"
