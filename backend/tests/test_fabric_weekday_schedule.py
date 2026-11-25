"""Operating decision "Fabric on working days" (user, 23.11.2026): the F2 capacity runs Monday to Friday and is paused
over the weekend (suspend Friday 20:00 Europe/Berlin); the pilot is only used on working days. The resume runs every
working day at 06:00 (idempotent: only if Paused), because an environment automation outside this repository may also
suspend the capacity at night.

Only the IaC schedule may suspend the capacity: no backend job or Fabric script that pauses it, and no other identity
with rights on the capacity. The default is the weekend pause; a nightly pause (Mon-Fri 20:00 - 06:00, prepared because
the VNet gateway's 4 CU exceed F2) is only active with FABRIC_PAUSE_MODE=nightly. After the resume the schedule restarts the replication
(startMirroring) once the capacity is Active. Deadlines never depend on Fabric (SQL fallback, test_fabric_consistency).
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INFRA = ROOT / "infra"
SCHEDULE = INFRA / "modules" / "fabric-schedule.bicep"

# the ARM / CLI suspend operation of a Fabric capacity
SUSPEND = re.compile(r"capacities/\S*/suspend|/suspend\?|fabric capacity suspend", re.I)
SUFFIXES = {".bicep", ".json", ".yaml", ".yml", ".py", ".ps1", ".sh", ".sql"}


def _deployable() -> list[Path]:
    roots = [INFRA, ROOT / "backend" / "app", ROOT / "fabric" / "scripts"]
    files = [f for r in roots for f in r.rglob("*") if f.is_file() and f.suffix in SUFFIXES and "__pycache__" not in f.parts]
    return sorted([*files, ROOT / "azure.yaml"])


def _bicep_blocks(text: str, kind: str) -> dict[str, str]:
    """Top-level declarations of one kind, each cut at its closing brace (comments of the next section excluded)."""
    blocks = {}
    for b in re.split(r"(?m)^(?=\w+ \w+ )", text):
        if b.startswith(f"{kind} "):
            end = re.search(r"(?m)^\}.*$", b)
            blocks[b.split()[1]] = b[: end.end()] if end else b
    return blocks


def test_only_the_weekend_schedule_suspends_the_capacity():
    hits = {f.relative_to(ROOT).as_posix() for f in _deployable()
            if any(SUSPEND.search(line) for line in f.read_text(encoding="utf-8", errors="ignore").splitlines())}
    assert hits == {"infra/modules/fabric-schedule.bicep"}


def test_schedule_pauses_on_weekends_only_and_restarts_the_mirroring():
    text = SCHEDULE.read_text(encoding="utf-8")
    defaults = dict(re.findall(r"(?m)^param (\w+) \w+ = '?([^'\n]*?)'?$", text))
    assert (defaults["suspendDay"], defaults["suspendHour"], defaults["resumeHour"]) == ("Friday", "20", "6")
    assert "resumeDay" not in defaults
    assert defaults["timeZone"] == "W. Europe Standard Time"
    # weekly recurrences only, each anchored by a past start: without it a deployment fires at once
    assert re.findall(r"frequency: '(\w+)'", text) == ["Week", "Week"]
    assert text.count("startTime: scheduleStartTime") == 2 and defaults["scheduleStartTime"] < "2026-11-23"
    assert "weekDays: suspendDays" in text and "weekDays: resumeDays" in text
    # weekend is the default; nightly widens only the suspend; resume runs every working day in both modes
    # (an environment automation may also suspend at night), so it must be idempotent
    assert defaults["pauseMode"] == "weekend" and "@allowed([ 'weekend', 'nightly' ])" in text
    assert "var workingDays = [ 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday' ]" in text
    assert "var suspendDays = pauseMode == 'nightly' ? workingDays : [ suspendDay ]" in text
    assert "var resumeDays = workingDays" in text
    assert "and: [ { equals: [ '@body(\\'Get_capacity\\')?[\\'properties\\']?[\\'state\\']', 'Paused' ] } ]" in text
    # startMirroring only when the replication is not already running
    assert re.search(r"Get_mirroring_status: \{\s*type: 'Http'\s*runAfter: \{ Wait_until_active: \[ 'Succeeded' \] \}", text)
    assert "/getMirroringStatus'" in text
    guard = re.search(r"Start_mirroring_if_not_running: \{.*?actions: \{\s*Start_mirroring: \{", text, re.S)
    assert guard and "runAfter: { Get_mirroring_status: [ 'Succeeded' ] }" in guard.group(0)
    for status in ("Running", "Starting", "Initializing"):
        assert f"{{ not: {{ equals: [ mirroringStatusExpr, '{status}' ] }} }}" in guard.group(0)
    assert "/startMirroring'" in text
    # main.bicep keeps the default window and hands over the mirrored database for the restart
    main = _bicep_blocks((INFRA / "main.bicep").read_text(encoding="utf-8"), "module")["fabricSchedule"]
    assert "enableFabricCapacity && enableFabricSchedule" in main.splitlines()[0]
    assert not re.search(r"(suspend|resume)(Day|Hour)|timeZone|scheduleStartTime", main)
    assert "fabricMirroredDatabaseId: fabricMirroredDatabaseId" in main
    assert "pauseMode: fabricPauseMode" in main
    assert re.search(r"(?m)^param fabricPauseMode string = 'weekend'", (INFRA / "main.bicep").read_text(encoding="utf-8"))
    params = (INFRA / "main.parameters.json").read_text(encoding="utf-8")
    assert '"fabricPauseMode": { "value": "${FABRIC_PAUSE_MODE=weekend}" }' in params


def test_no_job_or_other_identity_can_pause_the_capacity():
    main = (INFRA / "main.bicep").read_text(encoding="utf-8")
    jobs = {k: v for k, v in _bicep_blocks(main, "module").items() if "modules/container-job.bicep" in v.splitlines()[0]}
    assert {"deadlineJob", "connectorJob", "sqlSetupJob", "historicalIndexSyncJob"} <= set(jobs)
    assert [name for name, block in jobs.items() if re.search(r"capacit", block, re.I)] == []
    assert "identity.outputs" not in _bicep_blocks(main, "module")["fabricCapacity"]
    # declared once without role assignments; only the schedule refers to it and grants its own identity Contributor
    bicep = {f.name: f.read_text(encoding="utf-8") for f in INFRA.rglob("*.bicep")}
    assert [n for n, t in bicep.items() if re.search(r"'Microsoft\.Fabric/capacities@[^']+' = ", t)] == ["fabric-capacity.bicep"]
    assert [n for n, t in bicep.items() if re.search(r"'Microsoft\.Fabric/capacities@[^']+' existing", t)] == [
        "fabric-schedule.bicep"]
    capacity = bicep["fabric-capacity.bicep"]
    assert "roleAssignments" not in capacity and not re.search(r"param \w*principal", capacity, re.I)
    schedule = bicep["fabric-schedule.bicep"]
    assert len(re.findall(r"'Microsoft\.Authorization/roleAssignments@", schedule)) == 1
    assert re.search(r"scope: capacity\s+properties: \{[^}]*principalId: identity\.properties\.principalId", schedule)