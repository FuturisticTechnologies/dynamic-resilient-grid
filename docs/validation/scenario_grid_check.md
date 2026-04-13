# Scenario grid coverage and monotonicity (DRG-227)

Module: `drg.analysis.grid_check`. Tests: `tests/test_grid_check.py`.

## Input

The sensitivity grid (`sensitivity_grid.parquet`): one row per pair of EV and
heat-pump adoption, with `peak_amplification_pct`, `stress_frequency_pct` and
(optionally) `monte_carlo_runs`. The expected pairs are the product of
`electrification.ev.adoption_levels` and `electrification.heat_pump.adoption_levels`
from the configuration (`levels_from_config`). Levels are rounded to six places before
they are matched.

## Coverage

`coverage_check` gives every expected pair a status: `present`, `missing` (no row) or
`duplicate` (more than one row), and flags a pair whose metric is empty.
`point_causes` lists the problem pairs with a cause. `unexpected_points` lists rows
in the grid that are not in the configured levels.

## Monotonicity

Holding one adoption fixed, a metric must not fall as the other rises. Each step
along each axis is compared with the next (`monotonic_violations`). A fall is kept in
the list with a severity:

| severity | meaning |
|---|---|
| `within noise` | the fall is no larger than the metric's run-to-run noise (0.5 for peak amplification, 0.25 for stress frequency); with one Monte Carlo run per point this is the likely cause |
| `real` | larger than the noise level; likely causes are adoption draws that are not nested between points, or a threshold that moves with the scenario |

The check **passes** when no pair is missing, duplicated or empty and there is no
`real` fall. Falls within noise are reported, not failed.

## Outputs

`scenario_grid_coverage_problems.csv`, `scenario_grid_monotonicity.csv` and a
`scenario_grid_check` section in `run_report.json` with the counts, the problem pairs
and the verdict.
## Acting on a failure

* **Missing point** -- rerun the sweep for that pair; do not interpolate it.
* **Duplicate point** -- the sweep was appended to rather than replaced; keep the newest.
* **Real fall** -- confirm that adopters at a lower level are a subset of adopters at a
  higher level (the same seed ranks households once), and that stress thresholds come
  from the baseline and are not recomputed per scenario (see `docs/validation/stress_recomputation.md`).
* **Falls within noise** -- raise `monte_carlo_runs` for the pairs involved and recheck.
