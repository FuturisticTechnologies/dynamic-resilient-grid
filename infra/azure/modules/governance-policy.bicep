// Governance guardrails for rg-drg-<env> (DRG-194).
//
// Every policy is assigned in audit mode first (DoNotEnforce): non-compliant
// resources are reported in Azure Policy and nothing is blocked. Set
// enforce = true once compliance is clean, to deny them.

@description('Environment name, used to name the policy assignments.')
param environmentName string

@description('false = audit only (DoNotEnforce); true = deny non-compliant resources.')
param enforce bool = false

var enforcementMode = enforce ? 'Default' : 'DoNotEnforce'
var effect = enforce ? 'Deny' : 'Audit'

// Require-tag policy (built-in "Require a tag on resources"), one assignment per tag.
var requireTagDefinitionId = '/providers/Microsoft.Authorization/policyDefinitions/871b6d14-10aa-478d-b590-94f262ecfa99'
var requiredTags = [
  'project'
  'environment'
  'owner'
]

resource requiredTagAssignments 'Microsoft.Authorization/policyAssignments@2022-06-01' = [for tag in requiredTags: {
  name: 'drg-${environmentName}-tag-${tag}'
  properties: {
    displayName: 'DRG resources must have the ${tag} tag'
    policyDefinitionId: requireTagDefinitionId
    enforcementMode: enforcementMode
    parameters: {
      tagName: {
        value: tag
      }
    }
  }
}]
