"""Generate the PMS pilot TARGET architecture diagram (draw.io + SVG + PNG) with official Microsoft icons.

Usage:
    python docs/pilot-target/generate_pilot_target_architecture.py [--icons-dir <dir>] [--fabric-icons-dir <dir>] [--no-png]

The diagram draws the target picture of the pilot after the pilot change plan
(docs/pilot-target/change-plan-data-and-identity.md) for docs/pilot-target/README.md. It is a concept and is
not implemented. Style, colours, groups and the numbers of the kept flows follow the pilot diagram
(docs/pilot/architecture/generate_architecture.py -> docs/pilot/architecture/pms-pilot-architecture.*), so that both
pictures can be compared side by side. Nodes carry the tags NEW or CHANGED; untagged nodes are as in the pilot.
The output is written to docs/diagrams/pilot-target-architecture.{drawio,svg,png}.

Azure services use the Azure Architecture Icons V25 (https://learn.microsoft.com/azure/architecture/icons/),
Microsoft Fabric items the npm package @fabric-msft/svg-icons 6.1.0 (MIT,
https://learn.microsoft.com/fabric/fundamentals/icons). Both packages are downloaded to a local cache if
--icons-dir / --fabric-icons-dir is not given. Icons are embedded (data URIs) into the generated files; the
raw icon packages are not committed. The PNG is rendered from the SVG with headless Microsoft Edge (or
Chrome) if available.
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
OUT_DIR = Path(__file__).resolve().parent.parent / "diagrams"
BASENAME = "pilot-target-architecture"
W, H = 2620, 3180
ICON = 64

# ----------------------------------------------------------------------------------------------
# Icons. An icon stands only for the Microsoft product that provides or hosts the building block.
# ICONS: file names from Azure_Public_Service_Icons V25. FABRIC_ICONS: file names from
# @fabric-msft/svg-icons 6.1.0 (dist/svg). The Fabric set has no item icon for the SQL analytics
# endpoint or the ontology; both are shown with the Microsoft Fabric icon. The OneLake shortcut uses
# links_64_item.svg; the package has no icon named for shortcuts.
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
    "contentsafety": "03390-icon-service-Content-Safety.svg",
}
FABRIC_ICONS = {
    "fabric": "fabric_48_color.svg",
    "mirrored_database": "mirrored_generic_database_64_item.svg",
    "semantic_model": "semantic_model_64_item.svg",
    "lakehouse": "lakehouse_64_item.svg",
    "shortcut": "links_64_item.svg",
}

# ----------------------------------------------------------------------------------------------
# Model: groups (boundaries), nodes (icon + label), edges (polyline + numbered badge)
# ----------------------------------------------------------------------------------------------
# group: id, x, y, w, h, title, style kind, header icon. A "\n" in a title starts a second title line.
GROUPS = [
    ("ext", 20, 80, 300, 2232, "External / internet", "ext", None),
    ("auth", 35, 840, 270, 600, "Authorities (reporting channels)", "ext2", None),
    ("azure", 350, 80, 1745, 2232, "Azure subscription · region swedencentral (EU) · resource group rg-pms-<env> · azd + Bicep", "azure", None),
    ("vnet", 380, 130, 920, 1115, "VNet vnet-pms-*  10.40.0.0/16", "vnet", "vnet"),
    ("snagw", 400, 175, 880, 215, "Subnet appgw 10.40.0.0/24 · NSG: GatewayManager 65200-65535, AzureLoadBalancer, Internet 80/443", "subnet", "subnet"),
    ("snaca", 400, 410, 880, 495, "Subnet aca 10.40.2.0/23 · delegated to Microsoft.App/environments · NSG: only from 10.40.0.0/24", "subnet", "subnet"),
    ("acaenv", 420, 455, 840, 435, "Container Apps Environment cae-pms-* · internal (ILB, no public IP) · workload profile Consumption", "aca", "acaenv"),
    ("snmcp", 400, 935, 880, 225, "Subnet data-mcp (new, own) · delegated to Microsoft.App/environments · internal ingress only", "subnet", "subnet"),
    ("mcpenv", 420, 980, 760, 165, "Container Apps Environment for the Data MCP (new) · internal", "aca", "acaenv"),
    ("ident", 380, 1275, 920, 380, "Identity, secrets & build", "plain", None),
    ("data", 1380, 105, 700, 345, "Data & audit · private endpoints only (subnet pe 10.40.4.0/24), Entra/RBAC", "plain", None),
    ("ai", 1380, 480, 700, 640, "Microsoft Foundry · agents, models & knowledge (EU Data Zone)", "plain", None),
    ("obs", 380, 1670, 1700, 205, "Observability · Azure Monitor", "plain", "monitor"),
    ("agents", 380, 1900, 1700, 397, "AI agents · decision track fixed: the worker controls the flow and runs every tool · investigation track "
     "(agents 3, 4 and 5 PSUR): typed Data MCP tools through the worker (stage 1), results are hypotheses · second round by rule (DI10)",
     "agents", None),
    ("orch", 395, 1935, 290, 347, "ca-pms-backend (Container App)", "aca", "app"),
    ("fas", 700, 1935, 1115, 347, "Foundry Agent Service · ais-pms-* / project pms-pilot (↑ flows 10, 13) · agents pms-<name>, "
     "versions pinned from CI (↑ 49), strict schemas", "fas", "fas"),
    ("jobgrp", 1835, 1935, 230, 347, "Container Apps Job (↑ 8, 18)", "aca", "app"),
    ("fabric", 2120, 80, 480, 2232, "Microsoft Fabric (SaaS) · capacity sizing: O78 · swedencentral", "fabric", None),
    ("fabws1", 2135, 112, 450, 1078, "Workspace of the mirror (existing) · mirror, Gold, ontology", "fabws", None),
    ("fabws2", 2135, 1210, 450, 390, "Analysis workspace (new)\nsemantic model through a OneLake shortcut", "fabws", None),
]

# node: id, icon, cx, y (top of icon), title, detail lines, label position (b=bottom, r=right, l=left)[, tag: "new" | "changed"]
NODES = [
    ("users", "users", 170, 130, "PMS users (browser, SPA)", ["MedicalReviewer · RAReviewer", "PRRC · Auditor · Admin"], "b"),
    ("entra", "entra", 170, 380, "Microsoft Entra ID", ["App registration (SPA + API)", "5 app roles, scope access_as_user",
     "+ Data MCP app registration, 3 app roles", "Data Agent app registration deleted"], "b", "changed"),
    ("deployer", "deployer", 170, 630, "Developer / azd · CI", ["azd up · remote build", "Hooks: Entra app, SQL users,",
     "CU analyzers, indexes, Fabric (Gold)", "CI: agent versions, stats.py oracle test"], "b", "changed"),
    ("eudamed", "globe", 170, 890, "EUDAMED (EU / NI)", ["AS4/M2M Access Point", "Pilot: simulator /sim (internal)"], "b"),
    ("hpra", "globe", 170, 1060, "HPRA (IE)", ["national interim · Phase 2"], "b"),
    ("mhra", "globe", 170, 1210, "MHRA MORE (GB, NI)", ["UK MDR Part 4A · Phase 2"], "b"),
    ("pip", "pip", 480, 225, "Public IP pip-agw-*", ["Standard · Static", "DNS label (FQDN)"], "b"),
    ("appgw", "appgw", 770, 225, "Application Gateway agw-pms-*", ["WAF_v2 · autoscale 1–2 instances", "Listener 443 (TLS AppGwSslPolicy20220101)", "80 → 301 HTTPS · path routing"], "b"),
    ("waf", "waf", 1110, 225, "WAF policy", ["Prevention · Microsoft DRS 2.1", "Bot Manager 1.1", "/sim/admin* optional IP filter"], "b"),
    ("frontend", "app", 530, 525, "ca-pms-frontend", ["Container App", "nginx :80 · 0.25 vCPU / 0.5 GiB", "Replicas 1–3 (HTTP scaling)",
     "+ triage of scan candidates (step 8)", "+ structural links, supplements (5a, 5b)"], "b", "changed"),
    ("backend", "app", 800, 525, "ca-pms-backend", ["Container App", "FastAPI :8000 · 1.0 vCPU / 2 GiB", "Replicas 1–3 · orchestrator agents 1–5"], "b"),
    ("gateway", "app", 1100, 525, "ca-pms-eudamed-gateway", ["Container App", "FastAPI :8100 · 0.5 vCPU / 1 GiB", "Replicas 1–3 · AS4 client + simulator"], "b"),
    ("job", "app", 800, 720, "caj-pms-deadline-watch = Agent 6", ["Container Apps Job", "Cron */15 * * * * · 0.5 vCPU / 1 GiB", "Backend image · retry 1"], "b"),
    ("weekly", "app", 1110, 690, "Weekly search job (step 8)", ["Container Apps Job · own managed identity",
     "reads the exploratory scan table weekly", "false discovery rate control", "writes scan candidates via the case API",
     "no agent (O102)"], "b", "new"),
    ("datamcp", "app", 1030, 1010, "Data MCP (Container App, stage 1)", ["internal MCP server · 4 typed read tools",
     "describe_model · query_metric", "follow_relationships (depth ≤ 3, ≤ 200)", "read_records (≤ 50 rows, case scope)",
     "budget per step [assumption] · audit per call", "case scope: structural neighbourhood (DI12)"], "l", "new"),
    ("dns", "dns", 540, 1178, "Private DNS zone <env-default-domain>", ["*.<domain> → static ILB IP of the ACA environment (VNet link)"], "r"),
    ("miapp", "mi", 490, 1310, "id-pms-app", ["User-assigned managed identity", "Apps + Job: AcrPull, KV Secrets User,",
     "Blob Data Contributor, AI roles,", "Search Index Data Reader (read only)", "Fabric: item Read + one OneLake role"], "b", "changed"),
    ("miagw", "mi", 760, 1310, "id-pms-agw", ["User-assigned managed identity", "App Gateway: KV Secrets User,", "Certificates Officer (bootstrap)"], "b"),
    ("kv", "kv", 1000, 1310, "Key Vault kv-pms-*", ["Standard · RBAC · soft delete", "TLS certificate (self-signed bootstrap)"], "b"),
    ("acr", "acr", 1205, 1310, "crpms*", ["Container Registry", "Basic · remote build"], "b"),
    ("miscan", "mi", 580, 1495, "Managed identity (weekly search)", ["User-assigned managed identity of the job",
     "item Read + one OneLake role on scan tables", "not the shared id-pms-app (step 4)"], "b", "new"),
    ("mimcp", "mi", 872, 1495, "Data MCP role identities (×3)", ["Managed identities", "Data.Correlation · Data.Risk · Data.Metrics",
     "each: item Read + one OneLake role", "stage 1: only the worker calls the Data MCP"], "b", "new"),
    ("miidx", "mi", 1120, 1495, "Index write identity [assumption]", ["writes pms-precedents and", "historical-signals through the",
     "QA-approved indexing pipeline", "which identity: open (step 4)"], "b", "new"),
    ("sql", "sql", 1540, 180, "Azure SQL sql-pms-* / DB pms", ["GP_S_Gen5_2 Serverless 0.5–2 vCore", "auto-pause · Entra-only auth",
     "Ledger tables · auditing → LAW", "+ case snapshots with SHA-256", "source of the case rate context (DI13)"], "b", "changed"),
    ("storage", "storage", 1890, 180, "Storage stpms*", ["Standard_ZRS · Hot · Entra only (RBAC)", "raw-signals · reports · knowledge", "evidence (WORM)", "sqldbledgerdigests (WORM)"], "b"),
    ("foundry", "foundry", 1500, 540, "Foundry ais-pms-* (AI Services S0)", ["Project pms-pilot · Agent Service",
     "Agents pms-* · versions pinned from CI", "no hosted index, KB or data agent tools"], "b", "changed"),
    ("fiq", "fiq", 1740, 540, "Foundry IQ (Knowledge Bases)", ["normative KB: regulatory, product,",
     "literature; no hist. signals or precedents", "engines kept: O120 (step 7)"], "b", "changed"),
    ("search", "search", 1975, 540, "AI Search srch-pms-*", ["Basic · 1 Replica · 1 Partition", "Knowledge Sources + vector index",
     "hist. signals · pms-precedents", "agents hold no index rights"], "b", "changed"),
    ("models", "models", 1500, 770, "Foundry Models (DataZoneStandard)", ["gpt-6.2-astra 50k · gpt-6.1-sol 100k TPM", "gpt-6.1-terra · 100k TPM", "text-embedding-3-large · Std · 50k"], "b"),
    ("cu", "cu", 1800, 770, "Content Understanding (optional)", ["scans/images only · EXTRACTION_MODE=auto", "Analyzer pms_clinical_letter", "Analyzer pms_hospital_report"], "b"),
    ("cs", "contentsafety", 1500, 1000, "Azure AI Content Safety (own resource)", ["Prompt Shields for free text by trust tier",
     "private endpoint · Microsoft Entra ID", "callers: worker and Data MCP identities"], "r", "new"),
    ("law", "law", 520, 1730, "Log Analytics log-pms-*", ["PerGB2018"], "b"),
    ("appi", "appi", 820, 1730, "Application Insights appi-pms-*", ["workspace-based · OpenTelemetry"], "b"),
    ("workbook", "workbook", 1120, 1730, 'Workbook "PMS Operations"', ["Agent runs, latency, errors, WAF,", "ackCodes, KPI metrics"], "b"),
    ("alerts", "alerts", 1420, 1730, "3 alert rules + action group", ["Deadline ≥ 90 % · gateway errors", "Agent errors"], "b"),
    ("diag", "monitor", 1760, 1730, "Diagnostic settings → LAW", ["App GW/WAF · ACA · SQL", "Storage · Key Vault"], "b"),
    ("mirror", "mirrored_database", 2360, 150, "Mirrored Database mdb_pms_sql", ["continuous on weekdays → OneLake (Delta)", "weekend pause via Logic Apps (cost measure)", "Ledger history stays in Azure SQL"], "b"),
    ("sqlep", "fabric", 2360, 330, "SQL analytics endpoint (mirror)", ["views pms_ontology.* only", "statistics views removed"], "b", "changed"),
    ("ontology", "fabric", 2360, 500, "Fabric IQ ontology PmsOntology", ["11 entity types, bound to pms_ontology.*",
     "stays until the Fabric IQ review (O85)", "outside the case path (DI8)"], "b"),
    ("gold", "lakehouse", 2360, 690, "Gold metric tables (lakehouse)", ["Art. 88 metrics, computed once", "bridges for the structural check (5a)",
     "exploratory scan table (step 8)", "PLM and ERP genealogy data (O117)", "materialized lake views or notebooks (O78)",
     "data-state stamp on every table version", "Delta versions for case snapshots"], "b", "new"),
    ("goldep", "fabric", 2360, 1046, "SQL analytics endpoint (Gold)", ["user identity mode (O80)", "OneLake security: item Read + one role",
     "read path of the worker and the Data MCP"], "b", "new"),
    ("shortcut", "shortcut", 2360, 1265, "OneLake shortcut", ["Gold tables into the analysis workspace",
     "Direct Lake through the shortcut: O79"], "b", "new"),
    ("semantic", "semantic_model", 2360, 1420, "Semantic model PmsAnalytics", ["Direct Lake on OneLake, no DirectQuery",
     "sums and displays; no DAX statistics", "12 tables on Gold · guardrail alerts", "reports show the data state"], "b", "changed"),
    ("orchestrator", "app", 552, 1975, "Workflow orchestrator (case worker)", ["deterministic · services/pipeline.py",
     "runs every tool, the Data MCP too (stage 1)", "structural check per case (DI9)", "second round by rule, supplements (DI10)",
     "rate context: stats.py on Azure SQL (DI13)", "Gold stamp check · Prompt Shields by tier"], "b", "changed"),
    ("sql_ref", "sql", 465, 2192, "Azure SQL (Ledger) ↑", ["audit_event, cases"], "b"),
    ("appi_ref", "appi", 612, 2192, "Application Insights ↑", ["agent_span, metrics"], "b"),
    ("ag1", "fas", 805, 1975, "1 Signal Intake & Triage", ["pms-signal-intake · gpt-6.1-terra (low)", "Tools: lookup_device, dedup",
     "LLM extraction (CU scans only) + PII", "beforehand in the backend · L4"], "b"),
    ("ag2", "fas", 1022, 1975, "2 Medical Assessment", ["gpt-6.2-astra (high) via Chat Completions", "without tools: ADR-010 exception (O121)",
     "+ profile medical_plausibility (DI10)", "+ blinded verifier gpt-6.1-sol (high):", "no Data MCP tool, no metrics",
     "backend pre-fetch · L2 · MedicalReviewer"], "b", "changed"),
    ("ag3", "fas", 1239, 1975, "3 Correlation & Detection", ["pms-correlation · gpt-6.1-sol (med)", "find_similar_signals, event_series,",
     "product data, technical docs", "+ structural check result (DI9)", "Data MCP via the worker: all 4 tools",
     "no hosted index tool · L4"], "b", "changed"),
    ("ag4", "fas", 1456, 1975, "4 Risk & Criticality", ["pms-risk-criticality · gpt-6.1-sol (high)", "rule packs EU/IE/GB/NI (authoritative)",
     "Data MCP via the worker: describe_model,", "query_metric, follow_relationships", "also in the second round (DI10)",
     "LLM narrative only · L2"], "b", "changed"),
    ("ag5", "fas", 1673, 1975, "5 Regulatory Reporting", ["gpt-6.1-terra (med) · PSUR gpt-6.1-sol", "Draft MIR / FSCA / trend",
     "PSUR: Data MCP via the worker,", "describe_model, query_metric", "after PRRC approval · L3"], "b", "changed"),
    ("ag6", "app", 1950, 1975, "6 Deadline Watch", ["app.jobs.deadline_watch", "deterministic · no LLM",
     "agent definition and prompts removed", "Cron */15 · SQL deadlines", "Escalation 50/75/90/100 %"], "b", "changed"),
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
    (9, "data", [(1260, 585), (1325, 585), (1325, 165), (1575, 165), (1890, 165), (1890, 180)], False, 3),
    (10, "https", [(1260, 620), (1340, 620), (1340, 515), (1500, 515), (1500, 540)], False, 2),
    (11, "https", [(1260, 735), (1800, 735), (1800, 770)], False, 0),
    (12, "https", [(1260, 645), (1355, 645), (1355, 528), (1975, 528), (1975, 540)], False, 2),
    (13, "internal", [(1500, 604), (1500, 770)], False, 0),
    (14, "internal", [(1532, 572), (1708, 572)], False, 0),
    (15, "internal", [(1772, 572), (1943, 572)], False, 0),
    (16, "identity", [(2007, 592), (2073, 592), (2073, 905), (1779, 905), (1515, 905), (1515, 834)], False, 3),
    (17, "internal", [(1768, 802), (1532, 802)], False, 0),
    (18, "telemetry", [(1260, 860), (1285, 860), (1285, 1510), (1285, 1695), (836, 1695), (836, 1730)], False, 1),
    (19, "telemetry", [(1468, 560), (1388, 560), (1388, 1180), (1388, 1420), (1388, 1708), (804, 1708), (804, 1730)], False, 2),
    (20, "telemetry", [(788, 1762), (552, 1762)], False, 0),
    (21, "identity", [(490, 890), (490, 1170), (490, 1230), (490, 1310)], False, 1),
    (22, "identity", [(745, 289), (745, 330), (660, 330), (660, 1100), (660, 1342), (728, 1342)], False, 2),
    (23, "identity", [(792, 1342), (882, 1342), (968, 1342)], False, 1),
    (24, "https", [(1205, 1310), (1205, 1220), (1205, 1170), (1205, 890)], False, 1),
    (25, "https", [(202, 662), (340, 662), (340, 1662), (1266, 1662), (1266, 1342), (1237, 1342)], False, 2),
    (26, "external", [(1068, 575), (955, 575), (955, 920), (305, 920)], False, 2),
    (27, "data", [(1572, 212), (1858, 212)], False, 0),
    (28, "data", [(1540, 180), (1540, 150), (2250, 150), (2250, 182), (2328, 182)], False, 1),
    (29, "data", [(2360, 214), (2360, 284), (2360, 330)], False, 1),
    (30, "identity", [(2007, 556), (2054, 556), (2054, 222), (1922, 222)], False, 1),
    (32, "data", [(1260, 800), (1340, 800), (1340, 950), (1620, 950), (2180, 950), (2180, 1078), (2328, 1078)], False, 3),
    (34, "data", [(2392, 375), (2510, 375), (2510, 532), (2392, 532)], False, 1),
    (37, "https", [(584, 1993), (720, 1993), (773, 1993)], False, 1),
    (38, "internal", [(773, 2021), (720, 2021), (584, 2021)], False, 0),
    (39, "internal", [(837, 2007), (990, 2007)], False, 0),
    (None, "internal", [(1054, 2007), (1207, 2007)], False, None),
    (None, "internal", [(1271, 2007), (1424, 2007)], False, None),
    (None, "internal", [(1488, 2007), (1641, 2007)], False, None),
    (40, "data", [(520, 2000), (410, 2000), (410, 2212), (445, 2212)], False, 0),
    (41, "telemetry", [(520, 2030), (428, 2030), (428, 2180), (612, 2180), (612, 2192)], False, 2),
    (42, "internal", [(1030, 890), (1030, 950), (1030, 1010)], False, 0),
    (43, "data", [(1046, 1074), (1046, 1100), (1120, 1100), (2328, 1100)], False, 1),
    (44, "https", [(1062, 1042), (1190, 1042), (1468, 1042)], False, 0),
    (45, "https", [(1260, 830), (1315, 830), (1315, 1012), (1468, 1012)], False, 1),
    (46, "data", [(2392, 190), (2535, 190), (2535, 715), (2392, 715)], False, 2),
    (47, "data", [(2392, 740), (2560, 740), (2560, 1297), (2392, 1297)], False, 1),
    (None, "data", [(2328, 1297), (2230, 1297), (2230, 1452), (2328, 1452)], False, None),
    (48, "identity", [(1152, 1527), (2107, 1527), (2107, 574), (2007, 574)], False, 0),
    (49, "https", [(202, 648), (300, 648), (300, 320), (300, 260), (300, 117), (1370, 117), (1370, 585), (1468, 585)], False, 2),
    (50, "identity", [(1014, 1074), (1014, 1180), (1014, 1260), (872, 1260), (872, 1495)], False, 1),
    (51, "data", [(1142, 710), (1180, 710), (1240, 710), (1365, 710), (1365, 925), (2200, 925), (2200, 1056), (2328, 1056)], False, 1),
    (52, "internal", [(1078, 722), (930, 722), (930, 582), (832, 582)], False, 0),
]

FLOWS = {
    1: "Users → Public IP / App Gateway: HTTPS 443 (TLS ≥ 1.2); HTTP 80 → 301 HTTPS; WAF inspects every request",
    2: "Browser ↔ Entra ID: OIDC/OAuth 2.0 auth code + PKCE (MSAL); access token with app roles, backend validates JWT (JWKS)",
    3: "Public IP → App Gateway listener (frontend IP configuration); WAF policy is associated with the gateway",
    4: "App GW → frontend: path /* · HTTPS 443 (re-encrypt, host header = app FQDN) → :80 · probe /",
    5: "App GW → backend: path /api/* · HTTPS 443 → :8000 · probe /api/health",
    6: "App GW → eudamed-gateway: /gateway/*, /sim/* · HTTPS 443 → :8100 · probe /health",
    7: "backend ↔ eudamed-gateway: internal ACA ingress HTTPS (EUDAMED_GATEWAY_URL / BACKEND_URL callback)",
    8: "Apps + Job → Azure SQL: TDS 1433 (TLS), Entra token of the UAMI; case, decision and ledger tables, case snapshots; "
       "the worker computes the case rate context here with stats.py (DI13)",
    9: "Apps → Storage: HTTPS 443 Blob (Storage Blob Data Contributor): raw-signals, evidence, reports",
    10: "backend → Foundry project: HTTPS 443 Agent Service API for agents 1–5, versions pinned from CI, nothing created at run time "
        "(Azure AI User, Cognitive Services OpenAI User)",
    11: "backend → Content Understanding: HTTPS 443 Analyze – optional, scans/images only (EXTRACTION_MODE=auto, CU_ENABLED; default: LLM extraction) (Cognitive Services User)",
    12: "backend → AI Search: HTTPS 443 queries of search_knowledge_base and find_similar_signals, run by the worker with "
        "Search Index Data Reader; agents hold no index rights",
    13: "Foundry Agent Service → models: inference per agent via AGENT_MODEL_*/AGENT_REASONING_* (gpt-6.2-astra, gpt-6.1-sol, gpt-6.1-terra), embeddings (EU Data Zone)",
    14: "Agents → Foundry IQ knowledge base: function tool search_knowledge_base, run and audited by the worker; "
        "FOUNDRY_IQ_TOOLS_ENABLED goes; engines kept: O120 (step 7)",
    15: "Foundry IQ → AI Search: knowledge sources of a normative knowledge base without historical signals or precedents "
        "(replaces FORBIDDEN_SOURCES)",
    16: "AI Search (system MI) → models: vectorization + query planning (Cognitive Services OpenAI User)",
    17: "Content Understanding (optional) → models: generative field extraction (UDI, lot, date, event, outcome …)",
    18: "Apps + Job → Application Insights: OpenTelemetry (traces, logs, metrics such as signal_to_decision_seconds)",
    19: "Foundry → Application Insights: agent tracing (project connection appinsights)",
    20: "Application Insights → Log Analytics (workspace-based); workbook + alerts evaluate via KQL",
    21: "Apps + Job → id-pms-app: token via managed identity endpoint; RBAC on ACR, KV, Storage, AI, Search (Index Data Reader); "
        "Fabric: item Read plus one OneLake security role",
    22: "App Gateway ↔ id-pms-agw: identity for Key Vault access",
    23: "id-pms-agw → Key Vault: TLS certificate as versionless secret (bootstrap via deployment script)",
    24: "ACR → Container Apps / Job: image pull HTTPS 443 (AcrPull via id-pms-app)",
    25: "azd → ARM / ACR (remote build) + postprovision: SQL users/roles, CU analyzers, search indexes, Fabric setup (builds Gold); "
        "CI: agent versions (49), stats.py oracle test",
    26: "eudamed-gateway → authorities (Phase 2): HTTPS 443 AS4 (ebMS3/SOAP, signed) to EUDAMED or HPRA/MHRA MORE; pilot: EUDAMED_MODE=SIMULATOR",
    27: "Azure SQL (server MI) → Storage: automatic ledger digests to sqldbledgerdigests (WORM policy)",
    28: "Azure SQL → Fabric mirroring: continuous on weekdays, weekend pause as a cost measure (change feed → OneLake, Delta) via VNet data gateway "
        "(subnet fabric-gw) and private endpoint, no public access; server SAMI",
    29: "Mirrored DB → SQL analytics endpoint (mirror): mirrored tables pms.* + views pms_ontology.* only; statistics views pms_analytics.* "
        "and v_data_freshness removed",
    30: "AI Search (system MI) → Storage knowledge: indexer / blob knowledge source (Storage Blob Data Reader)",
    32: "backend → SQL analytics endpoint (Gold): TDS 1433, token id-pms-app; metrics and the bridges of the structural check (DI9); "
        "a stale or missing stamp flags the case; no second computation",
    34: "Views pms_ontology.* → ontology PmsOntology: data binding (live); stays until the Fabric IQ review (O85), outside the case path (DI8)",
    37: "Orchestrator → Foundry Agent Service: Responses API with agent reference, strict schemas (token id-pms-app); ADR-010 exception (O121): "
        "medical stages on gpt-6.2-astra via Chat Completions without tools",
    38: "Agent → function tools run by the worker: lookup_device, find_similar_signals, event_series, risk_management_hazard, "
        "search_knowledge_base; agents 3, 4, 5 (PSUR) also Data MCP tools (42)",
    39: "Sequence, controlled by the orchestrator: 1 → 2 → 3 → 4 → 5; HITL gates medical/RA review and PRRC approval (four-eyes)",
    40: "Orchestrator → Azure SQL Ledger: every agent run (model, prompt hash, definition hash, rule set, KB snapshot) as audit_event (append-only)",
    41: "Orchestrator → Application Insights: OTel span per agent run (agent_span), agent_failures_total; Foundry tracing additionally via 19",
    42: "Worker → Data MCP: internal HTTPS, typed tool calls for agents 3, 4, 5 (PSUR); case ticket per case and agent step, "
        "case scope = structural neighbourhood (DI12); only the worker identity calls (stage 1)",
    43: "Data MCP → SQL analytics endpoint (Gold): parameterized queries, no SQL text from a model; one managed identity per role, "
        "each in one OneLake security role (steps 4, 5)",
    44: "Data MCP → Content Safety (Entra ID, private endpoint): Prompt Shields on T1 text in its own results, then delimiting and datamarking; "
        "T2 text is never returned [assumption]",
    45: "Worker → Content Safety (Entra ID, private endpoint): Prompt Shields on T1 and T2 text from its function tools before an agent sees it; "
        "T1 hit: field withheld, case flagged; T2 hit: AI_FAILED",
    46: "Mirrored tables → Gold: materialized lake views or notebooks (O78); Art. 88 indicators computed once, bridges of the structural check, "
        "scan table; data-state stamp per table version (steps 2, 5a, 8)",
    47: "Gold → OneLake shortcut → semantic model PmsAnalytics (analysis workspace): Direct Lake on OneLake, no DirectQuery fallback; "
        "through the shortcut: O79 (step 3)",
    48: "Index write identity → AI Search: writes pms-precedents and historical-signals through the QA-approved indexing pipeline [assumption]; "
        "which identity is open (step 4)",
    49: "CI → Foundry project: creates and pins the agent versions with strict schemas; AGENT_RUN records the definition hash (step 7)",
    50: "Data MCP → its role identities: token per role (Data.Correlation, Data.Risk, Data.Metrics); tokens are not passed through (step 4)",
    51: "Weekly search job → SQL analytics endpoint (Gold): reads the exploratory scan table kpi_structural_scan [name: assumption] "
        "with its own managed identity (step 8)",
    52: "Weekly search job → case API: writes scan candidates, a record type without a deadline of its own; QA and RA triage them; "
        "serious incidents go to the PRRC at once (step 8)",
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
    "fabws": ("#FFFFFF", "#117865", "6 3", "#0B5A4A"),
    "agents": ("#FBF9FE", "#8661C5", None, "#5C2E91"),
    "fas": ("#F4EFFB", "#8661C5", "6 3", "#5C2E91"),
}

# node tag -> (text, fill); the pill sits on the top-right corner of the icon
TAGS = {"new": ("NEW", "#107C10"), "changed": ("CHANGED", "#CA5010")}
TAG_W, TAG_H = 54, 16
TAG_NOTE = "untagged = as in the pilot"

TITLE = "PMS pilot for class III implants – target architecture after the pilot change plan (concept, not implemented)"
SUBTITLE = ("Next planned step of the pilot; not implemented, start date open. Sources: docs/pilot-target/README.md and "
            "docs/pilot-target/change-plan-data-and-identity.md (all steps, 1 to 8 including 5a and 5b). "
            "Today: docs/pilot/architecture/pms-pilot-architecture. Tags NEW / CHANGED; removed parts are listed below the flows.")
LEGEND_Y = 2342
LEGEND_KINDS = [("https", "HTTPS / API call"), ("internal", "service-internal"), ("data", "data / replication"),
                ("identity", "identity / token / RBAC"), ("telemetry", "telemetry"), ("external", "external / Phase 2")]
LEGEND_NOTE = ("Flow numbers 1–41 as in the pilot diagram docs/pilot/architecture/pms-pilot-architecture; 31, 33, 35 and 36 are removed; "
               "42–52 are new.")
REMOVED_TITLE = "Removed by the plan (see the pilot diagram)"
REMOVED = [
    "Fabric Data Agent in the case path: the hosted fabric_dataagent entries first, before step 2; query_pms_analytics, fabric_retrieval.py, "
    "the Data Agent settings and its app registration in step 7, after step 2 and before step 6 (a Data Agent for business units is O86)",
    "Statistics views pms_analytics.* and v_data_freshness, the live consistency job, the freshness gate and the heartbeat job (step 2); "
    "the DAX statistics measures and Consistency Deviations (step 3)",
    "Workspace Contributor of the backend identity, SELECT grants on 12 objects, Search Index Data Contributor of id-pms-app (step 4)",
    "Hosted index and knowledge-base tools, FOUNDRY_DISABLE_SEARCH_TOOL, FOUNDRY_IQ_TOOLS_ENABLED and the AI Search roles of the "
    "Foundry project identity; the deadline_watch agent definition and prompts; agent creation at run time (step 7)",
]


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
    cx, y, pos = n[2], n[3], n[6]
    size = node_size(n)
    if pos == "r":
        return cx + size // 2 + 8, y + size // 2 - 6
    if pos == "l":
        return cx - size // 2 - 8, y + size // 2 - 6
    return cx, y + size + 14


def node_tag(n):
    return n[7] if len(n) > 7 else None


def tag_xy(n):
    # pill on the top-right corner of the icon, clear of an arrow into the top centre
    return n[2] + node_size(n) // 2 - 20, n[3] - 6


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
        yield no, txt, 35 + col * 1290, LEGEND_Y + 76 + row * 24.5


def removed_box():
    y = LEGEND_Y + 76 + ((len(FLOWS) + 1) // 2) * 24.5 + 2
    return 35, y, W - 70, 46 + len(REMOVED) * 22


esc = lambda s: html.escape(s, quote=True)  # noqa: E731


# ----------------------------------------------------------------------------------------------
# SVG
# ----------------------------------------------------------------------------------------------

def _img(svg_bytes: bytes, x, y, size) -> str:
    b64 = base64.b64encode(svg_bytes).decode()
    return f'<image x="{x}" y="{y}" width="{size}" height="{size}" href="data:image/svg+xml;base64,{b64}"/>'


def _svg_tag(x, y, text, fill) -> str:
    return (f'<rect x="{x}" y="{y}" width="{TAG_W}" height="{TAG_H}" rx="8" fill="{fill}"/>'
            f'<text x="{x + TAG_W / 2}" y="{y + 11.5}" font-size="9.5" font-weight="700" text-anchor="middle" fill="#FFFFFF">{text}</text>')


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

    titles: list[str] = []
    for _, x, y, w, h, title, kind, icon in GROUPS:
        fill, stroke, dash, tcolor = GROUP_STYLE[kind]
        d = f' stroke-dasharray="{dash}"' if dash else ""
        o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="1.5"{d}/>')
        tx = x + 10
        if icon:
            o.append(_img(icons[icon], x + 6, y + 4, 20))
            tx = x + 32
        # group titles are drawn after the edges, with a halo in the group fill, so crossing edges stay readable
        for i, line in enumerate(title.split("\n")):
            titles.append(f'<text class="lbl" style="stroke:{fill}" x="{tx}" y="{y + 19 + i * 16}" font-size="13" '
                          f'font-weight="600" fill="{tcolor}">{esc(line)}</text>')

    for no, kind, pts, bidir, _ in EDGES:
        color, dash, width = KINDS[kind]
        d = f' stroke-dasharray="{dash}"' if dash else ""
        start = f' marker-start="url(#arr-{kind})"' if bidir else ""
        end = "" if kind == "assoc" else f' marker-end="url(#arr-{kind})"'
        pstr = " ".join(f"{x},{y}" for x, y in pts)
        o.append(f'<polyline points="{pstr}" fill="none" stroke="{color}" stroke-width="{width}"{d}{start}{end}/>')
    o.extend(titles)

    for n in NODES:
        icon, cx, y, pos = n[1], n[2], n[3], n[6]
        size = node_size(n)
        o.append(f'<rect x="{cx - size / 2 - 2}" y="{y - 2}" width="{size + 4}" height="{size + 4}" fill="#ffffff" opacity="0.9"/>')
        o.append(_img(icons[icon], cx - size / 2, y, size))
        if node_tag(n):
            o.append(_svg_tag(*tag_xy(n), *TAGS[node_tag(n)]))
        lx, ly = label_xy(n)
        anchor = {"r": "start", "l": "end"}.get(pos, "middle")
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
    tx = lx
    for key in ("new", "changed"):
        o.append(_svg_tag(tx, LEGEND_Y + 11, *TAGS[key]))
        tx += TAG_W + 10
    o.append(f'<text x="{tx}" y="{LEGEND_Y + 23}" font-size="12" fill="#323130">{esc(TAG_NOTE)}</text>')
    o.append(f'<text x="35" y="{LEGEND_Y + 48}" font-size="12" fill="#605E5C">{esc(LEGEND_NOTE)}</text>')
    for no, txt, x, y in legend_rows():
        o.append(f'<circle cx="{x + 10}" cy="{y - 4}" r="10" fill="{flow_color(no)}"/>')
        o.append(f'<text x="{x + 10}" y="{y}" font-size="10.5" font-weight="700" text-anchor="middle" fill="#fff">{no}</text>')
        o.append(f'<text x="{x + 28}" y="{y}" font-size="12" fill="#323130">{esc(txt)}</text>')
    bx, by, bw, bh = removed_box()
    o.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="6" fill="#FFFFFF" stroke="#A19F9D" stroke-dasharray="6 4"/>')
    o.append(f'<text x="{bx + 15}" y="{by + 24}" font-size="13" font-weight="600" fill="#A4262C">{esc(REMOVED_TITLE)}</text>')
    for i, line in enumerate(REMOVED):
        o.append(f'<text x="{bx + 15}" y="{by + 50 + i * 22}" font-size="12" fill="#323130">• {esc(line)}</text>')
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
        vertex("<br>".join(esc(line) for line in title.split("\n")), st, x, y, w, h)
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

    def tag_vertex(text, fill, x, y):
        vertex(text, f"rounded=1;arcSize=50;html=1;fillColor={fill};fontColor=#FFFFFF;fontStyle=1;fontSize=9;strokeColor=none;"
                     "align=center;verticalAlign=middle;spacing=0;", x, y, TAG_W, TAG_H)

    for n in NODES:
        icon, cx, y, title, lines, pos = n[1], n[2], n[3], n[4], n[5], n[6]
        size = node_size(n)
        value = f"<b>{esc(title)}</b>" + "".join(f"<br>{esc(line)}" for line in lines)
        if pos == "r":
            lp = f"labelPosition=right;verticalLabelPosition=middle;align=left;verticalAlign=top;spacingLeft=6;spacingTop={size // 2 - 18};"
        elif pos == "l":
            lp = f"labelPosition=left;verticalLabelPosition=middle;align=right;verticalAlign=top;spacingRight=6;spacingTop={size // 2 - 18};"
        else:
            lp = "labelPosition=center;verticalLabelPosition=bottom;align=center;verticalAlign=top;"
        vertex(value, _img_style(icons[icon]) + lp + "html=1;fontSize=11;labelBackgroundColor=#FFFFFF;", cx - size / 2, y, size, size)
        if node_tag(n):
            tag_vertex(*TAGS[node_tag(n)], *tag_xy(n))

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
    tx = lx
    for key in ("new", "changed"):
        tag_vertex(*TAGS[key], tx, LEGEND_Y + 11)
        tx += TAG_W + 10
    vertex(esc(TAG_NOTE), "text;html=1;fontSize=12;align=left;verticalAlign=middle;", tx - 2, LEGEND_Y + 9, 200, 20)
    vertex(esc(LEGEND_NOTE), "text;html=1;fontSize=12;fontColor=#605E5C;align=left;verticalAlign=middle;", 33, LEGEND_Y + 34, 1600, 20)
    for no, txt, x, y in legend_rows():
        vertex(str(no), f"ellipse;html=1;fillColor={flow_color(no)};strokeColor=none;fontColor=#FFFFFF;fontStyle=1;fontSize=10;", x, y - 14, 20, 20)
        vertex(esc(txt), "text;html=1;fontSize=12;align=left;verticalAlign=middle;", x + 26, y - 14, 1250, 20)
    bx, by, bw, bh = removed_box()
    vertex("", "rounded=1;arcSize=2;html=1;fillColor=#FFFFFF;strokeColor=#A19F9D;dashed=1;dashPattern=6 4;", bx, by, bw, bh)
    vertex(esc(REMOVED_TITLE), "text;html=1;fontSize=13;fontStyle=1;fontColor=#A4262C;align=left;verticalAlign=middle;",
           bx + 13, by + 10, 600, 20)
    for i, line in enumerate(REMOVED):
        vertex(esc("• " + line), "text;html=1;fontSize=12;align=left;verticalAlign=middle;", bx + 13, by + 36 + i * 22, bw - 30, 20)

    return ('<mxfile host="generate_pilot_target_architecture.py"><diagram id="pms-target" name="PMS pilot target architecture">'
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
