# Azure SQL → Fabric Mirroring (PMS-Pilot)

Das operative System of Record ist Azure SQL (Datenbank `pmsdb`, Schema `pms`, Ledger). Fabric repliziert die
operativen Tabellen kontinuierlich per **Mirroring** als Delta-Tabellen nach OneLake. Auf dem SQL Analytics Endpoint
der Mirrored DB liegen die Views `pms_analytics.*` (Kennzahlen, darauf das Semantic Model `PmsAnalytics`) und
`pms_ontology.*` (Bindung der Ontologie `PmsOntology` und Datensatzquelle des Data Agent), beide in `../sql-endpoint/`.
Mirroring ist der einzige Datenweg nach Fabric: keine eigene ETL-Strecke, kein Batch-Zeitplan (Setup: `../scripts/setup_fabric.py`).
Werktags läuft es kontinuierlich; am Wochenende ruht es mit der pausierten Kapazität.

## Voraussetzungen

| Punkt | Umsetzung im Piloten |
|---|---|
| System-assigned Managed Identity (SAMI) des SQL-Servers | Ist in `infra/modules/sql.bicep` aktiviert und für Mirroring zwingend erforderlich. Ihre Objekt-ID ist der azd-Output `AZURE_SQL_SERVER_PRINCIPAL_ID` (`config.json → mirroring.sqlServerPrincipalId`). |
| Recht der SAMI an der Mirrored DB | Die SAMI braucht **Read und Write** auf der Mirrored DB, bevor das Mirroring startet. Bei Anlage im Portal vergibt Fabric das Recht automatisch, bei Anlage über die REST API nicht. `setup_fabric.py` hält deshalb am Gate `sql-mi-permission` an: Item-Recht im Portal (*Manage permissions*) und erneuter Aufruf mit `--sql-mi-item-permission-confirmed`, alternativ Workspace-Rolle Contributor per `--grant-sql-mi-workspace-role`. Das Recht danach nicht wieder entziehen. |
| Tenant-Einstellungen | *Service principals can call Fabric public APIs* (alter Name *Service principals can use Fabric APIs*) und *Users can access data stored in OneLake with apps external to Fabric*. Fehlt die zweite, erreichen die Tabellen nie den Status *Replicating*. Stand 23.11.2026 ist die OneLake-Einstellung (`OneLakeForThirdParty`) für die ganze Organisation aktiv; für die Service-Principal-Einstellung liegt kein Stand vor. |
| Verbindung aus Fabric | Fabric-Connection vom Typ *Azure SQL Database* mit **Workspace Identity** oder einem Service Principal anlegen. Die ID kommt nach `config.json → mirroring.connectionId`. |
| Datenbankbenutzer | Benutzer für die Workspace Identity anlegen, siehe auskommentierten Block in `infra/scripts/sql-grant.sql`. Er braucht `CONTROL` auf der Datenbank (alternativ `ALTER ANY EXTERNAL MIRROR`, `VIEW DATABASE SECURITY STATE`, `VIEW DATABASE PERFORMANCE STATE`, `SELECT`). |
| Netzwerk | Azure SQL hat **keinen Public Access** (nur Private Endpoint). Mirroring läuft über ein **VNet Data Gateway** im delegierten Subnetz `fabric-gw` (`FABRIC_GATEWAY_SUBNET_PREFIX`, Delegation `Microsoft.PowerPlatform/vnetaccesslinks`), das den Private Endpoint über die Private-DNS-Zone auflöst. Die Fabric-Verbindung wird mit diesem Gateway angelegt. Managed Private Endpoints werden nicht benötigt; für die Mirroring-Verbindung sind sie nicht nutzbar. |
| Kapazitätsbetrieb | Die Kapazität läuft werktags Mo 06:00 bis Fr 20:00 (Europe/Berlin) und ist am Wochenende pausiert; Zeitplan per Logic Apps in `infra/modules/fabric-schedule.bicep`. Während der Pause ruht das Mirroring. Nach dem Resume steht die Mirrored DB auf *Paused*; die Logic App setzt die Replikation per `startMirroring` fort (Fallback: Portal *Resume replication* oder REST `startMirroring`). Azure SQL kann das Transaktionslog erst nach der Replikation kürzen; eine lange Pause lässt das Log wachsen und kann einen Reseed auslösen ([Troubleshooting](https://learn.microsoft.com/fabric/mirroring/troubleshooting#changes-to-fabric-capacity)). Runbook: `../README.md`, [Betrieb: Wochenend-Pause und Wiederanlauf](../README.md#betrieb-wochenend-pause-und-wiederanlauf). |
| Kapazität | Fabric F2 oder höher bzw. Trial. Replikations-Compute ist kostenfrei, der Mirroring-Speicher bis 1 TB je CU (F2: 2 TB). Bei pausierter Kapazität wird der Speicher als OneLake-Speicher berechnet ([Kosten](https://learn.microsoft.com/fabric/mirroring/overview#cost-of-mirroring)). |

## Einschränkungen (wichtig wegen Ledger)

Laut der Mirroring-Dokumentation für Azure SQL werden u. a. **nicht** gespiegelt:

- **Ledger-History-Tabellen** und die Ledger-Systemsichten (`sys.database_ledger_*`). Updatable-Ledger-*Haupttabellen* werden
  gespiegelt, **append-only** Ledger-Tabellen ebenfalls, ihre History-Daten aber nicht.
- Temporale History-Tabellen und Views.
- Spalten mit den Typen `json`, `vector`, `xml`, `sql_variant`, `geometry`/`geography`, `hierarchyid`, `image`, `text`/`ntext`
  sowie `rowversion`. Primärschlüssel mit `datetime2(7)` werden ebenfalls nicht unterstützt.
- Tabellen ohne Primärschlüssel nur mit Einschränkungen.
- `datetime2(7)`-Werte kommen mit 6 Nachkommastellen in OneLake an; die siebte Stelle entfällt.

**Konsequenz für das Backend:** Operative Tabellen bekommen einen `uniqueidentifier`- oder `bigint`-PK. JSON-Payloads
werden als `nvarchar(max)` gespeichert, nicht als nativer `json`-Typ. Weil `rowversion` nicht gespiegelt wird, zählen die
änderbaren Tabellen, aus denen die Views rechnen, jede Änderung einer Zeile in `change_count`; daran erkennt das Backend,
ob der Mirror aktuell ist (`../README.md`, „Datenaktualität“). Die Audit-Nachweisführung (Ledger-Verifikation, Digests) bleibt
**in Azure SQL**, denn Fabric ist reine Analyse-Senke und kein Audit-Speicher.

## Ausfall des Mirrorings

Es gibt keinen Export- oder Batch-Ersatzweg. Ist Fabric nicht erreichbar (Wochenend-Pause, Kapazität, Drosselung, Netzwerk) oder ist der
Mirror zwar lesbar, aber noch nicht auf dem Stand von Azure SQL (`fabric_fallback_reason = mirror_stale`), rechnet das
Backend über den bestehenden SQL-Fallback weiter (`calc_source = sql_fallback`, dieselben Formeln wie die Views). Power BI
und der Data Agent zeigen bis zur Wiederaufnahme den zuletzt gespiegelten Stand und weisen ihn aus (`Data As Of`,
`Data Freshness`). Bei pausierter Kapazität sind sie nicht erreichbar. Fristen und Alerts hängen nie von Fabric ab.

Die **Ledger-Historie** wird nicht nach Fabric exportiert. Sie bleibt als Audit-Nachweis in Azure SQL (Ledger-Views,
`sys.database_ledger_transactions`, Digests im WORM-Storage).

## Dateien

- `mirroring.template.json`: Vorlage der Item-Definition (`MirroredDatabase`). Die Platzhalter `{{…}}` und die Tabellenliste ersetzt `setup_fabric.py`.
