#!/usr/bin/env pwsh
# azd preprovision hook: creates/updates the Entra ID app registration of the PMS web app.
#  - App roles from entra-app-roles.json: MedicalReviewer, RAReviewer, PRRC, Auditor, QA, Admin
#  - Exposed API scope api://<clientId>/access_as_user (backend validates JWT, audience api://<clientId>)
#  - SPA platform (MSAL.js, auth code + PKCE); redirect URI of App Gateway is added in postprovision
#  - Optionally assigns the deploying user the roles Admin + PRRC (ENTRA_ASSIGN_DEPLOYER_ROLES=true)
# Result -> azd env: ENTRA_CLIENT_ID, ENTRA_API_SCOPE, ENTRA_APP_OBJECT_ID
# Skip with: azd env set ENTRA_SKIP true   (backend/frontend then run in AUTH_MODE=demo)
$ErrorActionPreference = 'Stop'

# App Gateway TLS certificate and gateway machine-to-machine secrets (independent of Entra)
& (Join-Path $PSScriptRoot 'appgw-cert.ps1')
& (Join-Path $PSScriptRoot 'gateway-secrets.ps1')
if ($env:ENTRA_SKIP -eq 'true') { Write-Host 'ENTRA_SKIP=true -> Entra app registration skipped (AUTH_MODE=demo).'; exit 0 }

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$displayName = if ($env:ENTRA_APP_NAME) { $env:ENTRA_APP_NAME } else { "pms-pilot-$($env:AZURE_ENV_NAME)" }
$scopeId = '7d4c3f0a-6a1e-4c8e-9a51-1b2f3c4d5e60'
$graph = 'https://graph.microsoft.com/v1.0'

function Invoke-Graph([string]$method, [string]$uri, $body) {
  if ($null -ne $body) {
    $tmp = New-TemporaryFile
    ($body | ConvertTo-Json -Depth 20) | Set-Content -Path $tmp -Encoding utf8
    try { az rest --method $method --uri $uri --headers 'Content-Type=application/json' --body "@$tmp" --only-show-errors | Out-String }
    finally { Remove-Item $tmp -Force }
  } else {
    az rest --method $method --uri $uri --only-show-errors | Out-String
  }
}

Write-Host "Entra app registration '$displayName' ..."
$appId = az ad app list --display-name $displayName --query '[0].appId' -o tsv
if (-not $appId) {
  $appId = az ad app create --display-name $displayName --sign-in-audience AzureADMyOrg `
    --app-roles "@$scriptDir/entra-app-roles.json" --query appId -o tsv
  Write-Host "  created appId=$appId"
} else {
  az ad app update --id $appId --app-roles "@$scriptDir/entra-app-roles.json" --only-show-errors | Out-Null
  Write-Host "  exists appId=$appId (roles updated)"
}
$objectId = az ad app show --id $appId --query id -o tsv

# identifier URI + delegated scope + v2 tokens
$app = Invoke-Graph GET "$graph/applications/$objectId" $null | ConvertFrom-Json
$hasScope = @($app.api.oauth2PermissionScopes | Where-Object { $_.value -eq 'access_as_user' }).Count -gt 0
$apiBody = @{
  identifierUris = @("api://$appId")
  api = @{
    requestedAccessTokenVersion = 2
  }
}
if (-not $hasScope) {
  $apiBody.api.oauth2PermissionScopes = @(@{
    id = $scopeId; value = 'access_as_user'; type = 'User'; isEnabled = $true
    adminConsentDisplayName = 'Access PMS pilot API'; adminConsentDescription = 'Allows the PMS web app to call the PMS API on behalf of the signed-in user.'
    userConsentDisplayName = 'Access PMS pilot API'; userConsentDescription = 'Allows the PMS web app to call the PMS API on your behalf.'
  })
}
Invoke-Graph PATCH "$graph/applications/$objectId" $apiBody | Out-Null

# SPA platform (local dev redirect; App Gateway URL is added in postprovision) + emit roles claim
$spaUris = @('http://localhost:5173/', 'http://localhost:8080/') + @($app.spa.redirectUris) | Where-Object { $_ } | Select-Object -Unique
Invoke-Graph PATCH "$graph/applications/$objectId" @{ spa = @{ redirectUris = @($spaUris) } } | Out-Null

# service principal (enterprise app) – needed for role assignments
$spId = az ad sp list --filter "appId eq '$appId'" --query '[0].id' -o tsv
if (-not $spId) { $spId = az ad sp create --id $appId --query id -o tsv }

# pre-authorize the SPA (same app) for its own scope -> no consent prompt
$preAuth = @{ api = @{ preAuthorizedApplications = @(@{ appId = $appId; delegatedPermissionIds = @($scopeId) }) } }
try { Invoke-Graph PATCH "$graph/applications/$objectId" $preAuth | Out-Null } catch { Write-Warning "pre-authorization skipped: $_" }

# assign deployer roles (Admin + PRRC) for the demo
if ($env:ENTRA_ASSIGN_DEPLOYER_ROLES -ne 'false') {
  $userId = az ad signed-in-user show --query id -o tsv 2>$null
  if ($userId) {
    $existing = (Invoke-Graph GET "$graph/servicePrincipals/$spId/appRoleAssignedTo" $null | ConvertFrom-Json).value |
      Where-Object { $_.principalId -eq $userId } | ForEach-Object { $_.appRoleId }
    foreach ($roleId in @('5b1d7c1e-3c55-4f0e-9a0e-0c1a7d2e1005', '5b1d7c1e-3c55-4f0e-9a0e-0c1a7d2e1003')) {
      if ($existing -notcontains $roleId) {
        Invoke-Graph POST "$graph/servicePrincipals/$spId/appRoleAssignedTo" @{ principalId = $userId; resourceId = $spId; appRoleId = $roleId } | Out-Null
      }
    }
    Write-Host '  deployer assigned roles Admin + PRRC'
  }
}

azd env set ENTRA_CLIENT_ID $appId | Out-Null
azd env set ENTRA_APP_OBJECT_ID $objectId | Out-Null
azd env set ENTRA_API_SCOPE "api://$appId/access_as_user" | Out-Null
Write-Host "ENTRA_CLIENT_ID=$appId"
