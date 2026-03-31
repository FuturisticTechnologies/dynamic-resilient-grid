# Run lock and atomic publishing (DRG-196)

`drg run-all` holds `run.lock` in the report directory for the whole run. A second run started while the lock is held stops with `RunLockHeld`, so two runs never write the same artifacts.

- A lock older than 6 hours is treated as left behind by a dead run and cleared.
- `publish_directory` swaps a finished staging directory into place in one rename. A reader sees the old outputs or the new ones, never a mix.

Not done yet: the API still needs a reload to pick up new outputs without a restart.
