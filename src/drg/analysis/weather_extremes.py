"""Cold-snap and heatwave stress events against the rest of the year (DRG-241).

The coldest and hottest runs of days in the observed weather series are found first. Modelled
demand and stress frequency in those periods are then compared with every other day of the
data, for each neighbourhood. Last, the modelled temperature is checked against the observed
one: the modelled extremes are in line with the observed ones when they fall on the same days
and the temperature is within a tolerance.

Temperatures are daily means. A day only counts when enough of its readings are present, so a
half-empty day cannot look like a cold snap.
"""

from __future__ import annotations

import pandas as pd

# the length of a cold snap or heatwave, in days
WINDOW_DAYS = 3
# a day needs this many readings to count: hourly weather, and half-hourly modelled temperature
MIN_HOURS_PER_DAY = 18
MIN_PERIODS_PER_DAY = 36
# modelled and observed mean temperatures of a period agree when they are within this many degrees
TOLERANCE_C = 1.5
# and the modelled extreme must cover at least this share of the observed extreme's days
MIN_OVERLAP = 0.5
KINDS = ("cold_snap", "heatwave")
PERIOD_COLUMNS = ["kind", "rank", "start", "end", "days", "mean_c", "extreme_c"]


def daily_temperature(frame: pd.DataFrame, min_readings: int = MIN_HOURS_PER_DAY) -> pd.DataFrame:
    """Mean, lowest and highest temperature of each calendar day that has enough readings."""
    missing = [c for c in ("timestamp", "temperature_c") if c not in frame.columns]
    if missing:
        raise ValueError(f"temperature table is missing {missing}")
    stamps = pd.DatetimeIndex(pd.to_datetime(frame["timestamp"]))
    if stamps.tz is not None:
        stamps = stamps.tz_localize(None)
    readings = pd.Series(frame["temperature_c"].to_numpy(dtype=float), index=stamps).dropna()
    if readings.empty:
        raise ValueError("the temperature series has no readings")
    daily = readings.groupby(readings.index.normalize()).agg(
        mean_c="mean", min_c="min", max_c="max", readings="size"
    )
    daily.index.name = "date"
    return daily[daily["readings"] >= min_readings].reset_index()


def extreme_periods(daily: pd.DataFrame, window_days: int = WINDOW_DAYS, count: int = 1) -> pd.DataFrame:
    """The coldest and hottest runs of ``window_days`` consecutive days, best first."""
    if window_days < 1:
        raise ValueError("a window must be at least one day")
    by_date = daily.set_index("date").asfreq("D")
    if len(by_date) < window_days:
        raise ValueError(
            f"the weather series covers {len(by_date)} days, fewer than the {window_days}-day window"
        )
    rolling = by_date["mean_c"].rolling(window_days, min_periods=window_days).mean().dropna()
    rows = []
    for kind, ascending in (("cold_snap", True), ("heatwave", False)):
        picked: list[tuple[pd.Timestamp, pd.Timestamp]] = []
        ranked = rolling.sort_values(ascending=ascending, kind="stable")
        for end, mean in ranked.items():
            start = end - pd.Timedelta(days=window_days - 1)
            # a run that shares a day with one already chosen is the same event, not the next one
            if any(start <= other_end and end >= other_start for other_start, other_end in picked):
                continue
            picked.append((start, end))
            rank = len(picked)
            window = by_date.loc[start:end]
            extreme = window["min_c"].min() if kind == "cold_snap" else window["max_c"].max()
            rows.append(
                {
                    "kind": kind,
                    "rank": rank,
                    "start": start,
                    "end": end,
                    "days": window_days,
                    "mean_c": float(mean),
                    "extreme_c": float(extreme),
                }
            )
            if rank == count:
                break
    return pd.DataFrame(rows, columns=PERIOD_COLUMNS)


def label_days(dates: pd.Series, periods: pd.DataFrame) -> pd.Series:
    """``cold_snap``, ``heatwave`` or ``rest`` for each date; ``rest`` is every day outside the periods."""
    labels = pd.Series("rest", index=dates.index, dtype=object)
    for period in periods.itertuples(index=False):
        labels.loc[(dates >= period.start) & (dates <= period.end)] = period.kind
    return labels
