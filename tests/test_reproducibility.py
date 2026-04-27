"""Reproducibility check (DRG-231)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.reproducibility import (
    DIFFERENT,
    IDENTICAL,
    MISSING,
    WITHIN_TOLERANCE,
    cell_differences,
    compare_outputs,
    describe_verdict,
    frame_digest,
    load_output_folder,
    other_seed_check,
    reproducibility_report,
    same_seed_check,
    sub_seeds,
    verdict,
)


def seeded_run(seed: int) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    return {
        "demand": pd.DataFrame({"kwh": rng.normal(size=20), "id": range(20)}),
        "thresholds": pd.DataFrame({"neighbourhood": ["a", "b"], "p95": [1.0, 2.0]}),  # no randomness
    }


_calls = {"n": 0}


def drifting_run(seed: int) -> dict[str, pd.DataFrame]:
    """A run that reads a counter instead of the seed, so a repeat run differs."""
    _calls["n"] += 1
    rng = np.random.default_rng(_calls["n"])
    return {"demand": pd.DataFrame({"kwh": rng.normal(size=5)})}
