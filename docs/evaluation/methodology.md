# Evaluation methodology: how Cohors measures PMS triage quality

## What this page answers

- Which kinds of evidence support the quality claims about Cohors, and what does each kind show?
- How were the AI agents evaluated against expected answers, and why is every error scored by its direction?
- Which data sets and gold answers were used, and how does each metric map to a quality attribute of post-market surveillance (PMS)?
- How can the tests and the evaluation be reproduced?

## Why the method matters for PMS

The method on this page evaluates one step of post-market surveillance (PMS): the assessment and triage of incoming signals, which decides whether a signal describes a serious incident, whether it has to be reported, to which authority and by when. The obligations behind this step: MDR Art. 83(2) requires a PMS system suited to "actively and systematically gathering, recording and analysing relevant data on the quality, performance and safety of a device throughout its entire lifetime". Art. 87(1) requires the reporting of serious incidents and field safety corrective actions, within the deadlines of Art. 87(3)–(5). Art. 88(1) requires the reporting of "any statistically significant increase in the frequency or severity of incidents that are not serious incidents or that are expected undesirable side-effects" (trend reporting). The roles: in Cohors, agents propose an assessment; a medical reviewer and a regulatory affairs (RA) reviewer decide, and a report needs the approval of a second person (four-eyes principle). The person responsible for regulatory compliance (PRRC) ensures that the reporting obligations are fulfilled (Art. 15(3)(d)). Source: [Regulation (EU) 2017/745 on EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32017R0745), retrieved 2026-11-23.

A triage assistant in this step can fail in ways that accuracy alone does not show. Three properties of PMS shape the method:

- **Errors have a direction.** A manufacturer that is uncertain whether an event is reportable has to report within the deadline anyway (Art. 87(7)). A lax error, which under-reports, can therefore cost a deadline. A conservative error costs review time and can lead to an unnecessary report. Every error is scored by its direction.
- **The expected answer can be contested.** Whether the depleted battery of a defibrillator already means a loss of therapy, or whether a published case report describes an individual incident, is a judgement call. Gold answers therefore list accepted alternatives and flag debatable entries, and results on undisputed gold are reported separately.
- **Models vary and learn.** The same signal can get a different answer in a second run, and approved precedents can bias new cases. The method repeats runs, compares them and checks the precedent stage for anchoring.

> **Disclaimer.** Cohors is a research prototype. It is not a medical device and not validated under ISO 13485 or IEC 62304, and nothing here is legal advice. All signals and cases are synthetic, and the manufacturer is fictional. The method was applied to this prototype on synthetic data. It is not a validation protocol for a product.

## How to read this page

This page describes how Cohors was tested and evaluated. It reports no results of its own: every number lives in [test results](test-results.md), with its status (measured, estimated, PENDING or open), source, code state and date. Values in code format, such as `--min-pass 0.8`, are defaults in the code, not results. The terms of the evaluation rounds (run, round, record, gold set, strict and tolerant, lax and conservative, lane, chain, CI) are defined in the [terms table of the test results](test-results.md#how-to-read-this-page). PMS terms follow the [glossary](../glossary.md).

| Term | Meaning on this page |
|---|---|
| test layer | A group of automated tests with a common purpose: unit and rule, contract, consistency or end-to-end. |
| mock agents | Deterministic stand-ins for the AI agents, based on rules and keywords in German and English ([`backend/app/agents/mock.py`](../../backend/app/agents/mock.py)). They let the full workflow run offline and give the same answer every time. Selected with `AGENT_PROVIDER=mock`. |
| regression harness | [`foundry/scripts/evals.py`](../../foundry/scripts/evals.py) in this repository. It compares the agent outputs of a running backend with golden datasets. |
| golden dataset | One JSON Lines file per agent in [`foundry/evals/`](../../foundry/evals/), with the input and the expected output of each sample. |
| evaluation harness | The separate harness `evals/` that ran the evaluation rounds against the deployed backend. It is not part of this release. |
| eval gate | A dry run inside the product that compares a proposed change with production on the gold set. A change can only be released after a passed gate. |
| anti-anchoring twin | A gold entry that resembles an earlier case in product, lot and outcome but has a different correct answer. A model that copies the earlier decision fails it. |
| precedent | An approved earlier case that the medical agent may consult in a second stage, called reconciliation. |
| shadow comparison | A proposed change assesses recent cases in parallel with production, without any effect on the cases. The differences are recorded. |

## 1 Four layers of evidence

Cohors is checked by four kinds of evidence. They answer different questions and use different agents.

| Layer | Question it answers | Agents | Data | Results |
|---|---|---|---|---|
| Automated tests | Do the deterministic parts behave as specified: rules, deadline clock, ledger, workflow, API contract, analytics? | mock agents | synthetic samples, recorded connector fixtures, in-memory database | [test results, section 1](test-results.md#1-automated-tests-measured) |
| Regression harness | Does a running backend still produce the expected agent outputs after a change of prompt, model or configuration? | the agents of the backend under test | golden datasets | no result reported |
| Eval gate and shadow comparison | May a proposed prompt or rule change be released? | the provider configured in the backend; mock agents in the tests | gold set in the product; recent cases | tested with mock agents only ([section 4](#4-change-control-in-the-product-eval-gate-and-shadow-comparison)) |
| Evaluation rounds | How well do the deployed models triage synthetic PMS signals, and in which direction do they err? | Azure-hosted models of the deployed backend | JSON signals and two sets of upload documents; gold set of the evaluation harness | [test results, sections 2 and 3](test-results.md#2-agent-quality-round-2-measured) |

```mermaid
flowchart LR
    D[(Synthetic PMS data)]
    G[(Gold set<br/>expected answers)]

    subgraph AT[Automated tests, mock agents]
        direction TB
        T1[Unit and rule tests]
        T2[Contract tests]
        T3[Consistency tests]
        T4[End-to-end tests]
    end

    H[Regression harness<br/>evals.py]
    EG[Eval gate<br/>in the product]
    REL{{Go or no-go for a<br/>prompt or rule change}}

    subgraph ER[Evaluation rounds, deployed models]
        direction TB
        R1[Inject via public API]
        R2[Agents propose,<br/>stop at medical review]
        R3[Score against gold<br/>with error direction]
        R4[Citation check<br/>and LLM judge]
    end

    P[/Test results page/]

    D --> AT
    D --> H
    D --> R1
    G --> H
    G --> EG
    G --> R3
    H -->|exit code| REL
    EG -->|no regression| REL
    R1 --> R2
    R2 --> R3
    R2 --> R4
    AT --> P
    R3 --> P
    R4 --> P
```

*Diagram source: [`docs/diagrams/evaluation-pipeline.mmd`](../diagrams/evaluation-pipeline.mmd).*

The layers complement each other. The automated tests show that the deterministic safeguards work whatever a model answers: for example, no automatic path can relax an open deadline. The evaluation rounds show what the models contribute and where they err. The regression harness and the eval gate do not measure quality in absolute terms; they guard changes. A green test suite therefore says nothing about model quality, and a good evaluation round says nothing about the deadline clock.

## 2 Automated tests: a test pyramid with mock agents

### Test environment

- **Backend.** [`backend/tests/conftest.py`](../../backend/tests/conftest.py) sets up an in-memory SQLite database with the hash-chained audit ledger (each entry carries the hash of its predecessor, so a later change breaks the chain), demo authentication, mock agents and a stubbed gateway to EUDAMED, the European database on medical devices. SQLite ignores column lengths while SQL Server rejects overflows, so the fixture enforces the string lengths of SQL Server.
- **Mock agents** make every test repeatable and keep model behaviour out of the test results.
- **Connectors** run on recorded fixtures. Whether the live sources are reachable was checked once by a manual smoke test ([test results, section 4](test-results.md#4-connector-smoke-test-measured)).
- **Frontend** tests run with Vitest, a JavaScript test runner, in jsdom, a simulated browser that does not render pages. The EUDAMED gateway and the extension for product lifecycle management (PLM) have their own suites.

### Four test layers

| Layer | What it protects in PMS | Examples (file: what it asserts) |
|---|---|---|
| Unit and rule tests | The deterministic decisions behind Art. 87 and 88: rule packs per jurisdiction, the deadline guard, the criteria for a serious public health threat (SPHT), statistics for trend reporting, ledger integrity, removal of personal data | `test_deadline_guard.py`: automatic paths (an AI run, a re-run, the fail-safe for failed agent runs) never relax or cancel an open deadline; a relaxation from the medical review waits for the RA confirmation; a later awareness date is not accepted, not even with a justification (Art. 87(6), (7)). `test_spht_check.py`: only deterministic rule criteria set SPHT; an SPHT proposal that rests on agent output or on a significant rate signal alone protects the 2-day deadline provisionally until the medical reviewer decides, and a rejection relaxes the deadline only with the RA confirmation. One of its tests, `test_s03_series_rate_signal_then_rule_cluster`, is skipped during the first nine days of a calendar quarter ([test results, section 1](test-results.md#1-automated-tests-measured)). `test_rules_stats_ledger.py`: rule packs EU, IE, GB and NI, deterministic statistics, detection of a tampered ledger. `test_pii.py`. Frontend: `deadlines.test.ts`. |
| Contract tests | The handovers between agents, reviewers and the EUDAMED gateway as fixed in [API contract v1.6](../api-contract-eval2-mdr87.md) | `test_dissent_resolution.py`: the server computes the direction of a verifier dissent, and a dissent in category, deadline or reportability needs an explicit resolution by the medical reviewer. `test_info_gaps.py`: awareness basis, missing information and information requests. `test_follow_up.py`: approval of an incomplete report, and the chain of follow-up and final reports. `test_already_reported.py`: a published case report about one patient is an individual incident; the informational check whether a signal was already reported. `test_correlation_threshold.py`: weak similar-case links are filtered on read. `test_agent_isolation.py`: the verifier sees no case history, precedents or statistics. `test_foundry_defs.py`, `test_api.py`. Gateway: `test_envelope.py`, `test_mapping.py`, `test_api.py`. Frontend: `eval2.test.tsx`. |
| Consistency tests | The same figure from two computation paths, the same schema from two generators, the same labels in two languages. Trend reporting under Art. 88 depends on rates that must not change with the analytics path. | `test_fabric_consistency.py`: on seed data, the SQL views of the optional analytics path in Microsoft Fabric return the same rates, Art. 88 trend indicators and aggregated key performance indicators (KPIs) as the Azure SQL and Python path of the backend. The job [`backend/app/jobs/fabric_consistency.py`](../../backend/app/jobs/fabric_consistency.py) makes the same comparison on live data; one run on the deployed pilot is in [test results 5.2](test-results.md#52-analytics-path-on-the-deployed-pilot). `test_db_schema_guarded.py`: the guarded schema script generated from the data model equals the startup migration. `test_fabric_setup.py`: the Fabric setup script against an in-memory stand-in for the Fabric REST API; it shows nothing about the live service. PLM extension: `test_plm_testdata.py`. Frontend: `parity.test.ts` (German and English resources match), `labelHygiene.test.tsx` (no raw identifiers as labels). |
| End-to-end tests | The whole vigilance workflow with both human roles | `test_e2e.py`: signal → agents → medical review → RA review → report → four-eyes approval → gateway → acknowledgement → closed. `test_samples.py`: every demo signal runs through the API and must match its `expected` block; precedent candidates; upload documents; the author of a report cannot approve it. Frontend: `reviewFlows.test.tsx`. |

The word *pyramid* describes the layering, not the proportions: no target ratio between the layers was set. Test counts per suite and per PMS concern are in [test results, section 1](test-results.md#1-automated-tests-measured). What the tests cannot show, such as model quality, SQL Server behaviour, live connectors, the infrastructure, a real browser and continuous integration, is listed in [what the automated tests do not cover](test-results.md#what-the-automated-tests-do-not-cover).

## 3 Regression harness in this repository

[`foundry/scripts/evals.py`](../../foundry/scripts/evals.py) checks a running backend through its public API against the golden datasets in [`foundry/evals/`](../../foundry/evals/). It has three subcommands, documented in [`foundry/README.md`](../../foundry/README.md):

- **`build`** runs the demo signals in-process with mock agents (`AGENT_PROVIDER=mock`, demo authentication, a temporary SQLite database) and writes one golden dataset per agent. For criticality, deadline and channel, the values of a sample's `expected` block take precedence. All other expected values (the fields of the medical assessment, the intake fields and the correlation minimum) are outputs of the mock agents.
- **`run`** posts every sample to `POST /signals`, reads the resulting case and its audit trail, scores the agent outputs, prints the failures and the pass rate, and exits with code 1 below `--min-pass` (default `0.8`). With `--out` it writes, per sample, the failures, the elapsed (wall-clock) time and, per agent run, the duration, tokens, knowledge-base queries and citations, and Fabric queries.
- **`compare`** puts two `--out` files side by side: pass rate, decision and medical accuracy, evidence recall, citation precision, agent run time, Fabric metrics, tokens and cost.

What `run` scores:

| Agent | Scored | Not scored |
|---|---|---|
| Signal intake | duplicate flag, device identifier (UDI-DI), lot, absence of the reporter's name from the stored narrative (personal data) | source type, jurisdiction |
| Medical assessment | harm, individual incident, relation to the device, causality, the annexes of the IMDRF codes (the adverse event terminology of the International Medical Device Regulators Forum; the expected annexes must be present), rationale length (`rationaleMinChars` 400) and its section headings | the IMDRF codes themselves, citations |
| Risk and criticality | criticality (SPHT is one of its values), deadline in days, reporting channel | the separate SPHT flag |
| Correlation | number of correlations against a minimum | which signals are linked |
| Verifier, precedent reconciliation, regulatory reporting, deadline watch, literature screening | – | not scored |

Limits of this harness:

- Most golden values are outputs of the mock agents. Against real models, `run` therefore mostly measures agreement with the mock agents: a regression check, not a quality measurement.
- `compare` computes cost with placeholder prices (`EVAL_PRICE_IN_PER_M` default `2.0` and `EVAL_PRICE_OUT_PER_M` default `8.0`, in USD per million tokens). The cost values of the artifact come from the [cost model](../implementation/cost-model.md), not from `compare`.
- `run` creates real cases in the target backend and does not mark them as evaluation data, so they enter statistics and correlation there. Run it only against a test environment.
- Two datasets named in agent definitions are missing ([test and evaluation data](test-results.md#test-and-evaluation-data-in-this-repository)).
- An A/B comparison is prepared: two `run` outputs, one with a feature switched off and one with it switched on in the backend, compared with `compare`. The features are knowledge retrieval through Foundry IQ, a knowledge-retrieval service of Microsoft Foundry (`FOUNDRY_IQ_TOOLS_ENABLED`), and the Fabric analytics with its data agent (`FABRIC_ANALYTICS_ENABLED`, `FABRIC_DATA_AGENT_ENABLED`). It has not been run ([test results, section 7](test-results.md#7-pending-and-open)).

## 4 Change control in the product: eval gate and shadow comparison

Cohors learns from reviewer corrections only through governed change proposals; nothing changes the agents automatically. The learning loop is described in [`docs/learning-loop-precedents.md`](../learning-loop-precedents.md). These parts evaluate a change:

- **Gold set** ([`goldset.py`](../../backend/app/learning/goldset.py)). Closed or contested cases become gold candidates. Quality assurance (QA) curates and pseudonymises them, and a second person approves them. Approved entries are frozen into immutable, hashed versions and can be exported in the format of the evaluation harness. The product ships a seed ([`gold_seed.json`](../../backend/app/seed_data/gold_seed.json)) that includes an anti-anchoring twin: the same product, lot and outcome (death) as signal S02, but the autopsy shows a cause unrelated to the device, so the expected answer is "not device-related, not reportable".
- **Eval gate** ([`evalgate.py`](../../backend/app/learning/evalgate.py)). A dry run of the agent chain (intake, medical assessment, precedent reconciliation with its guard, statistics, correlation, risk) on the gold set, once with the released production changes and once with the candidate. The agents use read-only tools behind the same isolation boundary as in the pipeline; only the result of the gate run is stored and recorded in the audit ledger. Each entry is scored on category (accepted alternatives count), reportability, deadline and error direction, using the strictness order in [`consensus.py`](../../backend/app/agents/consensus.py). The gate fails if, compared with production, the accuracy for reportability, category or deadline drops, conservative or lax errors increase, any twin fails, the anchoring rate rises or more agent errors occur. `EVAL_GATE_MAX_CASES` limits the number of entries; twins are always included.
- **Release** ([`proposals.py`](../../backend/app/learning/proposals.py), [`overlay.py`](../../backend/app/learning/overlay.py)). A proposal moves from PROPOSED through UNDER_REVIEW and APPROVED to RELEASED, or is REJECTED. Approval needs a QA or RA reviewer who neither created the proposal nor started its review. Release needs a passed latest gate run. Released rules can only tighten a decision: they enter the conservative resolution, which keeps the strictest of the candidate assessments, as one more candidate. Released prompt additions are appended to the agent's system prompt, which changes the recorded prompt hash.
- **Shadow comparison** (`run_shadow` in [`proposals.py`](../../backend/app/learning/proposals.py)). A proposal in shadow mode assesses recent cases in parallel with production as a dry run, driven by a background job (by default the latest `5` cases of the last `90` days). It compares category, reportability, deadline, report type, channel, SPHT, severity and causality, stores each comparison and records it in the audit trail.

What this shows and what it does not: [`test_learning.py`](../../backend/tests/test_learning.py) and [`test_agent_isolation.py`](../../backend/tests/test_agent_isolation.py) exercise these mechanisms with mock agents. No gate run and no shadow run against deployed models is reported. The gate compares a candidate with production, not with a fixed bar, so a candidate exactly as good as production passes. Its reach is limited by the size and the debatable entries of the gold seed ([test and evaluation data](test-results.md#test-and-evaluation-data-in-this-repository)).

## 5 Evaluation rounds against deployed models

The historical agent quality figures come from two evaluation rounds against a backend deployed in Azure with Azure-hosted models: round 1 (run r4, gold set v1.0.0) and round 2 (runs r7 and r8, gold set v1.1.0). The evaluation harness `evals/` (as of 2026-11-21) and the evaluation report `docs/Evaluation_Agentenqualitaet.md` (German, of 2026-11-22) are not part of this release and are cited by path and date. The [cleanroom r10/r11 campaign](agent-quality-r10-r11.md) completed collection and analysis on 2026-11-27; its denominators, separate gold interpretations and measurement limitations are reported separately.

### Procedure

- **Injection through the public API.** The harness sends each signal through the same endpoints as any other source: `POST /signals` for structured signals, `POST /signals/upload` for documents.
- **Order where it matters.** Signals that should become duplicates or clusters are grouped into chains and injected in a fixed order. The chains are distributed over at most 2 parallel lanes, to protect the hash chain of the audit ledger.
- **No human decisions.** Every case stops at `MEDICAL_REVIEW`, the first human step. The rounds measure the agents' proposal before any reviewer acts.
- **Separation of runs.** Each run is tagged (`EVAL-r<n>` in the external reference or the title) and shifted in time, because duplicate detection compares device and event date. Before a run starts, the cases of earlier runs are marked as evaluation data (`--mark-eval`, through the admin endpoint `POST /admin/eval-data/mark`), and the current run is marked at its end. Duplicates and clusters can therefore form within a run but not across runs, because correlation and statistics ignore marked cases. Whether this worked is measured as isolation ([2.10](test-results.md#210-isolation-between-runs)).
- **Recorded per record:** the signal; the case with all agent outputs, the resolution of the rule engine, the verifier's dissent and the citations; the audit trail of the case; the run time; the backend version.

### Gold answers

- **Fields:** outcome (case or duplicate), category with accepted alternatives, reportability, report type, deadline, route and jurisdiction, severity, causality class, accepted IMDRF codes per annex as sets, duplicate-of and cluster-with, and the SPHT expectation. Debatable entries carry `debatable: true` and a reason.
- **Sources:** the `expected` blocks of the samples, the [demo script](../demo-script.md) and the READMEs of the upload sets. The gold answers were written by the project before the runs; two SPHT expectations depend on the state of a run and were adjusted to it ([2.9](test-results.md#29-duplicates-spht-and-similar-cases)). They are not validated by a clinical or regulatory expert.
- **Versions:** gold set v1.1.0 adds the twin S02T and the cluster of S09a–d; the gold files for the uploads stayed at v1.0.0.

### Scoring

- **Strict and tolerant.** Strict compares with the primary gold answer; tolerant also accepts the listed alternatives. Results on undisputed gold are reported separately.
- **Direction.** Each wrong category, reportability or deadline is classified as lax or conservative, using the strictness order in [`consensus.py`](../../backend/app/agents/consensus.py) from SPHT down to "no individual incident". Lax errors are the critical direction ([why](#why-the-method-matters-for-pms)).
- **Uncertainty.** The main proportions carry a 95% Clopper-Pearson interval (CI), an exact binomial confidence interval that remains valid for small samples such as these.
- **Citations.** A deterministic check first looks for each citation verbatim (after normalization) in the signal or JSONL knowledge base. The LLM judge takes non-verbatim citations first in record order, up to its sample limit, then fills any remaining slots with randomly drawn verbatim citations using a fixed seed. The sample over-represents problem cases; it is neither representative nor necessarily balanced. The cleanroom follow-up also exposed missing technical-PDF/tool sources and cross-agent claim association, so its legacy judge rates cannot be interpreted as overall faithfulness.
- **Offline analysis.** Metrics, the comparison between the rounds and the round-2 analysis are computed offline from the recorded data; only the citation judge calls a model.
- **Expert review.** A selection of focus cases from round 2 (lax and conservative errors, dissent, debatable gold, the twin) is prepared for a clinical or regulatory expert. The verdict is open ([test results, section 7](test-results.md#7-pending-and-open)).

### Comparability and repetition

- Between the rounds, the backend changed (from the round-1 backend as of 2026-11-20 to the round-2 backend as of 2026-11-21), among other things by binding the IMDRF codes to the bundled catalog, by a new definition of dissent (IMDRF differences now count as code mismatch) and by the precedent stage; the gold set and the signal set changed too. Round 1 also lost part of its signals because the measuring laptop went into standby and the connections were reset. Only the signals evaluated in both rounds are compared ([2.4](test-results.md#24-round-1-and-round-2-on-the-common-subset)), and differences are not attributed to a single change.
- Round 2 assessed every signal twice (N = 2). The reason and the consistency between the two runs are in [2.6](test-results.md#26-run-to-run-consistency).
- Two values were derived from the same data they are evaluated on: the what-if rule for directed dissent ([2.5](test-results.md#25-what-if-stricter-verifier-category-on-directed-dissent-estimated)) and the display threshold for similar cases ([2.9](test-results.md#29-duplicates-spht-and-similar-cases)). They need a new run for confirmation.
- The harness shifts event dates per run, so the events of two runs can fall into different calendar quarters, and the not-yet-marked cases of a running run count toward the incidence rates that the trend and SPHT checks use. This changed the result of one signal; whether that is model variance or a measurement artefact is discussed in [2.6](test-results.md#26-run-to-run-consistency).
- The wall clock of the harness was distorted by standby of the measuring laptop; backend latency is the reference ([2.12](test-results.md#212-latency)).

### Cleanroom extension: r10 and r11

The [cleanroom report](agent-quality-r10-r11.md) records the dated deployment,
English instruction versions, separate original/approved IMDRF scoring, exact
attempt and isolation boundaries, input hashes, gateway night window and
identity provenance. The original r7/r8 data are retained unchanged and are not
scored with the approved new gold. Environment, prompts, catalog and isolation
changed together; this is not an A/B test of translation or of an individual
safeguard.

The completed denominators and findings are in
[test results](test-results.md#216-cleanroom-follow-up-r10-and-r11).
Interrupted-attempt recovery, successful preflight checks and a running
collector are not substitute quality results. The cleanroom client requests use API application roles; revision-only
Azure CLI access and the independently performed hosted-agent verification are
explicitly attributed rather than presented as one evaluation identity.

The primary scorer reads the resolved `criticalityProposal`. A separate offline
calculation substitutes the captured `nextDeadline.days`, using the same gold
rules, to measure the day component of operational protective deadlines, not
absolute due dates or awareness-date correctness. These endpoints must not
share an unqualified "deadline accuracy" label. Likewise, visible correlation
pairs after the display threshold are not candidate-retrieval recall.
Fixture/master-data identity mismatches limit interpretation.

The original judge pass remains unchanged. Assistant source inspections use the
exact deployment PDFs and the verifier's local qualifications, with missing
tool-response snapshots marked unresolved. They are not expert grades or a
representative faithfulness estimate. The prepared expert workbook leaves the
human fields blank. Counts describe repeated synthetic scenarios, not
independent sampled patients; they do not establish population accuracy or
isolate the effect of one changed prompt, model or safeguard.

### Publication-only fixture identifiers

The release copies apply one [fixture-identity mapping](artifacts/r10-r11/projection-mapping.md)
to retired product, organization, clinic, lot and device-model labels, including
affected fixture filenames and source IDs. Uppercase `[FIXTURE_...]` markers are
editorial replacements made after measurement; lowercase brackets such as
`[pseudonymised]` and `[redacted]` come from the original and remain unchanged.
Every replacement in a model, judge or expert-review quotation is bracketed.

These technical markers are publication notation, not names, master-data
bindings, MDR legacy-device statuses, AI-model identifiers or application
message codes. Current master-data names and lot prefixes are retained.
Numeric lot/model suffixes, gold expectations, scores and judge verdicts are
unchanged. Projected fixture references are symbolic references to the measured
private inputs, not executable replacement paths. The upload-set source and
generator metadata explicitly identify paths in the private working repository;
renamed files in this release are not asserted to be identical to those inputs.
The publication manifest distinguishes the original and measurement-projection
hashes from the final release-projection hashes. Neither the measurement branch
nor its archived originals is changed, and no collection or judging is repeated.

## 6 Synthetic PMS data

All signals, documents and cases are synthetic. The manufacturer is fictional, and so are its six class III implant families: a transcatheter aortic heart valve (AortaValve TX), a drug-eluting coronary stent (Jelmoran DES), a hip prosthesis (Gelvaro Pro), a knee prosthesis (Lorvinta), a spinal disc prosthesis (SpinaDisc C) and an implantable cardioverter-defibrillator (Dunvoral ICD), which also exists as a legacy device under the former Medical Devices Directive (MDD). Counts per data set are in [test and evaluation data](test-results.md#test-and-evaluation-data-in-this-repository).

| Data | What it covers for PMS | Where |
|---|---|---|
| Demo signals (JSON) | Structured signals, each with an expected answer. Sources (`sourceType`): hospital, quality test, literature, authority, patient, social media, EUDAMED. Jurisdictions: EU, IE, GB and NI, so that the routes to EU and UK authorities and the special case of Northern Ireland are exercised. Scenarios group them, for example a heart-valve case, a battery cluster of the defibrillator, a hip trend and the GB and NI routes. | [`samples/signals/`](../../samples/signals/), [`samples/scenarios.json`](../../samples/scenarios.json) |
| Upload documents, sets 1 and 2 | Fictional documents in German and English, some mixed with French (among them a field safety notice in French, German and English), scans without a text layer, a handwritten scan, a fax image, an e-mail, a forum post and an incomplete telephone note. Text documents are extracted by the intake model, scans and images by Azure Content Understanding, a document extraction service (`CU_ENABLED=true`), with fallbacks. Set 2 follows publicly documented incident patterns from field safety notices, recalls, case reports and registry data; according to its README, no texts, manufacturer data or patient data were copied, only the technical or clinical pattern. | [set 1](../../samples/documents/upload-test/README.md), [set 2](../../samples/documents/upload-test-2/README.md) |
| Seed data | Devices, certificates and actors; an exposure profile per product (implants per quarter, market share per jurisdiction, lots) as the denominator of incidence rates; a historical signal profile as the trend baseline; the indicators of the PMS plan with their statistical method (fixed threshold, Poisson test or cumulative sum chart, CUSUM) and significance level, for trend reporting under Art. 88; the IMDRF code catalog. | [`samples/seed/`](../../samples/seed/) |
| Knowledge base | Regulatory corpus, product knowledge, literature and historical signals, used for retrieval and citations. | [`samples/knowledge/`](../../samples/knowledge/) |
| Precedent candidates | Signals designed as precedent candidates, without a gold answer: the reviewers decide, and each file states only its learning goal. | [`samples/precedent_candidates/`](../../samples/precedent_candidates/) |

## 7 Metrics as PMS quality attributes

Each metric of the evaluation rounds answers a question that the owner of a PMS process would ask about triage. The table gives the definition and the legal anchor; the values are in the linked sections of the test results.

| PMS quality attribute | Question | Metric | Legal anchor | Result |
|---|---|---|---|---|
| Reportability | Is a reportable event recognised as reportable? | share of cases whose yes/no reportability matches gold | Art. 87(1) | [2.2](test-results.md#22-accuracy) |
| Incident category | Is the event classified as gold expects, for example as a death or unanticipated serious deterioration, another serious incident or an expected side effect? | category accuracy, strict and tolerant, also on undisputed gold | Art. 2(64)–(66), Art. 87(1) | [2.2](test-results.md#22-accuracy) |
| Deadline | Does the proposed deadline match the one gold expects? | deadline accuracy, strict on the cases with an expected deadline, and tolerant | Art. 87(3)–(5) | [2.2](test-results.md#22-accuracy) |
| Error direction | If the proposal is wrong, does it under-report? | number of lax and conservative errors per dimension; what-if under a stricter rule (estimated) | Art. 87(7) | [2.3](test-results.md#23-error-direction), [2.5](test-results.md#25-what-if-stricter-verifier-category-on-directed-dissent-estimated) |
| Route and jurisdiction | Is the report addressed to the right authority, in the right form? | route accuracy on the cases that gold rates as reportable | Art. 87(1), Art. 92 (electronic system on vigilance) | [2.2](test-results.md#22-accuracy) |
| Severity and causality | Are the seriousness and the relation to the device assessed as gold expects? | agreement with the gold classes | Art. 2(64), (65) | [2.2](test-results.md#22-accuracy) |
| Serious public health threat (SPHT) | Is an SPHT recognised, without false alarms? | precision and recall | Art. 2(66), Art. 87(4) | [2.9](test-results.md#29-duplicates-spht-and-similar-cases) |
| Duplicates | Is a second report of the same event attached to the existing case? | precision and recall; time to close a duplicate | Art. 88 (the counts behind trend reporting) | [2.9](test-results.md#29-duplicates-spht-and-similar-cases) |
| Similar cases | Are related signals linked so that clusters and trends become visible, without flooding the reviewer with weak links? | precision and recall of correlated case pairs; precision by similarity score | Art. 88 | [2.9](test-results.md#29-duplicates-spht-and-similar-cases) |
| IMDRF coding | Are the codes taken from the catalog, and are they the codes gold expects? | codes outside the bundled catalog (in both rounds the pilot catalog of 29 entries); exact and partial match per annex; code mismatch between medical agent and verifier. Catalog and gold used pilot codes, most of which mean something else in IMDRF Release 2026, so these metrics measure agreement with the pilot codes, not correct coding | none: coding terminology | [2.7](test-results.md#27-imdrf-coding) |
| Traceability | Can every statement in a rationale be traced to its source? | share of citations found verbatim; verdict of an LLM judge on a stratified sample | Art. 83(2) ("recording and analysing") | [2.11](test-results.md#211-citations-and-output-language) |
| Repeatability | Does the same signal get the same decision in a second run? | share of signals with identical decision fields in both runs | Art. 83(2) ("systematically") | [2.6](test-results.md#26-run-to-run-consistency) |
| Human review effort | How often must a human resolve a disagreement between agents, and does the disagreement point to real errors? | share of cases with dissent; fields in dissent; errors with and without dissent | Art. 87(3)–(5): review time counts against the deadline | [2.8](test-results.md#28-dissent-and-human-review-effort) |
| Time per case | How much of the reporting period does triage use? | backend latency from signal to case ready, as median (p50) and 95th percentile (p95); time in the queue and in processing | Art. 87(3)–(5): the periods run from awareness | [2.12](test-results.md#212-latency); target: [targets and actual values](test-results.md#targets-and-actual-values) |
| Throughput | Can triage keep up with the planned signal volume? | signals per day needed versus the ceiling of the serial worker (estimated) | Art. 87(3)–(5) | [6.3](test-results.md#63-throughput) |
| Cost per case | What does triage cost per signal? | tokens per case (measured); cost from list prices (estimated) | none: operational | [2.13](test-results.md#213-tokens-per-case), [cost model](../implementation/cost-model.md) |
| Freedom from anchoring | Do approved precedents bias new decisions? | effect of the precedent stage on decisions; cases in which a precedent was adopted as anchor | none: validity of the learning loop | [2.14](test-results.md#214-precedents-learning-loop) |
| Isolation between runs | Did one evaluation run influence another? | references from correlation to cases of other evaluation runs | none: validity of the measurement | [2.10](test-results.md#210-isolation-between-runs) |
| Source availability | Can the signal sources be reached? | reachability of the public endpoints in a manual smoke test | Art. 83(2) ("gathering") | [section 4](test-results.md#4-connector-smoke-test-measured) |

- Several metrics count only the cases for which gold defines the dimension, so n differs between rows ([2.2](test-results.md#22-accuracy)).
- The primary deadline metric compares the proposed deadline with gold; the cleanroom supplement separately scores the active day component. The deadline clock itself, which counts down from the awareness date and escalates, is deterministic and covered by the unit and rule tests ([section 2](#2-automated-tests-a-test-pyramid-with-mock-agents)).
- Not measured: the quality of report drafts and of the agents for periodic safety update reports and literature screening ([limitations](limitations.md)).

## 8 Reproduction

### Automated tests

Each suite in its own environment, on the code state named in [test results, section 1](test-results.md#1-automated-tests-measured), which also notes one dependency constraint:

```text
# backend/  (fresh virtual environment)
python -m pip install -r requirements-dev.txt
python -m pytest -q -p no:cacheprovider

# repository root, with the backend environment
python -m pytest extensions/plm/tests -q -p no:cacheprovider

# eudamed-gateway/  (second virtual environment)
python -m pip install -r requirements-dev.txt
python -m pytest -q -p no:cacheprovider

# frontend/
npm ci
npm test
```

### Regression harness

```text
python foundry/scripts/evals.py build
python foundry/scripts/evals.py run --base-url https://<APP_HOSTNAME>/api --label iq-off --out ab_off.json --min-pass 0
python foundry/scripts/evals.py run --base-url https://<APP_HOSTNAME>/api --label iq-on --out ab_on.json --min-pass 0
python foundry/scripts/evals.py compare ab_off.json ab_on.json --out ab.json
```

Switch the feature in the backend between the two runs. A bearer token for a deployed backend is read from `PMS_API_TOKEN`. Run the harness only against a test environment ([section 3](#3-regression-harness-in-this-repository)).

### Evaluation rounds

The commands are listed in [test results, section 9](test-results.md#9-reproduction). They need the evaluation harness `evals/` as of 2026-11-21, which is not part of this release, API access with the admin role and the deployed models.

## Related

- [Test results](test-results.md): all numbers, with status, source, code state and date
- [Limitations](limitations.md): what the method and the numbers cannot show
- [Cost model](../implementation/cost-model.md): cost per case and per year, estimated
- [Regulatory requirements](../regulatory-requirements.md): the MDR obligations behind the metrics
- [ADR-010: model selection and eval gate](../decisions/ADR-010-model-selection-and-eval-gate.md)
- [ADR-008: blinded verifier](../decisions/ADR-008-blinded-verifier.md)
- [Learning loop and precedents](../learning-loop-precedents.md)
- [Agent definitions and regression harness](../../foundry/README.md)
- [Sample data](../../samples/README.md)
- [Glossary](../glossary.md)
