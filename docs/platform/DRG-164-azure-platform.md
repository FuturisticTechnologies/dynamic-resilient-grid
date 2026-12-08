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

## Backlog map (part 1)

| Ticket | Scope |
|---|---|
| DRG-166 | Keyless identity: OIDC federated credentials, managed identity roles, Key Vault references |
| DRG-167 | CI on every PR: ruff, black, offline tests on Python 3.10 to 3.12, coverage |
| DRG-168 | Licence guardrails: no raw smart-meter data in the repo or images |
| DRG-169 | Build, scan and publish the three images with ACR Tasks |
| DRG-170 | Container Apps deployment pipeline, with approval and smoke test |
| DRG-171 | Nightly job `cj-drg-pipeline` with failure alerting |
| DRG-172 | Weekly model retraining and the promotion gate |

## Backlog map (part 2)

| Ticket | Scope |
|---|---|
| DRG-173 | Blue/green release to `drg-forecast` with a live smoke test and auto-rollback |
| DRG-174 | Storage hardening and the UK South policy |
| DRG-175 | Observability: workbook and alert rules |
| DRG-176 | Reproducibility check: run-all twice and compare reports |
| DRG-177 | Cost controls: budgets and scale-to-zero checks |
| DRG-178 | Secure execution path for the licensed extract |
| DRG-179 | Offline mode: degradation when external APIs fail |
| DRG-180 | Environment promotion (dev, test, prod) and the ops runbook |

## Acceptance criteria status

- AC-15 to AC-16, AC-01: demonstrated offline by CI (synthetic data).
- AC-17 (weekly retraining with the gate) and AC-18 (live blue/green swap):
  need the Azure subscription (DP-02) and a live endpoint. Not yet demonstrated.
- AC-19 (seven unattended nightly runs): needs a running `cj-drg-pipeline`.

## Ordering

Infrastructure and identity come first (DRG-166, DRG-174). CI and licence guards
(DRG-167, DRG-168) gate everything after them. Images (DRG-169) precede the app
and job deployments (DRG-170, DRG-171). Model release (DRG-172, DRG-173) depends
on the storage and identity work. Operations (DRG-175 to DRG-180) come last.

## Checking the work without Azure

The offline suite runs on any machine with the project installed:

```bash
pip install -r requirements-dev.txt && pip install --no-deps -e .
pytest tests -q
```

Workflow and Bicep contracts are covered by `tests/test_workflows.py` and
`tests/test_infra.py`. They read the files only, so they need no subscription.

## Operating notes

- Deployment steps and troubleshooting: `docs/AZURE.md`.
- OIDC sign-in: `docs/runbooks/github-oidc.md`.
- Required CI checks: `docs/runbooks/branch-protection.md`.
- Storage key rotation: `docs/runbooks/storage-key-rotation.md`.

## Open items

- DP-02: Azure subscription, needed before AC-17, AC-18 and AC-19 can be shown.
- Branch protection must be applied in GitHub settings (see the runbook).
- Repository variables `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`
  must be set before the first OIDC sign-in.
