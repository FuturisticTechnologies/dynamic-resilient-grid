# Data lineage register (DRG-235)

Module: `drg.analysis.lineage_register`. Tests: `tests/test_lineage_register.py`.

## The register

One row per step that makes a value, with these columns:

| column | meaning |
|---|---|
| `step_id` | short unique name |
| `stage` | `raw`, `clean`, `aggregate`, `model` or `dashboard` |
| `description` | what the step produces |
| `inputs` | step ids it reads, separated by semicolons; none for a raw source |
| `provenance` | `measured`, `published`, `derived`, `modelled` or `assumed` |
| `status` | `open` (not documented or not checked) or `closed` |
| `owner` | who can answer questions about the step |
| `note` | for an open step, why it is open |

`validate_register` lists the problems that stop a trace from being trusted: duplicate or
missing ids, unknown stage or label, a raw source with inputs, any other step without
inputs, and an input that is not in the register.

## What it answers

For each dashboard value (`trace_dashboard_values`):

* the raw sources it comes from;
* the **weakest provenance label** in its lineage: measured is the strongest, then
  published, derived, modelled and assumed. A value is only as strong as the weakest
  label it depends on;
* the open steps on the way, and how many.

Across the register: all open steps, steps no dashboard value uses (`unused_steps`, often
dead code or a missing link), steps with no owner or an open step with no note
(`undocumented_steps`), and the number of steps per label.

## Outputs

`lineage_register.csv`, `lineage_dashboard_values.csv`, `lineage_undocumented_steps.csv`,
`lineage_provenance_counts.csv` and a `lineage_register` section in `run_report.json`,
dated with the run date. A register that is not consistent is not reported.

## Reading the result

A dashboard value that depends on an `assumed` step should say so where it is shown. Open
steps behind a value should be closed, or named in the notes, before the value is quoted
outside the project.
## Keeping it up to date

Add a row when a new source, step or dashboard value is added, and change `status` to
`closed` only when the step is documented and has been checked. Run the report after each
change; a new `unused_steps` entry usually means a link is missing in `inputs`.
