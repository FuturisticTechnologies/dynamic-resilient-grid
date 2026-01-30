"""Smart-meter data completeness by neighbourhood and half-hour (DRG-216).

A half-hour is *complete* when every registered household in the neighbourhood
reported a reading. Anything else is a gap, and the gap is classed so the cause
is visible:

* ``partial``      -- some households reported, some did not;
* ``no_readings``  -- the row exists but no household reported;
* ``missing_row``  -- the half-hour is absent from the table altogether.

The share of complete half-hours is reported per neighbourhood, by calendar
month and by half-hour of the day. A neighbourhood below the agreed coverage
level is flagged. Every table is stamped with the dates of the data used.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.report_io import data_period, update_run_report, write_report_table

# agreed minimum share of complete half-hours for a neighbourhood to be called well covered
AGREED_COVERAGE = 0.95
REQUIRED = ("timestamp", "neighbourhood_id", "n_households_registered", "n_households_reporting")
STATUSES = ("complete", "partial", "no_readings", "missing_row")


def _require_columns(demand: pd.DataFrame) -> None:
    missing = [c for c in REQUIRED if c not in demand.columns]
    if missing:
        raise ValueError(f"demand table is missing {missing}")
