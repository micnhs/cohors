"""Evidence storage for every sent/received regulated message.

Local folder by default; Azure Blob (WORM container) when EVIDENCE_STORAGE_ACCOUNT_URL is set.
Evidence is write-once: existing blobs/files are never overwritten.
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .config import Settings

log = logging.getLogger(__name__)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass
class EvidenceRef:
    uri: str
    sha256: str
    size: int


def _safe(part: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", part)


class EvidenceStore:
    backend = "abstract"

    def blob_name(self, submission_id: str, name: str) -> str:
        now = datetime.now(UTC)
        return f"eudamed-gateway/{now:%Y/%m}/{_safe(submission_id)}/{_safe(name)}"

    def put(self, submission_id: str, name: str, data: bytes, content_type: str = "application/xml") -> EvidenceRef:
        raise NotImplementedError

    def get(self, uri: str) -> bytes:
        raise NotImplementedError


class LocalEvidenceStore(EvidenceStore):
    backend = "local"

    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, submission_id: str, name: str, data: bytes, content_type: str = "application/xml") -> EvidenceRef:
        rel = self.blob_name(submission_id, name)
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            raise FileExistsError(f"evidence {rel} already exists (write-once)")
        path.write_bytes(data)
        return EvidenceRef(uri=f"file://{rel}", sha256=sha256_hex(data), size=len(data))

    def get(self, uri: str) -> bytes:
        rel = uri.removeprefix("file://")
        path = (self.root / rel).resolve()
        if self.root.resolve() not in path.parents:
            raise ValueError("invalid evidence uri")
        return path.read_bytes()


class BlobEvidenceStore(EvidenceStore):  # pragma: no cover - requires Azure
    backend = "azure-blob"

    def __init__(self, account_url: str, container: str, client_id: str | None):
        from azure.identity import DefaultAzureCredential
        from azure.storage.blob import BlobServiceClient

        credential = DefaultAzureCredential(managed_identity_client_id=client_id)
        self.service = BlobServiceClient(account_url=account_url, credential=credential)
        self.container = self.service.get_container_client(container)
        self.container_name = container

    def put(self, submission_id: str, name: str, data: bytes, content_type: str = "application/xml") -> EvidenceRef:
        from azure.storage.blob import ContentSettings

        blob_name = self.blob_name(submission_id, name)
        digest = sha256_hex(data)
        self.container.upload_blob(
            blob_name,
            data,
            overwrite=False,
            content_settings=ContentSettings(content_type=content_type),
            metadata={"sha256": digest, "submissionId": submission_id},
        )
        return EvidenceRef(uri=f"{self.container.url}/{blob_name}", sha256=digest, size=len(data))

    def get(self, uri: str) -> bytes:
        prefix = f"{self.container.url}/"
        if not uri.startswith(prefix):
            raise ValueError("invalid evidence uri")
        return self.container.download_blob(uri[len(prefix):]).readall()


def create_evidence_store(settings: Settings) -> EvidenceStore:
    if settings.evidence_storage_account_url:
        try:
            return BlobEvidenceStore(
                settings.evidence_storage_account_url, settings.evidence_container, settings.azure_client_id
            )
        except Exception as exc:  # pragma: no cover - fallback if Azure SDK unavailable
            log.error("Blob evidence store unavailable (%s); falling back to local folder", exc)
    return LocalEvidenceStore(settings.evidence_dir)
