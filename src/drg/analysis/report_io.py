"""Helpers shared by the analyst tasks: the date of the data and run-report sections.

Every analyst table is written with the period of data it was computed from, so a
reader of ``run_report.json`` can tell which extract a number belongs to.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


def data_period(frame: pd.DataFrame, timestamp_col: str = "timestamp") -> dict[str, str]:
    """First and last calendar date present in ``frame``."""
    stamps = pd.to_datetime(frame[timestamp_col])
    if stamps.empty:
        raise ValueError("cannot date an empty table")
    return {"start": stamps.min().date().isoformat(), "end": stamps.max().date().isoformat()}
