# Small-number suppression check (DRG-217)

Module: `drg.analysis.small_number_check`. Tests: `tests/test_small_number_check.py`.

## Rule

A neighbourhood half-hour value is **suppressed** when fewer than
`MIN_HOUSEHOLDS = 10` households reported in that half-hour. The count behind a
value is `n_households_reporting` (the meters that reported), not the registered
count. When a table has no reporting count the registered `n_households` is used
instead, which can only understate how small a half-hour is.

## What the check produces

| output | content |
|---|---|
| `small_number_suppressed_half_hours.csv` | every half-hour below the minimum, with its count |
| `small_number_summary.csv` | per neighbourhood: suppressed half-hours, smallest, median and 5th percentile count |
| `small_number_dataset_scan.csv` | one row per output or dashboard dataset scanned |

`run_report.json` gets a `small_number_check` section with the data dates, the
number of suppressed half-hours, the datasets that carry a suppressed value and
`no_suppressed_value_published`.

## Confirming nothing suppressed is published

`scan_datasets` looks in every parquet table in the report folder (and any extra
table, such as the dashboard demand file) for a row whose neighbourhood and
timestamp are in the suppressed set and that holds a value in a demand column.
A table with no half-hourly neighbourhood values, such as the stress summary, is
listed as not checkable instead of being passed silently.

`apply_suppression` blanks the value columns for suppressed half-hours and adds a
`suppressed` flag. Use it before writing any table that reaches the dashboard.

## Running it

```python
from drg.analysis.small_number_check import load_published_datasets, write_suppression_report
datasets = load_published_datasets("artifacts/reports", {"dashboard_demand": "data/processed/neighbourhood_demand.parquet"})
write_suppression_report(demand, datasets, "artifacts/reports")
```
