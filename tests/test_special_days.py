"""Holiday and special-day demand effect (DRG-230)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.special_days import (
    christmas_day_profile,
    christmas_week_mask,
    classify_days,
    complete_days,
    daily_demand,
    day_type,
    effect_for_class,
    effect_table,
    overall_effect,
    school_holiday_dates,
    write_special_day_report,
)

SCHOOL = {pd.Timestamp("2013-03-18") + pd.Timedelta(days=i) for i in range(5)}


def _frame(days: pd.DatetimeIndex | None = None, kwh_per_half_hour: float = 0.25) -> pd.DataFrame:
    """One neighbourhood; every day has 48 half-hours at ``kwh_per_half_hour`` unless overridden below."""
    days = pd.date_range("2013-01-01", "2013-12-31", freq="D") if days is None else days
    stamps = pd.DatetimeIndex([d + pd.Timedelta(minutes=30 * i) for d in days for i in range(48)])
    frame = pd.DataFrame({"timestamp": stamps, "neighbourhood_id": "N01", "demand_kwh": kwh_per_half_hour})
    date = frame["timestamp"].dt.normalize()
    frame.loc[date == pd.Timestamp("2013-12-25"), "demand_kwh"] = 0.30  # Christmas Day is 20% higher
    frame.loc[date.isin(SCHOOL), "demand_kwh"] = 0.20  # school holiday is 20% lower
    return frame
