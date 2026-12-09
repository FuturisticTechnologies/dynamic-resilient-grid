# Runbook: log ingestion cost

Log Analytics bills by what is ingested. Three controls keep it in check (DRG-204).

## Table plans

| Table | Plan | Why |
|---|---|---|
| `AppTraces` | Basic | high volume, no alert or workbook reads it |
| `AppDependencies` | Basic | high volume, no alert or workbook reads it |
| `AppRequests`, `AppExceptions` | Analytics | used by the 5xx and 503 alerts and the workbook |
| `ContainerAppSystemLogs_CL`, `ContainerAppConsoleLogs_CL` | Analytics | used by the nightly job and data-quality alerts |
| `AzureDiagnostics` | Analytics | Front Door WAF log queries (`alert-drg-waf-block-spike`) |

Basic tables cannot be used by alert rules, so do not move a table to Basic if an
alert queries it. Check `docs/runbooks/observability.md` before changing a plan.

## Daily cap

The workspace has a daily cap set by `dailyLogCapGb` in `infra/azure/main.bicep`.
Dev uses 2 GB (`infra/azure/parameters/dev.json`). `-1` means no cap. When the cap is
reached, the workspace stops ingesting until the day resets, so the cap must sit above
normal use.

## 80% alert

`alert-drg-log-ingestion-80pct` (severity 3) fires when billable ingestion for the day
passes 80% of the cap. It reads the `Usage` table, which lags a few hours, so it warns
early rather than at the cap. It goes to the same action group as the nightly job alerts.

## Sampling

Adaptive sampling is not switched on. The API, dashboard and pipeline images do not
include an Application Insights SDK; Container Apps sends their telemetry through the
environment connection string. Sampling must therefore be set in the SDK once one is
added. When it is, exceptions (`AppExceptions`) must never be sampled out.

## Measuring

Run `docs/queries/log-ingestion-by-table.kql` in the workspace to see ingestion per
table per day. Review it each month and after any new logging change.
