// Availability tests for the API and the dashboard (DRG-197).
// Checks run every 5 minutes from UK locations. An alert fires when 2 or more locations fail.

@description('Azure region for the test resources.')
param location string
param tags object
@description('Short base name used in the test names.')
param baseName string
@description('Log Analytics workspace behind Application Insights.')
param workspaceId string
@description('Application Insights component the tests report to.')
param appInsightsId string
@description('Action group that receives the availability alert.')
param actionGroupId string
@description('Public base URL of the API.')
param apiUrl string
@description('Public base URL of the dashboard.')
param dashboardUrl string

@description('Seconds to wait for each probe before it counts as failed.')
param probeTimeoutSeconds int = 30

// Verify these location ids in the portal before relying on them: the alert needs at least two.
var ukLocations = [
  'emea-gb-db3-azr'
  'emea-gb-ldn-azr'
]

resource apiTest 'Microsoft.Insights/webtests@2022-06-15' = {
  name: 'avail-${baseName}-api'
  location: location
  tags: union(tags, {
    'hidden-link:${appInsightsId}': 'Resource'
  })
  kind: 'ping'
  properties: {
    SyntheticMonitorId: 'avail-${baseName}-api'
    Name: 'avail-${baseName}-api'
    Description: 'API /health from UK locations'
    Enabled: true
    Frequency: 300
    Timeout: probeTimeoutSeconds
    Kind: 'ping'
    RetryEnabled: true
    Locations: [for loc in ukLocations: {
      Id: loc
    }]
    Configuration: {
      WebTest: '<WebTest Name="api-health" Enabled="True" Timeout="${probeTimeoutSeconds}" Proxy="default" Encoding="utf-8"><Items><Request Method="GET" Version="1.1" Url="${apiUrl}/health" ThinkTime="0" Timeout="${probeTimeoutSeconds}" ParseDependentRequests="False" FollowRedirects="True" RecordResult="True" Cache="False" ResponseTimeLimit="0" Encoding="utf-8" ExpectedHttpStatusCode="200" IgnoreHttpStatusCode="False" /></Items></WebTest>'
    }
  }
}

resource dashboardTest 'Microsoft.Insights/webtests@2022-06-15' = {
  name: 'avail-${baseName}-dash'
  location: location
  tags: union(tags, {
    'hidden-link:${appInsightsId}': 'Resource'
  })
  kind: 'ping'
  properties: {
    SyntheticMonitorId: 'avail-${baseName}-dash'
    Name: 'avail-${baseName}-dash'
    Description: 'Dashboard health from UK locations'
    Enabled: true
    Frequency: 300
    Timeout: probeTimeoutSeconds
    Kind: 'ping'
    RetryEnabled: true
    Locations: [for loc in ukLocations: {
      Id: loc
    }]
    Configuration: {
      WebTest: '<WebTest Name="dashboard-health" Enabled="True" Timeout="${probeTimeoutSeconds}" Proxy="default" Encoding="utf-8"><Items><Request Method="GET" Version="1.1" Url="${dashboardUrl}/_stcore/health" ThinkTime="0" Timeout="${probeTimeoutSeconds}" ParseDependentRequests="False" FollowRedirects="True" RecordResult="True" Cache="False" ResponseTimeLimit="0" Encoding="utf-8" ExpectedHttpStatusCode="200" IgnoreHttpStatusCode="False" /></Items></WebTest>'
    }
  }
}

// Alert when two or more UK locations fail in the same 5 minute window.
resource availabilityAlert 'Microsoft.Insights/scheduledQueryRules@2023-03-15-preview' = {
  name: 'alert-${baseName}-availability'
  location: location
  tags: tags
  properties: {
    displayName: 'DRG availability: 2 or more UK locations failing'
    severity: 1
    enabled: true
    scopes: [
      workspaceId
    ]
    evaluationFrequency: 'PT5M'
    windowSize: 'PT5M'
    criteria: {
      allOf: [
        {
          query: 'AppAvailabilityResults | where TimeGenerated > ago(5m) and Success == false | summarize FailingLocations = dcount(Location) | where FailingLocations >= 2'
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

output apiTestId string = apiTest.id
output dashboardTestId string = dashboardTest.id
