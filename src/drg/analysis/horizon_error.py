"""Forecast error at the day-ahead and week-ahead horizons (DRG-244).

A forecast of a half-hour made a day ahead is usually better than one made a week ahead. This module
measures how much better, for each neighbourhood and for each half-hour of the day, so that the
neighbourhoods and times of day where the week-ahead forecast cannot be trusted are named.

The forecast table has one row per target half-hour and horizon:

* ``timestamp``       -- the half-hour being forecast;
* ``neighbourhood_id``;
* ``horizon``         -- ``day_ahead`` or ``week_ahead``;
* ``forecast_kwh``    -- the forecast made at that horizon.

Errors are ``forecast - actual``: a positive error is an over-forecast. Percentages are weighted
(``wape``: the sum of absolute errors over the sum of actual demand), so a near-zero half-hour does not
swamp the average.

A half-hour *slot* runs from 0 (00:00) to 47 (23:30).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.peak_timing import slot_to_clock
from drg.analysis.report_io import data_period, update_run_report, write_report_table

# the horizons and how far ahead each is, in half-hours
HORIZONS = {"day_ahead": 48, "week_ahead": 336}
# agreed limit: a week-ahead forecast with a weighted error above this share of demand is not reliable
AGREED_WAPE = 0.15
FORECAST_COLUMNS = ("timestamp", "neighbourhood_id", "horizon", "forecast_kwh")
ACTUAL_COLUMNS = ("timestamp", "neighbourhood_id", "demand_kwh")


def _require(frame: pd.DataFrame, columns: tuple[str, ...], name: str) -> None:
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        raise ValueError(f"{name} table is missing {missing}")


def align_forecasts(actual: pd.DataFrame, forecasts: pd.DataFrame) -> pd.DataFrame:
    """Each forecast beside the demand it was a forecast of, with its error and half-hour slot."""
    _require(actual, ACTUAL_COLUMNS, "actual demand")
    _require(forecasts, FORECAST_COLUMNS, "forecast")
    unknown = sorted(set(forecasts["horizon"]) - set(HORIZONS))
    if unknown:
        raise ValueError(f"unknown horizon {unknown}; expected one of {list(HORIZONS)}")
    truth = actual[list(ACTUAL_COLUMNS)].dropna().copy()
    truth["timestamp"] = pd.to_datetime(truth["timestamp"])
    truth = truth.drop_duplicates(["timestamp", "neighbourhood_id"])
    issued = forecasts[list(FORECAST_COLUMNS)].dropna().copy()
    issued["timestamp"] = pd.to_datetime(issued["timestamp"])
    issued = issued.drop_duplicates(["timestamp", "neighbourhood_id", "horizon"])
    paired = issued.merge(truth, on=["timestamp", "neighbourhood_id"], how="inner")
    if paired.empty:
        raise ValueError("no forecast matches a half-hour of actual demand")
    paired["error_kwh"] = paired["forecast_kwh"] - paired["demand_kwh"]
    paired["abs_error_kwh"] = paired["error_kwh"].abs()
    paired["slot"] = paired["timestamp"].dt.hour * 2 + paired["timestamp"].dt.minute // 30
    return paired.sort_values(["neighbourhood_id", "horizon", "timestamp"]).reset_index(drop=True)


def error_by_horizon(aligned: pd.DataFrame) -> pd.DataFrame:
    """Error measures per neighbourhood and horizon: mae, rmse, wape and bias."""
    rows = []
    for (nid, horizon), part in aligned.groupby(["neighbourhood_id", "horizon"], sort=True):
        rows.append(
            {
                "neighbourhood_id": nid,
                "horizon": horizon,
                "targets": len(part),
                "mean_demand_kwh": float(part["demand_kwh"].mean()),
                "mae": float(part["abs_error_kwh"].mean()),
                "rmse": float(np.sqrt((part["error_kwh"] ** 2).mean())),
                "wape": float(part["abs_error_kwh"].sum() / part["demand_kwh"].sum()),
                "bias": float(part["error_kwh"].mean()),
            }
        )
    return pd.DataFrame(rows)


def error_growth(aligned: pd.DataFrame) -> pd.DataFrame:
    """How much larger the week-ahead error is than the day-ahead error, per neighbourhood."""
    by_horizon = error_by_horizon(common_targets(aligned))
    wide = by_horizon.pivot(index="neighbourhood_id", columns="horizon", values=["mae", "wape"])
    wide.columns = [f"{measure}_{horizon}" for measure, horizon in wide.columns]
    table = wide.reset_index()
    table["mae_growth"] = table["mae_week_ahead"] - table["mae_day_ahead"]
    table["mae_growth_ratio"] = table["mae_week_ahead"] / table["mae_day_ahead"].where(
        table["mae_day_ahead"] > 0
    )
    table["wape_growth"] = table["wape_week_ahead"] - table["wape_day_ahead"]
    return table


def common_targets(aligned: pd.DataFrame) -> pd.DataFrame:
    """Keep the target half-hours that have a forecast at every horizon, so horizons compare like for like.

    Day-ahead forecasts exist for days that week-ahead forecasts cannot reach (the first week of the
    data), and those days are not a fair part of the comparison.
    """
    covered = aligned.groupby(["neighbourhood_id", "timestamp"])["horizon"].transform("nunique")
    return aligned[covered == len(HORIZONS)]


def error_by_half_hour(aligned: pd.DataFrame) -> pd.DataFrame:
    """Error for each half-hour of the day, per neighbourhood and horizon, on the common targets."""
    table = (
        common_targets(aligned)
        .groupby(["neighbourhood_id", "horizon", "slot"], sort=True)
        .agg(
            targets=("abs_error_kwh", "size"),
            mae=("abs_error_kwh", "mean"),
            abs_error_kwh=("abs_error_kwh", "sum"),
            demand_kwh=("demand_kwh", "sum"),
            bias=("error_kwh", "mean"),
        )
        .reset_index()
    )
    table["wape"] = table["abs_error_kwh"] / table["demand_kwh"].where(table["demand_kwh"] > 0)
    table["time"] = table["slot"].map(slot_to_clock)
    return table.drop(columns=["abs_error_kwh", "demand_kwh"])


def growth_by_half_hour(by_half_hour: pd.DataFrame) -> pd.DataFrame:
    """The week-ahead error less the day-ahead error at each half-hour of the day, per neighbourhood."""
    wide = by_half_hour.pivot(index=["neighbourhood_id", "slot", "time"], columns="horizon", values="mae")
    table = wide.rename(columns={h: f"mae_{h}" for h in HORIZONS}).reset_index()
    table["mae_growth"] = table["mae_week_ahead"] - table["mae_day_ahead"]
    return table


def _rank(table: pd.DataFrame, keys: list[str], limit: float, top: int) -> pd.DataFrame:
    """The week-ahead rows with the highest weighted error, worst first, with ``above_limit``."""
    week = table[table["horizon"] == "week_ahead"]
    order = ["wape", *keys]
    ranked = week.sort_values(order, ascending=[False] + [True] * len(keys), kind="stable").head(top)
    ranked = ranked.assign(rank=range(1, len(ranked) + 1), limit=limit)
    ranked["above_limit"] = ranked["wape"] > limit
    return ranked.reset_index(drop=True)


def least_reliable_neighbourhoods(
    by_horizon: pd.DataFrame, limit: float = AGREED_WAPE, top: int = 5
) -> pd.DataFrame:
    """The neighbourhoods whose week-ahead forecast has the highest weighted error."""
    return _rank(by_horizon, ["neighbourhood_id"], limit, top)


def least_reliable_half_hours(
    by_half_hour: pd.DataFrame, limit: float = AGREED_WAPE, top: int = 10
) -> pd.DataFrame:
    """The neighbourhood and half-hour pairs whose week-ahead forecast has the highest weighted error."""
    return _rank(by_half_hour, ["neighbourhood_id", "slot"], limit, top)


def seasonal_naive_forecasts(demand: pd.DataFrame) -> pd.DataFrame:
    """The seasonal naive forecast at both horizons: demand a day (or a week) before the target half-hour.

    This is the baseline model's forecast, and the forecast table to use when the trained model has not
    been run at the two horizons. A target whose earlier half-hour is missing gets no forecast.
    """
    _require(demand, ACTUAL_COLUMNS, "demand")
    frame = demand[list(ACTUAL_COLUMNS)].dropna().copy()
    frame["timestamp"] = pd.to_datetime(frame["timestamp"])
    parts = []
    for nid, part in frame.groupby("neighbourhood_id", sort=True):
        series = part.drop_duplicates("timestamp").set_index("timestamp")["demand_kwh"].sort_index()
        for horizon, lag in HORIZONS.items():
            earlier = series.reindex(series.index - pd.Timedelta(minutes=30 * lag)).to_numpy()
            parts.append(
                pd.DataFrame(
                    {
                        "timestamp": series.index,
                        "neighbourhood_id": nid,
                        "horizon": horizon,
                        "forecast_kwh": earlier,
                    }
                ).dropna(subset=["forecast_kwh"])
            )
    return pd.concat(parts, ignore_index=True)


def _by_neighbourhood(table: pd.DataFrame, horizon: str, column: str) -> dict[str, float]:
    part = table[table["horizon"] == horizon]
    return {str(n): round(float(v), 4) for n, v in zip(part["neighbourhood_id"], part[column])}


def write_horizon_report(
    actual: pd.DataFrame,
    forecasts: pd.DataFrame,
    report_dir: str | Path,
    *,
    run_report: str | Path | None = None,
    limit: float = AGREED_WAPE,
    top: int = 5,
) -> dict[str, Any]:
    """Write the error tables as CSV and add the week-ahead summary to the run report."""
    aligned = align_forecasts(actual, forecasts)
    by_horizon = error_by_horizon(aligned)
    growth = error_growth(aligned)
    by_half_hour = error_by_half_hour(aligned)
    sites = least_reliable_neighbourhoods(by_horizon, limit, top)
    slots = least_reliable_half_hours(by_half_hour, limit, top * 2)
    write_report_table(by_horizon, report_dir, "horizon_error_by_neighbourhood")
    write_report_table(growth, report_dir, "horizon_error_growth")
    write_report_table(by_half_hour, report_dir, "horizon_error_by_half_hour")
    write_report_table(growth_by_half_hour(by_half_hour), report_dir, "horizon_error_growth_by_half_hour")
    write_report_table(sites, report_dir, "horizon_least_reliable_neighbourhoods")
    write_report_table(slots, report_dir, "horizon_least_reliable_half_hours")
    summary = {
        "agreed_wape": limit,
        "wape_day_ahead": _by_neighbourhood(by_horizon, "day_ahead", "wape"),
        "wape_week_ahead": _by_neighbourhood(by_horizon, "week_ahead", "wape"),
        "mae_growth_ratio": {
            str(n): None if pd.isna(r) else round(float(r), 3)
            for n, r in zip(growth["neighbourhood_id"], growth["mae_growth_ratio"])
        },
        "least_reliable_neighbourhoods": sites.loc[sites["above_limit"], "neighbourhood_id"]
        .astype(str)
        .tolist(),
        "least_reliable_half_hours": [
            f"{row.neighbourhood_id} {row.time}" for row in slots[slots["above_limit"]].itertuples()
        ],
    }
    target = run_report or Path(report_dir) / "run_report.json"
    update_run_report(target, "horizon_error", summary, data_period(aligned))
    return {
        "by_horizon": by_horizon,
        "growth": growth,
        "by_half_hour": by_half_hour,
        "least_reliable_neighbourhoods": sites,
        "least_reliable_half_hours": slots,
        "summary": summary,
    }
