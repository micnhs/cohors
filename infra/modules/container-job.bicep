// Container Apps Job: Agent 6 "Deadline Watch" (scheduled, every 15 minutes by default) or a manual job (SQL setup).
param location string
param tags object
param name string
param environmentId string
param identityId string
param identityClientId string
param registryLoginServer string
param image string
param cronExpression string = '*/15 * * * *'
param command array = [
  'python'
  '-m'
  'app.jobs.deadline_watch'
]
param env array = []
@secure()
param secrets object = {}
param envSecrets array = []
@allowed([
  'Schedule'
  'Manual'
])
param triggerType string = 'Schedule'
param containerName string = 'deadline-watch'
@description('Additional user-assigned identities (e.g. SQL admin identity for the setup job).')
param extraIdentityIds array = []
param replicaTimeout int = 600

resource job 'Microsoft.App/jobs@2024-03-01' = {
  name: name
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: union({ '${identityId}': {} }, toObject(extraIdentityIds, i => i, i => {}))
  }
  properties: {
    environmentId: environmentId
    workloadProfileName: 'Consumption'
    configuration: {
      triggerType: triggerType
      replicaTimeout: replicaTimeout
      replicaRetryLimit: 1
      scheduleTriggerConfig: triggerType == 'Schedule'
        ? {
            cronExpression: cronExpression
            parallelism: 1
            replicaCompletionCount: 1
          }
        : null
      manualTriggerConfig: triggerType == 'Manual'
        ? {
            parallelism: 1
            replicaCompletionCount: 1
          }
        : null
      registries: [
        {
          server: registryLoginServer
          identity: identityId
        }
      ]
      secrets: secrets.?items ?? []
    }
    template: {
      containers: [
        {
          name: containerName
          image: image
          command: command
          env: concat(
            [
              {
                name: 'AZURE_CLIENT_ID'
                value: identityClientId
              }
            ],
            env,
            envSecrets
          )
          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }
        }
      ]
    }
  }
}

output name string = job.name
output id string = job.id
