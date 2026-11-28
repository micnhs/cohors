# Security and compliance

## What this page answers

- Which threats matter for AI-assisted post-market surveillance, and how far Cohors mitigates each one today.
- Where authentication happens, where it is missing, and which Azure services sit behind private endpoints.
- What an adopter must add before Cohors handles real health data or real vigilance reports.

This page protects the evidence and the deadlines of the [vigilance](../glossary.md#vigilance) process (MDR Art. 87–89), the approval of reports by the [person responsible for regulatory compliance (PRRC)](../glossary.md#person-responsible-for-regulatory-compliance-prrc) (MDR Art. 15), and the records that the manufacturer's [quality management system (QMS)](../glossary.md#quality-management-system-qms) must control (ISO 13485 §4.2.5). A forged acknowledgement can stop a [deadline clock](../glossary.md#deadline-clock), and an altered [ledger](../glossary.md#ledger) entry destroys evidence. The process itself is described in [Post-market surveillance](../post-market-surveillance.md).

> [!IMPORTANT]
> Cohors is a prototype. It is not a medical device and has not been validated under ISO 13485 or IEC 62304. This page is not legal advice. Cases, people, clinics, the manufacturer and its products in the examples are fictional. IMDRF codes and terms, references to the MDR and MDCG guidance (paraphrased) and the MHRA and ANSM excerpts in the connector test fixtures are real public content; see [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).

## Threat model

Status: **In place** = mitigated in the prototype; **Partial** = gaps named; **Open** = not mitigated. † = added after the measured evaluation: implemented and covered by tests with mock agents (status 2026-11-23); not yet measured with deployed models.

| Threat | What could happen in PMS | Mitigation in Cohors | Status | What an adopter must add |
|---|---|---|---|---|
| Prompt injection through uploads and e-mails | A complaint letter tells an [agent](../glossary.md#agent) to rate the event "not reportable" or to call a tool. | Agents only propose; closing a case or approving a report needs a human role ([`services/workflow.py`](../../backend/app/services/workflow.py)). Per-agent tool allowlist † ([`agents/tools.py`](../../backend/app/agents/tools.py)). Untrusted text is not delimited in prompts. | Partial | Delimit and label untrusted content; prompt-attack detection such as Azure AI Content Safety Prompt Shields; injection tests. |
| Leakage of health data | Patient details reach a model, telemetry or an unauthorised reader. | Regex redaction before model calls ([`agents/pii.py`](../../backend/app/agents/pii.py)); data stores behind private endpoints with Entra-only access. Raw uploads, scans and submitted fields stay unredacted. | Partial | ML-based PII detection, telemetry filtering, a DPIA ([Health data](#health-data-and-pseudonymisation)). |
| Tool misuse by agents | An agent reads cases or statistics it should not see, or calls tools outside its task. | Tools outside an agent's allowlist are refused and logged ([`agents/foundry.py`](../../backend/app/agents/foundry.py), `test_agent_isolation.py::test_foundry_invoke_refuses_tool_outside_allowlist`) †. The [blinded verifier](../glossary.md#blinded-verifier) gets no history, precedents or statistics (`test_agent_isolation.py::test_run_agent_isolates_verifier_context_and_tools`) †. | Partial † | Alert on refused calls; review allowlists with every prompt change. |
| EUDAMED gateway, simulator and ACK callback | With a leaked API key, a caller can submit or list reports through `/gateway`, or post a forged acknowledgement to `/gateway/as4/inbound`, which the gateway signs and passes on to the backend. With a leaked callback secret, a forged `POST /api/integration/eudamed/ack` with a chosen time marks the report acknowledged and the deadline met, and can close the case ([`services/submissions.py`](../../backend/app/services/submissions.py)). If the simulator's admin API is switched on for a demo, anyone who reaches `/sim/admin` can read the simulator's inbox, inject faults and reset it, which can also clear the gateway's submission records, but not the evidence ([`admin.py`](../../eudamed-gateway/app/simulator/admin.py)). | `/gateway/*` and the simulator's AS4 endpoint require a shared API key, compared in constant time ([`security.py`](../../eudamed-gateway/app/security.py)). The ACK route accepts only callbacks with an HMAC-SHA256 signature over timestamp and body, at most 5 minutes off, in both authentication modes ([`gateway_auth.py`](../../backend/app/gateway_auth.py)). Without a configured secret, both refuse every request. The secrets are Container Apps secrets. There is no replay protection beyond the 5-minute window, and the backend does not check whether the acknowledgement time in a callback is plausible, for example not before the submission and not in the future. The simulator's admin API is off by default (`SIM_ADMIN_ENABLED`); switched on for a demo, it needs no key, and only an IP limit narrows it. | Partial | Entra tokens or mutual TLS between backend and gateway instead of shared secrets, secrets in Key Vault with rotation, replay protection and a plausibility check of the acknowledgement time, no simulator in production. |
| Tampering with the audit trail | Someone edits or deletes a ledger entry to hide a late report or an override. | [Hash chain](../glossary.md#hash-chain) over audit events ([`audit.py`](../../backend/app/audit.py), `test_rules_stats_ledger.py::test_ledger_tamper_detected`); append-only SQL ledger tables ([`schema.sql`](../../backend/db/schema.sql)); ledger digests and gateway evidence under WORM retention ([`storage.bicep`](../../infra/modules/storage.bicep)). The WORM policies are unlocked, and the chain is verified only on request. | Partial | Lock the policies; scheduled chain verification with an alert. |
| Supply chain: containers, packages, models | A compromised base image, package or model version changes behaviour unnoticed. | Backend and gateway run as non-root ([`backend/Dockerfile`](../../backend/Dockerfile)), the frontend does not; private registry without admin user ([`acr.bicep`](../../infra/modules/acr.bicep)); model deployments without auto-upgrade ([`ai-foundry.bicep`](../../infra/modules/ai-foundry.bicep)); prompt and rule changes pass the [eval gate](../glossary.md#eval-gate) ([`learning/evalgate.py`](../../backend/app/learning/evalgate.py)). Packages use `>=` ranges and images only tags; nothing scans them. | Partial | Hash-pinned lock files, image digests, image and dependency scanning, an SBOM. |
| Demo authentication in a deployment | With `AUTH_MODE` set to `demo`, any caller picks a demo user, including the PRRC, through the `X-Demo-User` header. | The deployment uses Entra when an app registration exists; the provisioning hook creates one unless `ENTRA_SKIP` is set ([`main.bicep`](../../infra/main.bicep), [`entra-app.ps1`](../../infra/scripts/entra-app.ps1)). Nothing blocks demo mode in Azure. | Partial | Require `entra` outside local development. |

## Trust boundaries

Thick arrows carry no authentication. From outside, only the Application Gateway reaches the Container Apps environment.

```mermaid
flowchart LR
  subgraph INET["Internet"]
    PPL{{"Reviewers, RA, PRRC,<br/>QA and auditors in the browser"}}
  end
  subgraph EDGE["Only public entry point"]
    AGW["Application Gateway with WAF<br/>TLS ends here, path map<br/>/ · /api · /gateway · /sim"]
  end
  subgraph ACA["Internal Container Apps environment"]
    FE["Frontend<br/>single-page app"]
    API["Backend API<br/>checks Entra token or trusts demo header,<br/>role gates and four-eyes checks;<br/>ACK callback HMAC-checked"]
    GW["EUDAMED gateway and simulator<br/>API key, except /health and /sim/admin"]
  end
  subgraph PEZ["Private endpoints, public access off"]
    KV["Key Vault<br/>TLS certificate, M2M tokens"]
    BLOB[("Blob storage<br/>raw uploads unredacted,<br/>evidence, ledger digests")]
    SQL[("Azure SQL<br/>ledger tables, hash chain")]
  end
  subgraph PUB["Azure services with public endpoints"]
    FDY(["Foundry models and agents<br/>Entra only, local auth off"])
    SRCH["AI Search<br/>knowledge index, API keys on"]
    OPS["Container registry,<br/>Application Insights, Log Analytics"]
  end
  subgraph EXT["External systems"]
    SRC[/"Signal sources: literature APIs,<br/>authorities' FSN sites"/]
    EUD[/"EUDAMED via AS4 access point<br/>not part of the pilot"/]
  end

  PPL -->|"HTTPS; uploads are untrusted"| AGW
  AGW -->|"/"| FE
  AGW -->|"/api"| API
  AGW -->|"/gateway, /sim/as4: API key"| GW
  AGW ==>|"/sim/admin, only if switched on<br/>for a demo: no authentication"| GW
  GW -->|"ACK callback: HMAC signature"| API
  API -->|"managed identity"| SQL
  API -->|"managed identity"| BLOB
  GW -->|"managed identity"| KV
  API -->|"redacted narrative;<br/>scans unredacted"| FDY
  API -->|"managed identity"| SRCH
  API -->|"connectors, outbound not restricted"| SRC
  GW -.->|"production only"| EUD
  API -.->|"telemetry; all apps pull images<br/>with managed identity"| OPS

  classDef agent fill:#dbeafe,stroke:#1d4ed8,color:#0b1f4d
  classDef core fill:#e5e7eb,stroke:#374151,color:#111827
  classDef human fill:#fde68a,stroke:#b45309,color:#422006
  classDef ext fill:#ffffff,stroke:#6b7280,color:#111827,stroke-dasharray:4 3
  classDef ledger fill:#dcfce7,stroke:#15803d,color:#052e16
  class FDY agent
  class AGW,FE,API,GW,KV,SRCH,OPS core
  class PPL human
  class SRC,EUD ext
  class BLOB,SQL ledger
```

Source: [`architecture-trust-boundaries.mmd`](../diagrams/architecture-trust-boundaries.mmd)

| Shape | Meaning |
|---|---|
| Hexagon | People who decide |
| Rectangle | Cohors component or Azure service without a model |
| Stadium | Models and agents; they propose |
| Cylinder | Store of evidence and ledger data |
| Parallelogram | Outside Cohors |
| Thick arrow | Call without authentication |
| Dotted arrow | Production-only or background traffic |

## Identity and access

### Users

The backend has two authentication modes ([`auth.py`](../../backend/app/auth.py)):

- **entra**: every API call needs a bearer token. The backend validates the RS256 signature against the tenant's published signing keys (JWKS) and checks the issuer. It checks the audience only if `ENTRA_API_AUDIENCE` or `ENTRA_CLIENT_ID` is set; the deployment sets both whenever it sets `entra` ([`main.bicep`](../../infra/main.bicep)). Without them, any valid token from the tenant passes. Roles come from the token's app-role claim. A missing or invalid token gets 401.
- **demo**: the backend trusts the `X-Demo-User` header and uses a default demo user when the header is missing. There is no password.

The deployment sets `AUTH_MODE` to `entra` only if an Entra client ID is present, otherwise to `demo` ([`main.bicep`](../../infra/main.bicep)). The provisioning hook [`entra-app.ps1`](../../infra/scripts/entra-app.ps1) registers the app with the six roles from [`entra-app-roles.json`](../../infra/scripts/entra-app-roles.json). With `ENTRA_SKIP` it registers nothing, and the deployed app runs in demo mode. With `ENTRA_ASSIGN_DEPLOYER_ROLES` it gives the deploying user Admin and PRRC, which suits a demo but not production.

| Role | May do |
|---|---|
| MedicalReviewer | Medical review and manual assessment of a case |
| RAReviewer | Regulatory review; close a case as not reportable; approve change proposals |
| PRRC | Approve case reports and periodic reports for submission; watch deadlines |
| QA | Approve precedents, gold-set entries and change proposals |
| Auditor | Read cases, reports and the ledger; no case decisions |
| Admin | Settings, evaluation-data marking, edits to case fields, documents and links; no decision gate |

Every role may read ([`auth.py`](../../backend/app/auth.py)).

### Where roles are checked

1. **API routes** return 403 when the role is missing (`require_roles` in [`auth.py`](../../backend/app/auth.py), used in [`api.py`](../../backend/app/api.py)).
2. **The case state machine** lists the roles allowed at each human gate ([`services/workflow.py`](../../backend/app/services/workflow.py)).
3. **Service-layer [four-eyes](../glossary.md#four-eyes-principle) checks**: the PRRC cannot approve a report they wrote or last edited ([`services/submissions.py`](../../backend/app/services/submissions.py), `test_samples.py::test_four_eyes_prrc_author_cannot_self_approve`). QA approvals in the learning loop need a second person ([`learning/precedents.py`](../../backend/app/learning/precedents.py), [`learning/proposals.py`](../../backend/app/learning/proposals.py), [`learning/goldset.py`](../../backend/app/learning/goldset.py)). Closing a case as not reportable and confirming a deadline relaxation also need a second person ([`services/reviews.py`](../../backend/app/services/reviews.py), `test_deadline_guard.py::test_relaxation_and_not_reportable_need_a_second_person`); this check is implemented and covered by tests with mock agents (status 2026-11-23); not yet measured with deployed models.

There is no step-up authentication before an approval.

### Services

The apps authenticate to SQL, Blob storage, Key Vault, AI Search, Foundry and the container registry with one user-assigned managed identity ([`identity.bicep`](../../infra/modules/identity.bicep), [`role-assignments.bicep`](../../infra/modules/role-assignments.bicep)). Backend, gateway, frontend and the deadline job share it, so a compromise of one app gives the rights of all. Local authentication is off for Foundry, Storage (no shared key), the container registry (no admin user) and SQL (Entra-only); the Key Vault uses RBAC. AI Search still accepts API keys besides Entra ([`search.bicep`](../../infra/modules/search.bicep)).

## Network

- **Single entry.** The Application Gateway is the only public endpoint of the apps. It ends TLS with the `AppGwSslPolicy20220101` policy and redirects HTTP to HTTPS ([`appgw.bicep`](../../infra/modules/appgw.bicep)). Without your own certificate it uses a self-signed bootstrap certificate ([`main.bicep`](../../infra/main.bicep)).
- **WAF.** Prevention mode by default, with the Microsoft Default Rule Set 2.1 and the Bot Manager rule set 1.1. Free-text fields such as narratives, rationales and comments are excluded from the SQL-injection rule groups ([`appgw.bicep`](../../infra/modules/appgw.bicep)). The signal title is not one of these fields. For the request argument `title`, only two rules of the Default Rule Set 2.1 are excluded: 942110 (rule group SQLI) and 99031001 (rule group MS-ThreatIntel-SQLI). Signal titles can quote text in single quotes; the pair of quotes matched both rules and blocked a legitimate social-media signal (sample S08).
- **Internal Container Apps environment.** The environment has no public address ([`aca-environment.bicep`](../../infra/modules/aca-environment.bicep)). App ingress is marked external, which inside an internal environment means reachable from the virtual network only; plain HTTP is refused ([`container-app.bicep`](../../infra/modules/container-app.bicep)).

| Path on the gateway | Target | Authentication |
|---|---|---|
| `/` | Frontend | Sign-in happens in the browser |
| `/api/*` | Backend | Entra token or demo header; ACK callback: HMAC signature (`X-Gateway-Signature`) |
| `/gateway/*` | EUDAMED gateway | Shared API key (`X-API-Key`) |
| `/sim/*` | EUDAMED simulator | `/sim/as4/msh`: shared API key; `/sim/admin`: off by default; if switched on for a demo, none, and a WAF rule limits it only if `simAdminAllowedIpRanges` is set (empty by default) |

The browser calls only `/sim/admin`, for the EUDAMED mailbox page ([`EudamedSimPage.tsx`](../../frontend/src/pages/EudamedSimPage.tsx), [`main.bicep`](../../infra/main.bicep)). The backend calls `/gateway` with the API key; outside the simulator, the access point calls `/gateway/as4/inbound` with it. The simulator's admin functions are off by default and are switched on deliberately for demos (azd variable `SIM_ADMIN_ENABLED`); while they are off, the EUDAMED mailbox page does not work.

- **Private endpoints**, with public network access off: Key Vault, Blob storage and SQL ([`main.bicep`](../../infra/main.bicep), [`keyvault.bicep`](../../infra/modules/keyvault.bicep), [`storage.bicep`](../../infra/modules/storage.bicep), [`sql.bicep`](../../infra/modules/sql.bicep)).
- **Public endpoints**: Foundry, AI Search, the container registry, and Log Analytics ingestion and query ([`ai-foundry.bicep`](../../infra/modules/ai-foundry.bicep), [`search.bicep`](../../infra/modules/search.bicep), [`acr.bicep`](../../infra/modules/acr.bicep), [`monitoring.bicep`](../../infra/modules/monitoring.bicep)).
- **Outbound** traffic is not restricted: connectors call literature APIs and authorities' FSN sites directly, without an egress firewall.

### Policy-attached NSGs

Where Azure Policy attaches network security groups (NSGs) to the private-endpoint subnet and the Fabric gateway subnet, a subnet that Bicep declares without an NSG loses the policy's NSG on every `azd provision` and stays unprotected until the policy attaches it again. A change on 23 Nov 2026 fixed this: [`network.bicep`](../../infra/modules/network.bicep) and [`fabric-addon.bicep`](../../infra/fabric-addon.bicep) take the existing NSG IDs as parameters (`PE_SUBNET_NSG_ID`, `FABRIC_GATEWAY_SUBNET_NSG_ID` in [`main.parameters.json`](../../infra/main.parameters.json)) and keep them attached. Left empty, the NSGs are still detached. The lesson is **policy-aware IaC**: infrastructure code must declare what policy adds, or each deployment quietly weakens the network. Network policies for private endpoints are disabled ([`network.bicep`](../../infra/modules/network.bicep)), so NSG rules do not filter private-endpoint traffic.

## Secrets and keys

The Key Vault uses RBAC, soft delete with 30 days' retention and purge protection; public access is off and diagnostics go to Log Analytics ([`keyvault.bicep`](../../infra/modules/keyvault.bicep)). It holds the per-module machine-to-machine tokens of the EUDAMED gateway ([`eudamed-gateway/app/config.py`](../../eudamed-gateway/app/config.py)) and, if you bring one, your TLS certificate. The self-signed pilot certificate is generated by the provisioning hook and kept in the local azd environment ([`main.bicep`](../../infra/main.bicep)). Managed identities replace database passwords and storage keys. The Application Insights connection string is passed as a Container Apps secret. The two shared secrets between backend and EUDAMED gateway are generated by the provisioning hook into the local azd environment and passed as Container Apps secrets, not through Key Vault; rotation is manual ([`main.bicep`](../../infra/main.bicep)). Local `.env` files and the `.azure/` folder are git-ignored ([`.gitignore`](../../.gitignore)).

## Health data and pseudonymisation

Signals contain health data, a special category under GDPR Art. 9.

- **Redacted before a model call**: e-mail addresses, phone numbers, IBANs, dates of birth, names after a salutation, user handles and insurance numbers become placeholders ([`agents/pii.py`](../../backend/app/agents/pii.py), `test_pii.py::test_patient_name_redacted_but_lowercase_clinical_words_kept`). This is a regex pass: names without a salutation and unusual identifiers get through. Detection with Azure AI Language is planned, not built.
- **Stored unredacted**: the raw upload in Blob storage ([`api.py`](../../backend/app/api.py)) and the submitted fields of an API signal, including its narrative ([`services/pipeline.py`](../../backend/app/services/pipeline.py)).
- **Order problem for scans**: a vision model transcribes scanned documents and images before redaction runs, so the model sees the unredacted image ([`extraction.py`](../../backend/app/extraction.py)).
- **Upload limits**: 20 MB per file (413 above that), and 422 when no text can be extracted ([`api.py`](../../backend/app/api.py)). There is no file-type allowlist and no malware scan.
- **[Pseudonymisation](../glossary.md#pseudonymisation)**: the patient appears as a pseudonym derived from the signal ID ([`services/pipeline.py`](../../backend/app/services/pipeline.py)).

A data protection impact assessment (DPIA, GDPR Art. 35) is the adopter's duty.

## Logging, monitoring and audit

Cohors keeps evidence and operational telemetry apart.

| | Audit ledger (evidence) | Operational telemetry |
|---|---|---|
| Purpose | Who decided what, when and why | Faults, latency, alerts |
| Store | Append-only SQL ledger tables with a hash chain; digests in WORM blob storage | Application Insights and Log Analytics via OpenTelemetry ([`observability.py`](../../backend/app/observability.py)) |
| Integrity | Chain verification on request ([`api.py`](../../backend/app/api.py)) | Azure defaults only |
| Retention | 365 days WORM, unlocked ([`storage.bicep`](../../infra/modules/storage.bicep)) | 90 days ([`monitoring.bicep`](../../infra/modules/monitoring.bicep)) |

Three alert rules exist ([`alerts.bicep`](../../infra/modules/alerts.bicep)): a deadline clock at 90 % or more (severity 0); gateway errors such as an ACK code ERROR or server errors (severity 1); and failed agent runs, whose cases fall back to manual review as the [fail-safe](../glossary.md#fail-safe) (severity 2). The action group has no receiver unless `ALERT_EMAIL` is set ([`main.parameters.json`](../../infra/main.parameters.json)). No alert fires on a broken hash chain, or on failed or missing runs of the deadline job and the connector jobs. SQL auditing records ledger operations ([`sql.bicep`](../../infra/modules/sql.bicep)). Telemetry has no personal-data filter, so log messages must not carry free text from signals. Legal retention periods are longer; see [Retention](../regulatory-requirements.md#retention).

## Compliance view

Security controls support these obligations; they do not fulfil them alone. The analysis is in [Regulatory requirements](../regulatory-requirements.md).

| Obligation | Security control in Cohors | Analysis |
|---|---|---|
| ISO 13485 §4.2.5, control of records | Hash-chained ledger, SQL ledger tables, WORM digests | [ISO 13485 and the ledger](../regulatory-requirements.md#iso-13485-and-the-ledger) |
| ISO 13485 §4.1.6, validation of QMS software | Prompt hash per agent call; prompt and rule changes need four-eyes approval and a passed eval gate | [EN ISO 13485:2016](../regulatory-requirements.md#en-iso-134852016) |
| MDR Art. 15, PRRC | Report approval only by the PRRC role, with a four-eyes check | [PMS system, QMS and roles](../regulatory-requirements.md#pms-system-qms-and-roles) |
| GDPR Art. 32, security of processing appropriate to the risk | Entra identities, private endpoints, TLS, redaction, audit trail | [AI Act and data protection](../regulatory-requirements.md#ai-act-and-data-protection) |

ISO 13485 §7.3.9 (design changes) concerns the manufacturer's device design and is out of scope, as on the regulatory page. Cohors is not validated and does not replace a QMS or an information security management system (ISMS). Open points are listed under [Known gaps](../regulatory-requirements.md#known-gaps).

## Before production

- [ ] Set an Entra client ID so that `AUTH_MODE` becomes `entra`; never deploy with `ENTRA_SKIP` ([`main.bicep`](../../infra/main.bicep), [`entra-app.ps1`](../../infra/scripts/entra-app.ps1)).
- [ ] If you configure the backend outside the Bicep deployment, set `ENTRA_API_AUDIENCE` or `ENTRA_CLIENT_ID` in Entra mode, ideally enforced at start-up; without either, the backend skips the audience check ([`auth.py`](../../backend/app/auth.py)).
- [ ] Assign roles per person instead of using `ENTRA_ASSIGN_DEPLOYER_ROLES` ([`entra-app.ps1`](../../infra/scripts/entra-app.ps1)).
- [ ] Authenticate backend and EUDAMED gateway with Entra tokens or mutual TLS instead of the shared API key and ACK signature secret; until then keep both secrets in Key Vault and rotate them. Add replay protection for acknowledgement callbacks and a plausibility check of the acknowledgement time, for example not before the submission and not in the future ([`security.py`](../../eudamed-gateway/app/security.py), [`gateway_auth.py`](../../backend/app/gateway_auth.py), [`submissions.py`](../../backend/app/services/submissions.py), [`main.bicep`](../../infra/main.bicep)).
- [ ] Remove the simulator for production; with `EUDAMED_MODE=PRODUCTION` the EUDAMED gateway does not mount it ([`main.py`](../../eudamed-gateway/app/main.py)). In the other modes, keep its admin API off, as it is by default. Switch it on only for a demo, with `azd env set SIM_ADMIN_ENABLED true` before `azd provision`, and limit `/sim/admin` with the Bicep parameter `simAdminAllowedIpRanges` ([`main.parameters.json`](../../infra/main.parameters.json), [`main.bicep`](../../infra/main.bicep), [`appgw.bicep`](../../infra/modules/appgw.bicep)).
- [ ] Close the integration paths at the WAF if no caller outside the environment needs them: `azd env set BLOCK_PUBLIC_INTEGRATION_PATHS true` before `azd provision` (default `false`). The WAF rule `BlockPublicIntegrationPaths`, priority 5 in `wafCustomRules`, then answers requests from outside under `/gateway`, `/sim` and `/api/integration` with 403. Backend and EUDAMED gateway call each other inside the Container Apps environment, so submissions and acknowledgements keep working. The EUDAMED mailbox page then does not work in Azure, even with `SIM_ADMIN_ENABLED` on, and an access point outside the environment needs its own route to `/gateway/as4/inbound` ([`main.parameters.json`](../../infra/main.parameters.json), [`appgw.bicep`](../../infra/modules/appgw.bicep)).
- [ ] Set `SEED_ON_STARTUP` to `false`. It defaults to `true` and the Bicep templates do not set it, so the backend also loads demo master data and archived demo signals into an Azure deployment, where they mix with real records ([`config.py`](../../backend/app/config.py), [`main.py`](../../backend/app/main.py)).
- [ ] Use your own TLS certificate from the Key Vault ([`main.bicep`](../../infra/main.bicep)).
- [ ] Lock the WORM immutability policies once retention is agreed; locking cannot be undone ([`storage.bicep`](../../infra/modules/storage.bicep)).
- [ ] Alert on failed or missing runs of the deadline job and the connector jobs; no alert rule covers them, although a silent failure puts the Art. 87 MDR deadlines at risk. Schedule hash-chain verification with an alert, and set `ALERT_EMAIL` ([`alerts.bicep`](../../infra/modules/alerts.bicep), [`main.parameters.json`](../../infra/main.parameters.json)).
- [ ] Finish the network isolation, which was deferred for time reasons: add private endpoints for Foundry, AI Search, the registry and monitoring, and turn off AI Search keys ([`search.bicep`](../../infra/modules/search.bicep), [`ai-foundry.bicep`](../../infra/modules/ai-foundry.bicep)).
- [ ] Set the NSG IDs wherever policy attaches NSGs, and restrict outbound traffic to the connector hosts ([`main.parameters.json`](../../infra/main.parameters.json), [`network.bicep`](../../infra/modules/network.bicep)).
- [ ] Give each app its own managed identity with least privilege ([`role-assignments.bicep`](../../infra/modules/role-assignments.bicep)).
- [ ] Add a file-type allowlist and malware scanning for uploads ([`api.py`](../../backend/app/api.py)).
- [ ] Delimit untrusted content in prompts and add prompt-attack detection ([`foundry.py`](../../backend/app/agents/foundry.py)).
- [ ] Redact before scans reach a model, and use ML-based PII detection ([`extraction.py`](../../backend/app/extraction.py), [`pii.py`](../../backend/app/agents/pii.py)).
- [ ] Filter personal data from telemetry ([`observability.py`](../../backend/app/observability.py)).
- [ ] Define retention per record type in your QMS and implement it: no template meets Art. 10(8) MDR, which for implantable devices asks for at least 15 years after the last device has been placed on the market ([Retention](../regulatory-requirements.md#retention)). Turn off SQL auto-pause so that long-term backups apply (at most 10 years), and export records periodically to WORM storage under a locked policy of matching length ([`sql.bicep`](../../infra/modules/sql.bicep), [`storage.bicep`](../../infra/modules/storage.bicep)).
- [ ] Export the PMS records before you remove a deployment: cases, reports, audit trail, evidence and ledger digests. `azd down` deletes the database, the storage account and Log Analytics, and Cohors has no export step ([`azure.yaml`](../../azure.yaml)).
- [ ] Write a restore procedure for the database and the blob storage and rehearse it; neither exists yet ([Operations](../implementation/operations.md#backup-and-retention)).
- [ ] Keep real data off the local stack. Compose binds its ports to `127.0.0.1` and needs your own SA password and gateway secrets in `.env`, but the stack has no TLS and demo sign-in needs no password ([`docker-compose.yml`](../../docker-compose.yml)).
- [ ] Pin packages with hashes and images by digest, scan both, and run the frontend as non-root ([`requirements.txt`](../../backend/requirements.txt), [`frontend/Dockerfile`](../../frontend/Dockerfile)).
- [ ] Carry out a DPIA and validate Cohors within your QMS ([Regulatory requirements](../regulatory-requirements.md)).

## Related

- [Security policy](../../SECURITY.md): reporting a vulnerability.
- [Regulatory requirements](../regulatory-requirements.md): obligations behind these controls; known gaps.
- [Data architecture](data-architecture.md#ledger): ledger tables, hash chain and digests.
- [System overview](system-overview.md): components and Azure services.
- [Agent orchestration](agent-orchestration.md): agents, their tools and the case state machine.
- [ADR-004: Ledger architecture](../decisions/ADR-004-ledger-architecture.md): design of the tamper-evident ledger.
- [ADR-008: Blinded verifier](../decisions/ADR-008-blinded-verifier.md): why the verifier works without the first assessment.
- [Deployment guide](../implementation/deployment-guide.md): parameters and hooks named here.
- [Glossary](../glossary.md): terms used here.
- [EUDAMED gateway and simulator](../../eudamed-gateway/README.md): interfaces of the gateway.
