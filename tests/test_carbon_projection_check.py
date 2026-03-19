"""Carbon intensity projection compared with measured values (DRG-221)."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from drg.analysis.carbon_projection_check import (
    CARBON,
    difference_summary,
    error_by_year,
    monthly_comparison,
    monthly_means,
    indicative_values,
    projection_only_years,
    seasonal_bias,
    trust_grade,
    trust_statement,
    write_carbon_report,
)


def _daily(start: str, end: str, extra: float = 0.0) -> pd.DataFrame:
    """One value a day: 200 plus 5 for each month number, so every month has its own level."""
    days = pd.date_range(start, end, freq="D")
    return pd.DataFrame({"timestamp": days, CARBON: 200.0 + 5.0 * days.month + extra})


def _pair() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Measured 2015-2016; projection 2011-2016 that runs 10 high, and 30 high in March 2016."""
    measured = _daily("2015-01-01", "2016-12-31")
    projection = _daily("2011-01-01", "2016-12-31", extra=10.0)
    march = (projection["timestamp"] >= "2016-03-01") & (projection["timestamp"] < "2016-04-01")
    projection.loc[march, CARBON] += 20.0
    return measured, projection


def _compare(measured, projection):
    return monthly_comparison(measured, projection, periods_per_day=1)
