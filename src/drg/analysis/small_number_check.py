"""Household count check for small-number suppression (DRG-217).

A neighbourhood half-hour built from only a few households can reveal what one
household was doing. The rule used here: a value is *suppressed* when fewer than
``MIN_HOUSEHOLDS`` households reported in that half-hour.

The module counts the households behind every value, lists the half-hours that
fall below the minimum, and scans the output and dashboard datasets to confirm
that none of those values is published.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.report_io import data_period, update_run_report, write_report_table

# a half-hour value built from fewer reporting households than this is suppressed
MIN_HOUSEHOLDS = 10
KEY = ("neighbourhood_id", "timestamp")
VALUE_COLUMNS = (
    "demand_kwh",
    "demand_observed_kwh",
    "demand_per_household_kwh",
    "base_kwh",
    "ev_kwh",
    "heat_pump_kwh",
    "electrified_kwh",
    "actual",
)


def household_counts(demand: pd.DataFrame) -> pd.DataFrame:
    """Households behind each half-hour value: the meters that reported in it."""
    missing = [c for c in KEY if c not in demand.columns]
    if missing:
        raise ValueError(f"demand table is missing {missing}")
    column = "n_households_reporting" if "n_households_reporting" in demand.columns else "n_households"
    if column not in demand.columns:
        raise ValueError("demand table has no household count column")
    counts = demand[list(KEY)].copy()
    counts["households"] = demand[column].astype(int)
    return counts


def below_minimum(demand: pd.DataFrame, minimum: int = MIN_HOUSEHOLDS) -> pd.DataFrame:
    """Half-hours that would be suppressed, with the count and the value they carry."""
    if minimum < 1:
        raise ValueError("the minimum household count must be at least 1")
    counts = household_counts(demand)
    flagged = counts[counts["households"] < minimum].copy()
    if "demand_kwh" in demand.columns:
        flagged["demand_kwh"] = demand.loc[flagged.index, "demand_kwh"]
    return flagged.sort_values(list(KEY)).reset_index(drop=True)


def suppression_summary(demand: pd.DataFrame, minimum: int = MIN_HOUSEHOLDS) -> pd.DataFrame:
    """Per neighbourhood: how many half-hours are suppressed and how small the counts get."""
    counts = household_counts(demand)
    grouped = counts.groupby("neighbourhood_id")["households"]
    summary = pd.DataFrame(
        {
            "periods": grouped.size(),
            "suppressed": grouped.apply(lambda s: int((s < minimum).sum())),
            "min_households": grouped.min(),
            "median_households": grouped.median(),
            "p05_households": grouped.quantile(0.05),
        }
    )
    summary["share_suppressed"] = summary["suppressed"] / summary["periods"]
    summary["minimum_households"] = minimum
    return summary.reset_index()


def suppressed_keys(demand: pd.DataFrame, minimum: int = MIN_HOUSEHOLDS) -> pd.MultiIndex:
    """(neighbourhood, timestamp) pairs that must never carry a published value."""
    flagged = below_minimum(demand, minimum)
    return pd.MultiIndex.from_frame(flagged[list(KEY)])


def leaks_in_table(
    table: pd.DataFrame, keys: pd.MultiIndex, value_columns: tuple[str, ...] = VALUE_COLUMNS
) -> pd.DataFrame:
    """Rows of ``table`` that carry a value for a suppressed half-hour."""
    cols = [c for c in value_columns if c in table.columns]
    if not cols or any(k not in table.columns for k in KEY):
        return table.iloc[0:0]
    frame = table[list(KEY)].copy()
    frame["timestamp"] = pd.to_datetime(frame["timestamp"])
    on_key = pd.MultiIndex.from_frame(frame).isin(keys)
    has_value = table[cols].notna().any(axis=1).to_numpy()
    return table.loc[on_key & has_value, [*KEY, *cols]]


def check_dataset(name: str, table: pd.DataFrame, keys: pd.MultiIndex) -> dict[str, Any]:
    """One result row for a dataset: whether it can be checked and whether it leaks."""
    cols = [c for c in VALUE_COLUMNS if c in table.columns]
    if not cols or any(k not in table.columns for k in KEY):
        return {
            "dataset": name,
            "rows": len(table),
            "checkable": False,
            "leaked_rows": 0,
            "passed": True,
            "reason": "no half-hourly neighbourhood values to check",
        }
    leaked = leaks_in_table(table, keys)
    return {
        "dataset": name,
        "rows": len(table),
        "checkable": True,
        "leaked_rows": len(leaked),
        "passed": leaked.empty,
        "reason": "" if leaked.empty else "suppressed half-hours carry values",
    }


def scan_datasets(datasets: Mapping[str, pd.DataFrame], keys: pd.MultiIndex) -> pd.DataFrame:
    """Check each named dataset; the result has one row per dataset."""
    rows = [check_dataset(name, table, keys) for name, table in datasets.items()]
    return pd.DataFrame(rows, columns=["dataset", "rows", "checkable", "leaked_rows", "passed", "reason"])


def load_published_datasets(
    report_dir: str | Path, extra: Mapping[str, str | Path] | None = None
) -> dict[str, pd.DataFrame]:
    """Every parquet table in the report folder plus any extra paths (for example the dashboard demand)."""
    found: dict[str, pd.DataFrame] = {}
    for path in sorted(Path(report_dir).glob("*.parquet")):
        found[path.name] = pd.read_parquet(path)
    for name, path in (extra or {}).items():
        found[name] = pd.read_parquet(path)
    return found


def apply_suppression(demand: pd.DataFrame, minimum: int = MIN_HOUSEHOLDS) -> pd.DataFrame:
    """Copy of ``demand`` with every value blanked where the household count is too small."""
    counts = household_counts(demand)
    mask = (counts["households"] < minimum).to_numpy()
    out = demand.copy()
    cols = [c for c in VALUE_COLUMNS if c in out.columns]
    out.loc[mask, cols] = np.nan
    out["suppressed"] = mask
    return out


def write_suppression_report(
    demand: pd.DataFrame,
    datasets: Mapping[str, pd.DataFrame],
    report_dir: str | Path,
    *,
    run_report: str | Path | None = None,
    minimum: int = MIN_HOUSEHOLDS,
) -> dict[str, Any]:
    """Write the three tables and add the confirmation to ``run_report.json``."""
    keys = suppressed_keys(demand, minimum)
    below = below_minimum(demand, minimum)
    summary = suppression_summary(demand, minimum)
    scan = scan_datasets(datasets, keys)
    write_report_table(below, report_dir, "small_number_suppressed_half_hours")
    write_report_table(summary, report_dir, "small_number_summary")
    write_report_table(scan, report_dir, "small_number_dataset_scan")
    payload = {
        "minimum_households": minimum,
        "suppressed_half_hours": len(below),
        "datasets_checked": int(scan["checkable"].sum()),
        "datasets_with_suppressed_values": scan.loc[~scan["passed"], "dataset"].tolist(),
        "no_suppressed_value_published": bool(scan["passed"].all()),
    }
    target = run_report or Path(report_dir) / "run_report.json"
    update_run_report(target, "small_number_check", payload, data_period(demand))
    return {"below": below, "summary": summary, "scan": scan, "payload": payload}
