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

// Verify these location ids in the portal before relying on them: the alert needs at least two.
var ukLocations = [
  'emea-gb-db3-azr'
  'emea-gb-ldn-azr'
]
