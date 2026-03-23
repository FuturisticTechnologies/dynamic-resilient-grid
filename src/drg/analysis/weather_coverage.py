"""Weather series gap and coverage analysis (DRG-222).

The Open-Meteo temperature series is hourly. This module checks it for missing
hours and implausible values, groups them into gaps, reports the gaps by month and
fills them. Every value that is not an original reading is labelled with where it
came from:

* ``observed``      -- the reading as supplied;
* ``interpolated``  -- a short gap bridged in a straight line between its neighbours;
* ``climatology``   -- a long gap (or one at the end of the series) filled with the mean of
  the same hour of day in the same calendar month;
* ``unfilled``      -- no value could be supplied.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.report_io import data_period, update_run_report, write_report_table
from drg.data.validation import TEMPERATURE_RANGE_C

PLAUSIBLE_RANGE_C = TEMPERATURE_RANGE_C
# a jump of more than this between hours, with the series returning afterwards, is a spike
MAX_HOURLY_STEP_C = 8.0
# a gap of up to this many hours is bridged by interpolation; a longer one uses climatology
MAX_INTERPOLATE_HOURS = 3
PROVENANCE = ("observed", "interpolated", "climatology", "unfilled")


def hourly_series(weather: pd.DataFrame) -> pd.Series:
    """The temperature on a complete hourly grid, with missing hours as NaN."""
    missing = [c for c in ("timestamp", "temperature_c") if c not in weather.columns]
    if missing:
        raise ValueError(f"weather table is missing {missing}")
    stamps = pd.DatetimeIndex(pd.to_datetime(weather["timestamp"]))
    if stamps.tz is not None:
        stamps = stamps.tz_localize(None)
    series = pd.Series(weather["temperature_c"].to_numpy(dtype=float), index=stamps).sort_index()
    series = series[~series.index.duplicated()]
    return series.reindex(pd.date_range(series.index.min(), series.index.max(), freq="h"))


def implausible_mask(series: pd.Series) -> pd.Series:
    """Hours outside the plausible range or jumping too far from the previous hour."""
    low, high = PLAUSIBLE_RANGE_C
    out_of_range = (series < low) | (series > high)
    # a spike differs from both neighbours; a real front moves the level and is not flagged
    spike = ((series - series.shift(1)).abs() > MAX_HOURLY_STEP_C) & (
        (series - series.shift(-1)).abs() > MAX_HOURLY_STEP_C
    )
    return (out_of_range | spike).fillna(False)


def gap_runs(mask: pd.Series) -> pd.DataFrame:
    """Runs of consecutive True hours: first hour, last hour and length."""
    flagged = mask.astype(bool)
    group = (flagged != flagged.shift(fill_value=False)).cumsum()
    rows = [
        {"start": part.index[0], "end": part.index[-1], "hours": len(part)}
        for _, part in flagged[flagged].groupby(group[flagged])
    ]
    return pd.DataFrame(rows, columns=["start", "end", "hours"])


def fill_series(
    series: pd.Series, max_interpolate_hours: int = MAX_INTERPOLATE_HOURS
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fill missing and implausible hours; returns the labelled series and a log of each gap."""
    bad = series.isna() | implausible_mask(series)
    clean = series.mask(bad)
    climatology = clean.groupby([clean.index.month, clean.index.hour]).transform("mean")
    bridged = clean.interpolate(method="time", limit_area="inside")
    filled = clean.copy()
    provenance = pd.Series("observed", index=series.index)
    gap_hours = pd.Series(0, index=series.index)
    log = []
    for run in gap_runs(bad).itertuples(index=False):
        span = slice(run.start, run.end)
        inside = run.start > series.index[0] and run.end < series.index[-1]
        method = "interpolated" if inside and run.hours <= max_interpolate_hours else "climatology"
        filled.loc[span] = (bridged if method == "interpolated" else climatology).loc[span]
        provenance.loc[span] = method if filled.loc[span].notna().all() else "unfilled"
        gap_hours.loc[span] = run.hours
        reason = "missing" if series.loc[span].isna().all() else "implausible"
        log.append(
            {"start": run.start, "end": run.end, "hours": run.hours, "reason": reason, "filled_by": method}
        )
    out = pd.DataFrame(
        {
            "timestamp": series.index,
            "original": series.to_numpy(),
            "temperature_c": filled.to_numpy(),
            "provenance": provenance.to_numpy(),
            "gap_hours": gap_hours.to_numpy(),
        }
    )
    return out, pd.DataFrame(log, columns=["start", "end", "hours", "reason", "filled_by"])


def unlabelled_fills(filled: pd.DataFrame) -> pd.DataFrame:
    """Rows whose value differs from the original reading but are still labelled ``observed``."""
    changed = filled["original"].isna() | (filled["original"] != filled["temperature_c"])
    return filled[changed & (filled["provenance"] == "observed")]


def check_labels(filled: pd.DataFrame) -> None:
    """Raise when a filled value carries no provenance label."""
    bad = unlabelled_fills(filled)
    if not bad.empty:
        raise ValueError(f"{len(bad)} filled value(s) have no provenance label")


def provenance_counts(filled: pd.DataFrame) -> dict[str, int]:
    """Hours for each provenance label, including labels that were not used."""
    counts = filled["provenance"].value_counts()
    return {label: int(counts.get(label, 0)) for label in PROVENANCE}


def gaps_by_month(filled: pd.DataFrame, log: pd.DataFrame) -> pd.DataFrame:
    """Per month: hours, missing and implausible hours, how they were filled, and the longest gap."""
    month = filled["timestamp"].dt.to_period("M").astype(str).rename("month")
    reason = np.where(
        filled["original"].isna(), "missing", np.where(filled["provenance"] != "observed", "implausible", "")
    )
    table = pd.DataFrame(
        {
            "hours": filled.groupby(month).size(),
            "missing": pd.Series(reason == "missing", index=filled.index).groupby(month).sum(),
            "implausible": pd.Series(reason == "implausible", index=filled.index).groupby(month).sum(),
        }
    )
    for label in ("interpolated", "climatology", "unfilled"):
        table[label] = (filled["provenance"] == label).groupby(month).sum()
    if len(log):
        longest = log.assign(month=log["start"].dt.to_period("M").astype(str)).groupby("month")["hours"].max()
    else:
        longest = pd.Series(dtype=float)
    table["longest_gap_hours"] = longest.reindex(table.index).fillna(0).astype(int)
    table["share_filled"] = (
        table["hours"] - table["hours"] + table[["interpolated", "climatology", "unfilled"]].sum(axis=1)
    ) / table["hours"]
    return table.reset_index()


def write_weather_report(
    weather: pd.DataFrame,
    report_dir: str | Path,
    *,
    run_report: str | Path | None = None,
    max_interpolate_hours: int = MAX_INTERPOLATE_HOURS,
) -> dict[str, Any]:
    """Write the monthly gap table, the gap log and the labelled filled values; update the run report."""
    filled, log = fill_series(hourly_series(weather), max_interpolate_hours)
    check_labels(filled)
    monthly = gaps_by_month(filled, log)
    write_report_table(monthly, report_dir, "weather_gaps_by_month")
    write_report_table(log, report_dir, "weather_gap_log")
    write_report_table(filled[filled["provenance"] != "observed"], report_dir, "weather_filled_values")
    counts = provenance_counts(filled)
    summary = {
        "hours": int(len(filled)),
        "provenance_hours": counts,
        "gaps": int(len(log)),
        "longest_gap_hours": int(log["hours"].max()) if len(log) else 0,
        "max_interpolate_hours": max_interpolate_hours,
        "every_filled_value_labelled": True,
    }
    target = run_report or Path(report_dir) / "run_report.json"
    update_run_report(target, "weather_coverage", summary, data_period(filled))
    return {"filled": filled, "log": log, "monthly": monthly, "summary": summary}
