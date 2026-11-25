// Targeted, additive deployment of the Fabric prerequisites into the existing pilot resource group
// (gateway subnet, F2 capacity, weekend pause). Used when a full `azd provision` must not touch the running apps.
// Resource names and settings are identical to main.bicep, so a later `azd provision` with
// ENABLE_FABRIC_CAPACITY=true, FABRIC_GATEWAY_SUBNET_PREFIX and ENABLE_FABRIC_SCHEDULE=true converges without changes,
// provided the NSG that Azure Policy attaches to fabric-gw (and pe) is passed to both: here fabricGatewaySubnetNsgId,
// in the azd env FABRIC_GATEWAY_SUBNET_NSG_ID and PE_SUBNET_NSG_ID. Without them the subnet is written without NSG
// (what-if: networkSecurityGroup Delete) until the policy re-attaches it.
//   az deployment group what-if -g <rg> -f infra/fabric-addon.bicep -p environmentName=<env> ...
targetScope = 'resourceGroup'

param environmentName string
param location string = resourceGroup().location
@description('Resource token of the existing deployment (suffix of the resource names).')
param resourceToken string
param fabricGatewaySubnetPrefix string = '10.40.6.0/27'
@description('Create/update the fabric-gw subnet. On reruns either pass fabricGatewaySubnetNsgId or set false: a policy attaches an NSG after creation, and redeploying the subnet without it would remove it.')
param deployGatewaySubnet bool = true
@description('Resource id of the NSG attached to fabric-gw (by Azure Policy). Empty = subnet without NSG.')
param fabricGatewaySubnetNsgId string = ''
param fabricCapacitySku string = 'F2'
@description('Capacity admins: users as UPN, service principals/managed identities as object ID.')
param fabricCapacityAdmins array
param enableFabricSchedule bool = true
@allowed([ 'weekend', 'nightly' ])
param fabricPauseMode string = 'weekend'
param fabricWorkspaceId string = ''
param fabricMirroredDatabaseId string = ''

var tags = {
  'azd-env-name': environmentName
  workload: 'pms-pilot'
  dataClassification: 'health-pseudonymised'
}

resource vnet 'Microsoft.Network/virtualNetworks@2024-05-01' existing = {
  name: 'vnet-pms-${resourceToken}'
}

resource gatewaySubnet 'Microsoft.Network/virtualNetworks/subnets@2024-05-01' = if (deployGatewaySubnet) {
  parent: vnet
  name: 'fabric-gw'
  properties: union({
    addressPrefix: fabricGatewaySubnetPrefix
    // Explicit, like network.bicep: a subnet PUT without it defaults to Enabled (live value: Disabled).
    privateEndpointNetworkPolicies: 'Disabled'
    delegations: [
      {
        name: 'Microsoft.PowerPlatform.vnetaccesslinks'
        properties: {
          serviceName: 'Microsoft.PowerPlatform/vnetaccesslinks'
        }
      }
    ]
  }, empty(fabricGatewaySubnetNsgId) ? {} : {
    networkSecurityGroup: {
      id: fabricGatewaySubnetNsgId
    }
  })
}

module fabricCapacity 'modules/fabric-capacity.bicep' = {
  name: 'fabric-capacity'
  params: {
    location: location
    tags: tags
    name: 'fcpms${resourceToken}'
    skuName: fabricCapacitySku
    adminMembers: fabricCapacityAdmins
  }
}

module fabricSchedule 'modules/fabric-schedule.bicep' = if (enableFabricSchedule) {
  name: 'fabric-schedule'
  params: {
    location: location
    tags: tags
    capacityName: fabricCapacity.outputs.name
    identityName: 'id-pms-fabricops-${resourceToken}'
    suspendWorkflowName: 'logic-pms-fabric-suspend-${resourceToken}'
    resumeWorkflowName: 'logic-pms-fabric-resume-${resourceToken}'
    fabricWorkspaceId: fabricWorkspaceId
    fabricMirroredDatabaseId: fabricMirroredDatabaseId
    pauseMode: fabricPauseMode
  }
}

output FABRIC_CAPACITY_ID string = fabricCapacity.outputs.id
output FABRIC_CAPACITY_NAME string = fabricCapacity.outputs.name
output FABRIC_GATEWAY_SUBNET_ID string = '${vnet.id}/subnets/fabric-gw'
output FABRIC_OPS_IDENTITY_PRINCIPAL_ID string = enableFabricSchedule ? fabricSchedule!.outputs.identityPrincipalId : ''
