# Imputed half-hours: effect on demand totals and stress frequency (DRG-242)

Module: `drg.analysis.imputation_impact`. Tests: `tests/test_imputation_impact.py`.

## Inputs

The cleaned demand table with `timestamp`, `neighbourhood_id`, `demand_kwh` and `is_imputed`. The
loader sets `is_imputed` on every half-hour it filled by interpolation (short gaps) or replaced after an
outlier was removed. Longer gaps are not filled, so they never appear here.

## What is counted

| column | meaning |
|---|---|
| `half_hours`, `imputed`, `share_imputed` | readings, how many are imputed, and the share |
| `longest_run` | the most imputed half-hours in a row; a run is broken by a missing stretch of time, not only by a real reading |

## With and without

Each figure is worked out on every value as supplied (`with`) and on the real readings only (`without`):

| figure | columns | tolerance applied to |
|---|---|---|
| demand total | `total_with_kwh`, `total_without_kwh`, `imputed_kwh`, `imputed_share_of_total` | the imputed share of the total |
| mean demand | `mean_with_kwh`, `mean_without_kwh`, `mean_difference_share` | the shift in the mean, as a share of the mean without |
| stress frequency | `stress_share_with`, `stress_share_without`, `stress_share_difference` | the change in the share of half-hours at stress |

The total falls when values are taken out simply because there are fewer of them, which is why the mean
is reported as well: it shows whether the imputed values were typical of the neighbourhood or pulled the
level up or down.

Unless thresholds are passed in, each version has its own stress threshold (95th percentile of the
demand it contains), so the difference in stress frequency includes any movement in the threshold. Pass
the baseline thresholds to see only the effect of the imputed values themselves.

## Agreed tolerance

| figure | tolerance |
|---|---|
| demand total and mean demand | 2% (`TOLERANCE_DEMAND_SHARE`) |
| stress frequency | 0.5 percentage points (`TOLERANCE_STRESS_SHARE`) |

`reasons` lists which figures are above tolerance (`demand_total`, `demand_mean`, `stress_frequency`) and
`above_tolerance` is true when any is. Both tolerances can be passed to `write_imputation_report`.

## Outputs

`imputation_impact.csv` and an `imputation_impact` section in `run_report.json` with the imputed share per
neighbourhood, the neighbourhoods above tolerance with their reasons, and the dates of the data.

A neighbourhood with every half-hour imputed has no version without; its `without` figures are empty and
it is not flagged on them. It will normally still be flagged on the imputed share of the total.
