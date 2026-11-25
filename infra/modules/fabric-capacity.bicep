// Microsoft Fabric capacity (pilot: F2, swedencentral) for Mirroring -> SQL analytics endpoint -> Direct Lake model -> Data Agent.
// Pilot runs on working days only (user decision): fabric-schedule.bicep suspends it Fri 20:00 and resumes it
// Mon 06:00 Europe/Berlin and restarts mirroring. Case handling and deadlines keep running on Azure SQL.
param location string
param tags object
@description('Lowercase alphanumeric, 3-63 characters.')
param name string
@allowed([
  'F2'
  'F4'
  'F8'
  'F16'
  'F32'
  'F64'
])
param skuName string = 'F2'
@description('Capacity admins: UPNs of users or object IDs of service principals/managed identities.')
param adminMembers array

resource capacity 'Microsoft.Fabric/capacities@2023-11-01' = {
  name: name
  location: location
  tags: tags
  sku: {
    name: skuName
    tier: 'Fabric'
  }
  properties: {
    administration: {
      members: adminMembers
    }
  }
}

output id string = capacity.id
output name string = capacity.name
