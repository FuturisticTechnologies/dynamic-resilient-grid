# Smart-meter data completeness (DRG-216)

Module: `drg.analysis.data_completeness`. Tests: `tests/test_data_completeness.py`.

## Definition

A half-hour is **complete** when every household registered in the neighbourhood
reported a reading (`n_households_reporting >= n_households_registered`). Other
half-hours are gaps and are classed as:

| status | meaning |
|---|---|
| `partial` | some households reported, some did not |
| `no_readings` | the row exists but no household reported |
| `missing_row` | the half-hour is absent from the table |

## Outputs

| table | grain |
|---|---|
| `data_completeness_by_neighbourhood.csv` | one row per neighbourhood |
| `data_completeness_by_month.csv` | neighbourhood by calendar month |
| `data_completeness_by_half_hour.csv` | neighbourhood by half-hour of the day (0-47) |

Each carries `share_complete`, `agreed_minimum` and `below_agreed`. A summary is
added to `run_report.json` under `data_completeness` with the `data_period`
(first and last date) of the data analysed.

## Agreed coverage level

`AGREED_COVERAGE = 0.95`: at least 95% of a neighbourhood's half-hours must be
complete. The level is a parameter (`minimum=`) so the agreed figure can change
without code changes.

## Running it

```python
from drg.analysis.data_completeness import write_completeness_report
write_completeness_report(demand, "artifacts/reports")
```

`demand` is the neighbourhood table in the data contract layout. Both
`n_households_registered` and `n_households_reporting` are required.

## Limits

* The grid assumes a regular half-hourly index. The March and October clock
  changes are audited separately (DRG-234).
* Read `periods` beside `share_complete` before comparing months: the first and
  last month of an extract are usually partial.
