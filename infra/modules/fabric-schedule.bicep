// Weekend pause of the Fabric capacity (pilot runs on working days only).
// Two Consumption Logic Apps with one user-assigned identity:
//   suspend: Friday 20:00 Europe/Berlin -> ARM suspend
//   resume:  Mon-Fri 06:00 Europe/Berlin -> ARM resume only if Paused, wait for state Active, then Fabric
//            startMirroring only if getMirroringStatus is not already Running/Starting/Initializing (idempotent).
//            Daily on working days because an environment automation outside this template may also suspend the
//            capacity at night; on an already Active capacity the run is a no-op.
// pauseMode 'nightly' (prepared variant, not the default): additionally suspend Mon-Fri 20:00; the weekend stays
// covered (Friday's suspend is resumed on Monday).
//            (after a resume the mirrored database is shown as Paused and needs "Resume replication").
// The identity gets Contributor on the capacity only. For startMirroring it must additionally be a member
// (Contributor) of the Fabric workspace - done by fabric/scripts (Fabric role assignments are not ARM resources).
param location string
param tags object
param capacityName string
param identityName string
param suspendWorkflowName string
param resumeWorkflowName string
@description('Windows time zone id used by the recurrence triggers (DST handled by Logic Apps).')
param timeZone string = 'W. Europe Standard Time'
@description('Fixed past anchor for the recurrence (local time in timeZone). Prevents an immediate run on deployment.')
param scheduleStartTime string = '2026-01-01T00:00:00'
@description('weekend = suspend Fri suspendHour only; nightly = suspend every working day (Mon-Fri). Resume always Mon-Fri resumeHour.')
@allowed([ 'weekend', 'nightly' ])
param pauseMode string = 'weekend'
param suspendDay string = 'Friday'
param suspendHour int = 20
param resumeHour int = 6
@description('Fabric workspace id of the mirrored database; empty = resume without startMirroring.')
param fabricWorkspaceId string = ''
@description('Fabric mirrored database id; empty = resume without startMirroring.')
param fabricMirroredDatabaseId string = ''

var contributorRoleId = 'b24988ac-6180-42a0-ab88-20f7382dd24c'
var armAudience = environment().resourceManager
var fabricAudience = 'https://api.fabric.microsoft.com'
var startMirroring = !empty(fabricWorkspaceId) && !empty(fabricMirroredDatabaseId)
var workingDays = [ 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday' ]
var suspendDays = pauseMode == 'nightly' ? workingDays : [ suspendDay ]
var resumeDays = workingDays

resource capacity 'Microsoft.Fabric/capacities@2023-11-01' existing = {
  name: capacityName
}

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: identityName
  location: location
  tags: tags
}

resource capacityContributor 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(capacity.id, identity.id, contributorRoleId)
  scope: capacity
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', contributorRoleId)
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

var msiArm = {
  type: 'ManagedServiceIdentity'
  identity: identity.id
  audience: armAudience
}
var capacityUrl = '${environment().resourceManager}${substring(capacity.id, 1)}'
var retry = {
  type: 'exponential'
  count: 5
  interval: 'PT1M'
}

resource suspendWorkflow 'Microsoft.Logic/workflows@2019-05-01' = {
  name: suspendWorkflowName
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identity.id}': {}
    }
  }
  properties: {
    state: 'Enabled'
    definition: {
      '$schema': 'https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#'
      contentVersion: '1.0.0.0'
      triggers: {
        Weekly: {
          type: 'Recurrence'
          recurrence: {
            frequency: 'Week'
            interval: 1
            // A recurrence without startTime fires immediately on creation/update; a fixed past
            // startTime makes Logic Apps compute the next run from the schedule instead.
            startTime: scheduleStartTime
            timeZone: timeZone
            schedule: {
              weekDays: suspendDays
              hours: [ suspendHour ]
              minutes: [ 0 ]
            }
          }
        }
      }
      actions: {
        Get_capacity: {
          type: 'Http'
          inputs: {
            method: 'GET'
            uri: '${capacityUrl}?api-version=2023-11-01'
            authentication: msiArm
            retryPolicy: retry
          }
        }
        Suspend_if_active: {
          type: 'If'
          runAfter: { Get_capacity: [ 'Succeeded' ] }
          expression: {
            and: [ { equals: [ '@body(\'Get_capacity\')?[\'properties\']?[\'state\']', 'Active' ] } ]
          }
          actions: {
            Suspend: {
              type: 'Http'
              inputs: {
                method: 'POST'
                uri: '${capacityUrl}/suspend?api-version=2023-11-01'
                authentication: msiArm
                retryPolicy: retry
              }
            }
          }
          else: { actions: {} }
        }
      }
    }
  }
  dependsOn: [ capacityContributor ]
}

var msiFabric = {
  type: 'ManagedServiceIdentity'
  identity: identity.id
  audience: fabricAudience
}
var mirroredDbUrl = 'https://api.fabric.microsoft.com/v1/workspaces/${fabricWorkspaceId}/mirroredDatabases/${fabricMirroredDatabaseId}'
var mirroringStatusExpr = '@body(\'Get_mirroring_status\')?[\'status\']'
var mirroringAction = startMirroring ? {
  Get_mirroring_status: {
    type: 'Http'
    runAfter: { Wait_until_active: [ 'Succeeded' ] }
    inputs: {
      method: 'POST'
      uri: '${mirroredDbUrl}/getMirroringStatus'
      authentication: msiFabric
      retryPolicy: retry
    }
  }
  Start_mirroring_if_not_running: {
    type: 'If'
    runAfter: { Get_mirroring_status: [ 'Succeeded' ] }
    // Running/Starting = already replicating; Initializing = startMirroring is rejected (Learn) and resolves itself.
    expression: {
      and: [
        { not: { equals: [ mirroringStatusExpr, 'Running' ] } }
        { not: { equals: [ mirroringStatusExpr, 'Starting' ] } }
        { not: { equals: [ mirroringStatusExpr, 'Initializing' ] } }
      ]
    }
    actions: {
      Start_mirroring: {
        type: 'Http'
        inputs: {
          method: 'POST'
          uri: '${mirroredDbUrl}/startMirroring'
          authentication: msiFabric
          retryPolicy: retry
        }
      }
    }
    else: { actions: {} }
  }
} : {}

resource resumeWorkflow 'Microsoft.Logic/workflows@2019-05-01' = {
  name: resumeWorkflowName
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identity.id}': {}
    }
  }
  properties: {
    state: 'Enabled'
    definition: {
      '$schema': 'https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#'
      contentVersion: '1.0.0.0'
      triggers: {
        Weekly: {
          type: 'Recurrence'
          recurrence: {
            frequency: 'Week'
            interval: 1
            // A recurrence without startTime fires immediately on creation/update; a fixed past
            // startTime makes Logic Apps compute the next run from the schedule instead.
            startTime: scheduleStartTime
            timeZone: timeZone
            schedule: {
              weekDays: resumeDays
              hours: [ resumeHour ]
              minutes: [ 0 ]
            }
          }
        }
      }
      actions: union({
        Get_capacity: {
          type: 'Http'
          inputs: {
            method: 'GET'
            uri: '${capacityUrl}?api-version=2023-11-01'
            authentication: msiArm
            retryPolicy: retry
          }
        }
        Resume_if_paused: {
          type: 'If'
          runAfter: { Get_capacity: [ 'Succeeded' ] }
          expression: {
            and: [ { equals: [ '@body(\'Get_capacity\')?[\'properties\']?[\'state\']', 'Paused' ] } ]
          }
          actions: {
            Resume: {
              type: 'Http'
              inputs: {
                method: 'POST'
                uri: '${capacityUrl}/resume?api-version=2023-11-01'
                authentication: msiArm
                retryPolicy: retry
              }
            }
          }
          else: { actions: {} }
        }
        Wait_until_active: {
          type: 'Until'
          runAfter: { Resume_if_paused: [ 'Succeeded' ] }
          expression: '@equals(body(\'Poll_capacity\')?[\'properties\']?[\'state\'], \'Active\')'
          limit: {
            count: 30
            timeout: 'PT30M'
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
            Poll_capacity: {
              type: 'Http'
              runAfter: { Delay: [ 'Succeeded' ] }
              inputs: {
                method: 'GET'
                uri: '${capacityUrl}?api-version=2023-11-01'
                authentication: msiArm
              }
            }
          }
        }
      }, mirroringAction)
    }
  }
  dependsOn: [ capacityContributor ]
}

output identityId string = identity.id
output identityPrincipalId string = identity.properties.principalId
output identityClientId string = identity.properties.clientId
output suspendWorkflowName string = suspendWorkflow.name
output resumeWorkflowName string = resumeWorkflow.name
