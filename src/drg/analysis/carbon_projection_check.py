"""Carbon intensity projection compared with measured values in overlap years (DRG-221).

Two carbon intensity series exist: a projection that covers the whole study period
and the National Grid ESO measurement that covers only later years. For the months
where both exist the two are compared by calendar month. The size of the difference
over those months is then used to say how far the projection can be trusted for the
earlier years (2011 to 2014 in the study) where only the projection is available.

The trust statement is an *in-sample* estimate: the accuracy seen in the overlap
years is carried back to years that cannot be checked, and the statement says so.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from drg.analysis.report_io import update_run_report, write_report_table

CARBON = "carbon_intensity_gco2_kwh"
PERIODS_PER_DAY = 48
# a month is compared only when both series have at least this share of its readings
MIN_COVERAGE = 0.8
# mean absolute percentage error limits for the trust grade
TRUST_LIMITS = ((10.0, "good"), (20.0, "usable with caution"))


def monthly_means(
    frame: pd.DataFrame, periods_per_day: int = PERIODS_PER_DAY, value_col: str = CARBON
) -> pd.DataFrame:
    """Mean value, reading count and coverage for each calendar month."""
    if "timestamp" not in frame.columns or value_col not in frame.columns:
        raise ValueError(f"series needs 'timestamp' and '{value_col}' columns")
    month = pd.to_datetime(frame["timestamp"]).dt.to_period("M")
    table = frame[value_col].groupby(month).agg(mean="mean", n="count")
    table["coverage"] = table["n"] / (table.index.days_in_month * periods_per_day)
    return table
