# Ops runbook: deploy, rollback, re-runs, key rotation, 503 handling

Covers dev, test and prod. Environment names match the GitHub environments and the
resource groups `rg-drg-<env>`.

## Deploy

1. **Application** (`deploy-azure`): merge to `main`, or run it manually with the target
   environment. It builds and scans the images, deploys the Bicep, runs the smoke test,
   and starts the nightly job if asked.
2. **Promote without rebuilding** (`promote-release`): run it with the image digest that
   was verified in the source environment, and the champion model version. It copies the
   digest into the target registry and pins the apps to it. Prod asks the DevOps lead for
   approval.
3. **Model** (`model-deploy`): weekly, or manually. Prod asks the ML Engineer for approval.
   It deploys into the idle blue/green slot first, and only shifts traffic after the smoke test.

## Rollback

- **App**: reactivate the previous revision (the smoke-test step does this automatically):
  `az containerapp revision activate -n <app> -g <rg> --revision <name>`.
- **Model**: the blue/green slot still holds the incumbent. If the new slot is bad,
  `model-deploy` already restores traffic and removes it. To roll back later, redeploy the
  previous model version with `model-deploy` and `skipTraining`.
- **Pipeline job**: rerun `promote-release` with the previous digest.

## Re-runs

- **Nightly job**: `az containerapp job start -n cj-drg-<env>-pipeline -g rg-drg-<env>`.
- **Reproducibility check**: rerun `repro.yml` from the Actions tab.
- **Failed deploy**: rerun the same workflow. The deploy is idempotent for the same digest.

## Key rotation

- **Storage account key** (Files mount): follow `storage-key-rotation.md`.
- **OpenWeatherMap key**: store the new value in Key Vault secret `openweather-api-key`, then
  redeploy. The apps read it through the managed identity.
- **GitHub to Azure**: there are no secrets to rotate. OIDC tokens are short-lived. Review
  the federated credential subjects if the repository or an environment is renamed.

## 503 handling

A 503 from the API or dashboard means no replica is ready to serve.

1. Check the `alert-drg-503-spike` alert and the operations workbook (container starts).
2. Look at the last deploy. If it started within the hour, reactivate the previous revision.
3. If the API is scaled to zero, the first request starts a replica. Repeated 503s for several
   minutes mean the replica is failing to start: read its console logs.
4. For a model endpoint 503, check `drg-forecast` deployments. Only the live slot should
   have traffic. Re-run `model-deploy` if no slot is serving.

## Who to call

| Problem | Owner |
|---|---|
| Infrastructure, deploys, prod app approval | DevOps lead |
| Model release approval and gate thresholds | ML Engineer |
| Licensed data location and output sign-off | Data Engineer and DPO |
