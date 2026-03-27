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
# a half-hour with fewer than this share of homes reporting understates demand and the peak
MIN_COVERAGE = 0.5


def _require(demand: pd.DataFrame) -> None:
    missing = [c for c in REQUIRED if c not in demand.columns]
    if missing:
        raise ValueError(f"demand table is missing {missing}")


def _usable_half_hours(demand: pd.DataFrame, min_coverage: float = MIN_COVERAGE) -> pd.DataFrame:
    """Half-hours with a value and, where counts exist, at least ``min_coverage`` of homes reporting."""
    frame = demand.dropna(subset=["demand_kwh"])
    if {"n_households_reporting", "n_households_registered"} <= set(frame.columns):
        share = frame["n_households_reporting"] / frame["n_households_registered"]
        frame = frame[share >= min_coverage]
    return frame.copy()


def group_table(demand: pd.DataFrame) -> pd.DataFrame:
    """Mean, peak and 95th percentile demand in kW, the load factor and the household count."""
    _require(demand)
    frame = _usable_half_hours(demand)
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


def diversity_from_household_peaks(household_peaks: pd.DataFrame, group: pd.DataFrame) -> pd.Series:
    """Sum of the households' own maxima over the group maximum, per neighbourhood.

    ``household_peaks`` has ``neighbourhood_id``, ``household_id`` and ``peak_kwh``, the
    highest half-hour of each household.
    """
    missing = [
        c for c in ("neighbourhood_id", "household_id", "peak_kwh") if c not in household_peaks.columns
    ]
    if missing:
        raise ValueError(f"household peaks are missing {missing}")
    own_max_kw = household_peaks.groupby("neighbourhood_id")["peak_kwh"].sum() / HOURS_PER_PERIOD
    return (own_max_kw / group.set_index("neighbourhood_id")["peak_kw"]).dropna().rename("diversity_factor")


def diversity_from_assumption(
    group: pd.DataFrame, household_max_kw: float = ASSUMED_HOUSEHOLD_MAX_KW
) -> pd.Series:
    """Registered households times the assumed household maximum, over the group maximum."""
    indexed = group.set_index("neighbourhood_id")
    return (indexed["households"] * household_max_kw / indexed["peak_kw"]).rename("diversity_factor")


def factor_table(
    demand: pd.DataFrame,
    household_peaks: pd.DataFrame | None = None,
    household_max_kw: float = ASSUMED_HOUSEHOLD_MAX_KW,
) -> pd.DataFrame:
    """Load and diversity factor per neighbourhood, with the method behind the diversity figure."""
    table = group_table(demand)
    diversity = diversity_from_assumption(table, household_max_kw)
    method = pd.Series("assumed household maximum", index=diversity.index)
    if household_peaks is not None:
        measured = diversity_from_household_peaks(household_peaks, table)
        diversity.loc[measured.index] = measured
        method.loc[measured.index] = "household peaks"
    table["diversity_factor"] = table["neighbourhood_id"].map(diversity)
    table["diversity_method"] = table["neighbourhood_id"].map(method)
    table["admd_kw_per_household"] = table["peak_kw"] / table["households"]
    return table


def flag_outside_range(
    table: pd.DataFrame, ranges: dict[str, tuple[float, float]] | None = None
) -> pd.DataFrame:
    """Add a ``below``/``within``/``above`` status for each factor and an overall flag."""
    limits = {**TYPICAL_RANGES, **(ranges or {})}
    out = table.copy()
    for name, (low, high) in limits.items():
        out[f"{name}_status"] = np.where(
            out[name] < low, "below", np.where(out[name] > high, "above", "within")
        )
    out["outside_range"] = (out["load_factor_status"] != "within") | (
        out["diversity_factor_status"] != "within"
    )
    return out


def _explain(row: pd.Series, name: str) -> str:
    status = row[f"{name}_status"]
    if name == "load_factor":
        if status == "above":
            return "demand is unusually flat; check for a non-domestic load or a smoothed series"
        if row["peak_to_p95"] > 1.25:
            return (
                f"the peak is {row['peak_to_p95']:.2f} times the 95th percentile, so a few extreme "
                "half-hours set the peak and pull the load factor down"
            )
        return "demand is strongly evening-peaked over a low overnight base, as expected for domestic load"
    assumed = row["diversity_method"] == "assumed household maximum"
    basis = f" (assumed household maximum {ASSUMED_HOUSEHOLD_MAX_KW:g} kW)" if assumed else ""
    if status == "below":
        if row["households"] < 50:
            return (
                f"only {int(row['households'])} households: a small group peaks together, so diversity is low"
            )
        return f"household maxima are low against the group peak{basis}; households may peak together"
    return f"the group peak is low against the sum of household maxima{basis}; check the household maximum or smoothing"


def explain_flags(flagged: pd.DataFrame) -> pd.DataFrame:
    """Add an ``explanation`` for every factor outside its range, empty where both are within."""
    texts = []
    for _, row in flagged.iterrows():
        parts = [
            _explain(row, n) for n in ("load_factor", "diversity_factor") if row[f"{n}_status"] != "within"
        ]
        texts.append("; ".join(parts))
    return flagged.assign(explanation=texts)


def write_factor_report(
    demand: pd.DataFrame,
    report_dir: str | Path,
    *,
    household_peaks: pd.DataFrame | None = None,
    household_max_kw: float = ASSUMED_HOUSEHOLD_MAX_KW,
    run_report: str | Path | None = None,
) -> dict[str, Any]:
    """Write the factor and seasonal tables and add the flagged neighbourhoods to the run report."""
    table = explain_flags(flag_outside_range(factor_table(demand, household_peaks, household_max_kw)))
    seasonal = seasonal_load_factors(demand)
    write_report_table(table, report_dir, "load_diversity_factors")
    write_report_table(seasonal, report_dir, "load_factor_by_season")
    flagged = table[table["outside_range"]]
    summary = {
        "ranges": {k: list(v) for k, v in TYPICAL_RANGES.items()},
        "range_source": RANGE_SOURCE,
        "flagged": dict(zip(flagged["neighbourhood_id"], flagged["explanation"])),
        "diversity_methods": sorted(table["diversity_method"].unique().tolist()),
    }
    target = run_report or Path(report_dir) / "run_report.json"
    update_run_report(target, "load_diversity", summary, data_period(demand))
    return {"table": table, "seasonal": seasonal, "summary": summary}
