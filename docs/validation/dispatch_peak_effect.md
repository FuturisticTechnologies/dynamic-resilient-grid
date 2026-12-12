# Dispatch effect on neighbourhood peak demand (DRG-240)

Module: `drg.analysis.dispatch_peak_effect`. Tests: `tests/test_dispatch_peak_effect.py`.

## Inputs

Two demand tables for the same neighbourhoods and dates, each with `timestamp`,
`neighbourhood_id` and `demand_kwh`:

* the **baseline** run, without the modelled battery and flexible-load dispatch;
* the **dispatched** run, with it.

Half-hours present in only one run are left out of every comparison and counted in the run report
(`unmatched_half_hours`), so a short run cannot make a peak look lower than it was.

## What it answers

| question | table | how |
|---|---|---|
| How much did dispatch lower each neighbourhood's peak? | `dispatch_peak_by_neighbourhood` | highest half-hour in each run; reduction in kWh and as a percentage of the baseline peak |
| On which days did the peak move rather than fall? | `dispatch_peak_by_day`, `dispatch_peak_moves` | the daily peak of each run; the day is `moved` when the reduction is within tolerance but the peak sits in a different half-hour |
| Where did dispatch make no difference? | `dispatch_footprint` | `no_difference` is true when not one half-hour changed by more than the tolerance |

Each day is classed as one of:

| class | meaning |
|---|---|
| `fell` | the daily peak is lower by more than the tolerance (whether or not it is in the same half-hour) |
| `moved` | the height is within tolerance but the peak is in a different half-hour: it shifted, it did not fall |
| `unchanged` | same height, same half-hour |
| `rose` | the daily peak is higher with dispatch |

`peak_moves` groups the `moved` days by the half-hour the peak left and the half-hour it arrived at
(for example 18:00 to 19:00 on 12 days), which is where a new, later peak needs attention.

## Tolerance

A change of 0.01 kWh or less in a half-hour is treated as rounding (`TOLERANCE_KWH`). Without it,
floating-point noise in a run that dispatch did not touch is reported as a tiny rise or fall.

## Outputs

`dispatch_peak_by_neighbourhood.csv`, `dispatch_peak_by_day.csv`, `dispatch_peak_moves.csv`,
`dispatch_footprint.csv`, and a `dispatch_peak_effect` section in `run_report.json` with the reduction per
neighbourhood, the number of days the peak moved, the neighbourhoods with no difference, and the dates
of the data used.

## Reading the result

* A neighbourhood whose `effect` is `unchanged` at the neighbourhood level but whose days are mostly
  `moved` has not gained anything from dispatch: the peak is as high as before, only later or earlier.
* A neighbourhood that is in `no_difference` should be checked before it is taken as a finding. Either
  it has no battery or flexible load in the scenario, or the dispatch run was not applied to it.
* The comparison is only as good as the pairing: both runs must use the same weather, the same
  households and the same dates, or part of the change comes from something other than dispatch.
