# Forecast error by temperature band (DRG-229)

Module: `drg.analysis.forecast_by_temperature`. Tests: `tests/test_forecast_by_temperature.py`.

## Input

The held-out forecast (`forecast_test.parquet`: `timestamp`, `neighbourhood_id`,
`actual`, one column per model) and the outdoor temperature, either already in the
table as `temperature_c` or from a weather table (nearest hour, at most one hour away).
Stress alerts use the P95 threshold of each neighbourhood from
`stress_thresholds.json` (`load_thresholds`).

## Bands

| band | temperature |
|---|---|
| freezing | below 0 C |
| cold | 0 to 5 C |
| cool | 5 to 10 C |
| mild | 10 to 15 C |
| warm | 15 C and above |

## Error

For each band: number of half-hours, mean actual demand, **bias** (forecast minus
actual, so negative means under-prediction) in kWh and percent, MAE, RMSE, MAPE
(half-hours under 0.5 kWh left out) and the share of half-hours under-predicted.

## Do cold snaps get under-predicted?

A **cold snap** is a run of three or more days whose daily mean temperature is at or
below 2 C. `cold_snap_bias` gives the bias inside and outside cold snaps with a t
statistic. The forecast is said to under-predict in cold snaps when the bias is below
-2% of mean demand **and** t is below -2, so a small or noisy difference is not
reported as under-prediction.

## Where are alerts least reliable?

An alert is a forecast at or above the neighbourhood's P95 threshold; a stress
half-hour is an actual at or above it. Per band the table gives true and false
alerts, missed stress half-hours, precision, recall and F1. A band is **unreliable**
when recall is under 0.70 (the promotion gate's floor) or precision is under 0.70,
and is only judged when it holds at least 10 stress half-hours.

## Outputs

`forecast_error_by_band.csv`, `forecast_cold_snap_bias.csv`,
`forecast_alert_reliability.csv` and a `forecast_by_temperature` section in
`run_report.json` with the answer on cold snaps, the unreliable bands and the dates
of the data.
## Reading the tables

* A negative `bias_kwh` or `bias_pct` means the forecast is below the actual demand.
* `share_under` near 0.5 means errors are balanced; near 1.0 means the forecast is
  nearly always low in that band.
* A band with few half-hours (see `n`) should be read with care; the cold snap flag
  needs both a bias beyond 2% and a t statistic below -2.
