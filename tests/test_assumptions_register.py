"""Assumptions register built from the loaded configuration (DRG-160)."""

from __future__ import annotations

from drg.analysis.assumptions_register import OPEN, SOURCED, build_register, open_items
from drg.config import load_config


def _register():
    return build_register(load_config())


def test_every_parameter_has_a_value_unit_and_status():
    register = _register()
    assert register["value"].notna().all()
    assert (register["unit"] != "").all()
    assert set(register["status"]) <= {SOURCED, OPEN}


def test_planning_ranges_stay_open_until_the_source_date_is_recorded():
    register = _register()
    ranges = register[register["parameter"].str.contains("planning_ranges")]
    assert len(ranges) == 6
    assert (ranges["status"] == OPEN).all()
    assert (ranges["source"] != "none recorded").all()


def test_unsourced_assumptions_are_flagged_open():
    open_rows = open_items(_register())
    assert "electrification.ev.charger_kw" in set(open_rows["parameter"])
    assert "none recorded" in set(open_rows["source"])


def test_swept_parameters_link_to_their_sensitivity_range():
    register = _register().set_index("parameter")
    assert register.loc["electrification.ev.charger_kw", "sensitivity"] == "swept 3.6 to 11"
    assert register.loc["electrification.heat_pump.rated_kw", "sensitivity"] == "swept 2 to 3.5"
    assert register.loc["electrification.ev.annual_miles", "sensitivity"] == "not swept"
