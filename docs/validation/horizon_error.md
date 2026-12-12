# Forecast error at the day-ahead and week-ahead horizons (DRG-244)

Module: `drg.analysis.horizon_error`. Tests: `tests/test_horizon_error.py`.

## Inputs

* the actual demand: `timestamp`, `neighbourhood_id`, `demand_kwh`;
* the forecasts, one row per target half-hour and horizon: `timestamp`, `neighbourhood_id`, `horizon`
  (`day_ahead` or `week_ahead`) and `forecast_kwh`.

`seasonal_naive_forecasts(demand)` builds the forecast table for the baseline model: the demand a day
(48 half-hours) or a week (336) before the target. Use it when the trained model has not been run at both
horizons. A target whose earlier half-hour is missing gets no forecast rather than a guess.

## Measures

The error of a forecast is `forecast - actual`, so a positive error is an over-forecast and `bias` shows
which way a forecast leans. For each neighbourhood and horizon:

| measure | meaning |
|---|---|
| `mae` | mean absolute error in kWh per half-hour |
| `rmse` | root mean square error; larger than `mae` when a few half-hours are very wrong |
| `wape` | weighted absolute percentage error: sum of absolute errors over sum of demand |
| `bias` | mean error |

`wape` is used rather than the mean of percentage errors so that a half-hour with almost no demand does
not dominate the average.

## How error grows with the horizon

`horizon_error_growth` has, for each neighbourhood, the day-ahead and week-ahead `mae` and `wape`, the
growth in `mae` and the ratio of the two (a ratio of 1.5 means the week-ahead error is half as large again).
Growth is worked out on the **common targets**: only half-hours that have a forecast at both horizons. The
first week of the data has day-ahead forecasts but no week-ahead ones, and comparing across different
half-hours would hide, or invent, growth.

`horizon_error_by_half_hour` gives the same measures for each of the 48 half-hours of the day, and
`horizon_error_growth_by_half_hour` the week-ahead minus day-ahead `mae` at each one. A forecast that is
reliable on average but poor in the evening peak shows here and not in the neighbourhood totals.

## Where the week-ahead forecast is least reliable

The agreed limit is a week-ahead `wape` of **15%** (`AGREED_WAPE`). Two ranked tables, worst first:

* `horizon_least_reliable_neighbourhoods` (top 5 by default);
* `horizon_least_reliable_half_hours`, neighbourhood and half-hour pairs (top 10 by default).

`above_limit` says whether the row is over the limit. A table can contain rows that are not: ranking shows
the worst cases, the flag says whether they are bad enough to act on.

## Outputs

The six tables above as CSV, and a `horizon_error` section in `run_report.json` with the day-ahead and
week-ahead `wape` per neighbourhood, the growth ratio, the neighbourhoods and half-hours above the limit,
and the dates of the data.
