"""Effect of battery and flexible-load dispatch on neighbourhood peak demand (DRG-240).

The same neighbourhoods are run twice: once without dispatch and once with the modelled
battery and flexible-load dispatch. For each neighbourhood the highest half-hour of demand is
compared between the two runs, and the reduction is reported in kWh and as a share of the
baseline peak. The comparison is repeated for every day, so a day on which dispatch only moved
the peak to another half-hour can be told apart from a day on which the peak fell. Neighbourhoods
where dispatch changed nothing at all are listed.

A half-hour *slot* runs from 0 (00:00) to 47 (23:30).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from drg.analysis.peak_timing import slot_to_clock
from drg.analysis.report_io import data_period, update_run_report, write_report_table

# a change smaller than this is rounding, not an effect of dispatch
TOLERANCE_KWH = 0.01
REQUIRED_COLUMNS = ("timestamp", "neighbourhood_id", "demand_kwh")
KEYS = ["timestamp", "neighbourhood_id"]
EFFECTS = ("fell", "moved", "unchanged", "rose")


def _require_columns(frame: pd.DataFrame, name: str) -> None:
    missing = [c for c in REQUIRED_COLUMNS if c not in frame.columns]
    if missing:
        raise ValueError(f"{name} demand table is missing {missing}")


def _readings(frame: pd.DataFrame, name: str) -> pd.DataFrame:
    """The columns needed, with missing readings and repeated half-hours removed."""
    _require_columns(frame, name)
    readings = frame[list(REQUIRED_COLUMNS)].dropna().copy()
    readings["timestamp"] = pd.to_datetime(readings["timestamp"])
    return readings.drop_duplicates(KEYS)


def align_runs(baseline: pd.DataFrame, dispatched: pd.DataFrame) -> pd.DataFrame:
    """Pair each half-hour of the run without dispatch with the same half-hour of the run with it."""
    left = _readings(baseline, "baseline").rename(columns={"demand_kwh": "baseline_kwh"})
    right = _readings(dispatched, "dispatched").rename(columns={"demand_kwh": "dispatched_kwh"})
    paired = left.merge(right, on=KEYS, how="inner")
    if paired.empty:
        raise ValueError("the baseline and dispatched runs share no half-hours")
    paired["date"] = paired["timestamp"].dt.normalize()
    paired["slot"] = paired["timestamp"].dt.hour * 2 + paired["timestamp"].dt.minute // 30
    paired["change_kwh"] = paired["dispatched_kwh"] - paired["baseline_kwh"]
    return paired.sort_values(KEYS).reset_index(drop=True)


def _effect(reduction_kwh: float, tolerance: float) -> str:
    if reduction_kwh > tolerance:
        return "fell"
    if reduction_kwh < -tolerance:
        return "rose"
    return "unchanged"


def peak_per_neighbourhood(paired: pd.DataFrame, tolerance: float = TOLERANCE_KWH) -> pd.DataFrame:
    """Highest half-hour of each neighbourhood with and without dispatch, and the reduction."""
    rows = []
    for nid, part in paired.groupby("neighbourhood_id", sort=True):
        base = part.loc[part["baseline_kwh"].idxmax()]
        disp = part.loc[part["dispatched_kwh"].idxmax()]
        reduction = float(base["baseline_kwh"] - disp["dispatched_kwh"])
        rows.append(
            {
                "neighbourhood_id": nid,
                "baseline_peak_kwh": float(base["baseline_kwh"]),
                "baseline_peak_time": base["timestamp"],
                "dispatched_peak_kwh": float(disp["dispatched_kwh"]),
                "dispatched_peak_time": disp["timestamp"],
                "peak_time_changed": bool(base["timestamp"] != disp["timestamp"]),
                "reduction_kwh": reduction,
                "reduction_pct": (
                    reduction / float(base["baseline_kwh"]) * 100.0
                    if base["baseline_kwh"] > 0
                    else float("nan")
                ),
                "effect": _effect(reduction, tolerance),
            }
        )
    return pd.DataFrame(rows)


def daily_peak_effect(paired: pd.DataFrame, tolerance: float = TOLERANCE_KWH) -> pd.DataFrame:
    """For every neighbourhood and day: did the peak fall, move to another half-hour, or stay?"""
    rows = []
    for (nid, date), part in paired.groupby(["neighbourhood_id", "date"], sort=True):
        base = part.loc[part["baseline_kwh"].idxmax()]
        disp = part.loc[part["dispatched_kwh"].idxmax()]
        reduction = float(base["baseline_kwh"] - disp["dispatched_kwh"])
        slot_moved = bool(base["slot"] != disp["slot"])
        effect = _effect(reduction, tolerance)
        if effect == "unchanged" and slot_moved:
            effect = "moved"
        rows.append(
            {
                "neighbourhood_id": nid,
                "date": date,
                "baseline_slot": int(base["slot"]),
                "baseline_peak_kwh": float(base["baseline_kwh"]),
                "dispatched_slot": int(disp["slot"]),
                "dispatched_peak_kwh": float(disp["dispatched_kwh"]),
                "slot_moved": slot_moved,
                "reduction_kwh": reduction,
                "effect": effect,
            }
        )
    return pd.DataFrame(rows)


def peak_moves(daily: pd.DataFrame) -> pd.DataFrame:
    """The half-hours the peak moved from and to on days when it moved rather than fell."""
    columns = [
        "neighbourhood_id",
        "baseline_slot",
        "from_time",
        "dispatched_slot",
        "to_time",
        "days",
        "first_date",
        "last_date",
    ]
    moved = daily[daily["effect"] == "moved"]
    if moved.empty:
        return pd.DataFrame(columns=columns)
    table = (
        moved.groupby(["neighbourhood_id", "baseline_slot", "dispatched_slot"], sort=True)
        .agg(days=("date", "size"), first_date=("date", "min"), last_date=("date", "max"))
        .reset_index()
    )
    table["from_time"] = table["baseline_slot"].map(slot_to_clock)
    table["to_time"] = table["dispatched_slot"].map(slot_to_clock)
    return table[columns]


def dispatch_footprint(paired: pd.DataFrame, tolerance: float = TOLERANCE_KWH) -> pd.DataFrame:
    """How much of each neighbourhood's demand dispatch changed; ``no_difference`` marks none at all."""
    changed = (paired["change_kwh"].abs() > tolerance).rename("changed")
    table = (
        paired.assign(changed=changed)
        .groupby("neighbourhood_id", sort=True)
        .agg(
            half_hours=("changed", "size"),
            half_hours_changed=("changed", "sum"),
            max_abs_change_kwh=("change_kwh", lambda s: float(s.abs().max())),
            net_change_kwh=("change_kwh", "sum"),
        )
        .reset_index()
    )
    table["no_difference"] = table["half_hours_changed"] == 0
    return table


def unmatched_half_hours(baseline: pd.DataFrame, dispatched: pd.DataFrame) -> dict[str, int]:
    """Half-hours present in only one of the two runs; they are left out of every comparison."""
    left = pd.MultiIndex.from_frame(_readings(baseline, "baseline")[KEYS])
    right = pd.MultiIndex.from_frame(_readings(dispatched, "dispatched")[KEYS])
    return {
        "baseline_only": int((~left.isin(right)).sum()),
        "dispatched_only": int((~right.isin(left)).sum()),
    }


def _by_neighbourhood(table: pd.DataFrame, column: str) -> dict[str, float | None]:
    values = table.set_index("neighbourhood_id")[column]
    return {str(nid): None if pd.isna(v) else round(float(v), 3) for nid, v in values.items()}


def write_dispatch_report(
    baseline: pd.DataFrame,
    dispatched: pd.DataFrame,
    report_dir: str | Path,
    *,
    run_report: str | Path | None = None,
    tolerance: float = TOLERANCE_KWH,
) -> dict[str, Any]:
    """Write the tables as CSV and add the peak reduction per neighbourhood to the run report."""
    paired = align_runs(baseline, dispatched)
    peaks = peak_per_neighbourhood(paired, tolerance)
    daily = daily_peak_effect(paired, tolerance)
    moves = peak_moves(daily)
    footprint = dispatch_footprint(paired, tolerance)
    write_report_table(peaks, report_dir, "dispatch_peak_by_neighbourhood")
    write_report_table(daily, report_dir, "dispatch_peak_by_day")
    write_report_table(moves, report_dir, "dispatch_peak_moves")
    write_report_table(footprint, report_dir, "dispatch_footprint")
    moved_days = daily[daily["effect"] == "moved"].groupby("neighbourhood_id").size()
    summary = {
        "tolerance_kwh": tolerance,
        "peak_reduction_kwh": _by_neighbourhood(peaks, "reduction_kwh"),
        "peak_reduction_pct": _by_neighbourhood(peaks, "reduction_pct"),
        "days_peak_moved": {str(n): int(moved_days.get(n, 0)) for n in peaks["neighbourhood_id"]},
        "no_difference": footprint.loc[footprint["no_difference"], "neighbourhood_id"].astype(str).tolist(),
        "unmatched_half_hours": unmatched_half_hours(baseline, dispatched),
    }
    target = run_report or Path(report_dir) / "run_report.json"
    update_run_report(target, "dispatch_peak_effect", summary, data_period(paired))
    return {"peaks": peaks, "daily": daily, "moves": moves, "footprint": footprint, "summary": summary}
