"""Foundry IQ knowledge-base retrieval for the agents (``FOUNDRY_IQ_TOOLS_ENABLED``) - hybrid, audited.

* The deterministic backend grounding (function tools / ``FoundryProvider._grounding``) stays the mandatory context;
  this toolbox adds agent-driven, *supplementary* retrieval from the Foundry IQ knowledge bases
  (``kb-pms-regulatory``, ``kb-pms-product``; literature knowledge source).
* Executed by the backend (function tool ``search_knowledge_base`` on the Responses API path; deterministic
  pre-retrieval for chat-completions models without tool support). Hosted MCP/AI Search tools are not used for these
  agents because their queries/hits are not visible to the backend and therefore not auditable.
* Every query is recorded with hits and citation ids (``KB:<doc id>``); the agent run's ledger payload carries the
  queries, hit ids and which citations of the answer resolve to retrieved hits (``kb_retrieval``).
* Knowledge sources holding case outcomes (historical signals, precedents) are filtered out for every agent
  (stage-1 independence); the Medical Verifier only receives normative content (regulatory + product).
* Retrieved text is informative only: reportability, category and deadlines come from ``rules`` and are not changed.
"""
from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

from ..config import get_settings
from .function_schemas import KB_TOOL_AGENTS

log = logging.getLogger(__name__)

# kb -> (knowledge base setting attribute, knowledge source, index, local corpus label)
KB_SOURCES: dict[str, tuple[str, str, str, str]] = {
    "regulatory": ("kb_regulatory", "ks-regulatory-corpus", "regulatory-corpus", "KB_REGULATORY"),
    "product": ("kb_product", "ks-product-knowledge", "product-knowledge", "KB_PRODUCT"),
    "literature": ("kb_product", "ks-literature", "literature", "KB_LITERATURE"),
}
# never returned to any agent: case outcomes / reporting decisions (anchoring) - precedents only via stage 2
FORBIDDEN_SOURCES = frozenset({"ks-historical-signals", "historical-signals", "pms-precedents", "ks-precedents"})
CITATION = re.compile(r"\[KB:([^\]\s]+)\]")
_STOP = frozenset("der die das und oder mit von für ein eine einer des den dem im in zu auf ist the and of for with to a an "
                  "in on is by at as nach bei aus wird wurde nicht kein keine patient".split())
MAX_TOP = 8
INSTRUCTION = {
    "agent_tool": ("\nSupplementary retrieval (Foundry IQ): With the tool search_knowledge_base(kb, query) you can additionally "
                   "search the knowledge bases {kbs}. The input and the deterministic tool results remain mandatory "
                   "context. Cite hits you use in rationale/evidence as [KB:<id>]. Reportability, MDR category and "
                   "deadlines are determined by the backend rule set; knowledge base texts do not change them."),
    "backend_preretrieval": ("\nSupplementary knowledge base hits (Foundry IQ, queried by the backend) are provided under "
                             "'kb_retrieval'. Cite hits you use in rationale/evidence as [KB:<id>]. Reportability, MDR "
                             "category and deadlines are determined by the backend rule set; knowledge base texts do not change them."),
}


def enabled_for(agent_name: str) -> bool:
    return get_settings().foundry_iq_tools_enabled and agent_name in KB_TOOL_AGENTS


def allowed_kbs(agent_name: str) -> tuple[str, ...]:
    return KB_TOOL_AGENTS.get(agent_name, ())


def _terms(q: str) -> list[str]:
    return [t for t in re.findall(r"[\wÄÖÜäöüß\-\.]{3,}", (q or "").lower()) if t not in _STOP]


def _snippet(text: str, terms: list[str], width: int = 320) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    low = text.lower()
    pos = min((low.find(t) for t in terms if low.find(t) >= 0), default=0)
    start = max(0, pos - width // 4)
    return ("…" if start else "") + text[start:start + width] + ("…" if start + width < len(text) else "")


class KnowledgeToolbox:
    """Per agent run: executes KB queries, enforces the agent's KB scope and records every call for the audit."""

    def __init__(self, agent_name: str, mode: str = "agent_tool") -> None:
        self.agent_name, self.mode = agent_name, mode
        self.allowed = allowed_kbs(agent_name)
        self.calls: list[dict] = []
        self.hits: dict[str, dict] = {}

    # ---------------------------------------------------------------- engines
    def _engine(self) -> str:
        s = get_settings()
        mode = s.foundry_iq_retrieval
        if mode == "auto":
            return "kb" if s.search_endpoint else "local"
        return mode if mode in ("kb", "index", "local") and (mode == "local" or s.search_endpoint) else "local"

    def _kb_retrieve(self, kb: str, query: str, top: int) -> list[dict]:
        """Foundry IQ knowledge base retrieve (model-free KB, minimal effort, extractive); filtered to the source."""
        import httpx
        from azure.identity import DefaultAzureCredential

        s = get_settings()
        attr, ks, _index, _ = KB_SOURCES[kb]
        token = DefaultAzureCredential().get_token("https://search.azure.com/.default").token
        body = {"intents": [{"type": "semantic", "search": query}], "retrievalReasoningEffort": {"kind": "minimal"},
                "includeActivity": True, "maxOutputDocuments": top,
                "knowledgeSourceParams": [{"knowledgeSourceName": ks, "kind": "searchIndex", "includeReferences": True,
                                           "includeReferenceSourceData": True, "alwaysQuerySource": True}]}
        url = (f"{s.search_endpoint.rstrip('/')}/knowledgebases('{getattr(s, attr)}')/retrieve"
               f"?api-version={s.foundry_iq_api_version}")
        r = httpx.post(url, json=body, headers={"Authorization": f"Bearer {token}"}, timeout=20)
        r.raise_for_status()
        data = r.json()
        sources = {a.get("id"): a.get("knowledgeSourceName") for a in data.get("activity") or []}
        out = []
        for ref in data.get("references") or []:
            src = sources.get(ref.get("activitySource"))
            if src in FORBIDDEN_SOURCES or (src and src != ks):
                continue  # the KB spans further sources (e.g. ks-historical-signals) - outside this agent's scope
            sd = ref.get("sourceData") or {}
            out.append({"id": str(sd.get("id") or ref.get("docKey")), "title": sd.get("title"), "content": sd.get("content")
                        or sd.get("chunk") or "", "reference": sd.get("url") or sd.get("doi") or sd.get("article"),
                        "score": float(ref.get("rerankerScore") or 0), "source": ks, "citationUrl": ref.get("citationUrl")})
        return out[:top]

    def _index_search(self, kb: str, query: str, top: int) -> list[dict]:
        from ..services import knowledge

        _attr, ks, index, label = KB_SOURCES[kb]
        hits = knowledge._ai_search(query, _terms(query), None, None, label, None, None, None, top)
        return [{"id": h["id"], "title": h["title"], "content": h["snippet"], "reference": h.get("reference"),
                 "score": h["score"], "source": index} for h in hits][:top]

    def _local(self, kb: str, query: str, top: int) -> list[dict]:
        from ..services import knowledge

        label = KB_SOURCES[kb][3]
        terms = _terms(query)
        scored = []
        for d in knowledge.kb_items():
            if d.get("_kb") != label or d.get("_index") in FORBIDDEN_SOURCES:
                continue
            text = " ".join(str(d.get(k) or "") for k in ("title", "content", "deviceFamily", "article", "regulation")).lower()
            matched = sum(1 for t in terms if t in text)
            if terms and matched / len(terms) >= 0.2:
                scored.append((round(matched / len(terms), 3), d))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [{"id": d["id"], "title": d.get("title"), "content": d.get("content") or "", "score": sc,
                 "reference": d.get("doi") or d.get("article") or d.get("url"), "source": d["_index"]}
                for sc, d in scored[:top]]

    # ---------------------------------------------------------------- tool
    def search(self, kb: str, query: str, top: int | None = None) -> dict:
        kb = (kb or "").lower().strip()
        top = max(1, min(int(top or 5), MAX_TOP))
        call: dict[str, Any] = {"kb": kb, "query": (query or "")[:500], "top": top, "mode": self.mode}
        if kb not in self.allowed:
            call.update(error=f"knowledge base '{kb}' not available for {self.agent_name}", hits=[], engine=None)
            self.calls.append(call)
            return {"error": call["error"], "allowed": list(self.allowed)}
        engine = self._engine()
        started = time.perf_counter()
        hits: list[dict] = []
        for eng in dict.fromkeys((engine, "index" if engine == "kb" else engine, "local")):
            try:
                hits = {"kb": self._kb_retrieve, "index": self._index_search, "local": self._local}[eng](kb, query, top)
                call["engine"] = eng
                break
            except Exception as exc:  # noqa: BLE001 - degrade to the next engine, the failure is audited
                call.setdefault("fallbacks", []).append({"engine": eng, "error": str(exc)[:200]})
                log.warning("KB retrieval via %s failed: %s", eng, exc)
        call["duration_ms"] = int((time.perf_counter() - started) * 1000)
        terms = _terms(query)
        result = []
        for h in hits:
            cid = f"KB:{h['id']}"
            item = {"citation": cid, "title": h.get("title") or h["id"], "snippet": _snippet(h.get("content") or "", terms),
                    "reference": h.get("reference"), "score": h.get("score"), "source": h.get("source")}
            self.hits[cid] = {**item, "kb": kb}
            result.append(item)
        call["hits"] = [{"citation": r["citation"], "score": r["score"], "source": r["source"]} for r in result]
        self.calls.append(call)
        return {"kb": kb, "query": query, "hits": result,
                "note": "informative; backend rule set decides reportability/category/deadlines"}

    def as_function(self):
        def search_knowledge_base(kb: str, query: str, top: int = 5) -> str:
            return json.dumps(self.search(kb, query, top), ensure_ascii=False, default=str)

        return search_knowledge_base

    def instruction(self) -> str:
        return INSTRUCTION[self.mode].replace("{kbs}", ", ".join(self.allowed))

    # ---------------------------------------------------------------- pre-retrieval (no tool support)
    def preretrieve(self, ctx: dict) -> list[dict]:
        """Deterministic queries from the case context for models without tool calling (e.g. gpt-6.2-astra via Chat
        Completions): same audit record, the agent receives the hits as grounding."""
        out = []
        for kb, query in build_queries(self.agent_name, ctx):
            if kb in self.allowed:
                res = self.search(kb, query, 3)
                out.append({"kb": kb, "query": query, "hits": res.get("hits", [])})
        return out

    # ---------------------------------------------------------------- audit
    def summary(self, output: dict) -> dict:
        cited = sorted(set(CITATION.findall(json.dumps(output, ensure_ascii=False, default=str))))
        resolved = [c for c in cited if f"KB:{c}" in self.hits]
        return {"mode": self.mode, "allowed_kbs": list(self.allowed), "queries": self.calls,
                "retrieved": len(self.hits), "cited": [f"KB:{c}" for c in cited],
                "citations_resolved": [f"KB:{c}" for c in resolved],
                "citations_unresolved": [f"KB:{c}" for c in cited if c not in resolved],
                "citation_precision": round(len(resolved) / len(cited), 3) if cited else None}

    def evidence(self, output: dict) -> list[dict]:
        """Cited KB hits as evidence entries (claim/quote/source + citation id) - referenceable in the rationale."""
        cited = set(CITATION.findall(json.dumps(output, ensure_ascii=False, default=str)))
        return [{"claim": h["title"], "quote": h["snippet"], "source": f"Foundry IQ {h['kb']} ({h['source']})",
                 "citation": cid, "reference": h.get("reference")}
                for cid, h in self.hits.items() if cid[3:] in cited]


def _keywords(text: str | None, n: int = 12) -> str:
    seen = []
    for t in _terms(text or ""):
        if t not in seen and not t.isdigit():
            seen.append(t)
    return " ".join(seen[:n])


def build_queries(agent_name: str, ctx: dict) -> list[tuple[str, str]]:
    device = ctx.get("device") or {}
    product = " ".join(x for x in (device.get("trade_name"), device.get("device_family")) if x)
    narrative = _keywords(ctx.get("narrative") or (ctx.get("signal") or {}).get("narrative"))
    med = ctx.get("medical") or {}
    outcomes = " ".join(med.get("outcomes") or []) if isinstance(med, dict) else ""
    regulatory = ("schwerwiegendes Vorkommnis Meldepflicht Frist MDR Art. 87 MDCG 2023-3 "
                  + ("Tod " if "DEATH" in outcomes else "") + product).strip()
    queries = [("regulatory", regulatory), ("product", f"{product} Risikomanagement IFU {narrative}".strip())]
    if agent_name == "medical_assessment":
        queries.append(("literature", f"{product} {narrative}".strip()))
    if agent_name == "regulatory_reporting":
        queries[0] = ("regulatory", f"{ctx.get('report_type') or 'MIR'} Meldung Inhalte Fristen MDR Art. 87 {product}".strip())
    return queries
