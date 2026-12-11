"""Heat-pump COP curve validation against the observed temperature response (DRG-220)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.cop_validation import (
    add_support,
    assign_bands,
    band_labels,
    configured_heat_pump,
    expected_kw,
    implied_cop,
    least_supported_band,
    observed_vs_curve,
    write_cop_report,
)
from drg.simulation.electrification import HeatPumpConfig

CONFIGURED = HeatPumpConfig()  # no COP curve: draw is not adjusted for temperature
TRUE_CURVE = HeatPumpConfig(cop_curve=((-10.0, 2.0), (20.0, 2.0)))  # a unit that really runs at COP 2


def _observed(days: int = 40) -> pd.DataFrame:
    """Forty days: two cold days at -3 C, the rest cycling through 5 to 14 C, load from the COP 2 unit."""
    stamps = pd.date_range("2013-01-01", periods=days * 48, freq="30min")
    day = np.arange(len(stamps)) // 48
    temperature = np.where(day < 2, -3.0, 5.0 + (day % 10))
    frame = pd.DataFrame({"timestamp": stamps, "temperature_c": temperature})
    frame["hp_kw"] = expected_kw(frame, TRUE_CURVE)
    return frame


def test_band_labels_follow_the_edges():
    assert band_labels((-5.0, 0.0, 5.0)) == ["[-5, 0)", "[0, 5)"]


def test_temperatures_fall_in_left_closed_bands():
    bands = assign_bands(np.array([-5.0, -0.1, 0.0, 14.9, 15.0, 25.0]))
    assert bands[:5].tolist() == ["[-5, 0)", "[-5, 0)", "[0, 5)", "[10, 15)", "[15, 20)"]
    assert pd.isna(bands[5])


def test_no_load_above_the_heating_base_temperature():
    frame = pd.DataFrame(
        {"timestamp": pd.date_range("2013-07-01", periods=48, freq="30min"), "temperature_c": 18.0}
    )
    assert expected_kw(frame, CONFIGURED).max() == 0.0


def test_load_never_exceeds_the_rating_and_a_lower_cop_draws_more():
    cold = pd.DataFrame(
        {"timestamp": pd.date_range("2013-01-01", periods=48, freq="30min"), "temperature_c": -8.0}
    )
    assert expected_kw(cold, TRUE_CURVE).max() <= CONFIGURED.rated_kw * CONFIGURED.diversity_factor + 1e-9
    mild = cold.assign(temperature_c=8.0)
    assert expected_kw(mild, TRUE_CURVE).sum() == pytest.approx(1.5 * expected_kw(mild, CONFIGURED).sum())


def test_gap_in_mild_bands_is_the_known_fifty_percent():
    table = observed_vs_curve(_observed(), CONFIGURED).set_index("band")
    assert table.loc["[5, 10)", "gap_pct"] == pytest.approx(50.0)
    assert table.loc["[10, 15)", "gap_pct"] == pytest.approx(50.0)
    assert table.loc["[5, 10)", "n_days"] == 18


def test_matching_curve_gives_no_gap():
    table = observed_vs_curve(_observed(), TRUE_CURVE).set_index("band")
    assert table["gap_kw"].dropna().abs().max() == pytest.approx(0.0)


def test_missing_columns_are_reported():
    with pytest.raises(ValueError, match="hp_kw"):
        observed_vs_curve(_observed().drop(columns=["hp_kw"]), CONFIGURED)


def test_implied_cop_recovers_the_observed_units_cop():
    table = implied_cop(observed_vs_curve(_observed(), CONFIGURED), CONFIGURED).set_index("band")
    assert table.loc["[5, 10)", "curve_cop"] == pytest.approx(3.0)
    assert table.loc["[5, 10)", "implied_cop"] == pytest.approx(2.0)
    assert table.loc["[10, 15)", "implied_cop"] == pytest.approx(2.0)


def test_bands_without_data_are_listed_and_unsupported():
    table = add_support(observed_vs_curve(_observed(), CONFIGURED), CONFIGURED).set_index("band")
    assert len(table) == 6
    assert table.loc["[-10, -5)", "n_days"] == 0
    assert bool(table.loc["[-5, 0)", "supported"]) is False  # two cold days
    assert bool(table.loc["[5, 10)", "supported"]) is True
    assert bool(table.loc["[15, 20)", "heating_band"]) is False


def test_least_supported_band_is_the_coldest_one_with_no_data():
    table = add_support(observed_vs_curve(_observed(), CONFIGURED), CONFIGURED)
    assert least_supported_band(table) == {"band": "[-10, -5)", "n_days": 0, "n": 0, "supported": False}


def test_configured_heat_pump_reads_the_equipment_profile(cfg):
    hp = configured_heat_pump(cfg)
    assert hp.rated_kw == cfg.electrification["heat_pump"]["rated_kw"]
    assert hp.cop_curve is not None


def test_report_records_the_gap_the_weak_band_and_the_data_dates(tmp_path):
    result = write_cop_report(_observed(), CONFIGURED, tmp_path)
    section = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))["cop_validation"]
    assert section["gap_pct_by_band"]["[5, 10)"] == pytest.approx(50.0)
    assert section["least_supported_band"]["band"] == "[-10, -5)"
    assert "[-5, 0)" in section["unsupported_heating_bands"]
    assert section["data_period"] == {"start": "2013-01-01", "end": "2013-02-09"}
    assert (tmp_path / "cop_validation_by_band.csv").exists()
    assert len(result["table"]) == 6


def test_implied_cop_is_empty_above_the_heating_base_temperature():
    frame = _observed()
    frame.loc[frame.index[-96:], "temperature_c"] = 18.0
    frame.loc[frame.index[-96:], "hp_kw"] = 0.0
    table = implied_cop(observed_vs_curve(frame, CONFIGURED), CONFIGURED).set_index("band")
    assert pd.isna(table.loc["[15, 20)", "implied_cop"])
    assert pd.isna(table.loc["[15, 20)", "gap_pct"])
