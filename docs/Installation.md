# Installation und Deployment – Cohors PMS-Pilot

Diese Anleitung beschreibt die **lokale Demo** und das **Azure-Deployment** mit `azd`/Bicep sowie die **optionale
Fabric-Anbindung**. Zentrale Lösungsbeschreibung: [README.de.md](README.de.md). Detailquellen: [infra/README.md](../infra/README.md),
[fabric/README.md](../fabric/README.md), [foundry/README.md](../foundry/README.md),
[eudamed-gateway/README.md](../eudamed-gateway/README.md).

> **Hinweise.** Alle Werte in spitzen Klammern (`<…>`) sind Platzhalter. Zugangsdaten, Tenant- oder Subscription-IDs gehören
> nicht ins Repository. Der Pilot verarbeitet nur fiktive Daten, ist nicht validiert und nicht produktiv mit Behörden verbunden
> (EUDAMED, HPRA und MHRA sind simuliert). Ein Deployment verursacht laufende Azure-Kosten (siehe
> [Kosten](../infra/README.md#kosten-pilot)).

## Inhalt

1. [Voraussetzungen](#1-voraussetzungen)
2. [Lokale Demo](#2-lokale-demo)
3. [Azure-Deployment](#3-azure-deployment)
4. [Optional: Microsoft Fabric](#4-optional-microsoft-fabric)
5. [Konfiguration und Schalter](#5-konfiguration-und-schalter)
6. [Betrieb und Updates](#6-betrieb-und-updates)
7. [Typische Fehler](#7-typische-fehler)
8. [Rückbau](#8-rückbau)
9. [Offene Punkte und manuelle Schritte](#9-offene-punkte-und-manuelle-schritte)

---

## 1. Voraussetzungen

### Werkzeuge

| Werkzeug | Version | Wofür |
|---|---|---|
| Docker Desktop / Docker Engine mit Compose | aktuell | Lokale Demo (`docker-compose.yml`) |
| Python | ≥ 3.10 (Images nutzen 3.12) | Backend lokal, Skripte (`foundry/scripts`, `fabric/scripts`) |
| Node.js | ≥ 20 für den Build, **≥ 22 für Frontend-Tests** (Vitest/jsdom) | Frontend |
| ODBC Driver 18 for SQL Server | 18 | Nur Backend ohne Docker gegen SQL Server/Azure SQL (in den Images enthalten) |
| [Azure Developer CLI (azd)](https://aka.ms/azd) | ≥ 1.10 | Provisionierung und Deployment |
| Azure CLI | ≥ 2.60 | Von den Hooks genutzt (Graph, `az rest`) |
| PowerShell 7 (Windows) bzw. bash mit `jq` | – | azd-Hooks (`infra/scripts/*.ps1|sh`) |
| [go-sqlcmd](https://learn.microsoft.com/sql/tools/sqlcmd/go-sqlcmd-utility) | aktuell | SQL-Grants, wenn SQL öffentlich erreichbar ist |

Docker ist für das Azure-Deployment **nicht** nötig: azd baut die Images remote in ACR (`remoteBuild: true`).

### Azure und Entra ID

- Subscription mit **Owner** oder **Contributor + User Access Administrator** (das Deployment vergibt Rollen).
- Entra-Recht zum Anlegen von App-Registrierungen (z. B. *Application Developer*). Ohne dieses Recht: `ENTRA_SKIP=true`; dann
  läuft die App mit Demo-Login (`AUTH_MODE=demo`) und ist **nicht** für echte Benutzer geeignet.
- **Resource Provider** registriert, u. a. `Microsoft.App`, `Microsoft.ContainerRegistry`, `Microsoft.Sql`, `Microsoft.Storage`,
  `Microsoft.KeyVault`, `Microsoft.Network`, `Microsoft.CognitiveServices`, `Microsoft.Search`, `Microsoft.OperationalInsights`,
  `Microsoft.Insights`; optional `Microsoft.Fabric`. Prüfen: `az provider show -n <namespace> --query registrationState`.
- **Modellverfügbarkeit und Kontingent** (DataZoneStandard) in der Zielregion (Standard `swedencentral`):
  `gpt-6.2-astra` 50k TPM, `gpt-6.1-sol` 100k TPM, `gpt-6.1-terra` 100k TPM, `text-embedding-3-large` 50k TPM. Prüfen z. B. mit
  `az cognitiveservices usage list -l <region>` bzw. im Foundry-Portal. Fehlt ein Modell, siehe
  [infra/README.md → Modelle](../infra/README.md#modelle).
- Organisations-Policies (z. B. „kein öffentlicher Zugriff auf Key Vault/Storage“) sind im Design berücksichtigt: Key Vault,
  Storage und SQL laufen über Private Endpoints.

---

## 2. Lokale Demo

### 2.1 Docker Compose (empfohlen)

Aus einem frischen Checkout. Auf dem Host sind nur Git, Docker mit Compose und Python ≥ 3.10 nötig. `samples/inject.py` nutzt nur
die Python-Standardbibliothek; `pip install` ist dafür nicht erforderlich.

```bash
git clone https://github.com/micnhs/cohors.git
cd cohors
# einmalig: .env mit zufälligen lokalen Geheimnissen anlegen (bricht ab, wenn .env schon existiert)
python -c "import secrets as s; t=s.token_hex; open('.env','x').write(f'MSSQL_SA_PASSWORD=Pms-{t(12)}-Local\nGATEWAY_API_KEY={t(32)}\nGATEWAY_ACK_SECRET={t(32)}\n')"
docker compose up --build                        # erster Start dauert (Images, SQL Server, Seed-Daten)
# zweites Terminal, sobald http://localhost:8000/api/health antwortet:
python samples/inject.py --scenario all          # fiktive Demo-Signale einspielen (lokal, Demo-Login, ohne Token)
```

| Dienst | URL |
|---|---|
| Frontend | http://localhost:5173 (Demo-Benutzer oben rechts wählen) |
| Backend-API | http://localhost:8000/api/docs, Health `GET /api/health` |
| EUDAMED-Gateway/Simulator | http://localhost:8100, Health `GET /health` |
| SQL Server 2022 (Ledger-Tabellen) | `localhost:1433`, Benutzer `sa`, Passwort aus `MSSQL_SA_PASSWORD` |

- `docker-compose.yml` enthält keine Standardgeheimnisse. Pflichtwerte in der nicht eingecheckten `.env` (Vorlage
  `.env.example`, oder mit dem Einzeiler oben erzeugt); fehlt einer, bricht `docker compose` mit einer Meldung ab:
  - `MSSQL_SA_PASSWORD`: mindestens 8 Zeichen mit Groß- und Kleinbuchstaben und Ziffern; nur Buchstaben, Ziffern, `-` und
    `_`, weil der Wert auch in `DATABASE_URL` steht.
  - `GATEWAY_API_KEY`: Schlüssel, den das Backend im Header `X-API-Key` an das EUDAMED-Gateway sendet.
  - `GATEWAY_ACK_SECRET`: HMAC-Schlüssel, mit dem das Gateway seine Quittungen an das Backend signiert.
- Ein Volume `sqldata` aus einer älteren Version behält dessen altes SA-Passwort. Dann einmal `docker compose down -v`
  ausführen (löscht die lokalen Daten).
- Alle Ports sind nur an `127.0.0.1` gebunden und von anderen Rechnern aus nicht erreichbar.
- Die Seite EUDAMED-Postfach (Fehlerinjektion im Simulator) ruft die Simulator-Admin-API `/sim/admin` ohne Schlüssel auf. Die
  API ist deshalb standardmäßig aus; die Seite zeigt dann einen Hinweis. Für Demos `SIM_ADMIN_ENABLED=true` in die `.env`
  eintragen und `docker compose up -d` erneut ausführen.
- Lokal gilt `AGENT_PROVIDER=mock`: deterministische Agenten ohne Modellaufrufe, also ohne Kosten.
- Das Backend legt beim ersten Start die Datenbank `pmsdb`, das Schema `pms` und die Ledger-Tabellen an und lädt Seed-Daten.
- Hinter einem Proxy `PIP_INDEX_URL` bzw. `NPM_CONFIG_REGISTRY` in der `.env` setzen (werden als Build-Args übergeben).
- **Zurücksetzen** (löscht alle lokalen Daten): `docker compose down -v`.

### 2.2 Backend ohne Docker (SQLite)

```powershell
cd backend
python -m venv .venv; .\.venv\Scripts\Activate.ps1          # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000
```

Ohne `DATABASE_URL` nutzt das Backend SQLite (`backend/data/pms.db`). Der Ledger wird dann nur über eine SHA-256-Hash-Kette in
`audit_event` **emuliert**; das ist kein Azure-SQL-Ledger. Gateway und Frontend: siehe
[eudamed-gateway/README.md](../eudamed-gateway/README.md) und [frontend/README.md](../frontend/README.md). Ohne Gateway
schlagen Übermittlungen fehl, alles andere funktioniert. Mit Gateway brauchen Backend und Gateway dieselben Werte für
`GATEWAY_API_KEY` und `GATEWAY_ACK_SECRET` (z. B. aus der `.env`).

### 2.3 Tests und lokale Hilfsbefehle

| Zweck | Befehl |
|---|---|
| Backend-Tests (SQLite) | `cd backend && python -m pytest tests -q` |
| Backend-Tests gegen SQL-Server-Ledger | `TEST_DATABASE_URL=mssql+pyodbc://sa:<pw>@sqlserver:1433/pmstest?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes`, pytest im Backend-Container |
| Gateway-Tests | `cd eudamed-gateway && python -m pytest -q` |
| Frontend | `cd frontend && npm test` (Node ≥ 22), `npm run build` |
| Deadline Watch einmalig | `cd backend && python -m app.jobs.deadline_watch` |
| T-SQL-Schema neu erzeugen | `cd backend && python -m app.db_schema > db/schema.sql` |
| Foundry-Agenten anzeigen (ohne Änderung) | `python foundry/scripts/create_or_update_agents.py --dry-run` |

---

## 3. Azure-Deployment

### 3.1 Überblick der Reihenfolge

`azd up` = `azd provision` + `azd deploy`, mit Hooks aus [azure.yaml](../azure.yaml):

| # | Schritt | Automatisiert durch | Ergebnis |
|---|---|---|---|
| 1 | Login, Umgebung, Parameter | manuell | azd-Umgebung |
| 2 | TLS-Bootstrap-Zertifikat | `preprovision` → `infra/scripts/appgw-cert.(ps1|sh)` | selbstsigniertes PFX in der azd-Umgebung |
| 3 | Entra-App-Registrierung mit App-Rollen | `preprovision` → `infra/scripts/entra-app.(ps1|sh)` | `ENTRA_CLIENT_ID`, `ENTRA_API_SCOPE`, Rolle `Admin` für Sie |
| 4 | Infrastruktur (Netz, Private Endpoints/DNS, ACA, SQL, Storage, Key Vault, AI Services/Foundry, Search, Monitoring, Managed Identities) | `provision` → `infra/main.bicep` | Ressourcengruppe `rg-<env>` |
| 5 | SPA-Redirect-URI, SQL-Grant (nur bei öffentlichem SQL), Content-Understanding-Analyzer, Search-Index `historical-signals`, Knowledge Sources und Knowledge Bases | `postprovision` → `infra/scripts/postprovision.(ps1|sh)` | App-Login funktioniert, Retrieval eingerichtet |
| 6 | Images bauen und Container Apps aktualisieren | `deploy` | `backend`, `eudamed-gateway`, `frontend` |
| 7 | Job-Images setzen, SQL-Setup-Job starten (Grants im VNet), Backend neu starten | Backend-`postdeploy` → `infra/scripts/update-job-image.(ps1|sh)` | Jobs aktuell, Managed Identity hat DB-Rechte |
| 8 | Foundry-Agenten anlegen/aktualisieren | **manuell**, `foundry/scripts/create_or_update_agents.py` | Agentendefinitionen im Foundry-Projekt |
| 9 | Smoke-Checks (lesend) | manuell | siehe 3.6 |
| 10 | Rollen zuweisen, Demo-Daten einspielen (schreibend) | manuell | siehe 3.7 |

### 3.2 Login und Umgebung

```powershell
azd auth login
az login                                       # die Hooks nutzen die Azure CLI
az account set --subscription <subscription-id>
azd env new <env-name>                         # z. B. <name>
azd env set AZURE_LOCATION swedencentral       # optional; Standard
azd env set ALERT_EMAIL <ops-mail@example.com> # optional; Empfänger der Alerts
```

Prüfungen vor dem ersten Provisionieren, nach Wirkung getrennt:

| Prüfung | Befehl | Wirkung |
|---|---|---|
| Lokales Bicep-Build | `az bicep build --file infra/main.bicep --stdout > $null` | Rein lokal (Syntax, Typen, Linter); kein Azure-Zugriff. Ohne `--stdout` legt es `infra/main.json` an. |
| Azure-What-if über azd | `azd provision --preview` | Ruft die ARM-What-if-Vorschau auf (Subscription-Scope, `targetScope = 'subscription'`); legt in Azure nichts an. Kann fehlende azd-Umgebungswerte (z. B. Subscription, Region) abfragen und lokal in `.azure/<env>/` speichern. |
| Hook-Nebenwirkungen | – | Die Hooks in [azure.yaml](../azure.yaml) **schreiben**: `preprovision` erzeugt das Bootstrap-Zertifikat und legt die Entra-App-Registrierung an bzw. aktualisiert sie (`az ad app create/update`, `azd env set`); `postprovision` ändert Entra, Search, CU und SQL. |

Zum Vertrag von `--preview`: Microsoft Learn ([azd-Hooks](https://learn.microsoft.com/azure/developer/azure-developer-cli/azd-extensibility))
legt nicht ausdrücklich fest, ob Hooks bei `--preview` laufen. Im aktuellen azd-Quellcode
([provision_graph.go](https://github.com/Azure/azure-dev/blob/main/cli/azd/internal/cmd/provision_graph.go), `provisionPreview`)
läuft die Vorschau **ohne Hooks**. Für ältere azd-Versionen ist das hier nicht geprüft. Deshalb:

- `azd version` prüfen. In einem fremden oder geschützten Tenant `--preview` nicht als zugesichert nebenwirkungsfrei
  behandeln. Ob `preprovision` startet, ist an der Ausgabe erkennbar (Meldungen von `entra-app`/`appgw-cert`).
- Vor dem ersten `azd up` fehlen die Werte, die erst die Hooks setzen (`ENTRA_CLIENT_ID`, `APP_GATEWAY_CERT_PFX` u. a.). Die
  Vorschau zeigt dann leere Parameter und ist nur eingeschränkt aussagekräftig.

### 3.3 Wichtige Parameter vor `azd up`

| Parameter | Standard | Wann ändern |
|---|---|---|
| `AGENT_PROVIDER` | `foundry` | `mock` für eine Demo ohne Modellkosten |
| `ENTRA_SKIP` | leer | `true`, wenn keine App-Registrierung angelegt werden darf (Demo-Login) |
| `ENABLE_CONTENT_UNDERSTANDING` | `true` | `false`, wenn CU in der Region fehlt oder nicht gewünscht ist (Scans gehen dann in die manuelle Prüfung bzw. den LLM-Vision-Fallback) |
| `EUDAMED_MODE` | `SIMULATOR` | `PLAYGROUND`/`PRODUCTION` erst mit eigenem Domibus-Access-Point (siehe [Gateway-README](../eudamed-gateway/README.md)) |
| `APP_GATEWAY_CERT_SECRET_ID` | leer | Eigenes TLS-Zertifikat aus Key Vault |
| `ENABLE_FABRIC_CAPACITY` | `false` | Nur für Fabric (Abschnitt 4) |
| `SIM_ADMIN_ENABLED` | `false` | `true` nur für Demos mit der Seite EUDAMED-Postfach (Simulator-Admin ohne Schlüssel); dann auch `simAdminAllowedIpRanges` setzen |
| Bicep `enableDatabaseLedger` | `false` | `true` aktiviert Ledger für die **gesamte** Datenbank, **irreversibel**. Standard: gezielte Ledger-Tabellen. |
| Bicep `wafMode` | `Prevention` | `Detection` nur zur Fehlersuche |
| Bicep `simAdminAllowedIpRanges` | `[]` (offen) | IP-Bereiche für `/sim/admin*` einschränken (nur relevant mit `SIM_ADMIN_ENABLED=true`) |

Gesetzt wird per `azd env set <NAME> <wert>`; die vollständige Liste steht in [infra/README.md](../infra/README.md#wichtige-parameter-mainparametersjson--azd-env-set).
Überspringen einzelner Hook-Schritte: `SKIP_SQL_GRANT`, `SKIP_CU`, `SKIP_SEARCH` (jeweils `true`).

### 3.4 Provisionieren und deployen

```powershell
azd up
```

Was dabei entsteht (Kurzfassung, Details in der [Architektur-Übersicht](architecture/README.md)):

- **Netz:** VNet `10.40.0.0/16` mit `snet-appgw`, `snet-aca` (delegiert, internes Container Apps Environment), `pe`
  (Private Endpoints für SQL, Key Vault und Blob mit Private-DNS-Zonen).
- **Einstieg:** Application Gateway WAF_v2 mit öffentlicher IP; Pfadrouting auf Frontend, Backend und Gateway.
- **Identitäten:** User-Assigned Managed Identity für Apps und Jobs; eigene UAMI als Entra-Admin des SQL-Servers.
- **Daten:** Azure SQL (Serverless, nur Entra-Auth), Storage (ZRS, kein Shared Key) mit WORM-Policies auf `sqldbledgerdigests`
  und `evidence` – **nicht gesperrt** (Sperren ist irreversibel und erst vor einem Produktivbetrieb vorgesehen).
- **KI:** AI-Services-Ressource mit Foundry-Projekt, Modell-Deployments und optional Content Understanding; AI Search.
- **Jobs:** `caj-pms-deadline-watch` (`*/15 * * * *`), FSN-Abruf (`30 5 * * *`), EUDAMED-Stammdaten (`0 4 * * 1`),
  Literatur (`7 * * * *`), `caj-pms-sql-setup` (manuell), optional `caj-pms-hist-index-sync`.

Einzelne Hooks wiederholen: `azd hooks run postprovision`.

**Nur nach dem ersten `azd up` einer neuen Umgebung:** die drei Flags setzen und erneut provisionieren.

```powershell
azd env set SERVICE_BACKEND_RESOURCE_EXISTS true
azd env set SERVICE_EUDAMED_GATEWAY_RESOURCE_EXISTS true
azd env set SERVICE_FRONTEND_RESOURCE_EXISTS true
azd provision
```

Beim ersten Lauf stehen die Flags auf `false`, weil die Container Apps noch nicht existieren. `infra/main.bicep` legt sie dann
mit dem Platzhalter-Image, Zielport 80 und ohne Probes an; `deploy` tauscht nur das Image. Bei zwei Neuinstallationen
(Bericht vom 25.11.2026) startete das Backend (Port 8000) ohne den zweiten Lauf nicht (`ActivationFailed`), und das
Application Gateway zeigte die Platzhalterseite. Das zweite `azd provision` setzt Zielports und Probes und behält die
deployten Images.

### 3.5 SQL-Rechte, Search/Knowledge, Foundry-Agenten

- **SQL:** Standard ist privates SQL. Der Backend-`postdeploy`-Hook startet `caj-pms-sql-setup` im VNet, legt die Managed
  Identity als Contained User an (`backend/db/grants.sql`) und startet das Backend neu. Das Schema `pms` und die Ledger-Tabellen
  legt das Backend beim Start an. Prüfen: Job-Ausführung in den Container-Apps-Jobs erfolgreich, `/api/health` meldet die Datenbank.
- **AI Search / Foundry IQ:** `postprovision` legt `historical-signals`, die Knowledge Sources und die Knowledge Bases
  `kb-pms-regulatory` / `kb-pms-product` an (Definitionen in `infra/search/`). Die Agenten nutzen Foundry-IQ-Tools erst mit
  `FOUNDRY_IQ_TOOLS_ENABLED=true`.
- **Foundry-Agenten** (manuell, nach dem Deployment):

  ```powershell
  azd env get-values                       # AZURE_AI_PROJECT_ENDPOINT übernehmen
  $env:AZURE_AI_PROJECT_ENDPOINT = "<project-endpoint>"
  python foundry/scripts/create_or_update_agents.py --dry-run
  python foundry/scripts/create_or_update_agents.py        # optional: --agent medical_assessment
  ```

  Das Konto braucht im Foundry-Projekt eine Rolle mit Schreibrechten auf Agenten (z. B. *Azure AI User* bzw. *Foundry Project
  Contributor*, je nach Tenant-Konfiguration).

### 3.6 Smoke-Checks (nur lesend)

```powershell
$app = azd env get-value APP_URL
curl.exe -k "$app/api/health"                 # -k nur beim selbstsignierten Bootstrap-Zertifikat
```

Das Gateway hat seinen Health-Endpunkt `/health` nur intern; seinen Zustand zeigt der Backend-Health des Application Gateways
(Portal → Application Gateway → *Backend health*, Probe `/health`).

1. `APP_URL` im Browser öffnen (Zertifikatswarnung beim Bootstrap-Zertifikat erwartet), mit Entra anmelden. Ohne zugewiesene
   App-Rolle ist nur die Anmeldung prüfbar (Rollen siehe 3.7).
2. Container Apps Jobs: letzte Ausführung von `caj-pms-deadline-watch` und `caj-pms-sql-setup` erfolgreich.
3. App Insights / Workbook „PMS Operations“: Spans `invoke_agent <name>` erscheinen erst nach dem ersten Fall (siehe 3.7).

### 3.7 Administrative Schritte und Demo-Daten (schreibend)

Diese Schritte **ändern** Entra bzw. die Falldaten und sind bewusst von den Smoke-Checks getrennt.

1. **Rollen zuweisen (Entra, schreibend):** Enterprise Application `pms-pilot-<env>` → *Users and groups* → `MedicalReviewer`,
   `RAReviewer`, `PRRC`, `Auditor` an **verschiedene** Personen (Vier-Augen-Prinzip). Das Backend kennt zusätzlich die Rolle
   `QA` (Lernkreislauf); `infra/scripts/entra-app.*` legt sie wie die übrigen Rollen aus `entra-app-roles.json` an. Bei
   Bedarf hier ebenfalls zuweisen.
2. **Demo-Signale einspielen (Falldaten, schreibend):** fiktive Daten. Bei `AGENT_PROVIDER=foundry` löst das Modellaufrufe und
   damit Kosten aus. Die erzeugten Fälle und Audit-Ereignisse bleiben in den Ledger-Tabellen.

   ```powershell
   python samples/inject.py --scenario all --base-url "$app/api" --token <entra-access-token> --insecure --timeout 180
   ```

---

## 4. Optional: Microsoft Fabric

Fabric ist **optional und standardmäßig aus**. Azure SQL bleibt führend; Fabric erhält eine read-only Kopie per Mirroring.
Es gibt **keine Notebooks** und keinen Export-/Batch-Weg. Hintergrund: [KI-Agenten → Fabric](KI_Agenten_Aufgaben_Methoden_Datenbasis.md#35-microsoft-fabric-ontologie-semantisches-modell-data-agent-optional),
[fabric/README.md](../fabric/README.md), [fabric/mirroring/README.md](../fabric/mirroring/README.md).

> **Diese Anleitung beschreibt eine Aktivierung, keinen nachgewiesenen End-to-End-Betrieb.** Fabric ist in diesem Pilot
> nicht live aktiviert. Ob Mirroring, Modell, Ontologie und Data Agent zusammen funktionieren, ist erst mit den Nachweisen in
> 4.1 belegt.

### 4.1 Vor der Aktivierung: Code-Stand und Nachweise (Go/No-Go)

Dieser Dokumentationsstand basiert auf dem Integrationsstand vom 23.11.2026. Die Fabric-Korrekturen B1–B6 sind seit dem Stand vom 22.11.2026
**committet und in diesem Checkout enthalten**: die geprüften Vorbedingungen (Gates, Exit-Code 3) in
`fabric/scripts/setup_fabric.py`, die Freshness je Tabelle, der optionale Mirror-Heartbeat (`backend/app/jobs/mirror_heartbeat.py`)
und die Data-Agent-Quellen für die `pms_ontology`-Views. Sie sind durch lokale Tests belegt, aber **nicht live nachgewiesen**.

Fabric erst aktivieren, wenn alle Punkte erfüllt und dokumentiert sind:

| # | Voraussetzung | Prüfbarer Nachweis |
|---|---|---|
| 1 | Integrierter, committeter Code-Stand mit B1–B6 (Stand 22.11.2026 oder neuer) | Commit-Hash; `setup_fabric.py --help` nennt `--sql-mi-item-permission-confirmed` und `--verify-ontology-context` |
| 2 | Tenant-Einstellungen und F-Kapazität (4.2); Betriebszeit Werktage (6.1) | Screenshot/Export Admin-Portal; Kapazität aktiv |
| 3 | VNet Data Gateway und Verbindung „Azure SQL Database“ (manuell) | `connectionId` in `fabric/config.json`; Verbindungstest im Portal grün |
| 4 | **Replikationsrechte:** System-assigned Identity des SQL-Servers (`AZURE_SQL_SERVER_PRINCIPAL_ID` → `mirroring.sqlServerPrincipalId`) mit Read und Write auf der gespiegelten Datenbank; Datenbankbenutzer des Verbindungsprinzipals laut [fabric/mirroring/README.md](../fabric/mirroring/README.md) | Gate `sql-mi-permission` bestanden; protokollierte Grants |
| 5 | Mirroring läuft, jede Tabelle in `sourceTables` ist `Replicating` | Gates `start-mirroring` und `table-status` bestanden |
| 6 | **Ontologie manuell im Portal als Quelle des Data Agents** ergänzt und veröffentlicht | Gate `ontology-context` bestanden (`--verify-ontology-context FILE`); Exit 0 |
| 7 | Konsistenz und Aktualität | `python -m app.jobs.fabric_consistency` mit Exit 0; Freshness-Status `current` |
| 8 | Dimensionierung F2 + Gateway | Kapazitätsmetriken unter Last; bis dahin **nicht** belegt |

Erst danach die Flags setzen (4.3, Schritt 5). Fehlt ein Nachweis, bleibt Fabric **aus**.

### 4.2 Voraussetzungen

- Fabric-**Tenant-Einstellungen** (Admin-Portal): *Users can create Fabric items*, *Mirrored Azure SQL Database*,
  *Ontology item (preview)*, *Data agent*, *Copilot and Azure OpenAI Service*, *Service principals can use Fabric APIs*.
- Eine bezahlte F-Kapazität (F2+) in derselben Region wie Azure SQL. **Preview-Abhängigkeiten:** Ontologie (Fabric IQ) und
  Teile des Data Agents sind Preview.
- `az login` mit einem Konto, das Workspace-Admin ist; Python ≥ 3.10.

### 4.3 Schritte

Nur mit dem integrierten Code-Stand aus 4.1 (Punkt 1). Die Reihenfolge stellt Rechte und Ontologie-Bindung **vor** die Flags.

```powershell
# 1. Konfiguration
Copy-Item fabric/config.sample.json fabric/config.json     # Werte aus `azd env get-values` übernehmen
#    azd-Output AZURE_SQL_SERVER_PRINCIPAL_ID (Identität des SQL-Servers) -> mirroring.sqlServerPrincipalId

# 2. Kapazität F2 und Gateway-Subnetz; der Zeitplan der Wochenendpause kommt mit (ENABLE_FABRIC_SCHEDULE, Standard true: 6.1)
azd env set ENABLE_FABRIC_CAPACITY true
azd env set FABRIC_GATEWAY_SUBNET_PREFIX 10.40.6.0/27
azd provision

# 3. MANUELL im Fabric-Portal: VNet Data Gateway auf dem Gateway-Subnetz anlegen, dann eine Verbindung
#    "Azure SQL Database" über dieses Gateway; connectionId in fabric/config.json eintragen.
#    MANUELL: Datenbankbenutzer des Verbindungsprinzipals laut fabric/mirroring/README.md anlegen und dokumentieren.

# 4. Setup: Workspace, Mirroring, SQL-Views, Semantic Model, Ontologie, Data Agent.
#    Exit 0 = vollständig, 1 = Fehler, 3 = Gate offen (Ausgabe "gate" nennt die manuelle Aktion); beheben, erneut ausführen.
python -m venv .venv-fabric; .venv-fabric/Scripts/pip install -r fabric/scripts/requirements.txt
.venv-fabric/Scripts/python fabric/scripts/setup_fabric.py --config fabric/config.json   # --wait-seconds 900 --poll-interval 15
#    Gates in dieser Reihenfolge:
#    a) sql-mi-permission: Portal -> gespiegelte DB -> Manage permissions -> SQL-Server-Identität mit Read und Write,
#       dann erneut mit --sql-mi-item-permission-confirmed. Alternativ --grant-sql-mi-workspace-role
#       (Workspace-Rolle Contributor; weitergehende Rechte, bewusst entscheiden). Erst danach startet das Mirroring.
#    b) workspace, start-mirroring, table-status, sql-endpoint: nicht fertig innerhalb --wait-seconds.
#       Steht das Mirroring auf "Paused" (z. B. nach Kapazitätspause), bricht das Skript ab: im Portal fortsetzen.
#    c) ontology-context: Data Agent -> Sources -> Add an ontology -> PmsOntology; Quelle Mirrored DB behalten,
#       alle PmsAnalytics-Tabellen auswählen, Publish; an PmsOntology "Download ontology context", dann erneut mit
#       --verify-ontology-context <Datei>.

# 5. Erst jetzt: IDs übernehmen und Flags setzen (Werte aus "activation" der Skriptausgabe)
azd env set FABRIC_WORKSPACE_ID <workspace-id>
azd env set FABRIC_MIRRORED_DATABASE_ID <mirrored-db-id>
azd env set FABRIC_SQL_ENDPOINT <sql-endpoint>
azd env set FABRIC_SQL_DATABASE mdb_pms_sql
azd env set FABRIC_DATA_AGENT_ID <data-agent-id>
azd env set FABRIC_DATA_AGENT_ENDPOINT <url-des-veroeffentlichten-agents>
#    optional: FABRIC_DATA_AGENT_CLIENT_ID (App-Registrierung für Hintergrundläufe, nur Kennzahlen)
#    FABRIC_HEARTBEAT_SECONDS bleibt 0, bis Aktualitäts-SLO und Gateway-Last geklärt sind (siehe 4.4)
azd env set FABRIC_ANALYTICS_ENABLED true
azd env set FABRIC_DATA_AGENT_ENABLED true
azd provision; azd deploy backend
python foundry/scripts/create_or_update_agents.py

# 6. Konsistenz prüfen (Exit 0 = identisch, 1 = Abweichung, 2 = nicht aussagekräftig wegen Mirror-Verzug)
az containerapp exec -n <backend-app> -g <resource-group> --command "python -m app.jobs.fabric_consistency"
```

Schlägt Schritt 6 fehl oder bleibt die Freshness nicht `current`, rechnet das Backend weiter auf Azure SQL
(`sql_fallback`). Zum Abschalten die beiden Flags wieder auf `false` setzen und das Backend neu deployen.

### 4.4 Grenzen und Nachweise

- **Manuelle Portalschritte:** VNet Data Gateway und Verbindung (4.3, Schritt 3), Item-Rechte der SQL-Server-Identität
  (Gate `sql-mi-permission`) und die Ontologie als **Quelle des Data Agents** (Gate `ontology-context`). Semantic Model und
  `pms_ontology`-Views bindet das Setup an.
- **Aktualität:** Laufende Kapazität garantiert keine frischen Daten. Das Backend vergleicht je Tabelle Watermarks von Quelle und
  Mirror und rechnet bei Verzug oder Fehler auf Azure SQL (`calc_source = sql_fallback`). Nach jeder Kapazitätspause muss die
  Replikation wieder anlaufen, automatisch über den Resume-Lauf oder im Portal (6.1).
- **Heartbeat:** `FABRIC_HEARTBEAT_SECONDS` (Infra-Parameter `fabricHeartbeatSeconds`, Standard `0` = aus) und
  `FABRIC_REPORT_STALE_SECONDS` (`fabricReportStaleSeconds`, Standard 300). Ohne Heartbeat zeigt die Freshness-Anzeige
  `unverified`. Jeder Schlag ist eine replizierte Änderung über das Gateway; Takt und Toleranz sind noch nicht beschlossen.
- **Direct Lake vs. DirectQuery:** Gespiegelte Tabellen per Direct Lake; über SQL-Views fällt das Modell auf DirectQuery zurück.
  Die Ontologie ist virtuell, kein materialisierter Graph.
- **Kapazität/Kosten:** F2 ist Standard und bleibt es. Ob F2 zusammen mit dem VNet Data Gateway ausreicht, ist **nicht live
  belegt**. F2-Listenpreise sind reine Kapazitätskosten und kein Gesamtbudget (Werktagsbetrieb: 6.1).
- **Datenschutz:** Der Fabric Data Agent speichert Konversationsverläufe (bis zu 28 Tage, sofern nicht gelöscht); in das
  Datenregister aufnehmen.

---

## 5. Konfiguration und Schalter

Container-Umgebungsvariablen setzt Bicep aus der azd-Umgebung. Wichtigste Schalter:

| Variable | Standard (Azure) | Wirkung |
|---|---|---|
| `AGENT_PROVIDER` | `foundry` (lokal `mock`) | Foundry-Agenten oder deterministischer Mock |
| `AGENT_MODEL_<NAME>` / `AGENT_REASONING_<NAME>` | siehe [Architektur → KI-Agenten](architecture/README.md#ki-agenten--hosting-modell-tools-identität) | Modell-Deployment und Reasoning Effort je Agent; das Deployment muss existieren |
| `MEDICAL_VERIFIER_ENABLED` | `true` | Unabhängige medizinische Zweitmeinung |
| `EXTRACTION_MODE` | `auto` | `llm`, `cu` oder `auto` (CU nur für Scans/Bilder) |
| `ENABLE_CONTENT_UNDERSTANDING` / `CU_ENABLED` | `true` | Content Understanding einrichten/nutzen |
| `FOUNDRY_IQ_TOOLS_ENABLED`, `FOUNDRY_IQ_RETRIEVAL` | `false`, `auto` | Foundry-IQ-Retrieval als auditiertes Agent-Tool |
| `HISTORICAL_INDEX_LIVE_ENABLED` | `false` | Live-Pflege von `historical-signals` plus Sync-Job |
| `FIND_SIMILAR_BACKEND` | `sql` | Kandidaten für Ähnlichkeitssuche aus SQL oder Live-Index |
| `FABRIC_ANALYTICS_ENABLED`, `FABRIC_DATA_AGENT_ENABLED` | `false` | Fabric-Kennzahlen bzw. Data-Agent-Tool (nur Correlation/Risk) |
| `FABRIC_HEARTBEAT_SECONDS`, `FABRIC_REPORT_STALE_SECONDS` | `0` (aus), `300` | Mirror-Heartbeat-Takt und Toleranz; Infra-Parameter `fabricHeartbeatSeconds`, `fabricReportStaleSeconds` |
| `EUDAMED_MODE` | `SIMULATOR` | `PLAYGROUND`/`PRODUCTION` nur mit Domibus-Access-Point |
| `SIM_ADMIN_ENABLED` | `false` | Simulator-Admin `/sim/admin` des Gateways (Seite EUDAMED-Postfach, ohne Schlüssel); `true` nur für Demos |
| `AGENT_OUTPUT_LANGUAGE`, `REPORT_LANGUAGE` | `en` | Sprache der Agentenausgaben bzw. Berichte (`en`/`de`) |
| `AUTH_MODE` | `entra` (leer `ENTRA_CLIENT_ID` → `demo`) | Authentifizierung |

Weitere Variablen (Endpunkte, Container-Namen, Cron-Ausdrücke): [infra/README.md → Umgebungsvariablen](../infra/README.md#umgebungsvariablen-je-container-vertrag-mit-workstreams-ac).

---

## 6. Betrieb und Updates

| Aufgabe | Vorgehen |
|---|---|
| Code-Update | `azd deploy` (alle) bzw. `azd deploy backend`; der postdeploy-Hook aktualisiert die Job-Images |
| Infrastruktur-Änderung | `azd provision --preview` prüfen (Wirkung und Hooks siehe 3.2), dann `azd provision` |
| Prompt-/Agenten-Änderung | Prompt in `foundry/agents/` bzw. `backend/app/agents/prompts/` ändern, Evals laufen lassen, dann `create_or_update_agents.py`. Jede Änderung an Modell, Prompt oder Tool ist eine **Änderung im Sinne der Validierung**. |
| Modellwechsel | Deployment in `infra/modules/ai-foundry.bicep` ergänzen, `AGENT_MODEL_<NAME>` setzen, Evals, `azd provision` |
| Regelwerk | Rule Packs in `backend/app/rules/packs/` versioniert ändern, Tests, deployen |
| Ledger prüfen | Rolle `Auditor`: `GET /api/audit/verify` (auf Azure SQL `sp_verify_database_ledger` mit den Digests im Storage) |
| Monitoring | Workbook „PMS Operations“, Alerts (Frist ≥ 90 %, Gateway- und Agentenfehler) |

**Nicht als Upgradeweg verwenden:** `docker compose down -v`, `azd down`, das Löschen von `backend/data/` oder manuelles
Leeren von Tabellen. Das sind Reset-Befehle mit Datenverlust.

### 6.1 Fabric-Werktagsbetrieb (Pause am Wochenende)

**Entscheidung (23.11.2026):** Die Kapazität bleibt F2. Als Kostenmaßnahme des Piloten wird die Fabric-Kapazität am Wochenende
pausiert, Standardfenster **Fr 20:00 bis Mo 06:00 (Europe/Berlin)**, rund 58 Stunden. Ein Produktivsystem braucht diese Pause nicht.

**Was pausiert und was nicht:**

| Läuft weiter (Azure SQL, Container Apps) | Pausiert (nur Fabric) |
|---|---|
| Fallannahme, Bewertung, Reviews, Berichte, Gateway | Mirroring, SQL Analytics Endpoint, Semantic Model, Ontologie, Data Agent |
| Deadline Watch und alle Meldefristen. MDR-Fristen zählen **Kalendertage**, also auch am Wochenende. | Tool `query_pms_analytics`; Fabric-Kennzahlen (das Backend rechnet auf Azure SQL, `sql_fallback`) |

Fristen und Fallbearbeitung hängen **nie** von Fabric ab.

**Umsetzung:** `infra/modules/fabric-schedule.bicep` (Schalter `ENABLE_FABRIC_SCHEDULE`, Standard `true`) legt zwei Logic Apps
an. Sie pausieren die Kapazität **Fr 20:00** und setzen sie **Mo–Fr 06:00** (Europe/Berlin) fort, nur wenn sie pausiert ist.
`FABRIC_PAUSE_MODE=nightly` pausiert zusätzlich Mo–Fr 20:00 (Standard `weekend`). Ablauf und Rechte:
[infra/README.md](../infra/README.md#fabric-nach-dem-infrastruktur-deployment). Ohne Zeitplan (`ENABLE_FABRIC_SCHEDULE=false`)
oder wenn ein Lauf fehlschlägt, manuell ([Microsoft Learn: Pause und Fortsetzen](https://learn.microsoft.com/fabric/enterprise/pause-resume)):

```powershell
# Freitag 20:00 – Kapazität pausieren (Portal: Fabric-Kapazität -> Pause; oder CLI-Erweiterung microsoft-fabric, Preview)
az fabric capacity suspend --resource-group <resource-group> --capacity-name <capacity-name>

# Montag 06:00 – fortsetzen
az fabric capacity resume --resource-group <resource-group> --capacity-name <capacity-name>
```

**Nach dem Fortsetzen (Montag, Pflicht):**

1. Replikation prüfen. Sind `FABRIC_WORKSPACE_ID` und `FABRIC_MIRRORED_DATABASE_ID` gesetzt und hat die Identität der Logic Apps
   die Workspace-Rolle Contributor, startet der Resume-Lauf das Mirroring selbst (`startMirroring`). Sonst steht die gespiegelte
   Datenbank nach einer Kapazitätspause auf **Paused**: im Fabric-Portal öffnen und **Resume replication** wählen
   ([Microsoft Learn](https://learn.microsoft.com/fabric/mirroring/troubleshooting#changes-to-fabric-capacity)).
   `setup_fabric.py` setzt eine pausierte Replikation bewusst nicht selbst fort.
2. Warten, bis alle Tabellen wieder `Replicating` sind und die Freshness je Tabelle `current` meldet. Bis dahin rechnet das
   Backend auf Azure SQL; das ist gewollt.
3. Optional `python -m app.jobs.fabric_consistency` (Exit 0; Exit 2 heißt „später wiederholen“).

**Folgen und Risiken:**

- **Transaktionsprotokoll:** Während der Pause kann Azure SQL das Protokoll für das Mirroring nicht kürzen; es wächst. Nach
  langer Pause kann eine **Neuinitialisierung (Reseed)** nötig werden ([Microsoft Learn](https://learn.microsoft.com/fabric/mirroring/troubleshooting#changes-to-fabric-capacity)).
  Montags Protokollauslastung und Replikationsstatus prüfen.
- **Kosten:** Der Kapazitätspreis entfällt während der Pause; **OneLake-Speicher wird weiter berechnet**
  ([Mirroring-Übersicht](https://learn.microsoft.com/fabric/mirroring/overview)). Beim Pausieren werden geglättete
  Überziehungen sofort abgerechnet. Grobe Schätzung: rund 58 von 168 Wochenstunden entfallen, die Kapazitätskosten sinken damit
  um etwa ein Drittel gegenüber 24/7. Das ist eine Schätzung, kein Budget.
- **Kein Wochenendzugriff** auf Data Agent, Power BI und Fabric-Kennzahlen. Fallarbeit am Wochenende nutzt die SQL-Berechnung.
- **Fehlgeschlagene Fortsetzung** am Montag (Resume-Lauf oder Mirroring): Fabric-Kennzahlen bleiben auf `sql_fallback`.
  Run-History der Logic Apps prüfen; Alert/Checkliste vorsehen.

---

## 7. Typische Fehler

| Symptom | Ursache / Lösung |
|---|---|
| `preprovision` scheitert bei der App-Registrierung | Fehlende Entra-Rechte → Rechte anfordern oder `azd env set ENTRA_SKIP true` (nur Demo) |
| Deployment scheitert bei Modell-Deployments | Kontingent/Region → Kontingent prüfen, andere Region oder Modell-Fallback (siehe [infra/README.md](../infra/README.md#modelle)) |
| Browserwarnung beim Aufruf | Selbstsigniertes Bootstrap-Zertifikat → eigenes Zertifikat via `APP_GATEWAY_CERT_SECRET_ID` |
| Login-Schleife / AADSTS50011 | Redirect-URI fehlt → `azd hooks run postprovision` |
| 403 in der App | Benutzer hat keine App-Rolle → in der Enterprise Application zuweisen |
| Backend meldet DB-Login-Fehler | SQL-Setup-Job nicht gelaufen → Job `caj-pms-sql-setup` manuell starten, Backend-Revision neu starten |
| Fälle landen in `AI_FAILED` | Foundry-Endpunkt, Modell-Deployment oder Agentendefinition fehlt → `create_or_update_agents.py`, App Insights prüfen. Der Fall erhält eine provisorische 10-Tage-Frist (Implementierung, offene Compliance-Prüfstelle, siehe [Fail-safe und Neulauf](architecture/agent-orchestration.md#fail-safe-and-re-run), englisch) und kann manuell bewertet werden. |
| Scans werden nicht extrahiert | CU deaktiviert oder Analyzer fehlen → `ENABLE_CONTENT_UNDERSTANDING`, `azd hooks run postprovision` |
| Connector-Jobs liefern nichts | Egress zu externen Quellen blockiert → FQDNs laut [Connectors-Dokument](Connectors_FSN_EUDAMED_Literatur.md) freigeben |
| Fabric-Kennzahlen zeigen `sql_fallback` | Mirror verzögert oder Fehler → Mirroring-Status prüfen; Fallback ist gewolltes Verhalten |
| Gespiegelte Datenbank steht auf *Paused*, `setup_fabric.py` bricht ab | Kapazität war pausiert (Wochenende) → im Portal **Resume replication** (6.1) |

---

## 8. Rückbau

```powershell
azd down --purge
```

> **Warnung:** Löscht die Ressourcengruppe mit allen Daten (SQL, Blobs, Ledger-Digests, Logs). `--purge` entfernt auch
> soft-gelöschte Key Vaults und AI-Ressourcen endgültig. Blobs unter einer **gesperrten** WORM-Policy lassen sich bis zum
> Ablauf der Aufbewahrung nicht löschen (im Pilot ist die Policy nicht gesperrt). Die Fabric-Kapazität verursacht bis zum
> Löschen bzw. Pausieren Kosten; Workspace und Fabric-Items werden **nicht** von `azd down` entfernt. Die Entra-App-Registrierung
> bleibt ebenfalls bestehen und ist bei Bedarf manuell zu löschen.

---

## 9. Offene Punkte und manuelle Schritte

| Punkt | Status |
|---|---|
| Foundry-Agenten anlegen | manuell nach dem Deployment (`create_or_update_agents.py`) |
| App-Rollen an Personen zuweisen | manuell (Entra) |
| App-Rolle `QA` | wird wie die übrigen fünf Rollen von `infra/scripts/entra-app.*` angelegt (`entra-app-roles.json`); Zuweisung manuell |
| Fabric: VNet Data Gateway, Verbindung, Ontologie als Data-Agent-Quelle | manuell im Portal |
| Fabric-Korrekturen B1–B6 (Ontologie-Anbindung, Freshness je Tabelle, SQL-Identitätsrechte u. a.) | committet (Stand 22.11.2026), lokal getestet, **nicht live nachgewiesen** |
| Fabric-Wochenendpause (Kostenmaßnahme des Piloten) | umgesetzt in `infra/modules/fabric-schedule.bicep` (zwei Logic Apps, Standard `weekend`, optional `nightly`); manuell nur ohne Zeitplan (6.1) |
| Geplante Ausbaustufe PLM/ERP | Konzept: [Ausbaustufe_Fabric_Zugriffsschicht_PLM_ERP.md](Ausbaustufe_Fabric_Zugriffsschicht_PLM_ERP.md); nicht deployt |
| F2 + VNet Data Gateway Dimensionierung | nicht live belegt |
| WORM-Policies sperren, Produktiv-Aufbewahrung, Zweitregion | nicht umgesetzt (Phase 2) |
| Private Endpoints für AI Services, Search, ACR; Egress-Firewall | nicht umgesetzt (Phase 2) |
| EUDAMED `PLAYGROUND`/`PRODUCTION` | eigener Domibus-Access-Point und Playground-Tests nötig; nicht umgesetzt |
| CI/CD-Pipeline | nicht umgesetzt (`azd pipeline config` als Ausgangspunkt) |
