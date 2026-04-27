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


def test_digest_is_stable_and_sensitive():
    frame = pd.DataFrame({"a": [1.0, 2.0], "b": ["x", "y"]})
    assert frame_digest(frame) == frame_digest(frame.copy())
    assert frame_digest(frame) != frame_digest(frame.assign(a=[1.0, 2.0000001]))
    assert frame_digest(frame) != frame_digest(frame.rename(columns={"a": "c"}))


def test_cell_differences_counts_and_sizes():
    left = pd.DataFrame({"a": [1.0, 2.0, 3.0], "b": ["x", "y", "z"]})
    right = pd.DataFrame({"a": [1.0, 2.5, 3.0], "b": ["x", "y", "w"]})
    stats = cell_differences(left, right)
    assert stats["n_different"] == 2
    assert stats["max_abs_diff"] == pytest.approx(0.5)
    assert stats["max_rel_diff"] == pytest.approx(0.5 / 2.5)


def test_nan_in_the_same_place_is_not_a_difference():
    left = pd.DataFrame({"a": [1.0, np.nan]})
    assert cell_differences(left, left.copy())["n_different"] == 0


def test_different_shape_has_no_cell_count():
    stats = cell_differences(pd.DataFrame({"a": [1, 2]}), pd.DataFrame({"a": [1, 2, 3]}))
    assert stats["same_shape"] is False
    assert stats["n_different"] is None


def test_status_identical_tolerance_different_and_missing():
    base = {
        "x": pd.DataFrame({"a": [1.0, 2.0]}),
        "y": pd.DataFrame({"a": [1.0, 2.0]}),
        "z": pd.DataFrame({"a": [1.0]}),
    }
    other = {
        "x": base["x"].copy(),
        "y": pd.DataFrame({"a": [1.0, 2.0 + 1e-12]}),
        "w": pd.DataFrame({"a": [1.0]}),
    }
    table = compare_outputs(base, other, rtol=1e-9).set_index("output")
    assert table.loc["x", "status"] == IDENTICAL
    assert table.loc["y", "status"] == WITHIN_TOLERANCE
    assert table.loc["z", "status"] == MISSING
    assert table.loc["w", "status"] == MISSING
    strict = compare_outputs(base, other).set_index("output")
    assert strict.loc["y", "status"] == DIFFERENT


def test_seeded_run_repeats_exactly():
    table = same_seed_check(seeded_run, 42)
    assert set(table["status"]) == {IDENTICAL}
    assert (table["check"] == "same seed").all()


def test_a_run_that_ignores_its_seed_does_not_repeat():
    table = same_seed_check(drifting_run, 42)
    assert table["status"].tolist() == [DIFFERENT]


def test_other_seed_changes_random_outputs_only():
    table = other_seed_check(seeded_run, 42, 43).set_index("output")
    assert table.loc["demand", "status"] == DIFFERENT
    assert bool(table.loc["demand", "seed_insensitive"]) is False
    assert bool(table.loc["thresholds", "seed_insensitive"]) is True


def test_other_seed_must_differ():
    with pytest.raises(ValueError, match="must differ"):
        other_seed_check(seeded_run, 42, 42)
