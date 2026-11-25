@description('Public endpoint (an organization policy (Azure Policy, Modify) can force Disabled; access via private endpoint from the VNet).')
@allowed([
  'Enabled'
  'Disabled'
])
param publicNetworkAccess string = 'Disabled'
param location string
param tags object
param storageAccountName string
param logAnalyticsWorkspaceId string
@description('WORM retention (days) for the SQL ledger digest container. Pilot: unlocked policy; lock it before go-live (irreversible).')
param ledgerDigestRetentionDays int = 365
@description('WORM retention (days) for EUDAMED/AS4 evidence (sent/received messages).')
param evidenceRetentionDays int = 365

var containers = [
  'raw-signals' // incoming signal documents (Arztbriefe, Klinikmeldungen, Literatur-PDFs)
  'evidence' // AS4/M2M messages sent/received by the eudamed-gateway (hash goes to ledger)
  'reports' // generated report drafts/exports (MIR, MTR, PSR, PSUR)
  'knowledge' // Foundry IQ source documents (regulatory corpus, product knowledge, literature)
  'sqldbledgerdigests' // Azure SQL ledger automatic digest storage (fixed name used by SQL)
]

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageAccountName
  location: location
  tags: tags
  kind: 'StorageV2'
  sku: {
    name: 'Standard_ZRS'
  }
  properties: {
    accessTier: 'Hot'
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
    allowBlobPublicAccess: false
    // Entra ID only (managed identities); no account keys / SAS.
    allowSharedKeyAccess: false
    defaultToOAuthAuthentication: true
    publicNetworkAccess: publicNetworkAccess
    networkAcls: {
      bypass: 'AzureServices'
      defaultAction: 'Allow'
    }
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storage
  name: 'default'
  properties: {
    deleteRetentionPolicy: {
      enabled: true
      days: 14
    }
    containerDeleteRetentionPolicy: {
      enabled: true
      days: 14
    }
  }
}

resource blobContainers 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = [
  for c in containers: {
    parent: blobService
    name: c
    properties: {
      publicAccess: 'None'
    }
  }
]

// WORM: time-based retention on the ledger digest container. SQL writes digests as append blobs,
// therefore protected append writes must be allowed.
resource ledgerDigestImmutability 'Microsoft.Storage/storageAccounts/blobServices/containers/immutabilityPolicies@2023-05-01' = {
  name: '${storage.name}/default/sqldbledgerdigests/default'
  properties: {
    immutabilityPeriodSinceCreationInDays: ledgerDigestRetentionDays
    allowProtectedAppendWrites: true
  }
  dependsOn: [
    blobContainers
  ]
}

resource evidenceImmutability 'Microsoft.Storage/storageAccounts/blobServices/containers/immutabilityPolicies@2023-05-01' = {
  name: '${storage.name}/default/evidence/default'
  properties: {
    immutabilityPeriodSinceCreationInDays: evidenceRetentionDays
    allowProtectedAppendWrites: false
  }
  dependsOn: [
    blobContainers
  ]
}

resource diag 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-log-analytics'
  scope: blobService
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    logs: [
      {
        categoryGroup: 'audit'
        enabled: true
      }
    ]
    metrics: [
      {
        category: 'Transaction'
        enabled: true
      }
    ]
  }
}

output storageAccountId string = storage.id
output storageAccountName string = storage.name
output blobEndpoint string = storage.properties.primaryEndpoints.blob
