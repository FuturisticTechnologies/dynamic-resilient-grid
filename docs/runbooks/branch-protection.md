# Runbook: branch protection for CI

Merges are blocked unless CI passes. This is a repository setting in GitHub, not
something the workflows can apply themselves.

## Required status checks

Under **Settings > Branches > Branch protection rule** for `main`, tick
**Require status checks to pass before merging** and add these checks:

- `Lint, type-check and test (3.10)`
- `Lint, type-check and test (3.11)`
- `Lint, type-check and test (3.12)`
- `End-to-end pipeline smoke test`
- `Build container images`

The three test checks come from the matrix in `.github/workflows/ci.yml`. If the
matrix changes, update this list in the same pull request.

## Other settings

- Require the branch to be up to date before merging.
- Block direct pushes to `main`.
