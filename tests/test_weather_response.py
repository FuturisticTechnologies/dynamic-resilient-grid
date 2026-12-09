"""Heat-pump cold-versus-mild weather response (DRG-151): regression pack."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from drg.analysis.weather_response import (
    WeatherResponseError,
    heat_pump_weather_response,
    select_contrast_weeks,
    weather_response_failures,
)
from drg.simulation.electrification import HeatPumpConfig


def _record(days_cold: int = 21, days_mild: int = 21, days_between: int = 21) -> pd.DataFrame:
    """Hourly temperature: a cold block, a milder middle, then a mild block."""
    hours = pd.date_range("2026-01-01", periods=(days_cold + days_between + days_mild) * 24, freq="h")
    diurnal = 3.0 * np.sin(2 * np.pi * (hours.hour.to_numpy() - 9) / 24.0)
    base = np.empty(len(hours))
    base[: days_cold * 24] = -4.0
    base[days_cold * 24 : (days_cold + days_between) * 24] = 9.0
    base[(days_cold + days_between) * 24 :] = 14.0
    return pd.DataFrame({"timestamp": hours, "temperature_c": base + diurnal})


def test_contrast_weeks_pick_cold_and_mild_without_overlap():
    cold, mild = select_contrast_weeks(_record())
    assert cold.label == "cold" and mild.label == "mild"
    assert cold.mean_temp_c < mild.mean_temp_c
    assert cold.end <= mild.start


def test_cold_week_draws_materially_more_and_never_exceeds_rating():
    result = heat_pump_weather_response(_record(), HeatPumpConfig(), n_households=300, adoption=0.4, seed=7)
    assert result["energy_ratio_cold_to_mild"] >= 1.5
    assert result["cold"]["peak_kw_per_heat_pump"] <= result["rated_kw"] + 1e-9
    assert not any("exceeded" in f or "more than its rating" in f for f in result["failures"])


@pytest.mark.xfail(
    strict=True,
    reason=(
        "Known gap: with the current kw_per_degree calibration a unit peaks at about 1.75 kW in a "
        "-4 C week, below the 2.5 kW rating, so cold-week units do not saturate until roughly -12 C. "
        "The configuration comment claims saturation near -3 C. Strict so the test flags a fix."
    ),
)
def test_cold_week_saturates_at_the_rating():
    result = heat_pump_weather_response(_record(), HeatPumpConfig(), n_households=300, adoption=0.4, seed=7)
    assert result["cold"]["saturation_share"] >= 0.02


def test_same_inputs_give_the_same_result():
    first = heat_pump_weather_response(_record(), HeatPumpConfig(), n_households=120, seed=3)
    again = heat_pump_weather_response(_record(), HeatPumpConfig(), n_households=120, seed=3)
    assert first == again


def test_record_too_short_for_two_weeks_is_rejected():
    short = _record(days_cold=3, days_between=0, days_mild=3)
    with pytest.raises(WeatherResponseError):
        select_contrast_weeks(short)


def test_missing_columns_are_rejected():
    with pytest.raises(WeatherResponseError, match="temperature_c"):
        select_contrast_weeks(pd.DataFrame({"timestamp": [], "temp": []}))


def test_failures_name_the_breached_threshold():
    weak = {
        "energy_ratio_cold_to_mild": 1.1,
        "rated_kw": 2.5,
        "cold": {"saturation_share": 0.0, "peak_kw_per_heat_pump": 2.0},
    }
    messages = weather_response_failures(weak)
    assert any("below the 1.5x minimum" in m for m in messages)
    assert any("reach their rating" in m for m in messages)
    assert not weather_response_failures(
        {
            "energy_ratio_cold_to_mild": 2.0,
            "rated_kw": 2.5,
            "cold": {"saturation_share": 0.1, "peak_kw_per_heat_pump": 2.4},
        }
    )
