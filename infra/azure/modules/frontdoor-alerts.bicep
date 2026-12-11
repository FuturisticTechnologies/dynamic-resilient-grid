// Alert on a spike in requests the Front Door WAF blocked (DRG-203). A burst of
// blocks is either an attack or a client stuck in a retry loop, so both need a look.
param location string
param tags object
param workspaceId string
param actionGroupId string

@description('Blocked requests in 15 minutes that raise the alert.')
param blockedSpikeThreshold int = 100

resource wafBlockSpike 'Microsoft.Insights/scheduledQueryRules@2023-03-15-preview' = {
  name: 'alert-drg-waf-block-spike'
  location: location
  tags: tags
  properties: {
    displayName: 'Front Door WAF blocked-request spike'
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
          query: 'AzureDiagnostics | where Category == "FrontDoorWebApplicationFirewallLog" | where TimeGenerated > ago(15m) | where action_s == "Block" | summarize Blocked = count() | where Blocked > ${blockedSpikeThreshold}'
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
