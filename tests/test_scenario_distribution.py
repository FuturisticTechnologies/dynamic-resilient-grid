"""Scenario distribution over seeded runs (DRG-148)."""

from __future__ import annotations

import pandas as pd
import pytest

from drg.analysis.scenario_distribution import (
    SCALE_BOUNDS,
    distribution_settings,
    draw_run_inputs,
    run_configs,
    run_scenario_distribution,
    run_scenario_distributions,
)
from drg.analysis.scenarios import define_scenarios
from drg.data.synthetic import generate_synthetic_neighbourhoods
from drg.simulation.electrification import EVConfig, HeatPumpConfig
from drg.stress.detection import compute_thresholds


@pytest.fixture(scope="module")
def month():
    base = generate_synthetic_neighbourhoods("2013-01-01", "2013-02-01", 2, 60, seed=5)
    return base, compute_thresholds(base, value_col="demand_kwh")


def test_draws_are_reproducible_and_seeds_differ():
    first = draw_run_inputs(7, 5)
    assert first == draw_run_inputs(7, 5)
    assert len({r.seed for r in first}) == 5


def test_perturbations_stay_in_bounds_and_vary():
    runs = draw_run_inputs(11, 30)
    low, high = SCALE_BOUNDS
    assert all(low <= r.session_scale <= high for r in runs)
    assert all(low <= r.hp_rated_scale <= high for r in runs)
    assert len({round(r.arrival_shift_h, 6) for r in runs}) > 1


def test_run_configs_apply_the_run_draw():
    inputs = draw_run_inputs(3, 1)[0]
    ev, hp = run_configs(EVConfig(), HeatPumpConfig(), inputs)
    assert ev.annual_miles == pytest.approx(EVConfig().annual_miles * inputs.session_scale)
    assert hp.rated_kw == pytest.approx(HeatPumpConfig().rated_kw * inputs.hp_rated_scale)


def test_distribution_is_reproducible_and_records_seeds(month):
    base, thresholds = month
    scenario = define_scenarios([0.6], [0.4], names=["high"])[0]
    first = run_scenario_distribution(base, thresholds, scenario, master_seed=1, n_runs=3)
    again = run_scenario_distribution(base, thresholds, scenario, master_seed=1, n_runs=3)
    pd.testing.assert_frame_equal(first, again)
    assert first["seed"].tolist() == [r.seed for r in draw_run_inputs(1, 3)]


def test_summary_percentiles_are_ordered(month):
    base, thresholds = month
    scenarios = define_scenarios([0.2, 0.6], [0.1, 0.4], names=["low", "high"])
    runs, summary = run_scenario_distributions(base, thresholds, scenarios, master_seed=2, n_runs=3)
    assert set(runs["scenario"]) == {"low", "high"}
    assert (summary["p5"] <= summary["median"]).all()
    assert (summary["median"] <= summary["p95"]).all()
    assert (summary["n_runs"] == 3).all()


def test_unknown_setting_is_rejected():
    with pytest.raises(ValueError, match="unknown distribution setting"):
        distribution_settings({"session_sd": 0.1})


def test_export_keeps_seeds_with_each_run(month, tmp_path):
    from drg.analysis.scenario_distribution import write_distribution

    base, thresholds = month
    scenario = define_scenarios([0.6], [0.4], names=["high"])[0]
    runs, summary = run_scenario_distributions(base, thresholds, [scenario], master_seed=4, n_runs=2)
    paths = write_distribution(runs, summary, tmp_path)
    saved = pd.read_csv(paths["runs"])
    assert saved["seed"].tolist() == runs["seed"].tolist()
    assert len(pd.read_csv(paths["summary"])) == len(summary)
