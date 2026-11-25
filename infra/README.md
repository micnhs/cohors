# Infrastruktur PMS-Pilot (Azure, azd + Bicep)

Dieses Verzeichnis provisioniert die komplette Azure-Plattform des Post-Market-Surveillance-Piloten für
Klasse-III-Implantate (EU, IE, GB, NI) mit der **Azure Developer CLI (azd)** und **Bicep**. Grundlage ist das freigegebene
Architekturkonzept (Abschnitte 6, 8–11).

## Architektur (Pilot)

```
Internet ──HTTPS──▶ Application Gateway WAF_v2 (OWASP DRS 2.1 + Bot Manager, Prevention)
                      │  /            → ca-pms-frontend        (nginx, Port 80)
                      │  /api*        → ca-pms-backend         (FastAPI, Port 8000)
                      │  /gateway/*,  → ca-pms-eudamed-gateway (Port 8100; /sim/admin* standardmäßig aus, optional IP-beschränkt;
                      │  /sim/*         mit /api/integration* per BLOCK_PUBLIC_INTEGRATION_PATHS sperrbar)
                      ▼
           VNet: snet-appgw (/24) ─── snet-aca (/23, delegiert) ── Container Apps Environment (intern, Workload Profile Consumption)
                                                                  └─ Container Apps Job caj-pms-deadline-watch (Cron */15)
                                                                  └─ Jobs caj-pms-fsn-fetch / caj-pms-masterdata-sync / caj-pms-literature-watch (Egress zu Behörden-, EUDAMED- und Literatur-APIs)
           User-assigned Managed Identity ──RBAC──▶ Azure SQL (Entra-only, Ledger, Digest → WORM-Storage)
                                                ├─▶ Storage (raw-signals, evidence, reports, knowledge, Ledger-Digests)
                                                ├─▶ Key Vault, ACR
                                                ├─▶ Microsoft Foundry (AI Services + Projekt, gpt-6.2-astra / gpt-6.1-sol / gpt-6.1-terra / text-embedding-3-large)
                                                ├─▶ Content Understanding (optional, nur Scans/Bilder; gleiche AI-Services-Ressource)
                                                └─▶ Azure AI Search (Foundry IQ Knowledge Bases + Index historical-signals)
           Log Analytics + Application Insights (Workspace-basiert) ◀── Diagnostics (App GW/WAF, ACA, SQL, AI, Search, KV, Storage)
           Workbook "PMS Operations", Alert-Regeln
```

Der **einzige öffentliche Einstiegspunkt** ist die öffentliche IP des Application Gateways. Die Container Apps sind nur im VNet
erreichbar (internes Environment und private DNS-Zone). **Azure SQL** ist nur über einen Private Endpoint (Subnetz `pe`,
DNS-Zone `privatelink.database.windows.net`) erreichbar, weil eine Organisations-Policy (Azure Policy, Effekt Modify)
den öffentlichen Zugriff erzwungen deaktivieren kann (`sqlPublicAccess=false`). Auch Storage und Key Vault sind nur über Private
Endpoints im Subnetz `pe` erreichbar, weil solche Policies auch dort den öffentlichen Zugriff abschalten können. Die übrigen PaaS-Dienste
(AI Services, Search, ACR) bleiben für den Piloten über öffentliche Endpunkte erreichbar, abgesichert durch Entra-Auth und RBAC;
lokale Schlüssel und SAS sind deaktiviert, wo möglich. Private Endpoints für diese Dienste, Firewall und VPN sind **Phase 2**
(siehe unten).

## Module

| Datei | Inhalt |
|---|---|
| `main.bicep` | Orchestrierung (Subscription-Scope, Ressourcengruppe `rg-<env>`), Umgebungsvariablen aller Container und Outputs für azd |
| `modules/network.bicep` | VNet, Subnetze `snet-appgw`/`snet-aca` und NSGs (App-GW-v2-Pflichtregeln) |
| `modules/aca-environment.bicep`, `aca-private-dns.bicep` | Internes Container Apps Environment mit Log Analytics und einer privaten DNS-Zone für die Environment-Domain |
| `modules/container-app.bicep`, `container-job.bicep`, `fetch-container-image.bicep` | Container Apps (Ingress im VNet, Health Probes) und Deadline-Job (Cron) |
| `modules/appgw.bicep`, `appgw-cert-bootstrap.bicep` | Application Gateway WAF_v2 mit WAF-Policy, Path-Routing, Probes, HTTP→HTTPS-Redirect; selbstsigniertes Zertifikat als PFX (Hook) oder Bootstrap im Key Vault (Deployment-Script, nur ohne Public-Access-Policy) |
| `modules/private-endpoint.bicep` | Private Endpoint + privatelink-DNS-Zone (Key Vault, Blob); SQL-PE in `sql.bicep` |
| `modules/sql.bicep`, `sql-ledger-digest.bicep` | Azure SQL (Serverless GP_S_Gen5_2, Entra-only), Auditing und automatische Ledger-Digest-Speicherung |
| `modules/storage.bicep` | Storage (ZRS, kein Shared Key) mit Containern und **zeitbasierter Unveränderlichkeit (WORM)** für `sqldbledgerdigests` und `evidence` |
| `modules/keyvault.bicep`, `acr.bicep`, `identity.bicep`, `role-assignments.bicep` | Key Vault (RBAC), ACR Basic, UAMI und alle Rollenzuweisungen |
| `modules/ai-foundry.bicep` | AI Services (`kind: AIServices`, Projekt-Management aktiviert), Foundry-Projekt, Modell-Deployments, Verbindungen (App Insights, AI Search, Storage) |
| `modules/search.bicep` | Azure AI Search (Basic, semantischer Ranker, Managed Identity) |
| `modules/monitoring.bicep`, `workbook.bicep`, `alerts.bicep` | Log Analytics, Application Insights, Workbook „PMS Operations“, Action Group und Alerts |
| `content-understanding/*.json` | Analyzer-Schemata `pms_clinical_letter`, `pms_hospital_report` |
| `search/pms-search.json` | Index `historical-signals`, Knowledge Sources und Knowledge Bases (Foundry IQ) |
| `scripts/` | azd-Hooks (Entra-App, SQL-Grants, CU-Analyzer, Search/Foundry IQ, Job-Image-Update) |

## Voraussetzungen

- Azure-Subscription mit den Rechten **Owner** oder **Contributor + User Access Administrator** (für die Rollenzuweisungen).
- Entra-ID-Rechte zum Anlegen von App-Registrierungen (Application Developer). Alternativ `ENTRA_SKIP=true` für den Demo-Login.
- Tools: [azd](https://aka.ms/azd) ≥ 1.10, Azure CLI ≥ 2.60, PowerShell 7 (Windows) bzw. bash, Python ≥ 3.10,
  [go-sqlcmd](https://learn.microsoft.com/sql/tools/sqlcmd/go-sqlcmd-utility) (`winget install sqlcmd`).
- Ausreichendes Kontingent (DataZoneStandard) für `gpt-6.2-astra` (50k TPM), `gpt-6.1-sol` (100k TPM), `gpt-6.1-terra`
  (100k TPM) und `text-embedding-3-large` (Standard, 50k TPM) in der Zielregion. Geprüft am 20.11.2026 in swedencentral:
  alle verfügbar; DataZone-Kontingent (frei/Limit): astra 667k, sol 333k, terra 667k TPM.
- Die Ordner `backend/`, `eudamed-gateway/` und `frontend/` mit Dockerfile aus den Workstreams A–C.

## Deployment

```powershell
azd auth login
az login                                   # wird von den Hooks genutzt (Graph, sqlcmd, az rest)
azd env new <env>
azd env set AZURE_LOCATION swedencentral   # optional, Standard
azd env set ALERT_EMAIL pms-ops@example.com   # optional
azd up                                     # = provision (inkl. Hooks) + deploy
```

Nur für Demos mit der Seite EUDAMED-Postfach vor `azd up` zusätzlich `azd env set SIM_ADMIN_ENABLED true` setzen; der
Simulator-Admin des Gateways ist standardmäßig aus.

`azd up` führt diese Schritte aus:

1. **preprovision**, `scripts/entra-app.(ps1|sh)`: Legt die App-Registrierung `pms-pilot-<env>` an, mit den App-Rollen
   `MedicalReviewer`, `RAReviewer`, `PRRC`, `Auditor` und `Admin`, dem Scope `access_as_user`, dem Service Principal und
   der Zuweisung der Rolle `Admin` an den ausführenden Benutzer. Anschließend setzt es `ENTRA_CLIENT_ID`, `ENTRA_API_SCOPE`
   und `ENTRA_APP_OBJECT_ID` in der azd-Umgebung. Mit `ENTRA_SKIP=true` entfällt der Schritt, und die App läuft mit
   `AUTH_MODE=demo`. Unabhängig davon (auch mit `ENTRA_SKIP=true`) erzeugt der Hook vorher das TLS-Bootstrap-Zertifikat
   und die Gateway-Geheimnisse (siehe unten).
2. **provision**: Bicep-Deployment auf Subscription-Ebene.
3. **postprovision**, `scripts/postprovision.(ps1|sh)`:
   - fügt die App-Gateway-URL als SPA-Redirect-URI zur App-Registrierung hinzu;
   - legt in Azure SQL einen Contained User für die UAMI an (`db_datareader`, `db_datawriter`, `db_ddladmin`,
     `EXECUTE`, `VIEW DATABASE STATE`/`VIEW LEDGER CONTENT`), siehe `scripts/sql-grant.sql`. Das geschieht nur bei
     `sqlPublicAccess=true` (dann kurzzeitig mit einer Firewall-Regel für die Client-IP). Standard (privates SQL): Entra-SQL-Admin ist die
     UAMI `id-pms-sqladmin-<token>`; der **backend-postdeploy-Hook** (`scripts/update-job-image.ps1`) startet den manuellen
     Container-Apps-Job `caj-pms-sql-setup` (`python -m app.jobs.sql_setup`, `backend/db/grants.sql`, `CREATE USER … WITH SID … TYPE = E`)
     im VNet und startet danach die Backend-Revision neu. Überspringen mit `SKIP_SQL_GRANT=true`.
     LTR-Backups sind mit Serverless-Auto-Pause nicht kombinierbar und werden nur bei `autoPauseDelayMinutes=-1` angelegt;
   - setzt die Content-Understanding-Defaults (Modell-Deployments) und legt die Analyzer `pms_clinical_letter` und
     `pms_hospital_report` an. Überspringen mit `SKIP_CU=true`; automatisch übersprungen, wenn CU deaktiviert ist
     (`ENABLE_CONTENT_UNDERSTANDING=false` → Output `CU_ENABLED=false`);
   - legt in AI Search den Index `historical-signals` an, dazu die Knowledge Sources (regulatorischer Korpus,
     Produktwissen, Literatur, historische Signale) und die Knowledge Bases `kb-pms-regulatory` und `kb-pms-product`
     (Foundry IQ, REST-API `2026-10-01`) (`SKIP_SEARCH=true`).
4. **deploy**: Remote-Build der drei Images in ACR (`remoteBuild: true`, Docker lokal nicht nötig) und Update der Container Apps.
   Der `postdeploy`-Hook des Backends setzt dasselbe Image auf den Job `caj-pms-deadline-watch` und auf die Konnektor-Jobs
   (`CONNECTOR_JOB_NAMES`: FSN-Abruf `FSN_FETCH_CRON`, EUDAMED-Abgleich `MASTERDATA_SYNC_CRON`, Literatur-Monitoring
   `LITERATURE_FETCH_CRON`; Egress-FQDNs siehe `docs/Connectors_FSN_EUDAMED_Literatur.md`).

Einzelne Hooks lassen sich erneut ausführen: `azd hooks run postprovision`.

Die Anwendung ist anschließend unter `APP_URL` erreichbar (`azd env get-value APP_URL`). Ohne eigenes Zertifikat nutzt der
Pilot ein **selbstsigniertes Bootstrap-Zertifikat**, sodass der Browser eine Warnung anzeigt. Der preprovision-Hook
(`scripts/appgw-cert.ps1|sh`) erzeugt es lokal und übergibt es als PFX (`APP_GATEWAY_CERT_PFX`/`_PASSWORD` in der azd-Umgebung),
weil Key Vault und Storage keinen öffentlichen Zugriff haben (eine Organisations-Policy kann ihn abschalten; Private Endpoints `vault`/`blob` im Subnetz `pe`)
und das Deployment-Script dort nicht laufen kann. Ein eigenes Zertifikat wird so
hinterlegt: Zertifikat in den Key Vault importieren, dann
`azd env set APP_GATEWAY_CERT_SECRET_ID https://<kv>.vault.azure.net/secrets/<name>` und `azd provision`.

**Gateway-Geheimnisse.** Die Maschine-zu-Maschine-Aufrufe zwischen Backend und EUDAMED-Gateway sind authentifiziert.
Das Backend sendet den Header `X-API-Key` (`GATEWAY_API_KEY`) an `/gateway/*`; im Modus `SIMULATOR` nutzen Gateway und
Simulator denselben Schlüssel untereinander (`/sim/as4/msh`, `/gateway/as4/inbound`). Das Gateway
signiert seine Quittungen an `/api/integration/eudamed/ack` mit HMAC-SHA256 über Zeitstempel und Body
(`GATEWAY_ACK_SECRET`, Header `X-Gateway-Timestamp`/`X-Gateway-Signature`, Fenster ±300 s). Fehlt ein Geheimnis, weisen
die Dienste die Aufrufe ab (fail closed, auch bei `AUTH_MODE=demo`). Der preprovision-Hook `scripts/gateway-secrets.(ps1|sh)`
erzeugt beide Werte (je 32 Zufallsbytes, hex) nur, wenn sie in der azd-Umgebung fehlen. Bicep übergibt sie als
`@secure()`-Parameter und Container-Apps-Secrets (`gateway-api-key`, `gateway-ack-secret`) nur an `ca-pms-backend` und
`ca-pms-eudamed-gateway`, nicht an Frontend und Jobs. Der Browser-Pfad `/sim/admin*` (Seite EUDAMED-Postfach) bleibt ohne
Schlüssel und ist deshalb standardmäßig aus (`SIM_ADMIN_ENABLED=false`, 404). Für Demos schaltet man ihn bewusst ein
(`azd env set SIM_ADMIN_ENABLED true`, dann `azd provision`) und beschränkt die Quell-IPs mit `simAdminAllowedIpRanges`.
`azd provision --preview` führt keine Hooks aus; für die Vorschau erzeugt azd daher Platzhalterwerte (`@metadata` mit
`azd.type: generate` in `main.bicep`), sodass sie nicht nachfragt. `azd provision` und `azd up` verwenden die Hook-Werte.
Rotation: `azd env set GATEWAY_API_KEY <neuer Wert, mindestens 32 Zeichen>` (analog `GATEWAY_ACK_SECRET`), `azd provision`,
danach die aktiven Revisionen beider Apps neu starten (`az containerapp revision restart`), weil geänderte Secrets laufende
Revisionen nicht erreichen. Bis dahin können Aufrufe mit 401 scheitern; nicht zugestellte Quittungen holt
`POST /api/integration/eudamed/poll` nach. Rollen mit `Microsoft.App/containerApps/listSecrets/action` (z. B. Contributor)
können die Werte im Klartext lesen.

### Fabric (nach dem Infrastruktur-Deployment)

Siehe `fabric/README.md` und `docs/Fabric_FoundryIQ_Zielarchitektur.md`. Kurzfassung:

1. `azd env set ENABLE_FABRIC_CAPACITY true`, `FABRIC_GATEWAY_SUBNET_PREFIX 10.40.6.0/27`, `FABRIC_CAPACITY_ADMIN_UPNS <upn>` und
   `ENABLE_FABRIC_SCHEDULE true`, dann `azd provision`. Das legt die Kapazität F2 (`modules/fabric-capacity.bicep`), das delegierte
   Gateway-Subnetz und die Wochenend-Pause (`modules/fabric-schedule.bicep`) an.
   Bei einer bereits laufenden Umgebung können diese Bausteine rein additiv mit `infra/fabric-addon.bicep` nachgezogen werden
   (bestehendes VNet als `existing`, keine Änderung an Container Apps oder SQL; vorher What-if):
   `az deployment group create -g <rg> -n fabric-addon -f infra/fabric-addon.bicep -p environmentName=<env> resourceToken=<token> fabricCapacityAdmins=[...]`.
   Danach müssen dieselben Werte im azd-Env stehen, sonst entfernt ein späteres `azd provision` das Subnetz `fabric-gw` wieder.
   Bei erneutem Lauf die NSG übergeben (`fabricGatewaySubnetNsgId=<id>`) oder `deployGatewaySubnet=false` setzen: Eine Azure Policy
   hängt nach dem Anlegen eine NSG an das Subnetz, die ein Redeploy des Subnetzes ohne diese ID entfernen würde (What-if zeigt dann
   `networkSecurityGroup: Delete`).

   **Policy-NSGs bei `azd provision`:** Dieselbe Policy hängt NSGs an `pe` und `fabric-gw`. `azd provision` schreibt das VNet mit
   allen Subnetzen neu und würde beide Zuordnungen entfernen (die Policy hängt sie erst nach 15–40 Minuten wieder an). Deshalb vor
   jedem Provision die IDs setzen; sie werden unverändert übernommen:
   `azd env set PE_SUBNET_NSG_ID <id>` und `azd env set FABRIC_GATEWAY_SUBNET_NSG_ID <id>`
   (ermitteln mit `az network vnet subnet show -g <rg> --vnet-name vnet-pms-<token> -n pe --query networkSecurityGroup.id -o tsv`).
2. Im Fabric-Portal das VNet Data Gateway und die SQL-Verbindung anlegen, dann `python fabric/scripts/setup_fabric.py --config fabric/config.json`.
   Mirroring ist der einzige Datenweg nach Fabric; eine Export- oder Batch-Strecke gibt es nicht.
3. Aktivierung in getrennten Schritten, je erst nach dem Nachweis (Ausgabe `next` von `setup_fabric.py`):
   - `activation`: nur die ausgegebenen IDs per `azd env set` übernehmen, kein Schalter.
   - `analyticsActivation`: `FABRIC_ANALYTICS_ENABLED=true` erst nach nachgewiesenem `SELECT` der App-MI am SQL-Endpoint.
   - `dataAgentActivation`: `FABRIC_DATA_AGENT_ENDPOINT` und `FABRIC_DATA_AGENT_CLIENT_ID` nur gemeinsam und erst nach Gate 11
     und erfolgreichem Test mit der App-Registrierung (SP-Test), danach `FABRIC_DATA_AGENT_ENABLED=true`.
   Nach jedem Block `azd provision`.

**Betrieb werktags, Wochenend-Pause:** Der Pilot läuft nur an Werktagen. Zwei Logic Apps (Consumption) mit der Managed Identity
`id-pms-fabricops-<token>` (Contributor auf der Kapazität) pausieren die Kapazität **Fr 20:00** und setzen sie **Mo–Fr 06:00**
(Europe/Berlin, `W. Europe Standard Time`, Sommerzeit automatisch) fort. Der Resume-Lauf ist idempotent: `resume` nur, wenn die
Kapazität `Paused` ist; er wartet, bis sie `Active` ist, fragt `getMirroringStatus` ab und ruft die Fabric-REST-API
`startMirroring` nur auf, wenn das Mirroring nicht `Running`/`Starting`/`Initializing` ist (nur wenn `FABRIC_WORKSPACE_ID` und
`FABRIC_MIRRORED_DATABASE_ID` gesetzt sind; die Identität braucht dafür die Workspace-Rolle Contributor). Werktäglich, weil eine
Umgebungsautomation außerhalb dieses Repos die Kapazität auch nachts pausieren kann; an Tagen mit aktiver
Kapazität ist der Lauf ein No-op. Fallback: im Portal
„Resume replication“. Während der Pause ist das Mirroring gestoppt und die Fabric-Items sind nicht erreichbar. Fallbearbeitung,
Fristen (`caj-pms-deadline-watch`) und Audit laufen unverändert in Azure SQL; das Backend rechnet ohne Fabric auf SQL weiter
(`calc_source = sql_fallback`). Risiko: Ist das SQL-Transaktionslog nach der Pause zu weit fortgeschritten, kann ein Reseed nötig
sein (siehe `fabric/README.md`). Die Recurrence-Trigger haben einen festen `startTime` in der Vergangenheit, weil Logic Apps einen
Zeitplan ohne `startTime` sofort beim Deployment ausführen.

**Vorbereitete Variante Nachtpause (`FABRIC_PAUSE_MODE=nightly`, Standard `weekend`):** Suspend zusätzlich Mo–Fr 20:00 (Resume
ohnehin Mo–Fr 06:00); der Freitag-Suspend wird erst am Montag fortgesetzt, das Wochenende bleibt also pausiert. Hintergrund: Das VNet Data Gateway
verbraucht 4 CU je laufendem Mitglied, F2 hat 2 CU; die geglättete Hintergrundlast wird durch tägliche Pausen begrenzt.
Bei einer Pause wird die noch nicht abgetragene geglättete Last sofort abgerechnet. Kosten: [Kostenmodell, Abschnitt 8](../docs/implementation/cost-model.md#8-fabric-f2-capacity)
(englisch). Umschalten ohne `azd provision` nur über das Schedule-Modul:
`az deployment group create -g <rg> -n fabric-schedule -f infra/modules/fabric-schedule.bicep -p @<params> pauseMode=nightly`
(der feste `startTime` verhindert einen Sofortlauf). Folge: Nach jedem Resume muss das Mirroring nachlaufen (ggf. Reseed).

**Morgenstart des Application Gateways (`ENABLE_APPGW_SCHEDULE`, Standard `true`):** Eine Umgebungsautomation außerhalb dieses
Repos kann das Gateway nachts stoppen. Die Logic App `logic-pms-appgw-start-<token>`
(`infra/modules/appgw-schedule.bicep`) startet es **Mo–Fr 06:00** (Europe/Berlin); am Wochenende bleibt es aus. Ablauf: GET auf das
Gateway, `POST …/start` nur bei `operationalState = Stopped`, danach Warten bis `Running` (sonst schlägt der Lauf fehl). Das Gateway
wird nie gestoppt. Least Privilege: System-assigned MI mit der Custom Role „PMS AppGW Start Operator“ (nur `read`, `start/action`
und die beim Start geprüften `read`/`join`/`assign`-Aktionen), zugewiesen einzeln am Gateway, am Subnetz `appgw`, an der Public IP,
an der WAF-Policy und an `id-pms-appgw-<token>`; kein Contributor. Gezielt ausrollen ohne `azd provision`:
`az deployment group create -g <rg> -n appgw-schedule -f infra/modules/appgw-schedule.bicep -p @<params>`. Kontrolle: Run-History
der Logic App (Mo–Fr 05:00 bzw. 04:00 UTC im Sommer), `operationalState` des Gateways, Activity Log „Start Application Gateway“.

### Validierung ohne Deployment

```powershell
az bicep build --file infra/main.bicep              # Syntax/Typen
azd provision --preview                              # What-if (benötigt Login)
```

## Wichtige Parameter (`main.parameters.json` / `azd env set`)

| Variable | Standard | Bedeutung |
|---|---|---|
| `AZURE_LOCATION` | `swedencentral` | Region (EU-Datenresidenz) |
| `AGENT_PROVIDER` | `foundry` | `foundry` (Foundry Agent Service) oder `mock` (Demo ohne Modelle) |
| `EUDAMED_MODE` | `SIMULATOR` | `SIMULATOR`, `PLAYGROUND` oder `PRODUCTION` (Produktion erst in Phase 2) |
| `GATEWAY_API_KEY` / `GATEWAY_ACK_SECRET` | vom preprovision-Hook erzeugt | Pflicht, mindestens 32 Zeichen: API-Schlüssel des Gateways bzw. HMAC-Schlüssel der Quittungen (siehe „Gateway-Geheimnisse“) |
| `ENTRA_CLIENT_ID` / `ENTRA_API_SCOPE` | über den Hook gesetzt | Leer bedeutet `AUTH_MODE=demo` |
| `APP_GATEWAY_CERT_SECRET_ID` | leer | Key-Vault-Secret-ID des eigenen TLS-Zertifikats |
| `ALERT_EMAIL` | leer | Empfänger der Action Group |
| `FABRIC_*` | leer | Anbindung des Fabric Data Agents (siehe oben) |
| `ENABLE_FABRIC_CAPACITY` / `FABRIC_CAPACITY_SKU` / `FABRIC_CAPACITY_ADMINS` | `false` / `F2` / leer | Fabric-Kapazität; `FABRIC_CAPACITY_ADMIN_UPNS` (kommagetrennt) ergänzt die Admins. Benutzer per UPN, Service Principals/Managed Identities per Objekt-ID. `AZURE_PRINCIPAL_ID` wird nur bei `AZURE_PRINCIPAL_TYPE=ServicePrincipal` (Pipeline-SP) Admin; Benutzer immer über `FABRIC_CAPACITY_ADMIN_UPNS` |
| `FABRIC_GATEWAY_SUBNET_PREFIX` | leer | Subnetz für das VNet Data Gateway (Mirroring ohne Public Access) |
| `PE_SUBNET_NSG_ID` / `FABRIC_GATEWAY_SUBNET_NSG_ID` | leer | Resource-ID der per Azure Policy angehängten NSG an `pe` bzw. `fabric-gw`; gesetzt bleibt sie bei `azd provision` erhalten |
| `ENABLE_FABRIC_SCHEDULE` / `FABRIC_MIRRORED_DATABASE_ID` | `true` / leer (greift nur mit `ENABLE_FABRIC_CAPACITY`; `false` = 24/7) | Suspend Fr 20:00, Resume Mo–Fr 06:00 (nur wenn pausiert) und `startMirroring`, falls das Mirroring nicht läuft |
| `ENABLE_APPGW_SCHEDULE` | `true` | Startet das Application Gateway Mo–Fr 06:00, falls gestoppt (stoppt nie) |
| `FABRIC_PAUSE_MODE` | `weekend` | `nightly` = zusätzlich Nachtpause Mo–Fr 20:00 – 06:00 (vorbereitet; Kosten im [Kostenmodell](../docs/implementation/cost-model.md#8-fabric-f2-capacity)) |
| `FABRIC_ANALYTICS_ENABLED`, `FABRIC_DATA_AGENT_ENABLED` | `false` | Fabric als Berechnungsgrundlage bzw. Tool der Agenten (SQL = Fallback) |
| `FOUNDRY_IQ_TOOLS_ENABLED`, `FOUNDRY_IQ_RETRIEVAL` | `false`, `auto` | Foundry-IQ-Retrieval der Medizin- und RA-Agenten |
| `HISTORICAL_INDEX_LIVE_ENABLED` / `HISTORICAL_INDEX_SYNC_CRON` | `false` / `*/15 * * * *` | Suchindex `historical-signals` live: Backend pusht Signale nach dem Commit, Job `caj-pms-hist-index-sync` gleicht per Content-Hash ab. Seed-Profile bleiben. |
| `FIND_SIMILAR_BACKEND` | `sql` | Kandidatenquelle von `find_similar`: `sql` oder `index` (Live-Index, SQL-Fallback). Die Bewertung bleibt im Backend. |
| `AGENT_MODEL_*` / `AGENT_REASONING_*` | siehe „Modelle“ | Modell-Deployment und Reasoning-Effort je Agent |
| `MEDICAL_VERIFIER_ENABLED` | `true` | Zweitmeinung (Verifier) für die medizinische Bewertung |
| Bicep-Parameter `enableDatabaseLedger` | `false` | `true` = Ledger für die gesamte Datenbank (**irreversibel**). Standard: Das Backend legt gezielt Ledger-Tabellen an (`LEDGER = ON`, append-only für Audit-Events und Entscheidungen, updatable für Falldaten). |
| `SIM_ADMIN_ENABLED` | `false` | Simulator-Admin `/sim/admin*` des Gateways (Browser, ohne Schlüssel) für die Seite EUDAMED-Postfach. Standardmäßig aus (404, die Seite zeigt einen Hinweis); für Demos bewusst einschalten: `azd env set SIM_ADMIN_ENABLED true`, dann `azd provision` |
| Bicep-Parameter `simAdminAllowedIpRanges` | `[]` | Quell-IP-Bereiche für `/sim/admin*` (nur relevant mit `SIM_ADMIN_ENABLED=true`). **Leer = offen für alle Quelladressen (nur Demo).** Wer den Simulator-Admin in einer Umgebung mit anderen als synthetischen Daten einschaltet, setzt vorher Bereiche. |
| `BLOCK_PUBLIC_INTEGRATION_PATHS` | `false` | `true` = WAF-Custom-Rule `BlockPublicIntegrationPaths` (Priorität 5) beantwortet `/gateway*`, `/sim*` und `/api/integration*` von außen mit 403. Backend ↔ Gateway laufen intern im ACA-Environment und sind nicht betroffen; die Seite „EUDAMED-Postfach (Simulator)“ ist dann ohne Funktion. Siehe „Integrationspfade schließen“. |
| Bicep-Parameter `wafMode` | `Prevention` | `Detection` ist nur zur Fehlersuche gedacht |
| `ENABLE_CONTENT_UNDERSTANDING` | `true` | `false` = Content Understanding wird nicht eingerichtet (keine Analyzer, leerer Endpoint, `CU_ENABLED=false`). Die AI-Services-Ressource bleibt für die Modelle bestehen. |
| `EXTRACTION_MODE` | `auto` | `llm` (immer LLM-Extraktion), `cu` (immer CU), `auto` (LLM für Text, CU nur für Scans/Bilder). Ohne CU wird `cu` auf `llm` zurückgesetzt. |

### Integrationspfade schließen (`BLOCK_PUBLIC_INTEGRATION_PATHS`)

Die Custom Rule `BlockPublicIntegrationPaths` (Priorität 5, Regex auf `RequestUri` nach `UrlDecode` + `Lowercase`) sperrt
jeden Pfad, der ein Segment `gateway`, `sim` oder `integration` enthält. Damit greift sie auch für `//sim`, `/./sim` und
`/%2e/sim`, die das Application Gateway wie `/sim` routet. `..`-Varianten blockt schon das DRS-Regelwerk. Health-Probes
gehen direkt an die Backends, nicht über den WAF. Backend ↔ Gateway (`EUDAMED_GATEWAY_URL`, `BACKEND_URL`) laufen intern
im Container Apps Environment; Einreichungen und der Ack-Callback sind daher nicht betroffen. Danach ohne Funktion: die
Seite „EUDAMED-Postfach (Simulator)“ (`/sim/admin/*`). Die übrige Web-App nutzt nur `/api`.

```powershell
# Status (read-only), Trockenlauf, Schließen, Wiederöffnen (Rollback); ändert nur customRules der WAF-Policy
./infra/scripts/waf-integration-paths.ps1 -ResourceGroup <rg> -PolicyName <waf-policy> -Action Status
./infra/scripts/waf-integration-paths.ps1 -ResourceGroup <rg> -PolicyName <waf-policy> -Action Close -WhatIf -Verbose
./infra/scripts/waf-integration-paths.ps1 -ResourceGroup <rg> -PolicyName <waf-policy> -Action Close
azd env set BLOCK_PUBLIC_INTEGRATION_PATHS true      # sonst entfernt das nächste azd provision die Regel wieder
./infra/scripts/waf-integration-paths.ps1 -ResourceGroup <rg> -PolicyName <waf-policy> -Action Open
azd env set BLOCK_PUBLIC_INTEGRATION_PATHS false
```

Alternativ für das Zurücknehmen: `az network application-gateway waf-policy custom-rule delete -g <rg> --policy-name <waf-policy> -n BlockPublicIntegrationPaths`.
Prüfliste (`curl -sk --path-as-is -o NUL -w "%{http_code}" https://<APP_URL-Host><Pfad>`; vorher → nachher):

| Pfad | vorher | nachher |
|---|---|---|
| `GET /`, `GET /eudamed-sim` (SPA), `GET /api/health` | 200 | 200 |
| `GET /sim/admin/status`, `//sim/admin/status`, `/./sim/admin/status`, `/%2e/sim/admin/status`, `/%73im/admin/status` | 404 (Standard, `SIM_ADMIN_ENABLED` aus); 200 nur mit `SIM_ADMIN_ENABLED=true` | 403 |
| `GET /gateway/health` | 404 (Gateway) | 403 |
| `POST /api/integration/eudamed/ack` mit `{}`, auch `/api//integration/…`, `/api/./integration/…` | 401 ohne gültige Gateway-Signatur, 503 ohne `GATEWAY_ACK_SECRET`; 404 „unknown submission“ erst mit gültiger Signatur | 403 |
| `POST /api/integration/eudamed/poll` ohne Token | 401 | 403 |

Die Blocks erscheinen im Workbook „PMS Operations“ (WAF-Blocks) bzw. in `AGWFirewallLogs` mit `RuleId == "BlockPublicIntegrationPaths"`.

### Regionen

Standard ist **Sweden Central**: EU-Datenresidenz, breite Verfügbarkeit von Foundry-Modellen, Content Understanding,
AI Search mit semantischem Ranker und Fabric. Mögliche Alternativen sind `westeurope`, `germanywestcentral` und `francecentral`.
Vorher sind Modellkontingent und CU-Verfügbarkeit zu prüfen (`aiLocation` erlaubt eine abweichende Region nur für die
AI-Ressource). `DataZoneStandard` hält die Inferenz in der EU-Datenzone. Für eine strikt regionale Verarbeitung ist `Standard`
in `modules/ai-foundry.bicep` zu setzen. Die Fabric-Kapazität sollte in derselben Region liegen. Für GB/NI-Daten ist die
EU-Residenz für den Piloten ausreichend, eine UK-Region (`uksouth`) ist Thema in Phase 2, falls die MHRA oder Kunden es fordern.

### Modelle

Deployment-Name = Modellname, alle als `DataZoneStandard` (EU-Datenzone), `versionUpgradeOption: NoAutoUpgrade`:

| Deployment | Version | Kapazität | Genutzt von (Standard-Routing, Reasoning) |
|---|---|---|---|
| `gpt-6.2-astra` | 2026-11-17 | 50k TPM | Agent 2 Medical Assessment (`high`) |
| `gpt-6.1-sol` | 2026-09-29 | 100k TPM | Medical-Verifier (`high`), Agent 3 Correlation (`medium`), Agent 4 Risk (`high`), Agent 5 PSUR (`high`), Chat-Fallback, Content Understanding |
| `gpt-6.1-terra` | 2026-10-26 | 100k TPM | Agent 1 Intake (`low`), Agent 5 Reporting MIR/FSCA/Trend (`medium`), Literatur-Screening (`medium`), Mini-Fallback |
| `text-embedding-3-large` | 1 | 50k TPM (Standard) | Vektorindex, Foundry IQ |

Das Routing je Agent ist über azd-Parameter änderbar (`AGENT_MODEL_*`, `AGENT_REASONING_*` mit `low|medium|high`,
`MEDICAL_VERIFIER_ENABLED`). Ein geänderter Modellname muss als Deployment in `modules/ai-foundry.bicep` existieren.
Content Understanding unterstützt als Completion-Modell `gpt-6.1-sol`, nicht aber `gpt-6.1-terra` oder `gpt-6.2-astra`;
die Analyzer nutzen deshalb `gpt-6.1-sol`. Fallback, falls ein Modell in einer anderen Region fehlt: `gpt-6.1-sol` statt
`gpt-6.2-astra` oder `GlobalStandard` (verlässt die EU-Datenzone, nur nach Freigabe).

## Umgebungsvariablen je Container (Vertrag mit Workstreams A–C)

**backend** (`ca-pms-backend`, Port 8000, Probe `/api/health`) und **Job** `caj-pms-deadline-watch`
(Befehl `python -m app.jobs.deadline_watch`, gleiches Image, `OTEL_SERVICE_NAME=pms-deadline-watch`):

| Variable | Wert / Beispiel |
|---|---|
| `APP_ENV` | `azure` |
| `OTEL_SERVICE_NAME` | `pms-backend` |
| `AZURE_CLIENT_ID` | Client-ID der UAMI (für `DefaultAzureCredential`/`ManagedIdentityCredential`) |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | als Secret-Ref |
| `AGENT_PROVIDER` | `foundry` \| `mock` |
| `DATABASE_URL` | `mssql+pyodbc://<uamiClientId>@<server>.database.windows.net:1433/pmsdb?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no&Authentication=ActiveDirectoryMsi` |
| `AZURE_SQL_SERVER`, `AZURE_SQL_DATABASE` | FQDN, `pmsdb` (für token-basierte Verbindungen) |
| `AZURE_AI_PROJECT_ENDPOINT` | `https://<ai>.services.ai.azure.com/api/projects/<project>` |
| `AZURE_OPENAI_ENDPOINT` | `https://<ai>.openai.azure.com/` |
| `AZURE_AI_CHAT_DEPLOYMENT` / `AZURE_AI_CHAT_MINI_DEPLOYMENT` / `AZURE_AI_EMBEDDING_DEPLOYMENT` | Fallbacks: `gpt-6.1-sol` / `gpt-6.1-terra` / `text-embedding-3-large` |
| `AGENT_MODEL_INTAKE` / `_MEDICAL` / `_MEDICAL_VERIFIER` / `_CORRELATION` / `_RISK` / `_REPORTING` / `_REPORTING_PSUR` | `gpt-6.1-terra` / `gpt-6.2-astra` / `gpt-6.1-sol` / `gpt-6.1-sol` / `gpt-6.1-sol` / `gpt-6.1-terra` / `gpt-6.1-sol` |
| `AGENT_REASONING_INTAKE` / `_MEDICAL` / `_MEDICAL_VERIFIER` / `_CORRELATION` / `_RISK` / `_REPORTING` / `_REPORTING_PSUR` | `low` / `high` / `high` / `medium` / `high` / `medium` / `high` |
| `MEDICAL_VERIFIER_ENABLED` | `true` |
| `AGENT_MODEL_LITERATURE` / `AGENT_REASONING_LITERATURE` | `gpt-6.1-terra` / `medium` |
| `OWN_MANUFACTURER_SRN`, `CONNECTOR_CONTACT_EMAIL` | eigene SRN für den EUDAMED-Abgleich; Kontakt im User-Agent der Konnektoren |
| `AZURE_SEARCH_ENDPOINT` | `https://<search>.search.windows.net` |
| `AZURE_SEARCH_HISTORICAL_INDEX` | `historical-signals` |
| `AZURE_SEARCH_KB_REGULATORY` / `AZURE_SEARCH_KB_PRODUCT` | `kb-pms-regulatory` / `kb-pms-product` |
| `AZURE_SEARCH_CONNECTION_NAME` | `aisearch` (Foundry-Projekt-Verbindung) |
| `EXTRACTION_MODE` | `auto` \| `llm` \| `cu` (Standard `auto`: LLM-Extraktion, CU nur für Scans/Bilder) |
| `CU_ENABLED` | `true`, wenn Content Understanding bereitgestellt ist, sonst `false` |
| `CONTENT_UNDERSTANDING_ENDPOINT` | `https://<ai>.services.ai.azure.com/` (leer bei `CU_ENABLED=false`) |
| `CU_ANALYZER_CLINICAL_LETTER` / `CU_ANALYZER_HOSPITAL_REPORT` | `pms_clinical_letter` / `pms_hospital_report` |
| `FABRIC_DATA_AGENT_ENABLED` | `true`, wenn eine Connection gesetzt ist, sonst `false` |
| `FABRIC_DATA_AGENT_CONNECTION_NAME`, `FABRIC_WORKSPACE_ID`, `FABRIC_DATA_AGENT_ID` | aus dem Fabric-Setup |
| `EUDAMED_GATEWAY_URL` | `https://ca-pms-eudamed-gateway.<envDomain>` (intern) |
| `GATEWAY_API_KEY`, `GATEWAY_ACK_SECRET` | als Secret-Ref, nur App `ca-pms-backend` (nicht die Jobs): Schlüssel für Aufrufe des Gateways bzw. Prüfung der Quittungssignatur |
| `GATEWAY_ACK_MAX_SKEW_SECONDS` | optional, Standard `300` (Zeitfenster der Quittungssignatur in Sekunden; in Bicep nicht gesetzt) |
| `AZURE_STORAGE_ACCOUNT_URL` | `https://<st>.blob.core.windows.net/` |
| `AZURE_STORAGE_CONTAINER_SIGNALS` / `AZURE_STORAGE_CONTAINER_REPORTS` | `raw-signals` / `reports` |
| `LEDGER_DIGEST_CONTAINER` | `sqldbledgerdigests` |
| `AZURE_KEY_VAULT_URL` | `https://<kv>.vault.azure.net/` |
| `AUTH_MODE` | `entra` \| `demo` |
| `ENTRA_TENANT_ID`, `ENTRA_CLIENT_ID`, `ENTRA_API_AUDIENCE` | Tenant, App-ID, `api://<clientId>` |
| `CORS_ORIGINS`, `PUBLIC_BASE_URL` | `APP_URL` (App Gateway) |

**eudamed-gateway** (`ca-pms-eudamed-gateway`, Port 8100, Probe `/health`):
`APP_ENV`, `OTEL_SERVICE_NAME=eudamed-gateway`, `EUDAMED_MODE`, `BACKEND_URL=https://ca-pms-backend.<envDomain>`,
`EVIDENCE_STORAGE_ACCOUNT_URL`, `EVIDENCE_CONTAINER=evidence`, `AZURE_STORAGE_ACCOUNT_URL`, `AZURE_KEY_VAULT_URL`,
`SIM_ADMIN_ENABLED` (Parameter `simAdminEnabled`, Standard `false`), `PUBLIC_BASE_URL`, `AZURE_CLIENT_ID`,
`APPLICATIONINSIGHTS_CONNECTION_STRING` sowie `GATEWAY_API_KEY` und `GATEWAY_ACK_SECRET` (Secret-Refs).

**frontend** (`ca-pms-frontend`, Port 80, Probe `/`; Laufzeitkonfiguration durch nginx/Entrypoint):
`API_BASE_URL=/api`, `VITE_API_BASE_URL=/api`, `GATEWAY_BASE_URL=/gateway`, `VITE_GATEWAY_BASE_URL=/gateway`,
`VITE_SIM_BASE_URL=/sim`, `VITE_AUTH_MODE` (`entra`|`demo`), `VITE_AAD_CLIENT_ID`, `VITE_AAD_TENANT_ID`,
`VITE_AAD_AUTHORITY`, `VITE_AAD_API_SCOPE` (`api://<clientId>/access_as_user`), `VITE_AAD_REDIRECT_URI`,
`APPLICATIONINSIGHTS_CONNECTION_STRING`.

> **Authentifizierung:** Der Pilot nutzt MSAL im SPA und validiert das JWT im Backend (App-Rollen im Claim `roles`).
> Easy Auth der Container Apps wäre eine Alternative, passt hinter dem App Gateway aber schlechter (Host-Header bzw.
> Redirect-URIs) und wird deshalb nicht aktiviert.

## Observability

- **Application Insights** (Workspace-basiert) für alle Container über OpenTelemetry (Azure Monitor Distro). Das
  Foundry-Projekt ist mit App Insights verbunden, sodass Agent-Tracing in Foundry und App Insights sichtbar ist.
- **Telemetrie-Vertrag** (Workbook und Alerts verlassen sich darauf):
  - Spans `invoke_agent <name>` mit `gen_ai.agent.name` (OpenTelemetry GenAI-Konvention)
  - Metriken `signal_to_decision_seconds` (Histogramm), `ai_override_total` (Dimensionen `agent`, `field`),
    `deadline_escalations_total` (`level`, `deadline_type`), `gateway_ack_total` (`ack_code`, `channel`),
    `agent_failures_total` (`agent`)
- **Diagnoseeinstellungen** für App Gateway (Access-, Performance- und Firewall-Log), Container Apps (Konsole/System), SQL
  (Auditing, Fehler, Timeouts), AI Services, Search, Key Vault und Storage → Log Analytics.
- **Workbook „PMS Operations“**: Agent-Läufe, Latenz und Fehler je Agent, WAF-Blocks (Regel/Pfad/IP), Gateway-ackCodes,
  Signal-bis-Entscheidung (P50/P95), AI-Override-Rate, Frist-Eskalationen, Container-Restarts.
- **Alerts** (Log-Search-Alerts, Action Group `pms-oncall`): Frist-Eskalation ≥ 90 % (`deadline_escalations_total`),
  Gateway-Fehler (ackCode `ERROR` bzw. 5xx) und Agent-Fehler (fehlgeschlagene Foundry-Agent-Runs, Fail-safe zur
  manuellen Bewertung). Alerts für App-GW-Backend-Health und Job-Fehlschläge kommen in Phase 2 hinzu.

## Kosten (Pilot)

Listenpreise, Preisannahmen und Quellen stehen im [Kostenmodell](../docs/implementation/cost-model.md) (englisch):
Modellkosten je Fall in Abschnitt 3, Fabric-Kapazität F2 in Abschnitt 8, Plattform in Abschnitt 9. Kostentreiber dieses
Templates:

- **Application Gateway WAF_v2** (1–2 Instanzen): größter Fixkostenblock; WAF ist Pflicht laut Konzept.
- **Container Apps** (3 Apps, min. 1 Replica) und Job: `minReplicas: 0` spart Kosten, verursacht aber Kaltstarts.
- **Azure SQL Serverless GP_S_Gen5_2**: läuft praktisch durchgehend mit Mindest-Compute, weil der Fristen-Job
  `caj-pms-deadline-watch` alle 15 Minuten startet (Kostenmodell, Annahme A9); die konfigurierte Auto-Pause greift nicht.
- **AI Search Basic**; Standard S1 bei größerem Korpus.
- **Foundry-Modelle / Content Understanding** (optional): pro Token; CU pro Seite, nur bei Scans/Bildern
  (`EXTRACTION_MODE=auto`).
- **Log Analytics / App Insights**: 90 Tage Aufbewahrung, Sampling im Backend.
- **Storage, Key Vault, ACR Basic**.
- **Fabric-Kapazität F2** (`ENABLE_FABRIC_CAPACITY`): Abrechnung je Laufzeitstunde, daher der Pausenbetrieb.
  OneLake-Speicher wird auch während der Pause berechnet, die Logic Apps kosten nur Cent-Beträge. Ein VNet Data Gateway
  verbraucht zusätzlich CU der Kapazität (offene Dimensionierungsfrage, siehe `docs/Fabric_FoundryIQ_Zielarchitektur.md`).

Kosten senken: Umgebung nach Demos mit `azd down --purge` entfernen. Die Fabric-Kapazität pausiert
automatisch am Wochenende; mit `FABRIC_PAUSE_MODE=nightly` zusätzlich nachts, was die Mirroring-Nachlaufzeit verlängert.

## Phase 2: Härtung für den Produktivbetrieb

1. **Netzwerkisolation:** Private Endpoints auch für ACR, AI Services, Search und Fabric (Private Link), dazu
   `publicNetworkAccess: Disabled`, Azure Firewall bzw. NVA für Egress (UDR auf `snet-aca`),
   Hub-Spoke und VPN/ExpressRoute für Admin-Zugriffe, Azure Bastion.
2. **Foundry Standard Agent Setup** (eigener Cosmos DB, Storage und Search, BYO-VNet) statt Basic-Setup und Agent-Daten
   im eigenen Tenant-Perimeter.
3. **WORM-Policies sperren** (`locked`) und die Aufbewahrung an die MDR-Fristen anpassen (Lebensdauer des Produkts, mindestens
   15 Jahre bei Implantaten). Dazu kommen Ledger-Verifikation als Zeitplan-Job und Azure Confidential Ledger für die externe
   Digest-Verankerung.
4. **Identitäten trennen:** eigene UAMI je Service, getrennte Migrations-Identität (DDL) und Laufzeit-Identität (DML),
   PIM für Admin-Rollen und Conditional Access.
5. **TLS:** öffentliches Zertifikat (Key Vault, Auto-Rotation), eigene Domain, Mindestversion TLS 1.2 (bereits gesetzt) bzw.
   1.3, und Ende-zu-Ende-TLS mit eigenem Zertifikat auch intern.
6. **Defender for Cloud** (Container, SQL, Storage, Key Vault, AI), Microsoft Sentinel und Purview (Datenkatalog,
   Sensitivity Labels für Gesundheitsdaten).
7. **PII-Schutz:** Azure AI Language PII Detection bzw. Redaktion vor dem Modell-Aufruf sowie Prompt Shields und Content Safety
   (Foundry Guardrails) mit eigenen Policies.
8. **Hochverfügbarkeit:** Zonen-redundantes ACA Environment, App Gateway mit mindestens 2 Instanzen und Zonen, SQL Business
   Critical oder Zone-Redundant, Geo-Backup und eine DR-Region.
9. **CI/CD:** GitHub Actions mit OIDC (`azd pipeline config`), Umgebungen Dev/Test/Prod, Policy-as-Code (Azure Policy,
   MCSB, ggf. Initiative für ISO 13485 / IEC 62304-Nachweise) sowie Infrastruktur-Validierung (PSRule, what-if-Gates).
10. **Modell-Lebenszyklus:** Umstellung auf gpt-5.x, Evaluierungen (Foundry Evaluations) als Release-Gate und Monitoring auf
    Drift und Qualität.
11. **EUDAMED/MHRA-Produktivanbindung:** Zertifikats-basierte Kommunikation (AS4 bzw. Access Point) mit Key-Vault-HSM
    statt Simulator.
