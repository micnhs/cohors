# PMS pilot architecture diagram

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

Solution architecture of the PMS pilot (class III implants, markets EU · IE · GB · NI) with official Microsoft icons (Azure and Microsoft Fabric): components, communication flows, network and sizing. It is based on the architecture concept and the Bicep default parameters in [`/infra`](../../../infra).

![PMS pilot architecture](pms-pilot-architecture.png)

The target picture of the pilot after the [pilot change plan](../../pilot-target/change-plan-data-and-identity.md), the next planned step and a concept that is not implemented, is in [Pilot target architecture (concept)](../../pilot-target/README.md#diagram), with a diagram in the same style.

## Files

| File | Purpose |
|---|---|
| [`pms-pilot-architecture.drawio`](pms-pilot-architecture.drawio) | Editable source (draw.io / diagrams.net, VS Code extension "Draw.io Integration") |
| [`pms-pilot-architecture.svg`](pms-pilot-architecture.svg) | Vector graphic (icons embedded) |
| [`pms-pilot-architecture.png`](pms-pilot-architecture.png) | Raster graphic for presentations (2620 × 2440 px × 1.5) |
| [`generate_architecture.py`](generate_architecture.py) | Generator: one model → drawio, SVG, PNG |
| [`generate_pilot_target_architecture.py`](../../pilot-target/generate_pilot_target_architecture.py) | Generator of the [target diagram](../../pilot-target/README.md#diagram) (concept, not implemented): drawio, SVG and PNG under [`docs/diagrams/`](../../diagrams/) |

Regenerate (downloads the Azure Architecture Icons V25 and the npm package `@fabric-msft/svg-icons` 6.1.0 to `%TEMP%` if needed, PNG via headless Edge/Chrome):

```powershell
python docs\architecture\generate_architecture.py            # all three formats
python docs\architecture\generate_architecture.py --no-png   # without browser
python docs\architecture\generate_architecture.py --icons-dir <unpacked V25 icon package> --fabric-icons-dir <unpacked @fabric-msft/svg-icons package>
```

Please make changes to the diagram in the generator (nodes, edges, legend) so that the three formats stay consistent. Manual adjustments in draw.io are possible but are overwritten on the next run.

### Data model diagrams (Fabric)

| File | Content |
|---|---|
| [`pms-ontology.svg`](pms-ontology.svg) / [`.png`](pms-ontology.png) | Fabric IQ ontology "PmsOntology": 11 entities with their most important properties (PK/FK), 15 labelled relationships (n:1 or n:m via `fact_case_signal`/`fact_case_imdrf`), rules R1–R3 as annotation, live binding of each entity to its view `pms_ontology.*` at the SQL analytics endpoint of the mirrored database `mdb_pms_sql` |
| [`pms-semantic-model.svg`](pms-semantic-model.svg) / [`.png`](pms-semantic-model.png) | Semantic model "PmsAnalytics" (Direct Lake on SQL; views with DirectQuery fallback): 12 tables with source view `pms_analytics.*` or table `pms.pms_plan_indicator`, 3 relationships, 39 measures by display folder (Data State, Rates, Trend (Art. 88), Operations, Reporting, Consistency) |
| [`generate_fabric_models.py`](generate_fabric_models.py) | Generator for both diagrams (SVG directly, PNG via headless Edge/Chrome) |

The sources are the TMDL definitions under `fabric/ontology/PmsOntology.Ontology` and `fabric/semantic-model/PmsAnalytics.SemanticModel`. The generator reads entities, relationships, rules, tables and measures directly from them; the script contains only the layout and the English labels. The rule statements in `rules/*.tmdl` are German model text: the script holds an English translation of each, checked against a SHA-256 hash of the German text, and the diagram marks them as translated. If a layout entry is missing for a new element or a rule statement changes, it aborts with a message. Run it again after changes:

```powershell
python docs\architecture\generate_fabric_models.py
```

## Content of the diagram

- **External / internet:** users (browser SPA) with the app roles, Microsoft Entra ID and the developer with `azd`.
- **Azure subscription:** region `swedencentral`, resource group `rg-pms-<env>`.
  - VNet with subnet `appgw` (Application Gateway, WAF), subnet `aca` (internal Container Apps environment, private DNS) and subnet `pe` (private endpoints for SQL, Storage, Key Vault).
  - Data & audit: SQL Ledger and Storage with WORM, both reachable only via private endpoint.
  - Microsoft Foundry: Agent Service, models, Foundry IQ, AI Search, Content Understanding (optional, scans/images only).
  - Identity, secrets & build: managed identities, Key Vault, ACR.
  - Observability.
- **Microsoft Fabric (F2, optional):** continuous mirroring of the Azure SQL database, SQL analytics endpoint with the views `pms_analytics.*` (rates, baseline, Poisson, CUSUM, KPIs) and `pms_ontology.*`, semantic model `PmsAnalytics` (Direct Lake), Fabric IQ ontology (bound live to `pms_ontology.*`) and data agent. The ledger history remains in Azure SQL as audit evidence. As a cost measure of the pilot, two Logic Apps pause the capacity by default from Fri 20:00 to Mon 06:00 (Europe/Berlin); during this time the backend computes on Azure SQL (`calc_source = sql_fallback`). `FABRIC_PAUSE_MODE=nightly` additionally pauses on weekday nights.
- **AI agents (band at the bottom):** deployment and runtime of the six agents, see section [AI agents](#ai-agents--hosting-model-tools-identity).
- **Authorities:** EUDAMED (AS4) and the national interim channels to HPRA and MHRA, all simulated in the pilot.
- **Communication flows 1–41:** the numbered legend below the diagram names the protocol, port, path routing and identity/RBAC for each flow.
  - Line types: HTTPS/API, service-internal, data/replication, identity/token, telemetry, external/Phase 2. In the diagrams, "Phase 2" means the hardening before production.

## AI agents – hosting, model, tools, identity

Runtime model (checked against the backend code `backend/app/agents/*`, `services/pipeline.py`, `jobs/deadline_watch.py`):

- A **deterministic workflow orchestrator** in the container app `ca-pms-backend` controls the sequence 1 → 5 and the human-in-the-loop gates (flow 39). `AGENT_PROVIDER=foundry` uses Foundry; `mock` runs offline without an LLM.
- **Agents 1–5** are agent definitions `pms-<name>` in the **Foundry Agent Service** (AI Services `ais-pms-*`, project `pms-pilot`). For each run, the orchestrator creates a thread and a run (flow 37). Inference runs on the model deployments of the EU Data Zone (flow 13).
- **Function tools** are executed as callbacks in the backend against Azure SQL (flow 38). As a result, figures, statistics and MDR criticality never come from the LLM.
- **Agent isolation:** which function tools an agent sees and may have executed is determined solely by the allowlist `AGENT_FUNCTION_TOOLS` (`backend/app/agents/function_schemas.py`). It is enforced in `run_agent` and in the eval gate (`agent_boundary`: only permitted tools, for the verifier additionally no history, precedent or statistics context), in the Foundry provider (tool offering, tool calls, grounding) and in `create_or_update_agents.py` (abort on non-permitted tools in a YAML file). Only Correlation and Risk receive statistics: `shared_statistics` from the backend, as a fallback an SQL quarterly series and, via flag, `query_pms_analytics`.
- **Agent 6** runs deterministically without an LLM as a Container Apps job.
- Every agent run ends up in the SQL Ledger (flow 40) and as an OTel span in Application Insights (flow 41); Foundry tracing also comes in via flow 19.

| # | Agent (Foundry name) | Hosting / runtime | Model | Tools / data sources | Autonomy | Identity |
|---|---|---|---|---|---|---|
| 1 | Signal Intake & Triage (`pms-signal-intake`) | Foundry Agent Service, called by the backend | gpt-6.1-terra (low) | `lookup_device`, dedup (SQL). Field extraction beforehand in the backend via LLM (default) or Content Understanding only for scans/images (`EXTRACTION_MODE=auto`), plus PII redaction | L4 | `id-pms-app` (Azure AI User, Cognitive Services User) |
| 2 | Medical Assessment (`pms-medical-assessment`) + Verifier | gpt-6.2-astra via **Foundry Chat Completions** (without tool calling; the backend computes the tool results in advance); verifier in the Foundry Agent Service | gpt-6.2-astra (high); verifier gpt-6.1-sol (high, `MEDICAL_VERIFIER_ENABLED`) | Isolation according to API contract v1.6 (§6, §18 item 3); `pms-medical-assessment` 1.6.0: `risk_management_hazard`, `lookup_device`, `find_similar_signals` only as a backend tool and sanitised, i.e. without `is_serious`/`imdrf_code` of other cases and without signals from precedent source cases (`CANDIDATE`/`APPROVED`). No hosted index `historical-signals` and no Foundry IQ KB via MCP; as with the verifier, only `product-knowledge` is hosted (one index per agent); `regulatory-corpus` is reachable only via `search_knowledge_base` with `FOUNDRY_IQ_TOOLS_ENABLED`, which then replaces the index tools. `create_or_update_agents.py` aborts on isolation violations. Flag `FOUNDRY_IQ_TOOLS_ENABLED`: `search_knowledge_base` (regulatory, product, literature; without historical signals and precedents), for astra as a backend pre-fetch. Takes effect live after the agents are reprovisioned with `foundry/scripts/create_or_update_agents.py` during deploy. Verifier blinded (allowlist): `risk_management_hazard`, `lookup_device`, KB only regulatory and product; no historical signals, precedents or statistics | L2, MedicalReviewer | `id-pms-app` |
| 3 | Correlation & Signal Detection (`pms-correlation`) | Foundry Agent Service | gpt-6.1-sol (medium) | Candidates deterministically from SQL or the live index `historical-signals` (`FIND_SIMILAR_BACKEND`), the LLM adds notifications/summary. AI Search tool `historical-signals`. Flag `FABRIC_DATA_AGENT_ENABLED`: `query_pms_analytics` (data agent or views `pms_analytics.*`, SQL fallback) | L4 | `id-pms-app` |
| 4 | Risk & Criticality (`pms-risk-criticality`) | Statistics + rule packs EU/IE/GB/NI **in the backend** (authoritative); Foundry agent only for the narrative | gpt-6.1-sol (high) | `event_series`, Python statistics, rule packs. Flags: `query_pms_analytics`, `search_knowledge_base` (regulatory, product) | L2 | `id-pms-app` |
| 5 | Regulatory Reporting (`pms-regulatory-reporting`) | Foundry Agent Service (draft); submission by the backend via `ca-pms-eudamed-gateway` | gpt-6.1-terra (medium); PSUR gpt-6.1-sol (high) | Report templates, gateway API (flow 7). Flag: `search_knowledge_base` (regulatory, product) | L3, PRRC four-eyes | `id-pms-app` |
| 6 | Deadline Watch | **Container Apps Job** `caj-pms-deadline-watch` (backend image, `python -m app.jobs.deadline_watch`, cron `*/15`) | – (deterministic) | SQL table `deadline`, escalation 50/75/90/100 %, metric `deadline_escalations_total` | L4 | `id-pms-app` |

**Deviations from the concept (current backend code):**

- Foundry IQ (`search_knowledge_base`) and Fabric (`query_pms_analytics`) are wired as agent tools behind flags (`FOUNDRY_IQ_TOOLS_ENABLED`, `FABRIC_DATA_AGENT_ENABLED`, default off). The backend executes them and logs query, hits and citations in the audit (flows 12, 14, 31). For astra models without tool calling, the backend retrieves in advance. Hard rules (reportability, category, deadlines) remain deterministic in the backend.
- Content Understanding is **optional** and is called by the backend only for scans/images **before** agent 1 (flow 11), not as an agent tool. The default is LLM extraction (`EXTRACTION_MODE=auto`, `CU_ENABLED` from Bicep, can be switched off with `azd env set ENABLE_CONTENT_UNDERSTANDING false`).
- At its core, agent 4 is deterministic in the backend; the Foundry agent only supplies the justification (narrative).
- Agent 6 does not run in Foundry but as a Container Apps job.
- `foundry/scripts/create_or_update_agents.py` creates or updates the Foundry agents from `foundry/agents/*.yaml` and `foundry/prompts`. The script is a mandatory manual step after the first deployment and after every change under `foundry/` ([Deployment guide, step 6](../installation/README.md#6-create-the-foundry-agents)). The fallback in the backend (`_agent_ref` in `backend/app/agents/foundry.py` and `backend/app/connectors/literature_screening.py`), which is meant to create a missing agent on the first call, did not take effect during a fresh installation on 2026-11-25.

## Network

| Element | Value |
|---|---|
| VNet | `10.40.0.0/16` |
| Subnet `appgw` | `10.40.0.0/24`. NSG: GatewayManager 65200–65535, AzureLoadBalancer, Internet 80/443 |
| Subnet `aca` | `10.40.2.0/23`, delegated to `Microsoft.App/environments`. NSG: inbound only from `10.40.0.0/24` |
| Subnet `pe` | `10.40.4.0/24`, private endpoints for SQL, Blob Storage and Key Vault |
| Subnet `fabric-gw` (optional) | `fabricGatewaySubnetPrefix` (e.g. `10.40.6.0/27`), delegated to `Microsoft.PowerPlatform/vnetaccesslinks`. Hosts the VNet data gateway for Fabric mirroring |
| Public ingress | **Only** Application Gateway (Public IP Standard, static, DNS label) |
| Path routing | `/api/*` → backend :8000 · `/gateway/*`, `/sim/*` → eudamed-gateway :8100 · `/*` → frontend :80 (HTTPS re-encrypt to the app FQDN) |
| Health probes | `/api/health`, `/health`, `/` |
| Private DNS | Zone = ACA default domain, `*` → static ILB IP, VNet link. In addition `privatelink.database.windows.net`, `privatelink.blob.core.windows.net`, `privatelink.vaultcore.azure.net` |
| SQL, Storage, Key Vault | Only via private endpoint, public access disabled (`sqlPublicAccess=false`, Storage/Key Vault via policy) |
| AI Search, AI Services, ACR | Public endpoints, access only with Entra ID/RBAC |

Private endpoints for the remaining PaaS services, Azure Firewall and VPN/ExpressRoute are part of the hardening before production ([open point O132](../../production-architecture/open-points.md#1013-hardening-before-production)).

## Sizing (Bicep default values)

| Resource | SKU / tier | Capacity / sizing | Source |
|---|---|---|---|
| Application Gateway | WAF_v2 | Autoscale min 1 / max 2. TLS policy AppGwSslPolicy20220101. 443 + 80→443 redirect. Morning start Mon–Fri 06:00 (only if stopped): Logic App `logic-pms-appgw-start-*`, switch `enableAppGatewaySchedule` (default on) | `infra/main.bicep`, `modules/appgw.bicep`, `modules/appgw-schedule.bicep` |
| WAF policy | Prevention | Microsoft_DefaultRuleSet 2.1 + BotManagerRuleSet 1.1. Optional IP filter `/sim/admin*` (`simAdminAllowedIpRanges`) | `modules/appgw.bicep` |
| Container Apps Environment | Consumption workload profile | Internal (ILB), VNet-integrated | `modules/aca-environment.bicep` |
| ca-pms-backend | Container App | 1.0 vCPU / 2 GiB, 1–3 replicas | `infra/main.bicep` |
| ca-pms-frontend | Container App | 0.25 vCPU / 0.5 GiB, 1–3 replicas | `infra/main.bicep` |
| ca-pms-eudamed-gateway | Container App | 0.5 vCPU / 1 GiB, 1–3 replicas | `modules/container-app.bicep` |
| caj-pms-deadline-watch | Container Apps Job | 0.5 vCPU / 1 GiB, cron `*/15 * * * *`, timeout 600 s, retry 1 | `infra/main.bicep`, `modules/container-job.bicep` |
| Azure SQL Database | GP_S_Gen5_2 (serverless) | 0.5–2 vCore, auto-pause 60 min (does not take effect in operation because the job `caj-pms-deadline-watch` starts every 15 min and queries the database; [cost model](../installation/cost-model.md#22-assumptions), assumption P-A9), Entra-only. Ledger tables from the backend schema, auditing incl. LEDGER_OPERATION_GROUP. LTR (weekly 12 W / monthly 12 M / yearly 10 Y) is prepared but is only created with `autoPauseDelayMinutes = -1` because LTR prevents the auto-pause (before production, [O130](../../production-architecture/open-points.md#1013-hardening-before-production)) | `modules/sql.bicep` |
| Storage Account | Standard_ZRS, Hot | Containers: raw-signals, evidence (WORM 365 d), reports, knowledge, sqldbledgerdigests (WORM 365 d) | `modules/storage.bicep` |
| Key Vault | Standard | RBAC, soft delete 30 d | `modules/keyvault.bicep` |
| Container Registry | Basic | Remote build by `azd` | `modules/acr.bicep` |
| AI Services (Foundry) | S0 | Project `pms-pilot`, connections: aisearch, appinsights, pmsstorage | `modules/ai-foundry.bicep` |
| Model gpt-6.2-astra | DataZoneStandard (EU) | Capacity 50 = 50k TPM | `modules/ai-foundry.bicep` |
| Model gpt-6.1-sol | DataZoneStandard (EU) | Capacity 100 = 100k TPM | `modules/ai-foundry.bicep` |
| Model gpt-6.1-terra | DataZoneStandard (EU) | Capacity 100 = 100k TPM | `modules/ai-foundry.bicep` |
| Model text-embedding-3-large | Standard | Capacity 50 = 50k TPM | `modules/ai-foundry.bicep` |
| Content Understanding (optional, scans) | via AI Services S0, per page; `ENABLE_CONTENT_UNDERSTANDING` | Analyzers `pms_clinical_letter`, `pms_hospital_report` (hook script) | `infra/content-understanding` |
| Azure AI Search | Basic | 1 replica, 1 partition, semantic ranker (free) | `modules/search.bicep` |
| Log Analytics | PerGB2018 | 90-day retention | `modules/monitoring.bicep` |
| Application Insights | workspace-based | Workbook "PMS Operations", 3 alert rules + action group | `modules/monitoring.bicep`, `alerts.bicep`, `workbook.bicep` |
| Managed Identities | UAMI `id-pms-app`, `id-pms-agw` | App: AcrPull, Blob Data Contributor, KV Secrets User, Azure AI User, Cognitive Services (OpenAI) User, Search Index Data Contributor, Monitoring Metrics Publisher. AGW: KV Secrets User / Certificates Officer | `modules/identity.bicep`, `role-assignments.bicep` |
| Microsoft Fabric | Capacity F2, swedencentral | As a cost measure of the pilot, in operation by default Mon 06:00 to Fri 20:00 (Europe/Berlin), continuous mirroring; paused at the weekend: Logic Apps `logic-pms-fabric-suspend-*` (Fri 20:00) and `logic-pms-fabric-resume-*` (Mon–Fri 06:00, resume only if the capacity is paused, `startMirroring` only if mirroring is not running) with the UAMI `id-pms-fabricops-*`, switch `enableFabricSchedule` (default on). Optional via `enableFabricCapacity` (default off). Workspace, mirroring, views, semantic model, ontology and data agent via `fabric/scripts/setup_fabric.py`. `FABRIC_PAUSE_MODE=nightly` additionally pauses Mon–Fri 20:00–06:00. | `modules/fabric-capacity.bicep`, `modules/fabric-schedule.bicep`, `fabric/README.md` |

Cost estimates are in the [cost model](../installation/cost-model.md).

## Note on icons

The diagram uses official Microsoft icons: the **Azure Architecture Icons (V25)** from <https://learn.microsoft.com/azure/architecture/icons/> and, for Microsoft Fabric items, the **Microsoft Fabric icons** from the npm package `@fabric-msft/svg-icons` 6.1.0 (<https://learn.microsoft.com/fabric/fundamentals/icons>). The icons are embedded graphically unchanged in drawio and SVG; the icon packages themselves are not checked in. Each icon stands only for the Microsoft product or service that provides or hosts the building block shown, and the label names the product; generic icons stand for systems, organisations and people. No icon stands for Cohors itself. Sources and terms: [THIRD_PARTY_NOTICES.md](../../../THIRD_PARTY_NOTICES.md). Icons for the Fabric and Entra components and for components without an icon of their own:

| Component | Icon |
|---|---|
| Mirrored Database `mdb_pms_sql` | `mirrored_generic_database_64_item` (Fabric) |
| Fabric SQL analytics endpoint | `fabric_48_color` (Fabric; the package has no item icon for it) |
| Fabric IQ ontology | `fabric_48_color` (Fabric; the package has no item icon for it) |
| Semantic model `PmsAnalytics` | `semantic_model_64_item` (Fabric) |
| Fabric Data Agent | `data_agent_64_item` (Fabric) |
| Gold metric tables (target diagram) | `lakehouse_64_item` (Fabric) |
| OneLake shortcut (target diagram) | `links_64_item` (Fabric; the package has no icon named for shortcuts) |
| Microsoft Entra ID (app registration) | App-Registrations (V25) |
| Content Understanding | Azure-Applied-AI-Services (V25; V25 has no Content Understanding icon) |
| Container Apps / Job | Worker-Container-App (V25; V25 has no icon for Container Apps jobs) |
| Authorities | Globe-Success (V25, generic symbol) |
| Developer / azd | Dev-Console (V25, generic symbol) |
