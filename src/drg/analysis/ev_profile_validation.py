"""EV charging profile validation against published profiles (DRG-219).

The modelled profile is the mean charging power per EV for each half-hour of the
day, from the same household simulation the scenarios use. It is compared with a
published UK profile in three respects: the time of the daily peak, the size of
the peak and the energy charged per day. A difference above the agreed tolerance
is recorded together with the model setting that most likely explains it.

The published values are not bundled with the code. The analyst supplies the
profile with its source and edition (see ``docs/validation/ev_profile_validation.md``),
so every comparison names the reference it was made against.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.report_io import update_run_report, write_report_table
from drg.simulation.electrification import EVConfig, ev_daily_kwh, simulate_ev_load

HOURS_PER_PERIOD = 0.5
SLOTS = 48
# agreed tolerances: peak time in minutes, peak size and daily energy as a percentage of the published value
TOLERANCES = {"peak_time_minutes": 60.0, "peak_size_pct": 20.0, "daily_energy_pct": 15.0}
PUBLISHED_COLUMNS = ("half_hour", "kw_per_ev", "source")


def load_published_profile(source: str | Path | pd.DataFrame) -> pd.DataFrame:
    """A published profile: kW per EV for each half-hour 0-47, per day type, with its source."""
    frame = source.copy() if isinstance(source, pd.DataFrame) else pd.read_csv(source)
    missing = [c for c in PUBLISHED_COLUMNS if c not in frame.columns]
    if missing:
        raise ValueError(f"published profile is missing {missing}")
    if "day_type" not in frame.columns:
        frame["day_type"] = "weekday"
    for day_type, part in frame.groupby("day_type"):
        if sorted(part["half_hour"].tolist()) != list(range(SLOTS)):
            raise ValueError(f"published profile for {day_type} needs one row for each half-hour 0-47")
    if (frame["kw_per_ev"] < 0).any():
        raise ValueError("published profile has a negative power")
    if frame["source"].isna().any() or (frame["source"].astype(str).str.strip() == "").any():
        raise ValueError("every published row needs a source")
    return frame.sort_values(["day_type", "half_hour"]).reset_index(drop=True)


def modelled_profile(
    config: EVConfig | None = None,
    *,
    n_households: int = 400,
    adoption: float = 1.0,
    start: str = "2013-01-07",
    days: int = 28,
    seed: int = 42,
) -> pd.DataFrame:
    """Mean kW per EV for each half-hour of the day, split into weekday and weekend."""
    cfg = config or EVConfig()
    n_ev = int(round(n_households * adoption))
    if n_ev < 1:
        raise ValueError("the simulated fleet has no EVs; raise the household count or adoption")
    stamps = pd.date_range(start, periods=days * SLOTS, freq="30min")
    kwh = simulate_ev_load(stamps, n_households, adoption, cfg, seed=seed)
    frame = pd.DataFrame(
        {
            "half_hour": stamps.hour * 2 + stamps.minute // 30,
            "day_type": np.where(stamps.dayofweek >= 5, "weekend", "weekday"),
            "kw_per_ev": np.asarray(kwh) / HOURS_PER_PERIOD / n_ev,
        }
    )
    return frame.groupby(["day_type", "half_hour"], as_index=False)["kw_per_ev"].mean()


def profile_metrics(profile: pd.DataFrame) -> pd.DataFrame:
    """Peak slot, peak power and daily energy for each day type."""
    rows = []
    for day_type, part in profile.groupby("day_type"):
        part = part.sort_values("half_hour")
        power = part["kw_per_ev"].to_numpy(dtype=float)
        rows.append(
            {
                "day_type": day_type,
                "peak_slot": int(part["half_hour"].to_numpy()[power.argmax()]),
                "peak_kw": float(power.max()),
                "daily_kwh": float(power.sum() * HOURS_PER_PERIOD),
            }
        )
    return pd.DataFrame(rows)


def compare_profiles(
    modelled: pd.DataFrame, published: pd.DataFrame, tolerances: dict[str, float] | None = None
) -> pd.DataFrame:
    """One row per day type and metric with the difference and whether it is within tolerance."""
    limits = {**TOLERANCES, **(tolerances or {})}
    both = profile_metrics(modelled).merge(
        profile_metrics(published), on="day_type", suffixes=("_model", "_pub")
    )
    if both.empty:
        raise ValueError("the modelled and published profiles share no day type")
    rows = []
    for row in both.itertuples(index=False):
        model_minutes, pub_minutes = row.peak_slot_model * 30.0, row.peak_slot_pub * 30.0
        # shortest way round the clock, so 23:30 against 00:30 is one hour and not 23
        clock_difference = (model_minutes - pub_minutes + 720.0) % 1440.0 - 720.0
        measures = {
            "peak_time_minutes": (model_minutes, pub_minutes, clock_difference),
            "peak_size_pct": (
                row.peak_kw_model,
                row.peak_kw_pub,
                100.0 * (row.peak_kw_model / row.peak_kw_pub - 1.0),
            ),
            "daily_energy_pct": (
                row.daily_kwh_model,
                row.daily_kwh_pub,
                100.0 * (row.daily_kwh_model / row.daily_kwh_pub - 1.0),
            ),
        }
        for metric, (model_value, pub_value, difference) in measures.items():
            rows.append(
                {
                    "day_type": row.day_type,
                    "metric": metric,
                    "modelled": model_value,
                    "published": pub_value,
                    "difference": difference,
                    "tolerance": limits[metric],
                    "within_tolerance": abs(difference) <= limits[metric],
                }
            )
    return pd.DataFrame(rows)


def likely_cause(metric: str, difference: float, cfg: EVConfig) -> str:
    """The model setting that most plausibly explains a difference of this sign."""
    later = difference > 0
    if metric == "peak_time_minutes":
        side = "later" if later else "earlier"
        return (
            f"modelled plug-in is {side} than published: the weekday arrival mean of "
            f"{cfg.weekday_arrival_mean_h:g} h may be too {'late' if later else 'early'}"
        )
    if metric == "peak_size_pct":
        if later:
            return (
                f"modelled peak is higher: {cfg.charger_kw:g} kW chargers started on arrival bunch "
                "demand more than a published fleet with slower chargers or managed charging"
            )
        return (
            "modelled peak is lower: arrivals spread wider than the published fleet, or chargers are slower"
        )
    energy = (
        f"{ev_daily_kwh(cfg):.1f} kWh per EV per day from {cfg.annual_miles:g} miles a year "
        f"at {cfg.miles_per_kwh:g} miles per kWh"
    )
    side = "above" if later else "below"
    return f"session energy ({energy}) is {side} the energy the published profile implies"


def record_differences(comparison: pd.DataFrame, cfg: EVConfig | None = None) -> pd.DataFrame:
    """Rows outside tolerance, each with the likely cause."""
    cfg = cfg or EVConfig()
    outside = comparison[~comparison["within_tolerance"]].copy()
    outside["likely_cause"] = [
        likely_cause(m, d, cfg) for m, d in zip(outside["metric"], outside["difference"])
    ]
    return outside.reset_index(drop=True)


def write_ev_validation_report(
    published: pd.DataFrame,
    report_dir: str | Path,
    *,
    config: EVConfig | None = None,
    run_report: str | Path | None = None,
    tolerances: dict[str, float] | None = None,
    start: str = "2013-01-07",
    days: int = 28,
    **model_kwargs: Any,
) -> dict[str, Any]:
    """Model the profile, compare it with ``published`` and write the tables and run report section."""
    cfg = config or EVConfig()
    reference = load_published_profile(published)
    modelled = modelled_profile(cfg, start=start, days=days, **model_kwargs)
    comparison = compare_profiles(modelled, reference, tolerances)
    differences = record_differences(comparison, cfg)
    write_report_table(comparison, report_dir, "ev_profile_comparison")
    write_report_table(differences, report_dir, "ev_profile_differences")
    end = (pd.Timestamp(start) + pd.Timedelta(days=days - 1)).date().isoformat()
    summary = {
        "reference": sorted(reference["source"].astype(str).unique().tolist()),
        "tolerances": {**TOLERANCES, **(tolerances or {})},
        "differences_above_tolerance": len(differences),
        "causes": differences["likely_cause"].tolist(),
    }
    target = run_report or Path(report_dir) / "run_report.json"
    update_run_report(target, "ev_profile_validation", summary, {"start": start, "end": end})
    return {"modelled": modelled, "comparison": comparison, "differences": differences, "summary": summary}
