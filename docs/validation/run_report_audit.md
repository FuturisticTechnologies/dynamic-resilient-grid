# Run report completeness audit (DRG-232)

Module: `drg.analysis.run_report_audit`. Tests: `tests/test_run_report_audit.py`.

## What the report must hold

| item | keys checked |
|---|---|
| config stamp | `master_seed`, `config_hash`, `package_version`, `run_started` |
| provenance | a record count for each source: lcl, weather, ev_assumptions, heat_pump_assumptions, carbon_intensity |
| parameter audit | `status` (passed, passed with open items or failed), `n_parameters`, `n_unsourced` |
| data dates | `data_period.start` and `data_period.end` in every analyst section |

## Statuses

* **present**: the item is there and filled in.
* **incomplete**: the key is there but empty, a count is zero or not a number, a status
  word is unknown, a date is not a date or the start is after the end, or the parameter
  audit lists parameters without a source (`open_items`).
* **missing**: the section or key is not in the report.

## Outputs

`run_report_audit.csv` lists every item with its status and a short detail, and a
`run_report_audit` section in `run_report.json` gives the counts, `pct_present`, the open
items and the date of the audit. The section is not audited itself, so a second run gives
the same answer.

## How to use it

Run the audit after all analyst tasks have written their sections. Any item listed in
`open_items` should be fixed, or explained in the run notes, before the report is shared.
`unexpected_sources` shows provenance entries outside the expected list, which usually
means a source was renamed.
## Errors

A report file that does not exist or is not valid JSON stops the audit with an error. An
empty report is not treated as an empty audit: that would look like nothing was wrong.
