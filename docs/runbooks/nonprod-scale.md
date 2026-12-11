# Out-of-hours scale-down for dev and test (DRG-201)

`.github/workflows/nonprod-scale.yml` scales the `dashboard` Container App in `rg-drg-dev` and `rg-drg-test`:

- **18:00 UTC, Monday to Friday**: min replicas 0, so the idle dashboard scales to zero.
- **06:00 UTC, Monday to Friday**: min replicas 1, ready for the working day.

Production is never scaled: the job refuses `prod`, and the matrix only lists `dev` and `test`.

## Manual override

- Run the workflow from the Actions tab with `action` (down or up) and `environment` (dev or test).
- To stop the schedule, set the repository variable `NONPROD_SCALE_ENABLED` to `false`. Manual runs still work.

## Not covered yet

- The monthly saving report is not produced yet. Replica settings are written to the job summary so the saving can be worked out by hand.
- The dev weekend pause is not implemented.
- The API is not scaled, and "0 replicas" means min 0 with idle scale-to-zero, not a deactivated revision.
