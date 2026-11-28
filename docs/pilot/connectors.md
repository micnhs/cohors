# Market surveillance: FSN retrieval, EUDAMED master data reconciliation and literature monitoring

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

This document describes three additional PMS data sources (MDR Art. 83/84, Annex III). They are located as standalone
modules in `backend/app/connectors/`. The shared files only receive registration hooks.

| Function | Source | Result in the pilot |
|---|---|---|
| **FSN retrieval** | BfArM (DE), HPRA (IE), MHRA (GB/NI), ANSM (FR) | FSN signals. Own device → vigilance/FSCA workflow. Competitor/similar → transferability review. Other → filtered, but logged |
| **EUDAMED master data reconciliation** | Official EUDAMED Public Data API (`/actors`, `/udi`) | Delta review items against the local master data. Nothing is silently overwritten |
| **Literature monitoring** (agent `pms-literature-screening`) | PubMed, Europe PMC, Crossref, ClinicalTrials.gov v2, openFDA | Continuous background run. Depending on classification and confidence, hits are imported automatically or screened manually. In addition, there is an optional live search |

## Architecture

```mermaid
flowchart LR
  subgraph Job["Container Apps Jobs (Cron)"]
    J1[caj-pms-fsn-fetch<br/>daily]
    J2[caj-pms-masterdata-sync<br/>weekly]
    J3[caj-pms-literature-watch<br/>hourly, cadence per source]
  end
  UI[Web app: Retrieve now / Search now / Live search] --> API
  J1 & J2 & J3 --> F[app.jobs.connector_fetch]
  API[FastAPI /api/fsn, /api/masterdata, /api/literature] --> S
  F --> S[Connector services]
  S --> P[PoliteClient<br/>robots.txt, rate limit per host, User-Agent]
  P --> X[(Authorities / EUDAMED API / literature APIs)]
  S --> N[Normalisation + matching against master data]
  N --> DB[(fsn_notice, masterdata_delta, literature_hit,<br/>connector_run, connector_cursor, source documents)]
  S --> L[(Ledger audit_event)]
  N -->|OWN_PRODUCT / CASE_REPORT_OWN_DEVICE| PIPE[normal signal pipeline<br/>agents 1–6]
  S --> LA[Agent pms-literature-screening<br/>Function Tools]
```

- **Incremental:** per source (and, for literature monitoring, per source and search profile), `connector_cursor` stores the
  last state seen. Searches start only from this state. On the first run, `FSN_INITIAL_LOOKBACK_DAYS` and
  `LITERATURE_INITIAL_LOOKBACK_DAYS` apply.
- **Audit:** every run creates a `connector_run` (statistics, errors, trigger SCHEDULE/MANUAL/LIVE) and a
  ledger event. Every classification, every import, every review decision, every
  delta acceptance or rejection and every profile change also goes into the ledger.
- **Original documents:** HTML or PDF pages of the authorities, abstracts and open access full texts are stored as
  source documents and displayed in the UI (PDF in the viewer, HTML in a sandbox).
- **Fixtures** in `backend/tests/fixtures/connectors/` are used exclusively for tests. In operation, the system always calls
  the APIs live. There is no upload mechanism.

## FSN retrieval

| Authority | Access | Document | Terms of use |
|---|---|---|---|
| MHRA | gov.uk Search API `api/search.json?filter_format=medical_safety_alert` and Content API for the weekly pages "Field Safety Notices: …" | Link only. The manufacturer PDF host (filecamp) is blocked by robots.txt | Open Government Licence v3.0 with the attribution "Contains public sector information licensed under the Open Government Licence v3.0." |
| BfArM | HTML list `SharedDocs/Kundeninfos` with detail page and manufacturer PDF | PDF | © BfArM; robots.txt returns 404 (no restriction). For internal use only, do not republish |
| HPRA | Monthly FSN lists (HTML) and PDFs on `assets.hpra.ie` | PDF | Reproduction and distribution only with the written permission of the HPRA; PSI re-use only on application (CC BY 4.0 if approved). robots.txt allows retrieval; that is not a licence |
| ANSM | List "Informations de sécurité – dispositifs médicaux" with detail page and PDF | PDF | Re-use under the CRPA (L. 321-1 et seq., L. 322-1): unchanged, meaning not distorted, state the source and date of the last update; ANSM logo and third-party documents (e.g. manufacturer letters) excluded |

**Normalisation:** every FSN is brought into a uniform schema: authority, authority reference, manufacturer,
device/trade name, model/REF, lots/UDI and action type (RECALL, IFU_CHANGE, SOFTWARE_UPDATE, ADVISORY, OTHER).
Added to this are problem and risk, whether implants are affected, the required actions, the response deadline, the
publication date and the URL. The fields are first extracted using rules. If fields are missing, the existing
LLM/CU extraction is used.

**Matching** against the master data (manufacturer, trade names, UDI-DI, lots, EMDN/device family):

- `OWN_PRODUCT` → the system creates a signal. It goes through the normal vigilance/FSCA workflow.
- `COMPETITOR_SIMILAR` (same EMDN or device family) → transferability review. A review item is created, not an
  incident.
- `IRRELEVANT` → is filtered, but remains visible in the inbox ("Show filtered").
- **Duplicates** across authorities (e.g. the same safety information at BfArM and HPRA) are detected via manufacturer, device, reference and
  similarity and linked to the original as `DUPLICATE`.

## EUDAMED master data reconciliation

- The basis is exclusively the **official Public Data API** `https://api.datalake.sante.service.ec.europa.eu/eudamed`
  (GET, `api-version=v1.0`, no authentication). The EUDAMED website rejects automated access (HTTP 429,
  pointing to the API).
- The API provides **no FSN or vigilance data** and **no certificates**. The certificate validity for the
  check under MDR Art. 120 (legacy devices) is therefore checked against the local master data and noted in the run.
- `/udi` currently responds with HTTP 404 on the production API. In this case, the reconciliation falls back to the test API
  `tst-api…`. The run then receives the status `PARTIAL` and a note.
- Unknown query parameters lead to HTTP 400. This counts as an error, not as "no data".
- **Personal data** (PRRC names, e-mails, telephone numbers) is removed before storage (`strip_pii`).
- Deviations in status, risk class, trade name, certificate or legacy status become `masterdata_delta`
  (OPEN → ACCEPTED/REJECTED/RESOLVED). Only an acceptance by Admin or RA changes the local master data.
- The reconciliation reads only public master data. Actor and device registration, certificates and M2M access for
  reports are described in [EUDAMED registration and certificates](eudamed-registration.md).

## Literature monitoring (agent `pms-literature-screening`)

**Primary mode: continuous background run.** The job `caj-pms-literature-watch` runs hourly by default
(`LITERATURE_FETCH_CRON`). Each source has its own cadence and is only queried when it is due.

| Source | API | Default cadence | Rate limit (client) | Terms / attribution |
|---|---|---|---|---|
| PubMed | NCBI E-utilities `esearch`/`efetch` with `tool` and `email`, `api_key` optional | 60 min (`LITERATURE_CADENCE_PUBMED`) | 3/s, with `NCBI_API_KEY` 10/s | NLM terms of use. Source: PubMed, U.S. National Library of Medicine |
| Europe PMC | REST `search`, `fullTextXML` (open access only) | 60 min | 2/s | EMBL-EBI. Full texts are subject to the respective article licence |
| Crossref | REST `works` (metadata, DOI) | 240 min | 5/s, "polite pool" via `mailto` | Metadata under CC0 |
| ClinicalTrials.gov | API v2 `studies` (results, TERMINATED/SUSPENDED) | 360 min | approx. 50/min | Source: ClinicalTrials.gov (NLM) |
| openFDA | `device/event` (MAUDE), `device/recall` | 360 min | 2/s, `OPENFDA_API_KEY` optional | CC0. Reports do not prove a causal relationship |

- **Search profiles** per device are generated from the master data: device type/EMDN, trade names, manufacturer, synonyms
  and hazard terms from the risk management file (e.g. *stent thrombosis*, *battery depletion*, *valve migration*,
  *stem fracture*, *tibial debonding*, *disc migration*). Admins can edit them under "Literature monitoring → Search profiles".
  Every change creates a new version with a change note in the ledger.
- **Agent:** a prompt agent with function tools (`search_pubmed`, `search_europepmc`, `fetch_fulltext`,
  `lookup_device` …). It can refine its search iteratively by itself. Model and reasoning are set via
  `AGENT_MODEL_LITERATURE` (default `gpt-6.1-terra`) and `AGENT_REASONING_LITERATURE` (default `medium`).
  `gpt-6.2-astra` is not suitable because it does not support tool calling. Locally and in CI, the mock provider is
  used.
- **Classification** (title, abstract, open access full text) with rationale, citations and confidence:
  - `CASE_REPORT_OWN_DEVICE` → the system imports the hit as a signal of the source LITERATURE into the normal pipeline.
  - `SAFETY_SIGNAL_DEVICE_CLASS` → trend/PSUR, transferability review.
  - `STATE_OF_THE_ART` → PSUR/CER.
  - `IRRELEVANT` → filtered.
  - If the confidence is below `LITERATURE_CONFIDENCE_THRESHOLD` (0.75) or the agent is uncertain, the hit ends up
    in the **manual screening queue** and is not imported automatically.
- **Deduplication** via DOI, PMID, PMCID, NCT or MAUDE ID as well as a title fingerprint, across sources (`also_in`).
  Existing signals and documents are checked as well. Hits can be linked to cases.
- **Status in the UI:** "Background run per source" shows the cadence, last run, runs, hits and errors of the last
  24 h, the last success and the next due run.
- **Optional live search** (`/literature/live`, also via "Search literature for this case" in the case view): the
  system searches in real time, and the agent screens the hits immediately. With one click, they can be imported as a signal
  or linked to the case.

## Operations

| Variable | Default | Purpose |
|---|---|---|
| `FSN_FETCH_CRON` / `MASTERDATA_SYNC_CRON` / `LITERATURE_FETCH_CRON` | `30 5 * * *` / `0 4 * * 1` / `7 * * * *` | Cron of the three Container Apps jobs (azd parameters) |
| `LITERATURE_CADENCE_<SOURCE>` | see above | Minimum interval per source in minutes |
| `FSN_AUTHORITIES`, `LITERATURE_SOURCES` | all | active sources |
| `FSN_INITIAL_LOOKBACK_DAYS`, `LITERATURE_INITIAL_LOOKBACK_DAYS` | 60 / 180 | Time window on the first run |
| `LITERATURE_CONFIDENCE_THRESHOLD` | 0.75 | Threshold for the auto-import |
| `OWN_MANUFACTURER_SRN` | `IE-MF-000012345` (fictional) | own SRN for the EUDAMED reconciliation |
| `CONNECTOR_CONTACT_EMAIL`, `CONNECTOR_USER_AGENT` | pilot address | Contact details in User-Agent, Crossref `mailto` and NCBI `email` |
| `NCBI_API_KEY`, `OPENFDA_API_KEY` | – | optional, for higher rate limits (set as a secret) |
| `CONNECTOR_RESPECT_ROBOTS` | `true` | respect robots.txt |
| `CONNECTOR_SCHEDULER_ENABLED`, `CONNECTOR_SCHEDULER_TICK_SECONDS` | `false`, 300 | Background run in the backend process, only locally or for demos. In Azure, the jobs take care of this |

**Manual runs:** in the UI, admins use "Retrieve now" (FSN), "Run EUDAMED reconciliation now" and "Search now"
(literature). On the command line:

```bash
cd backend
python -m app.jobs.connector_fetch --kind fsn          # fsn | masterdata | literature
python scripts/connectors_live_smoke.py                # live smoke test without DB write access (not in CI)
```

### Egress from Azure Container Apps

The ACA subnet has an NSG with only one inbound rule. There is no NAT gateway or firewall, so the
default outbound access to the internet works. If an Azure Firewall or a NAT with an allowlist is
introduced later, the following FQDNs must be allowed via HTTPS (443):

| Purpose | FQDNs |
|---|---|
| MHRA | `www.gov.uk`, `assets.publishing.service.gov.uk` |
| BfArM | `www.bfarm.de` |
| HPRA | `www.hpra.ie`, `assets.hpra.ie` |
| ANSM | `ansm.sante.fr` |
| EUDAMED | `api.datalake.sante.service.ec.europa.eu`, `tst-api.datalake.sante.service.ec.europa.eu` |
| Literature | `eutils.ncbi.nlm.nih.gov`, `www.ebi.ac.uk`, `api.crossref.org`, `clinicaltrials.gov`, `api.fda.gov` |
| Manufacturer PDFs | changing hosts from the FSN pages. With a strict allowlist, these documents end up as "link only" |

The outbound IPs of Container Apps (Consumption) are not static. If authorities require an IP allowlist, a
NAT gateway with a static IP is needed. Currently, none of the sources requires this.

### Live status (smoke test of 2026-11-20)

All 11 endpoints are reachable:

- **FSN:** MHRA 120, BfArM 20, HPRA 44 and ANSM 19 entries in 60 days. The PDFs from BfArM, HPRA and ANSM are
  loaded; for MHRA, only the link remains.
- **EUDAMED:** `/actors` responds via the production API, `/udi` via the fallback to the test API.
- **Literature:** PubMed, Europe PMC, Crossref, ClinicalTrials.gov and openFDA return hits.
