// Alert on any outbound request the firewall denied (DRG-238). A denied call is
// either a missing allow-list entry or something unexpected trying to leave, and
// both need a look, so the default threshold is any denial in 15 minutes.
param location string
param tags object
param workspaceId string
param actionGroupId string

@description('Denied requests in 15 minutes that raise the alert.')
param deniedThreshold int = 0

resource egressDenied 'Microsoft.Insights/scheduledQueryRules@2023-03-15-preview' = {
  name: 'alert-drg-egress-denied'
  location: location
  tags: tags
  properties: {
    displayName: 'Outbound request denied by the DRG allow-list'
    severity: 2
    enabled: true
    evaluationFrequency: 'PT5M'
    windowSize: 'PT15M'
    scopes: [
      workspaceId
    ]
    criteria: {
      allOf: [
        {
          query: 'AZFWApplicationRule | where TimeGenerated > ago(15m) | where Action == "Deny" | summarize Denied = count() | where Denied > ${deniedThreshold}'
          timeAggregation: 'Count'
          operator: 'GreaterThan'
          threshold: 0
          failingPeriods: {
            numberOfEvaluationPeriods: 1
            minFailingPeriodsToAlert: 1
          }
        }
      ]
    }
    actions: {
      actionGroups: [
        actionGroupId
      ]
    }
  }
}
