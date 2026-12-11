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


def test_expected_points_are_every_pair_of_levels():
    points = expected_points(EV_LEVELS, HP_LEVELS)
    assert len(points) == 6
    assert points.iloc[-1].tolist() == [0.4, 0.3]


def test_a_complete_grid_has_every_point_present_once():
    coverage = coverage_check(_grid(), EV_LEVELS, HP_LEVELS)
    assert coverage["status"].eq("present").all()
    assert not coverage["empty_metric"].any()
    assert point_causes(coverage).empty


def test_levels_written_with_rounding_error_still_match():
    grid = _grid()
    grid["hp_adoption"] = grid["hp_adoption"] + 1e-12
    assert coverage_check(grid, EV_LEVELS, HP_LEVELS)["status"].eq("present").all()


def test_a_missing_point_is_listed_with_its_cause():
    coverage = coverage_check(_grid(drop=(0.2, 0.3)), EV_LEVELS, HP_LEVELS)
    problems = point_causes(coverage)
    assert problems[["ev_adoption", "hp_adoption"]].values.tolist() == [[0.2, 0.3]]
    assert problems["status"].tolist() == ["missing"]
    assert "sweep did not reach" in problems["cause"].iloc[0]


def test_duplicate_and_empty_points_are_found():
    grid = pd.concat([_grid(), _grid().iloc[[0]]], ignore_index=True)
    grid.loc[grid.index[3], "stress_frequency_pct"] = np.nan
    problems = point_causes(coverage_check(grid, EV_LEVELS, HP_LEVELS)).set_index(
        ["ev_adoption", "hp_adoption"]
    )
    assert problems.loc[(0.0, 0.0), "status"] == "duplicate"
    assert "2 rows" in problems.loc[(0.0, 0.0), "cause"]
    assert problems.loc[(0.2, 0.3), "empty_metric"]
    assert "did not finish" in problems.loc[(0.2, 0.3), "cause"]


def test_points_outside_the_configured_levels_are_reported():
    grid = pd.concat([_grid(), _grid().iloc[[0]].assign(ev_adoption=0.9)], ignore_index=True)
    assert unexpected_points(grid, EV_LEVELS, HP_LEVELS)[["ev_adoption", "hp_adoption"]].values.tolist() == [
        [0.9, 0.0]
    ]


def test_a_clean_grid_has_no_falls():
    assert monotonicity_table(_grid()).empty
    assert monotonic_violations(_grid(), "peak_amplification_pct").empty


def test_an_axis_with_one_level_is_not_compared():
    grid = _grid()
    one_hp = grid[grid["hp_adoption"] == 0.0]
    assert monotonic_violations(one_hp, "stress_frequency_pct").empty


def test_a_small_fall_is_kept_but_marked_within_noise():
    falls = monotonicity_table(_grid(changes={"stress_0.4_0.3": 17.9}))
    assert len(falls) == 1
    row = falls.iloc[0]
    assert row["metric"] == "stress_frequency_pct"
    assert row["axis"] == "ev_adoption"
    assert row["fixed_level"] == 0.3
    assert (row["from_level"], row["to_level"]) == (0.2, 0.4)
    assert row["severity"] == "within noise"
    assert "one Monte Carlo run per point" in row["cause"]


def test_a_large_fall_is_real_and_names_the_likely_causes():
    falls = monotonicity_table(_grid(changes={"peak_0.4_0.0": 8.0}))
    assert falls["severity"].tolist() == ["real"]
    assert falls["drop"].iloc[0] == pytest.approx(2.0)
    assert "not nested" in falls["cause"].iloc[0]


def test_a_fall_along_the_heat_pump_axis_is_found():
    falls = monotonicity_table(_grid(changes={"peak_0.0_0.3": -5.0}))
    assert falls["axis"].tolist() == ["hp_adoption"]
    assert falls["fixed_axis"].tolist() == ["ev_adoption"]


def test_levels_are_read_from_the_project_config(cfg):
    ev, hp = levels_from_config(cfg)
    assert ev == [0.0, 0.2, 0.4, 0.6, 0.8]
    assert hp == [0.0, 0.15, 0.3, 0.5, 0.7]


def test_report_passes_a_clean_grid_and_fails_on_a_missing_point(tmp_path):
    clean = write_grid_report(_grid(), EV_LEVELS, HP_LEVELS, tmp_path)
    assert clean["summary"]["passed"] is True
    broken = write_grid_report(_grid(drop=(0.2, 0.3)), EV_LEVELS, HP_LEVELS, tmp_path)
    assert broken["summary"]["passed"] is False
    section = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))["scenario_grid_check"]
    assert section["problem_points"] == [[0.2, 0.3]]
    assert section["present_points"] == 5
    assert (tmp_path / "scenario_grid_coverage_problems.csv").exists()


def test_a_noise_fall_does_not_fail_the_check_but_a_real_one_does(tmp_path):
    assert (
        write_grid_report(_grid(changes={"stress_0.4_0.3": 17.9}), EV_LEVELS, HP_LEVELS, tmp_path)["summary"][
            "passed"
        ]
        is True
    )
    assert (
        write_grid_report(_grid(changes={"peak_0.4_0.0": 8.0}), EV_LEVELS, HP_LEVELS, tmp_path)["summary"][
            "passed"
        ]
        is False
    )


def test_explanation_reads_the_runs_recorded_for_the_two_points():
    grid = _grid(changes={"stress_0.4_0.3": 17.9}).assign(monte_carlo_runs=30)
    row = next(monotonic_violations(grid, "stress_frequency_pct").itertuples(index=False))
    severity, cause = explain_violation(row, grid)
    assert severity == "within noise"
    assert "more runs per point would narrow it" in cause
