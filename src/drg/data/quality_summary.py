"""Data quality summary per neighbourhood: coverage by day (DRG-158).

For each neighbourhood the half-hourly series is laid on a complete grid and
every missing period is grouped into runs. A day then falls into one of three
groups:

* ``full``       -- every half-hour is present;
* ``short_gap``  -- something is missing, but every run touching the day is no
  longer than ``max_short_gap_periods`` (the cleaning rule interpolates these);
* ``long_gap``   -- at least one run touching the day is longer than that and
  stays missing.

The summary is written into the run report together with the date of the data,
so a reader can tell how current the figures are.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

PERIODS_PER_DAY = 48
DAY_GROUPS = ("full", "short_gap", "long_gap")


def _runs(missing: np.ndarray) -> np.ndarray:
    """Length of the missing run each period belongs to (0 where present)."""
    lengths = np.zeros(missing.size, dtype=int)
    start = None
    for i in range(missing.size + 1):
        if i < missing.size and missing[i]:
            if start is None:
                start = i
        elif start is not None:
            lengths[start:i] = i - start
            start = None
    return lengths


def neighbourhood_coverage(
    series: pd.Series,
    *,
    max_short_gap_periods: int = 6,
) -> dict[str, float | int | str]:
    """Day groups for one neighbourhood's half-hourly series indexed by timestamp."""
    series = series[~series.index.duplicated()].sort_index()
    grid = pd.date_range(series.index.min().normalize(), series.index.max(), freq="30min")
    values = series.reindex(grid)
    missing = values.isna().to_numpy()
    run_len = _runs(missing)
    days = pd.Series(grid.normalize())
    frame = pd.DataFrame(
        {
            "day": days.to_numpy(),
            "missing": missing,
            "long": run_len > max_short_gap_periods,
        }
    )
    per_day = frame.groupby("day").agg(missing=("missing", "any"), long=("long", "any"))
    slots = pd.Series(grid.normalize()).value_counts()
    per_day = per_day[slots.reindex(per_day.index).to_numpy() == PERIODS_PER_DAY]
    group = np.where(per_day["long"], "long_gap", np.where(per_day["missing"], "short_gap", "full"))
    counts = pd.Series(group).value_counts()
    n_days = len(per_day)
    return {
        "days": int(n_days),
        "full_days": int(counts.get("full", 0)),
        "short_gap_days": int(counts.get("short_gap", 0)),
        "long_gap_days": int(counts.get("long_gap", 0)),
        "share_full": round(counts.get("full", 0) / n_days, 4) if n_days else float("nan"),
        "share_short_gap": round(counts.get("short_gap", 0) / n_days, 4) if n_days else float("nan"),
        "share_long_gap": round(counts.get("long_gap", 0) / n_days, 4) if n_days else float("nan"),
        "missing_periods": int(missing.sum()),
        "data_start": str(series.index.min()),
        "data_end": str(series.index.max()),
    }


def summarise_coverage(
    demand: pd.DataFrame,
    *,
    value_col: str = "demand_kwh",
    neighbourhood_col: str = "neighbourhood_id",
    timestamp_col: str = "timestamp",
    max_short_gap_periods: int = 6,
) -> pd.DataFrame:
    """One row per neighbourhood with day-group shares and the date range of the data."""
    rows = []
    for nid, part in demand.groupby(neighbourhood_col):
        series = pd.Series(
            part[value_col].to_numpy(dtype=float),
            index=pd.DatetimeIndex(pd.to_datetime(part[timestamp_col])),
        )
        rows.append(
            {
                "neighbourhood": str(nid),
                **neighbourhood_coverage(series, max_short_gap_periods=max_short_gap_periods),
            }
        )
    return pd.DataFrame(rows)
