"""Calibration: the generator reproduces the target statistics, and the
statistics are sensitive enough to catch a generator that does not."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from drg.data.calibration import (
    DEFAULT_TARGETS,
    Target,
    compute_calibration_statistics,
    diversity_scaling,
    evaluate_calibration,
    implied_household_cv,
    load_calibration_targets,
    profile_table,
)
from drg.data.synthetic import (
    DEFAULT_PARAMS,
    CalibrationParams,
    generate_synthetic_neighbourhoods,
)


# --------------------------------------------------------------------------
# targets file
# --------------------------------------------------------------------------
def test_targets_file_is_well_formed():
    targets = load_calibration_targets()
    assert targets, "no targets loaded"
    for t in targets.values():
        assert t.lower <= t.upper, t.name
        assert t.source, f"{t.name} has no source"
        assert t.description, f"{t.name} has no description"


def test_every_target_has_a_statistic(default_stats):
    stats = dict(default_stats, diversity_scaling_slope=-0.5)
    missing = set(load_calibration_targets()) - set(stats)
    assert not missing, f"targets with no statistic: {missing}"


def test_every_statistic_has_a_target(default_stats):
    untargeted = set(default_stats) - set(load_calibration_targets())
    assert not untargeted, f"statistics with no target band: {untargeted}"


def test_inverted_band_rejected(tmp_path):
    bad = tmp_path / "t.yaml"
    bad.write_text("targets:\n  x:\n    lower: 2\n    upper: 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="lower"):
        load_calibration_targets(bad)


# --------------------------------------------------------------------------
# acceptance: the default dataset meets every band
# --------------------------------------------------------------------------
def test_default_dataset_passes_all_required_targets(default_stats):
    result = evaluate_calibration(default_stats, load_calibration_targets(DEFAULT_TARGETS))
    assert result.passed, "\n" + result.failures.to_string()


@pytest.mark.parametrize("seed", [1, 7, 2024])
def test_calibration_is_robust_to_seed(seed):
    df = generate_synthetic_neighbourhoods(seed=seed)
    result = evaluate_calibration(compute_calibration_statistics(df), load_calibration_targets())
    assert result.passed, f"seed {seed}:\n" + result.failures.to_string()


def test_statistics_are_deterministic(synthetic_default, default_stats):
    again = compute_calibration_statistics(synthetic_default)
    for key, value in default_stats.items():
        assert again[key] == pytest.approx(value, nan_ok=True), key


def test_weekday_profile_is_bimodal(synthetic_default):
    weekday = profile_table(synthetic_default)["weekday"].to_numpy()
    morning_peak = weekday[12:20].max()
    midday_trough = weekday[20:30].min()
    evening_peak = weekday[30:44].max()
    assert morning_peak > midday_trough * 1.15
    assert evening_peak > midday_trough * 1.5


def test_implied_household_cv_recovers_parameter(synthetic_default):
    assert implied_household_cv(synthetic_default) == pytest.approx(DEFAULT_PARAMS.household_cv, rel=0.15)


def test_diversity_scales_like_inverse_sqrt_n():
    slope, table = diversity_scaling(sizes=(30, 120, 480), start="2013-01-01", end="2013-03-01")
    assert table["residual_cv"].is_monotonic_decreasing
    assert -0.6 <= slope <= -0.38


# --------------------------------------------------------------------------
# negative controls: a broken generator must fail the bands
# --------------------------------------------------------------------------
def _stats(**overrides) -> dict[str, float]:
    params = CalibrationParams(**{**DEFAULT_PARAMS.to_dict(), **overrides})
    return compute_calibration_statistics(generate_synthetic_neighbourhoods(params=params))


def _status(stats: dict[str, float], metric: str) -> str:
    table = evaluate_calibration(stats, load_calibration_targets()).table
    return table.set_index("metric").loc[metric, "status"]


def test_no_lighting_fails_dst_target():
    assert _status(_stats(lighting_kwh_hh=0.0), "dst_evening_step") == "FAIL"


def test_no_weather_or_season_fails_winter_target():
    stats = _stats(heat_kwh_per_degree=0.0, seasonal_amplitude=0.0, lighting_kwh_hh=0.0)
    assert _status(stats, "winter_to_summer_ratio") == "FAIL"
    assert _status(stats, "temperature_sensitivity_kwh_per_hdd") == "FAIL"


def test_wrong_level_fails_annual_target():
    assert _status(_stats(base_kwh_hh=0.08), "annual_kwh_per_household") == "FAIL"


# --------------------------------------------------------------------------
# evaluation mechanics
# --------------------------------------------------------------------------
def _targets() -> dict[str, Target]:
    return {
        "a": Target("a", 0.0, 1.0),
        "b": Target("b", 0.0, 1.0),
        "c": Target("c", 0.0, 1.0),
        "d": Target("d", 0.0, 1.0, required=False),
    }


def test_evaluate_statuses():
    result = evaluate_calibration({"a": 0.5, "b": 2.0, "c": float("nan")}, _targets())
    status = result.table.set_index("metric")["status"].to_dict()
    assert status == {"a": "PASS", "b": "FAIL", "c": "NO DATA", "d": "SKIPPED"}
    assert not result.passed
    assert set(result.failures["metric"]) == {"b", "c"}


def test_optional_target_never_blocks():
    targets = {"a": Target("a", 0, 1), "d": Target("d", 0, 1, required=False)}
    assert evaluate_calibration({"a": 0.5, "d": 9.0}, targets).passed


def test_band_edges_are_inclusive():
    t = Target("x", 1.0, 2.0)
    assert t.contains(1.0) and t.contains(2.0)
    assert not t.contains(np.nextafter(2.0, 3.0))
    assert not t.contains(float("nan"))


def test_short_series_reports_no_data_not_crash(small_df):
    stats = compute_calibration_statistics(small_df)
    assert np.isnan(stats["dst_evening_step"])  # no autumn clock change in March
    assert np.isnan(stats["winter_to_summer_ratio"]) or stats["winter_to_summer_ratio"] > 0


def test_statistics_work_without_temperature(synthetic_default):
    stats = compute_calibration_statistics(synthetic_default.drop(columns="temperature_c"))
    assert np.isnan(stats["temperature_sensitivity_kwh_per_hdd"])
    assert stats["annual_kwh_per_household"] > 0


def test_profile_table_layout(small_df):
    table = profile_table(small_df)
    assert list(table.columns) == ["clock_time", "weekday", "weekend", "holiday"]
    assert len(table) == 48
    assert table["clock_time"].iloc[[0, 1, 47]].tolist() == ["00:00", "00:30", "23:30"]
    assert isinstance(table, pd.DataFrame)
