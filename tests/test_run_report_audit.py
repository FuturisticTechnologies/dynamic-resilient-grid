"""Run report completeness audit (DRG-232)."""

from __future__ import annotations

import copy
import json

import pandas as pd
import pytest

from drg.analysis.run_report_audit import (
    INCOMPLETE,
    MISSING,
    PRESENT,
    audit_run_report,
    check_config_stamp,
    check_parameter_audit,
    check_provenance,
    check_run_dates,
    completeness,
    load_run_report,
    unexpected_sources,
    write_run_report_audit,
)

SOURCES = ("lcl", "weather")

COMPLETE = {
    "config_stamp": {
        "master_seed": 42,
        "config_hash": "ab12cd",
        "package_version": "0.1.0",
        "run_started": "2026-02-02T10:00:00",
    },
    "provenance": {"lcl": {"n_records": 1000}, "weather": {"n_records": 24}},
    "parameter_audit": {"status": "passed", "n_parameters": 30, "n_unsourced": 0},
    "peak_timing": {"data_period": {"start": "2012-01-01", "end": "2013-12-31"}},
}


def _status(rows, item):
    return {r["item"]: r["status"] for r in rows}[item]


def test_complete_stamp_is_present():
    rows = check_config_stamp(COMPLETE)
    assert {r["status"] for r in rows} == {PRESENT}
    assert len(rows) == 4


def test_stamp_with_a_missing_and_an_empty_key():
    report = copy.deepcopy(COMPLETE)
    del report["config_stamp"]["config_hash"]
    report["config_stamp"]["package_version"] = ""
    rows = check_config_stamp(report)
    assert _status(rows, "config_stamp.config_hash") == MISSING
    assert _status(rows, "config_stamp.package_version") == INCOMPLETE
    assert _status(rows, "config_stamp.master_seed") == PRESENT


def test_no_stamp_at_all():
    assert check_config_stamp({})[0]["status"] == MISSING


def test_provenance_counts_zero_and_missing_sources():
    report = copy.deepcopy(COMPLETE)
    report["provenance"]["weather"] = {"n_records": 0}
    report["provenance"]["ev_assumptions"] = 5
    rows = check_provenance(report, ("lcl", "weather", "carbon_intensity"))
    assert _status(rows, "provenance.lcl") == PRESENT
    assert _status(rows, "provenance.weather") == INCOMPLETE
    assert _status(rows, "provenance.carbon_intensity") == MISSING
    assert _status(rows, "provenance.other_sources") == PRESENT
    assert unexpected_sources(report, SOURCES) == ["ev_assumptions"]


def test_parameter_audit_open_items_are_incomplete():
    report = copy.deepcopy(COMPLETE)
    report["parameter_audit"]["n_unsourced"] = 3
    rows = check_parameter_audit(report)
    assert _status(rows, "parameter_audit.open_items") == INCOMPLETE
    assert _status(rows, "parameter_audit.n_parameters") == PRESENT


def test_unknown_audit_status_is_incomplete():
    report = copy.deepcopy(COMPLETE)
    report["parameter_audit"]["status"] = "ok"
    assert _status(check_parameter_audit(report), "parameter_audit.status") == INCOMPLETE


def test_dates_must_be_present_and_in_order():
    report = copy.deepcopy(COMPLETE)
    report["forecast"] = {"rows": 10}
    report["stress"] = {"data_period": {"start": "2013-12-31", "end": "2013-01-01"}}
    report["demand"] = {"data_period": {"start": "never"}}
    rows = check_run_dates(report)
    assert _status(rows, "peak_timing.data_period") == PRESENT
    assert _status(rows, "forecast.data_period") == MISSING
    assert _status(rows, "stress.data_period") == INCOMPLETE
    assert _status(rows, "demand.data_period") == INCOMPLETE


def test_report_without_analyst_sections_is_flagged():
    assert check_run_dates({"config_stamp": {}})[0]["status"] == MISSING
