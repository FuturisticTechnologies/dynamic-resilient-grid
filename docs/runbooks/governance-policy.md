# Governance policy rollout (DRG-194)

The `governance-policy` module assigns Azure Policy to `rg-drg-<env>`:

| Assignment | Built-in definition | Purpose |
|---|---|---|
| `drg-<env>-tag-project` / `-environment` / `-owner` | Require a tag on resources | Every resource carries the required tags |
| `drg-<env>-storage-sku` | Allowed storage account SKUs | Limits storage to the approved SKUs |
| `drg-<env>-secure-transfer` | Secure transfer to storage accounts | Storage must require HTTPS |

## Rollout

1. Deploy with `policyEnforce` = `false` (the default). Policies only audit.
2. Check compliance per environment in the portal under Policy, Compliance, filtered to `rg-drg-<env>`.
3. Fix or tag the non-compliant resources.
4. Set `policyEnforce` to `true` in the environment parameters and redeploy. Non-compliant deployments are now denied.

The region policy (`drg-uk-region-only`, DRG-174) is separate and already enforced.
