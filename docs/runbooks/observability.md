# Runbook: observability and alerts

Logs from every workload go to Log Analytics with 30-day retention. Application
Insights is workspace-based and uses the same workspace.

## Alert rules

| Rule | Fires when | Severity |
|---|---|---|
| `alert-drg-5xx-spike` | more than 10 responses with 5xx (other than 503) in 15 minutes | 2 |
| `alert-drg-503-spike` | more than 5 responses with 503 in 15 minutes | 1 |
| `alert-drg-data-quality` | a `DATA QUALITY WARNING` line appears in the last 2 hours | 2 |
| `alert-<job>-failed`, `-missed`, `-overrun` | see `nightly-job.md` | 1 or 2 |

Alerts go to the action group created with the nightly job rules.

Table plans, the daily ingestion cap and the 80% cost alert are in `log-cost.md`.

## Operations workbook

The `DRG operations` workbook shows API latency and errors, container starts (cold
starts), nightly job runs over 14 days, and endpoint availability. Open it from the
Application Insights component.

## Not covered by Azure alerts

- A failed model release is reported in GitHub Actions (`model-deploy`), not in Azure.
  Watch the workflow summary or enable GitHub notifications.

## Checking the queries

The queries depend on table and column names (`AppRequests`, `ContainerAppSystemLogs_CL`,
`ContainerAppConsoleLogs_CL`, `AppAvailabilityResults`). Run each one in the workspace
once after the first deployment and fix any name that differs.
