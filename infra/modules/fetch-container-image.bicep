// Returns the currently deployed image of a container app (azd pattern) so that re-provisioning
// does not reset the app to the placeholder image.
param exists bool
param name string

resource existingApp 'Microsoft.App/containerApps@2024-03-01' existing = if (exists) {
  name: name
}

#disable-next-line BCP318
output containers array = exists ? existingApp.properties.template.containers : []
