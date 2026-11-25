// Azure AI Search – backbone of Foundry IQ (knowledge bases / agentic retrieval) and of the
// "historical-signals" hybrid vector index used by the Correlation agent.
param location string
param tags object
param name string
@allowed([
  'basic'
  'standard'
])
param sku string = 'basic'
param logAnalyticsWorkspaceId string

resource search 'Microsoft.Search/searchServices@2025-05-01' = {
  name: name
  location: location
  tags: tags
  sku: {
    name: sku
  }
  identity: {
    // used for: vectorizer / knowledge-base model calls to Foundry (Entra), OneLake & Blob knowledge sources
    type: 'SystemAssigned'
  }
  properties: {
    replicaCount: 1
    partitionCount: 1
    hostingMode: 'Default'
    semanticSearch: 'free'
    publicNetworkAccess: 'enabled'
    // Entra ID (RBAC) for apps/agents; API keys kept only for portal convenience in the pilot.
    authOptions: {
      aadOrApiKey: {
        aadAuthFailureMode: 'http401WithBearerChallenge'
      }
    }
    disableLocalAuth: false
  }
}

resource diag 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-log-analytics'
  scope: search
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    logs: [
      {
        categoryGroup: 'allLogs'
        enabled: true
      }
    ]
    metrics: [
      {
        category: 'AllMetrics'
        enabled: true
      }
    ]
  }
}

output id string = search.id
output name string = search.name
output endpoint string = 'https://${search.name}.search.windows.net'
output principalId string = search.identity.principalId
