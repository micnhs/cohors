# System overview

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

## What this page answers

- Who and what Cohors works with, and which Azure components carry the PMS process.
- How a signal moves through them, what runs on a schedule and what happens when a part fails.
- Which design principles hold the architecture together, and which parts of them Cohors does not build.
- How to run and scale Cohors, and where each part lives in the repository.

Cohors carries the manufacturer's [post-market surveillance](../../case-study/README.md) (PMS) process from [signal](../../glossary.md#signal) collection (MDR Art. 83 and Annex III) through [vigilance](../../glossary.md#vigilance) reporting within the deadlines (Art. 87) to [trend reporting](../../glossary.md#trend-report) and follow-up (Art. 88 and 89). [Agents](../../glossary.md#agent) propose. The [deterministic core](../../glossary.md#deterministic-core) enforces states, deadlines and the [ledger](../../glossary.md#ledger). People decide, above all the medical reviewer, the regulatory affairs (RA) reviewer and the [PRRC](../../glossary.md#person-responsible-for-regulatory-compliance-prrc). Terms follow the [Glossary](../../glossary.md).

> [!IMPORTANT]
> Cohors is a prototype. It is not a medical device and has not been validated under ISO 13485 or IEC 62304. This page is not legal advice. Cases, people, clinics, the manufacturer and its products in the examples are fictional. IMDRF codes and terms, references to the MDR and MDCG guidance (paraphrased) and the MHRA and ANSM excerpts in the connector test fixtures are real public content; see [THIRD_PARTY_NOTICES.md](../../../THIRD_PARTY_NOTICES.md).

## Context

Six application [roles](../../glossary.md#roles-in-cohors) sign in with Microsoft Entra ID ([`entra-app-roles.json`](../../../infra/scripts/entra-app-roles.json)): the medical reviewer (causality, severity, outcome), the RA reviewer (reportability, report drafts), the PRRC (approval and submission), QA (precedents, [gold set](../../glossary.md#gold-set), change proposals), the auditor (reads cases, decisions and the ledger) and the admin (master data, simulator, configuration).

| Outside system | Relation to Cohors |
|---|---|
| Signal reporters | Hospitals, patients and others ([`schemas.py`](../../../backend/app/schemas.py) l. 58) send signals by API or upload (e-mail, PDF). |
| Literature sources | Searched by a connector, per-source cadence. |
| FSN publishers | Authorities publishing [field safety notices](../../glossary.md#field-safety-notice-fsn); fetched daily. |
| EUDAMED or a national authority | Receives reports through the [EUDAMED gateway](../../glossary.md#eudamed-gateway-and-simulator); in the pilot a simulator answers. |

## System diagram

Users and signal senders reach Cohors only through the Application Gateway. The application containers run in an internal Container Apps environment ([`aca-environment.bicep`](../../../infra/modules/aca-environment.bicep) l. 14).

```mermaid
flowchart TB
  USR{{"PMS team, six roles<br/>sign-in with Entra ID"}}
  SRC[/"Signal sources<br/>reporters, literature, FSN publishers"/]
  AGW["Application Gateway with WAF<br/>only public entry point"]

  subgraph ACA["Azure Container Apps environment, internal"]
    FE["Frontend<br/>React single-page app"]
    API["Backend API with deterministic core<br/>state machine, deadline clock,<br/>rule packs, ledger writer"]
    GW["EUDAMED gateway<br/>pre-check, XML, AS4, simulator"]
    JOB["Scheduled jobs<br/>deadline watch, connectors, SQL setup"]
  end

  AG(["Agents in Microsoft Foundry<br/>propose, JSON output"])

  subgraph DATA["Azure data and platform services"]
    SQL[("Azure SQL Database<br/>ledger tables, hash chain")]
    BLOB[("Blob Storage<br/>documents, ledger digests")]
    AIS[("AI Search<br/>knowledge bases, similar cases")]
    KV["Key Vault<br/>secrets, certificates"]
    MON["Azure Monitor<br/>traces, logs, alerts"]
  end

  AUTH[/"EUDAMED or national authority<br/>simulated in the pilot"/]

  subgraph OPT["Optional add-on, profile F"]
    FAB[("Microsoft Fabric<br/>mirror, semantic model, data agent")]
  end

  USR -- "HTTPS" --> AGW
  SRC -- "upload or API" --> AGW
  AGW -- "/" --> FE
  AGW -- "/api" --> API
  AGW -- "/gateway, /sim" --> GW
  SRC -. "FSN, literature, master data,<br/>pulled on a schedule" .-> JOB
  API -- "agent runs" --> AG
  API <-- "report out,<br/>acknowledgement back" --> GW
  GW -- "AS4 message" --> AUTH
  API --> SQL
  API --> BLOB
  API -- "retrieval" --> AIS
  API -. "secrets" .-> KV
  API -. "telemetry" .-> MON
  JOB -- "deadline checks" --> SQL
  SQL -. "mirroring, read-only" .-> FAB
  API -. "analytics,<br/>SQL fallback" .-> FAB

  classDef agent fill:#dbeafe,stroke:#1d4ed8,color:#0b1f4d
  classDef core fill:#e5e7eb,stroke:#374151,color:#111827
  classDef human fill:#fde68a,stroke:#b45309,color:#422006
  classDef ext fill:#ffffff,stroke:#6b7280,color:#111827,stroke-dasharray:4 3
  classDef ledger fill:#dcfce7,stroke:#15803d,color:#052e16
  class AG agent
  class AGW,FE,API,GW,JOB,AIS,KV,MON,FAB core
  class USR human
  class SRC,AUTH ext
  class SQL,BLOB ledger
```

Source: [`architecture-system-overview.mmd`](../../diagrams/architecture-system-overview.mmd)

| Shape | Meaning |
|---|---|
| Hexagon | People who decide |
| Parallelogram, dashed | Outside Cohors |
| Stadium | Agents (propose only) |
| Rectangle | Cohors component or Azure service |
| Cylinder | Data store; green for ledger data and documents |

## Design principles

Cohors follows the rule "agents propose, people decide", and five design principles hold its architecture together. The first table shows what Cohors implements of each principle, with evidence, and what the pilot does not build; the second lists further characteristics of Cohors. The production target is a separate concept that is not implemented: [Production architecture](../../production-architecture/README.md). *Mock-tested* marks mechanisms added after the backend of [evaluation round 2](../../evaluation/test-results.md#2-agent-quality-round-2-measured) (21 November 2026): implemented and covered by tests with mock agents (status 2026-11-23). *Mock-tested; observed in r10/r11* marks those of them that were observed with deployed models in the cleanroom follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before any human decision ([Test results §2.16](../../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11)); their individual effects are not isolated. The other mock-tested mechanisms and every human decision are not measured with deployed models.

| Principle | Implemented in Cohors | Evidence | Not built in the pilot |
|---|---|---|---|
| 1. One write path: only a single case API changes business state, and agents submit bounded drafts through it and nothing else | Only the backend changes case state. A state change checks its human gate, sets the new state and writes the ledger event in one database session. Agents may call only read-only functions from an allow-list, and the backend stores their output as a proposal. | [`workflow.py`](../../../backend/app/services/workflow.py) l. 82–100; [`function_schemas.py`](../../../backend/app/agents/function_schemas.py) l. 160–177 | A case API as the only way into this write path: the agent pipeline runs as background processing in the backend process, and so does the stale recovery, which marks stuck cases `AI_FAILED` ([`api.py`](../../../backend/app/api.py) l. 191–199, 213–227). The [scheduled jobs](#scheduled-jobs) import field safety notices and literature case reports about the manufacturer's own devices as signals ([`fsn_service.py`](../../../backend/app/connectors/fsn_service.py) l. 166–167; [`literature_service.py`](../../../backend/app/connectors/literature_service.py) l. 372–373), record master data changes for a person to accept ([`eudamed.py`](../../../backend/app/connectors/eudamed.py) l. 212–259) and write deadline alerts ([`deadline_watch.py`](../../../backend/app/jobs/deadline_watch.py) l. 56–63). All of them write through the backend's service code, not through the case API. A separate read gateway for the agents; an outbox through which only verified dispatch leaves. |
| 2. Proof by default: ledger tables in the system of record (SoR) record every change, and their digests go to immutable storage; originals, context snapshots and approved packages are hashed into a signed chain in write once, read many (WORM) storage | Azure SQL is the system of record. Every state change and decision is chained with SHA-256 and can be verified at any time, backed by SQL ledger tables whose digests go to write-once storage. The chain also records the SHA-256 hash of each original on arrival and of each report payload when it is drafted and when it is submitted. The gateway stores its submission evidence with a SHA-256 hash in write-once storage. | [Ledger](data-architecture.md#ledger); [`audit.py`](../../../backend/app/audit.py) l. 76–123, 129–156; [`sql-ledger-digest.bicep`](../../../infra/modules/sql-ledger-digest.bicep) l. 16–22; [`pipeline.py`](../../../backend/app/services/pipeline.py) l. 239–253; [`submissions.py`](../../../backend/app/services/submissions.py) l. 133–136, 509–517; [`service.py`](../../../eudamed-gateway/app/service.py) l. 60–66; [`storage.bicep`](../../../infra/modules/storage.bicep) l. 11–18, 30, 75–95 | A signed chain: the chain is hashed, not signed, and the [blinded verifier](../../glossary.md#blinded-verifier) is a second medical assessment, not a signature. A hash of the context given to an agent: an agent run records the hash of its prompt and of its output and its knowledge-base queries with their hits, but not its complete input ([`pipeline.py`](../../../backend/app/services/pipeline.py) l. 155–176). Write-once storage for originals and approved packages: Cohors keeps its documents in one zone-redundant storage account, and only ledger digests and gateway evidence are write-once, under a 365-day policy that is not locked. Ledger protection for four working tables: agent assessments, trend signals, the IMDRF codes of a case and the links between cases and signals are ordinary tables, protected only indirectly through audit events, so a direct change to them in the database goes unnoticed ([Limits](data-architecture.md#limits)). See [Hardening before production](../../production-architecture/open-points.md#1013-hardening-before-production). |
| 3. Rules before models: versioned rule packs set a floor for reportability, report category and deadlines; an agent can only make that result stricter, and people make the final call | The versioned rule pack of the jurisdiction sets reportability, report category and reporting deadline. The medical agent, the risk agent and released learned rules only add candidates; the conservative resolution keeps the strictest category, can only add reportability and accepts only a shorter deadline. The awareness date is fixed at intake and recorded in the ledger, and deadlines count in calendar days from it. They do not wait for complete information (Art. 87(6), (7)): requests for information run in parallel. The automatic path never relaxes or cancels an open reporting deadline, and a [protective deadline](../../glossary.md#protective-deadline) holds until a person decides (both mock-tested; the protective deadline observed in r10/r11). If a core agent fails, the fail-safe keeps a provisional deadline of 10 days or a stricter one. Deadline Watch is a scheduled job without a model. RA decides on reportability with a justification, and a person resolves any dissent of the blinded verifier on reportability, category or deadline. | [`consensus.py`](../../../backend/app/agents/consensus.py) l. 35–36, 234–289; [`overlay.py`](../../../backend/app/learning/overlay.py) l. 3–5; [`pipeline.py`](../../../backend/app/services/pipeline.py) l. 218–222, 245–253, 675–686, 714–738; [`deadlines.py`](../../../backend/app/services/deadlines.py) l. 1, 118–130; [`deadline_watch.py`](../../../backend/app/jobs/deadline_watch.py) l. 23–33; [`reviews.py`](../../../backend/app/services/reviews.py) l. 341–342; [Deadline clock](agent-orchestration.md#deadline-clock) | A floor independent of the agents: the rule pack classifies the facts that the medical agent extracts, so its floor is only as sound as that extraction, which the medical reviewer checks ([`mock.py`](../../../backend/app/agents/mock.py) l. 550–565; with deployed models [`foundry.py`](../../../backend/app/agents/foundry.py) l. 416–428). An agent alone setting the category [SPHT](../../glossary.md#serious-public-health-threat-spht): an SPHT that only an agent proposes does not set the category; a 2-day protective deadline holds until the medical review decides ([`consensus.py`](../../../backend/app/agents/consensus.py) l. 236–239, 262–271). A clock that starts at intake: Cohors sets the first reporting deadline at the first assessment or by the fail-safe, counted from awareness. |
| 4. Statistics are not left to a language model: versioned queries compute PSUR figures and trends with the method from the PMS plan, and a language model only drafts text from approved numbers | A trend test takes its method, threshold, significance level and baseline from the indicator in the PMS plan and runs in deterministic code that records its statistics version. A breach opens a trend case without a model. PSUR figures come from code; the agent drafts only the benefit-risk conclusion. With the [Fabric add-on](../../glossary.md#fabric-add-on), figures can come from OneLake, and [`calc_source`](../../glossary.md#calc_source) records where each was computed (mock-tested). | [`trend.py`](../../../backend/app/services/trend.py) l. 18–23; [`stats.py`](../../../backend/app/stats.py) l. 1–13; [`pipeline.py`](../../../backend/app/services/pipeline.py) l. 1044–1077; [`periodic.py`](../../../backend/app/services/periodic.py) l. 97–120; [Failure domains](#failure-domains) | A frozen data snapshot for the PSUR. Figures approved before the agent drafts from them: code computes them when the report is generated, and the PRRC approves figures and text together, once, never as author or last editor ([`submissions.py`](../../../backend/app/services/submissions.py) l. 197–208). |
| 5. Approval isn't a chat prompt: approval is a separate, authenticated command in the case API, given by named medical and RA reviewers on separate accounts under PRRC oversight | Every state change that needs a person is a human gate open only to named roles, checked in the backend against the roles of the signed-in user. Only the PRRC approves a report, never as its author or last editor, and receives every deadline escalation from 75 %. A blinded verifier assesses each case without seeing the first assessment; it was part of the measured backend, while its isolation and the resolution of dissent by the medical reviewer are mock-tested. QA approves precedents with four eyes, learned rules may only tighten, and a change goes live only after a passed eval gate. | [`workflow.py`](../../../backend/app/services/workflow.py) l. 57–72, 88–92; [`auth.py`](../../../backend/app/auth.py) l. 74–109; [`submissions.py`](../../../backend/app/services/submissions.py) l. 197–208; [`deadline_watch.py`](../../../backend/app/jobs/deadline_watch.py) l. 24–33; [Isolation and the blinded verifier](agent-orchestration.md#isolation-and-the-blinded-verifier); [Learning loop](data-architecture.md#learning-loop) | Separate accounts for the medical and the RA decision in every case. Cohors requires them only when the RA decision is "not reportable" or relaxes a deadline (mock-tested; [`reviews.py`](../../../backend/app/services/reviews.py) l. 374–375, 396–398). |

**Further characteristics of Cohors**

| Topic | Cohors |
|---|---|
| Agents | Prompt agents in Foundry Agent Service, defined in ten YAML files in [`foundry/agents`](../../../foundry/agents/); the backend runs them in a fixed [pipeline](agent-orchestration.md#pipeline) |
| Case state | Case state and ledger share one Azure SQL database; Fabric mirrors it read-only and is optional (profile F) |
| Intake | Code records the signal and its awareness date; the signal intake agent proposes the extracted fields, which reviewers can correct ([What is an agent and what is not](agent-orchestration.md#what-is-an-agent-and-what-is-not)) |
| Geo-replication | No geo-replica of the database ([`sql.bicep`](../../../infra/modules/sql.bicep)) |
| Dispatch | The gateway maps the report to XML and sends it with its own AS4 client ([`client.py`](../../../eudamed-gateway/app/as4/client.py) l. 1); no access point is deployed, and every channel ends in the simulator |
| Fallback | If agents fail, the [fail-safe](../../glossary.md#fail-safe) hands the case to manual assessment. There is no route for filing outside Cohors: if the gateway fails, the report returns to draft and the deadline keeps running (see [Failure domains](#failure-domains)). |
| Due dates | Calendar days only, without a shift for weekends or public holidays ([How Cohors counts deadlines](../compliance-traceability.md#how-cohors-counts-deadlines)) |

## Components

| Component | Responsibility in PMS | Technology | Code | Scales how |
|---|---|---|---|---|
| Frontend | Case work and decisions for the six roles | React 18, TypeScript, Vite; nginx container | [`frontend/`](../../../frontend/) | Stateless replicas |
| Backend API with deterministic core | Takes in signals; runs the case state machine, the [deadline clock](../../glossary.md#deadline-clock) and the [rule packs](../../glossary.md#rule-pack); writes the ledger | Python 3.12, FastAPI, SQLAlchemy | [`backend/app/`](../../../backend/app/) | Replicas; one queue per replica |
| Agents | Propose extraction, coding and assessments as JSON; never decide | Microsoft Foundry Agent Service; mock provider locally | [`foundry/`](../../../foundry/), [`backend/app/agents/`](../../../backend/app/agents/) | Model quota; see [Agent orchestration](agent-orchestration.md) |
| EUDAMED gateway and simulator | Pre-check, XML, AS4 sending, acknowledgements | Python 3.12, FastAPI | [`eudamed-gateway/`](../../../eudamed-gateway/) | Replicas |
| Scheduled jobs | Deadline watch, connectors, SQL setup | Container Apps jobs | [`backend/app/jobs/`](../../../backend/app/jobs/) | One run per trigger |
| SQL database | Cases, decisions, deadlines; ledger tables; append-only audit trail with SHA-256 [hash chain](../../glossary.md#hash-chain) ([`audit.py`](../../../backend/app/audit.py)) | Azure SQL Database, serverless | [`sql.bicep`](../../../infra/modules/sql.bicep) | More vCores |
| Blob Storage | Original documents; SQL ledger digests | Azure Storage, private endpoint | [`sql-ledger-digest.bicep`](../../../infra/modules/sql-ledger-digest.bicep) | Platform-managed |
| AI Search | Knowledge bases; similar-case candidates | Azure AI Search | [`services/knowledge.py`](../../../backend/app/services/knowledge.py) | Replicas and partitions |
| Key Vault | Secrets and certificates | Azure Key Vault, private endpoint | [`keyvault.bicep`](../../../infra/modules/keyvault.bicep) | Platform-managed |
| Monitoring | Traces, logs, alerts such as a deadline 90 % consumed | Application Insights, Log Analytics, OpenTelemetry | [`monitoring.bicep`](../../../infra/modules/monitoring.bicep), [`alerts.bicep`](../../../infra/modules/alerts.bicep) | Platform-managed |
| Application Gateway with WAF | Only public entry; routes `/`, `/api`, `/gateway` and `/sim` | WAF_v2; DRS 2.1 and Bot Manager 1.1 rules | [`appgw.bicep`](../../../infra/modules/appgw.bicep) | Autoscale |
| Fabric add-on (optional) | Trend figures from a read-only mirror; SQL stays the record | Microsoft Fabric: mirroring, SQL views, Direct Lake, data agent | [`fabric/`](../../../fabric/) | Capacity size |

The Foundry IQ knowledge-base tool and the live historical index are implemented and covered by tests with mock agents (status 2026-11-23); not yet measured with deployed models. For the [Fabric add-on](../../glossary.md#fabric-add-on), the capacity utilisation has been measured (see [Scaling path](#scaling-path)). On a pilot deployment, the dashboard figures came from SQL, labelled [`calc_source`](../../glossary.md#calc_source) `sql_fallback`, while the capacity was paused, and from Fabric after it resumed (measured · source: [Test results §5.2](../../evaluation/test-results.md#52-analytics-path-on-the-deployed-pilot) · status 2026-11-24). The deploy of this release and the proof of the data agent are PENDING.

## How a signal moves through the system

`SIGNAL_PROCESSING` defaults to `async` with Foundry agents and to `sync` with mock agents ([`config.py`](../../../backend/app/config.py) l. 34–35). In async mode the API answers at once and a background thread runs the agents, because an agent run can outlast the Application Gateway's 180-second backend timeout ([`appgw.bicep`](../../../infra/modules/appgw.bicep), `timeout: 180` in the `backend` entry of `backends`).

1. **Application Gateway to backend API.** A signal arrives through `POST /api/signals` or as an upload of up to 20 MB ([`api.py`](../../../backend/app/api.py) l. 281–282). The original goes to Blob Storage.
2. **Backend API.** `ingest_signal` stores the signal as `RECEIVED` and writes `SIGNAL_RECEIVED` to the ledger. In async mode it queues the signal and the API returns 201 ([`services/pipeline.py`](../../../backend/app/services/pipeline.py) l. 211–252).
3. **Background thread.** Queued signals wait in an in-memory set of the backend replica; a process lock allows one run at a time per replica (`_PROCESS_LOCK`, `api.py` l. 167).
4. **Intake agent.** It extracts the fields; the core creates the [case](../../glossary.md#case) and sets it to `TRIAGED` (`_process_signal`, `pipeline.py` l. 300–352).
5. **Assessment agents.** The medical, correlation and risk agents propose an assessment; the [blinded verifier](../../glossary.md#blinded-verifier) assesses independently (`_run_verifier`, l. 493). The case moves through `AI_ASSESSED` to `MEDICAL_REVIEW` (l. 3, 665). Details: [Agent orchestration](agent-orchestration.md#case-state-machine).
6. **Deterministic core.** The deadline clock sets the reporting deadline from the rule pack: 2, 10 or 15 days in the EU (Art. 87(3)–(5); [`EU.yaml`](../../../backend/app/rules/packs/EU.yaml) l. 17–22). Every status change passes `transition` and is written to the ledger ([`services/workflow.py`](../../../backend/app/services/workflow.py) l. 82–97).
7. **People in the frontend.** Medical reviewer, RA reviewer and PRRC confirm, correct or reject the proposals. The approving PRRC must not be the report's author or last editor ([`services/submissions.py`](../../../backend/app/services/submissions.py) l. 197–208).
8. **EUDAMED gateway.** It pre-checks the approved report, sends it to the simulator and calls back with the HMAC-signed acknowledgement at `/api/integration/eudamed/ack` ([`callback.py`](../../../eudamed-gateway/app/callback.py) l. 1–4, l. 19).
9. **Scheduled jobs.** The deadline watch escalates open deadlines; see [Scheduled jobs](#scheduled-jobs).
10. **Backend API, recovery.** A restart empties the in-memory set. Stale recovery (after 60 s, then every 300 s; [`main.py`](../../../backend/app/main.py) l. 109) re-queues signals without a case still `RECEIVED` or `PROCESSING` after 15 minutes and marks cases stuck in the AI phase for 30 minutes `AI_FAILED` (`stale_work`, `pipeline.py` l. 283; `recover_stale_work`, `api.py` l. 213–227). It skips a round while the lock is held.

## Scheduled jobs

On Azure, Container Apps jobs on the backend image do the scheduled work (crons in UTC, [`main.bicep`](../../../infra/main.bicep)); locally, backend threads do it. Stale recovery and learning jobs are threads everywhere except in tests (`main.py` l. 95–118).

| Job | Purpose in PMS | Local (profile L) | Azure | Code |
|---|---|---|---|---|
| Deadline watch | Escalates at 50, 75, 90 and 100 % of a deadline, to the PRRC from 75 % | Every 60 s, together with polling for EUDAMED acknowledgements ([`config.py`](../../../backend/app/config.py) l. 120–121) | `*/15 * * * *` ([`container-job.bicep`](../../../infra/modules/container-job.bicep) l. 10); acknowledgements arrive by gateway callback | [`deadline_watch.py`](../../../backend/app/jobs/deadline_watch.py) l. 24–33; `main.py` l. 19–30 |
| FSN fetch | Collects field safety notices | Every 24 h, only with `CONNECTOR_SCHEDULER_ENABLED=true` | Daily, `30 5 * * *` (`main.bicep` l. 163–164) | [`connector_fetch.py`](../../../backend/app/jobs/connector_fetch.py) |
| Master data sync | Syncs EUDAMED device master data | Every 168 h, same switch | Weekly, `0 4 * * 1` (`main.bicep` l. 165–166) | Same |
| Literature watch | Searches literature sources, each at its own cadence (`LITERATURE_CADENCE_<SOURCE>`) | Every 300 s, same switch ([`connectors/router.py`](../../../backend/app/connectors/router.py) l. 411–450) | Hourly, `7 * * * *` (`main.bicep` l. 167–168) | Same |
| Historical index reconcile | Repairs drift in the AI Search index of past signals | Not scheduled | `*/15 * * * *`, only if `historicalIndexLiveEnabled` (default off; `main.bicep` l. 193–195, module `historicalIndexSyncJob`) | [`historical_index_sync.py`](../../../backend/app/jobs/historical_index_sync.py) |
| SQL setup | Grants the managed identities database access | Not needed | Manual; started after each deploy by [`update-job-image.ps1`](../../../infra/scripts/update-job-image.ps1) l. 19–25 | [`sql_setup.py`](../../../backend/app/jobs/sql_setup.py) |
| Stale recovery | Re-queues lost work; marks stuck cases `AI_FAILED` | After 60 s, then every 300 s | Same, in each backend replica | `main.py` l. 33, 109 |
| Learning jobs | Change proposals from correction patterns; shadow runs. Nothing goes live without four-eyes approval and a passed [eval gate](../../glossary.md#eval-gate) | Every 6 h | Same | `main.py` l. 47–60, 110 |

## Deployment profiles

The [profiles](../../glossary.md#profiles-l-c-f-h) differ in where components run. For the steps see the [Deployment guide](../installation/README.md).

| Profile | What runs | Prerequisites | Status |
|---|---|---|---|
| L, local | Docker Compose with SQL Server 2022, backend, gateway with simulator and frontend; mock agents and demo sign-in. Create `.env` with three secrets ([Quickstart](../installation/README.md#quickstart)), start with `docker compose up --build --detach --wait`, load samples with `python samples/inject.py --scenario all` (`python3` on macOS/Linux). UI on port 5173, API docs on port 8000 at `/api/docs`, simulator on port 8100. Remove with `docker compose down -v`. | x86-64 machine with Docker, Git and Python 3.10 or later | Runs today; the time from a clean clone to the first case was measured once, under the conditions in [Test results §5.3](../../evaluation/test-results.md#53-setup-time-from-a-clean-clone). |
| C, Azure core | All components except Fabric, with Foundry agents. Run [`scripts/preflight.py`](../../../scripts/preflight.py), then `azd up`; remove with `azd down --purge`. | Owner, or Contributor plus User Access Administrator; model quota in the chosen region; an Entra app registration or `ENTRA_SKIP`; azd ≥ 1.10, az ≥ 2.60, PowerShell 7 or bash, Python ≥ 3.10, go-sqlcmd | Pilot smoke test on 20 Nov 2026 with 11 connector endpoints (measured · source: [Test results](../../evaluation/test-results.md) · status 2026-11-23). Deployment into another tenant: open ([Test results](../../evaluation/test-results.md#7-pending-and-open)). |
| F, Fabric add-on | Profile C plus capacity, mirroring, SQL views, semantic model, ontology and data agent. Copy `fabric/config.sample.json` to `fabric/config.json`, run `python fabric/scripts/setup_fabric.py --config fabric/config.json`. Exit code 3 names a manual portal step; do it and rerun until exit code 0. Then set `FABRIC_ANALYTICS_ENABLED`. As a cost measure of the pilot, two Logic Apps pause the capacity by default from Friday evening to Monday morning; `FABRIC_PAUSE_MODE=nightly` also pauses it on weekday nights ([`fabric-schedule.bicep`](../../../infra/modules/fabric-schedule.bicep)). | Profile C; Fabric capacity; workspace Admin role | Preview. On a pilot deployment, the dashboard figures switched between Fabric and the SQL fallback with the capacity (measured · source: [Test results §5.2](../../evaluation/test-results.md#52-analytics-path-on-the-deployed-pilot) · status 2026-11-24). Deploy of this release and data agent proof: PENDING. |
| H, hybrid | Some components local, others on Azure | Not specified | Experimental. |

## Failure domains

Items marked † were added after the measured evaluation backend: implemented and covered by tests with mock agents (status 2026-11-23); not yet measured with deployed models.

| Failure | Effect on PMS | Safeguard | Evidence |
|---|---|---|---|
| An agent fails or returns invalid JSON | No AI proposal for the case | [Fail-safe](../../glossary.md#fail-safe): case to `AI_FAILED` with a provisional 10-day deadline (Art. 87(5)) and `FAILSAFE_ACTIVATED` in the ledger; a person reruns or assesses manually. † It never replaces a stricter deadline. | `activate_failsafe`, `pipeline.py` l. 53, 714–747; `test_review_features.py::test_failsafe_ai_failed_then_rerun_and_manual_assessment`; † `test_deadline_guard.py::test_failsafe_never_relaxes_but_still_tightens` |
| Foundry unavailable | Every agent call fails | Fail-safe per case; if the whole run fails, signal `FAILED` and case `AI_FAILED`, both in the ledger | `_fail_linked_case`, `api.py` l. 170–199 |
| Backend restarts during a background run | The in-memory queue is lost | Stale recovery re-queues signals and marks stuck cases `AI_FAILED` | `api.py` l. 213–227; `pipeline.py` l. 283; no dedicated test |
| SQL database paused or unreachable | No reads or writes until it is back | Auto-pause (60 idle minutes) is a cost setting; `-1` turns it off. It does not take effect while the deadline watch queries the database every 15 minutes ([cost model](../installation/cost-model.md#22-assumptions), assumption P-A9). On Azure the backend keeps serving `/api/health` and retries start-up every 30 s | `sql.bicep` l. 22, 139; `main.py` l. 84–105 |
| EUDAMED gateway unavailable or negative acknowledgement | Report not delivered | Submission marked failed, report back to draft; the deadline keeps running and the deadline watch escalates | `test_e2e.py::test_failed_submission_back_to_draft` |
| Fabric unavailable or mirror behind | Figures cannot come from Fabric | † Computed on SQL and labelled [`calc_source`](../../glossary.md#calc_source) `sql_fallback` | [`fabric_analytics.py`](../../../backend/app/fabric_analytics.py) l. 5, 38; `test_fabric_consistency.py::test_fallback_to_sql_when_fabric_down`; `test_fabric_consistency.py::test_stale_mirror_served_from_sql_until_caught_up` |
| Application Gateway stopped | No access for users or signal senders | Jobs keep running; the 90 % deadline alert e-mails only if an address is set | `alerts.bicep` l. 7, 16, 30–31 |
| AI Search unavailable | No semantic retrieval | Knowledge search falls back to the local corpus; † similar-case search falls back to SQL | `knowledge.py` l. 224–238; [`agents/tools.py`](../../../backend/app/agents/tools.py) l. 171–195 |
| Blob Storage unavailable | Original document at risk | Falls back to the container's local disk, which a restart loses | `_store_raw`, `api.py` l. 256–268 |

## Scaling path

Today:

- Background work uses an in-memory queue and one process lock per backend replica (`api.py` l. 167).
- Container apps: 1–3 replicas ([`container-app.bicep`](../../../infra/modules/container-app.bicep) l. 24–25); Application Gateway: 1–2 instances (`appgw.bicep`, parameters `minCapacity` and `maxCapacity`).
- The Container Apps environment and the SQL database are not zone-redundant ([`aca-environment.bicep`](../../../infra/modules/aca-environment.bicep) l. 27; `sql.bicep` l. 134). The SQL database is serverless (`GP_S_Gen5_2`, at least 0.5 vCores; `sql.bicep` l. 21, 133). AI Search: one replica, one partition ([`search.bicep`](../../../infra/modules/search.bicep) l. 25–26).
- SQL, Key Vault and Blob Storage sit behind private endpoints. AI Search, Foundry, the container registry and monitoring still accept public network access (`search.bicep` l. 29; [`ai-foundry.bicep`](../../../infra/modules/ai-foundry.bicep) l. 65; [`acr.bicep`](../../../infra/modules/acr.bicep) l. 15; `monitoring.bicep` l. 32–33).

Options for adopters at higher volume (not implemented):

1. Move the queue to a durable broker such as Azure Service Bus, with a separate worker.
2. Make processing idempotent: another replica's recovery can re-queue a signal queued for over 15 minutes, and `process_queued_signal` does not check the status ([`pipeline.py`](../../../backend/app/services/pipeline.py) l. 261–270).
3. Enable zone redundancy for the Container Apps environment, the SQL database and AI Search.
4. Add private endpoints for the remaining public services; see [Hardening before production](../../production-architecture/open-points.md#1013-hardening-before-production).
5. Use the Fabric add-on for analytics at volume, sparing the transactional database.

Cost (estimated · source: [Cost model](../installation/cost-model.md) · status 2026-11-24): ≈ $0.43 in model cost per fully processed case, from the round-2 token profile at the Data Zone Standard list price of the deployed configuration ([§3](../installation/cost-model.md#3-model-cost-per-case)). The yearly model cost depends on the signal volume and on the share of signals that end at intake; the example scenario assumes 250,000 signals per year, an assumption of the scenario that is neither measured nor a market figure ([§5](../installation/cost-model.md#5-model-cost-per-year)). Levers, for which the cost model assumes no saving ([§6](../installation/cost-model.md#6-levers)): Global Standard instead of Data Zone Standard, at the price of processing in any Azure region; Flex processing and batch deployments, which suit delay-tolerant work, while the Art. 87 deadlines run from the day the manufacturer becomes aware; prompt caching; duplicate detection at intake, which is implemented; a cheaper model for the medical assessment, after a new evaluation; and a reservation or a nightly pause of the Fabric capacity. The Fabric capacity is costed in [§8](../installation/cost-model.md#8-fabric-f2-capacity), the pilot platform in [§9](../installation/cost-model.md#9-pilot-platform). The F2 utilisation was 3–12 % in the daytime window (measured · source: [Test results §5.1](../../evaluation/test-results.md#51-fabric-f2-load) · status 2026-11-23).

## Repository map

The code folders of the pilot; the documentation is ordered by phase in the [repository map](../../../README.md#repository-map):

| Part | Folder | Content |
|---|---|---|
| Source | [`backend/`](../../../backend/) | API, deterministic core, agent clients, connectors, jobs, learning loop, tests |
| Source | [`frontend/`](../../../frontend/) | React app for the six roles |
| Source | [`eudamed-gateway/`](../../../eudamed-gateway/) | Gateway and EUDAMED simulator |
| Source | [`foundry/`](../../../foundry/) | Agent definitions, prompts, evaluations, scripts |
| Deployment | [`infra/`](../../../infra/) | Bicep modules, app roles, deploy hooks |
| Deployment | [`fabric/`](../../../fabric/) | Fabric add-on (profile F): mirroring, SQL views, semantic model, ontology, data agent, setup script |
| Deployment | [`azure.yaml`](../../../azure.yaml), [`docker-compose.yml`](../../../docker-compose.yml) | azd project and hooks; profile L |
| Deployment | `scripts/` | Preflight check before a deployment ([`preflight.py`](../../../scripts/preflight.py)) |
| Examples | [`samples/`](../../../samples/) | Demo signals, documents and scenarios with fictional cases, seed and knowledge data, and the injector |
| Extensions | [`extensions/plm/`](../../../extensions/plm/) | PLM extension: test data, landing-zone upload, ontology; planned, not decided, not used by the pilot |
| Docs | [`docs/`](../../README.md) | The documentation, ordered by phase |

## Related

- [Agent orchestration](agent-orchestration.md): state machine and agent calls.
- [Data architecture](data-architecture.md): data model, ledger and learning loop.
- [Security and compliance](security-and-compliance.md): identities, network and threat model.
- [Post-market surveillance](../../case-study/README.md): the PMS process.
- [Adapting Cohors](../../adapting-cohors.md): rule packs, channels and production steps.
- [ADR-001: Multi-agent design](../../decisions/ADR-001-multi-agent-design.md): why several narrow agents.
- [ADR-002: Orchestration](../../decisions/ADR-002-orchestration.md): why the core orchestrates.
- [Deployment guide](../installation/README.md): steps per profile.
- [Operations](../installation/operations.md): monitoring, jobs and recovery.
- [Cost model](../installation/cost-model.md): cost estimates.
- [Test results](../../evaluation/test-results.md): measured values.
- [Architecture concept of the PMS pilot](../../history/architecture-concept-v0.9.md): the original design.
- [Fabric add-on README](../../../fabric/README.md): Fabric setup.
- [Glossary](../../glossary.md): terms.
