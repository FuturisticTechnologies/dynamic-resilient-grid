# Year-on-year demand growth by neighbourhood (DRG-223)

Module: `drg.analysis.demand_growth`. Tests: `tests/test_demand_growth.py`.

## Measures

For each neighbourhood and year, from the half-hourly demand:

* **mean daily demand** (kWh), the average of the daily totals;
* **mean daily peak** (kWh), the average of each day's highest half-hour;
* **annual peak** (kWh), the single highest half-hour, reported on its own because
  one extreme day cannot be split into weather and trend;
* **mean heating degrees**, using a base of 15.5 C on the daily mean temperature.

A year is compared with its neighbours only when it has at least 330 usable days
(a day needs 40 of its 48 half-hours; a day with a few gaps is scaled to 48).

## Separating weather from the trend

Daily demand is fitted as `level(year) + slope x heating degrees`. Then, from one
year to the next:

```
total change      = change in the annual mean
weather effect    = slope x change in mean heating degrees
underlying change = change in level(year)
total = weather + underlying          (exact; the residual column checks it)
```

A cold winter raises the total but not the underlying change. The slope is
estimated within years, so a year-on-year trend does not leak into it.

## Ranking

`rank_underlying` orders the neighbourhoods by the mean yearly underlying growth
(1 = fastest). `rank_total` orders them on the unadjusted growth, so a difference
between the two ranks shows where weather has been flattering or hiding growth.

## Outputs

`demand_growth_annual.csv`, `demand_growth_decomposition.csv`,
`demand_growth_ranking.csv`, and a `demand_growth` section in `run_report.json`
with the ranking, the complete years used and the dates of the data.

## Limits

* With two or three years of data the underlying growth rests on one or two
  year-pairs. Treat the ranking as a first view, not a forecast.
* The weather slope is one straight line in heating degrees; it does not model
  cooling, wind or solar gain.
