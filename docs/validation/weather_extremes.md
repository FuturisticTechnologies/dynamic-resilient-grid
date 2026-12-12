# Cold snaps and heatwaves against the rest of the year (DRG-241)

Module: `drg.analysis.weather_extremes`. Tests: `tests/test_weather_extremes.py`.

## Inputs

* the observed hourly weather (`timestamp`, `temperature_c`), normally the Open-Meteo series;
* the modelled demand (`timestamp`, `neighbourhood_id`, `demand_kwh`) and, for the model check, the
  `temperature_c` the model used.

## Finding the extremes

Daily mean temperature is taken from the hourly series. A day counts only if at least 18 hourly
readings are present (36 half-hours for the modelled series), so a half-empty day cannot look cold
or hot. The extreme periods are the coldest and the hottest runs of **3 consecutive days**
(`WINDOW_DAYS`) by mean temperature. A run that contains a missing day is not considered. With
`count` above 1 the next-coldest and next-hottest runs are also listed; a run that shares a day with
one already chosen is the same event and is skipped.

## Demand and stress against the rest of the year

For each neighbourhood and period the table `weather_extreme_demand` gives:

| column | meaning |
|---|---|
| `half_hours`, `mean_kwh` | readings in the period and their mean demand |
| `rest_mean_kwh` | mean demand on every day outside the extreme periods |
| `demand_ratio` | period mean over rest mean |
| `stress_share`, `rest_stress_share` | share of half-hours at or above the neighbourhood's stress threshold |
| `stress_share_difference` | the difference in shares |
| `stress_ratio` | ratio of the shares; empty when the rest of the data has no stress |

The threshold is the neighbourhood's 95th percentile of demand over all the data supplied, unless
thresholds are passed in (use the baseline thresholds when the demand is a scenario).

## Are the modelled extremes in line with the observed ones?

`weather_extreme_model_check` compares each observed period with the modelled temperature. It is **in
line** when both hold:

* the modelled coldest (or hottest) run covers at least half of the observed period's days;
* the modelled mean temperature on the observed days is within 1.5 C of the observed mean.

A period that fails on the days means the model puts its extreme in the wrong place; one that fails on
the temperature means it has the right days but the wrong size.

## Outputs

`weather_extreme_periods.csv`, `weather_extreme_demand.csv`, `weather_extreme_model_check.csv`, and a
`weather_extremes` section in `run_report.json` with the periods, demand ratio and stress share
difference per neighbourhood, whether each modelled extreme is in line, and the dates of the weather.
