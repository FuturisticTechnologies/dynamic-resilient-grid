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
