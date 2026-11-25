# EUDAMED-Gateway

Python-3.12-/FastAPI-Dienst (Port **8100**), der kanonische PMS-Meldungen (Konzept Kap. 5) in EUDAMED-konforme XML-Nachrichten
(Pilotschema `pms-pilot-v0`) übersetzt. Er übermittelt sie per **AS4/M2M** an EUDAMED oder über die nationalen Übergangskanäle
(**HPRA**, **MHRA MORE**), empfängt Acknowledgements, archiviert jede gesendete und empfangene Nachricht als Evidenz (SHA-256)
und meldet das Ergebnis an das Backend zurück. Weil ein echter EUDAMED-Zugang nicht immer vorliegt, enthält der Dienst einen
vollständigen **EUDAMED-Access-Point-Simulator** mit Fehlerinjektion.

> Pilot – fiktive Daten. Die XSDs unter `schemas/` sind **Pilotschemas**, angelehnt an das MIR-Formular 7.3.1, FSCA/FSN,
> Trendbericht, PSR und PSUR. Vor dem Produktivbetrieb müssen sie durch die offiziellen EUDAMED-XSDs (DTX/„Data Exchange“)
> ersetzt werden (siehe „Abweichungen“).

Ausführlich beschrieben: Kanäle, Statusmodell, Fehlerbehandlung, Simulator und Migrationscheckliste in
[EUDAMED gateway](../docs/implementation/eudamed-gateway.md) (englisch), Registrierung, Zertifikate und M2M-Zugang in
[EUDAMED registration and certificates](../docs/implementation/eudamed-registration.md) (englisch).

## Architektur

```mermaid
flowchart LR
  BE[Backend :8000] -- POST /gateway/submissions --> API[Gateway API]
  API --> MAP[Mapper + XSD-Validierung]
  API --> PRE[Pre-Check Art. 123(3)(ec)\nActor / Device / Zertifikat]
  PRE -- PullRequest --> AS4
  MAP --> ROUTE{Kanal}
  ROUTE -- EUDAMED --> AS4[AS4/M2M-Client\nIdempotenz, Retry/Backoff]
  ROUTE -- HPRA --> HPRA[HPRA-Paket .eml\nPDF + HTML + XML]
  ROUTE -- MHRA_MORE --> MORE[MORE-Formular GB/EU]
  AS4 -- SIMULATOR --> SIM[/sim/as4/msh\nEUDAMED-Simulator/]
  AS4 -- PLAYGROUND/PRODUCTION --> AP[Domibus Access Point\n(C2) -> EUDAMED (C3)]
  SIM -- Acknowledge (async) --> IN[/gateway/as4/inbound/]
  AP -- Acknowledge --> IN
  IN --> EV[(Evidenz: lokal / Blob WORM\nSHA-256)]
  IN -- Callback --> CB[BACKEND_URL/api/integration/eudamed/ack]
```

Statusmodell: `QUEUED → SENT → ACKNOWLEDGED` (ackCode `SUCCESS`/`WARNING`) oder `FAILED`
(ackCode `ERROR` = fachliche Ablehnung; ohne ackCode = Transport-/ebMS-Fehler, Resend möglich).

## API (Vertrag gemäß Konzept 11.2)

OpenAPI-Dokument: [`openapi.json`](openapi.json) (neu erzeugen mit `python scripts/export_openapi.py`), live unter `/docs`.
Alle `/gateway`-Routen und `/sim/as4/msh` verlangen den Header `X-API-Key` (siehe
[Authentifizierung](#authentifizierung-maschine-zu-maschine)); `/health` und `/sim/admin/*` nicht.

| Methode | Pfad | Zweck |
|---|---|---|
| GET | `/health` | Health-Check (Mode, Evidenzspeicher, Simulator) |
| POST | `/gateway/submissions` | Meldung einreichen → `202 {submissionId, messageId, correlationId, status, channel, idempotentReplay, warnings}`; idempotente Wiederholung → `200` |
| GET | `/gateway/submissions` | Liste (Filter `status`, `channel`, `reportType`, `jurisdiction`, `correlationId`, `limit`, `offset`) |
| GET | `/gateway/submissions/{id}` | Status, `ackCode`, `processingReport`, `eudamedReference`, `evidenceXml`, `evidence[]` (URI + SHA-256) |
| POST | `/gateway/submissions/{id}/resend` | erneuter Versand (nur EUDAMED, `FAILED` ohne ackCode; gleiche messageID) |
| GET | `/gateway/submissions/{id}/evidence/{name}` | Evidenzdatei; Hash wird geprüft, Header `X-Evidence-SHA256` |
| POST | `/gateway/precheck` | Pre-Check ohne Versand (optional `today` für Tests) |
| POST | `/gateway/masterdata/pull` | `{entity: ACTOR\|DEVICE\|CERTIFICATE, criteria, pageNumber, pageSize, allPages}` per AS4 PullRequest/PullResponse |
| POST | `/gateway/as4/inbound` | AS4-Eingang für Acknowledge-Nachrichten (Access Point → Gateway) |
| * | `/sim/as4/msh`, `/sim/admin/*` | Simulator (nicht im Modus `PRODUCTION`); `/sim/admin/*` ohne Schlüssel und standardmäßig aus (`SIM_ADMIN_ENABLED`) |

### Authentifizierung (Maschine zu Maschine)

Das Gateway hat nur Maschinen als Aufrufer; der Browser ruft ausschließlich die Simulator-Admin-API `/sim/admin/*` auf, die nur
für Demos eingeschaltet wird.

| Richtung | Mechanismus |
|---|---|
| Backend → `/gateway/*` | Header `X-API-Key` = `GATEWAY_API_KEY`, Vergleich in konstanter Zeit |
| Access Point → `/gateway/as4/inbound` | Header `X-API-Key`. Im Modus `SIMULATOR` sendet ihn der Simulator selbst; ein echter Access Point (Domibus) muss ihn mitsenden |
| AS4-Client → `/sim/as4/msh` | Header `X-API-Key`, nur im Modus `SIMULATOR`; an einen echten Access Point geht der Schlüssel nie |
| Gateway → Backend-Callback | HMAC-SHA256-Signatur mit `GATEWAY_ACK_SECRET`, siehe [Backend-Callback](#backend-callback) |

Fail closed: Ohne `GATEWAY_API_KEY` antworten die geschützten Routen mit `503`, ein fehlender oder falscher Schlüssel ergibt
`401` mit `WWW-Authenticate: ApiKey`. Ohne `GATEWAY_ACK_SECRET` sendet das Gateway keinen Callback. Backend und Gateway
brauchen dieselben Werte; beide sind zufällige Zeichenketten (in Azure erzeugt sie der azd-Hook `infra/scripts/gateway-secrets.*`).
In `/docs` lässt sich der Schlüssel über „Authorize“ eingeben.

`/sim/admin/*` (Fehlerinjektion, Seite EUDAMED-Postfach) bleibt ohne Schlüssel, weil das Frontend es im Browser aufruft. Deshalb
ist es standardmäßig aus (`404 simulator admin API disabled`) und wird nur für Demos bewusst eingeschaltet: lokal mit
`SIM_ADMIN_ENABLED=true` in der `.env` (Docker Compose), in Azure mit `azd env set SIM_ADMIN_ENABLED true` vor `azd provision`.
Im Modus `PRODUCTION` bleibt es immer aus. In Azure beschränkt `simAdminAllowedIpRanges` am Application Gateway zusätzlich die
Quell-IPs (siehe [infra/README.md](../infra/README.md)).

### Einreichung

```json
{
  "reportType": "MIR_INITIAL | MIR_FOLLOWUP | MIR_FINAL | FSCA | TREND | PSR | PSUR",
  "jurisdiction": "EU | IE | GB | NI",
  "channel": "EUDAMED | HPRA | MHRA_MORE",
  "correlationId": "Fall-/Workflow-ID (beliebiger String oder UUID)",
  "payload": { "...kanonisches JSON (Konzept Kap. 5)..." },
  "skipPrecheck": false
}
```

`channel` ist optional; die Standardwerte sind EU→EUDAMED, IE→HPRA, GB→MHRA_MORE und NI→MHRA_MORE.
Regeln: PSUR nur über EUDAMED (an die Benannte Stelle), EUDAMED nicht für GB, HPRA nur für IE und MHRA_MORE nur für GB/NI.
Verstöße führen zu `422 INVALID_CHANNEL`.

Fehlerantworten: `{error, message, details}` mit `MAPPING_ERROR`, `SCHEMA_VALIDATION_FAILED`, `INVALID_CHANNEL` oder
`PRECHECK_FAILED` (alle 422).

**Idempotenz:** Der Schlüssel ist `correlationId|reportType|jurisdiction|channel|reportId|reportVersion`. Auf AS4-Ebene ist die
`messageID` idempotent: Ein Resend nutzt dieselben Bytes, und der Simulator erkennt Duplikate und liefert die ursprüngliche
Receipt erneut.

**correlationId:** Das M2M-Feld `correlationID` muss eine UUID sein. Ist die übergebene `correlationId` keine UUID, wird
deterministisch eine UUIDv5 (`m2mCorrelationId`) abgeleitet; die Original-`correlationId` bleibt im Datensatz und im Callback erhalten.

### Kanonischer Payload (Auszug)

| reportType | Pflichtfelder (Mapping-Fehler, falls sie fehlen) |
|---|---|
| MIR_* | `device` (basicUdiDi/udiDi/eudamedDi + tradeName), `incident.awarenessDate`, `incident.countryOfIncident` (EU), `incident.seriousness` (oder `reportingTimelineDays` 2/10/15), `incident.description` |
| FSCA | `devices[]`, `fsca.reasonForFsca`, `fsca.actionDescription`, `fsca.countriesAffected` (EU), optional `fsca.fsn{summary,…}`, `fsca.lots[]` |
| TREND | `devices[]`, `trend.indicators[]{name, threshold, observedRate, eventCount, observationWindow{start,end}}`, `trend.trendDescription` |
| PSR | `devices[]`, `psr.agreementReference`, `psr.reportingPeriod{start,end}`, `psr.eventDescription`, optional `psr.cases[]` |
| PSUR | `devices[]`, `psur.notifiedBody.number`, `psur.reportingPeriod`, `psur.benefitRiskConclusion`, optional `salesVolume`, `incidentSummary[]` |

Allgemein: `reportId`, `reportVersion`, `manufacturer{srn,name,country}`, `previousReference` (Follow-up/Final),
IMDRF-Codes als `{"A": ["A0401"], "E": ["E0506"]}` oder als Liste. Die Mapper akzeptieren gängige Aliasnamen
(siehe `app/mapping/reports.py`).
Formularvarianten: EU-MIR `EU_7.3.1`; GB (MHRA_MORE) `GB_7.2.1` bzw. `GB_FSCA_2.8` mit GMDN statt EMDN und
MHRA-Fallback-IMDRF-Codes (als Warnung ausgewiesen). NI verwendet das EU-Formular mit Ländercode `XI`.

### Backend-Callback

Ist `BACKEND_URL` gesetzt, sendet das Gateway nach jedem Endzustand (`ACKNOWLEDGED`/`FAILED`) einen
`POST {BACKEND_URL}/api/integration/eudamed/ack` (mit Retries; alternativ kann das Backend den Status per GET abfragen):

```json
{ "submissionId": "...", "messageId": "...", "correlationId": "...", "reportType": "MIR_INITIAL", "jurisdiction": "EU",
  "channel": "EUDAMED", "status": "ACKNOWLEDGED", "ackCode": "SUCCESS", "eudamedReference": "MIR-IE-2026-000001",
  "processingReport": {"ackCode": "SUCCESS", "entityReports": [...], "messages": [...]}, "error": null,
  "evidence": [{"type": "AS4_PUSH", "name": "...", "uri": "...", "sha256": "...", "messageId": "..."}],
  "traceId": "...", "acknowledgedAt": "..." }
```

Die `sha256`-Werte sind für den Ledger-Eintrag im Backend (SQL Ledger) bestimmt.

**Signatur:** Jeder Callback trägt `X-Gateway-Timestamp` (Unix-Sekunden) und `X-Gateway-Signature: sha256=<hex>`, die
HMAC-SHA256 mit `GATEWAY_ACK_SECRET` über `<Timestamp>.<roher Body>`; jeder Versuch bekommt einen frischen Zeitstempel. Das
Backend weist Callbacks ohne gültige Signatur oder mit einem Zeitstempel außerhalb von ±300 s ab
(`GATEWAY_ACK_MAX_SKEW_SECONDS`), auch bei `AUTH_MODE=demo`. Dann bleibt nur der Abruf per `GET /gateway/submissions/{id}`.
Testvektor (in beiden Test-Suiten geprüft): Geheimnis `test-ack-secret`, Zeitstempel `1764000000`, Body
`{"submissionId":"s1","status":"ACKNOWLEDGED"}` ergibt
`sha256=682d66d1f9650f10076c37a048388b1d0b584b8c1dd957cbd1cd95be71e53155`.

## Betriebsmodi (`EUDAMED_MODE`)

| Modus | Verhalten |
|---|---|
| `SIMULATOR` (Standard) | AS4 läuft in-process gegen `/sim/as4/msh` (oder gegen `EUDAMED_AS4_ENDPOINT`); Tokens `sim-token-<modul>` |
| `PLAYGROUND` | Versand an den eigenen Domibus Access Point, der mit dem EUDAMED-Playground (Acceptance) verbunden ist; Simulator-Routen bleiben verfügbar |
| `PRODUCTION` | Versand an den Produktiv-Access-Point; `/sim/*` wird nicht registriert |

### Voraussetzungen für PLAYGROUND/PRODUCTION

1. **Akteurregistrierung und SRN**: Der Hersteller ist in EUDAMED (Actor-Modul) registriert, die SRN ist gesetzt (`EUDAMED_SRN`).
2. **LAA-Onboarding**: Der Local Actor Administrator beantragt den M2M-Zugang (Data Exchange) und erzeugt je Modul
   (ACTOR, DEVICE/UDI, CERTIFICATE, VIGILANCE, PSUR) einen **Security Key / serviceAccessToken**. Diese werden als Key-Vault-Secrets
   `eudamed-token-actor`, `eudamed-token-device`, `eudamed-token-certificate`, `eudamed-token-vigilance` und `eudamed-token-psur`
   hinterlegt (alternativ als Umgebungsvariablen `EUDAMED_TOKEN_<MODUL>`).
3. **eDelivery Access Point (Domibus, C2)**: Er muss betrieben werden (z. B. als Container in Azure, Wartung durch den Betreiber),
   inklusive eDelivery-PKI-Zertifikat (Signatur/Verschlüsselung), Party-ID-Registrierung bei der Kommission, PMode-Konfiguration
   für EUDAMED (C3) und Firewall-Freigaben. Das Gateway spricht mit diesem Access Point (`EUDAMED_AS4_ENDPOINT`, Party-ID
   `EUDAMED_PARTY_ID`, Empfänger `EUDAMED_RECIPIENT_PARTY_ID`). Signatur, Verschlüsselung, Komprimierung und MIME-Anhang übernimmt Domibus.
4. **Pflichttest im Playground**: Vor der produktiven M2M-Nutzung sind erfolgreiche Testübermittlungen im EUDAMED-Playground
   nachzuweisen (Anforderung der Kommission an M2M-Nutzer; vgl. Durchführungsverordnung (EU) 2021/2078 zur EUDAMED-Funktionalität).
   Dafür `EUDAMED_MODE=PLAYGROUND` setzen.
5. **Nationale Übergangskanäle**: Bis zur verpflichtenden Nutzung des Vigilanzmoduls gelten nationale Kanäle (IE: HPRA,
   GB/NI: MHRA MORE). Im Pilot werden diese **immer simuliert** (Paketerzeugung und Evidenz, kein realer Versand).

## Konfiguration

| Variable | Standard | Beschreibung |
|---|---|---|
| `APP_ENV` | `local` | Umgebung (Health) |
| `OTEL_SERVICE_NAME` | `eudamed-gateway` | Service-Name für Telemetrie |
| `EUDAMED_MODE` | `SIMULATOR` | `SIMULATOR` \| `PLAYGROUND` \| `PRODUCTION` |
| `BACKEND_URL` | – | Basis-URL für Ack-Callbacks |
| `GATEWAY_API_KEY` | – (Pflicht) | Schlüssel für `X-API-Key` auf `/gateway/*` und `/sim/as4/msh`; ohne Wert antworten diese Routen mit 503 |
| `GATEWAY_ACK_SECRET` | – (Pflicht mit `BACKEND_URL`) | HMAC-Schlüssel der Backend-Callbacks; ohne Wert sendet das Gateway keine Callbacks |
| `PUBLIC_BASE_URL` | – | öffentliche Basis-URL (Info) |
| `EVIDENCE_STORAGE_ACCOUNT_URL` / `AZURE_STORAGE_ACCOUNT_URL` | – | Blob-Evidenzspeicher (sonst lokal `DATA_DIR/evidence`) |
| `EVIDENCE_CONTAINER` | `evidence` | Container (WORM/Immutability Policy durch Infra) |
| `AZURE_KEY_VAULT_URL` | – | Key Vault für Modul-Tokens (nur außerhalb von SIMULATOR) |
| `AZURE_CLIENT_ID` | – | User-Assigned Managed Identity |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | – | aktiviert `azure-monitor-opentelemetry` |
| `SIM_ADMIN_ENABLED` | `false` | Admin-API des Simulators (Browser, ohne Schlüssel); `true` nur für Demos (Seite EUDAMED-Postfach) |
| `EUDAMED_AS4_ENDPOINT` | – | URL des Access Points (MSH) |
| `EUDAMED_PARTY_ID` / `EUDAMED_RECIPIENT_PARTY_ID` / `EUDAMED_SRN` | `PMS-PILOT-AP` / `EUDAMED-AP` / – | AS4-Parteien und SRN. Ohne `EUDAMED_SRN` sendet der Modus `SIMULATOR` als fiktiver Hersteller aus `app/simulator/seed.py`, die übrigen Modi mit dem Platzhalter `XX-MF-000000000` |
| `EUDAMED_TOKEN_<MODUL>` | – | Modul-Tokens (überschreiben Key Vault) |
| `AS4_TIMEOUT_SECONDS`, `AS4_MAX_RETRIES`, `AS4_BACKOFF_SECONDS` | 10 / 3 / 0.5 | Retry mit exponentiellem Backoff (429/5xx/Timeout) |
| `SIM_ACK_DELAY_SECONDS`, `SIM_TIMEOUT_SECONDS`, `SIM_INBOUND_URL` | 2 / 30 / – | Simulator |
| `INTERIM_ACK_DELAY_SECONDS` | 1 | simulierte nationale Bestätigung |
| `CERTIFICATE_WARNING_DAYS` | 90 | Warnschwelle für ablaufende Zertifikate |
| `MASTERDATA_CACHE_SECONDS` | 300 | Cache für Pre-Check-Pulls |
| `CALLBACK_RETRIES` | 3 | Retries für den Backend-Callback |
| `DATA_DIR`, `GATEWAY_DB_PATH`, `EVIDENCE_DIR`, `CORS_ORIGINS` | `./data` | lokale Pfade, CORS |

## Pre-Submission-Check (MDR Art. 123(3)(ec))

Vor jedem Versand (außer bei `skipPrecheck`) werden die Stammdaten per M2M-Pull geprüft:

- `ACTOR_ACTIVE`: Der Hersteller (SRN) ist registriert und aktiv.
- `DEVICE_REGISTERED`: Basic UDI-DI/UDI-DI ist registriert. Legacy-Produkte sind `NOT_APPLICABLE`.
- `CERTIFICATE_VALID`: Das Zertifikat ist gültig; läuft es innerhalb von 90 Tagen ab, wird `WARNING` gesetzt.

Bei einem `FAIL` folgt `422 PRECHECK_FAILED` mit der Check-Liste in `details`. Für GB ist der Check `NOT_APPLICABLE`
(keine EUDAMED-Stammdaten).

## Simulator

`POST /sim/as4/msh` validiert Folgendes:
- SOAP/ebMS-Envelope, Base64-Payload und M2M-XSD
- serviceID und serviceAccessToken
- Fach-XSD und Pflichtfelder
- Stammdaten: Akteur, Produkt, Zertifikat

Ablauf:
- **Push**: synchrone AS4-Receipt, danach ein asynchrones Acknowledge (konfigurierbare Verzögerung) mit `ackCode`
  SUCCESS/WARNING/ERROR und Verarbeitungsbericht je Entität.
- **PullRequest**: synchrone PullResponse mit Paging (0-basiert, `totalElements`/`totalPages`).

Referenzen: `MIR-<Land>-<Jahr>-NNNNNN`, `FSCA-…`, `MTR-…`, `PSR-…`, `PSUR-<NB-Nummer>-<Jahr>-NNNNNN`. Ein Follow-up mit
`previousReference` behält die Referenz.

Admin-API `/sim/admin` (standardmäßig aus: 404, solange `SIM_ADMIN_ENABLED` nicht `true` ist; im Modus PRODUCTION immer 404):

| Methode | Pfad | Zweck |
|---|---|---|
| GET/PUT/DELETE | `/faults` | Fehler konfigurieren: `latencyMs`, `reject` (Alias `rejectAll`), `timeout`, `unavailable`, `expiredToken` (Alias `tokenExpired`), `deviceNotRegistered`, `schemaError`, `forceWarning`, `ackDelaySeconds`, `remaining`, `includePull` |
| POST | `/faults/scenario` | `reject`, `timeout_once`, `timeout`, `expired_token`, `device_not_registered`, `latency`, `warning`, `unavailable_once` |
| GET | `/inbox`, `/inbox/{messageId}` | empfangene Meldungen inkl. Ack |
| GET | `/messages` | Nachrichtenhistorie im Format `SimMessage` des Frontends (`id`, `direction` INBOUND/OUTBOUND, `type`, `serviceId`, `serviceOperation`, `nodeCode`, `nodeId`, `ackCode`, `eudamedReference`, `payloadXml`; auch Duplikate) |
| GET | `/masterdata/{entity}` | Seed-Stammdaten |
| GET | `/status` | Simulatorstatus (`mode`, `faults`, `messageCount`, `pendingAcks`) |
| POST | `/reset?includeGateway=true` | zurücksetzen |

Fehler wirken standardmäßig nur auf Push-Nachrichten; mit `includePull: true` wirken sie auch auf PullRequests.

### Seed-Stammdaten (fiktiv, abgestimmt mit dem Backend-Seed)

| Typ | Kennung | Details |
|---|---|---|
| Hersteller | `IE-MF-000012345` | Example Cardio-Ortho Ltd, ACTIVE |
| Hersteller (GB) | `GB-MF-000034567` | ACTIVE |
| Bevollmächtigter | `DE-AR-000098765` | ACTIVE |
| Importeur | `DE-IM-000055501` | ACTIVE |
| Hersteller (gesperrt) | `IE-MF-000099999` | SUSPENDED |
| Benannte Stelle | `NB-9901` (Nummer `9901`) | ACTIVE |

| Produkt | Basic UDI-DI | UDI-DI |
|---|---|---|
| AortaValve TX (Herzklappe) | `B-UDI-IEMF-AVTX` | `05391234500017` |
| Jelmoran DES (Stent) | `B-UDI-IEMF-JLDES` | `05391234500024` |
| Gelvaro Pro | `B-UDI-IEMF-GLVR` | `05391234500031` |
| Lorvinta | `B-UDI-IEMF-LRV` | `05391234500048` |
| SpinaDisc C | `B-UDI-IEMF-SDC` | `05391234500055` |
| Dunvoral ICD | `B-UDI-IEMF-DVLICD` | `05391234500062` |
| Dunvoral ICD (Legacy-MDD, nicht registriert) | `B-UDI-IEMF-DVLICD-MDD` | `05391234500079` |

| Zertifikat | Gültigkeit |
|---|---|
| `NB9901-QMS-2024-0001` (QMS) | bis 2029-02-28 |
| `NB9901-TD-2024-0101` (AVTX, JLDES, DVLICD) | bis 2029-02-28 |
| `NB9901-TD-2024-0102` (GLVR, LRV, SDC) | bis 2029-05-31 |
| `NB9901-TE-2021-0077` (SDC) | läuft in 45 Tagen ab (relativ zu heute) → WARNING |
| `NB9901-MDD-2019-0042` (Legacy) | seit 30 Tagen abgelaufen → FAIL |

## Evidenz und Audit

Jede Nachricht wird mit SHA-256 abgelegt:
- erzeugtes Fach-XML
- AS4-Push, Receipt bzw. Error
- Acknowledge
- PullRequest/PullResponse
- HPRA-`.eml` und MORE-JSON

Der Ablageort ist lokal oder Azure Blob (`evidence/<submissionId>/…`, WORM). URI und Hash werden in `evidence[]` und
im Callback zurückgegeben. Das Backend verankert sie im Ledger.

## Telemetrie

OpenTelemetry mit `azure-monitor-opentelemetry`, wenn `APPLICATIONINSIGHTS_CONNECTION_STRING` gesetzt ist. Der W3C-Trace-Kontext
wird übernommen und an Simulator und Callback weitergegeben. Metrik: **`gateway_ack_total{ack_code,channel}`**; der ack_code
`TRANSPORT_ERROR` steht für Transportfehler ohne Ack.

## Lokal starten und testen

```powershell
cd eudamed-gateway
python -m pip install -r requirements-dev.txt
$env:GATEWAY_API_KEY = python -c "import secrets; print(secrets.token_hex(32))"   # oder Wert aus der .env; ohne Wert 503
$env:SIM_ADMIN_ENABLED = "true"   # optional, nur für Demos: Simulator-Admin /sim/admin (Standard aus)
python -m uvicorn app.main:app --port 8100
python -m pytest -q
python scripts/export_openapi.py
```

Docker: `docker build -t eudamed-gateway . && docker run -p 127.0.0.1:8100:8100 -e GATEWAY_API_KEY eudamed-gateway`

## Abweichungen und Pilot-Vereinfachungen

- **Pilot-XSDs** (`pms-pilot-v0`) statt der offiziellen EUDAMED-DTX-Schemas; die Struktur ist an MIR 7.3.1 und den M2M-Guide angelehnt.
- **Base64-Payload im SOAP-Body** statt eines komprimierten MIME-Anhangs; Signatur und Verschlüsselung übernimmt in der Realität Domibus.
- **PullResponse synchron** auf den PullRequest (im realen M2M-Betrieb asynchron über den Access Point).
- **Nationale Kanäle (HPRA, MHRA MORE) immer simuliert**; `eudamedReference` enthält dann die nationale Referenz
  (`HPRA-VIG-…`, `YYYY/MM/DD/XXX/XXX`).
- `ackCode=ERROR` führt zum Status `FAILED`.
- Zusätzliche Endpunkte: `/gateway/precheck`, `/gateway/as4/inbound`, `…/resend` und `…/evidence/{name}`; zusätzliches Flag `skipPrecheck`.
- Nicht-UUID-`correlationId` → abgeleitete `m2mCorrelationId` (UUIDv5).
- Pre-Check für GB `NOT_APPLICABLE`.
- **Maschine-zu-Maschine-Schutz** über einen gemeinsamen Schlüssel (`X-API-Key`) und HMAC-signierte Callbacks statt
  Managed Identity oder mTLS. Am AS4-Eingang prüft das Gateway nur `X-API-Key`, keine AS4-Nachrichtensignatur (WS-Security).
