# Severity levels

| Severity | Meaning | Examples |
|---|---|---|
| Sev1 | Wrong model serving, or a licence breach | Forecasts served from an unpromoted or wrong model; licensed data published outside its licence |
| Sev2 | A core service is down or materially wrong for users | API or dashboard unavailable in two or more UK locations; nightly pipeline failed with no good output |
| Sev3 | Degraded service with a workaround | Slow dashboard pages; one failed availability probe; a stage re-run needed |
| Sev4 | Minor issue with no user impact | Log noise; a cosmetic dashboard fault |

When unsure between two levels, take the higher one and lower it later.

## Sev1 in detail

A Sev1 is raised at once for either of these, even out of hours:

- a forecast or decision support output comes from a model that was not promoted through the gate
- data that the licence does not allow us to use is in a published output or is being shared
