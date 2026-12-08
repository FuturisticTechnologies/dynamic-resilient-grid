// Alert rules for the API and dashboard (DRG-175): 5xx spikes, 503 spikes and
// data-quality warnings from the nightly run. Each rule fires when its query returns rows.
param location string
param tags object
param workspaceId string
param actionGroupId string

resource server5xx 'Microsoft.Insights/scheduledQueryRules@2023-03-15-preview' = {
  name: 'alert-drg-5xx-spike'
  location: location
  tags: tags
  properties: {
    displayName: 'API and dashboard 5xx spike'
    severity: 2
    enabled: true
    evaluationFrequency: 'PT5M'
    windowSize: 'PT15M'
    scopes: [workspaceId]
    criteria: {
      allOf: [
        {
          query: 'AppRequests | where TimeGenerated > ago(15m) | where toint(ResultCode) >= 500 and ResultCode != "503" | summarize Failed = count() | where Failed > 10'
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
      actionGroups: [actionGroupId]
    }
  }
}

// 503 is how Container Apps reports an unavailable replica, so it gets its own rule
resource server503 'Microsoft.Insights/scheduledQueryRules@2023-03-15-preview' = {
  name: 'alert-drg-503-spike'
  location: location
  tags: tags
  properties: {
    displayName: 'API or dashboard 503 spike'
    severity: 1
    enabled: true
    evaluationFrequency: 'PT5M'
    windowSize: 'PT15M'
    scopes: [workspaceId]
    criteria: {
      allOf: [
        {
          query: 'AppRequests | where TimeGenerated > ago(15m) | where ResultCode == "503" | summarize Unavailable = count() | where Unavailable > 5'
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
      actionGroups: [actionGroupId]
    }
  }
}

// the nightly run report flags data-quality problems in its log lines
resource dataQuality 'Microsoft.Insights/scheduledQueryRules@2023-03-15-preview' = {
  name: 'alert-drg-data-quality'
  location: location
  tags: tags
  properties: {
    displayName: 'Data-quality warning in the nightly run'
    severity: 2
    enabled: true
    evaluationFrequency: 'PT1H'
    windowSize: 'PT2H'
    scopes: [workspaceId]
    criteria: {
      allOf: [
        {
          query: 'ContainerAppConsoleLogs_CL | where TimeGenerated > ago(2h) | where Log_s has "DATA QUALITY WARNING" | summarize Warnings = count() | where Warnings > 0'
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
      actionGroups: [actionGroupId]
    }
  }
}
