# Reproducibility check (DRG-231)

Module: `drg.analysis.reproducibility`. Tests: `tests/test_reproducibility.py`.

## What is checked

A full run is wrapped as `run(seed) -> {output name: DataFrame}`. The check does three things:

1. **Same seed twice.** Every output is compared cell by cell. The default tolerance is
   zero (bit for bit); `rtol` and `atol` can be set when a platform or library change makes
   floating point noise acceptable. Each output is `identical`, `within tolerance`,
   `different` or `missing in one run`.
2. **A different seed.** The run is repeated with `master seed + 1` (or a seed that is
   given). The outputs that use randomness must change.
3. **Seed-insensitive outputs.** Outputs that stay the same under a new seed are listed.
   Cleaned input or thresholds legitimately do; an output that should be random but is
   listed means the seed is not reaching that step.

## Verdict

* `reproducible` is true when no output differs or is missing on the repeat run.
* `seed_has_an_effect` is true when at least one output changed with the other seed.
* The stage seeds from the master seed come from `sub_seeds`, which uses
  `numpy.random.SeedSequence.spawn` on the sorted stage names, so adding or reordering
  stages in a caller does not move the others unless a name is added.

## Outputs

`reproducibility_same_seed.csv`, `reproducibility_other_seed.csv` and a `reproducibility`
section in `run_report.json` with both seeds, the tolerances, the verdict and the date of
the run. `load_output_folder` compares two saved output folders of earlier runs.

## Limits

The check shows that two runs on the same machine agree. It does not prove the same
result on another machine, Python or library version; record those in the run report
config stamp (DRG-232).

## When the same seed gives different outputs

Look first at the outputs named in `outputs_that_changed_on_repeat`. Usual causes are a
generator created without the seed, a draw from the global numpy state, iteration over a set,
or a parallel step that draws in a changing order. Fix the source and re-run the check; do
not widen the tolerance to hide it.
