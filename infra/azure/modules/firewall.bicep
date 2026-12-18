// Outbound allow-list for DRG (DRG-238). Azure Firewall with one application rule
// built from infra/azure/egress-allowlist.json. Anything not listed is denied and
// logged. Only deployed with network isolation (DRG-193), because the Container
// Apps subnet is what gets routed through it.

param location string
param tags object
param baseName string
@description('AzureFirewallSubnet id from the network module.')
param firewallSubnetId string
@description('Address prefix of the Container Apps subnet allowed to use the firewall.')
param acaSubnetPrefix string = '10.40.0.0/23'
param workspaceId string

var allowlist = loadJsonContent('../egress-allowlist.json')

resource fwPolicy 'Microsoft.Network/firewallPolicies@2023-09-01' = {
  name: 'fwp-${baseName}'
  location: location
  tags: tags
  properties: {
    sku: {
      tier: 'Standard'
    }
    threatIntelMode: 'Alert'
  }
}

resource egressRules 'Microsoft.Network/firewallPolicies/ruleCollectionGroups@2023-09-01' = {
  parent: fwPolicy
  name: 'drg-egress'
  properties: {
    priority: 200
    ruleCollections: [
      {
        ruleCollectionType: 'FirewallPolicyFilterRuleCollection'
        name: 'allow-drg-destinations'
        priority: 100
        action: {
          type: 'Allow'
        }
        rules: [
          {
            ruleType: 'ApplicationRule'
            name: 'allowlisted-https'
            protocols: [
              {
                protocolType: 'Https'
                port: 443
              }
            ]
            targetFqdns: [for entry in allowlist.allow: entry.fqdn]
            sourceAddresses: [
              acaSubnetPrefix
            ]
          }
        ]
      }
    ]
  }
}

resource firewallPip 'Microsoft.Network/publicIPAddresses@2023-09-01' = {
  name: 'pip-afw-${baseName}'
  location: location
  tags: tags
  sku: {
    name: 'Standard'
  }
  properties: {
    publicIPAllocationMethod: 'Static'
  }
}

resource firewall 'Microsoft.Network/azureFirewalls@2023-09-01' = {
  name: 'afw-${baseName}'
  location: location
  tags: tags
  properties: {
    sku: {
      name: 'AZFW_VNet'
      tier: 'Standard'
    }
    firewallPolicy: {
      id: fwPolicy.id
    }
    ipConfigurations: [
      {
        name: 'fw-ip'
        properties: {
          subnet: {
            id: firewallSubnetId
          }
          publicIPAddress: {
            id: firewallPip.id
          }
        }
      }
    ]
  }
  dependsOn: [
    egressRules
  ]
}

// Application and network rule logs go to the workspace, so the blocked-attempt
// alert (egress-alerts.bicep) has something to query.
resource firewallDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'diag-afw-${baseName}'
  scope: firewall
  properties: {
    workspaceId: workspaceId
    logs: [
      {
        category: 'AzureFirewallApplicationRule'
        enabled: true
      }
      {
        category: 'AzureFirewallNetworkRule'
        enabled: true
      }
    ]
  }
}

output firewallId string = firewall.id
output privateIp string = firewall.properties.ipConfigurations[0].properties.privateIPAddress
