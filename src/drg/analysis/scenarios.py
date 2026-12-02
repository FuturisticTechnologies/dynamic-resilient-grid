"""Named electrification scenarios from base to high adoption (DRG-81).

The sensitivity grid evaluates every (EV, heat pump) combination, which is the
right tool for elasticity curves but the wrong shape for a planner reading a
report. This module pairs the configured adoption levels into a short ladder of
named scenarios - base, low, medium, high-medium and high - so the published
table has one row per scenario.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from drg.analysis.sensitivity import _scenario_metrics
from drg.simulation.electrification import EVConfig, HeatPumpConfig, apply_scenario
from drg.stress.detection import StressThresholds
from drg.utils.logging_utils import get_logger

log = get_logger(__name__)

DEFAULT_SCENARIO_NAMES: tuple[str, ...] = ("base", "low", "medium", "high_medium", "high")


@dataclass(frozen=True)
class ScenarioDefinition:
    """One rung of the adoption ladder."""

    name: str
    ev_adoption: float
    hp_adoption: float

    @property
    def label(self) -> str:
        return f"EV{round(self.ev_adoption * 100)}_HP{round(self.hp_adoption * 100)}"


def define_scenarios(
    ev_levels: list[float],
    hp_levels: list[float],
    names: list[str] | tuple[str, ...] | None = None,
) -> list[ScenarioDefinition]:
    """Pair EV and heat-pump adoption levels into an ordered scenario ladder.

    Both level lists are sorted ascending and zipped, so the first scenario is
    the lowest adoption of both technologies and the last is the highest. The
    lists must be the same length, and ``names`` (when given) must match it.
    """
    ev_sorted = sorted(float(v) for v in ev_levels)
    hp_sorted = sorted(float(v) for v in hp_levels)
    if len(ev_sorted) != len(hp_sorted):
        raise ValueError(
            f"EV and heat-pump adoption levels must pair up: got {len(ev_sorted)} and {len(hp_sorted)}"
        )
    if not ev_sorted:
        raise ValueError("at least one adoption level is required")

    if names is None:
        names = (
            DEFAULT_SCENARIO_NAMES
            if len(ev_sorted) == len(DEFAULT_SCENARIO_NAMES)
            else tuple(f"scenario_{i}" for i in range(len(ev_sorted)))
        )
    names = list(names)
    if len(names) != len(ev_sorted):
        raise ValueError(f"expected {len(ev_sorted)} scenario names, got {len(names)}")
    if len(set(names)) != len(names):
        raise ValueError("scenario names must be unique")

    return [ScenarioDefinition(n, ev, hp) for n, ev, hp in zip(names, ev_sorted, hp_sorted)]


# ===========================================================================
# sweep
# ===========================================================================
SWEEP_COLUMNS: tuple[str, ...] = (
    "scenario",
    "label",
    "ev_adoption",
    "hp_adoption",
    "electrified_peak_kwh",
    "peak_amplification_pct",
    "energy_growth_pct",
    "stress_frequency_pct",
    "mean_event_hours",
    "ev_admd_kw",
    "heat_pump_admd_kw",
)


def run_scenario_sweep(
    base: pd.DataFrame,
    thresholds: dict[str, StressThresholds],
    scenarios: list[ScenarioDefinition],
    *,
    value_col: str = "demand_kwh",
    ev_config: EVConfig | None = None,
    hp_config: HeatPumpConfig | None = None,
    min_event_periods: int = 2,
    seed: int = 42,
    runs: int = 1,
) -> pd.DataFrame:
    """Evaluate each named scenario and return one row per scenario.

    Peak amplification is measured against the first (lowest-adoption)
    scenario's peak rather than the raw base demand, so the base row always
    reads 0 % and every other row reads as "how much worse than base".
    Stress is detected against the *base* thresholds, as in the sensitivity
    grid, so frequency and duration rise with adoption.
    """
    if not scenarios:
        raise ValueError("no scenarios to sweep")

    rows: list[dict[str, Any]] = []
    for sc in scenarios:
        result = apply_scenario(
            base,
            ev_adoption=sc.ev_adoption,
            hp_adoption=sc.hp_adoption,
            value_col=value_col,
            ev_config=ev_config,
            hp_config=hp_config,
            seed=seed,
            runs=runs,
        )
        metrics = _scenario_metrics(result.frame, thresholds, min_event_periods)
        rows.append(
            {
                **result.summary,
                **metrics,
                "scenario": sc.name,
                "label": sc.label,
            }
        )

    table = pd.DataFrame(rows)
    ref_peak = float(table["electrified_peak_kwh"].iloc[0])
    table["peak_amplification_pct"] = (
        100.0 * (table["electrified_peak_kwh"] / ref_peak - 1.0) if ref_peak else 0.0
    )
    log.info(
        "scenario sweep: %s scenarios, high case peak +%.1f%%",
        len(table),
        float(table["peak_amplification_pct"].iloc[-1]),
    )
    ordered = [c for c in SWEEP_COLUMNS if c in table] + [c for c in table if c not in SWEEP_COLUMNS]
    return table[ordered].reset_index(drop=True)


# ===========================================================================
# reporting
# ===========================================================================
def format_scenario_summary(row: dict[str, Any] | pd.Series) -> str:
    """One planner-readable line per scenario, ADMD always included.

    ADMD is printed in every summary rather than in an appendix: it is the
    number a DNO planner checks against their own planning assumptions before
    trusting the rest of the table.
    """
    r = dict(row)
    return (
        f"{r['scenario']} ({r['label']}): "
        f"peak {r['peak_amplification_pct']:+.1f}%, "
        f"energy {r['energy_growth_pct']:+.1f}%, "
        f"stress {r['stress_frequency_pct']:.2f}% of half-hours, "
        f"mean event {r['mean_event_hours']:.1f} h, "
        f"ADMD {r['ev_admd_kw']:.2f} kW/EV, {r['heat_pump_admd_kw']:.2f} kW/heat pump"
    )


def sweep_report(table: pd.DataFrame) -> dict[str, Any]:
    """JSON-ready block for ``run_report.json`` so the published table regenerates."""
    records = table[[c for c in SWEEP_COLUMNS if c in table]].to_dict(orient="records")
    return {
        "scenarios": records,
        "summaries": [format_scenario_summary(r) for r in records],
        "n_scenarios": int(len(table)),
    }
