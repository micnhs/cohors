# ADR-005: Fabric and OneLake as the extension layer for external systems

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

## What this page answers

- Why does Cohors mirror its post-market surveillance (PMS) data into Microsoft Fabric and OneLake and dock external
  systems such as product lifecycle management (PLM) and enterprise resource planning (ERP) there, instead of wiring
  each system into the backend?
- Why do the PMS core, its deadlines, decisions and ledger, keep running without Fabric?
- Which risks remain: preview features, data freshness and open measurements?
- What is planned next, and what became of the planned complete switch to Fabric only (rejected by
  [ADR-013](ADR-013-azure-sql-as-production-system-of-record.md))?

**PMS link.** Process steps: signal correlation, risk assessment, trend reporting and periodic reports. The
manufacturer uses PMS data to detect and report trends (MDR Art. 83(3)(h)) and to identify the need for preventive,
corrective or field safety corrective action (FSCA) (Art. 83(3)(e)). A statistically significant increase in the
frequency or severity of non-serious incidents or expected undesirable side-effects must be reported, and the PMS
plan specifies the method and the observation period (Art. 88(1)). The PMS plan also defines indicators and threshold
values for the continuous reassessment of the benefit-risk analysis (Annex III Section 1(b)). Root-cause hypotheses
need context on what changed in design, process and supply chain, which lives in PLM and ERP systems. Records that
enter a decision stay controlled and retrievable (ISO 13485 §4.2.5, paraphrased). Accountable roles: regulatory
affairs (RA) and the person responsible for regulatory compliance (PRRC) decide; the correlation and risk agents
prepare.
See [Post-market surveillance](../case-study/README.md).

| Field | Value |
|---|---|
| Status | Accepted; decision item 2 (one calculation basis with a fallback) and the "no notebooks, no lakehouses" part of item 1 superseded by [ADR-012](ADR-012-one-metrics-engine-in-gold.md) (decided 2026-11-26, not implemented, *open*); partly superseded by [ADR-013](ADR-013-azure-sql-as-production-system-of-record.md) (decided 2026-11-27): the planned complete switch to Fabric only is rejected |
| Phase | Pilot (as built); status in the pilot target and production: [phase register](phase-register.md) |
| Decided | not recorded |
| Implemented | 2026-11-21 (Fabric analytics layer with SQL fallback) |
| Last amended | 2026-11-27 (the planned complete switch to Fabric only rejected by [ADR-013](ADR-013-azure-sql-as-production-system-of-record.md)). Earlier amendments: 2026-11-24 (activation stops before the data-agent stage because the service-principal test of the same day failed, observed; a complete switch to Fabric only is planned); 2026-11-23 (extension stage for PLM and ERP; gated activation) |
| Priority | Must |
| Decision owner | Project owner |

## Context

Cohors keeps cases, signals, decisions, deadlines and reports in Azure SQL and protects the evidence with ledger
tables ([ADR-004](ADR-004-ledger-architecture.md)). The correlation and risk agents, the trend evaluation and the
dashboards need statistics over these data: event rates per 1,000 units, an eight-quarter baseline, a Poisson test and
a cumulative sum (CUSUM) per PMS-plan indicator. When an indicator breaches its threshold, the trend evaluation stores a
trend signal with the observed numbers and opens a trend case.

What the agents cannot see is what changed in design, process and supply chain of a lot. Without that, a root-cause
hypothesis such as a fracture after a process deviation stays without technical evidence
([Fabric access layer extension stage](../extensions/plm-erp-access-layer.md), §1). The decision
owner framed the topic as Fabric and OneLake as the connection point for external systems, built as an extension.

The decision took shape in five steps:

1. **2026-11-21.** Behind a feature flag, Fabric becomes the single calculation basis: continuous mirroring
   of Azure SQL into OneLake through a virtual network data gateway, analytics views, a Direct Lake semantic model, a
   data agent, one audited analytics tool for the correlation and risk agents, and a fallback to Azure SQL.
2. **2026-11-21.** Mirror only. Notebooks and lakehouses are removed, by decision of the decision owner. The
   ledger history is not exported; it stays as audit evidence in Azure SQL. During a mirroring outage the backend
   computes on Azure SQL, while dashboards and the data agent show the last mirrored state.
3. **2026-11-22.** An architecture review aligned the denominator and the rounding across backend, views,
   ontology and semantic model and added a freshness gate.
4. **2026-11-23.** An extension stage adds a simulated PLM source and an ERP sketch; activation runs through gates.
5. **2026-11-24.** The service-principal test of the data-agent stage fails, so the activation stops before that
   stage (observed). The decision owner plans a complete switch to Fabric only as future development. On 2026-11-27,
   [ADR-013](ADR-013-azure-sql-as-production-system-of-record.md) rejected this switch.

## Decision drivers

| ID | Driver | Origin |
|---|---|---|
| D1 | One calculation basis: agents, dashboards, trend reports and periodic reports use the same definition of each indicator | MDR Art. 88(1); Annex III Section 1(b) |
| D2 | PLM, ERP and further sources can be added without changing the case core for each source | Decision owner's requirement; extension stage §1 |
| D3 | Azure SQL stays the system of record; evidence that enters a decision is stored there and can be reproduced later | ISO 13485 §4.2.5; MDR Art. 10(8); [ADR-004](ADR-004-ledger-architecture.md) |
| D4 | No deadline and no case step depends on an optional component | MDR Art. 87; [ADR-007](ADR-007-deadline-clock.md) |
| D5 | Stale data are never used silently; every result states where it was computed | Extension stage, principle P2 and §10 |
| D6 | Least privilege: only agents that need statistics or PLM context get them; the blinded verifier gets none; PLM delivers metadata and references, no design files or document contents | [ADR-008](ADR-008-blinded-verifier.md); extension stage P3 and P6 |
| D7 | Operating effort and cost proportionate to a pilot | Pilot scope; [Cost model](../pilot/installation/cost-model.md) |

## Considered options

1. **Fabric and OneLake as an optional, read-only access layer**: mirrored copies, shared analytics views, fallback to
   Azure SQL (chosen)
2. **Fabric as the system of record**: case state, decisions and deadlines live in a Fabric warehouse or lakehouse
3. **Point-to-point integration**: the backend connects to each PLM, ERP or other system through its own interface and
   pulls data at case time
4. **Another analytics platform outside Fabric**, for example Azure Databricks or Azure Data Explorer, fed by own
   pipelines
5. **SQL views only**: all statistics in Azure SQL; external data are loaded into the operational database when needed

| Driver | 1 Fabric access layer | 2 Fabric as record | 3 Point to point | 4 Other platform | 5 SQL views only |
|---|---|---|---|---|---|
| D1 One calculation basis | Strong | Strong | Partial | Strong | Strong |
| D2 New sources without core change | Strong | Strong | Weak | Partial | Weak |
| D3 Record in SQL, reproducible evidence | Partial | Weak | Partial | Partial | Strong |
| D4 Deadlines independent | Strong | Weak | Strong | Strong | Strong |
| D5 No silent stale data | Partial | Strong | Partial | Partial | Strong |
| D6 Least privilege, protection of design data | Strong | Partial | Weak | Partial | Partial |
| D7 Effort and cost | Partial | Weak | Weak | Weak | Strong |

Rating scale: **Strong** meets the driver as built. **Partial** meets it only with extra effort or workarounds.
**Weak** does not meet it. **Not permissible** conflicts with a legal obligation and excludes the option.

Notes on the ratings:

- **Option 1, D3 Partial:** for the PMS core the record stays in Azure SQL, and a breached indicator is stored with its
  numbers and its calculation source. For PLM evidence, the snapshot in Azure SQL (source, object, revision, source
  change time, retrieval time, hash) is planned for phase 2 of the PLM extension; its schema is still open. Until then PLM context is usable
  only by hand through the data agent, not in case decisions.
- **Option 1, D5 Partial:** the freshness gate for the mirrored PMS data is built; the freshness contracts for PLM
  and ERP exist only as proposals in the extension stage.
- **Option 1, D7 Partial:** Fabric is a second platform next to Azure SQL, with a capacity, a gateway and mirrored
  items to operate, and the capacity is charged while it runs, whether or not anyone queries it
  ([cost model](../pilot/installation/cost-model.md)). It is an optional add-on, off by default in the infrastructure code
  (`infra/main.bicep`, `infra/fabric-addon.bicep`), so the core runs without this effort and cost.
- **Option 2** gives one store for calculation and record (D1, D2, D5 Strong). Its other ratings describe the state as
  built. The record and its ledger protection exist on Azure SQL only ([ADR-004](ADR-004-ledger-architecture.md))
  (D3 Weak). The deadline clock and the deadline watch run on Azure SQL ([ADR-007](ADR-007-deadline-clock.md)), and
  nothing built yet keeps deadlines in Fabric independent of the capacity, which Fabric throttles when operations use
  more than the capacity size allows (capacity throttling, Microsoft Learn, see Sources) (D4 Weak). Getting there
  means rebuilding persistence, ledger protection and deadline watch (D7 Weak). A complete switch to option 2 was
  planned, with these points as its prerequisites ([Planned: Fabric only](#planned-fabric-only)); on 2026-11-27,
  [ADR-013](ADR-013-azure-sql-as-production-system-of-record.md) rejected it.
- **Option 3** avoids a second platform but needs one connector, one set of credentials and one data mapping per
  source system and version. The backend would hold credentials for every source (D2, D6, D7 Weak), and every live
  lookup would still need a snapshot to be reproducible (D3 Partial). External data would stay outside the shared
  calculation (D1 Partial).
- **Option 4** can compute the same statistics, but each source needs its own ingestion pipeline instead of the
  mirroring patterns Fabric offers for databases and for partner or own exporters (D2 Partial), and it adds a second
  data platform next to the reporting layer (D7 Weak).
  The decision owner preferred Fabric as Microsoft's own software-as-a-service data platform. The decisive reason was
  that OneLake shortcuts can connect external sources to OneLake without copying their data (decision owner's
  rationale, given on 2026-11-24; OneLake shortcuts, Microsoft Learn, see Sources). The pilot itself mirrors and does
  not use shortcuts yet; the extension concept names them for PLM or ERP data that already lie in a data lake
  ([extension concept](../extensions/plm-erp-access-layer.md)). The repository records no
  comparison with Azure Databricks or Azure Data Explorer; the ratings of option 4 are expectations.
- **Option 5** is not hypothetical: it is the fallback path, and a test simulates a capacity outage and checks that
  every value then comes from Azure SQL. Its weakness is D2. External sources would have to be copied into the
  operational database that also carries the audit chain, mixing third-party copies, design data and records in one
  store.

## Decision

Cohors uses Microsoft Fabric and OneLake as an optional, read-only analytical access layer and as the docking point
for external systems. Azure SQL stays the operational system and the system of record. A complete switch to Fabric
only was planned as future development ([Planned: Fabric only](#planned-fabric-only)); on 2026-11-27,
[ADR-013](ADR-013-azure-sql-as-production-system-of-record.md) rejected it, so Azure SQL stays the system of record in
production as well.

1. **Mirror only.** Azure SQL is mirrored continuously into OneLake through a virtual network data gateway, without
   opening the database to public access (`infra/modules/network.bicep`;
   [agent overview](../pilot/agents.md), section 1.3). There are no notebooks, no
   lakehouses and no copy of the ledger history.
2. **One calculation basis with a fallback.** Analytics views compute the indicator statistics; the same definitions
   exist on Azure SQL. With `FABRIC_ANALYTICS_ENABLED` on, the backend reads Fabric only when the mirror is provably
   current (row and change watermarks) and no recent error has opened the circuit breaker.
   Otherwise it recomputes on Azure SQL and marks the result `calc_source = sql_fallback` with a reason such as
   `mirror_stale`. With the flag off, every value comes from Azure SQL. The optional mirror heartbeat plays no part
   in this; it only feeds the freshness display of dashboards and the data agent.
3. **Who may read.** Only the correlation and risk agents query analytics, through one audited backend tool. The
   medical verifier has no statistics or history tools ([ADR-008](ADR-008-blinded-verifier.md)). Dashboards, the
   ontology and the data agent serve people with the last mirrored state.
4. **Deadlines stay on Azure SQL.** The deadline watch reads Azure SQL only, also while Fabric is unavailable or the
   mirror is stale ([ADR-007](ADR-007-deadline-clock.md)).
5. **Extension stage: PLM first, ERP later.** A synthetic generator writes parts, revisions, bills of material, change
   orders with effectivity and verification references into an open-mirroring landing zone; every row is marked as
   synthetic, and the upload refuses unmarked data. ERP is only sketched. Planned for phase 2 of the PLM extension: a freshness contract per
   source, without a fallback for PLM (the agents then receive "PLM context not available" with the date of the last
   good state), and a snapshot in Azure SQL for every piece of PLM or ERP evidence that enters a case decision. PLM
   hits are hints, not proof; assessment and decision stay with the medical reviewer, RA and the PRRC.
6. **Gated activation.** The setup prints the activation steps in stages: identifiers first, analytics only after the
   application identity can read the SQL endpoint, the data agent only after its ontology context is confirmed and a
   service-principal test passes. That test failed on 2026-11-24 (observed, see the negative consequences), so the
   activation stops before the data-agent stage. The core does not use the data agent; the backend's analytics tool
   reads the analytics views through the SQL endpoint (item 2).

Why: option 5 is the strongest for the core, and it stays in place as the fallback. Driver D2 tips the balance.
Fabric offers mirroring for databases and an open landing zone for partner or own exporters, plus a semantic layer
with ontology and data agent, so PLM and ERP become additional mirrored items rather than new code paths in the core.
Because Fabric is optional, the core keeps its legal properties (D3, D4) when Fabric is unavailable, the mirror is
stale or the feature flag is off. Option 2 has not been built for reasons of time; the switch to it was planned (see
below) and was rejected by [ADR-013](ADR-013-azure-sql-as-production-system-of-record.md) on 2026-11-27.

```mermaid
flowchart LR
  subgraph CORE["PMS core: system of record, always on"]
    SQL[("Azure SQL<br/>cases, decisions, deadlines,<br/>ledger tables")]
    DW["Deadline watch<br/>reads Azure SQL only"]
    GATE{"Freshness gate and<br/>circuit breaker"}
    FB["SQL fallback<br/>calc_source = sql_fallback"]
    SNAP[("Evidence snapshot in SQL<br/>planned, PLM extension phase 2")]
  end
  subgraph FAB["Fabric and OneLake: optional, read-only"]
    MIR[("Mirrored PMS data")]
    VIEWS["Analytics views<br/>rate per 1,000 units, baseline,<br/>Poisson test, CUSUM"]
    SEM["Semantic model, ontology,<br/>data agent"]
    PLM[("PLM mirror<br/>synthetic data")]
    ERP[("ERP<br/>sketch only")]
  end
  AG["Correlation and risk agents<br/>one audited analytics tool"]
  VER["Medical verifier<br/>no statistics or history tools"]
  HUM["People: dashboards<br/>and data agent"]
  SQL -- "continuous mirroring<br/>through a private gateway" --> MIR
  MIR --> VIEWS
  PLM --> VIEWS
  ERP -.-> VIEWS
  VIEWS --> SEM --> HUM
  AG --> GATE
  GATE -- "mirror provably current" --> VIEWS
  GATE -- "stale or down" --> FB --> SQL
  VIEWS -. "PLM evidence used in a decision" .-> SNAP
  SQL --> DW
  VER -. "no access" .-x GATE
```

*Source: [adr-fabric-extension.mmd](../diagrams/adr-fabric-extension.mmd).*

### Planned: Fabric only

**Rejected on 2026-11-27.** [ADR-013](ADR-013-azure-sql-as-production-system-of-record.md) keeps Azure SQL as the
system of record in production and uses Fabric for analysis. The
[production architecture concept](../production-architecture/README.md) had answered the three points below for a
Fabric-only variant before the variant with Azure SQL was chosen; these answers are archived with the
[rejected design variant](../rejected-designs/fabric-only/variant-b-fabric-only.md#73-answers-to-adr-005-planned-fabric-only).
The rest of this section records the plan as of 2026-11-24.

A complete switch to Fabric only, option 2, is planned as future development. For reasons of time it has not been
implemented yet (decision owner, 2026-11-24). The decision above and the ratings of option 2 describe the state as
built. Before the switch, three points are decided anew:

1. **Record and ledger.** Where the system of record and its tamper evidence live, and how the protection chosen in
   [ADR-004](ADR-004-ledger-architecture.md) carries over.
2. **Deadline clock.** Where the deadline clock and the deadline watch of [ADR-007](ADR-007-deadline-clock.md) run.
3. **Deadlines independent of capacity throttling.** How deadlines and their alerts stay on time while the capacity
   is throttled.

## Consequences

### Positive

- A new source becomes one more mirrored item with its own views; case core, deadlines and ledger stay unchanged.
- Agents, dashboards, trend reports and the data agent use one definition of each indicator, and every result shows
  where it was computed.
- The core keeps working when Fabric is unavailable, when the mirror is stale and when the feature flag is off; tests
  cover all three paths.
- The evidence stays in one audited place ([ADR-004](ADR-004-ledger-architecture.md)).

### Negative

- Two calculation paths must stay identical. A change to a metric touches the backend, the SQL views, the ontology rule
  and the semantic model; the review of 2026-11-22 had to align denominator and rounding across all four.
- Only the backend has a fallback. During a mirroring outage, dashboards and the data agent show the last mirrored
  state and its date ([Fabric README](../../fabric/README.md)).
- Whether the smallest capacity size carries the PLM queries is open (measurement M5 of the extension stage).
- The ontology is a preview feature (Microsoft Learn, page dated 2026-10-16). The data agent is generally available
  according to Microsoft Learn (page dated 2026-05-11). Service-principal authentication for the data agent is in
  preview (Microsoft Learn, page dated 2026-05-12).
- The backend cannot use the data agent. In the service-principal test of 2026-11-24, 12:13 UTC (observed), the
  application identity received an app-only token for both scopes tried, but the data-agent item and the Assistants
  call answered 401 "User is not authorized", and the MCP calls initialize and tools/list answered with the JSON-RPC
  error -32600. The controls passed: semantic model and mirrored database were readable, the query on a SQL view
  succeeded, and the ontology schema was refused, as intended. According to Microsoft Learn a service principal that
  calls a data agent needs a workspace role, Member or Contributor (page dated 2026-05-12). A workspace role grants
  access to the workspace as a whole, the unit that Fabric secures independently (Microsoft Learn, page dated
  2026-04-24), so a role in the pilot workspace would also open the ontology to the application identity. A separate
  workspace for the data agent is an option after 2026-11-25.
- Direct Lake cannot read views directly, so the view tables of the semantic model and of the ontology run in
  DirectQuery fallback; the design of the Fabric add-on (profile F) rates this as uncritical for the pilot.
- PLM context does not yet reach case decisions. Evidence snapshot and freshness contracts are planned for phase 2 of the PLM extension;
  the real PLM system and its connection path are open. No end-to-end run with a real PLM exists.
- Mirroring adds a network path through a gateway subnet whose policy-attached network security group every
  deployment must keep (`infra/modules/network.bicep`, `infra/fabric-addon.bicep`).
- ERP data can contain personal data; the column selection under data protection law is still open.

## Evidence

| What it shows | Kind | Where | Date |
|---|---|---|---|
| Fabric as single calculation basis behind a flag, SQL fallback, audited analytics tool, consistency tests and live consistency job | Code | `backend/app/fabric_analytics.py`, `backend/app/agents/fabric_retrieval.py` | 2026-11-21 |
| Mirror only; ledger history stays in Azure SQL; behaviour during a mirroring outage | Code, document | `backend/app/fabric_analytics.py`; [Fabric README](../../fabric/README.md) | 2026-11-21 |
| One denominator and rounding across backend, views, ontology and semantic model; freshness gate | Code | `backend/app/fabric_analytics.py`, `fabric/sql-endpoint/`, `fabric/ontology/`, `fabric/semantic-model/` | 2026-11-22 |
| Extension stage with PLM simulation and ERP sketch | Document | [Extension stage](../extensions/plm-erp-access-layer.md) | 2026-11-23 |
| Fabric is an optional add-on: the capacity is off by default in the infrastructure code, and a separate template adds the Fabric prerequisites to a running environment | Infrastructure code | `infra/main.bicep`, `infra/main.parameters.json`, `infra/fabric-addon.bicep` | 2026-11-21; add-on template 2026-11-23 |
| Gated activation of analytics and data agent | Code | `fabric/scripts/setup_fabric.py` | 2026-11-23 |
| Service-principal test of the data-agent stage: token issued; data-agent item and Assistants call 401; MCP initialize and tools/list JSON-RPC error -32600; semantic model, mirrored database and SQL view readable; ontology schema refused (observed) | Test run | Pilot environment, not recorded in the repository | 2026-11-24, 12:13 UTC |
| A complete switch to Fabric only (option 2) is planned as future development and has not been implemented yet for reasons of time | Decision owner's statement | Review comment on this page | 2026-11-24 |
| The planned complete switch to Fabric only is rejected; Azure SQL stays the system of record in production, and Fabric serves analysis | Decision record | [ADR-013](ADR-013-azure-sql-as-production-system-of-record.md) | 2026-11-27 |
| Trend evaluation reads Fabric only when the mirror is current, otherwise Azure SQL with a reason | Code | `backend/app/services/trend.py`, `backend/app/fabric_analytics.py` | 2026-11-22 |
| Fabric is the analytical layer, not the operational one; the case assessment works without Fabric because every number for a case comes from Azure SQL and the statistics code; the semantic model gives one KPI definition for report and agent | Design document | [Agent overview](../pilot/agents.md), section 3.5 | 2026-11-23 |
| Fallback when Fabric is down; every value from Azure SQL during a capacity outage; stale mirror served from Azure SQL until caught up | Test | `backend/tests/test_fabric_consistency.py` (27 tests), among them `test_fallback_to_sql_when_fabric_down`, `test_capacity_outage_every_value_from_sql_fallback`, `test_stale_mirror_served_from_sql_until_caught_up` | 2026-11-21 |
| The verifier is denied history and statistics tools | Test | `backend/tests/test_agent_isolation.py::test_restricted_tools_deny_history_and_statistics_for_verifier` | 2026-11-23 |
| Consistency and isolation tests: 34 of 34 passed in a local run (measured) | Test run | `backend/tests/test_fabric_consistency.py`, `backend/tests/test_agent_isolation.py` | 2026-11-24 |
| Integrity of the synthetic PLM data: 16 of 16 passed in a local run (measured) | Test run | `extensions/plm/tests` | 2026-11-23 |

## Revisit when

- [ADR-013](ADR-013-azure-sql-as-production-system-of-record.md) is revisited because Microsoft Learn lists ledger
  tables as supported in SQL database in Fabric or the failover capabilities of SQL database in Fabric improve for
  this scenario. Until then, the switch to Fabric only stays rejected ([Planned: Fabric only](#planned-fabric-only)).
- The measurements of phase 2 of the PLM extension are done: capacity load with PLM queries, data-agent answers, verifier isolation. Then
  decide the capacity size.
- A real PLM or ERP system and its connection path are chosen, or the data protection review of ERP columns is done.
- The ontology leaves preview, or a change in a preview feature breaks the ontology or the data agent.
- A service-principal test of the data agent passes without opening the ontology, for example in a separate
  workspace for the data agent, or service-principal authentication for the data agent leaves preview.
- The fallback becomes the rule, for example frequent `mirror_stale`.
- The cost model shows that the capacity costs more than the shared layer is worth in the pilot.
- An auditor asks to reproduce a trend calculation or a PLM-based hypothesis for a past date.

## Sources

- Regulation (EU) 2017/745 on medical devices (MDR), consolidated version of 10 January 2025, Art. 10(8), Art. 83(3),
  Art. 87, Art. 88(1) and Annex III Section 1(b).
  <https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110>. Retrieved 2026-11-23.
- ISO 13485:2016, clause 4.2.5, cited by number with own paraphrase.
- Microsoft Fabric mirrored databases from Azure SQL Database, Microsoft Learn, page dated 2026-10-08.
  <https://learn.microsoft.com/en-us/fabric/mirroring/azure-sql-database>. Retrieved 2026-11-23.
- Open mirroring, Microsoft Learn, page dated 2025-07-02.
  <https://learn.microsoft.com/en-us/fabric/mirroring/open-mirroring>. Retrieved 2026-11-23.
- Unify data sources with OneLake shortcuts, Microsoft Learn, page dated 2026-11-05.
  <https://learn.microsoft.com/en-us/fabric/onelake/onelake-shortcuts>. Retrieved 2026-11-24.
- What is ontology (preview)?, Microsoft Learn, page dated 2026-10-16.
  <https://learn.microsoft.com/en-us/fabric/iq/ontology/overview>. Retrieved 2026-11-23.
- Fabric data agent creation, Microsoft Learn, page dated 2026-05-11.
  <https://learn.microsoft.com/en-us/fabric/data-science/concept-data-agent>. Retrieved 2026-11-23.
- Use service principal authentication with Fabric data agent (preview), Microsoft Learn, page dated 2026-05-12.
  <https://learn.microsoft.com/en-us/fabric/data-science/data-agent-service-principal>. Retrieved 2026-11-24.
- Roles in workspaces in Microsoft Fabric, Microsoft Learn, page dated 2026-04-24.
  <https://learn.microsoft.com/en-us/fabric/fundamentals/roles-workspaces>. Retrieved 2026-11-24.
- Understand capacity throttling and smoothing, Microsoft Learn, page dated 2026-08-14.
  <https://learn.microsoft.com/en-us/fabric/enterprise/throttling>. Retrieved 2026-11-24.

## Related

- [Decision index](README.md)
- [ADR-004: Ledger](ADR-004-ledger-architecture.md), [ADR-007: Deadline clock](ADR-007-deadline-clock.md),
  [ADR-008: Blinded verifier](ADR-008-blinded-verifier.md),
  [ADR-013: Azure SQL as production system of record](ADR-013-azure-sql-as-production-system-of-record.md)
- [System overview](../pilot/architecture/system-overview.md), [Cost model](../pilot/installation/cost-model.md)
- [Fabric as a shared access layer for PLM and ERP](../extensions/plm-erp-access-layer.md),
  [Fabric add-on (profile F)](../pilot/fabric-add-on.md)
