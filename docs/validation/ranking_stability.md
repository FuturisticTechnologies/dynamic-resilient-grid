# Neighbourhood ranking stability across scenarios (DRG-233)

Module: `drg.analysis.ranking_stability`. Tests: `tests/test_ranking_stability.py`.

## Question

If the scenario changes (for example more EVs or heat pumps), do the same neighbourhoods
still come out as the most often stressed?

## Input

A table with `scenario`, `neighbourhood_id` and `stress_frequency` (share of half-hours
under stress, 0 to 1), one row per scenario and neighbourhood. One scenario is the
baseline (`baseline` unless named otherwise). A neighbourhood that is not in every scenario
is left out and the number left out is reported. Fewer than five neighbourhoods in common
is an error.

## Measures, each scenario against the baseline

* **Spearman rho** of the stress frequencies; 0.90 or more is called stable.
* **Kendall tau** (concordant minus discordant pairs); a second view that is less
  affected by one large move.
* **Top group overlap**: the top fifth of neighbourhoods (at least one) in the baseline,
  and the share of it still in the top fifth in the scenario.
* **Rank move**: the largest and mean change in rank. Rank 1 is the most often stressed,
  and tied neighbourhoods share the lowest rank.

Across all scenarios: the best, worst and spread of the rank of each neighbourhood, and the
neighbourhoods that are in the top group in every scenario.

## Outputs

`ranking_stability_by_scenario.csv`, `ranking_rank_range.csv`, `ranking_by_scenario.csv`
and a `ranking_stability` section in `run_report.json` with the lowest rho, the scenarios
that are not stable, the neighbourhoods always in the top group, the three most variable
neighbourhoods and the dates of the data.

## Reading the result

* Neighbourhoods in `always_in_top_group` can be targeted whichever scenario happens.
* A high rho with a low top group overlap means the order of the middle changes little but
  the leaders swap; check `rank_range` before naming priority areas.
* An unstable scenario is not an error. It says the ranking of that scenario should not be
  presented as the ranking of the baseline.
