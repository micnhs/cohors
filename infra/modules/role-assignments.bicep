// Central RBAC for all managed identities (no secrets/keys in code).
param appIdentityPrincipalId string
param gatewayIdentityPrincipalId string
param sqlServerPrincipalId string
param searchPrincipalId string
param aiProjectPrincipalId string
@description('Deploying user / CI principal (azd: AZURE_PRINCIPAL_ID). Empty = skip.')
param deployerPrincipalId string = ''
@allowed([
  'User'
  'ServicePrincipal'
  'Group'
])
param deployerPrincipalType string = 'User'

param registryName string
param storageAccountName string
param keyVaultName string
param aiAccountName string
param searchServiceName string
param applicationInsightsName string

var roles = {
  acrPull: '7f951dda-4ed3-4680-a7ca-43fe172d538d'
  acrPush: '8311e382-0749-4cb8-b61a-304f252e45ec'
  storageBlobDataContributor: 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
  storageBlobDataReader: '2a2b9908-6ea1-4ae2-8e65-a410df84e7d1'
  keyVaultSecretsUser: '4633458b-17de-408a-b874-0445c86b69e6'
  keyVaultCertificatesOfficer: 'a4417e6f-fecd-4de8-b567-7b0420556985'
  keyVaultAdministrator: '00482a5a-887f-4fb3-b363-3b7fe8e74483'
  cognitiveServicesUser: 'a97b65f3-24c7-4388-baec-2e87135dc908'
  cognitiveServicesOpenAIUser: '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'
  azureAIUser: '53ca6127-db72-4b80-b1b0-d745d6d5456d'
  searchIndexDataContributor: '8ebe5a00-799e-43f5-93ac-243d3dce84a7'
  searchIndexDataReader: '1407120a-92aa-4202-b7e9-c0e197c71c8f'
  searchServiceContributor: '7ca78c08-252a-4471-8644-bb5ff32d4ba0'
  monitoringMetricsPublisher: '3913510d-42f4-4e42-8a64-420c390055eb'
}

resource acr 'Microsoft.ContainerRegistry/registries@2023-07-01' existing = {
  name: registryName
}
resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' existing = {
  name: storageAccountName
}
resource kv 'Microsoft.KeyVault/vaults@2023-07-01' existing = {
  name: keyVaultName
}
resource ai 'Microsoft.CognitiveServices/accounts@2025-06-01' existing = {
  name: aiAccountName
}
resource search 'Microsoft.Search/searchServices@2025-05-01' existing = {
  name: searchServiceName
}
resource appi 'Microsoft.Insights/components@2020-02-02' existing = {
  name: applicationInsightsName
}

// ---------- App identity (backend, eudamed-gateway, frontend, deadline job) ----------
resource appAcrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(acr.id, appIdentityPrincipalId, roles.acrPull)
  scope: acr
  properties: {
    principalId: appIdentityPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.acrPull)
  }
}
resource appBlob 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, appIdentityPrincipalId, roles.storageBlobDataContributor)
  scope: storage
  properties: {
    principalId: appIdentityPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataContributor)
  }
}
resource appKv 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(kv.id, appIdentityPrincipalId, roles.keyVaultSecretsUser)
  scope: kv
  properties: {
    principalId: appIdentityPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.keyVaultSecretsUser)
  }
}
resource appAiUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(ai.id, appIdentityPrincipalId, roles.azureAIUser)
  scope: ai
  properties: {
    principalId: appIdentityPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.azureAIUser)
  }
}
resource appCogUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(ai.id, appIdentityPrincipalId, roles.cognitiveServicesUser)
  scope: ai
  properties: {
    principalId: appIdentityPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.cognitiveServicesUser)
  }
}
resource appOpenAi 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(ai.id, appIdentityPrincipalId, roles.cognitiveServicesOpenAIUser)
  scope: ai
  properties: {
    principalId: appIdentityPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.cognitiveServicesOpenAIUser)
  }
}
resource appSearch 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(search.id, appIdentityPrincipalId, roles.searchIndexDataContributor)
  scope: search
  properties: {
    principalId: appIdentityPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.searchIndexDataContributor)
  }
}
resource appMetrics 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(appi.id, appIdentityPrincipalId, roles.monitoringMetricsPublisher)
  scope: appi
  properties: {
    principalId: appIdentityPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.monitoringMetricsPublisher)
  }
}

// ---------- App Gateway identity (TLS cert from Key Vault + bootstrap script) ----------
resource gwKvSecrets 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(kv.id, gatewayIdentityPrincipalId, roles.keyVaultSecretsUser)
  scope: kv
  properties: {
    principalId: gatewayIdentityPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.keyVaultSecretsUser)
  }
}
resource gwKvCerts 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(kv.id, gatewayIdentityPrincipalId, roles.keyVaultCertificatesOfficer)
  scope: kv
  properties: {
    principalId: gatewayIdentityPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.keyVaultCertificatesOfficer)
  }
}

// ---------- Azure SQL server identity -> ledger digest storage ----------
resource sqlDigestBlob 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, sqlServerPrincipalId, roles.storageBlobDataContributor)
  scope: storage
  properties: {
    principalId: sqlServerPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataContributor)
  }
}

// ---------- AI Search identity -> embeddings / knowledge base LLM + blob knowledge sources ----------
resource searchOpenAi 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(ai.id, searchPrincipalId, roles.cognitiveServicesOpenAIUser)
  scope: ai
  properties: {
    principalId: searchPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.cognitiveServicesOpenAIUser)
  }
}
resource searchBlob 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, searchPrincipalId, roles.storageBlobDataReader)
  scope: storage
  properties: {
    principalId: searchPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataReader)
  }
}

// ---------- Foundry project identity -> AI Search (agents' Foundry IQ / AI Search tool) ----------
resource projectSearchReader 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(search.id, aiProjectPrincipalId, roles.searchIndexDataReader)
  scope: search
  properties: {
    principalId: aiProjectPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.searchIndexDataReader)
  }
}
resource projectSearchContributor 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(search.id, aiProjectPrincipalId, roles.searchServiceContributor)
  scope: search
  properties: {
    principalId: aiProjectPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.searchServiceContributor)
  }
}
resource projectBlob 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, aiProjectPrincipalId, roles.storageBlobDataReader)
  scope: storage
  properties: {
    principalId: aiProjectPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataReader)
  }
}

// ---------- Deployer (post-provision scripts: CU analyzers, search indexes, agents, KV) ----------
var deployerRoles = [
  {
    scope: 'ai'
    role: roles.cognitiveServicesUser
  }
  {
    scope: 'ai'
    role: roles.azureAIUser
  }
  {
    scope: 'ai'
    role: roles.cognitiveServicesOpenAIUser
  }
  {
    scope: 'search'
    role: roles.searchServiceContributor
  }
  {
    scope: 'search'
    role: roles.searchIndexDataContributor
  }
  {
    scope: 'storage'
    role: roles.storageBlobDataContributor
  }
  {
    scope: 'kv'
    role: roles.keyVaultAdministrator
  }
  {
    scope: 'acr'
    role: roles.acrPush
  }
]

resource deployerAi 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for r in filter(deployerRoles, x => x.scope == 'ai'): if (!empty(deployerPrincipalId)) {
    name: guid(ai.id, deployerPrincipalId, r.role)
    scope: ai
    properties: {
      principalId: deployerPrincipalId
      principalType: deployerPrincipalType
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', r.role)
    }
  }
]
resource deployerSearch 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for r in filter(deployerRoles, x => x.scope == 'search'): if (!empty(deployerPrincipalId)) {
    name: guid(search.id, deployerPrincipalId, r.role)
    scope: search
    properties: {
      principalId: deployerPrincipalId
      principalType: deployerPrincipalType
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', r.role)
    }
  }
]
resource deployerStorage 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for r in filter(deployerRoles, x => x.scope == 'storage'): if (!empty(deployerPrincipalId)) {
    name: guid(storage.id, deployerPrincipalId, r.role)
    scope: storage
    properties: {
      principalId: deployerPrincipalId
      principalType: deployerPrincipalType
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', r.role)
    }
  }
]
resource deployerKv 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for r in filter(deployerRoles, x => x.scope == 'kv'): if (!empty(deployerPrincipalId)) {
    name: guid(kv.id, deployerPrincipalId, r.role)
    scope: kv
    properties: {
      principalId: deployerPrincipalId
      principalType: deployerPrincipalType
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', r.role)
    }
  }
]
resource deployerAcr 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for r in filter(deployerRoles, x => x.scope == 'acr'): if (!empty(deployerPrincipalId)) {
    name: guid(acr.id, deployerPrincipalId, r.role)
    scope: acr
    properties: {
      principalId: deployerPrincipalId
      principalType: deployerPrincipalType
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', r.role)
    }
  }
]
