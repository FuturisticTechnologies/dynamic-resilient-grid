# Runbook: deploying the API and dashboard

`deploy-azure` rolls out new image tags to `ca-drg-<env>-api` (0 to 5 replicas,
scaled at 40 concurrent requests) and `ca-drg-<env>-dash` (1 to 3 replicas, sticky
sessions, scaled at 20 concurrent requests). Both are HTTPS only.

## Approval

The deploy job runs in the GitHub environment named after the target. Protect the
`prod` environment with required reviewers. Only the DevOps lead approves app releases.

## Smoke test and rollback

After the rollout, `scripts/smoke_apps.sh` polls `/health` on the API and
`/_stcore/health` on the dashboard. The defaults are 20 attempts 15 seconds apart;
override them with `SMOKE_ATTEMPTS` and `SMOKE_DELAY_SECONDS`. If either stays
unhealthy, the job reactivates the previous revision of each app and fails.

## Manual rollback

The apps run in single-revision mode, so only one revision takes traffic at a time.
Reactivating an older revision is the rollback; it does not need a new image.

```bash
az containerapp revision list -n ca-drg-prod-api -g rg-drg-prod -o table
az containerapp revision activate -n ca-drg-prod-api -g rg-drg-prod --revision <name>
```
