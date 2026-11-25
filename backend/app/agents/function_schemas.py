"""JSON schemas of the deterministic function tools of the Foundry agents (single source of truth).

The Foundry Agent Service (azure-ai-projects 2.x, prompt agents + Responses API) only accepts tools that are part of the
agent definition, so ``foundry/scripts/create_or_update_agents.py`` declares these schemas on every agent version and the
backend (``foundry.py``) executes the calls. Dependency-free: the script loads this file directly.
"""
from __future__ import annotations

FUNCTION_TOOLS: dict[str, dict] = {
    "lookup_device": {
        "description": "Look up the manufacturer's device master data by text, UDI-DI or lot number.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Free text mentioning the device"},
                "udi_di": {"type": "string", "description": "UDI-DI if known"},
                "lot_number": {"type": "string", "description": "Lot/batch number if known"},
            },
            "required": ["text"],
        },
    },
    "find_similar_signals": {
        "description": "Find similar historical signals of a device family.",
        "parameters": {
            "type": "object",
            "properties": {
                "device_family": {"type": "string"},
                "imdrf_codes": {"type": "string", "description": "Comma-separated IMDRF codes"},
                "text": {"type": "string"},
                "lot_id": {"type": "string"},
            },
            "required": ["device_family", "imdrf_codes", "text"],
        },
    },
    "event_series": {
        "description": "Quarterly event counts and implant exposure (8 baseline quarters + current).",
        "parameters": {
            "type": "object",
            "properties": {"device_family": {"type": "string"}, "imdrf_code": {"type": "string"}},
            "required": ["device_family"],
        },
    },
    "risk_management_hazard": {
        "description": "Return the documented hazard / expected side effect from the risk management file.",
        "parameters": {
            "type": "object",
            "properties": {"device_family": {"type": "string"}, "imdrf_code": {"type": "string"}},
            "required": ["device_family", "imdrf_code"],
        },
    },
    "get_product_technical_data": {
        "description": ("Product database (technical documentation): specifications, BOM/component tree (material, supplier, "
                        "component lots), design verification bench tests (standard, n, criterion, min/mean/max/SD, result), "
                        "risk-file hazards and – if a lot is given – the lot release QA record (NEAR_LIMIT/OOS values, "
                        "deviation/NCR/CAPA references, component lots)."),
        "parameters": {
            "type": "object",
            "properties": {
                "product": {"type": "string", "description": "Device id, UDI-DI, model, trade name or product code"},
                "lot_number": {"type": "string", "description": "Lot/batch number (optional)"},
            },
            "required": ["product"],
        },
    },
    "search_technical_docs": {
        "description": ("Search the technical documentation (technical specification, design verification reports, risk "
                        "management file, lot release records, construction/BOM, PMS/PMCF plan, IFU). Returns document "
                        "numbers for citation."),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search terms, e.g. 'battery capacity lot release'"},
                "product": {"type": "string", "description": "Optional product filter (trade name, code, UDI-DI)"},
            },
            "required": ["query"],
        },
    },
}

# Literature monitoring agent (pms-literature-screening): live search tools executed by
# backend/app/connectors/literature_screening.py against the official APIs (PubMed, Europe PMC, Crossref,
# ClinicalTrials.gov, openFDA). The agent refines its queries itself (iterative search).
_LIT_SEARCH_PARAMS = {
    "type": "object",
    "properties": {
        "query": {"type": "string", "description": "Search query in the source's syntax (boolean operators allowed)"},
        "since": {"type": "string", "description": "ISO date; only records published/indexed since then"},
        "max_results": {"type": "integer", "description": "1-20"},
    },
    "required": ["query"],
}
FUNCTION_TOOLS.update({
    "search_pubmed": {"description": "Live search in PubMed (NCBI E-utilities). Returns PMID, title, abstract, journal, "
                                     "publication types, DOI.", "parameters": _LIT_SEARCH_PARAMS},
    "search_europepmc": {"description": "Live search in Europe PMC (incl. preprints; flags open-access full text).",
                         "parameters": _LIT_SEARCH_PARAMS},
    "search_crossref": {"description": "Live metadata search in Crossref (DOI registry).", "parameters": _LIT_SEARCH_PARAMS},
    "search_clinicaltrials": {"description": "Live search in ClinicalTrials.gov v2 (incl. terminated/suspended studies "
                                             "and results).", "parameters": _LIT_SEARCH_PARAMS},
    "search_openfda": {"description": "Live search in openFDA device adverse events (MAUDE) and recalls.",
                       "parameters": _LIT_SEARCH_PARAMS},
    "fetch_fulltext": {
        "description": "Fetch the open-access full text (Europe PMC) of a publication by PMCID or DOI. Only open access.",
        "parameters": {"type": "object", "properties": {"pmcid": {"type": "string"}, "doi": {"type": "string"}},
                       "required": []},
    },
})
LITERATURE_TOOLS = ("search_pubmed", "search_europepmc", "search_crossref", "search_clinicaltrials", "search_openfda",
                    "fetch_fulltext", "lookup_device")
CORE_TOOLS = ("lookup_device", "find_similar_signals", "event_series", "risk_management_hazard")

# Foundry IQ retrieval as backend-executed function tool (FOUNDRY_IQ_TOOLS_ENABLED): every query, hit and citation is
# logged in the ledger. Knowledge areas per agent - never historical signals / precedents (stage-1 independence, the
# precedent channel is only the controlled stage 2); the Medical Verifier only gets normative content (blind second opinion).
KB_TOOL_AGENTS: dict[str, tuple[str, ...]] = {
    "medical_assessment": ("regulatory", "product", "literature"),
    "medical_verifier": ("regulatory", "product"),
    "risk_criticality": ("regulatory", "product"),
    "regulatory_reporting": ("regulatory", "product"),
}
FUNCTION_TOOLS["search_knowledge_base"] = {
    "description": ("Foundry IQ knowledge base retrieval (supplementary to the mandatory grounding in the input). "
                    "kb=regulatory: MDR/MDCG/UK MDR/IMDRF texts; kb=product: IFU, risk management file, PMS plan, FSCA; "
                    "kb=literature: publications/registries. Returns hits with a citation id - cite them in the rationale "
                    "as [KB:<id>]. Informative only: reportability, MDR category and deadlines are decided by the "
                    "backend rule set and are never overridden by retrieved text."),
    "parameters": {
        "type": "object",
        "properties": {
            "kb": {"type": "string", "enum": ["regulatory", "product", "literature"]},
            "query": {"type": "string", "description": "Natural-language search query"},
            "top": {"type": "integer", "description": "1-8 hits (default 5)"},
        },
        "required": ["kb", "query"],
    },
}

# Fabric (FABRIC_DATA_AGENT_ENABLED): PMS analytics (rates, Art. 88 indicators, CUSUM, family rates) as backend-executed
# function tool - Data Agent (natural-language Q&A over the semantic model) plus the deterministic pms_analytics views.
# Only for the agents that interpret statistics; never for the Medical Verifier (blind, no aggregated case outcomes).
FABRIC_TOOL_AGENTS: tuple[str, ...] = ("correlation", "risk_criticality")
FUNCTION_TOOLS["query_pms_analytics"] = {
    "description": ("Fabric PMS analytics (same calculation basis as the shared statistics in the input): PMS-plan "
                    "indicators (rate per 1,000 implants, 8-quarter baseline, exact Poisson p, CUSUM, breach), quarterly "
                    "rates of the device family and - with 'question' - the answer of the Fabric Data Agent. Returns "
                    "citation ids; cite them as [FABRIC:<id>]. Informative only: the shared statistics and the backend "
                    "rule set (reportability, MDR category, deadlines) stay authoritative."),
    "parameters": {
        "type": "object",
        "properties": {
            "device_family": {"type": "string", "description": "e.g. Hip, Knee, ICD, Stent, Heart Valve, Spine"},
            "imdrf_code": {"type": "string", "description": "optional IMDRF code to narrow the indicators/series"},
            "question": {"type": "string", "description": "optional natural-language question for the Fabric Data Agent"},
        },
        "required": ["device_family"],
    },
}


# Agent isolation (API contract Eval2 §2): the only authority on which function tools an agent may see and call.
# Enforced by the restricted tools view at pipeline.run_agent / learning.evalgate (tools.agent_boundary), by the Foundry
# provider (declared tools, tool-call execution, chat grounding) and by create_or_update_agents.py for the agent
# definitions. The Medical Verifier gets no history (similar signals), precedents or statistics; the Medical Assessment
# keeps find_similar_signals (controlled precedent use) but no statistics. Unknown agent -> no function tools.
AGENT_FUNCTION_TOOLS: dict[str, tuple[str, ...]] = {
    "signal_intake": ("lookup_device",),
    "medical_assessment": ("lookup_device", "find_similar_signals", "risk_management_hazard", "search_knowledge_base"),
    "medical_verifier": ("lookup_device", "risk_management_hazard", "search_knowledge_base"),
    "medical_reconciliation": (),
    "correlation": ("find_similar_signals", "event_series", "get_product_technical_data", "search_technical_docs",
                    "query_pms_analytics"),
    "risk_criticality": ("event_series", "get_product_technical_data", "search_knowledge_base", "query_pms_analytics"),
    "regulatory_reporting": ("search_knowledge_base",),
    "regulatory_reporting_psur": ("search_knowledge_base",),
    "literature_screening": LITERATURE_TOOLS,
    "deadline_watch": (),
}
# Blind agents: besides the allowlist, their input context is stripped of history, precedents and statistics.
BLIND_AGENTS: tuple[str, ...] = ("medical_verifier",)
# Medical agents (API contract Eval2 §6): similar signals only via the backend tool, without seriousness/IMDRF code of
# other cases and without precedent source cases (services.correlation_links); no hosted historical-signals index.
MEDICAL_AGENTS: tuple[str, ...] = ("medical_assessment", "medical_verifier", "medical_reconciliation")


def allowed_function_tools(agent_name: str) -> tuple[str, ...]:
    return AGENT_FUNCTION_TOOLS.get(agent_name, ())


def function_tool_dicts(names: tuple[str, ...] | None = None) -> list[dict]:
    """Responses-API function tool definitions (``{"type": "function", ...}``); default: the core PMS tools."""
    return [{"type": "function", "name": n, "description": FUNCTION_TOOLS[n]["description"],
             "parameters": FUNCTION_TOOLS[n]["parameters"], "strict": False}
            for n in (CORE_TOOLS if names is None else names)]
