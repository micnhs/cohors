#!/usr/bin/env pwsh
# preprovision (called from entra-app.ps1): machine-to-machine secrets between backend and EUDAMED gateway.
#   GATEWAY_API_KEY     X-API-Key of the gateway routes /gateway/* and /sim/as4/* (backend -> gateway; in SIMULATOR mode
#                       also gateway <-> simulator)
#   GATEWAY_ACK_SECRET  HMAC-SHA256 key of the signed gateway callbacks to /api/integration/eudamed/ack
# Generated once (32 random bytes, hex) into the azd env (.azure is gitignored); main.bicep stores them as Container Apps
# secrets of backend and gateway only. Existing values are kept. Rotation: azd env set <NAME> <value, at least 32 chars>,
# azd provision, then restart the active revisions of backend and gateway (changed secrets do not reach running revisions).
$ErrorActionPreference = 'Stop'
$vals = @{}
foreach ($line in (azd env get-values)) { if ($line -match '^([A-Za-z_][A-Za-z0-9_]*)="?(.*?)"?$') { $vals[$Matches[1]] = $Matches[2] } }
foreach ($name in 'GATEWAY_API_KEY', 'GATEWAY_ACK_SECRET') {
  if ($vals[$name]) { Write-Host "Gateway: $name already set."; continue }
  $value = [Convert]::ToHexString([System.Security.Cryptography.RandomNumberGenerator]::GetBytes(32)).ToLowerInvariant()
  azd env set $name $value | Out-Null
  if ($LASTEXITCODE) { throw "azd env set $name failed" }
  Write-Host "Gateway: $name generated (32 random bytes, hex)."
}
