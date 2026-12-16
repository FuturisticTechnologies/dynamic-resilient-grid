# Output guard: nothing below the neighbourhood aggregate (DRG-146)

Module: `drg.data.output_guard`. Tests: `tests/test_output_guard.py`, `tests/test_licence_guard.py`.

The LCL licence allows neighbourhood aggregates only. The guard makes a household-level
value unable to leave the pipeline, instead of relying on care.

## What is checked, and where

| output | check | where |
|---|---|---|
| tables written with `write_table` | no household identifier column | `drg.utils.io` |
| report tables | no household identifier column, and values built from fewer than `MIN_HOUSEHOLDS` (10) households are blanked | `write_report_table` |
| API payloads (`/forecast`, `/stress`) | no household identifier key at any depth | `drg.api.main` |
| files in git | nothing under `data/raw/` or `data/interim/` except `.gitkeep`, and no LCL-looking file | `scripts/check_licensed_data.py --all`, CI job `licence-guard` (AC-16) |
| container images | `data/` and `logs/` excluded | `.dockerignore` |

Identifier columns are matched after lower-casing and dropping punctuation, so
`household_id`, `Household ID`, `household-id` and `LCLid` are all refused. `meter_id`,
`mpan` and `mprn` are refused too.

## Suppression

A neighbourhood half-hour built from fewer than `MIN_HOUSEHOLDS` reporting households is
suppressed: its value columns become empty and `suppressed` is `True`. The count used is
`n_households_reporting`, falling back to `n_households`. A table with no count column is
left as it is.

## Working files

`data/raw/` and `data/interim/` may hold household-level working files, so `write_table`
does not check those two folders. They are git-ignored, excluded from images, and the CI
check fails if any file in them is tracked.

Traces to: DR-05, FR-33, BR-15, AC-16, RK-08.
