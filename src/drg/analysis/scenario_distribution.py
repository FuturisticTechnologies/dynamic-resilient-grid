"""Scenario results across seeded Monte-Carlo runs (DRG-148).

One draw of household adoption says little about how sensitive a scenario is to
the way cars are used and how heat pumps are sized. Each run here perturbs three
inputs, all drawn from the run's own recorded seed:

* **plug-in time** -- a shift applied to the weekday and weekend arrival means;
* **session length** -- a multiplicative factor on annual mileage, which scales
  the energy of every charging session;
* **heat-pump sizing** -- a multiplicative factor on the rated input power.

The run seeds themselves come from one master seed, so the whole distribution
is reproducible from that single number.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

# Defaults used when the configuration does not set a value.
DEFAULT_DISTRIBUTION: dict[str, float | int] = {
    "n_runs": 30,
    "arrival_shift_sd_h": 0.5,
    "session_scale_sd": 0.15,
    "hp_rated_scale_sd": 0.10,
}
# Multipliers are clipped so an extreme draw cannot describe an impossible
# household (no car that charges at half its mileage, or a 50 % larger pump).
SCALE_BOUNDS: tuple[float, float] = (0.5, 1.5)


@dataclass(frozen=True)
class RunInputs:
    """The per-run draws, with the seed that produced them."""

    run: int
    seed: int
    arrival_shift_h: float
    session_scale: float
    hp_rated_scale: float


def distribution_settings(section: dict | None = None) -> dict[str, float | int]:
    """Merge a configuration section over :data:`DEFAULT_DISTRIBUTION`."""
    settings = dict(DEFAULT_DISTRIBUTION)
    for key, value in (section or {}).items():
        if key not in settings:
            raise ValueError(f"unknown distribution setting {key!r}")
        settings[key] = value
    if int(settings["n_runs"]) < 1:
        raise ValueError("distribution n_runs must be at least 1")
    return settings


def draw_run_inputs(
    master_seed: int,
    n_runs: int,
    *,
    arrival_shift_sd_h: float = DEFAULT_DISTRIBUTION["arrival_shift_sd_h"],
    session_scale_sd: float = DEFAULT_DISTRIBUTION["session_scale_sd"],
    hp_rated_scale_sd: float = DEFAULT_DISTRIBUTION["hp_rated_scale_sd"],
) -> list[RunInputs]:
    """Per-run seeds and perturbations, identical for the same master seed."""
    if n_runs < 1:
        raise ValueError("n_runs must be at least 1")
    seeds = np.random.default_rng(master_seed).integers(0, 2**31 - 1, size=n_runs)
    low, high = SCALE_BOUNDS
    runs: list[RunInputs] = []
    for i, seed in enumerate(seeds):
        draw = np.random.default_rng(int(seed))
        runs.append(
            RunInputs(
                run=i,
                seed=int(seed),
                arrival_shift_h=float(draw.normal(0.0, arrival_shift_sd_h)),
                session_scale=float(np.clip(draw.normal(1.0, session_scale_sd), low, high)),
                hp_rated_scale=float(np.clip(draw.normal(1.0, hp_rated_scale_sd), low, high)),
            )
        )
    return runs


def run_configs(ev_config, hp_config, inputs: RunInputs):
    """EV and heat-pump configs with one run's perturbations applied."""
    ev = replace(
        ev_config,
        weekday_arrival_mean_h=ev_config.weekday_arrival_mean_h + inputs.arrival_shift_h,
        weekend_arrival_mean_h=ev_config.weekend_arrival_mean_h + inputs.arrival_shift_h,
        annual_miles=ev_config.annual_miles * inputs.session_scale,
    )
    hp = replace(hp_config, rated_kw=hp_config.rated_kw * inputs.hp_rated_scale)
    return ev, hp


def run_scenario_distribution(
    base,
    thresholds,
    scenario,
    *,
    master_seed: int,
    n_runs: int = int(DEFAULT_DISTRIBUTION["n_runs"]),
    value_col: str = "demand_kwh",
    ev_config=None,
    hp_config=None,
    min_event_periods: int = 2,
    arrival_shift_sd_h: float = DEFAULT_DISTRIBUTION["arrival_shift_sd_h"],
    session_scale_sd: float = DEFAULT_DISTRIBUTION["session_scale_sd"],
    hp_rated_scale_sd: float = DEFAULT_DISTRIBUTION["hp_rated_scale_sd"],
) -> pd.DataFrame:
    """Run one scenario ``n_runs`` times and return one row per run.

    Each row carries the run's seed and drawn inputs, the peak amplification
    and the stress frequency measured against the base thresholds.
    """
    from drg.analysis.sensitivity import _scenario_metrics
    from drg.simulation.electrification import EVConfig, HeatPumpConfig, apply_scenario

    ev_base = ev_config or EVConfig()
    hp_base = hp_config or HeatPumpConfig()
    inputs = draw_run_inputs(
        master_seed,
        n_runs,
        arrival_shift_sd_h=arrival_shift_sd_h,
        session_scale_sd=session_scale_sd,
        hp_rated_scale_sd=hp_rated_scale_sd,
    )
    rows: list[dict] = []
    for item in inputs:
        ev_cfg, hp_cfg = run_configs(ev_base, hp_base, item)
        result = apply_scenario(
            base,
            ev_adoption=scenario.ev_adoption,
            hp_adoption=scenario.hp_adoption,
            value_col=value_col,
            ev_config=ev_cfg,
            hp_config=hp_cfg,
            seed=item.seed,
            runs=1,
            check_diversity=False,
        )
        metrics = _scenario_metrics(result.frame, thresholds, min_event_periods)
        rows.append(
            {
                "scenario": scenario.name,
                "run": item.run,
                "seed": item.seed,
                "arrival_shift_h": item.arrival_shift_h,
                "session_scale": item.session_scale,
                "hp_rated_scale": item.hp_rated_scale,
                "peak_amplification_pct": float(result.summary["peak_amplification_pct"]),
                "stress_frequency_pct": metrics["stress_frequency_pct"],
            }
        )
    return pd.DataFrame(rows)


# ===========================================================================
# summary
# ===========================================================================
DISTRIBUTION_METRICS: tuple[str, ...] = ("peak_amplification_pct", "stress_frequency_pct")


def summarise_distribution(
    runs: pd.DataFrame,
    metrics: tuple[str, ...] = DISTRIBUTION_METRICS,
) -> pd.DataFrame:
    """Median and 5th-95th percentile of each metric, per scenario."""
    rows: list[dict] = []
    for scenario, sub in runs.groupby("scenario", sort=False):
        for metric in metrics:
            values = sub[metric].dropna()
            rows.append(
                {
                    "scenario": scenario,
                    "metric": metric,
                    "n_runs": int(values.size),
                    "median": float(values.median()) if values.size else float("nan"),
                    "p5": float(values.quantile(0.05)) if values.size else float("nan"),
                    "p95": float(values.quantile(0.95)) if values.size else float("nan"),
                }
            )
    return pd.DataFrame(rows)


def run_scenario_distributions(
    base,
    thresholds,
    scenarios,
    *,
    master_seed: int,
    n_runs: int = int(DEFAULT_DISTRIBUTION["n_runs"]),
    **kwargs,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Every scenario across the same run seeds, returning ``(runs, summary)``.

    Sharing the seeds across scenarios means each scenario sees the same draws,
    so differences between rows reflect adoption, not sampling noise.
    """
    if not scenarios:
        raise ValueError("no scenarios to run")
    runs = pd.concat(
        [
            run_scenario_distribution(base, thresholds, sc, master_seed=master_seed, n_runs=n_runs, **kwargs)
            for sc in scenarios
        ],
        ignore_index=True,
    )
    return runs, summarise_distribution(runs)


def write_distribution(runs: pd.DataFrame, summary: pd.DataFrame, out_dir) -> dict[str, str]:
    """Write the per-run table and the summary; each run row keeps its seed."""
    from pathlib import Path

    folder = Path(out_dir)
    folder.mkdir(parents=True, exist_ok=True)
    paths = {
        "runs": folder / "scenario_distribution_runs.csv",
        "summary": folder / "scenario_distribution_summary.csv",
    }
    runs.to_csv(paths["runs"], index=False)
    summary.to_csv(paths["summary"], index=False)
    return {name: str(path) for name, path in paths.items()}
