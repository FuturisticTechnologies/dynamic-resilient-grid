"""Cold-snap and heatwave stress events against the rest of the year (DRG-241)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.weather_extremes import (
    compare_with_rest,
    daily_temperature,
    extreme_periods,
    label_days,
    modelled_vs_observed,
    write_extremes_report,
)
from drg.stress.detection import compute_thresholds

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


def _demand(shift_days: int = 0, offset: float = 0.0) -> pd.DataFrame:
    """Two neighbourhoods: 2 kWh a half-hour, 4 kWh in the cold days, 3 kWh from noon in the hot days.

    The temperature is the observed one, moved by ``shift_days`` and raised by ``offset`` degrees.
    """
    stamps = pd.date_range("2013-01-01", periods=100 * 48, freq="30min")
    day = stamps.normalize()
    slot = stamps.hour.to_numpy() * 2 + stamps.minute.to_numpy() // 30
    demand = np.full(len(stamps), 2.0)
    demand[(day >= COLD[0]) & (day <= COLD[1])] = 4.0
    demand[(day >= HEAT[0]) & (day <= HEAT[1]) & (slot >= 24)] = 3.0
    temp = np.roll(np.repeat(_hourly()[1], 2), shift_days * 48) + offset
    return pd.concat(
        [
            pd.DataFrame(
                {"timestamp": stamps, "neighbourhood_id": nid, "demand_kwh": demand, "temperature_c": temp}
            )
            for nid in ("N01", "N02")
        ],
        ignore_index=True,
    )


def _thresholds():
    """A reference history that is a constant 3 kWh, so every neighbourhood's stress threshold is 3."""
    history = pd.DataFrame({"neighbourhood_id": ["N01"] * 100 + ["N02"] * 100, "demand_kwh": 3.0})
    return compute_thresholds(history)


def test_demand_and_stress_are_compared_with_the_rest():
    periods = extreme_periods(daily_temperature(_weather()))
    table = compare_with_rest(_demand(), periods, _thresholds())
    cold = table[(table["neighbourhood_id"] == "N01") & (table["period"] == "cold_snap")].iloc[0]
    assert cold["half_hours"] == 3 * 48
    assert cold["mean_kwh"] == pytest.approx(4.0)
    assert cold["rest_mean_kwh"] == pytest.approx(2.0)
    assert cold["demand_ratio"] == pytest.approx(2.0)
    assert cold["stress_share"] == pytest.approx(1.0)
    assert cold["rest_stress_share"] == 0.0
    assert cold["stress_share_difference"] == pytest.approx(1.0)
    heat = table[(table["neighbourhood_id"] == "N02") & (table["period"] == "heatwave")].iloc[0]
    assert heat["demand_ratio"] == pytest.approx(1.25)
    assert heat["stress_share"] == pytest.approx(0.5)
    assert len(table) == 4


def test_the_stress_ratio_is_undefined_when_the_rest_has_no_stress():
    periods = extreme_periods(daily_temperature(_weather()))
    table = compare_with_rest(_demand(), periods, _thresholds())
    assert table["stress_ratio"].isna().all()


def test_thresholds_default_to_the_demand_percentile():
    periods = extreme_periods(daily_temperature(_weather()))
    table = compare_with_rest(_demand(), periods)
    cold = table[(table["neighbourhood_id"] == "N01") & (table["period"] == "cold_snap")].iloc[0]
    assert cold["stress_share"] == pytest.approx(1.0)


def test_modelled_extremes_match_when_the_temperature_is_close():
    observed = extreme_periods(daily_temperature(_weather()))
    table = modelled_vs_observed(observed, _demand(offset=0.5)).set_index("kind")
    assert table["in_line"].all()
    assert table.loc["cold_snap", "difference_c"] == pytest.approx(0.5)
    assert table.loc["cold_snap", "overlap_share"] == 1.0
    assert table.loc["cold_snap", "modelled_start"] == pd.Timestamp(COLD[0])


def test_modelled_extremes_on_the_wrong_days_are_not_in_line():
    observed = extreme_periods(daily_temperature(_weather()))
    table = modelled_vs_observed(observed, _demand(shift_days=3)).set_index("kind")
    assert not table["in_line"].any()
    assert table.loc["cold_snap", "overlap_share"] == 0.0
    assert table.loc["cold_snap", "modelled_start"] == pd.Timestamp("2013-01-15")


def test_modelled_extremes_that_are_too_warm_are_not_in_line():
    observed = extreme_periods(daily_temperature(_weather()))
    table = modelled_vs_observed(observed, _demand(offset=3.0)).set_index("kind")
    assert not table["in_line"].any()
    assert table["overlap_share"].eq(1.0).all()
    assert table["difference_c"].tolist() == pytest.approx([3.0, 3.0])


def test_the_demand_table_must_carry_a_modelled_temperature():
    observed = extreme_periods(daily_temperature(_weather()))
    with pytest.raises(ValueError, match="temperature_c"):
        modelled_vs_observed(observed, _demand().drop(columns="temperature_c"))


def test_report_writes_the_tables_and_the_run_report_section(tmp_path):
    result = write_extremes_report(_weather(), _demand(), tmp_path, thresholds=_thresholds())
    for name in ("weather_extreme_periods", "weather_extreme_demand", "weather_extreme_model_check"):
        assert (tmp_path / f"{name}.csv").exists()
    section = json.loads((tmp_path / "run_report.json").read_text())["weather_extremes"]
    assert section["data_period"] == {"start": "2013-01-01", "end": "2013-04-10"}
    assert [(p["kind"], p["start"], p["end"]) for p in section["periods"]] == [
        ("cold_snap", "2013-01-12", "2013-01-14"),
        ("heatwave", "2013-03-20", "2013-03-22"),
    ]
    assert section["demand_ratio"]["cold_snap"] == {"N01": 2.0, "N02": 2.0}
    assert section["demand_ratio"]["heatwave"] == {"N01": 1.25, "N02": 1.25}
    assert section["modelled_in_line"] == {"cold_snap_1": True, "heatwave_1": True}
    assert result["summary"]["window_days"] == 3


def test_report_without_a_modelled_temperature_says_so(tmp_path):
    demand = _demand().drop(columns="temperature_c")
    write_extremes_report(_weather(), demand, tmp_path, thresholds=_thresholds())
    section = json.loads((tmp_path / "run_report.json").read_text())["weather_extremes"]
    assert section["modelled_in_line"] is None
    assert not (tmp_path / "weather_extreme_model_check.csv").exists()
