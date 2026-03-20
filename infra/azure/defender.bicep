// Microsoft Defender for Cloud plans for the DRG subscription (DRG-195).
//
// Subscription-scoped, so deploy it with `az deployment sub create`, not
// into the resource group that main.bicep targets.
targetScope = 'subscription'

resource containersPlan 'Microsoft.Security/pricings@2024-01-01' = {
  name: 'Containers'
  properties: {
    pricingTier: 'Standard'
  }
}

resource storagePlan 'Microsoft.Security/pricings@2024-01-01' = {
  name: 'StorageAccounts'
  properties: {
    pricingTier: 'Standard'
  }
}

resource keyVaultPlan 'Microsoft.Security/pricings@2024-01-01' = {
  name: 'KeyVaults'
  properties: {
    pricingTier: 'Standard'
  }
}

resource armPlan 'Microsoft.Security/pricings@2024-01-01' = {
  name: 'Arm'
  properties: {
    pricingTier: 'Standard'
  }
}
