# Runbook: cost controls

## Budgets

`budget-<base>` covers each environment's resource group. It alerts the
`alertEmail` address when actual spend reaches 50%, 80% and 100% of
`monthlyBudget` (default 150). The budget only exists when `alertEmail` is set.
Change the limit with the `monthlyBudget` parameter, and change `budgetStartDate`
to the first day of the month it should cover.

## Tags

Every module receives the `tags` object from `main.bicep` (project, environment,
workload, data classification). Filter cost by `environment` in Cost Management.

## Scale-to-zero check

```bash
scripts/verify_scale_to_zero.sh rg-drg-dev dev
```

It checks that the API has `minReplicas` 0, that the `cpu-cluster` has
`minNodeCount` 0, and that `drg-forecast` has at most one deployment left after a
release. Run it after each release, or when the bill is higher than expected.
The `az ml compute` JSON path is best-effort: confirm it once against the live cluster.

## Monthly report

`cost-report.yml` runs on the 1st at 08:00 UTC and writes last month's cost per
service for prod to the job summary and to an artifact kept 400 days (NFR-12). The
sponsor receives the report from that artifact; no email is sent automatically.
