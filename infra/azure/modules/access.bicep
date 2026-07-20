// Access to DRG logs and monitoring through Entra groups only (DRG-208).
// Groups are created in Entra ID and passed in by object id. An empty id skips that
// assignment, so a deployment without the groups still succeeds.
param workspaceName string

@description('Entra group for operators: may query the log tables.')
param opsGroupId string = ''

@description('Entra group for ML engineers: may query the log tables for training runs.')
param mlGroupId string = ''

var logAnalyticsReaderRole = '73c42c96-874c-492b-b04d-ab87d138a893'

resource workspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' existing = {
  name: workspaceName
}

resource opsLogReader 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(opsGroupId)) {
  name: guid(workspace.id, opsGroupId, logAnalyticsReaderRole)
  scope: workspace
  properties: {
    principalId: opsGroupId
    principalType: 'Group'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', logAnalyticsReaderRole)
  }
}

resource mlLogReader 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(mlGroupId)) {
  name: guid(workspace.id, mlGroupId, logAnalyticsReaderRole)
  scope: workspace
  properties: {
    principalId: mlGroupId
    principalType: 'Group'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', logAnalyticsReaderRole)
  }
}
