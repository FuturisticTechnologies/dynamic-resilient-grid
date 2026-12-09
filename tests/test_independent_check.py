"""Independent recomputation of stored stress metrics for one scenario (DRG-159)."""

from __future__ import annotations

import pytest

from drg.analysis.independent_check import compare, recompute_stress
from drg.analysis.sensitivity import run_sensitivity_grid
from drg.data.synthetic import generate_synthetic_neighbourhoods
from drg.simulation.electrification import EVConfig, HeatPumpConfig, apply_scenario
from drg.stress.detection import compute_thresholds

EV, HP, SEED = 0.4, 0.3, 11


@pytest.fixture(scope="module")
def run():
    base = generate_synthetic_neighbourhoods("2013-01-01", "2013-02-01", 2, 60, seed=5)
    thresholds = compute_thresholds(base, value_col="demand_kwh")
    grid, _ = run_sensitivity_grid(
        base,
        thresholds,
        ev_levels=[0.0, EV],
        hp_levels=[0.0, HP],
        ev_config=EVConfig(),
        hp_config=HeatPumpConfig(),
        min_event_periods=2,
        seed=SEED,
        runs=1,
        check_diversity=False,
    )
    stored = grid[(grid["ev_adoption"] == EV) & (grid["hp_adoption"] == HP)].iloc[0]
    frame = apply_scenario(
        base, EV, HP, ev_config=EVConfig(), hp_config=HeatPumpConfig(), seed=SEED, runs=1, check_diversity=False
    ).frame
    limits = {nid: t.primary_kwh for nid, t in thresholds.items()}
    recomputed = recompute_stress(frame, limits, value_col="electrified_kwh", min_event_periods=2)
    return recomputed, stored


def test_recomputed_metrics_match_the_stored_row(run):
    recomputed, stored = run
    rows = compare(recomputed, {k: stored[k] for k in recomputed})
    mismatches = [r for r in rows if not r.matches]
    assert not mismatches, [(r.metric, r.recomputed, r.stored, r.note) for r in mismatches]


def test_a_changed_threshold_is_detected(run):
    base = generate_synthetic_neighbourhoods("2013-01-01", "2013-02-01", 2, 60, seed=5)
    frame = apply_scenario(
        base, EV, HP, ev_config=EVConfig(), hp_config=HeatPumpConfig(), seed=SEED, runs=1, check_diversity=False
    ).frame
    loose = {nid: 0.0 for nid in frame["neighbourhood_id"].unique()}
    recomputed = recompute_stress(frame, loose, value_col="electrified_kwh")
    # periods with no value are not stress, but still count in the denominator (as stored)
    present = frame["electrified_kwh"].notna().mean()
    assert recomputed["stress_frequency_pct"] == pytest.approx(100.0 * present)
