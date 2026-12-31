targetScope = 'resourceGroup'

resource diagnostics 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'lab078-logs'
  location: resourceGroup().location
  properties: {
    retentionInDays: 30
    sku: {
      name: 'PerGB2018'
    }
  }
}
