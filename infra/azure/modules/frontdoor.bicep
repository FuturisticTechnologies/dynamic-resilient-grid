// Azure Front Door (Premium) profile and public endpoint in front of the API and
// dashboard (DRG-203). Origins and routes live in frontdoor-routes.bicep because they
// need the Container Apps FQDNs, which are only known after the apps are deployed.
param tags object
param profileName string
param endpointName string

resource profile 'Microsoft.Cdn/profiles@2024-02-01' = {
  name: profileName
  location: 'global'
  tags: tags
  sku: {
    // Premium is required for the managed WAF rule sets and Private Link origins
    name: 'Premium_AzureFrontDoor'
  }
  properties: {
    originResponseTimeoutSeconds: 60
  }
}

resource endpoint 'Microsoft.Cdn/profiles/afdEndpoints@2024-02-01' = {
  parent: profile
  name: endpointName
  location: 'global'
  tags: tags
  properties: {
    enabledState: 'Enabled'
  }
}

// the id the API checks on every forwarded request (X-Azure-FDID header)
output frontDoorId string = profile.properties.frontDoorId
output profileId string = profile.id
output endpointHostName string = endpoint.properties.hostName
