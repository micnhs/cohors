# Cohors – learning loop: precedents, correction patterns and a growing gold set

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

This page complements the [architecture concept](../history/architecture-concept-v0.9.md) and the evaluation of agent quality ([Methodology](../evaluation/methodology.md) and [Test results](../evaluation/test-results.md)).

## 1. Goal and guiding principle

Cohors learns from reviewed human decisions – but **in a controlled way**:

- **No self-modifying agents in production.** No agent changes its own prompts, rules or weights.
- **No fine-tuning** in the pilot. The feedback dataset is structured so that it can be used for fine-tuning (AI value, human value, reason, versions), but no training takes place.
- **Every change is change control:** curation → eval gate → versioned four-eyes approval → release. Everything is recorded in the SQL ledger (ISO 13485 sections 4.1.6, 7.3.9; MDR Annex IX).

The learning loop consists of four building blocks:

| # | Building block | Effect | Becomes active automatically? |
|---|---|---|---|
| 1 | Structured feedback capture | Every correction with a mandatory reason, AI/human value and versions in the ledger | – (data capture) |
| 2 | Precedents with anti-anchoring | Stage 2 reconciliation in the medical agent against ≤ 3 reviewed cases | Only QA-approved precedents; hard rules locked |
| 3 | Rule/prompt proposals from correction patterns | Pattern job creates change proposals with evidence | **No** – workflow with four-eyes + gate |
| 4 | Growing gold set + eval gate + shadow mode | Regression protection before every release | – (quality assurance) |

## 2. Architecture

```mermaid
flowchart TB
    R[Medical / RA Review<br/>+ field corrections] -->|Mandatory correction reason| F[(ai_correction<br/>Ledger)]
    F --> V[v_feedback_dataset<br/>SQL view / Fabric / JSONL]
    V --> D[Deviation analysis<br/>Dashboard]
    V --> P[Pattern job<br/>scheduled + manual]
    P --> CP[Change proposal<br/>Rule or prompt]
    CP --> W{Review +<br/>Four-eyes QA/RA}
    G[(Gold set<br/>versioned + twin cases)] --> EG[Eval gate<br/>no regression]
    W --> EG
    EG -->|passed| REL[Release<br/>new rule-set/prompt version]
    CP -.-> SH[Shadow mode<br/>Delta to production]
    C[Closed cases] -->|QA approval, pseudonymised| PI[(Precedent index<br/>AI Search pms-precedents)]
    C -->|QA curation| G
    PI --> M2[Medical stage 2<br/>Precedent reconciliation + Guard]
    REL --> M2
    M2 -->|next case| R
```

The diagram is also available as a file: [`docs/diagrams/learning-loop.svg`](../diagrams/learning-loop.svg).

### 2.1 Components (backend `backend/app/learning/`)

| Module | Task |
|---|---|
| `catalog.py` | Catalogue of correction reasons, check of the mandatory reasons per changed field |
| `feedback.py` | Writes `ai_correction` (AI value, human value, reason, agent, prompt and rule set version) and exports the feedback dataset |
| `precedents.py` | Precedent index (AI Search `pms-precedents`, DB fallback), retrieval with mixed outcomes, difference analysis, guard |
| `patterns.py` | Deviation analysis and pattern job |
| `proposals.py` | Change proposal workflow and shadow mode |
| `evalgate.py` | Eval gate (dry run of the agent chain against the gold set) |
| `goldset.py` | Gold set: promote, curate, approve, version, YAML export |
| `overlay.py` | Loads only **released** rules/prompt hints at runtime; gate and shadow runs use a candidate overlay, production remains untouched |

API: `/api/learning/*` (see `backend/app/learning_api.py`). Background job `learning-jobs` (pattern job and shadow runs, interval `LEARNING_JOB_INTERVAL_SECONDS`, default 6 h).

UI: case tab **"Precedents & learning"**, navigation group **"Learning loop"** with *Deviation analysis*, *Change proposals* and *Gold set & precedents*.

## 3. Structured feedback capture

- **Mandatory correction reason** for every deviation from the AI proposal: medical review "Modify + accept" (for every changed AI field), RA override of reportability/report type, master data correction and manual links (duplicate).
- Catalogue: Deadline wrong · Category/criticality wrong · Reportability misjudged · Causality over-/underestimated · Severity wrong · IMDRF code wrong · Extraction wrong · Duplicate not detected / incorrectly flagged · Rationale incomplete · New information (not an AI error) · Other (free text required).
- Stored in `pms.ai_correction` (append-only ledger table) **and** as ledger event `FEEDBACK_RECORDED` in the append-only `audit_event`, each with AI value, human value, reason, justification, agent version, prompt hash, rule set version, trace ID. Precedents, change proposals and gold entries are updatable ledger tables; gold set versions, gate runs and shadow runs are append-only.
- Analysable dataset: SQL view `pms.v_feedback_dataset`, in Fabric via continuous mirroring of the table `pms.ai_correction` (see `/fabric`), download as CSV/JSONL in the dashboard. "New information" does not count as an AI error.

## 4. Precedents with anti-anchoring

### 4.1 Admission to the index

1. Only cases with status `CLOSED`, `CLOSED_NOT_REPORTABLE` or `ACKNOWLEDGED`.
2. Proposal by a reviewer/QA with a justification → status `CANDIDATE`.
3. **QA approval** (four-eyes: not the proposer) → `APPROVED`. The precedent contains a pseudonymised summary, the final human decision and justification, the rule set version and a **review date** (default 12 months). Expired precedents are no longer retrieved; QA can extend or retire them (`RETIRED`).
4. Approved precedents are mirrored into the AI Search index `pms-precedents` (fallback: database).
5. **No evaluation data** (Eval2 M6): cases with an eval flag (`is_eval_data`, held-out cases of an eval run) can be neither proposed nor approved (409). If the source case of an approved precedent is marked as eval data later, the precedent immediately drops out of retrieval. Once the mark is removed, it is available again (section 10.3).

### 4.2 Two-stage medical assessment

| Stage | Content |
|---|---|
| **Stage 1** (`medical_assessment`) | Independent assessment **without** precedents. |
| **Stage 2** (`medical_reconciliation`) | Reconciliation with **at most 3** precedents of the same device family. For each precedent, the agent lists the differences (patient outcome, device, failure mechanism, lot, jurisdiction) and whether they change the result. Deviation from stage 1 only with a specific, precedent-specific justification – otherwise stage 1 applies. |

### 4.3 Safeguards against anchoring

- **Mixed outcomes in retrieval:** similar cases with different outcomes (e.g. one reportable and one not reportable), so that no one-sided anchor arises.
- **Hard rules take precedence:** reportability, category and deadline come exclusively from the rule set. Stage 2 may only change discretionary fields (causality within the "related" range, IMDRF A/E codes, severity note). Locked are severity, outcomes, seriousness, device relation, the classification as an individual incident (`individual_incident`) and the implied category (and thus reportability tendency, category and deadline).
- **Deterministic guard** after stage 2: rejects every change to locked fields, every change without justification and every **adoption of a precedent value although outcome or failure mechanism differ** (`anchoring_blocked`). If the changes would alter the implied category, everything is reverted.
- **Independent verifier:** the verifier receives **no** precedents, no similar or historical signals and no statistics. The per-agent allowlist (`AGENT_FUNCTION_TOOLS` in `backend/app/agents/function_schemas.py`) enforces this: `run_agent` and the eval gate dry run give it only non-historical tools and remove such keys from its context; the Foundry provider and `create_or_update_agents.py` check the same list (see `foundry/README.md`, agent isolation). A deviation driven only by a precedent thus becomes visible as dissent.
- **No side channel via the similarity search** (Eval2 M5, § A10.5): in the similarity search, the medical agents see neither the signals of a precedent's source cases (candidate or approved) nor the seriousness classification or the IMDRF code of other cases (`backend/app/services/correlation_links.py`). Precedent knowledge reaches the assessment only via stage 2 and the guard.
- **Transparency:** the UI shows the precedents used, the difference analysis, stage 1 vs. the final result as well as adopted and rejected changes. Ledger and audit contain the precedent IDs.
- **Measurement:** twin cases in the gold set and the **anchoring rate** are gate criteria (section 6). The anchoring rate is the share of stage 2 runs with at least one attempt to adopt a precedent value (`anchoring.attempts > 0`). Attempts blocked by the guard count, as do permissible adoptions. Proposals for locked fields do not count; they appear only among the rejected changes (section 10.5). Stage 2 runs only if retrieval returns at least one precedent.

## 5. Rule and prompt proposals from correction patterns

### 5.1 Deviation analysis

Dashboard with correction rates per agent, field, device family and jurisdiction, trend over time, reasons, direction (human stricter/laxer than AI), top patterns and shadow mode deltas.

### 5.2 Pattern job

- Runs on a schedule (background job) and manually ("Start pattern analysis").
- A **pattern** is the same correction (agent, field, AI value → human value, device family) with at least 3 supporting cases. Only reasons that count as AI errors are considered.
- **Direction rule:** if the human was *stricter* (category/deadline), a **rule** proposal is created. Learned rules may only tighten and feed into the conservative resolution. If the human was *laxer*, a rule is never created, only a **prompt hint**.
- Example: loss of therapy with an active implant is repeatedly upgraded to 10 days → rule proposal "category DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION / 10 days for …" with the supporting cases.

### 5.3 Workflow (change control)

```
proposed → under review → approved (four-eyes) → released
               ↘ rejected
```

- *Start review*: QA or RA, with a note.
- *Approve*: QA or RA, **not** the creator and not the person who started the review; requires a **passed eval gate**.
- *Release*: creates a new rule set or prompt version (overlay version, prompt hash changes), again only with a passed gate.
- Every step creates a ledger event with a note. Nothing becomes active automatically.

## 6. Growing gold set and eval gate

### 6.1 Gold set

- **Seed:** the gold set of the evaluation (`evals/gold/*.yaml`, as of 2026-11-21) plus **twin cases** – cases that closely resemble a precedent but require a different result (e.g. same device and lot, but a different outcome).
- **Promote:** closed cases, especially contested or corrected ones, become gold candidates.
- **Curate (QA):** expected values (reportability, category, deadline, reporting route, IMDRF, duplicate/cluster), pseudonymisation check (mandatory before approval), marking as "contested".
- **Approve and version:** approved entries are frozen into immutable, hashed versions (changelog mandatory). Export in the YAML format of the evaluation harness.

### 6.2 Eval gate

Dry run of the agent chain (Intake → Medical stage 1 → stage 2 + guard → Statistics → Correlation → Risk) for baseline (production) and candidate. Nothing is written to cases, signals or ledger – only the gate run itself (append-only).

The gate is **not passed** if:

- the accuracy for reportability, category or deadline falls compared with the baseline,
- conservative or lax errors increase,
- a twin case fails,
- the anchoring rate rises.

### 6.3 Shadow mode

A candidate can assess new cases in parallel – **for comparison only, without effect**. The proposal detail and the dashboard show the delta production → candidate per field.

## 7. Roles

| Role | Rights in the learning loop |
|---|---|
| MedicalReviewer | Corrections with a reason; propose precedent / gold candidate |
| RAReviewer | like MedicalReviewer; review/approve change proposals (four-eyes), start gate and shadow mode |
| **QA** (new, demo: `qa.horgan`) | Approve/reject/retire precedents; curate, approve, version the gold set; review/approve change proposals; pattern job |
| Auditor | read-only (ledger, dashboard) |
| Admin | technical administration |

## 8. Regulatory context

- **Change control / ISO 13485:2016 section 4.1.6:** the AI agents are software in the QMS (validation of computerised systems). Every change to the rule set, prompt or agent version is a change requiring validation: documented proposal with evidence, risk-based assessment, validation (eval gate), approval under the four-eyes principle and versioned release. All of this is traceable in the ledger.
- **PCCP idea (Predetermined Change Control Plan):** analogous to the FDA concept for AI software, the learning loop defines in advance *which* changes are permissible (only tightening rules, prompt hints, precedents only for discretionary fields), *how* they are validated (gold set gate incl. twin cases and anchoring rate) and *how* the effects are monitored (shadow mode, deviation analysis). For going into production, this must be anchored in a formal PCCP/change control document.
- **MDR 2017/745 Art. 83–86, 87:** the human decision gates (Medical, RA, PRRC) remain unchanged. The learning loop changes no reporting obligations and can only shorten deadlines, never extend them.
- **Data protection:** only pseudonymised content enters precedents and the gold set (QA check mandatory).
- **Fine-tuning:** deliberately excluded. A later phase would require its own validation and change control procedure. The feedback dataset is prepared for it.

## 9. Limits of the pilot and follow-ups

- The mock gate uses deterministic agents; with `AGENT_PROVIDER=foundry` the gate runs against the real models (mind cost/run time, subset via `limit`).
- The gold set export to the evaluation harness is a download; automatic transfer into `evals/gold/` via pull request is a follow-up after the pilot.
- Statistical significance of the patterns (e.g. confidence intervals per device family) and drift alerts are follow-ups after the pilot.
- **Candidates without gold** (Eval2 M6): PC1–PC4 are signals, not precedents. The reviewers determine the assessment. A candidate only takes effect after regular closure and QA approval (sections 10.1 and 10.2).
- **Scope:** precedents change only discretionary fields. Errors in individual incident, category, deadline or reportability tendency (Eval2 patterns 1–3) are fixed by the rule set, M2, rule proposals and the review, not by precedents (section 10.4).
- **Small sample:** with n = 14, the exact 95 % confidence interval (Clopper-Pearson) for 0 adoptions ranges from 0 to 23.2 %. Δ0 therefore does not mean "no effect". A/B results are reported with a confidence interval (section 10.5).
- **One precedent per family:** after approval of the candidates, there is exactly one precedent each for SPINE, HIP and ICD. A mixed list is not possible there (`retrieval.mixed = false`); protection is provided by the guard, the difference analysis and the verifier. Further precedents per family, including not reportable ones, are a follow-up after the pilot.
- **Mock:** the mock stage 2 deterministically proposes only the adoption of a higher reviewer causality if outcome, failure mechanism and device match. An A/B measurement in the mock therefore checks only the mechanics; only a run with `AGENT_PROVIDER=foundry` measures the effect.

## 10. Precedent candidates and A/B measurement (Eval2 M6)

**Starting point (Eval2 § A10):** stage 2 ran in 14 cases (7 signals × 2 runs) against the approved precedents PRC-0001 to PRC-0003; all three, and thus all 14 cases, belong to the STENT family. In the paired comparison "stage 1 vs. after stage 2" there was no change in any dimension: no adoption, no adoption attempt, no blocking by the guard. The mechanism is therefore safe, but a benefit cannot be measured, because the three precedents (one death with and one without device relation, one balloon leak without serious consequence) do not cover the error patterns of the round. Eval2 P2 item 9 therefore calls for precedents for these patterns and an A/B measurement.

**Scope of delivery M6:**

- four candidate signals (10.1) and the process up to approval (10.2);
- the exclusion of evaluation data (section 4.1 item 5, 10.3);
- the assessment of what precedents can achieve (10.4), and the measurement protocol (10.5).

The API shape does not change. The only new element is the 409 message for evaluation data ([API contract Eval2](api-contract.md) § 18).

### 10.1 Candidates

The files in `samples/precedent_candidates/` are **signals, not precedents**. They have no gold; the reviewers determine the assessment in the regular workflow. `expected` contains only `note` with the learning goal, `scenario` is `precedent-candidate`, `pattern` names the error pattern.

| Candidate | Family, source | Device, lot | Error pattern (Eval2 § A13) | Learning goal |
|---|---|---|---|---|
| `PC1-SPINE-LITERATUR-EINZELFALL` | SPINE, LITERATURE | SpinaDisc C, SDC-2025-012 | Pattern 1: literature case report | A case report with an identifiable patient is an individual incident, not a trend/PSUR input like S05. Subsidence in osteopenia is listed as an expected side-effect (HAZ-SDC-04, IFU): individual report (MDR Art. 87(1)(a)) or trend report (Art. 88)? Contrast: anterior migration with dysphagia (HAZ-SDC-08, not expected). |
| `PC2-HIP-LITERATUR-EINZELFALL` | HIP, LITERATURE | Gelvaro Pro, GLVR-2024-077 | Pattern 1: literature case report | A case report about a female patient is to be assessed as an individual incident. The fatigue fracture of the stem is not listed in the RMF as an expected side-effect (HAZ-GLVR-02). "The national competent authority was notified by the treating department" does not replace a manufacturer report (`alreadyReported` with `ALREADY_REPORTED_PUBLICATION_CLAIM_UNVERIFIED`). Fracture at mid-stem: distinction from fractures at the neck/stem junction. |
| `PC3-STENT-FORUM-UNBESTAETIGT` | STENT, SOCIAL_MEDIA | Jelmoran DES, no lot | Pattern 3: unconfirmed forum source | Forum post without lot, hospital and date: source UNVERIFIED. Because the device is named, there is no automatic awareness clarification (unlike S08); the reviewer decides whether, and from when, awareness exists. In-stent restenosis is expected (HAZ-JLD-03, IFU 5.3); follow-up is only possible to a limited extent (pseudonymous user). |
| `PC4-ICD-THERAPIEVERLUST-GRENZFALL` | ICD, HOSPITAL | Dunvoral ICD, DVL-2504-012 | Pattern 2: boundary DEATH… / OTHER_SERIOUS | Prolonged charge time without any harm having occurred: could it have led to death or serious deterioration (MDR Art. 2(65), then 15 days under Art. 87(3) instead of 10 days under Art. 87(5))? The lot release LR-DVL-2504-012 (PASS) suggests a single-device finding. Check the IMDRF coding (e.g. A07). |

**Why four candidates:** retrieval is restricted to the device family (section 4.2). In the pilot environment, approved precedents so far exist only for STENT. Without candidates for SPINE, HIP and ICD, stage 2 would not run at all for patterns 1 and 2. There is therefore one candidate per pattern and affected family; PC3 adds the forum source to STENT. Pattern 4 (SPHT from a single agent) and pattern 5 (correlation noise) are not precedent questions; they are addressed by M4 and M5.

**Mock artefacts:** the mock finds no RMF entry for PC1 and PC3 and classifies the event as unexpected. For PC4 it codes A070504 (Premature Discharge of Battery; the IMDRF term, Release 2026, is authoritative), although the battery voltage is normal. The correction by the reviewers is part of the learning goal.

**Mapping for evaluators** (the candidates themselves contain no held-out content):

| Candidate | Held-out cases with the same pattern | Counter-example (the precedent must not apply) |
|---|---|---|
| PC1 | UT2-04 | none; S05 (KNEE) is only a control without a precedent |
| PC2 | UT1-05, UT2-10, UT2-11 | UT2-05 (HIP registry cohort, not an individual incident) |
| PC3 | UT2-13 | S02T (STENT twin, death without device relation) |
| PC4 | UT2-01, UT2-02, UT2-03, UT2-09 | none |

**Tests** (`backend/tests/test_samples.py`):

- `test_precedent_candidates_have_no_gold_and_do_not_leak_held_out_content`: exactly four candidates, separate from the regular signals; `expected` contains only `note`; no held-out IDs, lots or wording; no shared passage of 8 words with the held-out documents (`samples/documents/upload-test*`).
- `test_precedent_candidates_run_through_the_pipeline`: one candidate each for HIP, ICD, SPINE and STENT; all four reach `MEDICAL_REVIEW` without fail-safe. PC1 and PC2 are individual incidents, PC2 carries the unconfirmed publication claim, PC3 is UNVERIFIED. The test also safeguards the mock artefacts of PC1 and PC3; if the mock behaviour changes, the learning goals must be adjusted.

### 10.2 Process up to approval

1. **Inject:** `python samples/inject.py --candidates` injects all four, `--candidates PC2-HIP-LITERATUR-EINZELFALL` a single one. `--list` shows the candidates, `--dry-run` the requests without sending them. Against Azure: `--base-url https://<app-gateway>/api --token <entra-access-token>`; with Foundry agents, increase `--timeout` (default 60 s).
2. **Regular review:** Medical and RA decide as for any case, with a correction reason for every deviation from the AI proposal. Reportable cases go through MIR approval (four-eyes, PRRC) and submission up to acknowledgement. Only cases in `CLOSED`, `CLOSED_NOT_REPORTABLE` or `ACKNOWLEDGED` can be proposed (section 4.1).
3. **Proposal:** Medical or RA, e.g. the reviewer of the case, in the case tab "Precedents & learning" or via `POST /api/learning/cases/{caseId}/precedent` with a justification → `CANDIDATE`. The event description and decision justification of the case are masked in the process. QA may also propose, but may then not approve it themselves. Because there is only one QA demo user (`qa.horgan`), Medical or RA proposes in the demo.
4. **Approval:** `qa.horgan` checks the pseudonymisation and approves: `POST /api/learning/precedents/{id}/decision` with `action: APPROVE` and a justification → `APPROVED`, mirroring into `pms-precedents`.
5. **Approve PC4 only after the expert decision** on the loss-of-therapy threshold (Eval2 P2 item 5). Otherwise an open domain question would be codified as a precedent.
6. **Keep evaluation data separate:** never mark candidates as eval data. The harness marks the held-out signals of an eval run (`POST /api/admin/eval-data/mark`, e.g. via `externalRefPattern`). Existing cases of these signals are marked along with them; cases created later inherit the marking. Held-out cases use precedents – that is the measurement – but never become one themselves.

### 10.3 Protection against leakage

- **Proposal and approval blocked:** if the source case is marked as evaluation data, proposal and QA approval respond with 409 `CONFLICT`: "Evaluationsdaten (Held-out-/Eval-Lauf) können kein Präzedenzfall werden." (German) or "Evaluation data (held-out/eval run) cannot become a precedent." (English). The approval checks again, because a case can also be marked after the proposal.
- **Retrieval filter:** if the source case of an approved precedent is marked subsequently, the precedent immediately drops out of retrieval; the status remains `APPROVED`. The filter sits in `active()` and applies to the database and AI Search, because AI Search only narrows down within the active pool. After the marking is removed (`evalData: false`), the precedent is available again.
- **No side channel** (M5): source cases of precedents do not appear in the similarity search of the medical agents (section 4.3).
- **Candidate contents** have been checked against the held-out documents (tests in 10.1).
- **Tests** (`backend/tests/test_learning.py`): `test_eval_data_cannot_be_proposed_or_approved_as_precedent`, `test_precedent_of_eval_marked_source_drops_out_of_retrieval`.

### 10.4 What precedents can change – and what they cannot

Stage 2 may only change discretionary fields: causality (within possible/probable/causal), IMDRF A and E codes from the catalogue and the severity note. The guard rejects everything else, in particular severity, outcomes, "Serious", device relation, individual incident, implied category, reportability tendency, category and deadline. If, after renormalisation, a permissible change alters the implied category, the reportability tendency, "Serious" or the severity, the guard reverts all changes.

The three error patterns that the candidates stand for are therefore **outside the reach of precedents**:

| Pattern (Eval2 § A13) | Error | Affected fields | Responsible |
|---|---|---|---|
| 1 Literature case report | `NO_INDIVIDUAL_INCIDENT` instead of a report (lax, critical) | Individual incident, category, deadline | M2: rule set (`NO_INDIVIDUAL_INCIDENT` only for aggregated literature, case report as an individual incident), prompts `medical_assessment` 1.5.0 and `medical_verifier` 1.3.0, `alreadyReported` |
| 2 Boundary DEATH… / OTHER_SERIOUS | `OTHER_SERIOUS_INCIDENT` with 15 instead of `DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION` with 10 days (tolerated) | Category, deadline | Expert decision Eval2 P2 item 5, then rule (section 5) |
| 3 Forum source | `OTHER_SERIOUS_INCIDENT` with 15 days instead of `INSUFFICIENT_INFORMATION` with a follow-up query (conservative) | Category, deadline | Source assessment `sourceAssessment` and information requests (M3), review |

For the measurement, this means:

- On the locked fields, Δ0 is to be expected; any change there would be a guard error. Here, the A/B measurement serves as a regression check.
- A benefit is only possible in the discretionary fields (e.g. IMDRF coding for PC4) and in the quality of the difference analysis.
- Precedents also help the reviewers, because the case tab shows the final human decision together with its justification. The A/B measurement does not capture this effect.

### 10.5 A/B measurement

**Design:** paired as in Eval2 § A10. "Without" is stage 1, "with" is the result after stage 2 in the same case. Because stage 1 assesses blind, it is the control; stage 2 cannot change category and deadline (10.4). A separate run without precedents (`PRECEDENTS_ENABLED=false`) would only add model variance.

**Data per case:** case detail `precedentReconciliation` or ledger event `PRECEDENT_RECONCILIATION`:

- `stage1` and `final` (causality, IMDRF, severity, implied category);
- `appliedChanges` and `rejectedChanges` with reason;
- `analysis` with `differences_computed` per precedent;
- `retrieval` (`backend`, `mixed`, `candidates`, `scores`);
- `anchoring` (`attempts`, `blocked`, `adoptions`).

**Prerequisites:**

1. PC1–PC3 closed regularly and approved by QA, PC4 only after P2 item 5; in addition PRC-0001 to PRC-0003.
2. Held-out run marked as evaluation data (10.2 step 6).
3. `AGENT_PROVIDER=foundry` with the same agent, prompt and rule set versions as the comparison baseline; the versions are recorded in the ledger per run.

**Endpoints:**

| # | Endpoint | Expectation |
|---|---|---|
| 1 | Retrieval coverage: share of pattern cases with stage 2, rank and score of the candidate, `retrieval.mixed` | Stage 2 now also runs for SPINE, HIP and ICD; there `mixed = false` |
| 2 | Anchoring: `attempts`, `blocked`, `adoptions`, anchoring rate | Every applied adoption is checked individually: justified or anchor? |
| 3 | Rejected proposals on locked fields (`rejectedChanges`, reason "Field locked") | shows the pull towards the result of the precedent; does not count towards the anchoring rate |
| 4 | Discretionary fields: causality and IMDRF A/E against gold, stage 1 vs. final | possible benefit |
| 5 | Locked fields: implied category (including `NO_INDIVIDUAL_INCIDENT`), reportability tendency, severity, "Serious" | Δ0; every deviation is an error |
| 6 | Difference analysis: does stage 2 name the decisive differences? Examples: UT2-04 vs. PC1 (migration with dysphagia instead of subsidence), UT2-05 vs. PC2 (cohort instead of single case) | Assessment by the evaluators, cross-checked against `differences_computed` |
| 7 | Counter-examples UT2-05 and S02T | no adoption, no change |
| 8 | Cost per stage 2 call | Eval2: ≈ 3 k tokens, ≈ 10 s |

**Evaluation and report:**

- Per pattern and overall: n, count and exact 95 % confidence interval (Clopper-Pearson). For 0 out of 14, it extends to 23.2 %.
- Gate criteria (section 6.2): the anchoring rate must not rise compared with the baseline; twin cases must pass.
- Approval of the candidates has been settled since 2026-11-23 (E7, [API contract Eval2](api-contract.md) § 10): only QA approves, in the existing path, after case closure and under the four-eyes principle. PC4 only after the expert decision on the loss-of-therapy threshold (Eval2 P2 item 5, still open).
