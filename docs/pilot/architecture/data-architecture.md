# Data architecture

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

## What this page answers

- Which records Cohors keeps for post-market surveillance (PMS), and which of them can never be changed.
- How the two-layer ledger proves that records are intact, and where retention still falls short.
- Which data each agent may read, and how the learning loop and the optional Fabric layer use these data.

This page shows how the records of the manufacturer's [PMS system](../../glossary.md#pms-system) (MDR Art. 83 and Annex III), the vigilance [cases](../../glossary.md#case) and reports (Art. 87 to 89) and the trend data (Art. 88) are stored, linked and protected, so that the [quality management system (QMS)](../../glossary.md#quality-management-system-qms) can prove them (EN ISO 13485:2016 §4.2.5). It supports every step described in [Post-market surveillance](../../case-study/README.md), above all the audit role, which reads the [ledger](../../glossary.md#ledger).

> [!IMPORTANT]
> Cohors is a prototype. It is not a medical device and has not been validated under ISO 13485 or IEC 62304. This page is not legal advice. Cases, people, clinics, the manufacturer and its products in the examples are fictional. IMDRF codes and terms, references to the MDR and MDCG guidance (paraphrased) and the MHRA and ANSM excerpts in the connector test fixtures are real public content; see [THIRD_PARTY_NOTICES.md](../../../THIRD_PARTY_NOTICES.md).

## Data model

All records live in one Azure SQL database, schema `pms` ([`models.py`](../../../backend/app/models.py)). Ledger protection is set per table, not per database ([`schema.sql`](../../../backend/db/schema.sql) l. 1–6; [`sql.bicep`](../../../infra/modules/sql.bicep) l. 18): two lists in `models.py` (l. 36–39) decide each table's kind, and [`db_schema.py`](../../../backend/app/db_schema.py) (l. 26–31) adds the ledger clause at creation:

- **Append-only ledger tables** accept inserts only.
- **Updatable ledger tables** accept changes, but SQL keeps every earlier row version in a history table.
- **Ordinary tables** have no ledger protection; changes to them leave evidence only where the application writes an audit event.

| PMS purpose | Tables | What they hold | Kind |
|---|---|---|---|
| Master data | `device_master`, `lot`, `lot_exposure`, `imdrf_code`, `pms_plan_indicator`; product data in [`technical/models.py`](../../../backend/app/technical/models.py) | Devices, lots, implant exposure, the IMDRF catalogue, PMS-plan indicators; design, risk and lot-release records | Ordinary |
| Intake | `signal`; connector tables in [`connectors/models.py`](../../../backend/app/connectors/models.py) | Redacted narrative, reference and SHA-256 of the raw document, extracted fields with method and confidence | Ordinary |
| Case handling | `case`, `case_link`, `deadline` | Case state; links to similar cases, same lot, duplicates, literature and notices; deadline clocks | Updatable ledger |
| Case handling | `agent_assessment`, `trend_signal`, `case_signal`, `case_imdrf` | Agent run record (model and version, prompt hash, rule-set version, knowledge snapshot, output, evidence); trend results | Ordinary |
| Decisions | `reportability_decision`, `review_decision` | A person's decision next to the AI proposal, with reason | Append-only ledger |
| Reporting | `regulatory_report`, `submission` | Reports and their submissions through the gateway | Updatable ledger |
| Evidence | `audit_event` | Every state change, agent run and decision, hash-chained | Append-only ledger |
| Learning | `ai_correction`, `gold_set_version`, `eval_gate_run`, `shadow_run` | Corrections with reasons, frozen gold-set versions, gate and shadow results | Append-only ledger |
| Learning | `precedent`, `change_proposal`, `gold_case` | Precedents, proposed rule changes, gold-set cases | Updatable ledger |

The agent run record is an ordinary table, but each run also writes an `AGENT_RUN` audit event ([`services/pipeline.py`](../../../backend/app/services/pipeline.py) l. 146–162). The application creates the schema at start-up ([`database.py`](../../../backend/app/database.py) l. 173–197), so its identity also holds `db_ddladmin`; [`grants.sql`](../../../backend/db/grants.sql) further grants `VIEW LEDGER CONTENT` (l. 11–19) and defines a separate `pms_auditor` role (l. 24–29).

Key approvals follow the [four-eyes principle](../../glossary.md#four-eyes-principle). In the measured backend (evaluation round 2, 21 Nov 2026) these are the PRRC approval of a report, by someone other than its author and last editor ([`services/submissions.py`](../../../backend/app/services/submissions.py) l. 206–208), and the QA approvals in the [learning loop](#learning-loop). The second-person check for closing a case as not reportable or confirming a deadline relaxation ([`services/reviews.py`](../../../backend/app/services/reviews.py) l. 374–375, l. 397, l. 451–452) came on 23 Nov 2026: implemented and covered by tests with mock agents (status 2026-11-23); not yet measured with deployed models.

## Data flows

```mermaid
flowchart TD
  SRC[/"Signal sources<br/>field reports, FSNs,<br/>literature, EUDAMED"/]
  INTAKE["Intake<br/>raw file to blob storage,<br/>PII redaction, extraction"]
  CASES[("Case store, Azure SQL<br/>signals, cases, links,<br/>agent outputs")]
  KB[("AI Search indexes<br/>regulatory, product,<br/>literature, historical")]
  SIM["Similar cases<br/>weak links hidden"]
  STATS["Statistics snapshot<br/>rates, Poisson, CUSUM"]
  AGENTS(["Agents<br/>assess, correlate,<br/>rate risk, draft reports"])
  HUMAN{{"Reviewers, QA and PRRC<br/>decide and approve"}}
  LEDGER[("Ledger, Azure SQL<br/>ledger tables,<br/>audit hash chain")]
  DIG[("Ledger digests<br/>immutable blob container")]
  GW["EUDAMED gateway<br/>AS4 messages,<br/>write-once evidence"]
  AUTH[/"EUDAMED<br/>simulator in the pilot"/]
  subgraph FAB["Optional add-on: Fabric and OneLake"]
    MIRROR[("OneLake mirror<br/>of the SQL tables")]
    MODEL["SQL views and<br/>Direct Lake model"]
    DA(["Fabric data agent<br/>narrative only"])
  end

  SRC --> INTAKE
  INTAKE -->|redacted signal| CASES
  CASES -.->|pseudonymised copy| KB
  CASES --> SIM
  CASES --> STATS
  KB -->|per-agent allowlist| AGENTS
  SIM --> AGENTS
  STATS -->|shared statistics| AGENTS
  AGENTS -->|proposals| HUMAN
  AGENTS -->|run record| LEDGER
  CASES -->|change history| LEDGER
  HUMAN -->|decisions with reasons| LEDGER
  LEDGER -->|digests| DIG
  HUMAN -->|approved report| GW
  GW -->|AS4 message| AUTH
  AUTH -.->|acknowledgement| GW
  CASES -.->|mirroring| MIRROR
  MIRROR --> MODEL
  MODEL -.->|calc_source fabric| STATS
  MODEL --> DA
  DA -.->|correlation and risk only| AGENTS

classDef agent fill:#dbeafe,stroke:#1d4ed8,color:#0b1f4d
classDef core fill:#e5e7eb,stroke:#374151,color:#111827
classDef human fill:#fde68a,stroke:#b45309,color:#422006
classDef ext fill:#ffffff,stroke:#6b7280,color:#111827,stroke-dasharray:4 3
classDef ledger fill:#dcfce7,stroke:#15803d,color:#052e16
class AGENTS,DA agent
class INTAKE,CASES,STATS,SIM,KB,GW,MIRROR,MODEL core
class HUMAN human
class SRC,AUTH ext
class LEDGER,DIG ledger
```

Source: [`data-flows.mmd`](../../diagrams/data-flows.mmd)

| Shape | Meaning |
|---|---|
| Parallelogram | Outside Cohors |
| Rectangle | Deterministic core |
| Cylinder | Data store; green cylinders are the ledger and its digests |
| Stadium | Agent proposes |
| Hexagon | Person decides |

Dashed arrows are optional or asynchronous paths. The case store and the ledger are one SQL database: ledger tables sit next to ordinary tables.

## Ledger

Cohors protects its records in two complementary layers. The application layer covers the audit trail; the database layer covers all ledger tables. Neither replaces the other: the hash chain has no anchor of its own, so against changes to stored events it relies on `audit_event` being an append-only ledger table ([ADR-004](../../decisions/ADR-004-ledger-architecture.md#decision)).

### Layer 1: application hash chain

[`audit.py`](../../../backend/app/audit.py) turns the audit trail into a [hash chain](../../glossary.md#hash-chain):

1. The payload is serialised as canonical JSON (sorted keys, no spaces) and hashed with SHA-256 (l. 25–32).
2. The record hash is SHA-256 over the event fields, the payload hash and the previous record hash (l. 41–48). The first event links to a genesis value of 64 zeros (l. 21).
3. Appends are serialised by an exclusive SQL application lock held for the transaction (`sp_getapplock`, 60-second timeout, return code checked), so every writer, including the separate deadline job, links to the current chain head (l. 51–73).

`verify_hash_chain` (l. 129–156) recomputes all hashes. Tampering, deletion and reordering are reported as issues; a fork is reported as a warning. `GET /api/audit/verify` ([`api.py`](../../../backend/app/api.py) l. 699–702) reports both layers and is valid only if both are (`audit.py` l. 200–214). Test: `test_rules_stats_ledger.py::test_ledger_tamper_detected`.

### Layer 2: Azure SQL ledger tables and digests

Below the application, SQL ledger refuses updates and deletes on append-only tables and keeps the history of updatable ones. SQL regularly writes a digest of all ledger tables to a dedicated blob container ([`sql-ledger-digest.bicep`](../../../infra/modules/sql-ledger-digest.bicep) l. 16–22), whose 365-day immutability (WORM) policy allows appends only ([`storage.bicep`](../../../infra/modules/storage.bicep) l. 73–80). The verify endpoint checks the database against these stored digests; if that check fails, the ledger counts as not verified, with no fallback. Without a digest location it checks against a fresh digest, which proves only internal consistency and is flagged as such (`fresh_digest`; `audit.py` l. 159–197). The SQL audit log records ledger operations (`sql.bicep` l. 161).

### Why ISO 13485 §4.2.5 drives this design

In paraphrase, EN ISO 13485:2016 §4.2.5 asks that records stay legible, identifiable and retrievable, that changes to them stay identifiable, and that they are protected and kept for the defined retention period. The ledger answers this as in [ISO 13485 and the ledger](../compliance-traceability.md#iso-13485-and-the-ledger):

- **Changes identifiable**: updatable ledger tables keep each row version; audit events name actor, role, status change and reason.
- **Protected**: only the ledger tables. The SQL ledger with its WORM digests and the hash chain over `audit_event` make silent changes to them detectable. Four working tables are ordinary tables outside this protection; see [Limits](#limits).
- **Legible and retrievable**: plain SQL tables, the verify endpoint and the auditor role.
- **Retained**: not yet sufficient; see [Limits](#limits).

### Lesson: the chain forked under concurrent writes

The first guard was an in-process Python lock. It could not serialise the separate deadline job and deadlocked against open transactions (`audit.py` l. 53–58). A change on 20 Nov 2026 replaced it with `sp_getapplock`. That procedure reports a timeout through a negative return code, not an error, so a timed-out append read a stale chain head and forked the chain: two records linked to the same predecessor (l. 61–62). A second change the same day aborts the append on a negative code, raises the timeout from 30 to 60 seconds and reports forks as warnings, since a forked record still links to an intact predecessor (l. 132–134). A third resets `SET NOCOUNT`, which had broken later ORM updates (l. 66–67). All three are in the measured backend; no test covers concurrent appends yet.

**Lesson (2026-11-25):** The deadlock described above occurred while an evaluation test scenario was running and manual tests ran in parallel. The automated tests up to that point had not uncovered this fault, because they performed only sequential write operations and therefore did not simulate concurrent access. Automated tests can only check the scenarios and operating conditions they were designed for. A high pass rate of automated tests is therefore not sufficient evidence of an architecture's robustness under real operating conditions.

The combination of automated evaluation and parallel manual tests revealed a fault that had remained undetected when tests ran in isolation.

From this I derive three recommendations:

1. **Extend test coverage:** In addition to functional tests, concurrency, race-condition, timeout and recovery scenarios must be specifically taken into account.
2. **Combine automated and exploratory tests:** Manual tests complement automated methods, especially in identifying fault conditions that have not been considered before.
3. **Systematically turn findings into regression tests:** Once a fault has been identified, it should be covered by a reproducible automated test so that it does not recur with future changes.

### Limits

- Both WORM policies last 365 days and are unlocked (`storage.bicep` l. 11–14). MDR Art. 10(8) asks for at least 10 years after the last device is placed on the market, 15 for implantable devices.
- SQL long-term backups are configured only when auto-pause is disabled, which is not the default (`sql.bicep` l. 22, l. 139–146).
- The fields `model_version` and `kb_snapshot` of an audit event are not part of the record hash (`audit.py` l. 41–48). For agent runs the model version is also in the hashed payload (`model_profile.model_version`, [`pipeline.py`](../../../backend/app/services/pipeline.py) l. 161); the knowledge-base snapshot is not, so only the SQL ledger protects it.
- Four working tables are ordinary tables, protected only indirectly through audit events. The integrity check does not compare them with those events, so a direct change in the database goes unnoticed ([ADR-004](../../decisions/ADR-004-ledger-architecture.md#consequences)):
  - `agent_assessment`: the audit event of an agent run hashes the output, not the evidence stored with it.
  - `trend_signal`: the audit event records the figures when a trend signal is detected; a re-evaluation of the same quarter overwrites them without audit event or history ([`services/trend.py`](../../../backend/app/services/trend.py) `evaluate_trends`).
  - `case_imdrf`: the IMDRF codes of a case are deleted and written again when the case is reassessed or reviewed; a reviewer's change is also kept as a difference in the append-only review decision.
  - `case_signal`: links between cases and signals have no ledger protection.
- The application identity holds `db_ddladmin` (see [Data model](#data-model)).

More gaps are listed under [Known gaps](../compliance-traceability.md#known-gaps).

## Correlation and statistics

### Similar cases

`case_link` links a case to cases with the same lot ([`agents/tools.py`](../../../backend/app/agents/tools.py) l. 228–235), to duplicates, literature hits and field safety notices, and to [similar cases](../../glossary.md#similar-case-link) (`SIMILAR_CASE`, with a similarity score). In the evaluation, correlated case pairs had a precision of 27.3 %; 84 of the 93 false pairs were similar-case links (measured · source: [Test results](../../evaluation/test-results.md) · status 2026-11-23).

After this measurement, a change on 23 Nov 2026 added a provisional threshold, `CORRELATION_SIMILARITY_THRESHOLD`, default 0.80 ([`config.py`](../../../backend/app/config.py) l. 64–67). Weak links stay stored but are filtered on read: they are neither shown on the case nor counted as similar incidents in the manufacturer incident report ([`services/correlation_links.py`](../../../backend/app/services/correlation_links.py) l. 1–10, l. 34–41). Links of other kinds are not affected. Status: implemented and covered by tests with mock agents (status 2026-11-23). In the cleanroom follow-up (r10/r11) on a dated derivative of v1.0.0-capstone, before any human decision, the visible within-run correlation pairs after the threshold had TP 2, FP 12 and FN 34, a precision of 14.3 % and a recall of 5.6 % (measured · source: [Test results §2.16](../../evaluation/test-results.md#216-cleanroom-follow-up-r10-and-r11) · status 2026-11-27). Twenty of 22 relation-expected observations had no bound master-data lot, the pair metric is not candidate recall, and the effect of the threshold on precision is unknown. Tests: `test_correlation_threshold.py::test_weak_similar_case_links_are_hidden_and_counted_once`, `test_correlation_threshold.py::test_threshold_applies_to_case_view_and_mir_without_rerun`.

### Trend statistics

[`stats.py`](../../../backend/app/stats.py) evaluates each PMS-plan indicator (`models.py` l. 195–209) with one of three methods (l. 146–170):

| Method | What it tests | Parameters |
|---|---|---|
| Threshold | Rate per 1,000 implants above a fixed limit | Limit from the indicator |
| Poisson | Exact one-sided Poisson test of observed against expected events (l. 97–106) | Alpha from the indicator, default 0.05 (`models.py` l. 203) |
| CUSUM | Upper CUSUM on standardised quarterly residuals (l. 109–118) | k = 0.5; h from the indicator, default 4.0 (l. 170) |

Rates carry an exact Garwood confidence interval (l. 75–83). Only signals from hospitals, patients and EUDAMED count towards rates (`COUNTABLE_SOURCES`, `agents/tools.py` l. 23); evaluation data never count (l. 27–30). Tests: `test_rules_stats_ledger.py::test_rate_ci_and_poisson`, `test_rules_stats_ledger.py::test_cusum_alarm`.

### One statistics snapshot for correlation and risk

The pipeline computes the statistics once as a snapshot (`stats_snapshot`, `agents/tools.py` l. 242–273) and gives it to both the correlation and the risk agent, so both argue from the same numbers. This is part of the measured backend. Test: `test_eval_fixes.py::test_correlation_and_risk_use_same_statistics_snapshot`.

The snapshot records its [`calc_source`](../../glossary.md#calc_source): `sql`, `fabric` or `sql_fallback` ([`fabric_analytics.py`](../../../backend/app/fabric_analytics.py) l. 37–39). With the Fabric add-on, the numbers come from the OneLake mirror only while it is provably current; otherwise from SQL, with the reason, such as a stale mirror or an open circuit breaker (l. 40–47). Status: implemented and covered by tests with mock agents (status 2026-11-23); not yet measured with deployed models. The dashboard passes its aggregates through the same gate, `fabric_analytics.call` (`kpis` in [`api.py`](../../../backend/app/api.py)). On a pilot deployment they came from Fabric, labelled `fabric`, while the mirror was current, and from SQL, labelled `sql_fallback`, while the capacity was paused (measured · source: [Test results §5.2](../../evaluation/test-results.md#52-analytics-path-on-the-deployed-pilot) · status 2026-11-24). Tests: `test_fabric_consistency.py::test_shared_statistics_from_fabric`, `test_fabric_consistency.py::test_fallback_to_sql_when_fabric_down`.

## Knowledge and retrieval

Azure AI Search indexes ([`pms-search.json`](../../../infra/search/pms-search.json), created by [`setup_search.py`](../../../infra/scripts/setup_search.py)) hold the knowledge the agents read. By role:

- **Regulatory, product and literature knowledge**: source documents from the knowledge container ([`storage.bicep`](../../../infra/modules/storage.bicep) l. 20), served through Foundry IQ knowledge bases (`config.py` l. 83–84).
- **Historical signals**: a pseudonymised copy of past signals for similar-case search ([`services/historical_index.py`](../../../backend/app/services/historical_index.py) l. 1–16).
- **Technical documents**: product technical documentation for the correlation agent ([`technical/service.py`](../../../backend/app/technical/service.py) l. 253–255).

Each agent run records a knowledge-base snapshot label (`KB_SNAPSHOT`, `config.py` l. 125) in the run record and in the audit event (`models.py` l. 338, l. 526). The label is configured, not computed, so it names the declared version, not the documents read.

Since a change made after the measured backend (21 Nov 2026), agents can also retrieve knowledge themselves through Foundry IQ (`search_knowledge_base`, flag `FOUNDRY_IQ_TOOLS_ENABLED`, `config.py` l. 78–84). The backend executes and audits each call, and its own grounding stays mandatory. Hits from the historical-signals source are always dropped ([`agents/kb_retrieval.py`](../../../backend/app/agents/kb_retrieval.py) l. 35, l. 109, l. 132). Status: implemented and covered by tests with mock agents (status 2026-11-23); not yet measured with deployed models. The A/B evaluation against backend grounding alone is open. Tests: `test_foundry_iq.py::test_foundry_agent_calls_kb_tool_and_run_is_audited`, `test_foundry_iq.py::test_kb_retrieve_drops_historical_signals_source`, `test_foundry_iq.py::test_flag_off_no_kb_retrieval`.

The per-agent allowlist sits in [`agents/function_schemas.py`](../../../backend/app/agents/function_schemas.py): `AGENT_FUNCTION_TOOLS` (l. 165–177) for tools, `KB_TOOL_AGENTS` (l. 115–120) for knowledge sources; unknown agents get no tools. The case agents:

| Agent | Tools | Knowledge sources |
|---|---|---|
| Signal intake | `lookup_device` | None |
| Medical assessment | `lookup_device`, `find_similar_signals`, `risk_management_hazard`, `search_knowledge_base` | Regulatory, product, literature |
| Medical verifier | `lookup_device`, `risk_management_hazard`, `search_knowledge_base` | Regulatory, product |
| Correlation | `find_similar_signals`, `event_series`, `get_product_technical_data`, `search_technical_docs`, `query_pms_analytics` | None |
| Risk and criticality | `event_series`, `get_product_technical_data`, `search_knowledge_base`, `query_pms_analytics` | Regulatory, product |
| Regulatory reporting | `search_knowledge_base` | Regulatory, product |

The medical verifier gets no similar cases, precedents or statistics (l. 160–164). This allowlist came on 23 Nov 2026: implemented and covered by tests with mock agents (status 2026-11-23); not yet measured with deployed models. Tests: `test_agent_isolation.py::test_build_tools_publishes_only_allowlisted_functions`, `test_agent_isolation.py::test_foundry_invoke_refuses_tool_outside_allowlist`.

## Learning loop

Cohors learns from reviewers' corrections only through controlled steps ([`backend/app/learning/`](../../../backend/app/learning/)). Every step leaves ledger rows, and no rule changes without QA. The loop is part of the measured backend; it is implemented and tested, but its effect was not measured. Design details: [Learning loop and precedents](../learning-loop.md).

| Step | What happens | Control |
|---|---|---|
| 1. Correction | A reviewer corrects an AI field and picks a reason from a catalogue. | Append-only `ai_correction`; feedback view (`db_schema.py` l. 46–55) |
| 2. [Precedent](../../glossary.md#precedent-and-precedent-candidate) | A reviewer proposes a decided case as precedent; QA approves. | Four-eyes; evaluation data excluded ([`precedents.py`](../../../backend/app/learning/precedents.py) l. 100–105, l. 150–155) |
| 3. Pattern job | Groups corrections and drafts [change proposals](../../glossary.md#change-proposal-and-learned-rule) ([`patterns.py`](../../../backend/app/learning/patterns.py)). | A proposal has no effect |
| 4. Approval | QA or RA approves. Learned rules may only tighten a decision, never relax it, and hard rules stay locked. | Approver differs from creator and reviewer ([`proposals.py`](../../../backend/app/learning/proposals.py) l. 65) |
| 5. [Gold set](../../glossary.md#gold-set) | Reference cases and anti-anchoring twins are curated and frozen as versions. | QA decides; four-eyes except for twins; pseudonymisation confirmed ([`goldset.py`](../../../backend/app/learning/goldset.py) l. 169–178) |
| 6. [Eval gate](../../glossary.md#eval-gate) | The candidate runs against production on the gold set. | Release only after a passed gate (`proposals.py` l. 74) |
| 7. [Shadow mode](../../glossary.md#shadow-mode) | The candidate runs next to production on recent cases (last 90 days, five by default; `proposals.py` l. 130–132). | Stores both results and the delta; no effect on cases |

The gate ([`evalgate.py`](../../../backend/app/learning/evalgate.py) l. 1–14) is a dry run with read-only tools that writes only its `eval_gate_run` row. It fails if reportability, category or deadline accuracy regresses, if conservative or lax errors increase, if any twin case fails, or if the anchoring rate (a precedent value adopted) rises. Retiring a released change sets the proposal to rejected (`proposals.py` l. 83–88).

Tests: `test_learning.py::test_corrections_need_reason_and_land_in_feedback_dataset`, `test_learning.py::test_precedent_four_eyes_and_two_stage_reconciliation`, `test_learning.py::test_guard_blocks_anchoring_and_locks_hard_rules`, `test_learning.py::test_learned_rule_only_tightens`, `test_learning.py::test_pattern_job_proposal_workflow_gate_and_release`, `test_learning.py::test_gate_fails_on_regression`, `test_learning.py::test_gold_promote_curate_approve_version_export`, `test_learning.py::test_twin_case_passes_with_mock`.

## Analytics layer: Fabric and OneLake

The [Fabric add-on](../../glossary.md#fabric-add-on) is optional and belongs to profile F (see [profiles](../../glossary.md#profiles-l-c-f-h)); without it, Cohors computes everything in SQL. All of it came after the measured backend (21–22 Nov 2026): implemented and covered by tests with mock agents (status 2026-11-23); not yet measured with deployed models.

1. **Mirroring**: Fabric mirrors the SQL tables into OneLake without a copy job.
2. **SQL views** ([`fabric/sql-endpoint/`](../../../fabric/sql-endpoint/)) on the mirror rebuild the calculation basis of the backend statistics.
3. **Direct Lake semantic model** on these views serves reports and the data agent.
4. **Fabric data agent**: the tool `query_pms_analytics` is offered only to the correlation and the risk agent (`function_schemas.py` l. 141–157), and only when `FABRIC_DATA_AGENT_ENABLED` is set (`config.py` l. 85). Its answers are informative; the shared statistics and the rule set stay authoritative (`function_schemas.py` l. 143–147). Its citations are audited ([`agents/fabric_retrieval.py`](../../../backend/app/agents/fabric_retrieval.py) l. 1–15).

Activation runs in three blocks, each only after its precondition is proven ([`setup_fabric.py`](../../../fabric/scripts/setup_fabric.py) `activation()`, l. 994–1012; steps in [Fabric set-up](../../../fabric/README.md)):

1. Write the Fabric IDs; nothing is switched on.
2. Analytics: once the application's managed identity can read the SQL endpoint, set `FABRIC_ANALYTICS_ENABLED`.
3. Data agent: once the ontology context and a data-agent call with the app registration are verified, set its endpoint, client ID and `FABRIC_DATA_AGENT_ENABLED`.

If Fabric is unavailable or behind, the statistics fall back to SQL (see [one statistics snapshot](#one-statistics-snapshot-for-correlation-and-risk)). The ontology is a preview feature; the data agent is generally available, and only its Microsoft Purview controls are in preview ([Fabric add-on (profile F), section 10](../fabric-add-on.md#10-known-limitations)).

The pilot runs on an F2 capacity with a utilisation of 3–12 % in the daytime window (measured · source: [Test results §5.1](../../evaluation/test-results.md#51-fabric-f2-load) · status 2026-11-23). As a cost measure of the pilot, the capacity pauses by default from Friday evening to Monday morning; `FABRIC_PAUSE_MODE=nightly` also pauses it on weekday nights ([`fabric-schedule.bicep`](../../../infra/modules/fabric-schedule.bicep)). For the cost of the capacity see [Cost model §8](../installation/cost-model.md#8-fabric-f2-capacity).

Tests: `test_fabric_consistency.py::test_fabric_toolbox_views_equal_local_and_citations_audited`, `test_fabric_consistency.py::test_agent_definitions_fabric_tool_gating`, `test_fabric_setup.py::test_fabric_errors_are_reported_as_they_are`.

## Storage and retention

The storage account is zone-redundant and accepts only Microsoft Entra ID authorisation over TLS 1.2 or later; shared keys and anonymous access are disabled ([`storage.bicep`](../../../infra/modules/storage.bicep) l. 30–40). Its containers (l. 16–22), by role:

| Container | Content | Protection |
|---|---|---|
| Raw signals | Incoming documents, unredacted | Soft delete |
| Evidence | Gateway AS4 messages in both directions | WORM, unlocked |
| Reports | Generated report drafts and exports | Soft delete |
| Knowledge | Knowledge-base source documents | Soft delete |
| Ledger digests | SQL ledger digests | WORM with appends, unlocked |

SQL holds the narrative, redacted at intake ([`services/pipeline.py`](../../../backend/app/services/pipeline.py) l. 323–325), the extracted fields and only a reference and SHA-256 of the raw document (`models.py` l. 220–225). Redaction is pattern-based ([`agents/pii.py`](../../../backend/app/agents/pii.py) l. 1–18), a pilot level and not a validated anonymisation. The historical-signals index receives a [pseudonymised](../../glossary.md#pseudonymisation) copy. The gateway stores each message in the evidence container and its hash in the ledger ([`evidence.py`](../../../eudamed-gateway/app/evidence.py) l. 1–5).

| Store | Retention | Source |
|---|---|---|
| Blobs and containers | Soft delete, 14 days | `storage.bicep` l. 52–59 |
| Evidence and ledger digests | WORM, 365 days, unlocked | `storage.bicep` l. 11–14, l. 73–91 |
| SQL long-term backups | 12 weeks, 12 months, 10 years; only with auto-pause disabled | `sql.bicep` l. 22, l. 139–146 |
| Log Analytics | 90 days | [`monitoring.bicep`](../../../infra/modules/monitoring.bicep) l. 6 |
| Key Vault | Soft delete 30 days, purge protection | [`keyvault.bicep`](../../../infra/modules/keyvault.bicep) l. 23–25 |

None of these reaches the MDR retention periods, and raw documents and reports have no immutability policy. Production needs locked WORM policies with the required period, long-term backups and an archive. As the comment in `monitoring.bicep` (l. 5) states, the Log Analytics workspace holds logs, telemetry and audit events, including SQL auditing, but not the PMS records, and the templates do not cover retention under Art. 10(8) MDR ([Hardening before production](../../production-architecture/open-points.md#1013-hardening-before-production)). The ledger proves that records are intact; it does not keep them for 15 years.

## Evaluation data

Evaluation records must not distort production statistics, correlation or deadline monitoring, and nothing may be deleted, so an administrator marks signals and cases with `is_eval_data` ([`services/evaldata.py`](../../../backend/app/services/evaldata.py) l. 1–13, l. 39–104). Marked records drop out of default lists, statistics and correlation (`agents/tools.py` l. 27–30). Open deadlines of their cases are cancelled, open alerts acknowledged and their historical-index entry removed (l. 88). Each change is an `EVAL_DATA_MARKED` audit event, and marked records cannot become precedents. This marking is part of the measured backend.

A change on 22 Nov 2026 added two rules. A case created from an already marked signal inherits the mark (`inherit_from_signal`, `services/pipeline.py` l. 671). Links of a production case to records marked later are hidden on read (`production_links`), because stored agent output is never rewritten. Status: implemented and covered by tests with mock agents (status 2026-11-23); not yet measured with deployed models.

Tests: `test_eval_fixes.py::test_eval_data_marking_hides_cases_cancels_deadlines_and_is_audited`, `test_eval_fixes.py::test_case_created_after_its_queued_signal_was_marked_is_eval_data`, `test_eval_fixes.py::test_links_to_a_later_marked_eval_case_are_hidden_for_production_cases`, `test_learning.py::test_eval_data_cannot_be_proposed_or_approved_as_precedent`.

## Interfaces and contracts

| Contract | What it governs | Version |
|---|---|---|
| [OpenAPI description](../../openapi.json) | The backend REST API for the frontend and integrations | OpenAPI 3.1.0, "Cohors – PMS prototype API" 0.2.0 |
| Gateway message schema ([`config.py`](../../../eudamed-gateway/app/config.py) l. 14, [`validation.py`](../../../eudamed-gateway/app/mapping/validation.py)) | Messages from the backend to the EUDAMED gateway, validated by the gateway | `pms-pilot-v0` |
| [API contract v1.6](../api-contract.md) | Behaviour behind the vigilance assessment (MDR Art. 87), for example agent isolation and the similarity threshold (`function_schemas.py` l. 160; `config.py` l. 65) | v1.6 |

## Related

- [System overview](system-overview.md): components, profiles and Azure services.
- [Agent orchestration](agent-orchestration.md): case state machine, deadline clock and agent chain.
- [Security and compliance](security-and-compliance.md): identities, network and threat model.
- [Post-market surveillance](../../case-study/README.md): the PMS process this page supports.
- [Compliance traceability](../compliance-traceability.md): traceability matrix, ISO 13485 and the ledger, known gaps.
- [ADR-004: Ledger architecture](../../decisions/ADR-004-ledger-architecture.md) and [ADR-005: Fabric and OneLake extension](../../decisions/ADR-005-fabric-onelake-extension.md): why two ledger layers, and why Fabric stays optional.
- [ADR-010: Model selection and eval gate](../../decisions/ADR-010-model-selection-and-eval-gate.md): model profiles per agent and the release of learned changes.
- [Test results](../../evaluation/test-results.md) and [Cost model](../installation/cost-model.md): the measured and estimated values quoted here.
- [Learning loop and precedents](../learning-loop.md), [Fabric add-on (profile F)](../fabric-add-on.md) and [Fabric set-up](../../../fabric/README.md): detailed designs and activation steps.
- [API contract v1.6](../api-contract.md): field-level contract.
- [EUDAMED gateway](../../../eudamed-gateway/README.md): gateway and simulator.
- [Glossary](../../glossary.md): terms used on this page.
