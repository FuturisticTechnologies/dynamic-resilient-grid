# Runbook: base image rebuilds

The three DRG images (`drg-api`, `drg-dashboard`, `drg-pipeline`) are built on
`python:3.12-slim`, pinned by digest in `docker/Dockerfile.*` (DRG-205). The pin is what
makes builds reproducible; the weekly rebuild is what keeps them patched.

## How it works

`.github/workflows/base-image-rebuild.yml` runs every Monday at 05:00 UTC, and on demand
from the Actions tab (`Run workflow`).

1. **resolve-base** asks Docker Hub for the current digest of `python:3.12-slim` and
   rewrites the `ARG PYTHON_BASE=` line in every Dockerfile if it has moved
   (`scripts/pin_base_image.py`).
2. **test-and-scan** runs the test suite, builds the three images with `--pull`, and
   scans each for Critical and High vulnerabilities with Trivy (`--ignore-unfixed`,
   `.trivyignore` applied). Any finding fails the job.
3. **open-pin-pr** runs only when the digest moved. It pushes `bot/base-image-<digest>`,
   opens a pull request and turns on auto-merge. Merging to `main` runs
   `deploy-azure.yml`, which deploys the rebuilt images to dev.

If the digest has not moved, nothing is deployed, because the base is unchanged.

## The 30-day rule

Every running image is at most one week behind its base: the weekly check always
resolves the current digest. A failed check shows as a red run in Actions. Two weeks of
red runs is the signal to investigate, because images are then drifting.

## When the rebuild fails

| Failure | What to do |
|---|---|
| `resolve-base` cannot reach Docker Hub | Re-run the workflow. Pins are unchanged, so nothing is lost. |
| Tests fail on the new base | Read the failing test. Fix the code, or pin the previous digest by reverting the Dockerfile line and opening a PR. |
| Trivy finds a Critical or High issue | Check whether a fixed base exists. If not, add the CVE to `.trivyignore` with a dated reason, as the deploy workflow does. |
| Auto-merge is blocked | Check branch protection and the required checks on the pull request. |

## Pinning by hand

Run `python scripts/pin_base_image.py --check` to see whether the pins are stale without
changing anything. Exit code 1 means the pins are behind the tag.
