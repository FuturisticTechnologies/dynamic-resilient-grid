// Virtual network for the DRG workload (DRG-193).
// Container Apps run in the delegated subnet; private endpoints sit in their own subnet.

@description('Azure region for the network.')
param location string
param tags object
@description('Short base name used for the network resources.')
param baseName string
@description('Address space of the workload virtual network.')
param addressPrefix string = '10.40.0.0/16'

resource vnet 'Microsoft.Network/virtualNetworks@2023-09-01' = {
  name: 'vnet-${baseName}'
  location: location
  tags: tags
  properties: {
    addressSpace: {
      addressPrefixes: [
        addressPrefix
      ]
    }
  }
}

// Container Apps environment subnet: /23 minimum, delegated to the Container Apps service.
resource acaSubnet 'Microsoft.Network/virtualNetworks/subnets@2023-09-01' = {
  parent: vnet
  name: 'snet-aca'
  properties: {
    addressPrefix: '10.40.0.0/23'
    delegations: [
      {
        name: 'aca-delegation'
        properties: {
          serviceName: 'Microsoft.App/environments'
        }
      }
    ]
  }
}

// Private endpoint subnet: network policies must be off for private endpoints.
resource peSubnet 'Microsoft.Network/virtualNetworks/subnets@2023-09-01' = {
  parent: vnet
  name: 'snet-pe'
  properties: {
    addressPrefix: '10.40.2.0/27'
    privateEndpointNetworkPolicies: 'Disabled'
  }
  dependsOn: [
    acaSubnet
  ]
}

// Private DNS zones so that the public service names resolve to the private endpoints.
var dnsZones = [
  'privatelink.blob.core.windows.net'
  'privatelink.vaultcore.azure.net'
  'privatelink.azurecr.io'
]

resource privateZones 'Microsoft.Network/privateDnsZones@2020-06-01' = [for zone in dnsZones: {
  name: zone
  location: 'global'
  tags: tags
}]

resource zoneLinks 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2020-06-01' = [for (zone, i) in dnsZones: {
  parent: privateZones[i]
  name: 'link-${baseName}'
  location: 'global'
  properties: {
    registrationEnabled: false
    virtualNetwork: {
      id: vnet.id
    }
  }
}]

output vnetId string = vnet.id
output acaSubnetId string = acaSubnet.id
output peSubnetId string = peSubnet.id
output blobZoneId string = privateZones[0].id
output vaultZoneId string = privateZones[1].id
output acrZoneId string = privateZones[2].id
