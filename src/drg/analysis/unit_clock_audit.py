"""Unit and clock-change consistency audit (DRG-234).

Two mistakes can sit unseen in half-hourly energy data:

* **units**: kW (a rate) read as kWh (an amount) or the other way. For a half-hour the
  two differ by a factor of two, so the error is plausible and survives most checks;
* **time basis**: whether the timestamps are UTC, a fixed offset or the local clock. On the
  local clock the last Sunday of March has 46 half-hours and the last Sunday of October has
  50, and a model that assumes 48 shifts a day of data by an hour.

The audit lists each finding as ``ok``, ``warning`` or ``unclear`` with the evidence, and
does not change any data.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.report_io import data_period, update_run_report, write_report_table
from drg.data.uk_calendar import bst_bounds

OK = "ok"
WARNING = "warning"
UNCLEAR = "unclear"

HALF_HOUR_FACTOR = 2.0  # kW = kWh per half-hour x 2
FACTOR_TOLERANCE = 0.05
SHORT_DAY = 46
LONG_DAY = 50
NORMAL_DAY = 48
ENERGY_WORDS = ("demand", "load", "energy", "consumption")


def unit_from_name(column: str) -> str | None:
    """``kwh``, ``kw`` or None, from a trailing ``_kwh`` or ``_kw`` in the column name."""
    lowered = column.lower()
    if lowered.endswith("_kwh") or lowered == "kwh":
        return "kwh"
    if lowered.endswith("_kw") or lowered == "kw":
        return "kw"
    return None


def check_declared_units(frame: pd.DataFrame, declared: Mapping[str, str]) -> list[dict[str, str]]:
    """Each declared column must exist and agree with its name; energy-looking columns need a unit."""
    rows = []
    for column, unit in declared.items():
        if column not in frame.columns:
            rows.append(_finding("units", column, WARNING, f"declared as {unit} but not in the table"))
            continue
        named = unit_from_name(column)
        if named is None:
            rows.append(_finding("units", column, UNCLEAR, f"declared as {unit}, the name carries no unit"))
        elif named != unit.lower():
            rows.append(_finding("units", column, WARNING, f"declared as {unit}, the name says {named}"))
        else:
            rows.append(_finding("units", column, OK, f"{unit}"))
    for column in frame.columns:
        looks_like_energy = any(w in column.lower() for w in ENERGY_WORDS)
        if column not in declared and looks_like_energy and not column.lower().startswith(("n_", "num_")):
            rows.append(
                _finding("units", column, UNCLEAR, "looks like energy or power but has no declared unit")
            )
    return rows


def _finding(area: str, item: str, status: str, detail: str) -> dict[str, str]:
    return {"area": area, "item": item, "status": status, "detail": detail}


def check_kw_kwh_pair(frame: pd.DataFrame, kwh_column: str, kw_column: str) -> dict[str, str]:
    """For half-hourly data kW should be 2 x kWh. A ratio near 1 means the unit label is wrong somewhere."""
    both = frame[[kwh_column, kw_column]].dropna()
    both = both[both[kwh_column] > 0]
    if both.empty:
        return _finding("units", f"{kw_column} / {kwh_column}", UNCLEAR, "no positive rows to compare")
    ratio = float((both[kw_column] / both[kwh_column]).median())
    label = f"{kw_column} / {kwh_column}"
    if abs(ratio - HALF_HOUR_FACTOR) <= FACTOR_TOLERANCE * HALF_HOUR_FACTOR:
        return _finding("units", label, OK, f"median ratio {ratio:.3f}, expected {HALF_HOUR_FACTOR:g}")
    if abs(ratio - 1.0) <= FACTOR_TOLERANCE:
        return _finding(
            "units", label, WARNING, f"median ratio {ratio:.3f}: the two columns look the same unit"
        )
    return _finding("units", label, WARNING, f"median ratio {ratio:.3f}, expected {HALF_HOUR_FACTOR:g}")


def clock_change_days(years: list[int]) -> pd.DataFrame:
    """Date, direction and the number of half-hours a local clock day should have."""
    rows = []
    for year in sorted(set(years)):
        start, end = bst_bounds(year)
        rows.append({"date": start.normalize(), "change": "spring forward", "local_half_hours": SHORT_DAY})
        rows.append({"date": end.normalize(), "change": "fall back", "local_half_hours": LONG_DAY})
    return pd.DataFrame(rows)


def half_hours_per_day(timestamps: pd.Series) -> pd.DataFrame:
    """Rows and distinct timestamps for each calendar day."""
    stamps = pd.to_datetime(timestamps)
    if getattr(stamps.dt, "tz", None) is not None:
        stamps = stamps.dt.tz_localize(None)
    days = stamps.dt.normalize()
    return (
        pd.DataFrame({"date": days, "stamp": stamps})
        .groupby("date")
        .agg(n_rows=("stamp", "size"), n_distinct=("stamp", "nunique"))
        .reset_index()
    )


def time_basis(timestamps: pd.Series) -> dict[str, Any]:
    """Classify the timestamps as local clock, uniform 48 per day, or unclear.

    * local clock: spring day has 46 half-hours and the autumn day 50 (or 48 distinct with a
      repeated hour), so the data follows the wall clock;
    * uniform: every clock-change day has 48 half-hours, as in UTC or a fixed offset;
    * unclear: the change days are not in the data, or they have other counts.
    """
    counts = half_hours_per_day(timestamps).set_index("date")
    changes = clock_change_days(list(counts.index.year.unique()))
    changes = changes[changes["date"].isin(counts.index)]
    if changes.empty:
        return {"basis": UNCLEAR, "reason": "no clock-change day is in the data", "n_change_days": 0}
    observed = counts.loc[changes["date"], "n_rows"].to_numpy()
    expected = changes["local_half_hours"].to_numpy()
    if (observed == expected).all():
        return {
            "basis": "local clock",
            "reason": "46 and 50 half-hour days on the change dates",
            "n_change_days": len(changes),
        }
    if (observed == NORMAL_DAY).all():
        return {
            "basis": "uniform 48",
            "reason": "48 half-hours on every change date",
            "n_change_days": len(changes),
        }
    return {
        "basis": UNCLEAR,
        "reason": f"change day counts {observed.tolist()} fit neither basis",
        "n_change_days": len(changes),
    }


def clock_change_findings(timestamps: pd.Series) -> list[dict[str, str]]:
    """One finding per clock-change day in the data, against the count of the detected basis."""
    basis = time_basis(timestamps)
    counts = half_hours_per_day(timestamps).set_index("date")
    changes = clock_change_days(list(counts.index.year.unique()))
    rows = []
    for change in changes.itertuples():
        if change.date not in counts.index:
            continue
        n = int(counts.loc[change.date, "n_rows"])
        want = change.local_half_hours if basis["basis"] == "local clock" else NORMAL_DAY
        status = OK if n == want else WARNING
        rows.append(
            _finding(
                "clock change",
                f"{change.date.date()} ({change.change})",
                status,
                f"{n} half-hours, expected {want}",
            )
        )
    return rows


def duplicate_timestamps(timestamps: pd.Series, key: pd.Series | None = None) -> int:
    """Number of repeated timestamps, within each ``key`` (for example a neighbourhood) when given.

    On a naive local clock the repeated autumn hour shows as duplicates, and any join on the
    timestamp then multiplies those rows.
    """
    stamps = pd.to_datetime(timestamps)
    if key is None:
        return int(stamps.duplicated().sum())
    return int(pd.DataFrame({"key": key.to_numpy(), "stamp": stamps.to_numpy()}).duplicated().sum())


def check_interval(timestamps: pd.Series, expected_minutes: int = 30) -> dict[str, str]:
    """The most common step must be the expected half-hour, with the share of other steps reported."""
    ordered = pd.to_datetime(timestamps).drop_duplicates().sort_values()
    if len(ordered) < 3:
        return _finding("interval", "timestamp step", UNCLEAR, "too few timestamps")
    steps = ordered.diff().dropna().dt.total_seconds() / 60.0
    common = float(steps.mode().iloc[0])
    other = float((steps != common).mean())
    if common != expected_minutes:
        return _finding(
            "interval",
            "timestamp step",
            WARNING,
            f"most common step is {common:g} minutes, expected {expected_minutes}",
        )
    return _finding(
        "interval",
        "timestamp step",
        OK if other < 0.01 else WARNING,
        f"{expected_minutes} minutes, {other:.2%} of steps differ",
    )


def audit_units_and_clock(
    frame: pd.DataFrame,
    declared_units: Mapping[str, str],
    *,
    timestamp_col: str = "timestamp",
    pairs: tuple[tuple[str, str], ...] = (),
    key_col: str | None = "neighbourhood_id",
) -> pd.DataFrame:
    """All unit and clock findings for ``frame`` as one table."""
    rows = check_declared_units(frame, declared_units)
    rows += [check_kw_kwh_pair(frame, kwh, kw) for kwh, kw in pairs]
    stamps = frame[timestamp_col]
    basis = time_basis(stamps)
    status = OK if basis["basis"] != UNCLEAR else UNCLEAR
    rows.append(_finding("time basis", timestamp_col, status, f"{basis['basis']}: {basis['reason']}"))
    rows += clock_change_findings(stamps)
    key = frame[key_col] if key_col and key_col in frame.columns else None
    repeated = duplicate_timestamps(stamps, key)
    rows.append(
        _finding(
            "clock change", "repeated timestamps", OK if repeated == 0 else WARNING, f"{repeated} repeated"
        )
    )
    rows.append(check_interval(stamps))
    return pd.DataFrame(rows, columns=["area", "item", "status", "detail"])


def write_unit_clock_report(
    frame: pd.DataFrame,
    declared_units: Mapping[str, str],
    report_dir: str | Path,
    *,
    pairs: tuple[tuple[str, str], ...] = (),
    run_report: str | Path | None = None,
) -> dict[str, Any]:
    """Write ``unit_clock_audit.csv`` and a ``unit_clock_audit`` section with the time basis and the open items."""
    table = audit_units_and_clock(frame, declared_units, pairs=pairs)
    write_report_table(table, report_dir, "unit_clock_audit")
    summary = {
        "time_basis": time_basis(frame["timestamp"])["basis"],
        "n_ok": int((table["status"] == OK).sum()),
        "n_warning": int((table["status"] == WARNING).sum()),
        "n_unclear": int((table["status"] == UNCLEAR).sum()),
        "open_items": table.loc[table["status"] != OK, "item"].tolist(),
    }
    update_run_report(
        run_report or Path(report_dir) / "run_report.json", "unit_clock_audit", summary, data_period(frame)
    )
    return {"table": table, "summary": summary}
