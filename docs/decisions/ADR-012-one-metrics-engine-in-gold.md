# ADR-012: One metrics engine in Gold; every consumer reads the same metric tables

> **Phase:** Pilot target and production · **Status:** Adopted, not implemented · **As of:** 2026-11-28

## What this page answers

- Why are the trend indicators under MDR Art. 88 to be computed once, in a materialized Gold layer, instead of three
  times in Python, T-SQL views and DAX measures?
- Which options were compared, against which criteria, and why does Gold win?
- What does the decision cost, how will it be evidenced, which points are open and when should it be revisited?

**PMS link.** Process steps: trend reporting, the inputs of the periodic safety update report (PSUR) and the rate
context that the correlation and risk agents receive, which also feeds the rate criterion of the check for a serious
public health threat (SPHT). The manufacturer reports any statistically significant increase in the frequency or
severity of non-serious incidents or expected undesirable side-effects, established against their foreseeable
frequency or severity during a specific period, and specifies in the PMS plan how to establish such an increase and
the observation period (MDR Art. 88(1)). The PMS plan names the methods to assess the collected data and
the indicators and threshold values (Annex III Section 1(b)), and the PSUR reports the results of these analyses
(Art. 86(1)). A method in force must therefore give one result, whoever asks for it. Records that enter a decision
stay controlled and retrievable, and software used in the quality management system is validated for its intended
use (ISO 13485 §4.2.5 and §4.1.6, paraphrased). Accountable roles: regulatory affairs (RA) and quality assurance (QA)
own the method and its version in the PMS plan; the person responsible for regulatory compliance (PRRC) ensures that
the PMS and reporting obligations are met (Art. 15(3)(c) and (d)); the agents only read.
See [Post-market surveillance](../case-study/README.md).

| Field | Value |
|---|---|
| Status | Accepted |
| Phase | Pilot target and production; status per phase: [phase register](phase-register.md) |
| Decided | 2026-11-26 |
| Implemented | — (not implemented before publication, *open*) |
| Last amended | 2026-11-27 (reference to exception DI13) |
| Priority | Should |
| Decision owner | Project owner |

## Context

The pilot computes the indicators of the PMS plan in three places, although the design calls for one
calculation basis ([Fabric add-on (profile F)](../pilot/fabric-add-on.md), §2):

1. `backend/app/stats.py`, method version `stats-1.0.0`, is binding: rate per 1,000 units implanted with an exact
   Garwood 95% interval, a one-sided exact Poisson test and an upper cumulative sum (CUSUM) with k = 0.5 and, by
   default, h = 4.0. The trend evaluation in `backend/app/services/trend.py` applies it per indicator.
2. The analytics views in `fabric/sql-endpoint/pms_analytics.sql` reproduce the same statistics in T-SQL on the
   mirrored data.
3. The semantic model in `fabric/semantic-model/PmsAnalytics.SemanticModel/` rebuilds them a third time in DAX, with
   the measures `Poisson p-Value`, `CUSUM S`, `CUSUM Earlier Max` and `Trend Flag`.

Three mechanisms keep the three computations equal: 27 consistency tests on seed data
(`backend/tests/test_fabric_consistency.py`), a live job that compares Fabric with Azure SQL
(`backend/app/jobs/fabric_consistency.py`) and the DAX measure `Consistency Deviations`, which compares the DAX results
with the views. A residual difference stays documented: Python rounds exact binary ties half to even, T-SQL and DAX
half away from zero (`pms_analytics.sql`, header). The Garwood interval exists only in `stats.py`; the view header
leaves it to the consumer, and the semantic model has no measure for it.

Because Fabric delivers figures that also exist in Azure SQL, the backend checks the mirror before every Fabric read
(`backend/app/fabric_analytics.py`): watermarks over 10 tables, a circuit breaker of 60 seconds and five fallback
reasons (`uncommitted_changes`, `circuit_open`, `freshness_unknown`, `mirror_stale`, `fabric_error`). A heartbeat
(`backend/app/jobs/mirror_heartbeat.py`) keeps the freshness display of Power BI and the Data Agent current; it is
off by default, and the pilot sets its interval to 300 seconds (decision of 2026-11-23; `fabric/README.md`, setup
sequence, step 5; `docs/pilot/installation/README.md`, F4). On the pilot deployment of 2026-11-24,
`fabric_error` and `circuit_open` were measured while the capacity was paused, and `fabric` after the resume; the
other three reasons were not shown live. The live job found 0 deviations across 6 indicators and 5 KPI groups
(measured, [test results §5.2](../evaluation/test-results.md#52-analytics-path-on-the-deployed-pilot)).

The same module gives each case its rate context at run time: an exact Poisson test for the device family and the
primary IMDRF code of the signal over the current and the eight preceding quarters, across all markets and
seriousness levels (`stats_snapshot` in `backend/app/agents/tools.py`). The pipeline passes it to the correlation and
risk agents (`backend/app/services/pipeline.py`); if the snapshot fails, the deterministic part of the risk agent
computes the same cut again from Azure SQL (`backend/app/agents/mock.py`, also on the Foundry path). During the
assessment the pipeline has already written the signal, so the backend reads Azure SQL even with Fabric switched on
(`uncommitted_changes`), and the context includes the signal when it is countable. The check for a serious public
health threat counts a significant rise (p below 0.05) in a serious category as an open criterion, which holds the
2-day protective deadline until the medical reviewer decides; a missing test result counts as not met
(`backend/app/services/spht.py`, `backend/app/services/deadlines.py`, `backend/tests/test_spht_check.py`;
[ADR-007](ADR-007-deadline-clock.md)). The rate context is not an indicator of the PMS plan.

The semantic model reads views on the SQL analytics endpoint of the mirror with `directLakeBehavior: automatic`
(`model.tmdl`, `expressions.tmdl`). Direct Lake cannot read views, so these tables run in DirectQuery fallback and the
DAX measures are computed on demand against the current mirror ([ADR-005](ADR-005-fabric-onelake-extension.md), negative
consequences). The pilot ontology lies on 13 further views (`fabric/sql-endpoint/pms_ontology.sql`), and read grants
are set one by one on 12 objects ([Fabric add-on (profile F)](../pilot/fabric-add-on.md), §4).

A review of the data and identity architecture on 2026-11-26 rated this as redundant: three implementations of one
method, two semantic layers on two sets of views, and a freshness gate that exists only because Fabric delivers
figures that also lie in Azure SQL ([lessons learned](../pilot-target/lessons-learned.md);
[production change concept for data and identity](../production-architecture/data-and-identity-change-concept.md)).
It was decided on 2026-11-26 to compute the indicators once, in Gold. The pilot pauses its Fabric capacity
on a schedule (`infra/modules/fabric-schedule.bicep`); that is a cost measure of the pilot and plays no part in the
ratings below.

## Decision drivers

| ID | Driver | Origin |
|---|---|---|
| D1 | One definition and one computation of each indicator, taken from the versioned PMS plan; every consumer gets the same result | MDR Art. 88(1); Annex III Section 1(b); [ADR-005](ADR-005-fabric-onelake-extension.md) D1; production change concept D1 |
| D2 | A value that entered a decision can be reproduced for a past date | ISO 13485 §4.2.5; MDR Art. 10(8); [ADR-004](ADR-004-ledger-architecture.md); production change concept D3 |
| D3 | Stale data are never used silently; every value carries its data state | [ADR-005](ADR-005-fabric-onelake-extension.md) D5; production change concept D5 |
| D4 | No deadline waits for the metrics engine or is relaxed when it fails; a case continues when the engine fails | MDR Art. 87(3) to (7); [ADR-007](ADR-007-deadline-clock.md); production change concept D4 |
| D5 | Least privilege and private network paths; the blinded verifier gets no metrics | [ADR-005](ADR-005-fabric-onelake-extension.md) D6; [ADR-008](ADR-008-blinded-verifier.md); production change concept D6 |
| D6 | Proportionate effort: a method change is made in one place | [ADR-005](ADR-005-fabric-onelake-extension.md) D7; [Cost model](../pilot/installation/cost-model.md) |
| D7 | The computation is tested against an independent reference | ISO 13485 §4.1.6; [ADR-002](ADR-002-orchestration.md) |

## Considered options

1. **One metrics engine in Gold**: materialized metric tables in OneLake, computed once; the worker, the Data MCP, the
   semantic model, reports and the Data Agent read them; `stats.py` becomes the test oracle in CI (chosen)
2. **Status quo**: three computations in Python, T-SQL views and DAX measures, kept equal by tests, a live job and a
   measure, with a freshness gate and a fallback to Azure SQL
3. **Semantic model as the engine**: the DAX measures become binding, and the worker queries the model through the
   Execute Queries API of Power BI
4. **Python only, in the worker**: the worker computes every indicator with `stats.py` on Azure SQL and publishes the
   results to reports and agents; Fabric holds no statistics of its own

| Driver | 1 Gold engine | 2 Status quo | 3 Semantic model as engine | 4 Python in the worker |
|---|---|---|---|---|
| D1 One computation from the PMS plan | Strong | Partial | Partial | Partial |
| D2 Reproducible for a past date | Strong | Partial | Partial | Strong |
| D3 No silent stale data | Strong | Strong | Partial | Strong |
| D4 Deadlines and cases independent | Partial | Strong | Weak | Strong |
| D5 Least privilege, private paths | Partial | Partial | Weak | Partial |
| D6 One change place | Strong | Weak | Partial | Partial |
| D7 Tested against an independent reference | Strong | Partial | Partial | Partial |

Rating scale: **Strong** meets the driver as built. **Partial** meets it only with extra effort or workarounds.
**Weak** does not meet it. **Not permissible** conflicts with a legal obligation and excludes the option.

Notes on the ratings:

- **Option 1 is rated as designed, not as built.** Nothing of it exists in the pilot yet. Each Strong rating has to
  be confirmed by an acceptance criterion of the [pilot change plan](../pilot-target/change-plan-data-and-identity.md).
  D5 is Partial because two points are open: Direct Lake on OneLake from an analysis workspace that reads Gold
  through a shortcut while the Gold workspace uses workspace private links (O79), and OneLake security for the SQL
  analytics endpoint in user identity mode with managed identities as role members (O80).
- **Option 1, D2 Strong:** the case snapshot keeps the values with their hash and records the Delta version of the
  Gold table. The values themselves stay in the case file, because Delta time travel is bounded by the retention of
  the table.
- **Option 1, D4 Partial:** the deadline clock never reads Gold, and a failed materialization leaves the last values
  readable with their stamp. The rate criterion of the SPHT check and the trend evaluation, however, need Gold. If
  Gold cannot be read, a case has no rate context and no trend breach is detected, so a trend case and its deadline
  start later; and even a current Gold table holds the signal being assessed only after the next refresh. D4 holds
  only once the rule of decision point 6 and the emergency runbook are agreed and tested.
- **Option 2, D1 Partial:** one definition, three implementations; the rounding residual and the missing interval in
  T-SQL and DAX show the limit. **D2 Partial:** a breached indicator is stored with its numbers and its calculation
  source, but dashboard figures and DAX measures are computed on demand against the current mirror. **D3 Strong:**
  the freshness gate is built and tested; only two of its five reasons were shown live. **D5 Partial:** every read
  runs with the identity of the backend, so least privilege between agents lives in code. **D6 Weak:** a method
  change touches `stats.py`, the views, the DAX measures, the ontology rule and the tests; the review of 2026-11-22
  had to align denominator and rounding across all of them ([ADR-005](ADR-005-fabric-onelake-extension.md)).
  **D7 Partial:** the views are tested against `stats.py` on seed data; the DAX measures are compared with the views
  only inside the deployed model.
- **Option 3, D4 Weak:** the trend evaluation and the rate context of a case would depend on the semantic model and
  its capacity with every query, because no value is stored. Keeping cases moving would need a second engine as a
  fallback, which brings the redundancy back.
  **D5 Weak:** semantic models do not support workspace private links, and the Execute Queries API does not support
  service principals for models with row-level security (Microsoft Learn, see Sources). **D1, D2, D3, D6, D7
  Partial:** DAX would be the only engine, but the interval and the plan rules would have to be built in DAX; every
  value is computed on demand and carries no data state of its own; tests against `stats.py` need a deployed model.
- **Option 4, D1 Partial:** the Python computation stays the only one, but reports, PSUR tables and the Data Agent
  get only the cuts the worker publishes; anything else they compute again. **D5 Partial:** the worker holds the sum
  of all read rights. **D6 Partial:** each new question needs a new worker function and a release. **D7 Partial:**
  `stats.py` would be engine and reference at once; no independent implementation is tested against it.

## Decision

The indicators of the PMS plan are computed exactly once, in a materialized Gold layer in OneLake, with method,
threshold, alpha and baseline window taken from the versioned PMS plan. Every consumer reads the same metric tables.
The pilot keeps its three computations until the [pilot change plan](../pilot-target/change-plan-data-and-identity.md) is
carried out after publication (*open*).

1. **Metric tables in Gold.** `gold.kpi_trend_art88` holds per indicator and period the numerator, denominator, rate
   per 1,000 units implanted, confidence bounds, baseline, expected count, p-value, CUSUM, threshold, threshold
   result, method version and data state ([data contract](../../contracts/README.md), section `metrics`).
   Materialized lake views in Spark SQL compute it; where the logic does not fit SQL, a notebook does (O78). The rate
   context of a case is a Gold metric too, marked as exploratory; its table is open (`case_rate_context` in the
   contract).
2. **Every consumer reads the same tables.** The worker, including its trend evaluation and the rate context of a
   case, reads Gold through the SQL analytics endpoint of the private workspace, in user identity mode with OneLake
   security (O80); no case path computes a metric again at run time. The proof of concept of the Data MCP reads the
   same tables in stage 1, called by the worker. This record does not depend on the open decision whether agents use
   MCP servers directly or only through the worker. The medical verifier gets no metrics
   ([ADR-008](ADR-008-blinded-verifier.md)).
3. **The semantic model has no domain logic of its own.** It uses Direct Lake on OneLake without DirectQuery fallback,
   in an analysis workspace that reads Gold through a shortcut (O79). Its measures only sum numerators and
   denominators and display stored values, for reports, PSUR tables and the Data Agent of the business units. A cut
   that the PMS plan does not define is marked as exploratory: it is a hypothesis, not a trend finding under Art. 88.
4. **A data-state stamp replaces the freshness gate.** The materialization writes a stamp per Gold table version:
   source, last applied change of the source, materialization time, schema version and row count (proposed fields,
   *open*). The worker checks the stamp against the freshness contract and flags violations. A case snapshot records
   the contract version, the Gold table, its Delta version, the data state, the values and their SHA-256 hash.
   Mirroring and replication stay under monitoring.
5. **`stats.py` becomes the test oracle.** On fixed test data, Gold and `stats.py` must agree under one agreed
   rounding rule (O77). The live consistency job becomes a CI test; the runtime reconciliation goes.
6. **If Gold fails, nothing switches silently.** The case continues with a flagged data state. The deadline clock
   never reads Gold, the reporting deadlines of MDR Art. 87 never wait for it, and deadlines already set stay as they
   are ([ADR-007](ADR-007-deadline-clock.md)). A missing or stale metric never counts as a criterion that is not met
   or as a trend without a breach. Whether the rate criterion of the SPHT check then counts as open, with the 2-day
   protection until the medical reviewer decides, or only flags the case is *open*; RA and QA decide. An emergency
   computation with `stats.py` is allowed only according to a runbook, which does not exist yet (*open*), and is
   flagged as such. The runbook also sets how long a trend evaluation may wait for Gold.

**Exception DI13:** for the rate context of a case, see decision DI13 in section 12.25 of the
[production change concept](../production-architecture/data-and-identity-change-concept.md) and step 2 of the
[pilot change plan](../pilot-target/change-plan-data-and-identity.md).

What goes away with the change plan: the DAX rebuild of Poisson test, CUSUM and trend flag, the measure
`Consistency Deviations`, the statistics in the analytics views, the live consistency job, the freshness gate with
its circuit breaker, the mirror heartbeat, and the switches for the Fabric data paths.

Why: option 1 is the only option that is Strong on D1 and D6 at once. There is one computation and one place to
change it, and every consumer, including people who work with reports and the Data Agent, gets the same number.
Option 2 meets D3 and D4 too, but pays with three implementations and a runtime gate. Option 4 is stronger on D4,
because its computation runs on Azure SQL, which the case path needs anyway, but it shuts reports, PSUR tables and
the Data Agent out of every cut that the worker does not publish. Option 3 would put the binding number on an engine
without workspace private links. In option 1 the data state is part of the data (D3), the deadline clock stays free
of Fabric, and `stats.py` tests the engine as an independent implementation (D7). Its price is D4: until the rule of
point 6 and the emergency runbook are agreed, a Gold outage leaves the rate criterion of the SPHT check unevaluated
and delays the trend evaluation.

```mermaid
flowchart LR
  subgraph TODAY["Pilot today: three computations"]
    PY["stats.py<br/>binding, stats-1.0.0"]
    VIEWS["Analytics views<br/>same method in T-SQL"]
    DAX["Semantic model<br/>Poisson and CUSUM again in DAX"]
    KEEP["Kept equal by 27 tests,<br/>a live job and a measure"]
    GATE{"Freshness gate<br/>watermarks over 10 tables,<br/>circuit breaker"}
  end
  subgraph DECIDED["Decided: one computation in Gold"]
    PLAN[("Versioned PMS plan<br/>method, threshold, window")]
    GOLD[("Gold metric tables<br/>materialized, data-state stamp")]
    MCP["Data MCP proof of concept<br/>stage 1: the worker calls it"]
    WORKER["Case worker<br/>snapshot with Delta version and hash"]
    SEM["Semantic model<br/>Direct Lake on OneLake,<br/>sums and display only"]
    OUT["Reports, PSUR tables,<br/>Data Agent of the business units"]
    ORACLE["stats.py<br/>test oracle in CI"]
    VER["Medical verifier<br/>no metrics"]
  end
  VIEWS --> DAX
  PY --- KEEP
  VIEWS --- KEEP
  DAX --- KEEP
  GATE -->|"mirror current"| VIEWS
  GATE -->|"stale or down"| PY
  PLAN --> GOLD
  GOLD -->|"SQL analytics endpoint"| WORKER
  GOLD --> MCP --> WORKER
  GOLD -->|"shortcut"| SEM --> OUT
  ORACLE -.->|"same results under one rounding rule"| GOLD
  VER -.-x|"no access"| GOLD
  TODAY ==>|"pilot change plan,<br/>after publication"| DECIDED
```

*Source: [adr-one-metrics-engine.mmd](../diagrams/adr-one-metrics-engine.mmd).*

## Consequences

### Positive

- One number: the worker, the Data MCP, reports, PSUR tables and the Data Agent read the same value with the same
  data state.
- Five mechanisms go away: the DAX rebuild, the view statistics, the live job, the freshness gate and the data-path
  switches ([pilot change plan](../pilot-target/change-plan-data-and-identity.md)).
- The rounding residual becomes a test rule that CI checks, instead of a documented difference between runtimes.
- A failure is visible: a missing or stale metric table shows as a flagged data state, not as a silent switch to a
  second computation.
- A value that entered a decision can be reproduced from the case snapshot: values, hash, Delta version and contract
  version.
- A method change is made in one place and tested against `stats.py` before release.
- Direct Lake on OneLake reads materialized tables, so the semantic model no longer runs in DirectQuery fallback.

### Negative

- Fabric becomes a required part of the trend evaluation under Art. 88; [ADR-005](ADR-005-fabric-onelake-extension.md)
  made it optional. A Gold outage delays the trend evaluation and the rate context of a case until the data state is
  current again. The deadline clock and the deadlines already set are not affected, but the rate criterion of the
  SPHT check cannot be evaluated (rule open, decision point 6), and a trend case and its deadline start only when the
  breach is detected after Gold is back.
- Materialization adds delay: a metric is as old as the last refresh, not as current as a view on the mirror. The
  rate context of a case then lacks the signal being assessed, which the pilot includes because it reads Azure SQL
  during the assessment; how to account for it is open (pilot change plan, step 2). The refresh cadence per data
  product and the Direct Lake framing belong in the freshness contract (O78).
- The engine depends on the capacity and on materialized lake views. A Fabric blog post of 2026-03-18 announced
  materialized lake views as generally available, and Microsoft Learn lists them as generally available under
  September 2026 ([GA and preview status](../production-architecture/ga-preview-status.md), point 12). Views authored
  in PySpark are in preview and refresh fully only. Incremental refresh for updates and deletes is in preview and
  needs refresh hints. Whether the CUSUM path can be refreshed incrementally is open (O78).
- Direct Lake on OneLake has no DirectQuery fallback. On the F2 capacity of the pilot a table may have at most 1,000
  Parquet files, 1,000 row groups and 300 million rows; on an F64 capacity the limits are 5,000, 5,000 and
  1,500 million (Microsoft Learn). Beyond these guardrails a refresh fails, and the model cannot be queried until the
  tables are optimized. The Delta tables need regular maintenance.
- Changing the SQL analytics endpoint to user identity mode makes all SQL analytics endpoints of the workspace
  temporarily unavailable and cancels running and queued queries (Microsoft Learn). The switch needs a maintenance
  window.
- O77 to O80 are open: the rounding rule and method version, the materialization per metric table and its load,
  Direct Lake from the analysis workspace, and OneLake security with managed identities as role members. The
  emergency runbook and the rule for a rate criterion that cannot be evaluated do not exist yet.
- Decision item 2 of [ADR-005](ADR-005-fabric-onelake-extension.md) (one calculation basis with a fallback) and the
  "no notebooks, no lakehouses" part of its item 1 are superseded.
- Reports move from DAX statistics to stored values, and the trend results of the backend, including those in the
  trend report and the PSUR, and the rate context of each case move from `stats.py` on Azure SQL to Gold; their
  output must be checked against the current one (pilot change plan, steps 2 and 3).
- Until the change plan is carried out, the pilot runs with three computations; the published pilot does not show
  this decision.

## Evidence

| What it shows | Kind | Where | Date |
|---|---|---|---|
| Binding statistics: rate with Garwood interval, exact Poisson test, CUSUM with k = 0.5 and h = 4.0, method version `stats-1.0.0` | Code | `backend/app/stats.py` (`poisson_ci`, `rate_per_1000`, `poisson_exact_test`, `cusum`, `evaluate_indicator`) | 2026-11-19 |
| Interval, Poisson test and CUSUM alarm against known values | Test | `backend/tests/test_rules_stats_ledger.py::test_rate_ci_and_poisson`, `::test_cusum_alarm` | 2026-11-19; last changed 2026-11-25 |
| Second computation in T-SQL, with the documented rounding residual and the interval left to the consumer | Code | `fabric/sql-endpoint/pms_analytics.sql`, header | 2026-11-21; aligned 2026-11-22 |
| Third computation in DAX and the consistency measure; model on views with `directLakeBehavior: automatic` | Code | `fabric/semantic-model/PmsAnalytics.SemanticModel/definition/` (`tables/indicator_series.tmdl`, `tables/indicator_cusum.tmdl`, `tables/indicator.tmdl`, `model.tmdl`, `expressions.tmdl`) | 2026-11-21; amended 2026-11-23 |
| Freshness gate: watermarks over 10 tables, circuit breaker of 60 seconds, five fallback reasons; heartbeat for the freshness display, off by default, interval of 300 seconds in the pilot (decision of 2026-11-23) | Code, setup guide | `backend/app/fabric_analytics.py`, `backend/app/jobs/mirror_heartbeat.py`, `fabric/README.md` (setup sequence, step 5), `docs/pilot/installation/README.md` (F4) | 2026-11-21 to 2026-11-23 |
| Rate context of a case computed with `stats.py` at run time, and again from Azure SQL by the risk agent if the snapshot fails; during the assessment the backend reads Azure SQL (`uncommitted_changes`) | Code | `backend/app/agents/tools.py` (`stats_snapshot`, `event_series`), `backend/app/agents/mock.py`, `backend/app/services/pipeline.py`, `backend/app/fabric_analytics.py` (`call`) | 2026-11-21 to 2026-11-22 |
| Rate criterion of the SPHT check: a significant rise in a serious category is an open criterion that holds the 2-day protective deadline; a missing test result counts as not met | Code, test | `backend/app/services/spht.py` (`_rate_signal`), `backend/app/services/deadlines.py` (`protection_target`), `backend/tests/test_spht_check.py` | 2026-11-23; last changed 2026-11-25 |
| Views and fallback kept equal with `stats.py` on seed data | Test | `backend/tests/test_fabric_consistency.py` (27 tests) | 2026-11-21; last changed 2026-11-25 |
| Live comparison of Fabric and Azure SQL figures | Code | `backend/app/jobs/fabric_consistency.py` | 2026-11-21 to 2026-11-22 |
| `fabric_error`, `circuit_open` and `fabric` measured; 0 deviations across 6 indicators and 5 KPI groups; `uncommitted_changes`, `freshness_unknown` and `mirror_stale` not shown | Measurement (measured) | [Test results §5.2](../evaluation/test-results.md#52-analytics-path-on-the-deployed-pilot) | 2026-11-24 |
| One calculation basis as target; read grants on 12 objects | Design document | [Fabric add-on (profile F)](../pilot/fabric-add-on.md), §2 and §4 | 2026-11-25 (English version) |
| Scheduled pause of the Fabric capacity, a cost measure | Infrastructure code | `infra/modules/fabric-schedule.bicep` | 2026-11-23 to 2026-11-24 |
| Metric definitions, Gold metric table, data-state stamp and snapshot fields as a contract, checked against `stats.py` and the backend | Design document, test | [Data contract](../../contracts/README.md), `backend/tests/test_data_contract.py` | 2026-11-26 |

## Revisit when

- No rounding rule can be agreed, or Gold and `stats.py` deviate on the test data (O77).
- A metric, for example the CUSUM path, cannot be materialized with an acceptable refresh time or capacity load (O78).
- Direct Lake on OneLake from the analysis workspace, or OneLake security in user identity mode with managed
  identities as role members, does not work (O79, O80).
- The PMS plan adds a method that cannot be computed deterministically in Gold.
- A metric table violates its freshness contract repeatedly.
- A Gold outage delays a trend evaluation beyond what the emergency runbook allows, or RA and QA cannot agree on a
  rule for a rate criterion that cannot be evaluated (decision point 6).
- The review of Fabric IQ is positive and agents are to read metrics through the ontology (O85).
- An auditor asks to reproduce a metric for a past date beyond the Delta retention.

## Sources

- Regulation (EU) 2017/745 on medical devices (MDR), consolidated version of 10 January 2025, Art. 10(8),
  Art. 15(3), Art. 86(1), Art. 87, Art. 88(1) and Annex III Section 1(b).
  <https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110>. Retrieved 2026-11-26.
- ISO 13485:2016, clauses 4.1.6 and 4.2.5, cited by number with own paraphrase.
- What's new in Microsoft Fabric, Microsoft Learn, page dated 2026-11-16.
  <https://learn.microsoft.com/en-us/fabric/fundamentals/whats-new>. Retrieved 2026-11-26.
- Overview of materialized lake views, Microsoft Learn, page dated 2026-09-30.
  <https://learn.microsoft.com/en-us/fabric/data-engineering/materialized-lake-views/overview-materialized-lake-view>.
  Retrieved 2026-11-26.
- Refresh materialized lake views in a lakehouse, Microsoft Learn, page dated 2026-11-05.
  <https://learn.microsoft.com/en-us/fabric/data-engineering/materialized-lake-views/refresh-materialized-lake-view>.
  Retrieved 2026-11-26.
- Enable optimal refresh for deletes and updates in materialized lake views (preview), Microsoft Learn, page dated
  2026-10-15.
  <https://learn.microsoft.com/en-us/fabric/data-engineering/materialized-lake-views/optimal-refresh-handling-deletes-updates>.
  Retrieved 2026-11-26.
- Direct Lake overview, Microsoft Learn, page dated 2026-09-02.
  <https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview>. Retrieved 2026-11-26.
- How Direct Lake works, Microsoft Learn, page dated 2025-09-22.
  <https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-how-it-works>. Retrieved 2026-11-26.
- OneLake security for SQL analytics endpoints, Microsoft Learn, page dated 2026-07-22.
  <https://learn.microsoft.com/en-us/fabric/onelake/security/sql-analytics-endpoint-onelake-security>.
  Retrieved 2026-11-26.
- Supported scenarios for workspace private links, Microsoft Learn, page dated 2026-10-13.
  <https://learn.microsoft.com/en-us/fabric/security/security-workspace-level-private-links-support>.
  Retrieved 2026-11-26.
- Datasets – Execute Queries, Power BI REST API, Microsoft Learn, page updated 2026-09-15.
  <https://learn.microsoft.com/en-us/rest/api/power-bi/datasets/execute-queries>. Retrieved 2026-11-26.

## Related

- [Decision index](README.md)
- [ADR-005: Fabric and OneLake extension](ADR-005-fabric-onelake-extension.md) (partly superseded),
  [ADR-004: Ledger](ADR-004-ledger-architecture.md), [ADR-007: Deadline clock](ADR-007-deadline-clock.md),
  [ADR-008: Blinded verifier](ADR-008-blinded-verifier.md)
- [Pilot change plan for data and identity](../pilot-target/change-plan-data-and-identity.md),
  [Data contract](../../contracts/README.md), [Lessons learned](../pilot-target/lessons-learned.md)
- [Production change concept for data and identity](../production-architecture/data-and-identity-change-concept.md)
- [Fabric add-on (profile F)](../pilot/fabric-add-on.md),
  [Test results](../evaluation/test-results.md)
