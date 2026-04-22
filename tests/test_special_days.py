"""Holiday and special-day demand effect (DRG-230)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.special_days import (
    christmas_day_profile,
    christmas_week_mask,
    classify_days,
    complete_days,
    daily_demand,
    day_type,
    effect_for_class,
    effect_table,
    overall_effect,
    school_holiday_dates,
    write_special_day_report,
)

SCHOOL = {pd.Timestamp("2013-03-18") + pd.Timedelta(days=i) for i in range(5)}


def _frame(days: pd.DatetimeIndex | None = None, kwh_per_half_hour: float = 0.25) -> pd.DataFrame:
    """One neighbourhood; every day has 48 half-hours at ``kwh_per_half_hour`` unless overridden below."""
    days = pd.date_range("2013-01-01", "2013-12-31", freq="D") if days is None else days
    stamps = pd.DatetimeIndex([d + pd.Timedelta(minutes=30 * i) for d in days for i in range(48)])
    frame = pd.DataFrame({"timestamp": stamps, "neighbourhood_id": "N01", "demand_kwh": kwh_per_half_hour})
    date = frame["timestamp"].dt.normalize()
    frame.loc[date == pd.Timestamp("2013-12-25"), "demand_kwh"] = 0.30  # Christmas Day is 20% higher
    frame.loc[date.isin(SCHOOL), "demand_kwh"] = 0.20  # school holiday is 20% lower
    return frame


def test_daily_demand_sums_half_hours():
    daily = daily_demand(_frame(pd.date_range("2013-02-01", periods=3)))
    assert daily["demand_kwh"].tolist() == pytest.approx([12.0] * 3)
    assert daily["n_half_hours"].tolist() == [48] * 3


def test_incomplete_days_are_dropped():
    frame = _frame(pd.date_range("2013-02-01", periods=3))
    frame = frame.drop(frame.index[:5])  # first day has 43 half-hours
    daily = complete_days(daily_demand(frame))
    assert len(daily) == 2
    assert daily["n_half_hours"].eq(48).all()


def test_day_types_and_christmas_week():
    dates = pd.Series(pd.to_datetime(["2013-02-01", "2013-02-02", "2013-02-03"]))
    assert day_type(dates).tolist() == ["weekday", "saturday", "sunday"]
    xmas = pd.Series(pd.to_datetime(["2013-12-23", "2013-12-24", "2013-12-31", "2014-01-01"]))
    assert christmas_week_mask(xmas).tolist() == [False, True, True, False]


def test_christmas_day_is_a_bank_holiday_not_christmas_week():
    days = classify_days(complete_days(daily_demand(_frame())), SCHOOL).set_index("date")
    assert days.loc["2013-12-25", "special"] == "bank_holiday"
    assert days.loc["2013-12-24", "special"] == "christmas_week"
    assert days.loc["2013-12-30", "special"] == "christmas_week"
    assert days.loc["2013-03-20", "special"] == "school_holiday"
    assert days.loc["2013-06-12", "special"] == "normal"


def _days():
    return classify_days(complete_days(daily_demand(_frame())), SCHOOL)


def test_school_holiday_effect_is_minus_twenty_percent():
    table = effect_table(_days()).set_index("special")
    assert table.loc["school_holiday", "effect_ratio"] == pytest.approx(0.8)
    assert table.loc["school_holiday", "effect_pct"] == pytest.approx(-20.0)
    assert table.loc["school_holiday", "n_special_days"] == 5


def test_comparable_days_share_day_type_and_month():
    matched = effect_for_class(_days(), "school_holiday")
    assert (matched["n_comparable"] >= 5).all()
    assert matched["normal_kwh"].eq(12.0).all()


def test_a_special_day_with_few_comparable_days_is_skipped():
    frame = _frame(pd.date_range("2013-12-20", "2013-12-31"))
    days = classify_days(complete_days(daily_demand(frame)), None)
    assert effect_for_class(days, "bank_holiday").empty  # only a few normal days in December here


def test_overall_effect_weights_by_special_days():
    table = pd.DataFrame(
        {
            "neighbourhood_id": ["A", "B"],
            "special": ["bank_holiday", "bank_holiday"],
            "n_special_days": [8, 2],
            "effect_ratio": [1.0, 2.0],
            "effect_pct": [0.0, 100.0],
        }
    )
    overall = overall_effect(table).iloc[0]
    assert overall["effect_ratio"] == pytest.approx(1.2)
    assert overall["n_special_days"] == 10
    assert overall["lowest_neighbourhood_pct"] == 0.0
    assert overall["highest_neighbourhood_pct"] == 100.0


def test_thin_evidence_flag_when_few_special_days():
    overall = overall_effect(effect_table(_days()))
    flags = overall.set_index("special")["thin_evidence"]
    assert bool(flags["school_holiday"]) is True  # 5 days is under the threshold of 8


def test_christmas_profile_is_relative_to_a_normal_weekday():
    profile = christmas_day_profile(_days()).set_index("day")
    assert profile.loc["25 Dec", "ratio_to_weekday"] == pytest.approx(1.2)
    assert profile.loc["27 Dec", "ratio_to_weekday"] == pytest.approx(1.0)


def test_school_calendar_file_is_read(tmp_path):
    path = tmp_path / "school.csv"
    pd.DataFrame({"date": ["2013-03-18", "2013-03-19"]}).to_csv(path, index=False)
    assert school_holiday_dates(path) == {pd.Timestamp("2013-03-18"), pd.Timestamp("2013-03-19")}


def test_report_has_effects_and_the_data_period(tmp_path):
    result = write_special_day_report(_frame(), tmp_path, school_holidays=SCHOOL)
    section = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))["special_day_effect"]
    assert section["effect_pct"]["school_holiday"] == pytest.approx(-20.0)
    assert section["school_holidays_supplied"] is True
    assert section["data_period"] == {"start": "2013-01-01", "end": "2013-12-31"}
    assert (tmp_path / "special_day_effect_overall.csv").exists()
    assert not result["by_neighbourhood"].empty


def test_without_a_school_calendar_the_report_says_so(tmp_path):
    write_special_day_report(_frame(), tmp_path)
    section = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))["special_day_effect"]
    assert section["school_holidays_supplied"] is False
    assert "school_holiday" not in section["effect_pct"]


def test_clock_change_days_are_not_counted_as_low_demand_days(tmp_path):
    frame = _frame()
    date = frame["timestamp"].dt.normalize()
    frame = frame[~((date == "2013-03-31") & (frame["timestamp"].dt.hour == 1))]  # 46 half-hours that day
    result = write_special_day_report(frame, tmp_path)
    assert result["summary"]["days_dropped_incomplete"] == 1
