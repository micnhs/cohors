param location string
param tags object
param logAnalyticsWorkspaceId string
param displayName string = 'PMS Operations'

resource workbook 'Microsoft.Insights/workbooks@2023-06-01' = {
  name: guid(resourceGroup().id, 'pms-operations-workbook')
  location: location
  tags: tags
  kind: 'shared'
  properties: {
    displayName: displayName
    category: 'workbook'
    sourceId: logAnalyticsWorkspaceId
    serializedData: string(loadJsonContent('../workbooks/pms-operations.workbook.json'))
    version: 'Notebook/1.0'
  }
}

output workbookId string = workbook.id
