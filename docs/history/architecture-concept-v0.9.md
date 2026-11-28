# PMS pilot for class III implants – architecture & implementation concept

> **Phase:** History · **Status:** Superseded by the pilot as built · **As of:** 2026-11-28

**Project:** Agentic Post-Market Surveillance (PMS) Pilot · **Repo:** `micnhs/cohors` · **As of:** 2026-11-19 · **Version:** 0.9 (pilot)

Basis: Case Study 5, *PMS class III – legal assessment*, *Regulatory analysis PMS/vigilance/PSUR/EUDAMED (2026-10-08)*, *PMS Technical Reference Architecture Paper v1.0 (2026-09-24)* (hereinafter "RefArch"), EUDAMED M2M User Guide, the EUDAMED Technical Documentation and the Playground documentation.

> [!NOTE]
> The [pilot target architecture](../pilot-target/README.md), the next planned step and a concept that is not implemented, changes the target picture in section 2: Fabric IQ and the Data Agent leave the case path, agents use no hosted search or Fabric tools, and the worker runs every tool an agent uses, including typed Data MCP tools on Gold.

---

## 1. Analysis of the documents – key findings

| # | Finding | Source | Consequence for the pilot |
|---|---|---|---|
| A1 | **Deadlines for vigilance reports** (MDR Art. 87): 2 days for a serious public health threat, 10 days for death or unanticipated serious deterioration, 15 days for other serious incidents. The deadline runs from the date of awareness (*awareness date*). Incomplete initial reports are permitted. | Analysis, RefArch 2.2, 7.4 | The deadline agent calculates from the awareness date. The deadline is additionally recorded as a ledger entry. |
| A2 | The **MIR form 7.3.1** has been mandatory since 2026-05-01. | Analysis, RefArch 8.6 | The canonical data model maps the MIR 7.3.1 sections (sections 1.x–3.x). |
| A3 | **EUDAMED:** The modules Actor, UDI/Device, Notified Bodies & Certificates and Market Surveillance have been mandatory since 2026-05-28. The **vigilance/PMS module is not yet live** (roadmap Q2 2027). From the notice of functionality, a transition period of 6 months applies. | Analysis, RefArch 13.2.1 | A configurable submission gateway with the channels *EUDAMED M2M*, *national interim* (HPRA, MHRA MORE) and a **simulator**. |
| A4 | **M2M connection:** AS4 (eDelivery, e-SENS profile) via an own access point to the EUDAMED access point (Domibus). The messages are SOAP with a Base64-encoded XML payload. Message types: Push, PullRequest, PullResponse, Acknowledge (with ackCode and processing report). Fields: serviceID, serviceOperation, serviceAccessToken, nodeCode (SRN), nodeID (partyID), messageID and correlationID (UUID), paging. Before production use, a successful submission in the Playground is mandatory. | M2M Guide, RefArch 13.2.3 | The simulator replicates exactly this protocol. Switchable modes: SIMULATOR → PLAYGROUND → PRODUCTION. |
| A5 | Before any report (PSUR, incident, FSCA, trend), the devices concerned must be registered (Art. 123(3)(ec)). | RefArch 13.2.4 | Before submission, a pre-check against the actor, device and certificate master data takes place. |
| A6 | **Great Britain:** UK MDR Part 4A, reporting via MHRA MORE with the GB form. **Northern Ireland:** EU MDR with the MHRA as competent authority (reporting via MORE with the EU form). **Ireland:** HPRA, until VGL is live. | Analysis, RefArch 2.6, 13.3 | Versioned, jurisdiction-specific **rule packs** EU / IE / GB / NI. |
| A7 | **Trend report** (Art. 88, MTR): method and threshold are defined in the PMS plan. **PSR** only by agreement with the authority. **PSUR** at least annually, submission to the notified body (NB). | Analysis, RefArch 2.2, 12.4 | The PMS plan is represented as an *executable configuration* (indicators, thresholds, observation windows). Statistics are deterministic. Reproducibility via lineage. |
| A8 | **Human gates are mandatory** for: reportability, causality, benefit-risk, CAPA/FSCA, PSUR conclusions, submission, closure as "not reportable" and master data changes. Four-eyes principle for FSCA, PSUR and submission. | Analysis, RefArch 1.3 | AI only provides proposals (autonomy L2–L4 according to the Case Study). All decisions are logged in the ledger as a hash chain. |
| A9 | **Immutable provenance chain** from the source via the agent output, the human change and the justification to the approval. Model, prompt, rule and knowledge base versions are stored as well. Retention 15 years (Art. 10(8)). | Analysis, RefArch 14.5 | → **Azure SQL Ledger is required** (see section 6). |
| A10 | **GDPR** (Art. 6(1)(c), Art. 9(2)(i)): data minimisation and pseudonymisation already at intake. Information requests must be purpose-bound. Missing data do **not** rule out causality, and reporting deadlines keep running regardless. | Legal assessment | PII redaction at intake. An "Information Request" process is documented. The deadlines keep running independently. |
| A11 | **EU AI Act, GAMP 5, ISO 13485, Part 11 equivalent.** KPIs of the Case Study: 70 % faster path from signal to decision, zero late reports, 60 % less PSUR effort. | Case Study | Evaluations, versioning, override tracking. KPI dashboard. |

---

## 2. Target picture (logical architecture)

```mermaid
flowchart LR
  subgraph Sources
    S1[Hospital reports / physician's letters]
    S2[Literature]
    S3[EUDAMED / authority notices]
    S4[Internal QA tests]
    S5[Patient reports]
    S6[Social media]
  end
  U[Reviewer web app] --> WAF[App Gateway WAF_v2]
  Sources --> API
  WAF --> FE[Frontend React]
  WAF --> API[PMS Backend API]
  API --> ORCH[Workflow orchestrator]
  ORCH --> AG[Foundry Agents]
  AG --> CU[Content Understanding]
  AG --> FIQ[Foundry IQ / AI Search]
  AG --> FAB[Fabric IQ Ontology + Data Agent]
  API --> SQL[(Azure SQL Ledger)]
  SQL -- Mirroring --> FAB
  API --> GW[EUDAMED Gateway]
  GW --> SIM[AS4 Simulator]
  GW -.-> EUD[EUDAMED Playground / Prod]
  API --> OBS[App Insights / OTel]
```

Diagram note: the dashed edge to EUDAMED stands for Phase 2 or the Playground connection.

**Mapping to the RefArch.** The processes P-01…P-08 are executed by the workflow orchestrator. Component mapping:

- C-01…C-03 (Intake): intake agent and Content Understanding.
- C-04…C-06 (Case Management): backend including the state machine.
- C-07 (Trend): statistics service.
- C-11 / C-12: Report Assembly and EUDAMED gateway.
- C-14: Fabric.
- C-18: SQL Ledger.
- C-21 (AI Governance): Foundry evaluations and version register.
- C-25: PMS plan as configuration.

---

## 3. Technology assessment (verified purpose)

| Building block | Use in the pilot | Rationale / boundaries | Decision |
|---|---|---|---|
| **Azure AI Foundry Agent Service** | Runtime of the six domain agents with tools: function calling, AI Search / Foundry IQ, Fabric data agent. Tracing. Evaluations. | Required. Brings managed threads, tool orchestration, tracing and evaluation. | **Yes** |
| **Foundry IQ** (knowledge bases on AI Search, agentic retrieval) | Knowledge base "Regulatory" (MDR, MDCG 2023-3, IMDRF Annex A–G codes, UK MDR) and "Product knowledge" (IFU, risk management file, PMS plan, literature). | Citable, multi-step retrieval with source references. Fulfils the obligation to substantiate the agent outputs. | **Yes** |
| **Azure AI Search** | Foundation of Foundry IQ. In addition, a vector/hybrid index "historical signals" for the similarity search (correlation). | Semantic similarity of case narratives cannot be mapped with SQL or the ontology. | **Yes** |
| **Fabric (mirroring, SQL analytics endpoint) + Fabric IQ ontology** | Canonical analysis model: Device, Lot, Actor, Certificate, Signal, Case, IMDRF code, Report, FSCA/CAPA, Exposure (sales figures). Azure SQL is continuously mirrored to OneLake. The ontology binds the entities live to the views `pms_ontology.*` in the SQL analytics endpoint and maps the relationships as a graph. | Correlations across entities, such as "all signals for lot X across all sources" or "same IMDRF code in other device families". Exposure denominators for the statistics. | **Yes** |
| **Fabric data agent** | Provided to Foundry agents as a tool. Natural-language queries against the ontology and the semantic model, e.g. for historical correlation and trend context. | This lets the agents query the data model without needing their own SQL access. | **Yes** (pilot: one agent) |
| **Semantic model (Power BI, Direct Lake)** | Metrics for MTR, PSR and PSUR: incidence rate per 1,000 implants, rates per IMDRF code, quarter or region, threshold breaches. Basis for dashboards and the data agent. | Sensible: metrics are defined **once** and used consistently (dashboard, data agent, PSUR tables). Reproducibility is traceable via the lineage tag. | **Yes** |
| **Azure Content Understanding** | Structured extraction from physician's letters and hospital reports (PDF, scan), MIR-like forms, study PDFs and emails. Fields: device/UDI, lot, implantation date, event, outcome, patient age. One analyzer per source type. | Faster, more robust extraction with confidence scores than pure LLM prompting. Supports the human in the loop at low confidence. | **Yes** (two analyzers in the pilot) |
| **Azure SQL Database (Ledger)** | System of record for cases, decisions, deadlines and submissions. Append-only audit trail. | See section 6. | **Yes** |
| **Azure Container Apps** | Hosting for backend, gateway/simulator and frontend. A Container Apps job for the deadline agent (every 15 minutes). | Simple, scalable, VNet-integrable behind App Gateway. | **Yes** |
| **Application Gateway WAF_v2** | Single public entry point. OWASP DRS in Prevention mode, TLS. | Required. | **Yes** |
| Azure AI Language (PII) | Redaction at intake (pseudonymisation boundary according to RefArch 7.3). | Data minimisation. | Pilot: simple regex/LLM redaction. Phase 2: PII service plus vault. |

---

## 4. Multi-agent design

The orchestration is implemented **deterministically** in the backend (state machine). Domain steps run as Foundry agents. Rationale: GAMP 5 validatability and a reproducible flow.

For every agent run, the following are logged: `agent_name`, `agent_version`, `model`, `model_version`, `prompt_hash`, `ruleset_version`, `kb_snapshot`, `trace_id`. Everything ends up in the ledger.

| Agent | Task | Tools | Autonomy |
|---|---|---|---|
| **1. Signal Intake & Triage** | Classify the source, extract fields via Content Understanding, remove PII, detect duplicates, match device and lot to the master data. Set the awareness date. | CU analyzer, device lookup, dedup search | L4 |
| **2. Medical Assessment** | Medical assessment: is there harm, and how severe is it (death, serious deterioration, intervention)? IMDRF codes Annex A (Device Problem), E (Clinical Signs), F (Health Effect). Causality according to the MDCG 2023-3 categories. Names missing information. | Foundry IQ (regulatory, IFU, risk management file) | L2 |
| **3. Correlation & Signal Detection** | Find similar historical cases (vector search). Same lot, same device family, same IMDRF code. Include literature and authority notices (FSNs of other manufacturers). | AI Search (historical signals), Fabric data agent, Foundry IQ (literature) | L4 + notification |
| **4. Risk & Criticality** | Statistical risk estimate: rate against the baseline, Poisson test, 95 % CI, CUSUM or threshold from the PMS plan. Comparison with risk management (Annex I 3(e)). **MDR criticality:** serious incident yes/no, SPHT, reporting category and deadline (2/10/15 days), trend-relevant (Art. 88). The result is a proposal. | Statistics tool (Python, deterministic), rule pack EU/IE/GB/NI | L2 |
| **5. Regulatory Reporting** | After the RA reviewer's decision: draft MIR 7.3.1 (initial/follow-up/final) or FSCA, trend report (MTR), PSR entry, PSUR sections. Mapping to the EUDAMED XML (pilot schema). | Report templates, gateway API | L3 |
| **6. Deadline Watch** | Runs periodically. Checks all open deadlines (report, follow-up, FSN comment 48 h, PSUR cycle, master data updates 30 days). Escalates in stages: 50 % → info, 75 % → escalation to the PRRC, 90 % → critical alert. | SQL, notification (UI, and email/Teams in Phase 2) | L4 |

**Local or offline mode:** a provider `AGENT_PROVIDER=mock` delivers deterministic, rule-based results. This way the demo also runs without Azure access. With `AGENT_PROVIDER=foundry`, the Foundry Agent Service is used (azure-ai-projects or Agent Framework SDK).

### 4.1 Case lifecycle (state machine)

```mermaid
stateDiagram-v2
  [*] --> RECEIVED
  RECEIVED --> TRIAGED: intake agent
  TRIAGED --> AI_ASSESSED: Medical + Correlation + Risk
  AI_ASSESSED --> MEDICAL_REVIEW
  MEDICAL_REVIEW --> DEFERRED: Defer (not directly relevant)
  MEDICAL_REVIEW --> RA_REVIEW: Accept / Modify + accept
  MEDICAL_REVIEW --> INFO_REQUESTED: Request information (deadline keeps running)
  INFO_REQUESTED --> MEDICAL_REVIEW
  DEFERRED --> MEDICAL_REVIEW: Reactivation (e.g. new trend)
  RA_REVIEW --> CLOSED_NOT_REPORTABLE: not reportable (justification)
  RA_REVIEW --> REPORT_DRAFTED: reportable
  REPORT_DRAFTED --> SUBMISSION_APPROVED: four-eyes approval
  SUBMISSION_APPROVED --> SUBMITTED: gateway
  SUBMITTED --> ACKNOWLEDGED: ackCode OK
  SUBMITTED --> SUBMISSION_FAILED: ackCode error
  SUBMISSION_FAILED --> REPORT_DRAFTED
  ACKNOWLEDGED --> REPORT_DRAFTED: follow-up report (RA/PRRC)
  ACKNOWLEDGED --> CLOSED
```

Roles (Entra ID app roles): `MedicalReviewer`, `RAReviewer`, `PRRC` (approval), `Auditor` (read-only plus ledger verification), `Admin`. In local mode, the user is selected via a demo header.

---

## 5. Canonical data model

The model is based on RefArch section 8 (E-01…E-22). Pilot scope:

| Entity | RefArch | Core attributes |
|---|---|---|
| Actor | E-17 | SRN, role (MF/AR/IM), name, country, status |
| Certificate | – | NB number, certificate no., type, valid until, Basic UDI-DIs |
| DeviceMaster | E-01 | Basic UDI-DI, UDI-DI, trade name, family (heart valve, stent, hip, knee, spine, ICD), class, markets, EMDN, legacy flag |
| DeviceInstance / Lot | E-02 | UDI-PI, lot/serial, manufacturing date, quantity sold per market (Exposure E-16) |
| Signal | E-03 | Source (HOSPITAL, LITERATURE, AUTHORITY, EUDAMED, QUALITY_TEST, PATIENT, SOCIAL_MEDIA), raw document ref (blob), extracted fields, confidence, awareness_date, jurisdiction |
| Case / Incident | E-04 / E-05 | Status, linked signals, device, lot, patient pseudonym, event description |
| AgentAssessment | – | Agent, version, output JSON, evidence (citations), trace ID |
| RiskAssessment | E-13 | Rate, baseline, p-value, CI, method, threshold, PMS plan version |
| ReportabilityDecision | E-07 | Proposal (AI) vs. decision (human), category, deadline, justification |
| ReviewDecision | – | Role, user, action, diff of the changes, justification, timestamp |
| RegulatoryReport | E-08 | Type (MIR_INITIAL/FOLLOWUP/FINAL, FSCA, TREND/MTR, PSR, PSUR), version, channel, payload, status |
| Submission | – | messageID, correlationID, channel, ackCode, EUDAMED reference, processing report |
| Deadline | – | Type, start date, due date, status, escalation level |
| TrendSignal | E-10 | Indicator, window, value, threshold, breach |
| PmsPlanIndicator | E-22 | Indicator, method, threshold, observation window, version |
| AuditEvent | E-20 | Append-only. Event, actor, object, payload hash, predecessor hash |
| ImdrfCode | Vocabulary | Annex A/E/F (pilot extract) |

The physical implementation as an SQL schema is in `backend/db`. Fabric continuously mirrors this schema to OneLake via mirroring. Cleansing and metrics reside as SQL views (`pms_analytics`, `pms_ontology`) in the SQL analytics endpoint, and the ontology uses the same entity names. The ledger history remains in Azure SQL as audit evidence.

---

## 6. Ledger & audit trail – assessment

**Result: a ledger is required.** Reasons:

- Immutable provenance chain (Analysis, A9).
- Electronic records according to the Part 11 equivalent or EU GMP Annex 11 as well as ISO 13485 4.2.5.
- Proof of integrity over the entire retention period; the retention itself is provided by backup, WORM storage and archive.
- Auditability by NB and authorities.

Implementation with **Azure SQL Database Ledger**:

- **Updatable ledger tables:** `case`, `review_decision`, `reportability_decision`, `regulatory_report`, `submission`, `deadline`. The history is chained automatically and cryptographically.
- **Append-only ledger table:** `audit_event`. Contains every agent run, every human decision and every status change.
- **Automatic digest storage** in Azure Blob Storage with an immutability policy (WORM). The endpoint `GET /api/audit/verify` calls `sys.sp_verify_database_ledger_from_digest_storage`. In the UI, there is the view "Integrity verified" for this.
- **Local mode:** SQL Server 2022 container (supports ledger) or, as a fallback, SQLite with hash chain emulation.

---

## 7. EUDAMED integration (gateway + simulator)

Component `eudamed-gateway`, a standalone service. Mapping to RefArch C-12 or IF-07/IF-09.

1. **Canonical → EUDAMED mapping:**
   - MIR 7.3.1 (vigilance, pilot schema `pms-pilot-v0`; the official XSDs for VGL are not yet final).
   - FSCA/FSN, trend (MTR), PSR, PSUR.
   - Device/UDI, Actor, Certificate (Pull).
2. **AS4/M2M client:** builds SOAP/AS4 envelopes according to the M2M Guide:
   - Message types Push, PullRequest, PullResponse, Acknowledge.
   - `serviceID` (e.g. DEVICE, ACTOR, CERTIFICATE, VIGILANCE, PSUR), `serviceOperation` (GET/POST/PUT/PATCH), `serviceAccessToken`, `nodeCode` (SRN), `nodeID` (partyID), `messageID`, `correlationID`, `pageNumber`, `pageSize`.
   - The XML is Base64-encoded. Idempotency via messageID. Retry with backoff.
   - Every sent and received message is stored as evidence in blob storage, the hash in the ledger.
3. **Modes** (`EUDAMED_MODE`):
   - `SIMULATOR`: default.
   - `PLAYGROUND`: configuration prepared. Requires an own access point (Domibus), the LAA approval and security keys.
   - `PRODUCTION`: Phase 2.
4. **Channel routing by jurisdiction:**
   - EU (excluding IE): EUDAMED as soon as VGL is live, otherwise national interim channels (MDCG 2021-1).
   - IE: HPRA package (email/PDF).
   - GB: MHRA MORE (GB form).
   - NI: MHRA MORE (EU form).
   - In the pilot, the HPRA and MORE channels are simulated: the package is generated and the dispatch is logged.
5. **Simulator (EUDAMED Mock Access Point):**
   - SOAP endpoint with schema and mandatory field validation as well as a token check.
   - Asynchronous Acknowledge with `ackCode` (SUCCESS, WARNING, ERROR) and processing report per entity.
   - Assigns EUDAMED references (e.g. `MIR-IE-2026-000123`).
   - Pull responses for Actor, Device and Certificate from seed data.
   - **Fault injection** via an admin API: latency, rejection, timeout, token expired, device not registered.
   - A dedicated UI view "EUDAMED mailbox" for the demo.
6. **Pre-submission check:** the devices are registered, the actor is active and the certificate is valid (Art. 123(3)(ec)).

---

## 8. PMS reporting

| Report | Logic in the pilot |
|---|---|
| **MTR / Trend (Art. 88)** | Indicators from the PMS plan, e.g. the rate of non-serious incidents per IMDRF code and family per quarter. Baseline over 8 quarters. Methods: exact Poisson test, CUSUM, threshold. If there is a significant increase, a TrendSignal is generated, from it a case, and from that the trend report draft. |
| **PSR (Periodic Summary Report)** | Summary report of similar, well-known incidents, provided that an agreement with the authority exists (configuration flag per device and authority). Quarterly aggregation. |
| **PSUR (Art. 86)** | Generated per device family and period: sales figures and population, incident tables (IMDRF), trends, FSCAs/CAPAs, literature, PMCF highlights. The agent creates the text for the benefit-risk conclusion as a **draft**. Approval by the PRRC under the four-eyes principle. Submission to the NB via the gateway. |

The figures come from deterministic SQL and Python calculations. The semantic model in Fabric delivers the same metrics for the dashboards. A lineage tag (data as of, PMS plan version) is stored in the report.

---

## 9. Observability & AI governance

- **OpenTelemetry** in all services (`azure-monitor-opentelemetry`), connected to Application Insights and Log Analytics. End-to-end `trace_id` from the UI via the API and the agents to the gateway.
- **Foundry Tracing** for agent runs: tool calls, tokens, latency. Linked to the same App Insights resource.
- **Foundry Evaluations:** Groundedness, Relevance, a custom evaluator for the accuracy of the IMDRF coding and of the seriousness classification against a gold standard from the sample signals. Content Safety.
- **Domain metrics:**
  - Signal-to-decision time.
  - Deadline compliance.
  - **Override rate** of the human reviewers (AI proposal vs. decision) as false-negative monitoring.
  - Agent error rate.
  - Gateway ackCodes.
- **Azure Monitor Workbook** "PMS Operations". Alerts: deadline ≥ 90 % used up, gateway errors, agent failure (fail-safe: the case then goes directly to manual assessment).

---

## 10. Security & infrastructure (pilot)

- **Network:**
  - One VNet with the subnets `appgw`, `aca` and `pe` (private endpoints), optionally `fabric-gw` (VNet data gateway).
  - **App Gateway WAF_v2** (OWASP DRS 2.1, Prevention mode, HTTPS with a certificate from Key Vault) as the only public endpoint.
  - Container Apps environment as *internal*.
  - Private endpoints for Azure SQL, Key Vault and Blob Storage. **No** firewall and no VPN; private endpoints for AI Services, Search and ACR follow in Phase 2.
- **Identity:**
  - Entra ID: app registration, app roles, Easy Auth or MSAL in the frontend.
  - Managed identities for SQL (Entra-only auth), Foundry, AI Search, Storage, Content Understanding and Key Vault. No secrets in the code.
- **IaC:** Bicep plus `azure.yaml` (azd). A single `azd up` creates the complete environment. The Fabric capacity (F2; as a cost measure of the pilot, paused at weekends by default via Logic Apps) is optional in Bicep (`enableFabricCapacity`, schedule `enableFabricSchedule`). A script sets up the workspace and the Fabric artefacts via the Fabric REST API; the artefacts come from `fabric/`.
- **Region:** Sweden Central or West Europe (EU data residency). The availability of Foundry and Content Understanding is being checked.

---

## 11. Repository structure & responsibilities

```
/docs            concept, ADRs, demo script                (Session A)
/backend         FastAPI (Python 3.12): API, domain/canonical model, workflow,
                 agents (mock+foundry), statistics, rule packs, ledger, reporting,
                 deadline job, db/ (SQL schema incl. ledger), tests/   (Session A)
/samples         sample input signals + seed data + inject script      (Session A)
/foundry         agent definitions, prompts, eval datasets    (Session A)
docker-compose.yml  local full stack                           (Session A)
/eudamed-gateway FastAPI: mapping, AS4 client, simulator, admin API, tests/ (Session B)
/frontend        React + TypeScript + Vite + Fluent UI v9      (Session C)
/infra, azure.yaml  Bicep/azd, App GW WAF, ACA, SQL, Foundry, Search, CU, KV, Monitor (Session D)
/fabric          mirroring, SQL views, Ontology, Semantic Model (TMDL), Data Agent config (Session D)
```

Local ports: backend `8000`, gateway/simulator `8100`, frontend `5173`. Each service has its own `Dockerfile` in its folder.

### 11.1 API contract backend (`/api`)

| Method | Path | Purpose |
|---|---|---|
| POST | `/signals` · `/signals/upload` (multipart) | Inject signal (JSON or file with metadata). Starts the workflow. |
| GET | `/signals` · `/signals/{id}` | List and detail |
| GET | `/cases?status=&jurisdiction=` · `/cases/{id}` | Cases incl. assessments, evidence, correlations, risk, deadlines and timeline |
| POST | `/cases/{id}/medical-review` | `{action: ACCEPT \| ACCEPT_WITH_CHANGES \| DEFER \| REQUEST_INFO, changes?, justification}` |
| POST | `/cases/{id}/ra-review` | `{decision: REPORTABLE \| NOT_REPORTABLE, reportType, jurisdictions[], channels[], justification}` |
| GET / PUT | `/cases/{id}/reports/{reportId}` | View and edit the draft |
| POST | `/cases/{id}/reports/{reportId}/approve` | Four-eyes approval (approver ≠ author) |
| POST | `/cases/{id}/reports/{reportId}/submit` | Submission via the gateway |
| GET | `/cases/{id}/audit` · `/audit/verify` | Audit timeline and ledger verification |
| GET | `/deadlines` · `/alerts` | Deadlines and escalations |
| GET / POST | `/reports/trend` · `/reports/psr` · `/reports/psur` | Generate and retrieve periodic reports |
| GET / POST | `/master/actors` · `/master/devices` · `/master/certificates` · `/master/sync` | Display master data and pull it from EUDAMED |
| GET | `/dashboard/kpis` · `/me` | KPIs and current user with roles |
| POST | `/integration/eudamed/ack` | Callback of the gateway (alternatively polling) |

### 11.2 API contract gateway (`/gateway`, port 8100)

| Method | Path | Purpose |
|---|---|---|
| POST | `/gateway/submissions` | `{reportType, jurisdiction, channel: EUDAMED \| HPRA \| MHRA_MORE, payload (canonical JSON), correlationId}` → `{submissionId, messageId, status: QUEUED}` |
| GET | `/gateway/submissions/{id}` | Status, ackCode, processing report, EUDAMED reference, XML evidence |
| POST | `/gateway/masterdata/pull` | `{entity: ACTOR \| DEVICE \| CERTIFICATE, criteria}` → list (via AS4 PullRequest/PullResponse) |
| POST | `/sim/as4/msh` | Simulated EUDAMED access point (SOAP) |
| GET / POST | `/sim/admin/*` | Fault injection, mailbox and message history |

---

## 12. Sample input signals (demo set)

At least 15 signals, fictional and without real personal data, matched to the fictional devices (e.g. *AortaValve TX* heart valve, *Jelmoran DES* stent, *Gelvaro Pro*, *Lorvinta*, *SpinaDisc C*, *Dunvoral ICD*):

1. **Physician's letter (PDF):** valve thrombosis six months after TAVI, re-operation. Result: serious, 15 days.
2. **Hospital report (JSON/email):** death after stent thrombosis. Result: 10 days.
3. **Cluster** of three reports of premature ICD battery depletion, same lot. Result: possible SPHT, 2 days, FSCA.
4. **Internal QA test:** fatigue fracture of a hip stem in a laboratory test, lot X. Result: correlation with a field report.
5. **Literature abstract:** increased revision rate for knee implants of one design.
6. **Authority notice / FSN** of a competitor on a similar material (BfArM, MHRA).
7. **Patient report:** pain, non-specific. Result: not serious, trend input.
8. **Social media post:** rumour without usable device data. Result: defer.
9. **Series of non-serious hip loosenings** in the quarter. Result: triggering of the trend report (MTR).
10. **GB case** (MHRA MORE) and **NI case** (EU form via MORE).
11. Duplicate of signal 2 from another source. Result: dedup.

In addition, seed data:

- Historical signals of the last eight quarters for the baseline.
- Exposure (sales figures per market and quarter).
- Actor (manufacturer SRN `IE-MF-000012345`), devices, NB certificates.
- PMS plan indicators.
- IMDRF code extract.

An inject script (`samples/inject.py`) injects the data individually or as a scenario. A demo script is located under `docs/pilot/demo-script.md`.

---

## 13. Implementation plan pilot

| Workstream | Content | Session |
|---|---|---|
| A – Core & Agents | Canonical model, SQL Ledger, workflow, six agents (mock + Foundry), statistics, rule packs EU/IE/GB/NI, reporting (MIR, MTR, PSR, PSUR), deadline job, samples, docker-compose, tests | A |
| B – EUDAMED | Gateway, AS4 client, mapping, simulator incl. fault injection, master data pull, tests | B |
| C – Web app | Case list, case detail (AI result, evidence, correlations, risk, deadline countdown), medical review form, RA review, report editor, approval and submission, audit timeline incl. ledger verification, deadlines/alerts, reports (Trend/PSR/PSUR), master data, EUDAMED mailbox, signal upload, KPI dashboard | C |
| D – Azure & Fabric | Bicep/azd (VNet, App GW WAF, ACA and job, Azure SQL Ledger, Storage WORM, Foundry Hub/Project, AI Search, Content Understanding, Key Vault, App Insights, Workbook), Fabric artefacts (mirroring, SQL views, ontology, semantic model, data agent), Foundry IQ index setup, deploy docs | D |

Completion: integration test of the full stack locally (`docker compose up`) with all scenarios. Then `azd up` into the target subscription.

---

## 14. Phase 2 (after the pilot)

- **Real EUDAMED connection:** own AS4 access point (Domibus), Playground onboarding, official XSDs for VGL and PSUR, production approval.
- **Real MHRA MORE and HPRA connection.** Electronic signature of the submissions.
- **Network:** complete network isolation (private endpoints, Azure Firewall, VPN/ExpressRoute) and Defender for Cloud.
- **Data protection:**
  - Pseudonymisation vault with a separate key domain (C-19).
  - DPIA, lawful basis register, retention and erasure engine.
  - Workflow for information requests to hospitals incl. legal basis check.
- **CAPA/FSCA workflow** complete (FSN draft, 48 h comment period, effectiveness check). PMCF module and SSCP update.
- **Further sources:** registries (NJR, EPRD), social media listening connector, literature feeds (PubMed, Embase), FSN feeds of the authorities.
- **Validation and compliance:** CSV/GAMP 5 validation (IQ/OQ/PQ), EU AI Act conformity documentation, model monitoring and drift.
- **Operations:** HA/DR, multi-region, backup strategy 15 years. Teams and email escalation, on-call planning.
- **Platform:** complete ontology incl. risk management file and CER linkage. Power BI apps for the management review.
