"""Named scenario ladder and sweep tests (DRG-81)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from drg.analysis.scenarios import (
    DEFAULT_SCENARIO_NAMES,
    SWEEP_COLUMNS,
    define_scenarios,
    format_scenario_summary,
    run_scenario_sweep,
    sweep_report,
)
from drg.stress.detection import compute_thresholds


# ------------------------------------------------------------ ladder -----
def test_define_scenarios_pairs_levels_in_ascending_order():
    ladder = define_scenarios([0.8, 0.0, 0.4, 0.2, 0.6], [0.7, 0.0, 0.3, 0.15, 0.5])
    assert [s.name for s in ladder] == list(DEFAULT_SCENARIO_NAMES)
    assert [s.ev_adoption for s in ladder] == [0.0, 0.2, 0.4, 0.6, 0.8]
    assert [s.hp_adoption for s in ladder] == [0.0, 0.15, 0.3, 0.5, 0.7]
    assert ladder[0].label == "EV0_HP0"
    assert ladder[-1].label == "EV80_HP70"


def test_define_scenarios_falls_back_to_numbered_names():
    ladder = define_scenarios([0.0, 0.5], [0.0, 0.5])
    assert [s.name for s in ladder] == ["scenario_0", "scenario_1"]


@pytest.mark.parametrize(
    "ev, hp, names, match",
    [
        ([0.0, 0.5], [0.0], None, "must pair up"),
        ([], [], None, "at least one"),
        ([0.0, 0.5], [0.0, 0.5], ["a"], "expected 2 scenario names"),
        ([0.0, 0.5], [0.0, 0.5], ["a", "a"], "unique"),
    ],
)
def test_define_scenarios_rejects_bad_input(ev, hp, names, match):
    with pytest.raises(ValueError, match=match):
        define_scenarios(ev, hp, names)


def test_config_ladder_has_five_scenarios(cfg):
    ecfg = cfg.electrification
    ladder = define_scenarios(
        ecfg["ev"]["adoption_levels"],
        ecfg["heat_pump"]["adoption_levels"],
        names=ecfg["scenarios"]["names"],
    )
    assert len(ladder) == 5
    assert ladder[0].name == "base" and ladder[-1].name == "high"


# ------------------------------------------------------------- sweep -----
@pytest.fixture(scope="module")
def sweep(demand) -> pd.DataFrame:
    window = demand[demand["timestamp"] >= demand["timestamp"].max() - pd.Timedelta(days=30)]
    ladder = define_scenarios([0.0, 0.2, 0.4, 0.6, 0.8], [0.0, 0.15, 0.3, 0.5, 0.7])
    return run_scenario_sweep(window, compute_thresholds(demand), ladder, seed=5, runs=1)


def test_sweep_has_one_row_per_scenario_with_planner_columns(sweep):
    assert list(sweep["scenario"]) == list(DEFAULT_SCENARIO_NAMES)
    assert list(sweep.columns[: len(SWEEP_COLUMNS)]) == list(SWEEP_COLUMNS)


def test_sweep_amplification_is_relative_to_base_and_rises(sweep):
    peaks = sweep["peak_amplification_pct"].to_numpy()
    assert peaks[0] == pytest.approx(0.0, abs=1e-9)
    assert np.all(np.diff(peaks) > 0)
    assert np.all(np.diff(sweep["energy_growth_pct"].to_numpy()) > 0)
    assert sweep["stress_frequency_pct"].iloc[-1] > sweep["stress_frequency_pct"].iloc[0]


def test_sweep_reports_admd_only_where_technology_is_present(sweep):
    base = sweep.iloc[0]
    assert base["ev_admd_kw"] == 0.0 and base["heat_pump_admd_kw"] == 0.0
    adopted = sweep.iloc[1:]
    assert (adopted["ev_admd_kw"] > 0).all()
    assert (adopted["heat_pump_admd_kw"] > 0).all()


def test_sweep_rejects_empty_ladder(demand):
    with pytest.raises(ValueError, match="no scenarios"):
        run_scenario_sweep(demand, compute_thresholds(demand), [])


# ----------------------------------------------------------- reporting ---
def test_every_summary_line_carries_admd(sweep):
    report = sweep_report(sweep)
    assert report["n_scenarios"] == 5
    assert len(report["summaries"]) == 5
    for line in report["summaries"]:
        assert "kW/EV" in line and "kW/heat pump" in line
    assert report["summaries"][0].startswith("base (EV0_HP0): peak +0.0%")


def test_format_scenario_summary_accepts_series(sweep):
    line = format_scenario_summary(sweep.iloc[-1])
    assert line.startswith("high (EV80_HP70)")
