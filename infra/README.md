# PMS prototype infrastructure (Azure, azd + Bicep)

This directory provisions the complete Azure platform of the post-market surveillance prototype for
class III implants (EU, IE, GB, NI) with the **Azure Developer CLI (azd)** and **Bicep**. It is based on the approved
architecture concept (sections 6, 8–11).

## Architecture (pilot)

```
Internet ──HTTPS──▶ Application Gateway WAF_v2 (OWASP DRS 2.1 + Bot Manager, Prevention)
                      │  /            → ca-pms-frontend        (nginx, port 80)
                      │  /api*        → ca-pms-backend         (FastAPI, port 8000)
                      │  /gateway/*,  → ca-pms-eudamed-gateway (port 8100; /sim/admin* off by default, optionally IP-restricted;
                      │  /sim/*         can be blocked together with /api/integration* via BLOCK_PUBLIC_INTEGRATION_PATHS)
                      ▼
           VNet: snet-appgw (/24) ─── snet-aca (/23, delegated) ── Container Apps Environment (internal, Workload Profile Consumption)
                                                                  └─ Container Apps Job caj-pms-deadline-watch (cron */15)
                                                                  └─ Jobs caj-pms-fsn-fetch / caj-pms-masterdata-sync / caj-pms-literature-watch (egress to authority, EUDAMED and literature APIs)
           User-assigned Managed Identity ──RBAC──▶ Azure SQL (Entra-only, ledger, digest → WORM storage)
                                                ├─▶ Storage (raw-signals, evidence, reports, knowledge, ledger digests)
                                                ├─▶ Key Vault, ACR
                                                ├─▶ Microsoft Foundry (AI Services + project, gpt-6.2-astra / gpt-6.1-sol / gpt-6.1-terra / text-embedding-3-large)
                                                ├─▶ Content Understanding (optional, scans/images only; same AI Services resource)
                                                └─▶ Azure AI Search (Foundry IQ knowledge bases + index historical-signals)
           Log Analytics + Application Insights (workspace-based) ◀── Diagnostics (App GW/WAF, ACA, SQL, AI, Search, KV, Storage)
           Workbook "PMS Operations", alert rules
```

The **only public entry point** is the public IP of the Application Gateway. The container apps are reachable only within the VNet
(internal environment and private DNS zone). **Azure SQL** is reachable only via a private endpoint (subnet `pe`,
DNS zone `privatelink.database.windows.net`), because an organisation policy (Azure Policy, effect Modify)
can forcibly disable public access (`sqlPublicAccess=false`). Storage and Key Vault are likewise reachable only via private
endpoints in subnet `pe`, because such policies can switch off public access there too. The other PaaS services
(AI Services, Search, ACR) remain reachable via public endpoints for the pilot, secured by Entra auth and RBAC;
local keys and SAS are disabled where possible. Private endpoints for these services, firewall and VPN are **Phase 2**
(see below).

## Modules

| File | Content |
|---|---|
| `main.bicep` | Orchestration (subscription scope, resource group `rg-<env>`), environment variables of all containers and outputs for azd |
| `modules/network.bicep` | VNet, subnets `snet-appgw`/`snet-aca` and NSGs (rules required by App GW v2) |
| `modules/aca-environment.bicep`, `aca-private-dns.bicep` | Internal Container Apps environment with Log Analytics and a private DNS zone for the environment domain |
| `modules/container-app.bicep`, `container-job.bicep`, `fetch-container-image.bicep` | Container apps (ingress in the VNet, health probes) and deadline job (cron) |
| `modules/appgw.bicep`, `appgw-cert-bootstrap.bicep` | Application Gateway WAF_v2 with WAF policy, path routing, probes, HTTP→HTTPS redirect; self-signed certificate as PFX (hook) or bootstrap in the Key Vault (deployment script, only without a public-access policy) |
| `modules/private-endpoint.bicep` | Private endpoint + privatelink DNS zone (Key Vault, Blob); SQL PE in `sql.bicep` |
| `modules/sql.bicep`, `sql-ledger-digest.bicep` | Azure SQL (serverless GP_S_Gen5_2, Entra-only), auditing and automatic ledger digest storage |
| `modules/storage.bicep` | Storage (ZRS, no shared key) with containers and **time-based immutability (WORM)** for `sqldbledgerdigests` and `evidence` |
| `modules/keyvault.bicep`, `acr.bicep`, `identity.bicep`, `role-assignments.bicep` | Key Vault (RBAC), ACR Basic, UAMI and all role assignments |
| `modules/ai-foundry.bicep` | AI Services (`kind: AIServices`, project management enabled), Foundry project, model deployments, connections (App Insights, AI Search, Storage) |
| `modules/search.bicep` | Azure AI Search (Basic, semantic ranker, managed identity) |
| `modules/monitoring.bicep`, `workbook.bicep`, `alerts.bicep` | Log Analytics, Application Insights, workbook "PMS Operations", action group and alerts |
| `content-understanding/*.json` | Analyzer schemas `pms_clinical_letter`, `pms_hospital_report` |
| `search/pms-search.json` | Index `historical-signals`, knowledge sources and knowledge bases (Foundry IQ) |
| `scripts/` | azd hooks (Entra app, SQL grants, CU analyzers, Search/Foundry IQ, job image update) |

## Prerequisites

- Azure subscription with the rights **Owner** or **Contributor + User Access Administrator** (for the role assignments).
- Entra ID rights to create app registrations (Application Developer). Alternatively `ENTRA_SKIP=true` for the demo login.
- Tools: [azd](https://aka.ms/azd) ≥ 1.10, Azure CLI ≥ 2.60, PowerShell 7 (Windows) or bash, Python ≥ 3.10,
  [go-sqlcmd](https://learn.microsoft.com/sql/tools/sqlcmd/go-sqlcmd-utility) (`winget install sqlcmd`).
- Sufficient quota (DataZoneStandard) for `gpt-6.2-astra` (50k TPM), `gpt-6.1-sol` (100k TPM), `gpt-6.1-terra`
  (100k TPM) and `text-embedding-3-large` (Standard, 50k TPM) in the target region. Checked on 2026-11-20 in swedencentral:
  all available; DataZone quota (free/limit): astra 667k, sol 333k, terra 667k TPM.
- The folders `backend/`, `eudamed-gateway/` and `frontend/` with Dockerfile from workstreams A–C.

## Deployment

```powershell
azd auth login
az login                                   # used by the hooks (Graph, sqlcmd, az rest)
azd env new <env>
azd env set AZURE_LOCATION swedencentral   # optional, default
azd env set ALERT_EMAIL pms-ops@example.com   # optional
azd up                                     # = provision (incl. hooks) + deploy
```

Only for demos with the EUDAMED mailbox page, additionally set `azd env set SIM_ADMIN_ENABLED true` before `azd up`; the
simulator admin of the gateway is off by default.

`azd up` runs these steps:

1. **preprovision**, `scripts/entra-app.(ps1|sh)`: Creates the app registration `pms-pilot-<env>`, with the app roles
   `MedicalReviewer`, `RAReviewer`, `PRRC`, `Auditor` and `Admin`, the scope `access_as_user`, the service principal and
   the assignment of the role `Admin` to the executing user. It then sets `ENTRA_CLIENT_ID`, `ENTRA_API_SCOPE`
   and `ENTRA_APP_OBJECT_ID` in the azd environment. With `ENTRA_SKIP=true` the step is skipped, and the app runs with
   `AUTH_MODE=demo`. Independently of this (also with `ENTRA_SKIP=true`), the hook first generates the TLS bootstrap certificate
   and the gateway secrets (see below).
2. **provision**: Bicep deployment at subscription level.
3. **postprovision**, `scripts/postprovision.(ps1|sh)`:
   - adds the App Gateway URL as SPA redirect URI to the app registration;
   - creates a contained user for the UAMI in Azure SQL (`db_datareader`, `db_datawriter`, `db_ddladmin`,
     `EXECUTE`, `VIEW DATABASE STATE`/`VIEW LEDGER CONTENT`), see `scripts/sql-grant.sql`. This happens only with
     `sqlPublicAccess=true` (then briefly with a firewall rule for the client IP). Default (private SQL): the Entra SQL admin is the
     UAMI `id-pms-sqladmin-<token>`; the **backend postdeploy hook** (`scripts/update-job-image.ps1`) starts the manual
     Container Apps job `caj-pms-sql-setup` (`python -m app.jobs.sql_setup`, `backend/db/grants.sql`, `CREATE USER … WITH SID … TYPE = E`)
     in the VNet and then restarts the backend revision. Skip with `SKIP_SQL_GRANT=true`.
     LTR backups cannot be combined with serverless auto-pause and are only created with `autoPauseDelayMinutes=-1`;
   - sets the Content Understanding defaults (model deployments) and creates the analyzers `pms_clinical_letter` and
     `pms_hospital_report`. Skip with `SKIP_CU=true`; skipped automatically when CU is disabled
     (`ENABLE_CONTENT_UNDERSTANDING=false` → output `CU_ENABLED=false`);
   - creates the index `historical-signals` in AI Search, plus the knowledge sources (regulatory corpus,
     product knowledge, literature, historical signals) and the knowledge bases `kb-pms-regulatory` and `kb-pms-product`
     (Foundry IQ, REST API `2026-10-01`) (`SKIP_SEARCH=true`).
4. **deploy**: remote build of the three images in ACR (`remoteBuild: true`, Docker not needed locally) and update of the container apps.
   The backend's `postdeploy` hook sets the same image on the job `caj-pms-deadline-watch` and on the connector jobs
   (`CONNECTOR_JOB_NAMES`: FSN fetch `FSN_FETCH_CRON`, EUDAMED reconciliation `MASTERDATA_SYNC_CRON`, literature monitoring
   `LITERATURE_FETCH_CRON`; for egress FQDNs see `docs/connectors-fsn-eudamed-literature.md`).

Individual hooks can be run again: `azd hooks run postprovision`.

The application is then reachable at `APP_URL` (`azd env get-value APP_URL`). Without a certificate of its own, the
pilot uses a **self-signed bootstrap certificate**, so the browser shows a warning. The preprovision hook
(`scripts/appgw-cert.ps1|sh`) generates it locally and passes it as PFX (`APP_GATEWAY_CERT_PFX`/`_PASSWORD` in the azd environment),
because Key Vault and Storage have no public access (an organisation policy can switch it off; private endpoints `vault`/`blob` in subnet `pe`)
and the deployment script cannot run there. A certificate of your own is
stored as follows: import the certificate into the Key Vault, then
`azd env set APP_GATEWAY_CERT_SECRET_ID https://<kv>.vault.azure.net/secrets/<name>` and `azd provision`.

**Gateway secrets.** The machine-to-machine calls between the backend and the EUDAMED gateway are authenticated.
The backend sends the header `X-API-Key` (`GATEWAY_API_KEY`) to `/gateway/*`; in mode `SIMULATOR` the gateway and the
simulator use the same key between themselves (`/sim/as4/msh`, `/gateway/as4/inbound`). The gateway
signs its acknowledgements to `/api/integration/eudamed/ack` with HMAC-SHA256 over timestamp and body
(`GATEWAY_ACK_SECRET`, headers `X-Gateway-Timestamp`/`X-Gateway-Signature`, window ±300 s). If a secret is missing,
the services reject the calls (fail closed, also with `AUTH_MODE=demo`). The preprovision hook `scripts/gateway-secrets.(ps1|sh)`
generates both values (32 random bytes each, hex) only if they are missing from the azd environment. Bicep passes them as
`@secure()` parameters and Container Apps secrets (`gateway-api-key`, `gateway-ack-secret`) only to `ca-pms-backend` and
`ca-pms-eudamed-gateway`, not to the frontend and the jobs. The browser path `/sim/admin*` (EUDAMED mailbox page) remains without
a key and is therefore off by default (`SIM_ADMIN_ENABLED=false`, 404). For demos, it is switched on deliberately
(`azd env set SIM_ADMIN_ENABLED true`, then `azd provision`) and the source IPs are restricted with `simAdminAllowedIpRanges`.
`azd provision --preview` runs no hooks; for the preview, azd therefore generates placeholder values (`@metadata` with
`azd.type: generate` in `main.bicep`), so that it does not prompt. `azd provision` and `azd up` use the hook values.
Rotation: `azd env set GATEWAY_API_KEY <new value, at least 32 characters>` (likewise `GATEWAY_ACK_SECRET`), `azd provision`,
then restart the active revisions of both apps (`az containerapp revision restart`), because changed secrets do not reach running
revisions. Until then, calls can fail with 401; acknowledgements that were not delivered are fetched afterwards by
`POST /api/integration/eudamed/poll`. Roles with `Microsoft.App/containerApps/listSecrets/action` (e.g. Contributor)
can read the values in plain text.

### Fabric (after the infrastructure deployment)

See `fabric/README.md` and `docs/fabric-foundry-iq-target-architecture.md`. Summary:

1. `azd env set ENABLE_FABRIC_CAPACITY true`, `FABRIC_GATEWAY_SUBNET_PREFIX 10.40.6.0/27`, `FABRIC_CAPACITY_ADMIN_UPNS <upn>` and
   `ENABLE_FABRIC_SCHEDULE true`, then `azd provision`. This creates the F2 capacity (`modules/fabric-capacity.bicep`), the delegated
   gateway subnet and the weekend pause (`modules/fabric-schedule.bicep`).
   For an environment that is already running, these building blocks can be added later, purely additively, with `infra/fabric-addon.bicep`
   (existing VNet as `existing`, no change to the container apps or SQL; What-if first):
   `az deployment group create -g <rg> -n fabric-addon -f infra/fabric-addon.bicep -p environmentName=<env> resourceToken=<token> fabricCapacityAdmins=[...]`.
   Afterwards the same values must be in the azd env, otherwise a later `azd provision` removes the subnet `fabric-gw` again.
   On a repeated run, pass the NSG (`fabricGatewaySubnetNsgId=<id>`) or set `deployGatewaySubnet=false`: an Azure Policy
   attaches an NSG to the subnet after it has been created, which a redeploy of the subnet without this ID would remove (What-if then shows
   `networkSecurityGroup: Delete`).

   **Policy NSGs with `azd provision`:** The same policy attaches NSGs to `pe` and `fabric-gw`. `azd provision` rewrites the VNet with
   all subnets and would remove both associations (the policy reattaches them only after 15–40 minutes). Therefore, before
   every provision, set the IDs; they are taken over unchanged:
   `azd env set PE_SUBNET_NSG_ID <id>` and `azd env set FABRIC_GATEWAY_SUBNET_NSG_ID <id>`
   (determine them with `az network vnet subnet show -g <rg> --vnet-name vnet-pms-<token> -n pe --query networkSecurityGroup.id -o tsv`).
2. In the Fabric portal, create the VNet data gateway and the SQL connection, then `python fabric/scripts/setup_fabric.py --config fabric/config.json`.
   Mirroring is the only data path to Fabric; there is no export or batch route.
3. Activation in separate steps, each only after verification (output `next` of `setup_fabric.py`):
   - `activation`: only take over the printed IDs with `azd env set`, no switch.
   - `analyticsActivation`: `FABRIC_ANALYTICS_ENABLED=true` only after a proven `SELECT` by the app MI on the SQL endpoint.
   - `dataAgentActivation`: `FABRIC_DATA_AGENT_ENDPOINT` and `FABRIC_DATA_AGENT_CLIENT_ID` only together and only after gate 11
     and a successful test with the app registration (SP test), then `FABRIC_DATA_AGENT_ENABLED=true`.
   After each block, `azd provision`.

**Working-day operation, weekend pause:** The pilot runs only on working days. Two Logic Apps (Consumption) with the managed identity
`id-pms-fabricops-<token>` (Contributor on the capacity) pause the capacity **Fri 20:00** and resume it **Mon–Fri 06:00**
(Europe/Berlin, `W. Europe Standard Time`, daylight saving time automatically). The resume run is idempotent: `resume` only if the
capacity is `Paused`; it waits until it is `Active`, queries `getMirroringStatus` and calls the Fabric REST API
`startMirroring` only if mirroring is not `Running`/`Starting`/`Initializing` (only if `FABRIC_WORKSPACE_ID` and
`FABRIC_MIRRORED_DATABASE_ID` are set; for this the identity needs the workspace role Contributor). Every working day, because an
environment automation outside this repo can also pause the capacity at night; on days with an active
capacity the run is a no-op. Fallback: in the portal
"Resume replication". During the pause, mirroring is stopped and the Fabric items are not reachable. Case handling,
deadlines (`caj-pms-deadline-watch`) and audit continue unchanged in Azure SQL; the backend keeps computing on SQL without Fabric
(`calc_source = sql_fallback`). Risk: if the SQL transaction log has advanced too far after the pause, a reseed may be
necessary (see `fabric/README.md`). The recurrence triggers have a fixed `startTime` in the past, because Logic Apps run a
schedule without `startTime` immediately on deployment.

**Prepared variant nightly pause (`FABRIC_PAUSE_MODE=nightly`, default `weekend`):** Suspend additionally Mon–Fri 20:00 (resume
Mon–Fri 06:00 anyway); the Friday suspend is only resumed on Monday, so the weekend stays paused. Background: the VNet data gateway
consumes 4 CU per running member, F2 has 2 CU; the smoothed background load is limited by daily pauses.
At a pause, the smoothed load not yet burned down is billed immediately. Costs: [Cost model, section 8](../docs/implementation/cost-model.md#8-fabric-f2-capacity).
Switch without `azd provision` only via the schedule module:
`az deployment group create -g <rg> -n fabric-schedule -f infra/modules/fabric-schedule.bicep -p @<params> pauseMode=nightly`
(the fixed `startTime` prevents an immediate run). Consequence: after every resume, mirroring has to catch up (reseed if necessary).

**Morning start of the Application Gateway (`ENABLE_APPGW_SCHEDULE`, default `true`):** An environment automation outside this
repo can stop the gateway at night. The Logic App `logic-pms-appgw-start-<token>`
(`infra/modules/appgw-schedule.bicep`) starts it **Mon–Fri 06:00** (Europe/Berlin); at the weekend it stays off. Sequence: GET on the
gateway, `POST …/start` only if `operationalState = Stopped`, then wait until `Running` (otherwise the run fails). The gateway
is never stopped. Least privilege: system-assigned MI with the custom role "PMS AppGW Start Operator" (only `read`, `start/action`
and the `read`/`join`/`assign` actions checked at start), assigned individually on the gateway, the subnet `appgw`, the public IP,
the WAF policy and `id-pms-appgw-<token>`; no Contributor. Targeted roll-out without `azd provision`:
`az deployment group create -g <rg> -n appgw-schedule -f infra/modules/appgw-schedule.bicep -p @<params>`. Check: run history
of the Logic App (Mon–Fri 05:00 or, in summer, 04:00 UTC), `operationalState` of the gateway, Activity Log "Start Application Gateway".

### Validation without deployment

```powershell
az bicep build --file infra/main.bicep              # syntax/types
azd provision --preview                              # What-if (requires login)
```

## Important parameters (`main.parameters.json` / `azd env set`)

| Variable | Default | Meaning |
|---|---|---|
| `AZURE_LOCATION` | `swedencentral` | Region (EU data residency) |
| `AGENT_PROVIDER` | `foundry` | `foundry` (Foundry Agent Service) or `mock` (demo without models) |
| `EUDAMED_MODE` | `SIMULATOR` | `SIMULATOR`, `PLAYGROUND` or `PRODUCTION` (production only in Phase 2) |
| `GATEWAY_API_KEY` / `GATEWAY_ACK_SECRET` | generated by the preprovision hook | Required, at least 32 characters: API key of the gateway and HMAC key of the acknowledgements, respectively (see "Gateway secrets") |
| `ENTRA_CLIENT_ID` / `ENTRA_API_SCOPE` | set by the hook | Empty means `AUTH_MODE=demo` |
| `APP_GATEWAY_CERT_SECRET_ID` | empty | Key Vault secret ID of your own TLS certificate |
| `ALERT_EMAIL` | empty | Recipient of the action group |
| `FABRIC_*` | empty | Connection of the Fabric data agent (see above) |
| `ENABLE_FABRIC_CAPACITY` / `FABRIC_CAPACITY_SKU` / `FABRIC_CAPACITY_ADMINS` | `false` / `F2` / empty | Fabric capacity; `FABRIC_CAPACITY_ADMIN_UPNS` (comma-separated) adds to the admins. Users by UPN, service principals/managed identities by object ID. `AZURE_PRINCIPAL_ID` becomes admin only with `AZURE_PRINCIPAL_TYPE=ServicePrincipal` (pipeline SP); users always via `FABRIC_CAPACITY_ADMIN_UPNS` |
| `FABRIC_GATEWAY_SUBNET_PREFIX` | empty | Subnet for the VNet data gateway (mirroring without public access) |
| `PE_SUBNET_NSG_ID` / `FABRIC_GATEWAY_SUBNET_NSG_ID` | empty | Resource ID of the NSG attached by Azure Policy to `pe` or `fabric-gw`, respectively; when set, it is kept on `azd provision` |
| `ENABLE_FABRIC_SCHEDULE` / `FABRIC_MIRRORED_DATABASE_ID` | `true` / empty (applies only with `ENABLE_FABRIC_CAPACITY`; `false` = 24/7) | Suspend Fri 20:00, resume Mon–Fri 06:00 (only if paused) and `startMirroring` if mirroring is not running |
| `ENABLE_APPGW_SCHEDULE` | `true` | Starts the Application Gateway Mon–Fri 06:00 if stopped (never stops it) |
| `FABRIC_PAUSE_MODE` | `weekend` | `nightly` = additional nightly pause Mon–Fri 20:00 – 06:00 (prepared; costs in the [Cost model](../docs/implementation/cost-model.md#8-fabric-f2-capacity)) |
| `FABRIC_ANALYTICS_ENABLED`, `FABRIC_DATA_AGENT_ENABLED` | `false` | Fabric as calculation basis or as tool of the agents, respectively (SQL = fallback) |
| `FOUNDRY_IQ_TOOLS_ENABLED`, `FOUNDRY_IQ_RETRIEVAL` | `false`, `auto` | Foundry IQ retrieval of the medical and RA agents |
| `HISTORICAL_INDEX_LIVE_ENABLED` / `HISTORICAL_INDEX_SYNC_CRON` | `false` / `*/15 * * * *` | Search index `historical-signals` live: the backend pushes signals after the commit, the job `caj-pms-hist-index-sync` reconciles by content hash. Seed profiles remain. |
| `FIND_SIMILAR_BACKEND` | `sql` | Candidate source of `find_similar`: `sql` or `index` (live index, SQL fallback). The assessment stays in the backend. |
| `AGENT_MODEL_*` / `AGENT_REASONING_*` | see "Models" | Model deployment and reasoning effort per agent |
| `MEDICAL_VERIFIER_ENABLED` | `true` | Second opinion (verifier) for the medical assessment |
| Bicep parameter `enableDatabaseLedger` | `false` | `true` = ledger for the entire database (**irreversible**). Default: the backend creates ledger tables selectively (`LEDGER = ON`, append-only for audit events and decisions, updatable for case data). |
| `SIM_ADMIN_ENABLED` | `false` | Simulator admin `/sim/admin*` of the gateway (browser, without key) for the EUDAMED mailbox page. Off by default (404, the page shows a notice); for demos switch it on deliberately: `azd env set SIM_ADMIN_ENABLED true`, then `azd provision` |
| Bicep parameter `simAdminAllowedIpRanges` | `[]` | Source IP ranges for `/sim/admin*` (only relevant with `SIM_ADMIN_ENABLED=true`). **Empty = open to all source addresses (demo only).** Whoever switches on the simulator admin in an environment with data other than synthetic data sets ranges beforehand. |
| `BLOCK_PUBLIC_INTEGRATION_PATHS` | `false` | `true` = WAF custom rule `BlockPublicIntegrationPaths` (priority 5) answers `/gateway*`, `/sim*` and `/api/integration*` from outside with 403. Backend ↔ gateway run internally in the ACA environment and are not affected; the page "EUDAMED mailbox (simulator)" then no longer works. See "Close the integration paths". |
| Bicep parameter `wafMode` | `Prevention` | `Detection` is intended only for troubleshooting |
| `ENABLE_CONTENT_UNDERSTANDING` | `true` | `false` = Content Understanding is not set up (no analyzers, empty endpoint, `CU_ENABLED=false`). The AI Services resource remains for the models. |
| `EXTRACTION_MODE` | `auto` | `llm` (always LLM extraction), `cu` (always CU), `auto` (LLM for text, CU only for scans/images). Without CU, `cu` is reset to `llm`. |

### Close the integration paths (`BLOCK_PUBLIC_INTEGRATION_PATHS`)

The custom rule `BlockPublicIntegrationPaths` (priority 5, regex on `RequestUri` after `UrlDecode` + `Lowercase`) blocks
every path that contains a segment `gateway`, `sim` or `integration`. It therefore also applies to `//sim`, `/./sim` and
`/%2e/sim`, which the Application Gateway routes like `/sim`. `..` variants are already blocked by the DRS rule set. Health probes
go directly to the backends, not through the WAF. Backend ↔ gateway (`EUDAMED_GATEWAY_URL`, `BACKEND_URL`) run internally
in the Container Apps environment; submissions and the ack callback are therefore not affected. No longer working afterwards: the
page "EUDAMED mailbox (simulator)" (`/sim/admin/*`). The rest of the web app uses only `/api`.

```powershell
# Status (read-only), dry run, close, reopen (rollback); changes only customRules of the WAF policy
./infra/scripts/waf-integration-paths.ps1 -ResourceGroup <rg> -PolicyName <waf-policy> -Action Status
./infra/scripts/waf-integration-paths.ps1 -ResourceGroup <rg> -PolicyName <waf-policy> -Action Close -WhatIf -Verbose
./infra/scripts/waf-integration-paths.ps1 -ResourceGroup <rg> -PolicyName <waf-policy> -Action Close
azd env set BLOCK_PUBLIC_INTEGRATION_PATHS true      # otherwise the next azd provision removes the rule again
./infra/scripts/waf-integration-paths.ps1 -ResourceGroup <rg> -PolicyName <waf-policy> -Action Open
azd env set BLOCK_PUBLIC_INTEGRATION_PATHS false
```

Alternatively, for rolling back: `az network application-gateway waf-policy custom-rule delete -g <rg> --policy-name <waf-policy> -n BlockPublicIntegrationPaths`.
Checklist (`curl -sk --path-as-is -o NUL -w "%{http_code}" https://<APP_URL-host><path>`; before → after):

| Path | before | after |
|---|---|---|
| `GET /`, `GET /eudamed-sim` (SPA), `GET /api/health` | 200 | 200 |
| `GET /sim/admin/status`, `//sim/admin/status`, `/./sim/admin/status`, `/%2e/sim/admin/status`, `/%73im/admin/status` | 404 (default, `SIM_ADMIN_ENABLED` off); 200 only with `SIM_ADMIN_ENABLED=true` | 403 |
| `GET /gateway/health` | 404 (gateway) | 403 |
| `POST /api/integration/eudamed/ack` with `{}`, also `/api//integration/…`, `/api/./integration/…` | 401 without a valid gateway signature, 503 without `GATEWAY_ACK_SECRET`; 404 "unknown submission" only with a valid signature | 403 |
| `POST /api/integration/eudamed/poll` without token | 401 | 403 |

The blocks appear in the workbook "PMS Operations" (WAF blocks) or in `AGWFirewallLogs` with `RuleId == "BlockPublicIntegrationPaths"`.

### Regions

The default is **Sweden Central**: EU data residency, broad availability of Foundry models, Content Understanding,
AI Search with semantic ranker and Fabric. Possible alternatives are `westeurope`, `germanywestcentral` and `francecentral`.
Model quota and CU availability must be checked beforehand (`aiLocation` allows a different region only for the
AI resource). `DataZoneStandard` keeps inference in the EU data zone. For strictly regional processing, `Standard` must be set
in `modules/ai-foundry.bicep`. The Fabric capacity should be in the same region. For GB/NI data, the
EU residency is sufficient for the pilot; a UK region (`uksouth`) is a topic for Phase 2 if the MHRA or customers require it.

### Models

Deployment name = model name, all as `DataZoneStandard` (EU data zone), `versionUpgradeOption: NoAutoUpgrade`:

| Deployment | Version | Capacity | Used by (default routing, reasoning) |
|---|---|---|---|
| `gpt-6.2-astra` | 2026-11-17 | 50k TPM | Agent 2 Medical Assessment (`high`) |
| `gpt-6.1-sol` | 2026-09-29 | 100k TPM | Medical verifier (`high`), Agent 3 Correlation (`medium`), Agent 4 Risk (`high`), Agent 5 PSUR (`high`), chat fallback, Content Understanding |
| `gpt-6.1-terra` | 2026-10-26 | 100k TPM | Agent 1 Intake (`low`), Agent 5 Reporting MIR/FSCA/Trend (`medium`), literature screening (`medium`), mini fallback |
| `text-embedding-3-large` | 1 | 50k TPM (Standard) | Vector index, Foundry IQ |

The routing per agent can be changed via azd parameters (`AGENT_MODEL_*`, `AGENT_REASONING_*` with `low|medium|high`,
`MEDICAL_VERIFIER_ENABLED`). A changed model name must exist as a deployment in `modules/ai-foundry.bicep`.
Content Understanding supports `gpt-6.1-sol` as completion model, but not `gpt-6.1-terra` or `gpt-6.2-astra`;
the analyzers therefore use `gpt-6.1-sol`. Fallback if a model is missing in another region: `gpt-6.1-sol` instead of
`gpt-6.2-astra` or `GlobalStandard` (leaves the EU data zone, only after approval).

## Environment variables per container (contract with workstreams A–C)

**backend** (`ca-pms-backend`, port 8000, probe `/api/health`) and **job** `caj-pms-deadline-watch`
(command `python -m app.jobs.deadline_watch`, same image, `OTEL_SERVICE_NAME=pms-deadline-watch`):

| Variable | Value / example |
|---|---|
| `APP_ENV` | `azure` |
| `OTEL_SERVICE_NAME` | `pms-backend` |
| `AZURE_CLIENT_ID` | Client ID of the UAMI (for `DefaultAzureCredential`/`ManagedIdentityCredential`) |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | as secret ref |
| `AGENT_PROVIDER` | `foundry` \| `mock` |
| `DATABASE_URL` | `mssql+pyodbc://<uamiClientId>@<server>.database.windows.net:1433/pmsdb?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no&Authentication=ActiveDirectoryMsi` |
| `AZURE_SQL_SERVER`, `AZURE_SQL_DATABASE` | FQDN, `pmsdb` (for token-based connections) |
| `AZURE_AI_PROJECT_ENDPOINT` | `https://<ai>.services.ai.azure.com/api/projects/<project>` |
| `AZURE_OPENAI_ENDPOINT` | `https://<ai>.openai.azure.com/` |
| `AZURE_AI_CHAT_DEPLOYMENT` / `AZURE_AI_CHAT_MINI_DEPLOYMENT` / `AZURE_AI_EMBEDDING_DEPLOYMENT` | Fallbacks: `gpt-6.1-sol` / `gpt-6.1-terra` / `text-embedding-3-large` |
| `AGENT_MODEL_INTAKE` / `_MEDICAL` / `_MEDICAL_VERIFIER` / `_CORRELATION` / `_RISK` / `_REPORTING` / `_REPORTING_PSUR` | `gpt-6.1-terra` / `gpt-6.2-astra` / `gpt-6.1-sol` / `gpt-6.1-sol` / `gpt-6.1-sol` / `gpt-6.1-terra` / `gpt-6.1-sol` |
| `AGENT_REASONING_INTAKE` / `_MEDICAL` / `_MEDICAL_VERIFIER` / `_CORRELATION` / `_RISK` / `_REPORTING` / `_REPORTING_PSUR` | `low` / `high` / `high` / `medium` / `high` / `medium` / `high` |
| `MEDICAL_VERIFIER_ENABLED` | `true` |
| `AGENT_MODEL_LITERATURE` / `AGENT_REASONING_LITERATURE` | `gpt-6.1-terra` / `medium` |
| `OWN_MANUFACTURER_SRN`, `CONNECTOR_CONTACT_EMAIL` | own SRN for the EUDAMED reconciliation; contact in the User-Agent of the connectors |
| `AZURE_SEARCH_ENDPOINT` | `https://<search>.search.windows.net` |
| `AZURE_SEARCH_HISTORICAL_INDEX` | `historical-signals` |
| `AZURE_SEARCH_KB_REGULATORY` / `AZURE_SEARCH_KB_PRODUCT` | `kb-pms-regulatory` / `kb-pms-product` |
| `AZURE_SEARCH_CONNECTION_NAME` | `aisearch` (Foundry project connection) |
| `EXTRACTION_MODE` | `auto` \| `llm` \| `cu` (default `auto`: LLM extraction, CU only for scans/images) |
| `CU_ENABLED` | `true` if Content Understanding is deployed, otherwise `false` |
| `CONTENT_UNDERSTANDING_ENDPOINT` | `https://<ai>.services.ai.azure.com/` (empty with `CU_ENABLED=false`) |
| `CU_ANALYZER_CLINICAL_LETTER` / `CU_ANALYZER_HOSPITAL_REPORT` | `pms_clinical_letter` / `pms_hospital_report` |
| `FABRIC_DATA_AGENT_ENABLED` | `true` if a connection is set, otherwise `false` |
| `FABRIC_DATA_AGENT_CONNECTION_NAME`, `FABRIC_WORKSPACE_ID`, `FABRIC_DATA_AGENT_ID` | from the Fabric set-up |
| `EUDAMED_GATEWAY_URL` | `https://ca-pms-eudamed-gateway.<envDomain>` (internal) |
| `GATEWAY_API_KEY`, `GATEWAY_ACK_SECRET` | as secret ref, only app `ca-pms-backend` (not the jobs): key for calls to the gateway and for checking the acknowledgement signature, respectively |
| `GATEWAY_ACK_MAX_SKEW_SECONDS` | optional, default `300` (time window of the acknowledgement signature in seconds; not set in Bicep) |
| `AZURE_STORAGE_ACCOUNT_URL` | `https://<st>.blob.core.windows.net/` |
| `AZURE_STORAGE_CONTAINER_SIGNALS` / `AZURE_STORAGE_CONTAINER_REPORTS` | `raw-signals` / `reports` |
| `LEDGER_DIGEST_CONTAINER` | `sqldbledgerdigests` |
| `AZURE_KEY_VAULT_URL` | `https://<kv>.vault.azure.net/` |
| `AUTH_MODE` | `entra` \| `demo` |
| `ENTRA_TENANT_ID`, `ENTRA_CLIENT_ID`, `ENTRA_API_AUDIENCE` | Tenant, app ID, `api://<clientId>` |
| `CORS_ORIGINS`, `PUBLIC_BASE_URL` | `APP_URL` (App Gateway) |

**eudamed-gateway** (`ca-pms-eudamed-gateway`, port 8100, probe `/health`):
`APP_ENV`, `OTEL_SERVICE_NAME=eudamed-gateway`, `EUDAMED_MODE`, `BACKEND_URL=https://ca-pms-backend.<envDomain>`,
`EVIDENCE_STORAGE_ACCOUNT_URL`, `EVIDENCE_CONTAINER=evidence`, `AZURE_STORAGE_ACCOUNT_URL`, `AZURE_KEY_VAULT_URL`,
`SIM_ADMIN_ENABLED` (parameter `simAdminEnabled`, default `false`), `PUBLIC_BASE_URL`, `AZURE_CLIENT_ID`,
`APPLICATIONINSIGHTS_CONNECTION_STRING` as well as `GATEWAY_API_KEY` and `GATEWAY_ACK_SECRET` (secret refs).

**frontend** (`ca-pms-frontend`, port 80, probe `/`; runtime configuration by nginx/entrypoint):
`API_BASE_URL=/api`, `VITE_API_BASE_URL=/api`, `GATEWAY_BASE_URL=/gateway`, `VITE_GATEWAY_BASE_URL=/gateway`,
`VITE_SIM_BASE_URL=/sim`, `VITE_AUTH_MODE` (`entra`|`demo`), `VITE_AAD_CLIENT_ID`, `VITE_AAD_TENANT_ID`,
`VITE_AAD_AUTHORITY`, `VITE_AAD_API_SCOPE` (`api://<clientId>/access_as_user`), `VITE_AAD_REDIRECT_URI`,
`APPLICATIONINSIGHTS_CONNECTION_STRING`.

> **Authentication:** The pilot uses MSAL in the SPA and validates the JWT in the backend (app roles in the claim `roles`).
> Easy Auth of Container Apps would be an alternative, but fits less well behind the App Gateway (host header or
> redirect URIs) and is therefore not enabled.

## Observability

- **Application Insights** (workspace-based) for all containers via OpenTelemetry (Azure Monitor Distro). The
  Foundry project is connected to App Insights, so agent tracing is visible in Foundry and App Insights.
- **Telemetry contract** (the workbook and alerts rely on it):
  - Spans `invoke_agent <name>` with `gen_ai.agent.name` (OpenTelemetry GenAI convention)
  - Metrics `signal_to_decision_seconds` (histogram), `ai_override_total` (dimensions `agent`, `field`),
    `deadline_escalations_total` (`level`, `deadline_type`), `gateway_ack_total` (`ack_code`, `channel`),
    `agent_failures_total` (`agent`)
- **Diagnostic settings** for App Gateway (access, performance and firewall log), Container Apps (console/system), SQL
  (auditing, errors, timeouts), AI Services, Search, Key Vault and Storage → Log Analytics.
- **Workbook "PMS Operations"**: agent runs, latency and errors per agent, WAF blocks (rule/path/IP), gateway ackCodes,
  signal-to-decision (P50/P95), AI override rate, deadline escalations, container restarts.
- **Alerts** (log search alerts, action group `pms-oncall`): deadline escalation ≥ 90 % (`deadline_escalations_total`),
  gateway errors (ackCode `ERROR` or 5xx) and agent errors (failed Foundry agent runs, fail-safe to
  manual assessment). Alerts for App GW backend health and job failures will be added in Phase 2.

## Costs (pilot)

List prices, price assumptions and sources are in the [Cost model](../docs/implementation/cost-model.md):
model costs per case in section 3, Fabric F2 capacity in section 8, platform in section 9. Cost drivers of this
template:

- **Application Gateway WAF_v2** (1–2 instances): largest block of fixed costs; WAF is mandatory according to the concept.
- **Container Apps** (3 apps, min. 1 replica) and job: `minReplicas: 0` saves costs but causes cold starts.
- **Azure SQL Serverless GP_S_Gen5_2**: runs practically around the clock at minimum compute, because the deadline job
  `caj-pms-deadline-watch` starts every 15 minutes (Cost model, assumption A9); the configured auto-pause does not take effect.
- **AI Search Basic**; Standard S1 for a larger corpus.
- **Foundry models / Content Understanding** (optional): per token; CU per page, only for scans/images
  (`EXTRACTION_MODE=auto`).
- **Log Analytics / App Insights**: 90-day retention, sampling in the backend.
- **Storage, Key Vault, ACR Basic**.
- **Fabric F2 capacity** (`ENABLE_FABRIC_CAPACITY`): billed per hour of run time, hence the pause schedule.
  OneLake storage is billed during the pause as well; the Logic Apps cost only cents. A VNet data gateway
  additionally consumes CU of the capacity (open sizing question, see `docs/fabric-foundry-iq-target-architecture.md`).

To reduce costs: remove the environment after demos with `azd down --purge`. The Fabric capacity pauses
automatically at the weekend; with `FABRIC_PAUSE_MODE=nightly` also at night, which extends the mirroring catch-up time.

## Phase 2: Hardening for production use

1. **Network isolation:** private endpoints also for ACR, AI Services, Search and Fabric (Private Link), plus
   `publicNetworkAccess: Disabled`, Azure Firewall or NVA for egress (UDR on `snet-aca`),
   hub-spoke and VPN/ExpressRoute for admin access, Azure Bastion.
2. **Foundry Standard Agent Setup** (own Cosmos DB, storage and search, BYO VNet) instead of the Basic setup, and agent data
   inside your own tenant perimeter.
3. **Lock the WORM policies** (`locked`) and align the retention with the MDR periods (lifetime of the product, at least
   15 years for implants). In addition, ledger verification as a scheduled job; the SQL Ledger digests
   in Azure Blob Storage with a locked immutability policy are the integrity anchor, and anchoring in Azure Confidential Ledger follows only if the security organisation approves its endpoint ([ADR-014](../docs/decisions/ADR-014-sql-ledger-for-tamper-evidence.md)).
4. **Separate the identities:** a dedicated UAMI per service, separate migration identity (DDL) and runtime identity (DML),
   PIM for admin roles and Conditional Access.
5. **TLS:** public certificate (Key Vault, auto-rotation), custom domain, minimum version TLS 1.2 (already set) or
   1.3, and end-to-end TLS with its own certificate internally as well.
6. **Defender for Cloud** (Containers, SQL, Storage, Key Vault, AI), Microsoft Sentinel and Purview (data catalogue,
   sensitivity labels for health data).
7. **PII protection:** Azure AI Language PII detection or redaction before the model call, as well as Prompt Shields and Content Safety
   (Foundry Guardrails) with custom policies.
8. **High availability:** zone-redundant ACA environment, App Gateway with at least 2 instances and zones, SQL Business
   Critical or zone-redundant, geo-backup and a DR region.
9. **CI/CD:** GitHub Actions with OIDC (`azd pipeline config`), Dev/Test/Prod environments, policy as code (Azure Policy,
   MCSB, if applicable an initiative for ISO 13485 / IEC 62304 evidence) as well as infrastructure validation (PSRule, what-if gates).
10. **Model lifecycle:** switch to gpt-5.x, evaluations (Foundry Evaluations) as a release gate, and monitoring for
    drift and quality.
11. **EUDAMED/MHRA production connection:** certificate-based communication (AS4 or access point) with Key Vault HSM
    instead of the simulator.
