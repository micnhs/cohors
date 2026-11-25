"""Document text extraction for uploaded signals.

Strategy (``EXTRACTION_MODE``, default ``auto``):

* ``auto``: text, PDF with a text layer and EML go to the **LLM** (Signal Intake agent extracts the fields with a
  per-field confidence and a supporting quote). **Content Understanding** is used only for scans and images (PDF
  without an extractable text layer, png/jpg/tiff), provided ``CU_ENABLED``.
* ``llm``: never use Content Understanding. Scans and images use LLM vision.
* ``cu``: every document goes through Content Understanding (if enabled); otherwise behaves like ``auto``.

Without CU, scans/images use LLM vision (``AGENT_PROVIDER=foundry``). Without vision as well, the signal is created
with method ``manual`` and low confidence, and the case requires a manual assessment.
"""
from __future__ import annotations

import base64
import email
import email.policy
import io
import logging
from dataclasses import asdict, dataclass, field
from typing import Any

from .agents.profiles import model_profile
from .config import get_settings

log = logging.getLogger("pms.extraction")

IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".tif": "image/tiff",
               ".tiff": "image/tiff"}
MIN_TEXT_CHARS = 40
CU_API_VERSION = "2025-11-01"
MANUAL_CONFIDENCE = 0.1
MANUAL_PLACEHOLDER = ("[Dokument ohne extrahierbaren Text (Scan/Bild) – automatische Extraktion nicht verfügbar. "
                      "Manuelle Prüfung des Originaldokuments erforderlich.]")


@dataclass
class ExtractionResult:
    text: str
    method: str                     # llm | cu | llm_vision | manual
    document_kind: str              # text | pdf_text | eml | pdf_scan | image | structured
    meta: dict[str, Any] = field(default_factory=dict)
    analyzer: str | None = None
    analyzer_version: str | None = None
    model: str | None = None
    cu_fields: dict[str, Any] | None = None
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("text")
        d.pop("meta")
        return d


def _ext(name: str) -> str:
    low = name.lower()
    return low[low.rfind("."):] if "." in low else ""


def document_kind(name: str, content_type: str) -> str:
    ext, ct = _ext(name), (content_type or "").lower()
    if ext in IMAGE_TYPES or ct.startswith("image/"):
        return "image"
    if ext == ".pdf" or ct == "application/pdf":
        return "pdf"
    if ext == ".eml" or ct == "message/rfc822":
        return "eml"
    return "text"


def _pdf_text(raw: bytes) -> str:
    try:
        from pypdf import PdfReader

        return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(raw)).pages)
    except Exception as exc:  # noqa: BLE001
        log.warning("pdf text extraction failed: %s", exc)
        return ""


def _pdf_images(raw: bytes, limit: int = 5) -> list[tuple[bytes, str]]:
    try:
        from pypdf import PdfReader

        out = []
        for page in PdfReader(io.BytesIO(raw)).pages:
            for img in page.images:
                mime = IMAGE_TYPES.get(_ext(img.name))
                if mime and mime != "image/tiff":
                    out.append((img.data, mime))
                if len(out) >= limit:
                    return out
        return out
    except Exception as exc:  # noqa: BLE001
        log.warning("pdf image extraction failed: %s", exc)
        return []


def _decode(raw: bytes) -> str:
    for enc in ("utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return ""


def analyze_with_cu(raw: bytes, content_type: str, analyzer: str) -> dict[str, Any] | None:
    """Azure AI Content Understanding (OCR/layout + fields). Separate function so tests can replace it."""
    from .agents.foundry import analyze_document_with_content_understanding

    return analyze_document_with_content_understanding(raw, content_type, analyzer)


def transcribe_with_vision(images: list[tuple[bytes, str]]) -> tuple[str, str] | None:
    """LLM vision fallback (Azure OpenAI chat deployment via Entra ID). Returns (text, model) or None."""
    s = get_settings()
    if s.agent_provider != "foundry" or not s.openai_endpoint or not images:
        return None
    try:
        from azure.identity import DefaultAzureCredential, get_bearer_token_provider
        from openai import AzureOpenAI

        client = AzureOpenAI(azure_endpoint=s.openai_endpoint, api_version="2025-04-01-preview",
                             azure_ad_token_provider=get_bearer_token_provider(
                                 DefaultAzureCredential(), "https://cognitiveservices.azure.com/.default"))
        content: list[dict] = [{"type": "text", "text": "Transkribiere dieses medizinische Dokument vollständig und "
                                                         "wortgetreu als Klartext. Nichts ergänzen oder interpretieren."}]
        content += [{"type": "image_url", "image_url": {"url": f"data:{mime};base64,{base64.b64encode(data).decode()}"}}
                    for data, mime in images]
        prof = model_profile("signal_intake")
        r = client.chat.completions.create(model=prof.deployment, reasoning_effort=prof.reasoning_effort,
                                           messages=[{"role": "user", "content": content}])
        return r.choices[0].message.content or "", r.model or prof.deployment
    except Exception as exc:  # noqa: BLE001
        log.warning("LLM vision transcription failed: %s", exc)
        return None


def _try_cu(raw: bytes, content_type: str, source_type: str | None) -> ExtractionResult | None:
    s = get_settings()
    if not s.cu_enabled:
        return None
    analyzer = s.cu_analyzer_hospital if (source_type or "").upper() == "HOSPITAL_REPORT" else s.cu_analyzer_letter
    try:
        res = analyze_with_cu(raw, content_type, analyzer)
    except Exception as exc:  # noqa: BLE001
        log.warning("Content Understanding failed: %s", exc)
        res = None
    if not res or not (res.get("markdown") or "").strip():
        return None
    return ExtractionResult(text=res["markdown"], method="cu", document_kind="", analyzer=res.get("analyzer") or analyzer,
                            analyzer_version=res.get("analyzer_version") or CU_API_VERSION, cu_fields=res.get("fields"))


def extract_document(name: str, content_type: str, raw: bytes, source_type: str | None = None) -> ExtractionResult:
    s = get_settings()
    mode = s.extraction_mode if s.extraction_mode in ("llm", "cu", "auto") else "auto"
    kind = document_kind(name, content_type)
    meta: dict[str, Any] = {}

    if kind == "eml":
        msg = email.message_from_bytes(raw, policy=email.policy.default)
        meta = {"subject": msg.get("subject"), "from": "[REDACTED]", "date": msg.get("date")}
        body = msg.get_body(preferencelist=("plain", "html"))
        text, kind = f"{msg.get('subject') or ''}\n{body.get_content() if body else ''}", "eml"
    elif kind == "pdf":
        text = _pdf_text(raw)
        kind = "pdf_text" if len(text.strip()) >= MIN_TEXT_CHARS else "pdf_scan"
    elif kind == "text":
        text = _decode(raw)
    else:
        text = ""

    is_scan = kind in ("pdf_scan", "image")
    if mode == "cu" or (mode == "auto" and is_scan):
        cu = _try_cu(raw, content_type or "application/octet-stream", source_type)
        if cu:
            cu.document_kind, cu.meta = kind, meta
            cu.reason = "mode=cu" if mode == "cu" and not is_scan else "Scan/Bild ohne Textebene"
            return cu
    if not is_scan:
        return ExtractionResult(text=text, method="llm", document_kind=kind, meta=meta, model=_intake_model(),
                                reason="Textdokument – Feldextraktion durch LLM")
    images = [(raw, IMAGE_TYPES.get(_ext(name)) or content_type)] if kind == "image" else _pdf_images(raw)
    vision = transcribe_with_vision(images)
    if vision and vision[0].strip():
        return ExtractionResult(text=vision[0], method="llm_vision", document_kind=kind, meta=meta, model=vision[1],
                                reason="Scan/Bild – Content Understanding nicht aktiviert, LLM-Vision-Fallback")
    return ExtractionResult(text=MANUAL_PLACEHOLDER, method="manual", document_kind=kind, meta=meta,
                            reason="Scan/Bild ohne Textebene; Content Understanding und LLM-Vision nicht verfügbar")


def _intake_model() -> str:
    s = get_settings()
    return model_profile("signal_intake").deployment if s.agent_provider == "foundry" else "deterministic-rules"
