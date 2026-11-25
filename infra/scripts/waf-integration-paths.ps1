<#
.SYNOPSIS
  Closes or reopens the public paths /gateway*, /sim* and /api/integration* at the Application Gateway WAF.

.DESCRIPTION
  Adds or removes the custom rule BlockPublicIntegrationPaths on the WAF policy (GET, change customRules only, PUT).
  The rule definition is read from the compiled infra/modules/appgw.bicep (variable blockIntegrationRule), i.e. the
  same rule that `azd provision` deploys with BLOCK_PUBLIC_INTEGRATION_PATHS=true. Other custom rules are kept.
  Backend <-> EUDAMED gateway traffic stays inside the Container Apps environment and does not pass the WAF.

  Keep the azd env in sync, otherwise the next `azd provision` reverts the change:
    azd env set BLOCK_PUBLIC_INTEGRATION_PATHS true    # after -Action Close
    azd env set BLOCK_PUBLIC_INTEGRATION_PATHS false   # after -Action Open

.EXAMPLE
  ./infra/scripts/waf-integration-paths.ps1 -ResourceGroup <rg> -PolicyName <waf-policy> -Action Status
  ./infra/scripts/waf-integration-paths.ps1 -ResourceGroup <rg> -PolicyName <waf-policy> -Action Close -WhatIf
  ./infra/scripts/waf-integration-paths.ps1 -ResourceGroup <rg> -PolicyName <waf-policy> -Action Close
  ./infra/scripts/waf-integration-paths.ps1 -ResourceGroup <rg> -PolicyName <waf-policy> -Action Open
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
  [Parameter(Mandatory = $true)][string]$ResourceGroup,
  [Parameter(Mandatory = $true)][string]$PolicyName,
  [ValidateSet('Status', 'Close', 'Open')][string]$Action = 'Status'
)
$ErrorActionPreference = 'Stop'
$ruleName = 'BlockPublicIntegrationPaths'
$apiVersion = '2024-05-01'

$subscription = az account show --query id -o tsv
if ($LASTEXITCODE -ne 0) { throw 'az login required' }
$uri = "https://management.azure.com/subscriptions/$subscription/resourceGroups/$ResourceGroup/providers/Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies/${PolicyName}?api-version=$apiVersion"

$policy = az rest --method get --uri $uri | ConvertFrom-Json -Depth 64
if ($LASTEXITCODE -ne 0) { throw "WAF policy $PolicyName not readable" }
$rules = @($policy.properties.customRules)
$present = [bool]($rules | Where-Object { $_.name -eq $ruleName })
Write-Host "WAF policy $PolicyName mode=$($policy.properties.policySettings.mode) provisioningState=$($policy.properties.provisioningState)"
Write-Host "custom rules: $((@($rules | ForEach-Object { "$($_.name)(prio $($_.priority), $($_.state))" }) -join ', '))"
Write-Host "$ruleName present: $present"
if ($Action -eq 'Status') { return }

if ($Action -eq 'Close') {
  if ($present) { Write-Host 'Already closed, nothing to do.'; return }
  $bicep = Join-Path $PSScriptRoot '..\modules\appgw.bicep'
  $compiled = az bicep build -f $bicep --stdout | ConvertFrom-Json -Depth 64
  if ($LASTEXITCODE -ne 0) { throw 'az bicep build failed' }
  $rule = @($compiled.variables.blockIntegrationRule)[0]
  if (-not $rule -or $rule.name -ne $ruleName) { throw "rule $ruleName not found in appgw.bicep" }
  if ($rules | Where-Object { $_.priority -eq $rule.priority }) { throw "priority $($rule.priority) already used" }
  $newRules = @($rule) + $rules
} else {
  if (-not $present) { Write-Host 'Already open, nothing to do.'; return }
  $newRules = @($rules | Where-Object { $_.name -ne $ruleName })
}

foreach ($readOnly in 'provisioningState', 'resourceState', 'applicationGateways', 'httpListeners', 'pathBasedRules') {
  $policy.properties.PSObject.Properties.Remove($readOnly)
}
$policy.properties.customRules = @($newRules)
$body = [ordered]@{ location = $policy.location; tags = $policy.tags; properties = $policy.properties }
$json = $body | ConvertTo-Json -Depth 64
Write-Host "new custom rules: $((@($newRules | ForEach-Object { $_.name }) -join ', '))"
Write-Verbose (ConvertTo-Json -InputObject @($newRules) -Depth 16)

if ($PSCmdlet.ShouldProcess($PolicyName, "$Action public integration paths (PUT customRules)")) {
  $tmp = New-TemporaryFile
  try {
    Set-Content -LiteralPath $tmp -Value $json -Encoding utf8
    az rest --method put --uri $uri --body "@$tmp" --headers 'Content-Type=application/json' --query 'properties.provisioningState' -o tsv
    if ($LASTEXITCODE -ne 0) { throw 'PUT failed' }
  } finally {
    Remove-Item -LiteralPath $tmp -ErrorAction SilentlyContinue
  }
  $value = if ($Action -eq 'Close') { 'true' } else { 'false' }
  Write-Host "Done. Keep azd in sync: azd env set BLOCK_PUBLIC_INTEGRATION_PATHS $value"
}
