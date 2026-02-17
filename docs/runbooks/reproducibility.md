# Runbook: reproducibility check

`repro.yml` runs every night at 04:00 UTC, after the 02:00 production run. It runs
the offline pipeline twice on synthetic data, in separate folders, and compares:

- `reports/run_report.json` and `reports/model_metrics.json`, by hash, after
  removing volatile fields (`generated_at`, `started_at`, `finished_at`,
  `created_at`, `runtime_seconds`, `elapsed_seconds`);
- `reports/sensitivity_grid.parquet`, by hash of the bytes.

It fails on any difference, or if a run takes more than one hour (AC-01). The
summary (`repro_summary.json`) is uploaded as an artifact kept for 90 days (AC-15).

## When it fails

1. Open the `reproducibility-summary` artifact and read `differences` and `over_limit`.
2. Run `python scripts/repro_check.py --out /tmp/repro` locally to reproduce it.
3. A difference usually means an unseeded random source or a new volatile field.
   Seed it, or add the field to `VOLATILE_KEYS` if it is genuinely not a result.
4. Runtime over one hour means the pipeline is slower than AC-01 allows. Profile
   before changing the limit.
