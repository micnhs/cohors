#!/usr/bin/env python3
"""Upload the SYNTHETIC PLM landing zone to an open-mirroring database in OneLake.

DRY-RUN BY DEFAULT. Without --execute nothing is sent anywhere; the script only verifies the
local files against manifest.json and prints the planned upload order.

Intended operator: Infra, after the Fabric proof for the pilot workspace is green
(see extensions/plm/UPLOAD.md). Never point it at a production workspace.

Upload order (matches open-mirroring processing): _partnerEvents.json, then per table
_metadata.json followed by the data files in ascending 20-digit sequence. Existing remote
files are never overwritten (keyColumns are immutable; sequence numbers must stay monotonic).

Requires for --execute only:  pip install azure-identity azure-storage-file-datalake
Auth: DefaultAzureCredential (az login / managed identity) with write access to the mirrored
database item (workspace Contributor or higher).

Usage:
    python upload_landing_zone.py --workspace-id <GUID> --mirrored-db-id <GUID>            # dry run
    python upload_landing_zone.py --workspace-id <GUID> --mirrored-db-id <GUID> --execute  # upload
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import uuid
from pathlib import Path

ONELAKE_DFS = "https://onelake.dfs.fabric.microsoft.com"
DATA_FILE = re.compile(r"^\d{20}\.(csv|parquet)$")


def _guid(value: str) -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError as exc:  # pragma: no cover - argparse reports
        raise argparse.ArgumentTypeError(f"not a GUID: {value}") from exc


def plan_upload(src: Path) -> list[str]:
    """Verify the local landing zone against manifest.json and return relative paths in upload order."""
    manifest_path = src / "manifest.json"
    if not manifest_path.is_file():
        raise SystemExit(f"manifest.json missing in {src} – run generate_plm_testdata.py first")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("dataOrigin") != "SYNTHETIC":
        raise SystemExit("refusing upload: manifest is not marked dataOrigin=SYNTHETIC")

    files: dict[str, str] = manifest["files"]
    for rel, digest in files.items():
        path = src / rel
        if not path.is_file():
            raise SystemExit(f"missing file listed in manifest: {rel}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise SystemExit(f"checksum mismatch (file changed after generation): {rel}")
    on_disk = {p.relative_to(src).as_posix() for p in (src / "LandingZone").rglob("*") if p.is_file()}
    extra = on_disk - set(files)
    if extra:
        raise SystemExit(f"files not in manifest: {sorted(extra)}")

    order = [r for r in files if r == "LandingZone/_partnerEvents.json"]
    tables = sorted({r.rsplit("/", 1)[0] for r in files if r.endswith("/_metadata.json")})
    for tdir in tables:
        order.append(f"{tdir}/_metadata.json")
        data = sorted(r for r in files if r.startswith(tdir + "/") and DATA_FILE.match(r.rsplit("/", 1)[1]))
        seq = [int(r.rsplit("/", 1)[1][:20]) for r in data]
        if seq != list(range(1, len(seq) + 1)):
            raise SystemExit(f"data files of {tdir} are not a continuous sequence starting at 1: {seq}")
        order.extend(data)
    if sorted(order) != sorted(files):
        raise SystemExit("unexpected files in manifest (only _partnerEvents, _metadata and data files allowed)")
    return order


def execute_upload(src: Path, order: list[str], workspace_id: str, mirrored_db_id: str) -> None:
    try:
        from azure.identity import DefaultAzureCredential
        from azure.storage.filedatalake import DataLakeServiceClient
    except ImportError:
        raise SystemExit("pip install azure-identity azure-storage-file-datalake")

    service = DataLakeServiceClient(ONELAKE_DFS, credential=DefaultAzureCredential())
    fs = service.get_file_system_client(workspace_id)
    for rel in order:
        remote = f"{mirrored_db_id}/Files/{rel}"
        client = fs.get_file_client(remote)
        if client.exists():
            print(f"SKIP (exists, never overwritten): {remote}")
            continue
        client.upload_data((src / rel).read_bytes(), overwrite=False)
        print(f"UPLOADED {remote}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Upload SYNTHETIC PLM landing zone to OneLake (dry run by default).")
    ap.add_argument("--src", type=Path, default=Path(__file__).parent / "landing_zone_out")
    ap.add_argument("--workspace-id", type=_guid, required=True)
    ap.add_argument("--mirrored-db-id", type=_guid, required=True,
                    help="item ID of the open mirrored database (landing zone URL on its Home page)")
    ap.add_argument("--execute", action="store_true", help="actually upload (default: dry run)")
    args = ap.parse_args()

    order = plan_upload(args.src)
    base = f"{ONELAKE_DFS}/{args.workspace_id}/{args.mirrored_db_id}/Files/"
    print(f"{'EXECUTE' if args.execute else 'DRY RUN'}: {len(order)} files -> {base}")
    for rel in order:
        print(f"  {rel}")
    if not args.execute:
        print("Dry run only – nothing uploaded. Re-run with --execute after the Fabric proof is green.")
        return 0
    execute_upload(args.src, order, args.workspace_id, args.mirrored_db_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
