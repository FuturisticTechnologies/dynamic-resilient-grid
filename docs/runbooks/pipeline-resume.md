# Resuming the nightly pipeline (DRG-202)

`drg run-all` checkpoints every stage: ingest, EDA, features, train, stress, scenarios, heat-pump weather and explain. Each finished result is pickled under `artifacts/reports/checkpoints/`, and `manifest.json` records the finished stages and a fingerprint of the configuration.

## Retry after a failure

```bash
python -m drg.cli run-all --resume
```

- Stages that finished under the same configuration are reused from their checkpoints.
- The stage that failed, and every stage after it, re-runs.
- If the configuration changed, every stage re-runs.
- Without `--resume` (the default) every stage runs, and the checkpoints are rewritten.

`run_report.json` lists `stages.reused` and `stages.rerun`, so you can see which stages were reused and which were re-run.

## Notes

- Checkpoints are pickled. Only resume from a checkpoint directory this pipeline wrote.
- The fingerprint covers the configuration file and the equipment profile. It does not detect changes to the code, so after a code change run without `--resume`.
