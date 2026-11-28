# EUDAMED gateway

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

**What this page answers**

- What the EUDAMED gateway sends, and to whom: which MDR reports, which channels, which jurisdictions.
- How one report travels from the backend to EUDAMED and back, and what is kept as evidence on the way.
- How the gateway behaves when something goes wrong: status model, retries, idempotency, error codes.
- What changes between `SIMULATOR`, `PLAYGROUND` and `PRODUCTION`, and what must happen before the first real submission.
- How the simulator and its fault injection work.

**PMS relation.** *Process step:* electronic submission of vigilance and post-market surveillance (PMS) reports after the case decision. *Obligation:* serious incidents and field safety corrective actions (FSCA) are reported "through the electronic system referred to in Article 92" (MDR Art. 87(1)), together with trend reports (Art. 88) and periodic summary reports (Art. 87(9)). For class III and implantable devices the periodic safety update report (PSUR) goes to the notified body through the electronic system of Art. 92 (Art. 86(2)). Until that system is fully functional, the interim rules of Art. 123(3) apply (see [Interim channels](#interim-channels)). *Role:* the gateway transmits; it decides nothing. The decision whether and what to report stays in the backend case workflow and with the person responsible for regulatory compliance (PRRC, Art. 15). How to obtain the registrations, keys and access point the gateway needs is described in [EUDAMED registration and certificates](eudamed-registration.md).

> Cohors is a prototype, not a medical device. It is not validated under ISO 13485 or IEC 62304, it is not legal advice, and it ships with synthetic data only. The manufacturer in all samples, Example Cardio-Ortho Ltd (SRN `IE-MF-000012345`), is fictional; so are all devices, certificates and references on this page.

**Evidence labels.** *measured*: result of a run of the code or tests. *observed*: behaviour seen in the code or in a test, with `path:line`. *configured*: a default or setting in code. *estimated*: an assessment without measurement. *PENDING*: not verifiable at the time of writing. Line numbers refer to the code base at the time of writing. All 73 gateway tests pass (`python -m pytest` in `eudamed-gateway/`, 73 passed; measured, 2026-11-24).

## 1. Purpose and scope

The gateway is a separate service (`eudamed-gateway/`, FastAPI, port 8100). It isolates everything EUDAMED-specific from the backend: XML schemas, AS4 transport, module security keys, access-point addressing and the national interim channels. The backend hands over a report in the canonical data model and later receives the result through a callback. Cohors connects by M2M because the Commission releases the EUDAMED modules one by one and some are already mandatory: the connection keeps Cohors compatible and prepares it for the obligations still to come. The roll-out follows Regulation (EU) 2024/1860; the status is in [EUDAMED registration and certificates, section 6.2](eudamed-registration.md#62-gradual-roll-out). The decision and the reason for a separate service are recorded in [ADR-006](../decisions/ADR-006-eudamed-integration.md).

### Reports handled

| `reportType` | MDR basis | Pilot XML root | Typical channel |
|---|---|---|---|
| `MIR_INITIAL`, `MIR_FOLLOWUP`, `MIR_FINAL` | Art. 87(1), 89; MIR form | `ManufacturerIncidentReport` | EUDAMED Vigilance |
| `FSCA` (incl. field safety notice) | Art. 87(1)(b), 89(8) | `FieldSafetyCorrectiveActionReport` | EUDAMED Vigilance |
| `TREND` | Art. 88 | `TrendReport` | EUDAMED Vigilance |
| `PSR` (periodic summary report) | Art. 87(9) | `PeriodicSummaryReport` | EUDAMED Vigilance |
| `PSUR` | Art. 86 | `PeriodicSafetyUpdateReport` | EUDAMED PSUR (to the notified body) |

The mapping from report type to schema file is in `eudamed-gateway/app/mapping/validation.py:12-23` (observed). The gateway also **pulls** master data (actor, device/UDI, certificate) for the pre-submission check and for the UI (`POST /gateway/masterdata/pull`, `eudamed-gateway/app/api/gateway.py:141`; observed).

### Out of scope

- The decision whether a report is due, and its deadline. That belongs to the backend ([ADR-007](../decisions/ADR-007-deadline-clock.md)).
- Registering actors, devices or certificates in EUDAMED. The gateway only reads master data; registration is a manual process ([EUDAMED registration and certificates](eudamed-registration.md)).
- Reading literature or field safety notices from external sources. That is the read-only connector described in [Connectors: FSN, EUDAMED, literature](connectors.md).
- Clinical investigations and performance studies.

### Interim channels

As long as the EUDAMED vigilance module is not mandatory, reports go to the competent authorities by the national routes that the transition rules allow (MDR Art. 123(3)(d) as amended by Regulation (EU) 2024/1860; dates in [EUDAMED registration and certificates, section 6](eudamed-registration.md#6-vigilance-and-pms-reporting)). Point (ec) of the same paragraph links reporting to the registration of the actor, the device and the certificate; the gateway checks these before sending (section 3, step 6). The gateway models one national route for IE and the MHRA route for GB and NI:

| Jurisdiction | Allowed channels | What the gateway produces |
|---|---|---|
| EU, IE, NI | `EUDAMED` | AS4 Push to EUDAMED |
| IE | `HPRA` | E-mail package (`.eml` with PDF summary, HTML and XML) to the HPRA vigilance mailbox. The send is simulated. |
| GB | `MHRA_MORE` | MORE submission (JSON) with the GB MIR form. The send is simulated. |
| NI | `MHRA_MORE` | MORE submission with the EU MIR form (Windsor Framework). The send is simulated. |

The routing rules are in `eudamed-gateway/app/channels/routing.py:14-40` (observed): a PSUR only goes through EUDAMED and never for GB, GB never goes to EUDAMED, HPRA only serves IE, and MHRA MORE only serves GB and NI. A request with a forbidden combination is rejected with `422 INVALID_CHANNEL`. The national packages are built in `eudamed-gateway/app/channels/interim.py:76` (HPRA) and `:98` (MHRA; observed). The HPRA mailbox is a placeholder on a reserved domain (`eudamed-gateway/app/channels/interim.py:23`; configured): nothing leaves the system.

## 2. Components

```mermaid
flowchart LR
  be["Backend<br/>(case, ledger)"] -- "POST /gateway/submissions<br/>X-API-Key" --> api["Gateway API<br/>/gateway"]
  api --> pre["Pre-check<br/>actor, device, certificate"]
  api --> map["Mapper<br/>canonical JSON to XML"]
  map --> xsd["XSD validation<br/>pms-pilot-v0"]
  xsd --> as4["AS4 client<br/>retry, backoff"]
  xsd --> nat["Interim channels<br/>HPRA, MHRA MORE"]
  as4 -- "SIMULATOR" --> msh["Simulator MSH<br/>/sim/as4/msh"]
  as4 -- "PLAYGROUND,<br/>PRODUCTION" --> ap["Own access point<br/>(e.g. Domibus)"]
  ap --> eu["EUDAMED<br/>access point"]
  msh -- "Acknowledge" --> inb["AS4 inbound<br/>/gateway/as4/inbound"]
  ap -- "Acknowledge" --> inb
  adm["Simulator admin<br/>/sim/admin"] -. "faults" .-> msh
  inb -- "signed callback" --> be
  api --> ev[("Evidence store<br/>WORM, SHA-256")]
  api --> db[("Submission store<br/>SQLite")]
  api -.-> otel["OpenTelemetry<br/>gateway_ack_total"]
```

*Source: [eudamed-gateway-components.mmd](../diagrams/eudamed-gateway-components.mmd).*

| Component | Code | Responsibility |
|---|---|---|
| Gateway API | `eudamed-gateway/app/api/gateway.py:20` | REST contract for the backend: submissions, resend, evidence download, pre-check, master-data pull, AS4 inbound |
| Submission service | `eudamed-gateway/app/service.py` | Orchestration: mapping, pre-check, idempotency, dispatch, Acknowledge handling, callback |
| Mappers | `eudamed-gateway/app/mapping/reports.py:284` (MIR), `:377` (FSCA), `:448` (trend), `:506` (PSR), `:547` (PSUR) | Canonical JSON to pilot XML |
| XSD validation | `eudamed-gateway/app/mapping/validation.py:46-61` | Validates every document against `eudamed-gateway/schemas/pms-pilot-v0-*.xsd` |
| Envelope | `eudamed-gateway/app/as4/envelope.py` | M2M messages (Push, PullRequest, PullResponse, Acknowledge) and the SOAP/ebMS3 UserMessage around them |
| AS4 client | `eudamed-gateway/app/as4/client.py` | HTTP transport, timeouts, retries |
| Pre-check | `eudamed-gateway/app/precheck.py` | Actor, device and certificate check before sending |
| Evidence store | `eudamed-gateway/app/evidence.py` | Write-once storage of every message with SHA-256 |
| Submission store | `eudamed-gateway/app/store.py:1` | Gateway-local SQLite state. The backend ledger is the system of record. |
| Callback | `eudamed-gateway/app/callback.py:19` | `POST {BACKEND_URL}/api/integration/eudamed/ack` |
| Simulator | `eudamed-gateway/app/simulator/` | Mock EUDAMED access point and admin API. Mounted only outside `PRODUCTION` (`eudamed-gateway/app/main.py:62-64`). |
| Telemetry | `eudamed-gateway/app/telemetry.py` | Traces, logs and the `gateway_ack_total` counter |

## 3. End-to-end flow of one report

```mermaid
sequenceDiagram
  autonumber
  participant BE as Backend
  participant API as Gateway API
  participant PC as Pre-check
  participant MX as Mapper + XSD
  participant EV as Evidence store
  participant C as AS4 client
  participant MSH as MSH (simulator or AP)
  participant IN as AS4 inbound
  BE->>API: POST /gateway/submissions
  API->>MX: map and validate
  API->>PC: PullRequest actor, device, cert
  PC-->>API: passed or 422 PRECHECK_FAILED
  API->>EV: report.xml + SHA-256
  API-->>BE: 202 submissionId, QUEUED
  API->>EV: as4-push.xml
  C->>MSH: Push (base64 payload)
  MSH-->>C: AS4 Receipt
  Note over API: status SENT
  MSH->>IN: Acknowledge (async, ackCode)
  IN->>EV: as4-acknowledge.xml
  IN-->>MSH: AS4 Receipt
  Note over API: ACKNOWLEDGED or FAILED
  API->>BE: signed callback with evidence hashes
```

*Source: [eudamed-gateway-submission-sequence.mmd](../diagrams/eudamed-gateway-submission-sequence.mmd).*

The steps, with the code that performs them (all observed):

1. **Handover.** The backend calls `POST /gateway/submissions` with `reportType`, `jurisdiction`, optional `channel`, `payload` (canonical JSON) and `correlationId` (`eudamed-gateway/app/api/gateway.py:27-33`, `:72-85`). The backend's case ID is a good `correlationId`.
2. **Routing.** `resolve_channel` sets or checks the channel (`eudamed-gateway/app/service.py:82-86`).
3. **Mapping.** The mapper turns the canonical payload into a pilot XML document. Missing mandatory fields raise `MAPPING_ERROR` (`eudamed-gateway/app/service.py:87-92`). An approved incomplete initial or follow-up MIR may omit the device identification; the XML then carries `incompleteReport` (see [Incomplete initial reports](#incomplete-initial-reports)). For GB the mapper fills missing IMDRF annexes with MHRA fallback codes (`eudamed-gateway/app/mapping/reports.py:19`, `:242-246`).
4. **XSD validation.** The document is validated against its schema. On failure the request ends with `SCHEMA_VALIDATION_FAILED` and the first validation messages (`eudamed-gateway/app/service.py:93-94`). Mapping runs before the pre-check because the pre-check needs the device and certificate taken from the mapped document.
5. **Idempotency check.** See [section 5](#5-retries-idempotency-and-duplicates).
6. **Pre-submission check.** Unless `skipPrecheck` is set, the gateway pulls master data and checks (`eudamed-gateway/app/precheck.py`):
   - `ACTOR_ACTIVE`: the manufacturer SRN exists and is active (`:38-45`).
   - `DEVICE_REGISTERED`: each Basic UDI-DI/UDI-DI is registered; legacy devices (Art. 120) are not applicable (`:49-70`).
   - `DEVICE_IDENTIFIED`: an approved incomplete initial or follow-up MIR may not identify the device yet. This gives a warning instead of a failure, and the registration check is due with the next report (`:57-62`). A UDI-DI that is given but not registered still fails. See [Incomplete initial reports](#incomplete-initial-reports).
   - `CERTIFICATE_VALID`: a missing or expired certificate fails. Expiry within 90 days, or a legacy certificate relying on the Art. 120(2) extension, gives a warning (`:72-98`).
   - If master data cannot be read, the check fails rather than passing silently (`:99-100`). For GB the check is not applicable (`:33-36`).
   - A failure ends the request with `422 PRECHECK_FAILED` and the full check result (`eudamed-gateway/app/service.py:115`). The check can also be called alone: `POST /gateway/precheck` (`eudamed-gateway/app/api/gateway.py:130-138`).
7. **Queue.** The gateway assigns `submissionId`, the M2M `messageId` and the AS4 message ID, stores `report.xml` as evidence, persists the record with status `QUEUED` and answers `202` (`eudamed-gateway/app/service.py:116-171`). If an earlier attempt with the same key failed, the record also gets `attempt` and `previousSubmissionId`, and `previous-attempt.json` as evidence (`:160-167`; see [section 5](#5-retries-idempotency-and-duplicates)). Sending runs in the background (`:169`).
8. **Envelope.** For `EUDAMED` the gateway builds an M2M `Push` and wraps it in a SOAP 1.2/ebMS3 UserMessage, with the M2M XML base64-encoded in the body (`eudamed-gateway/app/service.py:209-219`, `eudamed-gateway/app/as4/envelope.py:3-9`, `:183`, `:354`). The Push carries:
   - the sender node: SRN (`nodeCode`) and party ID (`nodeID`);
   - the recipient node `EUDAMED`;
   - `serviceID` (`VIGILANCE` or `PSUR`) and `serviceOperation` (`POST` for a first version, `PUT` for follow-ups);
   - the module key as `serviceAccessToken`.

   The envelope is stored as `as4-push.xml` before the first attempt (`eudamed-gateway/app/service.py:228`).
9. **Transport.** The AS4 client posts the envelope to the MSH: in `SIMULATOR` in-process to `/sim/as4/msh`, otherwise to `EUDAMED_AS4_ENDPOINT` (`eudamed-gateway/app/as4/client.py:47-59`).
10. **Receipt.** A synchronous AS4 Receipt moves the record to `SENT`; an ebMS error moves it to `FAILED`. Both responses are stored as evidence (`eudamed-gateway/app/service.py:237-250`).
11. **Acknowledge.** EUDAMED processes the message asynchronously and sends an M2M `Acknowledge` back as a new AS4 UserMessage to `POST /gateway/as4/inbound`. It carries `ackCode` (`SUCCESS`, `WARNING`, `ERROR`) and a per-entity processing report with the EUDAMED reference. The gateway does four things (`eudamed-gateway/app/service.py:272-311`):
    - stores it as `as4-acknowledge.xml`;
    - sets `ACKNOWLEDGED` (SUCCESS, WARNING) or `FAILED` (ERROR);
    - counts the outcome;
    - answers with an AS4 Receipt.
12. **Callback.** The gateway posts the result, including all evidence hashes and the trace ID, to the backend (`eudamed-gateway/app/callback.py:22-40`). The backend writes it to its ledger. The backend can also poll `GET /gateway/submissions/{id}`.

For `HPRA` and `MHRA_MORE`, steps 8 to 11 are replaced by three simulated steps: building the national package, sending it, and an interim acknowledgement with a national reference (`eudamed-gateway/app/service.py:317-358`, `eudamed-gateway/app/channels/interim.py:119-122`).

## 4. Status model

```mermaid
stateDiagram-v2
  [*] --> Received
  Received --> Rejected: 422 mapping, XSD or pre-check
  Received --> Replay: same key, accepted or in flight
  Received --> QUEUED: accepted (202)
  Replay --> [*]: 200, existing record
  Rejected --> [*]
  QUEUED --> Sending: dispatch
  Sending --> Retrying: timeout, 429, 5xx
  Retrying --> Sending: backoff
  Sending --> SENT: AS4 Receipt
  Sending --> FAILED: ebMS error or retries spent
  SENT --> ACKNOWLEDGED: ackCode SUCCESS or WARNING
  SENT --> FAILED: ackCode ERROR
  FAILED --> QUEUED: resend (transport failure only)
  FAILED --> Received: same key again, new attempt
  ACKNOWLEDGED --> Callback
  FAILED --> Callback
  Callback --> [*]: signed POST to backend
```

*Source: [eudamed-gateway-states.mmd](../diagrams/eudamed-gateway-states.mmd).*

Only four statuses are stored: `QUEUED`, `SENT`, `ACKNOWLEDGED` and `FAILED`. `ACKNOWLEDGED` and `FAILED` are final (`eudamed-gateway/app/service.py:25`). The other states in the diagram are steps, not records. A rejected request never gets a `submissionId`.

| Status | Meaning | `ackCode` |
|---|---|---|
| `QUEUED` | Accepted, evidence `report.xml` written, not yet received by the MSH | – |
| `SENT` | The MSH confirmed receipt (AS4 Receipt). EUDAMED has not yet decided. | – |
| `ACKNOWLEDGED` | EUDAMED accepted the report; `eudamedReference` is set. With `WARNING`, the processing report lists the warnings. | `SUCCESS`, `WARNING` |
| `FAILED` | Either rejected by EUDAMED (`ackCode` `ERROR`) or not deliverable (no `ackCode`; `error.code` such as `AS4_TRANSPORT_ERROR`) | `ERROR` or none |

A `FAILED` record without `ackCode` is a transport failure and can be resent with `POST /gateway/submissions/{id}/resend`. A business rejection (`ackCode` `ERROR`) cannot be resent (`409 NOT_RESENDABLE`); once a newer attempt exists, the older one cannot be resent either (`409 SUPERSEDED`; `eudamed-gateway/app/service.py:253-265`). After a rejection, the report is corrected in the backend and submitted again: with the same key this creates a new attempt, with a new version a new submission (see [section 5](#5-retries-idempotency-and-duplicates)). For a follow-up the simulator keeps the original reference and increases the version (`eudamed-gateway/app/simulator/msh.py:217-232`).

## 5. Retries, idempotency and duplicates

**Idempotent handover.** The idempotency key is `correlationId|reportType|jurisdiction|channel|reportId|version` (`eudamed-gateway/app/service.py:103`). A second call with the same key returns an existing record with `200` instead of `202` and sends nothing, but only if that record is `ACKNOWLEDGED`, `QUEUED` or `SENT`. An accepted attempt wins over an in-flight one, so an accepted report is never sent twice (`:104-109`; `eudamed-gateway/app/api/gateway.py:72-85`). A new version of the same report gets a new key and therefore a new submission.

**New attempt after a failure.** If all records with the key are `FAILED` (NACK with `ackCode` `ERROR`, or transport failure), the same call creates a new attempt. It runs the pre-check again and gets a new `submissionId` and `messageId`. It also carries `attempt` (1, 2, …) and `previousSubmissionId`, and stores `previous-attempt.json` with the previous message ID, status, `ackCode`, error and evidence hashes (`eudamed-gateway/app/service.py:110`, `:122-123`, `:160-167`). Both fields are returned in the `202` answer and in the callback (`eudamed-gateway/app/callback.py:22-40`). `attempt` counts submission attempts; the older field `attempts` counts AS4 transport tries within one attempt. A late Acknowledge still updates its own attempt through its message ID.

Known limit (observed): after a transport failure the access point may have received the message anyway. A new attempt has a new message ID, so AS4 duplicate elimination does not apply to it. For transport failures `resend` (identical bytes) is the safer path; a new attempt is meant for rejections.

<a id="incomplete-initial-reports"></a>**Incomplete initial reports.** MDR Art. 87(6) allows an initial report that is incomplete, followed by a complete report, and missing information must not hold up the reporting deadline (Art. 87(7)). The backend signals an approved incomplete report in the payload as `incompleteReport {acknowledged, missingFields}`. The mapper then accepts an MIR without device identification and writes `incompleteReport` into the administrative information of the XML (`eudamed-gateway/app/mapping/reports.py:170-173`, `:179-189`). This applies only to the initial and follow-up forms. The final, combined initial/final and final non-reportable forms are the complete report; for them the signal is ignored with a warning, and a missing UDI-DI stays a `MAPPING_ERROR` (`:292-293`). The pre-check reports `DEVICE_IDENTIFIED` as a warning, and the simulator answers `WARNING` with `DEVICE_NOT_IDENTIFIED` (`eudamed-gateway/app/simulator/msh.py:177-185`). A UDI-DI that is given but not registered still fails the pre-check.

**Idempotent transport.** Every retry and every resend uses the *identical bytes* stored as `as4-push.xml`, with the same AS4 message ID and M2M `messageID` (`eudamed-gateway/app/service.py:223-226`). The receiving MSH can therefore eliminate duplicates. The simulator does this and returns the original response for a known message ID (`eudamed-gateway/app/simulator/msh.py:87-96`).

**Retries.** The AS4 client retries on timeouts, connection errors, HTTP 429 and HTTP 5xx, with exponential backoff of `0.5 s × 2^(n-1)` (`eudamed-gateway/app/as4/client.py:1-7`, `:24`, `:61-95`). ebMS errors and other HTTP 4xx responses are not retried, because the same message would fail again. Defaults (configured, `eudamed-gateway/app/config.py:69-71`): timeout 10 s, 3 retries, backoff 0.5 s. When the retries are spent, the record becomes `FAILED` with `AS4_TRANSPORT_ERROR` (`eudamed-gateway/app/service.py:230-234`).

**Duplicate Acknowledge.** A second Acknowledge with the same message ID is answered with a Receipt and not processed again (`eudamed-gateway/app/service.py:290-291`). An Acknowledge for an unknown `refToMessageID` is answered with ebMS error `EBMS:4`.

**Callback retries.** The callback is tried up to 3 times, with a linear wait of 0.5 s × n (`eudamed-gateway/app/callback.py:47-70`; configured). The result of the last attempt is stored on the record (`callback`). If the backend was unreachable, it can still poll the record; nothing is lost.

## 6. Error handling

| Where | Code | HTTP | Resendable | Remedy |
|---|---|---|---|---|
| Request | `INVALID_REPORT_TYPE`, `INVALID_CHANNEL` | 422 | – | Fix the request |
| Mapping | `MAPPING_ERROR` (with `field`) | 422 | – | Complete the canonical payload |
| Schema | `SCHEMA_VALIDATION_FAILED` (with XSD messages) | 422 | – | Fix the payload; check the schema version |
| Pre-check | `PRECHECK_FAILED` (with per-check result) | 422 | – | Register the actor or device, or renew or link the certificate (see [registration](eudamed-registration.md)) |
| Transport | `AS4_TRANSPORT_ERROR` | – (status `FAILED`) | yes | Check the access point; resend |
| ebMS | `EBMS:000x` from the MSH | – (status `FAILED`) | yes | Check envelope, party IDs and PMode |
| Business | for example `SERVICE_ACCESS_TOKEN_EXPIRED`, `DEVICE_NOT_REGISTERED`, `CERTIFICATE_NOT_VALID`, `SCHEMA_VALIDATION` in the processing report | – (`ackCode ERROR`) | no | Correct, then submit again (new attempt) or as a new version |
| Resend | `NOT_RESENDABLE` | 409 | – | Only transport failures can be resent |
| Resend | `SUPERSEDED` | 409 | – | A newer attempt exists; follow that one |
| Evidence | SHA-256 mismatch on download | 500 | – | Treat as an integrity incident |

The business codes above are the simulator's (`eudamed-gateway/app/simulator/msh.py:130-138`, `:146-213`; observed). The codes of the real EUDAMED processing report are defined in the M2M documentation and the EUDAMED XSDs. The pilot does not map them (*PENDING*, see [section 12](#12-deviations-from-real-eudamed)).

## 7. Evidence and audit

Every message the gateway produces or receives is stored write-once, and its SHA-256 is recorded on the submission (`eudamed-gateway/app/service.py:60-67`; observed). Evidence names are sequence-numbered per submission.

| Evidence type | File | When |
|---|---|---|
| `REPORT_XML` | `report.xml` | After mapping and XSD validation |
| `PREVIOUS_ATTEMPT` | `previous-attempt.json` | New attempt after a failed one: link to the previous attempt |
| `AS4_PUSH` | `as4-push.xml` | Before the first send |
| `AS4_RECEIPT` / `AS4_ERROR` | `as4-receipt.xml` / `as4-error.xml` | Synchronous answer of the MSH |
| `AS4_ACKNOWLEDGE` | `as4-acknowledge.xml` | Asynchronous Acknowledge |
| `HPRA_EMAIL_PACKAGE` | `hpra-package.eml` | Interim channel IE |
| `MHRA_MORE_SUBMISSION` | `mhra-more-submission.json` | Interim channel GB, NI |
| `INTERIM_ACKNOWLEDGEMENT` | `interim-acknowledgement.xml` | Simulated national receipt |

Storage (`eudamed-gateway/app/evidence.py`; observed):

- **Azure.** Blob container `evidence` with an immutability (WORM) policy, blob name `eudamed-gateway/YYYY/MM/<submissionId>/<name>`. Uploads use `overwrite=False` and store the hash as blob metadata (`:39-41`, `:86-96`). Authentication uses the managed identity (`:76-83`).
- **Local.** A folder under the data directory. An existing file is never overwritten, and path traversal is blocked (`:55-69`).
- If the Blob store cannot be created at start-up, the gateway logs an error and falls back to the local folder (`:106-115`). `GET /health` reports which store is active (`evidenceStore`, `eudamed-gateway/app/main.py:50-55`). In Azure a local store is not WORM storage; treat it as an incident.

`GET /gateway/submissions/{id}/evidence/{name}` reads the evidence, recomputes the hash and refuses with 500 on a mismatch. The hash is returned in `X-Evidence-SHA256` (`eudamed-gateway/app/api/gateway.py:114-127`). The callback carries all evidence hashes and the backend writes them into its SQL Ledger table. The ledger proves *which* bytes were sent and received; the WORM container keeps the bytes.

## 8. Telemetry

- **Traces and logs.** With `APPLICATIONINSIGHTS_CONNECTION_STRING` the gateway uses the Azure Monitor OpenTelemetry distro; otherwise it uses the plain OpenTelemetry SDK (`eudamed-gateway/app/telemetry.py:25-41`). FastAPI and httpx are instrumented, so the W3C trace context from the backend continues through the gateway into the AS4 call and the callback (`:43-59`). `/health` is excluded. Each submission stores its `traceId`.
- **Metric.** `gateway_ack_total{ack_code,channel}` counts every final outcome: `SUCCESS`, `WARNING`, `ERROR`, and `TRANSPORT_ERROR` for transport failures (`eudamed-gateway/app/telemetry.py:64-69`, `eudamed-gateway/app/service.py:193`). A rising share of `ERROR` or `TRANSPORT_ERROR` is the first operational signal to alert on.
- **Health.** `GET /health` returns status, mode, environment and evidence store (`eudamed-gateway/app/main.py:50-55`). The container image has a matching `HEALTHCHECK` (`eudamed-gateway/Dockerfile:26`).

## 9. Configuration and operating modes

All environment variables, their defaults and where Bicep sets them are listed in the [configuration reference, section "EUDAMED gateway and simulator"](installation/configuration-reference.md#eudamed-gateway-and-simulator). This page does not repeat them. Only `SIMULATOR` is tested in this artifact.

`EUDAMED_MODE` selects one of three modes (`eudamed-gateway/app/config.py:15`, `:88-103`; configured):

| Aspect | `SIMULATOR` (default) | `PLAYGROUND` | `PRODUCTION` |
|---|---|---|---|
| AS4 target | In-process simulator MSH | `EUDAMED_AS4_ENDPOINT` (own access point, connected to the EUDAMED Playground) | `EUDAMED_AS4_ENDPOINT` (own access point, connected to EUDAMED Production) |
| Sender SRN (`nodeCode`) | Fictional seed SRN `IE-MF-000012345` | `EUDAMED_SRN`; if unset, placeholder `XX-MF-000000000` and a warning | as Playground |
| Party ID (`nodeID`) | `PMS-PILOT-AP` | `EUDAMED_PARTY_ID` of the access point | as Playground |
| Module keys | `sim-token-<module>` | `EUDAMED_TOKEN_<MODULE>` or Key Vault secret `eudamed-token-<module>` | as Playground |
| Master data | Simulator seed | Playground data ("valid but fake") | Real EUDAMED data |
| `/sim/*` routes | mounted (admin only if `SIM_ADMIN_ENABLED=true`) | mounted (admin only if `SIM_ADMIN_ENABLED=true`) | not mounted |
| Legal effect | none | none | real regulatory submissions |
| Status in this artifact | tested (measured) | not tested (*PENDING*) | not tested (*PENDING*) |

In the code, `PLAYGROUND` and `PRODUCTION` differ only in the `/sim` routes (`eudamed-gateway/app/main.py:62-64`). The real difference lies outside the gateway: which EUDAMED environment the access point is onboarded to, and which keys were generated there. Module keys are read from Key Vault only outside `SIMULATOR`, and environment variables take precedence (`eudamed-gateway/app/config.py:153-173`). There is one key per module: `ACTOR`, `DEVICE`, `CERTIFICATE`, `VIGILANCE`, `PSUR` (`eudamed-gateway/app/config.py:17`).

## 10. Security

> **Status:** the measures below are implemented in the artifact and tested (`eudamed-gateway/tests/test_auth.py`, `backend/tests/test_gateway_auth.py`, 24 Nov 2026). The deployed pilot does not have them yet.

**Callers to the gateway.** Every `/gateway` route, including `/gateway/as4/inbound`, and the simulator MSH `/sim/as4/msh` require the header `X-API-Key` with the value of `GATEWAY_API_KEY`, compared in constant time (`eudamed-gateway/app/security.py:3-6`, `:33-38`).

- Without a configured key the routes answer `503` (fail closed).
- A wrong or missing key gives `401` with `WWW-Authenticate: ApiKey`.
- In `SIMULATOR` the AS4 client also sends the key to the simulator MSH. A real access point never receives it, but must send it on inbound calls to `/gateway/as4/inbound`.

**Gateway to backend.** Each callback carries `X-Gateway-Timestamp` (Unix seconds) and `X-Gateway-Signature: sha256=<hex>`. The signature is an HMAC-SHA256 with `GATEWAY_ACK_SECRET` over `<timestamp>.<raw body>` (`eudamed-gateway/app/security.py:7-9`, `:46-52`). The backend rejects signatures outside a ±300 s window. The backend checks it on `POST /api/integration/eudamed/ack` in both authentication modes ([`gateway_auth.py`](../../backend/app/gateway_auth.py)); without a secret it answers 503, with a missing, wrong or stale signature 401. Without a secret the gateway sends no callback and logs an error (`eudamed-gateway/app/callback.py:53-55`). The backend can still poll.

Test vector for implementers (from the gateway README):

- secret `test-ack-secret`
- timestamp `1764000000`
- body `{"submissionId":"s1","status":"ACKNOWLEDGED"}`
- result `sha256=682d66d1f9650f10076c37a048388b1d0b584b8c1dd957cbd1cd95be71e53155`

**Secrets.** `GATEWAY_API_KEY` and `GATEWAY_ACK_SECRET` are generated by the preprovision hook into the azd environment and passed as Container Apps secrets to the backend and the gateway only (`infra/main.bicep`, parameters `gatewayApiKey` and `gatewayAckSecret`, Container Apps secrets `gateway-api-key` and `gateway-ack-secret`); anyone allowed to list the apps' secrets, for example a Contributor, can read them, and rotation is manual. The per-module tokens are Key Vault secrets, read with the managed identity. The module keys come from EUDAMED, which shows each key only once ([registration, section 5.4](eudamed-registration.md#54-generate-the-security-keys)).

**Simulator admin.** `/sim/admin` has no key, because the web app's EUDAMED mailbox page calls it from the browser. It is therefore off by default: the routes answer 404 and the mailbox page shows a notice (`eudamed-gateway/app/config.py:74`, `eudamed-gateway/app/simulator/admin.py:19-22`; configured). For a demo it is switched on deliberately with `SIM_ADMIN_ENABLED=true`: locally in `.env`; in Azure first set `simAdminAllowedIpRanges` (empty means open to everyone), then `azd env set SIM_ADMIN_ENABLED true` before `azd provision`. After the demo it is switched off again. With `EUDAMED_MODE=PRODUCTION` it is never active, because the simulator is not mounted (`eudamed-gateway/app/main.py:62-64`). The WAF rule `RestrictSimulatorAdmin` (priority 10) on the Application Gateway limits the source IPs, but applies only when `simAdminAllowedIpRanges` is set (`infra/main.bicep`, parameter `simAdminAllowedIpRanges`; `infra/modules/appgw.bicep`, rule `RestrictSimulatorAdmin`). See [EUDAMED mailbox page for demos](installation/README.md#eudamed-mailbox-page-for-demos).

**Known limits.**

- The gateway does not sign or encrypt AS4 messages (WS-Security). In `PLAYGROUND` and `PRODUCTION` this is the job of the access point, which holds the AP certificate.
- At inbound, the gateway does not verify the AS4 message signature. It relies on the API key and on the access point having verified the signature.
- Network isolation of the platform, including the gateway, is still open; it was deferred for time reasons (*PENDING*). Until then the API key, the callback signature and the IP restriction on the Application Gateway are the protection; the IP restriction is optional and empty by default.
- The TLS certificate of the Application Gateway has nothing to do with EUDAMED ([deployment guide, "Replace the pilot certificate"](installation/README.md#replace-the-pilot-certificate)).

## 11. Simulator and fault injection

The simulator is a mock EUDAMED access point inside the gateway process (`eudamed-gateway/app/simulator/`). It is the only way to exercise the full flow without EUDAMED access.

**What it does** (`eudamed-gateway/app/simulator/msh.py`; observed):

- Validates:
  - the AS4 envelope;
  - the M2M message against `pms-pilot-v0-m2m-message.xsd`;
  - the module key (`:130-138`);
  - the mandatory fields of each entity (`:146-207`).
- Answers a Push synchronously with an AS4 Receipt. After a delay (2 s by default; configured, `eudamed-gateway/app/config.py:75`) it sends an `Acknowledge` to the gateway's inbound route (`msh.py:120`, `:273`).
- Assigns references in the form `{prefix}-{scope}-{year}-{NNNNNN}`, for example `MIR-IE-2026-000123` (`msh.py:47`, `:217-232`; `eudamed-gateway/app/simulator/state.py:110-114`). Prefixes: `MIR`, `FSCA`, `MTR` (trend), `PSR`, `PSUR`.
- Returns `WARNING` for certificates close to expiry (`CERTIFICATE_EXPIRING`, `msh.py:207`).
- Returns `WARNING` instead of `ERROR` for an initial or follow-up MIR marked `incompleteReport` that does not identify the device yet (`DEVICE_NOT_IDENTIFIED`, `msh.py:174-186`).
- Answers PullRequests from seed master data with paging (`pageNumber`, `pageSize`, `totalElements`, `totalPages`; `msh.py:339-348`).
- Returns the original response for a repeated message ID (`msh.py:87-96`).

**Seed master data** (`eudamed-gateway/app/simulator/seed.py`; all fictional):

- Manufacturer Example Cardio-Ortho Ltd, SRN `IE-MF-000012345`.
- A second manufacturer `GB-MF-000034567`, an authorised representative `DE-AR-000098765`, an importer `DE-IM-000055501` and a suspended manufacturer `IE-MF-000099999`.
- Notified body `9901`.
- Class III implantable devices, among them AortaValve TX (heart valve) and SpinaDisc C (cervical disc).
- Certificates:
  - a QMS certificate and two technical-documentation certificates, all valid;
  - one certificate that expires soon;
  - one expired legacy MDD certificate without extension.

**Admin API** (`/sim/admin`, `eudamed-gateway/app/simulator/admin.py`):

| Method and path | Purpose |
|---|---|
| `GET /sim/admin/status` | Mode, message counts, pending Acknowledges, active faults, ACK delay (`:113`) |
| `GET`, `PUT`, `DELETE /sim/admin/faults` | Read, set or clear faults (`:58-80`) |
| `POST /sim/admin/faults/scenario` | Apply a named scenario (`:69`) |
| `GET /sim/admin/inbox`, `GET /sim/admin/inbox/{id}` | Messages received by the simulator (`:87`, `:93`) |
| `GET /sim/admin/messages` | Full message history, both directions (`:101`) |
| `GET /sim/admin/masterdata/{entity}` | Seed actors, devices and certificates (`:107`) |
| `POST /sim/admin/reset?includeGateway=` | Reset the simulator state, optionally the gateway store as well (`:124-130`) |

**Faults** (`PUT /sim/admin/faults`, `eudamed-gateway/app/simulator/admin.py:25-39`):

- `ackDelaySeconds`, `latencyMs`
- `reject` (alias `rejectAll`) with `rejectReason`
- `timeout`, `unavailable` (HTTP 503)
- `expiredToken` (alias `tokenExpired`)
- `deviceNotRegistered`, `forceWarning`, `schemaError`
- `remaining`: number of affected requests; `null` means until cleared
- `includePull`: also affect PullRequests (default: Push only)

Faults are consumed per request (`eudamed-gateway/app/simulator/state.py:89-107`). Named scenarios (`admin.py:46-55`): `reject`, `timeout_once`, `timeout`, `expired_token`, `device_not_registered`, `latency`, `warning`, `unavailable_once`.

Which fault drives which test case is described in the [test cases, gateway section](test-cases.md#gateway-cases).

## 12. Deviations from real EUDAMED

| Area | Pilot | Real EUDAMED | Consequence |
|---|---|---|---|
| XML schemas | Own pilot schemas `pms-pilot-v0`, aligned to the sections of MIR form 7.3.1, FSCA/FSN, trend report, PSR and PSUR (`eudamed-gateway/app/config.py:14`) | Official EUDAMED XSDs per module and version. A message with an outdated XSD version is rejected. | Mappers and schemas must be replaced by the official XSDs. Effort: 15–25 person-days (estimated). |
| Payload packaging | M2M XML base64-encoded in the SOAP body; no MIME packaging, no compression | The M2M XML is also base64-encoded in the payload element, but it travels in a standard AS4 message that the access point builds (normally as a MIME attachment) | The gateway must hand the M2M XML to the access point through the access point's backend interface instead of posting a self-built envelope (*PENDING*: interface of the chosen access point) |
| Message security | No WS-Security signing or encryption; API key | The access point signs and encrypts with the AP certificate, per PMode | Covered by the access point; nothing to sign in the gateway |
| Master-data pull | Synchronous: PullRequest and PullResponse in one HTTP exchange (`eudamed-gateway/app/masterdata_service.py:32-54`) | Asynchronous: the PullResponse arrives as a separate inbound message | The inbound route must correlate PullResponses by `correlationID` |
| Processing-report codes | Simulator codes (section 6) | Codes defined by the EUDAMED documentation | A mapping table is needed (*PENDING*) |
| Service names | `VIGILANCE`, `PSUR`, `ACTOR`, `DEVICE`, `CERTIFICATE` | Service IDs as listed in the EUDAMED M2M documentation for each module | Align at onboarding (*PENDING*) |
| References | `MIR-IE-2026-000123` etc. | Formats assigned by EUDAMED | The backend must treat the reference as an opaque string |
| Interim channels | HPRA and MHRA sends are simulated | Real e-mail to HPRA, real MORE portal (no M2M interface assumed) | Manual or separate integration (*PENDING*) |

## 13. Migration checklist: Simulator → Playground → Production

The registrations named here are explained in [EUDAMED registration and certificates](eudamed-registration.md).

**A. Before Playground**

1. ☐ Actor registered and SRN issued; LAA active ([registration, section 2](eudamed-registration.md#2-registration-of-the-organisation)).
2. ☐ Decision taken: own access point (for example Domibus) or a service provider. A service provider needs a third-party agreement for each environment.
3. ☐ Access point installed and reachable; AP certificate issued.
4. ☐ Official EUDAMED XSDs of the current version obtained; mappers and schemas replaced; mapper tests green against official samples.
5. ☐ Gateway adapted to the access point's backend interface (section 12).

**B. Playground**

6. ☐ New M2M access requested for Playground with a business justification; technical onboarding completed; AP status *Active*.
7. ☐ Security keys generated per module and stored as Key Vault secrets `eudamed-token-<module>`.
8. ☐ `EUDAMED_MODE=PLAYGROUND`, `EUDAMED_SRN`, `EUDAMED_PARTY_ID`, `EUDAMED_RECIPIENT_PARTY_ID` and `EUDAMED_AS4_ENDPOINT` set ([configuration reference](installation/configuration-reference.md#eudamed-gateway-and-simulator)).
9. ☐ Pull of actor, device and certificate data works; pre-check green for the test devices.
10. ☐ One report of every type sent and its Acknowledge received; evidence and ledger entries checked; XML request and response kept as proof of testing.

**C. Production**

11. ☐ M2M access requested for Production with proof of testing; AP status *Active*; production keys generated and stored.
12. ☐ `EUDAMED_MODE=PRODUCTION`; `/sim` routes gone; `SIM_ADMIN_ENABLED` back to `false` (default).
13. ☐ Security measures of section 10 merged and active; secrets rotated from their pilot values; open network isolation of the gateway decided (section 10, "Known limits").
14. ☐ Regulatory release by QA and PRRC: the platform is validated for its intended use, and the release item "EUDAMED connection" of the [deployment guide](installation/README.md#10-release-for-pms-use) is closed.
15. ☐ National interim channels decided for each jurisdiction while the vigilance module is not mandatory.

## Sources

- European Commission, *EUDAMED – overview*, https://health.ec.europa.eu/medical-devices-eudamed/overview_en, retrieved 2026-11-24.
- European Commission, *EUDAMED help – Machine to machine*, https://webgate.ec.europa.eu/eudamed-help/en/data-exchange/machine-to-machine.html, with the pages "Prerequisites", "M2M data exchange architecture", "Message exchange" and "General concepts and terminology", retrieved 2026-11-24.
- European Commission, *EUDAMED help – EUDAMED environments*, https://webgate.ec.europa.eu/eudamed-help/en/getting-started/eudamed-environments.html, retrieved 2026-11-24.
- European Commission, *PMSV reporting forms* (MIR form, XSD/XSL), https://health.ec.europa.eu/medical-devices-sector/new-regulations/guidance-mdcg-endorsed-documents-and-other-guidance/pmsv-reporting-forms_en, retrieved 2026-11-24.
- Regulation (EU) 2017/745 (MDR), consolidated, https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110, retrieved 2026-11-24.
- Regulation (EU) 2024/1860, https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32024R1860, retrieved 2026-11-24.

## Related

- [EUDAMED registration and certificates](eudamed-registration.md)
- [ADR-006: EUDAMED integration](../decisions/ADR-006-eudamed-integration.md)
- [ADR-007: deadline clock](../decisions/ADR-007-deadline-clock.md)
- [Configuration reference](installation/configuration-reference.md#eudamed-gateway-and-simulator)
- [Deployment guide](installation/README.md)
- [Test cases: gateway](test-cases.md#gateway-cases)
- [Connectors: FSN, EUDAMED, literature](connectors.md)
- [Gateway README](../../eudamed-gateway/README.md)
