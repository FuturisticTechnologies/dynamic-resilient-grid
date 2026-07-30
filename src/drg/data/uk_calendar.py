"""UK calendar effects used by the synthetic generator and the calibration checks.

Three things drive calendar structure in domestic half-hourly demand:

* **Bank holidays** - households behave as on a weekend, and the Christmas /
  New Year period additionally lifts consumption (everyone is home, cooking).
* **British Summer Time** - smart-meter timestamps are wall-clock, so when the
  clocks change, sunset jumps by an hour relative to the 48-period grid and
  evening lighting demand steps with it.
* **Daylight** - lighting demand only exists when it is dark and people are
  awake, so it follows sunrise / sunset rather than a fixed clock window.

Everything here is vectorised over a ``DatetimeIndex`` of naive wall-clock
(Europe/London) timestamps - the same convention as the Low Carbon London
release and the synthetic generator.
"""

from __future__ import annotations

import datetime as dt
from functools import lru_cache

import numpy as np
import pandas as pd

# London (Greater London Authority centroid, same as configs/config.yaml)
LONDON_LATITUDE = 51.5072
LONDON_LONGITUDE = -0.1276

# Christmas-period days that receive the holiday uplift, as month * 100 + day
FESTIVE_DAYS = frozenset({1224, 1225, 1226, 1231, 101})

# One-off England & Wales bank holidays and moved holidays, by year.
# Source: GOV.UK bank holiday announcements.
_SPECIAL_HOLIDAYS: dict[int, list[dt.date]] = {
    2011: [dt.date(2011, 4, 29)],  # Royal Wedding
    2012: [dt.date(2012, 6, 5)],  # Diamond Jubilee
    2020: [],
    2022: [
        dt.date(2022, 6, 3),
        dt.date(2022, 9, 19),
    ],  # Platinum Jubilee, State Funeral
    2023: [dt.date(2023, 5, 8)],  # Coronation
}
# Years in which a standard holiday was moved: (standard date, actual date)
_MOVED_HOLIDAYS: dict[int, list[tuple[dt.date, dt.date]]] = {
    2012: [(dt.date(2012, 5, 28), dt.date(2012, 6, 4))],  # spring -> jubilee weekend
    2020: [(dt.date(2020, 5, 4), dt.date(2020, 5, 8))],  # early May -> VE Day
    2022: [(dt.date(2022, 5, 30), dt.date(2022, 6, 2))],  # spring -> jubilee weekend
}


# --------------------------------------------------------------------------
# bank holidays
# --------------------------------------------------------------------------
def easter_sunday(year: int) -> dt.date:
    """Western Easter Sunday (anonymous Gregorian computus)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    ell = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ell) // 451
    month, day = divmod(h + ell - 7 * m + 114, 31)
    return dt.date(year, month, day + 1)


def _first_monday(year: int, month: int) -> dt.date:
    first = dt.date(year, month, 1)
    return first + dt.timedelta(days=(7 - first.weekday()) % 7)


def _last_weekday(year: int, month: int, weekday: int) -> dt.date:
    """Last ``weekday`` (Mon=0 ... Sun=6) of the month."""
    nxt = dt.date(year + (month == 12), month % 12 + 1, 1)
    last = nxt - dt.timedelta(days=1)
    return last - dt.timedelta(days=(last.weekday() - weekday) % 7)


def _substitute(day: dt.date, taken: set[dt.date]) -> dt.date:
    """Roll a weekend holiday forward to the next free weekday."""
    while day.weekday() >= 5 or day in taken:
        day += dt.timedelta(days=1)
    return day


@lru_cache(maxsize=64)
def england_wales_bank_holidays(year: int) -> frozenset[dt.date]:
    """Every England & Wales bank holiday in ``year`` (including substitutes)."""
    easter = easter_sunday(year)
    days: set[dt.date] = {
        easter - dt.timedelta(days=2),  # Good Friday
        easter + dt.timedelta(days=1),  # Easter Monday
        _first_monday(year, 5),  # Early May
        _last_weekday(year, 5, 0),  # Spring
        _last_weekday(year, 8, 0),  # Summer
    }
    for standard, actual in _MOVED_HOLIDAYS.get(year, []):
        days.discard(standard)
        days.add(actual)
    days.update(_SPECIAL_HOLIDAYS.get(year, []))

    # New Year, Christmas and Boxing Day roll to the next free weekday
    days.add(_substitute(dt.date(year, 1, 1), days))
    christmas = _substitute(dt.date(year, 12, 25), days)
    days.add(christmas)
    days.add(_substitute(dt.date(year, 12, 26), days))
    return frozenset(days)


def bank_holiday_mask(index: pd.DatetimeIndex) -> np.ndarray:
    """Boolean mask: timestamp falls on an England & Wales bank holiday."""
    dates = index.normalize()
    holidays: set[pd.Timestamp] = set()
    for year in np.unique(index.year):
        holidays.update(pd.Timestamp(d) for d in england_wales_bank_holidays(int(year)))
    return np.asarray(dates.isin(list(holidays)))


def festive_mask(index: pd.DatetimeIndex) -> np.ndarray:
    """Boolean mask: timestamp falls in the Christmas / New Year uplift days."""
    return np.isin(month_day(index), list(FESTIVE_DAYS))


def month_day(index: pd.DatetimeIndex) -> np.ndarray:
    """``month * 100 + day`` as integers (fast, sortable stand-in for "%m-%d")."""
    return index.month.to_numpy() * 100 + index.day.to_numpy()


# --------------------------------------------------------------------------
# British Summer Time
# --------------------------------------------------------------------------
def bst_bounds(year: int) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Wall-clock start/end of BST: last Sunday of March / October, 01:00."""
    start = _last_weekday(year, 3, 6)
    end = _last_weekday(year, 10, 6)
    return (
        pd.Timestamp(start) + pd.Timedelta(hours=1),
        pd.Timestamp(end) + pd.Timedelta(hours=1),
    )


def is_bst(index: pd.DatetimeIndex) -> np.ndarray:
    """Boolean mask: wall-clock timestamp is in British Summer Time."""
    out = np.zeros(len(index), dtype=bool)
    years = index.year.to_numpy()
    for year in np.unique(years):
        start, end = bst_bounds(int(year))
        sel = years == year
        out[sel] = (index[sel] >= start) & (index[sel] < end)
    return out


# --------------------------------------------------------------------------
# daylight
# --------------------------------------------------------------------------
def sun_times(
    index: pd.DatetimeIndex,
    latitude: float = LONDON_LATITUDE,
    longitude: float = LONDON_LONGITUDE,
) -> tuple[np.ndarray, np.ndarray]:
    """Approximate local wall-clock sunrise and sunset, in decimal hours.

    NOAA-style approximation (declination + equation of time, -0.833 deg
    refraction-corrected horizon), accurate to a few minutes - far finer than
    the 30-minute resolution it is used at. BST is applied, so the clock-change
    step appears exactly as it does in metered data.
    """
    doy = index.dayofyear.to_numpy(dtype=float)
    gamma = 2 * np.pi / 365.0 * (doy - 1)
    decl = (
        0.006918
        - 0.399912 * np.cos(gamma)
        + 0.070257 * np.sin(gamma)
        - 0.006758 * np.cos(2 * gamma)
        + 0.000907 * np.sin(2 * gamma)
        - 0.002697 * np.cos(3 * gamma)
        + 0.00148 * np.sin(3 * gamma)
    )
    eqtime_min = 229.18 * (
        0.000075
        + 0.001868 * np.cos(gamma)
        - 0.032077 * np.sin(gamma)
        - 0.014615 * np.cos(2 * gamma)
        - 0.040849 * np.sin(2 * gamma)
    )
    lat = np.radians(latitude)
    cos_ha = (np.sin(np.radians(-0.833)) - np.sin(lat) * np.sin(decl)) / (np.cos(lat) * np.cos(decl))
    half_day_h = np.degrees(np.arccos(np.clip(cos_ha, -1.0, 1.0))) / 15.0
    solar_noon_utc_h = 12.0 - longitude / 15.0 - eqtime_min / 60.0
    offset = is_bst(index).astype(float)
    sunrise = solar_noon_utc_h - half_day_h + offset
    sunset = solar_noon_utc_h + half_day_h + offset
    return sunrise, sunset


def is_dark(index: pd.DatetimeIndex, **kwargs: float) -> np.ndarray:
    """Boolean mask: the half-hour midpoint is before sunrise or after sunset."""
    sunrise, sunset = sun_times(index, **kwargs)
    mid_h = index.hour.to_numpy() + (index.minute.to_numpy() + 15.0) / 60.0
    return (mid_h < sunrise) | (mid_h > sunset)
