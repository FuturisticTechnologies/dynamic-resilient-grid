// Microsoft Defender for Cloud plans for the DRG subscription (DRG-195).
//
// Subscription-scoped, so deploy it with `az deployment sub create`, not
// into the resource group that main.bicep targets.
targetScope = 'subscription'
