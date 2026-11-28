# Data contract

## What this page answers

- What the data contract [`cohors-data-contract.yaml`](cohors-data-contract.yaml) describes, and where it comes from.
- How trust tiers T0 to T2 work per field, and how the contract changes.
- What checks the contract today, and what is still open.

The data contract is one versioned description of the data that the worker, the planned Data MCP, the semantic model and the agents may use. It applies the decision that the ontology is first a contract in the repository and not a runtime service (production change concept, decision items DI2, DI3, DI5 and DI6). It is derived from the pilot ontology and does not replace the system of record. The pilot ontology stays as it is; whether it is removed or regenerated from the contract on Gold is decided with the review of Fabric IQ (O85), see the [pilot change plan](../docs/pilot-target/change-plan-data-and-identity.md).

> [!IMPORTANT]
> **Status: draft, version 1.0.2 of 2026-11-28.** Nothing reads the contract at runtime in the pilot. Trust tiers, data owners and the six target entities are proposals until open items O81 (tool contract and sign-off of the contract) and O84 (trust tier per field) are closed. Open items O77 to O88 and O106, and decision items DI1 to DI8 and DI13, are defined in the [production change concept](../docs/production-architecture/data-and-identity-change-concept.md). Cases, people, the manufacturer and its products in the data are fictional.

## Structure

| Key | Holds |
|---|---|
| `contract` | Name, version, status, decision owner, change control, derived artifacts, sources |
| `trust_tiers` | Tiers T0, T1 and T2 with definition, check and action on a hit; default T2 |
| `systems` | System of record, PLM, ERP, QMS, LIMS, IMDRF catalogue and EUDAMED, each marked `pilot` or `target` |
| `gold` | Target Gold layer: materialization, semantic model, access, data-state stamp, snapshot fields, Gold tables |
| `entities` | 18 entities: 11 from the pilot ontology, exposure from the system of record, 6 target entities from PLM, ERP, QMS and LIMS. Each has a key, keys across system boundaries, a proposed data owner, synonyms and typed fields with a trust tier |
| `relationships` | 26 relationships: the 15 of the pilot ontology, 2 more pilot relationships, 8 target relationships and 1 derived relationship |
| `dimensions` | IMDRF hierarchy, quarter, market, device family, lot and seriousness |
| `metrics` | One metrics engine in Gold ([ADR-012](../docs/decisions/ADR-012-one-metrics-engine-in-gold.md)): metric table, columns, counting rule, rate, confidence interval, the three Art. 88 methods and the rate context of a case, which also feeds the rate criterion of the SPHT check; under DI13 the worker computes the rate context on the system of record, not in Gold |
| `data_mcp` | Target Data MCP: 4 typed tools, case scope, budget and audit fields. Stage 1, through the worker, is the planned path. Stage 2, direct access with the agent's own agent identity, is not part of the [pilot change plan](../docs/pilot-target/change-plan-data-and-identity.md); the production change concept lists it as the target path, not released (O88) |
| `agent_roles` | The 9 agents with track, Data MCP tools, app role, Gold entities and free-text tiers |

## Trust tiers

Trust belongs to the field, not to the system. Internal systems also hold text that third parties wrote, for example complaint texts, CRM notes or supplier messages. Data owners assign the tier per field (O84); a field with unknown provenance is T2. The pilot checks no text with Prompt Shields yet and does not delimit untrusted text in prompts ([Security and compliance](../docs/pilot/architecture/security-and-compliance.md#threat-model)); the [pilot change plan](../docs/pilot-target/change-plan-data-and-identity.md) adds both, by tier.

| Tier | Data | Check | On a hit |
|---|---|---|---|
| T0 | Structured and typed, with a fixed value range: UDI-DI, lot number, date, quantity, IMDRF code, metric value | Schema, type, length and range; no Prompt Shields | Drop the record and log it |
| T1 | Free text written internally, with documented provenance: PLM change description, LIMS comment | Prompt Shields and spotlighting, always; the evaluation gate measures the false-block rate on German text | Withhold the field, flag the case and assess it without the field |
| T2 | Free text written externally or quoting third parties: incident report, attachment, literature, complaint description | Prompt Shields and spotlighting, as in the production concept | `AI_FAILED` and manual assessment |

The Data MCP returns T1 fields only on explicit request, if the agent role allows it. No agent role receives T2 fields through the Data MCP in contract 1.0.2 (assumption). Free text of the pilot entities, such as signal narratives and case descriptions, stays out of Gold (`in_gold: false`), as in the pilot views today, and reaches agents only through the worker.

## Mapping to the pilot

| Contract entity | Pilot ontology entity | Pilot view (`pms_ontology`) | Target Gold table |
|---|---|---|---|
| Actor | Actor | `dim_actor` | `gold.dim_actor` |
| Certificate | Certificate | `dim_certificate` | `gold.dim_certificate` |
| Device | DeviceMaster | `dim_device` | `gold.dim_product` |
| Lot | Lot | `dim_lot` | `gold.dim_lot` |
| ImdrfCode | ImdrfCode | `dim_imdrf_code` | `gold.dim_imdrf` |
| PmsPlanIndicator | PmsPlanIndicator | `dim_pms_plan_indicator` | `gold.dim_pms_plan_indicator` |
| Signal | Signal | `fact_signal` | `gold.fact_signal` |
| Case | Case | `fact_case` | `gold.fact_case` |
| Report | RegulatoryReport | `fact_report` | `gold.fact_report` |
| Submission | Submission | `fact_submission` | `gold.fact_submission` |
| TrendSignal | TrendSignal | `fact_trend_signal` | `gold.fact_trend_signal` |
| Exposure | not modelled | read in `pms_analytics.v_exposure_countable` | `gold.fact_exposure` |

The bridge views `fact_case_signal` and `fact_case_imdrf` back the relationships `case_based_on_signal` and `case_coded_with_imdrf_code`. All 13 `pms_ontology` views are therefore covered.

Differences from the pilot ontology:

- Relationship names are in snake_case. `pilot_name` keeps the name in the pilot ontology.
- Synonyms are English. The pilot ontology also carries German synonyms; localized synonyms stay with the semantic model.
- Two pilot relationships are added: `exposure_of_lot` (foreign key in the system of record) and `imdrf_code_child_of`, which turns `parent_code` into the IMDRF hierarchy.
- The IMDRF dimension names all seven annexes A to G. The pilot seed holds annexes A, E and F only.

## Gold tables added by this contract

The production change concept names 14 Gold tables. The contract adds 10 more, so that every pilot view and every declared relationship has a target:

- `gold.dim_actor`, `gold.dim_certificate`, `gold.dim_pms_plan_indicator`, `gold.fact_trend_signal` and `gold.fact_submission` for the pilot entities without a Gold table;
- `gold.fact_case_signal` and `gold.fact_case_imdrf` as bridges of the pilot;
- `gold.fact_lot_component_lot` (ERP genealogy), `gold.fact_change_effectivity` (PLM effectivity per product) and `gold.fact_change_lot` (effectivity resolved per lot, as in the [PLM ontology draft](../extensions/plm/ontology/README.md)).

## Change process

1. Change the contract in a pull request.
2. RA, QA and the data owner of every changed entity review it (four-eyes principle).
3. Raise the version: major for removing or renaming an entity, field or relationship, for a changed key and for a changed trust tier; minor for additions; patch for descriptions, synonyms and notes.
4. Every case snapshot and every Data MCP audit entry records the contract version (assumption, target state).

Derived artifacts are described for release 1.0.1 and are not generated yet: Data MCP tool schemas, Gold contract tests, semantic model descriptions and synonyms, agent and Data Agent instructions, and the Gold documentation. A later import into the Fabric ontology (RDF/OWL) stays an option and is not a dependency (DI8, O85).

## Checks

[`backend/tests/test_data_contract.py`](../backend/tests/test_data_contract.py) checks the contract against the pilot. It needs no database and no Azure resource:

- required keys, version format, a known type and a trust tier T0 to T2 for every field;
- the 11 pilot entities against the entity files of the pilot ontology (backing table and key) and the 13 views in [`pms_ontology.sql`](../fabric/sql-endpoint/pms_ontology.sql), column by column and type by type;
- the 15 relationships of the pilot ontology with their join columns, and the targets, keys and Gold tables of every relationship;
- the metric definitions against [`stats.py`](../backend/app/stats.py) (methods, fields and version) and the rate context of a case against the significance level of the SPHT check, the minimum similarity of 0.80 against the backend default, and value lists against the backend;
- the agent roles against the agent definitions in [`foundry/agents/`](../foundry/agents/), without `deadline_watch`, and the rule that the blinded verifier and no role receive T2 text through the Data MCP.

Run it from `backend/`:

```powershell
python -m pytest tests/test_data_contract.py -q
```

## Related

- [ADR-012: one metrics engine in Gold](../docs/decisions/ADR-012-one-metrics-engine-in-gold.md)
- [Pilot change plan for data and identity](../docs/pilot-target/change-plan-data-and-identity.md)
- [Lessons learned](../docs/pilot-target/lessons-learned.md)
- [Production change concept for data and identity](../docs/production-architecture/data-and-identity-change-concept.md)
- [Pilot ontology](../fabric/ontology/PmsOntology.Ontology/) and [Fabric layer](../fabric/README.md)
- [Planned PLM and ERP extension](../docs/extensions/plm-erp-access-layer.md)
- [Data architecture](../docs/pilot/architecture/data-architecture.md)
