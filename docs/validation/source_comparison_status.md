# Weather source comparison: status

Comparison engine: `drg.data.source_comparison` (day-by-day difference, flags above tolerance,
monthly summary). Tested in `tests/test_source_comparison.py`.

## Status of the comparison run

**Not run.** The environment used for this check has one historical temperature source and no second source
for carbon intensity, so there is nothing to compare yet.

| Variable | Sources in the code | Can compare now? | What is needed |
|---|---|---|---|
| Temperature | Open-Meteo ERA5 archive (historical, used by the heat-pump check); OpenWeatherMap (current and forecast) | No | A historical OpenWeatherMap series over the same days (needs a paid key and an archive fetch that the code does not yet make). |
| Carbon intensity | National Grid ESO Carbon Intensity API (national and regional) | No | A second carbon source for the same region and days. |

## Proposed tolerances (not agreed)

* Temperature: 1.0 °C daily mean difference.
* Carbon intensity: 25 gCO₂/kWh daily mean difference.

## Recommendation (provisional)

Use Open-Meteo ERA5 for the heat-pump cold-versus-mild check (DRG-151). It is the only historical temperature source
in the code, so it is the one the check already uses. This recommendation holds until a second source is run.
Confirm it after the comparison is possible.
