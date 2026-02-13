"""Heat-pump COP curve validation against the observed temperature response (DRG-220).

The configured COP curve decides how much electricity a heat pump draws at each
outdoor temperature (``cop_reference / COP(temperature)``, see
``drg.simulation.household``). This module takes an observed series of outdoor
temperature and heat-pump electrical load per unit, works out the load the
configured curve would give at the same temperatures and times of day, and
reports the gap by temperature band.

Bands with few days of observations say little about the curve, so each band also
carries its support, and the least supported heating band is named.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.report_io import data_period, update_run_report, write_report_table
from drg.config import Config
from drg.simulation.electrification import HeatPumpConfig
from drg.simulation.household import cop_draw_factor, heat_pump_shape, heating_degrees

# outdoor temperature bands in degrees C, each closed on the left and open on the right
BAND_EDGES = (-10.0, -5.0, 0.0, 5.0, 10.0, 15.0, 20.0)
# a band needs at least this many distinct days of observations to count as supported
MIN_DAYS_SUPPORTED = 10
REQUIRED = ("timestamp", "temperature_c", "hp_kw")


def band_labels(edges: tuple[float, ...] = BAND_EDGES) -> list[str]:
    """Readable labels such as ``[-5, 0)`` for consecutive edges."""
    return [f"[{lo:g}, {hi:g})" for lo, hi in zip(edges[:-1], edges[1:])]


def assign_bands(temperature_c: np.ndarray, edges: tuple[float, ...] = BAND_EDGES) -> pd.Categorical:
    """Band label for each temperature; a value outside every band is missing."""
    return pd.cut(
        np.asarray(temperature_c, dtype=float), bins=list(edges), labels=band_labels(edges), right=False
    )


def expected_kw(frame: pd.DataFrame, cfg: HeatPumpConfig) -> np.ndarray:
    """Load per unit (kW) the configured settings give at each row's temperature and time of day."""
    stamps = pd.DatetimeIndex(pd.to_datetime(frame["timestamp"]))
    temperature = frame["temperature_c"].to_numpy(dtype=float)
    hours = (stamps.hour + stamps.minute / 60.0).to_numpy(dtype=float)
    degrees = heating_degrees(stamps, temperature, cfg.base_temperature_c)
    raw = (
        cfg.kw_per_degree
        * degrees
        * heat_pump_shape(hours, cfg)
        * cop_draw_factor(temperature, cfg, len(frame))
    )
    return np.clip(raw, 0.0, cfg.rated_kw) * float(cfg.diversity_factor)


def observed_vs_curve(
    observed: pd.DataFrame, cfg: HeatPumpConfig, edges: tuple[float, ...] = BAND_EDGES
) -> pd.DataFrame:
    """Observed and expected mean load per band, with the gap in kW and in percent of expected."""
    missing = [c for c in REQUIRED if c not in observed.columns]
    if missing:
        raise ValueError(f"observed series is missing {missing}")
    frame = observed.dropna(subset=["temperature_c", "hp_kw"]).copy()
    frame["timestamp"] = pd.to_datetime(frame["timestamp"])
    frame["expected_kw"] = expected_kw(frame, cfg)
    frame["band"] = assign_bands(frame["temperature_c"].to_numpy(), edges)
    frame["date"] = frame["timestamp"].dt.normalize()
    table = frame.groupby("band", observed=True).agg(
        n=("hp_kw", "size"),
        n_days=("date", "nunique"),
        mean_temp_c=("temperature_c", "mean"),
        observed_kw=("hp_kw", "mean"),
        expected_kw=("expected_kw", "mean"),
    )
    # every band stays in the table; one with no observations has zero days of support
    table.index = table.index.astype(str)
    table = table.reindex(band_labels(edges)).rename_axis("band")
    table[["n", "n_days"]] = table[["n", "n_days"]].fillna(0).astype(int)
    table["lower_c"] = list(edges[:-1])
    table["upper_c"] = list(edges[1:])
    table = table.reset_index()
    table["gap_kw"] = table["observed_kw"] - table["expected_kw"]
    table["gap_pct"] = 100.0 * table["gap_kw"] / table["expected_kw"].where(table["expected_kw"] > 0)
    return table


def implied_cop(table: pd.DataFrame, cfg: HeatPumpConfig) -> pd.DataFrame:
    """Add the configured COP at each band's mean temperature and the COP the observed load implies.

    Draw scales with ``1 / COP``, so a band that draws more than expected has a lower
    implied COP. The value is only meaningful where the unit is not at its rating.
    """
    temps, cops = zip(*cfg.cop_curve) if cfg.cop_curve else ((-60.0, 60.0), (cfg.cop_reference,) * 2)
    curve = np.interp(table["mean_temp_c"].to_numpy(dtype=float), temps, cops)
    usable = (table["observed_kw"] > 0) & (table["expected_kw"] > 0)
    implied = curve * table["expected_kw"] / table["observed_kw"].where(usable)
    return table.assign(curve_cop=curve, implied_cop=implied.where(usable))


def add_support(
    table: pd.DataFrame, cfg: HeatPumpConfig, minimum_days: int = MIN_DAYS_SUPPORTED
) -> pd.DataFrame:
    """Mark heating bands (centred below the heating base temperature) and whether each is supported."""
    return table.assign(
        heating_band=(table["lower_c"] + table["upper_c"]) / 2.0 < cfg.base_temperature_c,
        supported=table["n_days"] >= minimum_days,
    )


def least_supported_band(table: pd.DataFrame) -> dict[str, Any]:
    """The heating band with the fewest days of observations (a band with none comes first)."""
    heating = table[table["heating_band"]]
    if heating.empty:
        raise ValueError("the table has no heating band")
    worst = heating.sort_values(["n_days", "n"], kind="mergesort").iloc[0]
    return {
        "band": str(worst["band"]),
        "n_days": int(worst["n_days"]),
        "n": int(worst["n"]),
        "supported": bool(worst["supported"]),
    }


def configured_heat_pump(cfg: Config) -> HeatPumpConfig:
    """The heat-pump settings the scenarios use, including the COP curve from the equipment profile."""
    return HeatPumpConfig.from_config(cfg.electrification["heat_pump"])


def write_cop_report(
    observed: pd.DataFrame,
    cfg: HeatPumpConfig,
    report_dir: str | Path,
    *,
    run_report: str | Path | None = None,
    edges: tuple[float, ...] = BAND_EDGES,
    minimum_days: int = MIN_DAYS_SUPPORTED,
) -> dict[str, Any]:
    """Write the gap by temperature band and add the findings to ``run_report.json``."""
    table = add_support(implied_cop(observed_vs_curve(observed, cfg, edges), cfg), cfg, minimum_days)
    write_report_table(table.round(4), report_dir, "cop_validation_by_band")
    heating = table[table["heating_band"]]
    summary = {
        "gap_pct_by_band": {
            b: None if pd.isna(g) else round(float(g), 2) for b, g in zip(table["band"], table["gap_pct"])
        },
        "least_supported_band": least_supported_band(table),
        "unsupported_heating_bands": heating.loc[~heating["supported"], "band"].tolist(),
        "minimum_days": minimum_days,
    }
    target = run_report or Path(report_dir) / "run_report.json"
    update_run_report(target, "cop_validation", summary, data_period(observed))
    return {"table": table, "summary": summary}
