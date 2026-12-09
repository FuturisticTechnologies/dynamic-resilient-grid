# Runbook: building, scanning and publishing the images

Three images are built in ACR Tasks by the `deploy-azure` workflow: `drg-api`,
`drg-dashboard` and `drg-pipeline`. Each gets two tags: the git SHA (12 characters)
and the application version from `pyproject.toml`. `latest` is also moved.

## What the release checks

1. Build in ACR Tasks, on the registry's own build agents.
2. Trivy scans each image. The release fails on any Critical or High finding that
   has a fix (`ignore-unfixed` is on).
3. Each image must report uid 10001. The Dockerfiles run as `drg`, which is uid 10001.
4. Only then are the images rolled out.

## Accepting a finding

Add the CVE to `.trivyignore` with an owner, a reason and an expiry date. Remove
it once the base image is patched. Never ignore a finding without a date.

## Registry settings

- Anonymous pull is off and the admin user is off. Pulls use the managed identity.
- Retention (30 days of untagged manifests) needs the Premium SKU. Basic ignores
  the policy, so enable Premium before relying on it.
