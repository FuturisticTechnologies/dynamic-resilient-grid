"""P95 threshold stability across years and window lengths (DRG-225).

The stress threshold is the 95th percentile of a neighbourhood's baseline demand
(``drg.stress.detection``). This module asks how much that threshold depends on the
data used to set it:

* **by year** -- the P95 of each calendar year against the full-period P95;
* **by window length** -- the P95 of every window of 30, 60, 90, 180 and 365 days
  (windows start every 30 days) against the full-period P95.

A window length is *stable* when no window of that length moves any neighbourhood's
threshold by more than the tolerance. The shortest stable length is recommended. A
length with fewer than two windows cannot show stability and is not judged.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from drg.analysis.report_io import data_period, update_run_report, write_report_table

PERCENTILE = 95.0
WINDOW_DAYS = (30, 60, 90, 180, 365)
STEP_DAYS = 30  # a new window starts this many days after the previous one
TOLERANCE_PCT = 5.0  # largest acceptable move of the threshold, as a percent of the full-period value
PERIODS_PER_DAY = 48
MIN_DAYS_PER_YEAR = 330  # a calendar year with fewer days is shown but not compared
MIN_WINDOW_COVERAGE = 0.9  # a window with less than this share of its half-hours is skipped
MIN_WINDOWS_TO_JUDGE = 2  # a length with fewer windows cannot show whether the threshold is stable
REQUIRED = ("timestamp", "neighbourhood_id", "demand_kwh")


def _clean(demand: pd.DataFrame) -> pd.DataFrame:
    missing = [c for c in REQUIRED if c not in demand.columns]
    if missing:
        raise ValueError(f"demand table is missing {missing}")
    frame = demand[list(REQUIRED)].dropna().copy()
    frame["timestamp"] = pd.to_datetime(frame["timestamp"])
    return frame.sort_values(["neighbourhood_id", "timestamp"]).reset_index(drop=True)


def reference_thresholds(demand: pd.DataFrame, percentile: float = PERCENTILE) -> pd.Series:
    """P95 of each neighbourhood over the whole period: the value the others are compared with."""
    frame = _clean(demand)
    return (
        frame.groupby("neighbourhood_id")["demand_kwh"].quantile(percentile / 100.0).rename("reference_kwh")
    )


def yearly_thresholds(demand: pd.DataFrame, percentile: float = PERCENTILE) -> pd.DataFrame:
    """P95 per neighbourhood and year, its distance from the reference and the change on the year before."""
    frame = _clean(demand)
    frame["year"] = frame["timestamp"].dt.year
    frame["date"] = frame["timestamp"].dt.normalize()
    table = (
        frame.groupby(["neighbourhood_id", "year"])
        .agg(days=("date", "nunique"), p95_kwh=("demand_kwh", lambda s: s.quantile(percentile / 100.0)))
        .reset_index()
    )
    reference = reference_thresholds(demand, percentile)
    table["reference_kwh"] = table["neighbourhood_id"].map(reference)
    table["deviation_pct"] = 100.0 * (table["p95_kwh"] - table["reference_kwh"]) / table["reference_kwh"]
    table["full_year"] = table["days"] >= MIN_DAYS_PER_YEAR
    previous = table.groupby("neighbourhood_id")["p95_kwh"].shift()
    previous_full = table.groupby("neighbourhood_id")["full_year"].shift().fillna(False).astype(bool)
    table["change_pct"] = (100.0 * (table["p95_kwh"] / previous - 1.0)).where(
        table["full_year"] & previous_full
    )
    return table


def window_thresholds(
    demand: pd.DataFrame,
    window_days: int,
    step_days: int = STEP_DAYS,
    percentile: float = PERCENTILE,
) -> pd.DataFrame:
    """P95 of every window of ``window_days`` days, starting every ``step_days`` days."""
    rows = []
    window, step = pd.Timedelta(days=window_days), pd.Timedelta(days=step_days)
    for nid, part in _clean(demand).groupby("neighbourhood_id"):
        values = part.set_index("timestamp")["demand_kwh"]
        start, last = values.index.min(), values.index.max()
        while start + window <= last + pd.Timedelta(minutes=30):
            chunk = values[(values.index >= start) & (values.index < start + window)]
            if len(chunk) < MIN_WINDOW_COVERAGE * window_days * PERIODS_PER_DAY:
                start += step
                continue
            rows.append(
                {
                    "neighbourhood_id": nid,
                    "window_days": window_days,
                    "start": start,
                    "n": len(chunk),
                    "p95_kwh": chunk.quantile(percentile / 100.0),
                }
            )
            start += step
    return pd.DataFrame(rows, columns=["neighbourhood_id", "window_days", "start", "n", "p95_kwh"])


def all_windows(
    demand: pd.DataFrame,
    window_lengths: tuple[int, ...] = WINDOW_DAYS,
    step_days: int = STEP_DAYS,
    percentile: float = PERCENTILE,
) -> pd.DataFrame:
    """Thresholds for every window of every length."""
    parts = [window_thresholds(demand, days, step_days, percentile) for days in window_lengths]
    return pd.concat(parts, ignore_index=True)


def stability_table(windows: pd.DataFrame, reference: pd.Series) -> pd.DataFrame:
    """Spread and largest deviation from the reference per neighbourhood and window length."""
    frame = windows.copy()
    frame["reference_kwh"] = frame["neighbourhood_id"].map(reference)
    frame["abs_dev_pct"] = 100.0 * (frame["p95_kwh"] - frame["reference_kwh"]).abs() / frame["reference_kwh"]
    table = (
        frame.groupby(["neighbourhood_id", "window_days"])
        .agg(
            n_windows=("p95_kwh", "size"),
            mean_p95_kwh=("p95_kwh", "mean"),
            min_p95_kwh=("p95_kwh", "min"),
            max_p95_kwh=("p95_kwh", "max"),
            reference_kwh=("reference_kwh", "first"),
            max_abs_dev_pct=("abs_dev_pct", "max"),
        )
        .reset_index()
    )
    table["spread_pct"] = 100.0 * (table["max_p95_kwh"] - table["min_p95_kwh"]) / table["reference_kwh"]
    table["judged"] = table["n_windows"] >= MIN_WINDOWS_TO_JUDGE
    return table


def recommend_window(stability: pd.DataFrame, tolerance_pct: float = TOLERANCE_PCT) -> dict[str, Any]:
    """The shortest window length that keeps every neighbourhood's threshold within the tolerance."""
    worst = stability[stability["judged"]].groupby("window_days")["max_abs_dev_pct"].max()
    stable = worst[worst <= tolerance_pct]
    if stable.empty:
        return {
            "window_days": None,
            "tolerance_pct": tolerance_pct,
            "reason": (
                f"no window length keeps every neighbourhood within {tolerance_pct:g}% of the full-period "
                "threshold; use the full period and look at the trend in demand"
            ),
        }
    shortest = int(stable.index.min())
    return {
        "window_days": shortest,
        "tolerance_pct": tolerance_pct,
        "worst_deviation_pct": float(stable.loc[shortest]),
        "reason": f"{shortest} days is the shortest window that stays within {tolerance_pct:g}% everywhere",
    }


def recommend_per_neighbourhood(
    stability: pd.DataFrame, tolerance_pct: float = TOLERANCE_PCT
) -> pd.DataFrame:
    """Shortest stable window for each neighbourhood on its own (empty where none is stable)."""
    rows = []
    for nid, part in stability.groupby("neighbourhood_id"):
        stable = part[part["judged"] & (part["max_abs_dev_pct"] <= tolerance_pct)]
        shortest = int(stable["window_days"].min()) if len(stable) else None
        rows.append({"neighbourhood_id": nid, "shortest_stable_window_days": shortest})
    return pd.DataFrame(rows)


def write_stability_report(
    demand: pd.DataFrame,
    report_dir: str | Path,
    *,
    run_report: str | Path | None = None,
    tolerance_pct: float = TOLERANCE_PCT,
    window_lengths: tuple[int, ...] = WINDOW_DAYS,
    baseline_days: int | None = None,
) -> dict[str, Any]:
    """Write the yearly and window tables and add the recommendation to ``run_report.json``."""
    reference = reference_thresholds(demand)
    yearly = yearly_thresholds(demand)
    stability = stability_table(all_windows(demand, window_lengths), reference)
    recommendation = recommend_window(stability, tolerance_pct)
    per_site = recommend_per_neighbourhood(stability, tolerance_pct)
    write_report_table(yearly, report_dir, "p95_stability_by_year")
    write_report_table(stability, report_dir, "p95_stability_by_window")
    write_report_table(per_site, report_dir, "p95_window_per_neighbourhood")
    summary = {
        "reference_p95_kwh": reference.round(4).to_dict(),
        "largest_year_deviation_pct": float(yearly["deviation_pct"].abs().max()),
        "recommendation": recommendation,
        "baseline_assessment": baseline_assessment(recommendation, baseline_days) if baseline_days else None,
    }
    target = run_report or Path(report_dir) / "run_report.json"
    update_run_report(target, "p95_stability", summary, data_period(_clean(demand)))
    return {"yearly": yearly, "stability": stability, "recommendation": recommendation, "per_site": per_site}


def baseline_assessment(recommendation: dict[str, Any], baseline_days: int) -> str:
    """One sentence on whether the baseline window in use is at least the recommended length."""
    window = recommendation.get("window_days")
    if window is None:
        return "no stable window length was found, so the baseline in use cannot be confirmed as long enough"
    if baseline_days >= window:
        return f"the baseline of {baseline_days} days is at least the recommended {window} days"
    return (
        f"the baseline of {baseline_days} days is shorter than the recommended {window} days; thresholds "
        f"may move by more than {recommendation['tolerance_pct']:g}%"
    )
