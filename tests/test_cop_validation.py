"""Heat-pump COP curve validation against the observed temperature response (DRG-220)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.cop_validation import (
    add_support,
    assign_bands,
    band_labels,
    configured_heat_pump,
    expected_kw,
    implied_cop,
    least_supported_band,
    observed_vs_curve,
    write_cop_report,
)
from drg.simulation.electrification import HeatPumpConfig

CONFIGURED = HeatPumpConfig()  # no COP curve: draw is not adjusted for temperature
TRUE_CURVE = HeatPumpConfig(cop_curve=((-10.0, 2.0), (20.0, 2.0)))  # a unit that really runs at COP 2


def _observed(days: int = 40) -> pd.DataFrame:
    """Forty days: two cold days at -3 C, the rest cycling through 5 to 14 C, load from the COP 2 unit."""
    stamps = pd.date_range("2013-01-01", periods=days * 48, freq="30min")
    day = np.arange(len(stamps)) // 48
    temperature = np.where(day < 2, -3.0, 5.0 + (day % 10))
    frame = pd.DataFrame({"timestamp": stamps, "temperature_c": temperature})
    frame["hp_kw"] = expected_kw(frame, TRUE_CURVE)
    return frame
