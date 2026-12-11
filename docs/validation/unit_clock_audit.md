# Unit and clock-change consistency audit (DRG-234)

Module: `drg.analysis.unit_clock_audit`. Tests: `tests/test_unit_clock_audit.py`.

## Units

* The unit is read from the column name (`_kwh`, `_kw`) and compared with the declared
  unit. A declared column that is not in the table, or whose name says another unit, is a
  **warning**. A column that looks like energy or power (demand, load, energy,
  consumption) with no declared unit is **unclear**; counts such as `n_` columns are
  ignored.
* For half-hourly data kW is kWh multiplied by 2. For a kWh column and a kW column that
  should describe the same quantity, the median ratio must be near 2. A ratio near 1
  means one of the two labels is wrong; any other ratio is also a warning.

## Time basis

The last Sunday of March and of October are the clock-change days. On the local clock the
spring day has 46 half-hours and the autumn day 50 (the repeated hour appears twice).

| change days in the data | basis |
|---|---|
| 46 and 50 | local clock |
| 48 on each | uniform 48 (UTC or a fixed offset) |
| no change day in the data, or other counts | unclear |

Every clock-change day in the data is listed with its count against the count expected for
the detected basis. Repeated timestamps (the autumn hour on a naive local clock) are
counted, within each neighbourhood when the table has `neighbourhood_id`, because a join on
the timestamp would multiply those rows. The step between timestamps must be 30 minutes.

## Outputs

`unit_clock_audit.csv` (area, item, status, detail) and a `unit_clock_audit` section in
`run_report.json` with the time basis, the counts by status, the open items and the dates
of the data. The audit changes no data.
## What to do with a finding

* **Unit warning**: find where the column is made and correct the label or the conversion
  there; do not rescale the column in the analysis.
* **Unclear time basis**: confirm with the data provider whether the timestamps are UTC or
  local, and record the answer in the run notes. Data that does not cover a clock-change
  day cannot be classified by this check.
* **Repeated timestamps**: on a local clock, convert to UTC or add the offset before any
  join, resample or daily total.
