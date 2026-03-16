# Defender for Cloud (DRG-195)

`infra/azure/defender.bicep` turns on Standard-tier Defender plans for:

- Containers
- Storage accounts
- Key Vault
- Resource Manager

The deploy workflow deploys it at subscription scope, before the resource group deployment. `DRG_ALERT_EMAIL` (repository variable) is the address that receives Defender alerts.
