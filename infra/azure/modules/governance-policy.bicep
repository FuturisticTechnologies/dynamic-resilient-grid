// Governance guardrails for rg-drg-<env> (DRG-194): required tags, storage
// SKU limits and secure transfer.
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

// SKU limit (built-in "Allowed storage account SKUs"): redundant or locally
// redundant general-purpose SKUs only, no premium or legacy tiers.
@description('Storage account SKUs that DRG may use.')
param allowedStorageSkus array = [
  'Standard_LRS'
  'Standard_ZRS'
  'Standard_GRS'
  'Standard_RAGRS'
]

var allowedStorageSkuDefinitionId = '/providers/Microsoft.Authorization/policyDefinitions/7433c107-6db4-4ad1-b57a-a76dce0154a1'

resource storageSkuAssignment 'Microsoft.Authorization/policyAssignments@2022-06-01' = {
  name: 'drg-${environmentName}-storage-sku'
  properties: {
    displayName: 'DRG storage accounts use approved SKUs only'
    policyDefinitionId: allowedStorageSkuDefinitionId
    enforcementMode: enforcementMode
    parameters: {
      listOfAllowedSKUs: {
        value: allowedStorageSkus
      }
    }
  }
}

// Insecure storage (built-in "Secure transfer to storage accounts should be
// enabled"). Denied once enforce is true; audited until then.
var secureTransferDefinitionId = '/providers/Microsoft.Authorization/policyDefinitions/404c3081-a854-4457-ae30-26a93ef643f9'

resource secureTransferAssignment 'Microsoft.Authorization/policyAssignments@2022-06-01' = {
  name: 'drg-${environmentName}-secure-transfer'
  properties: {
    displayName: 'DRG storage accounts must require secure transfer'
    policyDefinitionId: secureTransferDefinitionId
    enforcementMode: enforcementMode
    parameters: {
      effect: {
        value: effect
      }
    }
  }
}
