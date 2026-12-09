# Runbook: running without the external APIs

The pipeline calls three external feeds: Open-Meteo (weather), OpenWeatherMap (weather,
only when keyed) and the Carbon Intensity API. The app must still work when any of them
is down, and it must never show an old value as current (NFR-06, FR-05).

## What happens when a feed fails

| Feed | Retry | Result label |
|---|---|---|
| Any API call | up to 4 attempts with exponential backoff (1 to 12 s) | error after 4 attempts |
| Carbon intensity, live | none from the cache, always a fresh request | `source: unavailable` (regional part also sets `regional_source`) |
| Weather, live | falls back from OpenWeatherMap to Open-Meteo, then `unavailable` | `source: unavailable` |
| Weather, history | gaps filled from the synthetic generator | `source: synthetic` |
| Carbon, history | climatology proxy or synthetic | `climatology-proxy` or `synthetic` |

Live values never come from the 6-hour HTTP cache, so a cached reading is never shown
as current. Filled history rows are tagged with the source that filled them.

## Checking it

CI job `offline-degradation` runs `tests/test_offline_degradation.py` with the network
blocked (`unshare --net`). It covers timeouts that recover, persistent 429/500/503
responses, and the labels on offline results.

Run the same check locally:

```bash
python -m pytest tests/test_offline_degradation.py -q
```

## Offline pipeline run

```bash
python -m drg.cli run-all --offline --no-lstm
```

`--offline` makes no external calls at all. Use it for CI and for demonstrations.
