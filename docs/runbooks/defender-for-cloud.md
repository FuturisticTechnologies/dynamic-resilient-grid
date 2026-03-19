# Defender for Cloud (DRG-195)

`infra/azure/defender.bicep` turns on Standard-tier Defender plans for:

- Containers
- Storage accounts
- Key Vault
- Resource Manager

The deploy workflow deploys it at subscription scope, before the resource group deployment. `DRG_ALERT_EMAIL` (repository variable) is the address that receives Defender alerts.

## Alert routing

Alerts go to the security contact (`default`) by email. Routing them into the DRG action group is a follow-up: the security contact does not target action groups, so it needs a bridge such as a Logic App.

## High recommendations

Each High recommendation must be fixed or formally accepted before the release that enables it. Record accepted risks in the runbook with the owner and review date.
