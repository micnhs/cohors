# Security policy

## What this page answers

- How do I report a vulnerability in Cohors, and which version receives fixes?
- Which data may a Cohors deployment hold, and which data does this repository contain?
- Which safeguards does the prototype include, and which gaps must be closed before it holds anything but synthetic data?

Cohors supports the post-market surveillance (PMS) of a medical device manufacturer under the EU Medical Device Regulation (MDR). It triages signals and complaints, flags potential serious incidents against the reporting deadlines and drafts manufacturer incident reports (MIR) for review by medical reviewers, regulatory affairs and the person responsible for regulatory compliance (PRRC). In a productive PMS process these records contain health data of patients, and the reporting deadlines are legal obligations. Confidentiality of case data, integrity of the audit trail and availability ahead of a reporting deadline are therefore the security goals that matter most.

> **Not a medical device. No real data.** Cohors is a prototype built for a capstone project. It is not a medical device, it has not been validated for productive use, and it must not be used to make or submit regulatory decisions. Do not load real patient data, real complaints or real vigilance reports into a deployment of this repository.

## Supported versions

| Version | Supported |
|---|---|
| `v1.0.3` | Yes, on a best-effort basis without a fixed support period |
| `v1.0.2` | Yes, on a best-effort basis without a fixed support period |
| `v1.0.1` | Yes, on a best-effort basis without a fixed support period |
| `v1.0.0-capstone` | Yes, on a best-effort basis without a fixed support period |
| Any other commit or branch | No |

## Reporting a vulnerability

Please do not report a security problem in a public issue, discussion or pull request.

Report it privately through GitHub private vulnerability reporting: on the main page of this repository, open the **Security and quality** tab and select **Report a vulnerability** (see [Privately reporting a security vulnerability](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/report-privately)). If the button is not available, open an issue that only asks for a security contact and leave out any details of the problem. Reports are handled on a best-effort basis; there is no guaranteed response time.

Please include:

- the affected component: backend, frontend, EUDAMED gateway, infrastructure templates, Fabric add-on or agent definitions;
- the version or commit;
- the steps to reproduce and the observed impact;
- whether a real tenant or real data was involved.

Do not include real patient or vigilance data in a report.

## Data in this repository

- The manufacturer, its devices, certificates and cases, the notified body and all persons in `samples/` and in the seed data under `backend/app/seed_data/` are fictitious; see the [demo data overview](samples/README.md).
- Demo users, simulated EUDAMED actors and the senders of the sample e-mails use addresses under example domains. The only other addresses in the repository are public contact addresses of competent authorities.
- The literature test fixtures in `backend/tests/fixtures/connectors/literature/` are fictional records.
- The FSN and EUDAMED test fixtures in `backend/tests/fixtures/connectors/fsn/` and `backend/tests/fixtures/connectors/eudamed/` are shortened copies of public field safety notice listings of competent authorities and of public EUDAMED device records. They name real manufacturers and devices, contain no patient data and serve only to test the parsers.
- No secrets, keys or environment files are committed. `.gitignore` excludes `.env` files and the `.azure/` folder.

## Safeguards in the prototype

| Area | What the code does | Where |
|---|---|---|
| Authentication | With an Entra ID app registration, the backend validates bearer tokens (signature, issuer, audience) and reads the user's app roles. | `backend/app/auth.py` |
| Authorisation | Data routes of the API require one of the pilot roles (medical reviewer, regulatory affairs reviewer, PRRC, auditor, QA, admin). Every pilot role may read; decisions, curation and administration are limited to the responsible roles. | `backend/app/auth.py`, `backend/app/api.py` |
| Human oversight | AI agents only propose, draft and justify. Reportability decisions and report release stay with people; release follows the four-eyes principle, and the releasing person may not be the author or last editor. | [README](README.md), `backend/app/services/` |
| Audit trail | Every status change and agent run is written to a hash-chained audit log. Audit events and decisions are stored in SQL ledger tables, and in Azure the ledger digests are written to storage with a time-based immutability policy. This makes tampering detectable, not impossible. | `backend/app/audit.py`, `backend/app/db_schema.py`, `infra/modules/sql-ledger-digest.bicep`, `infra/modules/storage.bicep` |
| Health data | Narratives are pseudonymised before they reach a language model. | `backend/app/agents/pii.py` |
| Azure data services | SQL Database accepts only Entra ID authentication. Storage disables shared-key access and anonymous blob access. Services authenticate with a managed identity. | `infra/modules/` |
| Edge | Application gateway with a web application firewall in prevention mode and redirect from HTTP to HTTPS. | `infra/modules/appgw.bicep` |
| Authority submissions | By default the EUDAMED gateway runs as a simulator, and the national interim channels for HPRA and MHRA only simulate the send. In this configuration nothing reaches an authority. The EUDAMED playground and production modes are prepared but have not been demonstrated live. | `eudamed-gateway/` |
| Service-to-service | The EUDAMED gateway accepts `/gateway/*` and the simulator's AS4 endpoint only with a shared API key (`X-API-Key`); the backend accepts submission callbacks only with an HMAC-SHA256 signature over timestamp and body, at most 5 minutes off. Both checks also apply in demo mode and refuse all requests when no secret is configured. | `eudamed-gateway/app/security.py`, `backend/app/gateway_auth.py` |
The threat model and the security architecture are described in [Security and compliance](docs/pilot/architecture/security-and-compliance.md).

## Known gaps in the demo configuration

Close these gaps before a deployment holds anything other than synthetic data:

- **Demo login.** Without an Entra ID app registration, for example with `ENTRA_SKIP=true`, backend and frontend run in demo mode (`AUTH_MODE=demo`). The `X-Demo-User` header then selects any demo user, including the admin role, without a password, and requests without the header act as a demo medical reviewer. Demo mode is not authentication.
- **Service-to-service secrets.** Backend and EUDAMED gateway authenticate each other with two shared secrets, not with a caller identity: an API key for the gateway and an HMAC signature on acknowledgements. In Azure they are Container Apps secrets that anyone allowed to list the apps' secrets, for example a Contributor, can read, and rotation is manual. There is no replay protection: a captured acknowledgement can be replayed within its 5-minute window. The backend also takes the acknowledgement time from the callback without a plausibility check, so a callback signed with a leaked secret can set any acknowledgement time, mark the reporting deadline as met and close the case. For production, use Entra ID tokens or mutual TLS, keep the secrets in Key Vault, rotate them, reject replayed acknowledgements and check the acknowledgement time against the submission.
- **Simulator admin API.** `/sim/admin` has no key, because the web app's EUDAMED mailbox page calls it from the browser. It is therefore off by default (404; the page shows a notice) and is switched on deliberately for demos: locally with `SIM_ADMIN_ENABLED=true` in `.env`, in Azure with `azd env set SIM_ADMIN_ENABLED true` before `azd provision`. With `EUDAMED_MODE=PRODUCTION` the route is never active, because the gateway then does not mount the simulator. While it is on, anyone who can reach it can read submitted messages, inject faults and reset the simulator. In Azure the source address filter `simAdminAllowedIpRanges` is empty by default, which leaves the route open to every source address; set it to the operators' address ranges before switching the route on, and switch the route off after the demo.
- **Local stack.** Compose has no default passwords: it stops unless `.env` sets `MSSQL_SA_PASSWORD`, `GATEWAY_API_KEY` and `GATEWAY_ACK_SECRET`, and it publishes the ports on `127.0.0.1` only. The stack has no TLS and demo sign-in needs no password; keep real data off it.
- **Cross-origin requests.** The backend allows the local frontend origin with credentials by default. Set `CORS_ORIGINS` explicitly for any other deployment.
- **Retention.** The immutability (WORM) policies on the ledger digest container and on the container for EUDAMED evidence keep blobs for 365 days and are not locked (`infra/modules/storage.bicep`). Long-term retention of SQL backups is off while auto-pause is configured, which is the default (`infra/modules/sql.bicep`), and Log Analytics keeps logs for 90 days (`infra/modules/monitoring.bicep`). The MDR requires a manufacturer to keep the technical documentation for at least ten years after the last device has been placed on the market, and for at least 15 years for implantable devices (Article 10(8)). Align the retention periods with these obligations and then lock the policies; a locked policy can no longer be removed or shortened.

## Related

- [Security and compliance architecture and threat model](docs/pilot/architecture/security-and-compliance.md)
- [Compliance traceability](docs/pilot/compliance-traceability.md)
- [Configuration reference](docs/pilot/installation/configuration-reference.md)
- [Limitations](docs/evaluation/limitations.md)
- [Demo data overview](samples/README.md)
- [License](LICENSE)
