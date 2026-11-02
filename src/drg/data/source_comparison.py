"""Compare two sources of the same weather variable, day by day (DRG-161).

The comparison aligns both sources on the days they share, then reports per
day the signed and absolute difference, flags days above the tolerance, and
summarises by month. The recommendation is the source with the smaller mean
absolute difference against the other, which is only meaningful when neither
source is known to be the reference. The log says so when that is the case.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

MIN_READINGS_PER_DAY = 0.8  # a day counts only when this share of its slots has a reading


@dataclass(frozen=True)
class Comparison:
    variable: str
    source_a: str
    source_b: str
    tolerance: float
    daily: pd.DataFrame
    monthly: pd.DataFrame
    recommendation: str


def daily_mean(series: pd.Series, slots_per_day: int) -> pd.Series:
    """Daily mean of a time-indexed series; incomplete days are dropped."""
    series = series.dropna().sort_index()
    grouped = series.groupby(series.index.normalize())
    means = grouped.mean()
    counts = grouped.count()
    return means[counts >= MIN_READINGS_PER_DAY * slots_per_day]


def compare_sources(
    a: pd.Series,
    b: pd.Series,
    *,
    variable: str,
    source_a: str,
    source_b: str,
    tolerance: float,
    slots_per_day: int = 24,
) -> Comparison:
    if not tolerance > 0:
        raise ValueError("tolerance must be positive")
    da = daily_mean(a, slots_per_day)
    db = daily_mean(b, slots_per_day)
    shared = da.index.intersection(db.index)
    if shared.empty:
        raise ValueError(f"{source_a} and {source_b} share no complete days")
    daily = pd.DataFrame(
        {
            "day": shared,
            source_a: da.loc[shared].to_numpy(),
            source_b: db.loc[shared].to_numpy(),
        }
    )
    daily["difference"] = daily[source_b] - daily[source_a]
    daily["abs_difference"] = daily["difference"].abs()
    daily["flagged"] = daily["abs_difference"] > tolerance
    monthly = (
        daily.assign(month=daily["day"].dt.to_period("M").astype(str))
        .groupby("month")
        .agg(
            days=("day", "count"),
            mean_abs_difference=("abs_difference", "mean"),
            mean_difference=("difference", "mean"),
            share_flagged=("flagged", "mean"),
        )
        .reset_index()
    )
    recommendation = _recommend(daily, source_a, source_b, variable)
    return Comparison(variable, source_a, source_b, tolerance, daily, monthly, recommendation)


def _recommend(daily: pd.DataFrame, source_a: str, source_b: str, variable: str) -> str:
    mean_a = float(daily["abs_difference"].mean())
    # the two sources disagree by the same amount, so the difference alone cannot pick one
    return (
        f"Sources differ by {mean_a:.2f} on average ({variable}). Without a reference series, "
        f"neither {source_a} nor {source_b} can be called more accurate; use the one already "
        "used for the heat-pump check and record the choice."
    )
