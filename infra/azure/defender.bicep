// Microsoft Defender for Cloud plans for the DRG subscription (DRG-195).
//
// Subscription-scoped, so deploy it with `az deployment sub create`, not
// into the resource group that main.bicep targets.
targetScope = 'subscription'

@description('Defender plans to enable at Standard tier. Trim this list to stay inside the cost ceiling.')
param plans array = [
  'Containers'
  'StorageAccounts'
  'KeyVaults'
  'Arm'
]

resource defenderPlans 'Microsoft.Security/pricings@2024-01-01' = [for plan in plans: {
  name: plan
  properties: {
    pricingTier: 'Standard'
  }
}]

@description('Email address that receives Defender alerts. Empty skips the security contact.')
param alertEmail string = ''

resource securityContact 'Microsoft.Security/securityContacts@2020-01-01-preview' = if (!empty(alertEmail)) {
  name: 'default'
  properties: {
    emails: alertEmail
    alertNotifications: 'On'
    alertsToAdmins: 'On'
  }
}
