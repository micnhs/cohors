# Configuration reference

> **Phase:** Pilot installation (as built) · **Status:** Implemented · **As of:** 2026-11-28

**What this page answers**

- Which environment variables and deployment parameters does Cohors read, with which default, and where in the code?
- Which settings change how a signal becomes a case, a report or trend evidence, and therefore need a controlled change?
- How does a value reach a container in the local stack (Profile L) and in Azure (Profiles C and F)?
- How are Fabric capacity admins set (`AZURE_PRINCIPAL_TYPE`, `FABRIC_CAPACITY_ADMIN_UPNS`)?

**PMS relation.** *Process step:* all steps, from data gathering to reporting. Configuration decides which sources feed the post-market surveillance (PMS) system (MDR Art. 83(2)), how quickly a signal becomes an assessed case and, where required, an initial report to the authority (Art. 87), and which data the trend report uses (Art. 88). *Obligation:* the manufacturer shall "plan, establish, document, implement, maintain and update a post-market surveillance system", which is an "integral part of the manufacturer's quality management system" (Art. 83(1)). A documented configuration supports *document* and *maintain*. *Role:* the platform team owns the values. Settings marked ⚑ change PMS behaviour. Cohors treats a change to them as a controlled change: QA approves it and the person responsible for regulatory compliance (PRRC, Art. 15) is informed. Legal source: Regulation (EU) 2017/745, consolidated version of 10 January 2025, [EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110), accessed 2026-11-23.

> Cohors is a prototype, not a medical device. It is not validated under ISO 13485 or IEC 62304, it is not legal advice, and it ships with synthetic data only. The manufacturer in all samples, Example Cardio-Ortho Ltd (SRN `IE-MF-000012345`), is fictional.

## How to read this page

### Profiles

| Profile | What it is | Where you set values |
|---|---|---|
| L | Local stack: Docker Compose on one machine, rule-based mock agents, built-in EUDAMED simulator ([guide](README.md#profile-l-local-stack)) | Shell variables or a `.env` file next to `docker-compose.yml`; template: [`.env.example`](../../../.env.example) |
| C | Azure core: `azd up` into your own subscription ([guide](README.md#profile-c-azure-core)) | `azd env set NAME value`, then `azd provision` |
| F | Fabric add-on on top of C, preview ([guide](README.md#profile-f-fabric-add-on)) | Values printed by `fabric/scripts/setup_fabric.py`, copied into the azd environment block by block, each block only after its gate (a manual check that must pass first) |
| H | Hybrid: local backend with agents in Azure AI Foundry, experimental ([guide](README.md#profile-h-hybrid-experimental)) | Not covered on this page |

The column **Profile** in the tables below says where a variable takes effect. The column **Source** gives file and line in this repository, read on 2026-11-24. Each section names its main file. A bare `:34` means line 34 of the file named last before it in the same table cell, sentence or list item, otherwise of the section's main file. Defaults are values from the code, not measurements.

### Value rules

- **Empty means unset** in the backend: an empty value falls back to the default (`backend/app/config.py:9-11`).
- **Booleans**: `1`, `true`, `yes` and `on`, in any letter case, are true; every other value is false (`backend/app/config.py:14-18`, same rule in the gateway). Exceptions: `CONNECTOR_SCHEDULER_ENABLED` is only on with `true`, `CONNECTOR_RESPECT_ROBOTS` is only off with `false`, and the azd hook scripts compare against exactly `true` or `false`.
- **When values are read**: the backend reads its settings once per process (`get_settings()`, `backend/app/config.py:136-143`) and the gateway reads them at start (`eudamed-gateway/app/main.py:37`). After a change, restart the container (L) or run `azd provision`, which creates a new revision (C, F). Agent model and reasoning effort are read on every call (`backend/app/agents/profiles.py:1-5`). In Foundry mode the agent version also stores them, so re-run `foundry/scripts/create_or_update_agents.py` after a change. The web app writes `/config.js` from its container environment at every container start (`frontend/docker/40-pms-config.sh`).
- **Secrets**: `.env` is ignored by git (`.gitignore:18`). In Azure, secrets live in Key Vault or as Container App secrets, never in `main.parameters.json`.

### How a value reaches a container

```mermaid
flowchart LR
  subgraph L["Profile L: local stack"]
    envfile[".env file"] --> subst["Compose substitution"]
    shell["Shell variables"] --> subst
    subst --> compose["docker-compose.yml"]
    compose --> lenv["Container env"]
  end
  subgraph CF["Profiles C and F: Azure"]
    hooks["azd hooks"] --> azdenv["azd env"]
    fabric["setup_fabric.py output"] -. "manual, after gate" .-> azdenv
    azdenv --> params["main.parameters.json"]
    params --> bicep["main.bicep"]
    bicep --> aenv["Container App env"]
  end
  lenv --> code["Code default if unset"]
  aenv --> code
  lenv --> fe["Frontend config.js"]
  aenv --> fe
```

Diagram source: [`docs/diagrams/deployment-config-flow.mmd`](../../diagrams/deployment-config-flow.mmd).

### Precedence

- **Profile L**: shell variable, then `.env` file, then the default written in `docker-compose.yml`. `MSSQL_SA_PASSWORD`, `GATEWAY_API_KEY` and `GATEWAY_ACK_SECRET` have no default; Compose stops without them. Only the variables in [Local stack](#local-stack-profile-l) can be set this way. All other backend and gateway values are fixed in `docker-compose.yml` or fall back to the code default. To change one locally, set it under the service's `environment:` in a Compose override file kept outside the checkout, and name both files: `docker compose -f docker-compose.yml -f <override-file> up --build --detach --wait`. With `-f`, Compose reads only the files you name; without it, Compose also merges a `docker-compose.override.yml` next to `docker-compose.yml`, which `.gitignore` does not exclude. `environment` entries are merged by name, `ports` lists are concatenated ([Docker Docs](https://docs.docker.com/compose/how-tos/multiple-compose-files/merge/), accessed 2026-11-24); for other host ports see [Run on other ports](README.md#run-on-other-ports).
- **Profiles C and F**: azd environment value, then the default in `infra/main.parameters.json` (syntax `${NAME=default}`). Parameters without an entry there use their Bicep default ([Bicep-only parameters](#bicep-only-parameters)). Bicep writes the container environment (`infra/main.bicep:504-636`); a variable that Bicep does not set falls back to the code default. azd also stores every Bicep output in the azd environment ([Microsoft Learn](https://learn.microsoft.com/en-us/azure/developer/azure-developer-cli/environment-variables-faq), accessed 2026-11-24).

## Settings that change the PMS process ⚑

| Setting | PMS effect | Default L / C |
|---|---|---|
| `AGENT_PROVIDER` | `mock`: deterministic rules, no model calls. `foundry`: AI agents in Microsoft Foundry draft intake, medical, risk and reporting assessments. Human review stays mandatory in both modes. | `mock` / `foundry` |
| `AGENT_MODEL_<AGENT>`, `AGENT_REASONING_<AGENT>` | Model and reasoning effort per agent, for example for the medical assessment that proposes whether an incident is a serious incident. | [Agents and models](#agents-and-models) |
| `MEDICAL_VERIFIER_ENABLED` | Second, independent model check of the medical assessment. `false` removes a control. | `true` |
| `PRECEDENTS_ENABLED` | Reconciles the medical assessment with up to three precedent cases approved by QA. | `true` |
| `CORRELATION_SIMILARITY_THRESHOLD` | Similar-case links below the threshold are neither shown nor counted in the manufacturer incident report (MIR). | `0.80` |
| `SIGNAL_PROCESSING` | `sync`: the assessment runs inside the intake request. `async`: the signal is queued and processed in the background. Changes the time until a case exists. | `sync` / `async` (implicit) |
| `DEADLINE_SCHEDULER_*`, deadline job schedule | How often the reporting deadlines of Art. 87 (2, 10 or 15 days after the awareness date) are checked and escalated. | every 60 s / every 15 min |
| `EUDAMED_MODE` | Where reports go: built-in simulator, EUDAMED playground or production. Only the simulator is tested in this artifact. | `SIMULATOR` |
| `FSN_AUTHORITIES`, `LITERATURE_SOURCES`, `LITERATURE_CONFIDENCE_THRESHOLD`, connector schedules | Which external sources feed data gathering (Art. 83(2)): field safety notices (FSN) of authorities and scientific literature, and how a literature hit is routed after screening. | [Connectors](#connectors-external-pms-sources) |
| `FABRIC_ANALYTICS_ENABLED` | Where rates and the figures for the trend report (Art. 88) come from: the Fabric SQL analytics endpoint or Azure SQL. | `false` |
| `OWN_MANUFACTURER_SRN`, `EUDAMED_SRN` | Manufacturer identity (single registration number, SRN) in reports and EUDAMED messages. | `IE-MF-000012345` (fictional) |
| `PMS_PLAN_VERSION`, `KB_SNAPSHOT` | Version labels stored with reports and every agent run, so each output can be traced to the PMS plan (Art. 84) and the knowledge base it used. | `PMS-PLAN-2026.1`, `kb-2026-11-01` |
| `AUTH_MODE`, `ENTRA_*` | `demo`: users pick a demo identity. `entra`: sign-in with Microsoft Entra ID. Approvals and audit entries are attributable to real people only with `entra`. | `demo` / `entra` once an app registration exists |
| `SEED_ON_STARTUP` | Loads the synthetic sample data at start. Switch it off before any other data is used. | `true` (Azure too) |
| `AGENT_OUTPUT_LANGUAGE`, `REPORT_LANGUAGE` | Language of agent drafts and of report PDFs. | `en` |

## Local stack (Profile L)

Main file: [`docker-compose.yml`](../../../docker-compose.yml). These variables are substituted by Compose and can be set in the shell or in `.env`.

| Variable | Default | Effect | Profile | Source |
|---|---|---|---|---|
| `AGENT_PROVIDER` ⚑ | `mock` | Agent backend. `foundry` also needs the Azure variables from [Agents and models](#agents-and-models), which Compose does not pass; add them in an override file. | L | `:36` |
| `EXTRACTION_MODE` ⚑ | `auto` | Document reading; see [Document extraction](#document-extraction). | L | `:37` |
| `MSSQL_SA_PASSWORD` | none, required in `.env` | Password of the local SQL Server `sa` login, used by the server, its health check and the backend connection string. Without it Compose stops with "required variable MSSQL_SA_PASSWORD is missing a value". At least 8 characters from three of upper case, lower case, digits and symbols, and without `@ : / ? # % $`, because it is placed into a URL and Compose reads `$` as the start of a variable. The `sqldata` volume keeps the first password; after a change run `docker compose down -v`, which deletes local data. | L | `:8`, `:16`, `:20`, `:38` |
| `GATEWAY_API_KEY` | none, required in `.env` | Shared key of backend and EUDAMED gateway, sent as header `X-API-Key` on `/gateway/*` and `/sim/as4/msh`. Compose passes the same value to both services. Use at least 32 random characters. | L | `:41`, `:60` |
| `GATEWAY_ACK_SECRET` | none, required in `.env` | HMAC-SHA256 key with which the EUDAMED gateway signs its acknowledgement callbacks and the backend checks them. Use a value different from `GATEWAY_API_KEY`, at least 32 random characters. | L | `:42`, `:61` |
| `SIM_ADMIN_ENABLED` ⚑ | `false` | Simulator admin API for the web app's EUDAMED mailbox page. `true` switches it on for a demo; see [EUDAMED gateway and simulator](#eudamed-gateway-and-simulator). | L | `:5`, `:64` |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | empty | Sends backend telemetry to Application Insights; empty means off. | L | `:46` |
| `PIP_INDEX_URL` | `https://pypi.org/simple` | Build argument: Python package index for the backend and gateway images. Set a mirror behind a corporate proxy. | L | `:29`, `:53`; `backend/Dockerfile:15`; `eudamed-gateway/Dockerfile:10` |
| `NPM_CONFIG_REGISTRY` | `https://registry.npmjs.org/` | Build argument: npm registry for the frontend image. | L | `:71`; `frontend/Dockerfile:5` |
| `COMPOSE_PROJECT_NAME` | `pms-pilot` (from `name:`) | Docker Compose's own variable: prefix of containers, network and volumes. `docker compose -p <name>` overrides it. Use one name per checkout so that two stacks do not share volumes. | L | `:6` |

Values fixed in `docker-compose.yml` (change them with an override file, see [Precedence](#precedence)):

| Service | Fixed values | Source |
|---|---|---|
| `sqlserver` | `ACCEPT_EULA=Y`, `MSSQL_PID=Developer`; port 1433 on `127.0.0.1` only | `:14-17` |
| `backend` | `APP_ENV=local`, `OTEL_SERVICE_NAME=pms-backend`, `AUTH_MODE=demo`, `DATABASE_URL` pointing to the `sqlserver` container (ODBC Driver 18), `EUDAMED_GATEWAY_URL=http://eudamed-gateway:8100`, `PUBLIC_BASE_URL=http://localhost:8000`, `CORS_ORIGINS=http://localhost:5173`, `DEADLINE_SCHEDULER_INTERVAL=60`; port 8000 on `127.0.0.1` only | `:33-47` |
| `eudamed-gateway` | `APP_ENV=local`, `OTEL_SERVICE_NAME=pms-eudamed-gateway`, `EUDAMED_MODE=SIMULATOR`, `BACKEND_URL=http://backend:8000`, `PUBLIC_BASE_URL=http://localhost:8100`, `CORS_ORIGINS=http://localhost:5173`; port 8100 on `127.0.0.1` only | `:56-65` |
| `frontend` | `API_BASE_URL=http://localhost:8000/api`, `GATEWAY_BASE_URL=http://localhost:8100/gateway`, `VITE_SIM_BASE_URL=http://localhost:8100/sim`, `VITE_AUTH_MODE=demo`, `VITE_USE_MOCK=false`; port 5173 on `127.0.0.1` only, to container port 80 | `:73-80` |

Values set in the images (`ENV` in the Dockerfiles):

| Image | Values | Effect | Source |
|---|---|---|---|
| backend | `PYTHONDONTWRITEBYTECODE=1`, `PYTHONUNBUFFERED=1`, `ACCEPT_EULA=Y` | No `.pyc` files, unbuffered logs, licence acceptance for the Microsoft ODBC driver | `backend/Dockerfile:3` |
| eudamed-gateway | `PYTHONDONTWRITEBYTECODE=1`, `PYTHONUNBUFFERED=1`, `PIP_NO_CACHE_DIR=1`, `PORT=8100`, `DATA_DIR=/data` | Listening port and data folder of the gateway | `eudamed-gateway/Dockerfile:3-7` |
| frontend | `API_BASE_URL=/api`, `GATEWAY_BASE_URL=/gateway`, `VITE_SIM_BASE_URL=/sim`, `VITE_AUTH_MODE=demo`, `VITE_USE_MOCK=false` | Relative paths behind the Azure Application Gateway; Compose overrides them for L | `frontend/Dockerfile:20-24` |

## Backend runtime, identity and storage

Main file: [`backend/app/config.py`](../../../backend/app/config.py).

| Variable | Default | Effect | Profile | Source |
|---|---|---|---|---|
| `APP_ENV` | `local` | `local`: in-process deadline watch on by default. `azure`: if the database is unreachable at start, the backend keeps serving `/api/health` and retries every 30 s, because the SQL setup job grants access only after the first deploy. `test`: no stale-signal recovery, learning jobs or Fabric heartbeat. Bicep sets `azure`. | L C F | `:26`; `backend/app/main.py:98-115` |
| `OTEL_SERVICE_NAME` | `pms-backend` | Service name in telemetry. | L C F | `:27` |
| `DATABASE_URL` | SQLite file `backend/data/pms.db` | SQLAlchemy URL of the PMS database. L: SQL Server container. C, F: Azure SQL with managed identity, no password. | L C F | `:29`; `infra/main.bicep:534-609` |
| `AGENT_PROVIDER` ⚑ | `mock` | `mock` or `foundry`, see above. azd default: `foundry`. | L C F | `:31` |
| `SIGNAL_PROCESSING` ⚑ | `async` if `AGENT_PROVIDER=foundry`, else `sync` | `sync`: the agent pipeline runs inside `POST /signals`. `async`: the signal is queued and processed in the background, because real model calls can take minutes, longer than ingress time-outs. Bicep does not set it. | L C F | `:34-35`; `backend/app/api.py:231` |
| `AUTH_MODE` ⚑ | `demo` | `demo` or `entra`. Bicep sets `entra` when `ENTRA_CLIENT_ID` is set. | L C F | `:36` |
| `ENTRA_TENANT_ID` | empty | Tenant that issues tokens; Bicep: the current tenant. | C F | `:37` |
| `ENTRA_CLIENT_ID` | empty | App registration of Cohors, written by the `preprovision` hook. | C F | `:38` |
| `ENTRA_API_AUDIENCE` | empty | Expected token audience; Bicep sets `api://<client-id>`. Empty skips the audience check. | C F | `:39` |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated browser origins allowed to call the API; Bicep: the app URL. | L C F | `:41` |
| `PUBLIC_BASE_URL` | `http://localhost:8000` | Public backend URL; not read by the current backend code. | L C F | `:43` |
| `EUDAMED_GATEWAY_URL` | `http://localhost:8100` | Internal URL of the EUDAMED gateway. | L C F | `:44` |
| `GATEWAY_API_KEY` | empty | Sent as `X-API-Key` on every call to the EUDAMED gateway. Empty: the backend makes no call and answers submissions with 502 (fail closed). | L C | `:48`; `backend/app/services/gateway.py:31-34` |
| `GATEWAY_ACK_SECRET` | empty | Checks the HMAC signature of acknowledgement callbacks (`X-Gateway-Timestamp`, `X-Gateway-Signature`) in both authentication modes. Empty: 503; wrong, missing or stale signature: 401. | L C | `:49`; `backend/app/gateway_auth.py:37-55`; `backend/app/api.py:921` |
| `GATEWAY_ACK_MAX_SKEW_SECONDS` | `300` | Allowed difference between the callback's timestamp and the backend clock, in seconds. | L C | `:50` |
| `GATEWAY_POLL_SECONDS` | `5` | Not read by the current code. | none | `:45` |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | empty | Telemetry target; Bicep passes it as a Container App secret. | L C F | `:51`; `infra/main.bicep:504-517` |
| `AZURE_CLIENT_ID` | empty | Client ID of the user-assigned managed identity for Azure SQL, Storage, Key Vault and AI services; set by the Container App and job modules. | C F | `:109`; `infra/modules/container-app.bicep:65`; `infra/modules/container-job.bicep:75` |
| `AZURE_SQL_SERVER`, `AZURE_SQL_DATABASE` | empty, `pmsdb` | Azure SQL server and database. | C F | `:110-111` |
| `AZURE_STORAGE_ACCOUNT_URL` | empty | Blob storage for raw signal documents and reports; empty means the local folder `LOCAL_STORAGE_DIR`. | C F | `:113` |
| `AZURE_STORAGE_CONTAINER_SIGNALS` | `raw-signals` | Container for raw signal documents. | C F | `:114` |
| `AZURE_STORAGE_CONTAINER_REPORTS` | `reports` | Container for generated reports. | C F | `:115` |
| `LEDGER_DIGEST_CONTAINER` | `sqldbledgerdigests` | Container for Azure SQL ledger digests, which make tampering with the audit trail detectable. | C F | `:116` |
| `AZURE_KEY_VAULT_URL` | empty | Key Vault for secrets. | C F | `:117` |
| `LOCAL_STORAGE_DIR` | `backend/data/blobs` | Local folder for documents when no storage account is set. | L | `:122` |
| `SEED_ON_STARTUP` ⚑ | `true` | Loads synthetic sample data at start. Bicep does not set it, so Azure seeds too. | L C F | `:119`; `backend/app/main.py:62-67` |
| `PMS_PLAN_VERSION` ⚑ | `PMS-PLAN-2026.1` | Version label of the PMS plan, stored with the plan indicators and in report metadata. | L C F | `:124`; `backend/app/seed.py:100`; `backend/app/reporting/__init__.py:38` |
| `KB_SNAPSHOT` ⚑ | `kb-2026-11-01` | Label of the knowledge-base snapshot, stored with every agent run and in report metadata. | L C F | `:125`; `backend/app/agents/foundry.py:317`; `backend/app/reporting/__init__.py:39` |
| `AGENT_OUTPUT_LANGUAGE` ⚑ | `en` | Language of agent drafts, `en` or `de`. A value saved in the system settings of the database wins. | L C F | `backend/app/i18n.py:86` |
| `REPORT_LANGUAGE` ⚑ | `en` | Default language of report PDFs; the database setting wins. | L C F | `backend/app/i18n.py:96` |

## Agents and models

Main file: [`backend/app/agents/profiles.py`](../../../backend/app/agents/profiles.py). Model names are Foundry deployment names; the deployments are created by `infra/modules/ai-foundry.bicep`. A name that is not deployed fails at call time.

| Variable | Default | Effect | Profile | Source |
|---|---|---|---|---|
| `AGENT_MODEL_<AGENT>` ⚑ | per agent, see next table | Model per agent. | C F (L with `foundry`) | `:25-36`, `:61-65` |
| `AGENT_REASONING_<AGENT>` ⚑ | per agent, see next table | Reasoning effort: `minimal`, `low`, `medium` or `high`. Any other value stops the agent call with an error. The Bicep parameters allow only `low`, `medium` and `high`. | C F (L with `foundry`) | `:12`, `:66-67` |
| `AGENT_CHAT_COMPLETIONS_MODELS` | `gpt-6.2-astra` | Comma-separated models that the backend calls through Chat Completions instead of the Agent Service, without function tools; tool results are passed as grounding. An empty value means none. | C F | `:16-22` |
| `MEDICAL_VERIFIER_ENABLED` ⚑ | `true` | Second model check of the medical assessment. | L C F | `:75-76` |
| `PRECEDENTS_ENABLED` ⚑ | `true` | Reconciles the medical assessment with up to three QA-approved precedents. | L C F | `backend/app/services/pipeline.py:536` |
| `AZURE_AI_PROJECT_ENDPOINT` | empty | Microsoft Foundry project endpoint (Bicep output). | C F | `backend/app/config.py:53` |
| `AZURE_OPENAI_ENDPOINT` | empty | Azure OpenAI endpoint for embeddings and Chat Completions. | C F | `backend/app/config.py:54` |
| `AZURE_AI_EMBEDDING_DEPLOYMENT` | `text-embedding-3-large` | Embedding model for similar-case search. | C F | `backend/app/config.py:56` |
| `AZURE_AI_CHAT_DEPLOYMENT`, `AZURE_AI_CHAT_MINI_DEPLOYMENT` | `gpt-6.1-sol`, `gpt-6.1-terra` (set by Bicep) | Not read by the backend, which takes models per agent. `AZURE_AI_CHAT_DEPLOYMENT` is a fallback in the Content Understanding setup script. | C F | `infra/main.bicep:548-549`; `infra/scripts/setup_content_understanding.py:34` |

Defaults per agent. *Code* is the default when the variable is unset; *azd* is the default in `infra/main.parameters.json:16-31` for Profiles C and F. In Foundry mode the agent definitions in `foundry/agents/*.yaml` carry the same defaults (lines 5-6 of each file); the deadline watch agent uses the reporting model.

| Agent | Variables | Code: model / effort | azd: model / effort |
|---|---|---|---|
| Signal intake | `AGENT_MODEL_INTAKE`, `AGENT_REASONING_INTAKE` | `gpt-6.1-terra` / `low` | same |
| Medical assessment | `AGENT_MODEL_MEDICAL`, `AGENT_REASONING_MEDICAL` | `gpt-6.2-astra` / `high` | same |
| Medical verifier | `AGENT_MODEL_MEDICAL_VERIFIER`, `AGENT_REASONING_MEDICAL_VERIFIER` | `gpt-6.1-sol` / `high` | same |
| Medical reconciliation | `AGENT_MODEL_MEDICAL_RECONCILIATION`, `AGENT_REASONING_MEDICAL_RECONCILIATION` | `gpt-6.2-astra` / `high` | not mapped, code default applies |
| Correlation | `AGENT_MODEL_CORRELATION`, `AGENT_REASONING_CORRELATION` | `gpt-6.1-sol` / `medium` | same |
| Risk and criticality | `AGENT_MODEL_RISK`, `AGENT_REASONING_RISK` | `gpt-6.1-sol` / `high` | same |
| Regulatory reporting and deadline watch | `AGENT_MODEL_REPORTING`, `AGENT_REASONING_REPORTING` | `gpt-6.1-terra` / `medium` | same |
| PSUR reporting | `AGENT_MODEL_REPORTING_PSUR`, `AGENT_REASONING_REPORTING_PSUR` | `gpt-6.1-sol` / `high` | same |
| Literature screening | `AGENT_MODEL_LITERATURE`, `AGENT_REASONING_LITERATURE` | `gpt-6.1-terra` / `low` | `gpt-6.1-terra` / `medium` |

## Similar cases, retrieval and learning

Main file: [`backend/app/config.py`](../../../backend/app/config.py).

| Variable | Default | Effect | Profile | Source |
|---|---|---|---|---|
| `AZURE_SEARCH_ENDPOINT` | empty | Azure AI Search service. | C F | `:57` |
| `AZURE_SEARCH_HISTORICAL_INDEX` | `historical-signals` | Index of historical signals for similar-case search. | C F | `:58` |
| `HISTORICAL_INDEX_LIVE_ENABLED` | `false` | Pushes each committed case to the index; a reconcile job catches up on a schedule (`HISTORICAL_INDEX_SYNC_CRON`). | C F | `:60` |
| `HISTORICAL_INDEX_EMBED` | `true` | Computes embeddings for pushed documents. | C F | `:61` |
| `FIND_SIMILAR_BACKEND` ⚑ | `sql` | `sql`: similar cases from the database. `index`: candidates from AI Search with the same scoring, the database as fallback. | L C F | `:63` |
| `CORRELATION_SIMILARITY_THRESHOLD` ⚑ | `0.80` | Minimum similarity for a similar-case link; links below are neither shown nor counted in the MIR. | L C F | `:64-67` |
| `AZURE_SEARCH_KB_REGULATORY` | `kb-pms-regulatory` | Foundry IQ knowledge base with regulatory texts. | C F | `:68` |
| `AZURE_SEARCH_KB_PRODUCT` | `kb-pms-product` | Knowledge base with product documents. | C F | `:69` |
| `AZURE_SEARCH_CONNECTION_NAME` | `aisearch` | Name of the AI Search connection in the Foundry project. | C F | `:70` |
| `FOUNDRY_IQ_TOOLS_ENABLED` | `false` | Lets agents call `search_knowledge_base` themselves; the backend executes and audits each call. Grounding by the backend stays mandatory. | C F | `:80` |
| `FOUNDRY_IQ_RETRIEVAL` | `auto` | `auto` (knowledge base if `AZURE_SEARCH_ENDPOINT` is set, else local), `kb`, `index` or `local`. | L C F | `:81` |
| `FOUNDRY_IQ_API_VERSION` | `2026-10-01`; agent script: `2025-11-01-preview` | API version for knowledge-base retrieval. Backend and agent script use different defaults. | C F | `:82`; `foundry/scripts/create_or_update_agents.py:135` |
| `LEARNING_JOB_INTERVAL_SECONDS` | `21600` (6 h) | Interval of the learning loop: it proposes changes from reviewer corrections and runs candidate versions in shadow mode. Nothing is activated without four-eyes approval and a passed evaluation gate. `0` disables it. | L C F | `backend/app/main.py:47-49`, `:110-112` |
| `EVAL_GATE_MAX_CASES` | unset, meaning all cases | Limits the gold-set cases per evaluation-gate run. | L C F | `backend/app/learning/evalgate.py:295-297` |

## Document extraction

Main file: [`backend/app/config.py`](../../../backend/app/config.py).

| Variable | Default | Effect | Profile | Source |
|---|---|---|---|---|
| `EXTRACTION_MODE` ⚑ | `auto` | `llm`: a language model reads text, PDF text and e-mail. `cu`: Azure Content Understanding reads every document. `auto`: language model, Content Understanding only for scans and images. `cu` falls back to `llm` when Content Understanding is off. | L C F | `:76`; `infra/main.parameters.json:15` |
| `CU_ENABLED` | `true` if `CONTENT_UNDERSTANDING_ENDPOINT` is set | Content Understanding on or off. In Azure it follows `ENABLE_CONTENT_UNDERSTANDING`. Without it, scans and images are read by a language model with vision (`AGENT_PROVIDER=foundry`); without vision as well, the signal gets the method `manual` with low confidence and the case needs a manual assessment. | C F | `:77`; `infra/main.bicep:1056`; `backend/app/extraction.py:11-12` |
| `CONTENT_UNDERSTANDING_ENDPOINT` | empty | Content Understanding endpoint, set only when enabled. | C F | `:71` |
| `CU_ANALYZER_CLINICAL_LETTER` | `pms_clinical_letter` | Analyzer for clinical letters. | C F | `:72` |
| `CU_ANALYZER_HOSPITAL_REPORT` | `pms_hospital_report` | Analyzer for hospital incident reports. | C F | `:73` |

## Deadlines and background work

| Variable | Default | Effect | Profile | Source |
|---|---|---|---|---|
| `DEADLINE_SCHEDULER_ENABLED` ⚑ | `true` only when `APP_ENV=local` | In-process deadline watch in the backend. In Azure a Container Apps job takes over. | L | `backend/app/config.py:120` |
| `DEADLINE_SCHEDULER_INTERVAL` ⚑ | `60` (seconds) | Interval of the in-process deadline watch. | L | `backend/app/config.py:121`; `docker-compose.yml:45` |
| Deadline job schedule ⚑ | `*/15 * * * *` (UTC), time-out 600 s | Container Apps job with the backend image and telemetry name `pms-deadline-watch`. Not exposed as an azd variable. | C F | `infra/modules/container-job.bicep:10`, `:28`; `infra/main.bicep:746-764` |
| `CONNECTOR_SCHEDULER_ENABLED` | `false`; only `true` enables | In-process scheduler for the FSN and master-data connectors, for local demos. In Azure the connector jobs run instead. | L | `backend/app/connectors/router.py:418` |
| `CONNECTOR_SCHEDULER_TICK_SECONDS` | `300` | Tick of that scheduler. | L | `backend/app/connectors/router.py:420` |
| `CONNECTOR_FSN_INTERVAL_HOURS` | `24` | FSN interval of that scheduler. | L | `backend/app/connectors/router.py:421` |
| `CONNECTOR_MASTERDATA_INTERVAL_HOURS` | `168` | Master-data interval of that scheduler. | L | `backend/app/connectors/router.py:422` |
| `FSN_FETCH_CRON` | `30 5 * * *` (UTC) | Schedule of the FSN connector job. | C F | `infra/main.parameters.json:32` |
| `MASTERDATA_SYNC_CRON` | `0 4 * * 1` (UTC) | Schedule of the master-data job. | C F | `infra/main.parameters.json:33` |
| `LITERATURE_FETCH_CRON` | `7 * * * *` (UTC) | Schedule of the literature job; each source also has its own cadence. | C F | `infra/main.parameters.json:34` |
| `HISTORICAL_INDEX_SYNC_CRON` | `*/15 * * * *` (UTC) | Schedule of the index reconcile job, created only with `HISTORICAL_INDEX_LIVE_ENABLED=true`. | C F | `infra/main.parameters.json:48` |
| `CONNECTOR_KIND` | none | `fsn`, `masterdata` or `literature`: which connector a job run executes (same as `--kind`). Telemetry name `pms-connector-<kind>`. | C F | `backend/app/jobs/connector_fetch.py:35`, `:39` |

## Connectors (external PMS sources)

Main file: [`backend/app/connectors/settings.py`](../../../backend/app/connectors/settings.py). Connectors gather data for the PMS system (Art. 83(2)) from public sources; see [Connectors](../connectors.md).

| Variable | Default | Effect | Profile | Source |
|---|---|---|---|---|
| `CONNECTOR_USER_AGENT` | `CohorsPMS-Pilot/0.1 (+post-market surveillance pilot; contact: pms-pilot@example.invalid)` | HTTP user agent of all connectors. | L C F | `:21-22` |
| `CONNECTOR_CONTACT_EMAIL` | `pms-pilot@example.invalid` | Contact address sent to public sources. Set your own. | L C F | `:24`; `infra/main.parameters.json:36` |
| `CONNECTOR_MIN_INTERVAL_SECONDS` | `1.0` | Minimum pause between two requests to the same source. | L C F | `:25` |
| `CONNECTOR_TIMEOUT_SECONDS` | `30` | HTTP time-out. | L C F | `:26` |
| `CONNECTOR_RESPECT_ROBOTS` | `true`; only `false` disables | Honours `robots.txt` of public sites. | L C F | `:27` |
| `FSN_AUTHORITIES` ⚑ | `MHRA,BFARM,HPRA,ANSM` | Authorities whose published field safety notices are fetched. | L C F | `:29-30` |
| `FSN_MAX_ITEMS_PER_RUN` | `60` | Maximum notices per run. | L C F | `:31` |
| `FSN_INITIAL_LOOKBACK_DAYS` | `60` | Look-back on the first run. | L C F | `:32` |
| `FSN_HPRA_LOOKBACK_MONTHS` | `2` | Look-back for the HPRA archive. | L C F | `:33` |
| `EUDAMED_DATA_API_BASE`, `EUDAMED_DATA_API_FALLBACK` | public EUDAMED data API (URL in code) | Read-only master data on actors and devices. It carries no FSN or vigilance data and no certificates. | L C F | `:34-37` |
| `EUDAMED_DATA_API_VERSION` | `v1.0` | Version of that API. | L C F | `:38-39` |
| `OWN_MANUFACTURER_SRN` ⚑ | `IE-MF-000012345` (fictional) | SRN of the manufacturer that Cohors works for. | L C F | `:40`; `infra/main.parameters.json:35` |
| `NCBI_API_KEY` | empty | Optional key for PubMed, for a higher rate limit. | L C F | `:42` |
| `NCBI_TOOL` | `cohors-pms-pilot` | Tool name sent to NCBI. | L C F | `:43` |
| `OPENFDA_API_KEY` | empty | Optional key for openFDA. | L C F | `:44` |
| `LITERATURE_SOURCES` ⚑ | `PUBMED,EUROPEPMC,CROSSREF,CTGOV,OPENFDA` | Literature and registry sources that are screened. | L C F | `:45-46` |
| `LITERATURE_MAX_PER_QUERY` | `20` | Results per query. | L C F | `:47` |
| `LITERATURE_INITIAL_LOOKBACK_DAYS` | `180` | Look-back on the first run. | L C F | `:48` |
| `LITERATURE_CONFIDENCE_THRESHOLD` ⚑ | `0.75` | Confidence threshold that routes a hit after screening by the literature agent. | L C F | `:49`; `backend/app/connectors/literature_service.py:7` |
| `LITERATURE_CADENCE_<CODE>` | minutes: `PUBMED` 60, `EUROPEPMC` 60, `CROSSREF` 240, `CTGOV` 360, `OPENFDA` 360, others 240 | Minimum minutes between two queries of one source. | L C F | `backend/app/connectors/literature_sources.py:294-304` |

## Fabric data access (Profile F)

Main file: [`backend/app/config.py`](../../../backend/app/config.py). Profile F is a preview add-on. `fabric/scripts/setup_fabric.py` prints three activation blocks, `activation`, `analyticsActivation` and `dataAgentActivation`, and you run each block only after its gate has passed (`fabric/scripts/setup_fabric.py:994-1012`; steps in the [deployment guide](README.md#profile-f-fabric-add-on)).

| Variable | Default | Effect | Profile | Source |
|---|---|---|---|---|
| `FABRIC_WORKSPACE_ID` | empty | Fabric workspace with the PMS analytics items. Block `activation`, which only writes IDs and switches nothing on. | F | `:87` |
| `FABRIC_SQL_ENDPOINT`, `FABRIC_SQL_DATABASE` | empty | SQL analytics endpoint and database of the mirrored PMS database. Block `activation`. | F | `:92-93` |
| `FABRIC_MIRRORED_DATABASE_ID` | empty | Mirrored PMS database. After a resume the pause schedule restarts its replication unless it is already running; needs `FABRIC_WORKSPACE_ID` too. Block `activation`. | F | `infra/main.bicep:229-230` |
| `FABRIC_DATA_AGENT_ID` | empty | Data agent item. Block `activation`. | F | `:88` |
| `FABRIC_ANALYTICS_ENABLED` ⚑ | `false` | Rates, Art. 88 trends and KPI aggregates are computed on the Fabric SQL analytics endpoint; Azure SQL is the fallback. Block `analyticsActivation`. Gate: a `SELECT` by the app's managed identity on the SQL endpoint has been shown to work. Before every read the backend compares the replication watermark of the source tables (row count plus the sum of `change_count`) on Azure SQL with the mirror; on any difference it computes on Azure SQL (`calc_source = sql_fallback`, reason `mirror_stale`). | F | `:89-91`; `fabric/scripts/setup_fabric.py:1003-1005`; `backend/app/fabric_analytics.py:7-13`, `:51-52` |
| `FABRIC_SQL_URL` | empty | Full SQLAlchemy URL; replaces endpoint and database. Not set by Bicep. | F | `:94` |
| `FABRIC_ANALYTICS_SCHEMA` | `pms_analytics` | Schema of the analytics views (`fabric/sql-endpoint/pms_analytics.sql`). | F | `:95` |
| `FABRIC_SQL_TIMEOUT` | `15` (seconds) | Query time-out on the SQL endpoint. | F | `:96` |
| `FABRIC_HEARTBEAT_SECONDS` | `0` (off) | The backend rewrites `pms.mirror_heartbeat` every N seconds, so that reports can show how fresh the mirrored data is. Every beat is replicated, so the data gateway stays busy. With `0`, data freshness shows `unverified`. | F | `:97-100`; `fabric/semantic-model/PmsAnalytics.SemanticModel/definition/tables/data_freshness.tmdl:24`; `fabric/sql-endpoint/pms_analytics.sql:337-340` |
| `FABRIC_REPORT_STALE_SECONDS` | `300` | Seconds tolerated on top of the heartbeat interval before data freshness is shown as delayed. | F | `:101` |
| `FABRIC_DATA_AGENT_ENABLED` ⚑ | `false` | Gives the correlation and risk agents the backend-executed tool `query_pms_analytics`, answered by the Fabric data agent. Block `dataAgentActivation`. Gate: the ontology context is verified (gate 11 of `setup_fabric.py`) and a data agent test with the app registration succeeded. The Bicep parameter is called `fabricDataAgentToolsEnabled`. In Azure a non-empty `FABRIC_DATA_AGENT_CONNECTION_NAME` also switches it on. | F | `:85`; `infra/main.bicep:582`; `fabric/scripts/setup_fabric.py:1006-1011` |
| `FABRIC_DATA_AGENT_ENDPOINT` | empty | Published URL of the data agent, set together with the client ID. Block `dataAgentActivation`. | F | `:104` |
| `FABRIC_DATA_AGENT_CLIENT_ID` | empty | Application ID of the app registration that calls the data agent. Block `dataAgentActivation`. | F | `:105` |
| `FABRIC_DATA_AGENT_RETRIEVAL` | `auto` | `auto` (data agent if an endpoint is set, else the analytics views if analytics is on, else local), `data_agent`, `views` or `local`. | F | `:102-106` |
| `FABRIC_DATA_AGENT_OBO_ENABLED` | `false` | Exposes the hosted Fabric data agent tool with the signed-in user's identity (on-behalf-of); for interactive use in the Foundry playground only. | F | `:107-108` |
| `FABRIC_DATA_AGENT_CONNECTION_NAME` | empty | Name of the Fabric connection in the Foundry project. Setting it switches the data agent tool on in Azure, see above. | F | `:86`; `infra/main.bicep:582` |

## EUDAMED gateway and simulator

Main file: [`eudamed-gateway/app/config.py`](../../../eudamed-gateway/app/config.py). The gateway is the only component that talks to EUDAMED, the European database on medical devices. In the default mode `SIMULATOR` it answers like EUDAMED, and no message leaves the gateway. Operating modes and the way to production: [EUDAMED gateway, section 9](../eudamed-gateway.md#9-configuration-and-operating-modes).

| Variable | Default | Effect | Profile | Source |
|---|---|---|---|---|
| `EUDAMED_MODE` ⚑ | `SIMULATOR` | `SIMULATOR`, `PLAYGROUND` (EUDAMED test environment) or `PRODUCTION`. Only `SIMULATOR` is tested in this artifact. | L C F | `:15`, `:114` |
| `EUDAMED_TOKEN_<MODULE>` | none; in `SIMULATOR` a fixed simulator token | Access token per EUDAMED module: `ACTOR`, `DEVICE`, `CERTIFICATE`, `VIGILANCE`, `PSUR`. Outside `SIMULATOR` the tokens are loaded from Key Vault when `AZURE_KEY_VAULT_URL` is set. | C F | `:17`, `:98`, `:115`, `:153-154` |
| `EUDAMED_SRN` ⚑ | empty: in `SIMULATOR` the simulator's fictional manufacturer `IE-MF-000012345`, in other modes the placeholder `XX-MF-000000000` and a warning in the log | SRN in EUDAMED messages. The simulator accepts only its fictional seed actors as senders. Bicep does not set it, so in Azure it does not follow `OWN_MANUFACTURER_SRN`. | L C F | `:19`, `:63`, `:99-103`, `:136`; `eudamed-gateway/app/simulator/seed.py:12` |
| `EUDAMED_AS4_ENDPOINT` | empty | Access point for AS4, the messaging protocol of EUDAMED machine-to-machine exchange; not used in `SIMULATOR`. | none tested | `:134` |
| `EUDAMED_PARTY_ID` | `PMS-PILOT-AP` | AS4 party ID of the manufacturer's access point. | none tested | `:135` |
| `EUDAMED_RECIPIENT_PARTY_ID` | `EUDAMED-AP` | AS4 party ID of EUDAMED. | none tested | `:137` |
| `AS4_TIMEOUT_SECONDS`, `AS4_MAX_RETRIES`, `AS4_BACKOFF_SECONDS` | `10`, `3`, `0.5` | Time-out and retries for AS4 sends. | none tested | `:139-141` |
| `SIM_ADMIN_ENABLED` ⚑ | `false` | Simulator admin API under `/sim/admin` for demos: fault injection, for example to provoke a rejection, the simulator's inbox and message history, and reset. It needs no API key, because the web app's EUDAMED mailbox page calls it from the browser. It is therefore off by default and answers 404, and the mailbox page shows a hint. Switch it on only for a demo and off afterwards: locally in `.env` ([Local stack](#local-stack-profile-l)), in Azure with the azd variable `SIM_ADMIN_ENABLED` after limiting callers with the Bicep parameter `simAdminAllowedIpRanges` ([Bicep-only parameters](#bicep-only-parameters)). In Azure the WAF blocks `/sim/*` while `BLOCK_PUBLIC_INTEGRATION_PATHS` is `true` ([azd variables](#azd-variables-and-bicep-parameters-profiles-c-and-f)). Never active with `PRODUCTION`. | L C F | `:74`, `:142`; `eudamed-gateway/app/main.py:62-64`; `eudamed-gateway/app/simulator/admin.py:19-22`; `frontend/src/api/errors.ts:17` |
| `SIM_ACK_DELAY_SECONDS` | `2` | Delay of the simulated acknowledgement. | L C F | `:143` |
| `SIM_TIMEOUT_SECONDS` | `30` | How long the simulator stalls when a time-out fault is injected. | L C F | `:144`; `eudamed-gateway/app/simulator/msh.py:64-65` |
| `SIM_INBOUND_URL` | empty | Where the simulator delivers its acknowledgements; empty: in-process. | L C F | `:77`, `:145` |
| `INTERIM_ACK_DELAY_SECONDS` | `1` | Delay of the simulated acknowledgement on the interim national channels (HPRA e-mail package, MHRA submission). | L C F | `:146`; `eudamed-gateway/app/service.py:328` |
| `CERTIFICATE_WARNING_DAYS` | `90` | Days before a certificate's expiry from which the gateway warns. | L C F | `:147` |
| `MASTERDATA_CACHE_SECONDS` | `300` | Cache time for actor and device master data. | L C F | `:148` |
| `CALLBACK_RETRIES` | `3` | Retries for status callbacks to the backend. | L C F | `:149` |
| `BACKEND_URL` | empty | Internal backend URL for status callbacks. | L C F | `:121` |
| `GATEWAY_API_KEY` | empty | Required key for `/gateway/*` and `/sim/as4/msh`, compared in constant time. Empty: these routes answer 503; missing or wrong key: 401. In `SIMULATOR` mode the gateway sends it to its own simulator, never to a real access point. | L C F | `:85`, `:150`; `eudamed-gateway/app/security.py:33-38` |
| `GATEWAY_ACK_SECRET` | empty | HMAC key for the signed acknowledgement callbacks to the backend. Empty: no callback is sent, and the backend fetches the status only on `POST /api/integration/eudamed/poll`. | L C F | `:86`, `:151`; `eudamed-gateway/app/security.py:46-52`; `eudamed-gateway/app/callback.py:52-55` |
| `PUBLIC_BASE_URL` | empty | Public URL of the gateway; not read by the current gateway code. | none | `:122` |
| `DATA_DIR` | `eudamed-gateway/data`; image: `/data` | Local data folder. | L | `:20`, `:123`; `eudamed-gateway/Dockerfile:7` |
| `GATEWAY_DB_PATH` | `<DATA_DIR>/gateway.db` | SQLite database of the gateway. | L C F | `:93-94`, `:124` |
| `EVIDENCE_STORAGE_ACCOUNT_URL` | `AZURE_STORAGE_ACCOUNT_URL` | Blob storage for submission evidence; empty uses `EVIDENCE_DIR`. | C F | `:126-128` |
| `EVIDENCE_CONTAINER` | `evidence` | Blob container for that evidence. | C F | `:129` |
| `EVIDENCE_DIR` | `<DATA_DIR>/evidence` | Local evidence folder. | L | `:95-96`, `:130` |
| `AZURE_KEY_VAULT_URL`, `AZURE_CLIENT_ID`, `APPLICATIONINSIGHTS_CONNECTION_STRING` | empty | Key Vault, managed identity and telemetry, as in the backend. | C F | `:131-133` |
| `APP_ENV`, `OTEL_SERVICE_NAME`, `CORS_ORIGINS` | `local`, `eudamed-gateway`, `http://localhost:5173` | As in the backend. Compose sets the service name `pms-eudamed-gateway`, Bicep `eudamed-gateway`. | L C F | `:116-120`, `:125`; `infra/main.bicep:611-622` |

## Web app

Main file: [`frontend/src/config.ts`](../../../frontend/src/config.ts). The web app takes each value from `/config.js` first, which `frontend/docker/40-pms-config.sh` writes from the container environment at every start, then from the Vite build, then from the default (`:1-4`, `:28-40`). Every setting has a `VITE_` name and an alias without the prefix. The start script writes only `API_BASE_URL`, `GATEWAY_BASE_URL`, `APPLICATIONINSIGHTS_CONNECTION_STRING` and the `VITE_` names, so the other aliases have no effect in the container image.

| Variable (alias) | Default | Effect | Profile | Source |
|---|---|---|---|---|
| `VITE_API_BASE_URL` (`API_BASE_URL`) | `/api` | Backend API. | L C F | `:55` |
| `VITE_GATEWAY_BASE_URL` (`GATEWAY_BASE_URL`) | `/gateway` | Gateway API. | L C F | `:56` |
| `VITE_SIM_BASE_URL` (`SIM_BASE_URL`) | `/sim` | Simulator. | L C F | `:57` |
| `VITE_USE_MOCK` (`USE_MOCK`) | `false` | `true` switches the web app to its built-in mock API, for UI development without a backend. | L C F | `:58`; `frontend/src/api/index.ts:7` |
| `VITE_AUTH_MODE` (`AUTH_MODE`) ⚑ | `entra` if a client ID is set, else `demo` | Sign-in mode. `entra` without a client ID falls back to `demo`. Bicep sets it like the backend `AUTH_MODE`. | L C F | `:50-53`; `infra/main.bicep:630` |
| `VITE_AAD_CLIENT_ID` (`AAD_CLIENT_ID`) | empty | Application ID of the app registration. | C F | `:48` |
| `VITE_AAD_TENANT_ID` (`AAD_TENANT_ID`) | empty | Tenant ID. | C F | `:49` |
| `VITE_AAD_AUTHORITY` (`AAD_AUTHORITY`) | Entra login endpoint + tenant (without a tenant: `organizations`) | Sign-in authority. | C F | `:62-66` |
| `VITE_AAD_API_SCOPE` (`AAD_API_SCOPE`) | `api://<client-id>/access_as_user` | Scope requested for the API token. | C F | `:67` |
| `VITE_AAD_REDIRECT_URI` (`AAD_REDIRECT_URI`) | origin of the page | Redirect after sign-in. Bicep sets the app URL; the postprovision hook registers it on the app registration. | C F | `:68-72`; `infra/scripts/postprovision.ps1:19-27` |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` (`VITE_APPLICATIONINSIGHTS_CONNECTION_STRING`) | empty | Browser telemetry. | L C F | `:73-76` |
| `PMS_BACKEND_URL`, `PMS_GATEWAY_URL` | local backend and gateway | Proxy targets of the Vite development server (`npm run dev`); not used by the container image. | development | `frontend/vite.config.ts:6-7` |

## azd variables and Bicep parameters (Profiles C and F)

Main file: [`infra/main.parameters.json`](../../../infra/main.parameters.json). Each line maps one azd variable to one parameter of `infra/main.bicep`. Variables already described above are listed with a link.

| azd variable | Default | Bicep parameter | Effect | Source |
|---|---|---|---|---|
| `AZURE_ENV_NAME` | none, asked by `azd init` | `environmentName` | Name of the azd environment, at most 40 characters. Resource group `rg-<name>` and a resource-name suffix derive from it. | `:5`; `infra/main.bicep:13-16`, `:290` |
| `AZURE_LOCATION` | `swedencentral` | `location` | Region of all resources. The template names `westeurope`, `germanywestcentral` and `francecentral` as alternatives; check model and Content Understanding availability there first. | `:6`; `infra/main.bicep:19-25` |
| `AZURE_PRINCIPAL_ID` | set by azd | `principalId` | Object ID of the deploying principal. Used for its role assignments and, for a service principal, as Fabric capacity admin ([below](#fabric-capacity-admins)). | `:7`; `infra/main.bicep:443-453` |
| `AZURE_PRINCIPAL_TYPE` | set by azd; template default `User` | `principalType` | `User`, `ServicePrincipal` or `Group`. Decides the type of the role assignments, the SQL admin type and whether the deployer becomes Fabric capacity admin. | `:8`; `infra/main.bicep:32-37`, `:54-56`, `:453` |
| `AGENT_PROVIDER` | `foundry` | `agentProvider` | [⚑ table](#settings-that-change-the-pms-process-) | `:9` |
| `EUDAMED_MODE` | `SIMULATOR` | `eudamedMode` | [Gateway](#eudamed-gateway-and-simulator) | `:10` |
| `GATEWAY_API_KEY` | generated by the preprovision hook if empty | `gatewayApiKey` | Container Apps secret `gateway-api-key` for backend and EUDAMED gateway only; at least 32 characters. | `:11`; `infra/main.bicep:72-76`, `:519-528` |
| `GATEWAY_ACK_SECRET` | generated by the preprovision hook if empty | `gatewayAckSecret` | Container Apps secret `gateway-ack-secret`, same apps. | `:12`; `infra/main.bicep:77-81`, `:519-528` |
| `SIM_ADMIN_ENABLED` ⚑ | `false` | `simAdminEnabled` | `true` switches the simulator admin API on for a demo; set `simAdminAllowedIpRanges` first and switch it off afterwards. While `BLOCK_PUBLIC_INTEGRATION_PATHS` is `true`, the WAF blocks it anyway. [Gateway](#eudamed-gateway-and-simulator) | `:13`; `infra/main.bicep:82-83`, `:620` |
| `ENABLE_CONTENT_UNDERSTANDING` | `true` | `enableContentUnderstanding` | Deploys Azure Content Understanding and sets `CU_ENABLED`. With `false` the postprovision hook skips the analyzer setup. | `:14`; `infra/main.bicep:1056`; `infra/scripts/postprovision.ps1:16` |
| `EXTRACTION_MODE` | `auto` | `extractionMode` | [Document extraction](#document-extraction) | `:15` |
| `AGENT_MODEL_<AGENT>`, `AGENT_REASONING_<AGENT>` | see [per-agent table](#agents-and-models) | `agentModel<Agent>`, `agentReasoning<Agent>` | Eight agents; `MEDICAL_RECONCILIATION` has no azd variable. | `:16-31` |
| `FSN_FETCH_CRON`, `MASTERDATA_SYNC_CRON`, `LITERATURE_FETCH_CRON` | see [Deadlines](#deadlines-and-background-work) | `fsnFetchCron`, `masterdataSyncCron`, `literatureFetchCron` | Schedules of the connector jobs. | `:32-34` |
| `OWN_MANUFACTURER_SRN` | `IE-MF-000012345` | `ownManufacturerSrn` | [Connectors](#connectors-external-pms-sources) | `:35` |
| `CONNECTOR_CONTACT_EMAIL` | `pms-pilot@example.invalid` | `connectorContactEmail` | [Connectors](#connectors-external-pms-sources) | `:36` |
| `MEDICAL_VERIFIER_ENABLED` | `true` | `medicalVerifierEnabled` | [Agents and models](#agents-and-models) | `:37` |
| `ENTRA_CLIENT_ID` | empty; written by the preprovision hook | `entraClientId` | Empty: backend and web app run in `demo` mode and anyone who can reach the URL can use them. | `:38`; `infra/main.bicep:603-606` |
| `ENTRA_API_SCOPE` | empty; written by the preprovision hook | `entraApiScope` | Scope the web app requests; empty means `api://<client-id>/access_as_user`. | `:39`; `infra/main.bicep:634` |
| `FABRIC_WORKSPACE_ID`, `FABRIC_DATA_AGENT_ID`, `FABRIC_DATA_AGENT_CONNECTION_NAME` | empty | `fabricWorkspaceId`, `fabricDataAgentId`, `fabricDataAgentConnectionName` | [Fabric](#fabric-data-access-profile-f) | `:40-42` |
| `FOUNDRY_IQ_TOOLS_ENABLED`, `FOUNDRY_IQ_RETRIEVAL` | `false`, `auto` | `foundryIqToolsEnabled`, `foundryIqRetrieval` | [Retrieval](#similar-cases-retrieval-and-learning) | `:43-44` |
| `FABRIC_DATA_AGENT_ENABLED` | `false` | `fabricDataAgentToolsEnabled` | [Fabric](#fabric-data-access-profile-f) | `:45` |
| `FABRIC_ANALYTICS_ENABLED` | `false` | `fabricAnalyticsEnabled` | [Fabric](#fabric-data-access-profile-f) | `:46` |
| `HISTORICAL_INDEX_LIVE_ENABLED`, `HISTORICAL_INDEX_SYNC_CRON` | `false`, `*/15 * * * *` | `historicalIndexLiveEnabled`, `historicalIndexSyncCron` | [Retrieval](#similar-cases-retrieval-and-learning) | `:47-48` |
| `FIND_SIMILAR_BACKEND` | `sql` | `findSimilarBackend` | [Retrieval](#similar-cases-retrieval-and-learning) | `:49` |
| `FABRIC_SQL_ENDPOINT`, `FABRIC_SQL_DATABASE` | empty | `fabricSqlEndpoint`, `fabricSqlDatabase` | [Fabric](#fabric-data-access-profile-f) | `:50-51` |
| `FABRIC_DATA_AGENT_ENDPOINT`, `FABRIC_DATA_AGENT_CLIENT_ID`, `FABRIC_DATA_AGENT_RETRIEVAL`, `FABRIC_DATA_AGENT_OBO_ENABLED` | empty, empty, `auto`, `false` | `fabricDataAgentEndpoint`, `fabricDataAgentClientId`, `fabricDataAgentRetrieval`, `fabricDataAgentOboEnabled` | [Fabric](#fabric-data-access-profile-f) | `:52-55` |
| `FABRIC_HEARTBEAT_SECONDS`, `FABRIC_REPORT_STALE_SECONDS` | `0`, `300` | `fabricHeartbeatSeconds`, `fabricReportStaleSeconds` | [Fabric](#fabric-data-access-profile-f) | `:56-57` |
| `ENABLE_FABRIC_CAPACITY` | `false` | `enableFabricCapacity` | Creates a Fabric capacity in the resource group. It costs money while it is running. | `:58`; `infra/main.bicep:215-216` |
| `FABRIC_CAPACITY_SKU` | `F2` | `fabricCapacitySku` | Size of the capacity. | `:59` |
| `FABRIC_GATEWAY_SUBNET_PREFIX` | empty | `fabricGatewaySubnetPrefix` | Optional address range (CIDR) of a subnet for the virtual network data gateway that Fabric mirroring uses to reach the private Azure SQL database. Empty: no subnet. | `:60`; `infra/main.bicep:231-232` |
| `PE_SUBNET_NSG_ID`, `FABRIC_GATEWAY_SUBNET_NSG_ID` | empty | `peSubnetNsgId`, `fabricGatewaySubnetNsgId` | Resource IDs of network security groups that an Azure Policy in your tenant attached to the private-endpoint and gateway subnets. Set them so that `azd provision` does not detach them. Empty: Bicep attaches none. | `:61-62`; `infra/main.bicep:233-236` |
| `FABRIC_CAPACITY_ADMIN_UPNS` | empty | `fabricCapacityAdminUpns` | [Fabric capacity admins](#fabric-capacity-admins) | `:63` |
| `ENABLE_FABRIC_SCHEDULE` | `true` | `enableFabricSchedule` | Pause schedule for the capacity, Europe/Berlin time. Two Logic Apps, `logic-pms-fabric-suspend-<token>` and `logic-pms-fabric-resume-<token>`, share the user-assigned identity `id-pms-fabricops-<token>`; `<token>` is the generated resource-name suffix (see `AZURE_ENV_NAME`). Suspend: Friday 20:00 (with `FABRIC_PAUSE_MODE=nightly`: Monday to Friday 20:00), only if the capacity is active. Resume: Monday to Friday 06:00, only if the capacity is paused, then a wait of up to 30 minutes until it is active. Afterwards, if `FABRIC_WORKSPACE_ID` and `FABRIC_MIRRORED_DATABASE_ID` are set, the run calls `startMirroring` unless `getMirroringStatus` reports `Running`, `Starting` or `Initializing`; this check also runs when the capacity was already active. The identity gets Contributor on the capacity only; for the mirroring restart give it the workspace role Contributor by hand ([Fabric README](../../../fabric/README.md#setup-sequence), setup step 5). Only with `ENABLE_FABRIC_CAPACITY=true`. | `:64`; `infra/main.bicep:222-223`, `:896-910`; `infra/modules/fabric-schedule.bicep:1-12`, `:37-40`, `:52-60`, `:74-140`, `:149-184`, `:186-281` |
| `ENABLE_APPGW_SCHEDULE` | `true` | `enableAppGatewaySchedule` | Morning start of the Application Gateway, Europe/Berlin time. The Logic App `logic-pms-appgw-start-<token>` runs Monday to Friday at 06:00 with a system-assigned identity: it reads the gateway, starts it only if its `operationalState` is `Stopped` and waits up to 30 minutes until it is `Running`; otherwise the run fails with `GatewayNotRunning`. It never stops the gateway. Reason: an environment automation outside this template can stop the gateway at night. Least privilege: the template creates the custom role `PMS AppGW Start Operator (<resource group>)`, assignable only in the resource group. It allows read and start on the gateway plus the read and join or assign actions that Azure checks on the gateway's subnet `appgw`, public IP, WAF policy and identity `id-pms-appgw-<token>`, and it is assigned on exactly these five resources; no Contributor. Creating the role needs `Microsoft.Authorization/roleDefinitions/write`: Owner and User Access Administrator have it, Contributor and Role Based Access Control Administrator do not ([Microsoft Learn](https://learn.microsoft.com/en-us/azure/role-based-access-control/built-in-roles/privileged), accessed 2026-11-24). Set `false` if nothing stops your gateway; then neither the Logic App nor the role is created. The output `APPGW_SCHEDULE_WORKFLOW` names the Logic App and is empty when the schedule is off. | `:65`; `infra/main.bicep:224-225`, `:970-983`, `:1065`; `infra/modules/appgw-schedule.bicep:1-7`, `:52-77`, `:91-211`, `:216-264` |
| `BLOCK_PUBLIC_INTEGRATION_PATHS` | `false` | `blockPublicIntegrationPaths` | `true` adds the WAF custom rule `BlockPublicIntegrationPaths` (priority 5). It answers 403 to every request through the Application Gateway whose path, after URL decoding and lower-casing, contains a segment `gateway`, `sim` or `integration`, also in spellings such as `//sim` or `/%2e/sim`. A unit test applies the pattern from the template to such spellings and checks that the pages of the web app and `/api` stay reachable; on a deployed gateway the rule is untested. This closes `/gateway/*`, `/sim/*` and `/api/integration/*` to the internet. Submissions and acknowledgements keep working in `SIMULATOR` mode: backend and EUDAMED gateway call each other at their addresses in the internal Container Apps environment, not through the Application Gateway, and the gateway reaches its simulator in the same process. No longer usable from the internet: the EUDAMED mailbox page, even with `SIM_ADMIN_ENABLED=true`, and the manual call `POST /api/integration/eudamed/poll`; the other pages of the web app use only `/api`. In `PLAYGROUND` or `PRODUCTION` mode the access point delivers acknowledgements to `/gateway/as4/inbound`; if it reaches the gateway through the Application Gateway, the rule blocks them too (untested, like these modes). The rule blocks only in WAF mode `Prevention` (`wafMode`, [Bicep-only parameters](#bicep-only-parameters)). To switch without `azd provision`, `infra/scripts/waf-integration-paths.ps1` adds or removes only this rule on the WAF policy `waf-pms-<token>`; then set this variable to match, because every `azd provision` applies its value ([infra/README](../../../infra/README.md#close-the-integration-paths-block_public_integration_paths)). | `:66`; `infra/main.bicep:250-251`, `:501-502`, `:597`, `:611-622`, `:939`, `:958`; `infra/modules/aca-environment.bicep:13-14`; `infra/modules/appgw.bicep:99-131`, `:199`; `backend/tests/test_appgw_waf_integration_paths.py:28-39`; `eudamed-gateway/app/as4/client.py:46-58`; `eudamed-gateway/app/simulator/msh.py:305-311`; `eudamed-gateway/app/security.py:5-6`; `infra/scripts/waf-integration-paths.ps1:5-13` |
| `FABRIC_PAUSE_MODE` | `weekend` | `fabricPauseMode` | `weekend`: paused Friday 20:00 to Monday 06:00, Europe/Berlin time. `nightly`: also Monday to Friday 20:00 to 06:00. In both modes the resume run starts Monday to Friday at 06:00 and resumes the capacity only if it is paused. | `:67`; `infra/main.bicep:226-228`; `infra/modules/fabric-schedule.bicep:38-40` |
| `FABRIC_MIRRORED_DATABASE_ID` | empty | `fabricMirroredDatabaseId` | Mirrored database whose replication the resume run restarts unless it is already running; needs `FABRIC_WORKSPACE_ID`. Empty: resume only. | `:68`; `infra/main.bicep:229-230`; `infra/modules/fabric-schedule.bicep:37` |
| `APP_GATEWAY_CERT_SECRET_ID` | empty | `appGatewayCertificateSecretId` | Versionless Key Vault secret ID of your own TLS certificate for the Application Gateway. Empty: self-signed pilot certificate. | `:69`; `infra/main.bicep:240-242` |
| `APP_GATEWAY_CERT_PFX`, `APP_GATEWAY_CERT_PASSWORD` | empty; written by the preprovision hook | `appGatewayCertificatePfx`, `appGatewayCertificatePassword` (both secure) | Self-signed pilot certificate as base64 PFX and its password. The hook creates them unless a secret ID or a PFX is already set. Browsers warn about this certificate. | `:70-71`; `infra/main.bicep:243-247`; `infra/scripts/appgw-cert.ps1` |
| `ALERT_EMAIL` | empty | `alertEmail` | Recipient of Azure Monitor alerts. Empty: the alerts exist, but nobody is notified by e-mail. | `:72`; `infra/modules/alerts.bicep:16` |
| `SERVICE_BACKEND_RESOURCE_EXISTS`, `SERVICE_EUDAMED_GATEWAY_RESOURCE_EXISTS`, `SERVICE_FRONTEND_RESOURCE_EXISTS` | `false` | `backendExists`, `eudamedGatewayExists`, `frontendExists` | Maintained by azd: once the container apps exist, a later `azd provision` keeps the deployed images. | `:73-75`; `infra/main.bicep:267-270` |

### Fabric capacity admins

A Fabric capacity admin can manage the capacity and assign workspaces to it. Fabric expects users as user principal name (UPN) and service principals or managed identities as object ID.

| Who deploys | `AZURE_PRINCIPAL_TYPE` | Capacity admins after `azd provision` |
|---|---|---|
| A person, interactively | `User` | The UPNs in `FABRIC_CAPACITY_ADMIN_UPNS` plus the entries of the Bicep parameter `fabricCapacityAdmins`. Add your own UPN if you need to manage the capacity. |
| A pipeline with a service principal or managed identity | `ServicePrincipal` | The deploying principal by object ID, plus the two lists above. |
| A group | `Group` | Like `User`; the group's object ID is not added. |

```
azd env set ENABLE_FABRIC_CAPACITY true
azd env set FABRIC_CAPACITY_ADMIN_UPNS "<UPN_1>,<UPN_2>"
```

The list is split at commas and trimmed. azd determines `AZURE_PRINCIPAL_ID` and `AZURE_PRINCIPAL_TYPE` during provisioning ([Microsoft Learn](https://learn.microsoft.com/en-us/azure/developer/azure-developer-cli/manage-environment-variables), accessed 2026-11-24). Adding the deploying principal only when it is a service principal came with a change to the infrastructure templates on 2026-11-23. According to its change note, a user object ID in the admin list had made the capacity deployment fail with HTTP 400; that failure is not reproduced here.

The table describes the templates from that change on (`infra/main.bicep:889-890`); earlier versions added the deploying principal of any type.

## Bicep-only parameters

Main file: [`infra/main.bicep`](../../../infra/main.bicep). These parameters have no azd variable. Change them in `main.bicep` or in a parameter file of your own, under change control.

| Parameter | Default | Effect | Source |
|---|---|---|---|
| `aiLocation` | same as `location` | Region of Microsoft Foundry and Content Understanding. | `:27-28` |
| `sqlAdminLogin` | empty | Display name of the Entra SQL admin; cosmetic. | `:40-41` |
| `sqlAdminObjectId` | empty | Object ID of the Entra SQL admin, a user or group. Empty: a dedicated SQL setup managed identity that runs the database grants inside the virtual network. | `:42-43` |
| `sqlAdminPrincipalType` | empty | `User`, `Group` or `Application`; empty: derived from `principalType`. | `:44-56` |
| `sqlPublicAccess` | `false` | Public SQL endpoint. `false`: private endpoint only, and the grants are applied by the SQL setup job instead of the postprovision hook. | `:52-53`; `infra/scripts/postprovision.ps1:31-34` |
| `enableDatabaseLedger` | `false` | Ledger for the whole database; irreversible. By default the backend creates dedicated ledger tables for the audit trail. | `:57-58` |
| `entraTenantId` | current tenant | Tenant written into backend and web app. | `:177` |
| `fabricCapacityAdmins` | `[]` | Further capacity admins: UPNs for users, object IDs for service principals and managed identities. | `:218-219` |
| `enableHttps` | `true` | HTTPS listener of the Application Gateway. | `:239` |
| `simAdminAllowedIpRanges` ⚑ | `[]`, unrestricted | Source IP ranges allowed to call `/sim/admin`. A non-empty list creates the WAF custom rule `RestrictSimulatorAdmin` (priority 10), which blocks `/sim/admin` for all other source addresses; an empty list creates no rule. Matters only while `SIM_ADMIN_ENABLED` is `true`; set it before switching the admin API on in Azure. While `BLOCK_PUBLIC_INTEGRATION_PATHS` is `true`, `/sim/admin` is blocked for every address. | `:248-249`; `infra/modules/appgw.bicep:62-97`, `:128-131`, `:199` |
| `wafMode` | `Prevention` | Web application firewall: `Prevention` blocks, `Detection` only logs. This also applies to the custom rules `BlockPublicIntegrationPaths` and `RestrictSimulatorAdmin`: "If you set the WAF policy to detection mode and a custom block rule triggers, the request is logged and no blocking action is taken" ([Microsoft Learn](https://learn.microsoft.com/en-us/azure/web-application-firewall/ag/custom-waf-rules-overview), accessed 2026-11-25). | `:252-256` |
| `backendHealthPath`, `gatewayHealthPath`, `frontendHealthPath` | `/api/health`, `/health`, `/` | Health probes of the Application Gateway. | `:257-259` |
| `backendTargetPort`, `gatewayTargetPort`, `frontendTargetPort` | `8000`, `8100`, `80` | Container ports. | `:260-262` |

## Hook and setup switches (Profiles C and F)

azd runs the hooks declared in [`azure.yaml`](../../../azure.yaml): `preprovision` creates the Entra app registration and the pilot certificate and generates missing EUDAMED gateway secrets (`:50-60`), `postprovision` registers the redirect URI, applies SQL grants and creates the Content Understanding analyzers and the search indexes (`:63-73`), and the backend's `postdeploy` updates the job images, starts the SQL setup job and restarts the backend (`:22-32`). Each hook exists as PowerShell and as shell script. Set the switches with `azd env set` before `azd up`; the hooks compare against exactly `true` or `false`.

| Variable | Default | Effect | Source |
|---|---|---|---|
| `ENTRA_SKIP` ⚑ | unset | `true` skips the app registration. Backend and web app then stay in `demo` mode, reachable without sign-in. Only for a closed demo. The EUDAMED gateway secrets are generated anyway. | `infra/scripts/entra-app.ps1:13-14` |
| `ENTRA_APP_NAME` | `pms-pilot-<env>` | Display name of the app registration. | `infra/scripts/entra-app.ps1:17` |
| `ENTRA_ASSIGN_DEPLOYER_ROLES` | on, unless `false` | Gives the deploying user the app roles Admin and PRRC. The hook creates or updates all six app roles from `infra/scripts/entra-app-roles.json`: MedicalReviewer, RAReviewer, PRRC, Auditor, QA and Admin. Assigning them to people stays a manual step. | `infra/scripts/entra-app.ps1:35-40`, `:75`; `infra/scripts/entra-app.sh:25-30`, `:52`; `infra/scripts/entra-app-roles.json:39`; `backend/app/auth.py:19` |
| `SKIP_CU` | unset | `true` skips the Content Understanding analyzer setup; set automatically when `CU_ENABLED` is `false`. | `infra/scripts/postprovision.ps1:16`, `:56-66` |
| `SKIP_SEARCH` | unset | `true` skips the AI Search index and knowledge-base setup. | `infra/scripts/postprovision.ps1:56-66` |
| `SKIP_SQL_GRANT` | unset | `true` skips all database grants for the app identity: in the postprovision hook and in the SQL setup job of the backend postdeploy hook. Without it, a private SQL server (default) gets its grants from the SQL setup job, a public one from the postprovision hook via `sqlcmd`. | `infra/scripts/postprovision.ps1:31-35`; `infra/scripts/update-job-image.ps1:22` |
| `CU_API_VERSION` | `2025-11-01` | Content Understanding API version of the setup script. | `infra/scripts/setup_content_understanding.py:23` |
| `CU_COMPLETION_MODEL` | `gpt-6.1-sol` | Model the analyzers use. Content Understanding does not support the terra and astra models. | `infra/scripts/setup_content_understanding.py:32-33` |
| `CU_COMPLETION_DEPLOYMENT` | `AZURE_AI_CHAT_DEPLOYMENT`, else `gpt-6.1-sol` | Deployment name of that model. | `infra/scripts/setup_content_understanding.py:34` |
| `CU_FORCE_RECREATE` | unset | Recreates existing analyzers. | `infra/scripts/setup_content_understanding.py:66` |
| `SEED_EMBED` | `true` | Embeds the seeded historical signals when the index is built. | `infra/scripts/setup_search.py:126` |
| `FOUNDRY_DISABLE_SEARCH_TOOL` | unset | `1`, `true`, `yes` or `on` creates the Foundry agents without the hosted search tool. | `foundry/scripts/create_or_update_agents.py:55-56`, `:207` |

## Values written by azd, hooks and setup scripts

You do not set these values; they appear in the azd environment (`azd env get-values`) or in script output.

- **Bicep outputs** (`infra/main.bicep:1009-1065`), stored in the azd environment by azd: `AZURE_LOCATION`, `APP_URL`, `APP_GATEWAY_FQDN`, `APP_GATEWAY_PUBLIC_IP`, `AZURE_RESOURCE_GROUP`, `AZURE_TENANT_ID`, `AZURE_CONTAINER_REGISTRY_ENDPOINT`, `AZURE_CONTAINER_REGISTRY_NAME`, `AZURE_CONTAINER_APPS_ENVIRONMENT_ID`, `AZURE_CONTAINER_APPS_ENVIRONMENT_DOMAIN`, `SERVICE_BACKEND_NAME`, `SERVICE_EUDAMED_GATEWAY_NAME`, `SERVICE_FRONTEND_NAME`, `DEADLINE_JOB_NAME`, `CONNECTOR_JOB_NAMES`, `SQL_SETUP_JOB_NAME`, `AZURE_APP_IDENTITY_NAME`, `AZURE_APP_IDENTITY_CLIENT_ID`, `AZURE_APP_IDENTITY_PRINCIPAL_ID`, `AZURE_APP_IDENTITY_ID`, `AZURE_SQL_SERVER_NAME`, `AZURE_SQL_SERVER_PRINCIPAL_ID`, `AZURE_SQL_SERVER_FQDN`, `AZURE_SQL_DATABASE`, `AZURE_SQL_PUBLIC_ACCESS`, `AZURE_SQL_ADMIN_IDENTITY_ID`, `AZURE_SQL_ADMIN_IDENTITY_CLIENT_ID`, `AZURE_STORAGE_ACCOUNT_NAME`, `AZURE_STORAGE_BLOB_ENDPOINT`, `AZURE_KEY_VAULT_NAME`, `AZURE_KEY_VAULT_ENDPOINT`, `AZURE_AI_ACCOUNT_NAME`, `AZURE_AI_PROJECT_NAME`, `AZURE_AI_PROJECT_ENDPOINT`, `AZURE_OPENAI_ENDPOINT`, `CONTENT_UNDERSTANDING_ENDPOINT`, `CU_ENABLED`, `AZURE_SEARCH_SERVICE_NAME`, `AZURE_SEARCH_ENDPOINT`, `AZURE_LOG_ANALYTICS_WORKSPACE_ID`, `APPLICATIONINSIGHTS_NAME`, `FABRIC_CAPACITY_ID`, `FABRIC_CAPACITY_NAME`, `FABRIC_OPS_IDENTITY_PRINCIPAL_ID`, `APPGW_SCHEDULE_WORKFLOW`. The postprovision hook reads several of them, for example `AZURE_SQL_PUBLIC_ACCESS` and `AZURE_SQL_SERVER_FQDN` (`infra/scripts/postprovision.ps1:31-50`).
- **preprovision hook**: `ENTRA_CLIENT_ID`, `ENTRA_APP_OBJECT_ID`, `ENTRA_API_SCOPE` (`infra/scripts/entra-app.ps1:89-91`), `APP_GATEWAY_CERT_PFX`, `APP_GATEWAY_CERT_PASSWORD` (`infra/scripts/appgw-cert.ps1`), and `GATEWAY_API_KEY` and `GATEWAY_ACK_SECRET` if empty (`infra/scripts/gateway-secrets.ps1`, `infra/scripts/gateway-secrets.sh`).
- **azd deploy**: `SERVICE_BACKEND_IMAGE_NAME` and the other image names, read by `infra/scripts/update-job-image.ps1`.
- **`fabric/scripts/setup_fabric.py`** writes nothing into the azd environment. Its JSON result lists `FABRIC_WORKSPACE_ID`, `FABRIC_MIRRORED_DATABASE_ID`, `FABRIC_SQL_ENDPOINT`, `FABRIC_SQL_ENDPOINT_ID`, `FABRIC_SQL_DATABASE`, `FABRIC_ANALYTICS_MODEL_ID`, `FABRIC_ONTOLOGY_ID` and `FABRIC_DATA_AGENT_ID` (`:122-123`) together with the three activation blocks. Exit code `0` means complete, `1` error, `3` a gate is still open (`:46`, `:86`).
- **`fabric/config.json`**, copied from [`fabric/config.sample.json`](../../../fabric/config.sample.json), configures that script: `capacityId`, `workspaceName` (default `ws-pms-pilot`), `workspaceId`, `mirroring` (`displayName` `mdb_pms_sql`, `connectionId`, `database` `pmsdb`, `schema` `pms`, `sqlServerPrincipalId`), `sourceTables`, `analyticsModelName` (`PmsAnalytics`), `ontologyName` (`PmsOntology`) and `dataAgentName` (`pms-data-agent`).
- **Internal script variables**: `KV_NAME` and `CERT_NAME` are passed by Bicep to the deployment script that creates the self-signed pilot certificate (`infra/modules/appgw-cert-bootstrap.bicep:33-37`). They are not settings.

## Tooling, evaluation and tests

| Variable | Default | Effect | Source |
|---|---|---|---|
| `PMS_API_URL` | `http://localhost:8000/api` | API base URL for the evaluation runner. | `foundry/scripts/evals.py:275` |
| `PMS_API_TOKEN` | empty | Bearer token when the target runs with `AUTH_MODE=entra`. | `foundry/scripts/evals.py:127-128` |
| `PMS_INSECURE` | unset | Skips TLS verification, for the self-signed pilot certificate. | `foundry/scripts/evals.py:134` |
| `EVAL_PRICE_IN_PER_M`, `EVAL_PRICE_OUT_PER_M`, `EVAL_PRICE_KB_QUERY` | `2.0`, `8.0`, `0.0` (USD) | Price assumptions for the cost estimate of an evaluation run: per million input tokens, per million output tokens and per knowledge-base query. Label: estimated, assumptions in code (`foundry/scripts/evals.py:284-286`, read 2026-11-24), not list prices; see [Cost model](./cost-model.md). | `foundry/scripts/evals.py:284-286` |
| `TEST_DATABASE_URL` | unset: in-memory SQLite | Runs the backend tests against SQL Server, with a fresh database per test. | `backend/tests/conftest.py:109` |
| `SQL_SETUP_SCRIPT`, `APP_IDENTITY_NAME`, `APP_IDENTITY_CLIENT_ID`, `AZURE_SQL_SERVER`, `AZURE_SQL_DATABASE` | set by Bicep | Inputs of the SQL setup job, which grants the app identity access to Azure SQL. | `backend/app/jobs/sql_setup.py:46`, `:57-60`; `infra/main.bicep:833-840` |

The backend test suite sets `AGENT_OUTPUT_LANGUAGE=de` (`backend/tests/conftest.py:21`).

## Known differences

Facts found while writing this page; proposals for fixes are tracked outside this page.

- `LITERATURE` reasoning effort: code default `low`, azd default `medium`.
- `MEDICAL_RECONCILIATION` has no azd variable, so the code default applies in Azure.
- `AGENT_REASONING_*`: the code accepts `minimal`, the Bicep parameters do not.
- `FOUNDRY_IQ_API_VERSION`: backend default `2026-10-01`, agent script default `2025-11-01-preview`.
- `AZURE_AI_CHAT_DEPLOYMENT` and `AZURE_AI_CHAT_MINI_DEPLOYMENT` are set by Bicep but not read by the backend.
- Bicep does not set `SIGNAL_PROCESSING`, `SEED_ON_STARTUP`, `PRECEDENTS_ENABLED`, `AGENT_CHAT_COMPLETIONS_MODELS`, `AGENT_OUTPUT_LANGUAGE`, `REPORT_LANGUAGE` or the gateway's `EUDAMED_SRN`; the code defaults apply.
- In Azure a non-empty `FABRIC_DATA_AGENT_CONNECTION_NAME` switches the data agent tool on, without `FABRIC_DATA_AGENT_ENABLED=true` (`infra/main.bicep:582`).
- The backend's `PUBLIC_BASE_URL` and `GATEWAY_POLL_SECONDS` and the gateway's `PUBLIC_BASE_URL` are not read by the current code.
- Gateway service name in telemetry: `pms-eudamed-gateway` in Compose, `eudamed-gateway` in Azure.
- `fabricCapacityAdmins` has no azd variable.
- Schedules: `infra/modules/fabric-schedule.bicep` implements the capacity pause schedule (`infra/main.bicep:896`) and `infra/modules/appgw-schedule.bicep` the morning start of the Application Gateway (`infra/main.bicep:970`). The [infrastructure README](../../../infra/README.md) describes both.
- Workspace role of the pause schedule identity: the comment in `infra/modules/fabric-schedule.bicep:11-12` says that `fabric/scripts` makes the identity a member of the Fabric workspace. `fabric/scripts/setup_fabric.py` grants a workspace role only to the identity of the Azure SQL server (`--grant-sql-mi-workspace-role`, `:37`, `:1405`); the [Fabric README](../../../fabric/README.md#setup-sequence), setup step 5, lists it as a manual step.

## Sources

- Regulation (EU) 2017/745 (MDR), consolidated version of 10 January 2025, Art. 15, 83, 84, 87 and 88: [EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110), accessed 2026-11-23.
- Microsoft Learn, "Work with Azure Developer CLI environment variables": [learn.microsoft.com](https://learn.microsoft.com/en-us/azure/developer/azure-developer-cli/manage-environment-variables), accessed 2026-11-24.
- Microsoft Learn, "Environment variables FAQ" (Azure Developer CLI): [learn.microsoft.com](https://learn.microsoft.com/en-us/azure/developer/azure-developer-cli/environment-variables-faq), accessed 2026-11-24.
- Docker Docs, "Merge Compose files": [docs.docker.com](https://docs.docker.com/compose/how-tos/multiple-compose-files/merge/), accessed 2026-11-24.
- Microsoft Learn, "Azure built-in roles for Privileged": [learn.microsoft.com](https://learn.microsoft.com/en-us/azure/role-based-access-control/built-in-roles/privileged), accessed 2026-11-24.
- Code and templates of this repository, branch state of 2026-11-24; file and line in each table.

## Related

- [Deployment guide](README.md): profiles L, C and F step by step; H is experimental
- [Operations](./operations.md): deadline watch, background jobs, monitoring and troubleshooting
- [`.env.example`](../../../.env.example): template for Profile L
- [Sample scenarios](../../../samples/SCENARIOS.md): synthetic signals and what they show
- [Security and compliance](../architecture/security-and-compliance.md)
- [Glossary](../../glossary.md)
- [Infrastructure README](../../../infra/README.md)
- [Fabric README](../../../fabric/README.md)
