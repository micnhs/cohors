// Pilot bootstrap: creates a self-signed TLS certificate in Key Vault for the App Gateway HTTPS listener
// (only if no certificate exists yet). Replace by a CA-issued certificate (same secret name) before go-live;
// App Gateway uses the versionless secret id and picks up the new version automatically.
param location string
param tags object
param name string
param identityId string
param keyVaultName string
param certificateName string
param commonName string
@description('Changes on every deployment so the script re-checks the certificate (idempotent).')
param forceUpdateTag string = utcNow()

resource script 'Microsoft.Resources/deploymentScripts@2023-08-01' = {
  name: name
  location: location
  tags: tags
  kind: 'AzureCLI'
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identityId}': {}
    }
  }
  properties: {
    azCliVersion: '2.63.0'
    forceUpdateTag: forceUpdateTag
    retentionInterval: 'PT1H'
    cleanupPreference: 'OnSuccess'
    timeout: 'PT20M'
    environmentVariables: [
      {
        name: 'KV_NAME'
        value: keyVaultName
      }
      {
        name: 'CERT_NAME'
        value: certificateName
      }
      {
        name: 'CN'
        value: commonName
      }
    ]
    scriptContent: '''
set -e
if az keyvault certificate show --vault-name "$KV_NAME" -n "$CERT_NAME" >/dev/null 2>&1; then
  echo "Certificate $CERT_NAME already exists - keeping it."
else
  az keyvault certificate get-default-policy > policy.json
  jq --arg cn "CN=$CN" --arg dns "$CN" \
    '.x509CertificateProperties.subject=$cn | .x509CertificateProperties.subjectAlternativeNames={"dnsNames":[$dns]} | .x509CertificateProperties.validityInMonths=12' \
    policy.json > cert-policy.json
  # RBAC propagation for the freshly assigned role can take a few minutes -> retry.
  for i in $(seq 1 12); do
    if az keyvault certificate create --vault-name "$KV_NAME" -n "$CERT_NAME" -p @cert-policy.json; then break; fi
    echo "retry $i ..."; sleep 30
  done
fi
SECRET_ID=$(az keyvault certificate show --vault-name "$KV_NAME" -n "$CERT_NAME" --query sid -o tsv)
echo "{\"secretId\": \"$SECRET_ID\"}" > "$AZ_SCRIPTS_OUTPUT_PATH"
'''
  }
}

output secretId string = script.properties.outputs.secretId
