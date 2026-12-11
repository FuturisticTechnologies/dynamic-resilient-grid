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


def test_daily_table_has_one_row_per_day_with_heating_degrees():
    daily = daily_table(_site("N01", 1.0, last="2012-12-31"))
    assert len(daily) == 366
    assert daily["hdd"].min() == 0.0
    assert daily["total_kwh"].iloc[0] == pytest.approx(BASE + SLOPE * daily["hdd"].iloc[0])


def test_annual_table_marks_a_short_year_incomplete():
    annual = annual_table(daily_table(_site("N01", 1.0, last="2015-04-10"))).set_index("year")
    assert annual["complete"].to_dict() == {2012: True, 2013: True, 2014: True, 2015: False}
    assert annual.loc[2013, "mean_hdd"] > annual.loc[2012, "mean_hdd"]  # the cold year


def test_a_day_with_missing_half_hours_is_scaled_not_read_as_a_low_day():
    frame = _site("N01", 1.0, last="2012-12-31")
    frame = frame.drop(index=frame.index[10:16])  # six half-hours missing on 1 January
    daily = daily_table(frame)
    assert daily["readings"].iloc[0] == 42
    assert daily["total_kwh"].iloc[0] == pytest.approx(BASE + SLOPE * daily["hdd"].iloc[0])


def test_annual_changes_only_between_consecutive_complete_years():
    annual = annual_changes(annual_table(daily_table(_site("N01", 1.0, last="2015-04-10"))))
    by_year = annual.set_index("year")["mean_daily_kwh_change_pct"]
    assert pd.isna(by_year[2012])
    assert not pd.isna(by_year[2013])
    assert pd.isna(by_year[2015])  # 2015 is incomplete


def test_weather_model_recovers_the_known_slope_and_levels():
    daily = daily_table(_site("N01", 1.0))
    model = weather_model(daily, "total_kwh")
    assert model["slope"] == pytest.approx(SLOPE)
    assert model["levels"].to_dict() == pytest.approx({2012: BASE, 2013: BASE + 1.0, 2014: BASE + 2.0})


def test_weather_model_needs_a_complete_year():
    with pytest.raises(ValueError, match="enough days"):
        weather_model(daily_table(_site("N01", 1.0, last="2012-03-01")), "total_kwh")


def test_underlying_change_is_the_trend_and_the_parts_add_up():
    daily = daily_table(_demand())
    decomposition = decompose_all(daily, annual_table(daily))
    n02 = decomposition[
        (decomposition["neighbourhood_id"] == "N02") & (decomposition["metric"] == "mean_daily_kwh")
    ]
    assert n02["underlying_change"].tolist() == pytest.approx([3.0, 3.0])
    assert n02["residual"].abs().max() < 1e-9
    cold_year = n02[n02["year_to"] == 2013].iloc[0]
    assert cold_year["weather_effect"] > 0  # 2013 was colder, so demand rose for weather alone
    warm_back = n02[n02["year_to"] == 2014].iloc[0]
    assert warm_back["weather_effect"] < 0


def test_annual_peak_is_higher_in_the_cold_year_and_missing_columns_are_reported():
    annual = annual_table(daily_table(_demand())).set_index(["neighbourhood_id", "year"])
    assert annual.loc[("N01", 2013), "annual_peak_kwh"] > annual.loc[("N01", 2012), "annual_peak_kwh"]
    with pytest.raises(ValueError, match="temperature_c"):
        daily_table(_demand().drop(columns=["temperature_c"]))


def test_neighbourhoods_are_ranked_on_underlying_growth():
    daily = daily_table(_demand())
    ranking = rank_growth(decompose_all(daily, annual_table(daily)))
    assert ranking["neighbourhood_id"].tolist() == ["N02", "N01"]
    assert ranking["rank_underlying"].tolist() == [1, 2]
    n01 = ranking.set_index("neighbourhood_id").loc["N01"]
    assert n01["mean_total_pct"] != pytest.approx(n01["mean_underlying_pct"])  # weather moves the total


def test_report_ranks_the_neighbourhoods_with_the_data_dates(tmp_path):
    write_growth_report(_demand(), tmp_path)
    section = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))["demand_growth"]
    assert section["ranking_by_underlying_growth"] == ["N02", "N01"]
    assert section["complete_years"] == [2012, 2013, 2014]
    assert section["data_period"] == {"start": "2012-01-01", "end": "2014-12-31"}
    assert (tmp_path / "demand_growth_decomposition.csv").exists()


def test_a_single_year_cannot_give_growth(tmp_path):
    with pytest.raises(ValueError, match="two consecutive"):
        write_growth_report(_site("N01", 1.0, last="2012-12-31"), tmp_path)
