"""Load factor and diversity factor by neighbourhood (DRG-224)."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from drg.analysis.load_diversity import (
    diversity_from_assumption,
    diversity_from_household_peaks,
    explain_flags,
    factor_table,
    flag_outside_range,
    group_table,
    seasonal_load_factors,
    write_factor_report,
)


def _site(nid: str, base: float, spike: float, households: int = 100) -> pd.DataFrame:
    """One hundred half-hours: ``base`` kWh everywhere except one half-hour at ``spike``."""
    values = [base] * 99 + [spike]
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2013-01-07", periods=100, freq="30min"),
            "neighbourhood_id": nid,
            "demand_kwh": values,
            "n_households_registered": households,
            "n_households_reporting": households,
        }
    )


def _demand() -> pd.DataFrame:
    """N01 load factor 0.505, N02 0.109 (one extreme half-hour), N03 1.0 (flat)."""
    return pd.concat(
        [_site("N01", 5.0, 10.0), _site("N02", 1.0, 10.0), _site("N03", 5.0, 5.0)], ignore_index=True
    )
