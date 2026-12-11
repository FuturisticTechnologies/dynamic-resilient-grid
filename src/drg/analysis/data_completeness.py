"""Smart-meter data completeness by neighbourhood and half-hour (DRG-216).

A half-hour is *complete* when every registered household in the neighbourhood
reported a reading. Anything else is a gap, and the gap is classed so the cause
is visible:

* ``partial``      -- some households reported, some did not;
* ``no_readings``  -- the row exists but no household reported;
* ``missing_row``  -- the half-hour is absent from the table altogether.

The share of complete half-hours is reported per neighbourhood, by calendar
month and by half-hour of the day. A neighbourhood below the agreed coverage
level is flagged. Every table is stamped with the dates of the data used.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.report_io import data_period, update_run_report, write_report_table

# agreed minimum share of complete half-hours for a neighbourhood to be called well covered
AGREED_COVERAGE = 0.95
REQUIRED = ("timestamp", "neighbourhood_id", "n_households_registered", "n_households_reporting")
STATUSES = ("complete", "partial", "no_readings", "missing_row")


def _require_columns(demand: pd.DataFrame) -> None:
    missing = [c for c in REQUIRED if c not in demand.columns]
    if missing:
        raise ValueError(f"demand table is missing {missing}")


def expected_grid(demand: pd.DataFrame) -> pd.DataFrame:
    """One row per neighbourhood and half-hour between its first and last reading.

    Half-hours that are absent from ``demand`` appear with ``row_present`` False
    and no reporting households.
    """
    _require_columns(demand)
    parts = []
    for nid, part in demand.groupby("neighbourhood_id", sort=True):
        part = part.set_index(pd.to_datetime(part["timestamp"])).sort_index()
        grid = pd.date_range(part.index.min(), part.index.max(), freq="30min")
        found = part.reindex(grid)
        parts.append(
            pd.DataFrame(
                {
                    "timestamp": grid,
                    "neighbourhood_id": nid,
                    "registered": int(part["n_households_registered"].max()),
                    "reporting": found["n_households_reporting"].fillna(0).astype(int).to_numpy(),
                    "row_present": found["n_households_reporting"].notna().to_numpy(),
                }
            )
        )
    return pd.concat(parts, ignore_index=True)


def classify_half_hours(grid: pd.DataFrame) -> pd.DataFrame:
    """Add a ``status`` column using the classes in ``STATUSES``."""
    conditions = [
        ~grid["row_present"],
        grid["reporting"] <= 0,
        grid["reporting"] < grid["registered"],
    ]
    status = np.select(conditions, ["missing_row", "no_readings", "partial"], default="complete")
    return grid.assign(status=status)


def coverage_by_neighbourhood(classified: pd.DataFrame) -> pd.DataFrame:
    """Counts of each status and the share of complete half-hours per neighbourhood."""
    counts = (
        classified.groupby(["neighbourhood_id", "status"])
        .size()
        .unstack(fill_value=0)
        .reindex(columns=list(STATUSES), fill_value=0)
    )
    counts["periods"] = counts.sum(axis=1)
    counts["share_complete"] = counts["complete"] / counts["periods"]
    return counts.reset_index()


def gaps_by_month(classified: pd.DataFrame) -> pd.DataFrame:
    """The same counts for each calendar month, so a gap can be placed in time."""
    month = classified["timestamp"].dt.to_period("M").astype(str)
    counts = (
        classified.groupby(["neighbourhood_id", month.rename("month"), "status"])
        .size()
        .unstack(fill_value=0)
        .reindex(columns=list(STATUSES), fill_value=0)
    )
    counts["periods"] = counts.sum(axis=1)
    counts["share_complete"] = counts["complete"] / counts["periods"]
    return counts.reset_index()


def coverage_by_half_hour(classified: pd.DataFrame) -> pd.DataFrame:
    """Share of complete half-hours for each of the 48 slots of the day."""
    stamps = classified["timestamp"]
    slot = (stamps.dt.hour * 2 + stamps.dt.minute // 30).rename("half_hour")
    complete = (classified["status"] == "complete").rename("complete")
    table = complete.groupby([classified["neighbourhood_id"], slot]).agg(periods="size", complete="sum")
    table["share_complete"] = table["complete"] / table["periods"]
    return table.reset_index()


def flag_below_agreed(table: pd.DataFrame, minimum: float = AGREED_COVERAGE) -> pd.DataFrame:
    """Mark rows whose share of complete half-hours is under the agreed level."""
    if not 0.0 < minimum <= 1.0:
        raise ValueError("the agreed coverage level must be in (0, 1]")
    return table.assign(agreed_minimum=minimum, below_agreed=table["share_complete"] < minimum)


def completeness_tables(demand: pd.DataFrame, minimum: float = AGREED_COVERAGE) -> dict[str, Any]:
    """All completeness tables plus the period of data they describe."""
    classified = classify_half_hours(expected_grid(demand))
    return {
        "period": data_period(classified),
        "by_neighbourhood": flag_below_agreed(coverage_by_neighbourhood(classified), minimum),
        "by_month": flag_below_agreed(gaps_by_month(classified), minimum),
        "by_half_hour": coverage_by_half_hour(classified),
    }


def write_completeness_report(
    demand: pd.DataFrame,
    report_dir: str | Path,
    *,
    run_report: str | Path | None = None,
    minimum: float = AGREED_COVERAGE,
) -> dict[str, Any]:
    """Write the tables as CSV and add a summary to ``run_report.json`` with the data date."""
    tables = completeness_tables(demand, minimum)
    for name in ("by_neighbourhood", "by_month", "by_half_hour"):
        write_report_table(tables[name], report_dir, f"data_completeness_{name}")
    by_nid = tables["by_neighbourhood"].set_index("neighbourhood_id")
    summary = {
        "agreed_coverage": minimum,
        "share_complete": by_nid["share_complete"].round(4).to_dict(),
        "below_agreed": by_nid.index[by_nid["below_agreed"]].astype(str).tolist(),
    }
    target = run_report or Path(report_dir) / "run_report.json"
    update_run_report(target, "data_completeness", summary, tables["period"])
    return {**tables, "summary": summary}
