"""Forecast error by temperature band (DRG-229)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.forecast_by_temperature import (
    alert_reliability,
    attach_temperature,
    champion_model,
    cold_snap_bias,
    cold_snap_mask,
    error_table,
    least_reliable_bands,
    load_thresholds,
    temperature_band,
    write_forecast_report,
)

THRESHOLDS = {"N01": 12.0}
# (daily mean temperature, forecast offset): freezing under-predicts, warm over-predicts
DAYS = [(-3.0, -3.0), (3.0, -1.0), (7.0, 0.0), (12.0, 0.0), (18.0, 5.0)]


def _forecast() -> pd.DataFrame:
    """Twenty days, four per band. Actual alternates between 14 (stress) and 8; the forecast adds the band offset."""
    stamps = pd.date_range("2013-01-07", periods=20 * 48, freq="30min")
    day = np.arange(len(stamps)) // 48
    slot = np.arange(len(stamps)) % 48
    actual = np.where(slot < 24, 14.0, 8.0)
    temperature = np.array([DAYS[d // 4][0] for d in day])
    offset = np.array([DAYS[d // 4][1] for d in day])
    return pd.DataFrame(
        {
            "timestamp": stamps,
            "neighbourhood_id": "N01",
            "actual": actual,
            "xgboost": actual + offset,
            "ridge": actual + 1.0,
            "temperature_c": temperature,
        }
    )
