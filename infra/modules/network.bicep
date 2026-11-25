param location string
param tags object
param vnetName string
param vnetAddressPrefix string = '10.40.0.0/16'
@description('Dedicated subnet for Application Gateway v2 (only App Gateways allowed in this subnet).')
param appGatewaySubnetPrefix string = '10.40.0.0/24'
@description('Subnet for the Container Apps environment (workload profiles: min /27, delegated to Microsoft.App/environments).')
param acaSubnetPrefix string = '10.40.2.0/23'
@description('Subnet for private endpoints (Azure SQL).')
param privateEndpointSubnetPrefix string = '10.40.4.0/24'
@description('Optional subnet for the Fabric/Power Platform VNet data gateway (Mirroring of the private Azure SQL). Empty = not created. Appended last so subnet output indices stay stable.')
param fabricGatewaySubnetPrefix string = ''
@description('Optional resource id of an existing NSG (e.g. attached by Azure Policy) to keep on the pe subnet. Empty = no NSG; a redeploy then removes a policy-attached NSG.')
param peSubnetNsgId string = ''
@description('Optional resource id of an existing NSG (e.g. attached by Azure Policy) to keep on the fabric-gw subnet. Empty = no NSG.')
param fabricGatewaySubnetNsgId string = ''

resource appGwNsg 'Microsoft.Network/networkSecurityGroups@2024-05-01' = {
  name: '${vnetName}-appgw-nsg'
  location: location
  tags: tags
  properties: {
    securityRules: [
      {
        name: 'Allow-GatewayManager'
        properties: {
          priority: 100
          direction: 'Inbound'
          access: 'Allow'
          protocol: 'Tcp'
          sourceAddressPrefix: 'GatewayManager'
          sourcePortRange: '*'
          destinationAddressPrefix: '*'
          destinationPortRange: '65200-65535'
        }
      }
      {
        name: 'Allow-AzureLoadBalancer'
        properties: {
          priority: 110
          direction: 'Inbound'
          access: 'Allow'
          protocol: '*'
          sourceAddressPrefix: 'AzureLoadBalancer'
          sourcePortRange: '*'
          destinationAddressPrefix: '*'
          destinationPortRange: '*'
        }
      }
      {
        name: 'Allow-Internet-HTTP-HTTPS'
        properties: {
          priority: 120
          direction: 'Inbound'
          access: 'Allow'
          protocol: 'Tcp'
          sourceAddressPrefix: 'Internet'
          sourcePortRange: '*'
          destinationAddressPrefix: '*'
          destinationPortRanges: [
            '80'
            '443'
          ]
        }
      }
    ]
  }
}

resource acaNsg 'Microsoft.Network/networkSecurityGroups@2024-05-01' = {
  name: '${vnetName}-aca-nsg'
  location: location
  tags: tags
  properties: {
    securityRules: [
      {
        name: 'Allow-AppGw-To-Aca'
        properties: {
          priority: 100
          direction: 'Inbound'
          access: 'Allow'
          protocol: 'Tcp'
          sourceAddressPrefix: appGatewaySubnetPrefix
          sourcePortRange: '*'
          destinationAddressPrefix: acaSubnetPrefix
          destinationPortRanges: [
            '80'
            '443'
          ]
        }
      }
    ]
  }
}

resource vnet 'Microsoft.Network/virtualNetworks@2024-05-01' = {
  name: vnetName
  location: location
  tags: tags
  properties: {
    addressSpace: {
      addressPrefixes: [
        vnetAddressPrefix
      ]
    }
    subnets: concat([
      {
        name: 'appgw'
        properties: {
          addressPrefix: appGatewaySubnetPrefix
          networkSecurityGroup: {
            id: appGwNsg.id
          }
        }
      }
      {
        name: 'aca'
        properties: {
          addressPrefix: acaSubnetPrefix
          networkSecurityGroup: {
            id: acaNsg.id
          }
          delegations: [
            {
              name: 'Microsoft.App.environments'
              properties: {
                serviceName: 'Microsoft.App/environments'
              }
            }
          ]
        }
      }
      {
        name: 'pe'
        properties: union({
          addressPrefix: privateEndpointSubnetPrefix
          privateEndpointNetworkPolicies: 'Disabled'
        }, empty(peSubnetNsgId) ? {} : {
          networkSecurityGroup: {
            id: peSubnetNsgId
          }
        })
      }
    ], empty(fabricGatewaySubnetPrefix) ? [] : [
      {
        name: 'fabric-gw'
        properties: union({
          addressPrefix: fabricGatewaySubnetPrefix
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
    ])
  }
}

output vnetId string = vnet.id
output privateEndpointSubnetId string = vnet.properties.subnets[2].id
output vnetName string = vnet.name
output appGatewaySubnetId string = vnet.properties.subnets[0].id
output acaSubnetId string = vnet.properties.subnets[1].id
output fabricGatewaySubnetId string = empty(fabricGatewaySubnetPrefix) ? '' : vnet.properties.subnets[3].id
