"""Equipment profile: validation, stamping and the heat-pump COP adjustment (DRG-150)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from drg.config import PROJECT_ROOT, load_config
from drg.simulation.electrification import HeatPumpConfig
from drg.simulation.equipment_profile import EquipmentProfileError, load_equipment_profile
from drg.simulation.household import cop_draw_factor, heat_pump_household_profiles

DEFAULT_PROFILE = PROJECT_ROOT / "configs" / "equipment_profile.yaml"


def _write(tmp_path: Path, edit) -> Path:
    data = yaml.safe_load(DEFAULT_PROFILE.read_text(encoding="utf-8"))
    edit(data)
    path = tmp_path / "profile.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def test_default_profile_loads_and_is_stamped():
    profile = load_equipment_profile(DEFAULT_PROFILE)
    stamp = profile.stamp()
    assert stamp["name"] == "uk-typical-2026"
    assert len(stamp["sha256"]) == 64
    assert stamp["values"]["ev"]["charger_kw"] == pytest.approx(7.0)
    assert stamp["values"]["heat_pump"]["rated_kw"] == pytest.approx(2.5)


def test_load_config_merges_profile_over_electrification():
    cfg = load_config()
    assert cfg.equipment is not None
    assert cfg.equipment["sha256"] == load_equipment_profile(DEFAULT_PROFILE).sha256
    assert cfg.electrification["ev"]["charger_kw"] == pytest.approx(7.0)
    assert cfg.electrification["heat_pump"]["rated_kw"] == pytest.approx(2.5)
    assert len(cfg.electrification["heat_pump"]["cop_curve"]) == 4


def test_changing_the_file_changes_its_hash(tmp_path):
    base = load_equipment_profile(DEFAULT_PROFILE).sha256
    changed = load_equipment_profile(_write(tmp_path, lambda d: d["ev"].update(charger_kw=11.0)))
    assert changed.sha256 != base
    assert changed.ev["charger_kw"] == pytest.approx(11.0)


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (lambda d: d["ev"].update(charger_kw=0.0), "ev.charger_kw must be between"),
        (lambda d: d["ev"].update(weekday_charge_probability=1.5), "weekday_charge_probability"),
        (lambda d: d["ev"].update(window_start_hour=23.0, window_end_hour=15.0), "window_end_hour must be after"),
        (lambda d: d["heat_pump"].update(rated_kw="2.5 kW"), "heat_pump.rated_kw must be a number"),
        (lambda d: d["heat_pump"].update(rated_kw=float("nan")), "heat_pump.rated_kw must be a number"),
        (lambda d: d["heat_pump"].update(cop_curve=[[0.0, 3.0]]), "at least two"),
        (lambda d: d["heat_pump"].update(cop_curve=[[7.0, 3.0], [0.0, 3.1]]), "strictly increase"),
        (lambda d: d["heat_pump"].update(cop_curve=[[0.0, 9.0], [7.0, 3.0]]), "cop must be between"),
        (lambda d: d["ev"].pop("charger_kw"), "ev is missing"),
        (lambda d: d.update(extra=1), "unknown key"),
        (lambda d: d.update(name="  "), "'name' must be"),
    ],
)
def test_bad_values_are_rejected_with_the_field_name(tmp_path, edit, message):
    with pytest.raises(EquipmentProfileError, match=message):
        load_equipment_profile(_write(tmp_path, edit))


def test_missing_file_is_a_clear_error(tmp_path):
    with pytest.raises(EquipmentProfileError, match="cannot read equipment profile"):
        load_equipment_profile(tmp_path / "absent.yaml")


def test_profile_apply_does_not_modify_the_input():
    profile = load_equipment_profile(DEFAULT_PROFILE)
    section = {"ev": {"charger_kw": 3.6, "annual_miles": 6800}, "heat_pump": {"kw_per_degree": 0.085}}
    merged = profile.apply(section)
    assert section["ev"]["charger_kw"] == pytest.approx(3.6)
    assert merged["ev"]["charger_kw"] == pytest.approx(7.0)
    assert merged["ev"]["annual_miles"] == 6800
    assert merged["heat_pump"]["kw_per_degree"] == pytest.approx(0.085)


def test_flat_cop_curve_at_reference_leaves_draw_unchanged():
    cfg = HeatPumpConfig(cop_curve=((-10.0, 3.0), (15.0, 3.0)), cop_reference=3.0)
    factor = cop_draw_factor(np.array([-5.0, 5.0, 12.0]), cfg, 3)
    assert np.allclose(factor, 1.0)


def test_higher_cop_at_mild_weather_draws_less():
    cfg = HeatPumpConfig(cop_curve=((-5.0, 2.0), (15.0, 4.0)), cop_reference=3.0)
    factor = cop_draw_factor(np.array([-5.0, 15.0]), cfg, 2)
    assert factor[0] == pytest.approx(1.5)  # cold: COP 2 -> draws 1.5x the reference
    assert factor[1] == pytest.approx(0.75)  # mild: COP 4 -> draws 0.75x the reference


def test_no_curve_or_no_temperature_gives_unit_factor():
    assert np.allclose(cop_draw_factor(np.array([0.0]), HeatPumpConfig(), 1), 1.0)
    curved = HeatPumpConfig(cop_curve=((-5.0, 2.0), (15.0, 4.0)))
    assert np.allclose(cop_draw_factor(None, curved, 4), 1.0)


def test_flat_default_curve_gives_identical_heat_pump_output():
    timestamps = pd.date_range("2026-01-05", periods=96, freq="30min")
    owners = np.array([True, False, True, True])
    temps = np.linspace(-2.0, 9.0, len(timestamps))
    plain = heat_pump_household_profiles(
        timestamps, owners, temps, HeatPumpConfig(), np.random.default_rng(3)
    )
    flat = heat_pump_household_profiles(
        timestamps,
        owners,
        temps,
        HeatPumpConfig(cop_curve=((-10.0, 3.0), (15.0, 3.0)), cop_reference=3.0),
        np.random.default_rng(3),
    )
    np.testing.assert_array_equal(plain, flat)
