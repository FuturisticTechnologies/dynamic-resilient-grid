// Training job guardrails (DRG-206): AML job events go to Log Analytics, and an alert
// fires when a job has run past its 2-hour limit (train-job.yml sets the timeout
// to 7200 s, so a run still going after 2 hours means the cancel did not happen).
param location string
param tags object
param amlWorkspaceName string
param logWorkspaceId string
param actionGroupId string

resource amlWorkspace 'Microsoft.MachineLearningServices/workspaces@2024-04-01' existing = {
  name: amlWorkspaceName
}

resource amlDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'diag-aml-jobs'
  scope: amlWorkspace
  properties: {
    workspaceId: logWorkspaceId
    logs: [
      {
        category: 'AmlComputeJobEvent'
        enabled: true
      }
      {
        category: 'AmlComputeClusterEvent'
        enabled: true
      }
    ]
  }
}

resource jobOverTimeout 'Microsoft.Insights/scheduledQueryRules@2023-03-15-preview' = {
  name: 'alert-drg-aml-job-over-limit'
  location: location
  tags: tags
  properties: {
    displayName: 'AML training job past its 2 hour limit'
    severity: 2
    enabled: true
    evaluationFrequency: 'PT15M'
    windowSize: 'PT2H'
    scopes: [
      logWorkspaceId
    ]
    criteria: {
      allOf: [
        {
          query: 'AmlComputeJobEvent | where TimeGenerated > ago(1d) | summarize Started = min(iff(EventType == "JobStarted", TimeGenerated, datetime(null))), Ended = max(iff(EventType in ("JobCompleted", "JobFailed", "JobCancelled"), TimeGenerated, datetime(null))) by JobId | where isnotnull(Started) and isnull(Ended) and Started < ago(2h)'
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
