// Alerts for the nightly job cj-drg-pipeline (DRG-171): failure, missed run and
// overrun (over one hour). Queries run against the Log Analytics workspace.
param location string
param tags object
param jobName string
param workspaceId string

@description('Where alerts are sent. Leave empty to create the rules without a receiver.')
param alertEmail string = ''

resource actionGroup 'Microsoft.Insights/actionGroups@2023-01-01' = {
  name: 'ag-${jobName}'
  location: 'global'
  tags: tags
  properties: {
    groupShortName: 'drgjob'
    enabled: true
    emailReceivers: empty(alertEmail)
      ? []
      : [
          {
            name: 'job-owner'
            emailAddress: alertEmail
            useCommonAlertSchema: true
          }
        ]
  }
}

// a run that ends in failure
resource jobFailed 'Microsoft.Insights/scheduledQueryRules@2023-03-15-preview' = {
  name: 'alert-${jobName}-failed'
  location: location
  tags: tags
  properties: {
    displayName: 'Nightly DRG job failed'
    severity: 1
    enabled: true
    evaluationFrequency: 'PT15M'
    windowSize: 'PT30M'
    scopes: [workspaceId]
    criteria: {
      allOf: [
        {
          query: 'ContainerAppSystemLogs_CL | where ContainerJobName_s == "${jobName}" | where Reason_s has_any ("JobFailed", "ContainerTerminated")'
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
      actionGroups: [actionGroup.id]
    }
  }
}

// no run has started for more than 25 hours (the job is daily at 02:00 UTC)
resource jobMissed 'Microsoft.Insights/scheduledQueryRules@2023-03-15-preview' = {
  name: 'alert-${jobName}-missed'
  location: location
  tags: tags
  properties: {
    displayName: 'Nightly DRG job missed its run'
    severity: 1
    enabled: true
    evaluationFrequency: 'PT1H'
    windowSize: 'PT1H'
    scopes: [workspaceId]
    criteria: {
      allOf: [
        {
          query: 'ContainerAppSystemLogs_CL | where TimeGenerated > ago(3d) | where ContainerJobName_s == "${jobName}" | where Reason_s == "JobStarted" | summarize LastStart = max(TimeGenerated) | where isnull(LastStart) or LastStart < ago(25h)'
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
      actionGroups: [actionGroup.id]
    }
  }
}

// a run that has been going for over an hour without completing
resource jobOverrun 'Microsoft.Insights/scheduledQueryRules@2023-03-15-preview' = {
  name: 'alert-${jobName}-overrun'
  location: location
  tags: tags
  properties: {
    displayName: 'Nightly DRG job over 1 hour'
    severity: 2
    enabled: true
    evaluationFrequency: 'PT15M'
    windowSize: 'PT2H'
    scopes: [workspaceId]
    criteria: {
      allOf: [
        {
          query: 'ContainerAppSystemLogs_CL | where TimeGenerated > ago(2h) | where ContainerJobName_s == "${jobName}" | where Reason_s in ("JobStarted", "JobCompleted") | summarize Started = max(iff(Reason_s == "JobStarted", TimeGenerated, datetime(null))), Completed = max(iff(Reason_s == "JobCompleted", TimeGenerated, datetime(null))) | where isnotnull(Started) and isnull(Completed) and Started < ago(1h)'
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
      actionGroups: [actionGroup.id]
    }
  }
}

output actionGroupId string = actionGroup.id
