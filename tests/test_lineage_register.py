"""Data lineage register (DRG-235)."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from drg.analysis.lineage_register import (
    normalise_register,
    open_steps,
    provenance_counts,
    raw_sources,
    trace_dashboard_values,
    undocumented_steps,
    unused_steps,
    upstream_steps,
    validate_register,
    weakest_provenance,
    write_lineage_report,
)

COLUMNS = ["step_id", "stage", "description", "inputs", "provenance", "status", "owner", "note"]
ROWS = [
    ["lcl", "raw", "smart meter readings", "", "measured", "closed", "data", ""],
    ["weather", "raw", "hourly temperature", "", "measured", "closed", "data", ""],
    [
        "ev_assumptions",
        "raw",
        "EV uptake and charging",
        "",
        "assumed",
        "open",
        "analyst",
        "no published source yet",
    ],
    ["clean", "clean", "outliers and gaps handled", "lcl", "derived", "closed", "data", ""],
    [
        "hh_demand",
        "aggregate",
        "household demand by half-hour",
        "clean; weather",
        "derived",
        "closed",
        "data",
        "",
    ],
    ["ev_load", "model", "EV load profile", "hh_demand; ev_assumptions", "modelled", "open", "", ""],
    ["peak_kw", "dashboard", "winter peak demand", "hh_demand", "derived", "closed", "bi", ""],
    ["ev_peak_kw", "dashboard", "winter peak with EVs", "ev_load", "modelled", "closed", "bi", ""],
    ["old_extract", "clean", "unused extract", "lcl", "derived", "closed", "data", ""],
]


def _register(rows=ROWS) -> pd.DataFrame:
    return normalise_register(pd.DataFrame(rows, columns=COLUMNS))


def test_inputs_become_lists_and_spaces_are_trimmed():
    register = _register().set_index("step_id")
    assert register.loc["hh_demand", "inputs"] == ["clean", "weather"]
    assert register.loc["lcl", "inputs"] == []


def test_missing_columns_are_an_error():
    with pytest.raises(ValueError, match="missing columns"):
        normalise_register(pd.DataFrame({"step_id": ["a"]}))


def test_consistent_register_has_no_problems():
    assert validate_register(_register()) == []


def test_problems_are_named():
    rows = [list(r) for r in ROWS]
    rows[3][1] = "wash"  # unknown stage
    rows[4][3] = "clean; nothing"  # input not in the register
    rows[0][3] = "weather"  # a raw source with an input
    rows[1][4] = "guess"  # unknown label
    rows.append(list(rows[0]))  # duplicate id
    problems = "\n".join(validate_register(_register(rows)))
    for expected in (
        "unknown stage",
        "input nothing is not in the register",
        "cannot have inputs",
        "unknown provenance",
        "duplicate step_id lcl",
    ):
        assert expected in problems


def test_upstream_steps_are_nearest_first_and_complete():
    chain = upstream_steps(_register(), "ev_peak_kw")
    assert chain[0] == "ev_peak_kw"
    assert chain[1] == "ev_load"
    assert set(chain) == {"ev_peak_kw", "ev_load", "hh_demand", "ev_assumptions", "clean", "weather", "lcl"}


def test_raw_sources_behind_each_dashboard_value():
    assert raw_sources(_register(), "peak_kw") == ["lcl", "weather"]
    assert raw_sources(_register(), "ev_peak_kw") == ["ev_assumptions", "lcl", "weather"]


def test_weakest_provenance_follows_the_lineage():
    register = _register()
    assert weakest_provenance(register, "peak_kw") == "derived"
    assert weakest_provenance(register, "ev_peak_kw") == "assumed"


def test_unknown_step_and_cycle_are_errors():
    with pytest.raises(KeyError):
        upstream_steps(_register(), "nothing")
    rows = [list(r) for r in ROWS]
    rows[3][3] = "peak_kw"  # clean now reads a dashboard value that reads clean
    with pytest.raises(ValueError, match="cycle"):
        upstream_steps(_register(rows), "peak_kw")
