param location string
param tags object
param name string
@description('azd service name (azure.yaml) – used for the azd-service-name tag.')
param serviceName string
param environmentId string
param identityId string
param identityClientId string
param registryLoginServer string
param image string
param targetPort int
@description('Plain environment variables: array of { name, value }.')
param env array = []
@description('Secrets: array of { name, value } (secure). Referenced by envSecrets.')
@secure()
param secrets object = {}
@description('Env vars from secrets: array of { name, secretRef }.')
param envSecrets array = []
param healthPath string = '/'
@description('Disable while the placeholder image is deployed (first azd provision before azd deploy).')
param enableProbes bool = true
param cpu string = '0.5'
param memory string = '1Gi'
param minReplicas int = 1
param maxReplicas int = 3

resource app 'Microsoft.App/containerApps@2024-03-01' = {
  name: name
  location: location
  tags: union(tags, { 'azd-service-name': serviceName })
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identityId}': {}
    }
  }
  properties: {
    environmentId: environmentId
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        // "external" inside an internal environment = reachable from the VNet (App Gateway), not from the internet.
        external: true
        targetPort: targetPort
        transport: 'auto'
        allowInsecure: false
      }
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
          name: serviceName
          image: image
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
            cpu: json(cpu)
            memory: memory
          }
          probes: enableProbes ? [
            {
              type: 'Liveness'
              httpGet: {
                path: healthPath
                port: targetPort
              }
              initialDelaySeconds: 10
              periodSeconds: 30
              failureThreshold: 5
            }
          ] : []
        }
      ]
      scale: {
        minReplicas: minReplicas
        maxReplicas: maxReplicas
      }
    }
  }
}

output name string = app.name
output fqdn string = app.properties.configuration.ingress.fqdn
output id string = app.id
