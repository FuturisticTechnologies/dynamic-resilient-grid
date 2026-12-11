# P95 threshold stability (DRG-225)

Module: `drg.analysis.threshold_stability`. Tests: `tests/test_threshold_stability.py`.

## What is recomputed

The stress threshold is each neighbourhood's 95th percentile of demand
(`drg.stress.detection.compute_thresholds`). Here it is recomputed from:

* **each calendar year** on its own (`yearly_thresholds`): the P95, how far it sits
  from the full-period P95 and the change on the year before. A year with fewer
  than 330 days is shown but not compared;
* **windows of 30, 60, 90, 180 and 365 days** (`window_thresholds`), a new window
  starting every 30 days. A window with less than 90% of its half-hours is skipped.

## How movement is measured

For each neighbourhood and window length:

| column | meaning |
|---|---|
| `n_windows` | windows of that length that fit in the data |
| `spread_pct` | (highest window P95 - lowest) / full-period P95 |
| `max_abs_dev_pct` | largest distance of any window P95 from the full-period P95, in percent |
| `judged` | at least two windows, so stability can be seen |

## Recommendation

`recommend_window` returns the **shortest length that keeps every neighbourhood
within the tolerance** (`TOLERANCE_PCT = 5`) of the full-period threshold. When no
judged length does, it says so and recommends using the full period. This is the
expected result when demand is growing: windows then differ because the demand
changed, not because the window was short, and the trend analysis (DRG-223) should
be read alongside.

## Reading the results

* With a yearly cycle, windows shorter than a year see only part of the cycle, so
  the 30 to 180 day thresholds follow the season. A year-long window sees all of it.
* With less than two years of data no 365-day window can be judged; the table then
  says `judged = False` and the recommendation falls back to shorter lengths, which
  should be treated with care.

## Outputs

`p95_stability_by_year.csv`, `p95_stability_by_window.csv`,
`p95_window_per_neighbourhood.csv` and a `p95_stability` section in
`run_report.json` (reference thresholds, largest yearly deviation, recommendation,
dates of the data).
## Use in the stress analysis

The stress threshold is estimated on a fixed baseline window and then held. If the
recommended window is shorter than the baseline in use, the baseline can be shortened
without moving thresholds by more than the tolerance; if it is longer, the baseline
in use is shorter than the evidence supports and stress frequencies inherit that
uncertainty. Quote the tolerance whenever a stress frequency is compared across runs.
