# Runbook: GitHub OIDC sign-in to Azure

CI/CD signs in to Azure with short-lived OIDC tokens. There is no client secret
anywhere: not in the repository, the workflows, or app settings (NFR-10).

## How it is wired

- `infra/azure/modules/federated.bicep` creates one federated identity
  credential per GitHub subject on the `id-drg-<env>` identity.
- `infra/azure/main.bicep` supplies two subjects:
  - `repo:<owner>/<repo>:environment:<env>` for jobs that declare an
    `environment:` (the deploy jobs, which carry the prod approval gate);
  - `repo:<owner>/<repo>:ref:refs/heads/main` for jobs with no environment
    (the weekly training and promotion gate).
- The workflows request `id-token: write` and call `azure/login@v2`.

## Repository variables

Set these once per repository (or per GitHub environment):

| Variable | Value |
|---|---|
| `AZURE_CLIENT_ID` | Client id of the workload identity (`id-drg-<env>`) |
| `AZURE_TENANT_ID` | Entra tenant id |
| `AZURE_SUBSCRIPTION_ID` | Subscription id that holds `rg-drg-<env>` |

They are identifiers, not secrets, so they live in variables rather than secrets.

## Checking the sign-in

1. Run `deploy-azure` or `model-deploy` from `main` with the target environment.
2. If `azure/login` fails with `AADSTS70021` (no matching federated credential),
   the subject in the failing job does not match one of the two above. Add a
   subject to `main.bicep` and redeploy the template.
3. Confirm the identity holds only the roles in `main.bicep`: AcrPull,
   Storage Blob and File Data Contributor, and Key Vault Secrets User.

## Who can get a token (DRG-209)

Each environment has its own identity, and each identity federates only the GitHub
subjects listed below:

| Environment | Subjects |
|---|---|
| dev, test | `environment:<env>` and `ref:refs/heads/main` |
| prod | `environment:prod` only |

Prod has no branch subject. A job on `main` that does not declare `environment: prod`
therefore cannot get a prod token, and the environment's approval rules apply to every
prod token. Pull requests from forks never receive secrets or OIDC tokens: the jobs that
sign in to Azure either run on `push`/`workflow_dispatch` or check
`github.event.pull_request.head.repo.full_name == github.repository` first.

Workflows must keep `permissions: contents: read` at the top, and grant `id-token: write`
only to the jobs that sign in to Azure.
