"""Cold-snap and heatwave stress events against the rest of the year (DRG-241).

The coldest and hottest runs of days in the observed weather series are found first. Modelled
demand and stress frequency in those periods are then compared with every other day of the
data, for each neighbourhood. Last, the modelled temperature is checked against the observed
one: the modelled extremes are in line with the observed ones when they fall on the same days
and the temperature is within a tolerance.

Temperatures are daily means. A day only counts when enough of its readings are present, so a
half-empty day cannot look like a cold snap.
"""

from __future__ import annotations

# the length of a cold snap or heatwave, in days
WINDOW_DAYS = 3
# a day needs this many readings to count: hourly weather, and half-hourly modelled temperature
MIN_HOURS_PER_DAY = 18
MIN_PERIODS_PER_DAY = 36
# modelled and observed mean temperatures of a period agree when they are within this many degrees
TOLERANCE_C = 1.5
# and the modelled extreme must cover at least this share of the observed extreme's days
MIN_OVERLAP = 0.5
KINDS = ("cold_snap", "heatwave")
PERIOD_COLUMNS = ["kind", "rank", "start", "end", "days", "mean_c", "extreme_c"]
