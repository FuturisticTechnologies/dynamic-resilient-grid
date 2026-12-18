// ===========================================================================
// Dynamic Resilient Grid (DRG) -- Azure reference architecture
//
//   Container Registry  -> holds the api / dashboard / pipeline images
//   Storage (ADLS Gen2) -> raw + processed smart-meter data, model artifacts
//   Key Vault           -> OpenWeatherMap key and any other secret
//   Log Analytics + App Insights -> logs, traces, metrics
//   Container Apps Env  -> serverless hosting with scale-to-zero
//     - drg-api         -> FastAPI decision-support service (public)
//     - drg-dashboard   -> Streamlit dashboard (public)
//     - drg-pipeline    -> scheduled Container Apps Job (nightly retrain)
//   Azure ML workspace  -> optional managed training + model registry
//
// Deploy:
//   az group create -n rg-drg-dev -l uksouth
//   az deployment group create -g rg-drg-dev -f infra/azure/main.bicep \
//      -p infra/azure/main.parameters.json
// ===========================================================================

targetScope = 'resourceGroup'

@description('Short name used to derive every resource name (3-11 chars).')
@minLength(3)
@maxLength(11)
param namePrefix string = 'drg'

@description('Deployment environment tag and name suffix.')
@allowed(['dev', 'test', 'prod'])
param environmentName string = 'dev'

@description('Azure region for all resources.')
param location string = resourceGroup().location

@description('Container image tag to deploy (e.g. a git SHA).')
param imageTag string = 'latest'

@description('Deploy the Azure Machine Learning workspace for managed training.')
param deployMachineLearning bool = true

@description('OpenWeatherMap API key. Leave empty to rely on the key-free Open-Meteo fallback.')
@secure()
param openWeatherApiKey string = ''

@description('Latitude of the modelled network area (default: central London).')
param latitude string = '51.5072'

@description('Longitude of the modelled network area.')
param longitude string = '-0.1276'

@description('National Grid ESO Carbon Intensity region id (13 = London).')
param carbonRegionId string = '13'

@description('Minimum replicas for the API. 0 enables scale-to-zero.')
@minValue(0)
param apiMinReplicas int = 0

@description('Email address for nightly job alerts. Empty creates the rules with no receiver.')
param alertEmail string = ''

@description('Run inside a private network: VNet-integrated apps and private endpoints (DRG-193).')
param networkIsolation bool = false
@description('Governance policies: false = audit only, true = deny non-compliant resources (DRG-194).')
param policyEnforce bool = false

@description('Daily log ingestion cap in GB for the workspace. -1 means no cap (DRG-204).')
param dailyLogCapGb int = 5

@description('Monthly cost budget for the resource group, in the billing currency.')
param monthlyBudget int = 150

@description('First day of the budget period (ISO 8601, UTC).')
param budgetStartDate string = '2026-03-01T00:00:00Z'

@description('Cron expression for the nightly retraining job (UTC).')
param pipelineCron string = '0 2 * * *'

@description('GitHub repository (owner/name) allowed to sign in to the workload identity via OIDC.')
param githubRepository string = 'FuturisticTechnologies/dynamic-resilient-grid'

@description('Entra group object id for operators (log queries). Empty skips the assignment (DRG-208).')
param opsGroupId string = ''

@description('Entra group object id for ML engineers (log queries). Empty skips the assignment (DRG-208).')
param mlGroupId string = ''

@description('Entra group object id for viewers (workbooks only). Empty skips the assignment (DRG-208).')
param viewersGroupId string = ''

@description('Tags applied to every resource.')
param tags object = {
  project: 'dynamic-resilient-grid'
  environment: environmentName
  workload: 'electrification-stress-analysis'
  dataClassification: 'anonymised-research'
}

var suffix = uniqueString(resourceGroup().id, namePrefix, environmentName)
var baseName = '${namePrefix}-${environmentName}'

// ---------------------------------------------------------------------------
// observability
// ---------------------------------------------------------------------------
module monitoring 'modules/monitoring.bicep' = {
  name: 'monitoring'
  params: {
    location: location
    tags: tags
    workspaceName: 'log-${baseName}'
    appInsightsName: 'appi-${baseName}'
    dailyCapGb: dailyLogCapGb
  }
}

// ---------------------------------------------------------------------------
// public edge: Front Door profile and WAF (DRG-203). The profile comes first
// because the apps need its id; the origins and routes follow the apps below.
// ---------------------------------------------------------------------------
module frontDoor 'modules/frontdoor.bicep' = {
  name: 'front-door'
  params: {
    tags: tags
    profileName: 'afd-${baseName}'
    endpointName: 'ep-${baseName}'
    wafPolicyName: take('waf${replace(namePrefix, '-', '')}${environmentName}', 80)
    workspaceId: monitoring.outputs.workspaceId
  }
}

// ---------------------------------------------------------------------------
// access to logs and monitoring: Entra groups only (DRG-208)
// ---------------------------------------------------------------------------
module access 'modules/access.bicep' = {
  name: 'monitoring-access'
  params: {
    workspaceName: 'log-${baseName}'
    opsGroupId: opsGroupId
    mlGroupId: mlGroupId
    viewersGroupId: viewersGroupId
  }
  dependsOn: [
    monitoring
  ]
}

// ---------------------------------------------------------------------------
// identity used by every compute resource (no secrets in app settings)
// ---------------------------------------------------------------------------
resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'id-${baseName}'
  location: location
  tags: tags
}

// CI/CD sign-in: GitHub jobs federate as this identity (no secrets). Jobs that
// run without an environment (training, promotion gate) use the branch subject.
// Prod has no branch subject: only jobs that declare environment: prod can get a
// prod token, so a branch job can never reach production (DRG-209).
module githubOidc 'modules/federated.bicep' = {
  name: 'github-oidc'
  params: {
    identityName: identity.name
    subjects: concat(
      [ 'repo:${githubRepository}:environment:${environmentName}' ],
      environmentName == 'prod' ? [] : [ 'repo:${githubRepository}:ref:refs/heads/main' ]
    )
  }
}

// ---------------------------------------------------------------------------
// data plane
// ---------------------------------------------------------------------------
module storage 'modules/storage.bicep' = {
  name: 'storage'
  params: {
    location: location
    tags: tags
    storageAccountName: take(toLower('st${namePrefix}${environmentName}${suffix}'), 24)
    principalId: identity.properties.principalId
  }
}

module keyvault 'modules/keyvault.bicep' = {
  name: 'keyvault'
  params: {
    location: location
    tags: tags
    keyVaultName: take('kv-${namePrefix}-${environmentName}-${suffix}', 24)
    principalId: identity.properties.principalId
    openWeatherApiKey: openWeatherApiKey
  }
}

module registry 'modules/registry.bicep' = {
  name: 'registry'
  params: {
    location: location
    tags: tags
    registryName: take(toLower('cr${namePrefix}${environmentName}${suffix}'), 50)
    principalId: identity.properties.principalId
  }
}

// ---------------------------------------------------------------------------
// compute
// ---------------------------------------------------------------------------
// Existing reference so the Azure Files mount key is read here and handed to the
// secure parameter below. It is never written to a deployment output.
resource storageRef 'Microsoft.Storage/storageAccounts@2023-05-01' existing = {
  name: storage.outputs.storageAccountName
}

// ---------------------------------------------------------------------------
// network isolation: VNet, private endpoints and DNS (DRG-193)
// ---------------------------------------------------------------------------
module network 'modules/network.bicep' = if (networkIsolation) {
  name: 'network'
  params: {
    location: location
    tags: tags
    baseName: baseName
  }
}

// outbound allow-list: Azure Firewall in front of the Container Apps subnet (DRG-238)
module firewall 'modules/firewall.bicep' = if (networkIsolation) {
  name: 'firewall'
  params: {
    location: location
    tags: tags
    baseName: baseName
    firewallSubnetId: network!.outputs.firewallSubnetId
    workspaceId: monitoring.outputs.workspaceId
  }
}

module blobEndpoint 'modules/private-endpoint.bicep' = if (networkIsolation) {
  name: 'pe-storage'
  params: {
    location: location
    tags: tags
    name: 'pe-${baseName}-blob'
    targetId: storage.outputs.storageAccountId
    groupId: 'blob'
    subnetId: network!.outputs.peSubnetId
    dnsZoneId: network!.outputs.blobZoneId
  }
}

module vaultEndpoint 'modules/private-endpoint.bicep' = if (networkIsolation) {
  name: 'pe-keyvault'
  params: {
    location: location
    tags: tags
    name: 'pe-${baseName}-vault'
    targetId: keyvault.outputs.keyVaultId
    groupId: 'vault'
    subnetId: network!.outputs.peSubnetId
    dnsZoneId: network!.outputs.vaultZoneId
  }
}

module registryEndpoint 'modules/private-endpoint.bicep' = if (networkIsolation) {
  name: 'pe-registry'
  params: {
    location: location
    tags: tags
    name: 'pe-${baseName}-acr'
    targetId: registry.outputs.registryId
    groupId: 'registry'
    subnetId: network!.outputs.peSubnetId
    dnsZoneId: network!.outputs.acrZoneId
  }
}

module apps 'modules/containerapps.bicep' = {
  name: 'containerapps'
  params: {
    location: location
    tags: tags
    environmentAppName: 'cae-${baseName}'
    baseName: baseName
    imageTag: imageTag
    registryLoginServer: registry.outputs.loginServer
    identityId: identity.id
    identityClientId: identity.properties.clientId
    logAnalyticsCustomerId: monitoring.outputs.customerId
    logAnalyticsKey: monitoring.outputs.primarySharedKey
    appInsightsConnectionString: monitoring.outputs.connectionString
    storageAccountName: storage.outputs.storageAccountName
    storageAccountKey: storageRef.listKeys().keys[0].value
    fileShareName: storage.outputs.fileShareName
    apiMinReplicas: apiMinReplicas
    pipelineCron: pipelineCron
    latitude: latitude
    longitude: longitude
    carbonRegionId: carbonRegionId
    keyVaultName: keyvault.outputs.keyVaultName
    hasOpenWeatherKey: !empty(openWeatherApiKey)
    infrastructureSubnetId: networkIsolation ? network!.outputs.acaSubnetId : ''
    frontDoorId: frontDoor.outputs.frontDoorId
    frontDoorHostName: frontDoor.outputs.endpointHostName
  }
}

module frontDoorRoutes 'modules/frontdoor-routes.bicep' = {
  name: 'front-door-routes'
  params: {
    profileName: 'afd-${baseName}'
    endpointName: 'ep-${baseName}'
    apiHostName: apps.outputs.apiFqdn
    dashboardHostName: apps.outputs.dashboardFqdn
  }
}

// ---------------------------------------------------------------------------
// nightly job alerts: failure, missed run, overrun (DRG-171)
// ---------------------------------------------------------------------------
module egressAlerts 'modules/egress-alerts.bicep' = if (networkIsolation) {
  name: 'egress-alerts'
  params: {
    location: location
    tags: tags
    workspaceId: monitoring.outputs.workspaceId
    actionGroupId: jobAlerts.outputs.actionGroupId
  }
}

module jobAlerts 'modules/job-alerts.bicep' = {
  name: 'job-alerts'
  params: {
    location: location
    tags: tags
    jobName: apps.outputs.pipelineJobName
    workspaceId: monitoring.outputs.workspaceId
    alertEmail: alertEmail
  }
}

// log ingestion: alert at 80% of the daily cap (DRG-204)
module logCostAlerts 'modules/log-cost-alerts.bicep' = {
  name: 'log-cost-alerts'
  params: {
    location: location
    tags: tags
    workspaceId: monitoring.outputs.workspaceId
    actionGroupId: jobAlerts.outputs.actionGroupId
    dailyCapGb: dailyLogCapGb
  }
}

// WAF blocked-request spikes (DRG-203)
module frontDoorAlerts 'modules/frontdoor-alerts.bicep' = {
  name: 'front-door-alerts'
  params: {
    location: location
    tags: tags
    workspaceId: monitoring.outputs.workspaceId
    actionGroupId: jobAlerts.outputs.actionGroupId
  }
}

// ---------------------------------------------------------------------------
// data residency: every resource in this group must sit in UK South (DRG-174)
// ---------------------------------------------------------------------------
module regionPolicy 'modules/policy.bicep' = {
  name: 'uk-region-policy'
  params: {
    allowedLocations: [
      'uksouth'
    ]
  }
}

// ---------------------------------------------------------------------------
// governance: required tags, SKU limits, secure storage (DRG-194)
// ---------------------------------------------------------------------------
module governance 'modules/governance-policy.bicep' = {
  name: 'governance-policy'
  params: {
    environmentName: environmentName
    enforce: policyEnforce
  }
}

// ---------------------------------------------------------------------------
// app alerts and the operations workbook (DRG-175)
// ---------------------------------------------------------------------------
module appAlerts 'modules/app-alerts.bicep' = {
  name: 'app-alerts'
  params: {
    location: location
    tags: tags
    workspaceId: monitoring.outputs.workspaceId
    actionGroupId: jobAlerts.outputs.actionGroupId
  }
}

// ---------------------------------------------------------------------------
// availability tests from the UK for the API and dashboard (DRG-197)
// ---------------------------------------------------------------------------
module availability 'modules/availability.bicep' = {
  name: 'availability-tests'
  params: {
    location: location
    tags: tags
    baseName: baseName
    workspaceId: monitoring.outputs.workspaceId
    appInsightsId: monitoring.outputs.appInsightsId
    actionGroupId: jobAlerts.outputs.actionGroupId
    apiUrl: 'https://${apps.outputs.apiFqdn}'
    dashboardUrl: 'https://${apps.outputs.dashboardFqdn}'
  }
}

module workbook 'modules/workbook-deploy.bicep' = {
  name: 'operations-workbook'
  params: {
    location: location
    tags: tags
    appInsightsId: monitoring.outputs.appInsightsId
  }
}

// ---------------------------------------------------------------------------
// cost controls: monthly budget with 50/80/100% alerts (DRG-177)
// ---------------------------------------------------------------------------
module budgets 'modules/budgets.bicep' = if (!empty(alertEmail)) {
  name: 'cost-budget'
  params: {
    budgetName: 'budget-${baseName}'
    amount: monthlyBudget
    startDate: budgetStartDate
    contactEmails: [
      alertEmail
    ]
  }
}

// ---------------------------------------------------------------------------
// managed training (optional)
// ---------------------------------------------------------------------------
module aml 'modules/machinelearning.bicep' = if (deployMachineLearning) {
  name: 'machinelearning'
  params: {
    location: location
    tags: tags
    workspaceName: 'mlw-${baseName}'
    storageAccountId: storage.outputs.storageAccountId
    keyVaultId: keyvault.outputs.keyVaultId
    appInsightsId: monitoring.outputs.appInsightsId
    registryId: registry.outputs.registryId
    identityId: identity.id
  }
}

// training job guardrails: job events and the 2 hour limit alert (DRG-206)
module amlAlerts 'modules/aml-alerts.bicep' = if (deployMachineLearning) {
  name: 'aml-alerts'
  params: {
    location: location
    tags: tags
    amlWorkspaceName: 'mlw-${baseName}'
    logWorkspaceId: monitoring.outputs.workspaceId
    actionGroupId: jobAlerts.outputs.actionGroupId
  }
  dependsOn: [
    aml
  ]
}

// ---------------------------------------------------------------------------
// outputs
// ---------------------------------------------------------------------------
output apiUrl string = 'https://${frontDoor.outputs.endpointHostName}'
output dashboardUrl string = 'https://${frontDoor.outputs.endpointHostName}'
output containerRegistry string = registry.outputs.loginServer
output storageAccount string = storage.outputs.storageAccountName
output artifactShare string = storage.outputs.fileShareName
output keyVault string = keyvault.outputs.keyVaultName
output managedIdentityClientId string = identity.properties.clientId
output appInsightsConnectionString string = monitoring.outputs.connectionString
output machineLearningWorkspace string = deployMachineLearning ? aml!.outputs.workspaceName : ''
