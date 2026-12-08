# Runbook: data licence guardrails

The Low Carbon London (LCL) extract is licensed for study 7857. Raw smart-meter
data must never reach the repository, a container image, or a log.

## What is blocked

- **Git**: `.gitignore` rejects LCL-named files and `data/**/*.csv` and
  `data/**/*.parquet`. The pre-commit hook and the CI job `licence-guard` run
  `scripts/check_licensed_data.py`, which rejects LCL-named data files and
  files whose header matches the LCL layout.
- **Images**: `.dockerignore` excludes `data/` and `logs/`. Images carry code
  and configuration only.
- **Logs and artifacts**: hold aggregates only.

## Working without the licensed data

The repo and CI run on synthetic data:

```bash
python -m drg.cli run-all --offline
```

Switching to licensed data is a configuration change, not a code change (see
DRG-178).

## Setup

```bash
pip install pre-commit && pre-commit install
python scripts/check_licensed_data.py --all    # should print "licence guard: clean"
```

## If the guard fires

1. Do not commit the file, and do not rename it to get past the guard.
2. Move it under `data/` outside git, or delete it.
3. Tell the DPO if the file came from the licensed extract.

The DPO reviews these controls (DRG-168 acceptance).
