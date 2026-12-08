// Azure Front Door (Premium) profile and public endpoint in front of the API and
// dashboard (DRG-203). Origins and routes live in frontdoor-routes.bicep because they
// need the Container Apps FQDNs, which are only known after the apps are deployed.
param tags object
param profileName string
param endpointName string
param wafPolicyName string
param workspaceId string

@description('Requests per client IP per minute allowed on POST /scenario.')
param scenarioRateLimitPerMinute int = 30

@description('Requests per client IP per minute allowed on every other path.')
param apiRateLimitPerMinute int = 300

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

// Web application firewall: Microsoft managed rules (OWASP core rule set and bot
// protection) in prevention mode, so matched requests are blocked, not just logged.
resource wafPolicy 'Microsoft.Network/FrontDoorWebApplicationFirewallPolicies@2024-02-01' = {
  name: wafPolicyName
  location: 'global'
  tags: tags
  sku: {
    name: 'Premium_AzureFrontDoor'
  }
  properties: {
    policySettings: {
      enabledState: 'Enabled'
      mode: 'Prevention'
      requestBodyCheck: 'Enabled'
    }
    customRules: {
      rules: [
        {
          // scenario runs are the expensive call, so they get the tightest limit
          name: 'RateLimitScenarioPost'
          priority: 10
          enabledState: 'Enabled'
          ruleType: 'RateLimitRule'
          rateLimitDurationInMinutes: 1
          rateLimitThreshold: scenarioRateLimitPerMinute
          matchConditions: [
            {
              matchVariable: 'RequestMethod'
              operator: 'Equal'
              matchValue: [
                'POST'
              ]
            }
            {
              matchVariable: 'RequestUri'
              operator: 'Contains'
              matchValue: [
                '/scenario'
              ]
            }
          ]
          action: 'Block'
        }
        {
          // every other request, counted per client IP
          name: 'RateLimitAll'
          priority: 20
          enabledState: 'Enabled'
          ruleType: 'RateLimitRule'
          rateLimitDurationInMinutes: 1
          rateLimitThreshold: apiRateLimitPerMinute
          matchConditions: [
            {
              matchVariable: 'RequestUri'
              operator: 'Contains'
              matchValue: [
                '/'
              ]
            }
          ]
          action: 'Block'
        }
      ]
    }
    managedRules: {
      managedRuleSets: [
        {
          ruleSetType: 'Microsoft_DefaultRuleSet'
          ruleSetVersion: '2.1'
          ruleSetAction: 'Block'
        }
        {
          ruleSetType: 'Microsoft_BotManagerRuleSet'
          ruleSetVersion: '1.0'
        }
      ]
    }
  }
}

// every path on the endpoint goes through the WAF policy
resource securityPolicy 'Microsoft.Cdn/profiles/securityPolicies@2024-02-01' = {
  parent: profile
  name: 'sp-waf'
  properties: {
    parameters: {
      type: 'WebApplicationFirewall'
      wafPolicy: {
        id: wafPolicy.id
      }
      associations: [
        {
          domains: [
            {
              id: endpoint.id
            }
          ]
          patternsToMatch: [
            '/*'
          ]
        }
      ]
    }
  }
}

// WAF decisions and access logs go to the same Log Analytics workspace as the apps
resource frontDoorDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'diag-frontdoor'
  scope: profile
  properties: {
    workspaceId: workspaceId
    logs: [
      {
        category: 'FrontDoorWebApplicationFirewallLog'
        enabled: true
      }
      {
        category: 'FrontDoorAccessLog'
        enabled: true
      }
    ]
  }
}

// the id the API checks on every forwarded request (X-Azure-FDID header)
output frontDoorId string = profile.properties.frontDoorId
output profileId string = profile.id
output endpointHostName string = endpoint.properties.hostName
output wafPolicyId string = wafPolicy.id
