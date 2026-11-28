"""Agent ``pms-literature-screening``: screens literature / registry hits for a search profile.

* ``MockLiteratureScreener`` (AGENT_PROVIDER=mock, local/CI): deterministic rules on title/abstract/full text.
* ``FoundryLiteratureScreener`` (AGENT_PROVIDER=foundry): Foundry prompt agent (Responses API, model/reasoning from
  ``AGENT_MODEL_LITERATURE`` / ``AGENT_REASONING_LITERATURE``; default gpt-6.1-terra, low). The agent can call the live
  search tools (``search_pubmed``, ``search_europepmc``, ``search_crossref``, ``search_clinicaltrials``,
  ``search_openfda``, ``fetch_fulltext``, ``lookup_device``) to refine its queries; the backend executes them against
  the official APIs. Records the agent finds this way become hits as well. Function calling is required, so a
  chat-completions-only model (gpt-6.2-astra) is rejected for this agent.

Output per hit: classification, confidence, rationale (agent output language, en|de), citations (quotes), hazards. Any failure -> fail-safe:
hits go to the manual screening queue.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import date, timedelta
from typing import Any, Callable

from ..agents.base import AGENT_VERSIONS, AgentError, Timer, prompt_hash
from ..agents.profiles import model_profile
from .literature_sources import SOURCES, Query
from .matching import PLACEHOLDER_TOKENS

log = logging.getLogger(__name__)

AGENT = "literature_screening"
CLASSES = ("CASE_REPORT_OWN_DEVICE", "SAFETY_SIGNAL_DEVICE_CLASS", "STATE_OF_THE_ART", "IRRELEVANT")
MAX_TOOL_ROUNDS = 6
BATCH = 8

CASE_TERMS = [r"case report", r"case of a", r"we report", r"we present", r"a \d{2}-year-old", r"patient (?:was|underwent|presented)",
              r"adverse event report", r"\bmaude\b", r"recall", r"revision surgery", r"explant", r"fallbericht"]
ADVERSE_TERMS = [r"fractur", r"thrombos", r"migrat", r"loosening", r"debond", r"depletion", r"failure", r"malfunction",
                 r"complication", r"death", r"revision", r"oversens", r"inappropriate shock", r"leak", r"restenosis",
                 r"terminated", r"suspended", r"withdrawn", r"adverse"]
SOTA_TERMS = [r"systematic review", r"meta-analys", r"guideline", r"randomi[sz]ed", r"registry", r"cohort", r"consensus",
              r"long-term outcomes?", r"follow-up", r"comparative"]


def _find(patterns: list[str], text: str) -> list[str]:
    return [p for p in patterns if re.search(p, text, re.I)]


def _quote(text: str, term: str, width: int = 110) -> str | None:
    m = re.search(re.escape(term) if not any(c in term for c in "\\[(?") else term, text, re.I)
    if not m:
        return None
    a, b = max(0, m.start() - width // 2), min(len(text), m.end() + width // 2)
    return ("…" if a else "") + text[a:b].strip() + ("…" if b < len(text) else "")


def hit_text(hit: dict) -> str:
    return " ".join(x for x in (hit.get("title"), hit.get("abstract"), (hit.get("fulltext") or "")[:20000]) if x)


def mock_classify(profile: dict, hit: dict, lang: str | None = None) -> dict:
    """Deterministic screening used for local/CI and as fail-safe baseline (rationale in ``lang``; default: system)."""
    from ..i18n import L, normalize, system_agent_language

    lang = normalize(lang) or system_agent_language(None)
    text = hit_text(hit)
    low = text.lower()
    own = [t for t in profile.get("trade_names") or [] if t and t.lower() in low]
    mf = profile.get("manufacturer")
    words = (mf or "").lower().split()
    mf_key = " ".join(words[:2]) if len(words) > 1 and words[0] in PLACEHOLDER_TOKENS else " ".join(words[:1])
    if mf_key and mf_key in low:
        own.append(mf)
    device = [t for t in profile.get("device_terms") or [] if t.lower() in low]
    hazards = [t for t in profile.get("hazard_terms") or [] if t.lower() in low]
    case = _find(CASE_TERMS, text)
    adverse = _find(ADVERSE_TERMS, text)
    sota = _find(SOTA_TERMS, text)
    pubtype = (hit.get("publication_type") or "").lower()
    if "case reports" in pubtype:
        case.append(L(lang, "Publikationstyp Case Reports", "publication type Case Reports"))
    cites: list[dict] = []

    def cite(term: str) -> None:
        q = _quote(text, term)
        if q and len(cites) < 3:
            cites.append({"hit_id": hit["hit_id"], "quote": q})

    if own and (case or adverse or hazards):
        for t in own[:1] + hazards[:1] + adverse[:1]:
            cite(t)
        conf = 0.9 if (case and (hazards or adverse)) else 0.8 if case or hazards else 0.65
        return {"classification": "CASE_REPORT_OWN_DEVICE", "confidence": conf, "own_device_mentioned": True,
                "hazards": hazards, "citations": cites,
                "rationale": L(lang, "Eigenes Produkt genannt", "Own device mentioned") + f" ({', '.join(dict.fromkeys(own))})"
                             + ((L(lang, "; Fall-/Ereignisbezug", "; case/event reference") + f" ({', '.join(case[:2])})") if case else "")
                             + ((L(lang, "; Gefährdung: ", "; hazard: ") + ", ".join(hazards or adverse[:2])) if hazards or adverse else "")
                             + "."}
    if own:
        cite(own[0])
        return {"classification": "STATE_OF_THE_ART", "confidence": 0.6, "own_device_mentioned": True, "hazards": [],
                "citations": cites,
                "rationale": L(lang, f"Eigenes Produkt genannt ({own[0]}), aber kein Ereignis/keine Gefährdung "
                                     "erkennbar – Stand der Technik/klinische Daten, manuell prüfen.",
                               f"Own device mentioned ({own[0]}), but no event/hazard identifiable – state of the art/"
                               "clinical data, review manually.")}
    if device and (hazards or (adverse and not sota)):
        for t in device[:1] + (hazards or adverse)[:2]:
            cite(t)
        conf = min(0.92, 0.66 + 0.08 * len(hazards) + (0.05 if case else 0) + (0.04 if len(device) > 1 else 0))
        return {"classification": "SAFETY_SIGNAL_DEVICE_CLASS", "confidence": round(conf, 2), "own_device_mentioned": False,
                "hazards": hazards, "citations": cites,
                "rationale": L(lang, f"Gerätetyp ({device[0]}) mit Sicherheitsbefund ({', '.join(hazards or adverse[:2])}); "
                                     "kein eigenes Produkt genannt → Trend-/PSUR-Input und Übertragbarkeitsprüfung.",
                               f"Device type ({device[0]}) with safety finding ({', '.join(hazards or adverse[:2])}); "
                               "own device not mentioned → trend/PSUR input and transferability check.")}
    if device and sota:
        cite(device[0])
        return {"classification": "STATE_OF_THE_ART", "confidence": 0.78, "own_device_mentioned": False, "hazards": hazards,
                "citations": cites,
                "rationale": L(lang, f"Studie/Übersicht zum Gerätetyp ({device[0]}; {sota[0]}) ohne "
                                     "spezifischen Sicherheitsbefund → Stand der Technik (PSUR/CER).",
                               f"Study/review on the device type ({device[0]}; {sota[0]}) without a specific safety "
                               "finding → state of the art (PSUR/CER).")}
    if device:
        cite(device[0])
        return {"classification": "STATE_OF_THE_ART", "confidence": 0.55, "own_device_mentioned": False, "hazards": [],
                "citations": cites,
                "rationale": L(lang, f"Gerätetyp ({device[0]}) erwähnt, Relevanz unklar – manuell prüfen.",
                               f"Device type ({device[0]}) mentioned, relevance unclear – review manually.")}
    return {"classification": "IRRELEVANT", "confidence": 0.85, "own_device_mentioned": False, "hazards": [], "citations": [],
            "rationale": L(lang, "Weder eigenes Produkt noch Gerätetyp aus dem Suchprofil im Titel/Abstract.",
                           "Neither own device nor device type from the search profile in title/abstract.")}


class ToolBox:
    """Live search tools exposed to the agent (executed by the backend against the official APIs)."""

    def __init__(self, client, since: date, lookup_device: Callable[..., Any] | None = None, max_results: int = 10):
        self.client, self.since, self.max_results = client, since, max_results
        self.lookup = lookup_device
        self.discovered: dict[str, dict] = {}
        self.calls: list[dict] = []

    def _search(self, code: str, query: str, since: str = "", max_results: int = 0) -> str:
        src = SOURCES[code]
        try:
            d = date.fromisoformat(since) if since else self.since
        except ValueError:
            d = self.since
        n = max(1, min(int(max_results or self.max_results), 20))
        q = Query(terms=[query], kind="OWN" if code == "OPENFDA" else "CLASS")
        # free-text query from the agent: pass through as-is (boolean syntax of the source)
        q.boolean = lambda field="": query  # type: ignore[method-assign]
        q.text = lambda: query  # type: ignore[method-assign]
        records = src.search(self.client, q, d, n)
        self.calls.append({"tool": f"search_{code.lower()}", "query": query, "since": d.isoformat(), "results": len(records)})
        out = []
        for r in records:
            self.discovered.setdefault(r["source_id"], r)
            out.append({"hit_id": r["source_id"], "title": r["title"], "abstract": (r.get("abstract") or "")[:1200],
                        "date": str(r.get("publication_date") or ""), "type": r.get("publication_type"), "doi": r.get("doi"),
                        "open_access": r.get("open_access"), "pmcid": r.get("pmcid")})
        return json.dumps(out, ensure_ascii=False)

    def functions(self) -> dict[str, Callable[..., str]]:
        def search_pubmed(query: str, since: str = "", max_results: int = 0) -> str:
            return self._search("PUBMED", query, since, max_results)

        def search_europepmc(query: str, since: str = "", max_results: int = 0) -> str:
            return self._search("EUROPEPMC", query, since, max_results)

        def search_crossref(query: str, since: str = "", max_results: int = 0) -> str:
            return self._search("CROSSREF", query, since, max_results)

        def search_clinicaltrials(query: str, since: str = "", max_results: int = 0) -> str:
            return self._search("CTGOV", query, since, max_results)

        def search_openfda(query: str, since: str = "", max_results: int = 0) -> str:
            return self._search("OPENFDA", query, since, max_results)

        def fetch_fulltext(pmcid: str = "", doi: str = "") -> str:
            if not pmcid:
                return json.dumps({"error": "Volltext nur für Open-Access-Artikel mit PMCID (Europe PMC)"})
            res = SOURCES["EUROPEPMC"].fulltext(self.client, pmcid)  # type: ignore[attr-defined]
            self.calls.append({"tool": "fetch_fulltext", "pmcid": pmcid, "ok": bool(res)})
            return json.dumps({"pmcid": pmcid, "text": res[0][:15000]} if res else {"error": "kein Open-Access-Volltext"})

        def lookup_device(text: str, udi_di: str = "", lot_number: str = "") -> str:
            return json.dumps(self.lookup(text, udi_di or None, lot_number or None) if self.lookup else None, default=str)

        return {f.__name__: f for f in (search_pubmed, search_europepmc, search_crossref, search_clinicaltrials,
                                        search_openfda, fetch_fulltext, lookup_device)}


class MockLiteratureScreener:
    provider = "mock"

    def screen(self, profile: dict, hits: list[dict], toolbox: ToolBox | None = None,
               lang: str | None = None) -> tuple[list[dict], dict]:
        with Timer() as t:
            results = [{"hit_id": h["hit_id"], **mock_classify(profile, h, lang)} for h in hits]
        return results, self.meta(t.ms)

    def meta(self, ms: int, **extra) -> dict:
        return {"agent_name": AGENT, "agent_version": AGENT_VERSIONS[AGENT], "provider": self.provider, "model": "mock-rules",
                "prompt_hash": prompt_hash(AGENT), "duration_ms": ms, **extra}


class FoundryLiteratureScreener(MockLiteratureScreener):
    provider = "foundry"

    def __init__(self, foundry_provider) -> None:
        self.fp = foundry_provider
        self.prof = model_profile(AGENT)
        if self.prof.invocation == "chat_completions":
            raise AgentError(AGENT, f"Modell {self.prof.model} unterstützt hier kein Function Calling – "
                                    "AGENT_MODEL_LITERATURE auf gpt-6.1-terra/gpt-6.1-sol setzen")
        self._ref: tuple[str, str] | None = None

    def _agent_ref(self) -> tuple[str, str]:
        if self._ref:
            return self._ref
        from ..agents.base import load_prompt
        from ..agents.function_schemas import LITERATURE_TOOLS, function_tool_dicts

        name = "pms-literature-screening"
        project = self.fp.project
        try:
            version = str(project.agents.get(agent_name=name).versions.latest.version)
        except Exception as exc:  # noqa: BLE001
            if "not found" not in str(exc).lower() and "404" not in str(exc):
                raise
            from azure.ai.projects.models import PromptAgentDefinition, Reasoning  # type: ignore

            v = project.agents.create_version(
                agent_name=name, metadata={"profile": AGENT, "reasoning_effort": self.prof.reasoning_effort},
                definition=PromptAgentDefinition(model=self.prof.deployment, instructions=load_prompt(AGENT),
                                                 reasoning=Reasoning(effort=self.prof.reasoning_effort),
                                                 tools=function_tool_dicts(LITERATURE_TOOLS),
                                                 text={"format": {"type": "json_object"}}))
            version = str(v.version)
        self._ref = (name, version)
        return self._ref

    def screen(self, profile: dict, hits: list[dict], toolbox: ToolBox | None = None,
               lang: str | None = None) -> tuple[list[dict], dict]:
        from ..i18n import normalize, output_language_instruction, system_agent_language

        name, version = self._agent_ref()
        ref = {"agent_reference": {"name": name, "version": version, "type": "agent_reference"}}
        functions = toolbox.functions() if toolbox else {}
        usage = {"input_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0}
        payload = {"profile": profile, "hits": [{k: (v[:3000] if isinstance(v, str) else v) for k, v in h.items()
                                                 if k in ("hit_id", "source", "title", "abstract", "fulltext", "publication_type",
                                                          "publication_date", "journal", "doi")} for h in hits]}
        content = ("Input (JSON):\n" + json.dumps(payload, ensure_ascii=False, default=str)
                   + "\nRespond only with a JSON object that conforms to the output schema."
                   + output_language_instruction(normalize(lang) or system_agent_language(None)))
        with Timer() as t:
            try:
                resp = self.fp.openai.responses.create(input=[{"role": "user", "content": content}], extra_body=ref)
                for _ in range(MAX_TOOL_ROUNDS):
                    u = getattr(resp, "usage", None)
                    if u:
                        usage["input_tokens"] += u.input_tokens or 0
                        usage["output_tokens"] += u.output_tokens or 0
                        usage["reasoning_tokens"] += getattr(getattr(u, "output_tokens_details", None), "reasoning_tokens", 0) or 0
                    calls = [o for o in (resp.output or []) if getattr(o, "type", None) == "function_call"]
                    if not calls:
                        break
                    outputs = []
                    for c in calls:
                        fn = functions.get(c.name)
                        try:
                            result = fn(**json.loads(c.arguments or "{}")) if fn else json.dumps({"error": f"unknown tool {c.name}"})
                        except Exception as exc:  # noqa: BLE001 - tool errors are reported back to the model
                            result = json.dumps({"error": str(exc)[:300]})
                        outputs.append({"type": "function_call_output", "call_id": c.call_id, "output": result[:30000]})
                    resp = self.fp.openai.responses.create(input=outputs, previous_response_id=resp.id, extra_body=ref)
                else:
                    raise AgentError(AGENT, f"more than {MAX_TOOL_ROUNDS} tool rounds")
            except AgentError:
                raise
            except Exception as exc:  # noqa: BLE001
                raise AgentError(AGENT, f"Foundry call failed: {str(exc)[:300]}") from exc
            if getattr(resp, "status", None) != "completed":
                raise AgentError(AGENT, f"response status {getattr(resp, 'status', None)}")
            from ..agents.foundry import _extract_json

            try:
                out = _extract_json(resp.output_text or "")
            except Exception as exc:  # noqa: BLE001
                raise AgentError(AGENT, f"invalid JSON output: {exc}") from exc
        results = []
        for r in out.get("results") or []:
            if not isinstance(r, dict) or r.get("classification") not in CLASSES:
                continue
            try:
                conf = max(0.0, min(1.0, float(r.get("confidence"))))
            except (TypeError, ValueError):
                conf = 0.0
            results.append({"hit_id": str(r.get("hit_id")), "classification": r["classification"], "confidence": conf,
                            "rationale": str(r.get("rationale") or "")[:4000], "citations": r.get("citations") or [],
                            "hazards": r.get("hazards") or [], "own_device_mentioned": bool(r.get("own_device_mentioned"))})
        meta = self.meta(t.ms, model=getattr(resp, "model", None) or self.prof.deployment, deployment=self.prof.deployment,
                         reasoning_effort=self.prof.reasoning_effort, foundry_agent=f"{name}:{version}", usage=usage,
                         response_id=resp.id, summary=out.get("summary"), additional_queries=out.get("additional_queries"),
                         tool_calls=toolbox.calls if toolbox else [])
        return results, meta


def get_screener():
    from ..agents import get_provider

    p = get_provider()
    if getattr(p, "name", "") == "foundry":
        return FoundryLiteratureScreener(p)
    return MockLiteratureScreener()


def default_since(days: int) -> date:
    return date.today() - timedelta(days=days)
