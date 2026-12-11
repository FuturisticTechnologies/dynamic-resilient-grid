# Heat-pump COP curve validation (DRG-220)

Module: `drg.analysis.cop_validation`. Tests: `tests/test_cop_validation.py`.

## What is compared

The input is an **observed series**: for each half-hour the outdoor temperature
(`temperature_c`) and the mean electrical load per heat pump (`hp_kw`), for
example from a metered heat-pump trial.

For the same rows the module works out the load the configured settings give:

```
kW = clip(kw_per_degree x heating degrees x daily shape x cop_reference / COP(T), 0, rated_kw) x diversity
```

using the functions the simulation itself uses (`heating_degrees`,
`heat_pump_shape`, `cop_draw_factor`), so the comparison is with the model as it
runs and not with a re-implementation.

## Output

`cop_validation_by_band.csv`, one row per temperature band
(`BAND_EDGES`, 5 degree bands from -10 to 20 C):

| column | meaning |
|---|---|
| `n`, `n_days` | half-hours and distinct days observed in the band |
| `observed_kw`, `expected_kw` | mean load observed and expected from the configured curve |
| `gap_kw`, `gap_pct` | observed minus expected, and as a percent of expected |
| `curve_cop`, `implied_cop` | configured COP at the band's mean temperature, and the COP the observed load implies |
| `heating_band`, `supported` | band is centred below the heating base temperature; band has at least 10 days of data |

`run_report.json` gets a `cop_validation` section: the gap by band, the least
supported heating band, the unsupported heating bands and the dates of the data.

## Reading the result

* **Least supported range.** The heating band with the fewest observed days is
  named. The configured curve in that range rests on assumption, not data, and
  results at those temperatures should say so.
* **Implied COP** assumes the whole gap is down to COP. In a band where units run
  at their rating the draw is capped, the implied COP is too high and the gap
  understates the shortfall.
* Bands above the heating base temperature have no expected load, so their
  percentage gap is empty.
* The shipped COP curve is flat at 3.0 (see `configs/equipment_profile.yaml`), so
  any temperature dependence in the observed series shows up as a gap.
## Worked example

With a flat configured COP of 3.0 and an observed unit that really runs at COP 2.0,
the unit draws 1.5 times what the configuration expects in every band where it is
not at its rating. The 5 to 10 C band then shows `gap_pct = 50` and
`implied_cop = 2.0`. In the test fixture two cold days sit in the `[-5, 0)` band
(unsupported) and the `[-10, -5)` band has no data at all, so the run report names
`[-10, -5)` as the least supported heating band.
