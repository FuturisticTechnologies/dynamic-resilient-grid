"""Peak demand timing by season and neighbourhood (DRG-218)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.peak_timing import (
    daily_peaks,
    day_types,
    differing_neighbourhoods,
    peak_drift,
    peak_time_by_season,
    peak_time_by_year,
    slot_to_clock,
    write_peak_timing_report,
)


def _days(nid: str, year: int, slot: int) -> pd.DataFrame:
    """Fourteen January days from the 3rd, clear of New Year holidays; flat demand with one peak half-hour."""
    stamps = pd.date_range(f"{year}-01-03", periods=14 * 48, freq="30min")
    demand = np.ones(len(stamps))
    demand[stamps.hour * 2 + stamps.minute // 30 == slot] = 6.0
    return pd.DataFrame({"timestamp": stamps, "neighbourhood_id": nid, "demand_kwh": demand})


def _demand() -> pd.DataFrame:
    """N01 peaks at 18:00 each year, N02 moves from 18:00 to 19:00, N03 peaks at 14:00."""
    parts = [
        _days("N01", 2012, 36),
        _days("N01", 2013, 36),
        _days("N02", 2012, 36),
        _days("N02", 2013, 38),
        _days("N03", 2012, 28),
        _days("N03", 2013, 28),
    ]
    return pd.concat(parts, ignore_index=True)


def test_slot_to_clock():
    assert slot_to_clock(0) == "00:00"
    assert slot_to_clock(36) == "18:00"
    assert slot_to_clock(37) == "18:30"
    assert slot_to_clock(36.5) == "18:30"


def test_day_types_separate_weekend_and_bank_holiday():
    dates = pd.Series(pd.to_datetime(["2013-03-01", "2013-03-02", "2013-03-03", "2013-03-29"]))
    assert day_types(dates).tolist() == ["weekday", "saturday", "sunday", "bank_holiday"]


def test_each_day_has_one_peak_at_the_known_slot():
    daily = daily_peaks(_days("N01", 2012, 36))
    assert len(daily) == 14
    assert (daily["slot"] == 36).all()
    assert (daily["peak_kwh"] == 6.0).all()
    assert (daily["season"] == "winter").all()


def test_a_short_day_is_left_out():
    frame = _days("N01", 2012, 36)
    short = frame[
        ~(
            (frame["timestamp"].dt.date == pd.Timestamp("2012-01-04").date())
            & (frame["timestamp"].dt.hour >= 12)
        )
    ]
    assert len(daily_peaks(short)) == 13


def test_december_counts_towards_the_following_winter():
    stamps = pd.date_range("2012-12-03", periods=48, freq="30min")
    december = pd.DataFrame({"timestamp": stamps, "neighbourhood_id": "N01", "demand_kwh": np.arange(48.0)})
    assert daily_peaks(december)["season_year"].tolist() == [2013]


def test_peak_time_by_season_and_day_type():
    table = peak_time_by_season(daily_peaks(_demand()))
    n01 = table[(table["neighbourhood_id"] == "N01") & (table["day_type"] == "weekday")].iloc[0]
    assert n01["peak_time"] == "18:00"
    assert n01["days"] == 20
    assert set(table["day_type"]) == {"weekday", "saturday", "sunday"}


def test_peak_time_moves_by_the_known_amount():
    drift = peak_drift(peak_time_by_year(daily_peaks(_demand()))).set_index("neighbourhood_id")
    assert drift.loc["N01", "slots_moved"] == 0
    assert drift.loc["N02", "slots_moved"] == 2
    assert drift.loc["N02", "minutes_per_year"] == pytest.approx(60.0)
    assert drift.loc["N02", "first_year"] == 2012
    assert drift.loc["N02", "last_year"] == 2013


def test_only_the_neighbourhood_with_a_different_peak_is_named():
    compared = differing_neighbourhoods(peak_time_by_season(daily_peaks(_demand())))
    weekday = compared[compared["day_type"] == "weekday"].set_index("neighbourhood_id")
    assert weekday["differs"].to_dict() == {"N01": False, "N02": False, "N03": True}
    assert weekday.loc["N03", "difference_slots"] == -8


def test_two_neighbourhoods_are_not_compared():
    two = _demand()[lambda d: d["neighbourhood_id"] != "N03"]
    compared = differing_neighbourhoods(peak_time_by_season(daily_peaks(two)))
    assert not compared["comparable"].any()
    assert not compared["differs"].any()


def test_report_lists_winter_peaks_and_the_differing_neighbourhood(tmp_path):
    result = write_peak_timing_report(_demand(), tmp_path)
    report = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))["peak_timing"]
    assert report["winter_weekday_peak"]["N01"] == "18:00"
    assert report["differing"] == ["N03"]
    assert report["data_period"] == {"start": "2012-01-03", "end": "2013-01-16"}
    assert (tmp_path / "peak_timing_drift.csv").exists()
    assert len(result["by_year"]) == 6


def test_missing_columns_are_reported():
    with pytest.raises(ValueError, match="demand_kwh"):
        daily_peaks(_demand().drop(columns=["demand_kwh"]))
