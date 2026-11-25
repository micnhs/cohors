@description('Location for all resources.')
param location string
param tags object
@description('Name of the identity used by container apps and the deadline job.')
param appIdentityName string
@description('Name of the identity used by Application Gateway (Key Vault TLS access) and the cert bootstrap script.')
param gatewayIdentityName string
@description('Name of the identity that is the Entra SQL admin; used only by the SQL setup job (grants) inside the VNet.')
param sqlAdminIdentityName string

resource sqlAdminIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: sqlAdminIdentityName
  location: location
  tags: tags
}

resource appIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: appIdentityName
  location: location
  tags: tags
}

resource gatewayIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: gatewayIdentityName
  location: location
  tags: tags
}

output appIdentityId string = appIdentity.id
output appIdentityName string = appIdentity.name
output appIdentityPrincipalId string = appIdentity.properties.principalId
output appIdentityClientId string = appIdentity.properties.clientId
output gatewayIdentityId string = gatewayIdentity.id
output gatewayIdentityPrincipalId string = gatewayIdentity.properties.principalId
output sqlAdminIdentityId string = sqlAdminIdentity.id
output sqlAdminIdentityName string = sqlAdminIdentity.name
output sqlAdminIdentityPrincipalId string = sqlAdminIdentity.properties.principalId
output sqlAdminIdentityClientId string = sqlAdminIdentity.properties.clientId
