# Installation and deployment – Cohors PMS prototype

This guide describes the **local demo** and the **Azure deployment** with `azd`/Bicep as well as the **optional
Fabric integration**. Central solution description: [README.de.md](README.de.md) (German). Detailed sources: [infra/README.md](../infra/README.md),
[fabric/README.md](../fabric/README.md), [foundry/README.md](../foundry/README.md),
[eudamed-gateway/README.md](../eudamed-gateway/README.md).

> **Notes.** All values in angle brackets (`<…>`) are placeholders. Credentials, tenant or subscription IDs do not belong
> in the repository. The pilot processes only fictional data, is not validated and is not connected to authorities in production
> (EUDAMED, HPRA and MHRA are simulated). A deployment incurs ongoing Azure costs (see
> [Costs](../infra/README.md#costs-pilot)).

## Contents

1. [Prerequisites](#1-prerequisites)
2. [Local demo](#2-local-demo)
3. [Azure deployment](#3-azure-deployment)
4. [Optional: Microsoft Fabric](#4-optional-microsoft-fabric)
5. [Configuration and switches](#5-configuration-and-switches)
6. [Operations and updates](#6-operations-and-updates)
7. [Common errors](#7-common-errors)
8. [Teardown](#8-teardown)
9. [Open points and manual steps](#9-open-points-and-manual-steps)

---

## 1. Prerequisites

### Tools

| Tool | Version | Used for |
|---|---|---|
| Docker Desktop / Docker Engine with Compose | current | Local demo (`docker-compose.yml`) |
| Python | ≥ 3.10 (images use 3.12) | Backend locally, scripts (`foundry/scripts`, `fabric/scripts`) |
| Node.js | ≥ 20 for the build, **≥ 22 for frontend tests** (Vitest/jsdom) | Frontend |
| ODBC Driver 18 for SQL Server | 18 | Only the backend without Docker against SQL Server/Azure SQL (included in the images) |
| [Azure Developer CLI (azd)](https://aka.ms/azd) | ≥ 1.10 | Provisioning and deployment |
| Azure CLI | ≥ 2.60 | Used by the hooks (Graph, `az rest`) |
| PowerShell 7 (Windows) or bash with `jq` | – | azd hooks (`infra/scripts/*.ps1|sh`) |
| [go-sqlcmd](https://learn.microsoft.com/sql/tools/sqlcmd/go-sqlcmd-utility) | current | SQL grants if SQL is publicly reachable |

Docker is **not** needed for the Azure deployment: azd builds the images remotely in ACR (`remoteBuild: true`).

### Azure and Entra ID

- Subscription with **Owner** or **Contributor + User Access Administrator** (the deployment assigns roles).
- Entra right to create app registrations (e.g. *Application Developer*). Without this right: `ENTRA_SKIP=true`; then
  the app runs with demo login (`AUTH_MODE=demo`) and is **not** suitable for real users.
- **Resource providers** registered, including `Microsoft.App`, `Microsoft.ContainerRegistry`, `Microsoft.Sql`, `Microsoft.Storage`,
  `Microsoft.KeyVault`, `Microsoft.Network`, `Microsoft.CognitiveServices`, `Microsoft.Search`, `Microsoft.OperationalInsights`,
  `Microsoft.Insights`; optionally `Microsoft.Fabric`. Check: `az provider show -n <namespace> --query registrationState`.
- **Model availability and quota** (DataZoneStandard) in the target region (default `swedencentral`):
  `gpt-6.2-astra` 50k TPM, `gpt-6.1-sol` 100k TPM, `gpt-6.1-terra` 100k TPM, `text-embedding-3-large` 50k TPM. Check e.g. with
  `az cognitiveservices usage list -l <region>` or in the Foundry portal. If a model is missing, see
  [infra/README.md → Models](../infra/README.md#models).
- Organisational policies (e.g. "no public access to Key Vault/Storage") are taken into account in the design: Key Vault,
  Storage and SQL run via private endpoints.

---

## 2. Local demo

### 2.1 Docker Compose (recommended)

From a fresh checkout. On the host, only Git, Docker with Compose and Python ≥ 3.10 are needed. `samples/inject.py` uses only
the Python standard library; `pip install` is not required for it.

```bash
git clone https://github.com/micnhs/cohors.git
cd cohors
# once: create .env with random local secrets (aborts if .env already exists)
python -c "import secrets as s; t=s.token_hex; open('.env','x').write(f'MSSQL_SA_PASSWORD=Pms-{t(12)}-Local\nGATEWAY_API_KEY={t(32)}\nGATEWAY_ACK_SECRET={t(32)}\n')"
docker compose up --build                        # first start takes a while (images, SQL Server, seed data)
# second terminal, as soon as http://localhost:8000/api/health responds:
python samples/inject.py --scenario all          # inject fictional demo signals (local, demo login, without token)
```

| Service | URL |
|---|---|
| Frontend | http://localhost:5173 (choose a demo user at the top right) |
| Backend API | http://localhost:8000/api/docs, health `GET /api/health` |
| EUDAMED gateway/simulator | http://localhost:8100, health `GET /health` |
| SQL Server 2022 (ledger tables) | `localhost:1433`, user `sa`, password from `MSSQL_SA_PASSWORD` |

- `docker-compose.yml` contains no default secrets. Mandatory values go in the `.env`, which is not checked in (template
  `.env.example`, or generated with the one-liner above); if one is missing, `docker compose` aborts with a message:
  - `MSSQL_SA_PASSWORD`: at least 8 characters with upper- and lower-case letters and digits; only letters, digits, `-` and
    `_`, because the value also appears in `DATABASE_URL`.
  - `GATEWAY_API_KEY`: key that the backend sends to the EUDAMED gateway in the header `X-API-Key`.
  - `GATEWAY_ACK_SECRET`: HMAC key with which the gateway signs its acknowledgements to the backend.
- A `sqldata` volume from an older version keeps its old SA password. In that case, run `docker compose down -v`
  once (deletes the local data).
- All ports are bound to `127.0.0.1` only and cannot be reached from other machines.
- The EUDAMED mailbox page (fault injection in the simulator) calls the simulator admin API `/sim/admin` without a key. The
  API is therefore off by default; the page then shows a hint. For demos, enter `SIM_ADMIN_ENABLED=true` in the `.env`
  and run `docker compose up -d` again.
- Locally, `AGENT_PROVIDER=mock` applies: deterministic agents without model calls, hence without costs.
- On first start, the backend creates the database `pmsdb`, the schema `pms` and the ledger tables and loads seed data.
- Behind a proxy, set `PIP_INDEX_URL` or `NPM_CONFIG_REGISTRY` in the `.env` (they are passed as build args).
- **Reset** (deletes all local data): `docker compose down -v`.

### 2.2 Backend without Docker (SQLite)

```powershell
cd backend
python -m venv .venv; .\.venv\Scripts\Activate.ps1          # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000
```

Without `DATABASE_URL`, the backend uses SQLite (`backend/data/pms.db`). The ledger is then only **emulated** via a SHA-256 hash chain in
`audit_event`; this is not an Azure SQL ledger. Gateway and frontend: see
[eudamed-gateway/README.md](../eudamed-gateway/README.md) and [frontend/README.md](../frontend/README.md). Without the gateway,
submissions fail; everything else works. With the gateway, backend and gateway need the same values for
`GATEWAY_API_KEY` and `GATEWAY_ACK_SECRET` (e.g. from the `.env`).

### 2.3 Tests and local helper commands

| Purpose | Command |
|---|---|
| Backend tests (SQLite) | `cd backend && python -m pytest tests -q` |
| Backend tests against the SQL Server ledger | `TEST_DATABASE_URL=mssql+pyodbc://sa:<pw>@sqlserver:1433/pmstest?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes`, pytest in the backend container |
| Gateway tests | `cd eudamed-gateway && python -m pytest -q` |
| Frontend | `cd frontend && npm test` (Node ≥ 22), `npm run build` |
| Run Deadline Watch once | `cd backend && python -m app.jobs.deadline_watch` |
| Regenerate the T-SQL schema | `cd backend && python -m app.db_schema > db/schema.sql` |
| Show the Foundry agents (without changes) | `python foundry/scripts/create_or_update_agents.py --dry-run` |

---

## 3. Azure deployment

### 3.1 Overview of the sequence

`azd up` = `azd provision` + `azd deploy`, with hooks from [azure.yaml](../azure.yaml):

| # | Step | Automated by | Result |
|---|---|---|---|
| 1 | Login, environment, parameters | manual | azd environment |
| 2 | TLS bootstrap certificate | `preprovision` → `infra/scripts/appgw-cert.(ps1|sh)` | self-signed PFX in the azd environment |
| 3 | Entra app registration with app roles | `preprovision` → `infra/scripts/entra-app.(ps1|sh)` | `ENTRA_CLIENT_ID`, `ENTRA_API_SCOPE`, role `Admin` for you |
| 4 | Infrastructure (network, private endpoints/DNS, ACA, SQL, Storage, Key Vault, AI Services/Foundry, Search, monitoring, managed identities) | `provision` → `infra/main.bicep` | Resource group `rg-<env>` |
| 5 | SPA redirect URI, SQL grant (only with public SQL), Content Understanding analyzers, search index `historical-signals`, knowledge sources and knowledge bases | `postprovision` → `infra/scripts/postprovision.(ps1|sh)` | App login works, retrieval set up |
| 6 | Build images and update the Container Apps | `deploy` | `backend`, `eudamed-gateway`, `frontend` |
| 7 | Set job images, start the SQL setup job (grants in the VNet), restart the backend | Backend `postdeploy` → `infra/scripts/update-job-image.(ps1|sh)` | Jobs up to date, managed identity has DB rights |
| 8 | Create/update Foundry agents | **manual**, `foundry/scripts/create_or_update_agents.py` | Agent definitions in the Foundry project |
| 9 | Smoke checks (read-only) | manual | see 3.6 |
| 10 | Assign roles, inject demo data (writing) | manual | see 3.7 |

### 3.2 Login and environment

```powershell
azd auth login
az login                                       # the hooks use the Azure CLI
az account set --subscription <subscription-id>
azd env new <env-name>                         # e.g. <name>
azd env set AZURE_LOCATION swedencentral       # optional; default
azd env set ALERT_EMAIL <ops-mail@example.com> # optional; recipient of the alerts
```

Checks before the first provisioning, separated by effect:

| Check | Command | Effect |
|---|---|---|
| Local Bicep build | `az bicep build --file infra/main.bicep --stdout > $null` | Purely local (syntax, types, linter); no Azure access. Without `--stdout` it creates `infra/main.json`. |
| Azure what-if via azd | `azd provision --preview` | Calls the ARM what-if preview (subscription scope, `targetScope = 'subscription'`); creates nothing in Azure. May prompt for missing azd environment values (e.g. subscription, region) and store them locally in `.azure/<env>/`. |
| Hook side effects | – | The hooks in [azure.yaml](../azure.yaml) **write**: `preprovision` generates the bootstrap certificate and creates or updates the Entra app registration (`az ad app create/update`, `azd env set`); `postprovision` changes Entra, Search, CU and SQL. |

On the contract of `--preview`: Microsoft Learn ([azd hooks](https://learn.microsoft.com/azure/developer/azure-developer-cli/azd-extensibility))
does not explicitly specify whether hooks run with `--preview`. In the current azd source code
([provision_graph.go](https://github.com/Azure/azure-dev/blob/main/cli/azd/internal/cmd/provision_graph.go), `provisionPreview`)
the preview runs **without hooks**. For older azd versions this has not been checked here. Therefore:

- Check `azd version`. In an external or protected tenant, do not treat `--preview` as guaranteed
  free of side effects. Whether `preprovision` starts can be seen in the output (messages from `entra-app`/`appgw-cert`).
- Before the first `azd up`, the values that only the hooks set are missing (`ENTRA_CLIENT_ID`, `APP_GATEWAY_CERT_PFX` among others). The
  preview then shows empty parameters and is only of limited significance.

### 3.3 Important parameters before `azd up`

| Parameter | Default | When to change |
|---|---|---|
| `AGENT_PROVIDER` | `foundry` | `mock` for a demo without model costs |
| `ENTRA_SKIP` | empty | `true` if no app registration may be created (demo login) |
| `ENABLE_CONTENT_UNDERSTANDING` | `true` | `false` if CU is not available in the region or not wanted (scans then go to manual review or the LLM vision fallback) |
| `EUDAMED_MODE` | `SIMULATOR` | `PLAYGROUND`/`PRODUCTION` only with your own Domibus access point (see [gateway README](../eudamed-gateway/README.md)) |
| `APP_GATEWAY_CERT_SECRET_ID` | empty | Your own TLS certificate from Key Vault |
| `ENABLE_FABRIC_CAPACITY` | `false` | Only for Fabric (section 4) |
| `SIM_ADMIN_ENABLED` | `false` | `true` only for demos with the EUDAMED mailbox page (simulator admin without key); then also set `simAdminAllowedIpRanges` |
| Bicep `enableDatabaseLedger` | `false` | `true` enables ledger for the **whole** database, **irreversibly**. Default: dedicated ledger tables. |
| Bicep `wafMode` | `Prevention` | `Detection` only for troubleshooting |
| Bicep `simAdminAllowedIpRanges` | `[]` (open) | Restrict the IP ranges for `/sim/admin*` (only relevant with `SIM_ADMIN_ENABLED=true`) |

Values are set with `azd env set <NAME> <value>`; the complete list is in [infra/README.md](../infra/README.md#important-parameters-mainparametersjson--azd-env-set).
Skipping individual hook steps: `SKIP_SQL_GRANT`, `SKIP_CU`, `SKIP_SEARCH` (each `true`).

### 3.4 Provisioning and deploying

```powershell
azd up
```

What this creates (short version, details in the [architecture overview](architecture/README.md)):

- **Network:** VNet `10.40.0.0/16` with `snet-appgw`, `snet-aca` (delegated, internal Container Apps environment), `pe`
  (private endpoints for SQL, Key Vault and Blob with private DNS zones).
- **Entry point:** Application Gateway WAF_v2 with public IP; path routing to frontend, backend and gateway.
- **Identities:** user-assigned managed identity for apps and jobs; a separate UAMI as Entra admin of the SQL server.
- **Data:** Azure SQL (serverless, Entra auth only), Storage (ZRS, no shared key) with WORM policies on `sqldbledgerdigests`
  and `evidence` – **not locked** (locking is irreversible and only intended before production use).
- **AI:** AI Services resource with Foundry project, model deployments and optionally Content Understanding; AI Search.
- **Jobs:** `caj-pms-deadline-watch` (`*/15 * * * *`), FSN retrieval (`30 5 * * *`), EUDAMED master data (`0 4 * * 1`),
  literature (`7 * * * *`), `caj-pms-sql-setup` (manual), optionally `caj-pms-hist-index-sync`.

Re-running individual hooks: `azd hooks run postprovision`.

**Only after the first `azd up` of a new environment:** set the three flags and provision again.

```powershell
azd env set SERVICE_BACKEND_RESOURCE_EXISTS true
azd env set SERVICE_EUDAMED_GATEWAY_RESOURCE_EXISTS true
azd env set SERVICE_FRONTEND_RESOURCE_EXISTS true
azd provision
```

On the first run the flags are `false` because the Container Apps don't exist yet. `infra/main.bicep` then creates them
with the placeholder image, target port 80 and without probes; `deploy` only replaces the image. In two new installations
(report of 2026-11-25) the backend (port 8000) did not start without the second run (`ActivationFailed`), and the
Application Gateway showed the placeholder page. The second `azd provision` sets target ports and probes and keeps the
deployed images.

### 3.5 SQL rights, Search/Knowledge, Foundry agents

- **SQL:** The default is private SQL. The backend `postdeploy` hook starts `caj-pms-sql-setup` in the VNet, creates the managed
  identity as a contained user (`backend/db/grants.sql`) and restarts the backend. The schema `pms` and the ledger tables
  are created by the backend at start-up. Check: job execution in the Container Apps jobs successful, `/api/health` reports the database.
- **AI Search / Foundry IQ:** `postprovision` creates `historical-signals`, the knowledge sources and the knowledge bases
  `kb-pms-regulatory` / `kb-pms-product` (definitions in `infra/search/`). The agents only use Foundry IQ tools with
  `FOUNDRY_IQ_TOOLS_ENABLED=true`.
- **Foundry agents** (manual, after the deployment):

  ```powershell
  azd env get-values                       # copy AZURE_AI_PROJECT_ENDPOINT
  $env:AZURE_AI_PROJECT_ENDPOINT = "<project-endpoint>"
  python foundry/scripts/create_or_update_agents.py --dry-run
  python foundry/scripts/create_or_update_agents.py        # optional: --agent medical_assessment
  ```

  The account needs a role in the Foundry project with write rights on agents (e.g. *Azure AI User* or *Foundry Project
  Contributor*, depending on the tenant configuration).

### 3.6 Smoke checks (read-only)

```powershell
$app = azd env get-value APP_URL
curl.exe -k "$app/api/health"                 # -k only with the self-signed bootstrap certificate
```

The gateway has its health endpoint `/health` only internally; its state is shown in the backend health of the Application Gateway
(Portal → Application Gateway → *Backend health*, probe `/health`).

1. Open `APP_URL` in the browser (certificate warning expected with the bootstrap certificate) and sign in with Entra. Without an assigned
   app role only the sign-in can be checked (for roles see 3.7).
2. Container Apps jobs: the last execution of `caj-pms-deadline-watch` and `caj-pms-sql-setup` succeeded.
3. App Insights / workbook "PMS Operations": spans `invoke_agent <name>` only appear after the first case (see 3.7).

### 3.7 Administrative steps and demo data (writing)

These steps **change** Entra or the case data and are deliberately separated from the smoke checks.

1. **Assign roles (Entra, writing):** Enterprise application `pms-pilot-<env>` → *Users and groups* → `MedicalReviewer`,
   `RAReviewer`, `PRRC`, `Auditor` to **different** people (four-eyes principle). The backend also knows the role
   `QA` (learning loop); `infra/scripts/entra-app.*` creates it like the other roles from `entra-app-roles.json`. If
   needed, assign it here as well.
2. **Inject demo signals (case data, writing):** fictional data. With `AGENT_PROVIDER=foundry` this triggers model calls and
   thus costs. The cases and audit events created remain in the ledger tables.

   ```powershell
   python samples/inject.py --scenario all --base-url "$app/api" --token <entra-access-token> --insecure --timeout 180
   ```

---

## 4. Optional: Microsoft Fabric

Fabric is **optional and off by default**. Azure SQL remains the leading system; Fabric receives a read-only copy via mirroring.
There are **no notebooks** and no export/batch path. Background: [AI agents → Fabric](ai-agents-tasks-methods-data-basis.md#35-microsoft-fabric-ontology-semantic-model-data-agent-optional),
[fabric/README.md](../fabric/README.md), [fabric/mirroring/README.md](../fabric/mirroring/README.md).

> **This guide describes an activation, not a proven end-to-end operation.** In this pilot, Fabric
> is not activated live. Whether mirroring, model, ontology and data agent work together is only proven by the evidence in
> 4.1.

### 4.1 Before activation: code state and evidence (go/no-go)

This state of the documentation is based on the integration state of 2026-11-23. Since the state of 2026-11-22, the Fabric corrections B1–B6 have been
**committed and included in this checkout**: the checked preconditions (gates, exit code 3) in
`fabric/scripts/setup_fabric.py`, the freshness per table, the optional mirror heartbeat (`backend/app/jobs/mirror_heartbeat.py`)
and the data agent sources for the `pms_ontology` views. They are backed by local tests, but **not proven live**.

Only activate Fabric when all points are met and documented:

| # | Prerequisite | Verifiable evidence |
|---|---|---|
| 1 | Integrated, committed code state with B1–B6 (state of 2026-11-22 or newer) | Commit hash; `setup_fabric.py --help` lists `--sql-mi-item-permission-confirmed` and `--verify-ontology-context` |
| 2 | Tenant settings and F capacity (4.2); operating hours on working days (6.1) | Screenshot/export from the admin portal; capacity active |
| 3 | VNet data gateway and connection "Azure SQL Database" (manual) | `connectionId` in `fabric/config.json`; connection test in the portal green |
| 4 | **Replication rights:** system-assigned identity of the SQL server (`AZURE_SQL_SERVER_PRINCIPAL_ID` → `mirroring.sqlServerPrincipalId`) with Read and Write on the mirrored database; database user of the connection principal as described in [fabric/mirroring/README.md](../fabric/mirroring/README.md) | Gate `sql-mi-permission` passed; logged grants |
| 5 | Mirroring runs, every table in `sourceTables` is `Replicating` | Gates `start-mirroring` and `table-status` passed |
| 6 | **Ontology added manually in the portal as a source of the data agent** and published | Gate `ontology-context` passed (`--verify-ontology-context FILE`); exit 0 |
| 7 | Consistency and freshness | `python -m app.jobs.fabric_consistency` with exit 0; freshness status `current` |
| 8 | Sizing of F2 + gateway | Capacity metrics under load; until then **not** proven |

Only then set the flags (4.3, step 5). If any evidence is missing, Fabric stays **off**.

### 4.2 Prerequisites

- Fabric **tenant settings** (admin portal): *Users can create Fabric items*, *Mirrored Azure SQL Database*,
  *Ontology item (preview)*, *Data agent*, *Copilot and Azure OpenAI Service*, *Service principals can use Fabric APIs*.
- A paid F capacity (F2+) in the same region as Azure SQL. **Preview dependencies:** Ontology (Fabric IQ) and
  parts of the data agent are in preview.
- `az login` with an account that is workspace admin; Python ≥ 3.10.

### 4.3 Steps

Only with the integrated code state from 4.1 (point 1). The sequence puts rights and ontology binding **before** the flags.

```powershell
# 1. Configuration
Copy-Item fabric/config.sample.json fabric/config.json     # copy the values from `azd env get-values`
#    azd output AZURE_SQL_SERVER_PRINCIPAL_ID (identity of the SQL server) -> mirroring.sqlServerPrincipalId

# 2. Capacity F2 and gateway subnet; the schedule for the weekend pause comes along (ENABLE_FABRIC_SCHEDULE, default true: 6.1)
azd env set ENABLE_FABRIC_CAPACITY true
azd env set FABRIC_GATEWAY_SUBNET_PREFIX 10.40.6.0/27
azd provision

# 3. MANUAL in the Fabric portal: create a VNet data gateway on the gateway subnet, then a connection
#    "Azure SQL Database" via this gateway; enter the connectionId in fabric/config.json.
#    MANUAL: create and document the database user of the connection principal as described in fabric/mirroring/README.md.

# 4. Setup: workspace, mirroring, SQL views, semantic model, ontology, Data Agent.
#    Exit 0 = complete, 1 = error, 3 = gate open (output "gate" names the manual action); fix it, run again.
python -m venv .venv-fabric; .venv-fabric/Scripts/pip install -r fabric/scripts/requirements.txt
.venv-fabric/Scripts/python fabric/scripts/setup_fabric.py --config fabric/config.json   # --wait-seconds 900 --poll-interval 15
#    Gates in this order:
#    a) sql-mi-permission: Portal -> mirrored DB -> Manage permissions -> SQL server identity with Read and Write,
#       then again with --sql-mi-item-permission-confirmed. Alternatively --grant-sql-mi-workspace-role
#       (workspace role Contributor; broader rights, decide deliberately). Only then does mirroring start.
#    b) workspace, start-mirroring, table-status, sql-endpoint: not finished within --wait-seconds.
#       If mirroring is "Paused" (e.g. after a capacity pause), the script aborts: resume it in the portal.
#    c) ontology-context: Data Agent -> Sources -> Add an ontology -> PmsOntology; keep the source Mirrored DB,
#       select all PmsAnalytics tables, Publish; on PmsOntology "Download ontology context", then again with
#       --verify-ontology-context <file>.

# 5. Only now: copy the IDs and set the flags (values from "activation" in the script output)
azd env set FABRIC_WORKSPACE_ID <workspace-id>
azd env set FABRIC_MIRRORED_DATABASE_ID <mirrored-db-id>
azd env set FABRIC_SQL_ENDPOINT <sql-endpoint>
azd env set FABRIC_SQL_DATABASE mdb_pms_sql
azd env set FABRIC_DATA_AGENT_ID <data-agent-id>
azd env set FABRIC_DATA_AGENT_ENDPOINT <published-agent-url>
#    optional: FABRIC_DATA_AGENT_CLIENT_ID (app registration for background runs, metrics only)
#    FABRIC_HEARTBEAT_SECONDS stays 0 until the freshness SLO and gateway load are settled (see 4.4)
azd env set FABRIC_ANALYTICS_ENABLED true
azd env set FABRIC_DATA_AGENT_ENABLED true
azd provision; azd deploy backend
python foundry/scripts/create_or_update_agents.py

# 6. Check consistency (exit 0 = identical, 1 = deviation, 2 = not conclusive because of mirror lag)
az containerapp exec -n <backend-app> -g <resource-group> --command "python -m app.jobs.fabric_consistency"
```

If step 6 fails or the freshness does not stay `current`, the backend keeps computing on Azure SQL
(`sql_fallback`). To switch off, set the two flags back to `false` and redeploy the backend.

### 4.4 Limits and evidence

- **Manual portal steps:** VNet data gateway and connection (4.3, step 3), item rights of the SQL server identity
  (gate `sql-mi-permission`) and the ontology as a **source of the data agent** (gate `ontology-context`). The setup connects the semantic model and
  the `pms_ontology` views.
- **Freshness:** A running capacity does not guarantee fresh data. Per table, the backend compares watermarks of source and
  mirror and, on lag or error, computes on Azure SQL (`calc_source = sql_fallback`). After every capacity pause the
  replication must start again, automatically via the resume run or in the portal (6.1).
- **Heartbeat:** `FABRIC_HEARTBEAT_SECONDS` (infra parameter `fabricHeartbeatSeconds`, default `0` = off) and
  `FABRIC_REPORT_STALE_SECONDS` (`fabricReportStaleSeconds`, default 300). Without a heartbeat the freshness indicator shows
  `unverified`. Every beat is a replicated change via the gateway; interval and tolerance have not been decided yet.
- **Direct Lake vs. DirectQuery:** Mirrored tables via Direct Lake; over SQL views the model falls back to DirectQuery.
  The ontology is virtual, not a materialised graph.
- **Capacity/costs:** F2 is the default and stays so. Whether F2 together with the VNet data gateway is sufficient is **not proven
  live**. F2 list prices are pure capacity costs and not a total budget (working-day operation: 6.1).
- **Data protection:** The Fabric data agent stores conversation histories (up to 28 days unless deleted); add this to the
  data register.

---

## 5. Configuration and switches

Bicep sets the container environment variables from the azd environment. Most important switches:

| Variable | Default (Azure) | Effect |
|---|---|---|
| `AGENT_PROVIDER` | `foundry` (locally `mock`) | Foundry agents or deterministic mock |
| `AGENT_MODEL_<NAME>` / `AGENT_REASONING_<NAME>` | see [Architecture → AI agents](architecture/README.md#ai-agents--hosting-model-tools-identity) | Model deployment and reasoning effort per agent; the deployment must exist |
| `MEDICAL_VERIFIER_ENABLED` | `true` | Independent medical second opinion |
| `EXTRACTION_MODE` | `auto` | `llm`, `cu` or `auto` (CU only for scans/images) |
| `ENABLE_CONTENT_UNDERSTANDING` / `CU_ENABLED` | `true` | Set up/use Content Understanding |
| `FOUNDRY_IQ_TOOLS_ENABLED`, `FOUNDRY_IQ_RETRIEVAL` | `false`, `auto` | Foundry IQ retrieval as an audited agent tool |
| `HISTORICAL_INDEX_LIVE_ENABLED` | `false` | Live maintenance of `historical-signals` plus sync job |
| `FIND_SIMILAR_BACKEND` | `sql` | Candidates for the similarity search from SQL or the live index |
| `FABRIC_ANALYTICS_ENABLED`, `FABRIC_DATA_AGENT_ENABLED` | `false` | Fabric metrics or data agent tool respectively (only Correlation/Risk) |
| `FABRIC_HEARTBEAT_SECONDS`, `FABRIC_REPORT_STALE_SECONDS` | `0` (off), `300` | Mirror heartbeat interval and tolerance; infra parameters `fabricHeartbeatSeconds`, `fabricReportStaleSeconds` |
| `EUDAMED_MODE` | `SIMULATOR` | `PLAYGROUND`/`PRODUCTION` only with a Domibus access point |
| `SIM_ADMIN_ENABLED` | `false` | Simulator admin `/sim/admin` of the gateway (EUDAMED mailbox page, without key); `true` only for demos |
| `AGENT_OUTPUT_LANGUAGE`, `REPORT_LANGUAGE` | `en` | Language of the agent outputs or reports respectively (`en`/`de`) |
| `AUTH_MODE` | `entra` (empty `ENTRA_CLIENT_ID` → `demo`) | Authentication |

Further variables (endpoints, container names, cron expressions): [infra/README.md → Environment variables](../infra/README.md#environment-variables-per-container-contract-with-workstreams-ac).

---

## 6. Operations and updates

| Task | Procedure |
|---|---|
| Code update | `azd deploy` (all) or `azd deploy backend`; the postdeploy hook updates the job images |
| Infrastructure change | Check `azd provision --preview` (for effect and hooks see 3.2), then `azd provision` |
| Prompt/agent change | Change the prompt in `foundry/agents/` or `backend/app/agents/prompts/`, run the evals, then `create_or_update_agents.py`. Every change to model, prompt or tool is a **change in terms of validation**. |
| Model change | Add the deployment in `infra/modules/ai-foundry.bicep`, set `AGENT_MODEL_<NAME>`, evals, `azd provision` |
| Rule set | Change the rule packs in `backend/app/rules/packs/` with versioning, tests, deploy |
| Verify the ledger | Role `Auditor`: `GET /api/audit/verify` (on Azure SQL `sp_verify_database_ledger` with the digests in Storage) |
| Monitoring | Workbook "PMS Operations", alerts (deadline ≥ 90 %, gateway and agent errors) |

**Do not use as an upgrade path:** `docker compose down -v`, `azd down`, deleting `backend/data/` or manually
emptying tables. These are reset commands with data loss.

### 6.1 Fabric working-day operation (pause at the weekend)

**Decision (2026-11-23):** The capacity stays F2. As a cost measure of the pilot, the Fabric capacity is paused at the weekend,
default window **Fri 20:00 to Mon 06:00 (Europe/Berlin)**, around 58 hours. A production system does not need this pause.

**What pauses and what does not:**

| Keeps running (Azure SQL, Container Apps) | Paused (Fabric only) |
|---|---|
| Case intake, assessment, reviews, reports, gateway | Mirroring, SQL analytics endpoint, semantic model, ontology, data agent |
| Deadline Watch and all reporting deadlines. MDR deadlines count **calendar days**, so they also run at the weekend. | Tool `query_pms_analytics`; Fabric metrics (the backend computes on Azure SQL, `sql_fallback`) |

Deadlines and case processing **never** depend on Fabric.

**Implementation:** `infra/modules/fabric-schedule.bicep` (switch `ENABLE_FABRIC_SCHEDULE`, default `true`) creates two Logic Apps.
They pause the capacity at **Fri 20:00** and resume it at **Mon–Fri 06:00** (Europe/Berlin), only if it is paused.
`FABRIC_PAUSE_MODE=nightly` additionally pauses Mon–Fri 20:00 (default `weekend`). Procedure and rights:
[infra/README.md](../infra/README.md#fabric-after-the-infrastructure-deployment). Without a schedule (`ENABLE_FABRIC_SCHEDULE=false`)
or if a run fails, manually ([Microsoft Learn: Pause and resume](https://learn.microsoft.com/fabric/enterprise/pause-resume)):

```powershell
# Friday 20:00 – pause the capacity (portal: Fabric capacity -> Pause; or CLI extension microsoft-fabric, preview)
az fabric capacity suspend --resource-group <resource-group> --capacity-name <capacity-name>

# Monday 06:00 – resume
az fabric capacity resume --resource-group <resource-group> --capacity-name <capacity-name>
```

**After resuming (Monday, mandatory):**

1. Check the replication. If `FABRIC_WORKSPACE_ID` and `FABRIC_MIRRORED_DATABASE_ID` are set and the identity of the Logic Apps has
   the workspace role Contributor, the resume run starts the mirroring itself (`startMirroring`). Otherwise the mirrored
   database is **Paused** after a capacity pause: open it in the Fabric portal and select **Resume replication**
   ([Microsoft Learn](https://learn.microsoft.com/fabric/mirroring/troubleshooting#changes-to-fabric-capacity)).
   `setup_fabric.py` deliberately does not resume a paused replication itself.
2. Wait until all tables are `Replicating` again and the freshness per table reports `current`. Until then the
   backend computes on Azure SQL; this is intended.
3. Optionally `python -m app.jobs.fabric_consistency` (exit 0; exit 2 means "retry later").

**Consequences and risks:**

- **Transaction log:** During the pause, Azure SQL cannot truncate the log for the mirroring; it grows. After a
  long pause, a **reinitialisation (reseed)** can become necessary ([Microsoft Learn](https://learn.microsoft.com/fabric/mirroring/troubleshooting#changes-to-fabric-capacity)).
  On Mondays, check the log usage and the replication status.
- **Costs:** The capacity price is not charged during the pause; **OneLake storage is still charged**
  ([Mirroring overview](https://learn.microsoft.com/fabric/mirroring/overview)). When pausing, smoothed
  overages are billed immediately. Rough estimate: around 58 of 168 weekly hours drop out, so the capacity costs fall
  by about a third compared with 24/7. This is an estimate, not a budget.
- **No weekend access** to data agent, Power BI and Fabric metrics. Case work at the weekend uses the SQL computation.
- **Failed resume** on Monday (resume run or mirroring): Fabric metrics stay on `sql_fallback`.
  Check the run history of the Logic Apps; provide for an alert/checklist.

---

## 7. Common errors

| Symptom | Cause / solution |
|---|---|
| `preprovision` fails at the app registration | Missing Entra rights → request the rights or `azd env set ENTRA_SKIP true` (demo only) |
| Deployment fails at the model deployments | Quota/region → check the quota, another region or a model fallback (see [infra/README.md](../infra/README.md#models)) |
| Browser warning when opening the app | Self-signed bootstrap certificate → own certificate via `APP_GATEWAY_CERT_SECRET_ID` |
| Login loop / AADSTS50011 | Redirect URI missing → `azd hooks run postprovision` |
| 403 in the app | User has no app role → assign one in the Enterprise application |
| Backend reports DB login errors | SQL setup job has not run → start the job `caj-pms-sql-setup` manually, restart the backend revision |
| Cases end up in `AI_FAILED` | Foundry endpoint, model deployment or agent definition missing → `create_or_update_agents.py`, check App Insights. The case receives a provisional 10-day deadline (implementation, open compliance checkpoint, see [Fail-safe and re-run](architecture/agent-orchestration.md#fail-safe-and-re-run)) and can be assessed manually. |
| Scans are not extracted | CU disabled or analyzers missing → `ENABLE_CONTENT_UNDERSTANDING`, `azd hooks run postprovision` |
| Connector jobs deliver nothing | Egress to external sources blocked → allow the FQDNs listed in the [connectors document](connectors-fsn-eudamed-literature.md) |
| Fabric metrics show `sql_fallback` | Mirror delayed or error → check the mirroring status; the fallback is intended behaviour |
| Mirrored database is *Paused*, `setup_fabric.py` aborts | Capacity was paused (weekend) → **Resume replication** in the portal (6.1) |
| `postprovision` aborts with a timeout of `AzureCliCredential` | Azure CLI does not answer within 10 seconds → set `AZURE_TOKEN_CREDENTIALS=AzureDeveloperCliCredential` for this run only, then `azd hooks run postprovision`; `DefaultAzureCredential` then uses only the azd login (prerequisite and commands below the table) |

**`AZURE_TOKEN_CREDENTIALS` for a single run:** named values such as `AzureDeveloperCliCredential` require azure-identity
1.24.0 or later in `.venv-infra`. `infra/scripts/requirements.txt` only requires 1.19.0 or later, so pip does not upgrade an
existing `.venv-infra`; upgrade it from the repository root. Set the variable only in the shell for the affected run and remove
it afterwards; a value set with `azd env set` would stay in the azd environment and apply to every later hook run.

```powershell
.\.venv-infra\Scripts\python -m pip install --upgrade "azure-identity>=1.24.0"
$env:AZURE_TOKEN_CREDENTIALS = "AzureDeveloperCliCredential"
azd hooks run postprovision
Remove-Item Env:AZURE_TOKEN_CREDENTIALS
```

```bash
.venv-infra/bin/python -m pip install --upgrade "azure-identity>=1.24.0"
AZURE_TOKEN_CREDENTIALS=AzureDeveloperCliCredential azd hooks run postprovision   # applies to this command only
```

Possible pitfall (not verified): with `AZURE_SQL_PUBLIC_ACCESS=true`, the hook also applies the SQL permissions with go-sqlcmd
(`--authentication-method ActiveDirectoryDefault`); go-sqlcmd may not accept the value. The hook steps can be skipped
individually ([section 3.3](#33-important-parameters-before-azd-up)), so the SQL step can run separately without the variable.

---

## 8. Teardown

```powershell
azd down --purge
```

> **Warning:** Deletes the resource group with all data (SQL, blobs, ledger digests, logs). `--purge` also permanently removes
> soft-deleted Key Vaults and AI resources. Blobs under a **locked** WORM policy cannot be deleted until the
> retention period expires (in the pilot the policy is not locked). The Fabric capacity incurs costs until it is
> deleted or paused; the workspace and Fabric items are **not** removed by `azd down`. The Entra app registration
> also remains and has to be deleted manually if required.

---

## 9. Open points and manual steps

| Item | Status |
|---|---|
| Create the Foundry agents | manually after the deployment (`create_or_update_agents.py`) |
| Assign app roles to people | manually (Entra) |
| App role `QA` | created by `infra/scripts/entra-app.*` like the other five roles (`entra-app-roles.json`); assignment manual |
| Fabric: VNet data gateway, connection, ontology as data agent source | manually in the portal |
| Fabric corrections B1–B6 (ontology connection, freshness per table, SQL identity rights, among others) | committed (state of 2026-11-22), tested locally, **not proven live** |
| Fabric weekend pause (cost measure of the pilot) | implemented in `infra/modules/fabric-schedule.bicep` (two Logic Apps, default `weekend`, optionally `nightly`); manual only without a schedule (6.1) |
| Planned PLM/ERP extension | Concept: [fabric-access-layer-plm-erp.md](fabric-access-layer-plm-erp.md); not deployed |
| F2 + VNet data gateway sizing | not proven live |
| Lock WORM policies, production retention, second region | not implemented (Phase 2) |
| Private endpoints for AI Services, Search, ACR; egress firewall | not implemented (Phase 2) |
| EUDAMED `PLAYGROUND`/`PRODUCTION` | own Domibus access point and Playground tests needed; not implemented |
| CI/CD pipeline | not implemented (`azd pipeline config` as a starting point) |
