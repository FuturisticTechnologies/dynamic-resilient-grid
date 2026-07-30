"""England & Wales calendar: bank holidays, BST and daylight."""

from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
import pytest

from drg.data.uk_calendar import (
    bank_holiday_mask,
    bst_bounds,
    easter_sunday,
    england_wales_bank_holidays,
    festive_mask,
    is_bst,
    is_dark,
    sun_times,
)


@pytest.mark.parametrize(
    "year, expected",
    [(2012, dt.date(2012, 4, 8)), (2013, dt.date(2013, 3, 31)), (2014, dt.date(2014, 4, 20)),
     (2019, dt.date(2019, 4, 21)), (2024, dt.date(2024, 3, 31))],
)  # fmt: skip
def test_easter_sunday(year, expected):
    assert easter_sunday(year) == expected


def test_2012_includes_diamond_jubilee_and_moves_spring_holiday():
    days = england_wales_bank_holidays(2012)
    assert dt.date(2012, 6, 4) in days
    assert dt.date(2012, 6, 5) in days
    assert dt.date(2012, 5, 28) not in days
    # New Year's Day 2012 was a Sunday -> substitute Monday 2 January
    assert dt.date(2012, 1, 2) in days
    assert len(days) == 9


def test_2013_standard_year():
    assert sorted(england_wales_bank_holidays(2013)) == [
        dt.date(2013, 1, 1),
        dt.date(2013, 3, 29),
        dt.date(2013, 4, 1),
        dt.date(2013, 5, 6),
        dt.date(2013, 5, 27),
        dt.date(2013, 8, 26),
        dt.date(2013, 12, 25),
        dt.date(2013, 12, 26),
    ]


@pytest.mark.parametrize(
    "year, expected",
    [
        (2010, {dt.date(2010, 12, 27), dt.date(2010, 12, 28)}),  # Sat + Sun
        (2016, {dt.date(2016, 12, 26), dt.date(2016, 12, 27)}),  # Sun + Mon
        (2021, {dt.date(2021, 12, 27), dt.date(2021, 12, 28)}),  # Sat + Sun
    ],
)
def test_christmas_substitute_days(year, expected):
    days = england_wales_bank_holidays(year)
    december = {d for d in days if d.month == 12}
    assert december == expected


def test_holidays_are_always_weekdays():
    for year in range(2010, 2030):
        assert all(d.weekday() < 5 for d in england_wales_bank_holidays(year)), year


def test_bank_holiday_mask_marks_whole_day():
    idx = pd.date_range("2013-04-01", periods=96, freq="30min")  # Easter Monday + Tuesday
    mask = bank_holiday_mask(idx)
    assert mask[:48].all()
    assert not mask[48:].any()


def test_festive_mask():
    idx = pd.DatetimeIndex(["2013-12-24 12:00", "2013-12-27 12:00", "2014-01-01 00:00"])
    assert festive_mask(idx).tolist() == [True, False, True]


def test_bst_bounds_2013():
    start, end = bst_bounds(2013)
    assert start == pd.Timestamp("2013-03-31 01:00")
    assert end == pd.Timestamp("2013-10-27 01:00")


def test_is_bst():
    idx = pd.DatetimeIndex(["2013-01-15", "2013-07-15", "2013-10-26 23:30", "2013-10-28"])
    assert is_bst(idx).tolist() == [False, True, True, False]


def _hours(text: str) -> float:
    h, m = text.split(":")
    return int(h) + int(m) / 60


@pytest.mark.parametrize(
    "day, sunrise, sunset",
    [
        ("2013-06-21", "04:43", "21:21"),  # midsummer, BST
        ("2013-12-21", "08:04", "15:53"),  # midwinter, GMT
        ("2013-10-26", "07:45", "17:47"),  # day before clocks go back
        ("2013-10-28", "06:49", "16:43"),  # day after
    ],
)
def test_london_sun_times_within_ten_minutes(day, sunrise, sunset):
    rise, set_ = sun_times(pd.DatetimeIndex([f"{day} 12:00"]))
    assert abs(rise[0] - _hours(sunrise)) < 10 / 60
    assert abs(set_[0] - _hours(sunset)) < 10 / 60


def test_sunset_jumps_one_hour_at_clock_change():
    _, sunset = sun_times(pd.DatetimeIndex(["2013-10-26 12:00", "2013-10-27 12:00"]))
    assert np.isclose(sunset[0] - sunset[1], 1.0, atol=0.1)


def test_is_dark():
    idx = pd.DatetimeIndex(["2013-06-21 00:00", "2013-06-21 12:00", "2013-12-21 17:00"])
    assert is_dark(idx).tolist() == [True, False, True]
