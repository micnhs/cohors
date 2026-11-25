// Morning start of the Application Gateway (pilot runs on working days only).
// An environment automation outside this template can stop the gateway at night.
// This Consumption Logic App starts it again Mon-Fri 06:00 Europe/Berlin; it never stops it.
//   GET gateway -> POST start only if operationalState is Stopped -> wait until Running (else the run fails).
// Least privilege: system-assigned identity with one custom role (read + start, plus the read/join/assign actions
// that ARM's linked access check verifies on the gateway's subnet, public IP, WAF policy and user-assigned identity),
// assigned on exactly these resources. No Contributor on resource group or subscription.
param location string
param tags object
param workflowName string
param appGatewayName string
param vnetName string
param subnetName string = 'appgw'
param publicIpName string
param wafPolicyName string
param gatewayIdentityName string
@description('Windows time zone id used by the recurrence trigger (DST handled by Logic Apps).')
param timeZone string = 'W. Europe Standard Time'
@description('Fixed past anchor for the recurrence (local time in timeZone). Prevents an immediate run on deployment.')
param scheduleStartTime string = '2026-01-01T00:00:00'
param startHour int = 6

var workingDays = [ 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday' ]
var armAudience = environment().resourceManager
var apiVersion = '2024-05-01'

resource appGateway 'Microsoft.Network/applicationGateways@2024-05-01' existing = {
  name: appGatewayName
}

resource vnet 'Microsoft.Network/virtualNetworks@2024-05-01' existing = {
  name: vnetName
}

resource subnet 'Microsoft.Network/virtualNetworks/subnets@2024-05-01' existing = {
  parent: vnet
  name: subnetName
}

resource publicIp 'Microsoft.Network/publicIPAddresses@2024-05-01' existing = {
  name: publicIpName
}

resource wafPolicy 'Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies@2024-05-01' existing = {
  name: wafPolicyName
}

resource gatewayIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  name: gatewayIdentityName
}

resource startRole 'Microsoft.Authorization/roleDefinitions@2022-04-01' = {
  name: guid(resourceGroup().id, 'pms-appgw-start-operator')
  properties: {
    roleName: 'PMS AppGW Start Operator (${resourceGroup().name})'
    description: 'Read and start the pilot Application Gateway, including the linked access checks on its subnet, public IP, WAF policy and identity. No write, stop or delete.'
    type: 'CustomRole'
    assignableScopes: [ resourceGroup().id ]
    permissions: [
      {
        actions: [
          'Microsoft.Network/applicationGateways/read'
          'Microsoft.Network/applicationGateways/start/action'
          'Microsoft.Network/virtualNetworks/subnets/read'
          'Microsoft.Network/virtualNetworks/subnets/join/action'
          'Microsoft.Network/publicIPAddresses/read'
          'Microsoft.Network/publicIPAddresses/join/action'
          'Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies/read'
          'Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies/join/action'
          'Microsoft.ManagedIdentity/userAssignedIdentities/read'
          'Microsoft.ManagedIdentity/userAssignedIdentities/assign/action'
        ]
        notActions: []
      }
    ]
  }
}

var gatewayUrl = '${environment().resourceManager}${substring(appGateway.id, 1)}'
var msiArm = {
  type: 'ManagedServiceIdentity'
  audience: armAudience
}
var retry = {
  type: 'exponential'
  count: 5
  interval: 'PT1M'
}
var stateExpr = '@body(\'Get_gateway\')?[\'properties\']?[\'operationalState\']'

resource startWorkflow 'Microsoft.Logic/workflows@2019-05-01' = {
  name: workflowName
  location: location
  tags: tags
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    state: 'Enabled'
    definition: {
      '$schema': 'https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#'
      contentVersion: '1.0.0.0'
      triggers: {
        Weekdays: {
          type: 'Recurrence'
          recurrence: {
            frequency: 'Week'
            interval: 1
            // A recurrence without startTime fires immediately on creation/update; a fixed past
            // startTime makes Logic Apps compute the next run from the schedule instead.
            startTime: scheduleStartTime
            timeZone: timeZone
            schedule: {
              weekDays: workingDays
              hours: [ startHour ]
              minutes: [ 0 ]
            }
          }
        }
      }
      actions: {
        Get_gateway: {
          type: 'Http'
          inputs: {
            method: 'GET'
            uri: '${gatewayUrl}?api-version=${apiVersion}'
            authentication: msiArm
            retryPolicy: retry
          }
        }
        Start_if_stopped: {
          type: 'If'
          runAfter: { Get_gateway: [ 'Succeeded' ] }
          expression: {
            and: [ { equals: [ stateExpr, 'Stopped' ] } ]
          }
          actions: {
            Start: {
              type: 'Http'
              inputs: {
                method: 'POST'
                uri: '${gatewayUrl}/start?api-version=${apiVersion}'
                authentication: msiArm
                retryPolicy: retry
              }
            }
          }
          else: { actions: {} }
        }
        Wait_until_running: {
          type: 'Until'
          runAfter: { Start_if_stopped: [ 'Succeeded' ] }
          expression: '@equals(body(\'Poll_gateway\')?[\'properties\']?[\'operationalState\'], \'Running\')'
          limit: {
            count: 30
            timeout: 'PT30M'
          }
          actions: {
            Poll_gateway: {
              type: 'Http'
              inputs: {
                method: 'GET'
                uri: '${gatewayUrl}?api-version=${apiVersion}'
                authentication: msiArm
              }
            }
            Delay_if_not_running: {
              type: 'If'
              runAfter: { Poll_gateway: [ 'Succeeded' ] }
              expression: {
                and: [ { not: { equals: [ '@body(\'Poll_gateway\')?[\'properties\']?[\'operationalState\']', 'Running' ] } } ]
              }
              actions: {
                Delay: {
                  type: 'Wait'
                  inputs: {
                    interval: {
                      count: 1
                      unit: 'Minute'
                    }
                  }
                }
              }
              else: { actions: {} }
            }
          }
        }
        Fail_if_not_running: {
          type: 'If'
          runAfter: { Wait_until_running: [ 'Succeeded', 'Failed', 'TimedOut' ] }
          expression: {
            and: [ { not: { equals: [ '@body(\'Poll_gateway\')?[\'properties\']?[\'operationalState\']', 'Running' ] } } ]
          }
          actions: {
            Terminate_failed: {
              type: 'Terminate'
              inputs: {
                runStatus: 'Failed'
                runError: {
                  code: 'GatewayNotRunning'
                  message: 'Application Gateway is not Running after the start attempt.'
                }
              }
            }
          }
          else: { actions: {} }
        }
      }
    }
  }
}

var principalId = startWorkflow.identity.principalId
var roleId = startRole.id

resource onGateway 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(appGateway.id, startWorkflow.id, startRole.id)
  scope: appGateway
  properties: {
    roleDefinitionId: roleId
    principalId: principalId
    principalType: 'ServicePrincipal'
  }
}

resource onSubnet 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(subnet.id, startWorkflow.id, startRole.id)
  scope: subnet
  properties: {
    roleDefinitionId: roleId
    principalId: principalId
    principalType: 'ServicePrincipal'
  }
}

resource onPublicIp 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(publicIp.id, startWorkflow.id, startRole.id)
  scope: publicIp
  properties: {
    roleDefinitionId: roleId
    principalId: principalId
    principalType: 'ServicePrincipal'
  }
}

resource onWafPolicy 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(wafPolicy.id, startWorkflow.id, startRole.id)
  scope: wafPolicy
  properties: {
    roleDefinitionId: roleId
    principalId: principalId
    principalType: 'ServicePrincipal'
  }
}

resource onGatewayIdentity 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(gatewayIdentity.id, startWorkflow.id, startRole.id)
  scope: gatewayIdentity
  properties: {
    roleDefinitionId: roleId
    principalId: principalId
    principalType: 'ServicePrincipal'
  }
}

output workflowName string = startWorkflow.name
output principalId string = principalId
output roleDefinitionId string = startRole.id
