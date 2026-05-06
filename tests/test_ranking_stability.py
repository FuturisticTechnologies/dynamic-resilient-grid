"""Neighbourhood ranking stability (DRG-233)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.ranking_stability import (
    always_in_top_group,
    common_neighbourhoods,
    kendall,
    rank_range,
    rank_table,
    spearman,
    stability_table,
    top_group,
    validate_frequencies,
    write_ranking_report,
)

IDS = [f"N{i:02d}" for i in range(10)]
BASE = np.linspace(0.50, 0.05, 10)  # N00 is the most often stressed


def _frequencies(**scenarios: np.ndarray) -> pd.DataFrame:
    rows = []
    for scenario, values in {"baseline": BASE, **scenarios}.items():
        rows.extend(
            {"scenario": scenario, "neighbourhood_id": i, "stress_frequency": float(v)}
            for i, v in zip(IDS, values)
        )
    return pd.DataFrame(rows)


def _swapped() -> np.ndarray:
    values = BASE.copy()
    values[[0, 9]] = values[[9, 0]]  # the most and least stressed swap places
    return values
