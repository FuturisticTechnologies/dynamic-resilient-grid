# Runbook: API readiness and start-up

The API loads its artifacts when it starts, and only then takes traffic (DRG-207).

## What loads

| Artifact | Loader | Missing means |
|---|---|---|
| Processed demand window | `_demand()` | `python -m drg.cli ingest` has not run |
| Stress thresholds | `_thresholds()` | computed from the demand window, so fails with it |
| Champion model | `_bundle()` | `python -m drg.cli train` has not run |

`load_artifacts()` in `src/drg/api/main.py` runs the three loaders at start-up and records
which failed. Failed loads are not cached, so a later call retries.

## Probes

| Probe | Path | Meaning |
|---|---|---|
| Liveness | `/health` | the process is up. Always 200 unless the process is stuck. |
| Readiness | `/ready` | 200 with `time_to_ready_s` once every artifact loads. 503 with the reason until then. |

Container Apps sends traffic to a replica only after `/ready` returns 200. A replica with
a missing artifact stays up but not ready, so no user sees a failure from it.

## Reading the 503

The body's `detail` names each missing artifact and its reason, for example
`Artifacts not loaded: demand: Processed demand not found. Run: python -m drg.cli ingest`.
The same text is logged as a warning on every failed `/ready` check.

## Time to ready

A successful start logs `API ready after <n>s`. The KQL query
`docs/queries/time-to-ready.kql` reads these lines from the Container Apps console logs.
A rising time-to-ready means the artifact share is slow or the model is getting larger.

## Front Door

`/health` and `/ready` are exempt from the Front Door header check (DRG-203), because the
probes do not come through Front Door. Anyone who reaches `/ready` directly learns only
which artifacts are missing.
