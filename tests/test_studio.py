"""Scenario studio: snapping, readout against baseline and monotonicity (DRG-152)."""

from __future__ import annotations

import pandas as pd
import pytest

from drg.analysis.parameter_audit import PlanningRange
from drg.analysis.sensitivity import run_sensitivity_grid
from drg.analysis.studio import (
    adoption_levels,
    monotonic_violations,
    snap_to_level,
    studio_readout,
)
from drg.data.synthetic import generate_synthetic_neighbourhoods
from drg.simulation.electrification import EVConfig, HeatPumpConfig
from drg.stress.detection import compute_thresholds


def _grid() -> pd.DataFrame:
    rows = []
    for ev in (0.0, 0.4, 0.8):
        for hp in (0.0, 0.5):
            rows.append(
                {
                    "ev_adoption": ev,
                    "hp_adoption": hp,
                    "peak_amplification_pct": 10 * ev + 20 * hp,
                    "stress_frequency_pct": 1.0 + 4 * ev + 2 * hp,
                    "stress_escalation_x": 1.0 + 4 * ev + 2 * hp,
                    "mean_event_hours": 1.0 + ev,
                    "ev_admd_kw": 1.5 if ev > 0 else 0.0,
                    "heat_pump_admd_kw": 1.0 if hp > 0 else 0.0,
                    "ev_kwh_per_car_per_day": 5.0 if ev > 0 else 0.0,
                }
            )
    return pd.DataFrame(rows)


RANGES = {"ev_admd_kw": PlanningRange("ev_admd_kw", 1.0, 2.5, "test")}


def test_snap_picks_the_nearest_level_and_breaks_ties_low():
    levels = [0.0, 0.2, 0.4]
    assert snap_to_level(0.27, levels) == pytest.approx(0.2)
    assert snap_to_level(0.31, levels) == pytest.approx(0.4)
    assert snap_to_level(0.3, levels) == pytest.approx(0.2)
    with pytest.raises(ValueError):
        snap_to_level(0.3, [])


def test_levels_come_from_the_grid():
    assert adoption_levels(_grid(), "ev_adoption") == [0.0, 0.4, 0.8]


def test_readout_snaps_and_compares_with_the_baseline():
    result = studio_readout(_grid(), ev=0.5, hp=0.4, ranges=RANGES)
    assert result["ev_adoption"] == pytest.approx(0.4)
    assert result["hp_adoption"] == pytest.approx(0.5)
    assert result["snapped"] is True
    stress = result["metrics"]["stress_frequency_pct"]
    assert stress["value"] == pytest.approx(1.0 + 4 * 0.4 + 2 * 0.5)
    assert stress["baseline"] == pytest.approx(1.0)
    assert stress["change"] == pytest.approx(stress["value"] - 1.0)


def test_readout_reports_the_audit_for_the_chosen_scenario():
    result = studio_readout(_grid(), ev=0.8, hp=0.0, ranges=RANGES)
    audit = result["audit"].set_index("figure")
    assert audit.loc["ev_admd_kw", "status"] == "IN RANGE"


def test_missing_grid_row_is_an_error():
    partial = _grid().drop(index=3)  # the EV 40% with heat pumps 50% scenario is missing
    with pytest.raises(ValueError, match="no grid scenario"):
        studio_readout(partial, ev=0.4, hp=0.5)


def test_monotone_grid_has_no_violations():
    assert monotonic_violations(_grid()).empty


def test_a_drop_in_peak_when_ev_rises_is_reported():
    broken = _grid()
    broken.loc[(broken["ev_adoption"] == 0.8) & (broken["hp_adoption"] == 0.0), "peak_amplification_pct"] = (
        1.0
    )
    violations = monotonic_violations(broken)
    assert set(violations["metric"]) == {"peak_amplification_pct"}
    assert violations.iloc[0]["ev_from"] == pytest.approx(0.4)
    assert violations.iloc[0]["ev_to"] == pytest.approx(0.8)


def test_raising_ev_adoption_never_lowers_peak_or_stress_on_a_simulated_grid():
    base = generate_synthetic_neighbourhoods("2013-01-01", "2013-02-01", 2, 60, seed=5)
    thresholds = compute_thresholds(base, value_col="demand_kwh")
    grid, _ = run_sensitivity_grid(
        base,
        thresholds,
        ev_levels=[0.0, 0.2, 0.4, 0.6, 0.8],
        hp_levels=[0.0, 0.3],
        ev_config=EVConfig(),
        hp_config=HeatPumpConfig(),
        min_event_periods=2,
        seed=11,
        runs=1,
        check_diversity=False,
    )
    violations = monotonic_violations(grid)
    assert violations.empty, violations
