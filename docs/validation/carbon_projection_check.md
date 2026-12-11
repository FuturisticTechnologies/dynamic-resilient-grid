# Carbon intensity projection against measured values (DRG-221)

Module: `drg.analysis.carbon_projection_check`. Tests: `tests/test_carbon_projection_check.py`.

## Method

1. Both series are averaged by calendar month. A month is compared only when each
   series holds at least 80% of its readings (`MIN_COVERAGE`).
2. For each overlap month the difference is `projection - measurement` in
   gCO2/kWh, with the absolute and percentage difference.
3. The **average difference** (bias), **mean absolute difference**, **mean
   absolute percentage error** and the **largest difference** with its month are
   reported for the overlap as a whole, then by calendar month and by year.
4. The years the projection covers without any overlap month are listed with the
   distance in years to the nearest overlap year.

## How far the projection can be trusted

The mean absolute percentage error sets a grade:

| error | grade | use for the projection-only years |
|---|---|---|
| up to 10% | good | level and seasonal shape |
| up to 20% | usable with caution | level only, with the error shown as a range |
| above 20% | not reliable | scenario input only, never quoted as measured |

The statement written to the run report (`trust_statement`) always says that the
overlap accuracy is *carried back* to the earlier years and cannot be shown for
them. If the error grows with distance from the overlap, look at `error_by_year`
before relying on it.

## Outputs

`carbon_projection_by_month.csv`, `carbon_projection_seasonal_bias.csv`,
`carbon_projection_by_year.csv`, and a `carbon_projection_check` section in
`run_report.json` with the summary, the grade, the projection-only years, the
statement and the dates of the data.
