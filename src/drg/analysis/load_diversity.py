"""Load factor and diversity factor by neighbourhood (DRG-224).

* **Load factor** = mean demand / peak demand over the baseline data, between 0 and 1.
  A low value means a peaky load.
* **Diversity factor** = sum of the households' own maximum demands / the maximum
  demand of the group, always at least 1. A high value means households rarely peak
  together.

The first needs only the neighbourhood table. The second needs each household's own
peak; where the household readings are not to hand it is *implied* from an assumed
household maximum demand, and the output says which method was used.

Both factors are compared with a working range for domestic low-voltage groups and a
neighbourhood outside it is flagged with an explanation drawn from its own numbers.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.peak_timing import SEASON_BY_MONTH
from drg.analysis.report_io import data_period, update_run_report, write_report_table

HOURS_PER_PERIOD = 0.5
# working ranges (lower, upper); confirm against current DNO planning guidance before they are quoted
TYPICAL_RANGES = {"load_factor": (0.30, 0.55), "diversity_factor": (2.0, 5.0)}
RANGE_SOURCE = "working range for domestic low-voltage groups; confirm against current DNO planning guidance"
# used only when household-level peaks are not available
ASSUMED_HOUSEHOLD_MAX_KW = 6.0
REQUIRED = ("timestamp", "neighbourhood_id", "demand_kwh")


def _require(demand: pd.DataFrame) -> None:
    missing = [c for c in REQUIRED if c not in demand.columns]
    if missing:
        raise ValueError(f"demand table is missing {missing}")


def group_table(demand: pd.DataFrame) -> pd.DataFrame:
    """Mean, peak and 95th percentile demand in kW, the load factor and the household count."""
    _require(demand)
    frame = demand.dropna(subset=["demand_kwh"]).copy()
    frame["kw"] = frame["demand_kwh"] / HOURS_PER_PERIOD
    households = "n_households_registered" if "n_households_registered" in frame.columns else "n_households"
    grouped = frame.groupby("neighbourhood_id")
    table = pd.DataFrame(
        {
            "half_hours": grouped.size(),
            "mean_kw": grouped["kw"].mean(),
            "peak_kw": grouped["kw"].max(),
            "p95_kw": grouped["kw"].quantile(0.95),
            "households": grouped[households].max(),
        }
    )
    table["load_factor"] = table["mean_kw"] / table["peak_kw"]
    table["peak_to_p95"] = table["peak_kw"] / table["p95_kw"]
    return table.reset_index()


def seasonal_load_factors(demand: pd.DataFrame) -> pd.DataFrame:
    """Load factor for each neighbourhood and season of the data."""
    _require(demand)
    frame = demand.dropna(subset=["demand_kwh"]).copy()
    frame["season"] = pd.to_datetime(frame["timestamp"]).dt.month.map(SEASON_BY_MONTH)
    grouped = frame.groupby(["neighbourhood_id", "season"])["demand_kwh"]
    table = grouped.agg(half_hours="size", mean_kwh="mean", peak_kwh="max").reset_index()
    table["load_factor"] = table["mean_kwh"] / table["peak_kwh"]
    return table
