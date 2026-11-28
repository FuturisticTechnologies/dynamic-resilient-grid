# DRG-1: Data Foundations and Ingestion

## Objective

Get half-hourly smart-meter demand into a shape the rest of the platform can
trust, and make the project runnable by anyone without the licensed dataset.

## Scope and boundaries

Scope: the Low Carbon London loader, the calibrated synthetic generator used
when LCL is unavailable, config, IO and logging utilities, and the raw ->
interim -> processed data contract.

Explicit non-goal: no physical power-flow modelling. DRG is a demand-side
tool and the boundary is stated so nobody expects load-flow results from it.

## Child tickets

9 tickets, all Done per the Jira export.

| Ticket | Summary | Status | Assignee |
|---|---|---|---|
| [DRG-22](https://futuristic.atlassian.net/browse/DRG-22) | Low Carbon London smart-meter loader | Done | divya.maram |
| [DRG-24](https://futuristic.atlassian.net/browse/DRG-24) | Calibrated synthetic smart-meter generator | Done | divya.maram |
| [DRG-26](https://futuristic.atlassian.net/browse/DRG-26) | Configuration, IO and logging utilities | Done | devendranath.singam |
| [DRG-27](https://futuristic.atlassian.net/browse/DRG-27) | Half-hourly index breaks at the British Summer Time change | Done | divya.maram |
| [DRG-28](https://futuristic.atlassian.net/browse/DRG-28) | The raw to interim to processed data contract | Done | divya.maram |
| [DRG-29](https://futuristic.atlassian.net/browse/DRG-29) | Neighbourhood aggregation from household meters | Done | divya.maram |
| [DRG-35](https://futuristic.atlassian.net/browse/DRG-35) | Data quality checks on the meter feed | Done | divya.maram |
| [DRG-37](https://futuristic.atlassian.net/browse/DRG-37) | Missing half-hours silently forward-filled during aggregation | Done | divya.maram |
| [DRG-41](https://futuristic.atlassian.net/browse/DRG-41) | Weather feed from a key-free public API | Done | divya.maram |

## Delivery status

- Status: 9 of 9 child tickets Done.
- Contributors: devendranath.singam, divya.maram.
- Source of truth for this summary: `project-management/drg_jira_issues.csv` (Jira export). Re-run the export if the ticket list changes.
