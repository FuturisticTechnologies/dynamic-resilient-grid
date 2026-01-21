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
