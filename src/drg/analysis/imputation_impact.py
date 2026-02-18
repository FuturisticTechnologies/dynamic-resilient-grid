"""Effect of imputed half-hours on demand totals and stress frequency (DRG-242).

The cleaning step fills short gaps in a neighbourhood's demand by interpolation and flags the rows
it filled in ``is_imputed``. This module counts those half-hours for each neighbourhood, then works
out the demand total, the mean demand and the stress frequency twice: with every value as supplied,
and without the imputed ones. A neighbourhood where the two differ by more than the agreed
tolerance is named, with the reason.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# agreed tolerances: imputed energy as a share of the total (and the shift in mean demand) ...
TOLERANCE_DEMAND_SHARE = 0.02
# ... and the change in the share of half-hours at stress (0.5 percentage points)
TOLERANCE_STRESS_SHARE = 0.005
REQUIRED_COLUMNS = ("timestamp", "neighbourhood_id", "demand_kwh", "is_imputed")
PERIOD = pd.Timedelta(minutes=30)


def prepare_readings(demand: pd.DataFrame) -> pd.DataFrame:
    """The columns needed, in time order, with ``is_imputed`` as a plain True/False."""
    missing = [c for c in REQUIRED_COLUMNS if c not in demand.columns]
    if missing:
        raise ValueError(f"demand table is missing {missing}")
    frame = demand[list(REQUIRED_COLUMNS)].dropna(subset=["timestamp", "neighbourhood_id", "demand_kwh"])
    frame = frame.copy()
    frame["timestamp"] = pd.to_datetime(frame["timestamp"])
    frame["is_imputed"] = frame["is_imputed"].fillna(False).astype(bool)
    frame = frame.drop_duplicates(["neighbourhood_id", "timestamp"], keep="last")
    return frame.sort_values(["neighbourhood_id", "timestamp"]).reset_index(drop=True)


def _longest_run(part: pd.DataFrame) -> int:
    """The most imputed half-hours in a row for one neighbourhood."""
    flags = part["is_imputed"].to_numpy()
    # a run goes on only while the next row is the next half-hour; a dropped stretch ends it
    joined = (part["timestamp"].diff() == PERIOD).to_numpy()
    start = flags & ~(np.concatenate(([False], flags[:-1])) & joined)
    run_id = np.cumsum(start)
    return int(np.bincount(run_id[flags]).max()) if flags.any() else 0


def imputed_counts(frame: pd.DataFrame) -> pd.DataFrame:
    """Half-hours, imputed half-hours, their share and the longest run, per neighbourhood."""
    rows = []
    for nid, part in frame.groupby("neighbourhood_id", sort=True):
        rows.append(
            {
                "neighbourhood_id": nid,
                "half_hours": len(part),
                "imputed": int(part["is_imputed"].sum()),
                "share_imputed": float(part["is_imputed"].mean()),
                "longest_run": _longest_run(part),
            }
        )
    return pd.DataFrame(rows)


def demand_with_and_without(frame: pd.DataFrame) -> pd.DataFrame:
    """Demand total and mean per neighbourhood with every value, and without the imputed ones.

    ``imputed_share_of_total`` is the part of the total that is imputed energy; ``mean_difference_share``
    is how far imputing moved the mean half-hourly demand, as a share of the mean without it.
    """
    by_site = frame.groupby("neighbourhood_id", sort=True)["demand_kwh"]
    table = by_site.agg(total_with_kwh="sum", mean_with_kwh="mean")
    real = frame[~frame["is_imputed"]].groupby("neighbourhood_id", sort=True)["demand_kwh"]
    table = table.join(real.agg(total_without_kwh="sum", mean_without_kwh="mean"))
    table["total_without_kwh"] = table["total_without_kwh"].fillna(0.0)
    imputed_kwh = frame["demand_kwh"].where(frame["is_imputed"], 0.0).groupby(frame["neighbourhood_id"]).sum()
    table["imputed_kwh"] = imputed_kwh
    table["imputed_share_of_total"] = table["imputed_kwh"] / table["total_with_kwh"].where(
        table["total_with_kwh"] > 0
    )
    table["mean_difference_share"] = (table["mean_with_kwh"] - table["mean_without_kwh"]) / table[
        "mean_without_kwh"
    ].where(table["mean_without_kwh"] > 0)
    return table.reset_index()
