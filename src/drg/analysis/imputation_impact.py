"""Effect of imputed half-hours on demand totals and stress frequency (DRG-242).

The cleaning step fills short gaps in a neighbourhood's demand by interpolation and flags the rows
it filled in ``is_imputed``. This module counts those half-hours for each neighbourhood, then works
out the demand total, the mean demand and the stress frequency twice: with every value as supplied,
and without the imputed ones. A neighbourhood where the two differ by more than the agreed
tolerance is named, with the reason.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.report_io import data_period, update_run_report, write_report_table
from drg.stress.detection import StressThresholds, compute_thresholds, detect_stress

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


def _stress_share(frame: pd.DataFrame, thresholds: dict[str, StressThresholds] | None) -> pd.DataFrame:
    """Threshold and share of half-hours at stress for each neighbourhood in ``frame``."""
    columns = ["threshold_kwh", "stress_share"]
    if frame.empty:
        return pd.DataFrame(columns=columns, index=pd.Index([], name="neighbourhood_id"))
    limits = thresholds if thresholds is not None else compute_thresholds(frame)
    flagged = detect_stress(frame, limits)
    return flagged.groupby("neighbourhood_id", sort=True).agg(
        threshold_kwh=("threshold_primary_kwh", "first"), stress_share=("is_stress", "mean")
    )


def stress_with_and_without(
    frame: pd.DataFrame, thresholds: dict[str, StressThresholds] | None = None
) -> pd.DataFrame:
    """Share of half-hours at stress with every value and without the imputed ones.

    Unless ``thresholds`` are given, each version gets its own threshold, the 95th percentile of the
    demand it contains, so the difference includes any shift in the threshold itself.
    """
    with_all = _stress_share(frame, thresholds).add_suffix("_with")
    without = _stress_share(frame[~frame["is_imputed"]], thresholds).add_suffix("_without")
    table = with_all.join(without)
    table = table.rename(
        columns={
            "threshold_kwh_with": "threshold_with_kwh",
            "threshold_kwh_without": "threshold_without_kwh",
        }
    )
    table["stress_share_difference"] = table["stress_share_with"] - table["stress_share_without"]
    return table.reset_index()


def impact_table(
    frame: pd.DataFrame,
    demand_tolerance: float = TOLERANCE_DEMAND_SHARE,
    stress_tolerance: float = TOLERANCE_STRESS_SHARE,
    thresholds: dict[str, StressThresholds] | None = None,
) -> pd.DataFrame:
    """One row per neighbourhood: the counts, both versions of each figure, and any tolerance exceeded.

    ``reasons`` names the figures above tolerance (``demand_total``, ``demand_mean``,
    ``stress_frequency``); ``above_tolerance`` is true when there is at least one.
    """
    table = (
        imputed_counts(frame)
        .merge(demand_with_and_without(frame), on="neighbourhood_id")
        .merge(stress_with_and_without(frame, thresholds), on="neighbourhood_id")
    )
    reasons = []
    for row in table.itertuples(index=False):
        why = []
        if row.imputed_share_of_total > demand_tolerance:
            why.append("demand_total")
        if abs(row.mean_difference_share) > demand_tolerance:
            why.append("demand_mean")
        if abs(row.stress_share_difference) > stress_tolerance:
            why.append("stress_frequency")
        reasons.append("; ".join(why))
    table["reasons"] = reasons
    table["above_tolerance"] = table["reasons"] != ""
    table["demand_tolerance"] = demand_tolerance
    table["stress_tolerance"] = stress_tolerance
    return table


def write_imputation_report(
    demand: pd.DataFrame,
    report_dir: str | Path,
    *,
    run_report: str | Path | None = None,
    demand_tolerance: float = TOLERANCE_DEMAND_SHARE,
    stress_tolerance: float = TOLERANCE_STRESS_SHARE,
    thresholds: dict[str, StressThresholds] | None = None,
) -> dict[str, Any]:
    """Write the impact table as CSV and add the neighbourhoods above tolerance to the run report."""
    frame = prepare_readings(demand)
    table = impact_table(frame, demand_tolerance, stress_tolerance, thresholds)
    write_report_table(table, report_dir, "imputation_impact")
    flagged = table[table["above_tolerance"]]
    summary = {
        "demand_tolerance": demand_tolerance,
        "stress_tolerance": stress_tolerance,
        "half_hours_imputed": int(table["imputed"].sum()),
        "share_imputed": {
            str(n): round(float(s), 4) for n, s in zip(table["neighbourhood_id"], table["share_imputed"])
        },
        "above_tolerance": dict(zip(flagged["neighbourhood_id"].astype(str), flagged["reasons"])),
    }
    target = run_report or Path(report_dir) / "run_report.json"
    update_run_report(target, "imputation_impact", summary, data_period(frame))
    return {"table": table, "summary": summary}
