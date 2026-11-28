# ADR-006: EUDAMED integration through a separate gateway, simulator first

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

## What this page answers

- How does Cohors deliver an approved vigilance or post-market surveillance (PMS) report to EUDAMED or to a national
  interim channel, and how does the acknowledgement get back into the case?
- Why a separate gateway with an access-point simulator, instead of a client inside the backend, manual entry in the
  EUDAMED user interface, an XML upload or a connector service?
- What is the status of the EUDAMED vigilance module, and what is missing before a real submission?

**PMS link.** Process step: submission of approved reports and receipt of the acknowledgement, the last step of the
vigilance path, together with the registration pre-check before it. Manufacturers report serious incidents and field
safety corrective actions (FSCA) to the competent authorities (MDR Art. 87(1)). The electronic system on vigilance and
PMS (Art. 92(1)) collects these reports, trend reports (Art. 88) and periodic safety update reports (PSUR, Art. 86).
Before a manufacturer submits such a report through that system, the device must be registered in the device
registration modules (Art. 123(3)(ec)). Until the obligations for an electronic system apply, the corresponding rules
of the former directives continue to apply to vigilance reporting (Art. 123(3)(d), last subparagraph). The record of
what was sent and acknowledged stays controlled and retrievable (ISO 13485 §4.2.5, paraphrased). Accountable roles:
regulatory affairs (RA) prepares and decides reportability, the person responsible for regulatory compliance (PRRC)
approves; only a person with one of these roles triggers a submission. Agents prepare content and never submit.
See [Post-market surveillance](../case-study/README.md).

| Field | Value |
|---|---|
| Status | Accepted |
| Phase | Pilot (as built); status in the pilot target and production: [phase register](phase-register.md) |
| Decided | not recorded |
| Implemented | 2026-11-19 (separate gateway with pilot schemas, AS4 client and access-point simulator) |
| Last amended | 2026-11-24 (machine-to-machine authentication: shared key on the gateway interface, signed acknowledgement callback; follow-up decided: replay protection and a plausibility check of the acknowledgement time, open). Earlier amendment: 2026-11-20 (legacy certificate rule aligned with the backend pre-check; read-only master-data connector to the public EUDAMED data API) |
| Priority | Must |
| Decision owner | Project owner |

## Context

**EUDAMED status, with sources.** With Decision (EU) 2025/2371 of 26 November 2025, published on 27 November 2025, the
Commission gave notice that certain EUDAMED electronic systems are functional. According to the Commission's EUDAMED
overview (retrieved 2026-11-24), the modules for actor registration, UDI and device registration, notified bodies and
certificates, and market surveillance have been mandatory since 28 May 2026. The vigilance and post-market
surveillance module is listed as "in development", without a date. The Commission states that the remaining modules
will be released when their use becomes mandatory, without a period of voluntary use before. The six-month transition
after the notice follows from Art. 123(3)(d) as amended by Regulation (EU) 2024/1860. Until then, national
interim routes apply; MDCG 2021-1 rev.1 describes the harmonised practices.

**Three ways into EUDAMED.** The Commission's data-exchange guideline (retrieved 2026-11-23) offers the user interface,
an XML bulk upload through the user interface, and machine-to-machine data exchange (M2M) through an own eDelivery
access point. It calls M2M the most complex and costly mode and recommends it when the actor keeps the data in its own
system, exchanges them often and in volumes too large for manual entry, and has the resources to run it. Schema
changes come with notice: usually six months once EUDAMED is fully functional, four to six weeks during development.

**What Cohors produces.** The case pipeline drafts structured reports from the case: manufacturer incident report (MIR)
initial, follow-up and final, FSCA, trend report, periodic summary report (PSR) and PSUR. RA and the PRRC review and
approve them ([ADR-003](ADR-003-human-in-the-loop.md)). The fictional manufacturer reports in the EU, Ireland, Great
Britain and Northern Ireland. In Ireland, the Health Products Regulatory Authority (HPRA) is the interim route; in
Great Britain and Northern Ireland, reports go to the Manufacturer's On-line Reporting Environment (MORE) of the
Medicines and Healthcare products Regulatory Agency (MHRA).

The decision took shape in three steps:

1. **2026-11-19.** Pilot XML schemas and mappers, AS4 envelopes and a client with retries, the
   access-point simulator, the gateway interface with pre-check, channel routing, evidence and callback, a test suite,
   and a README with modes, prerequisites and deviations.
2. **2026-11-20.** The legacy-certificate rule of MDR Art. 120 becomes identical in the gateway pre-check and
   the backend pre-check.
3. **2026-11-20.** A read-only connector syncs actor and device master data from the public EUDAMED data
   interface. It strips personal data and turns every difference into a review item instead of overwriting local data.

## Decision drivers

| ID | Driver | Origin |
|---|---|---|
| D1 | A lawful channel now and after the vigilance module goes live: national interim routes today, EUDAMED later, PSUR to the notified body | MDR Art. 86(2), 87(1), 92(1), 123(3)(d); MDCG 2021-1 rev.1 |
| D2 | The registration pre-condition is checked before sending: manufacturer active, device registered, certificate valid | MDR Art. 123(3)(ec); Art. 120 for legacy devices |
| D3 | No report is lost or sent twice under deadline pressure; the status is always visible | MDR Art. 87(3) to (5); [ADR-007](ADR-007-deadline-clock.md) |
| D4 | Proof of what was sent and what came back, linked to the case | ISO 13485 §4.2.5; [ADR-004](ADR-004-ledger-architecture.md) |
| D5 | The path can be tested end to end before EUDAMED access exists, including rejection, timeout, expired token and unregistered device | Vigilance module not live, no voluntary phase (Commission overview, retrieved 2026-11-24) |
| D6 | Protocol and schema changes stay out of the case core and the agents | Data-exchange guideline; [ADR-002](ADR-002-orchestration.md) |
| D7 | Build and operating effort proportionate to the report volume | Data-exchange guideline; [Cost model](../pilot/installation/cost-model.md) |

## Considered options

1. **Separate submission gateway with an access-point simulator** and a mode switch from simulator to Playground to
   production (chosen)
2. **M2M client inside the backend**: the case service builds the XML and speaks AS4 itself
3. **Manual entry**: Cohors prepares the approved content; a person types it into the EUDAMED user interface or the
   national forms
4. **XML bulk upload**: Cohors produces validated XML; a person uploads it through the EUDAMED user interface
5. **Connector service from a third party**: an integration platform or service provider builds and runs the M2M
   connection and the access point

| Driver | 1 Gateway with simulator | 2 Client in the backend | 3 Manual entry | 4 XML upload | 5 Connector service |
|---|---|---|---|---|---|
| D1 Lawful channel now and later | Partial | Partial | Strong | Partial | Partial |
| D2 Registration pre-check before sending | Strong | Strong | Partial | Partial | Partial |
| D3 No lost or duplicated report | Strong | Partial | Weak | Partial | Partial |
| D4 Proof of what was sent and acknowledged | Strong | Strong | Weak | Partial | Partial |
| D5 Testable before EUDAMED access | Strong | Weak | Weak | Weak | Partial |
| D6 Protocol and schema changes outside the core | Strong | Weak | Strong | Partial | Strong |
| D7 Effort proportionate to volume | Weak | Weak | Strong | Partial | Partial |

Rating scale: **Strong** meets the driver as built. **Partial** meets it only with extra effort or workarounds.
**Weak** does not meet it. **Not permissible** conflicts with a legal obligation and excludes the option.

Notes on the ratings:

- **Option 1, D1 Partial:** national interim routes exist only for Ireland and the United Kingdom, and both are
  simulated: the package is produced and the dispatch logged. For an incident in another member state, the EU rule pack
  points to EUDAMED and notes that the national competent authority is the interim route; no channel for that exists.
- **Option 1, D7 Weak:** one more service to build, run and secure now, and for production an own eDelivery access
  point with onboarding.
  The repository records no estimate of reports per year, so whether machine-to-machine exchange pays off against
  manual entry or XML upload is not assessed. The decision owner accepts the effort because the Commission releases
  the EUDAMED modules one by one and four are already mandatory: the machine-to-machine connection keeps Cohors
  compatible and prepares it for the obligations still to come (decision owner's rationale, given on 2026-11-24). The
  roll-out follows Regulation (EU) 2024/1860; the status is in the context above and in
  [EUDAMED registration and certificates, section 6.2](../pilot/eudamed-registration.md#62-gradual-roll-out).
- **Option 2** can do the same mapping, pre-check and evidence (D2, D4 Strong). But the asynchronous acknowledgement,
  the retries and the resend logic would share the case service's process and release cycle (D3 Partial), and every
  schema change would touch the case core (D6 Weak). Without a separate simulator, an end-to-end test needs the
  Playground and therefore an access point (D5 Weak).
- **Option 3** needs no build (D7 Strong) and works for every national form (D1 Strong). Re-typing approved content
  under deadline pressure risks transcription errors, there is no machine check against double entry, and the proof of
  what was entered is a screenshot or a copy (D3, D4 Weak). It cannot be rehearsed before the vigilance module exists
  (D5 Weak).
- **Option 4** removes re-typing, but the XML must validate against the official schemas, which are not available
  for the vigilance module, and the upload and the receipt stay manual (D3, D4 Partial). XML upload does not serve
  national interim routes (D1 Partial).
- **Option 5** moves the access point and the protocol to a provider (D6 Strong), but the registration check,
  the evidence and the link to the case depend on what the provider exposes.
  No connector service was evaluated, so these ratings are expectations, not test results.

## Decision

Cohors submits through a separate service, the EUDAMED gateway, and builds it against a protocol-faithful simulator
first.

1. **One door out.** Only the gateway sends to EUDAMED or to a national channel. The backend calls it from the
   submission step alone, which requires the RA or PRRC role, a report approved under the four-eyes rule and a case in
   the state "submission approved" ([ADR-003](ADR-003-human-in-the-loop.md)). Agents have no submission tool.
2. **Mode switch.** `EUDAMED_MODE` is `SIMULATOR` by default. `PLAYGROUND` sends through an own access point to the
   EUDAMED test environment; `PRODUCTION` sends to production and does not register the simulator routes. Only the
   simulator mode is built and tested.
3. **Mapping and schema check.** The gateway maps the case report to XML and validates it against pilot schemas
   modelled on the MIR form 7.3.1 and the M2M guide. They are not the official EUDAMED data-exchange schemas.
4. **Pre-check before sending (Art. 123(3)(ec)).** Manufacturer active, device registered, certificate valid. A legacy
   device with an expired certificate passes only under a running transition extension (Art. 120). The backend runs
   the same rule before it calls the gateway, and records the result in the audit chain.
5. **Reliable sending.** An idempotency key and a message ID per submission; retries with exponential backoff on
   transport errors, timeouts and server errors (configured: three retries); a resend only for a failure without an
   acknowledgement code, with the same message ID and identical bytes. The status runs from queued to sent to
   acknowledged or failed; an acknowledgement code "ERROR" is a rejection.
6. **Routing by jurisdiction.** EU to EUDAMED, Ireland to an HPRA package, Great Britain to MORE with the GB form,
   Northern Ireland to MORE with the EU form. A PSUR always goes to the notified body through EUDAMED (Art. 86(2)).
7. **Evidence.** Every sent and received message is stored with its SHA-256 hash, in a local folder or in a write-once
   blob container. The backend records the submission with the hash of its payload, the acknowledgement with the
   evidence hashes, and a failed attempt as its own event ([ADR-004](ADR-004-ledger-architecture.md)).
8. **Simulator.** It validates schema, mandatory fields and token, answers asynchronously with acknowledgement code,
   processing report and reference, serves master data, and injects faults on request: rejection, timeout, expired
   token, unregistered device, latency.
9. **Machine-to-machine authentication.** Every route under `/gateway`, including the inbound endpoint for
   acknowledgements from the access point, and the AS4 endpoint of the simulator require a shared key in the header
   `X-API-Key`; the backend sends it with every call. The gateway signs every acknowledgement callback with
   HMAC-SHA256 over a timestamp and the message body. The backend accepts a callback only with a valid signature and a
   timestamp within 300 seconds (configured) of its own clock, also in the demo sign-in mode. Without a configured key
   or secret, both sides refuse (fail closed). `/health` and `/sim/admin` stay without a key; the web app's EUDAMED
   mailbox page calls the admin API from the browser. That admin API is therefore off by default and is switched on
   deliberately for demos; it is unavailable in production mode and can be limited to address ranges at the public
   entry point. Added on 2026-11-24 (admin API off by default since 2026-11-25) and tested in the repository.

Why: driver D5 decided it. The vigilance module is not live and will have no voluntary phase, so today the protocol
path can only be rehearsed against a simulator, later against the Playground. A separate service keeps AS4 details and
schema changes away from the case core and the agents (D6), and gives idempotency, retries and evidence one owner
(D3, D4). The price is D7: one more service now and an own access point later.

```mermaid
flowchart LR
  PRRC["Report approved<br/>RA and PRRC, four eyes"] --> SUB["Backend submission step<br/>role, status, pre-check"]
  SUB -- "HTTP, correlation ID<br/>shared key" --> API["EUDAMED gateway<br/>separate service"]
  API --> PRE["Pre-check Art. 123(3)(ec)<br/>actor, device, certificate"]
  API --> MAP["Mapping and XSD check<br/>pilot schemas, not official"]
  MAP --> ROUTE{"Channel by<br/>jurisdiction"}
  ROUTE -- "EU, PSUR" --> AS4["AS4 client<br/>idempotent, retries"]
  ROUTE -- "IE" --> HPRA["HPRA package<br/>simulated"]
  ROUTE -- "GB, NI" --> MORE["MHRA MORE form<br/>simulated"]
  AS4 -- "EUDAMED_MODE = SIMULATOR" --> SIM["Access point simulator<br/>fault injection"]
  AS4 -. "PLAYGROUND, PRODUCTION<br/>not built" .-> AP["Own eDelivery access point<br/>to EUDAMED"]
  SIM --> ACK["Acknowledgement<br/>ackCode, reference"]
  AP -.-> ACK
  ACK --> EV[("Evidence store<br/>SHA-256, WORM")]
  ACK -- "signed callback<br/>HMAC-SHA256" --> LED[("Audit chain in the backend<br/>ADR-004")]
```

*Source: [adr-eudamed-gateway.mmd](../diagrams/adr-eudamed-gateway.mmd).*

## Consequences

### Positive

- The whole submission path, failures included, can be demonstrated and tested without EUDAMED access.
- A schema or protocol change touches the gateway, not the case core or the agents.
- Every submission has hash-linked evidence, and its acknowledgement lands in the case audit trail.
- The registration rule is checked twice with the same logic, in the backend and in the gateway.

### Negative

- The pilot schemas are not the official data-exchange schemas. The mapping has to be redone once the official
  vigilance and PSUR schemas are available; that work is open.
- Production needs an own eDelivery access point, the onboarding by the manufacturer's local actor administrator with
  a security key per module, and a successful submission in the Playground before production use (architecture
  concept, requirement A4). None of this exists and no real submission has been made; all of it is open.
- The simulator simplifies: the payload travels Base64-encoded in the message body instead of as a compressed
  attachment, the master-data answer is synchronous, and signing and encryption are left to the access point. A
  green test against the simulator does not prove that EUDAMED accepts a message.
- National interim routes are simulated and exist only for Ireland and the United Kingdom.
- Backend and gateway authenticate each other with two shared secrets, a key for calls to the gateway and a signing
  secret for its callbacks, not with Entra ID tokens or mutual TLS; an access point must also send the key when it
  delivers acknowledgements to the gateway. The pre-provision hook generates both once. In Azure they are Container
  Apps secrets, not Key Vault secrets, so whoever may list the apps' secrets, a Contributor for example, can read them.
  Rotating them is a manual step (new value, provisioning, restart of the backend and gateway revisions) that has not
  yet been run in Azure. Whoever holds the signing secret can post an acknowledgement. A captured callback passes the
  check again within the 300-second tolerance, as there is no replay cache; the backend ignores a repeat only if the
  submission already has a final status with the same acknowledgement code. The backend does not compare the time an
  acknowledgement carries with its own record of the submission, and that time closes the open reporting deadline
  ([ADR-007](ADR-007-deadline-clock.md)). **Follow-up decided on 2026-11-24:** replay protection and
  a plausibility check of the acknowledgement time, implemented after 2026-11-25, open; until then both remain known
  limits.
- The public entry point also routes the gateway's paths and the backend's endpoint for acknowledgement callbacks
  (`infra/modules/appgw.bicep`). Apart from the exceptions in decision 9, they are protected by the key or the
  signature and by the web application firewall at the entry point; network isolation of the platform was deferred
  for lack of time (decision owner's rationale, given on 2026-11-24). An optional firewall rule, off by default
  (`BLOCK_PUBLIC_INTEGRATION_PATHS`), closes these paths to callers outside the Container Apps environment.
  Backend and gateway still reach each other inside it, but the web app's EUDAMED mailbox page then no longer works
  in Azure, and an access point outside the environment needs its own route to the gateway. A unit test checks the
  rule's pattern.
- One error message of the simulator cites Art. 123(3)(e) where point (ec) is meant.
- When the connector was added (2026-11-20), the public data interface answered device queries in production
  with "not found"; the connector then falls back to the acceptance environment and reports this in the run. Data from
  the acceptance environment are not authoritative.
- One more service to deploy, monitor and keep current.

## Evidence

| What it shows | Kind | Where | Date |
|---|---|---|---|
| Pilot schemas and mappers; AS4 envelopes, client with retries and simulator; gateway interface with pre-check, routing, evidence and callback | Code | `eudamed-gateway/schemas/`, `eudamed-gateway/app/mapping/`, `eudamed-gateway/app/as4/`, `eudamed-gateway/app/simulator/` | 2026-11-19 |
| Tests for mapping and schema, envelope, simulator acknowledgement flow, faults, pre-check and paging | Test | `eudamed-gateway/tests` | 2026-11-19 |
| Modes, prerequisites for Playground and production, deviations from the real protocol | Document | [Gateway README](../../eudamed-gateway/README.md) | 2026-11-19 |
| Legacy-certificate rule identical in gateway and backend | Code | `eudamed-gateway/app/certificates.py`, `backend/app/services/submissions.py` | 2026-11-20 |
| Read-only master-data sync from the public data interface; personal data removed; differences become review items | Code | `backend/app/connectors/eudamed.py` | 2026-11-20 |
| Submission only by RA or PRRC, only for approved reports, with pre-check and audit events for submission, failure and acknowledgement | Code | `backend/app/services/submissions.py` (`submit_report`, `handle_ack`) | 2026-11-23 (last change) |
| A report goes to the gateway only after the PRRC release; in the pilot the submission is simulated, and master data are read from the public EUDAMED interface | Design document | [Agent overview](../pilot/agents.md), sections 1.1 and 4 | 2026-11-23 |
| Gateway tests before the authentication change of 2026-11-24: 73 of 73 passed in a local run (measured) | Test run | `eudamed-gateway/tests` | 2026-11-23 |
| Shared key on every route under `/gateway` and on the AS4 endpoint of the simulator, `/health` and `/sim/admin` without a key; acknowledgement callback signed with HMAC-SHA256 and checked within 300 seconds (configured), also in the demo sign-in mode; both sides fail closed without a configured secret; both secrets passed to backend and gateway as Container Apps secrets; rotation documented as a manual step | Code, test | `eudamed-gateway/app/security.py`, `eudamed-gateway/app/main.py`, `backend/app/gateway_auth.py`, `backend/app/config.py`, `infra/main.bicep`, `infra/scripts/gateway-secrets.ps1`, `eudamed-gateway/tests/test_auth.py`, `backend/tests/test_gateway_auth.py` | 2026-11-24 |
| Simulator admin API: off by default (404), switched on deliberately for demos with `SIM_ADMIN_ENABLED=true`, locally and in the infrastructure parameters; unavailable in production mode; optional rule for source address ranges at the public entry point, empty by default (configured) | Code, configuration, test | `eudamed-gateway/app/config.py`, `eudamed-gateway/app/simulator/admin.py`, `eudamed-gateway/app/main.py`, `docker-compose.yml`, `infra/main.bicep`, `infra/main.parameters.json`, `infra/modules/appgw.bicep`, `eudamed-gateway/tests/test_auth.py` | 2026-11-25 (last change) |
| Optional firewall rule at the public entry point, off by default: requests from outside under `/gateway`, `/sim` and `/api/integration` get 403, also in encoded spellings, while the web app's pages and `/api` stay reachable; checked by a unit test on the rule's pattern (configured) | Configuration, test | `infra/modules/appgw.bicep`, `infra/main.bicep`, `infra/main.parameters.json`, `backend/tests/test_appgw_waf_integration_paths.py` | 2026-11-24 |
| Gateway tests with the authentication change of 2026-11-24 and the admin API off by default (2026-11-25), in a trial merge with the other changes planned for this release: 100 of 100 passed in a local run (measured) | Test run | `eudamed-gateway/tests`, among them `eudamed-gateway/tests/test_auth.py` | 2026-11-25 |
| Backend tests with the authentication change of 2026-11-24, in a trial merge with the other changes of that day: 337 passed (measured) | Test run | [Test results](../evaluation/test-results.md#1-automated-tests-measured), source T2; `backend/tests`, among them `backend/tests/test_gateway_auth.py` | 2026-11-24 |
| Master-data connector tests: 3 of 3 passed in a local run (measured) | Test run | `backend/tests/test_connectors_eudamed.py` | 2026-11-23 |
| Simulator inbox: "Modus" (mode), "Fehlerinjektion" (fault injection), master-data pulls and one vigilance report acknowledged with "SUCCESS" | Screenshot | ["EUDAMED-Postfach (Simulator)"](../screenshots/11-eudamed-sim.png) (EUDAMED mailbox, simulator) | 2026-11-20 |

## Revisit when

- The Commission publishes the notice that the vigilance and post-market surveillance system is functional
  (Art. 34(3)). From then on, routing, schemas and onboarding have six months.
- The official data-exchange schemas for vigilance and PSUR are published or changed.
- A manufacturer moves from the pilot to the Playground: access point, onboarding, security keys.
- Volume figures show that manual entry or XML upload costs less than running M2M.
- A connector service is evaluated against drivers D2 to D4.
- Replay protection and the plausibility check of the acknowledgement time are implemented (follow-up decided on
  2026-11-24).
- A security review covers the calls between backend and gateway, including where the shared secrets are stored and
  how they are rotated.

## Sources

- Regulation (EU) 2017/745 on medical devices (MDR), consolidated version of 10 January 2025, Art. 34, 86(2), 87(1),
  92(1), 120 and 123(3)(d) and (ec).
  <https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110>. Retrieved 2026-11-23.
- Regulation (EU) 2024/1860 of 13 June 2024 amending Regulations (EU) 2017/745 and (EU) 2017/746 as regards a gradual
  roll-out of Eudamed. <https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32024R1860>. Retrieved 2026-11-23.
- Commission Decision (EU) 2025/2371 of 26 November 2025 on the notice regarding the functionality of certain
  electronic systems of EUDAMED, OJ L, 27.11.2025.
  <https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32025D2371>. Retrieved 2026-11-23.
- European Commission, EUDAMED overview. <https://health.ec.europa.eu/medical-devices-eudamed/overview_en>.
  Retrieved 2026-11-24.
- European Commission, EUDAMED guidelines on data exchange, "Requirements for the different modes of data input".
  <https://webgate.ec.europa.eu/eudamed-help/en/data-exchange/guidelines-on-data-exchange/requirements-for-the-different-modes-of-data-input.html>.
  Retrieved 2026-11-23.
- MDCG 2021-1 rev.1, Guidance on harmonised administrative practices and alternative technical solutions until
  EUDAMED is fully functional, May 2021.
  <https://health.ec.europa.eu/system/files/2021-05/2021-1_guidance-administrative-practices_en_0.pdf>.
  Retrieved 2026-11-23.
- ISO 13485:2016, clause 4.2.5, cited by number with own paraphrase.

## Related

- [ADR-003: Human in the loop](ADR-003-human-in-the-loop.md): who approves before anything is sent.
- [ADR-004: Ledger architecture](ADR-004-ledger-architecture.md): where submission and acknowledgement are recorded.
- [ADR-007: Deadline clock](ADR-007-deadline-clock.md): the deadlines a submission has to meet.
- [EUDAMED gateway](../pilot/eudamed-gateway.md): design, security, tests and the way to production of the
  gateway.
- [EUDAMED registration and certificates](../pilot/eudamed-registration.md): the registrations a submission
  needs and the gradual roll-out of EUDAMED.
- [Architecture concept](../history/architecture-concept-v0.9.md), §7 and requirements A3 and A4.
- [Connectors for field safety notices, EUDAMED and literature](../pilot/connectors.md).
- [System overview](../pilot/architecture/system-overview.md).
- [Decision index](README.md).
