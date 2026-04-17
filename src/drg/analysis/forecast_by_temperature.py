"""Forecast error by temperature band (DRG-229).

The held-out forecast (``forecast_test.parquet``: ``actual`` and one column per model) is
split by the outdoor temperature at the time, from freezing to warm. For each band the
module reports the forecast error (forecast minus actual, so a negative bias is
under-prediction) and the reliability of stress alerts, then answers two questions:

* does the forecast under-predict demand in cold snaps (three or more days with a daily
  mean at or below ``COLD_SNAP_C``)?
* in which bands are stress alerts least reliable (recall or precision below the minimum)?
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.report_io import data_period, update_run_report, write_report_table

BAND_EDGES = (-np.inf, 0.0, 5.0, 10.0, 15.0, np.inf)
BAND_LABELS = (
    "freezing (below 0 C)",
    "cold (0-5 C)",
    "cool (5-10 C)",
    "mild (10-15 C)",
    "warm (15 C and above)",
)
COLD_SNAP_C = 2.0  # daily mean temperature at or below this counts as cold
COLD_SNAP_DAYS = 3  # ... for at least this many days in a row
UNDER_PREDICTION_PCT = 2.0  # a bias below minus this percent, with t below -2, is under-prediction
MIN_RECALL = 0.70  # same recall floor as the promotion gate
MIN_PRECISION = 0.70
MIN_ACTUAL_KWH = 0.5
MIN_STRESS_HALF_HOURS = 10  # a band with fewer stress half-hours cannot be judged on alerts


def temperature_band(temperature_c: pd.Series) -> pd.Series:
    """Band label for each temperature."""
    return pd.cut(temperature_c, bins=list(BAND_EDGES), labels=list(BAND_LABELS), right=False)


def attach_temperature(forecast: pd.DataFrame, weather: pd.DataFrame | None = None) -> pd.DataFrame:
    """The forecast table with ``temperature_c``; taken from ``weather`` (nearest hour) when absent."""
    if "temperature_c" in forecast.columns:
        return forecast.copy()
    if weather is None:
        raise ValueError("the forecast has no temperature_c column and no weather table was supplied")
    left = forecast.assign(timestamp=pd.to_datetime(forecast["timestamp"])).sort_values("timestamp")
    right = weather[["timestamp", "temperature_c"]].assign(timestamp=lambda d: pd.to_datetime(d["timestamp"]))
    merged = pd.merge_asof(
        left,
        right.sort_values("timestamp"),
        on="timestamp",
        direction="nearest",
        tolerance=pd.Timedelta(hours=1),
    )
    return merged.sort_values(["neighbourhood_id", "timestamp"]).reset_index(drop=True)


def error_table(frame: pd.DataFrame, model: str) -> pd.DataFrame:
    """Bias, MAE and RMSE of ``model`` in each band; error is forecast minus actual."""
    data = frame.assign(error=frame[model] - frame["actual"], band=temperature_band(frame["temperature_c"]))
    # percentage error is undefined near zero demand, so those half-hours are left out of the MAPE
    data["ape"] = (100.0 * data["error"].abs() / data["actual"]).where(data["actual"] >= MIN_ACTUAL_KWH)
    grouped = data.groupby("band", observed=False)
    table = grouped.agg(
        n=("error", "size"),
        mean_actual_kwh=("actual", "mean"),
        bias_kwh=("error", "mean"),
        mae_kwh=("error", lambda s: s.abs().mean()),
        rmse_kwh=("error", lambda s: float(np.sqrt((s**2).mean()))),
        share_under=("error", lambda s: (s < 0).mean()),
        mape_pct=("ape", "mean"),
    ).reset_index()
    table["bias_pct"] = 100.0 * table["bias_kwh"] / table["mean_actual_kwh"]
    return table


def cold_snap_mask(
    frame: pd.DataFrame, threshold_c: float = COLD_SNAP_C, min_days: int = COLD_SNAP_DAYS
) -> pd.Series:
    """True for rows on a day in a run of at least ``min_days`` days with a cold daily mean."""
    dates = pd.to_datetime(frame["timestamp"]).dt.normalize()
    daily = frame.groupby(dates)["temperature_c"].mean()
    cold = daily <= threshold_c
    run_id = (cold != cold.shift()).cumsum()
    run_length = cold.groupby(run_id).transform("sum")
    snap_days = daily.index[cold & (run_length >= min_days)]
    return dates.isin(snap_days)


def cold_snap_bias(frame: pd.DataFrame, model: str) -> pd.DataFrame:
    """Bias of ``model`` inside and outside cold snaps, with a t statistic and an under-prediction flag."""
    inside = cold_snap_mask(frame)
    rows = []
    for label, part in (("cold snap", frame[inside]), ("other days", frame[~inside])):
        error = part[model] - part["actual"]
        spread = error.std(ddof=1) if len(error) > 1 else np.nan
        rows.append(
            {
                "period": label,
                "n": int(len(part)),
                "bias_kwh": float(error.mean()) if len(part) else np.nan,
                "bias_pct": float(100.0 * error.mean() / part["actual"].mean()) if len(part) else np.nan,
                "t_statistic": (
                    float(error.mean() / (spread / np.sqrt(len(part)))) if spread and spread > 0 else np.nan
                ),
                "share_under": float((error < 0).mean()) if len(part) else np.nan,
            }
        )
    table = pd.DataFrame(rows)
    table["under_predicts"] = (table["bias_pct"] < -UNDER_PREDICTION_PCT) & (table["t_statistic"] < -2.0)
    return table


def alert_reliability(frame: pd.DataFrame, model: str, thresholds: Mapping[str, float]) -> pd.DataFrame:
    """Precision, recall and F1 of the stress alert (forecast at or above the threshold) per band."""
    limit = frame["neighbourhood_id"].map(dict(thresholds))
    stress = frame["actual"] >= limit
    alert = frame[model] >= limit
    data = pd.DataFrame(
        {
            "band": temperature_band(frame["temperature_c"]),
            "tp": (stress & alert).astype(int),
            "fp": (~stress & alert).astype(int),
            "fn": (stress & ~alert).astype(int),
        }
    )
    table = data.groupby("band", observed=False).sum().reset_index()
    table["n_stress"] = table["tp"] + table["fn"]
    table["precision"] = table["tp"] / (table["tp"] + table["fp"]).where(table["tp"] + table["fp"] > 0)
    table["recall"] = table["tp"] / table["n_stress"].where(table["n_stress"] > 0)
    table["f1"] = 2 * table["precision"] * table["recall"] / (table["precision"] + table["recall"])
    table["judged"] = table["n_stress"] >= MIN_STRESS_HALF_HOURS
    table["reliable"] = (table["recall"] >= MIN_RECALL) & (table["precision"] >= MIN_PRECISION)
    return table


def least_reliable_bands(reliability: pd.DataFrame) -> list[str]:
    """Bands that fail the recall or precision floor, worst F1 first."""
    failing = reliability[reliability["judged"] & ~reliability["reliable"]].sort_values(
        "f1", na_position="first"
    )
    return [str(b) for b in failing["band"]]


def load_thresholds(path: str | Path) -> dict[str, float]:
    """Primary (P95) threshold per neighbourhood from ``stress_thresholds.json``."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return {nid: float(entry["primary_kwh"]) for nid, entry in raw.items()}


def write_forecast_report(
    forecast: pd.DataFrame,
    thresholds: Mapping[str, float],
    report_dir: str | Path,
    *,
    model: str,
    weather: pd.DataFrame | None = None,
    run_report: str | Path | None = None,
) -> dict[str, Any]:
    """Write the three tables and add the cold-snap answer and the least reliable bands to the run report."""
    frame = attach_temperature(forecast, weather)
    errors = error_table(frame, model)
    snaps = cold_snap_bias(frame, model)
    reliability = alert_reliability(frame, model, thresholds)
    write_report_table(errors, report_dir, "forecast_error_by_band")
    write_report_table(snaps, report_dir, "forecast_cold_snap_bias")
    write_report_table(reliability, report_dir, "forecast_alert_reliability")
    summary = {
        "model": model,
        "bias_pct_by_band": {
            str(b): round(float(v), 2) for b, v in zip(errors["band"], errors["bias_pct"]) if pd.notna(v)
        },
        "under_predicts_in_cold_snaps": bool(
            snaps.loc[snaps["period"] == "cold snap", "under_predicts"].any()
        ),
        "least_reliable_alert_bands": least_reliable_bands(reliability),
        "min_recall": MIN_RECALL,
        "min_precision": MIN_PRECISION,
    }
    update_run_report(
        run_report or Path(report_dir) / "run_report.json",
        "forecast_by_temperature",
        summary,
        data_period(frame),
    )
    return {"errors": errors, "cold_snaps": snaps, "reliability": reliability, "summary": summary}


def champion_model(forecast: pd.DataFrame, preferred: str = "xgboost") -> str:
    """``preferred`` when the forecast has it, otherwise the first model column after ``actual``."""
    if preferred in forecast.columns:
        return preferred
    candidates = [
        c for c in forecast.columns if c not in ("timestamp", "neighbourhood_id", "actual", "temperature_c")
    ]
    if not candidates:
        raise ValueError("the forecast table has no model column")
    return candidates[0]
