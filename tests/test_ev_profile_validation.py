"""EV charging profile validation against published profiles (DRG-219)."""

from __future__ import annotations

import json
from functools import lru_cache

import numpy as np
import pandas as pd
import pytest

from drg.analysis.ev_profile_validation import (
    compare_profiles,
    likely_cause,
    load_published_profile,
    modelled_profile,
    profile_metrics,
    record_differences,
    write_ev_validation_report,
)
from drg.simulation.electrification import EVConfig


@lru_cache(maxsize=1)
def _modelled() -> pd.DataFrame:
    return modelled_profile(n_households=200, days=14, seed=5)


def _published(
    shift_slots: int = 0, scale: float = 1.0, source: str = "test reference, 2024"
) -> pd.DataFrame:
    """The modelled profile moved earlier by ``shift_slots`` half-hours and scaled."""
    frame = _modelled().copy()
    for day_type in frame["day_type"].unique():
        rows = frame["day_type"] == day_type
        frame.loc[rows, "kw_per_ev"] = np.roll(frame.loc[rows, "kw_per_ev"].to_numpy(), -shift_slots) * scale
    frame["source"] = source
    return frame


def test_profile_metrics_find_peak_slot_size_and_energy():
    power = np.zeros(48)
    power[36] = 4.0
    power[37] = 2.0
    profile = pd.DataFrame({"day_type": "weekday", "half_hour": range(48), "kw_per_ev": power})
    metrics = profile_metrics(profile).iloc[0]
    assert metrics["peak_slot"] == 36
    assert metrics["peak_kw"] == 4.0
    assert metrics["daily_kwh"] == pytest.approx(3.0)
