# Stress event duration and clustering (DRG-226)

Module: `drg.analysis.stress_clustering`. Tests: `tests/test_stress_clustering.py`.

## Input

A table of stress events as written by `drg.stress.detection.stress_events`
(`neighbourhood_id`, `start`, `end`, `duration_hours`). `end` is the timestamp of
the last stressed half-hour, which runs for 30 minutes after that time.

For scenarios, `scenario_events` finds events in each demand column of a scenario
table (for example `base_kwh` and `electrified_kwh`) against the **baseline**
thresholds, so a scenario that raises demand shows more and longer events.

## Length

`duration_table` gives the number of events, mean, median and longest length per
neighbourhood and the count in each class: up to 1 h, 1-2 h, 2-3 h, over 3 h.

## Closeness and clusters

For every event the gap since the end of the previous event in the same
neighbourhood is measured. Events no more than `CLUSTER_GAP_HOURS = 24` apart form a
**cluster**. `clustering_summary` gives the events and clusters per neighbourhood,
the share of events that sit in a cluster of two or more, the largest cluster and
the median gap.

## When events happen

`profile_by` gives the share of events by `season`, `weekday` and `temperature_band`
(temperature at the start of the event, from `attach_temperature`). The weekday
table carries the even share (1/7) for comparison.

## Baseline against scenarios

`compare_scenarios` has one row per scenario with the number of events, mean and
longest length, clusters, share of events in clusters, winter and weekend share, and
the change from the baseline (`events_vs_baseline_x`, `mean_hours_change`,
`cluster_share_change_pp`).

Reading it: longer events and a falling cluster share can go together. When
shoulders either side of two nearby events cross the threshold the events join, so
the count stays the same while the length grows. Look at length and clustering
together, not either alone.

## Outputs

`stress_event_durations.csv`, `stress_event_clusters.csv`,
`stress_clustering_by_scenario.csv`, `stress_events_by_season.csv`,
`stress_events_by_weekday.csv` (and `stress_events_by_temperature_band.csv` when
weather is supplied) and a `stress_clustering` section in `run_report.json`.
## Limits

* The 24 hour cluster gap is a working choice. Try 12 and 48 hours before reading a
  cluster count as a finding.
* Events are counted per neighbourhood; a cluster does not mean the neighbourhoods
  were stressed together. Compare start times across neighbourhoods for that.
* Temperature is the value at or just before the start of the event, so an event that
  runs into a warmer afternoon is still placed in the colder band.
