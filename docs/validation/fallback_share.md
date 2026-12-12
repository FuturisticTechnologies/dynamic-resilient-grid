# Fallback and synthetic value share per run and output (DRG-243)

Module: `drg.analysis.fallback_share`. Tests: `tests/test_fallback_share.py`.

## Inputs

A values table with one row per run, kind and source label:

| column | meaning |
|---|---|
| `run_id` | the pipeline run |
| `kind` | `weather`, `carbon_intensity` or `demand` |
| `source` | the label the values carried (the `source` column of the pipeline table) |
| `n_values` | how many values carried it |

`count_sources(run_id, kind, frame)` builds these rows from a pipeline table; stack the rows for each run
and kind. A table with no `source` column, or a value with no label, is counted as `unknown`.

## What is a fallback value

Each source is `real`, `fallback` or `unclassified`, by kind (`REAL_SOURCES`, `FALLBACK_SOURCES`):

| kind | real | fallback |
|---|---|---|
| weather | `open-meteo`, `open-meteo-era5`, `openweathermap`, `observed` | `synthetic`, `climatology`, `climatology-proxy`, `interpolated`, `unfilled`, `unavailable` |
| carbon_intensity | `measured`, `carbon-intensity-api` | `synthetic`, `climatology-proxy`, `interpolated`, `unavailable` |
| demand | `low-carbon-london` | `synthetic` |

A label that is on neither list is **unclassified**. It is not counted as real, and it is shown beside the
fallback share (`share_unclassified`) so that a new source label cannot hide a fallback.

## Tables

| table | one row per | what it gives |
|---|---|---|
| `fallback_share_by_input` | run and kind | real, fallback and unclassified values and the fallback share |
| `fallback_share_by_run` | run | total fallback share, the worst input, the inputs above the limit, inputs not recorded |
| `fallback_share_by_output` | run and output | the share for each output table and dashboard dataset |

## Flagging a run

The agreed limit is **10%** of fallback values (`AGREED_LIMIT`). A run is flagged (`above_limit`) when *any*
input is above it, not only when the total is: a run with a small amount of synthetic weather is still
using synthetic weather. The total share is reported too, so the two can be read together.

A run that recorded no values for an expected input is marked `incomplete` and the input is named in
`kinds_missing`. It is not flagged as above the limit, because there is nothing to count, but it is also
not passed.

## Outputs and dashboard datasets

Each output is built from some of the inputs (`OUTPUT_TABLES`, `DASHBOARD_DATASETS`). Its share is the
fallback values over all values across those inputs, pooled, so a small input does not count as much as a
large one: 10 synthetic weather values next to 1,000 real demand values is 1%, not 50%. An input the run
never recorded is named in `inputs_missing` and left out of the share. The two dictionaries can be
replaced when the pipeline changes, by passing `outputs` and `datasets` to `write_fallback_report`.

## Outputs

`fallback_share_by_input.csv`, `fallback_share_by_run.csv`, `fallback_share_by_output.csv`, and a
`fallback_share` section in `run_report.json` with the flagged and incomplete runs, the share per run, the
outputs above the limit for each flagged run, and the dates of the data.
