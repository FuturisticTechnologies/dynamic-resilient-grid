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
