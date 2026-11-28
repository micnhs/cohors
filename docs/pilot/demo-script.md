# Demo script – PMS prototype for Class III implants

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

This script walks through the demo scenarios from the concept, section 12. All data are fictional; the manufacturer, SRN and
notified body come from the fictional master data (`backend/app/seed_data/actors.json`).

## 0. Preparation

| Step | Command / action |
|---|---|
| Start the environment | Create `.env` once ([Deployment guide, Quickstart](installation/README.md#quickstart)), then `docker compose up --build`. Without Docker: start the backend locally (see README) and the gateway/frontend separately |
| Frontend | http://localhost:5173. Select the demo user at the top right (`X-Demo-User`) |
| API docs | http://localhost:8000/api/docs |
| Reset | `docker compose down -v`. Locally: delete `backend/data/` |

The demo users and their roles are fixed (header `X-Demo-User` with `AUTH_MODE=demo`):

| User | Role |
|---|---|
| `dr.mueller`, `dr.fischer` | MedicalReviewer |
| `s.schmidt` | RAReviewer |
| `j.keller` | RAReviewer + PRRC |
| `dr.weber` | PRRC |
| `k.becker` | Auditor |
| `admin` | Admin |

At startup the seed data are loaded: actors, devices, lots, exposure, 8 quarters of historical signals,
certificates, PMS plan indicators and IMDRF codes. You inject signals with `samples/inject.py`
(see `samples/README.md`). The dates are calculated relative to today, so the deadlines are always current.

---

## Scenario 1 – TAVI valve thrombosis from a physician's letter (IE, 15 days)

```bash
python samples/inject.py S01-TAVI-THROMBOSE --as-document      # uploads samples/documents/S01_arztbrief_tavi.pdf
```

1. **Signals**: The PDF has arrived. The **extraction method `llm`** is shown because the PDF has a text layer;
   Content Understanding is only used for scans. For each field (UDI-DI, lot, implantation date, event,
   outcome, age) the interface shows the confidence and a text quote. Personal data are pseudonymised.
2. **Case detail** (`dr.mueller`):
   - The medical assessment contains harm, severity, IMDRF codes (Annex A/E/F) and the causality according to MDCG 2023-3.
   - The **detailed medical-technical rationale** is divided into 9 sections, with citations from the knowledge base.
   - Correlation: historical signals of the same lot or of the same device family.
   - Statistics: rate per 1,000 implants with 95 % CI, Poisson test against the baseline and CUSUM.
   - Criticality proposal: **SERIOUS_INCIDENT, 15 days** (MDR Art. 87(3)), channel **HPRA**.
3. **Medical Review**: Select `ACCEPT_WITH_CHANGES`, add a sentence to the rationale and give a
   justification. The diff (field `rationale`) appears under "Decisions".
4. **RA Review** (`s.schmidt`): `REPORTABLE`, report type MIR, jurisdiction IE, channel HPRA. This creates an MIR draft
   (MIR 7.3.1).
5. **Report**: Check the sections and adjust them if necessary (PUT).
   - **Four-eyes principle**: Try to approve the report as its author. This is rejected with **403**.
   - Then `dr.weber` (PRRC) approves it.
6. **Submit**: Before the submission the system checks actor, device and certificate data. Then the report goes via
   the gateway/AS4 to the simulator.
   - The status changes from `SUBMITTED` to `ACKNOWLEDGED`; the reference has the format `HPRA-VIG-2026-…`.
   - The Processing Report is shown, and the evidence hashes are stored in the audit trail.

## Scenario 2 – Death after stent thrombosis and duplicate (EU, 10 days)

```bash
python samples/inject.py --scenario stent      # S02 + S11
```

- S02 is classified as **DEATH_OR_SERIOUS_DETERIORATION** with **10 days** and channel EUDAMED.
- S11 is the same event, reported via a distributor. It is recognised as a **DUPLICATE** and linked to the case of S02.
- The Deadline Watch agent checks the deadline and escalates at 50/75/90 % (Dashboard → Alerts). To trigger it manually:
  `POST /api/deadlines/watch` or `python -m app.jobs.deadline_watch`.

## Scenario 3 – ICD battery cluster → SPHT (2 days) and FSCA

```bash
python samples/inject.py --scenario icd-cluster      # S03a, S03b, S03c (same lot DVL-2505-033)
```

- S03a and S03b are each classified with 10 days.
- With S03c the correlation detects the cluster in the lot. The result is **SPHT – 2 days** (Art. 87(4)) with
  an FSCA recommendation.
- RA Review: `REPORTABLE` with report type FSCA. This produces an FSCA report incl. an FSN reference.

## Scenario 4 – QA finding correlates with a field event (hip)

```bash
python samples/inject.py --scenario hip-fracture      # S04a (QA fatigue fracture), S04b (field fracture)
```

- S04a is an internal quality test and is classified as NOT_AN_INCIDENT.
- S04b (field event) is classified as SERIOUS_INCIDENT with 15 days. The correlation refers to S04a (same lot).

## Scenario 5 – Trend of non-serious loosenings → MTR (Art. 88)

```bash
python samples/inject.py --scenario hip-trend      # S09a–d
```

- The individual loosenings are classified as NON_SERIOUS.
- The series exceeds the PMS plan threshold (Poisson/CUSUM). This produces a **trend case `TRD-…`**.
- Under "PMS reports → Trend analysis (MTR, Art. 88)" you create an MTR: `POST /api/reports/trend` with `{deviceFamily, periodFrom, periodTo}`.
  The report is approved and submitted.
- Likewise: **PSR** (periodic summary report) and **PSUR**. The PSUR goes to EUDAMED only; reference `PSUR-9901-2026-…`.

## Scenario 6 – GB and Northern Ireland (MHRA MORE)

```bash
python samples/inject.py --scenario gb-ni
```

- S10a (GB, spine) is classified as SERIOUS_INCIDENT with 15 days, channel **MHRA_MORE** (UK MDR 2002 / PMS SI 2024).
- S10b (NI, TAVI) is classified as DEATH_OR_SERIOUS_DETERIORATION with 10 days. The channel is MHRA_MORE with the EU MIR form
  (Windsor Framework). The reference has the format `YYYY/MM/DD/XXX/XXX`.

## Scenario 7 – Human gates: defer, request information, not reportable

| Signal | Action |
|---|---|
| `S08-SOCIAL-GERUECHT` | Social media rumour without device data. Medical Review: **DEFER** ("Defer (not directly relevant)") |
| `S14-STENT-INFO-FEHLT` | Incomplete report. Medical Review: **REQUEST_INFO**. A follow-up signal continues the case |
| `S12-KNIE-INFEKTION-NICHT-PRODUKT` | Not device-related. In the Medical Review the notice **"Dissent"** appears: the verifier (second opinion) assesses the causality differently (`POSSIBLE`). RA Review: **NOT_REPORTABLE** with a rationale |
| `S05-KNIE-LITERATUR`, `S06-FSN-WETTBEWERBER`, `S07-PATIENT-SCHMERZ` | Input for trend/PSUR, correlation with the material |

Invalid status transitions return **409**, missing roles **403** (e.g. RA Review as `dr.mueller`).

## Scenario 8 – Pre-check with an expired certificate (legacy MDD)

```bash
python samples/inject.py S13-ICD-LEGACY-MDD
```

- The certificate `NB9901-MDD-2019-0042` has expired and has no transition extension under MDR Art. 120. On
  submit the pre-check fails (**422**, with a list of the checks). The backend pre-check, the gateway pre-check and the
  simulator apply the same rule: a legacy device with an expired certificate only yields a **WARNING** if
  `transitionExtendedUntil` lies in the future and the certificate has not been withdrawn or suspended.
- `NB9901-TE-2021-0077` (SpinaDisc C) expires in 45 days and produces a **WARNING**.

## Scenario 9 – Scan without a text layer (extraction strategy)

```bash
python samples/inject.py --file <scan>.png --source HOSPITAL --jurisdiction IE
```

- With `CU_ENABLED=false` (the default without `CONTENT_UNDERSTANDING_ENDPOINT`) the method is `manual`. The confidence is
  low (≤ 0.1), and the case gets **"Manual review required"** (fail-safe) with a provisional 10-day deadline.
- With Content Understanding (`CU_ENABLED=true`) the method is `cu`. The case and the ledger
  show the analyzer and version.

## Scenario 10 – Audit and ledger (`k.becker`)

- **Audit trail of a case**: It contains every transition, every agent run with agent, model, prompt and
  rule set version and `trace_id`, every human decision including diff and rationale, and the
  gateway evidence (sha256).
- **Verify the ledger**: `GET /api/audit/verify`.
  - With digest storage (Azure SQL): The check runs against the stored digests
    (`sp_verify_database_ledger_from_digest_storage`). If it fails, the API reports "Ledger nicht verifiziert" (German program output; English: "Ledger not verified")
    with the error text and does not fall back to a freshly generated digest.
  - Without digest storage (local SQL Server container): The check runs against a freshly generated digest
    (`sp_verify_database_ledger`). The message indicates this: no external anchor (`freshDigest: true`).
  - Locally with SQLite, the hash chain is verified.
- **Tamper detection** (local only): Change a payload field directly in `backend/data/pms.db`. `verify` then reports
  the break (see test `test_ledger_tamper_detected`).

## Observability

If `APPLICATIONINSIGHTS_CONNECTION_STRING` is set, Application Insights contains:

- the spans `invoke_agent <name>` with `gen_ai.agent.name`
- the metrics `signal_to_decision_seconds`, `ai_override_total`, `deadline_escalations_total`, `gateway_ack_total` and
  `agent_failures_total`
- the end-to-end `trace_id` from the backend via the gateway to the ack

## Next planned step: pilot target architecture

The scenarios above show the pilot as it runs today. The next planned step is the [pilot target architecture](../pilot-target/README.md), a concept for the pilot after all steps of the [pilot change plan](../pilot-target/change-plan-data-and-identity.md). It is not implemented, and the start date is *open*.

Today the pilot computes the Art. 88 indicators three times and keeps them equal only with tests and a consistency check, reaches Fabric with workspace rights, checks no untrusted text for prompt attacks, runs hosted search tools whose calls don't appear in the ledger and gives agents only precomputed cuts, so links across lots, components and changes stay hidden. The target closes these gaps with one computation in Gold, item Read plus exactly one OneLake security role per identity, a Prompt Shields check by trust tier, a fixed structural check per case, typed Data MCP tools that the worker runs and a case-independent weekly search. Prompt Shields runs on a separate Azure AI Content Safety resource that is connected privately and called with Microsoft Entra ID.

| Scenario | What the target changes |
|---|---|
| Scenario 1, statistics | The worker computes the case rate context at assessment time on the system of record with the versioned `stats.py` (DI13), in every profile. If the computation fails, the rate criterion of the SPHT check is recorded as not evaluated, never as not met; whether it then counts as open or only flags the case, RA and QA decide (O106). |
| Scenario 3, lot cluster | The same-lot rule stays as it is. A fixed structural check per incident case adds questions such as other lots that share a component lot and changes effective for the lot at manufacture (DI9). A match is not a positive SPHT finding and changes no category, deadline or SPHT criterion by itself. A match or a link to another case triggers a second round by rule, which only tightens and delays no deadline (DI10). |
| Scenario 5, trend | The trend evaluation, the trend report, the PSR and the PSUR read the indicators from Gold, computed once and stamped with their data state. Fabric becomes a required part of the trend evaluation ([ADR-012, Negative](../decisions/ADR-012-one-metrics-engine-in-gold.md#negative)): profiles L and C, which run without Fabric, record it as not evaluated, so the scenario reaches the trend case only in profile F. |
| Scenario 10, audit | Agent versions are pinned from CI, and the run record holds the definition hash. The run record adds snapshots with a hash of the Gold values and of cited Data MCP results. The hosted search tools, whose calls don't appear in the ledger, are no longer used. |
| New: weekly search | A weekly job writes scan candidates across cohorts such as component lots, suppliers and changes for triage by QA and RA (DI11). A scan candidate is not a case and starts no deadline by itself; as soon as the manufacturer is aware of a potentially reportable incident, the regular deadlines run. |

The deadline clock, the human gates, the ledger and the blinded verifier stay, and missing information holds no deadline (MDR Art. 87(6) and (7)). Until the target is implemented, the scenarios above and the [deployment profiles](architecture/system-overview.md#deployment-profiles) describe today's pilot. The concept page shows the target in a [diagram](../pilot-target/README.md#diagram) in the style of today's pilot diagram.
