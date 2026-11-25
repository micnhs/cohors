#!/usr/bin/env pwsh
# azd postprovision hook
#  1. SPA redirect URI (App Gateway URL) on the Entra app registration
#  2. Azure SQL: contained user for the app managed identity + ledger permissions (go-sqlcmd, Entra auth)
#  3. Content Understanding defaults + analyzers pms_clinical_letter / pms_hospital_report
#  4. AI Search indexes + Foundry IQ knowledge sources / knowledge bases
# Each step can be skipped: SKIP_SQL_GRANT / SKIP_CU / SKIP_SEARCH = true
# Content Understanding is optional (scans/images): ENABLE_CONTENT_UNDERSTANDING=false -> output CU_ENABLED=false skips step 3.
$ErrorActionPreference = 'Stop'
$root = Resolve-Path (Join-Path $PSScriptRoot '..\..')

# Load azd env values (outputs) into the process environment
foreach ($line in (azd env get-values)) {
  if ($line -match '^([A-Za-z_][A-Za-z0-9_]*)="?(.*?)"?$') { Set-Item -Path "env:$($Matches[1])" -Value $Matches[2] }
}
if ($env:CU_ENABLED -eq 'false') { $env:SKIP_CU = 'true'; Write-Host 'Content Understanding disabled (CU_ENABLED=false) – skipping analyzer setup.' }

# ---- 1. Redirect URI ----
if ($env:ENTRA_APP_OBJECT_ID -and $env:APP_URL) {
  Write-Host "Entra: adding SPA redirect URI $($env:APP_URL)/"
  $app = az rest --method GET --uri "https://graph.microsoft.com/v1.0/applications/$($env:ENTRA_APP_OBJECT_ID)" | ConvertFrom-Json
  $uris = @(@($app.spa.redirectUris) + "$($env:APP_URL)/" | Where-Object { $_ } | Select-Object -Unique)
  $tmp = New-TemporaryFile
  (@{ spa = @{ redirectUris = $uris } } | ConvertTo-Json -Depth 5) | Set-Content $tmp -Encoding utf8
  az rest --method PATCH --uri "https://graph.microsoft.com/v1.0/applications/$($env:ENTRA_APP_OBJECT_ID)" --headers 'Content-Type=application/json' --body "@$tmp" --only-show-errors | Out-Null
  Remove-Item $tmp -Force
}

# ---- 2. SQL users / permissions ----
# Private SQL (default, policy-enforced): grants run inside the VNet via the SQL setup job in the backend postdeploy hook.
if ($env:AZURE_SQL_PUBLIC_ACCESS -ne 'true' -and $env:SKIP_SQL_GRANT -ne 'true') {
  Write-Host 'SQL: private endpoint only – grants are applied by the SQL setup job (backend postdeploy).'
  $env:SKIP_SQL_GRANT = 'true'
}
if ($env:SKIP_SQL_GRANT -ne 'true') {
  if (-not (Get-Command sqlcmd -ErrorAction SilentlyContinue)) {
    Write-Warning 'sqlcmd (go-sqlcmd) not found – install via "winget install sqlcmd" and re-run "azd hooks run postprovision". Skipping SQL grants.'
  } else {
    $myIp = (Invoke-RestMethod -Uri 'https://api.ipify.org')
    $rule = 'azd-postprovision-client'
    Write-Host "SQL: temporary firewall rule for $myIp"
    az sql server firewall-rule create -g $env:AZURE_RESOURCE_GROUP -s $env:AZURE_SQL_SERVER_NAME -n $rule --start-ip-address $myIp --end-ip-address $myIp --only-show-errors | Out-Null
    try {
      Start-Sleep -Seconds 15
      sqlcmd -S "tcp:$($env:AZURE_SQL_SERVER_FQDN),1433" -d $env:AZURE_SQL_DATABASE --authentication-method ActiveDirectoryDefault `
        -v "APP_IDENTITY_NAME=$($env:AZURE_APP_IDENTITY_NAME)" "APP_IDENTITY_SID=0x$((([guid]$env:AZURE_APP_IDENTITY_CLIENT_ID).ToByteArray() | ForEach-Object { $_.ToString('X2') }) -join '')" -i (Join-Path $PSScriptRoot 'sql-grant.sql') -b
      if ($LASTEXITCODE -ne 0) { throw "sqlcmd failed ($LASTEXITCODE)" }
      Write-Host 'SQL: permissions granted'
    } finally {
      az sql server firewall-rule delete -g $env:AZURE_RESOURCE_GROUP -s $env:AZURE_SQL_SERVER_NAME -n $rule --only-show-errors | Out-Null
    }
  }
}

# ---- 3./4. Python setup scripts (Content Understanding, AI Search / Foundry IQ) ----
if ($env:SKIP_CU -ne 'true' -or $env:SKIP_SEARCH -ne 'true') {
  $py = (Get-Command python -ErrorAction SilentlyContinue) ?? (Get-Command python3 -ErrorAction SilentlyContinue)
  if (-not $py) {
    Write-Warning 'python not found – skipping Content Understanding and AI Search setup.'
  } else {
    $venv = Join-Path $root '.venv-infra'
    if (-not (Test-Path $venv)) { & $py.Source -m venv $venv }
    $vpy = if ($IsWindows -or $env:OS -eq 'Windows_NT') { Join-Path $venv 'Scripts\python.exe' } else { Join-Path $venv 'bin/python' }
    & $vpy -m pip install -q -r (Join-Path $PSScriptRoot 'requirements.txt')
    if ($env:SKIP_CU -ne 'true') { & $vpy (Join-Path $PSScriptRoot 'setup_content_understanding.py'); if ($LASTEXITCODE -ne 0) { throw 'Content Understanding setup failed' } }
    if ($env:SKIP_SEARCH -ne 'true') { & $vpy (Join-Path $PSScriptRoot 'setup_search.py'); if ($LASTEXITCODE -ne 0) { throw 'AI Search setup failed' } }
  }
}

Write-Host ''
Write-Host "PMS pilot provisioned. App URL: $($env:APP_URL)"
Write-Host 'Next: azd deploy (if not run by azd up), then Fabric setup: see fabric/README.md'
