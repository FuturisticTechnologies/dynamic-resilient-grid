"""Year-on-year demand growth trend by neighbourhood (DRG-223).

Annual demand moves with the weather as well as with the underlying trend (more
appliances, more households, electrification). To separate the two, each
neighbourhood's daily demand is modelled as

    demand(day) = level(year) + slope x heating_degrees(day)

with one level per year and one weather slope. The level is the demand of a year
at zero heating degrees, so the change in level from one year to the next is the
**underlying** change. The rest of the change in the annual mean is the **weather**
effect: ``slope x (change in mean heating degrees)``. The two add up exactly to the
total change, and neighbourhoods are ranked on the underlying growth.

Two measures are followed: the mean daily total (kWh) and the mean daily peak
half-hour (kWh). The highest half-hour of the year is reported as well, without a
weather split, since a single extreme day cannot be separated from weather.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.report_io import data_period, update_run_report, write_report_table

BASE_TEMPERATURE_C = 15.5  # heating degrees count below this daily mean temperature
MIN_DAYS_PER_YEAR = 330  # a year with fewer usable days is not compared with its neighbours
PERIODS_PER_DAY = 48
MIN_READINGS_PER_DAY = 40  # of 48 half-hours
# annual measure -> daily column it averages
METRICS = {"mean_daily_kwh": "total_kwh", "mean_daily_peak_kwh": "peak_kwh"}


def daily_table(demand: pd.DataFrame, base_temperature_c: float = BASE_TEMPERATURE_C) -> pd.DataFrame:
    """Daily total, peak half-hour, mean temperature and heating degrees per neighbourhood."""
    required = ("timestamp", "neighbourhood_id", "demand_kwh", "temperature_c")
    missing = [c for c in required if c not in demand.columns]
    if missing:
        raise ValueError(f"demand table is missing {missing}")
    frame = demand[list(required)].dropna().copy()
    frame["date"] = pd.to_datetime(frame["timestamp"]).dt.normalize()
    daily = (
        frame.groupby(["neighbourhood_id", "date"])
        .agg(
            readings=("demand_kwh", "size"),
            mean_kwh=("demand_kwh", "mean"),
            peak_kwh=("demand_kwh", "max"),
            temp_c=("temperature_c", "mean"),
        )
        .reset_index()
    )
    daily = daily[daily["readings"] >= MIN_READINGS_PER_DAY].copy()
    # a day with a few missing half-hours is scaled to 48, so it is not read as a low day
    daily["total_kwh"] = daily["mean_kwh"] * PERIODS_PER_DAY
    daily["hdd"] = (base_temperature_c - daily["temp_c"]).clip(lower=0.0)
    daily["year"] = daily["date"].dt.year
    return daily.reset_index(drop=True)


def annual_table(daily: pd.DataFrame, min_days: int = MIN_DAYS_PER_YEAR) -> pd.DataFrame:
    """Per neighbourhood and year: days of data, mean daily demand and peak, annual peak and weather."""
    table = (
        daily.groupby(["neighbourhood_id", "year"])
        .agg(
            days=("date", "size"),
            mean_daily_kwh=("total_kwh", "mean"),
            mean_daily_peak_kwh=("peak_kwh", "mean"),
            annual_peak_kwh=("peak_kwh", "max"),
            mean_hdd=("hdd", "mean"),
        )
        .reset_index()
    )
    table["complete"] = table["days"] >= min_days
    return table


def annual_changes(annual: pd.DataFrame) -> pd.DataFrame:
    """Percentage change on the previous year, only between consecutive complete years."""
    out = annual.sort_values(["neighbourhood_id", "year"]).reset_index(drop=True)
    by_site = out.groupby("neighbourhood_id")
    previous_complete = by_site["complete"].shift().fillna(False).astype(bool)
    valid = out["complete"] & previous_complete & (out["year"] - by_site["year"].shift() == 1)
    for column in ("mean_daily_kwh", "mean_daily_peak_kwh", "annual_peak_kwh"):
        change = 100.0 * (out[column] / by_site[column].shift() - 1.0)
        out[f"{column}_change_pct"] = change.where(valid)
    return out


def weather_model(daily: pd.DataFrame, value_col: str, min_days: int = MIN_DAYS_PER_YEAR) -> dict[str, Any]:
    """Least-squares fit of ``value = level(year) + slope x heating degrees`` on complete years."""
    counts = daily.groupby("year").size()
    years = counts[counts >= min_days].index.tolist()
    if not years:
        raise ValueError("no year has enough days to fit the weather model")
    part = daily[daily["year"].isin(years)]
    levels = pd.get_dummies(part["year"]).to_numpy(dtype=float)
    design = np.column_stack([levels, part["hdd"].to_numpy(dtype=float)])
    coefficients, *_ = np.linalg.lstsq(design, part[value_col].to_numpy(dtype=float), rcond=None)
    return {"slope": float(coefficients[-1]), "levels": pd.Series(coefficients[:-1], index=years)}


def decompose_change(first: Any, second: Any, metric: str, model: dict[str, Any]) -> dict[str, float]:
    """Total, weather and underlying change in ``metric`` between two annual rows."""
    total = float(getattr(second, metric) - getattr(first, metric))
    weather = float(model["slope"] * (second.mean_hdd - first.mean_hdd))
    underlying = float(model["levels"][second.year] - model["levels"][first.year])
    base = float(getattr(first, metric))
    return {
        "total_change": total,
        "weather_effect": weather,
        "underlying_change": underlying,
        "residual": total - weather - underlying,
        "total_pct": 100.0 * total / base,
        "weather_pct": 100.0 * weather / base,
        "underlying_pct": 100.0 * underlying / base,
        "weather_slope": model["slope"],
    }


def decompose_all(daily: pd.DataFrame, annual: pd.DataFrame) -> pd.DataFrame:
    """The weather and underlying split for each neighbourhood, measure and consecutive complete years."""
    rows = []
    for nid, days in daily.groupby("neighbourhood_id"):
        years = annual[(annual["neighbourhood_id"] == nid) & annual["complete"]].sort_values("year")
        pairs = list(zip(years.itertuples(index=False), list(years.itertuples(index=False))[1:]))
        for metric, column in METRICS.items():
            model = weather_model(days, column)
            for first, second in pairs:
                if second.year - first.year == 1:
                    split = decompose_change(first, second, metric, model)
                    rows.append(
                        {
                            "neighbourhood_id": nid,
                            "metric": metric,
                            "year_from": first.year,
                            "year_to": second.year,
                            **split,
                        }
                    )
    return pd.DataFrame(rows)


def rank_growth(decomposition: pd.DataFrame, metric: str = "mean_daily_kwh") -> pd.DataFrame:
    """Mean yearly growth per neighbourhood, ranked on the underlying part (1 = fastest growing)."""
    part = decomposition[decomposition["metric"] == metric]
    table = (
        part.groupby("neighbourhood_id")
        .agg(
            years=("year_to", "size"),
            mean_total_pct=("total_pct", "mean"),
            mean_weather_pct=("weather_pct", "mean"),
            mean_underlying_pct=("underlying_pct", "mean"),
        )
        .reset_index()
    )
    table["rank_underlying"] = table["mean_underlying_pct"].rank(ascending=False, method="min").astype(int)
    table["rank_total"] = table["mean_total_pct"].rank(ascending=False, method="min").astype(int)
    return table.sort_values("rank_underlying", kind="mergesort").reset_index(drop=True)


def write_growth_report(
    demand: pd.DataFrame, report_dir: str | Path, *, run_report: str | Path | None = None
) -> dict[str, Any]:
    """Write the annual, decomposition and ranking tables and add the ranking to the run report."""
    daily = daily_table(demand)
    annual = annual_changes(annual_table(daily))
    decomposition = decompose_all(daily, annual)
    if decomposition.empty:
        raise ValueError("need at least two consecutive complete years to measure growth")
    ranking = rank_growth(decomposition)
    write_report_table(annual.round(4), report_dir, "demand_growth_annual")
    write_report_table(decomposition.round(4), report_dir, "demand_growth_decomposition")
    write_report_table(ranking.round(4), report_dir, "demand_growth_ranking")
    summary = {
        "ranking_by_underlying_growth": ranking["neighbourhood_id"].tolist(),
        "mean_underlying_pct": ranking.set_index("neighbourhood_id")["mean_underlying_pct"]
        .round(3)
        .to_dict(),
        "complete_years": sorted(int(y) for y in annual.loc[annual["complete"], "year"].unique()),
        "min_days_per_year": MIN_DAYS_PER_YEAR,
    }
    target = run_report or Path(report_dir) / "run_report.json"
    update_run_report(target, "demand_growth", summary, data_period(demand))
    return {"annual": annual, "decomposition": decomposition, "ranking": ranking, "summary": summary}
