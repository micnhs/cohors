param location string
param tags object
param sqlServerName string
param sqlDatabaseName string
@description('Display name of the Entra ID SQL administrator (user, group or service principal).')
param sqlAdminLogin string
@description('Object ID of the Entra ID SQL administrator.')
param sqlAdminObjectId string
@allowed([
  'User'
  'Group'
  'Application'
])
param sqlAdminPrincipalType string = 'User'
@description('''If true, the whole database is a ledger database (every table becomes an updatable ledger table, irreversible).
Default false: the backend schema (backend/db) creates the ledger tables explicitly
(updatable: case, review_decision, reportability_decision, regulatory_report, submission, deadline; append-only: audit_event).''')
param enableDatabaseLedger bool = false
param logAnalyticsWorkspaceId string
@description('SKU of the pilot database (General Purpose serverless keeps cost low).')
param skuName string = 'GP_S_Gen5_2'
param autoPauseDelayMinutes int = 60
@description('''Public endpoint. Default false: an organization policy (Azure Policy, Modify) can force public access off,
so SQL is reached via private endpoint from the Container Apps VNet; grants run in a Container Apps job (postdeploy).''')
param allowPublicAccess bool = false
@description('Subnet for the SQL private endpoint.')
param privateEndpointSubnetId string
@description('VNet linked to the privatelink DNS zone.')
param vnetId string

resource sqlServer 'Microsoft.Sql/servers@2023-08-01' = {
  name: sqlServerName
  location: location
  tags: tags
  identity: {
    // Needed for (1) ledger digest upload to Storage and (2) Fabric mirroring.
    type: 'SystemAssigned'
  }
  properties: {
    minimalTlsVersion: '1.2'
    publicNetworkAccess: allowPublicAccess ? 'Enabled' : 'Disabled'
    administrators: {
      administratorType: 'ActiveDirectory'
      azureADOnlyAuthentication: true
      login: sqlAdminLogin
      sid: sqlAdminObjectId
      principalType: sqlAdminPrincipalType
      tenantId: subscription().tenantId
    }
  }
}

// Optional public endpoint restricted to Azure services (only if allowPublicAccess and no policy forbids it).
resource allowAzure 'Microsoft.Sql/servers/firewallRules@2023-08-01' = if (allowPublicAccess) {
  parent: sqlServer
  name: 'AllowAllWindowsAzureIps'
  properties: {
    startIpAddress: '0.0.0.0'
    endIpAddress: '0.0.0.0'
  }
}

var sqlPrivateDnsZoneName = 'privatelink${environment().suffixes.sqlServerHostname}'

resource sqlPrivateDnsZone 'Microsoft.Network/privateDnsZones@2020-06-01' = {
  name: sqlPrivateDnsZoneName
  location: 'global'
  tags: tags
}

resource sqlDnsLink 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2020-06-01' = {
  parent: sqlPrivateDnsZone
  name: 'vnet-link'
  location: 'global'
  tags: tags
  properties: {
    registrationEnabled: false
    virtualNetwork: {
      id: vnetId
    }
  }
}

resource sqlPrivateEndpoint 'Microsoft.Network/privateEndpoints@2024-05-01' = {
  name: 'pe-${sqlServerName}'
  location: location
  tags: tags
  properties: {
    subnet: {
      id: privateEndpointSubnetId
    }
    privateLinkServiceConnections: [
      {
        name: 'sql'
        properties: {
          privateLinkServiceId: sqlServer.id
          groupIds: [
            'sqlServer'
          ]
        }
      }
    ]
  }
}

resource sqlPeDnsGroup 'Microsoft.Network/privateEndpoints/privateDnsZoneGroups@2024-05-01' = {
  parent: sqlPrivateEndpoint
  name: 'default'
  properties: {
    privateDnsZoneConfigs: [
      {
        name: 'sql'
        properties: {
          privateDnsZoneId: sqlPrivateDnsZone.id
        }
      }
    ]
  }
}

resource database 'Microsoft.Sql/servers/databases@2023-08-01' = {
  parent: sqlServer
  name: sqlDatabaseName
  location: location
  tags: tags
  sku: {
    name: skuName
    tier: 'GeneralPurpose'
  }
  properties: {
    isLedgerOn: enableDatabaseLedger
    autoPauseDelay: autoPauseDelayMinutes
    minCapacity: json('0.5')
    zoneRedundant: false
    requestedBackupStorageRedundancy: 'Zone'
  }
}

// LTR is not supported for serverless databases with auto-pause; enable by setting autoPauseDelayMinutes = -1 (Phase 2).
resource ltr 'Microsoft.Sql/servers/databases/backupLongTermRetentionPolicies@2023-08-01' = if (autoPauseDelayMinutes == -1) {
  parent: database
  name: 'default'
  properties: {
    weeklyRetention: 'P12W'
    monthlyRetention: 'P12M'
    yearlyRetention: 'P10Y'
    weekOfYear: 1
  }
}

resource auditing 'Microsoft.Sql/servers/auditingSettings@2023-08-01' = {
  parent: sqlServer
  name: 'default'
  properties: {
    state: 'Enabled'
    isAzureMonitorTargetEnabled: true
    auditActionsAndGroups: [
      'SUCCESSFUL_DATABASE_AUTHENTICATION_GROUP'
      'FAILED_DATABASE_AUTHENTICATION_GROUP'
      'BATCH_COMPLETED_GROUP'
      'LEDGER_OPERATION_GROUP'
    ]
  }
}

resource masterDb 'Microsoft.Sql/servers/databases@2023-08-01' existing = {
  parent: sqlServer
  name: 'master'
}

resource masterDiag 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'sql-audit-to-log-analytics'
  scope: masterDb
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    logs: [
      {
        category: 'SQLSecurityAuditEvents'
        enabled: true
      }
    ]
  }
  dependsOn: [
    auditing
  ]
}

resource dbDiag 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-log-analytics'
  scope: database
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
        category: 'Basic'
        enabled: true
      }
      {
        category: 'WorkloadManagement'
        enabled: true
      }
    ]
  }
}

output sqlServerId string = sqlServer.id
output sqlServerName string = sqlServer.name
output sqlServerFqdn string = sqlServer.properties.fullyQualifiedDomainName
output sqlServerPrincipalId string = sqlServer.identity.principalId
output sqlDatabaseName string = database.name
output sqlDatabaseId string = database.id
output publicAccess bool = allowPublicAccess
