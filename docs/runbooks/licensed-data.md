# Runbook: the licensed Low Carbon London extract

The licensed extract stays in the place the Data Engineer and DPO agree. It is read in
place through the managed identity, in chunks of `data.licensed.chunk_size` rows, and
only neighbourhood aggregates are written out. Peak memory stays within 8 GB.

## Switching source

Synthetic is the default and the only source CI uses. To use the licensed extract:

```bash
export DRG_DATA_SOURCE=licensed
export DRG_LICENSED_PATH=abfss://<container>@<account>.dfs.core.windows.net/<path>
python -m drg.cli run-all
```

Without `DRG_LICENSED_PATH` the run stops with an error. It never falls back to
synthetic data silently. To go back to synthetic data, set `DRG_DATA_SOURCE=synthetic`. The run report records the source and a hash of the path
(`licensed_path_sha256`), never the path itself.

## Guards in the code

- `drg.data.source.resolve_source` rejects unknown sources and a licensed run with no path.
- `drg.data.source.assert_aggregate_only` refuses any output that carries
  `LCLid`, `householdid` or `household_id`.

## Before the first licensed run

1. The Data Engineer and DPO agree the location of the extract (DRG-178).
2. The managed identity is granted read access to that location only.
3. The DPO signs off the aggregates-only output. This is not automated.
4. Record the provenance in the run report and keep it with the approval.
