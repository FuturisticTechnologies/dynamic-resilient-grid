"""Assumptions register: every key parameter with its value, unit, source and date (DRG-160).

Values are read from the loaded configuration, not typed in, so the register
cannot drift from what the model uses. A row is ``sourced`` only when it has a
source and the date of that source. Anything else is ``OPEN``. A reviewer can
see at a glance which assumptions still need a citation.

The sensitivity column links each parameter to the one-at-a-time sweep range in
``analysis.sensitivity`` when that parameter is swept, so the register shows
which assumptions the results were tested against.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from drg.analysis.sensitivity import DEFAULT_ASSUMPTION_RANGES

SOURCED, OPEN = "sourced", "OPEN"


@dataclass(frozen=True)
class Parameter:
    path: str  # dotted path in the loaded configuration
    unit: str
    description: str
    source: str = ""
    source_date: str = ""


PARAMETERS: tuple[Parameter, ...] = (
    Parameter("electrification.ev.charger_kw", "kW", "home charger rating"),
    Parameter("electrification.ev.window_start_hour", "hour of day", "plug-in window start"),
    Parameter("electrification.ev.window_end_hour", "hour of day", "plug-in window end"),
    Parameter("electrification.ev.weekday_charge_probability", "share of days", "plug-in chance, weekday"),
    Parameter("electrification.ev.weekend_charge_probability", "share of days", "plug-in chance, weekend"),
    Parameter("electrification.ev.weekday_arrival_mean_h", "hour of day", "weekday arrival mean"),
    Parameter("electrification.ev.weekday_arrival_sd_h", "hours", "weekday arrival spread"),
    Parameter("electrification.ev.weekend_arrival_mean_h", "hour of day", "weekend arrival mean"),
    Parameter("electrification.ev.weekend_arrival_sd_h", "hours", "weekend arrival spread"),
    Parameter("electrification.ev.annual_miles", "miles per year", "annual mileage per car"),
    Parameter("electrification.ev.miles_per_kwh", "miles per kWh", "vehicle efficiency"),
    Parameter("electrification.ev.session_energy_cv", "ratio", "spread of session energy"),
    Parameter("electrification.ev.battery_kwh", "kWh", "battery capacity cap per session"),
    Parameter("electrification.ev.diversity_factor", "ratio", "linear aggregate calibration"),
    Parameter("electrification.heat_pump.rated_kw", "kW", "electrical input at design condition"),
    Parameter("electrification.heat_pump.base_temperature_c", "deg C", "heating degree base"),
    Parameter(
        "electrification.heat_pump.kw_per_degree", "kW per degree", "electrical draw per heating degree"
    ),
    Parameter("electrification.heat_pump.cop_reference", "COP", "COP the draw calibration assumes"),
    Parameter("electrification.heat_pump.diversity_factor", "ratio", "per-household energy calibration"),
    Parameter("electrification.monte_carlo_runs", "runs", "scenario distribution runs"),
    Parameter("electrification.distribution.arrival_shift_sd_h", "hours", "per-run plug-in shift spread"),
    Parameter("electrification.distribution.session_scale_sd", "ratio", "per-run session scale spread"),
    Parameter("electrification.distribution.hp_rated_scale_sd", "ratio", "per-run heat-pump size spread"),
    Parameter("stress.primary_percentile", "percentile", "stress threshold percentile"),
    Parameter("stress.sensitivity_sigma", "SD", "sensitivity threshold (mean + k SD)"),
    Parameter("stress.min_event_periods", "half-hours", "minimum run to count as an event"),
    Parameter("stress.severity.elevated_ratio", "ratio of threshold", "start of elevated band"),
    Parameter(
        "electrification.planning_ranges.ev_admd_kw.lower",
        "kW",
        "planning range lower bound, EV ADMD",
        "ENA ADMD planning assumptions for domestic EV charging (confirm current edition)",
    ),
    Parameter(
        "electrification.planning_ranges.ev_admd_kw.upper",
        "kW",
        "planning range upper bound, EV ADMD",
        "ENA ADMD planning assumptions for domestic EV charging (confirm current edition)",
    ),
    Parameter(
        "electrification.planning_ranges.heat_pump_admd_kw.lower",
        "kW",
        "planning range lower bound, heat-pump ADMD",
        "ENA ADMD planning assumptions for domestic heat pumps (confirm current edition)",
    ),
    Parameter(
        "electrification.planning_ranges.heat_pump_admd_kw.upper",
        "kW",
        "planning range upper bound, heat-pump ADMD",
        "ENA ADMD planning assumptions for domestic heat pumps (confirm current edition)",
    ),
    Parameter(
        "electrification.planning_ranges.ev_kwh_per_car_per_day.lower",
        "kWh per day",
        "planning range lower bound, energy per car",
        "DfT road traffic statistics: average UK car mileage at typical efficiency (confirm latest release)",
    ),
    Parameter(
        "electrification.planning_ranges.ev_kwh_per_car_per_day.upper",
        "kWh per day",
        "planning range upper bound, energy per car",
        "DfT road traffic statistics: average UK car mileage at typical efficiency (confirm latest release)",
    ),
)


def _value(cfg: Any, path: str) -> Any:
    return cfg.get(path)


def _sensitivity_link(path: str) -> str:
    key = path.replace("electrification.", "", 1)
    if key in DEFAULT_ASSUMPTION_RANGES:
        low, high = DEFAULT_ASSUMPTION_RANGES[key]
        return f"swept {low:g} to {high:g}"
    return "not swept"


def build_register(cfg: Any) -> pd.DataFrame:
    """One row per parameter, read from the loaded configuration."""
    rows = []
    for param in PARAMETERS:
        value = _value(cfg, param.path)
        if value is None:
            raise KeyError(f"assumption {param.path} is not in the configuration")
        status = SOURCED if param.source and param.source_date else OPEN
        rows.append(
            {
                "parameter": param.path,
                "value": value,
                "unit": param.unit,
                "description": param.description,
                "source": param.source or "none recorded",
                "source_date": param.source_date or "",
                "status": status,
                "sensitivity": _sensitivity_link(param.path),
            }
        )
    return pd.DataFrame(rows)


def write_register(register: pd.DataFrame, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    register.to_csv(path, index=False)
    return path


def open_items(register: pd.DataFrame) -> pd.DataFrame:
    return register[register["status"] == OPEN]
