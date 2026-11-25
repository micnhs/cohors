// Microsoft Foundry (AI Services account with project management) + project + model deployments.
// The same account hosts Azure Content Understanding (endpoint https://<sub>.services.ai.azure.com/).
param location string
param tags object
param accountName string
param projectName string
param logAnalyticsWorkspaceId string
param applicationInsightsId string
@secure()
param applicationInsightsConnectionString string
param searchServiceId string
param searchEndpoint string
param storageAccountId string
param storageBlobEndpoint string

@description('Model deployments (deployment name = model name). sku: DataZoneStandard (EU data zone) or GlobalStandard. Capacity in 1k TPM.')
param deployments array = [
  {
    // Medical Assessment (high reasoning, low volume)
    name: 'gpt-6.2-astra'
    model: 'gpt-6.2-astra'
    version: '2026-11-17'
    sku: 'DataZoneStandard'
    capacity: 50
  }
  {
    // Verifier, Correlation, Risk, PSUR, chat fallback, Content Understanding completion model
    name: 'gpt-6.1-sol'
    model: 'gpt-6.1-sol'
    version: '2026-09-29'
    sku: 'DataZoneStandard'
    capacity: 100
  }
  {
    // Intake/Triage, Reporting drafts, mini fallback (high volume)
    name: 'gpt-6.1-terra'
    model: 'gpt-6.1-terra'
    version: '2026-10-26'
    sku: 'DataZoneStandard'
    capacity: 100
  }
  {
    name: 'text-embedding-3-large'
    model: 'text-embedding-3-large'
    version: '1'
    sku: 'Standard'
    capacity: 50
  }
]

resource account 'Microsoft.CognitiveServices/accounts@2025-06-01' = {
  name: accountName
  location: location
  tags: tags
  kind: 'AIServices'
  sku: {
    name: 'S0'
  }
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    allowProjectManagement: true
    customSubDomainName: accountName
    publicNetworkAccess: 'Enabled'
    // Entra ID only (managed identities) – no API keys.
    disableLocalAuth: true
    networkAcls: {
      defaultAction: 'Allow'
    }
  }
}

@batchSize(1)
resource modelDeployments 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = [
  for d in deployments: {
    parent: account
    name: d.name
    sku: {
      name: d.sku
      capacity: d.capacity
    }
    properties: {
      model: {
        format: 'OpenAI'
        name: d.model
        version: d.version
      }
      versionUpgradeOption: 'NoAutoUpgrade'
      raiPolicyName: 'Microsoft.DefaultV2'
    }
  }
]

resource project 'Microsoft.CognitiveServices/accounts/projects@2025-06-01' = {
  parent: account
  name: projectName
  location: location
  tags: tags
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    displayName: 'PMS Pilot (Class III implants)'
    description: 'Agentic Post-Market Surveillance pilot – six agents (Intake, Medical, Correlation, Risk, Reporting, Deadline).'
  }
  // The account accepts only one write at a time (RequestConflict when created in parallel with deployments).
  dependsOn: [
    modelDeployments
  ]
}

// Foundry tracing -> Application Insights (agent runs, tool calls, tokens, latency).
resource appInsightsConnection 'Microsoft.CognitiveServices/accounts/projects/connections@2025-06-01' = {
  parent: project
  name: 'appinsights'
  properties: {
    category: 'AppInsights'
    target: applicationInsightsId
    authType: 'ApiKey'
    isSharedToAll: true
    credentials: {
      key: applicationInsightsConnectionString
    }
    metadata: {
      ApiType: 'Azure'
      ResourceId: applicationInsightsId
    }
  }
}

// Foundry IQ / Azure AI Search tool connection (Entra auth via project managed identity).
resource searchConnection 'Microsoft.CognitiveServices/accounts/projects/connections@2025-06-01' = {
  parent: project
  name: 'aisearch'
  properties: {
    category: 'CognitiveSearch'
    target: searchEndpoint
    authType: 'AAD'
    isSharedToAll: true
    metadata: {
      ApiType: 'Azure'
      ResourceId: searchServiceId
      location: location
    }
  }
}

resource storageConnection 'Microsoft.CognitiveServices/accounts/projects/connections@2025-06-01' = {
  parent: project
  name: 'pmsstorage'
  properties: {
    category: 'AzureBlob'
    target: storageBlobEndpoint
    authType: 'AAD'
    isSharedToAll: true
    metadata: {
      ResourceId: storageAccountId
      AccountName: last(split(storageAccountId, '/'))
      ContainerName: 'knowledge'
    }
  }
}

resource diag 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-log-analytics'
  scope: account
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

output accountId string = account.id
output accountName string = account.name
output accountPrincipalId string = account.identity.principalId
output projectId string = project.id
output projectName string = project.name
output projectPrincipalId string = project.identity.principalId
@description('Foundry project endpoint for azure-ai-projects / Agent Service.')
output projectEndpoint string = 'https://${accountName}.services.ai.azure.com/api/projects/${projectName}'
@description('Azure OpenAI-compatible endpoint.')
output openAiEndpoint string = 'https://${accountName}.openai.azure.com/'
@description('Content Understanding endpoint (same AI Services resource).')
output contentUnderstandingEndpoint string = 'https://${accountName}.services.ai.azure.com/'
output deploymentNames array = [for d in deployments: d.name]
