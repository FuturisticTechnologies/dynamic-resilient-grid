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
