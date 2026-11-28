# DRG-3: Feature Engineering

## Objective

Turn a half-hourly series into a supervised learning problem without leaking
the future into the past.

## Scope and boundaries

Scope: calendar features, cyclical encodings of time of day and day of week,
lag features at 1, 48 and 336 half-hours, rolling statistics, weather joins,
and the chronological split contract every model must honour.
