"""Generate the PMS pilot architecture diagram (draw.io + SVG + PNG) with official Microsoft icons.

Usage:
    python docs/pilot/architecture/generate_architecture.py [--icons-dir <dir>] [--fabric-icons-dir <dir>] [--no-png]

Azure services use the Azure Architecture Icons V25 (https://learn.microsoft.com/azure/architecture/icons/),
Microsoft Fabric items the npm package @fabric-msft/svg-icons 6.1.0 (MIT,
https://learn.microsoft.com/fabric/fundamentals/icons). Both packages are downloaded to a local cache if
--icons-dir / --fabric-icons-dir is not given. Icons are embedded (data URIs) into the generated files; the
raw icon packages are not committed. All sizing values mirror the Bicep defaults in /infra (see README.md).
The PNG is rendered from the SVG with headless Microsoft Edge (or Chrome) if available.
"""
from __future__ import annotations

import argparse
import base64
import html
import io
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

ICON_ZIP_URL = "https://arch-center.azureedge.net/icons/Azure_Public_Service_Icons_V25.zip"
FABRIC_ICONS_URL = "https://registry.npmjs.org/@fabric-msft/svg-icons/-/svg-icons-6.1.0.tgz"
OUT_DIR = Path(__file__).resolve().parent
BASENAME = "pms-pilot-architecture"
W, H = 2620, 2440
ICON = 64

# ----------------------------------------------------------------------------------------------
# Icons. An icon stands only for the Microsoft product that provides or hosts the building block.
# ICONS: file names from Azure_Public_Service_Icons V25. FABRIC_ICONS: file names from
# @fabric-msft/svg-icons 6.1.0 (dist/svg). The Fabric set has no item icon for the SQL analytics
# endpoint or the ontology; both are shown with the Microsoft Fabric icon.
# ----------------------------------------------------------------------------------------------
ICONS = {
    "users": "10230-icon-service-Users.svg",
    "entra": "10232-icon-service-App-Registrations.svg",
    "deployer": "10796-icon-service-Dev-Console.svg",
    "globe": "10808-icon-service-Globe-Success.svg",
    "pip": "10069-icon-service-Public-IP-Addresses.svg",
    "appgw": "10076-icon-service-Application-Gateways.svg",
    "waf": "10362-icon-service-Web-Application-Firewall-Policies(WAF).svg",
    "vnet": "10061-icon-service-Virtual-Networks.svg",
    "subnet": "02742-icon-service-Subnet.svg",
    "acaenv": "02989-icon-service-Container-Apps-Environments.svg",
    "app": "02884-icon-service-Worker-Container-App.svg",
    "dns": "10064-icon-service-DNS-Zones.svg",
    "mi": "10227-icon-service-Managed-Identities.svg",
    "kv": "10245-icon-service-Key-Vaults.svg",
    "acr": "10105-icon-service-Container-Registries.svg",
    "sql": "10130-icon-service-SQL-Database.svg",
    "storage": "10086-icon-service-Storage-Accounts.svg",
    "foundry": "035746832-icon-service-AI-Foundry.svg",
    "fiq": "038470497-icon-service-Azure-AI-Foundry-IQ.svg",
    "search": "10044-icon-service-Cognitive-Search.svg",
    "models": "038470614-icon-service-Foundry-Models.svg",
    "cu": "02749-icon-service-Azure-Applied-AI-Services.svg",
    "law": "00009-icon-service-Log-Analytics-Workspaces.svg",
    "appi": "00012-icon-service-Application-Insights.svg",
    "workbook": "02189-icon-service-Azure-Workbooks.svg",
    "alerts": "00002-icon-service-Alerts.svg",
    "monitor": "00001-icon-service-Monitor.svg",
    "fas": "038470523-icon-service-Foundry-Agent-Service.svg",
}
FABRIC_ICONS = {
    "fabric": "fabric_48_color.svg",
    "mirrored_database": "mirrored_generic_database_64_item.svg",
    "semantic_model": "semantic_model_64_item.svg",
    "data_agent": "data_agent_64_item.svg",
}

# ----------------------------------------------------------------------------------------------
# Model: groups (boundaries), nodes (icon + label), edges (polyline + numbered badge)
# ----------------------------------------------------------------------------------------------
# group: id, x, y, w, h, title, style kind, header icon
GROUPS = [
    ("ext", 20, 80, 300, 1730, "External / internet", "ext", None),
    ("auth", 35, 840, 270, 600, "Authorities (reporting channels)", "ext2", None),
    ("azure", 350, 80, 1745, 1730, "Azure subscription · region swedencentral (EU) · resource group rg-pms-<env> · azd + Bicep", "azure", None),
    ("vnet", 380, 130, 920, 870, "VNet vnet-pms-*  10.40.0.0/16", "vnet", "vnet"),
    ("snagw", 400, 175, 880, 215, "Subnet appgw 10.40.0.0/24 · NSG: GatewayManager 65200-65535, AzureLoadBalancer, Internet 80/443", "subnet", "subnet"),
    ("snaca", 400, 410, 880, 480, "Subnet aca 10.40.2.0/23 · delegated to Microsoft.App/environments · NSG: only from 10.40.0.0/24", "subnet", "subnet"),
    ("acaenv", 420, 455, 840, 420, "Container Apps Environment cae-pms-* · internal (ILB, no public IP) · workload profile Consumption", "aca", "acaenv"),
    ("ident", 380, 1030, 920, 185, "Identity, secrets & build", "plain", None),
    ("data", 1380, 105, 700, 345, "Data & audit · private endpoints only (subnet pe 10.40.4.0/24), Entra/RBAC", "plain", None),
    ("ai", 1380, 480, 700, 445, "Microsoft Foundry · agents, models & knowledge (EU Data Zone)", "plain", None),
    ("obs", 380, 1230, 1700, 205, "Observability · Azure Monitor", "plain", "monitor"),
    ("agents", 380, 1460, 1700, 335, "AI agents · deployment & runtime: orchestration in the backend, agents 1–5 in the Foundry Agent Service, "
     "agent 6 as a Container Apps Job (current backend code)", "agents", None),
    ("orch", 395, 1495, 270, 285, "ca-pms-backend (Container App)", "aca", "app"),
    ("fas", 685, 1495, 1130, 285, "Foundry Agent Service · ais-pms-* / project pms-pilot (↑ flows 10, 13) · agents pms-<name>, "
     "prompts from foundry/prompts", "fas", "fas"),
    ("jobgrp", 1835, 1495, 230, 285, "Container Apps Job (↑ 8, 18)", "aca", "app"),
    ("fabric", 2120, 80, 480, 1730, "Microsoft Fabric (SaaS) · capacity F2, weekdays · swedencentral", "fabric", None),
]

# node: id, icon, cx, y (top of icon), title, detail lines, label position (b=bottom, r=right)
NODES = [
    ("users", "users", 170, 130, "PMS users (browser, SPA)", ["MedicalReviewer · RAReviewer", "PRRC · Auditor · Admin"], "b"),
    ("entra", "entra", 170, 380, "Microsoft Entra ID", ["App registration (SPA + API)", "5 app roles, scope access_as_user", "MSAL configuration (azd env)"], "b"),
    ("deployer", "deployer", 170, 630, "Developer / azd", ["azd up · remote build", "Hooks: Entra app, SQL users,", "CU analyzers, indexes, Fabric"], "b"),
    ("eudamed", "globe", 170, 890, "EUDAMED (EU / NI)", ["AS4/M2M Access Point", "Pilot: simulator /sim (internal)"], "b"),
    ("hpra", "globe", 170, 1060, "HPRA (IE)", ["national interim · Phase 2"], "b"),
    ("mhra", "globe", 170, 1210, "MHRA MORE (GB, NI)", ["UK MDR Part 4A · Phase 2"], "b"),
    ("pip", "pip", 480, 225, "Public IP pip-agw-*", ["Standard · Static", "DNS label (FQDN)"], "b"),
    ("appgw", "appgw", 770, 225, "Application Gateway agw-pms-*", ["WAF_v2 · autoscale 1–2 instances", "Listener 443 (TLS AppGwSslPolicy20220101)", "80 → 301 HTTPS · path routing"], "b"),
    ("waf", "waf", 1110, 225, "WAF policy", ["Prevention · Microsoft DRS 2.1", "Bot Manager 1.1", "/sim/admin* optional IP filter"], "b"),
    ("frontend", "app", 530, 525, "ca-pms-frontend", ["Container App", "nginx :80 · 0.25 vCPU / 0.5 GiB", "Replicas 1–3 (HTTP scaling)"], "b"),
    ("backend", "app", 800, 525, "ca-pms-backend", ["Container App", "FastAPI :8000 · 1.0 vCPU / 2 GiB", "Replicas 1–3 · orchestrator agents 1–5"], "b"),
    ("gateway", "app", 1100, 525, "ca-pms-eudamed-gateway", ["Container App", "FastAPI :8100 · 0.5 vCPU / 1 GiB", "Replicas 1–3 · AS4 client + simulator"], "b"),
    ("job", "app", 800, 720, "caj-pms-deadline-watch = Agent 6", ["Container Apps Job", "Cron */15 * * * * · 0.5 vCPU / 1 GiB", "Backend image · timeout 600 s · retry 1"], "b"),
    ("dns", "dns", 520, 920, "Private DNS zone <env-default-domain>", ["*.<domain> → static ILB IP of the ACA environment (VNet link)"], "r"),
    ("miapp", "mi", 470, 1065, "id-pms-app", ["User-assigned managed identity", "Apps + Job: AcrPull, KV Secrets User,", "Blob Data Contributor, AI/Search roles"], "b"),
    ("miagw", "mi", 760, 1065, "id-pms-agw", ["User-assigned managed identity", "App Gateway: KV Secrets User,", "Certificates Officer (bootstrap)"], "b"),
    ("kv", "kv", 1000, 1065, "Key Vault kv-pms-*", ["Standard · RBAC · soft delete 30 d", "TLS certificate (self-signed bootstrap)"], "b"),
    ("acr", "acr", 1205, 1065, "crpms*", ["Container Registry", "Basic · remote build"], "b"),
    ("sql", "sql", 1540, 180, "Azure SQL sql-pms-* / DB pms", ["GP_S_Gen5_2 Serverless 0.5–2 vCore", "Auto-pause 60 min · Entra-only auth", "Ledger tables · auditing → LAW", "LTR only without auto-pause (Phase 2)"], "b"),
    ("storage", "storage", 1890, 180, "Storage stpms*", ["Standard_ZRS · Hot · Entra only (RBAC)", "raw-signals · reports · knowledge", "evidence (WORM 365 d)", "sqldbledgerdigests (WORM 365 d)"], "b"),
    ("foundry", "foundry", 1500, 540, "Foundry ais-pms-* (AI Services S0)", ["Project pms-pilot · Agent Service", "Agents pms-* (1–5) · connections:", "aisearch, appinsights, pmsstorage"], "b"),
    ("fiq", "fiq", 1740, 540, "Foundry IQ (Knowledge Bases)", ["Regulatory · product", "Literature · hist. signals"], "b"),
    ("search", "search", 1975, 540, "AI Search srch-pms-*", ["Basic · 1 Replica · 1 Partition", "Knowledge Sources +", "Vector index hist. signals"], "b"),
    ("models", "models", 1500, 770, "Foundry Models (DataZoneStandard)", ["gpt-6.2-astra 50k · gpt-6.1-sol 100k TPM", "gpt-6.1-terra · 100k TPM", "text-embedding-3-large · Std · 50k"], "b"),
    ("cu", "cu", 1800, 770, "Content Understanding (optional)", ["scans/images only · EXTRACTION_MODE=auto", "Analyzer pms_clinical_letter", "Analyzer pms_hospital_report"], "b"),
    ("law", "law", 520, 1290, "Log Analytics log-pms-*", ["PerGB2018 · 90 days"], "b"),
    ("appi", "appi", 820, 1290, "Application Insights appi-pms-*", ["workspace-based · OpenTelemetry"], "b"),
    ("workbook", "workbook", 1120, 1290, 'Workbook "PMS Operations"', ["Agent runs, latency, errors, WAF,", "ackCodes, KPI metrics"], "b"),
    ("alerts", "alerts", 1420, 1290, "3 alert rules + action group", ["Deadline ≥ 90 % · gateway errors", "Agent errors"], "b"),
    ("diag", "monitor", 1760, 1290, "Diagnostic settings → LAW", ["App GW/WAF · ACA · SQL", "Storage · Key Vault"], "b"),
    ("mirror", "mirrored_database", 2360, 135, "Mirrored Database mdb_pms_sql", ["continuous on weekdays → OneLake (Delta)", "Weekend pause Fri 20:00–Mon 06:00 (Logic Apps)", "Ledger history stays in Azure SQL"], "b"),
    ("sqlep", "fabric", 2360, 400, "Fabric SQL analytics endpoint (mirror)", ["Views pms_analytics.*: rates, baseline,", "Poisson, CUSUM, KPIs · pms_ontology.*"], "b"),
    ("semantic", "semantic_model", 2360, 680, "Semantic model PmsAnalytics", ["DAX: Poisson, trend flag, CUSUM, KPIs", "Direct Lake · views via DirectQuery"], "b"),
    ("ontology", "fabric", 2360, 870, "Fabric IQ ontology", ["11 entity types (Actor … PmsPlanIndicator)", "bound live to views pms_ontology.*"], "b"),
    ("orchestrator", "app", 530, 1535, "Workflow orchestrator", ["deterministic · services/pipeline.py",
     "AGENT_PROVIDER=foundry | mock", "PII, dedup, statistics, rule packs"], "b"),
    ("sql_ref", "sql", 460, 1690, "Azure SQL (Ledger) ↑", ["audit_event, cases"], "b"),
    ("appi_ref", "appi", 600, 1690, "Application Insights ↑", ["agent_span, metrics"], "b"),
    ("ag1", "fas", 805, 1535, "1 Signal Intake & Triage", ["pms-signal-intake · gpt-6.1-terra (low)", "Tools: lookup_device, dedup",
     "LLM extraction (CU scans only) + PII", "beforehand in the backend · L4"], "b"),
    ("ag2", "fas", 1022, 1535, "2 Medical Assessment", ["gpt-6.2-astra (high)", "+ Verifier gpt-6.1-sol (high)", "Tools: risk_management_hazard,",
     "find_similar_signals, KB search", "(flag; astra: backend pre-fetch)", "L2 · MedicalReviewer"], "b"),
    ("ag3", "fas", 1239, 1535, "3 Correlation & Detection", ["pms-correlation · gpt-6.1-sol (med)", "Candidates: SQL or index",
     "Tools: AI Search hist. signals,", "query_pms_analytics (flag) · L4"], "b"),
    ("ag4", "fas", 1456, 1535, "4 Risk & Criticality", ["pms-risk-criticality · gpt-6.1-sol (high)", "event_series + rule packs",
     "EU/IE/GB/NI in the backend (authoritative)", "Flag: query_pms_analytics, KB search", "LLM narrative only · L2"], "b"),
    ("ag5", "fas", 1673, 1535, "5 Regulatory Reporting", ["gpt-6.1-terra (med) · PSUR gpt-6.1-sol", "Draft MIR / FSCA / trend",
     "Submission: backend → gateway", "Flag: KB search", "after PRRC approval · L3"], "b"),
    ("ag6", "app", 1950, 1535, "6 Deadline Watch", ["app.jobs.deadline_watch", "deterministic · no LLM",
     "Cron */15 · SQL deadlines", "Escalation 50/75/90/100 %", "Autonomy L4"], "b"),
    ("dataagent", "data_agent", 2360, 1060, "Fabric Data Agent", ["Sources: PmsAnalytics + ontology", "Tool for agents 3/4 (query_pms_analytics)"], "b"),
]

# edge kind -> (color, dash pattern, width)
KINDS = {
    "https": ("#0078D4", None, 2.0),
    "internal": ("#2B88D8", None, 1.6),
    "data": ("#107C10", None, 2.0),
    "identity": ("#8661C5", "6 4", 1.6),
    "telemetry": ("#7A7574", "2 4", 1.6),
    "external": ("#D83B01", "8 5", 2.0),
    "assoc": ("#605E5C", "3 3", 1.2),
}

# edge: number, kind, polyline points, bidirectional, segment index for the number badge
EDGES = [
    (1, "https", [(202, 162), (340, 162), (340, 257), (448, 257)], False, 1),
    (2, "identity", [(170, 194), (170, 380)], True, 0),
    (3, "https", [(512, 257), (738, 257)], False, 0),
    (4, "https", [(755, 289), (755, 400), (530, 400), (530, 525)], False, 1),
    (5, "https", [(800, 289), (800, 525)], False, 0),
    (6, "https", [(845, 289), (845, 400), (1100, 400), (1100, 525)], False, 1),
    (None, "assoc", [(1078, 257), (802, 257)], False, None),
    (7, "internal", [(832, 550), (1068, 550)], True, 0),
    (8, "data", [(1260, 560), (1310, 560), (1310, 212), (1508, 212)], False, 1),
    (9, "data", [(1260, 585), (1325, 585), (1325, 165), (1890, 165), (1890, 180)], False, 2),
    (10, "https", [(1260, 620), (1340, 620), (1340, 515), (1500, 515), (1500, 540)], False, 2),
    (11, "https", [(1260, 735), (1800, 735), (1800, 770)], False, 0),
    (12, "https", [(1260, 645), (1355, 645), (1355, 528), (1975, 528), (1975, 540)], False, 2),
    (13, "internal", [(1500, 604), (1500, 770)], False, 0),
    (14, "internal", [(1532, 572), (1708, 572)], False, 0),
    (15, "internal", [(1772, 572), (1943, 572)], False, 0),
    (16, "identity", [(2007, 585), (2045, 585), (2045, 905), (1515, 905), (1515, 834)], False, 2),
    (17, "internal", [(1768, 802), (1532, 802)], False, 0),
    (18, "telemetry", [(1260, 860), (1285, 860), (1285, 1255), (836, 1255), (836, 1290)], False, 1),
    (19, "telemetry", [(1468, 560), (1400, 560), (1400, 1268), (804, 1268), (804, 1290)], False, 1),
    (20, "telemetry", [(788, 1322), (552, 1322)], False, 0),
    (21, "identity", [(470, 875), (470, 1065)], False, 0),
    (22, "identity", [(745, 289), (745, 330), (660, 330), (660, 1097), (728, 1097)], False, 2),
    (23, "identity", [(792, 1097), (968, 1097)], False, 0),
    (24, "https", [(1205, 1065), (1205, 875)], False, 0),
    (25, "https", [(202, 662), (340, 662), (340, 1222), (1245, 1222), (1245, 1097), (1237, 1097)], False, 2),
    (26, "external", [(1068, 575), (955, 575), (955, 1015), (305, 1015)], False, 2),
    (27, "data", [(1572, 212), (1858, 212)], False, 0),
    (28, "data", [(1540, 180), (1540, 150), (2250, 150), (2250, 167), (2328, 167)], False, 1),
    (29, "data", [(2360, 199), (2360, 400)], False, 0),
    (30, "identity", [(2007, 560), (2065, 560), (2065, 222), (1922, 222)], False, 1),
    (31, "https", [(1468, 580), (1420, 580), (1420, 950), (2260, 950), (2260, 1102), (2328, 1102)], False, 2),
    (32, "data", [(1260, 600), (1368, 600), (1368, 465), (2235, 465), (2235, 432), (2328, 432)], False, 2),
    (33, "data", [(2392, 425), (2520, 425), (2520, 712), (2392, 712)], False, 1),
    (34, "data", [(2392, 445), (2545, 445), (2545, 902), (2392, 902)], False, 1),
    (35, "internal", [(2328, 712), (2275, 712), (2275, 1085), (2328, 1085)], False, 1),
    (36, "internal", [(2360, 934), (2360, 1060)], False, 0),
    (37, "https", [(562, 1550), (720, 1550), (773, 1550)], False, 1),
    (38, "internal", [(773, 1580), (720, 1580), (562, 1580)], False, 0),
    (39, "internal", [(837, 1567), (990, 1567)], False, 0),
    (None, "internal", [(1054, 1567), (1207, 1567)], False, None),
    (None, "internal", [(1271, 1567), (1424, 1567)], False, None),
    (None, "internal", [(1488, 1567), (1641, 1567)], False, None),
    (40, "data", [(498, 1560), (410, 1560), (410, 1710), (440, 1710)], False, 1),
    (41, "telemetry", [(498, 1590), (430, 1590), (430, 1678), (600, 1678), (600, 1690)], False, 2),
]

FLOWS = {
    1: "Users → Public IP / App Gateway: HTTPS 443 (TLS ≥ 1.2); HTTP 80 → 301 HTTPS; WAF inspects every request",
    2: "Browser ↔ Entra ID: OIDC/OAuth 2.0 auth code + PKCE (MSAL); access token with app roles, backend validates JWT (JWKS)",
    3: "Public IP → App Gateway listener (frontend IP configuration); WAF policy is associated with the gateway",
    4: "App GW → frontend: path /* · HTTPS 443 (re-encrypt, host header = app FQDN) → :80 · probe /",
    5: "App GW → backend: path /api/* · HTTPS 443 → :8000 · probe /api/health",
    6: "App GW → eudamed-gateway: /gateway/*, /sim/* · HTTPS 443 → :8100 · probe /health",
    7: "backend ↔ eudamed-gateway: internal ACA ingress HTTPS (EUDAMED_GATEWAY_URL / BACKEND_URL callback)",
    8: "Apps + Job → Azure SQL: TDS 1433 (TLS), Entra token of the UAMI; case, decision and ledger tables",
    9: "Apps → Storage: HTTPS 443 Blob (Storage Blob Data Contributor): raw-signals, evidence, reports",
    10: "backend → Foundry project: HTTPS 443 Agent Service API for agents 1–5 (Azure AI User, Cognitive Services OpenAI User)",
    11: "backend → Content Understanding: HTTPS 443 Analyze – optional, scans/images only (EXTRACTION_MODE=auto, CU_ENABLED; default: LLM extraction) (Cognitive Services User)",
    12: "backend → AI Search: HTTPS 443 push to historical-signals (HISTORICAL_INDEX_LIVE_ENABLED), optional find_similar via index (FIND_SIMILAR_BACKEND=index, SQL fallback) (Search Index Data Contributor)",
    13: "Foundry Agent Service → models: inference per agent via AGENT_MODEL_*/AGENT_REASONING_* (gpt-6.2-astra, gpt-6.1-sol, gpt-6.1-terra), embeddings (EU Data Zone)",
    14: "Agents → Foundry IQ Knowledge Base: function tool search_knowledge_base, executed and audited by the backend (FOUNDRY_IQ_TOOLS_ENABLED, default off; astra: backend pre-fetch)",
    15: "Foundry IQ → AI Search: Knowledge Sources / indexes (regulatory, product, literature, signals)",
    16: "AI Search (system MI) → models: vectorization + query planning (Cognitive Services OpenAI User)",
    17: "Content Understanding (optional) → models: generative field extraction (UDI, lot, date, event, outcome …)",
    18: "Apps + Job → Application Insights: OpenTelemetry (traces, logs, metrics such as signal_to_decision_seconds)",
    19: "Foundry → Application Insights: agent tracing (project connection appinsights)",
    20: "Application Insights → Log Analytics (workspace-based); workbook + alerts evaluate via KQL",
    21: "Apps + Job → id-pms-app: token via managed identity endpoint; RBAC on ACR, KV, Storage, AI, Search",
    22: "App Gateway ↔ id-pms-agw: identity for Key Vault access",
    23: "id-pms-agw → Key Vault: TLS certificate as versionless secret (bootstrap via deployment script)",
    24: "ACR → Container Apps / Job: image pull HTTPS 443 (AcrPull via id-pms-app)",
    25: "azd → ARM / ACR (remote build) + postprovision: SQL users/roles, CU analyzers, search indexes, Fabric setup",
    26: "eudamed-gateway → authorities (Phase 2): HTTPS 443 AS4 (ebMS3/SOAP, signed) to EUDAMED or HPRA/MHRA MORE; pilot: EUDAMED_MODE=SIMULATOR",
    27: "Azure SQL (server MI) → Storage: automatic ledger digests to sqldbledgerdigests (WORM policy)",
    28: "Azure SQL → Fabric mirroring: continuous on weekdays, weekend pause Fri 20–Mon 06 (change feed → OneLake, Delta) via VNet data gateway (subnet fabric-gw) and private endpoint, no public access; server SAMI",
    29: "Mirrored DB → SQL analytics endpoint: mirrored tables pms.* + views pms_analytics.* / pms_ontology.* (deploy_sql_views.py)",
    30: "AI Search (system MI) → Storage knowledge: indexer / blob knowledge source (Storage Blob Data Reader)",
    31: "Agents 3/4 → Fabric Data Agent: function tool query_pms_analytics, executed by the backend with the app identity (FABRIC_DATA_AGENT_ENABLED, default off); hosted fabric_dataagent (OBO) interactive only",
    32: "backend → SQL analytics endpoint: TDS 1433, token id-pms-app (FABRIC_ANALYTICS_ENABLED); during an outage or the weekend pause, the backend computes on Azure SQL (calc_source=sql_fallback)",
    33: "Views pms_analytics.* → semantic model PmsAnalytics: Direct Lake on SQL (views with DirectQuery fallback)",
    34: "Views pms_ontology.* → ontology: data binding of entity types and relationships (live)",
    35: "Semantic model → data agent: data source (DAX)",
    36: "Ontology → data agent: business semantics (Fabric IQ)",
    37: "Orchestrator → Foundry Agent Service: thread + run per agent pms-<name> (azure-ai-agents, token id-pms-app, Azure AI User)",
    38: "Agent → function tool calls, executed in the backend against Azure SQL: lookup_device, find_similar_signals, event_series, risk_management_hazard; via flag search_knowledge_base, query_pms_analytics",
    39: "Sequence, controlled by the orchestrator: 1 → 2 → 3 → 4 → 5; HITL gates medical/RA review and PRRC approval (four-eyes)",
    40: "Orchestrator → Azure SQL Ledger: every agent run (model, prompt hash, rule set, KB snapshot) as audit_event (append-only)",
    41: "Orchestrator → Application Insights: OTel span per agent run (agent_span), agent_failures_total; Foundry tracing additionally via 19",
}

# group kind -> (fill, stroke, dash, title color)
GROUP_STYLE = {
    "ext": ("#FAFAFA", "#A19F9D", "6 4", "#323130"),
    "ext2": ("#FFF4EE", "#D83B01", "6 4", "#A4262C"),
    "azure": ("#FFFFFF", "#0078D4", None, "#0078D4"),
    "vnet": ("#F3F9FD", "#0078D4", "8 4", "#004E8C"),
    "subnet": ("#EAF3FB", "#5B9BD5", "4 3", "#004E8C"),
    "aca": ("#FFFFFF", "#7FBA00", None, "#3B6E00"),
    "plain": ("#F8F8F8", "#8A8886", None, "#323130"),
    "fabric": ("#F1FAF6", "#117865", None, "#0B5A4A"),
    "agents": ("#FBF9FE", "#8661C5", None, "#5C2E91"),
    "fas": ("#F4EFFB", "#8661C5", "6 3", "#5C2E91"),
}

TITLE = "PMS pilot for class III implants (EU · IE · GB · NI) – Azure solution architecture, AI agents, network & sizing"
SUBTITLE = ("Source: infra/*.bicep (default parameters) and architecture concept. Only public ingress: Application Gateway WAF_v2. "
            "SQL, Storage and Key Vault only via private endpoints (subnet pe); other PaaS services with Entra/RBAC. Firewall and VPN = Phase 2.")
LEGEND_Y = 1840
LEGEND_KINDS = [("https", "HTTPS / API call"), ("internal", "service-internal"), ("data", "data / replication"),
                ("identity", "identity / token / RBAC"), ("telemetry", "telemetry"), ("external", "external / Phase 2")]


def load_icons(icons_dir: Path | None) -> dict[str, bytes]:
    if icons_dir is None:
        icons_dir = Path(tempfile.gettempdir()) / "azure-arch-icons-v25"
        if not icons_dir.exists():
            print(f"Downloading {ICON_ZIP_URL} ...")
            data = urllib.request.urlopen(ICON_ZIP_URL, timeout=120).read()
            zipfile.ZipFile(io.BytesIO(data)).extractall(icons_dir)
    index = {p.name: p for p in icons_dir.rglob("*.svg")}
    missing = [n for n in ICONS.values() if n not in index]
    if missing:
        raise SystemExit(f"Icons not found: {missing}")
    return {k: index[n].read_bytes() for k, n in ICONS.items()}


def _with_viewbox(svg: bytes) -> bytes:
    # The Fabric SVGs only declare width/height; add the matching viewBox so they scale. The graphic is unchanged.
    end = svg.index(b">")
    head = svg[:end]
    if b"viewBox=" in head:
        return svg
    w = re.search(rb'\swidth="([0-9.]+)"', head).group(1)
    h = re.search(rb'\sheight="([0-9.]+)"', head).group(1)
    return head + b' viewBox="0 0 ' + w + b" " + h + b'"' + svg[end:]


def load_fabric_icons(icons_dir: Path | None) -> dict[str, bytes]:
    if icons_dir is None:
        icons_dir = Path(tempfile.gettempdir()) / "fabric-svg-icons-6.1.0"
        if not icons_dir.exists():
            print(f"Downloading {FABRIC_ICONS_URL} ...")
            data = urllib.request.urlopen(FABRIC_ICONS_URL, timeout=120).read()
            icons_dir.mkdir(parents=True)
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
                for m in tar.getmembers():
                    parts = m.name.split("/")
                    if m.isfile() and parts[:3] == ["package", "dist", "svg"] and len(parts) == 4 and parts[3].endswith(".svg"):
                        (icons_dir / parts[3]).write_bytes(tar.extractfile(m).read())
    index = {p.name: p for p in icons_dir.rglob("*.svg")}
    missing = [n for n in FABRIC_ICONS.values() if n not in index]
    if missing:
        raise SystemExit(f"Fabric icons not found: {missing}")
    return {k: _with_viewbox(index[n].read_bytes()) for k, n in FABRIC_ICONS.items()}


def node_size(n) -> int:
    if n[0] == "dns":
        return 48
    return 40 if n[0].endswith("_ref") else ICON


def label_xy(n):
    _, _, cx, y, _, _, pos = n
    size = node_size(n)
    if pos == "r":
        return cx + size // 2 + 8, y + size // 2 - 6
    return cx, y + size + 14


def badge_pos(points, seg):
    (x1, y1), (x2, y2) = points[seg], points[seg + 1]
    return (x1 + x2) / 2, (y1 + y2) / 2


def flow_color(no):
    return next(KINDS[e[1]][0] for e in EDGES if e[0] == no)


def legend_rows():
    items = sorted(FLOWS.items())
    per_col = (len(items) + 1) // 2
    for idx, (no, txt) in enumerate(items):
        col, row = divmod(idx, per_col)
        yield no, txt, 35 + col * 1290, LEGEND_Y + 52 + row * 24.5


esc = lambda s: html.escape(s, quote=True)  # noqa: E731


# ----------------------------------------------------------------------------------------------
# SVG
# ----------------------------------------------------------------------------------------------

def _img(svg_bytes: bytes, x, y, size) -> str:
    b64 = base64.b64encode(svg_bytes).decode()
    return f'<image x="{x}" y="{y}" width="{size}" height="{size}" href="data:image/svg+xml;base64,{b64}"/>'


def build_svg(icons: dict[str, bytes]) -> str:
    o: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Segoe UI, Arial, sans-serif">',
        "<defs>",
    ]
    for kind, (color, _, _) in KINDS.items():
        o.append(f'<marker id="arr-{kind}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
                 f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{color}"/></marker>')
    o.append("<style>.lbl{paint-order:stroke;stroke:#fff;stroke-width:4px;stroke-linejoin:round}</style></defs>")
    o.append(f'<rect width="{W}" height="{H}" fill="#ffffff"/>')
    o.append(f'<text x="20" y="40" font-size="26" font-weight="600" fill="#201F1E">{esc(TITLE)}</text>')
    o.append(f'<text x="20" y="64" font-size="14" fill="#605E5C">{esc(SUBTITLE)}</text>')

    for _, x, y, w, h, title, kind, icon in GROUPS:
        fill, stroke, dash, tcolor = GROUP_STYLE[kind]
        d = f' stroke-dasharray="{dash}"' if dash else ""
        o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="1.5"{d}/>')
        tx = x + 10
        if icon:
            o.append(_img(icons[icon], x + 6, y + 4, 20))
            tx = x + 32
        o.append(f'<text x="{tx}" y="{y + 19}" font-size="13" font-weight="600" fill="{tcolor}">{esc(title)}</text>')

    for no, kind, pts, bidir, _ in EDGES:
        color, dash, width = KINDS[kind]
        d = f' stroke-dasharray="{dash}"' if dash else ""
        start = f' marker-start="url(#arr-{kind})"' if bidir else ""
        end = "" if kind == "assoc" else f' marker-end="url(#arr-{kind})"'
        pstr = " ".join(f"{x},{y}" for x, y in pts)
        o.append(f'<polyline points="{pstr}" fill="none" stroke="{color}" stroke-width="{width}"{d}{start}{end}/>')

    for n in NODES:
        _, icon, cx, y, _, _, pos = n
        size = node_size(n)
        o.append(f'<rect x="{cx - size / 2 - 2}" y="{y - 2}" width="{size + 4}" height="{size + 4}" fill="#ffffff" opacity="0.9"/>')
        o.append(_img(icons[icon], cx - size / 2, y, size))
        lx, ly = label_xy(n)
        anchor = "start" if pos == "r" else "middle"
        for i, line in enumerate([n[4]] + n[5]):
            style = ' font-size="12.5" font-weight="600" fill="#201F1E"' if i == 0 else ' font-size="11.5" fill="#3B3A39"'
            o.append(f'<text class="lbl" x="{lx}" y="{ly + i * 15}" text-anchor="{anchor}"{style}>{esc(line)}</text>')

    for no, kind, pts, _, seg in EDGES:
        if no is None:
            continue
        bx, by = badge_pos(pts, seg)
        o.append(f'<circle cx="{bx}" cy="{by}" r="11" fill="{KINDS[kind][0]}" stroke="#fff" stroke-width="1.5"/>')
        o.append(f'<text x="{bx}" y="{by + 4}" font-size="11" font-weight="700" text-anchor="middle" fill="#fff">{no}</text>')

    o.append(f'<rect x="20" y="{LEGEND_Y}" width="{W - 40}" height="{H - LEGEND_Y - 20}" rx="6" fill="#FAFAFA" stroke="#C8C6C4"/>')
    o.append(f'<text x="35" y="{LEGEND_Y + 24}" font-size="15" font-weight="600" fill="#201F1E">Communication flows (numbers in the diagram)</text>')
    lx = 900
    for kind, txt in LEGEND_KINDS:
        color, dash, width = KINDS[kind]
        d = f' stroke-dasharray="{dash}"' if dash else ""
        o.append(f'<line x1="{lx}" y1="{LEGEND_Y + 19}" x2="{lx + 40}" y2="{LEGEND_Y + 19}" stroke="{color}" '
                 f'stroke-width="{width + 0.5}"{d} marker-end="url(#arr-{kind})"/>')
        o.append(f'<text x="{lx + 48}" y="{LEGEND_Y + 23}" font-size="12" fill="#323130">{esc(txt)}</text>')
        lx += 48 + len(txt) * 7 + 30
    for no, txt, x, y in legend_rows():
        o.append(f'<circle cx="{x + 10}" cy="{y - 4}" r="10" fill="{flow_color(no)}"/>')
        o.append(f'<text x="{x + 10}" y="{y}" font-size="10.5" font-weight="700" text-anchor="middle" fill="#fff">{no}</text>')
        o.append(f'<text x="{x + 28}" y="{y}" font-size="12" fill="#323130">{esc(txt)}</text>')
    o.append("</svg>")
    return "\n".join(o)


# ----------------------------------------------------------------------------------------------
# draw.io
# ----------------------------------------------------------------------------------------------

def _img_style(svg_bytes: bytes) -> str:
    # draw.io expects "data:image/svg+xml,<base64>" (no ';base64', because ';' separates style entries)
    return f"shape=image;aspect=fixed;imageAspect=0;image=data:image/svg+xml,{base64.b64encode(svg_bytes).decode()};"


def build_drawio(icons: dict[str, bytes]) -> str:
    cells: list[str] = []
    counter = [10]

    def new_id():
        counter[0] += 1
        return f"c{counter[0]}"

    def vertex(value, style, x, y, w, h):
        cells.append(f'<mxCell id="{new_id()}" value="{esc(value)}" style="{esc(style)}" vertex="1" parent="1">'
                     f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')

    vertex(esc(TITLE), "text;html=1;fontSize=24;fontStyle=1;align=left;verticalAlign=middle;", 20, 20, 1800, 30)
    vertex(esc(SUBTITLE), "text;html=1;fontSize=13;fontColor=#605E5C;align=left;verticalAlign=middle;", 20, 52, 2500, 22)

    for _, x, y, w, h, title, kind, icon in GROUPS:
        fill, stroke, dash, tcolor = GROUP_STYLE[kind]
        st = (f"rounded=1;arcSize=1;whiteSpace=wrap;html=1;fillColor={fill};strokeColor={stroke};strokeWidth=1.5;"
              f"verticalAlign=top;align=left;spacingLeft={30 if icon else 8};spacingTop=-2;fontStyle=1;fontSize=13;fontColor={tcolor};"
              + (f"dashed=1;dashPattern={dash};" if dash else ""))
        vertex(esc(title), st, x, y, w, h)
        if icon:
            vertex("", _img_style(icons[icon]), x + 6, y + 4, 20, 20)

    for no, kind, pts, bidir, _ in EDGES:
        color, dash, width = KINDS[kind]
        st = (f"edgeStyle=none;html=1;rounded=0;strokeColor={color};strokeWidth={width};"
              + (f"dashed=1;dashPattern={dash};" if dash else "")
              + ("endArrow=none;" if kind == "assoc" else "endArrow=block;endFill=1;")
              + ("startArrow=block;startFill=1;" if bidir else "startArrow=none;"))
        (sx, sy), (tx, ty) = pts[0], pts[-1]
        mids = "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in pts[1:-1])
        arr = f'<Array as="points">{mids}</Array>' if mids else ""
        cells.append(f'<mxCell id="{new_id()}" value="" style="{esc(st)}" edge="1" parent="1"><mxGeometry relative="1" as="geometry">'
                     f'<mxPoint x="{sx}" y="{sy}" as="sourcePoint"/><mxPoint x="{tx}" y="{ty}" as="targetPoint"/>{arr}</mxGeometry></mxCell>')

    for n in NODES:
        _, icon, cx, y, title, lines, pos = n
        size = node_size(n)
        value = f"<b>{esc(title)}</b>" + "".join(f"<br>{esc(line)}" for line in lines)
        if pos == "r":
            lp = "labelPosition=right;verticalLabelPosition=middle;align=left;verticalAlign=middle;"
        else:
            lp = "labelPosition=center;verticalLabelPosition=bottom;align=center;verticalAlign=top;"
        vertex(value, _img_style(icons[icon]) + lp + "html=1;fontSize=11;labelBackgroundColor=#FFFFFF;", cx - size / 2, y, size, size)

    for no, kind, pts, _, seg in EDGES:
        if no is None:
            continue
        bx, by = badge_pos(pts, seg)
        vertex(str(no), f"ellipse;html=1;fillColor={KINDS[kind][0]};strokeColor=#FFFFFF;fontColor=#FFFFFF;fontStyle=1;fontSize=11;",
               bx - 11, by - 11, 22, 22)

    vertex("", "rounded=1;arcSize=1;html=1;fillColor=#FAFAFA;strokeColor=#C8C6C4;", 20, LEGEND_Y, W - 40, H - LEGEND_Y - 20)
    vertex("Communication flows (numbers in the diagram)", "text;html=1;fontSize=15;fontStyle=1;align=left;", 35, LEGEND_Y + 6, 600, 26)
    lx = 900
    for kind, txt in LEGEND_KINDS:
        color, dash, width = KINDS[kind]
        st = (f"edgeStyle=none;html=1;strokeColor={color};strokeWidth={width};endArrow=block;endFill=1;"
              + (f"dashed=1;dashPattern={dash};" if dash else ""))
        cells.append(f'<mxCell id="{new_id()}" value="" style="{esc(st)}" edge="1" parent="1"><mxGeometry relative="1" as="geometry">'
                     f'<mxPoint x="{lx}" y="{LEGEND_Y + 19}" as="sourcePoint"/><mxPoint x="{lx + 40}" y="{LEGEND_Y + 19}" as="targetPoint"/></mxGeometry></mxCell>')
        vertex(esc(txt), "text;html=1;fontSize=12;align=left;verticalAlign=middle;", lx + 46, LEGEND_Y + 9, len(txt) * 7 + 20, 20)
        lx += 48 + len(txt) * 7 + 30
    for no, txt, x, y in legend_rows():
        vertex(str(no), f"ellipse;html=1;fillColor={flow_color(no)};strokeColor=none;fontColor=#FFFFFF;fontStyle=1;fontSize=10;", x, y - 14, 20, 20)
        vertex(esc(txt), "text;html=1;fontSize=12;align=left;verticalAlign=middle;", x + 26, y - 14, 1250, 20)

    return ('<mxfile host="generate_architecture.py"><diagram id="pms-arch" name="PMS pilot architecture">'
            f'<mxGraphModel dx="{W}" dy="{H}" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" '
            f'pageScale="1" pageWidth="{W}" pageHeight="{H}" math="0" shadow="0"><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
            + "".join(cells) + "</root></mxGraphModel></diagram></mxfile>")


# ----------------------------------------------------------------------------------------------
# PNG via headless Edge / Chrome
# ----------------------------------------------------------------------------------------------

def find_browser() -> str | None:
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    return shutil.which("msedge") or shutil.which("google-chrome") or shutil.which("chromium")


def render_png(svg_path: Path, png_path: Path, scale: float = 1.5) -> bool:
    browser = find_browser()
    if not browser:
        print("No Edge/Chrome found - PNG skipped.")
        return False
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        page = Path(tmp) / "render.html"
        page.write_text(f'<html><body style="margin:0"><img src="{svg_path.as_uri()}" width="{W}" height="{H}"></body></html>',
                        encoding="utf-8")
        if png_path.exists():
            png_path.unlink()
        # Headless Edge may keep background processes alive after writing the screenshot -> poll, then stop it.
        proc = subprocess.Popen([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                                 f"--user-data-dir={Path(tmp) / 'profile'}", f"--force-device-scale-factor={scale}",
                                 f"--window-size={W},{H}", f"--screenshot={png_path}", page.as_uri()],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 120
        last_size = -1
        while time.monotonic() < deadline and proc.poll() is None:
            size = png_path.stat().st_size if png_path.exists() else -1
            if size > 0 and size == last_size:
                break
            last_size = size
            time.sleep(1)
        if proc.poll() is None:
            if shutil.which("taskkill"):
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
            proc.kill()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                print("Warning: headless browser did not exit cleanly.")
    return png_path.exists()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--icons-dir", type=Path, default=None)
    ap.add_argument("--fabric-icons-dir", type=Path, default=None)
    ap.add_argument("--no-png", action="store_true")
    args = ap.parse_args()
    icons = load_icons(args.icons_dir) | load_fabric_icons(args.fabric_icons_dir)
    svg_path = OUT_DIR / f"{BASENAME}.svg"
    svg_path.write_text(build_svg(icons), encoding="utf-8")
    (OUT_DIR / f"{BASENAME}.drawio").write_text(build_drawio(icons), encoding="utf-8")
    if not args.no_png:
        render_png(svg_path, OUT_DIR / f"{BASENAME}.png")
    print("written:", ", ".join(sorted(p.name for p in OUT_DIR.glob(f"{BASENAME}.*"))))


if __name__ == "__main__":
    main()
