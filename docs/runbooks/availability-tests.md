# Availability tests for the DRG dashboard and API (DRG-197)

Application Insights runs two standard tests every 5 minutes from UK locations:

- `avail-<env>-api` checks `/health` on the API
- `avail-<env>-dash` checks `/_stcore/health` on the dashboard

The alert `alert-<env>-availability` fires when 2 or more locations fail in the same 5 minute window, and sends to the job alert action group.

Monthly availability per environment is in `docs/queries/monthly-availability.kql`.

Before relying on the alert, check the two UK location ids in `availability.bicep` in the portal. The alert needs at least two.
