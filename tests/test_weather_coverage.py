"""Weather series gap and coverage analysis (DRG-222)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.weather_coverage import (
    check_labels,
    fill_series,
    gap_runs,
    gaps_by_month,
    hourly_series,
    implausible_mask,
    provenance_counts,
    unlabelled_fills,
    write_weather_report,
)


def _weather() -> pd.DataFrame:
    """Fourteen January days with the same daily cycle, then known damage:

    hour 0 is absent (the series starts at hour 1), hours 10-11 are missing (2 h),
    100-109 are missing (10 h), hour 200 reads 55 C (out of range), hour 250 is a +20 C spike.
    """
    stamps = pd.date_range("2013-01-01", periods=14 * 24, freq="h")
    temperature = 10.0 + 5.0 * np.sin(2 * np.pi * (stamps.hour / 24.0))
    frame = pd.DataFrame({"timestamp": stamps, "temperature_c": temperature})
    frame.loc[200, "temperature_c"] = 55.0
    frame.loc[250, "temperature_c"] += 20.0
    return frame.drop(index=[0, 10, 11, *range(100, 110)]).reset_index(drop=True)


def _filled():
    return fill_series(hourly_series(_weather()))


def test_grid_is_complete_and_missing_hours_are_nan():
    series = hourly_series(_weather())
    assert len(series) == 14 * 24 - 1  # the series starts at hour 1 because hour 0 is absent
    assert int(series.isna().sum()) == 12


def test_missing_columns_are_reported():
    with pytest.raises(ValueError, match="temperature_c"):
        hourly_series(_weather().drop(columns=["temperature_c"]))
