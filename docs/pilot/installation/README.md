# Deployment guide

> **Phase:** Pilot installation (as built) · **Status:** Implemented · **As of:** 2026-11-28

**What this page answers**

- How do I run Cohors on one machine (Profile L), and how do I know that it works?
- Which rights, quotas and policies does an Azure deployment (Profile C) need, and in which order do the steps run?
- How do I switch on the Fabric add-on (Profile F) in three gated blocks, and when does it stay off?
- How do I remove a deployment without losing PMS records?

**PMS relation.** *Process step:* setting up, changing and removing the platform on which the post-market surveillance (PMS) process runs. *Obligation:* the manufacturer "shall implement and keep up to date the post-market surveillance system in accordance with Article 83" (MDR Art. 10(10)), that is "plan, establish, document, implement, maintain and update a post-market surveillance system" (Art. 83(1)). The technical documentation includes the elements of Annexes II and III (Art. 10(4)), and Annex III is the PMS documentation. It must stay available after the platform is gone: "In the case of implantable devices, the period shall be at least 15 years after the last device has been placed on the market." (Art. 10(8)). *Role:* the platform team deploys, changes and removes the platform. QA releases a deployment before PMS use and decides which records are exported before removal; the person responsible for regulatory compliance (PRRC, Art. 15) is informed. Steps marked ⚑ are controlled changes. Legal source: Regulation (EU) 2017/745, consolidated version of 10 January 2025, [EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110), accessed 2026-11-23.

> Cohors is a prototype, not a medical device. It is not validated under ISO 13485 or IEC 62304, it is not legal advice, and it ships with synthetic data only. The manufacturer in all samples, Example Cardio-Ortho Ltd (SRN `IE-MF-000012345`), is fictional.

## How to read this page

### Profiles and evidence

| Profile | What runs | Evidence |
|---|---|---|
| [L: local stack](#profile-l-local-stack) | Four containers on one machine with Docker Compose: SQL Server, the backend with mock agents, the EUDAMED gateway with its simulator, the web app. No Azure account. | Measured on 2026-11-24, see [Reference run](#reference-run) |
| [C: Azure core](#profile-c-azure-core) | The same services in Azure Container Apps behind an Application Gateway with WAF, with Azure SQL, Foundry models and agents, Azure AI Search and Entra ID sign-in | Pilot deployment in one Azure tenant, recorded in [Test results](../../evaluation/test-results.md#54-deployments-to-azure); a deployment into another tenant is open |
| [F: Fabric add-on](#profile-f-fabric-add-on) | Profile C plus a Fabric capacity, mirroring of Azure SQL into OneLake, analytics views, a semantic model, an ontology and a data agent for trend analysis | Unit tests `backend/tests/test_fabric_setup.py`, `backend/tests/test_fabric_consistency.py` and `backend/tests/test_fabric_weekday_schedule.py`; live checks of the analytics path and the consistency check on the pilot deployment, recorded in [Test results](../../evaluation/test-results.md#52-analytics-path-on-the-deployed-pilot); the data agent proof is PENDING |
| [H: hybrid, experimental](#profile-h-hybrid-experimental) | The local stack calling Azure AI services | Untested |

```mermaid
flowchart TD
  start(["Goal: run Cohors"]) --> q1{"Azure subscription<br/>to deploy into?"}
  q1 -- "no, or just exploring" --> L["Profile L<br/>local stack"]
  L --> demo["Inject scenarios,<br/>review cases"]
  L -.-> H["Profile H<br/>experimental"]
  q1 -- "yes" --> pre["Run preflight.py<br/>(read-only)"]
  pre --> q2{"Any red result?"}
  q2 -- "yes" --> fix["Fix role, quota,<br/>provider or Entra"]
  fix --> pre
  q2 -- "no" --> C["Profile C<br/>Azure core: azd up"]
  C --> q3{"Trend analytics<br/>in Fabric needed?"}
  q3 -- "yes" --> F["Profile F<br/>Fabric add-on"]
  q3 -- "no" --> run["Verify and operate"]
  F --> run
```

Diagram source: [`docs/diagrams/deployment-profiles.mmd`](../../diagrams/deployment-profiles.mmd).

### Conventions

- Commands are for PowerShell 7 and run from the repository root; bash variants follow where they differ. On macOS and Linux use `python3` and `curl`; on Windows use `curl.exe`.
- Placeholders in angle brackets, such as `<SUBSCRIPTION_ID>`, `<TENANT_ID>`, `<ENV_NAME>` and `<APP_HOSTNAME>`, stand for your values. `<token>` is the resource-name suffix that the templates generate (`infra/main.bicep:277`).
- Credentials, tenant IDs and subscription IDs don't belong in the repository. `.gitignore` excludes `.env` and `.env.*` except `.env.example` (`.gitignore:18-20`) and the azd environments in `.azure/` (`:27`), but not `fabric/config.json` ([F2](#f2-create-the-gateway-and-connection)).
- ⚑ marks a step or setting that changes PMS behaviour. Treat it as a controlled change: QA approves it and the PRRC is informed.
- Numbers from code or templates are configuration values with file and line; measured values say measured with date and source. PENDING marks a value that waits for a planned deployment or proof; open marks a check that is not planned before publication. Both terms mean the same as in [Test results](../../evaluation/test-results.md#how-to-read-this-page).
- File and line references were read on 2026-11-24; references in content merged from the former installation guide were read on 2026-11-28. A bare `:N` refers to the file named last before it in the same table row, paragraph or list item, or in the column header.
- Every setting is described in the [Configuration reference](./configuration-reference.md); this page names only the settings a step needs.

## Quickstart

Profile L in five commands, on an x86-64 machine with Docker, Git and Python 3.10 or later:

```shell
git clone https://github.com/micnhs/cohors.git cohors
cd cohors
python -c "import secrets as s; t=s.token_hex; open('.env','x').write(f'MSSQL_SA_PASSWORD=Pms-{t(12)}-Local\nGATEWAY_API_KEY={t(32)}\nGATEWAY_ACK_SECRET={t(32)}\n')"
docker compose up --build --detach --wait
python samples/inject.py --scenario all
```

Then open http://localhost:5173 and choose a demo user in the header selector. The third command writes `.env` with the SQL Server password and the two EUDAMED gateway secrets and stops if `.env` already exists; use `python3` on macOS/Linux.

## Profile L: local stack

Profile L runs the four services of `docker-compose.yml` on one machine: SQL Server 2022 (`sqlserver`), the backend API (`backend`), the EUDAMED gateway with its simulator (`eudamed-gateway`) and the web app (`frontend`). The agents run in mock mode (`AGENT_PROVIDER` defaults to `mock`, `docker-compose.yml:36`), reports go to the built-in EUDAMED simulator (`EUDAMED_MODE: SIMULATOR`, `:58`), and users sign in through a demo header (`AUTH_MODE: demo`, `:35`). The stack is for exploring the PMS workflow with synthetic signals, not for real complaints or vigilance data.

### Prerequisites for Profile L

| Need | Detail | Source |
|---|---|---|
| CPU | x86-64. "SQL Server container images are supported only on Linux hosts running on Intel and AMD x86-64 CPUs. Emulation or translation environments (for example, Rosetta 2, Prism, or QEMU) aren't tested or supported." | Microsoft Learn, see [Sources](#sources); image in `docker-compose.yml:12` |
| Docker | Docker Desktop or Docker Engine with Compose v2; Compose 2.24.4 or later only for [Run on other ports](#run-on-other-ports) | `scripts/preflight.py:58-65` |
| Memory | about 1.2 GiB for the running stack, measured 2026-11-24 ([Reference run](#reference-run)) | |
| Free ports | 5173 web app, 8000 backend, 8100 gateway, 1433 SQL Server, bound to `127.0.0.1` | `docker-compose.yml:80`, `:47`, `:65`, `:17` |
| Python | 3.10 or later. `samples/inject.py` and `scripts/preflight.py` use only the standard library, so no `pip install` is needed. | imports of both files |
| Git | to clone the repository | |
| Network | The build pulls base images from Docker Hub and the Microsoft Container Registry, Python packages from PyPI, npm packages from the npm registry and the ODBC driver from packages.microsoft.com. Behind a firewall, point `PIP_INDEX_URL` and `NPM_CONFIG_REGISTRY` in `.env` to a reachable mirror. | `backend/Dockerfile:5-12`; `.env.example:70-72` |

Optional: check the machine with the read-only preflight. For Profile L it checks Python, Git, the CPU architecture, Docker, Compose, the four ports and whether the registries can be reached, and prints GREEN, YELLOW or RED with a fix per check (`scripts/preflight.py:1095-1109`).

```powershell
python scripts/preflight.py --profile L
```

Required: create `.env` in the repository root with `MSSQL_SA_PASSWORD`, `GATEWAY_API_KEY` and `GATEWAY_ACK_SECRET`; without them Compose stops (`docker-compose.yml:8`, `:41-42`, `:60-61`). The same file can set package mirrors or a project name. The third Quickstart command writes all three values. Alternatively, copy the template and fill them in:

```powershell
Copy-Item .env.example .env   # bash: cp .env.example .env
```

Set all three before the first start. For the password: "The sqldata volume keeps the first password. After a change run `docker compose down -v`, which deletes all local data." (`.env.example:54-59`). For `GATEWAY_API_KEY` and `GATEWAY_ACK_SECRET` use two different random values of at least 32 characters; Compose passes each to the backend and the EUDAMED gateway (`docker-compose.yml:41-42`, `:60-61`). Of the application settings, `.env` sets only those listed under [Local stack](./configuration-reference.md#local-stack-profile-l), such as `SIM_ADMIN_ENABLED` for the [EUDAMED mailbox page](#eudamed-mailbox-page-for-demos); all others go into a Compose override file (`.env.example:86-94`).

### Start the stack

```powershell
docker compose up --build --detach --wait
```

- `--build` builds the images of `backend`, `eudamed-gateway` and `frontend` from source. They are named `<project>-<service>`, by default `pms-pilot-backend`, `pms-pilot-eudamed-gateway` and `pms-pilot-frontend`.
- "With `--wait`, the command exits once the services are running or healthy, and leaves them running." All four services have a health check: SQL Server in `docker-compose.yml:19-24`, the others in their Dockerfiles (`backend/Dockerfile:26`, `eudamed-gateway/Dockerfile:26`, `frontend/Dockerfile:27`).
- The backend starts when SQL Server is healthy (`docker-compose.yml:30-31`), the gateway after the backend (`:54`), the web app after both (`:72`).
- The project name is `pms-pilot` (`docker-compose.yml:6`). `-p` overrides it, then `COMPOSE_PROJECT_NAME`, then `name:` in the file. If you use `-p`, pass the same name to every later command.
- On the first start the backend creates the database `pmsdb` (`docker-compose.yml:38`), the schema `pms` and its ledger tables (`backend/app/database.py:154-164`, `:192-195`). It creates a database only outside Azure (`:178-179`); in Azure the template creates it.
- ⚑ At start the backend loads synthetic sample data (`SEED_ON_STARTUP`, default `true`, [Configuration reference](./configuration-reference.md#backend-runtime-identity-and-storage)).

### Check that it works

| Check | Command or address | Expected |
|---|---|---|
| Four healthy services | `docker compose ps` | `sqlserver`, `backend`, `eudamed-gateway` and `frontend` with status `healthy` |
| Backend health | `curl.exe http://localhost:8000/api/health` | `"status":"ok"`, `"databaseOk":true`, `"appEnv":"local"`, `"agentProvider":"mock"`, `"authMode":"demo"` (`backend/app/api.py:70-80`) |
| API description | http://localhost:8000/api/docs | OpenAPI page (`backend/app/main.py:130`) |
| Gateway health | `curl.exe http://localhost:8100/health` | HTTP 200 (`eudamed-gateway/Dockerfile:26-27`) |
| EUDAMED gateway key check | `curl.exe -i http://localhost:8100/gateway/submissions` | HTTP 401 with `WWW-Authenticate: ApiKey` (`eudamed-gateway/app/security.py:33-38`) |
| First cases | `python samples/inject.py --scenario all` | 21 signals sent; 20 processed and 1 duplicate (S11 repeats S02), measured 2026-11-24; see [Output of inject.py](../../../samples/SCENARIOS.md#output-of-injectpy) |
| Web app | http://localhost:5173 | After choosing a demo user, the injected signals appear as cases |

`inject.py` sends to `http://localhost:8000/api` as demo user `dr.mueller` by default (`samples/inject.py:132-150`). The scenarios and what each one shows are described in [Sample scenarios](../../../samples/SCENARIOS.md).

### Reference run

Measured on 2026-11-24 on an x86-64 Windows workstation with Docker Desktop: a fresh `git clone` of the working branch from a local repository into an empty folder, then the Quickstart commands of that day with the project name `cohors-cleanroom` (`-p cohors-cleanroom`) and the standard ports. The Quickstart had no `.env` command yet. Source: reference run of 2026-11-24; the raw output is not published.

| Step | Duration or value, measured 2026-11-24 |
|---|---|
| `git clone` | 23.8 s |
| `docker compose up --build --detach --wait` | 6 min 44 s (403.95 s), of which about 5 min 28 s image build |
| of which backend Python packages | 286.4 s |
| of which `npm ci` for the web app (403 packages) | 60.9 s |
| of which web app build | 43.7 s |
| SQL Server healthy after its start | about 40.5 s |
| `python samples/inject.py --scenario all` | 14.3 s for 21 signals; the first case 3.5 s after the start |
| **From clone to the first case** | **7 min 12 s (432.4 s)**; target at most 15 minutes |
| From clone to all signals processed | 7 min 23 s |
| Memory of the running stack | about 1.2 GiB: SQL Server 1.003 GiB, backend 115.6 MiB, gateway 54.45 MiB, web app 19.75 MiB |
| `docker compose -p cohors-cleanroom down -v` | 37.6 s |

The build cache was partly warm. Cached: the base images, the system packages with the ODBC driver, the gateway's Python packages and the nginx layer. Not cached: the backend's Python packages, `npm ci` and the web app build. Without any cache the first start takes longer.

A first attempt on the same workstation failed after 95 s because the network blocked TLS connections to the public package registries; the measured run used a package mirror through `PIP_INDEX_URL` and `NPM_CONFIG_REGISTRY`, so it does not show installation from the public registries. Installation from the public registries is shown by image builds in Azure Container Registry: npm for the frontend and PyPI for the backend and the gateway (see [Test results](../../evaluation/test-results.md#54-deployments-to-azure)). Since the run, the web app build changed (Node 26 instead of Node 20, updated package lock file), and Compose needs a `.env` with the SQL Server password and the two EUDAMED gateway secrets (third Quickstart command); the run was not repeated.

### Stop, restart and reset

| Goal | Command | Effect |
|---|---|---|
| Stop, keep everything | `docker compose stop` | Containers stop; data stays. |
| Start again | `docker compose up --detach --wait` | No rebuild. |
| Remove containers, keep data | `docker compose down` | The volumes `sqldata`, `backenddata` and `gatewaydata` stay (`docker-compose.yml:82-85`). |
| Reset all data | `docker compose down -v` | Deletes the three volumes and with them all data of the local stack. |
| Remove the images | `docker image rm pms-pilot-backend pms-pilot-eudamed-gateway pms-pilot-frontend` | The next start builds again. |

Use the same `-p` name and the same `-f` files for every command; otherwise Compose addresses another project.

### Run on other ports

When 5173, 8000, 8100 or 1433 are taken, don't edit `docker-compose.yml`. Create `.env` as in the Quickstart, then put an override file next to the checkout, outside the repository, for example `../cohors-ports.yml`:

```yaml
services:
  sqlserver:
    ports: !reset []
  backend:
    ports: !override ["127.0.0.1:18000:8000"]
    environment:
      CORS_ORIGINS: http://localhost:15173
  eudamed-gateway:
    ports: !override ["127.0.0.1:18100:8100"]
    environment:
      CORS_ORIGINS: http://localhost:15173
  frontend:
    ports: !override ["127.0.0.1:15173:80"]
    environment:
      API_BASE_URL: http://localhost:18000/api
      GATEWAY_BASE_URL: http://localhost:18100/gateway
      VITE_SIM_BASE_URL: http://localhost:18100/sim
```

```powershell
docker compose -f docker-compose.yml -f ../cohors-ports.yml up --build --detach --wait
python samples/inject.py --scenario all --base-url http://localhost:18000/api
```

Then open http://localhost:15173. The override no longer publishes SQL Server; the other ports stay bound to `127.0.0.1`. Pass both `-f` files to every later command (`ps`, `stop`, `down`). `!reset` and `!override` need Compose 2.24.4 or later. This example was validated with `docker compose config --quiet` and a `.env` from the Quickstart only; a full run on other ports is untested. The variables are described in the [Configuration reference](./configuration-reference.md#web-app).

### EUDAMED mailbox page for demos

The web app's page *EUDAMED mailbox* shows the simulator's inbox and message history, injects faults, for example to provoke a rejection, and resets the simulator. It calls the simulator's admin API `/sim/admin` from the browser, without a key. The admin API is therefore off by default and answers 404, and the page shows a hint instead (`eudamed-gateway/app/simulator/admin.py:1-4`, `:19-22`; `frontend/src/api/errors.ts:17`). The Quickstart and `inject.py` don't need it.

To switch it on for a demo, add the line `SIM_ADMIN_ENABLED=true` to `.env` and apply it:

```powershell
docker compose up --detach --wait
```

Compose passes the value to the EUDAMED gateway (`docker-compose.yml:64`) and recreates its container. After the demo, delete the line and run the command again. For Azure see [step 9](#9-inject-demo-signals-optional); there the page doesn't work while `BLOCK_PUBLIC_INTEGRATION_PATHS` is `true`, because the WAF answers `/sim/*` with 403.

### Security notes for the local stack

- Docker publishes the ports on `127.0.0.1` only (`docker-compose.yml:17`, `:47`, `:65`, `:80`); other machines cannot reach the stack.
- Sign-in is the demo header `X-Demo-User` (`backend/app/auth.py:3`, `:93`). Anyone who reaches port 8000 can act as any of the 13 demo users, QA and Admin included (`:43-60`). Unknown users get 401 (`:104`), missing roles 403 (`:112`).
- The simulator's admin API `/sim/admin` for fault injection and reset has no key, because the web app's EUDAMED mailbox page calls it from the browser. It is off by default (`docker-compose.yml:64`); switch it on only for a demo and off afterwards ([EUDAMED mailbox page for demos](#eudamed-mailbox-page-for-demos)).
- Compose has no default secrets: it takes the SQL Server password and the two EUDAMED gateway secrets from `.env` and stops without them (`docker-compose.yml:8`, `:41-42`, `:60-61`).
- Backend and EUDAMED gateway authenticate each other also in demo mode: the gateway accepts `/gateway/*` only with `X-API-Key`, and the backend accepts acknowledgements only with a valid HMAC signature (`eudamed-gateway/app/security.py`, `backend/app/gateway_auth.py`).
- There is no TLS. Use synthetic data only; don't load real complaints, patient data or vigilance reports.

### Backend without Docker

To work on the backend without containers, run it on your machine. The backend image and CI use Python 3.12 (`backend/Dockerfile:1`, `.github/workflows/ci.yml:53`).

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000
```

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000
```

- Without `DATABASE_URL` the backend uses the SQLite file `backend/data/pms.db` (`backend/app/config.py:28-30`). The ledger is then only emulated by a SHA-256 hash chain over `audit_event` (`backend/app/audit.py:1`, `:206`); it is not an Azure SQL ledger.
- ODBC Driver 18 is needed only against SQL Server; the backend image installs it (`backend/Dockerfile:5-12`).
- The backend reads its settings from the environment only and doesn't load `.env` (`backend/app/config.py:9-11`).
- The backend calls the EUDAMED gateway at `EUDAMED_GATEWAY_URL`, by default `http://localhost:8100` (`backend/app/config.py:44`). Without a gateway, submitting a report fails; everything else works. Without `GATEWAY_API_KEY` the backend doesn't call the gateway at all (`backend/app/services/gateway.py:31-32`).
- To submit reports, start the gateway as described in its [README](../../../eudamed-gateway/README.md#start-and-test-locally). Use the same `GATEWAY_API_KEY` and `GATEWAY_ACK_SECRET` in both shells (`backend/app/config.py:48-49`, `eudamed-gateway/app/config.py:150-151`), and set `BACKEND_URL=http://localhost:8000` in the gateway shell (`eudamed-gateway/app/config.py:121`). Without `BACKEND_URL` the gateway sends no acknowledgement to the backend (`eudamed-gateway/app/callback.py:48-50`); fetch the status with `POST /api/integration/eudamed/poll` (RAReviewer, PRRC or Admin).
- For the web app, run `npm install` and `npm run dev` in `frontend/`. The development server forwards `/api` to port 8000, and `/gateway` and `/sim` to port 8100 ([frontend README](../../../frontend/README.md#configuration)).

### Tests and helper commands

Run each command from the repository root.

| Purpose | Command | Note |
|---|---|---|
| Backend tests | `cd backend; python -m pytest tests -q` | Uses the environment from [Backend without Docker](#backend-without-docker), an in-memory SQLite database and mock agents (`backend/tests/conftest.py:109-116`). |
| Backend tests against SQL Server | Set `TEST_DATABASE_URL` to an `mssql+pyodbc` URL, then run the backend tests | Every test gets its own throw-away database (`backend/tests/conftest.py:109-126`). Needs ODBC Driver 18 where pytest runs. The recorded test counts were taken without it ([Test results](../../evaluation/test-results.md#what-the-automated-tests-do-not-cover)); the setting is in the [Configuration reference](./configuration-reference.md#tooling-evaluation-and-tests). |
| EUDAMED gateway tests | `cd eudamed-gateway; python -m pip install -r requirements-dev.txt; python -m pytest -q` | Installs the test dependencies, then runs the tests. |
| Web app tests and build | `cd frontend; npm install; npm test; npm run build` | `npm test` runs `vitest run`, `npm run build` runs `tsc --noEmit && vite build` (`frontend/package.json:6`, `:8`). CI and the image use Node.js 26 (`.github/workflows/ci.yml:72`, `frontend/Dockerfile:3`). |
| Deadline watch, one run | `cd backend; python -m app.jobs.deadline_watch` | `--loop <SECONDS>` repeats it (`backend/app/jobs/deadline_watch.py:75-78`). |
| Regenerate the T-SQL schema | `cd backend; python -m app.db_schema > db/schema.sql` | `backend/app/db_schema.py:3`, `:122-126` |
| Check the agent definitions without changing Foundry | `python foundry/scripts/create_or_update_agents.py --dry-run` | No Azure calls, but it first copies the prompt files into `backend/app/agents/prompts` (`foundry/scripts/create_or_update_agents.py:116-121`, `:262`, `:266`). |

### Troubleshooting Profile L

| Symptom | Likely cause | Fix |
|---|---|---|
| `port is already allocated` or `address already in use` | Another program uses 5173, 8000, 8100 or 1433 | Free the port, or [run on other ports](#run-on-other-ports). |
| `required variable MSSQL_SA_PASSWORD is missing a value` (or `GATEWAY_API_KEY`, `GATEWAY_ACK_SECRET`) | No `.env`, or the value is empty | Create `.env` with the Quickstart command, or set the value. |
| `sqlserver` exits or stays unhealthy on Apple silicon or Arm | Image needs x86-64; emulation is not supported | Use an x86-64 host. |
| `sqlserver` exits right after the first start | Password too weak | Follow the rules in `.env.example:54-56`; read `docker compose logs sqlserver`. |
| Backend can't log in after a password change | The `sqldata` volume keeps the first password | `docker compose down -v`, which deletes all local data. |
| Submitting a report returns 502; the gateway log shows 401 | Backend and EUDAMED gateway run with different `GATEWAY_API_KEY` values | Set one value in `.env`, then `docker compose up --detach --wait`. |
| A report stays SENT; the backend answers `POST /api/integration/eudamed/ack` with 401 | Different `GATEWAY_ACK_SECRET` values, or clocks more than 300 s apart | Set one value in `.env` and restart; then fetch the status with `POST /api/integration/eudamed/poll` (RAReviewer, PRRC or Admin). |
| Build fails with TLS errors or timeouts at `pip install` or `npm ci` | The network blocks the public registries | Set `PIP_INDEX_URL` and `NPM_CONFIG_REGISTRY` in `.env` to a reachable mirror. |
| Backend build fails while installing the ODBC driver | packages.microsoft.com not reachable | Allow it, or build on a machine that reaches it. |
| `up --wait` returns an error for one service | Its health check failed | `docker compose ps`, then `docker compose logs <service>`. |
| `inject.py` prints "Backend nicht erreichbar" (German program output) | Backend not running, or wrong address | Check `/api/health`; pass `--base-url` (`samples/inject.py:84`). |
| Web app loads, but its calls fail | Ports changed without `CORS_ORIGINS` and the web app URLs | Use the complete override from [Run on other ports](#run-on-other-ports). |
| The EUDAMED mailbox page says that the simulator admin API is switched off | `SIM_ADMIN_ENABLED` is `false`, the default | For a demo, [switch it on](#eudamed-mailbox-page-for-demos). |
| `!reset` or `!override` not recognised | Compose older than 2.24.4 | Update Docker Desktop or the Compose plugin. |

## Profile C: Azure core

Profile C deploys Cohors into one Azure subscription with the Azure Developer CLI. All resources land in the resource group `rg-<ENV_NAME>` (`infra/main.bicep:289-290`) in one region, by default `swedencentral` (`:25`). The Application Gateway with WAF_v2 is the only public entry; the container apps run in an internal Container Apps environment in the VNet (`:4`). The agents run on Foundry models, and users sign in with Entra ID. Profile C costs money while it runs; see the [Cost model](./cost-model.md).

Work through the sections in order: tools, rights, resource providers, model quota and policies, then the steps.

### What Profile C deploys

| Part | Content | Template (`infra/main.bicep`) |
|---|---|---|
| Resource group | `rg-<ENV_NAME>` with the tags `azd-env-name` and `workload` | `infra/main.bicep:272-274`, `:289-290` |
| Identities | user-assigned identities for the apps, the gateway and the SQL administrator: `id-pms-apps-<token>`, `id-pms-appgw-<token>`, `id-pms-sqladmin-<token>` | `:295`, `:301-303` |
| Monitoring | Log Analytics workspace and Application Insights | `:307`; `infra/modules/monitoring.bicep:8`, `:23` |
| Network | VNet `10.40.0.0/16` with the subnets `appgw` (`10.40.0.0/24`), `aca` (`10.40.2.0/23`, delegated to `Microsoft.App/environments`) and `pe` (`10.40.4.0/24`), and `fabric-gw` only with `FABRIC_GATEWAY_SUBNET_PREFIX`; NSGs; private DNS for the Container Apps environment | `:318`, `:488`; `infra/modules/network.bicep:4-10`, `:108-146` |
| Key Vault | no public network access, 30 days retention, purge protection | `:331`; `infra/modules/keyvault.bicep:6`, `:24-25` |
| Storage | zone-redundant (`Standard_ZRS`), without shared-key access, with the containers `sqldbledgerdigests` and `evidence` under unlocked WORM policies | `:342`; `infra/modules/storage.bicep:30`, `:38`, `:73-95` |
| Private endpoints | for Key Vault, Blob storage and Azure SQL, with private DNS zones | `:354`, `:369`; `infra/modules/sql.bicep:84`, `:106` |
| Container registry | the images are built in it | `:384` |
| Azure AI Search | index and knowledge bases | `:395` |
| Foundry | account, project and four model deployments | `:406`; `infra/modules/ai-foundry.bicep:20-47` |
| Azure SQL | serverless database (`GP_S_Gen5_2`) with Entra-only authentication and ledger digests in storage | `:424`, `:463`; `infra/modules/sql.bicep:21`, `:44` |
| Role assignments | for the identities and the deployer | `:443` |
| Container Apps | internal environment; apps for the backend, the EUDAMED gateway and the web app | `:476`, `:667`, `:694`, `:719` |
| Jobs | deadline watch; connectors for field safety notices (daily), EUDAMED (weekly) and literature (hourly); SQL setup; historical index | `:747`, `:770-777`, `:812`, `:849` |
| Application Gateway | WAF_v2 with public IP; routes `/api` and `/api/*` to the backend, `/gateway/*` and `/sim/*` to the EUDAMED gateway and everything else to the web app; WAF mode `Prevention` by default; WAF custom rule `BlockPublicIntegrationPaths` only with `BLOCK_PUBLIC_INTEGRATION_PATHS=true`, `RestrictSimulatorAdmin` only with a non-empty `simAdminAllowedIpRanges` ([Configuration reference](./configuration-reference.md#azd-variables-and-bicep-parameters-profiles-c-and-f)) | `:913-932`; `infra/modules/appgw.bicep:34-37`, `:128-131`, `:320-321`, `:436-437`, `:447-448`, `:462-463` |
| Gateway start | Logic App that starts a stopped gateway Monday to Friday at 06:00 Europe/Berlin (`ENABLE_APPGW_SCHEDULE`, default `true`) | `:970` |
| Workbook and alerts | | `:986`, `:996` |

### Tools for Profile C

| Tool | Version | Note |
|---|---|---|
| Azure Developer CLI (`azd`) | 1.10.0 or later | |
| Azure CLI (`az`) | 2.60.0 or later | The hooks use it. |
| PowerShell 7 (`pwsh`) | 7.0.0 or later | For the hooks on Windows. Outside Windows the hooks run in `sh` and need `jq` and `openssl`. |
| Python | 3.10 or later | postprovision hook, agent script, preflight |
| Git | | |
| go-sqlcmd | | Only if the Bicep parameter `sqlPublicAccess` is `true` (default `false`, `infra/main.bicep:52-53`); see `infra/scripts/postprovision.ps1:35-37`. |
| Docker | not needed | The images are built in Azure Container Registry (`remoteBuild`, `azure.yaml:21`, `:39`, `:46`). |

Versions: `scripts/preflight.py:58-65`.

### Rights

| Right | Why | If it is missing |
|---|---|---|
| Owner, or Contributor plus User Access Administrator, at subscription scope | azd creates the resource group, the templates create role assignments (`infra/modules/role-assignments.bicep`) and, for the gateway start, the custom role `PMS AppGW Start Operator (<resource group>)` | Ask a subscription owner. With Privileged Identity Management, activate the role before `azd up`. |
| Contributor plus Role Based Access Control Administrator | Enough only with `ENABLE_APPGW_SCHEDULE=false`, because this role cannot create role definitions (`Microsoft.Authorization/roleDefinitions/write`) | `azd env set ENABLE_APPGW_SCHEDULE false`; then start a stopped gateway yourself. |
| Register applications in Entra ID | The preprovision hook creates the app registration with the app roles (`infra/scripts/entra-app.ps1`) | A person needs a tenant that lets users register applications, or a role such as Application Developer. A service principal needs a Microsoft Graph application permission that lets it create applications, for example `Application.ReadWrite.OwnedBy`; a deployment by a service principal is untested. `ENTRA_SKIP=true` skips Entra and keeps the demo sign-in, for synthetic data only. |

The templates give the deploying principal data-plane roles so that the hooks and the agent script work: Cognitive Services User, Azure AI User, Cognitive Services OpenAI User, Search Service Contributor, Search Index Data Contributor, Storage Blob Data Contributor, Key Vault Administrator and AcrPush (`infra/modules/role-assignments.bicep:214-250`).

⚑ By default the preprovision hook also gives the deployer the app roles Admin and PRRC (`ENTRA_ASSIGN_DEPLOYER_ROLES`, `infra/scripts/entra-app.ps1:75`, `:80-85`). If the deployer has no PMS function, set `azd env set ENTRA_ASSIGN_DEPLOYER_ROLES false` before `azd up` and assign the roles in [step 8](#8-assign-app-roles).

### Resource providers

A deployment registers the providers of its resources itself if the deployer has `<namespace>/register/action`, which Contributor includes. Otherwise an owner registers them:

```powershell
az provider register --namespace Microsoft.App
az provider show --namespace Microsoft.App --query registrationState -o tsv
```

Profile C uses `Microsoft.App`, `Microsoft.CognitiveServices`, `Microsoft.ContainerRegistry`, `Microsoft.Insights`, `Microsoft.KeyVault`, `Microsoft.Logic`, `Microsoft.ManagedIdentity`, `Microsoft.Network`, `Microsoft.OperationalInsights`, `Microsoft.Search`, `Microsoft.Sql` and `Microsoft.Storage` (`scripts/preflight.py:67-82`). Profile F adds `Microsoft.Fabric` and `Microsoft.PowerPlatform`; the latter is used only as a subnet delegation, so no deployment registers it (`:83-85`).

### Model quota

| Deployment | SKU | Capacity, units of 1,000 tokens per minute | Template (`infra/modules/ai-foundry.bicep`) |
|---|---|---|---|
| `gpt-6.2-astra` | DataZoneStandard | 50 | `infra/modules/ai-foundry.bicep:20-24` |
| `gpt-6.1-sol` | DataZoneStandard | 100 | `:28-32` |
| `gpt-6.1-terra` | DataZoneStandard | 100 | `:36-40` |
| `text-embedding-3-large` | Standard | 50 | `:43-47` |

Each deployment is named after its model (`infra/modules/ai-foundry.bicep:16`). Models, SKUs and capacities are fixed in the template, not parameters. Check the free quota in your region; the preflight does the same, and on a re-deploy the existing deployments already count as used:

```powershell
az cognitiveservices usage list -l swedencentral -o table
```

Which agent uses which deployment: [Configuration reference](./configuration-reference.md#agents-and-models).

If a model or its quota is missing in your region, the [infrastructure README](../../../infra/README.md#models) names the fallback: `gpt-6.1-sol` instead of `gpt-6.2-astra`, or the SKU `GlobalStandard`, which leaves the EU data zone and needs approval first. ⚑ A fallback changes `infra/modules/ai-foundry.bicep` and, where an agent moves to another deployment, its `AGENT_MODEL_<AGENT>`; treat it as a [controlled change](./operations.md#updates-and-controlled-changes).

### Policies

Azure Policy assignments can block or change the deployment. The preflight lists them as hints.

| Point | What the templates do | What to do |
|---|---|---|
| NSGs attached by policy | A policy may attach its own NSG to the private endpoint subnet and the Fabric gateway subnet. If `PE_SUBNET_NSG_ID` and `FABRIC_GATEWAY_SUBNET_NSG_ID` are empty, the template detaches those NSGs again (`infra/modules/network.bicep:138-141`, `:158-161`). | Set both to the policy NSGs (`<NSG_RESOURCE_ID>`) before every `azd provision`. |
| Required tags | Only `azd-env-name` and `workload` (`infra/main.bicep:272-274`) | Let the policy add tags, or ask for an exemption. |
| Public network access | Azure AI Search accepts public traffic and API keys (`infra/modules/search.bicep:29`, `:36`); the Foundry account accepts public traffic with local authentication off (`infra/modules/ai-foundry.bicep:65`, `:67`, `:69`); the container registry and Application Insights accept public traffic (`infra/modules/acr.bicep:15`, `infra/modules/monitoring.bicep:32-33`); Key Vault, Storage and SQL use private endpoints. Private endpoints for AI Search, Foundry, the registry and Application Insights were deferred for time reasons; they are an item under [Hardening before production](../../production-architecture/open-points.md#1013-hardening-before-production). | A policy that denies public access fails the deployment with `RequestDisallowedByPolicy`; an exemption or a template change is needed. |
| Allowed regions and SKUs | One region for all resources; Application Gateway WAF_v2 | Pick a region the policy allows and that offers the models above. |

### Steps for Profile C

```mermaid
flowchart TD
  env["az login, azd auth login,<br/>azd env new, azd env set"] --> pre["preflight.py<br/>(read-only)"]
  pre --> up["azd up"]
  up --> hook1["preprovision hook:<br/>self-signed TLS certificate,<br/>Entra app registration"]
  hook1 --> prov["Provision resources<br/>from infra/main.bicep"]
  prov --> hook2["postprovision hook:<br/>redirect URI, analyzers,<br/>search index, knowledge bases"]
  hook2 --> deploy["Build images in ACR,<br/>deploy 3 container apps"]
  deploy --> hook3["postdeploy hook:<br/>job images, SQL setup job,<br/>backend restart"]
  hook3 --> reprov["First azd up only:<br/>set SERVICE_*_RESOURCE_EXISTS,<br/>azd provision again"]
  reprov --> agents["Create Foundry agents<br/>(manual)"]
  agents --> smoke["Smoke checks<br/>(read-only)"]
  smoke --> roles["Assign app roles,<br/>four eyes"]
  roles --> data["Optional:<br/>inject demo signals"]
  data --> release(["QA release before<br/>any PMS use"])
```

Diagram source: [`docs/diagrams/deployment-azure-flow.mmd`](../../diagrams/deployment-azure-flow.mmd).

#### 1. Sign in

```powershell
az login --tenant <TENANT_ID>
az account set --subscription <SUBSCRIPTION_ID>
azd auth login --tenant-id <TENANT_ID>
```

azd and the Azure CLI keep separate sign-ins; azd deploys, the hooks call `az`.

#### 2. Create the azd environment

```powershell
azd env new <ENV_NAME> --subscription <SUBSCRIPTION_ID> --location swedencentral
azd env set ALERT_EMAIL <ALERT_EMAIL>
```

`<ENV_NAME>` names the resource group and feeds the name suffix `<token>`. `ALERT_EMAIL` receives the alerts; without it the alert rules have no receivers (`infra/modules/alerts.bicep:16`). Set these before the first `azd up` where they apply:

- `PE_SUBNET_NSG_ID` and `FABRIC_GATEWAY_SUBNET_NSG_ID` when policies attach NSGs ([Policies](#policies)).
- ⚑ `ENTRA_ASSIGN_DEPLOYER_ROLES false` when the deployer shall not hold Admin and PRRC ([Rights](#rights)).
- `ENABLE_APPGW_SCHEDULE false` when the deployer cannot create role definitions.
- `ENTRA_SKIP true` only for a demo with synthetic data.
- ⚑ `SIM_ADMIN_ENABLED true` only for a demonstration environment that shows the EUDAMED mailbox page ([step 9](#9-inject-demo-signals-optional)).
- `BLOCK_PUBLIC_INTEGRATION_PATHS true` when `/gateway/*`, `/sim/*` and `/api/integration/*` shall not be reachable from the internet; the EUDAMED mailbox page and a manual poll then don't work from outside.
- `APP_GATEWAY_CERT_SECRET_ID` for your own certificate ([Replace the pilot certificate](#replace-the-pilot-certificate)).

All azd variables: [Configuration reference](./configuration-reference.md#azd-variables-and-bicep-parameters-profiles-c-and-f).

#### 3. Run the preflight

```powershell
python scripts/preflight.py --profile C --location swedencentral
```

The preflight is read-only. It checks tools, sign-ins, rights, resource providers, model quota, policies and settings, and prints GREEN, YELLOW or RED with a fix per check; IDs in its output are masked. Fix every RED result and read every YELLOW one. Exit codes: 0 no RED result, 1 at least one RED result, 2 usage error (`scripts/preflight.py:1307`). `--dry-run` lists the exact commands of every check and runs none; `--json` prints one JSON document.

#### 4. Preview the changes

```powershell
azd provision --preview
```

The preview shows what the templates would create or change and changes nothing. It runs no hooks, so it doesn't show the app registration, the certificate or the steps after provisioning. Before the first `azd up` of a new environment, the values that only the hooks write, such as `ENTRA_CLIENT_ID` and `APP_GATEWAY_CERT_PFX`, are still empty (`infra/main.parameters.json:38`, `:70`), so the preview shows these parameters empty and says less about the result. For the two EUDAMED gateway secrets azd uses generated values in the preview (`infra/main.bicep:75`, `:80`), so it asks for nothing. On a re-deploy, look for deletions and replacements, especially of subnets and NSGs.

To check only the templates, without Azure access, run `az bicep build --file infra/main.bicep --stdout > $null` (bash: `> /dev/null`). It runs the syntax, type and linter checks; without `--stdout` it writes `infra/main.json`.

#### 5. Deploy with azd up

```powershell
azd up
```

`azd up` runs these stages (`azure.yaml`):

1. **preprovision** (`infra/scripts/entra-app.ps1`, outside Windows `entra-app.sh`; interactive; `azure.yaml:50-60`): creates the self-signed gateway certificate if none is configured (`infra/scripts/appgw-cert.ps1` or `appgw-cert.sh`), generates `GATEWAY_API_KEY` and `GATEWAY_ACK_SECRET` if they are empty (`infra/scripts/gateway-secrets.ps1` or `gateway-secrets.sh`, called at `entra-app.ps1:13`, also with `ENTRA_SKIP`), creates or updates the app registration with six app roles (`infra/scripts/entra-app-roles.json`), writes `ENTRA_CLIENT_ID`, `ENTRA_APP_OBJECT_ID` and `ENTRA_API_SCOPE` (`entra-app.ps1:89-91`) and, ⚑ unless switched off, gives the deployer Admin and PRRC.
2. **provision**: deploys `infra/main.bicep`.
3. **postprovision** (`infra/scripts/postprovision.ps1`, outside Windows `postprovision.sh`; interactive; `azure.yaml:63-73`): sets the redirect URI and creates the document analyzers, the search index and the knowledge bases in a Python environment `.venv-infra` (`infra/scripts/postprovision.ps1:57-66`). With private SQL, the SQL setup job applies the database grants (`:30-34`); with public SQL, the hook does it with `sqlcmd` (`:35-37`). The grants create the managed identity of the apps (`APP_IDENTITY_NAME`) as a contained database user and give it its database rights (`backend/db/grants.sql:7-20`; with public SQL `infra/scripts/sql-grant.sql`). The database itself comes from the template (`infra/modules/sql.bicep`); the backend creates the schema `pms` and its ledger tables at its first start (`backend/app/database.py:192-195`).
4. **deploy**: builds the three images in Azure Container Registry and deploys the container apps.
5. **postdeploy** of the backend (`infra/scripts/update-job-image.ps1`, outside Windows `update-job-image.sh`; `azure.yaml:24-32`): sets the new image on the jobs (`update-job-image.ps1:19-21`), waits up to 90 × 10 s for the SQL setup job (`:25-32`) and restarts the backend (`:36-38`).

After the first `azd up` in a new environment, set the three flags and provision once more:

```powershell
azd env set SERVICE_BACKEND_RESOURCE_EXISTS true
azd env set SERVICE_EUDAMED_GATEWAY_RESOURCE_EXISTS true
azd env set SERVICE_FRONTEND_RESOURCE_EXISTS true
azd provision
```

On the first run the flags are `false` because the container apps don't exist yet. `infra/main.bicep` then creates them with the placeholder image, target port 80 and without probes (`infra/main.bicep:278`, `:680-681`, `:707-708`, `:732-733`, `infra/modules/container-app.bicep:76-87`). The **deploy** stage only replaces the image, but the backend listens on port 8000 and the gateway on port 8100 (`infra/main.bicep:260-261`). In two new installations, reported on 2026-11-25, the backend revision failed to activate (`ActivationFailed`) and the Application Gateway showed the placeholder page until the second `azd provision`. That run sets the target ports and the probes and keeps the deployed images (`infra/modules/fetch-container-image.bicep:1-2`).

Duration of a new installation with the release state, measured 2026-11-25: 40:43 min for `azd up`, 9:25 min for the second `azd provision`.

#### 6. Create the Foundry agents

`azd up` doesn't create the agents. Run the agent script after the first deployment and after every change under `foundry/`:

```powershell
python -m venv .venv
.venv\Scripts\pip install -r foundry/requirements.txt
azd env get-values | ForEach-Object { if ($_ -match '^([^=]+)="?(.*?)"?$') { Set-Item "env:$($Matches[1])" $Matches[2] } }
.venv\Scripts\python foundry/scripts/create_or_update_agents.py --dry-run
.venv\Scripts\python foundry/scripts/create_or_update_agents.py
```

```bash
python3 -m venv .venv
.venv/bin/pip install -r foundry/requirements.txt
set -a; eval "$(azd env get-values)"; set +a
.venv/bin/python foundry/scripts/create_or_update_agents.py --dry-run
.venv/bin/python foundry/scripts/create_or_update_agents.py
```

- The script reads the Foundry project endpoint (`foundry/scripts/create_or_update_agents.py:226-228`) and the Search endpoint (`:133-135`) from the environment; `--agent <NAME>`, which you can repeat, limits it to the named agents (`:258`).
- It syncs the prompt files into `backend/app/agents/prompts` before it checks `--dry-run` (`:116-121`, `:262`, `:266`). If files changed there, run `azd deploy backend` so the backend image carries the same prompts.
- ⚑ Agent definitions and prompts decide how signals are assessed. When an agent fails, the backend's fail-safe marks the case `AI_FAILED`, sets a provisional deadline of 10 days or a stricter one, asks for a manual assessment and writes `FAILSAFE_ACTIVATED` to the audit log (`backend/app/services/pipeline.py:714-746`).

#### 7. Run the smoke checks

Load the environment values as in step 6, then:

| Check | Command | Expected |
|---|---|---|
| Health | `curl.exe -k "$(azd env get-value APP_URL)/api/health"` | `status` `ok`, `databaseOk` `true`, `agentProvider` `foundry`, `authMode` `entra` (`demo` with `ENTRA_SKIP`), `appEnv` `azure` |
| SQL setup job | `az containerapp job execution list --name "$(azd env get-value SQL_SETUP_JOB_NAME)" --resource-group "$(azd env get-value AZURE_RESOURCE_GROUP)" -o table` | Latest execution `Succeeded` |
| Gateway | `az network application-gateway list --resource-group "$(azd env get-value AZURE_RESOURCE_GROUP)" --query "[].{name:name,state:operationalState}" -o table` | `Running` |
| EUDAMED gateway health | Azure portal: the Application Gateway, then *Backend health* | All three backend pools healthy. The probe of `pool-gateway` calls `/health` of the EUDAMED gateway (`infra/modules/appgw.bicep:31`, `:235`, `:401`), which can't be called from outside: the Container Apps environment is internal (`infra/modules/aca-environment.bicep:14`), and the Application Gateway routes only `/gateway/*` and `/sim/*` to the EUDAMED gateway (`infra/modules/appgw.bicep:462-463`). |
| Sign-in | `APP_URL` in a browser | Entra sign-in, then the web app |
| EUDAMED gateway key | `curl.exe -k -i "$(azd env get-value APP_URL)/gateway/submissions"` | HTTP 401; HTTP 403 from the WAF while `BLOCK_PUBLIC_INTEGRATION_PATHS` is `true` (both untested) |

`-k` and the browser warning are expected while the self-signed certificate is in place.

#### 8. Assign app roles

⚑ The app roles of the app registration decide who may do what in the PMS process: `MedicalReviewer`, `RAReviewer`, `PRRC`, `Auditor`, `QA` and `Admin` (`infra/scripts/entra-app-roles.json`). Assign them to named persons in the Microsoft Entra admin center: Enterprise applications, then the app (`ENTRA_APP_NAME`, default `pms-pilot-<env>`), then Users and groups, then Add user/group.

The backend enforces four eyes: the approver of a submission must differ from its author and last editor, otherwise it answers 403 (`backend/app/services/submissions.py:208`). Assign every approving role to at least two persons. If the deployer got Admin and PRRC in step 5 but has no PMS function, remove these assignments. Which role may do what: [Security and compliance](../architecture/security-and-compliance.md).

#### 9. Inject demo signals (optional)

Only in a separate demonstration environment, never in one used for PMS: the signals are synthetic and become cases.

```powershell
$token = az account get-access-token --scope "$(azd env get-value ENTRA_API_SCOPE)" --query accessToken -o tsv
python samples/inject.py --scenario all --base-url "$(azd env get-value APP_URL)/api" --token $token --insecure --timeout 120
```

Untested: the app registration pre-authorizes only its own app (`infra/scripts/entra-app.ps1:71`), so the Azure CLI may need consent before it gets a token. `--insecure` skips certificate checks for the self-signed certificate.

With `AGENT_PROVIDER=foundry` every demo signal calls the Foundry models, which costs money. The cases and audit events it creates are written to ledger tables (`backend/app/models.py:36-39`): `audit_event` is append-only, and every change to `case` stays in the ledger history.

To show the [EUDAMED mailbox page](#eudamed-mailbox-page-for-demos) there, switch the simulator admin API on for the demo. It has no key, and the Application Gateway routes `/sim/*` to the EUDAMED gateway (`infra/modules/appgw.bicep:462-463`). While the Bicep parameter `simAdminAllowedIpRanges` is empty, everyone who reaches the application's address can inject faults or reset the simulator, so set it first ([Bicep-only parameters](./configuration-reference.md#bicep-only-parameters)). While `BLOCK_PUBLIC_INTEGRATION_PATHS` is `true`, the WAF answers `/sim/*` with 403 and the page doesn't work; for the demo, also run `azd env set BLOCK_PUBLIC_INTEGRATION_PATHS false` first. Then:

```powershell
azd env set SIM_ADMIN_ENABLED true
azd provision
```

After the demo, run both commands again with `false`; if you changed `BLOCK_PUBLIC_INTEGRATION_PATHS`, set it back to `true` before `azd provision`. `infra/scripts/waf-integration-paths.ps1` switches only the paths, without `azd provision`; every `azd provision` applies the variable again ([infra/README](../../../infra/README.md#close-the-integration-paths-block_public_integration_paths)).

#### 10. Release for PMS use

⚑ A deployment takes part in the PMS process only after QA releases it. QA keeps the evidence for each item in the quality system:

| # | Item | Evidence |
|---|---|---|
| 1 | Smoke checks of step 7 passed | Command output |
| 2 | Agents created from the released definitions and prompts | Output of the agent script; state of `foundry/` |
| 3 | App roles assigned to named persons, at least two per approving role; unneeded deployer roles removed | Export of the assignments |
| 4 | Pilot certificate replaced by a certificate from a trusted CA | Listener of the Application Gateway |
| 5 | `ALERT_EMAIL` reaches a monitored mailbox | Test alert |
| 6 | Synthetic sample data handled: the backend seeds it in Azure too, because `SEED_ON_STARTUP` defaults to `true` and has no azd variable | Recorded decision |
| 7 | EUDAMED connection set as intended (`EUDAMED_MODE`); only the simulator is tested in this artifact. Before `PLAYGROUND` or `PRODUCTION`: [registration and M2M access](../eudamed-registration.md#5-technical-certificate-and-m2m-access) and the [migration checklist](../eudamed-gateway.md#13-migration-checklist-simulator--playground--production) | Setting and its approval |
| 8 | Operating tasks assigned ([Operations](./operations.md)) | Named owners |
| 9 | Retention period and mechanism for PMS records decided; as deployed, nothing keeps them for the period of Art. 10(8) ([Operations](./operations.md#backup-and-retention)) | Recorded decision |
| 10 | PRRC informed | Record |
| 11 | EUDAMED gateway secrets set or rotated; simulator admin API off (`SIM_ADMIN_ENABLED` `false`, the default); decided whether `/gateway/*`, `/sim/*` and `/api/integration/*` stay reachable from the internet (`BLOCK_PUBLIC_INTEGRATION_PATHS`) | Record |

No pipeline deploys Cohors: the CI workflow only tests and builds (`.github/workflows/ci.yml`). `azd pipeline config` is a starting point for one; CI/CD for production is open point [O145](../../production-architecture/open-points.md#1013-hardening-before-production).

### Replace the pilot certificate

The preprovision hook creates a self-signed certificate when neither `APP_GATEWAY_CERT_SECRET_ID` nor a PFX is set (`infra/scripts/appgw-cert.ps1:5`, `:9`): RSA 2048, subject `CN=` the gateway host name with a matching subject alternative name, server authentication, valid for 12 months (`:19-26`). It stores the PFX and a random password in the azd environment (`:27-30`), which `.gitignore` excludes. Nothing renews it, and the script says: "Replace before go-live." (`infra/scripts/appgw-cert.ps1:5`).

To use your own certificate:

1. Import the certificate with its chain into a Key Vault.
2. `azd env set APP_GATEWAY_CERT_SECRET_ID <versionless secret ID>`.
3. Delete the lines `APP_GATEWAY_CERT_PFX` and `APP_GATEWAY_CERT_PASSWORD` from `.azure/<ENV_NAME>/.env`. A PFX is used instead of Key Vault when it is set (`infra/main.bicep:240-247`).
4. `azd provision`.

With a versionless secret ID, "The instances poll Key Vault at four-hour intervals to retrieve a renewed version of the certificate". The gateway identity `id-pms-appgw-<token>` holds Key Vault Secrets User and Key Vault Certificates Officer on the deployment's vault (`infra/modules/role-assignments.bicep:133-147`); a certificate in another vault needs these rights there. The deployment's vault has no public endpoint (`infra/modules/keyvault.bicep:6`), so importing into it needs a network path to its private endpoint. This procedure is untested in this artifact.

### Troubleshooting Profile C

| Error or symptom | Cause | Fix |
|---|---|---|
| `AuthorizationFailed` | Owner, or Contributor plus User Access Administrator, missing or not activated | [Rights](#rights) |
| `AuthorizationFailed` for `Microsoft.Authorization/roleDefinitions/write` | Role Based Access Control Administrator cannot create the custom role of the gateway start | `azd env set ENABLE_APPGW_SCHEDULE false`, or get Owner |
| `InsufficientQuota` | Too little model quota in the region | Check the free quota ([Model quota](#model-quota)); use another region or a model fallback ([infrastructure README](../../../infra/README.md#models)). |
| `MissingSubscriptionRegistration` | Resource provider not registered | [Resource providers](#resource-providers) |
| `RequestDisallowedByPolicy` | A policy denies a resource or setting | [Policies](#policies) |
| preprovision hook fails at the app registration | No right to register applications | [Rights](#rights), or `ENTRA_SKIP=true` for a demo |
| postdeploy: "SQL setup job did not succeed" | The SQL setup job failed (`infra/scripts/update-job-image.ps1:34`) | Read its log in Log Analytics (`ContainerAppConsoleLogs_CL`), fix the cause, then `azd deploy backend` |
| postprovision: `sqlcmd` not found | Public SQL without go-sqlcmd | `winget install sqlcmd`, then `azd hooks run postprovision` (`infra/scripts/postprovision.ps1:35-37`) |
| `APP_URL` doesn't answer; gateway `Stopped` | The gateway was stopped, for example by a cost-saving automation | Wait for the weekday start at 06:00, or `az network application-gateway start --name <NAME> --resource-group rg-<ENV_NAME>` |
| Submitting a report returns 502, or reports stay SENT after a secret change | Running revisions still use the old secret | `azd provision`, then restart the active revisions of backend and EUDAMED gateway ([Operations](./operations.md#eudamed-gateway-secrets)). |
| `/gateway/*`, `/sim/*` or `/api/integration/*` answer 403 from the internet | `BLOCK_PUBLIC_INTEGRATION_PATHS` is `true` (WAF rule `BlockPublicIntegrationPaths`); for `/sim/admin` alone, a source address outside `simAdminAllowedIpRanges` (`RestrictSimulatorAdmin`) | Intended. Open the paths only for a demo ([step 9](#9-inject-demo-signals-optional)) or a manual poll ([Operations](./operations.md#eudamed-gateway-secrets)). |
| A Key Vault with the same name exists in a deleted state | The vault name follows from subscription, environment name and region (`infra/main.bicep:277`); purge protection keeps a deleted vault for 30 days (`infra/modules/keyvault.bicep:24-25`) | Use another environment name or region, or `az keyvault recover --name <VAULT_NAME>` |
| Sign-in loop, or `AADSTS50011` | The app URL is missing as redirect URI of the app registration | `azd hooks run postprovision`; it adds the app URL as SPA redirect URI (`infra/scripts/postprovision.ps1:18-27`). |
| 403 in the web app | The user has no app role (`backend/app/auth.py:112`) | [Step 8](#8-assign-app-roles) |
| The backend reports database login errors | The SQL setup job didn't run or failed; it grants the database rights when SQL has no public access (`infra/scripts/update-job-image.ps1:22`) | `az containerapp job start --name "$(azd env get-value SQL_SETUP_JOB_NAME)" --resource-group "$(azd env get-value AZURE_RESOURCE_GROUP)"`, then restart the active backend revision, as the postdeploy hook does (`:24-38`). |
| Cases end in `AI_FAILED` | A Foundry endpoint, model deployment or agent definition is missing | Run [step 6](#6-create-the-foundry-agents) again and check Application Insights. The fail-safe described there sets a provisional deadline and asks for a manual assessment. |
| Scans and images are not extracted | Content Understanding is off, or its analyzers are missing | Check `ENABLE_CONTENT_UNDERSTANDING`: with `false` the postprovision hook skips the analyzers (`infra/scripts/postprovision.ps1:8`, `:16`); with `true`, `azd hooks run postprovision` creates them (`:65`). See [Document extraction](./configuration-reference.md#document-extraction). |
| Connector jobs deliver nothing | Egress to the external sources is blocked | Allow the addresses listed in [Connectors](../connectors.md#egress-from-azure-container-apps). |
| postprovision aborts with a timeout of `AzureCliCredential` | The Azure CLI doesn't answer within 10 seconds | [`AZURE_TOKEN_CREDENTIALS` for a single run](#azure_token_credentials-for-a-single-run) |

#### `AZURE_TOKEN_CREDENTIALS` for a single run

The setup scripts of the postprovision hook sign in with `DefaultAzureCredential` (`infra/scripts/setup_search.py:76`, `infra/scripts/setup_content_understanding.py:36`). Set to a credential name such as `AzureDeveloperCliCredential`, `AZURE_TOKEN_CREDENTIALS` makes it use only that credential, here the azd sign-in. Named values need azure-identity 1.24.0 or later in `.venv-infra`. `infra/scripts/requirements.txt` asks only for 1.19.0 or later, and the hook doesn't upgrade a version that is already installed (`infra/scripts/postprovision.ps1:61-64`, `infra/scripts/postprovision.sh:51-53`). Set the variable in the shell for one run, not with `azd env set`:

```powershell
.\.venv-infra\Scripts\python -m pip install --upgrade "azure-identity>=1.24.0"
$env:AZURE_TOKEN_CREDENTIALS = "AzureDeveloperCliCredential"
azd hooks run postprovision
Remove-Item Env:AZURE_TOKEN_CREDENTIALS
```

```bash
.venv-infra/bin/python -m pip install --upgrade "azure-identity>=1.24.0"
AZURE_TOKEN_CREDENTIALS=AzureDeveloperCliCredential azd hooks run postprovision
```

Not verified: with `AZURE_SQL_PUBLIC_ACCESS=true` the hook also runs go-sqlcmd with `--authentication-method ActiveDirectoryDefault` (`infra/scripts/postprovision.ps1:45`), which may not accept the value. `SKIP_SQL_GRANT`, `SKIP_CU` and `SKIP_SEARCH` let you run the steps one at a time (`:7`).

### Deploying into another tenant

Untested; a deployment into another tenant is open ([Test results](../../evaluation/test-results.md#54-deployments-to-azure)). Check before the first `azd up`:

- The preflight shows no RED result in that tenant and subscription.
- The four model deployments with their SKUs are available in the region, with free quota; they are fixed in `infra/modules/ai-foundry.bicep`.
- Policies: NSGs attached by policy, required tags, public network access of Search and Foundry, allowed regions and SKUs ([Policies](#policies)).
- The deployer may register applications, or `ENTRA_SKIP=true` for a demo.
- Rights for the custom role of the gateway start, or `ENABLE_APPGW_SCHEDULE=false`.
- For Profile F: Fabric capacity admins are users by UPN and service principals or managed identities by object ID ([Configuration reference](./configuration-reference.md#fabric-capacity-admins)).

### Remove the deployment

⚑ Removing a deployment deletes the PMS records it holds. The PMS documentation is part of the technical documentation and must stay available; for implantable devices "at least 15 years after the last device has been placed on the market" (Art. 10(8)). Before removal:

1. QA decides which records are exported, in which format and where they are kept; the PRRC is informed. Cohors has no export procedure (see [Known differences](#known-differences)).
2. Export the records and check the export.

Then remove the app registration and the resources:

```powershell
az ad app delete --id "$(azd env get-value ENTRA_CLIENT_ID)"
azd down
```

- Run `azd down` without `--purge`. The Key Vault has purge protection (`infra/modules/keyvault.bicep:25`): "When purge protection is enabled, it cannot be disabled or overridden by anyone including Microsoft." and "You will not be able to permanently delete or purge a key vault until the retention period elapses." The retention is 30 days (`:24`); within it, a new deployment with the same environment name and region fails on the vault name, see [Troubleshooting Profile C](#troubleshooting-profile-c).
- The WORM policies on `sqldbledgerdigests` and `evidence` are unlocked (`infra/modules/storage.bicep:73-95`), and "Unlocked policies don't provide delete protection." Don't rely on them to keep records after removal.
- The custom role of the gateway start is a subscription resource. Whether it survives the deletion of the resource group was not tested (open); check after `azd down`:

```powershell
az role definition list --custom-role-only true --query "[?starts_with(roleName,'PMS AppGW Start Operator')].roleName" -o tsv
az role definition delete --name "<ROLE_NAME>"
```

- Profile F: delete the Fabric workspace in the Fabric portal; it is not part of the resource group. The capacity is in the resource group and goes with `azd down`.
- On your machine, delete `.azure/<ENV_NAME>/` (it holds the certificate and its password), `.venv`, `.venv-infra`, `.venv-fabric` and `fabric/config.json`.

## Profile F: Fabric add-on

Profile F adds Microsoft Fabric to Profile C ([ADR-005](../../decisions/ADR-005-fabric-onelake-extension.md)): a Fabric capacity, a VNet data gateway, a mirrored copy of the Azure SQL database in OneLake, analytics views, the semantic model `PmsAnalytics`, the ontology `PmsOntology` and a data agent. With it, the backend computes trends and rates for the trend report (MDR Art. 88) from Fabric. Azure SQL stays the system of record; while mirroring doesn't run, the backend computes on Azure SQL (`calc_source = sql_fallback`, [Fabric README](../../../fabric/README.md#setup-sequence), setup step 4). The ontology is a preview feature.

Fabric stays off until every proof in [Go/no-go before switching Fabric on](#gono-go-before-switching-fabric-on) exists.

### Before you start with Profile F

| Need | Detail | Source |
|---|---|---|
| Profile C | deployed and released | [Profile C](#profile-c-azure-core) |
| Fabric tenant settings | A Fabric administrator turns on: *Service principals can call Fabric public APIs*; *Users can access data stored in OneLake with apps external to Fabric*; *Users can create Fabric items*; *Users can create Ontology (preview) items*; *Users can use Copilot and other features powered by Azure OpenAI*; *Capacities can be designated as Fabric Copilot capacities*; *Service principals can create workspaces, connections, and deployment pipelines*. "It can take up to 15 minutes for a setting change to take effect"; the data agent settings "might take up to one hour to take effect". | Microsoft Learn, see [Sources](#sources) |
| Capacity size | F2 by default (`infra/main.bicep:215-217`). For VNet data gateways: "For F SKUs, we recommend that you use F8 and above, but all F SKUs work." In the pilot, F2 used 3–12% of its billable capacity units in a daytime window from about 11:00, without throttling or overage (measured 2026-11-23, [Test results](../../evaluation/test-results.md#51-fabric-f2-load)); the load at night and at weekends, and whether F2 is enough under production load, is open. | Microsoft Learn; Test results |
| Cost | The capacity is billed while it is active and can be paused. The gateway uses a "fixed CU consumption rate of 4CUs per gateway member", and "The billing model bills per minute and doesn't round up." Estimates: [Cost model](./cost-model.md). | Microsoft Learn |
| Running capacity | "The Fabric capacity needs to be active and running. A paused or deleted capacity will affect Mirroring and no data will be replicated." The schedule pauses the capacity from Friday 20:00 (`FABRIC_PAUSE_MODE=weekend`; `nightly` also Monday to Friday 20:00) and resumes it Monday to Friday at 06:00 Europe/Berlin if it is paused; then it restarts mirroring unless it is already running, starting or initializing. | Microsoft Learn; `infra/modules/fabric-schedule.bicep` |
| Address space | A free /27 for the gateway subnet `fabric-gw` (`FABRIC_GATEWAY_SUBNET_PREFIX`, `infra/main.bicep:232`). Keep it set for every later `azd provision`; when it is empty, the VNet is deployed without the subnet (`infra/modules/network.bicep:144-148`). | |
| Resource providers | `Microsoft.Fabric`; `Microsoft.PowerPlatform`, which an owner registers | [Resource providers](#resource-providers) |
| Setup machine | Python 3.10 or later; `az login` as an account that is or becomes workspace admin ([Fabric README](../../../fabric/README.md#prerequisites), prerequisite 5); Microsoft ODBC Driver 18 for SQL Server for the views (`fabric/scripts/setup_fabric.py:991`), or `--skip-views` | |

Run the preflight for Profile F. It adds a check of the subnet prefix and a reminder of the tenant settings, which it cannot read, so that reminder is always YELLOW (`scripts/preflight.py:1060-1076`):

```powershell
python scripts/preflight.py --profile F --location swedencentral
```

### Steps for Profile F

```mermaid
flowchart TD
  cap["azd provision with<br/>Fabric capacity"] --> portal["Portal: VNet data gateway,<br/>SQL connection"]
  portal --> setup["Run setup_fabric.py"]
  setup --> exit{"Exit code?"}
  exit -- "3: gate open" --> manual["Do the manual action<br/>named in gate, rerun"]
  manual --> setup
  exit -- "1: error" --> fix["Fix failedStep, rerun"]
  fix --> setup
  exit -- "0: all 12 steps done" --> b1["Block 1: activation<br/>IDs only"]
  b1 --> g2{"App identity SELECT on<br/>SQL endpoint proven?"}
  g2 -- "yes" --> b2["Block 2:<br/>analyticsActivation"]
  b2 --> g3{"Data agent test with<br/>app registration passed?"}
  g3 -- "yes" --> b3["Block 3:<br/>dataAgentActivation"]
  b3 --> dep["azd deploy backend,<br/>update Foundry agents"]
  g2 -- "not yet" --> sql["Stay: backend<br/>computes on Azure SQL"]
  g3 -- "not yet" --> views["Stay: trends from<br/>the Fabric views"]
```

Diagram source: [`docs/diagrams/deployment-fabric-activation.mmd`](../../diagrams/deployment-fabric-activation.mmd).

#### F1. Create the capacity

```powershell
azd env set ENABLE_FABRIC_CAPACITY true
azd env set FABRIC_GATEWAY_SUBNET_PREFIX <SUBNET_CIDR>
azd env set FABRIC_CAPACITY_ADMIN_UPNS <ADMIN_UPN>
azd provision
```

For `<SUBNET_CIDR>` choose a free /27 in the deployment's VNet that overlaps none of its subnets, for example `10.40.6.0/27` with the default address space ([What Profile C deploys](#what-profile-c-deploys)).

Capacity admins are users by UPN; a deploying service principal is added by object ID ([Fabric capacity admins](./configuration-reference.md#fabric-capacity-admins)). `FABRIC_CAPACITY_ID` then holds the Azure resource ID of the capacity (`infra/main.bicep:1062`). The setup needs the Fabric capacity ID instead, a GUID:

```powershell
az rest --method get --url https://api.fabric.microsoft.com/v1/capacities --resource https://api.fabric.microsoft.com --query "value[].{name:displayName,id:id,state:state}" -o table
```

#### F2. Create the gateway and connection

In the Fabric portal ([Fabric README](../../../fabric/README.md#prerequisites), prerequisite 4, and [setup step 3](../../../fabric/README.md#setup-sequence)):

1. Create a VNet data gateway in the subnet `fabric-gw` of the deployment's VNet.
2. Create a connection of type *Azure SQL Database* through this gateway (Settings, then Manage connections and gateways), with the workspace identity or an organisational account. The connection's principal needs the database rights prepared in `infra/scripts/sql-grant.sql` and described in `fabric/mirroring/README.md`. Test the connection in the portal.
3. Create the setup configuration:

```powershell
Copy-Item fabric/config.sample.json fabric/config.json   # bash: cp
```

Fill in `capacityId` with the GUID from F1, `connectionId` with the connection from step 2, and `mirroring.sqlServerPrincipalId` with the value of `azd env get-value AZURE_SQL_SERVER_PRINCIPAL_ID`. The other values can stay: workspace `ws-pms-pilot`, mirrored database `mdb_pms_sql`, database `pmsdb`, schema `pms`, 24 source tables and the semantic model `PmsAnalytics` (`fabric/config.sample.json:5-40`). `fabric/config.json` holds IDs of your tenant and is not git-ignored; don't commit it.

#### F3. Run setup_fabric.py

```powershell
python -m venv .venv-fabric
.venv-fabric\Scripts\pip install -r fabric/scripts/requirements.txt
.venv-fabric\Scripts\python fabric/scripts/setup_fabric.py --config fabric/config.json
```

In bash use `.venv-fabric/bin/`. All steps are idempotent, so run the script again after every fix or gate action ([Fabric README](../../../fabric/README.md#setup-sequence), setup step 4). For example, it reuses a workspace of the same name and assigns the capacity only if needed (`fabric/scripts/setup_fabric.py:1060-1093`). Its exit code says what to do:

- **0**: all steps done. The output contains the three blocks `activation`, `analyticsActivation` and `dataAgentActivation`.
- **1**: error. The output names `failedStep`, `error`, `httpStatus` and `operationState`. Fix the cause and run it again.
- **3**: a gate is open. The output's `gate` names a manual action. Do it and run the script again.

| Gate | Meaning | Action |
|---|---|---|
| `sql-mi-permission` | The identity of the Azure SQL server has no Read and Write on the mirrored database; the REST API cannot set this. Mirroring starts only after this gate. | Mirrored database, then Manage permissions: add the SQL server identity with Read and Write, then run again with `--sql-mi-item-permission-confirmed`. Or run again with `--grant-sql-mi-workspace-role`, which gives it the workspace role Contributor: more rights than Read and Write on the mirrored database, so decide this deliberately (`fabric/scripts/setup_fabric.py:37`, `:1155`, `:1405-1406`). |
| `workspace`, `start-mirroring`, `table-status`, `sql-endpoint` | Not ready within `--wait-seconds` (default 900; polling every `--poll-interval`, default 15 seconds) | Wait and run again, or raise `--wait-seconds`. |
| `ontology-context` | The data agent doesn't use the ontology yet | Data agent, then Sources, Add sources, Add an ontology: `PmsOntology`. Keep the mirrored database source, select all tables of `PmsAnalytics`, Publish. Then choose *Download ontology context* on `PmsOntology` and run again with `--verify-ontology-context <FILE>`. The gate also fails while the published source holds orphaned schema nodes of earlier runs; publish again. |

Source: [Fabric README](../../../fabric/README.md#setup-sequence), setup step 4; `fabric/scripts/setup_fabric.py:1400-1411`.

#### F4. Activate in three blocks

Give two identities the workspace role Contributor in the Fabric portal (Manage access) first: `id-pms-apps-<token>`, so that the apps can query the SQL endpoint, and `id-pms-fabricops-<token>`, so that the schedule can restart mirroring after the pause ([Fabric README](../../../fabric/README.md#setup-sequence), setup step 5).

Then run the blocks from the output of F3, each only after its gate:

| Block | Gate | Commands | Effect |
|---|---|---|---|
| 1 `activation` | none | `azd env set` for `FABRIC_WORKSPACE_ID`, `FABRIC_SQL_ENDPOINT`, `FABRIC_SQL_DATABASE`, `FABRIC_MIRRORED_DATABASE_ID` and, if present, `FABRIC_DATA_AGENT_ID`; then `azd provision` | Writes IDs and switches nothing on (`fabric/scripts/setup_fabric.py:994-1012`). |
| 2 `analyticsActivation` ⚑ | A SELECT by the app identity `id-pms-apps-<token>` on the SQL endpoint is proven | `azd env set FABRIC_ANALYTICS_ENABLED true`; `azd provision` | The backend computes trends and rates from Fabric. |
| 3 `dataAgentActivation` ⚑ | Gate `ontology-context` passed, and a test of the data agent with the app registration (service principal) succeeded | `azd env set FABRIC_DATA_AGENT_ENDPOINT <URL>`; `azd env set FABRIC_DATA_AGENT_CLIENT_ID <APP_ID>`; `azd env set FABRIC_DATA_AGENT_ENABLED true`; `azd provision` | The agents can query the data agent. |

`<URL>` is the endpoint of the published data agent from the portal; `<APP_ID>` is the application ID of the app registration. Set both together ([Fabric README](../../../fabric/README.md#setup-sequence), setup step 5): without the client ID, the backend calls the data agent with its managed identity (`backend/app/agents/fabric_retrieval.py:70-72`); without the endpoint, it never calls the data agent (`:60-63`). No test procedure for the data agent is documented, so its proof is PENDING ([Test results](../../evaluation/test-results.md#7-pending-and-open)). Leave `FABRIC_DATA_AGENT_CONNECTION_NAME` unset: in Azure a non-empty value switches the data agent tool on without block 3 (`infra/main.bicep:582`).

Data protection: the data agent keeps conversation history for up to 28 days unless it is deleted (Microsoft Learn, "Configure Fabric data agent tenant settings", see [Sources](#sources)). Add this store to your data register before block 3.

After blocks 2 and 3, deploy the backend and update the agents ([Fabric README](../../../fabric/README.md#setup-sequence), setup step 5):

```powershell
azd deploy backend
.venv\Scripts\python foundry/scripts/create_or_update_agents.py
```

`FABRIC_HEARTBEAT_SECONDS` (default `0`, off) lets the backend write a heartbeat that shows how fresh the mirrored data is; the pilot value is 300 seconds ([Fabric README](../../../fabric/README.md#setup-sequence), setup step 5). Every beat is replicated, so the gateway stays busy; the load it causes was not measured (open). Details: [Configuration reference](./configuration-reference.md#fabric-data-access-profile-f).

### Go/no-go before switching Fabric on

Blocks 2 and 3 need all eight proofs. If one is missing, Fabric stays off.

| # | Proof | How it is shown |
|---|---|---|
| 1 | The code contains the Fabric gates | Commit of the deployed code; `python fabric/scripts/setup_fabric.py --help` lists `--sql-mi-item-permission-confirmed` and `--verify-ontology-context` |
| 2 | Tenant settings on, capacity active, operation on weekdays | Export or screenshot of the admin portal; capacity state Active |
| 3 | Gateway and connection | `connectionId` in `fabric/config.json`; connection test in the portal passed |
| 4 | Replication rights | Gate `sql-mi-permission` passed; granted permissions recorded |
| 5 | Mirroring runs; every source table is `Replicating` | Gates `start-mirroring` and `table-status` passed |
| 6 | The ontology is a source of the data agent | Gate `ontology-context` passed; exit code 0 |
| 7 | Consistency and freshness | Consistency check with exit code 0; freshness `current` |
| 8 | Sizing of F2 and the gateway | Capacity metrics under load; open. Daytime values of the pilot: [Test results](../../evaluation/test-results.md#51-fabric-f2-load) |

The consistency check compares Fabric with Azure SQL. Run it on a weekday while mirroring runs (untested in this artifact):

```powershell
az containerapp exec --name "$(azd env get-value SERVICE_BACKEND_NAME)" --resource-group "$(azd env get-value AZURE_RESOURCE_GROUP)" --command "python -m app.jobs.fabric_consistency"
```

Exit code 0 means consistent, 1 differences, 2 not conclusive because the mirror lags or the data changed during the check (`backend/app/jobs/fabric_consistency.py:85-89`, `:103-107`, `:130-132`).

### Switch Fabric off

⚑ Switching off moves trend calculation back to Azure SQL:

```powershell
azd env set FABRIC_DATA_AGENT_ENABLED false
azd env set FABRIC_ANALYTICS_ENABLED false
azd provision
azd deploy backend
.venv\Scripts\python foundry/scripts/create_or_update_agents.py
```

If `FABRIC_DATA_AGENT_CONNECTION_NAME` was set, delete its line from `.azure/<ENV_NAME>/.env` before `azd provision`. `ENABLE_FABRIC_CAPACITY=false` doesn't delete an existing capacity, because the deployment is incremental. To stop its cost, delete it:

```powershell
az resource delete --ids "$(azd env get-value FABRIC_CAPACITY_ID)"
```

### Troubleshooting Profile F

| Symptom | Cause | Fix |
|---|---|---|
| Exit code 3 | A gate is open | [F3](#f3-run-setup_fabricpy) gate table |
| Exit code 1 with `httpStatus` 401 or 403 | Tenant setting off or not yet in effect, or no workspace admin | Check the tenant settings and wait up to an hour; sign in as workspace admin. |
| The workspace doesn't get the capacity | `capacityId` holds the Azure resource ID instead of the Fabric GUID | Use the GUID from [F1](#f1-create-the-capacity). |
| Gateway offline after `azd provision`; subnet `fabric-gw` gone | `FABRIC_GATEWAY_SUBNET_PREFIX` empty | Set it again and run `azd provision`. |
| No replication at the weekend | Capacity paused by the schedule | Expected; it resumes Monday to Friday at 06:00 Europe/Berlin. |
| Mirroring doesn't restart after the pause | `id-pms-fabricops-<token>` lacks Contributor, or `FABRIC_MIRRORED_DATABASE_ID` missing | Grant the role; run block 1. |
| The mirrored database is *Paused*; `setup_fabric.py` aborts | Replication was paused, for example by a capacity pause | Select **Resume replication** for the mirrored database in the Fabric portal; the script doesn't resume it itself (`fabric/scripts/setup_fabric.py:882-883`). See [Operations](./operations.md#fabric-capacity-pause). |
| Backend keeps computing on Azure SQL (`sql_fallback`) | Mirroring not running, or `id-pms-apps-<token>` lacks its workspace role | Check mirroring; grant the role. |
| View deployment fails with an ODBC error | ODBC Driver 18 missing on the setup machine | Install it, or run with `--skip-views` and deploy the views later. |
| Consistency check returns 2 | The mirror lags | Run it again later on a weekday. |

## Profile H: hybrid, experimental

Profile H would run the local stack with Foundry models instead of mock agents. It is untested, and these obstacles are known:

- The backend authenticates with `DefaultAzureCredential`. Inside a container there is no `az login`, so it would need `AZURE_CLIENT_ID`, `AZURE_TENANT_ID` and `AZURE_CLIENT_SECRET` of a service principal; or the backend runs on the host after `az login`.
- Only Foundry and Azure AI Search accept public traffic (`infra/modules/ai-foundry.bicep:65`, `:69`; `infra/modules/search.bicep:29`). Storage, Key Vault and SQL are reachable only through private endpoints.
- `azd env get-values > .env`, as in the [Foundry README](../../../foundry/README.md#usage), section "Usage", overwrites the `.env` that Compose reads. It also drops `MSSQL_SA_PASSWORD`, so Compose stops, and copies the Azure EUDAMED gateway secrets into a local file.

The agent settings are in the [Configuration reference](./configuration-reference.md#agents-and-models).

## Known differences

Facts found while writing this page; proposals for fixes are tracked outside this page.

- The header of `docker-compose.yml:1-2` (German) says to create `.env` from `.env.example` with the three required values and then to start the stack with `docker compose up --build`; this page writes `.env` in one command and adds `--detach --wait`, so that the start returns once all four services are healthy.
- The [infrastructure README](../../../infra/README.md), section "Costs (pilot)", removes a deployment with `azd down --purge`. The Key Vault has purge protection (`infra/modules/keyvault.bicep:25`), so it cannot be purged before its retention ends; this page uses `azd down` without `--purge`.
- `fabric/config.sample.json:4` takes `capacityId` from `azd env get-values`. There, `FABRIC_CAPACITY_ID` is an Azure resource ID (`infra/main.bicep:1062`), while `setup_fabric.py` compares the Fabric capacity GUID (`fabric/scripts/setup_fabric.py:1081-1083`, `:1091`). This page uses the GUID.
- `infra/scripts/entra-app.ps1:6` describes the deployer role assignment as optional with `ENTRA_ASSIGN_DEPLOYER_ROLES=true`; the hook does it by default (`:75`).
- The [Fabric README](../../../fabric/README.md#setup-sequence), setup step 5, requires a data agent test with the app registration but gives no procedure.
- The self-signed gateway certificate is valid for 12 months and nothing renews it (`infra/scripts/appgw-cert.ps1:26`).
- `.gitignore` covers `.venv/`, `.env` and `.azure/` (`:7`, `:18`, `:27`), but not `.venv-infra/`, `.venv-fabric/` or `fabric/config.json`.
- The custom role of the gateway start is missing from the removal steps of the infrastructure README.
- Models, SKUs and capacities are fixed in `infra/modules/ai-foundry.bicep:20-47` and are not parameters.
- The [Foundry README](../../../foundry/README.md#usage), section "Usage", writes `azd env get-values > .env`, which overwrites the `.env` of the local stack. It also drops `MSSQL_SA_PASSWORD`, so Compose stops, and copies the Azure EUDAMED gateway secrets into a local file.
- The preflight doesn't check the ODBC driver that the Fabric views need.
- `create_or_update_agents.py --dry-run` still copies the prompt files into the backend (`:262`, `:266`).
- The WORM policies on `sqldbledgerdigests` and `evidence` are unlocked (`infra/modules/storage.bicep:73-95`).
- Cohors has no export procedure for PMS records before removal.
- The app registration pre-authorizes only its own app (`infra/scripts/entra-app.ps1:71`), so a CLI token for `inject.py` against Azure may need consent.
- Without `ALERT_EMAIL` the alert rules have no receivers (`infra/modules/alerts.bicep:16`).
- Differences between the settings and their documentation are listed in the [Configuration reference](./configuration-reference.md#known-differences).

## Sources

- Regulation (EU) 2017/745 (MDR), consolidated version of 10 January 2025, Art. 10, 15, 83 and 88: [EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110), accessed 2026-11-23.
- Microsoft Learn, "Docker: Run Containers for SQL Server on Linux": [learn.microsoft.com](https://learn.microsoft.com/en-us/sql/linux/install-upgrade/quickstart-install-docker), accessed 2026-11-24.
- Docker Docs, "docker compose up": [docs.docker.com](https://docs.docker.com/reference/cli/docker/compose/up/), accessed 2026-11-24.
- Docker Docs, "Specify a project name": [docs.docker.com](https://docs.docker.com/compose/how-tos/project-name/), accessed 2026-11-24.
- Docker Docs, "Merge Compose files": [docs.docker.com](https://docs.docker.com/reference/compose-file/merge/), accessed 2026-11-24.
- Microsoft Learn, "Azure resource providers and types": [learn.microsoft.com](https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/resource-providers-and-types), accessed 2026-11-24.
- Microsoft Learn, "Azure custom roles": [learn.microsoft.com](https://learn.microsoft.com/en-us/azure/role-based-access-control/custom-roles), accessed 2026-11-24.
- Microsoft Learn, "Azure built-in roles for Privileged" (actions of Role Based Access Control Administrator): [learn.microsoft.com](https://learn.microsoft.com/en-us/azure/role-based-access-control/built-in-roles/privileged), accessed 2026-11-24.
- Microsoft Learn, "Manage users and groups assignment to an application": [learn.microsoft.com](https://learn.microsoft.com/en-us/entra/identity/enterprise-apps/assign-user-or-group-access-portal), accessed 2026-11-24.
- GitHub, Azure/azure-dev, `cli/azd/internal/cmd/provision_graph.go` (the preview runs no hooks): [github.com](https://github.com/Azure/azure-dev/blob/main/cli/azd/internal/cmd/provision_graph.go), accessed 2026-11-24.
- Microsoft Learn, "TLS termination with Azure Key Vault certificates": [learn.microsoft.com](https://learn.microsoft.com/en-us/azure/application-gateway/key-vault-certs), accessed 2026-11-24.
- Microsoft Learn, "Azure Key Vault recovery overview": [learn.microsoft.com](https://learn.microsoft.com/en-us/azure/key-vault/general/key-vault-recovery), accessed 2026-11-24.
- Microsoft Learn, "Credential chains in the Azure Identity library for Python" (`AZURE_TOKEN_CREDENTIALS`): [learn.microsoft.com](https://learn.microsoft.com/en-us/azure/developer/python/sdk/authentication/credential-chains), accessed 2026-11-28.
- Microsoft Learn, "Container-level WORM policies for immutable blob data": [learn.microsoft.com](https://learn.microsoft.com/en-us/azure/storage/blobs/immutable-container-level-worm-policies), accessed 2026-11-24.
- Microsoft Learn, "About tenant settings" (Microsoft Fabric): [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/admin/about-tenant-settings), accessed 2026-11-24.
- Microsoft Learn, "Tenant settings index" (names of the Fabric tenant settings): [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/admin/tenant-settings-index), accessed 2026-11-24.
- Microsoft Learn, "Configure Fabric data agent tenant settings" (also the 28-day conversation history): [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-science/data-agent-tenant-settings), accessed 2026-11-24 and 2026-11-28.
- Microsoft Learn, "What is a virtual network (VNet) data gateway": [learn.microsoft.com](https://learn.microsoft.com/en-us/data-integration/vnet/overview), accessed 2026-11-24.
- Microsoft Learn, "Virtual network data gateways capacity consumption": [learn.microsoft.com](https://learn.microsoft.com/en-us/data-integration/vnet/data-gateway-business-model), accessed 2026-11-24.
- Microsoft Learn, "Pause and resume your Fabric capacity": [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/enterprise/pause-resume), accessed 2026-11-24.
- Microsoft Learn, "Tutorial: Configure Microsoft Fabric Mirrored Databases From Azure SQL Database": [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/azure-sql-database-tutorial), accessed 2026-11-24.
- Reference run, 2026-11-24: measured values in [Reference run](#reference-run).
- New installation in Azure with the release state, 2026-11-25: durations and first-deployment behaviour in [step 5](#5-deploy-with-azd-up).
- Code and templates of this repository, state of 2026-11-24, and of 2026-11-28 for content merged from the former installation guide; file and line in each table.

## Related

- [Configuration reference](./configuration-reference.md): every setting with default, effect, profile and source
- [Operations](./operations.md): running, monitoring and recovering a deployment
- [`.env.example`](../../../.env.example): template for Profile L
- [`scripts/preflight.py`](../../../scripts/preflight.py): read-only checks before a deployment
- [Sample scenarios](../../../samples/SCENARIOS.md): synthetic signals and what they show
- [Cost model](./cost-model.md)
- [Test results](../../evaluation/test-results.md)
- [Security and compliance](../architecture/security-and-compliance.md)
- [ADR-005: Fabric and OneLake as the extension layer for external systems](../../decisions/ADR-005-fabric-onelake-extension.md)
- [Infrastructure README](../../../infra/README.md)
- [Fabric README](../../../fabric/README.md)
- [Foundry README](../../../foundry/README.md)
