# Cohors – PMS-Pilot – Frontend

Web-Oberfläche des Multi-Agenten-Piloten für **Post-Market Surveillance von Klasse-III-Implantaten** (EU, IE, GB, NI).
React 18 + TypeScript + Vite, Fluent UI v9, react-router, TanStack Query. Oberflächensprache: Deutsch.

## Schnellstart (Demo ohne Backend)

```powershell
cd frontend
npm install
$env:VITE_USE_MOCK="true"; npm run dev      # http://localhost:5173
```

Im **Mock-Modus** läuft ein vollständiges In-Memory-Backend im Browser (`src/mock/mockApi.ts`). Es bildet die
Zustandsmaschine aus Konzept 4.1 ab, enthält simulierte Agenten (Extraktion, medizinische Bewertung, Korrelation,
Statistik, Kritikalität nach MDR, Deadline-Watch, Report-Drafting) und einen EUDAMED-Simulator. Beim Start werden
realistische, **fiktive** Fälle angelegt (Konzept Abschnitt 12), u. a.:

| Fall | Szenario | Status |
|---|---|---|
| CASE-101 | AortaValve TX – Klappenthrombose | Medical Review |
| CASE-102 | Jelmoran DES – Stentthrombose mit Todesfolge (+ Duplikat) | RA Review |
| CASE-103 | Dunvoral ICD – Häufung vorzeitiger Batterieerschöpfung (SPHT, 2 Tage) | Medical Review |
| CASE-104 | Gelvaro Pro – Ermüdungsbruch (QS + Feldmeldung) | Meldung im Entwurf |
| … | Lorvinta Literatur, Social-Media-Gerücht, Patientenmeldung, Trend Hüfte, GB/NI-Fälle, SpinaDisc | diverse |

Mustersignale zum manuellen Einspielen: Seite **Signal-Eingang** → „JSON / Mustersignal“ (Vorlagen) oder Datei-Upload
(PDF/TXT/EML). Die Vorlagen liegen in `src/mock/sampleSignals.ts`; die Backend-Muster liegen unter `/samples`.

### Demo-Benutzer (Kopfzeile „Demo-Benutzer“)

| ID | Rollen |
|---|---|
| dr.mueller, dr.fischer | MedicalReviewer |
| s.schmidt | RAReviewer |
| j.keller | RAReviewer + PRRC |
| dr.weber | PRRC |
| k.becker | Auditor |
| admin | Admin |

Im Demo-Modus sendet der HTTP-Client den Header `X-Demo-User: <id>`.

### Demo-Ablauf (ca. 5 Minuten)

1. **dr.mueller** → Fallliste → CASE-101 → „Ändern + Annehmen“, Kategorie auf SPHT setzen und die medizinisch-technische Begründung ergänzen (zeilengenauer Diff erscheint), Begründung → speichern. Im Tab „KI-Bewertung“ erscheint danach die überarbeitete Fassung (KI-Original umschaltbar).
2. **s.schmidt** → CASE-101 → RA-Review „meldepflichtig“, EUDAMED → Entwurf entsteht.
3. **s.schmidt** öffnet die Meldung (MIR 7.3.1), ergänzt Felder, speichert.
4. **dr.weber** (PRRC, ≠ Autor) → „Freigeben (PRRC)“ → „An Behörde übermitteln“ → Quittung mit ackCode und EUDAMED-Referenz, XML-Nachweis.
5. **admin** → EUDAMED-Postfach → Fehler „Meldung ablehnen“ aktivieren und Schritt 4 wiederholen (FAILED → korrigieren → erneut).
   Voraussetzung: Simulator-Admin des Gateways eingeschaltet (`SIM_ADMIN_ENABLED=true`, standardmäßig aus).
6. **k.becker** → Fall → Audit-Trail → „Ledger-Integrität prüfen“.

## Seiten

| Route | Inhalt |
|---|---|
| `/` | Dashboard: KPIs (offene Fälle je Status, Signal→Entscheidung, Fristen gefährdet, Override-Rate, Übermittlungen/ackCodes), Deadline-Watch-Alarme |
| `/signals` | Signal-Eingang: Liste + manuelles Einspielen (JSON oder Datei, Quellentyp, Jurisdiktion, Kenntnisdatum) |
| `/cases` | Fallliste mit Filtern (Status, Jurisdiktion, Produktfamilie, Kritikalität, Frist) und Countdown |
| `/cases/:id` | Fall-Detail: Prozess-Stepper, KI-Status-Banner (fail-safe bei `AI_FAILED`: erneut ausführen / manuell bewerten), Falldaten-Editor mit Begründung und Fristfolgen-Bestätigung, Verknüpfungen, Originaldokument-Viewer im Split-View neben Medical-/RA-Review (Zitat → Textstelle markieren), Quellen & Extraktion (Konfidenz), KI-Bewertung inkl. ausführlicher medizinisch-technischer Begründung (Markdown/Abschnitte mit Quellen), Korrelationen, Statistik (Rate vs. Baseline, p-Wert, KI, Chart), Kritikalität MDR, Provenienz, Audit-Trail; Medical-/RA-Review-Panel je Rolle |
| `/cases/:id/reports/:reportId` | Report-Editor (MIR/FSCA/Trend) mit Vier-Augen-Freigabe (PRRC ≠ Autor), Übermittlung, Quittung, XML-Nachweis |
| `/knowledge` | Dokumente / Wissensbasis: Suche (semantisch oder Stichwort) über Signale, Fälle, Dokumente und Wissensbasis mit Filtern, pseudonymisierte Treffer, Detail mit Originaldokument, „Mit Fall verknüpfen“ |
| `/deadlines` | Fristen & Eskalationen (50/75/90 %) |
| `/pms-reports` | Trendanalyse (MTR) mit Schwellen, PSR, PSUR je Produktfamilie/Zeitraum, PDF-Download |
| `/master-data` | Akteure, Produkte, Zertifikate + EUDAMED-Sync |
| `/eudamed-sim` | EUDAMED-Postfach: Nachrichtenverlauf, Fehlerinjektion (`/sim/admin`; nur mit `SIM_ADMIN_ENABLED=true` am Gateway, sonst ein Hinweis) |

## Branding

Markenassets (Logo, Icon, Favicons, Header-Varianten hell/dunkel, Logo-Animation) liegen unter `public/brand/` und werden
mit `scripts/make_brand_assets.py` aus dem Original-Logo abgeleitet. Farben: Navy `#13224A` (Primär, Fluent-Brand-Rampe in
`src/theme.ts`), Akzent Orange `#C0612E` (CSS-Variable `--cohors-accent`).

## Konfiguration

Laufzeitkonfiguration über `window.__PMS_CONFIG__` aus `/config.js` (im Container per Entrypoint aus Umgebungsvariablen
gerendert), Fallback auf `import.meta.env.VITE_*` und dann auf relative Defaults.

| Variable | Default | Bedeutung |
|---|---|---|
| `API_BASE_URL` / `VITE_API_BASE_URL` | `/api` | Backend (App Gateway routet `/api*`) |
| `GATEWAY_BASE_URL` / `VITE_GATEWAY_BASE_URL` | `/gateway` | EUDAMED-Gateway |
| `VITE_SIM_BASE_URL` | `/sim` | Simulator-Admin des Gateways (dort standardmäßig aus, `SIM_ADMIN_ENABLED`) |
| `VITE_USE_MOCK` | `false` | `true` = In-Memory-Mock |
| `VITE_AUTH_MODE` | `demo` (bzw. `entra`, wenn Client-ID gesetzt) | `entra` oder `demo` |
| `VITE_AAD_CLIENT_ID`, `VITE_AAD_TENANT_ID`, `VITE_AAD_AUTHORITY` | – | Entra-ID-App-Registrierung (SPA) |
| `VITE_AAD_API_SCOPE` | `api://<clientId>/access_as_user` | Scope für das Backend-Token |
| `VITE_AAD_REDIRECT_URI` | `window.location.origin` | Redirect-URI |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | – | aktiviert das App-Insights-Web-SDK (W3C-Tracing, Cloud-Rolle `pms-frontend`) |

**Entra ID:** MSAL (Redirect-Flow). Rollen kommen aus dem `roles`-Claim (App-Rollen `MedicalReviewer`, `RAReviewer`,
`PRRC`, `Auditor`, `Admin`). API-Aufrufe tragen `Authorization: Bearer <token>`.

Lokale Entwicklung gegen echte Dienste: `npm run dev` proxyt `/api` → `http://localhost:8000` (`PMS_BACKEND_URL`) und
`/gateway`, `/sim` → `http://localhost:8100` (`PMS_GATEWAY_URL`).

## Container

```powershell
docker build -t pms-frontend ./frontend
docker run -p 8080:80 -e VITE_USE_MOCK=true pms-frontend
```

nginx lauscht auf **Port 80**, Health-Check auf `/`. `docker/40-pms-config.sh` schreibt `config.js` beim Start;
`config.js` wird nie gecacht. SPA-Fallback auf `index.html`. Routing von `/api`, `/gateway`, `/sim` übernimmt das App Gateway (WAF).

## Skripte

| Befehl | Zweck |
|---|---|
| `npm run dev` | Entwicklungsserver |
| `npm run build` | Typprüfung + Produktions-Build nach `dist/` |
| `npm test` | vitest + Testing Library (Mock-Modus): Medical Review, Ändern + Annehmen mit Diff, RA-Review, Vier-Augen-Freigabe, Übermittlung mit Quittung, Auditor/Ledger, Fristlogik |
| `npm run typecheck` | nur TypeScript |

## Struktur

```
src/
  api/        types.ts (Datenmodell/Vertrag), client.ts (PmsApi), http.ts (HTTP-Client), index.ts (Mock/HTTP-Auswahl)
  mock/       mockApi.ts (In-Memory-Backend), mockAgents.ts, sampleSignals.ts, masterData.ts
  auth/       AuthProvider (MSAL / Demo), demoUsers
  components/ Layout, ui (Badges, Countdown, Provenienz, Diff), ReviewPanels, AuditTimeline
  pages/      eine Datei je Seite
  review.ts   Diff-/Fristlogik für Medical Review (von UI und Mock gemeinsam genutzt)
```

## Annahmen zum API-Vertrag (Abgleich mit Backend)

- Medizinisch-technische Begründung: GET /api/cases/{id} liefert ationale (Markdown) und optional ationaleSections[] `{title, content, citations[]}` – auf Fallebene oder in medicalAssessment; Abschnitte haben Vorrang vor dem Fließtext.

- Request-Bodies in camelCase; Responses dürfen snake_case sein (werden clientseitig camelisiert). Listen als Array oder `{ items: [...] }`.
- `GET /api/cases` Query-Parameter: `status`, `jurisdiction`, `device_family`, `criticality`, `deadline_within_days`, `q`.
- `POST /api/signals/upload` multipart: `file` + `source_type`/`sourceType`, `jurisdiction`, `awareness_date`/`awarenessDate`, `title`.
- `POST /api/cases/{id}/medical-review` `{action, changes?, justification}` – `changes.rationale` (Markdown) überschreibt die KI-Begründung, effektiver Wert in `humanOverrides.rationale`, Diff-Eintrag mit `field: "rationale"`; `POST /api/cases/{id}/ra-review` `{decision, reportType?, jurisdictions, channels, justification}`.
- `PUT /api/cases/{id}/reports/{rid}` `{sections}`; auf FAILED-Report → wieder DRAFT. `POST …/approve` `{comment?}` (403, wenn Freigebender = Autor). `POST …/submit` (422 bei Vorprüfungsfehler).
- `POST /api/reports/trend|psr|psur` erzeugt, `GET` listet periodische Berichte.
- Gateway: `GET /gateway/submissions/{id}` (Maschine-zu-Maschine mit `X-API-Key`, vom Browser nicht nutzbar; den Meldestatus liefert das Backend); Simulator: `GET /sim/admin/status`, `GET /sim/admin/messages`, `PUT /sim/admin/faults`, `POST /sim/admin/reset`.
- Weitere Pfade: `GET /api/me` (`{id, displayName, roles[]}`), `GET /api/dashboard/kpis`, `GET /api/signals`, `GET /api/cases/{id}/audit`, `GET /api/audit/verify`, `GET /api/deadlines`, `GET /api/alerts`, `GET /api/master/actors|devices|certificates`, `POST /api/master/sync` `{entity}`.
- Feldnamen gemäß `src/api/types.ts`.
