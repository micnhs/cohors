# Test results: the canonical number table

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

## What this page answers

- Which numbers are measured, which are estimated, and which are still pending or open?
- How reliably did the agents triage synthetic post-market surveillance (PMS) signals: reportability, category, deadline, IMDRF coding, duplicates and similar cases?
- Did the prototype meet its targets for latency and setup time?
- Where does each number come from, and how can it be reproduced?
- Which earlier figures were wrong, and what replaces them?

## Why these numbers matter for PMS

The numbers on this page describe one step of post-market surveillance (PMS): the assessment of incoming signals, which decides whether a signal is a serious incident, whether it has to be reported and by when. The obligations behind this step: MDR Art. 83(2) requires a PMS system suited to "actively and systematically gathering, recording and analysing relevant data on the quality, performance and safety of a device throughout its entire lifetime", and Art. 87 sets the deadlines for reporting serious incidents: 15 days in general (Art. 87(3)), 10 days for a death or an unanticipated serious deterioration of a person's state of health (Art. 87(5)) and 2 days for a serious public health threat (Art. 87(4)). The roles: in Cohors, agents propose an assessment; a medical reviewer and a regulatory affairs reviewer or the person responsible for regulatory compliance (PRRC) decide, and a report needs the approval of a second person. Source: [Regulation (EU) 2017/745 on EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32017R0745), retrieved 2026-11-23.

A triage assistant in this process has to be judged by the direction of its errors, not only by its accuracy. A **lax** error (less serious or less reportable than the expected answer) can lead to a missed Art. 87 deadline. A **conservative** error costs review time and can lead to unnecessary reports. This page reports both directions separately.

> **Disclaimer.** Cohors is a research prototype. It is not a medical device and not validated under ISO 13485 or IEC 62304, and nothing here is legal advice. All signals and cases are synthetic, and the manufacturer is fictional. The numbers describe this prototype on synthetic data in the dated code states named on this page. They say nothing about performance on real PMS data.

## How to read this page

Every number the Cohors artifact uses about tests, agent quality, latency, capacity and cost is listed here with its status, source, code state and date. Other pages copy values from this page verbatim and link back to it.

| Status | Meaning |
|---|---|
| measured | Counted or measured on a named, dated code state, from a recorded run or a command you can repeat. |
| estimated | Calculated from measured values plus stated assumptions, for example list prices, or recomputed after the fact under a hypothetical rule. Not observed. |
| PENDING | Depends on an event that has not happened yet: a planned evaluation run, the deploy of v1.0.1 to Azure or the Data Agent proof. Filled in afterwards. |
| open | Not measured, and no measurement is planned before submission. |
| resolved | A specified correction has been completed; this is not a new measurement. |

| Term | Meaning on this page |
|---|---|
| signal | An incoming piece of PMS information, for example a complaint, a literature report or a field safety notice (FSN). See the [glossary](../glossary.md). |
| case | The record Cohors creates from a signal after intake. A signal recognized as a duplicate is attached to an existing case instead. |
| run | One pass of the evaluation harness over the full signal set against the deployed backend. Runs are numbered: r4, r7, r8. |
| record | One signal in one run. |
| round | One evaluation campaign. Round 1 is run r4 with gold set v1.0.0. Round 2 is runs r7 and r8 ("r78") with gold set v1.1.0. |
| gold set | The expected answer per signal (category, reportability, deadline, route, IMDRF codes and more), written by the project before the run. It is not validated by a clinical or regulatory expert. |
| debatable gold | A gold entry whose expected answer is itself contested. An expert verdict is outstanding. Results on undisputed gold are shown separately. |
| strict / tolerant | Strict compares with the primary gold answer. Tolerant also accepts the alternatives listed in the gold set. |
| lax / conservative | The direction of an error. Lax means less strict than gold, for example "not reportable" where gold says reportable, or no deadline instead of 15 days; this is the under-reporting direction. Conservative means stricter than gold. The order of strictness is `CATEGORY_STRICTNESS` in [`backend/app/agents/consensus.py`](../../backend/app/agents/consensus.py). |
| MIR | Manufacturer incident report, the EU form for reporting a serious incident. |
| SPHT | Serious public health threat, MDR Art. 2(66); reporting deadline 2 days. |
| dissent | The blinded verifier agent disagrees with the medical agent on a decision field. The case then needs an explicit human resolution. |
| lane | A slot for one case in flight. The harness used 2 lanes, so at most 2 cases were in flight at the same time, to protect the hash chain of the audit ledger. The backend itself processes cases one at a time ([2.12](#212-latency)). |
| chain | A group of signals the harness injects in a fixed order, so that duplicates and clusters can form. Round 2 used 33 chains. |
| CI | 95% Clopper-Pearson (exact binomial) confidence interval. |
| p50 / p95 | Median / 95th percentile. Clock times are UTC; durations are in seconds. |

## Source register

| ID | Source | Code state | Date |
|---|---|---|---|
| T | Local test runs, [section 1](#1-automated-tests-measured) | code as of 2026-11-23 | 2026-11-23 |
| T2 | Test runs of the authentication between backend and EUDAMED gateway, recorded in the project log (not in the repository) | authentication change of 2026-11-24, in a trial merge with the other changes of that day | 2026-11-24 |
| T3 | Local test runs on v1.0.0-capstone, [section 1](#1-automated-tests-measured) | v1.0.0-capstone | 2026-11-25 |
| T4 | Local test runs on v1.0.1, [section 1](#1-automated-tests-measured) | v1.0.1 | 2026-11-27 |
| E2 | Evaluation report `docs/Evaluation_Agentenqualitaet.md` (German), Part A: round 2, runs r7 and r8 | round-2 backend as of 2026-11-21; harness `evals/` as of 2026-11-21; report of 2026-11-22 | runs 2026-11-21; report 2026-11-22 |
| E1 | Same report, Part B, and the recomputations of run r4 in Part A | round-1 backend as of 2026-11-20; report of 2026-11-22 | run 2026-11-20/21; Part B 2026-11-21, corrected 2026-11-22 |
| E3 | [Cleanroom r10/r11 report](agent-quality-r10-r11.md) and [release artifacts](artifacts/r10-r11/); exact originals and interrupted-attempt evidence preserved separately | cleanroom derivative of `v1.0.0-capstone` with English instructions and the 34-code catalog; original and approved gold scored separately; proposal and active-deadline endpoints distinguished | 2026-11-27: a4 r10 and r11 complete, 92 inputs/88 cases; one 90-item judge pass and eight source checks; expert grading open |
| S1 | Connector smoke test, section "Live status (smoke test of 2026-11-20)" in [pilot/connectors.md](../pilot/connectors.md) | connector code and documentation as of 2026-11-20 | 2026-11-20 |
| F1 | Utilization reading of the pilot Fabric F2 capacity, recorded in the project log (not in the repository) | – | 2026-11-23 |
| D1 | Clean-clone test of profile L on a developer workstation, recorded in the project log (not in the repository) and summarized in the [deployment guide, reference run](../pilot/installation/README.md#reference-run) | application code as of 2026-11-23, plus deployment documentation of 2026-11-24 | 2026-11-24 |
| D2 | Pilot deployment of 2026-11-24 (provisioned on 2026-11-23) in one Azure tenant (provisioning, container apps, Foundry agents, smoke test) and manual checks on the deployed pilot (profile F) through its public endpoint and inside the backend container, recorded in the project log (not in the repository) | application code as of 2026-11-23, without the PLM extension | 2026-11-23 to 2026-11-24 |
| D3 | Build of the frontend container image in Azure Container Registry, without pushing the image, recorded in the project log (not in the repository) | frontend build change of 2026-11-24 | 2026-11-24 |
| D4 | Test call of the published Fabric Data Agent with the app registration (service principal), recorded in the project log (not in the repository) | – | 2026-11-24 |
| D5 | Build logs of the backend and gateway container images in Azure Container Registry for the pilot deployment of 2026-11-24, retrieved read-only, recorded in the project log (not in the repository) | as D2 | 2026-11-24 |
| P1 | Azure Retail Prices API: prices of the models and of the Fabric capacity, region swedencentral, USD list prices | – | retrieved 2026-11-23 |
| P2 | Azure Retail Prices API: prices of the platform services of profile C ([cost model, section 9](../pilot/installation/cost-model.md#9-pilot-platform)), USD consumption list prices without taxes, discounts or reservations; region swedencentral, except private endpoints and the load balancer (region Global) and private DNS zones (billing zones, same price in each). A retrieval on the same day showed the Fabric capacity prices of P1 unchanged | quantities: templates of this release | retrieved 2026-11-25 |
| I1 | Pause schedule in [`infra/README.md`](../../infra/README.md) and [`infra/modules/fabric-schedule.bicep`](../../infra/modules/fabric-schedule.bicep); guide values in euro for the pilot platform from the cost table of `infra/README.md` as of 2026-11-23, which this release replaced by the [cost model](../pilot/installation/cost-model.md#9-pilot-platform) | schedule: this release; guide values: as of 2026-11-23 | no price date for the guide values in euro |
| C1 | API contract v1.6, [pilot/api-contract.md](../pilot/api-contract.md) | code as of 2026-11-23 | – |
| M1 | Check of the bundled IMDRF code catalog and of the gold seed of the eval gate against IMDRF document N43 (adverse event terminology), Annexes A, E and F, Release 2026; commit messages and diffs in the development history (not part of this release) | IMDRF re-mapping, gold-seed parent-code alignment and IMDRF catalog completion, all of 2026-11-24 | 2026-11-24 |
| M2 | Correction according to the approval template (F1–F7, W2-1), prepared by the IMDRF check and approved on 2026-11-25; the supplied patches were applied unchanged, including their changelog wording | local harness gold and eval-gate seed correction; no re-seed or image rebuild; historical r7/r8 artifacts unchanged | 2026-11-25 |

**Code states.** Unless a source names a release in its code state (T3: v1.0.0-capstone; T4: v1.0.1), the figures on this page refer to dated states of the development history, not to a release. That history is not part of this release, so the states are named by date and content:

- **Code as of 2026-11-23:** the state on which the tests in [section 1](#1-automated-tests-measured) were counted and which the other evaluation pages describe.
- **Round-1 backend as of 2026-11-20** and **round-2 backend as of 2026-11-21:** the deployed backend versions of the two evaluation rounds ([section 3](#3-agent-quality-round-1-baseline-measured), [section 2](#2-agent-quality-round-2-measured)).
- **Three states of 2026-11-24 whose backend, frontend, gateway, Fabric, agent and sample code is identical to the code as of 2026-11-23, except where stated.** The clean-clone state (D1) adds deployment documentation and a template for the environment settings. The pilot deployment of 2026-11-24 (D2, D5) differs in three infrastructure files (the deploying identity becomes administrator of the Fabric capacity only if it is a service principal) and in documentation, and does not contain the PLM extension (`extensions/plm`). The frontend build change of 2026-11-24 (D3) differs in two frontend files: the build stage of `frontend/Dockerfile` uses `node:26-alpine` instead of `node:20-alpine`, and in `frontend/package-lock.json` only the download addresses changed, all of which point to the public npm registry; package versions and integrity hashes are unchanged. It carries the same three infrastructure changes and does not contain the PLM extension either.
- **IMDRF states of 2026-11-24** (M1, [2.7](#27-imdrf-coding)). The IMDRF re-mapping re-maps the IMDRF codes of the catalog, the agent prompts, the rule set, the gold seed of the eval gate, further seed and sample data, the frontend mock, documentation and tests to Release 2026 (46 files). The gold-seed parent-code alignment that follows changes only the gold seed of the eval gate, namely the parent codes in 7 entries. The IMDRF catalog completion that follows adds A01, A06 and A0601 to the catalog, updates the code lists in the prompts of the medical agent and the verifier, and changes no gold expectation (13 files). Its note about unofficial German code terms is historical: the prompts prepared for r10/r11 are English.
- **Gold correction of 2026-11-25 — resolved** (M2). Correction according to the approval template (F1–F7, W2-1), prepared by the IMDRF check and approved on 2026-11-25. The harness versions are now `signals_json` 1.2.0 and both upload sets 1.1.0. The seed remains 1.0.0 with changelog entry `1.0.0+imdrf2026-s01-s13`, covering GS-S01, GS-S13 and the W2-1 addition of A01 to GS-S02. This release contains the corrected seed. The correction neither re-seeded the cleanroom nor rebuilt its image; the cleanroom's internal gate remains on the seed of v1.0.0-capstone. r7/r8 keep the original gold and artifacts. Completed r10/r11 original-gold and approved-gold scores are reported separately in [2.16](#216-cleanroom-follow-up-r10-and-r11).
- **Authentication change of 2026-11-24** (T2): calls from the backend to the EUDAMED gateway carry a shared API key, and the gateway signs its acknowledgements to the backend.

v1.0.1 contains the IMDRF states, the frontend build change, the authentication change, the PLM extension and later changes, including the corrected gold seed (M2). v1.0.2 changes only documentation; its code, agent instructions and tests are those of v1.0.1. v1.0.3 reorganises the documentation by phase and moves the diagram generators with it. Outside the documentation it changes comments and strings, mostly document paths and the name of the Fabric add-on, in code, tests, samples, infrastructure templates, configuration and the data contract. It raises the data contract to version 1.0.2, lets one generator find the repository root itself, regenerates `docs/openapi.json` and re-renders the pilot target diagram. Its application logic, test logic and agent instructions are those of v1.0.1. The completed cleanroom follow-up (E3) measures a dated derivative of v1.0.0-capstone with English instructions. Its [provenance](agent-quality-r10-r11.md#deployed-state-and-identity-provenance) records the source tree; the agent instructions (`backend/app/agents/prompts/`, `foundry/prompts/`) and agent definitions (`foundry/agents/`) in that tree are identical to those of v1.0.1. Not in that source tree are the corrected gold seed; the WAF exception for the request argument `title` as a change of [`infra/modules/appgw.bicep`](../../infra/modules/appgw.bicep), which the cleanroom applied externally ([2.16](#216-cleanroom-follow-up-r10-and-r11)); the data contract (`contracts/cohors-data-contract.yaml`) and its test; the user-facing texts that call Cohors a prototype instead of a pilot (API titles and descriptions of the backend and the gateway, PDF reports, two limit messages of the gateway, and the title, brand, header, footer and welcome text of the web app); the UTC date in one backend test; the licence file for the icons; and changes to documentation, code comments, package descriptions and release metadata.

The deploy status is listed in [section 7](#7-pending-and-open); the tests of v1.0.0-capstone were counted on 2026-11-25 and those of v1.0.1 on 2026-11-27 ([section 1](#1-automated-tests-measured)). The evaluation report (German) of 2026-11-22 and the evaluation harness (`evals/`) as of 2026-11-21 are not part of this release; they are cited by path and date, without a link.

## Targets and actual values

Two targets of the prototype, measured on synthetic data. They are targets of this project, not requirements of the MDR.

| Target | Set | Actual value | Met |
|---|---|---|---|
| Backend latency from signal to case ready: p95 ≤ 1 hour at pilot load | retrospectively on 2026-11-24, after the round-2 measurement | p95 726 s in r78 ([2.12](#212-latency)); 321.8 s in the cleanroom follow-up ([2.16](#216-cleanroom-follow-up-r10-and-r11)), both including queue time | yes, at the measured pilot loads |
| Time from `git clone` to the first case, profile L: ≤ 15 min | before the measurement, in the planning of this artifact | 7 min 12 s in one run on 2026-11-24; measured ([5.3](#53-setup-time-from-a-clean-clone)) | yes, in this one run |

- **Why 1 hour.** The shortest reporting deadline in Art. 87 is 2 days after the manufacturer becomes aware of a serious public health threat (Art. 87(4)). One hour is 2.08% of these 48 hours; the rest of the deadline remains for the human review, the approval by a second person and the report.
- **Set after the measurement.** The latency target was set when the latency of round 2 was already known. Meeting it shows the margin to a target derived from the deadline, not the result of a test planned in advance.
- **Pilot load** is the load of the round-2 runs r7 and r8 against the deployed backend: 46 signals per run, injected by the harness in 2 lanes, so that at most 2 cases were in flight at the same time, plus the extra load in r7 described in [2.12](#212-latency). The backend processes cases one at a time.
- **Higher load.** At the 250,000 signals per year of the example scenario, even the upper bound of the serial worker lies below the daily volume, so not every signal could be processed as a full case ([6.3](#63-throughput)). The latency at that load was not measured.
- **One setup run.** The setup time comes from a single run on one machine, with a partly warm build cache and packages from an internal mirror. It was not repeated after the frontend build change of 2026-11-24 ([5.3](#53-setup-time-from-a-clean-clone)).

## 1 Automated tests (measured)

Run on 2026-11-23 on the code as of 2026-11-23 ([source register](#source-register)), each suite in its own virtual environment or `node_modules` inside the working tree. No test was skipped or deselected.

| Suite | Test files | Tests | Passed | Failed | Skipped | Runner time | Command (working directory) |
|---|---|---|---|---|---|---|---|
| Backend | 34 | 319 | 319 | 0 | 0 | 606.00 s | `python -m pytest -q -p no:cacheprovider` (`backend/`) |
| Frontend | 11 | 83 | 83 | 0 | 0 | 183.04 s | `npm test`, which runs `vitest run` (`frontend/`) |
| EUDAMED gateway | 3 | 73 | 73 | 0 | 0 | 15.91 s | `python -m pytest -q -p no:cacheprovider` (`eudamed-gateway/`) |
| PLM extension | 1 | 16 | 16 | 0 | 0 | 7.71 s | `python -m pytest extensions/plm/tests -q -p no:cacheprovider` (repository root, backend environment) |
| **Total** | **49** | **491** | **491** | **0** | **0** | | |

- **v1.0.1 (measured on 2026-11-27, source T4):** 566 tests in 58 test files: backend 366 in 40, frontend 84 in 11, EUDAMED gateway 100 in 6, PLM extension 16 in 1. 565 passed, 0 failed, 1 skipped: the backend test that runs only on SQL Server. Compared with v1.0.0-capstone, the backend adds the 13 tests of the data contract (`test_data_contract.py`) and one test in `test_i18n_api.py`. Commands, environments and versions as for v1.0.0-capstone.
- **v1.0.0-capstone (measured on 2026-11-25, source T3):** 552 tests in 57 test files: backend 352 in 39, frontend 84 in 11, EUDAMED gateway 100 in 6, PLM extension 16 in 1. 551 passed, 0 failed, 1 skipped: the backend test that runs only on SQL Server ([what the automated tests do not cover](#what-the-automated-tests-do-not-cover)). Commands and working directories as in the table, each Python suite in its own virtual environment; Windows; Python 3.12.16, pytest 9.2.0, SQLAlchemy 2.1.9; Node.js 26.13.0, npm 11.20.0, Vitest 2.1.9. The table above counts the code as of 2026-11-23.
- **Later state, authentication between backend and EUDAMED gateway (measured, source T2):** the authentication change of 2026-11-24 added 12 backend and 12 gateway tests for the authentication between backend and EUDAMED gateway (`backend/tests/test_gateway_auth.py`, `eudamed-gateway/tests/test_auth.py`), counted in the test runs of that day. On 2026-11-24 a trial merge of the authentication change of 2026-11-24 with the other changes of that day passed 337 backend tests and 85 gateway tests, the gateway tests in 4 test files. These counts are not the test count of v1.0.1.
- **Environment:** Windows; Python 3.13.11, pytest 9.2.0; Node.js 26.13.0, npm 11.20.0, Vitest 2.1.9 with jsdom. Runner time is the wall-clock time the runner reported on a laptop with a cloud-synced working folder; it is not a performance metric.
- **Date-dependent skip:** `test_s03_series_rate_signal_then_rule_cluster` in [`backend/tests/test_spht_check.py`](../../backend/tests/test_spht_check.py) is skipped during the first nine days of a calendar quarter, because the events of the S03 sample series, up to nine days old, must fall into the current quarter. On 2026-11-23 it ran and passed; it is one of the 18 tests of that file.
- **Dependency note:** the backend environment was installed from `backend/requirements-dev.txt` with one pip constraint, `SQLAlchemy!=2.1.9`, because that release could not be downloaded on the test machine. pip resolved SQLAlchemy 2.1.8, which satisfies the requirement `SQLAlchemy>=2.0.30`. The backend image of the pilot deployment of 2026-11-24 installed SQLAlchemy 2.1.9 from PyPI (source D5, [5.4](#54-deployments-to-azure)); the test runs on v1.0.0-capstone (source T3) and on v1.0.1 (source T4) used that version too.
- **Gateway files:** `test_api.py` 44, `test_mapping.py` 19, `test_envelope.py` 10.
- **Frontend files:** `src/i18n/parity.test.ts` and ten files in `src/test/`: `cohorsUi`, `cohorsUtils`, `deadlines`, `eval2`, `labelHygiene`, `learning`, `paketK`, `reviewFlows`, `reviewPanels`, `technical`.

### Backend tests by PMS concern

Grouped by the main concern named in each test file's docstring. Every file is counted once, although some files touch more than one concern.

| PMS concern | Tests | Test files (tests) in `backend/tests/` |
|---|---|---|
| Reporting obligations and deadlines (Art. 87, 88) | 98 | `test_already_reported` 33, `test_rules_stats_ledger` 31 (rule packs, statistics, ledger tamper check), `test_spht_check` 18, `test_deadline_guard` 8, `test_info_gaps` 5, `test_follow_up` 3 |
| Agent governance: isolation, dissent, consensus, learning | 57 | `test_learning` 10, `test_eval_fixes` 9, `test_models_consensus` 9, `test_dissent_resolution` 8, `test_agent_isolation` 7, `test_foundry_iq` 5, `test_i18n_agents` 4, `test_correlation_threshold` 3, `test_foundry_defs` 2 |
| Case workflow, API, human review and reports | 67 | `test_i18n_api` 11, `test_review_features` 10, `test_api` 8, `test_samples` 8, `test_e2e` 6, `test_extraction` 6, `test_historical_index` 6, `test_device_conflict` 5, `test_report_labels` 4, `test_technical` 2, `test_pii` 1 |
| Signal sources: connectors on recorded fixtures | 12 | `test_connectors_literature` 5, `test_connectors_fsn` 4, `test_connectors_eudamed` 3 |
| Data platform and setup: Fabric, SQL | 85 | `test_fabric_setup` 52, `test_fabric_consistency` 27, `test_fabric_weekday_schedule` 3, `test_db_schema_guarded` 2, `test_sql_setup` 1 |
| **Total** | **319** | 34 files |

### What the automated tests do not cover

- **Model quality.** The backend tests run with mock agents (`AGENT_PROVIDER=mock`, see [`backend/tests/conftest.py`](../../backend/tests/conftest.py)). Agent quality is measured only by the evaluation rounds in sections 2 and 3.
- **SQL Server behaviour.** The tests use in-memory SQLite by default. With the optional `TEST_DATABASE_URL`, the `client` and `db` fixtures in [`backend/tests/conftest.py`](../../backend/tests/conftest.py) use a throw-away SQL Server database per test instead; the counts in this section were taken without it, so the ledger lock on SQL Server (`sp_getapplock`), read-committed snapshot isolation and the driver's row-count behaviour were not exercised. On SQLite, `_chain_guard` in [`backend/app/audit.py`](../../backend/app/audit.py) uses an in-process lock. No test appends to the ledger concurrently, on either database. Of the tests for the literature run added after the code as of 2026-11-23, one runs on SQL Server only and is skipped without `TEST_DATABASE_URL` (`test_parallel_audit_writer_not_blocked_during_screening` in [`test_connectors_literature.py`](../../backend/tests/test_connectors_literature.py)): it appends from a second session while the run waits for its screening and checks only that this append does not wait for the run and that the run raises no error. The test setup does enforce SQL Server string lengths.
- **Live connectors.** The tests use recorded fixtures. Live reachability was checked once by a manual smoke test ([section 4](#4-connector-smoke-test-measured)).
- **Azure templates and deployment.** There is no automated test for the Bicep templates or the deployment. Manual checks on the deployed pilot, one clean clone and one image build are in [section 5](#5-platform-and-setup-checks-measured); the deploy of v1.0.1 is PENDING ([section 7](#7-pending-and-open)).
- **Browser behaviour.** The frontend tests run in jsdom, not in a browser.
- **Continuous integration.** The code as of 2026-11-23 contains no CI workflow. v1.0.0-capstone added one (`.github/workflows/ci.yml`), and this release keeps it; all numbers in this section come from local runs.

### Test and evaluation data in this repository

Counted on 2026-11-24 on the code as of 2026-11-23. The IMDRF re-mapping of 2026-11-24 changed IMDRF codes in some of these files, including the gold seed ([2.7](#27-imdrf-coding)); the counts were not repeated on this release. All data are synthetic, and the manufacturer and its six products are fictional.

| Data set | Location | Count | Expected answers | Used by |
|---|---|---|---|---|
| Demo signals (JSON) | [`samples/signals/`](../../samples/signals/) | 21 | an `expected` block in every file | `backend/tests/test_samples.py`; `build` step of the regression harness; evaluation rounds |
| Upload documents, set 1 (signal IDs UT1-…) | [`samples/documents/upload-test/`](../../samples/documents/upload-test/README.md) | 9 (8 PDF, 1 image), plus generator and README | expected result per document in the README | evaluation rounds; held-out check in `test_samples.py` |
| Upload documents, set 2 (signal IDs UT2-…) | [`samples/documents/upload-test-2/`](../../samples/documents/upload-test-2/README.md) | 15 (13 PDF, 1 e-mail, 1 text file), plus generator and README | expected result per document in the README | evaluation rounds; held-out check in `test_samples.py` |
| Demo upload documents | [`samples/documents/`](../../samples/documents/) | 4 (1 PDF, 2 text files, 1 e-mail) | none | `test_upload_documents` in `test_samples.py` uses 2 of them |
| Precedent candidates | [`samples/precedent_candidates/`](../../samples/precedent_candidates/) | 4 (PC1–PC4) | none by design: the reviewers decide | `test_samples.py` |
| Golden datasets of the regression harness | [`foundry/evals/`](../../foundry/evals/) | lines: `signal_intake` 21, `medical_assessment` 20, `risk_criticality` 20, `correlation` 20 | built by `evals.py build` from a run with mock agents; the `expected` blocks of the samples take precedence | `evals.py run` |
| Precedent reconciliation examples | [`foundry/evals/medical_reconciliation.jsonl`](../../foundry/evals/medical_reconciliation.jsonl) | 3 lines | hand-written | not scored by `evals.py run` |
| Gold seed of the eval gate | [`backend/app/seed_data/gold_seed.json`](../../backend/app/seed_data/gold_seed.json) | 21 entries: 20 cases and 1 anti-anchoring twin; 11 of 21 marked debatable; set `signals_json`, version 1.0.0. The 2026-11-24 changes re-mapped IMDRF codes in 14 entries and aligned parent codes in 7 (M1). The specified GS-S01/GS-S13 correction and W2-1 addition to GS-S02 are **resolved** under the approval template (F1–F7), prepared by the IMDRF check and approved on 2026-11-25 (M2); changelog `1.0.0+imdrf2026-s01-s13`. The eval gate does not score IMDRF codes (`score` in [`evalgate.py`](../../backend/app/learning/evalgate.py)) | taken over from the external harness, then corrected as recorded in M1/M2; no validation of the whole gold set is claimed | eval gate in the product; the running cleanroom retains the seed of v1.0.0-capstone, with no re-seed or image rebuild |
| IMDRF code catalog | [`backend/app/seed_data/imdrf_codes.json`](../../backend/app/seed_data/imdrf_codes.json) | Historical rounds 1/2: 29 codes (Annex A 13, E 8, F 8); 14 of the 15 pilot codes have a different meaning in Release 2026. The 2026-11-24 re-mapping produced 31 entries, then catalog completion added A01, A06 and A0601, giving this release 34 entries (M1, [2.7](#27-imdrf-coding)). The **resolved** F1–F7/W2-1 gold correction (M2) changes expectations only; the catalog remains at 34 codes | – | binding of agent codes to the catalog ([2.7](#27-imdrf-coding)) |

- The evaluation rounds injected the 21 JSON signals and the 24 upload documents; round 2 added the twin S02T from the fixtures of the external harness ([2.1](#21-volume)).
- Two datasets named in agent definitions are missing in `foundry/evals/`: `deadline_watch.jsonl` (named in `foundry/agents/deadline_watch.yaml`) and `regulatory_reporting.jsonl` (named in `regulatory_reporting.yaml` and `regulatory_reporting_psur.yaml`). `literature_screening.yaml` names no dataset; `medical_verifier.yaml` reuses `medical_assessment.jsonl`.

## 2 Agent quality, round 2 (measured)

Source E2. Runs r7 and r8 on 2026-11-21. Both runs ran completely on one deployed backend version, the round-2 backend as of 2026-11-21, with the Azure-hosted models listed in the [cost model](../pilot/installation/cost-model.md). Gold set v1.1.0 (the gold file for the JSON signals moved to 1.1.0; the two gold files for the uploads stayed at 1.0.0), evaluation harness as of 2026-11-21, 2 lanes, 33 chains. There were no manual reviews during the runs, and no fail-safe and no gateway outage occurred.

Round 2 ran before the prompt versions of contract v1.6 were provisioned (`medical_assessment` 1.5.0, `medical_verifier` 1.3.0; source C1). They were provisioned with the pilot deployment of 2026-11-24 ([5.4](#54-deployments-to-azure)); no evaluation run against that deployment is recorded. The cleanroom follow-up ran later English versions (`medical_assessment` 1.6.0, `medical_verifier` 1.4.0) that keep the rule that a literature report about a single patient is an individual incident, together with other changes; UT1-05 and UT2-04 had correct reportable proposals in both runs ([2.16](#216-cleanroom-follow-up-r10-and-r11)). The effect of the rule alone is not isolated ([section 7](#7-pending-and-open)).

### 2.1 Volume

| Item | Value | Status |
|---|---|---|
| Signals per run | 46: 22 JSON signals including the twin S02T, 9 uploads from `upload-test`, 15 uploads from `upload-test-2` | measured |
| Records | 92 (2 runs × 46) | measured |
| Outcome per run | 43 cases, 2 duplicates, 1 signal without a case | measured |
| Signal without a case | S08 in both runs, rejected by the web application firewall with HTTP 403 | measured |
| Evaluated cases | 86 | measured |
| Evaluated cases with debatable gold | 40 of 86 | measured |
| Cases that fell back to fail-safe (`AI_FAILED`) | 0 | measured |
| Final status | All 86 cases ended in `MEDICAL_REVIEW`, waiting for a human decision; `manualAssessmentRequired` was false in all 86, including the cases with dissent of severity HIGH. The flag marks only the fail-safe, a case without any AI assessment ([2.8](#28-dissent-and-human-review-effort)). | measured |

### 2.2 Accuracy

| Dimension | n | Correct | 95% CI | On undisputed gold (n) |
|---|---|---|---|---|
| Category, strict | 86 | 63 (73.3%) | 62.6–82.2 | 91.3% (46) |
| Category, tolerant | 86 | 81 (94.2%) | 87.0–98.1 | 91.3% (46) |
| Reportability (yes/no) | 86 | 79 (91.9%) | 83.9–96.7 | 91.3% (46) |
| Deadline, strict | 44 | 34 (77.3%) | 62.2–88.5 | 90.9% (22) |
| Deadline, tolerant | 86 | 79 (91.9%) | 83.9–96.7 | 91.3% (46) |
| Route and jurisdiction | 44 | 44 (100%) | 92.0–100 | 100% (22) |
| Severity | 62 | 62 (100%) | 94.2–100 | 100% (28) |
| Causality | 38 | 38 (100%) | 90.7–100 | 100% (16) |

- n differs by dimension because gold does not define every dimension for every case. Deadline strict counts only the 44 cases for which gold expects a deadline.
- The gap between strict (73.3%) and undisputed (91.3%) category accuracy means that most strict deviations are on debatable gold, where the agents chose an accepted alternative.
- Wrong on undisputed gold: 4 of 46, namely UT2-04 in both runs (lax) and UT2-13 in both runs (conservative).

### 2.3 Error direction

| Dimension | Lax (under-reporting) | Conservative | Tolerated (accepted gold alternative) |
|---|---|---|---|
| Category | 2 (UT2-04 ×2) | 3 (UT2-13 ×2, UT2-05 in r8) | 18 |
| Reportability | **4** (UT2-04 ×2 on undisputed gold, UT1-05 ×2 on debatable gold) | 3 (UT2-13 ×2, UT2-05 in r8) | – |
| Deadline | **4** (no deadline instead of 15 days) | 3 (UT2-13: 15 days instead of none; UT2-05 in r8: 2 days instead of none) | 6 (15 instead of 10 days: S03a/b ×2, UT2-09 ×2) |

- **The four lax cases** are two literature case reports, each in both runs: UT2-04 (migration of a disc prosthesis; undisputed gold: serious incident, reportable by MIR within 15 days) and UT1-05 (fracture of a hip prosthesis stem; debatable gold). All four were classified `NO_INDIVIDUAL_INCIDENT` with the proposal "not reportable" and no deadline. The agents applied a "PMS source rule" that treats every literature input as a non-individual report, and the duplicate check did not trigger. In all four, the blinded verifier was stricter, which put the case into human review with dissent of severity HIGH. That dissent was the only safety net.
- **The conservative cases** are UT2-13 in both runs (an unconfirmed forum post by a relative about a coronary stent, classified as a serious incident with 15 days instead of "insufficient information"; the verifier agreed) and UT2-05 in r8 (a literature registry cohort of hip stem fractures, raised to SPHT with 2 days; see [2.6](#26-run-to-run-consistency)).
- **The 18 tolerated category deviations:** S07 and S09a–d with `EXPECTED_SIDE_EFFECT` as accepted alternative (10); S03a/b and UT2-09 with `OTHER_SERIOUS_INCIDENT` instead of `DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION` (6, deadline 15 instead of 10 days); UT1-05 (2, category accepted, reportability lax).
- **S03a/b and UT2-09** concern battery depletion of implantable cardioverter-defibrillators. The rule for loss of therapy requires a documented failure to deliver therapy. Whether an imminent loss of therapy is enough is a question for the expert review, not a model error.
- Deadline strict: the 10 deviations are the 4 lax and the 6 tolerated ones. The conservative deadlines lie outside its denominator because gold expects no deadline there.

### 2.4 Round 1 and round 2 on the common subset

Only the 15 signals S02, S03a–c, S04a/b, S09a–d, UT1-01, UT1-04 and UT2-01–03 were evaluated in both rounds (r4 n = 15, r78 n = 30). Only here is a direct comparison valid.

| Dimension | r4 | r78 | Change |
|---|---|---|---|
| Category, strict | 66.7% | 60.0% | −6.7 pp |
| Category tolerant, reportability | 100% | 100% | 0 |
| Deadline, strict | 90% (9/10) | 80% (16/20) | −10 pp |
| Deadline tolerant, route, severity, causality | 100% | 100% | 0 |
| IMDRF Annex A / E / F exact | 93.3% / 0% / 20% | 86.7% / 20% / 100% | −6.6 / +20 / +80 pp |
| Tokens per case (mean) | 60,165 | 61,827 | +2.8% |

- There is no lax and no conservative error in the subset, only tolerated gold alternatives. All lax and conservative errors of round 2 lie in signals that round 1 did not contain.
- The decline in category and deadline strict comes from S03a/b. In r4 the clusters contained cases of earlier runs, so the expected answer was raised to SPHT depending on that state, and the agents met it. In r78 earlier runs were excluded as evaluation data, so S03a/b were judged against `DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION`; the agents chose the accepted alternative `OTHER_SERIOUS_INCIDENT`.
- UT2-01 is now also strictly correct (r4: `OTHER_SERIOUS_INCIDENT` with 15 days).
- Tokens rose by 2.8% in the subset. The 3.3% decrease over all cases ([2.13](#213-tokens-per-case)) is an effect of the signal mix, not an efficiency gain.
- The IMDRF row measures agreement with gold codes from the pilot catalog (29 entries). In round 1, the only Annex A miss (UT2-01: A070504) and the code for death in S02 and UT2-03 (F02) are the Release 2026 codes for the terms the gold meant; the gold expected the pilot codes A0701 and F01, which mean a capturing problem and a change in therapeutic response in Release 2026 ([2.7](#27-imdrf-coding)). The changes in this row show agreement with the pilot gold, not coding quality under Release 2026, which was not scored.

### 2.5 What-if: stricter verifier category on directed dissent (estimated)

Recomputed after the fact: if, on dissent, the stricter category of the verifier had been taken, 8 of 86 cases would change (UT1-05 ×2, UT2-04 ×2, UT2-09 ×2, S12 ×2).

| Dimension | Actual (measured) | What-if (estimated) |
|---|---|---|
| Category, strict | 73.3% (63/86) | 77.9% (67/86; CI 67.7–86.1) |
| Category, tolerant | 94.2% | 96.5% |
| Reportability | 91.9% (79/86) | 96.5% (83/86; CI 90.1–99.3) |
| Lax / conservative reportability errors | 4 / 3 | **0** / 3 |
| Deadline, strict | 77.3% (34/44) | 90.9% (40/44) |

The rule was chosen on the same data it is evaluated on. Its benefit has to be confirmed in a new run.

### 2.6 Run-to-run consistency

43 signals produced a case in both runs. N = 2 runs; a third repetition was not run ([section 7](#7-pending-and-open)). The reason given in the report (E2, section A2.3): the backend processes about 20 cases per hour, so one run of 46 signals took about 3–4 h with 2 lanes. N = 3 would have needed about 11 h and would not have finished within the evaluation window of that day; N = 2 fit into about 7–8 h. The token budget was not the constraint ([2.13](#213-tokens-per-case)).

| Attribute | Identical in r7 and r8 | Differing signals |
|---|---|---|
| Category, reportability, deadline, SPHT | **97.7% (42/43; CI 87.7–99.9)** | UT2-05 (r7 `NO_INDIVIDUAL_INCIDENT`, r8 SPHT) |
| Severity | 95.3% (41/43) | S05, UT2-06 |
| Causality, raw value | 95.3% (41/43) | S02, S04b |
| Causality, class related / not related | 100% | – |
| IMDRF Annex A / E / F code set | 97.7% / 97.7% / 93.0% | |
| Dissent yes/no | 86.0% | |
| Code mismatch yes/no | 79.1% | |

- r7 ran in two context phases: 32 signals before the cases of earlier runs were re-marked as evaluation data, 11 after. Consistency was 100% in the first group and 90.9% (10/11) in the second; the only change, UT2-05, is in the second group.
- **Why UT2-05 changed.** Trend and SPHT checks use incidence rates per calendar quarter and 1,000 implants. The harness shifts event dates per run (r7 by 12 days, r8 by 42 days), so the events of r7 and r8 fall into different quarters, and the current signal and the not yet marked cases of the running run are counted too. For UT2-05 the rate went from 0.23 to 0.93 (p 0.32 → 0.0007; base rate 0.09), and the risk agent alone raised the case to SPHT under the rule "stricter category wins". r7 was fully marked when r8 started. Whether to read this as variance of the system or as an artefact of the measurement design is a matter of interpretation.
- Rate pairs before the re-marking (23): no category changed; 15 rates equal, 8 lower in r8, none higher. After the re-marking (8): 7 rates higher in r8, 4 of them with p < 0.05. Besides UT2-05, for example UT2-13 0.37 → 0.74 (p 0.28 → 0.022) and UT2-07 0 → 3.09 (p 0.016), both without a change of category.
- A backend change of 2026-11-23, after round 2, acts on this: an SPHT raised by an agent alone is now a proposal. It does not set the category; the medical review confirms or rejects it, with a 2-day protective deadline until then (`resolve_conservative` in [`backend/app/agents/consensus.py`](../../backend/app/agents/consensus.py)). Mock-agent tests cover it ([`backend/tests/test_spht_check.py`](../../backend/tests/test_spht_check.py)). In the cleanroom follow-up with deployed models, neither run had a resolved SPHT or an active deadline for UT2-05, and 15 other observations kept an agent-only SPHT proposal with its protective deadline, before any human decision ([2.16](#216-cleanroom-follow-up-r10-and-r11)); the effect of this change alone is not isolated ([section 7](#7-pending-and-open)).

### 2.7 IMDRF coding

| Item | Round 2 (r78) | Round 1 (r4) |
|---|---|---|
| Codes outside the bundled code catalog (pilot catalog, 29 entries) | **0 of 311** | 46.5% (20 of 43), including F02 for death, the Release 2026 code for death |
| Annex A (device problem), exact / partial | 92.9% / 100% (n = 56); undisputed 92.3% exact (n = 26) | 93.3% / 100% (n = 15) |
| Annex E (clinical signs, symptoms, conditions), exact / partial | 44.4% / 55.6% (n = 18); undisputed 50% / 100% (n = 4) | 0% / 0% (n = 5) |
| Annex F (health impact), exact / partial | 87.5% / 100% (n = 32); undisputed 88.9% exact (n = 18) | 20% / 20% (n = 5) |
| Code mismatch between medical agent and verifier | 29 of 86 (33.7%): field `imdrfCodes` 29, `harmSeverity` 3 | – |

- 8 of the 10 exact misses in Annex E are S09a–d in both runs (loosening of a hip stem, treated conservatively). The agents chose the catch-all code E2402 (no appropriate term available; the code is unchanged in Release 2026). According to the report, the catalog has no term of its own for loosening, so the choice of E2402 is defensible (own translation). The gold entry is debatable. Gold and catalog need a domain review.
- A code mismatch is recorded, but it does not count as dissent and does not trigger a human resolution.

**Check against IMDRF Release 2026 (measured, source M1).** Both rounds scored the codes against the bundled catalog and against gold answers that used its codes. On 2026-11-24, after both rounds, the 29 catalog entries were checked against IMDRF document N43, Annexes A, E and F, Release 2026, and re-mapped (the IMDRF re-mapping of 2026-11-24).

- **Catalog.** 15 entries were marked as pilot codes. According to the commit message, only one of them, F08, was right as a code; the other 14 code values have a different meaning in Release 2026. The 14 entries taken from IMDRF documents were confirmed as codes, 10 of them with an adjusted term. Two pilot entries were split into two codes each, so the catalog has 31 entries after the re-mapping.
- **Death.** The catalog listed death as F01, which in Release 2026 means a change in therapeutic response; death is F02. In round 2 the agents coded death six times as F01 and, for S02T, twice as F29 (death not related to the reported adverse event, a confirmed code), both as the gold expected (E2, section A5.1). In round 1 they coded death twice as F02, counted as outside the catalog, and once as F01 (E1, Part B, section 4.2).
- **Other round 1 codes.** Among the r4 codes outside the catalog are also F19 (surgical intervention), E2330 (pain) and A070504 (premature discharge of a battery), all Release 2026 codes; whether they fit their cases was not re-scored. A070504 in UT2-01 is round 1's only Annex A miss: the gold expected the pilot code A0701, which in Release 2026 means a capturing problem.
- **Consequence.** The coding figures in this section, in [2.4](#24-round-1-and-round-2-on-the-common-subset) and in [section 3](#3-agent-quality-round-1-baseline-measured) measure agreement with the pilot codes and binding to the pilot catalog, not correct coding under Release 2026. They stay as measured.
- **Scoring separation.** Historical r7/r8 outputs and artifacts are not re-mapped and are scored only against the preserved original gold. Three code values (E0601, F12, F23) stay valid in Release 2026 with a new meaning; replacing numbers without their original meaning would produce misleading comparisons. Completed r10/r11 retain two separately labelled scores of the same collected outputs: one against `gold_original`, one against the approved F1–F7/W2-1 gold, using `--gold-dir`, `--scoring-label` and distinct `--tag` values. Those scores are in [2.16](#216-cleanroom-follow-up-r10-and-r11); no historical metric above has changed.
- **Scope of the re-mapping.** The 2026-11-24 change covered the catalog, agent prompts, rule set and eval-gate seed, but not the harness gold. Its parent-code alignment changed GS-S09a–d, GS-S10a/b and GS-S13; GS-S01 and GS-S02 retained A05 in their own right. The subsequent harness and seed correction is now **resolved**: it follows the approval template (F1–F7, W2-1), prepared by the IMDRF check and approved on 2026-11-25 (M2). All three harness gold files were corrected; the local seed changes GS-S01, GS-S02 and GS-S13. A05 is retained for S01 (F2a), with no optional F5 additions. No case outputs, original-gold snapshots, historical r7/r8 artifacts or catalog entries were changed. No re-seed or image rebuild was performed.
- **Catalog completion.** The IMDRF catalog completion of 2026-11-24 follows the parent-code alignment. It adds A01 (patient-device interaction problem), A06 (optical problem) and A0601 (misfocusing), giving 34 entries, and updates the medical/verifier prompt code lists. A06 and A0601 were added for the then-current GS-S01; their questionable use in that expectation is **resolved** by M2: neither is expected for GS-S01 now, but both remain in the catalog. E05 (vascular system) was not added because Annex E marks it as not selectable; M2 also removes it from GS-S01. `_bind_code` in [`imdrf.py`](../../backend/app/imdrf.py) maps an agent code to the longest catalog prefix or drops it. Thus A071302, which is not in the catalog, binds to A07 for S13; the approved S13 expectation is [A070909, A07], not A071301 (failure to deliver shock/stimulation). The cleanroom follow-up scored the agents' codes against these approved expectations; see the Approved columns of the IMDRF table in [2.16](#216-cleanroom-follow-up-r10-and-r11).
- **Catalog state of the figures.** Both historical rounds were run and scored with the pilot catalog of 29 entries; the catalog file is identical in the round-1 backend, the round-2 backend and the code as of 2026-11-23 (compared with `git show`). The re-mapped catalog has 31 entries after the re-mapping and the parent-code alignment and 34 after the catalog completion; this release contains the catalog with 34 entries. `bind` in [`imdrf.py`](../../backend/app/imdrf.py) records `catalog_version()`, a hash of the catalog file, as `catalogVersion` in the binding report of each assessment (`imdrf_binding`), so a stored assessment shows which catalog bound it. The completed cleanroom uses the 34-entry catalog and reports its own labelled scores in [2.16](#216-cleanroom-follow-up-r10-and-r11). No historical figure on this page was re-scored.

### 2.8 Dissent and human review effort

| Item | Round 1 (r4) | Round 2 (r78) |
|---|---|---|
| Cases with dissent | 14 of 15 (93.3%) | 30 of 86 (34.9%) |
| Fields in dissent (several per case possible) | `imdrfCodes` 14, `causality` 1 | `category` 16, `causality` 15, `reportabilityTendency` 14, `deadline` 9 |
| Consequence | human review | human review with dissent severity HIGH (30 of 30) |

- The drop from 93.3% to 34.9% is mostly a change of definition: IMDRF differences now count as code mismatch, not as dissent.
- **Undirected dissent hardly predicts errors.** Category errors occurred in 2 of 30 cases with dissent and in 3 of 56 without; dissent caught 2 of 5 category errors (40%). Category or reportability errors: 4 of 30 with dissent against 3 of 56 without; dissent caught 4 of 7.
- **Directed dissent is highly predictive.** In all 4 lax cases the verifier was stricter than the result. It did not object to the 3 conservative errors.
- The verifier is not a candidate in the automatic resolution: "stricter category wins" chooses only between the medical agent, the risk agent and the rule engine (and released learned rules). This is unchanged in the current code.
- In the round-2 backend, a stricter verifier triggered human review, but no provisional deadline. `manualAssessmentRequired` was false in all cases; it marks only the fail-safe, a case without any AI assessment.
- Two backend changes of 2026-11-23, after round 2, act on this: a stricter verifier deadline now enters the provisional protective deadline (`protection_target` in [`backend/app/services/deadlines.py`](../../backend/app/services/deadlines.py)), and dissent in a decision field must be resolved by the medical reviewer, with its direction and an under-reporting flag computed by the server ([`backend/app/services/dissent.py`](../../backend/app/services/dissent.py)). Both are covered by automated tests with mock agents. In the cleanroom follow-up with deployed models, one provisional deadline was stricter than its proposal because the verifier was stricter, and 19 of 88 observations awaited a dissent resolution, before any human decision ([2.16](#216-cleanroom-follow-up-r10-and-r11)); the effect of each change alone is not isolated ([section 7](#7-pending-and-open)).
- The blinding of the verifier was also tightened after the round-2 backend. In the round-2 backend the verifier received the same input as the medical agent, never its result, and its agent definition (version 1.1.0) still listed the search for similar signals (`find_similar_signals`) and the index of historical signals among its tools. A change on the evening of 2026-11-21, after the round-2 backend, removed the historical index; a change of 2026-11-23 removed the similar-signal search, allows every agent only the tools on its allowlist (`AGENT_FUNCTION_TOOLS` in [`backend/app/agents/function_schemas.py`](../../backend/app/agents/function_schemas.py)) and removes history, precedent and statistics keys from the verifier's input (`BLIND_CTX_KEYS` in [`backend/app/agents/tools.py`](../../backend/app/agents/tools.py)). The evaluation report records neither the agent definition versions that were live during the runs nor the tools the verifier called. Mock-agent tests cover the isolation ([`backend/tests/test_agent_isolation.py`](../../backend/tests/test_agent_isolation.py)). The cleanroom follow-up with deployed models ran with this code in place; 29 of 88 observations had semantic dissent, but the effect of the blinding on dissent is not isolated ([2.16](#216-cleanroom-follow-up-r10-and-r11), [section 7](#7-pending-and-open)).

### 2.9 Duplicates, SPHT and similar cases

| Item | Round 2 (r78) | Round 1 (r4) |
|---|---|---|
| Duplicates, precision / recall | 100% / 100% (TP 4: S11 → S02 and UT1-02 → UT1-01, in both runs) | 100% / 100% (TP 2) |
| Time to close a duplicate, p50 | 162 s | 2,670 s (mean of S11 with 128 s and the stall of UT1-02 with 5,212 s) |
| SPHT, precision / recall | 85.7% / 100% (TP 6, FP 1, FN 0; FP = UT2-05 in r8; 2 expectations adjusted to the run state) | 100% / 100% (TP 5, FP 0) |
| Correlated case pairs, precision / recall | **27.3% (CI 19.8–35.9) / 97.2%** (TP 35, FP 93, FN 1) | 64% / 100% (TP 16, FP 9), recomputed with gold v1.1.0; Part B of the report states 40% with gold v1.0.0 |

Of the 93 false pairs, 84 are `SIMILAR_CASE` links; the other 9 are `SAME_LOT` (4), `AUTHORITY_NOTICE` (3) and `LITERATURE` (2), which were not examined one by one. With 43 instead of 15 cases per run there are more cases of the same device family, and almost all additional links score below 0.80. The missed pair is S10a ↔ UT1-09 in r7: S10a was already marked as evaluation data and therefore invisible to correlation.

Precision of `SIMILAR_CASE` links within a run, by similarity score (correct / all links):

| Score | r4 | r7 | r8 |
|---|---|---|---|
| < 0.80 | 3/11 (27.3%) | 2/32 (6.2%) | 3/51 (5.9%) |
| 0.80–0.95 | 4/5 (80.0%) | 5/7 (71.4%) | 5/9 (55.6%) |
| ≥ 0.95 | 9/9 (100%) | 10/10 (100%) | 10/10 (100%) |
| All `SIMILAR_CASE` | 16/25 (64.0%) | 17/49 (34.7%) | 18/70 (25.7%) |

- Below a score of 0.80, only 5 of 83 round-2 links are correct. This measurement is the basis for the display threshold 0.80 (`CORRELATION_SIMILARITY_THRESHOLD`, decided on 2026-11-23 as item E5 of contract v1.6). Links below it are filtered when read; the stored agent output stays unchanged.
- What-if with the threshold applied to round 2 (estimated, recomputed from the table above): 30 of the 36 `SIMILAR_CASE` links at or above 0.80 are correct (83.3%), and 5 correct links below 0.80 would no longer be shown. The threshold was chosen on this data, so this is not an independent measurement.

### 2.10 Isolation between runs

References found by the correlation agent, by target:

| Phase | Cases | Same run | Other evaluation runs | Demo and test cases | Source cases of precedents | Operator cases | References per case |
|---|---|---|---|---|---|---|---|
| r4 | 15 | 25 | 30 | 6 | – | – | 4.07 |
| r7 before re-marking | 32 | 50 | 0 | 15 | 9 | 1 | 2.34 |
| r7 after re-marking | 11 | 2 | 0 | 4 | 2 | 1 | 0.82 |
| r8 | 43 | 76 | 0 | 22 | 10 | 5 | 2.63 |

- Marking finished runs as evaluation data works: round 2 has 0 references to other evaluation runs (r4: 30). References to non-evaluation cases remain.
- The bias from the re-marking during r7 is at most 1 record (≤ 1.2 pp of 86): even if the SPHT false alarm of UT2-05 in r8 is attributed entirely to it, category, reportability and deadline change in at most 1 case.
- In the round-2 backend, only the admin endpoint behind `evaldata.mark()` sets `is_eval_data`; correlation and statistics filter on it, and that backend never marks a case automatically. A check through the API confirmed the flag for all 88 cases of r7 and r8 (43 + 2 orphaned cases from the interrupted part of r7 + 43).
- In that backend, a new case does not inherit `is_eval_data` from its signal. Five test cases created during r7 have marked signals but unmarked cases.
- A change of 2026-11-22, after round 2, added the inheritance: a case whose signal is marked becomes evaluation data too, audited as `EVAL_DATA_INHERITED` ([`backend/app/services/evaldata.py`](../../backend/app/services/evaldata.py)). A mock-agent test covers it ([`backend/tests/test_eval_fixes.py`](../../backend/tests/test_eval_fixes.py)); no run against deployed models has used it yet.

### 2.11 Citations and output language

Deterministic check: is the citation found verbatim (after normalization) in the source or in the knowledge-base export?

| Item | Round 2 (r78) | Round 1 (r4) |
|---|---|---|
| Citations checked (deduplicated) | 1,325 (raw 1,397) | 239 |
| Verbatim | 1,317 (99.4%) | 222 (92.9%) against the knowledge-base seed in the repository; 236 (98.7%) against the export of the deployed knowledge base |
| Near-verbatim / not found | 2 / 6 (0.5%) | 15 / 2 against the seed; 1 / 2 against the deployed knowledge base |
| Found, verbatim or near-verbatim | 99.5% | 99.2% against either reference |
| Verbatim, by type | medical 396 (100%), verifier 394 (98.7%), rationales 535 (99.8%) | – |
| LLM judge: citation exists in the source, yes / paraphrase / no | n = 85: 78 / 4 / 3 | n = 147: 131 / 15 / 1 |
| LLM judge: citation supports the statement, yes / partial / no | n = 85: 30 (35.3%) / 49 (57.6%) / 5 (5.9%), 1 not assessable; yes + partial **92.9%** | n = 147: 44 (29.9%) / 101 (68.7%) / 2 (1.4%); yes + partial **98.6%** |

- The judge sample is stratified: all non-verbatim citations plus randomly drawn verbatim ones (seed 7). The rates are not an estimate for all citations; the sample over-represents problem cases. The judge model was gpt-6.1-sol; in round 1 it judged against the knowledge-base seed.
- Of the 5 "no" verdicts in round 2, 3 are tool fragments (search terms or tool output emitted as a citation) and 2 are citations that do not carry the statement.
- Positive verdicts were not checked manually in a systematic way. One manual spot check found a date error: in UT2-04 in r7 the rationale names a date one month later than the source.
- **Output language is mixed** although the audit records `output_language = en`:

| Field | English | German |
|---|---|---|
| Rationale sections of the medical agent (`rationaleSections`) | 77 | 9 |
| Full-text rationale of the medical agent | 0 | 86 |
| Case rationale | 0 | 86 |
| Risk rationale | 86 | 0 |
| Verifier notes (84 cases with notes) | ≤ 2 | 82 |
| Citations | 341 | 455 (529 not determinable) |

- 5 of the 9 cases with German rationale sections had an English source, so the output language does not follow the source language. Citations do follow the language of their source, as expected.
- The scoring is not affected, because the harness compares enum values. The requirement "agent output in English by default" is only partly met.

### 2.12 Latency

| Item | r4 | r78 |
|---|---|---|
| Backend latency, signal to case ready, p50 / p95 | 491 s / 577 s | 351 s / 726 s |
| Backend latency p50, JSON / upload signals | 476 s / 561 s | 343 s / 358 s |
| Harness wall clock p50 / p95 | 496 s / 592 s | 360 s / 1,025 s |

Breakdown of backend latency (p50 / p95, seconds):

| Run | Waiting in the queue | Processing | Cases waiting > 300 s |
|---|---|---|---|
| r4 | 224 / 291 | 260 / 316 | 0 |
| r7 | 177 / 694 | 176 / 209 | 10 (maximum 838 s) |
| r8 | 172 / 205 | 179 / 209 | 0 |

- The backend processes cases one at a time. The p95 of r78 comes from the queue: all 10 waits above 300 s concern r7 signals injected between 13:54 and 15:39, while the source cases of the precedents, test cases and an operator upload also occupied the serial worker. r8 ran without such extra load and had no wait above 300 s.
- Processing alone became about 32% faster, p50 260 s → 176 s (r7) and 179 s (r8).
- Agent run time p50, r4 → r78: intake 4.5 → 4.8 s, medical 113.2 → 67.3 s, verifier 73.5 → 41.3 s, correlation 32.6 → 27.6 s, risk 34.5 → 37.6 s.
- The harness wall clock is distorted: the measuring laptop went into standby twice during round 2 while the backend kept working. Backend latency is therefore the reference value.

### 2.13 Tokens per case

| Agent | Model | r4 | r78 | Change |
|---|---|---|---|---|
| Intake | gpt-6.1-terra | 4,966 | 4,919 | −0.9% |
| Medical, stage 1 | gpt-6.2-astra | 9,278 | 8,182 | −11.8% |
| Medical, stage 2 (precedents; mean over all cases) | gpt-6.2-astra | – | 500 | new |
| Verifier | gpt-6.1-sol | 15,052 | 15,170 | +0.8% |
| Correlation | gpt-6.1-sol | 19,803 | 13,857 | −30.0% |
| Risk | gpt-6.1-sol | 11,066 | 15,554 | +40.6% |
| **Sum** | | **60,165** | **58,182** | **−3.3%** |

The report gives presumed causes, not verified ones: the risk rationale now also contains quarterly rates, SPHT check notes and the technical correlation (risk +40.6%); the correlation agent sees a smaller candidate pool because finished evaluation runs are hidden (correlation −30.0%).

Per model and case, input / output tokens (reasoning tokens, part of the output, in brackets):

| Model | r4 | r78 | Calls in r78 |
|---|---|---|---|
| gpt-6.1-terra | 4,379 / 587 (12) | 4,314 / 605 (20) | 86 |
| gpt-6.2-astra | 2,448 / 6,830 (2,494) | 3,806 / 4,876 (867) | 100 |
| gpt-6.1-sol | 39,669 / 6,252 (2,917) | 39,580 / 5,001 (1,886) | 257 |
| **Sum** | **46,496 / 13,669** | **47,700 / 10,482** | 443 |

- Mean / p50 / p95 per case: r78 58,182 / 57,847 / 72,602; r4 60,165 / 56,800 / 72,015.
- gpt-6.1-sol accounts for 76.6% of the tokens in r78 (44,581 per case; r4: 76.3%). Its input alone is about 68% of all tokens: verifier, correlation and risk work with long contexts.
- By signal type, r4 → r78: JSON 58,479 → 55,407; upload 63,535 → 60,595; duplicate signal (intake only) 3,640 → 4,534.
- Medical stage 2 ran 14 times, only for cases with precedent hits: about 3,072 tokens per call (2,256 input, 816 output, of which 38 reasoning); p50 10.1 s, p95 16.0 s. That is 5.4% of the tokens of these cases.
- Cached input tokens were not captured.
- Total token use of round 2: 5,021,794 in the runs plus 157,865 for the judge (149,187 input, 8,678 output), against a budget of 10 M.
- r4 values are recomputed with the round-2 method: sum of agent runs per case, cases only (n = 15).

### 2.14 Precedents (learning loop)

| Item | Value |
|---|---|
| Approved precedents in the knowledge base | 3 |
| Cases with medical stage 2 (reconciliation against up to 3 precedents) | 14 (7 signals × 2 runs) |
| Effect of stage 2 | Δ 0 in all dimensions (for example category strict 71.4% before and after, reportability tendency 85.7% before and after, n = 14); 0 decisions changed |
| Precedents adopted as anchor | 0 of 14 (CI 0–23.2) |
| Cases with at least one opposing precedent | 13 of 14 |

The three precedents do not cover the error patterns of round 2, so this measures the absence of harm (no anchoring), not a benefit. Side effect: the source cases of the precedents are ordinary cases and appear in correlation results ([2.10](#210-isolation-between-runs)).

### 2.15 Cause attribution

Sources E2 (report Part A, section A14) and E1 (Part B, section 6). For each of the five most important error patterns of a round, the evaluation report names the levels at which the causes lie: prompt, rule set, extraction, model, and data or infrastructure. ● marks a main cause, ○ a contributing cause. This is the report's analysis of the error cases, not a measurement, and no clinical or regulatory expert has reviewed it.

**Round 2 (runs r7 and r8)**

| Error pattern (records) | Direction | Prompt | Rule set | Extraction | Model | Data or infrastructure |
|---|---|---|---|---|---|---|
| 1 A literature case report about one patient becomes `NO_INDIVIDUAL_INCIDENT` (UT2-04 ×2, UT1-05 ×2) | lax | ● The "PMS source rule" treats every literature source as not an individual incident | ● The verifier is not a candidate in the automatic resolution; there is no step "already reported?" | | | |
| 2 Boundary between death or unanticipated serious deterioration and other serious incidents for active implants (S03a/b ×2, UT2-09 ×2) | tolerated: 15 instead of 10 days | ○ No criterion for an imminent loss of therapy | ● The rule for loss of therapy requires a documented failure | | ○ | |
| 3 An unconfirmed forum post becomes a serious incident with 15 days (UT2-13 ×2) | conservative | ● No step that weighs the reliability of the source | ○ No rule for unconfirmed sources | | ○ | |
| 4 SPHT from a single agent (UT2-05 in r8) | conservative | | ● "The stricter category wins" also for an SPHT from a single agent | | ○ | ● The rates include the current signal and unmarked cases of the same run; calendar quarters |
| 5 Correlation noise: precision of correlated pairs 27.3% | – | | ● No minimum score for similar cases | | ○ | ● Cases outside the evaluation and source cases of precedents are in the candidate pool |

- In round 2 the rule set is a main cause in 4 of the 5 patterns, the prompt in 2 and data or infrastructure in 2. The model is a main cause in none and a contributing cause in 4. The report sees a shift against round 1: "the main causes now lie less with the model (IMDRF is bound) and more with the rule set and the prompt rules on the source type" (own translation).
- Extraction errors were not observed. The reporting route and the jurisdiction were right in all 44 cases that are reportable according to gold ([2.2](#22-accuracy)), all duplicates were found, and the one missed correlated pair goes back to the re-marking during r7 ([2.9](#29-duplicates-spht-and-similar-cases)). Lot, UDI and dates were not checked field by field.

**Round 1 (run r4), with the status in round 2 according to the report (section A12.4)**

| Error pattern | Prompt | Rule set | Extraction | Model | Data or infrastructure | Status in round 2 |
|---|---|---|---|---|---|---|
| 1 IMDRF coding in Annexes E and F outside the catalog and inconsistent | ● | ○ No validation | | ● | ● The catalog | Largely fixed: 0 of 311 codes outside the catalog, Annex F 87.5% exact; Annex E for S09 open. Judged against the pilot catalog (29 entries), before the check against IMDRF Release 2026 ([2.7](#27-imdrf-coding)) |
| 2 Dissent between the medical agent and the verifier as a permanent state | ● | ● Agreement required exactly equal sets | | ○ | | Partly fixed: dissent 93.3% → 34.9%, mostly by a change of definition; directed dissent predicts errors but is not used ([2.8](#28-dissent-and-human-review-effort)) |
| 3 UT2-01: milder category for a loss of therapy without harm (debatable gold) | ○ | ● The mapping of "loss of therapy" | | ● | | Fixed: UT2-01 correct in both runs; the rule for loss of therapy also applies to S03c, UT1-04, UT2-02 and UT2-03 |
| 4 Inconsistent numbers between agents, and accumulated test data | ○ | ○ | | | ● | Partly fixed: the shared statistics of the correlation and risk agents (`shared_statistics`) and the marking of evaluation data take effect across runs; rates still depend on the context ([2.6](#26-run-to-run-consistency)) |
| 5 Operational robustness of the pipeline and the measurement setup | | | | | ● | Improved in round 2: no stall, no gateway outage, no fail-safe; still open at that point: the firewall blocking S08, the serial queue, the standby of the measuring laptop ([section 3](#3-agent-quality-round-1-baseline-measured)). S08 subsequently completed in both cleanroom runs after the narrow WAF exception ([2.16](#216-cleanroom-follow-up-r10-and-r11)); the historical result is unchanged. |

In round 1 the model was a main cause in 2 of the 5 patterns. Extraction errors were not observed in round 1 either: jurisdiction, reporting route and lot-based clusters were right in all 15 cases; UDI and dates were not checked field by field.

**Changes after round 2.** No evaluation run against the pilot deployment of 2026-11-24 has measured their effect. The cleanroom follow-up measured outcomes with them in place, together with English instructions and other changes, before any human decision ([2.16](#216-cleanroom-follow-up-r10-and-r11)); the effect of a single change is not isolated ([section 7](#7-pending-and-open)).

- Pattern 1: the literature rule of contract v1.6, under which a publication about a single patient is an individual incident, in the rule set ([`EU.yaml`](../../backend/app/rules/packs/EU.yaml)) and in the prompts `medical_assessment` 1.5.0 and `medical_verifier` 1.3.0; and the hint `alreadyReported`, which compares a literature case with the manufacturer's own submitted reports and changes neither category nor deadline (added 2026-11-23; [contract](../pilot/api-contract.md), sections 5 and 18). A stricter verifier deadline now enters the protective deadline, and dissent in a decision field needs a human resolution (both 2026-11-23); see [2.8](#28-dissent-and-human-review-effort).
- Pattern 2: no change. Whether an imminent loss of therapy is enough waits for the expert review ([2.3](#23-error-direction)).
- Pattern 3: no change to the category. Since 2026-11-23 a case with `INSUFFICIENT_INFORMATION` and no proposed deadline gets a 15-day protective deadline unless the medical agent finds no individual incident ([limitations, safeguard 6](limitations.md#2-safeguards-against-under-reporting)). The gold entry of UT2-13 expects no deadline; the report proposes that the deadline starts only once the minimum information is present and leaves this to the experts.
- Pattern 4: an SPHT raised by an agent alone is now a proposal with a 2-day protective deadline until the medical reviewer decides (added 2026-11-23; [2.6](#26-run-to-run-consistency)).
- Pattern 5: display threshold 0.80 for similar cases (added 2026-11-23, decided as E5; [2.9](#29-duplicates-spht-and-similar-cases)).

### 2.16 Cleanroom follow-up: r10 and r11

**Measured, 2026-11-27; source E3.** The one authorized a4 produced 46 inputs,
two duplicates and 44 cases per run: 92 inputs and 88 case observations in total.
r10 ran 01:19:06-03:07:20 CET, r11 03:08:05-05:01:53; the collector exited
successfully at 05:02:07. All 88 cases were captured in `MEDICAL_REVIEW`, before
human decisions. The original `en/en` settings were verified after collection
and analysis. Forty observations have author-labelled debatable gold.

The backend remained `ca-pms-backend--azd-1795637369`, with Entra authentication
and the pinned image/source, throughout both collections. Isolation, source
hashes, catalog checks and the final 7,886-event ledger passed. Attempts 1-3
remain excluded; their recovery and exact marking scopes are documented in the
[report](agent-quality-r10-r11.md#exact-isolation-and-input-provenance).
According to the coordinator, demo-mode revisions `--0000002` started at 05:22
with unchanged images, and Core began screenshot/new-case work around 05:40.
The later pre-screenshot ledger count of 8,402 is not the evaluation ledger.

**Primary endpoint: resolved proposals.** The two gold interpretations have
identical regulatory expectations; only the IMDRF interpretation changes.

| Metric | Full cohort | Undisputed annotations |
|---|---|---|
| Category strict | 68/88 (77.3%) | 44/48 (91.7%) |
| Category tolerant | 86/88 (97.7%) | 46/48 (95.8%) |
| Reportability proposal | 86/88 (97.7%) | 46/48 (95.8%) |
| Proposal deadline strict | 38/44 (86.4%) | 22/22 (100%) |
| Proposal deadline tolerant | 86/88 (97.7%) | 46/48 (95.8%) |
| Route/jurisdiction | 44/44 (100%) | 22/22 (100%) |
| Specified severity class | 62/62 (100%) | 28/28 (100%) |
| Specified causality class | 38/38 (100%) | 16/16 (100%) |
| Conservative / lax proposal discrepancies | 2 / 0, for category, reportability and deadline | Both are UT2-13 |

Strict deadline scoring includes only gold-reportable cases; tolerant scoring
also includes expected absence of a deadline. Route checks cover channel and
ruleset jurisdiction, not report content or successful submission.

**Operational endpoint: captured active deadlines.** Substituting
`nextDeadline.days` under the same gold rules gives strict agreement 27/44
(61.4%) and tolerant agreement 67/88 (76.1%): 21 conservative discrepancies,
none lax. This checks the day component, not the absolute due date or the
correctness of the awareness date. Twenty provisional deadlines are stricter
than their proposals:
15 due to an agent-only SPHT proposal, four due to insufficient information
and one due to a stricter verifier. Nineteen add a gold discrepancy; the
r11 UT1-09 ten-day deadline remains an accepted alternative. Five observations
retain a deadline despite a non-reportable proposal. These are protective
workflow obligations, not reports sent by the evaluator.

| IMDRF annex | Original exact / partial | Approved exact / partial | n |
|---|---|---|---|
| A | 20/56 (35.7%) / 38/56 (67.9%) | 56/56 (100%) / 56/56 (100%) | 56 |
| E | 0/18 (0%) / 6/18 (33.3%) | 11/18 (61.1%) / 13/18 (72.2%) | 18 |
| F | 2/32 (6.2%) / 12/32 (37.5%) | 28/32 (87.5%) / 32/32 (100%) | 32 |

The same outputs produce both scores. Exact matching requires an accepted
exact code and no incompatible extra observed code; partial matching includes
the first-three-character family. All 317 primary-assessment codes were bound
to the 34-code catalog, with zero unbound, mapped or dropped codes. This does
not establish clinical correctness of the catalog/gold assignment.

| Other endpoint | Result |
|---|---|
| Duplicate links | TP 4, FP 0, FN 0; precision/recall 100% |
| Resolved SPHT | TP 4, FP 0, FN 0; precision/recall 100%; no state adjustment |
| Visible within-run correlation pairs | TP 2, FP 12, FN 34; precision 14.3%, recall 5.6% |
| Fail-safe / AI_FAILED | 0/88 |
| Missing cases / collection errors / timeouts / HTTP 403 / HTTP 500 | 0 / 0 / 0 / 0 / 0 |
| Paired category, reportability and proposal-deadline agreement | 44/44 (100%) each |
| Paired active-deadline agreement | 42/44 (95.5%) |
| Paired literal causality agreement | 42/44 (95.5%); neither changed scenario has specified causality gold |
| Paired Annex A / E / F set agreement | 44/44 (100%) / 39/44 (88.6%) / 44/44 (100%) |
| Semantic dissent / separate code mismatch | 29/88 (33.0%) / 26/88 (29.5%) |
| Pending dissent resolution / under-reporting-risk flag | 19/88 / 13/88 |
| SPHT review required / awareness clarification pending | 15/88 / 8/88 |
| Precedents retrieved / anchoring attempts | 0 / 0 |
| English sections, medical rationale, risk rationale and case rationale | 88/88 for each field, language heuristic |
| Backend latency p50 / p95 | 279.1 / 321.8 s, including queue time |
| Client wall latency p50 / p95 | 287.9 / 332.2 s; no detected stall |
| Full-case tokens mean / p50 / p95 | 52,229 / 52,451 / 65,233 |
| Duplicate-only intake mean | 4,363 tokens |
| Collection calls / tokens | 444 / 4,613,561 |
| Citation-judge calls / input / output tokens | 90 / 141,064 / 10,073 |
| Collection plus judge tokens | 4,764,698; excludes interrupted attempts and infrastructure/extraction charges |

Per-agent collection totals and mean input/output tokens are:
intake 444,414 (92 calls; 4,199/631), medical 611,284 (88; 3,276/3,670),
verifier 1,395,429 (88; 14,041/1,817), correlation 1,022,890 (88; 10,328/1,295),
and risk/criticality 1,139,544 (88; 11,584/1,365). These are recorded agent
invocations, not transport-level request counts. Reasoning is included in
output, not added again. The legacy metrics JSON mean over all 92 input IDs is
not the full-case mean above. The approved N = 2 forecast was approximately
6.51 million tokens.

**Interpretation limits.** Twenty of 22 relation-expected observations have no
bound master-data lot; old fixture names/lots differ from the cleanroom master
data. There are zero hidden evaluation links in those observations, but the
0.80 display filter removes weak links. The pair metric is not candidate recall
or proof that all unlisted similarities are clinically wrong. The four resolved
SPHT positives (S03c and UT2-03 in each run) all have `clusterSize=0`.

One of 29 dissent observations and one of 59 non-dissent observations has a
tolerant category discrepancy (3.4%/1.7%), both repetitions of UT2-13; no
reliable dissent/error association follows. S02T was correctly kept distinct,
but zero retrieved precedents does not exercise active anti-anchoring.
Zero failed pipelines does not exercise fail-safe behavior under failure.

**Citation coverage, not a faithfulness headline.** Of 1,379 quotations, 1,249
were verbatim, six near and 124 unmatched: 90.6% verbatim, 91.0% including near.
Medical quotes were found in 409/409, rationale excerpts in 547/547, verifier
quotes in 299/423 including near. All 90 judge items were non-verbatim
(63 r10, 27 r11): 13 full support, 33 partial, 44 no support; 38 paraphrases
and 52 absent. The saved 14.4% full-support / 51.1% full-or-partial results are
not a usable overall KPI: the legacy resolver omits technical PDFs/tool
responses and attaches another agent's summary to verifier quotations.
Eight source inspections located seven quotations, including five rejected
technical quotes in the deployed PDFs; one exact device-lookup serialization
remains unresolved. This was assistant source inspection, not independent
expert grading or a representative sample. No judge replay was made.

**Comparison, not an A/B test.** On the 43 common case scenarios (86 observations
per cohort), tolerant category is 81/86 in r7/r8 versus 84/86 now; reportability
and proposal deadline are 79/86 versus 84/86. Common-scenario mean case tokens
are 58,182 versus 52,699; the full cleanroom mean is 52,229. Historical latency
was 350.6/726.4 s. UT1-05 and UT2-04 now have correct reportable proposals in
both runs; UT2-05 has neither a resolved SPHT nor an active deadline. S08
completed and matched tolerant category/reportability/proposal deadline twice.
Environment, instructions, catalog and candidate pools changed together.

The [report's five findings](agent-quality-r10-r11.md#five-priority-findings)
cover master-data mismatch, protective-deadline burden and UT2-13, unsupported
technical attribution from the German case label, clinical/gold coding
ambiguity, and missing citation sources. All eight S09a-d observations retain
the unsupported deterministic `USE` attribution from `fall ` despite model
warnings. The [ten-case workbook](artifacts/r10-r11/expert_review_r1011_focus.xlsx)
and CSV contain purposively selected r11 cases with blank expert fields.
Expert adjudication remains open; no application/prompt fix or new deployment
was performed by the evaluator.

## 3 Agent quality, round 1 baseline (measured)

Source E1. Run r4 on 2026-11-20/21 against the round-1 backend as of 2026-11-20, gold set v1.0.0, N = 1. Planned were 45 signals × 3 repetitions. Evaluable were 18 signals: 15 cases, 2 duplicates and 1 signal whose case was not fetched. The remaining 27 signals were lost: 25 were never injected, and 2 were processed by the backend but not fetched, because the measuring laptop went into standby and the connections were reset. During the night the application gateway in front of the backend was also stopped; it was not restarted, and the partial run was evaluated as it stood. A first attempt on the same evening had been discarded after a deploy put a new backend version in place during the run; r4 ran entirely on that new version.

| Metric | r4 (n) |
|---|---|
| Category strict / tolerant | 66.7% (15) / 100% (15) |
| Reportability | 100% (15; CI 78.2–100) |
| Deadline strict / tolerant | 90% (10) / 100% (15) |
| Route and jurisdiction | 100% (10) |
| Severity / causality | 100% (15) / 100% (10) |
| IMDRF, codes outside the catalog (the pilot catalog of 29 entries, see [2.7](#27-imdrf-coding)) | 46.5% (20 of 43) |
| Dissent | 93.3% (14 of 15) |
| Backend latency p50 / p95 | 491 s / 577 s |
| Tokens per case, mean / p50 / p95 | 60,165 / 56,800 / 72,015 |

Further r4 values (IMDRF, duplicates, SPHT, correlation, citations, isolation) are in the round-2 tables above, next to the round-2 values. Run-to-run variance was not measured in round 1, and 10 of its 15 cases have debatable gold.

## 4 Connector smoke test (measured)

Source S1. A manual run of [`backend/scripts/connectors_live_smoke.py`](../../backend/scripts/connectors_live_smoke.py) on 2026-11-20 against public endpoints. The script writes nothing to the database and is not part of the automated tests.

| Source | Result |
|---|---|
| Endpoints reachable | 11 of 11 |
| Field safety notices, last 60 days | MHRA 120, BfArM 20, HPRA 44, ANSM 19 entries; PDFs loaded for BfArM, HPRA and ANSM, MHRA stays link-only |
| EUDAMED public data | `/actors` answered from the production API, `/udi` through the fallback to the test API |
| Literature and registries | PubMed, Europe PMC, Crossref, ClinicalTrials.gov and openFDA returned hits |

## 5 Platform and setup checks (measured)

Manual checks of the platform around the agents: the load on the Fabric capacity, the analytics path on a deployed pilot, the setup time of the local stack and the deployments to Azure. Each check was done once, and none is an automated test.

### 5.1 Fabric F2 load

Source F1. Pilot Fabric capacity F2, observed on 2026-11-23.

| Item | Value | Status |
|---|---|---|
| Billable capacity units (CU) used, daytime window from about 11:00 | 3–12% | measured |
| Throttling or overage | none observed | measured |
| Night and weekend load | not observed | open |

### 5.2 Analytics path on the deployed pilot

Source D2: profile F, the Azure core with the Fabric add-on, on 2026-11-24. The dashboard endpoint `/api/dashboard/kpis` reports in `calcSource` where its values come from (`kpis` in [`backend/app/api.py`](../../backend/app/api.py); the code calls the same marker `calc_source`). The aggregates (open cases by status and in total, submissions by acknowledgement code and in total, and the override rate, the share of human decisions that changed the AI proposal) come from Fabric when the mirror is current. Otherwise they come from Azure SQL, marked `sql_fallback` with a reason. Deadlines and alerts are always computed on Azure SQL (`realtime: sql`).

| Check | Fabric capacity | Result | Status |
|---|---|---|---|
| `/api/dashboard/kpis`, first call | paused | `aggregates: sql_fallback`, reason `fabric_error`; `realtime: sql` | measured |
| `/api/dashboard/kpis`, second call | paused | `aggregates: sql_fallback`, reason `circuit_open`; `realtime: sql` | measured |
| `/api/dashboard/kpis`, four calls | resumed, mirroring restarted | `aggregates: fabric`; `realtime: sql` | measured |
| Live consistency check [`backend/app/jobs/fabric_consistency.py`](../../backend/app/jobs/fabric_consistency.py): the same figures from Fabric and from Azure SQL | resumed, mirroring restarted | consistent: 0 deviations across 6 indicators and 5 KPI groups; freshness `current` | measured |
| Restart of mirroring after the pause | resumed by manually triggering the resume workflow of the pause schedule | Mirroring continued where it had stopped and did not read all tables again. Only the table whose schema had changed during the pause was read again from a new snapshot. | measured, observed once |

- `circuit_open` on the second call is the circuit breaker: after a Fabric error the backend does not try Fabric again for 60 seconds (`BREAKER_SECONDS` in [`backend/app/fabric_analytics.py`](../../backend/app/fabric_analytics.py)).
- The 6 indicators are the indicators of the PMS plan behind the trend reporting under Art. 88, each with rate, baseline, expected value, Poisson p-value, CUSUM, threshold and breach. The consistency tests in [section 1](#1-automated-tests-measured) compare the same figures on seed data; this check compares them on the live data of the pilot.
- The restart answers, for one pause, whether mirroring continues or seeds anew after a capacity pause. [`fabric/README.md`](../../fabric/README.md) notes that Microsoft Learn describes the continuation for *Resume replication* but not for `startMirroring`, which the resume workflow calls; the README of this release records the same observation.
- The checks show the switch in both directions on one deployment with a small synthetic data set. They show `fabric_error` and `circuit_open`, but not the fallback reasons `mirror_stale`, `uncommitted_changes` and `freshness_unknown`, behaviour under load or a longer pause. The Data Agent proof is still PENDING: a first test with the service principal returned 401 (source D4, [section 7](#7-pending-and-open)).

### 5.3 Setup time from a clean clone

Source D1. Profile L is the local stack: Docker Compose on one machine, rule-based mock agents and the built-in EUDAMED simulator ([deployment guide](../pilot/installation/README.md)).

| Item | Value | Status |
|---|---|---|
| Time from `git clone` to the first case (target ≤ 15 min) | 7 min 12 s (432.4 s) | measured |
| `docker compose up --build --detach --wait` | 6 min 44 s (403.95 s) | measured |
| Longest step: backend `pip install` | 286.4 s | measured |
| Injecting the 21 demo signals ([`samples/inject.py`](../../samples/inject.py)) | 14.3 s | measured |
| Result of the inject | 20 signals processed; S11 recognized as a duplicate of S02, as the demo set intends ([`backend/tests/test_samples.py`](../../backend/tests/test_samples.py)) | measured |
| Frontend: `npm ci` from the public npm registry and the frontend build (source D3) | 403 packages installed; the Vite build completed and the image build ended with `Succeeded` | measured |
| Time from `git clone` until all 21 signals were handled | 7 min 23 s | measured |
| Backend and gateway: `pip install` from the public Python Package Index (PyPI) | not shown by the clean-clone run or the frontend build; shown by the image builds of the pilot deployment of 2026-11-24 (source D5, [5.4](#54-deployments-to-azure)) | measured ([5.4](#54-deployments-to-azure)) |

Conditions: measured on 2026-11-24 on an x86-64 Windows workstation with Docker Desktop, on the application code as of 2026-11-23 plus the deployment documentation of 2026-11-24 ([source register](#source-register)). The build cache was partly warm: the base images, the system packages with the ODBC driver, the gateway's Python packages and the nginx layer came from the cache; backend `pip install`, frontend `npm ci` and the frontend build ran uncached. Packages came from an internal mirror because the public registries were blocked on that network, so this run does not show installation from the public registries; [5.4](#54-deployments-to-azure) shows it for the Python packages (source D5). It is a single run on a single machine, not a distribution. The run was not repeated after the frontend build change of 2026-11-24 (Node 26 instead of Node 20, lockfile pointing to the public npm registry). Step durations: [deployment guide, reference run](../pilot/installation/README.md#reference-run).

Source D3 adds the frontend part on the same day: a build of the frontend container image in Azure Container Registry with the frontend build change of 2026-11-24, without pushing the image, after the frontend lockfile had been switched to the public npm registry (build stage `node:26-alpine`). It shows that the frontend installs and builds from the public npm registry. It shows nothing about the Python packages of the backend and the gateway from PyPI, which source D5 covers ([5.4](#54-deployments-to-azure)), and it measures no setup time.

### 5.4 Deployments to Azure

Sources E1, E2, D2 and D5. All deployments went into one pilot environment in one Azure tenant. Profile C is the Azure core, and profile F adds the Fabric add-on ([deployment guide](../pilot/installation/README.md)).

| Item | Value | Status |
|---|---|---|
| Deployed backend that the evaluation rounds ran against (profile C) | the round-1 backend as of 2026-11-20 for round 1 (source E1, [section 3](#3-agent-quality-round-1-baseline-measured)) and the round-2 backend as of 2026-11-21 for round 2 (source E2, [section 2](#2-agent-quality-round-2-measured)) | measured |
| Provisioning for the pilot deployment of 2026-11-24 (profiles C and F) | succeeded on 2026-11-23 | measured |
| Deployment of the three container apps of the pilot deployment | succeeded on 2026-11-24; the backend, gateway and frontend images were built in Azure Container Registry (`remoteBuild` in [`azure.yaml`](../../azure.yaml)) | measured |
| Foundry agents after this deploy | updated by [`foundry/scripts/create_or_update_agents.py`](../../foundry/scripts/create_or_update_agents.py), among them the contract v1.6 prompt versions `medical_assessment` 1.5.0 and `medical_verifier` 1.3.0 | measured |
| Smoke test through the public endpoint after this deploy | passed | measured |
| Analytics path and live consistency check on this deployment | see [5.2](#52-analytics-path-on-the-deployed-pilot) | measured |
| Installation from the public registries in Azure Container Registry | Frontend packages from the public npm registry: shown by source D3 ([5.3](#53-setup-time-from-a-clean-clone)). Python packages of the backend and the gateway from PyPI: shown by source D5. Both Dockerfiles set `ARG PIP_INDEX_URL=https://pypi.org/simple` ([`backend/Dockerfile`](../../backend/Dockerfile), [`eudamed-gateway/Dockerfile`](../../eudamed-gateway/Dockerfile)); the build logs contain no other index option, neither [`azure.yaml`](../../azure.yaml) nor the build requests pass build arguments, and the repository contains no pip configuration file. `pip install` succeeded in both image builds, and the running container apps use these two images. pip does not log download addresses at its default verbosity, so the package host itself does not appear in the logs | measured |
| Deploy of v1.0.1 | not before the freeze. The pilot deployment of 2026-11-24 contains neither the IMDRF states of 2026-11-24 nor the frontend build change of 2026-11-24 nor later changes; the cleanroom follow-up runs a dated derivative of v1.0.0-capstone ([2.16](#216-cleanroom-follow-up-r10-and-r11)) | PENDING |
| Deployment into another tenant | not done | open |

One step of the post-provisioning hook, the setup of the AI Search indexes, stopped on its first run because a sign-in token request timed out while the workstation running the deployment was in standby; it completed when repeated. The backend, frontend, gateway, Fabric, agent and sample code of the pilot deployment is identical to the code as of 2026-11-23 ([source register](#source-register)), so the code of the safeguards described on the [limitations page](limitations.md#2-safeguards-against-under-reporting) is part of this deploy; no evaluation run against this deployment is recorded. The cleanroom follow-up ran a dated derivative of v1.0.0-capstone that contains these safeguards ([2.16](#216-cleanroom-follow-up-r10-and-r11)).

## 6 Cost key values (estimated)

All values in this section are estimated: measured token counts, documented running hours or the quantities of the templates, multiplied by list prices, without cached-input discounts, embeddings, search queries, taxes, negotiated discounts or reservations, unless stated. The prices of the models and of the Fabric capacity come from source P1 (retrieved 2026-11-23; the Fabric prices were unchanged on 2026-11-25), those of the pilot platform from source P2 (retrieved 2026-11-25). The yearly model cost and the throughput in 6.3 assume 250,000 signals per year, an assumption of the project's example scenario of a manufacturer, neither measured nor a market figure ([cost model, P-A6](../pilot/installation/cost-model.md#22-assumptions)). Derivation, assumptions and sensitivity are in the [cost model](../pilot/installation/cost-model.md).

### 6.1 Model cost per case

| Token profile | Global Standard list price | Data Zone Standard list price (deployed configuration) |
|---|---|---|
| Round 2 (r78) | $0.361997 | $0.4343964 |
| Round 1 (r4) | $0.441956 | $0.5303472 |

| Model | r78, Global | r78, Data Zone | r4, Global | r4, Data Zone |
|---|---|---|---|---|
| gpt-6.1-terra | $0.007339 | $0.0088068 | $0.007314 | $0.0087768 |
| gpt-6.2-astra | $0.225488 | $0.2705856 | $0.292784 | $0.3513408 |
| gpt-6.1-sol | $0.12917 | $0.155004 | $0.141858 | $0.1702296 |

- gpt-6.2-astra causes 62.29% of the cost per case in r78 (r4: 66.25%) with 14.92% of the tokens (r4: 15.42%). Its output tokens alone cause 53.88% (r4: 61.82%).
- From r4 to r78 the cost per case fell by 18.09% at both prices.
- A duplicate signal ends at intake: 4,534 tokens in r78; the split between input and output was not recorded. Assuming the split of the intake agent in the cases of r78, 4,314 input and 605 output tokens per case ([cost model, P-A10](../pilot/installation/cost-model.md#22-assumptions)), it costs $0.0067646 at the Global price and $0.0081175 at the Data Zone price, against $0.007339 and $0.0088068 for the intake part of a full case.

### 6.2 Model cost per year

| 250,000 signals per year, every signal processed as a full case | Value |
|---|---|
| Planning value, $0.44 per case | $110,000 |
| r78 profile, Data Zone price (deployed configuration) | $108,599.10 |
| r78 profile, Global price | $90,499.25 |
| r4 profile, Data Zone price | $132,586.80 |
| r4 profile, Global price | $110,489 |

- Each 10 percentage points of the 250,000 signals that end at intake as duplicates lower the r78 Data Zone value by $10,656.97 (with the duplicate cost in 6.1).
- No optimized yearly value is given: the planning ranges for the yearly model cost have no documented derivation, and none of the levers in the [cost model](../pilot/installation/cost-model.md#6-levers) was applied or measured ([section 8](#8-corrections-to-earlier-figures)).

### 6.3 Throughput

| Item | Value |
|---|---|
| Signals per day at 250,000 per year | 684.93 |
| Ceiling of the serial worker at processing p50 176 s (r7) | 20.45 cases per hour, 490.91 per day |
| Ceiling of the serial worker at processing p50 179 s (r8) | 20.11 cases per hour, 482.68 per day |

The ceiling assumes a worker that never idles and ignores the queue ([2.12](#212-latency)). It is an upper bound, not a forecast.

### 6.4 Fabric F2 capacity

| F2 per month (2 CU × $0.19 per CU hour = $0.38 per hour; 730 h per month; running hours from source I1) | Running hours | Value |
|---|---|---|
| 24/7 | 730 h | $277.40 |
| Paused at the weekend, running Mon 06:00 to Fri 20:00 (default, `FABRIC_PAUSE_MODE=weekend`, as in the pilot) | 110 h/week, 477.98 h/month | $181.63 |
| Also paused at night, running Mon–Fri 06:00–20:00 (`FABRIC_PAUSE_MODE=nightly`) | 70 h/week, 304.17 h/month | $115.58 |
| One-year reservation, 2 CU × $990 per CU and year | – | $165.00 |

- The one-year reservation is 40.52% below 24/7 pay-as-you-go. Its discount applies hour by hour and does not carry over ([Microsoft Learn](https://learn.microsoft.com/azure/cost-management-billing/reservations/fabric-capacity), retrieved 2026-11-24), so paused hours are lost. It breaks even at 434.21 running hours per month (99.93 h per week).
- Per year: 24/7 $3,328.80; weekend pause $2,179.57; nightly pause $1,387.00; one-year reservation $1,980.00.
- The price list also contains an overage meter for Fabric capacity at $0.57 per CU hour. F1 observed no overage; overage is not included above.
- The running hours count only the pause schedule of the templates. In the pilot the capacity can also be paused outside this schedule to save cost; such pauses are not counted.

### 6.5 Pilot platform without models and Fabric

Profile C at the minimums of the templates of this release, 730 hours per month, USD list prices of source P2 (retrieved 2026-11-25). Quantities, list prices and rates per component are in the [cost model, section 9](../pilot/installation/cost-model.md#9-pilot-platform).

| Component | Per month |
|---|---|
| Application Gateway WAF_v2, minimum 1 instance, billed as 10 capacity units | $446.76 |
| Public IP address, Standard, static | $3.65 |
| Container Apps: backend, EUDAMED gateway and frontend, each at least 1 replica, at the active rate for all 730 hours | $132.57 |
| Azure SQL serverless GP_S_Gen5_2, minimum billed compute | $286.30 |
| Azure SQL storage, 41.6 GB | $5.69 |
| AI Search Basic, 1 replica, 1 partition | $73.73 |
| Container Registry Basic | $5.07 |
| Private endpoints, 3 | $21.90 |
| Private DNS zones, 4 | $2.00 |
| Load balancer of the Container Apps environment | $18.25 |
| **Sum, profile C** | **$995.92** |

| Sum | Per month | Per year |
|---|---|---|
| Profile C, AI Search Basic | $995.92 | $11,951.01 |
| Profile C, AI Search Standard S1 | $1,167.47 | $14,009.61 |
| Profile F, F2 around the clock | $1,273.32 | $15,279.81 |
| Profile F, F2 paused at the weekend as in the pilot | $1,177.55 | $14,130.58 |

- Container Apps are counted at the active rate for all 730 hours, a cautious value: which rate applied in the pilot was not measured. Hours in which a replica is billed at the lower idle rate lower the cost; no amount is given for them ([cost model, P-A8](../pilot/installation/cost-model.md#22-assumptions)).
- The Application Gateway is 44.86% of the sum of profile C, the database with its storage 29.32%.
- Profile F adds the F2 capacity of [6.4](#64-fabric-f2-capacity): $277.40 per month around the clock, $181.63 with the weekend pause.
- AI Search Standard S1 instead of Basic ($245.28 per month) adds $171.55 per month or $2,058.60 per year. Profile F with S1 costs $1,444.87 per month around the clock and $1,349.10 with the weekend pause.
- Yearly values are computed from unrounded monthly values and can differ by a cent from 12 times the rounded monthly value.
- Not in the sums: usage above the minimums of the templates, for example job runs, log ingestion and storage ([cost model 9.3](../pilot/installation/cost-model.md#93-usage-based-prices-not-in-the-sums)), the models, Content Understanding, taxes, discounts and reservations. Each hour in which the Application Gateway is stopped saves $0.612 and is not counted; the templates never stop it.
- These values replace the euro guide values of the pilot templates as of 2026-11-23 (source I1); the comparison is in [section 8](#8-corrections-to-earlier-figures).

## 7 Pending and open

| Item | Status | Evidence / dependency |
|---|---|---|
| Deploy of v1.0.1 to Azure (profile C, see the [deployment guide](../pilot/installation/README.md)). The pilot deployment of 2026-11-24 ([5.4](#54-deployments-to-azure)) put the contract v1.6 prompts live but contains neither the IMDRF states of 2026-11-24 nor the frontend build change of 2026-11-24 nor later changes; the cleanroom follow-up runs a dated derivative of v1.0.0-capstone ([2.16](#216-cleanroom-follow-up-r10-and-r11)) | PENDING | a deploy of v1.0.1 after the freeze |
| Test counts of v1.0.0-capstone and of v1.0.1 ([section 1](#1-automated-tests-measured)) | measured on 2026-11-25 and 2026-11-27 | – |
| Data Agent proof: setup gate 11 passed and a Data Agent test with the app registration (service principal). A first test on 2026-11-24 returned 401 "User is not authorized" (source D4). Until the proof, the backend's Data Agent tool stays off, its figures keep coming from the deterministic views or SQL, and Data Agent answers through the backend are not evaluated | PENDING | A workspace role for the service principal, which Microsoft Learn lists as a prerequisite ([limitations, section 5](limitations.md#5-preview-dependencies)), and a repeated test; Fabric setup. Gate 11 is the `ontology-context` step of [`fabric/scripts/setup_fabric.py`](../../fabric/scripts/setup_fabric.py); it checks that the published Data Agent received the complete ontology context |
| A/B evaluation: Foundry IQ retrieval and Fabric analytics switched on vs off | open | – |
| Follow-up on the 4 historical lax errors and dissent after the later safeguards ([2.8](#28-dissent-and-human-review-effort)) | measured as a combined follow-up | UT1-05 and UT2-04 have correct reportable proposals in both new runs; 29/88 dissent. Individual causal effects remain unproven ([2.16](#216-cleanroom-follow-up-r10-and-r11)) |
| Follow-up on UT2-05's historical conservative SPHT error ([2.6](#26-run-to-run-consistency)) | measured as a combined follow-up | Neither new run has a resolved SPHT or active deadline for UT2-05; 15 other observations retain agent-only SPHT protective deadlines ([2.16](#216-cleanroom-follow-up-r10-and-r11)) |
| Confirmation of the what-if rule in [2.5](#25-what-if-stricter-verifier-category-on-directed-dissent-estimated) | open | new evaluation run |
| Expert verdict on historical debatable gold (40 of 86 observations) and the new cleanroom review sample | open | Ten-case r11 workbook is prepared, not graded; the cleanroom has 40/88 author-labelled debatable observations |
| Separate r10/r11 IMDRF scores against original and approved gold, with the 34-code catalog | measured | Both labelled scores of unchanged outputs are in [2.16](#216-cleanroom-follow-up-r10-and-r11); historical r7/r8 scores remain unchanged |
| Corrected citation-source resolver and a newly authorized balanced judge sample | open | Include technical PDFs, exact tool responses and agent-local claims; the completed legacy pass is not a population-faithfulness KPI |
| Independent cluster evaluation with fixture/master identities aligned | open | Current visible-pair results are confounded by unbound lots and the display threshold |
| Specified harness and seed IMDRF corrections, including GS-S01, GS-S13 and the W2-1 addition to GS-S02 ([limitations](limitations.md#1-limits-of-the-evaluation)) | resolved | Correction according to the approval template (F1–F7, W2-1), prepared by the IMDRF check and approved on 2026-11-25; applied locally without a re-seed or image rebuild (M2) |
| Third repetition (N = 3) | open | – |
| S08 after the narrow title-argument WAF exception | measured | Completed in both new runs with tolerant category/reportability/proposal-deadline agreement; historical HTTP 403 results remain unchanged |
| Quality of the reporting agent (report drafts) | open | not measured in these quality campaigns |
| Fabric F2 load at night and at the weekend | open | – |
| Deployment into another tenant ([5.4](#54-deployments-to-azure)) | open | – |
| Optimized yearly model cost | open | a measurement of the levers listed in the [cost model](../pilot/installation/cost-model.md#6-levers), none of which was applied or measured |

Measured on 2026-11-24 and therefore no longer in this table: the `calc_source` proof ([5.2](#52-analytics-path-on-the-deployed-pilot)), the time to first case from a clean clone and the frontend installation from the public npm registry ([5.3](#53-setup-time-from-a-clean-clone)), the installation of the Python packages of the backend and the gateway from PyPI in the image builds of the pilot deployment, and the pilot deployment of 2026-11-24 with the contract v1.6 prompts ([5.4](#54-deployments-to-azure)).

## 8 Corrections to earlier figures

| Earlier figure | Where it appeared | Replaced by | Status |
|---|---|---|---|
| "about 56.6k input tokens per case" | project planning; Part B of the evaluation report (56.4k / 56.6k) | r78: 58,182 tokens per case in total, of which 47,700 input; r4: 60,165, of which 46,496 input. Part B had averaged over 16 records including the duplicate S11. | measured |
| "about 5 min per case" | project planning | Backend latency p50 351 s from signal to case ready, including the queue; processing alone p50 176 s (r7) and 179 s (r8) | measured |
| "about 70 gateway tests" | project planning | 73 | measured |
| "about $0.44 per case" | project planning | $0.4343964 with the r78 token profile at the Data Zone list price of the deployed configuration; $0.441956 with the r4 profile at the Global list price. How the planning value was derived is not documented. | estimated |
| "$78–110k per year unoptimized, $45–60k optimized, at 250,000 signals" | project planning | $108,599.10 with every signal processed as a full case (r78 profile, Data Zone price). The upper end $110,000 equals 250,000 × $0.44. The lower end $78k and the optimized range $45–60k have no documented derivation. The artifact therefore gives neither range nor an optimized value; the levers are listed in the [cost model](../pilot/installation/cost-model.md#6-levers) without savings. | estimated; optimized value open |
| "a reservation does not pay off with pauses" | cost table in [`infra/README.md`](../../infra/README.md) as of 2026-11-23, no longer in this release | True for the nightly pause ($115.58 < $165.00), not for the default weekend pause ($181.63 > $165.00) | estimated |
| "70 h/week ≈ 303 h/month" for the nightly pause | pause schedule in [`infra/README.md`](../../infra/README.md) as of 2026-11-23, no longer in this release | 304.17 h/month (70 × 730 / 168); the stated monthly cost of about $115 is unaffected | estimated |
| Guide values per month for the pilot platform without models and Fabric, which add up to €460–810 with AI Search Basic and €620–970 with Standard S1 | cost table in [`infra/README.md`](../../infra/README.md) as of 2026-11-23, no longer in this release (source I1); the table gave values per component, the sums are added here | $995.92 per month with AI Search Basic and $1,167.47 with Standard S1, at the USD list prices of source P2 with Container Apps at the active rate ([6.5](#65-pilot-platform-without-models-and-fabric)). The guide values had no price date and no derivation and used list prices for West and North Europe. They counted the database with auto-pause after 60 minutes, which the deadline watch job prevents ([cost model, P-A9](../pilot/installation/cost-model.md#22-assumptions)), and did not include private endpoints, private DNS zones and the load balancer of the Container Apps environment. They did include a container job, Log Analytics and Application Insights, storage and Key Vault, which the new sums list as usage-based prices outside the sums. The two currencies were not converted. | estimated |
| "no measured value yet" for the F2 load | [`fabric/README.md`](../../fabric/README.md) | 3–12% billable CU in the daytime window on 2026-11-23 | measured |
| Correlation precision 40% in round 1 | Part B of the evaluation report | 64% with gold v1.1.0, which adds the missing cluster for S09a–d | measured |
| F02 for death counted among the codes outside the catalog in round 1, and the proposal to make F01 mandatory for death | Part B of the evaluation report (sections 4.2 and 7) | In IMDRF Release 2026, F02 is death and F01 a change in therapeutic response; 14 of the 15 pilot codes of the catalog used in both rounds have a different meaning there (source M1). The count of codes outside the catalog stays as measured against the pilot catalog of 29 entries ([2.7](#27-imdrf-coding)) | measured |

## 9 Reproduction

- **Automated tests:** the commands in [section 1](#1-automated-tests-measured), each suite in its own environment, installed from `backend/requirements-dev.txt`, `eudamed-gateway/requirements-dev.txt` and `frontend/package.json`.
- **Evaluation rounds** (harness `evals/` as of 2026-11-21, not part of this release):
  - `python evals/run_eval.py --runs 7 8 --lanes 2 --mark-eval` (optionally `--stop-at HH:MM`, `--resume`)
  - `python evals/metrics.py --runs 4 --tag r4` and `python evals/metrics.py --runs 7 8 --tag r78`
  - `python evals/judge_citations.py --runs 7 8 --tag r78 --judge-max 90`
  - `python evals/analyze_round2.py` and `python evals/delta.py --old r4 --new r78`
  - The runs need API access with the admin app role and call the deployed models. The analysis runs offline; only the citation judge calls a model.
- **Regression harness in this repository:** [`foundry/scripts/evals.py`](../../foundry/scripts/evals.py) with the subcommands `build`, `run` and `compare` (see [`foundry/README.md`](../../foundry/README.md)). With mock agents it is a regression check, not a quality measurement.
- **Connector smoke test:** in `backend/`, `python scripts/connectors_live_smoke.py` (optionally `--kind fsn|eudamed|literature`). It calls public endpoints.
- **Setup time (profile L):** the clean-clone procedure in the [deployment guide](../pilot/installation/README.md), timed from `git clone` until the first case exists.
- **Analytics path (profile F):** call `/api/dashboard/kpis` as a signed-in user and read `calcSource`; inside the backend container run `python -m app.jobs.fabric_consistency`. Its exit code is 0 when consistent, 1 when a figure deviates and 2 when the result is inconclusive because the mirror is behind or data changed during the check. An error, for example while the capacity is paused, also ends with exit code 1, but without a report; it is not a finding about consistency. Both are read-only.
- **Prices:** the Azure Retail Prices API, filtered by service, region and meter. Source P1 covers the models and the Fabric capacity (region `swedencentral`, retrieved 2026-11-23), source P2 the pilot platform (retrieved 2026-11-25; region `swedencentral`, private endpoints and the load balancer under the region `Global`, private DNS zones under billing zones); see the [cost model](../pilot/installation/cost-model.md).

The method behind these numbers is described in [methodology](methodology.md).

## Related

- [Evaluation methodology](methodology.md): test layers, harness, data sets and metrics as PMS quality attributes
- [Limitations](limitations.md): what these numbers do not show
- [Cost model](../pilot/installation/cost-model.md): derivation of the cost values in section 6
- [Glossary](../glossary.md)
- [ADR-010: model selection and eval gate](../decisions/ADR-010-model-selection-and-eval-gate.md)
- [API contract v1.6](../pilot/api-contract.md)
