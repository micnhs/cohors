# Operations

> **Phase:** Pilot installation (as built) · **Status:** Implemented · **As of:** 2026-11-28

**What this page answers**

- Which recurring checks keep a Cohors deployment fit for post-market surveillance, and who does them?
- How do the deadline watch, the background jobs and the alerts work, and how do I see that they run?
- How do I verify the audit ledger, and what does a positive result show?
- Which records are backed up and for how long, and where does that fall short of the retention period of the MDR?
- How do I apply updates, renew the gateway certificate and run the schedules of the Application Gateway and the Fabric capacity?

**PMS relation.** *Process step:* running the post-market surveillance (PMS) system between deployments: watching reporting deadlines, keeping records, noticing failures and applying changes. *Obligation:* the manufacturer shall "plan, establish, document, implement, maintain and update a post-market surveillance system", which is an "integral part of the manufacturer's quality management system" (MDR Art. 83(1)); this page covers *maintain* and *update*. A serious incident is reported immediately and at the latest 15 days after the manufacturer becomes aware of it (Art. 87(3)); the limit is 10 days in the event of death or an unanticipated serious deterioration in a person's state of health (Art. 87(5)) and 2 days in the event of a serious public health threat (Art. 87(4)). Cohors counts these deadlines in calendar days, weekends included (`backend/app/rules/__init__.py:72`). The PMS documentation is part of the technical documentation (Art. 10(4), Annex III), which must stay available; for implantable devices "the period shall be at least 15 years after the last device has been placed on the market" (Art. 10(8)). *Role:* the platform team runs the platform and its checks. QA adopts the routine checks, decides on retention and approves changes. The person responsible for regulatory compliance (PRRC, Art. 15) receives deadline escalations from 75 % on and is informed of controlled changes. The Auditor verifies the ledger. Legal source: Regulation (EU) 2017/745, consolidated version of 10 January 2025, [EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110), accessed 2026-11-23.

> Cohors is a prototype, not a medical device. It is not validated under ISO 13485 or IEC 62304, it is not legal advice, and it ships with synthetic data only. The manufacturer in all samples, Example Cardio-Ortho Ltd (SRN `IE-MF-000012345`), is fictional.

## How to read this page

- Each section names its main file. A bare `:N` means a line of the file named last before it in the same table cell, sentence or list item, or in the column header, otherwise of the section's main file. Files and Microsoft Learn pages were read on 2026-11-24.
- ⚑ marks a setting or step that changes PMS behaviour. Treat it as a controlled change: QA approves it and the PRRC is informed.
- Commands are for PowerShell 7 and run from the repository root, as in the [deployment guide](README.md#conventions). They take resource names from the azd environment with `azd env get-value`. The `az` commands only read unless the text says otherwise. Commands marked *untested* have not been run in this artifact.
- Numbers from code or templates are configuration values with file and line. Estimates say estimated and name their basis. PENDING marks a value that waits for a planned deployment or proof; open marks a check that is not planned before publication; both mean the same as in [Test results](../../evaluation/test-results.md#how-to-read-this-page).
- The sections apply to Profiles C and F unless they say otherwise. Profile L has no Azure jobs, alerts, backups or schedules: the backend runs the deadline watch itself, and the data lives in the Docker volumes `sqldata`, `backenddata` and `gatewaydata` (`docker-compose.yml:18`, `:48`, `:66`) until `docker compose down -v` deletes them.

## Routine checks

The templates create jobs, alerts and schedules, but nothing makes anyone look at them. The table below is a proposal; QA adopts it with named owners when it releases a deployment ([deployment guide, step 10](README.md#10-release-for-pms-use), item 8).

| When | Check | Owner | How | Evidence |
|---|---|---|---|---|
| Every working day | Escalations from 75 % on are handled | PRRC | [Deadline watch](#deadline-watch) | Audit trail of the case |
| Every working day | The deadline job ran within the last hour and succeeded | Platform team | [Background jobs](#background-jobs) | Execution list |
| Every working day | The web app answers after the morning start | Platform team | [Application Gateway morning start](#application-gateway-morning-start) | Run history |
| Weekly | Alerts and workbook reviewed: agent failures, gateway errors, cases in the fail-safe | QA | [Monitoring and alerts](#monitoring-and-alerts) | Review note |
| Weekly, Profile F | Consistency check returns 0 | Platform team | [Fabric consistency check](#fabric-consistency-check) | Command output |
| Every Monday, Profile F (every working day with `FABRIC_PAUSE_MODE=nightly`) | The resume run of the Logic App succeeded and mirroring is `Running` | Platform team | [Fabric capacity pause](#fabric-capacity-pause) | Run history; mirroring status |
| Monthly | Ledger verified | Auditor | [Ledger verification](#ledger-verification) | Saved response |
| Monthly | Test notification of the action group arrives | Platform team | [Monitoring and alerts](#monitoring-and-alerts) | Test mail |
| Quarterly | Restore test | Platform team with QA | [Backup and retention](#backup-and-retention) | Test record; no procedure yet, open |
| Quarterly | Expiry date of the gateway certificate | Platform team | [Certificate renewal](#certificate-renewal) | Date |
| Yearly, and when a person with access leaves | Rotate the EUDAMED gateway secrets | Platform team | [EUDAMED gateway secrets](#eudamed-gateway-secrets) | Date |
| Before every change | Controlled change | QA, PRRC | [Updates and controlled changes](#updates-and-controlled-changes) | Change record |

## Deadline watch

Main file: `backend/app/jobs/deadline_watch.py`.

The deadline watch is agent 6 of Cohors (:1). It uses no model (`"model": "deterministic"`, :23). For every open deadline it computes the share of the legal time that has passed and raises the escalation level (:24, :41-47):

| Share passed | Level | Alert in the web app goes to | Azure Monitor alert |
|---|---|---|---|
| 50 % | `INFO` | Owner of the case state: MedicalReviewer in `MEDICAL_REVIEW`, `INFO_REQUESTED` and `DEFERRED`; PRRC in `REPORT_DRAFTED`; RAReviewer in all other states (:25-27, :33) | – |
| 75 % | `ESCALATION` | PRRC (:30-33) | – |
| 90 % | `CRITICAL` | PRRC | `deadline-90pct` |
| 100 % | `OVERDUE` | PRRC | `deadline-90pct` |

Each step creates an alert for the target role, stored in German and translated by the API into the language of the request (:52-58). It counts the metric `deadline_escalations_total` (:62) and writes `DEADLINE_ESCALATED` to the audit log with the old and new level, the share passed, the target role and the hours left (:63-67). Levels only rise (:46-47), and cases marked as evaluation data are never watched (:40-42). After an outage, the watch raises the highest level reached and skips the levels it missed (:45): a deadline that moved from 40 % to 95 % in the meantime gets one `CRITICAL` alert.

| Profile | Runs as | Interval | Source |
|---|---|---|---|
| L | Thread `deadline-watch` in the backend, on by default when `APP_ENV=local` | 60 seconds | `backend/app/main.py:106-107`; `backend/app/config.py:120-121`; `docker-compose.yml:45` |
| C, F | Container Apps job `caj-pms-deadline-watch` with the backend image | Cron `*/15 * * * *`; time-out 600 seconds | `infra/main.bicep:286`, `:746-768`; `infra/modules/container-job.bicep:10`, `:28` |

⚑ Up to about 30 minutes can pass between a deadline reaching 90 % and the alert mail: the job runs every 15 minutes, the alert rule evaluates every 15 minutes, and log ingestion adds to that (estimated from the schedules, 2026-11-24, not measured). For the 2-day deadline of Art. 87(4), the last 10 % are 4.8 hours, so about 4.3 hours remain after the mail. The alert in the web app appears with the job run. Changing the interval of the job or of the rule is a controlled change.

To start an extra run in Azure (this starts a job execution; untested in this artifact):

```powershell
az containerapp job start --name "$(azd env get-value DEADLINE_JOB_NAME)" --resource-group "$(azd env get-value AZURE_RESOURCE_GROUP)"
```

## Background jobs

Main file: `infra/main.bicep`.

The scheduled jobs in Azure run the backend image; the postdeploy hook updates their image with every `azd deploy backend` ([Updates and controlled changes](#updates-and-controlled-changes)). "Cron expressions in scheduled jobs are evaluated in Coordinated Universal Time (UTC)", so `30 5 * * *` means 05:30 UTC.

| Job | Defined | Schedule (UTC) | Time-out | Does |
|---|---|---|---|---|
| `caj-pms-deadline-watch` | :286, :746-768 | `*/15 * * * *` | 600 s | [Deadline watch](#deadline-watch) |
| `caj-pms-fsn-fetch` | :773 | `30 5 * * *` (`FSN_FETCH_CRON`) | 1800 s | Fetches field safety notices of the authorities, daily |
| `caj-pms-masterdata-sync` | :774 | `0 4 * * 1` (`MASTERDATA_SYNC_CRON`) | 1800 s | Syncs EUDAMED master data, weekly |
| `caj-pms-literature-watch` | :775 | `7 * * * *` (`LITERATURE_FETCH_CRON`) | 3000 s | Literature search; each source runs only when its cadence `LITERATURE_CADENCE_<SOURCE>` is due (`backend/app/jobs/connector_fetch.py:5-6`) |
| `caj-pms-hist-index-sync` | :848-858 | `*/15 * * * *` (`HISTORICAL_INDEX_SYNC_CRON`) | 900 s | Repairs drift of the search index of historical signals; only with `HISTORICAL_INDEX_LIVE_ENABLED=true` |
| `caj-pms-sql-setup` | :810-821 | Manual; the postdeploy hook starts it | 900 s | SQL grants inside the virtual network, because SQL has no public endpoint |

Every connector run is written to the table `connector_run` and to the audit log as `<KIND>_FETCH_RUN` (`backend/app/jobs/connector_fetch.py:7`). The crons are azd variables (`infra/main.parameters.json:32-34`, `:48`); see the [Configuration reference](./configuration-reference.md#deadlines-and-background-work).

The backend also runs threads of its own, in every profile (`backend/app/main.py`):

| Thread | Runs when | Interval | Does | Source (`backend/app/main.py`) |
|---|---|---|---|---|
| `deadline-watch` | `DEADLINE_SCHEDULER_ENABLED`; default on only with `APP_ENV=local` | `DEADLINE_SCHEDULER_INTERVAL`, default 60 s | [Deadline watch](#deadline-watch) | :106-107 |
| `stale-recovery` | Always, except with `APP_ENV=test` | First run after 60 s, then every 300 s | Picks up work that a restart lost (see below) | :33-44, :108-109 |
| `learning-jobs` | `LEARNING_JOB_INTERVAL_SECONDS` above 0, except with `APP_ENV=test` | Default 21600 s (6 hours) | Derives change proposals from correction patterns and runs candidate versions in shadow mode. "Nothing is activated here - proposals stay PROPOSED until four-eyes approval and a passed evaluation gate" (`backend/app/main.py:48-49`) | :47-59, :110-112 |
| Mirror heartbeat | `FABRIC_HEARTBEAT_SECONDS` above 0 (Profile F), except with `APP_ENV=test` | As set | Rewrites the single row of `pms.mirror_heartbeat`; its mirrored copy tells Power BI and the Fabric data agent how fresh the data is (`backend/app/jobs/mirror_heartbeat.py:1-8`) | :113-115 |
| Connector scheduler | Only with `CONNECTOR_SCHEDULER_ENABLED=true`; meant for local and demo use, because in Azure the jobs above do this | Tick 300 s; FSN every 24 h, master data every 168 h, literature by its cadence | The connector runs of the table above | :116-118; `backend/app/connectors/router.py:411-422` |

⚑ The stale recovery changes case states without a user (`backend/app/api.py:213-227`, `backend/app/services/pipeline.py:283-297`). A signal that is still `RECEIVED` or `PROCESSING` after 15 minutes and has no case is queued again. An incident case in `RECEIVED`, `TRIAGED` or `AI_ASSESSED` without an update for 30 minutes gets the fail-safe: `AI_FAILED`, a provisional deadline of 10 days or a stricter one, a request for manual assessment, and `FAILSAFE_ACTIVATED` in the audit log (`pipeline.py:714-746`, `:1034-1040`). The recovery skips a cycle while a pipeline runs in the same process (`api.py:216-217`).

Check the runs of a job (untested in this artifact); the newest execution should be `Succeeded`:

```powershell
az containerapp job execution list --name "$(azd env get-value DEADLINE_JOB_NAME)" --resource-group "$(azd env get-value AZURE_RESOURCE_GROUP)" -o table
```

`CONNECTOR_JOB_NAMES` holds the names of the other scheduled jobs, separated by spaces (:1022-1023); `SQL_SETUP_JOB_NAME` names the setup job (:1024). No alert rule watches the jobs themselves: if the deadline job fails or doesn't start, no alert fires. That is why the deadline job is a daily check in [Routine checks](#routine-checks). A failed run leaves its log in Log Analytics, table `ContainerAppConsoleLogs_CL` (`infra/scripts/update-job-image.ps1:34`).

## Monitoring and alerts

Main file: `infra/modules/alerts.bicep`.

All alert rules notify one action group, `<prefix>-ag-pms`, with one e-mail receiver, `pms-oncall` (:9-26). ⚑ If `ALERT_EMAIL` is empty, the action group has no receiver and the alerts reach nobody (:6-7, :16). Set it to a monitored mailbox of the PRRC or the on-call team with `azd env set ALERT_EMAIL <MAILBOX>`, then `azd provision` ([Configuration reference](./configuration-reference.md#azd-variables-and-bicep-parameters-profiles-c-and-f)).

| Rule `<prefix>-alert-…` | Severity | Every / window | Fires when | Lines |
|---|---|---|---|---|
| `deadline-90pct` | 0 | 15 min / 30 min | The metric `deadline_escalations_total` or a trace `deadline.escalation` shows a level of 90 or more | :29-43 |
| `gateway-failures` | 1 | 5 min / 15 min | The EUDAMED gateway receives an `ERROR` acknowledgement, answers with HTTP 5xx or has a failed dependency | :44-59 |
| `agent-failures` | 2 | 5 min / 15 min | An agent run or call fails; the affected cases go to manual assessment (:63) | :60-74 |

A rule fires on one result or more (:96-98) and resolves itself when the condition is gone (:106). Query validation is skipped, because the tables exist only after the first telemetry (:107-108). Rule names and descriptions are German (:31-32, :46-47, :62-63).

Agent runs appear in Application Insights as spans `invoke_agent <name>` (`backend/app/observability.py:103-106`), so they show up only after the first case.

The workbook *PMS Operations* (`infra/modules/workbook.bicep:4`) shows the same signals over time; its content, with German titles, is `infra/workbooks/pms-operations.workbook.json` (`workbook.bicep:15`). Log Analytics keeps logs and metrics for 90 days (`infra/modules/monitoring.bicep:6`). Requests that the WAF blocks, including those of the custom rules `BlockPublicIntegrationPaths` and `RestrictSimulatorAdmin`, appear in the table `AGWFirewallLogs` (`infra/modules/appgw.bicep:501-506`) and in the workbook section *WAF-Blocks je Regel* (`pms-operations.workbook.json:227-229`).

To check that mails arrive, open the action group in the Azure portal and select **Test**; Microsoft Learn ("Action groups") describes the test notification, which carries "Test" in the subject. To list the rules (untested in this artifact):

```powershell
az resource list --resource-group "$(azd env get-value AZURE_RESOURCE_GROUP)" --resource-type Microsoft.Insights/scheduledQueryRules --query "[].name" -o tsv
```

## Ledger verification

Main files: `backend/app/audit.py` and `backend/app/api.py`.

Cohors writes every PMS action to an audit log whose events form a hash chain. Cases, reports, submissions and deadlines, among others, are updatable ledger tables; the audit log and the review and reportability decisions, among others, are append-only ledger tables (`backend/app/models.py:36-39`). A verification checks both (`audit.py:200-215`):

1. **Hash chain**: record hash, payload hash and the link to the previous event of every audit event (`audit.py:141-156`).
2. **SQL ledger**, in one of two ways (`audit.py:159-197`):
   - If the database lists digest locations, `sys.sp_verify_database_ledger_from_digest_storage` checks the ledger against the digests stored outside the database. In Azure, the database uploads its digests to the storage container `sqldbledgerdigests` (`infra/modules/sql-ledger-digest.bicep:1-2`, `:16-21`; `infra/main.bicep:463-469`; `infra/modules/storage.bicep:21`). Any error on this path, including a failed lookup of the digest locations, means that the ledger is not verified: the response has `verified: false` and the error in `error`, and there is no fallback to a fresh digest (`audit.py:176-189`).
   - Without a digest location, the backend runs `sp_verify_database_ledger` against a freshly generated digest and marks the response with `freshDigest: true` (`audit.py:190-197`). This is the case in Profile L, which runs SQL Server 2022 in a container, and in Azure without digest storage (`audit.py:160-167`). It shows that the ledger is consistent in itself at this moment, but it doesn't compare against digests kept outside the database.

Run it in the web app with the button **Verify ledger integrity** in the audit timeline of a case (`frontend/src/components/AuditTimeline.tsx:14-25`), or by API. Profile L, as the demo Auditor `k.becker` (`backend/app/auth.py:52`; untested in this artifact):

```powershell
curl.exe -H "X-Demo-User: k.becker" http://localhost:8000/api/audit/verify
```

Profiles C and F (untested in this artifact; the Azure CLI may need consent first, see [deployment guide, step 9](README.md#9-inject-demo-signals-optional)):

```powershell
$token = az account get-access-token --scope "$(azd env get-value ENTRA_API_SCOPE)" --query accessToken -o tsv
curl.exe -k -H "Authorization: Bearer $token" "$(azd env get-value APP_URL)/api/audit/verify"
```

The response (`api.py:721-727`) has `verified` (true only if hash chain and ledger both pass), `verifiedAt`, `method` (the ledger procedure used), `message` (German), `freshDigest` (true if the ledger was checked against a freshly generated digest), `error` (the error of the ledger check, if any), `digestCount`, `lastDigest`, `checkedEvents`, `issues` (at most 50), `warnings` (branches of the hash chain from concurrent writes, with all hashes intact), `database` and `ledgerTables`. Keep the response as evidence.

In Azure, expect `method` `sp_verify_database_ledger_from_digest_storage`. If it shows `sp_verify_database_ledger` with `freshDigest: true`, no digest location is configured, and the ledger was checked only in itself. Treat that as a finding: keep the response and inform QA. If the comparison with the stored digests fails, the response has `verified: false` and the error in `error`.

Microsoft Learn ("Database verification") recommends "scheduling the ledger verification regularly to avoid a restore of the database from days or months ago after tampering was detected", and running it "during a maintenance window or off peak hours". It also asks to check the digest locations, so that a privileged user hasn't moved them "to an unprotected storage location, such as Azure Storage, without a configured and locked immutability policy". In Cohors, verification runs only when someone starts it, and every role may start it (`READ_ROLES = ROLES`, `backend/app/auth.py:118`). The immutability policy of the digest container is unlocked ([Backup and retention](#backup-and-retention)).

## Backup and retention

Main files: `infra/modules/sql.bicep` and `infra/modules/storage.bicep`.

| Data | Where | Retention as deployed | Source |
|---|---|---|---|
| Cases, decisions, reports, audit log | Azure SQL Database, serverless `GP_S_Gen5_2` | Point-in-time restore for 7 days, the Azure default, because the template sets no short-term retention; zone-redundant backup storage | `sql.bicep:21`, `:135` |
| Long-term backups of the same data | None | The long-term retention policy (weekly for 12 weeks, monthly for 12 months, yearly for 10 years) exists only if `autoPauseDelayMinutes` is `-1`; the template sets 60 | `sql.bicep:22`, `:139-149` |
| Ledger digests | Storage container `sqldbledgerdigests` | Write-once (WORM) for 365 days, policy unlocked | `storage.bicep:11-12`, `:75-84` |
| EUDAMED/AS4 messages sent and received | Storage container `evidence` | WORM for 365 days, policy unlocked | `storage.bicep:13-14`, `:86-95` |
| Deleted blobs | Storage account | Soft delete, 14 days | `storage.bicep:52-59` |
| Secrets and keys | Key Vault | Soft delete for 30 days, purge protection | `infra/modules/keyvault.bicep:24-25` |
| Logs and metrics | Log Analytics | 90 days | `infra/modules/monitoring.bicep:6` |
| EUDAMED gateway secrets | azd environment (`.azure/`) and Container Apps secrets of backend and EUDAMED gateway | Not backed up; generate new values | `infra/main.bicep:519-528` |

Microsoft Learn ("Automated backups in Azure SQL Database"): point-in-time restore keeps "7 days by default, configurable between 1 and 35 days", and long-term retention "can be configured for up to 10 years" ("Long-term retention backups").

⚑ As deployed, Cohors keeps no record for the 15 years of Art. 10(8):

- Point-in-time restore covers 7 days; long-term retention is off, and even switched on it covers 10 years.
- The WORM policies cover 365 days and are unlocked. Microsoft Learn: "we don't recommend using the unlocked state for anything other than short-term testing."
- Log Analytics keeps logs, telemetry and the SQL audit events for 90 days (`infra/modules/monitoring.bicep:6`, `infra/modules/sql.bicep:151-178`); it is not the store of the PMS records, which are in Azure SQL.
- `sql.bicep:139` ties long-term retention to switching auto-pause off, and `infra/main.bicep` doesn't pass `autoPauseDelayMinutes`, so a change means editing the module. Microsoft Learn ("Azure SQL Database serverless compute tier FAQ") names long-term backup retention among the features that prevent auto-pausing: "Additionally, open application or user sessions prevent auto-pausing." Estimated from the code and the schedules (2026-11-24, not measured): the deadline job connects every 15 minutes and the stale recovery every 5 minutes, so the database probably never stays idle for 60 minutes; then auto-pause saves nothing but still blocks long-term retention.

Before PMS use, QA decides with the PRRC, and records the decision ([deployment guide, step 10](README.md#10-release-for-pms-use), item 9):

1. The retention period per record type; for the technical documentation of implantable devices at least 15 years after the last device has been placed on the market.
2. The mechanism: long-term retention of Azure SQL (at most 10 years, needs auto-pause off), a periodic export into WORM storage with a locked policy, an archive in the quality system, or a combination. Cohors has no export procedure.
3. Locking the WORM policies. A lock is irreversible: "You can't delete a locked time-based retention policy", and "A maximum of five increases to the effective retention period is allowed over the lifetime of a locked policy that is defined at the container level." The procedure is in Microsoft Learn, "Configure immutability policies for containers"; untested in this artifact.
4. A restore test with a recorded result. Cohors documents no restore procedure, and no restore test was done (open).

## Updates and controlled changes

Main file: `azure.yaml`.

| Change | Commands | What else happens |
|---|---|---|
| Code of a service | `azd deploy <service>`, or `azd deploy` for all | Backend: the image is built in Azure (`remoteBuild`, :21). The postdeploy hook (:22-32) runs `infra/scripts/update-job-image.ps1`. It updates the image of the deadline, connector and SQL setup jobs (`update-job-image.ps1:9-21`), starts the SQL setup job and fails if it doesn't succeed (`:24-34`), then restarts the backend revision (`:36-38`). With `AZURE_SQL_PUBLIC_ACCESS=true` or `SKIP_SQL_GRANT=true` it stops after the image update (`:22`). |
| Infrastructure or an azd variable | `azd provision --preview`, then `azd provision` | The preview runs no hooks. `azd provision` runs the preprovision hook (app registration, missing EUDAMED gateway secrets and, if needed, the pilot certificate; :48-60) and the postprovision hook (SQL users and ledger, Content Understanding analyzers, search indexes, Foundry IQ, redirect URI; :61-73). |
| ⚑ Agent definition, prompt or model | For a model change, first add the deployment to `infra/modules/ai-foundry.bicep` if it is new, then `azd env set AGENT_MODEL_<AGENT> <DEPLOYMENT>` and `azd provision`. Then evaluation, then `foundry/scripts/create_or_update_agents.py`, then `azd deploy backend` ([deployment guide, step 6](README.md#6-create-the-foundry-agents)) | Every change to model, prompt or tool is a change in terms of validation. The agent definitions carry the model (`foundry/scripts/create_or_update_agents.py:11-12`, `:233`); `MEDICAL_RECONCILIATION` has no azd variable ([Configuration reference](./configuration-reference.md#azd-variables-and-bicep-parameters-profiles-c-and-f)). |
| ⚑ Rule pack | New version of `backend/app/rules/packs/<EU, GB, IE or NI>.yaml`, tests, `azd deploy backend` | The rule-pack version is written to every run and decision (`backend/app/rules/packs/EU.yaml:2`; current `EU-MDR-2026.11.2`, :4). |
| ⚑ A setting marked ⚑ in the [Configuration reference](./configuration-reference.md#settings-that-change-the-pms-process-) | `azd env set`, then `azd provision` | A new revision of the container apps |
| Profile L | `git pull`, then `docker compose up --build --detach --wait` | The volumes and their data stay. |

Never use these as an update: `docker compose down -v`, `azd down`, deleting `backend/data/`, or emptying tables. They are reset commands that delete PMS records.

⚑ A controlled change, as proposed here: describe the change and its effect on the PMS process; QA approves it and the PRRC is informed; run the preview, the tests and, for agents, the evaluation; deploy; run the [smoke checks](README.md#7-run-the-smoke-checks); record the versions (commit, rule pack, agent version). The learning loop never activates a change by itself: proposals stay `PROPOSED` until four-eyes approval and a passed evaluation gate (`backend/app/main.py:48-49`).

## Certificate renewal

Main file: `infra/scripts/appgw-cert.ps1`.

The self-signed pilot certificate is valid for 12 months (:26), and nothing renews it. Read its expiry date (tested with a generated certificate in PowerShell 7.6, 2026-11-24):

```powershell
$pfx = [Convert]::FromBase64String((azd env get-value APP_GATEWAY_CERT_PFX))
[System.Security.Cryptography.X509Certificates.X509Certificate2]::new($pfx, (azd env get-value APP_GATEWAY_CERT_PASSWORD)).NotAfter
```

Replace it with a certificate from a trusted CA before PMS use ([deployment guide](README.md#replace-the-pilot-certificate)). With a versionless Key Vault secret ID, the gateway fetches a renewed version from Key Vault within four hours, so later renewals happen in Key Vault.

## EUDAMED gateway secrets

Main file: `infra/main.bicep`.

Backend and EUDAMED gateway share two secrets: `GATEWAY_API_KEY`, which the backend sends as `X-API-Key` on every call to `/gateway/*`, and `GATEWAY_ACK_SECRET`, with which the gateway signs its acknowledgements and the backend checks them (`eudamed-gateway/app/security.py`, `backend/app/gateway_auth.py`). The preprovision hook generates both once into the azd environment if they are empty (`infra/scripts/gateway-secrets.ps1`, `gateway-secrets.sh`). Bicep passes them as Container Apps secrets to these two apps only (`infra/main.bicep:519-528`, `:684-685`, `:711-712`). They are not in Key Vault; anyone allowed to list the apps' secrets, for example a Contributor, can read them. Microsoft Learn ("Manage secrets in Azure Container Apps"): the `listSecrets` operations "return secret values in plain text", and "Avoid specifying the value of a secret directly in a production environment. Instead, use a reference to a secret stored in Azure Key Vault".

To rotate them, set new values with the generator of the hook (`gateway-secrets.ps1:14`), run `azd provision`, then restart the active revision of both apps, with the pattern of `infra/scripts/update-job-image.ps1:37-38`. The restart is needed because, in the words of the same Microsoft Learn page, "New revisions don't get generated through adding, removing, or changing secrets", and "An updated or deleted secret doesn't automatically affect existing revisions in your app." These commands change the deployment (untested in this artifact):

```powershell
foreach ($name in 'GATEWAY_API_KEY', 'GATEWAY_ACK_SECRET') {
  azd env set $name ([Convert]::ToHexString([System.Security.Cryptography.RandomNumberGenerator]::GetBytes(32)).ToLowerInvariant())
}
azd provision
$rg = azd env get-value AZURE_RESOURCE_GROUP
foreach ($app in (azd env get-value SERVICE_BACKEND_NAME), (azd env get-value SERVICE_EUDAMED_GATEWAY_NAME)) {
  $rev = az containerapp revision list -n $app -g $rg --query "[?properties.active].name | [0]" -o tsv
  az containerapp revision restart -n $app -g $rg --revision $rev
}
```

Until both apps run with the new values, submissions can fail with 502 and acknowledgements with 401. Fetch missing statuses with `POST /api/integration/eudamed/poll` (roles RAReviewer, PRRC or Admin; `backend/app/api.py:938-939`). While `BLOCK_PUBLIC_INTEGRATION_PATHS` is `true`, the WAF answers this call from the internet with 403. Then open the integration paths for the call and close them again. The script changes only the WAF policy `waf-pms-<token>` (`infra/main.bicep:939`), without `azd provision`; the variable stays `true`, so every `azd provision` closes the paths as well ([infra/README](../../../infra/README.md#close-the-integration-paths-block_public_integration_paths)). These commands change the deployment (untested in this artifact):

```powershell
$rg = azd env get-value AZURE_RESOURCE_GROUP
$waf = az network application-gateway waf-policy list --resource-group $rg --query "[?starts_with(name, 'waf-pms-')].name | [0]" -o tsv
./infra/scripts/waf-integration-paths.ps1 -ResourceGroup $rg -PolicyName $waf -Action Open
# call POST /api/integration/eudamed/poll, then:
./infra/scripts/waf-integration-paths.ps1 -ResourceGroup $rg -PolicyName $waf -Action Close
```

## Application Gateway morning start

Main file: `infra/modules/appgw-schedule.bicep`.

The Logic App `logic-pms-appgw-start-<token>` (`infra/main.bicep:970-983`, output `APPGW_SCHEDULE_WORKFLOW` at :1065) exists unless `ENABLE_APPGW_SCHEDULE=false`. It runs Monday to Friday at 06:00 in the time zone `W. Europe Standard Time` (:18, :21, :23). It starts the gateway only if it is `Stopped`, waits up to 30 minutes for `Running` (:150-156) and otherwise fails with `GatewayNotRunning` (:196-202). It never stops the gateway (:3). Reason: an environment automation outside this template can stop the gateway at night (:2).

Nothing starts the gateway on Saturday and Sunday. If something stops it at the weekend, the web app stays unreachable until Monday 06:00, while deadlines keep running in calendar days and the deadline job, alerts and mails continue. QA decides who starts the gateway at weekends, if needed. Starting it changes its state (untested in this artifact):

```powershell
az network application-gateway start --name <GATEWAY_NAME> --resource-group "$(azd env get-value AZURE_RESOURCE_GROUP)"
```

`<GATEWAY_NAME>` and the state come from the gateway check of [step 7](README.md#7-run-the-smoke-checks). The last five runs of the Logic App (untested in this artifact; `az rest` replaces `{subscriptionId}` with the current subscription):

```powershell
$rg = azd env get-value AZURE_RESOURCE_GROUP
$wf = azd env get-value APPGW_SCHEDULE_WORKFLOW
az rest --method get --url "/subscriptions/{subscriptionId}/resourceGroups/$rg/providers/Microsoft.Logic/workflows/$wf/runs" --url-parameters api-version=2019-05-01 '$top=5' --query "value[].{start:properties.startTime,status:properties.status}" -o table
```

## Fabric capacity pause

Profile F only. Main file: `infra/modules/fabric-schedule.bicep`.

Fabric serves the trend analysis of Art. 88. With `ENABLE_FABRIC_SCHEDULE=true` (default), two Logic Apps share the identity `id-pms-fabricops-<token>` (`infra/main.bicep:903-905`), in the time zone `W. Europe Standard Time` (`infra/modules/fabric-schedule.bicep:20`):

| Logic App | When | Does |
|---|---|---|
| `logic-pms-fabric-suspend-<token>` | Friday 20:00; with `FABRIC_PAUSE_MODE=nightly` Monday to Friday 20:00 (:23-27, :39, :90-102) | Suspends the capacity |
| `logic-pms-fabric-resume-<token>` | Monday to Friday 06:00 (:40, :202-214) | Resumes the capacity only if it is paused and waits until it is active. Then it starts mirroring unless `getMirroringStatus` reports `Running`, `Starting` or `Initializing` (:4-5); without `FABRIC_WORKSPACE_ID` and `FABRIC_MIRRORED_DATABASE_ID` it only resumes (:29-32, :37). |

Paused time per week, estimated from the schedule (2026-11-24): `weekend` mode pauses 58 of 168 hours (about 35 %); `nightly` mode pauses 98 hours (about 58 %). The mirroring restart needs the workspace role Contributor for the identity, assigned by hand ([Fabric README](../../../fabric/README.md#setup-sequence), setup step 5).

During the pause, mirroring stops, and the mirrored database, Power BI and the data agent are unreachable. The backend computes trends on Azure SQL (`calc_source = sql_fallback`). Case handling, deadlines, alerts and audit always run on Azure SQL and never depend on Fabric ([Fabric README](../../../fabric/README.md#operations-weekend-pause-and-restart), section "Operations: weekend pause and restart").

After the resume, check the mirroring in the Fabric portal under *Monitor replication*, or with the REST call `getMirroringStatus` (`Running`). The backend returns to `calc_source = fabric` by itself once the data is current (Fabric README, same section, item *Check*). If the mirroring stays `Paused`, select *Resume replication* on the mirrored database. Don't select *Stop replication* and then *Start replication*: that reads all tables again (item *Fallback*). During the pause the transaction log of Azure SQL grows, because it can be truncated only after the changes are replicated. A full log would make writes to the database fail; the automatic reseed of the mirroring prevents that, truncates the log and starts the mirroring over from a new snapshot, so after a long pause the mirroring may seed from the start (item *Transaction log and reseed*).

Read the capacity state (untested in this artifact):

```powershell
az resource show --ids "$(azd env get-value FABRIC_CAPACITY_ID)" --query properties.state -o tsv
```

The names of the two Logic Apps have no azd output. Read them from the resource group, then use the `az rest` call of the [previous section](#application-gateway-morning-start) with one of them as `$wf`:

```powershell
az resource list --resource-group "$(azd env get-value AZURE_RESOURCE_GROUP)" --resource-type Microsoft.Logic/workflows --query "[].name" -o tsv
```

To pause or resume by hand, follow Microsoft Learn, "Pause and resume your Fabric capacity", or use the Azure CLI (untested in this artifact):

```powershell
az fabric capacity suspend --resource-group "$(azd env get-value AZURE_RESOURCE_GROUP)" --capacity-name "$(azd env get-value FABRIC_CAPACITY_NAME)"
az fabric capacity resume --resource-group "$(azd env get-value AZURE_RESOURCE_GROUP)" --capacity-name "$(azd env get-value FABRIC_CAPACITY_NAME)"
```

`FABRIC_CAPACITY_NAME` is an azd output (`infra/main.bicep:1063`). The commands come from the Azure CLI extension `microsoft-fabric`, which needs Azure CLI 2.61.0 or later and installs itself on first use; the deployment guide asks for 2.60.0 or later.

## Fabric consistency check

Profile F only. Main file: `backend/app/jobs/fabric_consistency.py`.

The check compares the data in Fabric with Azure SQL. Run it weekly on a weekday while mirroring runs, with the command in the [deployment guide](README.md#gono-go-before-switching-fabric-on). Exit code 0 means consistent, 1 differences, 2 not conclusive because the mirror lags or the data changed during the check (:85-89, :103-107, :130-132). During the capacity pause it ends with exit code 1, like a difference; that is no consistency finding ([Fabric README](../../../fabric/README.md#operations-weekend-pause-and-restart), section "Operations: weekend pause and restart"). Keep the output as evidence.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| No alert mails | `ALERT_EMAIL` empty, or the mails are filtered | Set it and run `azd provision`; send a test from the action group. |
| Escalation levels don't rise | The deadline job fails or doesn't start; no alert watches it | Execution list of `DEADLINE_JOB_NAME`; log in `ContainerAppConsoleLogs_CL`. |
| Profile L: no escalations | `DEADLINE_SCHEDULER_ENABLED=false`, or `APP_ENV` other than `local` | Reset the variable and restart the backend container. |
| Alert in the web app, but no `deadline-90pct` mail yet | Job interval, rule interval and ingestion | Wait up to about 30 minutes; check the rule in the Azure portal. |
| Case in `AI_FAILED` with "background job lost (restart/timeout)" | The stale recovery found the case without progress for 30 minutes, for example after a restart | Expected fail-safe: assess the case manually. |
| Ledger verification returns `verified: false` and lists `issues` | An issue in the hash chain | Keep the response, change no data, inform QA and the PRRC; Microsoft Learn, "Recover ledger database after tampering". |
| Ledger verification returns `verified: false` with `error` | The ledger check failed, against the stored digests or, with `freshDigest: true`, against a fresh digest; the cause is in `error`, which also reports a hash mismatch (`backend/app/audit.py:163-164`) | Treat it as a finding: keep the response, change no data, inform QA; in Azure, check the digest upload (`infra/modules/sql-ledger-digest.bicep`) and its storage container. If `error` reports a hash mismatch, also inform the PRRC; Microsoft Learn, "Recover ledger database after tampering". |
| `method` is `sp_verify_database_ledger` with `freshDigest: true` in Azure | No digest location configured | Treat it as a finding: keep the response, inform QA, check the digest upload (`infra/modules/sql-ledger-digest.bicep`) and its storage container. |
| Error 40613 on the first database connection | The serverless database was paused; the first connection resumes it and fails | Retry after a short wait. |
| `APP_URL` doesn't answer on a weekday morning | The start run failed with `GatewayNotRunning` | Run history of `APPGW_SCHEDULE_WORKFLOW`; start the gateway. |
| `APP_URL` doesn't answer at the weekend | Nothing starts the gateway at weekends | Start it, if QA has decided so. |
| Trends come from `sql_fallback` on a weekday | Capacity paused, mirroring `Paused`, or the resume run failed | Capacity state; run history of the resume Logic App; *Resume replication*. |
| Consistency check returns 1 at the weekend | Capacity paused | Expected; run it on a weekday. |
| Browser warns about the certificate, or it expired | Self-signed pilot certificate | [Replace it](README.md#replace-the-pilot-certificate). |
| Report stays SENT or QUEUED | Acknowledgement rejected (backend answers 401) or not sent (gateway without `GATEWAY_ACK_SECRET`) | Same `GATEWAY_ACK_SECRET` in both apps, restart the revisions, then `POST /api/integration/eudamed/poll`; while the integration paths are blocked, open them first ([EUDAMED gateway secrets](#eudamed-gateway-secrets)). |
| Submitting a report returns 502 | Backend without `GATEWAY_API_KEY`, or a different one than the gateway | [EUDAMED gateway secrets](#eudamed-gateway-secrets). |

## Known differences

Facts found while writing this page; proposals for fixes are tracked outside this page.

- No template keeps PMS records for the 15 years of Art. 10(8): point-in-time restore covers 7 days, long-term retention is off, and the WORM policies cover 365 days.
- The WORM policies of `sqldbledgerdigests` and `evidence` are unlocked (`infra/modules/storage.bicep:73-95`).
- Long-term retention depends on `autoPauseDelayMinutes = -1` (`infra/modules/sql.bicep:139-140`), which `infra/main.bicep` doesn't pass.
- No alert rule watches failed or missing runs of the deadline job, the connector jobs or the Logic Apps of the Fabric capacity pause.
- Without `ALERT_EMAIL` the alerts have no receiver (`infra/modules/alerts.bicep:16`).
- Alert names and descriptions, workbook titles and the `message` of the ledger verification are German.
- Every role may call `/api/audit/verify` (`backend/app/auth.py:118`).
- Ledger verification runs only on demand; Microsoft Learn recommends scheduling it.
- In Profile L, and in Azure without a digest location, the ledger is verified only against a freshly generated digest (`backend/app/audit.py:190-197`).
- The gateway start runs Monday to Friday only.
- The consistency check ends with exit code 1 during the capacity pause, the same code as for a difference.
- Cohors has no restore procedure, no restore test and no export procedure.
- Nothing renews the gateway certificate (`infra/scripts/appgw-cert.ps1:26`).
- The names of the Fabric Logic Apps have no azd output.
- `infra/modules/fabric-schedule.bicep:11-12` says that `fabric/scripts` adds the identity to the Fabric workspace. `setup_fabric.py` grants a workspace role only to the managed identity of the SQL server (`fabric/scripts/setup_fabric.py:34-37`); the [Fabric README](../../../fabric/README.md#setup-sequence), setup step 5, asks for the role by hand.
- The EUDAMED gateway secrets are Container Apps secrets, not Key Vault secrets; nothing reminds anyone to rotate them, and the rotation steps are untested.

## Sources

- Regulation (EU) 2017/745 (MDR), consolidated version of 10 January 2025, Art. 10, 15, 83, 87 and 88: [EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110), accessed 2026-11-23.
- Microsoft Learn, "Jobs in Azure Container Apps": [learn.microsoft.com](https://learn.microsoft.com/en-us/azure/container-apps/jobs), accessed 2026-11-24.
- Microsoft Learn, "Manage secrets in Azure Container Apps": [learn.microsoft.com](https://learn.microsoft.com/en-us/azure/container-apps/manage-secrets), accessed 2026-11-24.
- Microsoft Learn, "Action groups": [learn.microsoft.com](https://learn.microsoft.com/en-us/azure/azure-monitor/alerts/action-groups), accessed 2026-11-24.
- Microsoft Learn, "Database verification" (ledger): [learn.microsoft.com](https://learn.microsoft.com/en-us/sql/relational-databases/security/ledger/ledger-database-verification), accessed 2026-11-24.
- Microsoft Learn, "Recover ledger database after tampering": [learn.microsoft.com](https://learn.microsoft.com/en-us/sql/relational-databases/security/ledger/ledger-how-to-recover-after-tampering), accessed 2026-11-24.
- Microsoft Learn, "Automated backups in Azure SQL Database": [learn.microsoft.com](https://learn.microsoft.com/en-us/azure/azure-sql/database/automated-backups-overview), accessed 2026-11-24.
- Microsoft Learn, "Long-term retention backups": [learn.microsoft.com](https://learn.microsoft.com/en-us/azure/azure-sql/database/long-term-retention-overview), accessed 2026-11-24.
- Microsoft Learn, "Azure SQL Database serverless compute tier FAQ": [learn.microsoft.com](https://learn.microsoft.com/en-us/azure/azure-sql/database/serverless-tier-faq), accessed 2026-11-24.
- Microsoft Learn, "Auto-pause and auto-resume in the serverless compute tier": [learn.microsoft.com](https://learn.microsoft.com/en-us/azure/azure-sql/database/serverless-tier-auto-pause-resume), accessed 2026-11-24.
- Microsoft Learn, "Store business-critical blob data with immutable storage in a write once, read many (WORM) state": [learn.microsoft.com](https://learn.microsoft.com/en-us/azure/storage/blobs/immutable-storage-overview), accessed 2026-11-24.
- Microsoft Learn, "Configure immutability policies for containers": [learn.microsoft.com](https://learn.microsoft.com/en-us/azure/storage/blobs/immutable-policy-configure-container-scope), accessed 2026-11-24.
- Microsoft Learn, "TLS termination with Azure Key Vault certificates": [learn.microsoft.com](https://learn.microsoft.com/en-us/azure/application-gateway/key-vault-certs), accessed 2026-11-24.
- Microsoft Learn, "Workflow Runs - List" (Logic Apps REST API): [learn.microsoft.com](https://learn.microsoft.com/en-us/rest/api/logic/workflow-runs/list), accessed 2026-11-24.
- Microsoft Learn, "Pause and resume your Fabric capacity": [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/enterprise/pause-resume), accessed 2026-11-24.
- Microsoft Learn, "az fabric capacity" (Azure CLI reference): [learn.microsoft.com](https://learn.microsoft.com/en-us/cli/azure/fabric/capacity), accessed 2026-11-28.
- Microsoft Learn, "Troubleshoot Fabric mirrored databases" (changes to Fabric capacity): [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/troubleshooting#changes-to-fabric-capacity), accessed 2026-11-24.
- Azure CLI 2.93.0, `az rest --help` (`{subscriptionId}` and `--url-parameters`), read 2026-11-24.
- Code and templates of this repository, branch state of 2026-11-24; file and line in each section.

## Related

- [Deployment guide](README.md): setting up, releasing and removing a deployment
- [Configuration reference](./configuration-reference.md): every setting with default, effect, profile and source
- [`.env.example`](../../../.env.example): template for Profile L
- [`scripts/preflight.py`](../../../scripts/preflight.py): read-only checks before a deployment
- [Sample scenarios](../../../samples/SCENARIOS.md): synthetic signals and what they show
- [Security and compliance](../architecture/security-and-compliance.md)
- [Infrastructure README](../../../infra/README.md)
- [Fabric README](../../../fabric/README.md)
