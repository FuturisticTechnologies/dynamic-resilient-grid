"""P95 threshold stability across years and window lengths (DRG-225)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.threshold_stability import (
    all_windows,
    baseline_assessment,
    recommend_per_neighbourhood,
    recommend_window,
    reference_thresholds,
    stability_table,
    window_thresholds,
    write_stability_report,
    yearly_thresholds,
)


def _demand(growth_per_year: float = 0.0, years: int = 3, seed: int = 1) -> pd.DataFrame:
    """Half-hourly demand with a yearly cycle, an evening peak, noise and optional growth."""
    stamps = pd.date_range("2012-01-01", periods=365 * years * 48, freq="30min")
    rng = np.random.default_rng(seed)
    season = 10.0 + 4.0 * np.cos(2 * np.pi * (stamps.dayofyear - 15) / 365.25)
    slot = stamps.hour * 2 + stamps.minute // 30
    shape = 1.0 + 0.4 * np.sin(2 * np.pi * (slot - 30) / 48)
    elapsed_years = (stamps - stamps[0]).days / 365.0
    values = season * shape * (1.0 + growth_per_year * elapsed_years) + rng.normal(0.0, 0.3, len(stamps))
    return pd.DataFrame({"timestamp": stamps, "neighbourhood_id": "N01", "demand_kwh": values})


def _two_sites(**kwargs) -> pd.DataFrame:
    first = _demand(seed=1, **kwargs)
    second = _demand(seed=2, **kwargs).assign(
        neighbourhood_id="N02", demand_kwh=lambda d: d["demand_kwh"] * 1.5
    )
    return pd.concat([first, second], ignore_index=True)
