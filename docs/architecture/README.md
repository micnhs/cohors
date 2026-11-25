# Architekturbild PMS-Pilot

Lösungsarchitektur des PMS-Piloten (Klasse-III-Implantate, Märkte EU · IE · GB · NI) mit offiziellen Azure-Symbolen: Komponenten, Kommunikationsflüsse, Netzwerk und Sizing. Grundlage sind das Architekturkonzept und die Bicep-Standardparameter in [`/infra`](../../infra).

![PMS-Pilot Architektur](pms-pilot-architecture.png)

## Dateien

| Datei | Zweck |
|---|---|
| [`pms-pilot-architecture.drawio`](pms-pilot-architecture.drawio) | Editierbare Quelle (draw.io / diagrams.net, VS Code-Erweiterung „Draw.io Integration“) |
| [`pms-pilot-architecture.svg`](pms-pilot-architecture.svg) | Vektorgrafik (Icons eingebettet) |
| [`pms-pilot-architecture.png`](pms-pilot-architecture.png) | Rastergrafik für Präsentationen (2620 × 2440 px × 1,5) |
| [`generate_architecture.py`](generate_architecture.py) | Generator: ein Modell → drawio, SVG, PNG |

Neu erzeugen (lädt das Icon-Paket bei Bedarf nach `%TEMP%`, PNG via headless Edge/Chrome):

```powershell
python docs\architecture\generate_architecture.py            # alle drei Formate
python docs\architecture\generate_architecture.py --no-png   # ohne Browser
python docs\architecture\generate_architecture.py --icons-dir <entpacktes Icon-Paket>
```

Änderungen am Bild bitte im Generator vornehmen (Knoten, Kanten, Legende), damit die drei Formate konsistent bleiben. Manuelle Anpassungen in draw.io sind möglich, werden aber beim nächsten Lauf überschrieben.

### Datenmodell-Bilder (Fabric)

| Datei | Inhalt |
|---|---|
| [`pms-ontology.svg`](pms-ontology.svg) / [`.png`](pms-ontology.png) | Fabric-IQ-Ontologie „PmsOntology“: 11 Entitäten mit wichtigsten Eigenschaften (PK/FK), 15 beschriftete Beziehungen (n:1 bzw. n:m über `fact_case_signal`/`fact_case_imdrf`), Regeln R1–R3 als Annotation, Live-Bindung jeder Entität an ihre View `pms_ontology.*` am SQL-Analytics-Endpoint der gespiegelten Datenbank `mdb_pms_sql` |
| [`pms-semantic-model.svg`](pms-semantic-model.svg) / [`.png`](pms-semantic-model.png) | Semantisches Modell „PmsAnalytics“ (Direct Lake on SQL; Views mit DirectQuery-Fallback): 11 Tabellen mit Quell-View `pms_analytics.*`, 3 Beziehungen, 34 Measures nach Anzeigeordnern (Raten, Trend nach Art. 88, Betrieb, Reporting, Konsistenz) |
| [`generate_fabric_models.py`](generate_fabric_models.py) | Generator für beide Bilder (SVG direkt, PNG via headless Edge/Chrome) |

Quelle sind die TMDL-Definitionen unter `fabric/ontology/PmsOntology.Ontology` und `fabric/semantic-model/PmsAnalytics.SemanticModel`. Der Generator liest Entitäten, Beziehungen, Regeln, Tabellen und Measures direkt daraus; im Skript stehen nur Layout und deutsche Beschriftungen. Fehlt für ein neues Element ein Layout-Eintrag, bricht er mit einer Meldung ab. Nach Änderungen neu ausführen:

```powershell
python docs\architecture\generate_fabric_models.py
```

## Inhalt des Bildes

- **Extern / Internet:** Nutzer (Browser-SPA) mit den App-Rollen, Microsoft Entra ID und der Entwickler mit `azd`.
- **Azure-Abonnement:** Region `swedencentral`, Ressourcengruppe `rg-pms-<env>`.
  - VNet mit Subnetz `appgw` (Application Gateway, WAF), Subnetz `aca` (interne Container-Apps-Umgebung, privates DNS) und Subnetz `pe` (Private Endpoints für SQL, Storage, Key Vault).
  - Daten & Audit: SQL Ledger und Storage mit WORM, beide nur über Private Endpoint erreichbar.
  - Azure AI Foundry: Agent Service, Modelle, Foundry IQ, AI Search, Content Understanding (optional, nur Scans/Bilder).
  - Identität, Secrets & Build: Managed Identities, Key Vault, ACR.
  - Observability.
- **Microsoft Fabric (F2, optional):** kontinuierliches Mirroring der Azure SQL, SQL-Analytics-Endpoint mit den Views `pms_analytics.*` (Raten, Baseline, Poisson, CUSUM, KPIs) und `pms_ontology.*`, Semantisches Modell `PmsAnalytics` (Direct Lake), Fabric-IQ-Ontologie (live an `pms_ontology.*` gebunden) und Data Agent. Die Ledger-Historie bleibt als Audit-Nachweis in Azure SQL. Als Kostenmaßnahme des Piloten pausieren zwei Logic Apps die Kapazität standardmäßig von Fr 20:00 bis Mo 06:00 (Europe/Berlin); in dieser Zeit rechnet das Backend auf Azure SQL (`calc_source = sql_fallback`). `FABRIC_PAUSE_MODE=nightly` pausiert zusätzlich werktags nachts.
- **KI-Agenten (Band unten):** Deployment und Laufzeit der sechs Agenten, siehe Abschnitt [KI-Agenten](#ki-agenten--hosting-modell-tools-identität).
- **Behörden:** EUDAMED (AS4, im Pilot simuliert), HPRA und MHRA (Phase 2).
- **Kommunikationsflüsse 1–41:** Die nummerierte Legende unter dem Bild nennt pro Fluss Protokoll, Port, Pfad-Routing und Identität/RBAC.
  - Linienarten: HTTPS/API, dienstintern, Daten/Replikation, Identität/Token, Telemetrie, extern/Phase 2.

## KI-Agenten – Hosting, Modell, Tools, Identität

Laufzeitmodell (geprüft gegen den Backend-Code `backend/app/agents/*`, `services/pipeline.py`, `jobs/deadline_watch.py`):

- Ein **deterministischer Workflow-Orchestrator** im Container App `ca-pms-backend` steuert die Reihenfolge 1 → 5 und die Human-in-the-Loop-Gates (Fluss 39). `AGENT_PROVIDER=foundry` nutzt Foundry; `mock` läuft offline ohne LLM.
- Die **Agenten 1–5** sind Agent-Definitionen `pms-<name>` im **Foundry Agent Service** (AI Services `ais-pms-*`, Projekt `pms-pilot`). Je Lauf legt der Orchestrator einen Thread und einen Run an (Fluss 37). Die Inferenz läuft auf den Modell-Deployments der EU Data Zone (Fluss 13).
- **Function-Tools** werden als Callbacks im Backend gegen Azure SQL ausgeführt (Fluss 38). Zahlen, Statistik und MDR-Kritikalität kommen dadurch nie vom LLM.
- **Agentenisolation:** Welche Function Tools ein Agent sieht und ausführen lassen darf, legt allein die Allowlist `AGENT_FUNCTION_TOOLS` (`backend/app/agents/function_schemas.py`) fest. Durchgesetzt wird sie in `run_agent` und im Eval-Gate (`agent_boundary`: nur erlaubte Tools, beim Verifier zusätzlich kein Historien-, Präzedenzfall- oder Statistikkontext), im Foundry-Provider (Tool-Angebot, Tool-Aufrufe, Grounding) und in `create_or_update_agents.py` (Abbruch bei nicht erlaubten Tools in einer YAML-Datei). Statistik erhalten nur Correlation und Risk: `shared_statistics` aus dem Backend, ersatzweise eine SQL-Quartalsserie und, per Flag, `query_pms_analytics`.
- **Agent 6** läuft deterministisch ohne LLM als Container Apps Job.
- Jeder Agent-Run landet im SQL Ledger (Fluss 40) und als OTel-Span in Application Insights (Fluss 41); Foundry-Tracing kommt zusätzlich über Fluss 19.

| # | Agent (Foundry-Name) | Hosting / Laufzeit | Modell | Tools / Datenquellen | Autonomie | Identität |
|---|---|---|---|---|---|---|
| 1 | Signal Intake & Triage (`pms-signal-intake`) | Foundry Agent Service, aufgerufen vom Backend | gpt-6.1-terra (low) | `lookup_device`, Dedup (SQL). Feldextraktion vorab im Backend per LLM (Standard) bzw. Content Understanding nur für Scans/Bilder (`EXTRACTION_MODE=auto`), dazu PII-Redaktion | L4 | `id-pms-app` (Azure AI User, Cognitive Services User) |
| 2 | Medical Assessment (`pms-medical-assessment`) + Verifier | gpt-6.2-astra über **Foundry Chat Completions** (ohne Tool-Calling, Tool-Ergebnisse berechnet das Backend vorab); Verifier im Foundry Agent Service | gpt-6.2-astra (high); Verifier gpt-6.1-sol (high, `MEDICAL_VERIFIER_ENABLED`) | Isolation nach API-Vertrag v1.6 (§6, §18 Nr. 3); `pms-medical-assessment` 1.5.0: `risk_management_hazard`, `lookup_device`, `find_similar_signals` nur als Backend-Tool und bereinigt, also ohne `is_serious`/`imdrf_code` anderer Fälle und ohne Signale von Präzedenz-Quellfällen (`CANDIDATE`/`APPROVED`). Kein gehosteter Index `historical-signals` und keine Foundry-IQ-KB per MCP; gehostet ist wie beim Verifier nur `product-knowledge` (ein Index pro Agent); `regulatory-corpus` ist nur über `search_knowledge_base` bei `FOUNDRY_IQ_TOOLS_ENABLED` erreichbar, das dann die Index-Tools ersetzt. `create_or_update_agents.py` bricht bei Isolationsverletzungen ab. Flag `FOUNDRY_IQ_TOOLS_ENABLED`: `search_knowledge_base` (Regulatorik, Produkt, Literatur; ohne historische Signale und Präzedenzfälle), bei astra als Backend-Vorabruf. Live wirksam nach Neuprovisionierung der Agenten mit `foundry/scripts/create_or_update_agents.py` beim Deploy. Verifier blind (Allowlist): `risk_management_hazard`, `lookup_device`, KB nur Regulatorik und Produkt; keine historischen Signale, Präzedenzfälle oder Statistik | L2, MedicalReviewer | `id-pms-app` |
| 3 | Correlation & Signal Detection (`pms-correlation`) | Foundry Agent Service | gpt-6.1-sol (medium) | Kandidaten deterministisch aus SQL oder dem Live-Index `historical-signals` (`FIND_SIMILAR_BACKEND`), LLM ergänzt Notifications/Summary. AI-Search-Tool `historical-signals`. Flag `FABRIC_DATA_AGENT_ENABLED`: `query_pms_analytics` (Data Agent bzw. Views `pms_analytics.*`, SQL-Fallback) | L4 | `id-pms-app` |
| 4 | Risk & Criticality (`pms-risk-criticality`) | Statistik + Regelpakete EU/IE/GB/NI **im Backend** (autoritativ); Foundry-Agent nur für das Narrativ | gpt-6.1-sol (high) | `event_series`, Python-Statistik, Rule Packs. Flags: `query_pms_analytics`, `search_knowledge_base` (Regulatorik, Produkt) | L2 | `id-pms-app` |
| 5 | Regulatory Reporting (`pms-regulatory-reporting`) | Foundry Agent Service (Entwurf); Einreichung durch das Backend über `ca-pms-eudamed-gateway` | gpt-6.1-terra (medium); PSUR gpt-6.1-sol (high) | Report-Templates, Gateway-API (Fluss 7). Flag: `search_knowledge_base` (Regulatorik, Produkt) | L3, PRRC 4-Augen | `id-pms-app` |
| 6 | Deadline Watch | **Container Apps Job** `caj-pms-deadline-watch` (Backend-Image, `python -m app.jobs.deadline_watch`, Cron `*/15`) | – (deterministisch) | SQL-Tabelle `deadline`, Eskalation 50/75/90/100 %, Metrik `deadline_escalations_total` | L4 | `id-pms-app` |

**Abweichungen vom Konzept (Code-Stand Backend):**

- Foundry IQ (`search_knowledge_base`) und Fabric (`query_pms_analytics`) sind als Agent-Tools hinter Flags verdrahtet (`FOUNDRY_IQ_TOOLS_ENABLED`, `FABRIC_DATA_AGENT_ENABLED`, Standard aus). Das Backend führt sie aus und protokolliert Query, Treffer und Zitate im Audit (Flüsse 12, 14, 31). Für astra-Modelle ohne Tool-Calling ruft das Backend vorab ab. Harte Regeln (Meldepflicht, Kategorie, Fristen) bleiben deterministisch im Backend.
- Content Understanding ist **optional** und wird vom Backend nur für Scans/Bilder **vor** Agent 1 aufgerufen (Fluss 11), nicht als Agent-Tool. Standard ist die LLM-Extraktion (`EXTRACTION_MODE=auto`, `CU_ENABLED` aus Bicep, abschaltbar mit `azd env set ENABLE_CONTENT_UNDERSTANDING false`).
- Agent 4 ist im Kern deterministisch im Backend; der Foundry-Agent liefert nur die Begründung (Narrativ).
- Agent 6 läuft nicht in Foundry, sondern als Container Apps Job.
- Die Foundry-Agenten legt `foundry/scripts/create_or_update_agents.py` aus `foundry/agents/*.yaml` und `foundry/prompts` an bzw. aktualisiert sie. Das Skript ist nach dem ersten Deployment und nach jeder Änderung unter `foundry/` ein manueller Pflichtschritt ([Installation, 3.1, Schritt 8](../Installation.md#31-überblick-der-reihenfolge)). Die Rückfallebene im Backend (`_agent_ref` in `backend/app/agents/foundry.py` und `backend/app/connectors/literature_screening.py`), die einen fehlenden Agenten beim ersten Aufruf anlegen soll, griff bei einer Neuinstallation am 25.11.2026 nicht.

## Netzwerk

| Element | Wert |
|---|---|
| VNet | `10.40.0.0/16` |
| Subnetz `appgw` | `10.40.0.0/24`. NSG: GatewayManager 65200–65535, AzureLoadBalancer, Internet 80/443 |
| Subnetz `aca` | `10.40.2.0/23`, delegiert an `Microsoft.App/environments`. NSG: eingehend nur aus `10.40.0.0/24` |
| Subnetz `pe` | `10.40.4.0/24`, Private Endpoints für SQL, Blob Storage und Key Vault |
| Subnetz `fabric-gw` (optional) | `fabricGatewaySubnetPrefix` (z. B. `10.40.6.0/27`), delegiert an `Microsoft.PowerPlatform/vnetaccesslinks`. Nimmt das VNet Data Gateway für das Fabric-Mirroring auf |
| Öffentlicher Eingang | **Nur** Application Gateway (Public IP Standard, statisch, DNS-Label) |
| Pfad-Routing | `/api/*` → backend :8000 · `/gateway/*`, `/sim/*` → eudamed-gateway :8100 · `/*` → frontend :80 (HTTPS-Re-Encrypt auf App-FQDN) |
| Health Probes | `/api/health`, `/health`, `/` |
| Private DNS | Zone = ACA-Default-Domain, `*` → statische ILB-IP, VNet-Link. Dazu `privatelink.database.windows.net`, `privatelink.blob.core.windows.net`, `privatelink.vaultcore.azure.net` |
| SQL, Storage, Key Vault | Nur über Private Endpoint, öffentlicher Zugriff deaktiviert (`sqlPublicAccess=false`, Storage/Key Vault per Policy) |
| AI Search, AI Services, ACR | Öffentliche Endpunkte, Zugriff nur mit Entra ID/RBAC |

Private Endpoints für die übrigen PaaS-Dienste, Azure Firewall und VPN/ExpressRoute sind laut Konzept **Phase 2**, siehe die Härtungsliste in [`infra/README.md`](../../infra/README.md).

## Sizing (Bicep-Standardwerte)

| Ressource | SKU / Tier | Kapazität / Sizing | Quelle |
|---|---|---|---|
| Application Gateway | WAF_v2 | Autoscale min 1 / max 2. TLS-Policy AppGwSslPolicy20220101. 443 + 80→443-Redirect. Morgenstart Mo–Fr 06:00 (nur wenn gestoppt): Logic App `logic-pms-appgw-start-*`, Schalter `enableAppGatewaySchedule` (Standard an) | `infra/main.bicep`, `modules/appgw.bicep`, `modules/appgw-schedule.bicep` |
| WAF-Policy | Prevention | Microsoft_DefaultRuleSet 2.1 + BotManagerRuleSet 1.1. Optional IP-Filter `/sim/admin*` (`simAdminAllowedIpRanges`) | `modules/appgw.bicep` |
| Container Apps Environment | Consumption-Workload-Profil | Internal (ILB), VNet-integriert | `modules/aca-environment.bicep` |
| ca-pms-backend | Container App | 1.0 vCPU / 2 GiB, 1–3 Replicas | `infra/main.bicep` |
| ca-pms-frontend | Container App | 0.25 vCPU / 0.5 GiB, 1–3 Replicas | `infra/main.bicep` |
| ca-pms-eudamed-gateway | Container App | 0.5 vCPU / 1 GiB, 1–3 Replicas | `modules/container-app.bicep` |
| caj-pms-deadline-watch | Container Apps Job | 0.5 vCPU / 1 GiB, Cron `*/15 * * * *`, Timeout 600 s, Retry 1 | `infra/main.bicep`, `modules/container-job.bicep` |
| Azure SQL Database | GP_S_Gen5_2 (Serverless) | 0.5–2 vCore, Auto-Pause 60 min (greift im Betrieb nicht, weil der Job `caj-pms-deadline-watch` alle 15 min startet und die Datenbank abfragt; [Kostenmodell](../implementation/cost-model.md#22-assumptions), Annahme A9), Entra-only. Ledger-Tabellen aus dem Backend-Schema, Auditing inkl. LEDGER_OPERATION_GROUP. LTR (wöchentlich 12 W / monatlich 12 M / jährlich 10 J) ist vorbereitet, wird aber nur mit `autoPauseDelayMinutes = -1` angelegt, weil LTR die Auto-Pause verhindert (Phase 2) | `modules/sql.bicep` |
| Storage Account | Standard_ZRS, Hot | Container: raw-signals, evidence (WORM 365 d), reports, knowledge, sqldbledgerdigests (WORM 365 d) | `modules/storage.bicep` |
| Key Vault | Standard | RBAC, Soft-Delete 30 d | `modules/keyvault.bicep` |
| Container Registry | Basic | Remote Build durch `azd` | `modules/acr.bicep` |
| AI Services (Foundry) | S0 | Projekt `pms-pilot`, Verbindungen: aisearch, appinsights, pmsstorage | `modules/ai-foundry.bicep` |
| Modell gpt-6.2-astra | DataZoneStandard (EU) | Kapazität 50 = 50k TPM | `modules/ai-foundry.bicep` |
| Modell gpt-6.1-sol | DataZoneStandard (EU) | Kapazität 100 = 100k TPM | `modules/ai-foundry.bicep` |
| Modell gpt-6.1-terra | DataZoneStandard (EU) | Kapazität 100 = 100k TPM | `modules/ai-foundry.bicep` |
| Modell text-embedding-3-large | Standard | Kapazität 50 = 50k TPM | `modules/ai-foundry.bicep` |
| Content Understanding (optional, Scans) | über AI Services S0, pro Seite; `ENABLE_CONTENT_UNDERSTANDING` | Analyzer `pms-clinical-letter`, `pms-hospital-report` (Hook-Skript) | `infra/content-understanding` |
| Azure AI Search | Basic | 1 Replica, 1 Partition, Semantic Ranker (free) | `modules/search.bicep` |
| Log Analytics | PerGB2018 | 90 Tage Retention | `modules/monitoring.bicep` |
| Application Insights | workspace-based | Workbook „PMS Operations“, 3 Alert-Regeln + Action Group | `modules/monitoring.bicep`, `alerts.bicep`, `workbook.bicep` |
| Managed Identities | UAMI `id-pms-app`, `id-pms-agw` | App: AcrPull, Blob Data Contributor, KV Secrets User, Azure AI User, Cognitive Services (OpenAI) User, Search Index Data Contributor, Monitoring Metrics Publisher. AGW: KV Secrets User / Certificates Officer | `modules/identity.bicep`, `role-assignments.bicep` |
| Microsoft Fabric | Kapazität F2, swedencentral | Als Kostenmaßnahme des Piloten standardmäßig Mo 06:00 bis Fr 20:00 (Europe/Berlin) in Betrieb, kontinuierliches Mirroring; am Wochenende pausiert: Logic Apps `logic-pms-fabric-suspend-*` (Fr 20:00) und `logic-pms-fabric-resume-*` (Mo–Fr 06:00, Resume nur bei pausierter Kapazität, `startMirroring` nur wenn das Mirroring nicht läuft) mit der UAMI `id-pms-fabricops-*`, Schalter `enableFabricSchedule` (Standard an). Optional über `enableFabricCapacity` (Standard aus). Workspace, Mirroring, Views, Semantisches Modell, Ontologie und Data Agent per `fabric/scripts/setup_fabric.py`. `FABRIC_PAUSE_MODE=nightly` pausiert zusätzlich Mo–Fr 20:00–06:00. | `modules/fabric-capacity.bicep`, `modules/fabric-schedule.bicep`, `fabric/README.md` |

Kostenschätzungen stehen im [Kostenmodell](../implementation/cost-model.md) (englisch).

## Hinweis zu Symbolen

Das Bild verwendet die offiziellen **Azure Architecture Icons (V25)** von <https://learn.microsoft.com/azure/architecture/icons/>. Die Icons sind in drawio und SVG eingebettet; das Icon-Paket selbst wird nicht eingecheckt. Für Fabric und Entra ID enthält das Paket keine eigenen Symbole, deshalb wurden diese Ersatzsymbole verwendet:

| Komponente | Ersatzsymbol |
|---|---|
| Mirrored Azure SQL DB | SQL-Database |
| SQL-Analytics-Endpoint | SQL-Data-Warehouses |
| Fabric IQ Ontologie | Resource-Graph-Explorer |
| Semantisches Modell | Power-BI-Embedded |
| Fabric Data Agent | Bot-Services |
| Microsoft Entra ID | App-Registrations |
| Content Understanding | Azure-Applied-AI-Services |
| Container Apps / Job | Worker-Container-App / Scheduler-Job-Collections |
| Behörden | Globe-Success |
