"""Peak demand timing by season and neighbourhood (DRG-218).

For every neighbourhood and day the half-hour of the highest demand is found. The
daily peaks are then summarised by season and day type, followed over the years
of data, and compared across neighbourhoods so that a neighbourhood that peaks at
a different time from the rest is named.

A half-hour *slot* runs from 0 (00:00) to 47 (23:30).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.report_io import data_period, update_run_report, write_report_table
from drg.data.uk_calendar import bank_holiday_mask

# fmt: off
SEASON_BY_MONTH = {
    12: "winter", 1: "winter", 2: "winter",
    3: "spring", 4: "spring", 5: "spring",
    6: "summer", 7: "summer", 8: "summer",
    9: "autumn", 10: "autumn", 11: "autumn",
}
# fmt: on
# a neighbourhood differs from the rest when its median peak is more than this many slots away
TOLERANCE_SLOTS = 2
# a day with fewer readings than this may have lost its true peak, so it is left out
MIN_PERIODS_PER_DAY = 40


def slot_to_clock(slot: float) -> str:
    """``HH:MM`` for a half-hour slot; a half-way median rounds up to the next slot."""
    whole = int(np.floor(slot + 0.5))
    return f"{whole // 2:02d}:{30 * (whole % 2):02d}"


def day_types(dates: pd.Series) -> pd.Series:
    """``weekday``, ``saturday``, ``sunday`` or ``bank_holiday`` for each date."""
    index = pd.DatetimeIndex(dates)
    weekday = index.dayofweek
    kind = np.select(
        [bank_holiday_mask(index), weekday == 5, weekday == 6],
        ["bank_holiday", "saturday", "sunday"],
        default="weekday",
    )
    return pd.Series(kind, index=dates.index)


def prepare_days(demand: pd.DataFrame) -> pd.DataFrame:
    """Keep the columns needed and add the date and the half-hour slot."""
    missing = [c for c in ("timestamp", "neighbourhood_id", "demand_kwh") if c not in demand.columns]
    if missing:
        raise ValueError(f"demand table is missing {missing}")
    frame = demand[["timestamp", "neighbourhood_id", "demand_kwh"]].dropna().copy()
    stamps = pd.to_datetime(frame["timestamp"])
    frame["timestamp"] = stamps
    frame["date"] = stamps.dt.normalize()
    frame["slot"] = stamps.dt.hour * 2 + stamps.dt.minute // 30
    return frame


def daily_peaks(demand: pd.DataFrame) -> pd.DataFrame:
    """One row per neighbourhood and date: peak slot, peak size, season and day type."""
    frame = prepare_days(demand)
    readings = frame.groupby(["neighbourhood_id", "date"])["slot"].transform("size")
    frame = frame[readings >= MIN_PERIODS_PER_DAY]
    top = frame.groupby(["neighbourhood_id", "date"])["demand_kwh"].idxmax()
    peaks = frame.loc[top, ["neighbourhood_id", "date", "slot", "demand_kwh"]]
    peaks = peaks.rename(columns={"demand_kwh": "peak_kwh"}).reset_index(drop=True)
    peaks["season"] = peaks["date"].dt.month.map(SEASON_BY_MONTH)
    # December belongs to the winter that ends in the following year
    peaks["season_year"] = peaks["date"].dt.year + (peaks["date"].dt.month == 12).astype(int)
    peaks["day_type"] = day_types(peaks["date"])
    return peaks


def peak_time_by_season(daily: pd.DataFrame) -> pd.DataFrame:
    """Median and most common peak slot per neighbourhood, season and day type."""
    grouped = daily.groupby(["neighbourhood_id", "season", "day_type"])
    table = grouped.agg(
        days=("slot", "size"),
        median_slot=("slot", "median"),
        mode_slot=("slot", lambda s: int(s.mode().iloc[0])),
        mean_peak_kwh=("peak_kwh", "mean"),
    ).reset_index()
    table["peak_time"] = table["median_slot"].map(slot_to_clock)
    return table


def peak_time_by_year(daily: pd.DataFrame) -> pd.DataFrame:
    """Median weekday peak slot per neighbourhood, season and year of data."""
    weekdays = daily[daily["day_type"] == "weekday"]
    table = (
        weekdays.groupby(["neighbourhood_id", "season", "season_year"])
        .agg(days=("slot", "size"), median_slot=("slot", "median"))
        .reset_index()
    )
    table["peak_time"] = table["median_slot"].map(slot_to_clock)
    return table


def peak_drift(by_year: pd.DataFrame) -> pd.DataFrame:
    """First-to-last movement and fitted trend of the peak time for each neighbourhood and season."""
    rows = []
    for (nid, season), part in by_year.groupby(["neighbourhood_id", "season"]):
        part = part.sort_values("season_year")
        years = part["season_year"].to_numpy(dtype=float)
        slots = part["median_slot"].to_numpy(dtype=float)
        slope = float(np.polyfit(years, slots, 1)[0]) if len(part) >= 2 else float("nan")
        rows.append(
            {
                "neighbourhood_id": nid,
                "season": season,
                "first_year": int(years[0]),
                "last_year": int(years[-1]),
                "slots_moved": float(slots[-1] - slots[0]),
                "minutes_per_year": slope * 30.0,
            }
        )
    return pd.DataFrame(rows)


def differing_neighbourhoods(by_season: pd.DataFrame, tolerance: float = TOLERANCE_SLOTS) -> pd.DataFrame:
    """Compare each neighbourhood's median peak slot with the median of all neighbourhoods."""
    table = by_season.copy()
    reference = table.groupby(["season", "day_type"])["median_slot"].transform("median")
    table["reference_slot"] = reference
    table["difference_slots"] = table["median_slot"] - reference
    # with fewer than three neighbourhoods "the rest" is a single site, so nothing is flagged
    table["comparable"] = table.groupby(["season", "day_type"])["median_slot"].transform("size") >= 3
    table["differs"] = table["comparable"] & (table["difference_slots"].abs() > tolerance)
    return table


def write_peak_timing_report(
    demand: pd.DataFrame,
    report_dir: str | Path,
    *,
    run_report: str | Path | None = None,
    tolerance: float = TOLERANCE_SLOTS,
) -> dict[str, Any]:
    """Write the tables as CSV and add the winter weekday peak times to the run report."""
    daily = daily_peaks(demand)
    by_season = peak_time_by_season(daily)
    by_year = peak_time_by_year(daily)
    drift = peak_drift(by_year)
    compared = differing_neighbourhoods(by_season, tolerance)
    write_report_table(by_season, report_dir, "peak_timing_by_season")
    write_report_table(by_year, report_dir, "peak_timing_by_year")
    write_report_table(drift, report_dir, "peak_timing_drift")
    write_report_table(compared, report_dir, "peak_timing_comparison")
    winter = by_season[(by_season["season"] == "winter") & (by_season["day_type"] == "weekday")]
    summary = {
        "winter_weekday_peak": dict(zip(winter["neighbourhood_id"], winter["peak_time"])),
        "differing": sorted(compared.loc[compared["differs"], "neighbourhood_id"].unique().tolist()),
        "tolerance_slots": tolerance,
    }
    target = run_report or Path(report_dir) / "run_report.json"
    update_run_report(target, "peak_timing", summary, data_period(demand))
    return {
        "by_season": by_season,
        "by_year": by_year,
        "drift": drift,
        "comparison": compared,
        "summary": summary,
    }
