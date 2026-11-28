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
