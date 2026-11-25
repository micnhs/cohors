"""Raw source documents (FSN HTML/PDF, abstracts, open-access full texts) – Blob storage or local directory.

Same storage contract as uploaded signal documents (``api._store_raw``: Blob container ``raw-signals`` or
``local://raw-signals/<sha12>-<name>``), duplicated here to keep the shared API module untouched.
"""
from __future__ import annotations

import hashlib
import logging
import re
from datetime import datetime, timezone

from ..config import get_settings

log = logging.getLogger(__name__)
_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def safe_name(name: str, limit: int = 120) -> str:
    return _SAFE.sub("_", name).strip("_")[:limit] or "document"


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def store_raw(name: str, raw: bytes, prefix: str = "connectors") -> tuple[str, str]:
    """Store ``raw``; returns (reference, sha256)."""
    s = get_settings()
    sha = sha256(raw)
    name = f"{prefix}-{safe_name(name)}"
    if s.storage_account_url:
        try:
            from azure.identity import DefaultAzureCredential
            from azure.storage.blob import BlobServiceClient

            blob = f"{prefix}/{datetime.now(timezone.utc):%Y/%m/%d}/{sha[:12]}-{name}"
            BlobServiceClient(s.storage_account_url, credential=DefaultAzureCredential()) \
                .get_blob_client(s.storage_container_signals, blob).upload_blob(raw, overwrite=True)
            return f"{s.storage_account_url.rstrip('/')}/{s.storage_container_signals}/{blob}", sha
        except Exception as exc:  # noqa: BLE001
            log.warning("blob upload failed, falling back to local storage: %s", exc)
    target = s.local_storage_dir / s.storage_container_signals / f"{sha[:12]}-{name}"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    return f"local://{s.storage_container_signals}/{target.name}", sha


def load_raw(ref: str) -> bytes | None:
    s = get_settings()
    if ref.startswith("local://"):
        p = s.local_storage_dir / ref[len("local://"):]
        try:
            p.resolve().relative_to(s.local_storage_dir.resolve())
        except ValueError:
            return None
        return p.read_bytes() if p.exists() else None
    if s.storage_account_url and ref.startswith(s.storage_account_url.rstrip("/")):
        from azure.identity import DefaultAzureCredential
        from azure.storage.blob import BlobServiceClient

        container, _, blob = ref[len(s.storage_account_url.rstrip("/")) + 1:].partition("/")
        return BlobServiceClient(s.storage_account_url, credential=DefaultAzureCredential()) \
            .get_blob_client(container, blob).download_blob().readall()
    return None
