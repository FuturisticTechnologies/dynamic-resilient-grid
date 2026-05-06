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


def unit_from_name(column: str) -> str | None:
    """``kwh``, ``kw`` or None, from a trailing ``_kwh`` or ``_kw`` in the column name."""
    lowered = column.lower()
    if lowered.endswith("_kwh") or lowered == "kwh":
        return "kwh"
    if lowered.endswith("_kw") or lowered == "kw":
        return "kw"
    return None
