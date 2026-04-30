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
