"""Year-on-year demand growth trend by neighbourhood (DRG-223)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.demand_growth import (
    annual_changes,
    annual_table,
    daily_table,
    decompose_all,
    rank_growth,
    weather_model,
    write_growth_report,
)

BASE, SLOPE = 100.0, 2.0  # kWh a day at zero heating degrees, and kWh per heating degree


def _site(nid: str, growth: float, last: str = "2014-12-31") -> pd.DataFrame:
    """Daily demand = 100 + 2 x heating degrees + growth x years since 2012; 2013 is two degrees colder."""
    days = pd.date_range("2012-01-01", last, freq="D")
    temperature = 10.0 + 8.0 * np.sin(2 * np.pi * (days.dayofyear - 110) / 365.25)
    temperature = temperature + np.where(days.year == 2013, -2.0, 0.0)
    heating = np.clip(15.5 - temperature, 0.0, None)
    daily = BASE + SLOPE * heating + growth * (days.year - 2012)
    return pd.DataFrame(
        {
            "timestamp": pd.date_range(days[0], periods=len(days) * 48, freq="30min"),
            "neighbourhood_id": nid,
            "demand_kwh": np.repeat(daily / 48.0, 48),
            "temperature_c": np.repeat(temperature, 48),
        }
    )


def _demand() -> pd.DataFrame:
    return pd.concat([_site("N01", 1.0), _site("N02", 3.0)], ignore_index=True)
