# Adapting Cohors

> **Phase:** all · **Status:** varies by phase · **As of:** 2026-11-28

## What this page answers

- Which parts of Cohors stay when you carry it to another manufacturer, device type or market, and which four things you swap.
- Which files and tests belong to each swap point.
- How to add a jurisdiction, and what a production reporting channel needs.
- How the same patterns could carry other reporting duties with hard deadlines (outlook only).

This page is for the architect or developer who moves Cohors into another post-market surveillance context. It serves the manufacturer's [PMS system](glossary.md#pms-system) (MDR Art. 83 and Annex III) and its [vigilance](glossary.md#vigilance) duties (Art. 87 to 92). Each swap point below changes how Cohors classifies, times or routes a report. Regulatory affairs (RA) and the [person responsible for regulatory compliance (PRRC)](glossary.md#person-responsible-for-regulatory-compliance-prrc) (Art. 15) should therefore approve every change through the change control of the [quality management system (QMS)](glossary.md#quality-management-system-qms); see [Roles and responsibilities](case-study/README.md#roles-and-responsibilities). The obligations behind each mechanism are in [Compliance traceability](pilot/compliance-traceability.md); sources with retrieval dates are in [References](references.md).

> [!IMPORTANT]
> Cohors is a prototype. It is not a medical device and has not been validated under ISO 13485 or IEC 62304. This page is not legal advice. Cases, people, clinics, the manufacturer and its products in the examples are fictional. IMDRF codes and terms, references to the MDR and MDCG guidance (paraphrased) and the MHRA and ANSM excerpts in the connector test fixtures are real public content; see [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

## What stays and what you swap

Cohors keeps what the law fixes per market in data, and what every PMS context needs in code. The [deterministic core](glossary.md#deterministic-core) owns deadlines, routing and approvals. [Rule packs](glossary.md#rule-pack) hold the periods, categories and channels of one market. [Agents](glossary.md#agent) only propose. Adapting Cohors therefore means swapping data and adapters, not rewriting the core.

### Patterns that stay

The first five patterns put principles 2 to 5 of the [design principles](pilot/architecture/system-overview.md#design-principles) into practice; the last three are implementation practices from building Cohors.

| Pattern | What it does | Where it is described |
|---|---|---|
| Deadline clock | The core, not an agent, computes each reporting deadline from the [awareness date](glossary.md#awareness-date) and the rule pack, escalates and records every change. A [protective deadline](glossary.md#protective-deadline) holds the shortest indicated period until a person decides. | [Deadline clock](pilot/architecture/agent-orchestration.md#deadline-clock) |
| Propose, blind-verify, approve | An agent proposes, a [blinded verifier](glossary.md#blinded-verifier) assesses the same case without the first assessment, and a person approves. The [evaluation](evaluation/test-results.md) found 4 too-lax reportability classifications, which is why the human gate stays. | [Isolation and the blinded verifier](pilot/architecture/agent-orchestration.md#isolation-and-the-blinded-verifier) |
| Ledger | An append-only record of signals, proposals, decisions, deadlines and submissions, linked by a [hash chain](glossary.md#hash-chain). | [Ledger](pilot/architecture/data-architecture.md#ledger) |
| Governed learning | Human decisions become precedents, [change proposals](glossary.md#change-proposal-and-learned-rule) and [gold-set](glossary.md#gold-set) cases; a change reaches production only through the [eval gate](glossary.md#eval-gate). In the [evaluation](evaluation/test-results.md), correlated case pairs reached a precision of 27.3 %; most false pairs were similar-case links with a score below 0.80. Cohors therefore hides similar-case links below that score and does not count them as similar incidents in the MIR ([`correlation_links.py`](../backend/app/services/correlation_links.py); threshold in [`config.py`](../backend/app/config.py) l. 67). | [Learning loop](pilot/architecture/data-architecture.md#learning-loop) |
| Analytics with SQL fallback | Statistics run on the SQL database and, with the [Fabric add-on](glossary.md#fabric-add-on), on OneLake. [`calc_source`](glossary.md#calc_source) records which path computed a figure; on a pilot deployment, the dashboard figures switched between `fabric` and `sql_fallback` with the capacity ([Test results §5.2](evaluation/test-results.md#52-analytics-path-on-the-deployed-pilot)). | [Analytics layer](pilot/architecture/data-architecture.md#analytics-layer-fabric-and-onelake) |
| Simulator-first gateway | Every report runs through the same XML mapping and AS4 message exchange as in production, but against a simulator until the manufacturer has the credentials for a production channel. | [Production reporting channel](#production-reporting-channel) |
| Activation after proof | The Fabric setup prints one activation block per step. The first only records IDs and switches nothing on; analytics and the data agent may be activated only after their precondition is proven. | [`setup_fabric.py`](../fabric/scripts/setup_fabric.py) l. 994–1003 |
| Policy-aware infrastructure as code | The templates take the IDs of network security groups (NSGs) that a policy attaches, so a deployment in a governed subscription keeps them instead of detaching them. | [Policy-attached NSGs](pilot/architecture/security-and-compliance.md#policy-attached-nsgs) |

### Blueprint for other PMS contexts

| PMS context | What changes | What stays |
|---|---|---|
| Other manufacturers and device classes under the MDR | Master data, risk class, rhythm of the PSUR or PMS report, signal sources | Deadline clock, gates, ledger, eval harness |
| In vitro diagnostic devices (IVDR (EU) 2017/746, Chapter VII) | Deadline and reporting logic under the IVDR, classification catalogue | Architecture and patterns |
| Other markets, for example FDA 21 CFR Part 803 or the UK | Period table, authority format, gateway | Core, ledger, human in the loop |
| Adjacent PMS processes | Trend reporting (Art. 88), PSUR (Art. 86), FSCA and FSN (Art. 87(8), 89(8)), PMCF and literature monitoring as extensions | Data layer, agent patterns, evidence trail |

In short, you swap four things: the period table, the classification catalogue, the gateway and the master data. You keep the deadline clock, the ledger, the human and evaluation gates, and the eval harness.

## Swap points

Each row names the files, what you change and the tests that guard the change.

| Swap point | Files | What you change | Tests |
|---|---|---|---|
| 1. Rule pack | [`rules/packs/`](../backend/app/rules/packs/) (`EU.yaml`, `GB.yaml`, `IE.yaml`, `NI.yaml`); loader in [`rules/__init__.py`](../backend/app/rules/__init__.py) l. 21–46 | `deadlines` (each with a `legal_basis`), `seriousness` (serious outcomes, SPHT triggers, excluded side effects, therapy loss), `categories`, `reporting` (channel and form), `periodic`, `version` and `effective_from`. With `extends: EU`, mappings merge, while scalars and lists replace (l. 21–28). | `test_rules_stats_ledger.py::test_deadlines_from_awareness`, `test_rules_stats_ledger.py::test_channel_routing`, `test_rules_stats_ledger.py::test_psur_channel_and_trend` |
| 2. Classification | `classify` in [`rules/__init__.py`](../backend/app/rules/__init__.py) l. 130–145 | The inputs and the order of the branches that turn facts (device relation, outcomes, SPHT indicators, trend breach, information sufficiency, therapy loss) into a category proposal. The first matching branch wins; the RA reviewer decides. | `test_rules_stats_ledger.py::test_classification_categories` |
| 3. Text patterns | `_SPHT_NOTE_PATTERN` l. 83–89, `_THERAPY_LOSS_PATTERN` l. 104–110 and `_NEGATED_THERAPY_LOSS` l. 111 in [`rules/__init__.py`](../backend/app/rules/__init__.py) | Regular expressions in English and German. They keep review notes from triggering an SPHT and detect a lost shock or pacing function. Add the languages of your incident reports. | `test_rules_stats_ledger.py::test_spht_review_notes_do_not_trigger_spht`, `test_rules_stats_ledger.py::test_positive_spht_indicator_triggers_spht_and_notes_are_kept` |
| 4. Jurisdiction registry | `JURISDICTIONS` l. 14 and `jurisdiction_for_country` l. 49–58 in [`rules/__init__.py`](../backend/app/rules/__init__.py), plus the places in the [checklist](#checklist-places-that-list-jurisdictions) | The list of markets and the mapping from country to market. | `eudamed-gateway/tests/test_api.py::test_routing_errors`, `eudamed-gateway/tests/test_api.py::test_mir_reference_follows_reporting_jurisdiction` |
| 5. Gateway channel, mapping and schemas | [`channels/routing.py`](../eudamed-gateway/app/channels/routing.py), [`mapping/`](../eudamed-gateway/app/mapping/), [`schemas/`](../eudamed-gateway/schemas/), [`config.py`](../eudamed-gateway/app/config.py) l. 14 | Routes per jurisdiction and report type, the XML mapping per authority form, the schema version. | `eudamed-gateway/tests/test_mapping.py::test_all_report_types_map_to_schema_valid_xml`, `eudamed-gateway/tests/test_api.py::test_mapping_error_returns_422` |
| 6. Master data | [`seed_data/`](../backend/app/seed_data/) (devices, actors, certificates, technical data, IMDRF codes); [`seed.py`](../backend/app/seed.py) l. 22–23 and l. 133–137 (split of lot exposure by market) | Devices, lots, certificates and markets of the manufacturer. Run from `backend/`, `python -m app.seed --export ../samples/seed` writes the master data and the generated exposure and history profiles to `samples/seed` ([`seed.py`](../backend/app/seed.py) l. 177–199). The EUDAMED connector proposes changes that a person accepts or rejects. | `test_connectors_eudamed.py::test_sync_detects_deltas_without_overwriting`, `test_connectors_eudamed.py::test_accept_applies_and_rerun_is_idempotent`, `test_connectors_eudamed.py::test_delta_api_requires_reason_for_reject` |
| 7. PMS-plan indicators and statistics | [`pms_plan_indicators.json`](../backend/app/seed_data/pms_plan_indicators.json) (code, name, device family, IMDRF code, method, threshold, alpha, serious only), loaded by [`seed.py`](../backend/app/seed.py) l. 99; methods in [`stats.py`](../backend/app/stats.py): Poisson interval l. 75, rate per 1,000 l. 83, exact Poisson test l. 97, CUSUM l. 109, `evaluate_indicator` l. 146 | The indicators and methods of your PMS plan, which must describe the trend method (Art. 88(1)). The shipped indicators are illustrative ([Known gaps](pilot/compliance-traceability.md#known-gaps)). | `test_rules_stats_ledger.py::test_rate_ci_and_poisson`, `test_rules_stats_ledger.py::test_cusum_alarm` |
| 8. Prompts | [`foundry/prompts/`](../foundry/prompts/) (nine files, the source of truth); [`create_or_update_agents.py`](../foundry/scripts/create_or_update_agents.py) copies them to [`backend/app/agents/prompts/`](../backend/app/agents/prompts/) and updates the agents (l. 38, l. 116) | Domain examples, categories and output language. `--dry-run` shows the plan; `--agent` (repeatable) limits the run to the named agents. Deployed agents keep their old instructions until you run the script again. | `test_i18n_agents.py::test_mock_agents_follow_output_language`; the eval harness (row 12) |
| 9. Knowledge | [`services/knowledge.py`](../backend/app/services/knowledge.py) l. 26–35 (review roles, files, folders); [`build_knowledge.py`](../samples/knowledge/build_knowledge.py); index definition [`pms-search.json`](../infra/search/pms-search.json) and [`setup_search.py`](../infra/scripts/setup_search.py); tool [`kb_retrieval.py`](../backend/app/agents/kb_retrieval.py) | Guidance documents and your own procedures, and which agent may query what. | `test_foundry_iq.py::test_toolbox_scope_audit_and_citations`, `test_foundry_iq.py::test_kb_retrieve_drops_historical_signals_source`, `test_foundry_iq.py::test_flag_off_no_kb_retrieval` |
| 10. Literature | [`literature_profiles.py`](../backend/app/connectors/literature_profiles.py) (`FAMILY_DEFAULTS` l. 14); [`literature_sources.py`](../backend/app/connectors/literature_sources.py) | Search profiles per device family. Sources: PubMed l. 85, Europe PMC l. 145, Crossref l. 184, ClinicalTrials.gov l. 210, openFDA device data l. 240. | `test_connectors_literature.py::test_literature_api_status_profiles_live_search`, `test_connectors_literature.py::test_background_run_screens_and_routes` |
| 11. FSN adapters | [`fsn_adapters.py`](../backend/app/connectors/fsn_adapters.py) (`ADAPTERS` l. 312); [`fsn_service.py`](../backend/app/connectors/fsn_service.py) l. 204 | One adapter per authority whose published field safety notices you monitor; today MHRA, BfArM, HPRA and ANSM. | `test_connectors_fsn.py::test_all_authorities_fetch_and_classify`, `test_connectors_fsn.py::test_cross_authority_duplicate_is_linked` |
| 12. Evals and eval gate | [`evals.py`](../foundry/scripts/evals.py) (datasets in `foundry/evals/`); gold set [`gold_seed.json`](../backend/app/seed_data/gold_seed.json); [`learning/evalgate.py`](../backend/app/learning/evalgate.py) (`run_gate` l. 236) | Demo signals with expected results for your devices, gold cases, and the pass threshold `--min-pass` (default 0.8, [`evals.py`](../foundry/scripts/evals.py) l. 278). | `test_learning.py::test_gate_fails_on_regression`, `test_learning.py::test_gold_promote_curate_approve_version_export` |

Tests are in `backend/tests/` unless they start with `eudamed-gateway/tests/`.

## Add a jurisdiction

1. **Write the rule pack.** Copy the closest pack to `backend/app/rules/packs/<CODE>.yaml`. Set `jurisdiction`, `version` and `effective_from`, and give every deadline its `legal_basis`. Use `extends: EU` only if the market follows the vigilance logic of the MDR. Then review every inherited entry, because a pack that extends EU inherits every key it does not set.
2. **Register it.** Add the code to `JURISDICTIONS` and the country to `jurisdiction_for_country` ([`rules/__init__.py`](../backend/app/rules/__init__.py) l. 14, l. 49–58). Cohors derives the jurisdiction from the country of the event; the RA reviewer can change it in the review ([`schemas.py`](../backend/app/schemas.py) l. 139–140).
3. **Route and package it.** In the gateway, add the jurisdiction and its channel to [`routing.py`](../eudamed-gateway/app/channels/routing.py) (l. 5–7 and the rules in l. 25–39), the recipient and country codes to the mapping, and an XSD for the format of the authority. A national channel stays simulated until you build its adapter ([`interim.py`](../eudamed-gateway/app/channels/interim.py)).
4. **Update the other places** in the checklist below: backend, gateway and frontend (types, default channel, English and German labels, mock data).
5. **Test** like the existing GB and NI cases: `eudamed-gateway/tests/test_mapping.py::test_gb_form_uses_mhra_variant_and_imdrf_fallbacks`, `eudamed-gateway/tests/test_mapping.py::test_ni_uses_eu_form_and_xi_country` and `eudamed-gateway/tests/test_api.py::test_mhra_more_gb_and_ni`. Then run all three suites ([Try it locally](#try-it-locally)).
6. **Approve.** RA and the PRRC approve the pack, its version and its effective date through change control. Cohors writes the ruleset version to the ledger with every deadline ([`deadlines.py`](../backend/app/services/deadlines.py) l. 127–130) and into every report payload as `rulesetVersion` ([`reporting/__init__.py`](../backend/app/reporting/__init__.py) l. 39). Each report can therefore be traced to the rules in force.

Decide also whether the new market belongs to the EU family. When the RA reviewer moves a case to another jurisdiction, an existing deadline carries over only between the EU pack and the IE or NI pack, in either direction. GB never inherits one ([`deadlines.py`](../backend/app/services/deadlines.py) l. 27–28, l. 257–258).

### Checklist: places that list jurisdictions

| Layer | File | Lines | What it holds |
|---|---|---|---|
| Backend | [`rules/__init__.py`](../backend/app/rules/__init__.py) | l. 14, l. 49–58 | Jurisdiction list and country mapping |
| Backend | [`schemas.py`](../backend/app/schemas.py) | l. 139–140 | Allowed jurisdictions in the RA review |
| Backend | [`services/pipeline.py`](../backend/app/services/pipeline.py) | l. 225–228 | Mapping between country and jurisdiction at intake |
| Backend | [`services/deadlines.py`](../backend/app/services/deadlines.py) | l. 28 | `EU_FAMILY` for deadline carry-over |
| Backend | [`reporting/__init__.py`](../backend/app/reporting/__init__.py) | l. 177, l. 226 | Report country (NI becomes GB, EU becomes DE) and the default coordinating authority of a PSR (BfArM) |
| Backend | [`reporting/labels.py`](../backend/app/reporting/labels.py) | l. 188–190 | Report labels in English and German |
| Backend | [`seed.py`](../backend/app/seed.py) | l. 22–23 | Market share and country per market |
| Backend | [`connectors/fsn_service.py`](../backend/app/connectors/fsn_service.py) | l. 204 | Jurisdiction of a field safety notice (GB, IE, otherwise EU) |
| Backend | [`connectors/fsn_adapters.py`](../backend/app/connectors/fsn_adapters.py) | l. 34, 63, 133, 186, 251 | Jurisdiction per authority adapter |
| Gateway | [`api/gateway.py`](../eudamed-gateway/app/api/gateway.py) | l. 23–24 | Accepted jurisdictions and channels |
| Gateway | [`channels/routing.py`](../eudamed-gateway/app/channels/routing.py) | l. 5–7, l. 25–39 | Channels, jurisdictions, default channel per jurisdiction and routing rules |
| Gateway | [`channels/interim.py`](../eudamed-gateway/app/channels/interim.py) and [`service.py`](../eudamed-gateway/app/service.py) | `service.py` l. 317–323 | National interim packages |
| Gateway | [`mapping/reports.py`](../eudamed-gateway/app/mapping/reports.py) | l. 38, 318, 418 | Recipient, country (NI becomes XI) and affected countries |
| Gateway | [`mapping/common.py`](../eudamed-gateway/app/mapping/common.py) | l. 109 | Country codes (NI to XI, UK to GB, EL to GR) |
| Frontend | [`api/types.ts`](../frontend/src/api/types.ts) | l. 30–31, l. 102–103 | Jurisdiction and channel types and lists |
| Frontend | [`labels.ts`](../frontend/src/labels.ts) | l. 79–84 | `defaultChannelFor` |
| Frontend | [`en/labels.json`](../frontend/src/i18n/locales/en/labels.json) and [`de/labels.json`](../frontend/src/i18n/locales/de/labels.json) | l. 28–33, 79–83, 331–336 | Jurisdiction, channel and report labels |
| Frontend | [`mock/`](../frontend/src/mock/) | `masterData.ts`, `mockApi.ts`, `sampleSignals.ts` | Mock data of the frontend |

## Production reporting channel

Today the gateway reports to a simulator. It runs the same mapping and AS4 message exchange as in production, so a manufacturer can test the whole chain before it has EUDAMED credentials. Three modes exist ([`config.py`](../eudamed-gateway/app/config.py) l. 15, l. 114; [gateway README, operating modes](../eudamed-gateway/README.md#operating-modes-eudamed_mode)):

| `EUDAMED_MODE` | Behaviour |
|---|---|
| `SIMULATOR` (default) | The gateway exchanges AS4 messages in-process with its own simulator endpoint, or with the endpoint in `EUDAMED_AS4_ENDPOINT`; module tokens are simulated. |
| `PLAYGROUND` | The gateway talks to your own eDelivery access point, connected to the EUDAMED playground; the simulator routes stay available. |
| `PRODUCTION` | The gateway talks to your production access point and registers no simulator routes (`eudamed-gateway/tests/test_api.py::test_production_mode_has_no_simulator`). |

Before you switch to production, you need the following (gateway README l. 156–171, unless another source is named):

1. **Actor registration and SRN.** The manufacturer is registered in EUDAMED and has a single registration number (SRN), set as `EUDAMED_SRN` ([`config.py`](../eudamed-gateway/app/config.py) l. 136).
2. **M2M access and module keys.** The local actor administrator requests machine-to-machine access and creates one security key per module (actor, device and UDI, certificate, vigilance, PSUR). Cohors reads them from Key Vault secrets `eudamed-token-<module>` or from `EUDAMED_TOKEN_<module>` ([`config.py`](../eudamed-gateway/app/config.py) l. 115, l. 158–171).
3. **An eDelivery access point.** The gateway README names Domibus, with a PKI certificate, a party ID registered with the Commission, a PMode for EUDAMED and firewall rules. The [AS4 client](../eudamed-gateway/app/as4/client.py) exists, but the infrastructure templates deploy no access point.
4. **Playground tests.** The gateway README lists test submissions in the EUDAMED playground as mandatory before production.
5. **Official schemas.** The mapping targets the pilot schema `pms-pilot-v0` ([`config.py`](../eudamed-gateway/app/config.py) l. 14, [`schemas/`](../eudamed-gateway/schemas/)). Replace it with the official EUDAMED schemas and adjust the mapping.
6. **A national route.** National interim channels are always simulated. As long as the EUDAMED vigilance module is not mandatory, reports go to the national authorities ([EUDAMED and its gradual roll-out](case-study/regulatory-context.md#eudamed-and-its-gradual-roll-out)). Build the national adapter or a documented manual hand-over.
7. **Hardening.** Authenticate backend and EUDAMED gateway with Entra ID or mutual TLS instead of two shared secrets (API key, callback signature); until then keep the secrets in Key Vault and rotate them. Add replay protection for acknowledgement callbacks and a plausibility check of the acknowledgement time. Remove the simulator; until then keep its admin API off, as it is by default, and switch it on only for demos ([Hardening before production](production-architecture/open-points.md#1013-hardening-before-production)).

When the EUDAMED vigilance module becomes mandatory for a market, change three places together: `reporting.channel` in its pack, `DEFAULT_CHANNEL` in [`routing.py`](../eudamed-gateway/app/channels/routing.py) l. 7 and `defaultChannelFor` in [`labels.ts`](../frontend/src/labels.ts) l. 79–84. The [Known gaps](pilot/compliance-traceability.md#known-gaps) list the production route and the pilot schema as open.

## Other MDR manufacturers and device classes

- **Master data.** Replace the seed with your devices, lots, certificates and actors (swap point 6). The EUDAMED connector compares them with EUDAMED and proposes changes; a person accepts or rejects each one.
- **Device class and periodic reports.** The MDR ties the PSUR to the class: at least annually for class IIb and III, and when necessary but at least every two years for class IIa (Art. 86(1)). Class I devices need a PMS report instead (Art. 85), which Cohors does not draft. For class III and implantable devices the PSUR goes to the notified body through EUDAMED; for the others the manufacturer makes it available (Art. 86(2) and (3)). In Cohors the rhythm is set per pack (`periodic`, PSUR every 12 months), not per class. The gateway sends every PSUR through EUDAMED and rejects other channels with a reference to Art. 86(2) ([`routing.py`](../eudamed-gateway/app/channels/routing.py) l. 25–39). A portfolio with class IIa or non-implantable class IIb devices needs the class in the PSUR logic and a path that only makes the report available.
- **Signal sources.** Cohors knows seven sources: hospital, literature, authority, EUDAMED, quality test, patient and social media ([`schemas.py`](../backend/app/schemas.py) l. 58). There is no distributor source. Only hospital, patient and EUDAMED reports count in rates and trends ([`agents/tools.py`](../backend/app/agents/tools.py) l. 23). Add a source in both places if, for example, distributors forward complaints.
- **Device families.** The `therapy_loss` rule of the EU pack names the active implant families and IMDRF codes for which a lost therapy function falls into the category for death or unanticipated serious deterioration. Today it lists one family; extend it for yours.
- **Indicators.** Replace the illustrative indicators with those of your PMS plan (swap point 7).
- **Legacy devices.** The pre-check of certificate validity for devices under the transitional provisions of Art. 120 stays (`test_rules_stats_ledger.py::test_legacy_certificate_precheck_art120`); load your certificates.

## In vitro diagnostic devices (IVDR)

The IVDR (Regulation (EU) 2017/746, Chapter VII) has the same reporting periods as the MDR: 15 days for a serious incident, 2 days for a serious public health threat and 10 days for death or an unanticipated serious deterioration (Art. 82(3) to (5)). An incomplete initial report is allowed (Art. 82(6)). The deadline clock therefore carries over. What changes is mostly classification:

- **Indirect harm.** An in vitro diagnostic device harms through its results. An incident includes harm from a medical decision or action based on the information or results of the device (Art. 2(67) and (68)). The classification inputs and the prompts need examples of wrong results that led to a wrong decision.
- **Expected erroneous results.** Expected erroneous results that are clearly documented and quantified in the product information and the technical documentation, and subject to trend reporting, are not reported one by one (Art. 82(1)(a)). In the pack, this exclusion replaces `expected_side_effects_excluded`.
- **Trend against stated performance.** Trend reporting covers a significant increase in expected erroneous results compared with the performance the manufacturer claims (Art. 83(1), Annex I Section 9.1(a) and (b)). That needs an indicator that compares with a claimed rate, not only with the history of the device.
- **Periodic reports.** A PMS report for class A and B (Art. 80) and a PSUR at least annually for class C and D (Art. 81), with post-market performance follow-up (PMPF, Annex XIII Part B) in place of PMCF.
- **Pack selection.** Cohors selects a pack by jurisdiction only. A manufacturer with both MDR devices and IVDs needs a second key, the regulation, for example one pack per regulation, chosen from the device master data.

## FDA: 21 CFR Part 803

US medical device reporting differs in timing, categories and channel ([21 CFR Part 803](https://www.ecfr.gov/current/title-21/chapter-I/subchapter-H/part-803), eCFR, retrieved 2026-11-24):

- **30 calendar days** after the manufacturer becomes aware of information, from any source, that reasonably suggests that a marketed device may have caused or contributed to a death or serious injury. The same applies to a malfunction that would likely cause or contribute to one if it recurred (§803.50(a)). The report contains all information that is reasonably known (§803.50(b)).
- **5 work days** after awareness that a reportable event needs remedial action to prevent an unreasonable risk of substantial harm to public health, or after a written FDA request (§803.53).
- **Supplemental reports** within 30 calendar days of new information (§803.56). Reports are submitted electronically (§803.12(a)).

What this means for Cohors:

- **Work days.** `deadline_for` counts only hours or calendar days ([`rules/__init__.py`](../backend/app/rules/__init__.py) l. 68). The 5-day report needs work days and a holiday calendar in the pack schema.
- **Categories.** Death, serious injury, malfunction and the 5-day report do not map one to one to the MDR categories; a malfunction can be reportable before anyone is harmed. Write a new category list and a matching `classify` branch.
- **Channel.** A new adapter for electronic submission, with its own mapping and schema. The EUDAMED pre-check does not apply.
- **No carry-over.** A US pack must not use `extends: EU` and must stay out of `EU_FAMILY`, so that no EU deadline carries over to it.
- **What stays:** the deadline clock, the ledger, the human gate and the eval harness.

## United Kingdom

Cohors already has packs for Great Britain (GB) and Northern Ireland (NI). Both are partial: the MHRA channel is simulated.

- **GB periods.** Since June 2025, Part 4A of the UK Medical Devices Regulations 2002 requires a serious incident to be reported immediately once a causal link is established or reasonably possible, and at the latest 15 days after awareness. A serious public health threat has 2 days, a death or an unanticipated serious deterioration 10 days, and periodic summary reports need an agreement (regulation 44ZH(3) to (6), inserted by [SI 2024/1368](https://www.legislation.gov.uk/uksi/2024/1368/contents)). The GB pack has these periods.
- **Inherited rules.** The GB pack extends EU and sets its own deadlines, reporting and periodic reports. It inherits the seriousness criteria, SPHT triggers and categories of the EU pack; review them against the UK text. Its legal bases cite Part 4A but not regulation 44ZH; add the regulation number for traceability.
- **PSUR mismatch.** The GB pack routes the PSUR to MHRA MORE, but the gateway rejects GB PSURs ([`routing.py`](../eudamed-gateway/app/channels/routing.py) l. 25–39). Align both before you use GB PSURs.
- **Form and pre-check.** GB uses the MHRA form with IMDRF fallbacks (`eudamed-gateway/tests/test_mapping.py::test_gb_form_uses_mhra_variant_and_imdrf_fallbacks`), and the EUDAMED pre-check does not apply (`eudamed-gateway/tests/test_api.py::test_precheck_not_applicable_for_gb`). NI uses the EU form with the country code XI (`eudamed-gateway/tests/test_mapping.py::test_ni_uses_eu_form_and_xi_country`). Both report through MHRA MORE (`eudamed-gateway/tests/test_api.py::test_mhra_more_gb_and_ni`).

## Adjacent PMS processes

| Process | In Cohors today | How to extend |
|---|---|---|
| Trend reporting (Art. 88) | Covered: indicators, statistics and a trend report draft ([`periodic.py`](../backend/app/services/periodic.py) l. 58) | Indicators and methods of your PMS plan (swap point 7) |
| Periodic summary report (Art. 87(9)) | Covered, only with a recorded agreement ([`periodic.py`](../backend/app/services/periodic.py) l. 74) | Agreements per authority and device group |
| PSUR (Art. 86) | Partial: draft with data sections, a CAPA placeholder and a benefit-risk conclusion drafted for the PRRC ([`periodic.py`](../backend/app/services/periodic.py) l. 97) | CAPA and sales data from the QMS and ERP; rhythm by class |
| FSCA and FSN (Art. 87(8), 89(8)) | Partial: draft only | Decision, execution and FSN authoring stay in the QMS |
| PMCF (Annex XIV Part B) | Not implemented | A new signal source and indicators for study data; ledger and gates stay |
| Literature (Annex III, Section 1(a)) | Partial: automated screening (swap point 10) | A systematic literature review |
| Product data from PLM and ERP | Described as an extension: [Fabric access layer for PLM and ERP](extensions/plm-erp-access-layer.md) and [PLM extension](../extensions/plm/README.md) | Follow the extension design |

## Try it locally

Profile L runs the whole chain on Docker with mock agents ([Deployment profiles](pilot/architecture/system-overview.md#deployment-profiles)):

```
git clone https://github.com/micnhs/cohors.git cohors
cd cohors
python -c "import secrets as s; t=s.token_hex; open('.env','x').write(f'MSSQL_SA_PASSWORD=Pms-{t(12)}-Local\nGATEWAY_API_KEY={t(32)}\nGATEWAY_ACK_SECRET={t(32)}\n')"
docker compose up --build --detach --wait
python samples/inject.py --scenario all
```

Then open http://localhost:5173 and pick a demo user; on macOS/Linux use `python3`. The third command writes `.env` with the three required secrets and stops if `.env` already exists. The Azure profiles are in the [Deployment guide](pilot/installation/README.md).

After a change, run the three test suites from the repository root, each in its own shell ([Tests and helper commands](pilot/installation/README.md#tests-and-helper-commands)):

```
cd backend && python -m pytest tests -q
cd eudamed-gateway && python -m pytest -q
cd frontend && npm test
```

The frontend tests need Node 22 or later. `test_samples.py::test_all_samples_match_expectations` sends every demo signal from `samples/` through the API with the mock agents and compares the result with its expectation, so add a sample for each new jurisdiction or category.

Then evaluate the agents ([Evaluating the agents](pilot/architecture/agent-orchestration.md#evaluating-the-agents)):

```
python foundry/scripts/evals.py build
python foundry/scripts/evals.py run --out run-a.json --label baseline
python foundry/scripts/evals.py run --out run-b.json --label candidate
python foundry/scripts/evals.py compare run-a.json run-b.json
```

- `build` regenerates the datasets in `foundry/evals/` from `samples/`, in-process with the mock agents. Where a sample has no expected value, the mock output becomes the expectation, so review the generated files.
- `run` sends the same signals to a running backend and scores four agents: intake, medical assessment, correlation and risk. It fails below `--min-pass`.
- `compare` summarises two runs side by side, for example with and without the knowledge tool.

Against profile L, `run` scores the mock agents: that proves the harness, not a model. Meaningful scores need deployed models (profile C).

## Outlook: other reporting duties

Cohors implements none of the following duties. They show where the [patterns that stay](#patterns-that-stay) could go next: each has a hard period, a defined start event and liability for the organisation.

| Duty | Start event and periods | Provision |
|---|---|---|
| Suspected adverse reaction to a medicinal product | Serious: 15 days; non-serious and occurring in the EU: 90 days; both following the day the marketing authorisation holder gained knowledge; electronically to EudraVigilance | Directive 2001/83/EC Art. 107(3) |
| Suspected unexpected serious adverse reaction (SUSAR) in a clinical trial | Fatal or life-threatening: as soon as possible and at the latest 7 days after the sponsor became aware; any other SUSAR: at the latest 15 days after the sponsor became aware; an incomplete initial report of a fatal or life-threatening SUSAR is completed within a further 8 days | Regulation (EU) No 536/2014 Art. 42(2); Annex III, Section 2.4, point 12 |
| Serious incident with a high-risk AI system | At the latest 15 days after the provider or, where applicable, the deployer becomes aware; 2 days for a widespread infringement or a serious and irreversible disruption of critical infrastructure; 10 days in the event of a death; an incomplete initial report may be followed by a complete one. For AI systems that are medical devices or safety components of devices, only infringements of obligations that protect fundamental rights are reported under the AI Act. The rules on high-risk classification, requirements and obligations (Chapter III, Sections 1 to 3) apply from 2 December 2027 (Annex III) or 2 August 2028 (Annex I) | Regulation (EU) 2024/1689 Art. 73(2) to (5) and (10); Art. 113 as amended by Regulation (EU) 2026/1744 |
| Significant incident (NIS2) | Early warning within 24 hours and incident notification within 72 hours after becoming aware; final report within one month after the notification | Directive (EU) 2022/2555 Art. 23(4) |
| Major ICT-related incident (DORA) | Initial notification within 4 hours after classification as major and at the latest 24 hours after awareness; intermediate report within 72 hours after the initial notification; final report within one month after the latest intermediate report | Regulation (EU) 2022/2554 Art. 19(4); Delegated Regulation (EU) 2025/301 Art. 5(1) |
| Actively exploited vulnerability or severe incident affecting the security of a product with digital elements (CRA) | Early warning within 24 hours and notification within 72 hours after the manufacturer becomes aware; final report at the latest 14 days after a corrective or mitigating measure is available (vulnerability) or within one month after the incident notification (incident); applies from 11 September 2026 | Regulation (EU) 2024/2847 Art. 14(2) and (4); Art. 71(2) |
| Personal data breach | Without undue delay and, where feasible, within 72 hours after becoming aware; information that is not available at once may follow in phases; every breach is documented | GDPR Art. 33(1), (4) and (5) |

Art. 73 of the AI Act uses the same three periods as MDR Art. 87(3) to (5), 15, 10 and 2 days, with partly different triggers: only a death starts the 10-day period, and a widespread infringement or a serious and irreversible disruption of critical infrastructure, rather than a serious public health threat, starts the 2-day period. What these duties add is mostly timing: other start events (classification instead of awareness, or the availability of a corrective measure), stages that depend on the previous report, and periods in hours. That belongs in `deadline_for` and the pack schema, which today count hours or calendar days from one start date ([`rules/__init__.py`](../backend/app/rules/__init__.py) l. 68; [`deadlines.py`](../backend/app/services/deadlines.py) l. 267), and not in the agents.

## Related

- [Post-market surveillance with Cohors](pilot/README.md#scope-covered-partial-and-extensions): what is covered, partial or an extension today.
- [Compliance traceability](pilot/compliance-traceability.md#known-gaps): the known gaps to close before production.
- [System overview](pilot/architecture/system-overview.md): components, deployment profiles and repository map.
- [Agent orchestration](pilot/architecture/agent-orchestration.md): pipeline, blinded verifier, deadline clock and evaluation.
- [Data architecture](pilot/architecture/data-architecture.md): ledger, learning loop, knowledge and analytics.
- [Open points, section 10.13](production-architecture/open-points.md#1013-hardening-before-production): what to harden before production.
- [ADR-006: EUDAMED integration](decisions/ADR-006-eudamed-integration.md) and [ADR-007: Deadline clock](decisions/ADR-007-deadline-clock.md): the decisions behind the gateway and the clock.
- [Deployment guide](pilot/installation/README.md) and [Configuration reference](pilot/installation/configuration-reference.md): deploying and configuring the profiles.
- [EUDAMED gateway README](../eudamed-gateway/README.md): modes, prerequisites and tests of the gateway.
- [Glossary](glossary.md) and [References](references.md): terms and sources with retrieval dates.
