# Neighbourhood assignment rule (DRG-144)

Traces to FR-03, BR-01, BR-15, NFR-05, AC-15; assumption AS-01. Builds on DRG-29.

## Rule
1. Key = BLAKE2b-64 of `"<salt>|<household id>"` (salt: `data.assignment_salt`).
2. Households sorted by (key, id); row order and randomness play no part.
3. The first `n_neighbourhoods x households_per_neighbourhood` are kept and dealt round-robin to `N01..Nn`; the rest are excluded.

## Outputs
- `data/interim/neighbourhood_assignment_<config_hash>.csv` (`household_id, neighbourhood_id, config_hash`) and a `.json` sidecar with settings and group sizes.
- `run_report.json` -> `neighbourhood_assignment` (rule text, settings, hash, table path, `table_matches_config`).

## Config hash
SHA-256 (first 12 hex) of the sorted JSON of algorithm, salt, group count and group size. Any change gives a new table name.

## Reproducibility test (AC-15)
`tests/test_deterministic_assignment.py` runs the aggregation twice (second run on shuffled rows, and across fresh Python processes) and asserts bit-identical output and identical table bytes.

## Limitation (AS-01)
Neighbourhoods are a statistical proxy for LV feeders. Stress figures hold per group but cannot be mapped to a physical asset.

## Analyst audit
`python scripts/audit_assignment.py` reports reproducibility, salt sensitivity and group balance.

## Note
The assignment table is written by the LCL loader. The synthetic fallback builds groups directly, so `table_matches_config` is `false` on synthetic runs.
