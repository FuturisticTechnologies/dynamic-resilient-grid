"""Forecast error at the day-ahead and week-ahead horizons (DRG-244).

A forecast of a half-hour made a day ahead is usually better than one made a week ahead. This module
measures how much better, for each neighbourhood and for each half-hour of the day, so that the
neighbourhoods and times of day where the week-ahead forecast cannot be trusted are named.

The forecast table has one row per target half-hour and horizon:

* ``timestamp``       -- the half-hour being forecast;
* ``neighbourhood_id``;
* ``horizon``         -- ``day_ahead`` or ``week_ahead``;
* ``forecast_kwh``    -- the forecast made at that horizon.

Errors are ``forecast - actual``: a positive error is an over-forecast. Percentages are weighted
(``wape``: the sum of absolute errors over the sum of actual demand), so a near-zero half-hour does not
swamp the average.

A half-hour *slot* runs from 0 (00:00) to 47 (23:30).
"""

from __future__ import annotations

# the horizons and how far ahead each is, in half-hours
HORIZONS = {"day_ahead": 48, "week_ahead": 336}
# agreed limit: a week-ahead forecast with a weighted error above this share of demand is not reliable
AGREED_WAPE = 0.15
FORECAST_COLUMNS = ("timestamp", "neighbourhood_id", "horizon", "forecast_kwh")
ACTUAL_COLUMNS = ("timestamp", "neighbourhood_id", "demand_kwh")
