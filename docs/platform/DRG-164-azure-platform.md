# DRG-164: Azure platform, CI/CD and model release pipeline

Parent epic for delivering DRG on Azure as designed in DRG-SAD-001.
It covers infrastructure as code, keyless CI/CD, the nightly analysis job,
gated blue/green model releases, observability and licence-safe operation.

## Components

| Area | Component | Where it lives |
|---|---|---|
| Infrastructure | Bicep templates for every Azure resource | `infra/azure` |
| Identity | User-assigned identity `id-drg-<env>`, GitHub OIDC | `infra/azure/modules/federated.bicep` |
| Images | `drg-api`, `drg-dashboard`, `drg-pipeline` | `docker/` |
| Apps | Container Apps for the API and dashboard | `infra/azure/modules/containerapps.bicep` |
| Nightly job | `cj-drg-pipeline` on the shared file share | `infra/azure/modules/containerapps.bicep` |
| Models | Azure ML training, promotion gate, blue/green endpoint | `infra/aml`, `pipelines/`, `src/drg/mlops` |
| Observability | Log Analytics and Application Insights | `infra/azure/modules/monitoring.bicep` |
