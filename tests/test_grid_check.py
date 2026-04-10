"""Scenario grid coverage and monotonicity check (DRG-227)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.grid_check import (
    coverage_check,
    expected_points,
    explain_violation,
    levels_from_config,
    monotonic_violations,
    monotonicity_table,
    point_causes,
    unexpected_points,
    write_grid_report,
)

EV_LEVELS, HP_LEVELS = [0.0, 0.2, 0.4], [0.0, 0.3]


def _grid(drop: tuple[float, float] | None = None, changes: dict[str, float] | None = None) -> pd.DataFrame:
    """Peak amplification and stress frequency both rise with EV and heat-pump adoption.

    ``drop`` removes one point; ``changes`` sets a metric at a point, keyed like ``"peak_0.4_0.0"``.
    """
    rows = []
    for ev in EV_LEVELS:
        for hp in HP_LEVELS:
            if drop is not None and np.isclose([ev, hp], drop).all():
                continue
            rows.append(
                {
                    "ev_adoption": ev,
                    "hp_adoption": hp,
                    "peak_amplification_pct": 50 * ev + 80 * hp,
                    "stress_frequency_pct": 5 + 20 * ev + 30 * hp,
                    "monte_carlo_runs": 1,
                }
            )
    grid = pd.DataFrame(rows)
    for name, value in (changes or {}).items():
        metric, ev, hp = name.split("_")[0], float(name.split("_")[1]), float(name.split("_")[2])
        column = {"peak": "peak_amplification_pct", "stress": "stress_frequency_pct"}[metric]
        grid.loc[np.isclose(grid["ev_adoption"], ev) & np.isclose(grid["hp_adoption"], hp), column] = value
    return grid
