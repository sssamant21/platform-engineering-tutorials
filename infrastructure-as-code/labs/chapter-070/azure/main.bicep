targetScope = 'subscription'

@allowed(['lab', 'dev'])
param environment string = 'lab'

@description('Existing, approved resource group')
param resourceGroupName string

@description('Storage region, independent of deployment record location')
param location string

@description('Candidate storage name. Availability requires Azure verification.')
@minLength(3)
@maxLength(24)
param storageAccountName string

resource targetRg 'Microsoft.Resources/resourceGroups@2022-09-01' existing = {
  name: resourceGroupName
}

module storage './modules/private-storage.bicep' = {
  name: 'storage-${uniqueString(deployment().name)}'
  scope: targetRg
  params: {
    environment: environment
    location: location
    storageAccountName: storageAccountName
  }
}

output environmentName string = environment
output storageResourceId string = storage.outputs.storageResourceId
