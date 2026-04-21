"""Holiday and special-day demand effect (DRG-230).

Daily demand per neighbourhood is compared on bank holidays, school holidays and in
Christmas week with comparable normal days: the same weekday type (weekday, Saturday or
Sunday) in the same month. The effect is the ratio of the special day mean to the mean of
its comparable days, with the number of days behind it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.report_io import data_period, update_run_report, write_report_table
from drg.data.uk_calendar import bank_holiday_mask

CHRISTMAS_WEEK = ((12, 24), (12, 31))  # inclusive (month, day) bounds
MIN_COMPARABLE_DAYS = 5  # fewer comparable days than this and the ratio is not reported
MIN_SPECIAL_DAYS = 2
SCHOOL_HOLIDAY_COLUMN = "is_school_holiday"


def daily_demand(frame: pd.DataFrame) -> pd.DataFrame:
    """Total kWh per neighbourhood and calendar day, with the half-hours that day."""
    data = frame.assign(date=pd.to_datetime(frame["timestamp"]).dt.normalize())
    daily = (
        data.groupby(["neighbourhood_id", "date"])
        .agg(demand_kwh=("demand_kwh", "sum"), n_half_hours=("demand_kwh", "size"))
        .reset_index()
    )
    return daily


def complete_days(daily: pd.DataFrame, expected: int = 48) -> pd.DataFrame:
    """Days with all half-hours present; clock-change days (46 or 50) and gaps are left out.

    A short or partial day would look like a low-demand day and bias the comparison.
    """
    return daily[daily["n_half_hours"] == expected].reset_index(drop=True)
