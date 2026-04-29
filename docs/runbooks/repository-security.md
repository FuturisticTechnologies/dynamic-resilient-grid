# Repository security settings (DRG-199)

Some of these settings live in GitHub, not in the repository. Apply them in the repository settings:

1. **Secret scanning**: turn on secret scanning and push protection, so a secret is blocked before it is pushed.
2. **Workflow changes**: restrict who can change workflows. Pair this with the `.github/` rule in `CODEOWNERS`, so changes to workflows need DevOps review.
3. **Branch protection on `main`**: require a review from a code owner before merge.

The `secret-scan` workflow also scans every push and pull request with gitleaks.

Owners of `CODEOWNERS` routes:

| Path | Team |
|---|---|
| `configs/`, `src/drg/analysis/` | drg-analysts |
| `src/drg/mlops/`, `src/drg/models/`, `pipelines/` | drg-ml-engineers |
| `infra/`, `.github/`, `scripts/` | drg-devops |
