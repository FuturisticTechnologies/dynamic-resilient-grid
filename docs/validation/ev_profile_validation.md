# EV charging profile validation (DRG-219)

Module: `drg.analysis.ev_profile_validation`. Tests: `tests/test_ev_profile_validation.py`.

## What is compared

The modelled profile is the **mean charging power per EV (kW) for each half-hour of
the day**, averaged over four weeks of the household simulation (`simulate_ev_load`)
and split into weekday and weekend. The published profile is compared in three ways:

| metric | difference | agreed tolerance |
|---|---|---|
| time of the daily peak | model minus published, in minutes, the short way round the clock | 60 minutes |
| size of the peak | percent of the published peak | 20% |
| energy charged per day | percent of the published daily energy | 15% |

The tolerances are in `TOLERANCES` and can be overridden for one run.

## The published reference

The code does not carry published numbers. Supply the reference as a CSV with the
columns in `published_ev_profile_template.csv`:

* `half_hour` -- 0 to 47, every slot once per day type;
* `day_type` -- `weekday` or `weekend` (optional; `weekday` if absent);
* `kw_per_ev` -- average charging power per vehicle, kW;
* `source` -- the study, table and edition the value comes from.

Fill the source column for every row. A run is recorded against the sources it was
given, so the figure in the run report can be traced back to a document.

## Differences above tolerance

Each is written to `ev_profile_differences.csv` with a likely cause drawn from the
model setting that moves that metric: arrival mean for peak time, charger rating
for peak size, annual mileage and miles per kWh for daily energy. The cause is a
starting point for the analyst, not a finding.

## Running it

```python
from drg.analysis.ev_profile_validation import write_ev_validation_report
write_ev_validation_report("data/external/published_ev_profile.csv", "artifacts/reports")
```
