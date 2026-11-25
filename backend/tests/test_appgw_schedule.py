"""User request (24.11.2026): start the Application Gateway again every working-day morning at 06:00.

An environment automation outside this repository can stop the gateway at night; the IaC schedule only starts it
(Mon-Fri 06:00 Europe/Berlin), never stops it, and its system-assigned identity holds a narrow custom role on the
gateway and the resources ARM checks on start - no Contributor/Owner anywhere.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INFRA = ROOT / "infra"
SCHEDULE = INFRA / "modules" / "appgw-schedule.bicep"
STOP = re.compile(r"applicationGateways/\S*/stop|/stop\?|application-gateway stop", re.I)


def test_starts_on_working_days_at_six_only_if_stopped():
    text = SCHEDULE.read_text(encoding="utf-8")
    defaults = dict(re.findall(r"(?m)^param (\w+) \w+ = '?([^'\n]*?)'?$", text))
    assert defaults["timeZone"] == "W. Europe Standard Time" and defaults["startHour"] == "6"
    assert defaults["scheduleStartTime"] < "2026-11-24"
    assert re.findall(r"frequency: '(\w+)'", text) == ["Week"]
    assert "startTime: scheduleStartTime" in text
    assert "var workingDays = [ 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday' ]" in text
    assert "weekDays: workingDays" in text and "hours: [ startHour ]" in text
    start = re.search(r"Start_if_stopped: \{.*?else:", text, re.S).group(0)
    assert "{ equals: [ stateExpr, 'Stopped' ] }" in start and "/start?api-version=" in start
    assert "type: 'SystemAssigned'" in text


def test_nothing_deployable_stops_the_gateway():
    files = [f for f in INFRA.rglob("*") if f.is_file() and f.suffix in {".bicep", ".json", ".ps1", ".sh", ".py"}]
    assert [f.name for f in files if STOP.search(f.read_text(encoding="utf-8", errors="ignore"))] == []


def test_least_privilege_custom_role():
    text = SCHEDULE.read_text(encoding="utf-8")
    actions = re.findall(r"'(Microsoft\.[\w./]+)'", re.search(r"actions: \[(.*?)\]", text, re.S).group(1))
    assert "Microsoft.Network/applicationGateways/start/action" in actions
    assert not [a for a in actions if a.endswith(("/write", "/delete", "/stop/action")) or "*" in a]
    assert "assignableScopes: [ resourceGroup().id ]" in text
    scopes = re.findall(r"scope: (\w+)\s+properties: \{\s*roleDefinitionId: roleId", text)
    assert sorted(scopes) == ["appGateway", "gatewayIdentity", "publicIp", "subnet", "wafPolicy"]
    # no built-in role ids (Contributor, Owner, Network Contributor) and no subscription/resource-group scope
    assert "subscriptionResourceId('Microsoft.Authorization/roleDefinitions'" not in text
    assert "scope: resourceGroup()" not in text


def test_wired_into_main_behind_a_switch():
    main = (INFRA / "main.bicep").read_text(encoding="utf-8")
    assert re.search(r"(?m)^param enableAppGatewaySchedule bool = true", main)
    assert "module appGatewaySchedule 'modules/appgw-schedule.bicep' = if (enableAppGatewaySchedule)" in main
    params = (INFRA / "main.parameters.json").read_text(encoding="utf-8")
    assert '"enableAppGatewaySchedule": { "value": "${ENABLE_APPGW_SCHEDULE=true}" }' in params
