# Load factor and diversity factor by neighbourhood (DRG-224)

Module: `drg.analysis.load_diversity`. Tests: `tests/test_load_diversity.py`.

## Definitions

* **Load factor** = mean demand / peak demand over the baseline data. It is also
  given by season. A half-hour with fewer than half of the registered households
  reporting is left out, because it understates both the mean and the peak.
* **Diversity factor** = sum of the households' own maximum demands / the maximum
  demand of the group.
* **ADMD** is reported alongside: group peak (kW) per registered household.

## Two ways to get the diversity factor

| `diversity_method` | when | how |
|---|---|---|
| `household peaks` | a table of each household's own highest half-hour is supplied | `sum(own maxima) / group peak` |
| `assumed household maximum` | only the neighbourhood table exists | `households x 6 kW / group peak` |

The second is an **implied** figure. The 6 kW household maximum is an assumption
(`ASSUMED_HOUSEHOLD_MAX_KW`), so the figure moves in proportion to it. Use the
household peaks from the Low Carbon London readings when they are available.

## Working ranges and flags

`TYPICAL_RANGES` holds a working range for each factor (load factor 0.30 to 0.55;
diversity 2 to 5). The ranges are placeholders to confirm against current DNO
planning guidance before the figures are quoted, and the run report carries that
caveat in `range_source`. A neighbourhood outside either range is flagged
`below` or `above`, with an explanation built from its own numbers:

* low load factor with a peak far above the 95th percentile -> a few extreme half-hours;
* low load factor otherwise -> evening-peaked domestic load;
* high load factor -> unusually flat demand;
* low diversity with fewer than 50 homes -> small group;
* other diversity flags -> the household maximum or smoothing in the series.

## Outputs

`load_diversity_factors.csv`, `load_factor_by_season.csv` and a `load_diversity`
section in `run_report.json` (ranges, source, flagged neighbourhoods with their
explanations, methods used, dates of the data).
