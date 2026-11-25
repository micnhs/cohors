# Upload der synthetischen PLM-Landing-Zone – Kurzanleitung für Infra

> **Synthetische Testdaten.** Den Upload führt **Infra** aus.
>
> Voraussetzungen:
> - Der Pilot-Workspace steht.
> - Der Fabric-Nachweis für Mittwoch ist **grün**: Mirroring `Replicating`, `ontology-context` bestanden.
>
> Dieses Repository lädt nichts automatisch hoch. Nur in den **Pilot-Workspace** hochladen, nie in einen produktiven.

## 1. Vorbedingungen

| Prüfung | Nachweis |
|---|---|
| Fabric-Nachweis grün | Protokoll von `setup_fabric.py` mit bestandenen Gates (siehe `docs/Installation.md` §4) |
| Kapazität läuft | Kein Upload am Wochenende: Die F2-Kapazität ist Fr 20:00 – Mo 06:00 pausiert (`docs/Installation.md` §6.1). |
| Eigenes Item | Es gibt ein **neues** Item „Mirrored Database“ mit Open Mirroring (Vorschlag: `PlmSimulation`), getrennt vom SQL-Mirroring `PmsMirror`. |
| Rechte | Das ausführende Konto bzw. die Identität hat Workspace-Rolle **Contributor** oder höher (Schreibzugriff auf das Item). |
| Werkzeuge | `pip install azure-identity azure-storage-file-datalake`, `az login` in den Pilot-Tenant |

## 2. Item anlegen und IDs ermitteln (Portal, manuell)

1. Im Pilot-Workspace **Neu → Mirrored Database (Open mirroring)** anlegen.
   Siehe [Tutorial: open mirrored database](https://learn.microsoft.com/fabric/mirroring/open-mirroring-tutorial).
2. Auf der **Home**-Seite des Items steht die Landing-Zone-URL.
   - Schema: `https://onelake.dfs.fabric.microsoft.com/<workspace-id>/<mirrored-db-id>/Files/LandingZone`
   - Beide GUIDs notieren.

## 3. Lokal prüfen (Dry-Run)

```powershell
python extensions\plm\generate_plm_testdata.py          # optional: identische Dateien neu erzeugen
python -m pytest extensions\plm\tests -q
python extensions\plm\upload_landing_zone.py --workspace-id <workspace-id> --mirrored-db-id <mirrored-db-id>
```

Der Dry-Run prüft:
- Manifest und SHA-256 je Datei.
- Kennzeichnung `dataOrigin = SYNTHETIC`.
- Lückenlose 20-stellige Dateifolge.

Danach gibt er die Upload-Reihenfolge aus. Hochgeladen wird **nichts**.

## 4. Upload

```powershell
python extensions\plm\upload_landing_zone.py --workspace-id <workspace-id> --mirrored-db-id <mirrored-db-id> --execute
```

Reihenfolge:
1. `_partnerEvents.json`
2. Je Tabelle `_metadata.json`
3. Je Tabelle die Datendateien `…001.csv`, dann `…002.csv`

Vorhandene Dateien werden **nie überschrieben**, sondern übersprungen. `keyColumns` sind nach dem ersten Upload unveränderlich.
Ist eine Korrektur nötig: Tabellenordner im Portal löschen, dann neu hochladen. Das baut die Tabelle neu auf.

## 5. Erfolgskontrolle (nur lesend)

- Im Item: Replikationsstatus **Running**; 12 Tabellen im Schema `plm`.
- Erwartete Zeilenzahlen nach Anwendung von Datei 2 (laut `manifest.json`; Updates ändern die Anzahl nicht):
  - `part` 11
  - `part_revision` 12
  - `bom_line` 13
  - `process_parameter` 8
  - `change_item` 4
  - `change_effectivity` 3
  - `change_affected_item` 3
  - `material` 5
  - `supplier` 4
  - `design_verification` 5
  - `document_ref` 7
  - `risk_ref` 7
- Stichprobe im SQL-Analyseendpunkt des Items:

  ```sql
  SELECT change_id, status, approved_on FROM plm.change_item WHERE change_id = 'ECO-GLVR-2025-011';
  -- erwartet: RELEASED, 2025-11-17
  ```
- Die Dateien wandern nach `_ProcessedFiles` und werden nach 7 Tagen gelöscht. Das ist normal.

## 6. Noch nicht live geprüft `[verify]`

Beim ersten Upload dokumentieren:
- CSV mit `SchemaDefinition` und `FileFormat = DelimitedText` wird angenommen.
- Erstladung ohne `__rowMarker__`, dann Inkrement mit `__rowMarker__`: Die Spalte erscheint nicht als Datenspalte.
- `IDate` und `DateTime` werden korrekt typisiert.

Schlägt etwas fehl:
- Statusmeldung des Items sichern.
- Tabellenordner löschen.
- Kein Workaround in Produktivumgebungen; Rückmeldung an das Dokumentationsteam.

## 7. Rückbau

Das Item `PlmSimulation` löschen. Es enthält nur synthetische Daten und hat keine Abhängigkeit zu Cohors-Backend, Agenten oder SQL.
