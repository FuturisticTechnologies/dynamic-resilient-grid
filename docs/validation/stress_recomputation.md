# Independent recomputation of stress frequency and duration

Scenario: EV 40%, heat pumps 30%, synthetic January 2013 (2 neighbourhoods, 60 households), seed 11. Recomputed from raw half-hourly values, separately from the stored outputs.

| metric               |   recomputed |    stored |   difference | matches   | note    |
|:---------------------|-------------:|----------:|-------------:|:----------|:--------|
| stress_frequency_pct |     35.8199  |  35.8199  |            0 | True      | matches |
| mean_event_hours     |      4.95044 |   4.95044 |            0 | True      | matches |
| n_stress_events      |    107       | 107       |            0 | True      | matches |

Mismatches: 0 of 3 metrics.
