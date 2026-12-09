# Runbook: data freshness and maintenance banner

The dashboard and `/health` say how fresh the data is and whether work is in progress
(DRG-211). Both read one file, `artifacts/reports/status.json` on the artifact share.

## States

| State | Written by | Dashboard banner |
|---|---|---|
| `ok` | `run-all` finishing, or a release smoke test passing | last refresh time |
| `refreshing` | `run-all` starting | a refresh is running; data is from the last refresh |
| `failed` | `run-all` failing, or a release rolling back | last refresh failed; data is from the last good refresh |
| `maintenance` | the deploy workflow before it rolls out images | planned maintenance, with the release message |

The banner always has an icon and words, so the state is clear without colour.
If the file is missing or unreadable, the banner says the status is unknown.

## Where it is written

- `python -m drg.cli run-all` writes `refreshing`, then `ok` or `failed`.
- `scripts/write_status.py` writes the state from a release workflow. The workflow uploads
  the file to the artifact share (`artifactShare` output of `infra/azure/main.bicep`).

A failed run keeps the last successful refresh time, so the banner always tells readers
when the data was last good.

## Checking it

`curl https://<dashboard-or-api>/health` returns `data_state` and
`last_successful_refresh`. A `data_state` of `unknown` means the file is missing: run the
pipeline once, or check the upload step in the deploy workflow.
