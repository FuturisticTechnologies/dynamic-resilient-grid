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


def test_open_steps_overall_and_for_one_value():
    register = _register()
    assert open_steps(register) == ["ev_assumptions", "ev_load"]
    assert open_steps(register, "peak_kw") == []
    assert open_steps(register, "ev_peak_kw") == ["ev_load", "ev_assumptions"]


def test_unused_steps_and_provenance_counts():
    assert unused_steps(_register()) == ["old_extract"]
    counts = provenance_counts(_register()).set_index("provenance")["n_steps"]
    assert counts["measured"] == 2 and counts["assumed"] == 1 and counts["modelled"] == 2
    assert counts.sum() == 9


def test_steps_without_an_owner_or_a_reason():
    gaps = undocumented_steps(_register())
    assert gaps["step_id"].tolist() == ["ev_load", "ev_load"]
    assert gaps["problem"].tolist() == ["no owner", "open with no reason"]


def test_trace_table_has_one_row_per_dashboard_value():
    trace = trace_dashboard_values(_register()).set_index("dashboard_value")
    assert list(trace.index) == ["peak_kw", "ev_peak_kw"]
    assert trace.loc["ev_peak_kw", "weakest_provenance"] == "assumed"
    assert trace.loc["ev_peak_kw", "n_open_steps"] == 2
    assert trace.loc["peak_kw", "raw_sources"] == "lcl, weather"


def test_report_is_written_and_dated(tmp_path):
    result = write_lineage_report(_register(), tmp_path, run_date="2026-05-11")
    section = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))["lineage_register"]
    assert section["open_steps"] == ["ev_assumptions", "ev_load"]
    assert section["unused_steps"] == ["old_extract"]
    assert section["dashboard_values_depending_on_assumed"] == ["ev_peak_kw"]
    assert section["data_period"] == {"start": "2026-05-11", "end": "2026-05-11"}
    assert (tmp_path / "lineage_provenance_counts.csv").exists()
    assert result["summary"]["n_undocumented"] == 2


def test_an_inconsistent_register_is_not_reported(tmp_path):
    rows = [list(r) for r in ROWS]
    rows[4][3] = "clean; nothing"
    with pytest.raises(ValueError, match="not consistent"):
        write_lineage_report(_register(rows), tmp_path, run_date="2026-05-11")
