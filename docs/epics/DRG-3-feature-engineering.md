# DRG-3: Feature Engineering

## Objective

Turn a half-hourly series into a supervised learning problem without leaking
the future into the past.

## Scope and boundaries

Scope: calendar features, cyclical encodings of time of day and day of week,
lag features at 1, 48 and 336 half-hours, rolling statistics, weather joins,
and the chronological split contract every model must honour.

## Child tickets

9 tickets, all Done per the Jira export.

| Ticket | Summary | Status | Assignee |
|---|---|---|---|
| [DRG-42](https://futuristic.atlassian.net/browse/DRG-42) | Calendar and cyclical time features | Done | divya.maram |
| [DRG-43](https://futuristic.atlassian.net/browse/DRG-43) | Lag features at 1, 48 and 336 half-hours | Done | divya.maram |
| [DRG-44](https://futuristic.atlassian.net/browse/DRG-44) | The chronological split contract | Done | geetha.nallamada |
| [DRG-45](https://futuristic.atlassian.net/browse/DRG-45) | Rolling statistics features | Done | divya.maram |
| [DRG-46](https://futuristic.atlassian.net/browse/DRG-46) | Rolling window included the half-hour being predicted | Done | divya.maram |
| [DRG-48](https://futuristic.atlassian.net/browse/DRG-48) | Weather features and lagged temperature | Done | divya.maram |
| [DRG-49](https://futuristic.atlassian.net/browse/DRG-49) | Feature sanity pass before modelling | Done | geetha.nallamada |
| [DRG-51](https://futuristic.atlassian.net/browse/DRG-51) | Materialise the processed model-ready dataset | Done | divya.maram |
| [DRG-58](https://futuristic.atlassian.net/browse/DRG-58) | Lag features computed across the train and test boundary | Done | divya.maram |

## Delivery status

- Status: 9 of 9 child tickets Done.
- Contributors: divya.maram, geetha.nallamada.
- Source of truth for this summary: `project-management/drg_jira_issues.csv` (Jira export). Re-run the export if the ticket list changes.
