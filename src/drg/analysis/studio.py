"""Scenario studio: adoption controls that read the precomputed grid (DRG-152).

The studio does not simulate. Its sliders snap to the adoption levels the grid
was built on, so each change is a table lookup and returns in well under a
second. Each readout compares the chosen scenario with the baseline (no EVs, no
heat pumps) and shows the planning-range audit for that scenario beside it.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.parameter_audit import PlanningRange, audit_figures

READOUT_METRICS: tuple[str, ...] = (
    "peak_amplification_pct",
    "stress_frequency_pct",
    "stress_escalation_x",
    "mean_event_hours",
)
# metrics that must not fall when only EV adoption rises (heat pumps held fixed)
MONOTONE_METRICS: tuple[str, ...] = ("peak_amplification_pct", "stress_frequency_pct")
TOLERANCE = 1e-9


def adoption_levels(grid: pd.DataFrame, column: str) -> list[float]:
    """The levels a slider may snap to: the distinct values the grid holds."""
    return sorted(float(v) for v in grid[column].unique())


def snap_to_level(value: float, levels: list[float]) -> float:
    """The grid level nearest to ``value``; ties go to the lower level."""
    if not levels:
        raise ValueError("the grid has no adoption levels")
    return min(levels, key=lambda level: (abs(level - float(value)), level))


def _row(grid: pd.DataFrame, ev: float, hp: float) -> pd.Series:
    match = grid[np.isclose(grid["ev_adoption"], ev) & np.isclose(grid["hp_adoption"], hp)]
    if match.empty:
        raise ValueError(f"no grid scenario for EV {ev:.0%} and heat pumps {hp:.0%}")
    return match.iloc[0]


def studio_readout(
    grid: pd.DataFrame,
    ev: float,
    hp: float,
    ranges: Mapping[str, PlanningRange] | None = None,
) -> dict[str, Any]:
    """Results for one (EV, heat-pump) choice against the baseline, from the grid."""
    levels_ev = adoption_levels(grid, "ev_adoption")
    levels_hp = adoption_levels(grid, "hp_adoption")
    ev_s, hp_s = snap_to_level(ev, levels_ev), snap_to_level(hp, levels_hp)
    chosen = _row(grid, ev_s, hp_s)
    base = _row(grid, levels_ev[0], levels_hp[0])

    metrics: dict[str, dict[str, float]] = {}
    for name in READOUT_METRICS:
        value = float(chosen[name]) if name in chosen else float("nan")
        baseline = float(base[name]) if name in base else float("nan")
        metrics[name] = {"value": value, "baseline": baseline, "change": value - baseline}

    audit = audit_figures(chosen.to_dict(), dict(ranges or {}))
    return {
        "ev_adoption": ev_s,
        "hp_adoption": hp_s,
        "snapped": bool(not (np.isclose(ev_s, ev) and np.isclose(hp_s, hp))),
        "metrics": metrics,
        "audit": audit,
    }


def monotonic_violations(grid: pd.DataFrame) -> pd.DataFrame:
    """Pairs where raising EV adoption (heat pumps fixed) lowers a monotone metric."""
    rows = []
    for hp, sub in grid.groupby("hp_adoption"):
        ordered = sub.sort_values("ev_adoption").reset_index(drop=True)
        for metric in MONOTONE_METRICS:
            values = ordered[metric].to_numpy(dtype=float)
            for i in range(1, len(values)):
                if values[i] < values[i - 1] - TOLERANCE:
                    rows.append(
                        {
                            "hp_adoption": float(hp),
                            "metric": metric,
                            "ev_from": float(ordered.loc[i - 1, "ev_adoption"]),
                            "ev_to": float(ordered.loc[i, "ev_adoption"]),
                            "drop": float(values[i - 1] - values[i]),
                        }
                    )
    return pd.DataFrame(rows, columns=["hp_adoption", "metric", "ev_from", "ev_to", "drop"])
