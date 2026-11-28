# /foundry – Agent definitions, prompts and evals (Azure AI Foundry)

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

| Folder / file | Content |
|---|---|
| `agents/*.yaml` | Definition per agent: name `pms-<agent>`, version, model deployment, temperature, tools |
| `prompts/*.md` | System prompts (**single source of truth**). Copy in the backend image: `backend/app/agents/prompts` |
| `evals/*.jsonl` | Golden datasets per agent (derived from `/samples`) |
| `scripts/create_or_update_agents.py` | Creates or updates the agents in the Foundry project (DefaultAzureCredential) |
| `scripts/evals.py` | `build` generates the eval datasets, `run` evaluates a running backend (mock or foundry) |

## Agents

| Agent | Foundry name | Model (env, reasoning) | Tools |
|---|---|---|---|
| Signal Intake | `pms-signal-intake` | `gpt-6.1-terra` (`AGENT_MODEL_INTAKE`, low) | `lookup_device` (function). Field extraction by LLM (value, confidence, quote); Content Understanding only for scans/images (`EXTRACTION_MODE`, `CU_ENABLED`, see [docs/README.de.md](../docs/README.de.md) (German)) |
| Medical Assessment | `pms-medical-assessment` (v1.6.0) | `gpt-6.2-astra` (`AGENT_MODEL_MEDICAL`, high) | Hosted AI Search: only `product-knowledge` (one index per agent); `regulatory-corpus` only via `search_knowledge_base` with `FOUNDRY_IQ_TOOLS_ENABLED` (regulatory/product/literature, then replaces the index tools), `risk_management_hazard`, `find_similar_signals` (sanitised: without severity, IMDRF codes and precedent source cases). No `historical-signals` index and no `kb-pms-*` MCP tools (see agent isolation) |
| Medical Verifier | `pms-medical-verifier` | `gpt-6.1-sol` (`AGENT_MODEL_MEDICAL_VERIFIER`, high) | Hosted AI Search: only `product-knowledge` (one index per agent); `regulatory-corpus` only via `search_knowledge_base` with `FOUNDRY_IQ_TOOLS_ENABLED` (regulatory/product, then replaces the index tools), `risk_management_hazard`, `lookup_device`. No historical signals, precedents or statistics (see agent isolation); independent second opinion, comparison → `dissent` |
| Correlation | `pms-correlation` | `gpt-6.1-sol` (`AGENT_MODEL_CORRELATION`, medium) | AI Search `historical-signals`, Fabric data agent (optional), `find_similar_signals`, `event_series` |
| Risk & Criticality | `pms-risk-criticality` (v1.5.0) | `gpt-6.1-sol` (`AGENT_MODEL_RISK`, high) | Foundry IQ `kb-pms-regulatory`, `event_series`. Statistics and rule set are deterministic; conservative resolution (stricter category, shorter deadline) |
| Regulatory Reporting | `pms-regulatory-reporting` (v1.2.0) | `gpt-6.1-terra` (`AGENT_MODEL_REPORTING`, medium) | Foundry IQ `kb-pms-regulatory` and `kb-pms-product` |
| PSUR conclusion | `pms-regulatory-reporting-psur` | `gpt-6.1-sol` (`AGENT_MODEL_REPORTING_PSUR`, high) | Same as Regulatory Reporting |
| Deadline Watch | `pms-deadline-watch` | – | None. Deadline logic is deterministic (Container Apps job) |
| Literature screening | `pms-literature-screening` | `gpt-6.1-terra` (`AGENT_MODEL_LITERATURE`, medium) | Function tools `search_pubmed`, `search_europepmc`, `search_crossref`, `search_clinicaltrials`, `search_openfda`, `fetch_fulltext`, `lookup_device` (live API calls by the backend). Requires tool calling, hence not `gpt-6.2-astra`. See `docs/pilot/connectors.md` |

The `historical-signals` index contains the seed profiles and, with `HISTORICAL_INDEX_LIVE_ENABLED=true`, signals pushed live from Azure SQL (pseudonymised, without eval data, duplicates and reporting decision). Details: `docs/pilot/fabric-add-on.md`, section 9.

Reasoning effort per agent via `AGENT_REASONING_<NAME>`; the deployment names match the model names.
`create_or_update_agents.py` reads the same variables and stores `reasoning_effort` in the agent metadata.

Besides the structured fields, the **Medical Assessment Agent** delivers a detailed medical-technical
rationale (`rationale`, Markdown, 9 mandatory sections) and `rationale_sections[]` with citations. If the rationale
in the LLM response is shorter than 400 characters, the backend generates a rationale deterministically
(`rationale_origin=deterministic_fallback`).

**Basic principle:** The LLM assesses and justifies. Statistics, MDR criticality, deadlines and reporting channel come
**deterministically** from the backend (statistics module, YAML rule sets). All decisions are made by humans.

## Function tools
Function tools are only documented in the YAML files. The backend binds the implementations on every run
(`ToolSet` + `enable_auto_function_calls` in `backend/app/agents/foundry.py`), so that schema and code always match.

### Agent isolation (allowlist per agent)
Which function tools an agent may see and call is defined solely by `AGENT_FUNCTION_TOOLS` in
`backend/app/agents/function_schemas.py` (API contract Eval2 §2):
- `create_or_update_agents.py` aborts before any Azure call if a YAML file declares a function tool outside the
  allowlist or the Medical Verifier declares a hosted tool other than the indexes `product-knowledge` /
  `regulatory-corpus`. Only allowed function tools are published.
- The backend only executes allowed tool calls (`run_agent`, eval gate and Foundry provider). If an older agent version
  that has not yet been re-provisioned requests another tool, the model receives an error message instead of a
  result, and the backend writes a warning to the log.
- The Medical Verifier gets neither `find_similar_signals` nor `event_series` or `query_pms_analytics`. Its
  input also contains no precedents, similar signals or statistics. Only Correlation and
  Risk & Criticality receive statistics: `shared_statistics` from the backend's `stats_snapshot` (with `FABRIC_ANALYTICS_ENABLED` from the
  consistency-checked Fabric views, otherwise Azure SQL), as a fallback a quarterly series (`event_series`) from Azure SQL and,
  with `FABRIC_DATA_AGENT_ENABLED`, `query_pms_analytics`. Medical Assessment receives neither `event_series` nor statistics
  in the grounding.

## Foundry IQ
The knowledge bases `kb-pms-regulatory` and `kb-pms-product` are created by `infra/scripts/setup_search.py`, which the azd postprovision hook runs.
They are connected as the MCP tool `knowledge_base_retrieve`, via a RemoteTool project connection
(`kb-pms-regulatory-mcp` / `kb-pms-product-mcp`, ProjectManagedIdentity) to
`{AZURE_SEARCH_ENDPOINT}/knowledgebases/<kb>/mcp`, see
[Connect Foundry IQ to Agent Service](https://learn.microsoft.com/azure/foundry/agents/how-to/foundry-iq-connect).
If this connection does not exist, the script uses the underlying index (`product-knowledge` /
`regulatory-corpus`) via the AI Search connection `aisearch`. Only one AI Search index is possible per agent;
further ones are reported as a note.

### Audited Foundry IQ retrieval (`FOUNDRY_IQ_TOOLS_ENABLED`, default `false`)
The backend does not see hosted MCP or AI Search calls, so they do not end up in the ledger. If the flag
is set, the function tool `search_knowledge_base(kb, query, top)` replaces these hosted KB and index tools
(`create_or_update_agents.py` filters them out). The backend executes every query itself
(`backend/app/agents/kb_retrieval.py`).
- **Hybrid:** The existing backend grounding remains mandatory context, e.g. device, rules, series and similarity
  (per agent only as the allowlist permits, see agent isolation). KB retrieval is added as a supplement, driven by the agent.
- **Engines:**
  - Preferably `kb`, the Foundry IQ retrieve API (`/knowledgebases('<kb>')/retrieve`, minimal effort, one
    knowledge source each).
  - Fallback 1: `index`, the AI Search index directly.
  - Fallback 2: `local`, the seed corpus. For tests and offline operation, this can be forced with
    `FOUNDRY_IQ_RETRIEVAL=local`.
- **Audit:** Every `AGENT_RUN` contains `kb_retrieval`:
  - mode and allowed KBs;
  - per query: query, engine, fallbacks, duration and hits (citation ID, score, source);
  - cited, resolved and unresolved citations as well as the citation precision.

  Span attributes: `pms.kb.queries` and `pms.kb.citations_unresolved`.
- **Citations:** The agents cite hits as `[KB:<id>]` in the rationale and evidence. Cited hits are adopted by the
  backend as an evidence entry with citation ID and text excerpt; IDs that cannot be resolved are logged.
- **Hard rules take precedence:** KB texts are for information only. Reportability, MDR category and deadlines are still determined by
  the rule set, as is the deterministic risk assessment. The risk LLM can only make the result stricter.
- **Scope per agent** (`KB_TOOL_AGENTS`):

  | Agent | KBs |
  |---|---|
  | `medical_assessment` | regulatory, product, literature |
  | `medical_verifier` | regulatory, product |
  | `risk_criticality` | regulatory, product |
  | `regulatory_reporting(_psur)` | regulatory, product |

  For each KB, only its own knowledge source is queried. Hits from `ks-historical-signals` or
  `pms-precedents` are always filtered out by the backend, because `kb-pms-regulatory` and `kb-pms-product` also include
  `ks-historical-signals`.
- **Verifier stays blind:** It gets access to regulatory texts and device documentation, because that is normative or
  manufacturer knowledge, comparable to the rule set. It gets no access to:
  - precedents;
  - historical signals and earlier reporting decisions;
  - literature, because case reports can anchor like precedents.

  Its independence relates to the first assessment and earlier case decisions, not to the normative texts.
  This is also why the `kb-pms-*` MCP tools, `historical-signals` and `find_similar_signals` were removed from
  `medical_verifier.yaml`.
- **Medical Assessment from v1.5.0 (API contract Eval2 §6):** Similar cases come only via `find_similar_signals`.
  For medical agents, the backend returns only title, source, similarity and reasons there, i.e. no severity,
  no IMDRF codes and no source cases of precedents (status ≠ `RETIRED`). Precedent knowledge comes only via the
  QA-approved precedent path. This is why the hosted index `historical-signals` and the
  `kb-pms-*` MCP tools have been removed from `medical_assessment.yaml`. As with the verifier, only `product-knowledge` is hosted
  (one index per agent); `regulatory-corpus` is only reachable via `search_knowledge_base` with `FOUNDRY_IQ_TOOLS_ENABLED`,
  which then replaces the index tools. `create_or_update_agents.py` aborts if a medical agent
  declares the index `historical-signals` or a Foundry IQ KB via MCP.
- **astra (Chat Completions, no tools):**
  - Default: The backend runs deterministic pre-queries (`build_queries`) and passes the hits along under
    `kb_retrieval` as grounding. The audit format stays the same; the mode is called `backend_preretrieval`.
  - The same applies to agent versions that do not yet declare the tool, i.e. before re-provisioning.
  - Alternative: switch only this agent to a tool-capable model via the Responses API, e.g.
    `AGENT_CHAT_COMPLETIONS_MODELS=""` and `AGENT_MODEL_MEDICAL=gpt-6.1-sol`. The A/B run shows whether this is worthwhile.
- **Recommendation for the infrastructure:** dedicated normative KBs without `ks-historical-signals`. Then the
  MCP endpoints can be used even without a backend filter without breaking the blinding.

Activation: set `FOUNDRY_IQ_TOOLS_ENABLED=true` in the backend and run `create_or_update_agents.py` with
the flag set. For this, the backend identity needs *Search Index Data Reader* on the search service.

## Usage
```powershell
pip install -r foundry/requirements.txt
azd env get-values > .env   # or set environment variables (AZURE_AI_PROJECT_ENDPOINT, AZURE_SEARCH_ENDPOINT, ...)
az login

python foundry/scripts/create_or_update_agents.py --dry-run     # show resolved definitions
python foundry/scripts/create_or_update_agents.py                # create/update all agents
python foundry/scripts/create_or_update_agents.py --agent medical_assessment
python foundry/scripts/create_or_update_agents.py --sync-prompts # only copy prompts into the backend
```
Anyone who changes a prompt must then run `--sync-prompts`. The test `backend/tests/test_foundry_defs.py`
checks that both copies match. Every agent run stores the `promptHash` (SHA-256) in the ledger (`audit_event`).

## Evals
```powershell
python foundry/scripts/evals.py build                                         # golden datasets from /samples (mock, SQLite, in-process)
python foundry/scripts/evals.py run --base-url http://localhost:8000/api      # against a running backend
python foundry/scripts/evals.py run --agent medical_assessment --min-pass 0.9
```
The following are checked:
- Signal Intake: duplicate, UDI-DI, lot, PII
- Medical Assessment: harm, individual incident, device relation, causality, IMDRF annexes, length and sections of the rationale
- Risk & Criticality: category, deadline, channel
- Correlation: correlations found

The expected values from concept, section 12 (`expected` in the sample files) take precedence over the mock results.
For the assessment in Foundry (Groundedness, Relevance), the JSONL files can also be uploaded directly as an evaluation
dataset.

### A/B run Foundry IQ (flag off vs. on)
```powershell
# A: backend with FOUNDRY_IQ_TOOLS_ENABLED=false, B: the same backend after switching to true (+ agents re-provisioned)
$env:PMS_API_TOKEN = az account get-access-token --scope api://<api-app-id>/access_as_user --query accessToken -o tsv
python foundry/scripts/evals.py run --base-url https://<host>/api --label iq-off --out ab_off.json --min-pass 0
python foundry/scripts/evals.py run --base-url https://<host>/api --label iq-on  --out ab_on.json  --min-pass 0
python foundry/scripts/evals.py compare ab_off.json ab_on.json --price-in 2 --price-out 8 --price-kb-query 0.001 --out ab.json
```
`run --out` reads the `AGENT_RUN` entries from the ledger for each case (`/cases/{id}/audit`). The following are measured:

| Metric | Meaning |
|---|---|
| Decision accuracy | Category, deadline and channel against the gold set |
| Medical accuracy | Medical assessment against the gold set |
| Evidence recall | Coverage of the expected normative and device documents (`expected_evidence`: MDR Art. 2/87, MDCG 2023-3, jurisdiction, device fact sheet, if applicable Art. 120), split into retrieved and cited |
| Citation precision | Share of resolved hits among all cited hits |
| Latency | p50/p95 per agent run, case duration |
| Cost | Tokens × price plus KB queries × price |

Please mark eval cases as usual so that they do not influence the correlation in production.

### A/B run Fabric (`FABRIC_ANALYTICS_ENABLED` / `FABRIC_DATA_AGENT_ENABLED`)
Same procedure with the labels `fabric-off` / `fabric-on`. `run --out` additionally reads `fabric_retrieval` from the
`AGENT_RUN` entries; `compare` reports Fabric queries, engines, fallbacks, citation precision and tool latency (p50).
Run the consistency check (`python -m app.jobs.fabric_consistency`) beforehand. Details and combined matrix:
[`docs/pilot/fabric-add-on.md`](../docs/pilot/fabric-add-on.md), section 6.
