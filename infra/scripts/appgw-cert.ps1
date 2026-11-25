#!/usr/bin/env pwsh
# preprovision (called from entra-app.ps1): self-signed pilot TLS certificate for the App Gateway HTTPS listener.
# Key Vault has no public endpoint (organization policy) and deployment scripts need shared-key storage (also denied),
# so the certificate is generated locally and passed as PFX (azd env APP_GATEWAY_CERT_PFX / _PASSWORD, .azure is gitignored).
# Skipped when a CA certificate is configured (APP_GATEWAY_CERT_SECRET_ID) or a PFX already exists. Replace before go-live.
$ErrorActionPreference = 'Stop'
$vals = @{}
foreach ($line in (azd env get-values)) { if ($line -match '^([A-Za-z_][A-Za-z0-9_]*)="?(.*?)"?$') { $vals[$Matches[1]] = $Matches[2] } }
if ($vals['APP_GATEWAY_CERT_SECRET_ID'] -or $vals['APP_GATEWAY_CERT_PFX']) { Write-Host 'TLS: App Gateway certificate already configured.'; exit 0 }

$fqdn = if ($vals['APP_URL']) { ([uri]$vals['APP_URL']).Host } else { $null }
if (-not $fqdn -and $vals['AZURE_ENV_NAME']) {
  # resource token from an existing Key Vault (kv-pms-<token>) of a previous (partial) provision
  $kv = az keyvault list -g "rg-$($vals['AZURE_ENV_NAME'])" --query "[?starts_with(name,'kv-pms-')].name | [0]" -o tsv 2>$null
  if ($kv) { $fqdn = "pms-$($kv.Substring(7)).$($vals['AZURE_LOCATION']).cloudapp.azure.com" }
}
if (-not $fqdn) { $fqdn = 'pms-pilot.cloudapp.azure.com' }

$rsa = [System.Security.Cryptography.RSA]::Create(2048)
$req = [System.Security.Cryptography.X509Certificates.CertificateRequest]::new("CN=$fqdn", $rsa,
  [System.Security.Cryptography.HashAlgorithmName]::SHA256, [System.Security.Cryptography.RSASignaturePadding]::Pkcs1)
$san = [System.Security.Cryptography.X509Certificates.SubjectAlternativeNameBuilder]::new(); $san.AddDnsName($fqdn)
$req.CertificateExtensions.Add($san.Build())
$eku = [System.Security.Cryptography.OidCollection]::new(); [void]$eku.Add([System.Security.Cryptography.Oid]::new('1.3.6.1.5.5.7.3.1'))
$req.CertificateExtensions.Add([System.Security.Cryptography.X509Certificates.X509EnhancedKeyUsageExtension]::new($eku, $false))
$cert = $req.CreateSelfSigned([DateTimeOffset]::UtcNow.AddMinutes(-5), [DateTimeOffset]::UtcNow.AddMonths(12))
$pfxPass = [Convert]::ToBase64String([System.Security.Cryptography.RandomNumberGenerator]::GetBytes(24))
$pfx = [Convert]::ToBase64String($cert.Export([System.Security.Cryptography.X509Certificates.X509ContentType]::Pfx, $pfxPass))
azd env set APP_GATEWAY_CERT_PASSWORD $pfxPass | Out-Null
azd env set APP_GATEWAY_CERT_PFX $pfx | Out-Null
Write-Host "TLS: self-signed App Gateway certificate for $fqdn generated (valid 12 months, pilot only)."
