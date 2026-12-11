"""Outlier and anomaly screening of half-hourly demand (DRG-228).

Three kinds of anomaly are looked for in each neighbourhood's half-hourly demand:

* ``negative``   -- a reading below zero;
* ``flat_line``  -- the same value for ``FLAT_MIN_PERIODS`` or more consecutive half-hours;
* ``spike``      -- a reading far from what the same half-hour of the day normally shows.

A half-hour gets one kind only, in that order of precedence, so a flat run is not also
counted as a run of spikes. Each anomaly is given a treatment, and the effect of treating
them on the P95 stress threshold is reported:

* negative and spike readings, and flat runs of ``FLAT_SET_MISSING_PERIODS`` or more, are set
  to missing; a gap of up to ``MAX_GAP_PERIODS`` half-hours is then interpolated and a longer
  one is left as a gap (the same rule as ``drg.data.lcl_loader``);
* a shorter flat run is kept and flagged, since a genuine overnight low can be flat for a while.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.report_io import data_period, update_run_report, write_report_table
from drg.data.lcl_loader import robust_outlier_mask, short_gap_mask

FLAT_MIN_PERIODS = 6  # three hours of identical readings is flagged
FLAT_SET_MISSING_PERIODS = 12  # six hours or more is a stuck meter and is set to missing
MAX_GAP_PERIODS = 6  # a gap up to three hours is interpolated
SPIKE_THRESHOLD = 8.0  # residual from the typical half-hour, in robust deviations
MIN_PROFILE_DAYS = 14  # a typical day needs at least two weeks of history
PERCENTILE = 95.0
REQUIRED = ("timestamp", "neighbourhood_id", "demand_kwh")


def negative_mask(values: pd.Series) -> pd.Series:
    """True where a reading is below zero."""
    return (values < 0).fillna(False)


def flat_run_lengths(values: pd.Series, decimals: int = 3) -> pd.Series:
    """Length of the run of identical readings each reading belongs to (NaN for a missing reading)."""
    rounded = values.round(decimals)
    same_as_previous = rounded.eq(rounded.shift()) & rounded.notna()
    run_id = (~same_as_previous).cumsum()
    return rounded.groupby(run_id).transform("size").where(rounded.notna())


def typical_demand(part: pd.DataFrame) -> pd.Series:
    """Median demand for the same half-hour of the day and day type (weekday or weekend)."""
    stamps = pd.to_datetime(part["timestamp"])
    slot = stamps.dt.hour * 2 + stamps.dt.minute // 30
    weekend = stamps.dt.dayofweek >= 5
    return part["demand_kwh"].groupby([slot, weekend]).transform("median")


def spike_mask(part: pd.DataFrame, exclude: pd.Series, threshold: float = SPIKE_THRESHOLD) -> pd.Series:
    """True where the residual from the typical half-hour is an outlier among the other readings."""
    if (part["timestamp"].max() - part["timestamp"].min()) < pd.Timedelta(days=MIN_PROFILE_DAYS):
        # too little history for a typical day: fall back to the test on the raw readings
        return robust_outlier_mask(part["demand_kwh"].where(~exclude), threshold) & ~exclude
    residual = (part["demand_kwh"] - typical_demand(part)).where(~exclude)
    return robust_outlier_mask(residual, threshold) & ~exclude


def screen_neighbourhood(part: pd.DataFrame) -> pd.DataFrame:
    """Add the anomaly kind, its treatment and the treated demand to one neighbourhood's readings."""
    part = part.sort_values("timestamp").reset_index(drop=True)
    values = part["demand_kwh"].astype(float)
    negative = negative_mask(values)
    lengths = flat_run_lengths(values)
    flat = (lengths >= FLAT_MIN_PERIODS) & ~negative
    spike = spike_mask(part, negative | flat)
    kind = np.select([negative, flat, spike], ["negative", "flat_line", "spike"], default="")
    set_missing = negative | spike | (flat & (lengths >= FLAT_SET_MISSING_PERIODS))
    masked = values.mask(set_missing)
    short = short_gap_mask(masked, MAX_GAP_PERIODS)
    treated = masked.where(~short, masked.interpolate(limit_area="inside"))
    treatment = np.where(
        kind == "",
        "",
        np.where(
            ~set_missing,
            "kept, flagged",
            np.where(short, "set missing, interpolated", "set missing, left as gap"),
        ),
    )
    return part.assign(kind=kind, treatment=treatment, treated_kwh=treated.to_numpy())


def screen(demand: pd.DataFrame) -> pd.DataFrame:
    """The demand table with ``kind``, ``treatment`` and ``treated_kwh`` for every half-hour."""
    missing = [c for c in REQUIRED if c not in demand.columns]
    if missing:
        raise ValueError(f"demand table is missing {missing}")
    frame = demand[list(REQUIRED)].copy()
    frame["timestamp"] = pd.to_datetime(frame["timestamp"])
    parts = [screen_neighbourhood(part) for _, part in frame.groupby("neighbourhood_id")]
    return pd.concat(parts, ignore_index=True)


def anomaly_list(screened: pd.DataFrame) -> pd.DataFrame:
    """One row per anomalous half-hour: what it was, what was done and the value used instead."""
    found = screened[screened["kind"] != ""]
    columns = ["neighbourhood_id", "timestamp", "kind", "demand_kwh", "treatment", "treated_kwh"]
    return found[columns].reset_index(drop=True)


def anomaly_counts(screened: pd.DataFrame) -> pd.DataFrame:
    """Half-hours of each anomaly kind per neighbourhood and calendar month."""
    found = screened[screened["kind"] != ""]
    month = found["timestamp"].dt.to_period("M").astype(str).rename("month")
    counts = found.groupby(["neighbourhood_id", month, "kind"]).size().unstack(fill_value=0)
    counts = counts.reindex(columns=["negative", "flat_line", "spike"], fill_value=0)
    counts["total"] = counts.sum(axis=1)
    return counts.reset_index()


def p95_effect(screened: pd.DataFrame, percentile: float = PERCENTILE) -> pd.DataFrame:
    """P95 of the raw readings against P95 of the treated readings, per neighbourhood."""
    rows = []
    for nid, part in screened.groupby("neighbourhood_id"):
        raw = float(np.percentile(part["demand_kwh"].dropna(), percentile))
        treated = float(np.percentile(part["treated_kwh"].dropna(), percentile))
        rows.append(
            {
                "neighbourhood_id": nid,
                "anomaly_half_hours": int((part["kind"] != "").sum()),
                "p95_raw_kwh": raw,
                "p95_treated_kwh": treated,
                "change_kwh": treated - raw,
                "change_pct": 100.0 * (treated - raw) / raw,
            }
        )
    return pd.DataFrame(rows)


def write_anomaly_report(
    demand: pd.DataFrame, report_dir: str | Path, *, run_report: str | Path | None = None
) -> dict[str, Any]:
    """Write the anomaly list, counts and P95 effect, and add a summary to ``run_report.json``."""
    screened = screen(demand)
    found = anomaly_list(screened)
    effect = p95_effect(screened)
    write_report_table(found, report_dir, "anomaly_list")
    write_report_table(anomaly_counts(screened), report_dir, "anomaly_counts")
    write_report_table(effect, report_dir, "anomaly_p95_effect")
    summary = {
        "half_hours": int(len(screened)),
        "anomalies_by_kind": found["kind"].value_counts().to_dict(),
        "treatments": found["treatment"].value_counts().to_dict(),
        "treatment_by_kind": {
            kind: part["treatment"].value_counts().to_dict() for kind, part in found.groupby("kind")
        },
        "largest_p95_change_pct": float(effect["change_pct"].abs().max()),
        "rules": {
            "flat_min_periods": FLAT_MIN_PERIODS,
            "flat_set_missing_periods": FLAT_SET_MISSING_PERIODS,
            "max_gap_periods": MAX_GAP_PERIODS,
            "spike_threshold": SPIKE_THRESHOLD,
        },
    }
    update_run_report(
        run_report or Path(report_dir) / "run_report.json", "anomaly_screen", summary, data_period(screened)
    )
    return {"screened": screened, "anomalies": found, "p95_effect": effect, "summary": summary}
