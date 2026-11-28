# Upload of the synthetic PLM landing zone – quick guide for the platform team

> **Synthetic test data.** The upload is performed by the **platform team**.
>
> Prerequisites:
> - The pilot workspace is in place.
> - The Fabric proof for Wednesday is **green**: mirroring `Replicating`, `ontology-context` passed.
>
> This repository uploads nothing automatically. Upload only to the **pilot workspace**, never to a production one.

## 1. Preconditions

| Check | Evidence |
|---|---|
| Fabric proof green | Log of `setup_fabric.py` with passed gates (see `docs/pilot/installation/README.md`, profile F) |
| Capacity is running | No upload at the weekend: the F2 capacity is paused Fri 20:00 – Mon 06:00 (`docs/pilot/installation/operations.md`, Fabric capacity pause). |
| Separate item | There is a **new** item "Mirrored Database" with Open Mirroring (proposal: `PlmSimulation`), separate from the SQL mirroring `mdb_pms_sql`. |
| Permissions | The executing account or identity has the workspace role **Contributor** or higher (write access to the item). |
| Tools | `pip install azure-identity azure-storage-file-datalake`, `az login` to the pilot tenant |

## 2. Create the item and determine the IDs (portal, manual)

1. In the pilot workspace, create **New → Mirrored Database (Open mirroring)**.
   See [Tutorial: open mirrored database](https://learn.microsoft.com/fabric/mirroring/open-mirroring-tutorial).
2. The landing zone URL is shown on the item's **Home** page.
   - Pattern: `https://onelake.dfs.fabric.microsoft.com/<workspace-id>/<mirrored-db-id>/Files/LandingZone`
   - Note down both GUIDs.

## 3. Check locally (dry run)

```powershell
python extensions\plm\generate_plm_testdata.py          # optional: regenerate identical files
python -m pytest extensions\plm\tests -q
python extensions\plm\upload_landing_zone.py --workspace-id <workspace-id> --mirrored-db-id <mirrored-db-id>
```

The dry run checks:
- Manifest and SHA-256 per file.
- Marking `dataOrigin = SYNTHETIC`.
- Gap-free 20-digit file sequence.

It then outputs the upload order. **Nothing** is uploaded.

## 4. Upload

```powershell
python extensions\plm\upload_landing_zone.py --workspace-id <workspace-id> --mirrored-db-id <mirrored-db-id> --execute
```

Order:
1. `_partnerEvents.json`
2. `_metadata.json` per table
3. Per table, the data files `…001.csv`, then `…002.csv`

Existing files are **never overwritten**; they are skipped. `keyColumns` are immutable after the first upload.
If a correction is needed: delete the table folder in the portal, then upload again. This rebuilds the table.

## 5. Success check (read-only)

- In the item: replication status **Running**; 12 tables in the schema `plm`.
- Expected row counts after applying file 2 (according to `manifest.json`; updates do not change the count):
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
- Spot check in the item's SQL analytics endpoint:

  ```sql
  SELECT change_id, status, approved_on FROM plm.change_item WHERE change_id = 'ECO-GLVR-2025-011';
  -- expected: RELEASED, 2025-11-17
  ```
- The files move to `_ProcessedFiles` and are deleted after 7 days. This is normal.

## 6. Not yet checked live `[verify]`

Document at the first upload:
- CSV with `SchemaDefinition` and `FileFormat = DelimitedText` is accepted.
- Initial load without `__rowMarker__`, then increment with `__rowMarker__`: the column does not appear as a data column.
- `IDate` and `DateTime` are typed correctly.

If something fails:
- Save the item's status message.
- Delete the table folder.
- No workaround in production environments; report back to the documentation team.

## 7. Teardown

Delete the item `PlmSimulation`. It contains only synthetic data and has no dependency on the Cohors backend, agents or SQL.
