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
    if out.empty:
        raise ValueError("no month has both a projection and a measurement at the required coverage")
    out["difference"] = out["projection"] - out["measured"]
    out["abs_difference"] = out["difference"].abs()
    out["pct_difference"] = 100.0 * out["difference"] / out["measured"].where(out["measured"] > 0)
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


def indicative_values(
    projection: pd.DataFrame,
    only_years: pd.DataFrame,
    bias: pd.DataFrame,
    half_width: float,
    periods_per_day: int = PERIODS_PER_DAY,
) -> pd.DataFrame:
    """Monthly projection for the unchecked years with the overlap bias removed and an error band.

    The band is the overlap mean absolute difference either side of the corrected value.
    """
    monthly = monthly_means(projection, periods_per_day)
    keep = monthly[monthly.index.year.isin(only_years["year"].tolist())]
    adjustment = bias.set_index("calendar_month")["mean_difference"]
    out = pd.DataFrame(
        {
            "month": keep.index.astype(str),
            "calendar_month": keep.index.month,
            "projection": keep["mean"].to_numpy(),
        }
    )
    out["bias_removed"] = out["projection"] - out["calendar_month"].map(adjustment).fillna(0.0)
    out["lower"] = out["bias_removed"] - half_width
    out["upper"] = out["bias_removed"] + half_width
    return out


def trust_grade(mape: float) -> str:
    """``good``, ``usable with caution`` or ``not reliable`` from the mean absolute percentage error."""
    for limit, grade in TRUST_LIMITS:
        if mape <= limit:
            return grade
    return "not reliable"


def trust_statement(summary: dict[str, Any], only_years: pd.DataFrame) -> str:
    """One paragraph for the report on how far the projection can be trusted where it is unchecked."""
    grade = trust_grade(summary["mape"])
    years = only_years["year"].tolist()
    if not years:
        return "Every year of the projection has a measurement to check it against."
    advice = {
        "good": "its level and seasonal shape can be used",
        "usable with caution": "use it for the level only, with the percentage error shown as a range",
        "not reliable": "use it as a scenario input only and do not quote it as a measured value",
    }[grade]
    first, last = summary["overlap_years"][0], summary["overlap_years"][-1]
    return (
        f"Over {summary['n_months']} overlap months ({first}-{last}) the projection differs from the ESO "
        f"measurement by {summary['mean_abs_difference']:.1f} gCO2/kWh on average ({summary['mape']:.1f}%), "
        f"with a bias of {summary['mean_difference']:+.1f} and a largest difference of "
        f"{summary['largest_difference']:+.1f} in {summary['largest_difference_month']}: {grade}. "
        f"For {min(years)}-{max(years)} only the projection exists and the nearest overlap year is "
        f"{int(only_years['years_from_overlap'].min())} to {int(only_years['years_from_overlap'].max())} "
        f"years away, so the accuracy is carried back, not demonstrated: {advice}."
    )


def write_carbon_report(
    measured: pd.DataFrame,
    projection: pd.DataFrame,
    report_dir: str | Path,
    *,
    run_report: str | Path | None = None,
    periods_per_day: int = PERIODS_PER_DAY,
) -> dict[str, Any]:
    """Write the comparison tables and add the summary and trust statement to ``run_report.json``."""
    comparison = monthly_comparison(measured, projection, periods_per_day)
    summary = difference_summary(comparison)
    only = projection_only_years(projection, comparison, periods_per_day)
    statement = trust_statement(summary, only)
    write_report_table(comparison, report_dir, "carbon_projection_by_month")
    write_report_table(seasonal_bias(comparison), report_dir, "carbon_projection_seasonal_bias")
    write_report_table(error_by_year(comparison), report_dir, "carbon_projection_by_year")
    stamps = pd.concat([pd.to_datetime(measured["timestamp"]), pd.to_datetime(projection["timestamp"])])
    period = {"start": stamps.min().date().isoformat(), "end": stamps.max().date().isoformat()}
    payload = {
        **summary,
        "trust_grade": trust_grade(summary["mape"]),
        "projection_only_years": only["year"].tolist(),
        "trust_statement": statement,
    }
    target = run_report or Path(report_dir) / "run_report.json"
    update_run_report(target, "carbon_projection_check", payload, period)
    return {"comparison": comparison, "summary": summary, "only_years": only, "statement": statement}
