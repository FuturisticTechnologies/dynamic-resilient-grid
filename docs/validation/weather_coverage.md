# Weather series gap and coverage analysis (DRG-222)

Module: `drg.analysis.weather_coverage`. Tests: `tests/test_weather_coverage.py`.

## Checks

* **Missing hours** -- hours absent from the hourly Open-Meteo series, or present with no value.
* **Implausible values** -- outside the plausible range in `drg.data.validation`
  (-20 to 40 C) or a single-hour spike of more than 8 C that the series returns
  from. A sustained jump (a weather front) is not flagged.

Consecutive flagged hours form one **gap**.

## How gaps are filled and labelled

| provenance | when |
|---|---|
| `observed` | the reading as supplied |
| `interpolated` | gap of up to 3 hours with a good reading on both sides: straight line between them |
| `climatology` | longer gap, or one at the start or end of the series: mean of the same hour in the same calendar month over the good readings |
| `unfilled` | no value could be supplied (a month and hour with no good reading) |

Every filled row keeps the original reading, the filled value, the provenance and
the length of its gap, and the run fails (`check_labels`) if a changed value is
still labelled `observed`.

## Outputs

* `weather_gaps_by_month.csv` -- hours, missing, implausible, hours filled by each
  method, share filled and longest gap per month.
* `weather_gap_log.csv` -- one row per gap with start, end, hours, reason and method.
* `weather_filled_values.csv` -- every filled value with its provenance label.
* `run_report.json` section `weather_coverage` with the counts and the dates of the data.

## Note on the current feed

`build_temperature_series` in `drg.data.external_apis` interpolates the hourly
archive onto half-hours and tags the result `open-meteo-era5` throughout, so a
bridged gap there is not distinguishable from a reading. Run this analysis on the
hourly archive, before that step, to see which hours were not readings.
