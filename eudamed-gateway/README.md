# EUDAMED gateway

Python 3.12/FastAPI service (port **8100**) that translates canonical PMS reports (concept, section 5) into EUDAMED-compliant XML messages
(pilot schema `pms-pilot-v0`). It submits them via **AS4/M2M** to EUDAMED or through the national interim channels
(**HPRA**, **MHRA MORE**), receives acknowledgements, archives every sent and received message as evidence (SHA-256)
and reports the result back to the backend. Because real EUDAMED access is not always available, the service contains a
complete **EUDAMED access point simulator** with fault injection.

> Pilot – fictional data. The XSDs under `schemas/` are **pilot schemas**, modelled on the MIR form 7.3.1, FSCA/FSN,
> trend report, PSR and PSUR. Before production use, they must be replaced by the official EUDAMED XSDs (DTX/"Data Exchange")
> (see "Deviations").

Described in detail: channels, status model, error handling, simulator and migration checklist in
[EUDAMED gateway](../docs/implementation/eudamed-gateway.md); registration, certificates and M2M access in
[EUDAMED registration and certificates](../docs/implementation/eudamed-registration.md).

## Architecture

```mermaid
flowchart LR
  BE[Backend :8000] -- POST /gateway/submissions --> API[Gateway API]
  API --> MAP[Mapper + XSD validation]
  API --> PRE[Pre-check Art. 123(3)(ec)\nActor / Device / Certificate]
  PRE -- PullRequest --> AS4
  MAP --> ROUTE{Channel}
  ROUTE -- EUDAMED --> AS4[AS4/M2M client\nIdempotency, retry/backoff]
  ROUTE -- HPRA --> HPRA[HPRA package .eml\nPDF + HTML + XML]
  ROUTE -- MHRA_MORE --> MORE[MORE form GB/EU]
  AS4 -- SIMULATOR --> SIM[/sim/as4/msh\nEUDAMED simulator/]
  AS4 -- PLAYGROUND/PRODUCTION --> AP[Domibus Access Point\n(C2) -> EUDAMED (C3)]
  SIM -- Acknowledge (async) --> IN[/gateway/as4/inbound/]
  AP -- Acknowledge --> IN
  IN --> EV[(Evidence: local / Blob WORM\nSHA-256)]
  IN -- Callback --> CB[BACKEND_URL/api/integration/eudamed/ack]
```

Status model: `QUEUED → SENT → ACKNOWLEDGED` (ackCode `SUCCESS`/`WARNING`) or `FAILED`
(ackCode `ERROR` = business rejection; without ackCode = transport/ebMS error, resend possible).

## API (contract according to concept, section 11.2)

OpenAPI document: [`openapi.json`](openapi.json) (regenerate with `python scripts/export_openapi.py`), live at `/docs`.
All `/gateway` routes and `/sim/as4/msh` require the header `X-API-Key` (see
[Authentication](#authentication-machine-to-machine)); `/health` and `/sim/admin/*` do not.

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Health check (mode, evidence store, simulator) |
| POST | `/gateway/submissions` | Submit a report → `202 {submissionId, messageId, correlationId, status, channel, idempotentReplay, warnings}`; idempotent repeat → `200` |
| GET | `/gateway/submissions` | List (filters `status`, `channel`, `reportType`, `jurisdiction`, `correlationId`, `limit`, `offset`) |
| GET | `/gateway/submissions/{id}` | Status, `ackCode`, `processingReport`, `eudamedReference`, `evidenceXml`, `evidence[]` (URI + SHA-256) |
| POST | `/gateway/submissions/{id}/resend` | Resend (EUDAMED only, `FAILED` without ackCode; same messageID) |
| GET | `/gateway/submissions/{id}/evidence/{name}` | Evidence file; hash is verified, header `X-Evidence-SHA256` |
| POST | `/gateway/precheck` | Pre-check without sending (optional `today` for tests) |
| POST | `/gateway/masterdata/pull` | `{entity: ACTOR\|DEVICE\|CERTIFICATE, criteria, pageNumber, pageSize, allPages}` via AS4 PullRequest/PullResponse |
| POST | `/gateway/as4/inbound` | AS4 inbound for Acknowledge messages (access point → gateway) |
| * | `/sim/as4/msh`, `/sim/admin/*` | Simulator (not in `PRODUCTION` mode); `/sim/admin/*` without a key and off by default (`SIM_ADMIN_ENABLED`) |

### Authentication (machine to machine)

The gateway has only machines as callers; the browser calls only the simulator admin API `/sim/admin/*`, which is only
switched on for demos.

| Direction | Mechanism |
|---|---|
| Backend → `/gateway/*` | Header `X-API-Key` = `GATEWAY_API_KEY`, constant-time comparison |
| Access point → `/gateway/as4/inbound` | Header `X-API-Key`. In `SIMULATOR` mode the simulator sends it itself; a real access point (Domibus) must send it along |
| AS4 client → `/sim/as4/msh` | Header `X-API-Key`, only in `SIMULATOR` mode; the key never goes to a real access point |
| Gateway → backend callback | HMAC-SHA256 signature with `GATEWAY_ACK_SECRET`, see [Backend callback](#backend-callback) |

Fail closed: without `GATEWAY_API_KEY`, the protected routes respond with `503`; a missing or wrong key results in
`401` with `WWW-Authenticate: ApiKey`. Without `GATEWAY_ACK_SECRET`, the gateway sends no callback. Backend and gateway
need the same values; both are random strings (in Azure, the azd hook `infra/scripts/gateway-secrets.*` generates them).
In `/docs`, the key can be entered via "Authorize".

`/sim/admin/*` (fault injection, EUDAMED mailbox page) remains without a key because the frontend calls it in the browser. That is why
it is off by default (`404 simulator admin API disabled`) and is only deliberately switched on for demos: locally with
`SIM_ADMIN_ENABLED=true` in the `.env` (Docker Compose), in Azure with `azd env set SIM_ADMIN_ENABLED true` before `azd provision`.
In `PRODUCTION` mode it always stays off. In Azure, `simAdminAllowedIpRanges` on the Application Gateway additionally restricts the
source IPs (see [infra/README.md](../infra/README.md)).

### Submission

```json
{
  "reportType": "MIR_INITIAL | MIR_FOLLOWUP | MIR_FINAL | FSCA | TREND | PSR | PSUR",
  "jurisdiction": "EU | IE | GB | NI",
  "channel": "EUDAMED | HPRA | MHRA_MORE",
  "correlationId": "case/workflow ID (any string or UUID)",
  "payload": { "...canonical JSON (concept, section 5)..." },
  "skipPrecheck": false
}
```

`channel` is optional; the defaults are EU→EUDAMED, IE→HPRA, GB→MHRA_MORE and NI→MHRA_MORE.
Rules: PSUR only via EUDAMED (to the notified body), EUDAMED not for GB, HPRA only for IE and MHRA_MORE only for GB/NI.
Violations lead to `422 INVALID_CHANNEL`.

Error responses: `{error, message, details}` with `MAPPING_ERROR`, `SCHEMA_VALIDATION_FAILED`, `INVALID_CHANNEL` or
`PRECHECK_FAILED` (all 422).

**Idempotency:** The key is `correlationId|reportType|jurisdiction|channel|reportId|reportVersion`. At AS4 level, the
`messageID` is idempotent: a resend uses the same bytes, and the simulator detects duplicates and returns the original
Receipt again.

**correlationId:** The M2M field `correlationID` must be a UUID. If the passed `correlationId` is not a UUID,
a UUIDv5 (`m2mCorrelationId`) is derived deterministically; the original `correlationId` is kept in the record and in the callback.

### Canonical payload (excerpt)

| reportType | Mandatory fields (mapping error if missing) |
|---|---|
| MIR_* | `device` (basicUdiDi/udiDi/eudamedDi + tradeName), `incident.awarenessDate`, `incident.countryOfIncident` (EU), `incident.seriousness` (or `reportingTimelineDays` 2/10/15), `incident.description` |
| FSCA | `devices[]`, `fsca.reasonForFsca`, `fsca.actionDescription`, `fsca.countriesAffected` (EU), optional `fsca.fsn{summary,…}`, `fsca.lots[]` |
| TREND | `devices[]`, `trend.indicators[]{name, threshold, observedRate, eventCount, observationWindow{start,end}}`, `trend.trendDescription` |
| PSR | `devices[]`, `psr.agreementReference`, `psr.reportingPeriod{start,end}`, `psr.eventDescription`, optional `psr.cases[]` |
| PSUR | `devices[]`, `psur.notifiedBody.number`, `psur.reportingPeriod`, `psur.benefitRiskConclusion`, optional `salesVolume`, `incidentSummary[]` |

General: `reportId`, `reportVersion`, `manufacturer{srn,name,country}`, `previousReference` (follow-up/final),
IMDRF codes as `{"A": ["A0401"], "E": ["E0506"]}` or as a list. The mappers accept common alias names
(see `app/mapping/reports.py`).
Form variants: EU MIR `EU_7.3.1`; GB (MHRA_MORE) `GB_7.2.1` or `GB_FSCA_2.8` with GMDN instead of EMDN and
MHRA fallback IMDRF codes (flagged as a warning). NI uses the EU form with country code `XI`.

### Backend callback

If `BACKEND_URL` is set, the gateway sends, after every final state (`ACKNOWLEDGED`/`FAILED`), a
`POST {BACKEND_URL}/api/integration/eudamed/ack` (with retries; alternatively, the backend can query the status via GET):

```json
{ "submissionId": "...", "messageId": "...", "correlationId": "...", "reportType": "MIR_INITIAL", "jurisdiction": "EU",
  "channel": "EUDAMED", "status": "ACKNOWLEDGED", "ackCode": "SUCCESS", "eudamedReference": "MIR-IE-2026-000001",
  "processingReport": {"ackCode": "SUCCESS", "entityReports": [...], "messages": [...]}, "error": null,
  "evidence": [{"type": "AS4_PUSH", "name": "...", "uri": "...", "sha256": "...", "messageId": "..."}],
  "traceId": "...", "acknowledgedAt": "..." }
```

The `sha256` values are intended for the ledger entry in the backend (SQL Ledger).

**Signature:** Every callback carries `X-Gateway-Timestamp` (Unix seconds) and `X-Gateway-Signature: sha256=<hex>`, the
HMAC-SHA256 with `GATEWAY_ACK_SECRET` over `<timestamp>.<raw body>`; every attempt gets a fresh timestamp. The
backend rejects callbacks without a valid signature or with a timestamp outside ±300 s
(`GATEWAY_ACK_MAX_SKEW_SECONDS`), even with `AUTH_MODE=demo`. Then only polling via `GET /gateway/submissions/{id}` remains.
Test vector (checked in both test suites): secret `test-ack-secret`, timestamp `1764000000`, body
`{"submissionId":"s1","status":"ACKNOWLEDGED"}` yields
`sha256=682d66d1f9650f10076c37a048388b1d0b584b8c1dd957cbd1cd95be71e53155`.

## Operating modes (`EUDAMED_MODE`)

| Mode | Behaviour |
|---|---|
| `SIMULATOR` (default) | AS4 runs in-process against `/sim/as4/msh` (or against `EUDAMED_AS4_ENDPOINT`); tokens `sim-token-<module>` |
| `PLAYGROUND` | Sending to your own Domibus access point, which is connected to the EUDAMED Playground (Acceptance); simulator routes remain available |
| `PRODUCTION` | Sending to the production access point; `/sim/*` is not registered |

### Prerequisites for PLAYGROUND/PRODUCTION

1. **Actor registration and SRN**: The manufacturer is registered in EUDAMED (Actor module), the SRN is set (`EUDAMED_SRN`).
2. **LAA onboarding**: The Local Actor Administrator requests M2M access (Data Exchange) and generates, for each module
   (ACTOR, DEVICE/UDI, CERTIFICATE, VIGILANCE, PSUR), a **Security Key / serviceAccessToken**. These are stored as Key Vault secrets
   `eudamed-token-actor`, `eudamed-token-device`, `eudamed-token-certificate`, `eudamed-token-vigilance` and `eudamed-token-psur`
   (alternatively as environment variables `EUDAMED_TOKEN_<MODULE>`).
3. **eDelivery Access Point (Domibus, C2)**: It must be operated (e.g. as a container in Azure, maintained by the operator),
   including an eDelivery PKI certificate (signing/encryption), party ID registration with the Commission, PMode configuration
   for EUDAMED (C3) and firewall clearances. The gateway talks to this access point (`EUDAMED_AS4_ENDPOINT`, party ID
   `EUDAMED_PARTY_ID`, recipient `EUDAMED_RECIPIENT_PARTY_ID`). Domibus handles signing, encryption, compression and MIME attachment.
4. **Mandatory test in the Playground**: Before productive M2M use, successful test submissions in the EUDAMED Playground
   must be demonstrated (Commission requirement for M2M users; cf. Implementing Regulation (EU) 2021/2078 on EUDAMED functionality).
   For this, set `EUDAMED_MODE=PLAYGROUND`.
5. **National interim channels**: Until use of the vigilance module becomes mandatory, national channels apply (IE: HPRA,
   GB/NI: MHRA MORE). In the pilot these are **always simulated** (package generation and evidence, no real sending).

## Configuration

| Variable | Default | Description |
|---|---|---|
| `APP_ENV` | `local` | Environment (health) |
| `OTEL_SERVICE_NAME` | `eudamed-gateway` | Service name for telemetry |
| `EUDAMED_MODE` | `SIMULATOR` | `SIMULATOR` \| `PLAYGROUND` \| `PRODUCTION` |
| `BACKEND_URL` | – | Base URL for ack callbacks |
| `GATEWAY_API_KEY` | – (required) | Key for `X-API-Key` on `/gateway/*` and `/sim/as4/msh`; without a value these routes respond with 503 |
| `GATEWAY_ACK_SECRET` | – (required with `BACKEND_URL`) | HMAC key of the backend callbacks; without a value the gateway sends no callbacks |
| `PUBLIC_BASE_URL` | – | Public base URL (info) |
| `EVIDENCE_STORAGE_ACCOUNT_URL` / `AZURE_STORAGE_ACCOUNT_URL` | – | Blob evidence store (otherwise local `DATA_DIR/evidence`) |
| `EVIDENCE_CONTAINER` | `evidence` | Container (WORM/immutability policy set by infra) |
| `AZURE_KEY_VAULT_URL` | – | Key Vault for module tokens (only outside SIMULATOR) |
| `AZURE_CLIENT_ID` | – | User-assigned managed identity |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | – | Enables `azure-monitor-opentelemetry` |
| `SIM_ADMIN_ENABLED` | `false` | Simulator admin API (browser, without a key); `true` only for demos (EUDAMED mailbox page) |
| `EUDAMED_AS4_ENDPOINT` | – | URL of the access point (MSH) |
| `EUDAMED_PARTY_ID` / `EUDAMED_RECIPIENT_PARTY_ID` / `EUDAMED_SRN` | `PMS-PILOT-AP` / `EUDAMED-AP` / – | AS4 parties and SRN. Without `EUDAMED_SRN`, `SIMULATOR` mode sends as the fictional manufacturer from `app/simulator/seed.py`, the other modes with the placeholder `XX-MF-000000000` |
| `EUDAMED_TOKEN_<MODULE>` | – | Module tokens (override Key Vault) |
| `AS4_TIMEOUT_SECONDS`, `AS4_MAX_RETRIES`, `AS4_BACKOFF_SECONDS` | 10 / 3 / 0.5 | Retry with exponential backoff (429/5xx/timeout) |
| `SIM_ACK_DELAY_SECONDS`, `SIM_TIMEOUT_SECONDS`, `SIM_INBOUND_URL` | 2 / 30 / – | Simulator |
| `INTERIM_ACK_DELAY_SECONDS` | 1 | Simulated national acknowledgement |
| `CERTIFICATE_WARNING_DAYS` | 90 | Warning threshold for expiring certificates |
| `MASTERDATA_CACHE_SECONDS` | 300 | Cache for pre-check pulls |
| `CALLBACK_RETRIES` | 3 | Retries for the backend callback |
| `DATA_DIR`, `GATEWAY_DB_PATH`, `EVIDENCE_DIR`, `CORS_ORIGINS` | `./data` | Local paths, CORS |

## Pre-submission check (MDR Art. 123(3)(ec))

Before every submission (except with `skipPrecheck`), the master data is checked via M2M pull:

- `ACTOR_ACTIVE`: The manufacturer (SRN) is registered and active.
- `DEVICE_REGISTERED`: Basic UDI-DI/UDI-DI is registered. Legacy devices are `NOT_APPLICABLE`.
- `CERTIFICATE_VALID`: The certificate is valid; if it expires within 90 days, `WARNING` is set.

A `FAIL` results in `422 PRECHECK_FAILED` with the check list in `details`. For GB the check is `NOT_APPLICABLE`
(no EUDAMED master data).

## Simulator

`POST /sim/as4/msh` validates the following:
- SOAP/ebMS envelope, Base64 payload and M2M XSD
- serviceID and serviceAccessToken
- Domain XSD and mandatory fields
- Master data: actor, device, certificate

Flow:
- **Push**: synchronous AS4 Receipt, then an asynchronous Acknowledge (configurable delay) with `ackCode`
  SUCCESS/WARNING/ERROR and a processing report per entity.
- **PullRequest**: synchronous PullResponse with paging (0-based, `totalElements`/`totalPages`).

References: `MIR-<country>-<year>-NNNNNN`, `FSCA-…`, `MTR-…`, `PSR-…`, `PSUR-<NB number>-<year>-NNNNNN`. A follow-up with
`previousReference` keeps the reference.

Admin API `/sim/admin` (off by default: 404 as long as `SIM_ADMIN_ENABLED` is not `true`; in PRODUCTION mode always 404):

| Method | Path | Purpose |
|---|---|---|
| GET/PUT/DELETE | `/faults` | Configure faults: `latencyMs`, `reject` (alias `rejectAll`), `timeout`, `unavailable`, `expiredToken` (alias `tokenExpired`), `deviceNotRegistered`, `schemaError`, `forceWarning`, `ackDelaySeconds`, `remaining`, `includePull` |
| POST | `/faults/scenario` | `reject`, `timeout_once`, `timeout`, `expired_token`, `device_not_registered`, `latency`, `warning`, `unavailable_once` |
| GET | `/inbox`, `/inbox/{messageId}` | Received reports incl. ack |
| GET | `/messages` | Message history in the frontend's `SimMessage` format (`id`, `direction` INBOUND/OUTBOUND, `type`, `serviceId`, `serviceOperation`, `nodeCode`, `nodeId`, `ackCode`, `eudamedReference`, `payloadXml`; including duplicates) |
| GET | `/masterdata/{entity}` | Seed master data |
| GET | `/status` | Simulator status (`mode`, `faults`, `messageCount`, `pendingAcks`) |
| POST | `/reset?includeGateway=true` | Reset |

By default, faults only affect Push messages; with `includePull: true` they also affect PullRequests.

### Seed master data (fictional, aligned with the backend seed)

| Type | Identifier | Details |
|---|---|---|
| Manufacturer | `IE-MF-000012345` | Example Cardio-Ortho Ltd, ACTIVE |
| Manufacturer (GB) | `GB-MF-000034567` | ACTIVE |
| Authorised representative | `DE-AR-000098765` | ACTIVE |
| Importer | `DE-IM-000055501` | ACTIVE |
| Manufacturer (suspended) | `IE-MF-000099999` | SUSPENDED |
| Notified body | `NB-9901` (number `9901`) | ACTIVE |

| Device | Basic UDI-DI | UDI-DI |
|---|---|---|
| AortaValve TX (heart valve) | `B-UDI-IEMF-AVTX` | `05391234500017` |
| Jelmoran DES (stent) | `B-UDI-IEMF-JLDES` | `05391234500024` |
| Gelvaro Pro | `B-UDI-IEMF-GLVR` | `05391234500031` |
| Lorvinta | `B-UDI-IEMF-LRV` | `05391234500048` |
| SpinaDisc C | `B-UDI-IEMF-SDC` | `05391234500055` |
| Dunvoral ICD | `B-UDI-IEMF-DVLICD` | `05391234500062` |
| Dunvoral ICD (legacy MDD, not registered) | `B-UDI-IEMF-DVLICD-MDD` | `05391234500079` |

| Certificate | Validity |
|---|---|
| `NB9901-QMS-2024-0001` (QMS) | until 2029-02-28 |
| `NB9901-TD-2024-0101` (AVTX, JLDES, DVLICD) | until 2029-02-28 |
| `NB9901-TD-2024-0102` (GLVR, LRV, SDC) | until 2029-05-31 |
| `NB9901-TE-2021-0077` (SDC) | expires in 45 days (relative to today) → WARNING |
| `NB9901-MDD-2019-0042` (legacy) | expired 30 days ago → FAIL |

## Evidence and audit

Every message is stored with SHA-256:
- generated domain XML
- AS4 Push, Receipt or Error
- Acknowledge
- PullRequest/PullResponse
- HPRA `.eml` and MORE JSON

The storage location is local or Azure Blob (`evidence/<submissionId>/…`, WORM). URI and hash are returned in `evidence[]` and
in the callback. The backend anchors them in the ledger.

## Telemetry

OpenTelemetry with `azure-monitor-opentelemetry` when `APPLICATIONINSIGHTS_CONNECTION_STRING` is set. The W3C trace context
is adopted and passed on to the simulator and the callback. Metric: **`gateway_ack_total{ack_code,channel}`**; the ack_code
`TRANSPORT_ERROR` stands for transport errors without an ack.

## Start and test locally

```powershell
cd eudamed-gateway
python -m pip install -r requirements-dev.txt
$env:GATEWAY_API_KEY = python -c "import secrets; print(secrets.token_hex(32))"   # or value from the .env; without a value 503
$env:SIM_ADMIN_ENABLED = "true"   # optional, demos only: simulator admin /sim/admin (default off)
python -m uvicorn app.main:app --port 8100
python -m pytest -q
python scripts/export_openapi.py
```

Docker: `docker build -t eudamed-gateway . && docker run -p 127.0.0.1:8100:8100 -e GATEWAY_API_KEY eudamed-gateway`

## Deviations and pilot simplifications

- **Pilot XSDs** (`pms-pilot-v0`) instead of the official EUDAMED DTX schemas; the structure is modelled on MIR 7.3.1 and the M2M guide.
- **Base64 payload in the SOAP body** instead of a compressed MIME attachment; in reality, Domibus handles signing and encryption.
- **Synchronous PullResponse** to the PullRequest (in real M2M operation asynchronous via the access point).
- **National channels (HPRA, MHRA MORE) always simulated**; `eudamedReference` then contains the national reference
  (`HPRA-VIG-…`, `YYYY/MM/DD/XXX/XXX`).
- `ackCode=ERROR` leads to status `FAILED`.
- Additional endpoints: `/gateway/precheck`, `/gateway/as4/inbound`, `…/resend` and `…/evidence/{name}`; additional flag `skipPrecheck`.
- Non-UUID `correlationId` → derived `m2mCorrelationId` (UUIDv5).
- Pre-check for GB `NOT_APPLICABLE`.
- **Machine-to-machine protection** via a shared key (`X-API-Key`) and HMAC-signed callbacks instead of
  managed identity or mTLS. At the AS4 inbound, the gateway only checks `X-API-Key`, not the AS4 message signature (WS-Security).
