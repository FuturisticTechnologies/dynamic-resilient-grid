"""Carbon intensity projection compared with measured values in overlap years (DRG-221).

Two carbon intensity series exist: a projection that covers the whole study period
and the National Grid ESO measurement that covers only later years. For the months
where both exist the two are compared by calendar month. The size of the difference
over those months is then used to say how far the projection can be trusted for the
earlier years (2011 to 2014 in the study) where only the projection is available.

The trust statement is an *in-sample* estimate: the accuracy seen in the overlap
years is carried back to years that cannot be checked, and the statement says so.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from drg.analysis.report_io import update_run_report, write_report_table

CARBON = "carbon_intensity_gco2_kwh"
PERIODS_PER_DAY = 48
# a month is compared only when both series have at least this share of its readings
MIN_COVERAGE = 0.8
# mean absolute percentage error limits for the trust grade
TRUST_LIMITS = ((10.0, "good"), (20.0, "usable with caution"))


def monthly_means(
    frame: pd.DataFrame, periods_per_day: int = PERIODS_PER_DAY, value_col: str = CARBON
) -> pd.DataFrame:
    """Mean value, reading count and coverage for each calendar month."""
    if "timestamp" not in frame.columns or value_col not in frame.columns:
        raise ValueError(f"series needs 'timestamp' and '{value_col}' columns")
    month = pd.to_datetime(frame["timestamp"]).dt.to_period("M")
    table = frame[value_col].groupby(month).agg(mean="mean", n="count")
    table["coverage"] = table["n"] / (table.index.days_in_month * periods_per_day)
    return table


def monthly_comparison(
    measured: pd.DataFrame,
    projection: pd.DataFrame,
    periods_per_day: int = PERIODS_PER_DAY,
    min_coverage: float = MIN_COVERAGE,
) -> pd.DataFrame:
    """Projection minus measurement for every month both series cover well enough."""
    both = monthly_means(measured, periods_per_day).join(
        monthly_means(projection, periods_per_day), how="inner", lsuffix="_measured", rsuffix="_projection"
    )
    both = both[(both["coverage_measured"] >= min_coverage) & (both["coverage_projection"] >= min_coverage)]
    out = pd.DataFrame(
        {
            "month": both.index.astype(str),
            "year": both.index.year,
            "calendar_month": both.index.month,
            "measured": both["mean_measured"].to_numpy(),
            "projection": both["mean_projection"].to_numpy(),
        }
    )
    out["difference"] = out["projection"] - out["measured"]
    out["abs_difference"] = out["difference"].abs()
    out["pct_difference"] = 100.0 * out["difference"] / out["measured"]
    return out


def difference_summary(comparison: pd.DataFrame) -> dict[str, Any]:
    """Average, mean absolute and largest difference over the overlap months."""
    largest = comparison.loc[comparison["abs_difference"].idxmax()]
    return {
        "overlap_years": sorted(int(y) for y in comparison["year"].unique()),
        "n_months": int(len(comparison)),
        "mean_difference": float(comparison["difference"].mean()),
        "mean_abs_difference": float(comparison["abs_difference"].mean()),
        "mape": float(comparison["pct_difference"].abs().mean()),
        "largest_difference": float(largest["difference"]),
        "largest_difference_month": str(largest["month"]),
    }


def seasonal_bias(comparison: pd.DataFrame) -> pd.DataFrame:
    """Mean difference for each calendar month, to show whether the error follows the seasons."""
    return (
        comparison.groupby("calendar_month")["difference"]
        .agg(mean_difference="mean", months="size")
        .reset_index()
    )


def error_by_year(comparison: pd.DataFrame) -> pd.DataFrame:
    """Mean and mean absolute difference for each overlap year."""
    return (
        comparison.groupby("year")
        .agg(
            months=("difference", "size"),
            mean_difference=("difference", "mean"),
            mean_abs_difference=("abs_difference", "mean"),
        )
        .reset_index()
    )


def projection_only_years(
    projection: pd.DataFrame,
    comparison: pd.DataFrame,
    periods_per_day: int = PERIODS_PER_DAY,
    min_coverage: float = MIN_COVERAGE,
) -> pd.DataFrame:
    """Years the projection covers that have no overlap month, and how far each is from one."""
    monthly = monthly_means(projection, periods_per_day)
    covered = sorted({int(y) for y in monthly.index.year[monthly["coverage"] >= min_coverage]})
    overlap = sorted(int(y) for y in comparison["year"].unique())
    only = [y for y in covered if y not in overlap]
    return pd.DataFrame(
        {"year": only, "years_from_overlap": [min(abs(y - o) for o in overlap) for y in only]}
    )
