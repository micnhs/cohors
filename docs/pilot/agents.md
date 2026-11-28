# AI agents in the PMS prototype "Cohors": tasks, methods and data basis

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

This document describes each of the nine AI agents of the prototype for post-market surveillance (PMS) and vigilance of
class III implants (markets EU, IE, GB, NI). For each agent, it states **what** the agent does, **why** and **at which
point in the process**. It also describes **how** the agent works (model, tools, guardrails) and **on which data** it
works: content, data volume, technical service and the reason for choosing that service.

The basis is the code from the integration state of 2026-11-21 onwards. In case of discrepancies, the code prevails.
The data volumes were checked live and read-only on **2026-11-21** in the environment `rg-<name>` (AI Search,
Foundry agents, backend configuration) or derived from the seed files in the repo. The source is stated in each case.

> All product, patient and event data are fictional pilot data. Regulatory content consists of own summaries,
> not legal text.

---

## 1. Overview

![Overview: agents, orchestrator, human review and data sources](../diagrams/ai-agents-overview.svg)

*Source: [`docs/diagrams/ai-agents-overview.mmd`](../diagrams/ai-agents-overview.mmd), PNG:
[`ai-agents-overview.png`](../diagrams/ai-agents-overview.png)*

### 1.1 How the agents work together

- **The agents do not talk to each other directly.** The backend (`backend/app/services/pipeline.py`) controls the flow.
  It calls each agent individually, checks its JSON result, stores it as an `AgentAssessment` with an
  audit event (model, reasoning effort, prompt hash, output hash) and passes the required parts on to the next
  agent. Each step is committed individually. This makes every intermediate state traceable, and a case can be
  recomputed from `MEDICAL`, `CORRELATION` or `RISK` onwards.
- **The case assessment runs strictly sequentially**, not in parallel: Intake → Medical stage 1 → (stage 2
  precedent reconciliation) → Verifier → statistics snapshot → Correlation → Risk → human review. The verifier does run
  *after* stage 2, but it works **blind**: without the results of stage 1/2, precedents, similar signals,
  statistics and Fabric context. Since the core version of 2026-11-23, this isolation has been enforced in the code
  (tool allowlist per agent, context filter, abort of the setup script on violations). It only takes effect live with the
  re-provisioning of the agents at the deploy on Tue 2026-11-24 (see 2.4).
- **Numbers and deadlines never come from the LLM.** Rates, confidence intervals, trend tests, reporting categories and deadlines
  are computed deterministically by the backend (rule packs, `stats.py`). The LLM agents interpret, justify and
  propose. Where they propose a category, this proposal may only tighten the result.
- **People decide.** Every case ends in the status `MEDICAL_REVIEW`. After that, RA decides on reportability.
  Reports are approved by the PRRC under the four-eyes principle. Only then does a report go to the EUDAMED gateway (in the pilot a
  simulator).
- **Fail-safe:** If a mandatory agent does not deliver a valid result (timeout, invalid JSON, more than 8 tool rounds),
  the backend sets the case to manual assessment (`AI_FAILED`) with a provisional deadline of 10 days. This is the
  shortest deadline for a serious incident and therefore the safe assumption.

### 1.2 Overview table

| # | Agent (Foundry name, version) | Process step / trigger | Model · reasoning | Data sources | Output → recipient |
|---|---|---|---|---|---|
| 1 | `signal_intake` (`pms-signal-intake` 1.3.0) | New signal (hospital, patient, EUDAMED, authority/FSN, literature) | gpt-6.1-terra · low | SQL master data (`lookup_device`), deterministic PII and duplicate logic | structured fields, duplicate flag → orchestrator (create case or `DUPLICATE`) |
| 2a | `medical_assessment` (1.6.0) = stage 1 | Case `TRIAGED` | gpt-6.2-astra · high (Chat Completions) | pre-computed by the backend: RMF excerpt; no statistics, technical or Fabric data (allowlist). Foundry object: hosted only `product-knowledge` (one index per agent), `regulatory-corpus` only via `search_knowledge_base` (`FOUNDRY_IQ_TOOLS_ENABLED`), sanitised `find_similar_signals` | Outcomes, severity, causality, IMDRF codes, missing information → normaliser → stage 2 / Verifier |
| 2b | `medical_reconciliation` (1.1.0) = stage 2 | After stage 1, only if QA-approved precedents exist | gpt-6.2-astra · high (Chat Completions) | max. 3 precedents from `pms-precedents` (AI Search) or SQL | Reconciliation, proposed changes → guard → final medical assessment |
| 2c | `medical_verifier` (1.4.0) | After stage 1/2, blind (enforced in the code, live from the deploy on 2026-11-24, see 2.4) | gpt-6.1-sol · high | AI Search hosted only `product-knowledge` (one index per agent), `regulatory-corpus` only via `search_knowledge_base` (`FOUNDRY_IQ_TOOLS_ENABLED`); SQL tools (RMF, master data); no similar signals | second assessment → `consensus.compare_medical` → on dissent, ledger + medical review |
| 3 | `correlation` (1.4.0) | After Medical, with shared statistics snapshot | gpt-6.1-sol · medium | AI Search `historical-signals`, SQL (`find_similar`, `event_series`, technical data), `product-knowledge` (technical docs), optional Fabric (`query_pms_analytics`) | Summary, notifications, technical assessment → Risk |
| 4 | `risk_criticality` (1.5.0) | After Correlation | gpt-6.1-sol · high | AI Search `regulatory-corpus`, SQL (`event_series`, technical data), rule packs, optional Fabric (`query_pms_analytics`) | Justification + own category (tightening only) → deadline, `AI_ASSESSED` → medical review |
| 5 | `regulatory_reporting` (1.2.0) / `…-psur` (1.2.0) | After the human decision "reportable" or PSUR creation | terra · medium / sol · high | AI Search `regulatory-corpus` (KB regulatory + product) | Free-text sections for MIR, FSCA, MTR, PSR, PSUR → PRRC approval |
| 6 | `deadline_watch` (1.1.0) | Scheduled job (`caj-pms-deadline-watch`) | Agent created in Foundry, **job runs deterministically** | SQL `deadline`, `case` | Escalations at 50/75/90/100 % of the deadline → alerts, audit |
| 7 | `literature_screening` (1.1.0) | Scheduled job (`caj-pms-literature-watch`) | gpt-6.1-terra · low (code default), **dev: medium** | External APIs: PubMed, Europe PMC, Crossref, ClinicalTrials.gov, openFDA; SQL master data | Classification + confidence → signal, transfer review, SOTA, filter or manual screening |

*The versions come from `foundry/agents/*.yaml` of release 1.0.1 (agent prompts in English). On 2026-11-21, the existing
Foundry agents in the project `pms-pilot` matched the YAML state of that time (query of the agent list via REST, read-only). The
1.0.1 versions reach the Foundry project only when `foundry/scripts/create_or_update_agents.py` runs again (manual step after the
deployment); they were not checked live for this document.*

### 1.3 Azure architecture

The three images below show the current state of the environment `rg-<name>`, as of 2026-11-21. They are based
on `infra/` (Bicep/azd) and a read-only query of the resource group (NSG rules, App Gateway and WAF configuration,
private endpoints, DNS zones). The images use official Microsoft icons, graphically unchanged: the Azure Architecture
Icons (V25) and, for token issuance in `cohors-architecture`, the Microsoft Entra ID icon from the Microsoft Entra
architecture icons (Oct 2023). V25 has no icon for Microsoft Entra ID itself or for Microsoft Fabric. Otherwise, Entra ID
is shown with the V25 identity icons (app registration, roles, managed identities). Fabric appears without an icon, as a
grey, dashed box in `cohors-architecture` and `cohors-agents-dataflow`. Sources and terms:
[THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).

| Image | Content | Files |
|---|---|---|
| Overall picture | All services, network, backend components, agents, external systems, 19 numbered flows | [`cohors-architecture.drawio`](../diagrams/cohors-architecture.drawio) · [PNG](../diagrams/cohors-architecture.png) · [SVG](../diagrams/cohors-architecture.svg) |
| Network detail | VNet, subnets, NSG rules, App Gateway (listeners, path rules, probes, WAF), internal ingress, private endpoints with IPs, private DNS zones, egress | [`cohors-network.drawio`](../diagrams/cohors-network.drawio) · [PNG](../diagrams/cohors-network.png) · [SVG](../diagrams/cohors-network.svg) |
| Agents and data flow | Triggers, backend orchestration, 10 Foundry agents in process order, human decisions, data sources per agent | [`cohors-agents-dataflow.drawio`](../diagrams/cohors-agents-dataflow.drawio) · [PNG](../diagrams/cohors-agents-dataflow.png) · [SVG](../diagrams/cohors-agents-dataflow.svg) |

The `.drawio` files can be opened and edited with [draw.io](https://www.drawio.com/) (desktop or web). The
flow legend is directly below each image.

![Azure architecture Cohors (overall picture)](../diagrams/cohors-architecture.png)

**Key points from the current state:**

- **Entry:** The only public entry point is the public IP of the Application Gateway (WAF_v2, autoscale 1–2). The WAF
  runs in Prevention mode with Microsoft Default Rule Set 2.1 and Bot Manager 1.1. HTTP 80 is redirected with a 301 to
  HTTPS. The TLS certificate comes from Key Vault via `pe-kv`.
- **Routing:** `/` goes to the frontend, `/api/*` to the backend, `/gateway/*` and `/sim/*` to the EUDAMED simulator. The target
  is in each case the internal ingress of the Container Apps environment (static IP <cae-static-ip>). The NSG of the subnet `aca`
  only allows the subnet of the App Gateway (10.40.0.0/24) on 80/443.
- **Private:** SQL (ledger), Key Vault and Blob Storage have public access disabled. They can only be reached via
  private endpoints (<pe-ip>) and the private DNS zones.
- **Public endpoints with Entra auth:** ACR, AI Search and Foundry are connected without Private Link in the pilot.
  Access always uses the Entra token of the managed identity `id-pms-apps`. There is no NAT Gateway and no firewall.
  Outbound traffic uses the default egress of the environment.
- **Agents:** The ten Foundry agents are only called by the backend (see 1.1). The backend executes function
  tools. The agents query AI Search via the project connection `aisearch`. The Foundry IQ knowledge bases exist,
  but in dev they are not yet connected as an agent tool.
- **Fabric** is disabled in dev (`FABRIC_DATA_AGENT_ENABLED=false`) and only drawn in as the target state.
- **Not shown:** An Event Grid system topic on the storage account. It exists in the resource group but is not
  used by the pilot code.

![Network detail](../diagrams/cohors-network.png)

![Agents and data flow](../diagrams/cohors-agents-dataflow.png)

---

## 2. Agents in detail

### 2.1 `signal_intake`: Signal intake

**Task and purpose.** The agent converts an incoming raw signal (free text from a hospital, patient report,
EUDAMED incident, FSN from an authority or case report from the literature) into a structured record. It
extracts device, UDI-DI, lot, event date, event description, patient condition and reporting source.
Reason: Under MDR Art. 87, the reporting deadline starts with the manufacturer's awareness ("awareness date"). Signals must therefore be
in the system immediately, completely and without duplicate entries. The same report often arrives via several channels
(e.g. hospital and EUDAMED). Reports counted twice would distort the trend statistics under Art. 88.

**Where in the process.** This is the first step. It starts as soon as a signal arrives via API, UI, connector or literature job
(status `RECEIVED` → `PROCESSING`). Result:
- **Duplicate:** The signal gets the status `DUPLICATE` and is linked to the existing case. If this
  case was waiting for information (`INFO_REQUESTED`), it goes back to `MEDICAL_REVIEW`.
- **New:** The backend creates a case (`RECEIVED` → `TRIAGED`) with a patient pseudonym `PSN-<sha256>` and
  starts the medical assessment.

**Methods.**
- The **deterministic base** (`MockProvider`) always runs first: PII redaction, duplicate key and
  master data lookup. The LLM agent then places its extraction (`extracted_fields`) **on top**. The backend merges
  the two.
- If the LLM fails, the deterministic result is used. If that fails too, a regex redaction redacts
  personal data. The LLM is therefore only a quality improvement here and not a prerequisite.
- Small, fast model (terra, reasoning low), because the task is extraction and does not require deliberation.

**Data basis.**

| Source | Content | Volume | Service | Why this service |
|---|---|---|---|---|
| Tool `lookup_device` | Device master data: device, family, UDI-DI, lots, certificate, manufacturer | 7 devices, 18 lots (seed) | Azure SQL, direct table query via backend function | The assignment of UDI-DI or lot must be **exact** (key comparison). Semantic similarity would be wrong here, because a "similar" device is a different device. |
| Duplicate logic | Comparison with existing (non-historical) signals | all signals in `signal` | Azure SQL | The duplicate key is a SHA-256 over device, event date, age, sex and lot. If device or date is missing, the normalised description is hashed instead (`mock.py`). An exact key comparison is auditable and reproducible. |

---

### 2.2 `medical_assessment`: Medical assessment, stage 1

**Task and purpose.** The agent assesses the incident medically: what happened to the patient (outcomes), is it
**serious** within the meaning of MDR Art. 2(58) and MDCG 2023-3, is a **relation to the device** possible
(causality according to MDCG 2023-3, section on causality assessment), which **IMDRF codes** fit (Annex A problem,
Annex E/F clinical consequences) and which information is missing. This assessment drives all further steps:
severity and causality determine whether an incident is reportable and which deadline applies (2, 10 or 15 days).

**Where in the process.** Second step, directly after case creation (`TRIAGED`). Its predecessor is Intake. Its successors are
stage 2 (if precedents exist) and the verifier.

**Methods.**
- Model **gpt-6.2-astra, reasoning high**. This model is called via **Chat Completions**, not via the
  Foundry Agent Service (`profiles.py`, `CHAT_COMPLETIONS_MODELS_DEFAULT`). The agent therefore makes **no** tool calls
  of its own. Beforehand, the backend pre-computes only the results that its tool allowlist permits
  (`function_schemas.AGENT_FUNCTION_TOOLS`, `foundry.py` `_grounding`):
  - Excerpt from the risk management file (ISO 14971) for the device family.
  - **No** event series or statistics (no `event_series` in the allowlist), **no** technical correlation
    or lot QA (no `get_product_technical_data`) and no Fabric analytics (`query_pms_analytics` is only enabled for
    Correlation and Risk).
  - With `FOUNDRY_IQ_TOOLS_ENABLED`, additionally a Foundry IQ retrieval from the regulatory corpus, product knowledge and
    literature. `historical-signals` and precedent sources are excluded for all agents
    (`kb_retrieval.FORBIDDEN_SOURCES`).
- The Foundry object `pms-medical-assessment` does have tools (hosted only `product-knowledge`, one index per
  agent; `risk_management_hazard`, `find_similar_signals`, `lookup_device`), but they are not
  used on this call path. `regulatory-corpus` can only be reached via `search_knowledge_base` with `FOUNDRY_IQ_TOOLS_ENABLED`; this
  replaces the index tools. `find_similar_signals` returns similar signals to medical agents **without** the `is_serious` and `imdrf_code`
  of other cases and without signals from precedent source cases (`CANDIDATE` or `APPROVED`,
  `services/correlation_links.py`). Since version 1.5.0 (release 1.0.1: 1.6.0), it no longer has a hosted index `historical-signals` and no
  Foundry IQ knowledge base via MCP (API contract v1.6 §6).
- **Prompt rule for literature (v1.5.0, worded identically in verifier 1.3.0; English since release 1.0.1: 1.6.0 and 1.4.0):** A publication about a single
  patient (case report) is an individual incident and is checked for reportability. Aggregated literature,
  authority communications and quality tests without a patient are not an individual incident. A publication's statement that the
  case has already been reported is no proof; the cross-check is done by the backend (`alreadyReported`) and a human.
- **Normaliser after the LLM:** IMDRF codes are checked against the catalogue (34 codes, `imdrf.py`). Annex F is
  derived deterministically from the outcomes. Loss of therapy in active implants is classified as serious
  (Art. 87(5), 10 days). The implicit category is derived. If the justification is shorter than 400 characters,
  the backend replaces it with a deterministic justification. Cases with a serious public health
  threat (SPHT) are handled separately.
- The backend then sets `imdrf_code` and `is_serious` on the signal. These fields feed into the trend statistics.

**Data basis.**

| Source | Content | Volume | Service | Why |
|---|---|---|---|---|
| RMF excerpt (`RISK_MANAGEMENT` in `tools.py`) | Known hazards per family and IMDRF code: expected yes/no, expected rate in %, IFU/RMF reference | 9 hazards across 6 families | in the backend code, mirrored in `product-knowledge` | Whether an event is a known side-effect must come exactly from the risk management file and not from a similarity search. |
| Event series, technical correlation, lot QA | – | – | **not** for stage 1 (allowlist since 2026-11-23) | Figures and technical data should not bias the initial medical assessment. They go to Correlation and Risk (2.5, 2.6). |
---

### 2.3 `medical_reconciliation`: Precedent reconciliation, stage 2

**Task and purpose.** The agent compares the independent result of stage 1 with up to **three
QA-approved, closed and pseudonymised precedents**. The goal is consistency: similar cases
should be assessed in the same way, and earlier corrections by medical review should flow into new cases
(learning loop, see [`learning-loop.md`](learning-loop.md)).
Stage 1 deliberately runs **without** precedents so that they do not influence the result in advance (anchoring effect).
Precedent candidates (e.g. PC1–PC4 from Eval2) only become precedents via the existing QA path under the
four-eyes principle; the backend rejects evaluation data with 409 (M6, as of 2026-11-23). PC4 only follows after the
expert decision on the loss-of-therapy threshold (E7 decided, user decision 2026-11-23).

**Where in the process.** Directly after stage 1. It only runs if `PRECEDENTS_ENABLED` is active (default: on) **and**
matching precedents were found. Otherwise the result of stage 1 applies.

**Methods.**
- gpt-6.2-astra, reasoning high, via Chat Completions, no tools. The backend passes in the stage-1 result and
  the precedents.
- Output: `analysis` and `proposed_changes`. A **deterministic guard** (`learning/precedents.py`) only allows
  changes to `causality`, `imdrf_A`, `imdrf_E` and `severity_note`. The locked fields are `severity`, `outcomes`,
  `is_serious`, `device_related`, `individual_incident`, `implied_category`, `reportability_tendency`, `category`,
  `deadline` and `reportable`. A precedent can therefore never change severity, reportability or deadline. The selection of
  precedents deliberately mixes different outcomes so that no one-sided pattern emerges. Differences from the
  current case are shown per dimension (outcome, device, failure mechanism, lot, jurisdiction).
- If stage 2 changes something, the result is saved as `final_assessment` and marked as "precedent-driven".
  The consensus comparison evaluates this marker.

**Data basis.**

| Source | Content | Volume | Service | Why |
|---|---|---|---|---|
| Index `pms-precedents` | QA-approved (role QA), closed (`CLOSED`, `CLOSED_NOT_REPORTABLE`, `ACKNOWLEDGED`), pseudonymised cases with family, outcome, failure mechanism and final assessment | **0 documents** (live, 2026-11-21) | Azure AI Search (hybrid). Fallback: SQL table `precedent` (status `APPROVED`) | Precedents are found via the **content similarity** of the incident, i.e. vector search. The SQL fallback ensures that stage 2 also works without a populated index. |

*Note: Because the index is empty, only the SQL fallback applies in dev. Whether precedents exist there depends on
the QA approvals. SQL could not be checked live (see 3.6).*

---

### 2.4 `medical_verifier`: Independent second assessment

**Task and purpose.** The agent assesses the same incident a second time, **without** the results of stage 1 and
stage 2 or the precedents in the input context. For this it uses a **different model** (gpt-6.1-sol instead of astra). Reason: Errors in severity
or causality lead directly to a missed or incorrect report. An independent second opinion makes
uncertainty visible and directs the medical reviewer's attention to contested cases.

**Independence: enforced in the code, live from the deploy on 2026-11-24.** The requirement is an assessment independent of
case history, precedent decisions, statistics and Fabric context (API contract v1.6 §6, §18 item 3). Since the
core version of 2026-11-23, the code enforces this in several places:
- **Tool allowlist:** The verifier may only call `lookup_device`, `risk_management_hazard` and (with
  `FOUNDRY_IQ_TOOLS_ENABLED`) `search_knowledge_base` (`function_schemas.AGENT_FUNCTION_TOOLS`).
  `AgentToolsView` (`tools.py`) raises `ToolNotAllowedError` for other tools, and `foundry.py` only executes
  permitted tools. `find_similar_signals`, `event_series` and `query_pms_analytics` are blocked.
- **Context filter:** For blind agents (`BLIND_AGENTS = ("medical_verifier",)`), `isolate_ctx` removes, among other things,
  precedents, similar signals, statistics, event series, Fabric analytics and results of stage 1/2 and
  Correlation from the input context. `agent_boundary` is the common boundary for `pipeline.run_agent` and the
  eval gate.
- **Knowledge retrieval:** Foundry IQ only supplies regulatory and product sources to the verifier; `historical-signals` and
  precedent sources are excluded for all agents (`kb_retrieval.FORBIDDEN_SOURCES`).
- **Provisioning:** `foundry/scripts/create_or_update_agents.py` aborts if an agent declares function tools outside
  its allowlist or the verifier would have a hosted tool other than `product-knowledge` or
  `regulatory-corpus` (`isolation_violations`).

**Live state:** The verifier version 1.1.0 created on 2026-11-21 still declared `find_similar_signals`. The isolation
only takes effect in the Foundry project with the re-provisioning at the deploy on Tue 2026-11-24. Whether the old paths were actually used in
Eval2 is not proven.

**Where in the process.** After stage 1 and stage 2, before Correlation. It can be switched on and off via `MEDICAL_VERIFIER_ENABLED` (on in dev).

**Methods.**
- Foundry Agent Service (Responses API, `agent_reference pms-medical-verifier`). The model calls function tools;
  the backend executes them (max. 8 rounds).
- **Consensus comparison** (`consensus.compare_medical`): Deviations in reportability tendency, category, deadline or
  causality count as **dissent**. The backend then writes `MEDICAL_DISSENT` to the ledger and marks whether the
  dissent arose from precedents. Deviations only in the IMDRF code or severity count as
  `CODE_MISMATCH`.
- If the verifier fails, **no** fail-safe is triggered. It is a control and not a mandatory step.

**Data basis.**

| Source | Content | Volume | Service | Why |
|---|---|---|---|---|
| Index `product-knowledge` (hosted tool) | IFU, RMF, specifications, design description, DV reports, lot records, PMS plans | 105 documents (live) | Azure AI Search, `vector_semantic_hybrid`, top 5 | The verifier should look things up in the device documentation itself, e.g. "Is oversensing listed as a complication in the IFU?". This is a question about **text passages**. |
| `risk_management_hazard`, `lookup_device` | RMF excerpt, master data | see 2.2 and 3.2 | Backend functions on SQL | exact values, see above. The verifier does not receive similar signals (`find_similar_signals`) (see above). |

*The YAML (v1.4.0) lists the indexes `product-knowledge` and `regulatory-corpus`, no Foundry IQ knowledge base
and no `historical-signals`. However, the provisioning script attaches **only one** AI Search index per agent as a
hosted tool, the first one in the YAML (`product-knowledge`). The agents reach further indexes only via
backend tools. With `FOUNDRY_IQ_TOOLS_ENABLED`, `search_knowledge_base` replaces the index tools. For other agents, the script
only attaches a Foundry IQ knowledge base as an MCP tool if a RemoteTool connection
exists. In the dev project there was none on 2026-11-21, only the connections `aisearch`, `pmsstorage` and
`appinsights`.*

---

### 2.5 `correlation`: Correlation with historical signals and technical data

**Task and purpose.** The agent checks whether the individual case is part of a pattern: same lot, same
device family, same IMDRF code or similar event description. It also checks whether a technical cause
is plausible (design, lot, use). Reason: MDR Art. 88 requires the reporting of statistically significant increases
(trend report). Art. 89 requires root cause analysis and, where applicable, corrective actions (FSCA). A cluster in a
lot can also be grounds for a serious public health threat (SPHT, 2 days).

**Where in the process.** After the medical block. Beforehand, the backend computes a statistics snapshot **once**
(`stats_snapshot`). Correlation and Risk receive **the same figures**. After Correlation, the backend creates the
`CaseImdrf` rows and starts Risk.

**Methods.**
- gpt-6.1-sol, reasoning medium, Foundry Agent Service with function tools.
- The backend first computes **candidates** deterministically (`find_similar`, statistics, technical correlation).
  The LLM only adds `summary`, `notifications` and `technical_assessment`. All figures remain those of the backend.
- `find_similar` is an SQL hybrid score: same lot 0.35, same family 0.15, IMDRF overlap 0.25,
  token Jaccard of the description 0.25, threshold 0.4. The code states explicitly that this is the pilot substitute for a
  similarity search at the individual signal level. Since the version of 2026-11-23 (M5, contract v1.6 §6), the backend hides
  `SIMILAR_CASE` links below `CORRELATION_SIMILARITY_THRESHOLD` (0.80, still configurable; E5 decided,
  user decision 2026-11-23) on read: they
  do not appear in the correlation list and do not count as similar incidents in the MIR. The stored
  agent output remains unchanged. Literature, authority communications, links of the same lot and
  duplicates are not affected.
- Technical attribution (`technical/service.py`): hazard → component (BOM) → DV tests → lot QA, NCR and CAPA
  → hypothesis DESIGN, LOT, USE or UNDETERMINED. This is explicitly a **hypothesis** for the root cause analysis and
  not a finding.
- After processing, `evaluate_trends` checks the indicators of the PMS plan. If they are exceeded, the backend
  deterministically creates a trend case.

**Data basis.**

| Source | Content | Volume | Service | Why |
|---|---|---|---|---|
| Index `historical-signals` (hosted tool) | Condensed profiles of the reporting history per device family × IMDRF code (see 3.1) | 11 documents (live) | Azure AI Search, hybrid (vector + full text + semantic ranking) | The agent should recognise patterns in **free text** ("does this resemble known courses of events?"). Semantic search is built for this. |
| `find_similar_signals`, `event_series` | Individual historical and current signals, quarterly time series | 134 historical signals + ongoing signals (seed) | Azure SQL via backend | Lot, counting and time series need exact filters and counting rules. Only then are the figures reproducible and auditable. |
| `get_product_technical_data` | Specification, components, tests, lot QA | 6 devices, 18 lot records | Azure SQL (product tables) via backend | Structured relationships between component, test and lot |
| `search_technical_docs` | Technical documents (DV reports, specifications) | Part of the 105 `product-knowledge` documents | AI Search `product-knowledge` (filter on technical types), fallback SQL keyword search | Full-text passages in technical reports |
| Fabric data agent (optional) | Analytics over mirrored SQL data (ontology, KPI model) | – | Fabric IQ, **disabled in dev** (`FABRIC_DATA_AGENT_ENABLED=false`, no connection) | For questions across many devices and periods, e.g. "which lots from the same component delivery also have reports?" (see 3.5) |

---

### 2.6 `risk_criticality`: Criticality, reporting category and deadline

**Task and purpose.** The agent determines the **reporting category** and **deadline** per market. Categories:
SPHT (2 days), death or unanticipated serious deterioration (10 days), other serious incident
(15 days), trend, not serious, expected side-effect, not device-related, insufficient information and
not an individual incident. It also justifies the category in a traceable way. Reason: MDR Art. 87(3)–(5), UK MDR 2002 and
the HPRA requirements set staggered deadlines. A wrong category means a late report.

**Where in the process.** Last AI step of the case assessment, after Correlation. The backend then sets the status
`AI_ASSESSED`, creates the deadline (provisionally 15 days for `INSUFFICIENT_INFORMATION`) and hands over to
`MEDICAL_REVIEW` (human review).

**Methods.**
- gpt-6.1-sol, reasoning high.
- **The deterministic result is authoritative:** The backend first computes `rules.classify` with the rule pack
  of the market (EU-MDR-2026.11.2, IE-HPRA-2026.11.2, GB-UKMDR-2026.11.2, NI) and the statistics. The result goes to
  the agent as `deterministic_result`. The agent returns a justification and a category of its own. The backend
  then recalculates with `resolve_conservative`: if the stricter category or shorter deadline wins, it is adopted.
  **The LLM can only tighten the result, never relax it** (`foundry.py`, `risk`).
- SPHT is detected via positive indicators or a cluster in the same lot of at least `min_cluster_same_lot` (EU: 3).

**Data basis.**

| Source | Content | Volume | Service | Why |
|---|---|---|---|---|
| Index `regulatory-corpus` (hosted tool) | Summaries of MDR, MDCG 2023-3, MIR 7.3.1, IMDRF AET, UK MDR | 15 documents (live) | Azure AI Search, hybrid | For the **justification with a source reference**. The agent cites which rule applies. |
| Rule packs (`rules/packs/*.yaml`) | Categories, deadlines, SPHT thresholds, market specifics | 4 packs, version 2026.11.2 | deterministic in the backend, versioned | Deadlines are legal requirements and must be exact, versioned and testable. |
| `shared_statistics`, `event_series` | Rate per 1,000 implants, Poisson test, CUSUM, trend breach | see 3.2 | Azure SQL + `stats.py` | exact, reproducible statistics |
| `get_product_technical_data` | Technical and lot data | see 2.5 | Backend | structured data |

![Detail: Correlation and Risk with data sources](../diagrams/ai-agents-correlation-risk.svg)

---

### 2.7 `regulatory_reporting` and `regulatory_reporting_psur`: Report drafts

**Task and purpose.** The agent writes the **free-text sections** of regulatory reports: MIR form 7.3.1
(incident description, root cause analysis, actions), FSCA/FSN, trend report (MTR), PSR and the conclusion of the PSUR under
Art. 86. The backend fills in structured fields (codes, deadlines, master data) itself. Reason: These texts take a lot of
time, but they must be consistent with the case assessment.

**Where in the process.** Only **after** the human decision: RA classifies the case as reportable in the review,
or a PSUR is created. The draft goes to the PRRC for approval (four-eyes principle, Art. 15).
After that, it is submitted to the EUDAMED gateway (a simulator in the pilot).

**Methods.**
- Default: gpt-6.1-terra, reasoning medium. **PSUR:** separate Foundry agent `pms-regulatory-reporting-psur` with
  gpt-6.1-sol, reasoning high and the same prompt. The PSUR conclusion summarises a lot of data and needs more
  deliberation.
- The LLM only writes text. It does not decide on reportability and does not calculate any metrics.

**Data basis.**

| Source | Content | Volume | Service | Why |
|---|---|---|---|---|
| Index `regulatory-corpus` (hosted tool) | Form and content requirements | 15 documents | Azure AI Search | Text requirements with source reference |
| Case context from the backend | Assessment, correlation, risk, decisions, metrics | 1 case or PSUR period | Azure SQL via backend | The figures in the report must be the same as in the ledger. |

*According to the YAML, both knowledge bases are to be connected (`kb-pms-regulatory`, `kb-pms-product`). Live, because of the
one-index rule, only `regulatory-corpus` is connected (see note in 2.4).*

---

### 2.8 `deadline_watch`: Deadline monitoring

**Task and purpose.** Monitors all open reporting deadlines and escalates in good time. A missed deadline is a
direct breach of Art. 87.

**Where in the process.** Scheduled Container Apps job `caj-pms-deadline-watch`, independent of the individual case.

**Methods.** `pms-deadline-watch` (terra, low) is created in Foundry. However, the job calls **no LLM**
(`jobs/deadline_watch.py`, model `deterministic`). It calculates the elapsed share of each deadline and, at
**50 % INFO, 75 % ESCALATION, 90 % CRITICAL and 100 % OVERDUE**, creates a warning and the audit event
`DEADLINE_ESCALATED`. Rationale: Deadlines are pure arithmetic and must not depend on a model.

**Data basis.** Azure SQL `deadline` and `case` (ledger tables), direct query.

---

### 2.9 `literature_screening`: Literature monitoring

**Task and purpose.** Searches scientific literature and public registers for case reports on own devices,
safety signals of the same device class and state-of-the-art information. Reason: MDR Annex III and the PMS plan
require the systematic evaluation of literature. A case report on an own device is a vigilance signal.

**Where in the process.** Scheduled job `caj-pms-literature-watch` (connector job `literature`, interval per source). Depending
on the result, a signal is created (source `LITERATURE`), which then runs through the normal flow from Intake onwards.

**Methods.**
- gpt-6.1-terra, code default reasoning low. **In dev, `AGENT_REASONING_LITERATURE=medium` is set.** Foundry
  Agent Service, max. 6 tool rounds. The backend executes the API calls.
- Classification with confidence. Routing by the threshold `LITERATURE_CONFIDENCE_THRESHOLD` (default 0.75):
  `CASE_REPORT_OWN_DEVICE` → signal, `SAFETY_SIGNAL_DEVICE_CLASS` → transfer review, `SOTA` → state of the art,
  `IRRELEVANT` → filtered, below the threshold → manual screening.

**Data basis.**

| Source | Content | Service | Why |
|---|---|---|---|
| PubMed, Europe PMC, Crossref, ClinicalTrials.gov, openFDA | Live literature and registers | external REST APIs, called by the backend | Current literature is only available at the source. A copy in the index would quickly be out of date. |
| `fetch_fulltext` | Full text of freely accessible articles | external API | The abstract is often not enough for the assessment. |
| `lookup_device` | own devices, families, brands | Azure SQL | To reliably distinguish own devices from competitor devices |
| Index `literature` | fictional sample literature | AI Search, 5 documents | Only demo and knowledge base content, not part of the screening |

---

### 2.10 Deterministic components without an LLM

| Component | Task | Where |
|---|---|---|
| FSN fetch (`caj-pms-fsn-fetch`, daily) | Safety notices from BfArM, HPRA, MHRA and ANSM. Routing: own device → signal (`AUTHORITY`), similar competitor device → transfer review, otherwise filtered. Duplicates ±90 days. | `connectors/fsn_service.py` |
| EUDAMED master data sync (`caj-pms-masterdata-sync`, weekly) | public EUDAMED API `/actors`, `/udi`. PII is removed, discrepancies become review tasks. | `connectors/` |
| EUDAMED gateway (`ca-pms-eudamed-gateway`) | Simulator for the submission (filing, acknowledgement) | `infra/` |
| Rule packs 2026.11.2 | Category and deadline per market | `rules/` |
| IMDRF binding | Catalogue check (34 codes), Annex F from outcomes | `imdrf.py` |
| Statistics | one-sided exact Poisson test, rate per 1,000 implants with Garwood 95 % CI, Poisson CUSUM (k = 0.5, h = 4), PMS indicators THRESHOLD, POISSON, CUSUM; baseline 8 quarters + current | `stats.py`, `tools.stats_snapshot` |
| Learning loop | Precedents (QA four-eyes), pattern job with change proposals (stricter → rule, more lenient → prompt hint only), eval gate (no regression), overlay only for approved proposals | `learning/` |

![Detail: Medical block with stage 1, stage 2 and verifier](../diagrams/ai-agents-medical.svg)

---

## 3. Data sources in detail

### 3.1 What is `historical-signals`?

`historical-signals` is an index in Azure AI Search. It contains the **condensed reporting history** of own
devices. Each document is **one profile**: one device family × one IMDRF problem code. It summarises all
pseudonymised, fictional historical reports of this combination over **9 quarters (2024-Q4 to 2026-Q4)**:
count, typical courses of events, severity, reportability, markets.

- **Volume:** **11 documents** (counted live on 2026-11-21). 5 profiles are serious, 6 not serious.
- **Fields:** `id`, `title`, `content` (summary), `deviceFamily`, `udiDi`, `imdrfCodes`, `seriousness`,
  `reportable`, `markets`, `lastUpdated` and `contentVector` (3,072 dimensions, `text-embedding-3-large`,
  HNSW/cosine). In addition, there is a semantic configuration on `title` and `content` (`infra/search/pms-search.json`).
- **Origin:** generated by `samples/knowledge/build_knowledge.py`, uploaded by `infra/scripts/setup_search.py`
  from `samples/knowledge/historical-signals.jsonl`.
- **Underlying individual data:** **134 historical individual signals** in the SQL table `signal`
  (`is_historical = true`, status `ARCHIVED`), created by `backend/app/seed.py`:

| Family | IMDRF | Signals | | Family | IMDRF | Signals |
|---|---|---|---|---|---|---|
| Hip (Gelvaro) | A0103 Loosening of Implant not Related to Bone-Ingrowth | 17 | | Stent (Jelmoran) | E0514 Thrombosis/Thrombus | 8 |
| Hip | A040101 Fracture | 3 | | Stent | A24 | 34 |
| Knee (Lorvinta) | E2330 Pain | 27 | | Heart Valve (AVTX) | E0514 Thrombosis/Thrombus | 5 |
| Knee | E1615 Joint Laxity | 5 | | Heart Valve | A24 | 23 |
| ICD (Dunvoral) | A070504 Premature Discharge of Battery | 2 | | Spine (SpinaDisc) | A010402 | 3 |
| ICD | A070909 Oversensing | 7 | | **Total** | | **134** |

The IMDRF codes in this table are labelled with their official English IMDRF terms;
the English IMDRF term from Release 2026 is authoritative (catalogue `backend/app/seed_data/imdrf_codes.json`).

**Why two representations?** The profiles in the index answer the question "**Have we seen something like this before?**"
in terms of content and semantics. A few well-described documents are enough for this, and vector search finds them even with
different wording. The individual signals in SQL answer "**exactly how many, in which lot, in which quarter?**".
That needs exact filters, counting rules and denominators (implantations). A similarity search does not deliver
complete and reproducible counts.

### 3.2 Azure SQL (operational database and ledger)

`sql-pms-<suffix>/pmsdb`, reachable only via private endpoint, Entra ID authentication.

| Area | Tables (selection) | Seed volume | Use |
|---|---|---|---|
| Master data | `device_master`, `lot`, `actor`, `certificate`, `imdrf_code`, `pms_plan_indicator` | 7 devices (incl. legacy Dunvoral ICD, MDD), 18 lots (17 active + 1 legacy), 6 actors, 5 certificates, 34 IMDRF codes, 6 PMS indicators | `lookup_device`, rule packs, trend indicators |
| Exposure (denominator) | `lot_exposure` | per lot × market (EU 70 %, IE 5 %, GB 20 %, NI 5 %) × 9 quarters. Implantations per quarter: AVTX 600, Jelmoran 5,000, Gelvaro 4,000, Lorvinta 3,500, SpinaDisc 800, Dunvoral 900 | Rate per 1,000 implants, Poisson expected value |
| Signals and cases | `signal`, `case`, `case_signal`, `case_link`, `case_imdrf`, `agent_assessment`, `trend_signal`, `alert` | 134 historical signals + ongoing ones | Counting, similarity, case file |
| Learning loop | `precedent`, `change_proposal`, `gold_case` | depends on QA approvals | Stage 2, pattern job, eval gate |
| Technical data | `product_technical`, `product_spec`, `design_component`, `verification_test`, `lot_release`, `lot_qa_record`, `lot_component`, `risk_hazard`, `technical_document` (seed from `technical_data.json`) | 6 devices, 54 documents (18 lot records, 6 each of TECH_SPEC, DV, RMF, PMS plan, IFU, design description), 142 tests, 50 components, 24 hazards | technical correlation |
| Ledger (updatable) | `case`, `regulatory_report`, `submission`, `deadline` | – | Status with full version history |
| Ledger (append-only) | `audit_event`, `review_decision`, `reportability_decision`, `ai_correction`, `gold_set_version`, `eval_gate_run`, `shadow_run` | – | Evidence for the authority and the notified body |

**Counting rules for the statistics:** Only the sources HOSPITAL, PATIENT and EUDAMED count. Duplicates and eval data
(`is_eval_data`) are excluded.

**Why SQL and not an index or Fabric?** The case assessment needs **exact, transactional and auditable**
data. Azure SQL Ledger makes every change cryptographically verifiable. For vigilance decisions, this is more important
than convenience in queries. The agents **never directly** access SQL, but only via backend functions with
fixed parameters (no LLM-generated SQL queries).

### 3.3 Azure AI Search: Indexes

All indexes use the same schema (`infra/search/pms-search.json`): full text, vector (3,072 dimensions,
`text-embedding-3-large`, integrated vectorizer) and semantic ranking. Agents query in
`vector_semantic_hybrid` mode (top 5).

| Index | Content | Documents (live 2026-11-21) | Composition | Used by |
|---|---|---|---|---|
| `regulatory-corpus` | own summaries of the regulations | **15** | MDR 2017/745: 10, MDCG 2023-3: 2, MIR 7.3.1: 1, IMDRF AET: 1, UK MDR 2002: 1; jurisdictions EU 12, GB/NI/IE 1 each | Risk, Reporting |
| `product-knowledge` | Product and technical documentation | **105** | Types: RMF 21, BATCH_RECORD 22, IFU 13, DESIGN_VERIFICATION 13, PMS_PLAN 12, TECH_SPEC 12, DESIGN_DESCRIPTION 12. Families: ICD 20, Heart Valve 18, Hip 18, Stent 17, Knee 17, Spine 15. Of these, 83 sections from 54 technical PDFs (`technical-docs.jsonl`) | Verifier, Medical (optional Foundry IQ retrieval), Correlation (`search_technical_docs`) |
| `literature` | fictional sample literature | **5** | 1 article each for 5 families (not Knee) | Knowledge base `kb-pms-product` |
| `historical-signals` | Reporting history profiles | **11** | see 3.1 | Correlation |
| `pms-precedents` | QA-approved precedents | **0** | only filled through QA approvals | Medical stage 2 |

*Caution: The file `backend/app/seed_data/knowledge` contains a smaller variant of `product-knowledge` with 22
documents. What is uploaded, however, is `samples/knowledge/*.jsonl`.*

**Why AI Search?** Questions such as "Is this complication in the IFU?", "Which rule applies to
loss of therapy?" or "Were there similar courses of events?" refer to **text passages** with varying wording.
Hybrid search combines keyword hits (codes, product names) with semantic similarity. Semantic
ranking moves the best passages to the top. The hits come back with their source, so that the agents can
cite them.

### 3.4 Foundry IQ knowledge bases

| Knowledge base | Knowledge sources (type `searchIndex`) |
|---|---|
| `kb-pms-product` | `ks-product-knowledge`, `ks-literature`, `ks-historical-signals` |
| `kb-pms-regulatory` | `ks-regulatory-corpus`, `ks-historical-signals` |

The knowledge bases bundle **several indexes behind one tool** (`knowledge_base_retrieve`): query planning across
several sources, extractive answers with citations. They work without a model of their own (extractive). **Status in dev:**
The knowledge bases exist in the Search service. As an MCP tool, however, they are **not** connected to the agents, because the
required RemoteTool connection is missing in the Foundry project. The provisioning script then falls back to **one** direct
index per agent (see 2.4). In the audited retrieval via `search_knowledge_base` (`FOUNDRY_IQ_TOOLS_ENABLED`),
the backend filters out the source `ks-historical-signals` for all agents (`kb_retrieval.FORBIDDEN_SOURCES`);
medical agents receive no knowledge base via MCP (`create_or_update_agents.py`, `isolation_violations`).

### 3.5 Microsoft Fabric: Ontology, semantic model, data agent (optional)

Fabric is the **analytical layer**, not the operational one. Azure SQL is replicated via mirroring into OneLake
(mirrored database `mdb_pms_sql`; views `pms_analytics.*` and `pms_ontology.*` on its SQL analytics endpoint).
The following build on this:

- **Ontology `PmsOntology` (Fabric IQ, preview):** 11 business entities (Actor, Certificate, DeviceMaster, Lot,
  Signal, Case, ImdrfCode, RegulatoryReport, Submission, TrendSignal, PmsPlanIndicator) with relationships such as
  *Lot Of Device*, *Signal About Lot*, *Case Based On Signal*, *Case Coded As*. In addition, there are 3 domain rules
  (denominator of the incidence rate, reporting deadline for serious incidents, trend breach requires a case).
  **Purpose:** questions about the **relationship chain device → lot → signal → case → report** in business terms
  ("which lots belong to case X?").
- **Semantic model `PmsAnalytics` (Direct Lake):** 39 DAX measures (rate per 1,000 implants, O/E, trend flags,
  AI override rate, acknowledged submissions). **Purpose:** **uniformly defined metrics** for
  the Power BI report, PSUR and agent answer, versioned as TMDL.
- **Data agent `pms-data-agent`:** NL2SQL/NL2DAX over the views `pms_ontology.*` of the mirrored database and the
  semantic model `PmsAnalytics`. It is intended as an optional tool for `correlation` (identity passthrough).

**Status in dev:** **not active** (`FABRIC_DATA_AGENT_ENABLED=false`, no Fabric connection in the Foundry project).
The case assessment works without Fabric, because all figures needed for the individual case come from SQL and `stats.py`.

**Which service, and why?**

| Question | Best service | Rationale |
|---|---|---|
| "Does this incident resemble known courses of events? What does the IFU say?" | AI Search / Foundry IQ | semantic similarity in texts, citations |
| "How many reports in lot X in quarter Y, rate per 1,000, significant?" | Azure SQL + `stats.py` | exact, reproducible, auditable, counting rules in the code |
| "Which other lots with the same component supplier have reports?" | Fabric ontology / data agent | relationships across many entities, analytical, across devices |
| "Override rate, O/E across all devices for PSUR or management" | Fabric semantic model `PmsAnalytics` | one KPI definition for report and agent |
| "Is the master data record right, is the deadline correct?" | Azure SQL Ledger | Verifiability of every change |

### 3.6 External sources

| Source | Access | Interval |
|---|---|---|
| FSN: BfArM, HPRA, MHRA, ANSM | public web pages/feeds via connector | daily |
| EUDAMED public API `/actors`, `/udi` | REST (on 404 in production, fallback to the acceptance API) | weekly |
| PubMed, Europe PMC, Crossref, ClinicalTrials.gov, openFDA | REST via the literature agent | per source |

### 3.7 Data volumes and origin

| Data set | Volume | Source of the figure |
|---|---|---|
| AI Search `regulatory-corpus` | 15 | live, `srch-pms-<suffix>`, 2026-11-21 |
| AI Search `product-knowledge` | 105 | live, 2026-11-21 |
| AI Search `literature` | 5 | live, 2026-11-21 |
| AI Search `historical-signals` | 11 | live, 2026-11-21 |
| AI Search `pms-precedents` | 0 | live, 2026-11-21 |
| Foundry IQ knowledge bases | 2 (`kb-pms-product`, `kb-pms-regulatory`) | live, 2026-11-21 |
| Foundry agents in the project `pms-pilot` | 10 (9 agents + PSUR variant) | live, 2026-11-21 |
| Historical individual signals (SQL `signal`) | 134 | Seed `backend/app/seed.py` |
| Devices / lots | 7 / 18 | Seed `samples/seed`, `seed.py` |
| Actors / certificates / IMDRF codes / PMS indicators | 6 / 5 / 34 / 6 | Seed |
| Technical data | 6 devices, 54 documents, 142 tests, 50 components, 24 hazards | `backend/app/seed_data/technical_data.json` |
| RMF hazards (agent grounding) | 9 | `backend/app/agents/tools.py` (`RISK_MANAGEMENT`) |
| Fabric ontology / KPI measures | 11 entities / 39 measures | `fabric/ontology`, `fabric/semantic-model` |
| **Eval data (separate, not in the statistics)** | Gold set v1.0.0: 21 entries; scenario signals `samples/signals`: 21; Foundry evals: signal_intake 21, medical_assessment 20, correlation 20, risk_criticality 20, medical_reconciliation 3 | `gold_seed.json`, `foundry/evals` |

**Not checked live:** The actual row counts in Azure SQL. The server has `publicNetworkAccess = Disabled`
and is only reachable via private endpoint. A firewall exception or write access was ruled out
(deploy freeze). The SQL figures are therefore based on the seed data. In operation, ongoing signals, cases and
eval runs are added.

---

## 4. Limitations in the pilot

- **astra without tools:** `medical_assessment` and `medical_reconciliation` run via Chat Completions and only use
  the grounding pre-computed by the backend (for stage 1 only the RMF excerpt, see 2.2). Released
  learning notes from the learning loop (overlay) are only appended to the input in the Agent Service path.
- **One index per agent:** Instead of the planned Foundry IQ knowledge bases, one AI Search index is connected directly
  per agent. The agents reach further content via backend tools.
- **Fabric disabled** in dev. **`pms-precedents` empty**, stage 2 uses the SQL fallback.
- **`find_similar`** is an SQL score as a substitute for a vector search on individual signals.
- **EUDAMED submission simulated** (gateway). Data is retrieved from the public EUDAMED API.
- **`deadline_watch`** exists as a Foundry agent, but the job works deterministically.
