// Warns when billable ingestion for the day passes 80% of the workspace daily cap
// (DRG-204). The cap itself is set on the workspace in monitoring.bicep. Usage rows
// land with a delay of a few hours, so this warns early rather than at the cap.
param location string
param tags object
param workspaceId string
param actionGroupId string

@description('Daily ingestion cap in GB, the same value passed to monitoring.bicep. -1 disables the alert.')
param dailyCapGb int

var alertAtGb = int(dailyCapGb * 0.8)

resource ingestionNearCap 'Microsoft.Insights/scheduledQueryRules@2023-03-15-preview' = if (dailyCapGb > 0) {
  name: 'alert-drg-log-ingestion-80pct'
  location: location
  tags: tags
  properties: {
    displayName: 'Log ingestion above 80% of the daily cap'
    description: 'Billable ingestion today has passed 80% of the workspace daily cap. Check the ingestion report in docs/queries/log-ingestion-by-table.kql.'
    severity: 3
    enabled: true
    evaluationFrequency: 'PT1H'
    windowSize: 'PT1H'
    scopes: [
      workspaceId
    ]
    criteria: {
      allOf: [
        {
          query: 'Usage | where TimeGenerated > startofday(now()) | where IsBillable == true | summarize IngestedGb = sum(Quantity) / 1000 | where IngestedGb > ${alertAtGb}'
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
