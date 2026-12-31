targetScope = 'resourceGroup'

@description('Deployment environment')
@allowed(['lab', 'dev'])
param environment string = 'lab'

@description('Storage region. Defaults to the resource group location.')
param location string = resourceGroup().location

@description('Candidate name. Global availability requires Azure verification.')
@minLength(3)
@maxLength(24)
param storageAccountName string

module storage './modules/storage.bicep' = {
  name: 'storage-${uniqueString(deployment().name)}'
  params: {
    environment: environment
    location: location
    storageAccountName: storageAccountName
  }
}

output environmentName string = environment
output storageResourceId string = storage.outputs.storageResourceId
