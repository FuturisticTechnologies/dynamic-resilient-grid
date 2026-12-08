# Runbook: the nightly job `cj-drg-<env>-pipeline`

The job runs `drg-pipeline run-all --force` at 02:00 UTC every day. It has 2 vCPU
and 4 GiB, and mounts the shared `drgdata` file share. The API and dashboard
read the run report and models it writes.

## Alerts

| Alert | Fires when | Severity |
|---|---|---|
| `alert-<job>-failed` | a run reports `JobFailed` or the container terminates | 1 |
| `alert-<job>-missed` | no run has started for 25 hours (checked hourly) | 1 |
| `alert-<job>-overrun` | a run has been going for more than 1 hour | 2 |

Alerts go to the email in the `alertEmail` parameter. An empty value creates the
rules without a receiver.

## Checking the queries

The queries read `ContainerAppSystemLogs_CL`. Check them in the workspace before
relying on them: run each query by hand against a real run and confirm the
`Reason_s` values and job name column match what the job emits.

## Manual run

```bash
az containerapp job start -n cj-drg-prod-pipeline -g rg-drg-prod
```
