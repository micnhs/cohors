"""Master-data pull (Actor, UDI/Device, Certificate) via AS4 PullRequest/PullResponse with paging."""

from __future__ import annotations

import json
import logging
import time
from datetime import UTC, datetime
from typing import Any

from .as4 import envelope as env
from .as4.client import As4TransportError
from .as4.envelope import Party
from .mapping import masterdata as md

log = logging.getLogger(__name__)
MAX_PAGES = 50


class MasterDataError(RuntimeError):
    def __init__(self, code: str, message: str, details: list[dict] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or []


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


async def pull_page(rt, entity: str, criteria: dict[str, Any], page_number: int, page_size: int,
                    correlation_id: str | None = None) -> dict[str, Any]:
    s = rt.settings
    message_id = env.new_uuid()
    correlation_id = env.to_uuid(correlation_id) if correlation_id else env.new_uuid()
    sender = Party(s.srn, s.party_id, s.callback_service_id)
    recipient = Party(s.eudamed_node_code, s.eudamed_party_id, entity, "GET", s.token_for(entity))
    m2m = env.build_pull_request(message_id, correlation_id, sender, recipient, criteria, page_number, page_size)
    as4_id = env.new_uuid()
    envelope = env.build_user_message(m2m, message_id=as4_id, conversation_id=correlation_id, from_party=s.party_id,
                                      to_party=s.eudamed_party_id, action="PullRequest",
                                      properties={"originalSender": s.srn, "finalRecipient": s.eudamed_node_code})
    evidence_key = f"masterdata-{correlation_id}"
    evidence = [_store(rt, evidence_key, f"p{page_number:03d}-pull-request.xml", envelope, message_id, "PULL_REQUEST")]
    try:
        result = await rt.as4.send(envelope, as4_id)
    except As4TransportError as exc:
        raise MasterDataError("AS4_TRANSPORT_ERROR", str(exc)) from exc
    evidence.append(_store(rt, evidence_key, f"p{page_number:03d}-pull-response.xml", result.raw, message_id, "PULL_RESPONSE"))
    if result.response.kind == "ERROR":
        raise MasterDataError("AS4_ERROR", f"{result.response.error_code}: {result.response.error_detail}")
    if result.response.kind != "USER" or result.response.payload is None:
        raise MasterDataError("AS4_UNEXPECTED_RESPONSE", f"expected PullResponse UserMessage, got {result.response.kind}")
    response = env.parse_m2m(result.response.payload)
    if response.type != "PullResponse":
        raise MasterDataError("AS4_UNEXPECTED_RESPONSE", f"expected PullResponse, got {response.type}")
    if response.response_code != "200":
        raise MasterDataError(f"PULL_{response.response_code}", "EUDAMED rejected the PullRequest", response.messages)
    items = [md.from_element(e)[1] for e in response.entities]
    return {
        "entity": entity, "items": items, "pagination": response.pagination or {}, "messageId": message_id,
        "correlationId": correlation_id, "responseMessageId": response.message_id, "evidence": evidence,
    }


def _store(rt, key: str, name: str, data: bytes, message_id: str, etype: str) -> dict[str, Any]:
    try:
        ref = rt.evidence.put(key, name, data)
    except FileExistsError:
        return {"type": etype, "name": name, "messageId": message_id}
    return {"type": etype, "name": name, "uri": ref.uri, "sha256": ref.sha256, "size": ref.size,
            "messageId": message_id, "createdAt": _now()}


async def pull(rt, entity: str, criteria: dict[str, Any] | None = None, page_number: int = 0, page_size: int = 25,
               all_pages: bool = False, correlation_id: str | None = None, use_cache: bool = False) -> dict[str, Any]:
    entity = entity.upper()
    if entity not in md.ENTITY_ROOT:
        raise MasterDataError("ENTITY_UNSUPPORTED", f"entity must be one of {sorted(md.ENTITY_ROOT)}")
    criteria = criteria or {}
    cache_key = json.dumps([entity, criteria, page_number, page_size, all_pages], sort_keys=True, default=str)
    if use_cache:
        hit = rt.masterdata_cache.get(cache_key)
        if hit and time.monotonic() - hit[0] < rt.settings.masterdata_cache_seconds:
            return {**hit[1], "cached": True}
    first = await pull_page(rt, entity, criteria, page_number, page_size, correlation_id)
    result = {**first, "cached": False}
    if all_pages:
        total_pages = first["pagination"].get("totalPages", 1)
        page = page_number + 1
        while page < min(total_pages, page_number + MAX_PAGES):
            nxt = await pull_page(rt, entity, criteria, page, page_size, first["correlationId"])
            result["items"] += nxt["items"]
            result["evidence"] += nxt["evidence"]
            page += 1
        result["pagesFetched"] = page - page_number
    rt.masterdata_cache[cache_key] = (time.monotonic(), result)
    return result
