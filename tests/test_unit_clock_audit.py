"""Unit and clock-change consistency audit (DRG-234)."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from drg.analysis.unit_clock_audit import (
    OK,
    UNCLEAR,
    WARNING,
    audit_units_and_clock,
    check_declared_units,
    check_interval,
    check_kw_kwh_pair,
    clock_change_days,
    duplicate_timestamps,
    half_hours_per_day,
    time_basis,
    unit_from_name,
    write_unit_clock_report,
)


def _stamps(start: str, end: str, tz: str | None = None) -> pd.Series:
    """Half-hourly local timestamps. With ``tz`` the wall clock is Europe/London and the days shorten and lengthen."""
    if tz is None:
        return pd.Series(pd.date_range(start, end, freq="30min", inclusive="left"))
    utc = pd.date_range(start, end, freq="30min", inclusive="left", tz="UTC")
    return pd.Series(utc.tz_convert(tz).tz_localize(None))


def _local() -> pd.Series:
    return _stamps("2013-03-30", "2013-04-02", "Europe/London").pipe(
        lambda s: pd.concat([s, _stamps("2013-10-26", "2013-10-30", "Europe/London")], ignore_index=True)
    )


def _uniform() -> pd.Series:
    return pd.concat(
        [_stamps("2013-03-30", "2013-04-02"), _stamps("2013-10-26", "2013-10-30")], ignore_index=True
    )


def test_units_from_column_names():
    assert unit_from_name("demand_kwh") == "kwh"
    assert unit_from_name("peak_KW") == "kw"
    assert unit_from_name("kwh") == "kwh"
    assert unit_from_name("demand") is None


def test_declared_units_against_names_and_missing_columns():
    frame = pd.DataFrame({"demand_kwh": [1.0], "peak_kw": [2.0], "load": [3.0], "n_load_points": [4]})
    rows = {
        r["item"]: r
        for r in check_declared_units(frame, {"demand_kwh": "kWh", "peak_kw": "kWh", "gone_kw": "kW"})
    }
    assert rows["demand_kwh"]["status"] == OK
    assert rows["peak_kw"]["status"] == WARNING
    assert rows["gone_kw"]["status"] == WARNING
    assert rows["load"]["status"] == UNCLEAR
    assert "n_load_points" not in rows


def test_kw_should_be_twice_kwh_for_half_hours():
    good = pd.DataFrame({"e_kwh": [0.5, 1.0, 0.25], "p_kw": [1.0, 2.0, 0.5]})
    assert check_kw_kwh_pair(good, "e_kwh", "p_kw")["status"] == OK
    same = good.assign(p_kw=good["e_kwh"])
    result = check_kw_kwh_pair(same, "e_kwh", "p_kw")
    assert result["status"] == WARNING
    assert "same unit" in result["detail"]
    empty = pd.DataFrame({"e_kwh": [0.0], "p_kw": [0.0]})
    assert check_kw_kwh_pair(empty, "e_kwh", "p_kw")["status"] == UNCLEAR
