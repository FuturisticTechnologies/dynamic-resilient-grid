# Outlier and anomaly screening of half-hourly demand (DRG-228)

Module: `drg.analysis.anomaly_screen`. Tests: `tests/test_anomaly_screen.py`.

## What is screened

| kind | rule |
|---|---|
| `negative` | demand below zero |
| `flat_line` | the same value (to 3 decimals) for 6 or more consecutive half-hours |
| `spike` | residual from the typical half-hour more than 8 robust deviations away |

The *typical half-hour* is the median demand for the same half-hour of the day and
day type (weekday or weekend) for that neighbourhood, so the evening peak is not
mistaken for a spike. A neighbourhood with less than two weeks of history falls back
to the robust test on the raw readings (`drg.data.lcl_loader.robust_outlier_mask`).
A half-hour has one kind only: negative, then flat line, then spike.

## Treatment

| anomaly | treatment |
|---|---|
| negative, spike | set to missing |
| flat run of 12 or more (6 h) | set to missing: a stuck meter |
| flat run of 6 to 11 | kept and flagged: genuine overnight lows can be flat for a while |

A set-missing gap of up to 6 half-hours (3 h) is interpolated; a longer gap is left
as a gap. This is the cleaning rule in `drg.data.lcl_loader`, so the screening
reports what that stage would do.

## Effect on the threshold

`p95_effect` gives, per neighbourhood, the P95 of the raw readings, the P95 of the
treated readings and the change in kWh and percent. A threshold that moves by more
than a few percent because of treatment is a threshold driven by anomalies.

## Outputs

`anomaly_list.csv` (every anomalous half-hour with its kind, treatment and the value
used instead), `anomaly_counts.csv` (by neighbourhood and month),
`anomaly_p95_effect.csv`, and an `anomaly_screen` section in `run_report.json`.
## Limits

* The spike threshold of 8 robust deviations is deliberately wide. It finds meter
  faults and data errors; it does not find a plausible but unusual day such as a
  heatwave or a bank holiday.
* A flat run at a high value is rarely genuine, but a flat run of zeros may be a real
  outage. It is treated the same way here; check the cause before restoring it.
* Counts are in half-hours, not events: a 14 half-hour flat run counts as 14.
