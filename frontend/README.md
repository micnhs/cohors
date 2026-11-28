# Cohors – PMS prototype – Frontend

Web interface of the multi-agent prototype for **post-market surveillance of class III implants** (EU, IE, GB, NI).
React 18 + TypeScript + Vite, Fluent UI v9, react-router, TanStack Query. UI language: English by default; German can be selected with the **Language** switch in the header.

## Quick start (demo without backend)

```powershell
cd frontend
npm install
$env:VITE_USE_MOCK="true"; npm run dev      # http://localhost:5173
```

In **mock mode** a complete in-memory backend runs in the browser (`src/mock/mockApi.ts`). It models the
state machine from concept section 4.1, contains simulated agents (extraction, medical assessment, correlation,
statistics, criticality under the MDR, deadline watch, report drafting) and an EUDAMED simulator. At start-up,
realistic, **fictional** cases are created (concept section 12), among others:

| Case | Scenario | Status |
|---|---|---|
| CASE-101 | AortaValve TX – valve thrombosis | Medical Review |
| CASE-102 | Jelmoran DES – stent thrombosis with fatal outcome (+ duplicate) | RA Review |
| CASE-103 | Dunvoral ICD – cluster of premature battery depletion (SPHT, 2 days) | Medical Review |
| CASE-104 | Gelvaro Pro – fatigue fracture (QA + field report) | Report drafted |
| … | Lorvinta literature, social media rumour, patient report, hip trend, GB/NI cases, SpinaDisc | various |

Sample signals for manual injection: page **Signal intake** → "JSON / sample signal" (templates) or file upload
(PDF/TXT/EML). The templates are in `src/mock/sampleSignals.ts`; the backend samples are under `/samples`.

### Demo users (header "Demo user")

| ID | Roles |
|---|---|
| dr.mueller, dr.fischer | MedicalReviewer |
| s.schmidt | RAReviewer |
| j.keller | RAReviewer + PRRC |
| dr.weber | PRRC |
| k.becker | Auditor |
| admin | Admin |

In demo mode the HTTP client sends the header `X-Demo-User: <id>`.

### Demo flow (approx. 5 minutes)

1. **dr.mueller** → Case list → CASE-101 → "Modify + accept", set the category to SPHT and add to the medical-technical rationale (a line-level diff appears), justification → save. The "AI assessment" tab then shows the revised version (AI original can be toggled).
2. **s.schmidt** → CASE-101 → RA review "reportable", EUDAMED → a draft is created.
3. **s.schmidt** opens the report (MIR 7.3.1), completes fields, saves.
4. **dr.weber** (PRRC, ≠ author) → "Approve (PRRC)" → "Submit to authority" → acknowledgement with ackCode and EUDAMED reference, XML evidence.
5. **admin** → EUDAMED mailbox → activate the fault "Reject report" and repeat step 4 (FAILED → correct → retry).
   Prerequisite: the gateway's simulator admin is switched on (`SIM_ADMIN_ENABLED=true`, off by default).
6. **k.becker** → case → Audit trail → "Verify ledger integrity".

## Pages

| Route | Content |
|---|---|
| `/` | Dashboard: KPIs (open cases per status, signal→decision, deadlines at risk, override rate, submissions/ackCodes), deadline watch alerts |
| `/signals` | Signal intake: list + manual injection (JSON or file, source type, jurisdiction, awareness date) |
| `/cases` | Case list with filters (status, jurisdiction, device family, criticality, deadline) and countdown |
| `/cases/:id` | Case detail: process stepper, AI status banner (fail-safe on `AI_FAILED`: re-run / assess manually), case data editor with justification and confirmation of deadline consequences, Links, original document viewer in split view next to the medical/RA review (citation → highlight text passage), Sources & extraction (confidence), AI assessment incl. detailed medical-technical rationale (Markdown/sections with sources), Correlations, Statistics (rate vs. baseline, p-value, CI, chart), MDR criticality, Provenance, Audit trail; medical/RA review panel per role |
| `/cases/:id/reports/:reportId` | Report editor (MIR/FSCA/trend) with four-eyes approval (PRRC ≠ author), submission, acknowledgement, XML evidence |
| `/knowledge` | Documents / knowledge base: search (semantic or keyword) across signals, cases, documents and knowledge base with filters, pseudonymised hits, detail with original document, "Link to case" |
| `/deadlines` | Deadlines & escalations (50/75/90%) |
| `/pms-reports` | Trend analysis (MTR) with thresholds, PSR, PSUR per device family/period, PDF download |
| `/master-data` | Actors, Devices, Certificates + EUDAMED sync |
| `/eudamed-sim` | EUDAMED mailbox: message history, fault injection (`/sim/admin`; only with `SIM_ADMIN_ENABLED=true` on the gateway, otherwise a notice) |

## Branding

Brand assets (logo, icon, favicons, header variants light/dark, logo animation) are located under `public/brand/` and are
derived from the original logo with `scripts/make_brand_assets.py`. Colours: navy `#13224A` (primary, Fluent brand ramp in
`src/theme.ts`), accent orange `#C0612E` (CSS variable `--cohors-accent`).

## Configuration

Runtime configuration via `window.__PMS_CONFIG__` from `/config.js` (rendered in the container by the entrypoint from environment
variables), fallback to `import.meta.env.VITE_*` and then to relative defaults.

| Variable | Default | Meaning |
|---|---|---|
| `API_BASE_URL` / `VITE_API_BASE_URL` | `/api` | Backend (App Gateway routes `/api*`) |
| `GATEWAY_BASE_URL` / `VITE_GATEWAY_BASE_URL` | `/gateway` | EUDAMED gateway |
| `VITE_SIM_BASE_URL` | `/sim` | Simulator admin of the gateway (off by default there, `SIM_ADMIN_ENABLED`) |
| `VITE_USE_MOCK` | `false` | `true` = in-memory mock |
| `VITE_AUTH_MODE` | `demo` (or `entra` if a client ID is set) | `entra` or `demo` |
| `VITE_AAD_CLIENT_ID`, `VITE_AAD_TENANT_ID`, `VITE_AAD_AUTHORITY` | – | Entra ID app registration (SPA) |
| `VITE_AAD_API_SCOPE` | `api://<clientId>/access_as_user` | Scope for the backend token |
| `VITE_AAD_REDIRECT_URI` | `window.location.origin` | Redirect URI |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | – | enables the App Insights web SDK (W3C tracing, cloud role `pms-frontend`) |

**Entra ID:** MSAL (redirect flow). Roles come from the `roles` claim (app roles `MedicalReviewer`, `RAReviewer`,
`PRRC`, `Auditor`, `Admin`). API calls carry `Authorization: Bearer <token>`.

Local development against real services: `npm run dev` proxies `/api` → `http://localhost:8000` (`PMS_BACKEND_URL`) and
`/gateway`, `/sim` → `http://localhost:8100` (`PMS_GATEWAY_URL`).

## Container

```powershell
docker build -t pms-frontend ./frontend
docker run -p 8080:80 -e VITE_USE_MOCK=true pms-frontend
```

nginx listens on **port 80**, health check on `/`. `docker/40-pms-config.sh` writes `config.js` at start-up;
`config.js` is never cached. SPA fallback to `index.html`. Routing of `/api`, `/gateway`, `/sim` is handled by the App Gateway (WAF).

## Scripts

| Command | Purpose |
|---|---|
| `npm run dev` | Development server |
| `npm run build` | Type check + production build to `dist/` |
| `npm test` | vitest + Testing Library (mock mode): medical review, Modify + accept with diff, RA review, four-eyes approval, submission with acknowledgement, auditor/ledger, deadline logic |
| `npm run typecheck` | TypeScript only |

## Structure

```
src/
  api/        types.ts (data model/contract), client.ts (PmsApi), http.ts (HTTP client), index.ts (mock/HTTP selection)
  mock/       mockApi.ts (in-memory backend), mockAgents.ts, sampleSignals.ts, masterData.ts
  auth/       AuthProvider (MSAL / Demo), demoUsers
  components/ Layout, ui (Badges, Countdown, Provenance, Diff), ReviewPanels, AuditTimeline
  pages/      one file per page
  review.ts   diff/deadline logic for medical review (shared by UI and mock)
```

## Assumptions about the API contract (reconciliation with the backend)

- Medical-technical rationale: GET /api/cases/{id} returns `rationale` (Markdown) and optionally `rationaleSections[]` `{title, content, citations[]}` – at case level or in medicalAssessment; sections take precedence over the running text.

- Request bodies in camelCase; responses may be snake_case (they are camelised client-side). Lists as an array or `{ items: [...] }`.
- `GET /api/cases` query parameters: `status`, `jurisdiction`, `device_family`, `criticality`, `deadline_within_days`, `q`.
- `POST /api/signals/upload` multipart: `file` + `source_type`/`sourceType`, `jurisdiction`, `awareness_date`/`awarenessDate`, `title`.
- `POST /api/cases/{id}/medical-review` `{action, changes?, justification}` – `changes.rationale` (Markdown) overrides the AI rationale, effective value in `humanOverrides.rationale`, diff entry with `field: "rationale"`; `POST /api/cases/{id}/ra-review` `{decision, reportType?, jurisdictions, channels, justification}`.
- `PUT /api/cases/{id}/reports/{rid}` `{sections}`; on a FAILED report → back to DRAFT. `POST …/approve` `{comment?}` (403 if approver = author). `POST …/submit` (422 on pre-check error).
- `POST /api/reports/trend|psr|psur` creates, `GET` lists periodic reports.
- Gateway: `GET /gateway/submissions/{id}` (machine-to-machine with `X-API-Key`, not usable from the browser; the report status is provided by the backend); simulator: `GET /sim/admin/status`, `GET /sim/admin/messages`, `PUT /sim/admin/faults`, `POST /sim/admin/reset`.
- Further paths: `GET /api/me` (`{id, displayName, roles[]}`), `GET /api/dashboard/kpis`, `GET /api/signals`, `GET /api/cases/{id}/audit`, `GET /api/audit/verify`, `GET /api/deadlines`, `GET /api/alerts`, `GET /api/master/actors|devices|certificates`, `POST /api/master/sync` `{entity}`.
- Field names according to `src/api/types.ts`.
