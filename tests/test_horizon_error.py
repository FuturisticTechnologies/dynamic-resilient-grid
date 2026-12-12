"""Forecast error at the day-ahead and week-ahead horizons (DRG-244)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.horizon_error import (
    align_forecasts,
    common_targets,
    error_by_half_hour,
    error_by_horizon,
    error_growth,
    growth_by_half_hour,
    least_reliable_half_hours,
    least_reliable_neighbourhoods,
    seasonal_naive_forecasts,
    write_horizon_report,
)

START = pd.Timestamp("2013-03-04")
LEVELS = {"N01": 10.0, "N02": 5.0}
DAYS = 14


def _actual() -> pd.DataFrame:
    """Fourteen days of flat demand: 10 kWh for N01 and 5 kWh for N02."""
    stamps = pd.date_range(START, periods=DAYS * 48, freq="30min")
    return pd.concat(
        [
            pd.DataFrame({"timestamp": stamps, "neighbourhood_id": nid, "demand_kwh": level})
            for nid, level in LEVELS.items()
        ],
        ignore_index=True,
    )


def _forecast(nid: str, horizon: str, first_day: int, error) -> pd.DataFrame:
    """Forecasts from ``first_day`` to the end, each off by ``error(slot, day)``."""
    stamps = pd.date_range(
        START + pd.Timedelta(days=first_day), periods=(DAYS - first_day) * 48, freq="30min"
    )
    slot = (stamps.hour * 2 + stamps.minute // 30).to_numpy()
    day = ((stamps - START).days).to_numpy()
    return pd.DataFrame(
        {
            "timestamp": stamps,
            "neighbourhood_id": nid,
            "horizon": horizon,
            "forecast_kwh": LEVELS[nid] + error(slot, day),
        }
    )


def _forecasts(early_day_error: float = 1.0) -> pd.DataFrame:
    """N01: day-ahead is 1 kWh out; week-ahead is 1 kWh out except 5 kWh out from 17:00 to 20:30.

    N02 is 0.5 kWh out at both horizons. Day-ahead forecasts start on day 1 and week-ahead on day 7;
    ``early_day_error`` is the day-ahead error on the days before week-ahead forecasts exist.
    """

    def day_n01(slot, day):
        return np.where(day < 7, early_day_error, 1.0)

    def week_n01(slot, day):
        return np.where((slot >= 34) & (slot <= 41), 5.0, 1.0)

    def half(slot, day):
        return np.full(len(slot), 0.5)

    return pd.concat(
        [
            _forecast("N01", "day_ahead", 1, day_n01),
            _forecast("N01", "week_ahead", 7, week_n01),
            _forecast("N02", "day_ahead", 1, half),
            _forecast("N02", "week_ahead", 7, half),
        ],
        ignore_index=True,
    )


def test_each_forecast_is_paired_with_its_actual_demand():
    paired = align_forecasts(_actual(), _forecasts())
    assert len(paired) == 2 * (13 * 48 + 7 * 48)
    row = paired[
        (paired["neighbourhood_id"] == "N01") & (paired["horizon"] == "week_ahead") & (paired["slot"] == 36)
    ]
    assert (row["error_kwh"] == 5.0).all()
    assert (row["abs_error_kwh"] == 5.0).all()
    assert set(paired.columns) >= {"demand_kwh", "forecast_kwh", "error_kwh", "slot", "horizon"}


def test_an_over_forecast_is_positive_and_an_under_forecast_negative():
    forecasts = _forecasts()
    low = forecasts["neighbourhood_id"] == "N02"
    forecasts.loc[low, "forecast_kwh"] = forecasts.loc[low, "forecast_kwh"] - 1.0
    paired = align_forecasts(_actual(), forecasts)
    assert (paired.loc[paired["neighbourhood_id"] == "N02", "error_kwh"] == -0.5).all()


def test_a_forecast_with_no_actual_is_left_out_and_nothing_matching_is_an_error():
    actual = _actual()
    short = actual[actual["timestamp"] < START + pd.Timedelta(days=10)]
    paired = align_forecasts(short, _forecasts())
    assert paired["timestamp"].max() < START + pd.Timedelta(days=10)
    elsewhere = actual.assign(timestamp=actual["timestamp"] + pd.Timedelta(days=400))
    with pytest.raises(ValueError, match="no forecast matches"):
        align_forecasts(elsewhere, _forecasts())


def test_missing_columns_and_unknown_horizons_are_rejected():
    with pytest.raises(ValueError, match="forecast table is missing"):
        align_forecasts(_actual(), _forecasts().drop(columns="horizon"))
    with pytest.raises(ValueError, match="actual demand table is missing"):
        align_forecasts(_actual().drop(columns="demand_kwh"), _forecasts())
    odd = _forecasts().assign(horizon="month_ahead")
    with pytest.raises(ValueError, match="unknown horizon"):
        align_forecasts(_actual(), odd)


def test_error_per_neighbourhood_and_horizon():
    table = error_by_horizon(align_forecasts(_actual(), _forecasts())).set_index(
        ["neighbourhood_id", "horizon"]
    )
    day = table.loc[("N01", "day_ahead")]
    assert (day["mae"], day["bias"], day["rmse"]) == pytest.approx((1.0, 1.0, 1.0))
    assert day["wape"] == pytest.approx(0.1)
    week = table.loc[("N01", "week_ahead")]
    assert week["mae"] == pytest.approx((40 * 1.0 + 8 * 5.0) / 48)
    assert week["rmse"] == pytest.approx(np.sqrt((40 * 1.0 + 8 * 25.0) / 48))
    assert week["wape"] == pytest.approx((40 * 1.0 + 8 * 5.0) / 48 / 10.0)
    assert week["targets"] == 7 * 48
    assert table.loc[("N02", "week_ahead"), "wape"] == pytest.approx(0.1)


def test_error_grows_from_day_ahead_to_week_ahead():
    growth = error_growth(align_forecasts(_actual(), _forecasts())).set_index("neighbourhood_id")
    assert growth.loc["N01", "mae_growth"] == pytest.approx(5 / 3 - 1.0)
    assert growth.loc["N01", "mae_growth_ratio"] == pytest.approx(5 / 3)
    assert growth.loc["N01", "wape_growth"] == pytest.approx(5 / 3 / 10 - 0.1)
    assert growth.loc["N02", "mae_growth"] == pytest.approx(0.0)
    assert growth.loc["N02", "mae_growth_ratio"] == pytest.approx(1.0)


def test_growth_only_compares_targets_forecast_at_both_horizons():
    # the first six days only have day-ahead forecasts, and those are bad; they must not count
    growth = error_growth(align_forecasts(_actual(), _forecasts(early_day_error=3.0))).set_index(
        "neighbourhood_id"
    )
    assert growth.loc["N01", "mae_day_ahead"] == pytest.approx(1.0)
    assert growth.loc["N01", "mae_growth_ratio"] == pytest.approx(5 / 3)


def test_common_targets_keeps_the_same_half_hours_for_both_horizons():
    common = common_targets(align_forecasts(_actual(), _forecasts()))
    counts = common.groupby(["neighbourhood_id", "horizon"]).size()
    assert counts.tolist() == [7 * 48] * 4
    assert common["timestamp"].min() == START + pd.Timedelta(days=7)


def test_error_by_half_hour_shows_the_evening_gap():
    by_slot = error_by_half_hour(align_forecasts(_actual(), _forecasts())).set_index(
        ["neighbourhood_id", "horizon", "slot"]
    )
    assert len(by_slot) == 2 * 2 * 48
    assert by_slot.loc[("N01", "week_ahead", 36), "mae"] == pytest.approx(5.0)
    assert by_slot.loc[("N01", "week_ahead", 36), "wape"] == pytest.approx(0.5)
    assert by_slot.loc[("N01", "week_ahead", 36), "time"] == "18:00"
    assert by_slot.loc[("N01", "week_ahead", 4), "mae"] == pytest.approx(1.0)
    assert by_slot.loc[("N01", "day_ahead", 36), "mae"] == pytest.approx(1.0)
    assert by_slot.loc[("N01", "week_ahead", 36), "targets"] == 7


def test_growth_by_half_hour():
    growth = growth_by_half_hour(error_by_half_hour(align_forecasts(_actual(), _forecasts())))
    evening = growth[(growth["neighbourhood_id"] == "N01") & (growth["slot"] == 36)].iloc[0]
    assert evening["mae_growth"] == pytest.approx(4.0)
    night = growth[(growth["neighbourhood_id"] == "N01") & (growth["slot"] == 4)].iloc[0]
    assert night["mae_growth"] == pytest.approx(0.0)
    assert growth[growth["neighbourhood_id"] == "N02"]["mae_growth"].abs().max() == pytest.approx(0.0)


def test_the_least_reliable_neighbourhood_is_ranked_first_and_flagged():
    aligned = align_forecasts(_actual(), _forecasts())
    ranked = least_reliable_neighbourhoods(error_by_horizon(aligned))
    assert ranked["neighbourhood_id"].tolist() == ["N01", "N02"]
    assert ranked["rank"].tolist() == [1, 2]
    assert ranked["above_limit"].tolist() == [True, False]
    assert ranked.loc[0, "wape"] == pytest.approx(5 / 3 / 10)


def test_the_least_reliable_half_hours_are_the_evening_ones():
    aligned = align_forecasts(_actual(), _forecasts())
    ranked = least_reliable_half_hours(error_by_half_hour(aligned), top=8)
    assert ranked["neighbourhood_id"].unique().tolist() == ["N01"]
    assert ranked["slot"].tolist() == list(range(34, 42))
    assert ranked["time"].iloc[0] == "17:00"
    assert ranked["above_limit"].all()


def test_ranking_asks_for_no_more_rows_than_there_are():
    aligned = align_forecasts(_actual(), _forecasts())
    assert len(least_reliable_neighbourhoods(error_by_horizon(aligned), top=10)) == 2


def _ramp() -> pd.DataFrame:
    """Ten days where each half-hour has its own value: 100 * day + slot."""
    stamps = pd.date_range(START, periods=10 * 48, freq="30min")
    value = ((stamps - START).days * 100 + stamps.hour * 2 + stamps.minute // 30).to_numpy()
    return pd.DataFrame({"timestamp": stamps, "neighbourhood_id": "N01", "demand_kwh": value.astype(float)})


def test_seasonal_naive_looks_one_day_and_one_week_back():
    demand = _ramp()
    forecasts = seasonal_naive_forecasts(demand)
    day = forecasts[forecasts["horizon"] == "day_ahead"]
    week = forecasts[forecasts["horizon"] == "week_ahead"]
    assert len(day) == 9 * 48
    assert len(week) == 3 * 48
    target = START + pd.Timedelta(days=8, hours=18)
    assert day.set_index("timestamp").loc[target, "forecast_kwh"] == 700 + 36
    assert week.set_index("timestamp").loc[target, "forecast_kwh"] == 100 + 36


def test_a_missing_earlier_half_hour_gives_no_forecast():
    demand = _ramp()
    demand = demand[demand["timestamp"].dt.normalize() != START + pd.Timedelta(days=3)]
    day = seasonal_naive_forecasts(demand).query("horizon == 'day_ahead'")
    assert START + pd.Timedelta(days=3, hours=6) not in set(day["timestamp"])
    assert START + pd.Timedelta(days=4, hours=6) not in set(day["timestamp"])
    assert START + pd.Timedelta(days=5, hours=6) in set(day["timestamp"])


def test_the_naive_forecasts_can_be_scored():
    demand = _ramp()
    aligned = align_forecasts(demand, seasonal_naive_forecasts(demand))
    by_horizon = error_by_horizon(aligned).set_index("horizon")
    assert by_horizon.loc["day_ahead", "mae"] == pytest.approx(100.0)
    assert by_horizon.loc["week_ahead", "mae"] == pytest.approx(700.0)
    assert by_horizon.loc["day_ahead", "bias"] == pytest.approx(-100.0)


def test_report_writes_the_tables_and_the_run_report_section(tmp_path):
    result = write_horizon_report(_actual(), _forecasts(), tmp_path)
    for name in (
        "horizon_error_by_neighbourhood",
        "horizon_error_growth",
        "horizon_error_by_half_hour",
        "horizon_error_growth_by_half_hour",
        "horizon_least_reliable_neighbourhoods",
        "horizon_least_reliable_half_hours",
    ):
        assert (tmp_path / f"{name}.csv").exists()
    section = json.loads((tmp_path / "run_report.json").read_text())["horizon_error"]
    assert section["data_period"] == {"start": "2013-03-05", "end": "2013-03-17"}
    assert section["agreed_wape"] == 0.15
    assert section["wape_day_ahead"] == {"N01": 0.1, "N02": 0.1}
    assert section["wape_week_ahead"] == {"N01": 0.1667, "N02": 0.1}
    assert section["mae_growth_ratio"] == {"N01": 1.667, "N02": 1.0}
    assert section["least_reliable_neighbourhoods"] == ["N01"]
    assert section["least_reliable_half_hours"][0] == "N01 17:00"
    # eight half-hours are over the limit; the ranked table also shows the next two for context
    assert len(section["least_reliable_half_hours"]) == 8
    assert len(result["least_reliable_half_hours"]) == 10


def test_report_with_a_wider_limit_names_nothing(tmp_path):
    write_horizon_report(_actual(), _forecasts(), tmp_path, limit=0.6)
    section = json.loads((tmp_path / "run_report.json").read_text())["horizon_error"]
    assert section["least_reliable_neighbourhoods"] == []
    assert section["least_reliable_half_hours"] == []
