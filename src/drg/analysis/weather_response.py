"""Heat-pump response to a cold week versus a mild week (DRG-151).

The check takes the observed hourly outdoor temperature, picks the coldest and
mildest complete weeks in the record, and runs the same heat-pump households
through both. A healthy response has a cold-week load materially above the
mild-week load, and cold-week units running close to their rating for part of
the week. The result is written into the run report and asserted in tests.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from drg.simulation.electrification import HeatPumpConfig
from drg.simulation.household import heat_pump_household_profiles

HOURS_PER_PERIOD = 0.5
PERIODS_PER_WEEK = 7 * 48
MIN_HOURS_PER_DAY = 18  # a day counts only if at least this many hourly readings exist
# a unit "saturates" when its half-hour draw reaches this share of the rating
SATURATION_SHARE = 0.95
# acceptance thresholds: cold-week energy per heat pump over mild-week energy
MIN_ENERGY_RATIO = 1.5
MIN_SATURATION_SHARE = 0.02


@dataclass(frozen=True)
class WeekWindow:
    label: str
    start: pd.Timestamp
    mean_temp_c: float

    @property
    def end(self) -> pd.Timestamp:
        return self.start + pd.Timedelta(days=7)


class WeatherResponseError(ValueError):
    """The temperature record cannot support a cold-versus-mild comparison."""


def _hourly_temperature(temperature: pd.DataFrame) -> pd.Series:
    """Hourly outdoor temperature on a naive, sorted, de-duplicated index."""
    if not {"timestamp", "temperature_c"} <= set(temperature.columns):
        raise WeatherResponseError("temperature table needs 'timestamp' and 'temperature_c' columns")
    index = pd.DatetimeIndex(pd.to_datetime(temperature["timestamp"]))
    if index.tz is not None:
        index = index.tz_localize(None)
    series = pd.Series(temperature["temperature_c"].to_numpy(dtype=float), index=index)
    series = series[~series.index.duplicated()].sort_index().dropna()
    if series.empty:
        raise WeatherResponseError("temperature record has no usable readings")
    return series


def select_contrast_weeks(temperature: pd.DataFrame) -> tuple[WeekWindow, WeekWindow]:
    """The coldest and mildest seven-day windows made of complete days.

    A day is complete when it has enough hourly readings. Windows are chosen on
    their mean temperature; the two must not overlap.
    """
    series = _hourly_temperature(temperature)
    days = series.resample("1D")
    daily_mean = days.mean()[days.count() >= MIN_HOURS_PER_DAY]
    full = daily_mean.asfreq("1D")
    rolling = full.rolling(7, min_periods=7).mean().dropna()
    if rolling.empty:
        raise WeatherResponseError("need at least seven complete days to compare weeks")

    cold_end, mild_end = rolling.idxmin(), rolling.idxmax()
    cold = WeekWindow("cold", cold_end - pd.Timedelta(days=6), float(rolling.loc[cold_end]))
    mild = WeekWindow("mild", mild_end - pd.Timedelta(days=6), float(rolling.loc[mild_end]))
    if cold.start < mild.end and mild.start < cold.end:
        raise WeatherResponseError("the coldest and mildest weeks overlap; the record is too short")
    return cold, mild


def _temperature_at(hourly: pd.Series, timestamps: pd.DatetimeIndex) -> np.ndarray:
    """Interpolate the hourly series onto half-hourly timestamps."""
    combined = hourly.reindex(hourly.index.union(timestamps)).interpolate(limit_direction="both")
    return combined.reindex(timestamps).to_numpy(dtype=float)


def _week_metrics(
    week: WeekWindow,
    hourly: pd.Series,
    owners: np.ndarray,
    cfg: HeatPumpConfig,
    seed: int,
) -> dict[str, Any]:
    timestamps = pd.date_range(week.start, periods=PERIODS_PER_WEEK, freq="30min")
    temps = _temperature_at(hourly, timestamps)
    draws = heat_pump_household_profiles(timestamps, owners, temps, cfg, np.random.default_rng(seed))
    kw = draws / HOURS_PER_PERIOD
    n_hp = int(owners.sum())
    running = kw[kw > 0]
    saturated = running >= SATURATION_SHARE * cfg.rated_kw
    fleet_kw = kw.sum(axis=1)
    return {
        "label": week.label,
        "start": week.start.isoformat(),
        "end": week.end.isoformat(),
        "mean_temp_c": round(week.mean_temp_c, 2),
        "energy_kwh_per_heat_pump": round(float(draws.sum() / n_hp), 3),
        "peak_fleet_kw_per_heat_pump": round(float(fleet_kw.max() / n_hp), 3),
        "peak_kw_per_heat_pump": round(float(kw.max()), 3),
        "saturation_share": round(float(saturated.mean()) if running.size else 0.0, 4),
    }


def heat_pump_weather_response(
    temperature: pd.DataFrame,
    cfg: HeatPumpConfig,
    *,
    n_households: int = 500,
    adoption: float = 0.3,
    seed: int = 42,
) -> dict[str, Any]:
    """Run the same heat-pump households through the coldest and mildest weeks.

    The households are drawn once and reused for both weeks, so the difference
    comes from the weather and not from who owns a heat pump.
    """
    cold, mild = select_contrast_weeks(temperature)
    hourly = _hourly_temperature(temperature)
    owners = np.random.default_rng(seed).random(n_households) < adoption
    if not owners.any():
        raise WeatherResponseError("no heat-pump owners were drawn; raise the adoption or household count")
    weeks = {w.label: _week_metrics(w, hourly, owners, cfg, seed=seed + 1) for w in (cold, mild)}
    mild_energy = weeks["mild"]["energy_kwh_per_heat_pump"]
    ratio = weeks["cold"]["energy_kwh_per_heat_pump"] / mild_energy if mild_energy > 0 else float("inf")
    result = {
        "rated_kw": cfg.rated_kw,
        "n_heat_pumps": int(owners.sum()),
        "cold": weeks["cold"],
        "mild": weeks["mild"],
        "energy_ratio_cold_to_mild": round(float(ratio), 3),
    }
    result["failures"] = weather_response_failures(result)
    result["passed"] = not result["failures"]
    return result


def weather_response_failures(result: dict[str, Any]) -> list[str]:
    """Why a response fails the check; an empty list means it passes."""
    failures = []
    if result["energy_ratio_cold_to_mild"] < MIN_ENERGY_RATIO:
        failures.append(
            f"cold-week energy is {result['energy_ratio_cold_to_mild']:.2f}x mild-week, "
            f"below the {MIN_ENERGY_RATIO:g}x minimum"
        )
    cold = result["cold"]
    if cold["saturation_share"] < MIN_SATURATION_SHARE:
        failures.append(
            f"cold-week units reach their rating in only {cold['saturation_share']:.1%} of running "
            f"half-hours (minimum {MIN_SATURATION_SHARE:.0%})"
        )
    if cold["peak_kw_per_heat_pump"] > result["rated_kw"] + 1e-9:
        failures.append("a unit drew more than its rating")
    return failures
