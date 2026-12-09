# Runbook: dev container

The dev container gives a ready-to-run DRG environment in VS Code or GitHub Codespaces
(DRG-210). It matches the tools CI uses, so a passing local run means a passing CI run.

## Start

1. **VS Code:** clone the repo, open it, and choose *Dev Containers: Reopen in Container*.
2. **Codespaces:** choose *Code > Codespaces > Create codespace on development*.

The first start runs `.devcontainer/post-create.sh`. It:

1. installs `requirements.txt` and `requirements-dev.txt`, then the package in editable mode;
2. fails if a licensed smart-meter file is tracked (`scripts/check_licensed_data.py --all`);
3. builds the synthetic dataset with `python -m drg.cli ingest --offline`, with no network;
4. runs `pytest tests -q`.

A new user goes from clone to a passing test run in under 15 minutes on a 4 vCPU host.

## Licensed data

The container never includes licensed Low Carbon London data. Do not copy the extract into
the container. The synthetic fallback is what the container runs on. Licensed data stays
under the rules in `docs/runbooks/licensed-data.md`.

## Running it again

`pytest tests -q` repeats the test run. To rebuild the synthetic data, run
`python -m drg.cli ingest --offline --force`. To redo the whole set-up, use
*Dev Containers: Rebuild Container*.

## Changing the tools

The container and CI must use the same tools. When `requirements-dev.txt` changes, the
container picks it up on its next rebuild. Keep the Python version in
`.devcontainer/devcontainer.json` the same as the CI matrix's newest version.
