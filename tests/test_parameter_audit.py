"""Planning-range audit of derived figures (DRG-149)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
import yaml

from drg.analysis.parameter_audit import (
    IN_RANGE,
    NOT_APPLICABLE,
    OUT_OF_RANGE,
    PlanningRange,
    audit_figures,
    audit_grid,
    audit_warnings,
    load_planning_ranges,
)

CONFIG = Path(__file__).resolve().parents[1] / "configs" / "config.yaml"


@pytest.fixture
def ranges():
    return {
        "ev_admd_kw": PlanningRange("ev_admd_kw", 1.0, 2.5, "test source"),
        "heat_pump_admd_kw": PlanningRange("heat_pump_admd_kw", 0.5, 2.0, "test source"),
    }


def _status(table, figure):
    return table.loc[table["figure"] == figure, "status"].item()


def test_value_inside_range_is_in_range(ranges):
    table = audit_figures({"ev_admd_kw": 1.8, "ev_adoption": 0.4}, ranges)
    assert _status(table, "ev_admd_kw") == IN_RANGE


def test_bounds_are_inclusive(ranges):
    table = audit_figures({"ev_admd_kw": 2.5, "ev_adoption": 0.4}, ranges)
    assert _status(table, "ev_admd_kw") == IN_RANGE


def test_value_outside_range_is_flagged_and_unchanged(ranges):
    table = audit_figures({"ev_admd_kw": 3.4, "ev_adoption": 0.8}, ranges)
    assert _status(table, "ev_admd_kw") == OUT_OF_RANGE
    assert table.loc[table["figure"] == "ev_admd_kw", "value"].item() == pytest.approx(3.4)


def test_unadopted_technology_is_not_applicable(ranges):
    table = audit_figures({"ev_admd_kw": 0.0, "ev_adoption": 0.0}, ranges)
    assert _status(table, "ev_admd_kw") == NOT_APPLICABLE


def test_missing_value_is_not_applicable(ranges):
    table = audit_figures({"heat_pump_admd_kw": float("nan"), "hp_adoption": 0.3}, ranges)
    assert _status(table, "heat_pump_admd_kw") == NOT_APPLICABLE


def test_heat_pump_figure_uses_heat_pump_adoption(ranges):
    table = audit_figures({"heat_pump_admd_kw": 0.2, "ev_adoption": 0.5, "hp_adoption": 0.0}, ranges)
    assert _status(table, "heat_pump_admd_kw") == NOT_APPLICABLE


def test_warning_names_the_figure_range_and_source(ranges):
    table = audit_figures({"ev_admd_kw": 3.4, "ev_adoption": 0.8}, ranges)
    (message,) = audit_warnings(table)
    assert "ev_admd_kw" in message
    assert "3.40" in message
    assert "1-2.5" in message
    assert "test source" in message


def test_no_warnings_when_everything_is_in_range_or_not_applicable(ranges):
    table = audit_figures({"ev_admd_kw": 1.5, "ev_adoption": 0.4, "heat_pump_admd_kw": 9.0}, ranges)
    assert audit_warnings(table) == []


def test_grid_audit_labels_each_scenario(ranges):
    grid = pd.DataFrame(
        [
            {"label": "EV20_HP0", "ev_adoption": 0.2, "hp_adoption": 0.0, "ev_admd_kw": 1.2},
            {"label": "EV80_HP0", "ev_adoption": 0.8, "hp_adoption": 0.0, "ev_admd_kw": 4.0},
        ]
    )
    table = audit_grid(grid, ranges)
    ev_rows = table[table["figure"] == "ev_admd_kw"].set_index("label")
    assert ev_rows.loc["EV20_HP0", "status"] == IN_RANGE
    assert ev_rows.loc["EV80_HP0", "status"] == OUT_OF_RANGE


def test_configured_ranges_load_with_sources():
    section = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))["electrification"]["planning_ranges"]
    loaded = load_planning_ranges(section)
    assert set(loaded) == {"ev_admd_kw", "heat_pump_admd_kw", "ev_kwh_per_car_per_day"}
    assert all(r.source for r in loaded.values())
    assert all(r.lower <= r.upper for r in loaded.values())


def test_inverted_range_is_rejected():
    with pytest.raises(ValueError, match="above upper"):
        load_planning_ranges({"ev_admd_kw": {"lower": 3.0, "upper": 1.0, "source": "x"}})


def test_range_without_source_is_rejected():
    with pytest.raises(ValueError, match="no source"):
        load_planning_ranges({"ev_admd_kw": {"lower": 1.0, "upper": 2.0, "source": "  "}})


def test_unknown_figure_is_rejected():
    with pytest.raises(ValueError, match="unknown figure"):
        load_planning_ranges({"pv_admd_kw": {"lower": 1.0, "upper": 2.0, "source": "x"}})


def test_missing_adoption_key_counts_as_not_adopted(ranges):
    table = audit_figures({"ev_admd_kw": 4.0}, ranges)
    assert _status(table, "ev_admd_kw") == NOT_APPLICABLE


def test_none_value_is_not_applicable(ranges):
    table = audit_figures({"ev_admd_kw": None, "ev_adoption": 0.4}, ranges)
    assert _status(table, "ev_admd_kw") == NOT_APPLICABLE


def test_empty_grid_gives_empty_audit(ranges):
    table = audit_grid(pd.DataFrame(), ranges)
    assert table.empty
    assert list(table.columns)[0] == "label"
