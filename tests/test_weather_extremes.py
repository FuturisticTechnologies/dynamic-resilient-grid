"""Cold-snap and heatwave stress events against the rest of the year (DRG-241)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from drg.analysis.weather_extremes import daily_temperature, extreme_periods, label_days

COLD = ("2013-01-12", "2013-01-14")
HEAT = ("2013-03-20", "2013-03-22")


def _hourly() -> tuple[pd.DatetimeIndex, np.ndarray]:
    """One hundred days from 1 January 2013: a daily mean of 9 C, -4 C in the cold days, 24 C in the hot."""
    stamps = pd.date_range("2013-01-01", periods=100 * 24, freq="h")
    temp = 9.0 + 2.0 * np.sin(2 * np.pi * stamps.hour.to_numpy() / 24)
    day = stamps.normalize()
    temp = np.where((day >= COLD[0]) & (day <= COLD[1]), temp - 13.0, temp)
    temp = np.where((day >= HEAT[0]) & (day <= HEAT[1]), temp + 15.0, temp)
    return stamps, temp


def _weather() -> pd.DataFrame:
    stamps, temp = _hourly()
    return pd.DataFrame({"timestamp": stamps, "temperature_c": temp})


def test_daily_temperature_gives_one_row_per_day():
    daily = daily_temperature(_weather())
    assert len(daily) == 100
    cold = daily[daily["date"] == "2013-01-13"].iloc[0]
    assert cold["mean_c"] == pytest.approx(-4.0)
    assert cold["min_c"] == pytest.approx(-6.0)
    assert cold["max_c"] == pytest.approx(-2.0)
    assert cold["readings"] == 24


def test_a_day_with_few_readings_is_left_out():
    weather = _weather()
    thin = (weather["timestamp"].dt.normalize() == "2013-02-02") & (weather["timestamp"].dt.hour >= 10)
    daily = daily_temperature(weather[~thin])
    assert len(daily) == 99
    assert pd.Timestamp("2013-02-02") not in set(daily["date"])


def test_daily_temperature_needs_both_columns():
    with pytest.raises(ValueError, match="missing"):
        daily_temperature(_weather().drop(columns="temperature_c"))


def test_the_coldest_and_hottest_runs_are_found():
    periods = extreme_periods(daily_temperature(_weather())).set_index("kind")
    assert periods.loc["cold_snap", "start"] == pd.Timestamp(COLD[0])
    assert periods.loc["cold_snap", "end"] == pd.Timestamp(COLD[1])
    assert periods.loc["cold_snap", "mean_c"] == pytest.approx(-4.0)
    assert periods.loc["cold_snap", "extreme_c"] == pytest.approx(-6.0)
    assert periods.loc["heatwave", "start"] == pd.Timestamp(HEAT[0])
    assert periods.loc["heatwave", "mean_c"] == pytest.approx(24.0)
    assert periods.loc["heatwave", "extreme_c"] == pytest.approx(26.0)


def test_the_second_run_does_not_overlap_the_first():
    periods = extreme_periods(daily_temperature(_weather()), count=2)
    cold = periods[periods["kind"] == "cold_snap"].sort_values("rank")
    assert cold["rank"].tolist() == [1, 2]
    first, second = cold.iloc[0], cold.iloc[1]
    assert second["end"] < first["start"] or second["start"] > first["end"]
    assert len(periods) == 4


def test_a_run_with_a_missing_day_is_skipped():
    weather = _weather()
    weather = weather[weather["timestamp"].dt.normalize() != "2013-01-13"]
    cold = extreme_periods(daily_temperature(weather)).set_index("kind").loc["cold_snap"]
    assert not cold["start"] <= pd.Timestamp("2013-01-13") <= cold["end"]


def test_a_window_longer_than_the_series_is_rejected():
    daily = daily_temperature(_weather()).head(5)
    with pytest.raises(ValueError, match="fewer than"):
        extreme_periods(daily, window_days=7)
    with pytest.raises(ValueError, match="at least one day"):
        extreme_periods(daily, window_days=0)


def test_days_are_labelled_by_period():
    periods = extreme_periods(daily_temperature(_weather()))
    dates = pd.Series(pd.to_datetime(["2013-01-11", "2013-01-12", "2013-01-14", "2013-03-21", "2013-03-23"]))
    assert label_days(dates, periods).tolist() == ["rest", "cold_snap", "cold_snap", "heatwave", "rest"]
