"""Scenario grid coverage and monotonicity check (DRG-227).

The sensitivity grid holds one precomputed result for every pair of EV and heat-pump
adoption levels. Two properties are checked:

* **coverage** -- every pair of configured levels has exactly one row with its metrics filled in;
* **monotonicity** -- with one adoption held fixed, peak amplification and stress frequency
  never fall as the other adoption rises.

Each missing or non-monotonic point is listed with its likely cause. A fall no larger than
the run-to-run noise of the metric is kept in the list but marked as within noise, so it can
be told from a real fall.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.report_io import update_run_report, write_report_table
from drg.config import Config

EV, HP = "ev_adoption", "hp_adoption"
METRICS = ("peak_amplification_pct", "stress_frequency_pct")
TOLERANCE = 1e-9  # a fall smaller than this is rounding, not a fall
# run-to-run noise of each metric; a fall up to this size is marked as within noise
NOISE = {"peak_amplification_pct": 0.5, "stress_frequency_pct": 0.25}


def expected_points(ev_levels: list[float], hp_levels: list[float]) -> pd.DataFrame:
    """Every pair of the configured EV and heat-pump levels."""
    pairs = [(float(e), float(h)) for e in ev_levels for h in hp_levels]
    return pd.DataFrame(pairs, columns=[EV, HP])


def coverage_check(
    grid: pd.DataFrame, ev_levels: list[float], hp_levels: list[float], metrics: tuple[str, ...] = METRICS
) -> pd.DataFrame:
    """One row per expected point with its row count and status: present, missing or duplicate."""
    expected = expected_points(ev_levels, hp_levels)
    counts = grid.groupby([EV, HP]).size().rename("rows").reset_index()
    empty = grid.assign(_empty=grid[list(metrics)].isna().any(axis=1)).groupby([EV, HP])["_empty"].any()
    table = expected.merge(counts, on=[EV, HP], how="left").merge(
        empty.reset_index(), on=[EV, HP], how="left"
    )
    table["rows"] = table["rows"].fillna(0).astype(int)
    table["empty_metric"] = table["_empty"].fillna(False).astype(bool)
    table = table.drop(columns="_empty")
    table["status"] = np.select([table["rows"] == 0, table["rows"] > 1], ["missing", "duplicate"], "present")
    return table
