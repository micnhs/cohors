#!/usr/bin/env pwsh
# backend postdeploy hook:
#  1. Deadline-Watch and SQL-setup Container Apps Jobs run the backend image -> update their image.
#  2. Private SQL: run the SQL setup job (grants inside the VNet), then restart the backend revision.
$ErrorActionPreference = 'Stop'
foreach ($line in (azd env get-values)) {
  if ($line -match '^([A-Za-z_][A-Za-z0-9_]*)="?(.*?)"?$') { Set-Item -Path "env:$($Matches[1])" -Value $Matches[2] }
}
if (-not $env:SERVICE_BACKEND_IMAGE_NAME) { Write-Warning 'SERVICE_BACKEND_IMAGE_NAME not set – job image not updated.'; exit 0 }
Write-Host "Updating job $($env:DEADLINE_JOB_NAME) -> $($env:SERVICE_BACKEND_IMAGE_NAME)"
az containerapp job update -n $env:DEADLINE_JOB_NAME -g $env:AZURE_RESOURCE_GROUP --image $env:SERVICE_BACKEND_IMAGE_NAME --only-show-errors | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'job image update failed' }
foreach ($job in (($env:CONNECTOR_JOB_NAMES ?? '') -split ' ' | Where-Object { $_ })) {
  Write-Host "Updating job $job -> $($env:SERVICE_BACKEND_IMAGE_NAME)"
  az containerapp job update -n $job -g $env:AZURE_RESOURCE_GROUP --image $env:SERVICE_BACKEND_IMAGE_NAME --only-show-errors | Out-Null
  if ($LASTEXITCODE -ne 0) { throw "connector job $job image update failed" }
}

if (-not $env:SQL_SETUP_JOB_NAME) { exit 0 }
az containerapp job update -n $env:SQL_SETUP_JOB_NAME -g $env:AZURE_RESOURCE_GROUP --image $env:SERVICE_BACKEND_IMAGE_NAME --only-show-errors | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'sql setup job image update failed' }
if ($env:AZURE_SQL_PUBLIC_ACCESS -eq 'true' -or $env:SKIP_SQL_GRANT -eq 'true') { exit 0 }

Write-Host "SQL: starting setup job $($env:SQL_SETUP_JOB_NAME)"
$exec = az containerapp job start -n $env:SQL_SETUP_JOB_NAME -g $env:AZURE_RESOURCE_GROUP --only-show-errors | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or -not $exec.name) { throw 'sql setup job start failed' }
$status = ''
for ($i = 0; $i -lt 90; $i++) {
  Start-Sleep -Seconds 10
  $status = az containerapp job execution show -n $env:SQL_SETUP_JOB_NAME -g $env:AZURE_RESOURCE_GROUP --job-execution-name $exec.name --query properties.status -o tsv --only-show-errors
  if ($status -in @('Succeeded', 'Failed', 'Stopped', 'Degraded')) { break }
}
Write-Host "SQL setup job $($exec.name): $status"
if ($status -ne 'Succeeded') { throw "SQL setup job did not succeed ($status) – see Log Analytics (ContainerAppConsoleLogs_CL, job $($env:SQL_SETUP_JOB_NAME))" }

# Backend fails fast without DB permissions; restart the active revision so it picks up the grants.
$rev = az containerapp revision list -n $env:SERVICE_BACKEND_NAME -g $env:AZURE_RESOURCE_GROUP --query "[?properties.active].name | [0]" -o tsv --only-show-errors
if ($rev) { az containerapp revision restart -n $env:SERVICE_BACKEND_NAME -g $env:AZURE_RESOURCE_GROUP --revision $rev --only-show-errors | Out-Null; Write-Host "Backend revision $rev restarted" }
