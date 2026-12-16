"""Helpers shared by the analyst tasks: the date of the data and run-report sections.

Every analyst table is written with the period of data it was computed from, so a
reader of ``run_report.json`` can tell which extract a number belongs to.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from drg.data.output_guard import guard_table


def data_period(frame: pd.DataFrame, timestamp_col: str = "timestamp") -> dict[str, str]:
    """First and last calendar date present in ``frame``."""
    stamps = pd.to_datetime(frame[timestamp_col])
    if stamps.empty:
        raise ValueError("cannot date an empty table")
    return {"start": stamps.min().date().isoformat(), "end": stamps.max().date().isoformat()}


def write_report_table(table: pd.DataFrame, report_dir: str | Path, name: str) -> Path:
    """Write ``table`` as ``<name>.csv`` under ``report_dir`` and return the path."""
    path = Path(report_dir) / f"{name}.csv"
    table = guard_table(table, path)
    path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(path, index=False)
    return path


def _plain(value: Any) -> Any:
    """JSON fallback for numpy scalars and timestamps."""
    if hasattr(value, "item"):
        return value.item()
    return str(value)


def update_run_report(
    report_path: str | Path, section: str, payload: dict[str, Any], period: dict[str, str]
) -> Path:
    """Add or replace ``section`` in the run report, stamped with the date of the data."""
    path = Path(report_path)
    report = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    report[section] = {"data_period": period, **payload}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, default=_plain), encoding="utf-8")
    return path
