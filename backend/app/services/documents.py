"""Original documents of a signal for the reviewer (split view next to the AI assessment).

Every access (metadata, inline view, download) is written to the ledger as DOCUMENT_VIEWED. Original documents may contain
non-pseudonymised personal data, so access is restricted to the review roles (and Admin).
"""
from __future__ import annotations

import io
import logging
from pathlib import PurePosixPath

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..config import get_settings
from ..models import CaseSignal, Signal

log = logging.getLogger(__name__)
DOCUMENT_ROLES = ("MedicalReviewer", "RAReviewer", "PRRC", "Admin")
_IMAGE_EXT = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".tif": "image/tiff",
              ".tiff": "image/tiff", ".bmp": "image/bmp", ".webp": "image/webp"}


def file_name(sig: Signal) -> str | None:
    if not sig.raw_document_ref:
        return None
    name = PurePosixPath(sig.raw_document_ref.split("?")[0]).name
    # stored as "<sha12>-<original name>"
    return name[13:] if len(name) > 13 and name[12] == "-" and all(ch in "0123456789abcdef" for ch in name[:12]) else name


def viewer_kind(sig: Signal) -> str:
    if not sig.raw_document_ref:
        return "none"
    ct = (sig.content_type or "").lower()
    ext = PurePosixPath((file_name(sig) or "").lower()).suffix
    if ct == "application/pdf" or ext == ".pdf":
        return "pdf"
    if ct.startswith("image/") or ext in _IMAGE_EXT:
        return "image"
    if ct in ("message/rfc822",) or ext in (".eml", ".msg"):
        return "email"
    return "text"


def read_bytes(sig: Signal) -> bytes | None:
    ref = sig.raw_document_ref
    if not ref:
        return None
    s = get_settings()
    try:
        if ref.startswith("local://"):
            rel = ref[len("local://"):]
            path = (s.local_storage_dir / rel).resolve()
            if s.local_storage_dir.resolve() not in path.parents:
                return None
            return path.read_bytes() if path.exists() else None
        if ref.startswith("http"):
            from azure.identity import DefaultAzureCredential
            from azure.storage.blob import BlobClient

            return BlobClient.from_blob_url(ref, credential=DefaultAzureCredential()).download_blob().readall()
    except Exception as exc:  # noqa: BLE001
        log.warning("original document %s not readable: %s", ref, exc)
    return None


def _record(db: Session, sig: Signal, user, mode: str, **extra) -> None:
    link = db.scalar(select(CaseSignal).where(CaseSignal.signal_id == sig.signal_id))
    role = next((r for r in DOCUMENT_ROLES if r in user.roles), None)
    audit.record(db, "DOCUMENT_VIEWED", "signal", sig.signal_id, case_id=link.case_id if link else None, actor=user.user_id,
                 actor_type="USER", actor_role=role,
                 payload={"mode": mode, "fileName": file_name(sig), "sha256": sig.raw_sha256, **extra})


def source_view(db: Session, sig: Signal, user) -> dict:
    xm = sig.extraction_meta or {}
    xf = xm.get("fields") or {}
    ex = sig.extracted_fields or {}
    fields = []
    for k in list(ex.keys()) + [k for k in xf if k not in ex]:
        f = xf.get(k) or {}
        fields.append({"field": k, "value": ex.get(k, f.get("value")), "confidence": f.get("confidence"), "quote": f.get("quote")})
    kind = viewer_kind(sig)
    has_doc = kind != "none"
    method = xm.get("method") or ("text" if has_doc else None)
    _record(db, sig, user, "metadata")
    base = f"/api/signals/{sig.signal_id}/document"
    return {
        "signalId": str(sig.signal_id), "hasDocument": has_doc, "fileName": file_name(sig),
        "contentType": sig.content_type if has_doc else None, "sizeBytes": None, "sha256": sig.raw_sha256,
        "viewerKind": kind, "extractionMethod": method, "extraction": xm or None,
        "extractedText": sig.narrative, "extractedFields": fields,
        "rawSignal": sig.submitted_fields, "documentUrl": base if has_doc else None,
        "downloadUrl": f"{base}?download=true" if has_doc else None,
    }


def document_response(db: Session, sig: Signal, user, download: bool) -> tuple[bytes, str, str] | None:
    """Returns (content, media_type, filename) and audits the access; None if no document is stored."""
    raw = read_bytes(sig)
    if raw is None:
        return None
    name = file_name(sig) or "dokument"
    kind = viewer_kind(sig)
    media = sig.content_type or "application/octet-stream"
    if kind == "image" and not media.startswith("image/"):
        media = _IMAGE_EXT.get(PurePosixPath(name.lower()).suffix, "application/octet-stream")
    rendered = None
    if not download:
        if kind == "image" and media == "image/tiff":
            raw, media, rendered = _tiff_to_png(raw), "image/png", "png"
        elif kind == "email":
            media, rendered = "text/plain; charset=utf-8", "text"
        elif kind == "text":
            media = "text/plain; charset=utf-8"
    _record(db, sig, user, "download" if download else "inline", **({"renderedAs": rendered} if rendered else {}))
    return raw, media, name


def _tiff_to_png(raw: bytes) -> bytes:
    try:
        from PIL import Image

        with Image.open(io.BytesIO(raw)) as img:
            buf = io.BytesIO()
            img.convert("RGB").save(buf, "PNG")
            return buf.getvalue()
    except Exception as exc:  # noqa: BLE001
        log.warning("TIFF rendering failed: %s", exc)
        return raw
