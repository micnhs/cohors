# ADR-004: Tamper-evident ledger for PMS records

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

## What this page answers

- Which records of the post-market surveillance (PMS) process must stay unchanged and provable, and for how long?
- Why ledger tables in Azure SQL with an application hash chain, and not Azure Confidential Ledger, event sourcing,
  immutable blobs, telemetry or a blockchain?
- What went wrong under concurrency, how was it fixed, and what is still open before go-live?

**PMS link.** Every step of the PMS process leaves a record: the incoming signal, each AI assessment with agent,
model, prompt and rule-set versions, each human decision with its justification, each status change, the report, its
approval, the submission and the acknowledgement of the authority. These records are the evidence a notified body or
a competent authority inspects. Driving obligations: quality records must stay legible, identifiable and retrievable,
be protected against unauthorised change, keep every change identifiable and be retained at least for the lifetime of
the device (ISO 13485 §4.2.5, paraphrased); PMS documentation is part of the technical documentation (MDR Annex III),
which the manufacturer keeps for at least 10 years after the last device was placed on the market, and for at least
15 years for implantable devices (MDR Art. 10(8)). Accountable roles: quality assurance (QA) owns record control; the
system writes every record. See [Compliance traceability](../pilot/compliance-traceability.md).

| Field | Value |
|---|---|
| Status | Accepted |
| Phase | Pilot (as built); status in the pilot target and production: [phase register](phase-register.md) |
| Decided | not recorded |
| Implemented | 2026-11-19 (ledger tables, hash chain and verification; digest storage) |
| Last amended | 2026-11-27 (anchoring of the digests in Azure Confidential Ledger at go-live made conditional on the approval of its endpoint by the security organisation, [ADR-014](ADR-014-sql-ledger-for-tamper-evidence.md)). Earlier amendments: 2026-11-24 (integrity check fails closed; why the hash chain also runs on Azure SQL; working tables outside the ledger named as a gap); 2026-11-20 (concurrency fixes) |
| Priority | Must |
| Decision owner | Project owner |

## Context

Manufacturers usually demonstrate their quality management system with an ISO 13485 certificate, and the audit
checks how records are controlled. Neither ISO 13485 nor the MDR prescribes a ledger. They require that records are
protected, that changes stay identifiable and that the evidence survives for the retention period. With AI in the
process, one more question arises: which agent, model, prompt and rule set produced the proposal a human accepted?
The architecture concept therefore demands an unbroken provenance chain from source to release, including all
versions, kept for 15 years, and concludes that a ledger in Azure SQL is required
([Architecture concept](../history/architecture-concept-v0.9.md), requirement A9 and §6).

The concept describes ledger tables in Azure SQL, automatic storage of the ledger digests on immutable blob storage,
an integrity check in the user interface and, for local development, a hash-chain emulation on SQLite. The
implementation follows it and keeps review and reportability decisions append-only: a decision is never edited, only
superseded by a new record.

On 2026-11-20 the integration on SQL Server exposed two concurrency faults in the chain of audit events, which the
backend and the deadline job write at the same time:

1. **Deadlock.** An in-process lock was held while another thread's open transaction blocked the head of the chain.
   Fix: a transaction-scoped exclusive application lock in the database, shared by all processes (2026-11-20).
2. **Fork.** The lock procedure reports a timeout through its return code, not as an error. A timed-out append read a
   stale chain head, so two events pointed to the same predecessor and the chain forked. Fix: the return code is
   checked and the transaction fails instead of appending, and the timeout was raised from 30 to 60 seconds; the
   verification now reports a fork, where both events still link to an intact earlier event, as a warning and keeps
   deletion and tampering as errors (2026-11-20).

A third fix reset a connection setting that the lock call had changed and that broke later updates on Azure SQL
(2026-11-20).

## Decision drivers

| ID | Driver | Origin |
|---|---|---|
| D1 | A change or deletion of any decision, agent run or status change is detectable, also against privileged administrators | ISO 13485 §4.2.5; concept requirement A9 |
| D2 | Each record carries full provenance: actor, role, justification, before and after state, agent, model, prompt hash, rule-set version, knowledge snapshot, trace | Concept requirement A9; [ADR-002](ADR-002-orchestration.md) D2 |
| D3 | Evidence is retained for 10 years, 15 years for implantable devices, independent of log retention | MDR Art. 10(8) with Annex III |
| D4 | The record is written in the same transaction as the change: no state without a record, no record without a state | ISO 13485 §4.2.5; [ADR-002](ADR-002-orchestration.md) |
| D5 | An auditor can verify integrity without relying on the operator's word alone | ISO 13485 §4.2.5; certification audit |
| D6 | Little operating effort in the pilot; the same checks run in local tests | Pilot scope; ISO 13485 §4.1.6 |

## Considered options

1. **Ledger tables in Azure SQL, an application hash chain over the audit events and automatic digests on immutable
   blob storage** (chosen)
2. **Azure Confidential Ledger as the audit store**: every record is written to the confidential ledger service
3. **Event sourcing**: an event store is the system of record and the case state is derived from it
4. **Immutable blob storage only**: every record is written as a blob under a time-based retention policy (WORM)
5. **Telemetry only**: records as Application Insights or Log Analytics entries
6. **Blockchain**: records or their hashes on a consortium or public chain

| Driver | 1 SQL ledger and chain | 2 Confidential Ledger | 3 Event sourcing | 4 Immutable blobs | 5 Telemetry | 6 Blockchain |
|---|---|---|---|---|---|---|
| D1 Tamper evidence | Strong | Strong | Weak | Strong | Weak | Strong |
| D2 Provenance, queryable per case | Strong | Partial | Strong | Weak | Weak | Partial |
| D3 Retention 10 or 15 years | Partial | Partial | Partial | Strong | Weak | Partial |
| D4 Same transaction as the change | Strong | Weak | Strong | Weak | Weak | Weak |
| D5 Independent verification | Partial | Strong | Weak | Partial | Weak | Strong |
| D6 Effort and local tests | Partial | Partial | Weak | Partial | Strong | Weak |

Rating scale: **Strong** meets the driver as built. **Partial** meets it only with extra effort or workarounds.
**Weak** does not meet it. **Not permissible** conflicts with a legal obligation and excludes the option.

Notes on the ratings:

- **Option 1, D3 and D5 Partial:** in the pilot, the digest container keeps digests for 365 days under an unlocked
  policy, so an administrator could still remove it, and the digests stay in the operator's own subscription.
  Locking the policy is irreversible and is planned for go-live, together with external anchoring if the security
  organisation approves the endpoint of Azure Confidential Ledger (see Decision and
  [ADR-014](ADR-014-sql-ledger-for-tamper-evidence.md)).
- **Option 1, D1 Strong** holds for the tables declared as ledger tables. Four working tables are not declared, which
  leaves a gap for agent runs and trend signals (see the negative consequences).
- **Option 2:** Microsoft documents the confidential ledger as a trusted store for the digests of Azure SQL ledger
  tables and as stronger against privileged administrators than immutable blob storage. As the primary audit store,
  however, every decision would need a second write to a second system, outside the transaction of the case change
  (D4 Weak), and the records could not be queried together with the case data (D2 Partial). In production,
  [ADR-014](ADR-014-sql-ledger-for-tamper-evidence.md) uses it only as a storage location for the digests, and only
  if the security organisation approves access to its public endpoint.
- **Option 3** makes the change and the record the same thing (D4 Strong), but an event store is append-only by
  convention, not by cryptography, and it would mean rebuilding every service around events (D1 and D6 Weak).
- **Option 4** gives the strongest retention once a policy is locked, but cannot hold a record and a case change in
  one transaction or answer "show everything about this case" (D2 and D4 Weak). Cohors uses it where it fits: for the
  ledger digests and for the messages exchanged with EUDAMED ([ADR-006](ADR-006-eudamed-integration.md)).
- **Option 5** is already deployed for operations. Telemetry can be sampled, arrives asynchronously and is kept for
  90 days in the pilot; it is not a record system.
- **Option 6** would need partners to run nodes and a governance for them, and would put health-related records into
  a store that nobody can correct.

## Decision

Cohors keeps the evidence of the PMS process in the same Azure SQL database as the case data and protects it in
three layers:

1. **Ledger tables, declared per table.** Records that are never changed are append-only ledger tables: audit events,
   review decisions, reportability decisions, AI corrections, gold-set versions, evaluation-gate runs and shadow runs.
   The database engine rejects updates and deletes on them. Records with a life cycle are updatable ledger tables with
   a history table: case, regulatory report, submission, deadline, case link, precedent, change proposal and gold case.
   Every earlier version stays. The ledger for the whole database is off, because switching it on is irreversible and
   would turn operational tables into ledger tables as well.
2. **Application hash chain over the audit events.** Each event stores the SHA-256 hash of its payload in canonical
   JSON, the hash of the previous event and its own hash, starting from a fixed genesis value. It carries actor, role,
   before and after status, justification, agent name and version, model, prompt hash, rule-set version, knowledge
   snapshot and trace ID. Appends are serialised by one exclusive, transaction-scoped lock in the database, shared by
   all processes; if the lock is not granted within 60 seconds (configured), the append and the business change roll
   back together. The system never appends to a stale chain head.
3. **Digests outside the database.** Azure SQL uploads the ledger digests automatically to a blob container with a
   time-based immutability policy. A second immutable container holds the messages exchanged with EUDAMED; their hash
   goes into the chain.

An integrity check on demand (`GET /api/audit/verify`, shown in the user interface) recomputes the chain and verifies
the ledger tables against the stored digests. Forks from before the fix are reported as warnings, tampering and
deletion as errors. Since 2026-11-24 the check fails closed: if the stored digests cannot be read or the verification
against them fails, the ledger counts as not verified and the error is reported. Without a configured digest storage,
for example on a local SQL Server, the check verifies against a freshly generated digest and flags the result, because
that proves internal consistency only, without an external anchor. Until then, an error in the verification against
the stored digests fell back to a fresh digest and could report the ledger as valid.

```mermaid
flowchart TD
  SVC["Service step: review, pipeline or deadline job"] --> TX["Open database transaction"]
  TX --> LOCK{"Exclusive chain lock<br/>granted within 60 s?"}
  LOCK -->|no| FAIL["Roll back record and change,<br/>never append to a stale head"]
  LOCK -->|yes| HEAD["Read chain head"]
  HEAD --> HASH["Payload hash and record hash,<br/>SHA-256 over canonical JSON"]
  HASH --> AE["Append audit event<br/>to append-only ledger table"]
  AE --> BIZ["Change case, report or deadline<br/>in updatable ledger table with history"]
  BIZ --> COMMIT["Commit, lock released"]
  COMMIT --> DIG["Database ledger digest"]
  DIG --> WORM["Immutable blob container,<br/>365 days, unlocked in the pilot"]
  WORM -.->|"go-live, only if Security<br/>approves the endpoint, ADR-014"| ACL["External anchor in<br/>Azure Confidential Ledger"]
  VER["Integrity check on demand"] --> CHK["Recompute chain and verify<br/>ledger tables against digests"]
  WORM --> CHK
  CHK --> RES["Valid, fork warning,<br/>tampering error or not verified"]
```

*Source: [adr-ledger-write-path.mmd](../diagrams/adr-ledger-write-path.mmd).*

Option 1 wins because it is the only option that writes the record in the same transaction as the change (D4) and
still lets the database engine enforce immutability (D1) at pilot effort (D6). Its weak point is independent
verification (D5): the digests are only as safe as the storage that holds them. The go-live plan closes this gap with
the combination Microsoft documents for it: lock the immutability policies, set the retention to the device lifetime
and at least 15 years for implantable devices, run the verification on a schedule and anchor the digests in Azure
Confidential Ledger ([open points](../production-architecture/open-points.md#1013-hardening-before-production) O130 and O41). Options 2 and 4 are therefore not
rejected but placed where they are strong: as anchors for digests, not as the record system. Since 2026-11-27, the
anchoring in Azure Confidential Ledger depends on the approval of its public endpoint by the security organisation
([ADR-014](ADR-014-sql-ledger-for-tamper-evidence.md)).

The application chain also runs where the engine ledger does not exist: the local mode and, by default, the tests use
SQLite and emulate the ledger with the same chain ([architecture concept](../history/architecture-concept-v0.9.md);
`backend/tests/conftest.py`). On Azure SQL both run, because they prove different things and neither replaces the
other:

- **Engine ledger with digests outside the database.** It covers all 15 ledger tables, 7 append-only and 8 updatable
  with history. Its digests are the only anchor outside the database, so only the engine ledger makes a change by a
  privileged administrator detectable (D1), and only as long as the digest storage holds: 365 days under an unlocked
  policy in the pilot.
- **Application chain over the audit events.** Its verification names the event where the chain breaks and tells a
  fork apart from a deleted or reordered event and from a changed payload or record. It can be recomputed with
  SHA-256 from an export of the audit events, without the database engine. It has no anchor of its own: against a
  change of stored events it relies on the append-only ledger table. The model-version and knowledge-snapshot fields
  of an event are not in the record hash; for agent runs the model version is also part of the hashed payload.
- **Neither keeps the evidence for the retention period (D3).** That depends on how long the database, its backups
  and the digest storage are kept; see the negative consequences.

## Consequences

**Positive**

- A notified body can be shown, for any case, who decided what, when, on which AI proposal and with which versions,
  and that none of it was changed afterwards.
- Immutability is enforced by the database engine, not only by application discipline: an update on an append-only
  table fails (see Evidence).
- Record and change cannot diverge, because they commit or roll back together.
- The external anchor can be added at go-live without changing the data model, if the security organisation
  approves the endpoint of Azure Confidential Ledger ([ADR-014](ADR-014-sql-ledger-for-tamper-evidence.md)).

**Negative**

- **One global write lock.** Every audit append in the system waits for the same lock. Under load, appends wait up to
  60 seconds and then fail the business change (fail closed). This adds to the serialised processing described in
  [ADR-002](ADR-002-orchestration.md). Throughput limit: open; no load test exists.
- **Forks stay forever.** Events that forked the chain before 2026-11-20 cannot be repaired in an append-only table.
  Every verification reports them as warnings, which must be explained to an auditor, and for the two events of a
  fork the chain no longer proves their order. Number of forks in the pilot database: open.
- **The fix has no automated test.** The test suite runs on SQLite with an in-process lock by default. It can run
  against SQL Server, but no test appends concurrently, so the lock path and the fork classification are covered only
  by review and operation. A concurrency test is proposed.
- **Pilot retention is not MDR retention.** The digest and evidence containers keep data for 365 days under unlocked
  policies; log data are kept for 90 days. Locking is irreversible and belongs to the go-live decision. Long-term
  backups of the database, the yearly ones kept for 10 years, are defined but off by default: they require the
  automatic pause of the serverless database to be switched off, which is planned for go-live (configured).
- **No personal electronic signature.** A decision is bound to the authenticated user and recorded tamper-evidently,
  but it is not cryptographically signed by that person.
- **Nothing can be forgotten.** Append-only records can be superseded but not corrected or erased. Personal data in
  payloads would conflict with data minimisation and erasure requests under the GDPR. The pilot uses synthetic case
  data; before real data, payloads must be reviewed and reduced to references and hashes where possible.
- **Two mechanisms to validate.** Engine ledger and application chain must both be maintained and validated
  (ISO 13485 §4.1.6). Because the database-wide ledger is off, a new table becomes a ledger table only if it is added
  to the declared lists, from which the schema generator derives the ledger clauses.
- **Working tables outside the ledger.** Four tables that the PMS steps work with are ordinary tables: the agent
  assessments, the IMDRF codes of a case, the trend signals and the links between cases and signals. They are
  protected only indirectly. The audit event of an agent run holds a hash of the agent output, but not of the
  evidence stored with it. A human change of IMDRF codes is kept as a difference in the append-only review decision,
  and a report keeps its codes in its payload in the updatable report table. The IMDRF codes of a case are deleted
  and written again when the case is reassessed or reviewed. A trend signal records its figures in an audit event
  when it is detected; a re-evaluation of the same quarter overwrites them without audit event or history. Links
  between cases and signals are only ever added, each with an audit event. The integrity check does not compare these
  tables with their audit events, so a direct change in the database goes unnoticed. For agent runs and trend
  signals this falls short of D1.
- **Local tests check less.** SQLite runs only the chain; the verification against database digests runs only on SQL
  Server.

## Evidence

| What it shows | Kind | Where | Date |
|---|---|---|---|
| Ledger tables declared per table; the schema generator adds the ledger clauses | Code | `backend/app/models.py` (`APPEND_ONLY_LEDGER_TABLES`, `UPDATABLE_LEDGER_TABLES`), `backend/app/db_schema.py` | 2026-11-19 |
| Hash chain, write lock and integrity check | Code | `backend/app/audit.py` | 2026-11-19 |
| What ledger and chain cover: 15 ledger tables, 7 append-only and 8 updatable; 19 hashed fields per audit event, the model version in the payload of agent runs; agent assessments, IMDRF codes, trend signals and links between cases and signals outside the ledger; trend figures overwritten on re-evaluation | Analysis | `backend/app/models.py`, `backend/app/audit.py`, `backend/app/services/pipeline.py`, `backend/app/services/reviews.py`, `backend/app/services/trend.py`; code read on 2026-11-24 | 2026-11-24 |
| Updatable ledger tables for case, report, submission and deadline keep their full version history; audit events and decisions sit in append-only ledger tables; agents reach the data only through backend functions with fixed parameters | Design document | [Agent overview](../pilot/agents.md), section 3.2 | 2026-11-23 |
| Verification against database digests on SQL Server; tests runnable against SQL Server | Code | `backend/app/audit.py`, `backend/tests/conftest.py` | 2026-11-20 |
| Deadlock fix with a database application lock | Code | `backend/app/audit.py` | 2026-11-20 |
| Fork fix: return code checked, timeout 60 seconds, forks reported as warnings | Code | `backend/app/audit.py` | 2026-11-20 |
| Connection setting reset after the lock call | Code | `backend/app/audit.py` | 2026-11-20 |
| Tampering with an audit event is detected; on SQL Server the engine rejects the update | Test | `backend/tests/test_rules_stats_ledger.py::test_ledger_tamper_detected`; passed in the local run of 2026-11-23 on SQLite (measured) | 2026-11-19 |
| The integrity check fails closed when the stored digests cannot be read or verified, and flags a check against a fresh digest | Code and test | `backend/app/audit.py`, `backend/app/api.py`; five cases with a stubbed database connection in `backend/tests/test_rules_stats_ledger.py`, passed in the local run of 2026-11-24 (measured) | 2026-11-24 |
| Automatic digest upload; immutable containers with 365-day unlocked policies | Infrastructure code | `infra/modules/sql-ledger-digest.bicep`, `infra/modules/storage.bicep` | 2026-11-19 |
| Log retention of 90 days; long-term evidence through ledger and immutable storage | Infrastructure code | `infra/modules/monitoring.bicep` | 2026-11-19 |
| Long-term database backups, the yearly ones kept for 10 years, deployed only if automatic pause of the database is switched off, which is not the default | Infrastructure code | `infra/modules/sql.bicep`, `infra/main.bicep` | 2026-11-19 |
| Integrity check in the user interface: "Ledger-Integrität prüfen" (verify ledger integrity) with the result "Ledger verifiziert" (ledger verified) | Screenshot | [24-ui-audit-ledger-verify.png](../screenshots/24-ui-audit-ledger-verify.png) | 2026-11-20 |
| Go-live hardening: lock policies, MDR retention, scheduled verification, Confidential Ledger anchoring | Plan | [Open points](../production-architecture/open-points.md#1013-hardening-before-production) O130 and O41 | 2026-11-19 |
| SQL Ledger as the mechanism of tamper evidence in production; anchoring in Azure Confidential Ledger only if the security organisation approves its endpoint | Decision record | [ADR-014](ADR-014-sql-ledger-for-tamper-evidence.md) | 2026-11-27 |

## Revisit when

- A load test or production volume shows lock waits near the 60-second timeout or failed appends. Then consider one
  chain per case or batched appends with periodic anchoring.
- Go-live is prepared: lock the immutability policies, set retention per device lifetime, switch on long-term
  database backups, schedule the verification and, if the security organisation approves its endpoint, anchor
  digests in Azure Confidential Ledger ([ADR-014](ADR-014-sql-ledger-for-tamper-evidence.md)).
- Before real data enter the system or go-live: declare the tables for agent assessments, IMDRF codes, trend signals
  and links between cases and signals as ledger tables, or let the integrity check compare them with their audit
  events.
- Real personal data enter the system: review payloads for minimisation.
- A notified body or authority requires personal electronic signatures on decisions.
- Microsoft changes the digest storage options or the limits of ledger tables in Azure SQL.

## Sources

- Regulation (EU) 2017/745 on medical devices (MDR), consolidated version of 10 January 2025, Art. 10(8) and Annex III.
  <https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110>. Retrieved 2026-11-23.
- Regulation (EU) 2016/679 (GDPR), Art. 5(1)(c) and 17.
  <https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32016R0679>. Retrieved 2026-11-23.
- ISO 13485:2016, clauses 4.1.6 and 4.2.5, cited by number with own paraphrase.
- Ledger overview, Microsoft Learn, page dated 2025-08-07.
  <https://learn.microsoft.com/en-us/sql/relational-databases/security/ledger/ledger-overview>. Retrieved 2026-11-23.
- Digest management, Microsoft Learn.
  <https://learn.microsoft.com/en-us/sql/relational-databases/security/ledger/ledger-digest-management>. Retrieved
  2026-11-23.
- About Azure confidential ledger, Microsoft Learn, page dated 2026-10-16.
  <https://learn.microsoft.com/en-us/azure/confidential-ledger/overview>. Retrieved 2026-11-23.
- Store business-critical blob data with immutable storage, Microsoft Learn.
  <https://learn.microsoft.com/en-us/azure/storage/blobs/immutable-storage-overview>. Retrieved 2026-11-23.

## Related

- [Decision index](README.md)
- [ADR-002: Orchestration](ADR-002-orchestration.md), [ADR-003: Human in the loop](ADR-003-human-in-the-loop.md),
  [ADR-006: EUDAMED integration](ADR-006-eudamed-integration.md),
  [ADR-013: Azure SQL as production system of record](ADR-013-azure-sql-as-production-system-of-record.md),
  [ADR-014: SQL Ledger for tamper evidence](ADR-014-sql-ledger-for-tamper-evidence.md)
- [Compliance traceability](../pilot/compliance-traceability.md)
- [Architecture concept of the PMS pilot](../history/architecture-concept-v0.9.md), requirement A9 and §6
