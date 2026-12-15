// Virtual network for the DRG workload (DRG-193, DRG-238).
// Container Apps run in the delegated subnet, which sends all outbound traffic
// through Azure Firewall; private endpoints sit in their own subnet.

@description('Azure region for the network.')
param location string
param tags object
@description('Short base name used for the network resources.')
param baseName string
@description('Address space of the workload virtual network.')
param addressPrefix string = '10.40.0.0/16'
@description('Private IP of the Azure Firewall. Azure gives the first usable address in AzureFirewallSubnet to the firewall, so this is fixed.')
param firewallPrivateIp string = '10.40.3.4'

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

// Default route for the Container Apps subnet: every outbound packet goes to
// the firewall, which allows only the destinations in egress-allowlist.json (DRG-238).
resource egressRoute 'Microsoft.Network/routeTables@2023-09-01' = {
  name: 'rt-${baseName}-egress'
  location: location
  tags: tags
  properties: {
    disableBgpRoutePropagation: true
    routes: [
      {
        name: 'default-via-firewall'
        properties: {
          addressPrefix: '0.0.0.0/0'
          nextHopType: 'VirtualAppliance'
          nextHopIpAddress: firewallPrivateIp
        }
      }
    ]
  }
}

// Container Apps environment subnet: /23 minimum, delegated to the Container Apps service.
resource acaSubnet 'Microsoft.Network/virtualNetworks/subnets@2023-09-01' = {
  parent: vnet
  name: 'snet-aca'
  properties: {
    addressPrefix: '10.40.0.0/23'
    routeTable: {
      id: egressRoute.id
    }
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

// Azure Firewall subnet: the name is fixed by Azure, and it must be /26 or larger.
resource firewallSubnet 'Microsoft.Network/virtualNetworks/subnets@2023-09-01' = {
  parent: vnet
  name: 'AzureFirewallSubnet'
  properties: {
    addressPrefix: '10.40.3.0/26'
  }
  dependsOn: [
    peSubnet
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
output firewallSubnetId string = firewallSubnet.id
output blobZoneId string = privateZones[0].id
output vaultZoneId string = privateZones[1].id
output acrZoneId string = privateZones[2].id
