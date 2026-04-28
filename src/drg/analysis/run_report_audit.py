"""Run report completeness audit (DRG-232).

A reader of ``run_report.json`` should be able to tell which configuration, which data and
which parameters a number came from. The audit reads the report and lists, for each item
that must be there, whether it is present, incomplete or missing:

* the config stamp (seed, config hash, package version, run time),
* the provenance counts for every data source,
* the parameter audit result,
* the dates of the data behind every section of the report.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pandas as pd

from drg.analysis.report_io import update_run_report, write_report_table

PRESENT = "present"
INCOMPLETE = "incomplete"
MISSING = "missing"

CONFIG_STAMP_KEYS = ("master_seed", "config_hash", "package_version", "run_started")
DEFAULT_SOURCES = ("lcl", "weather", "ev_assumptions", "heat_pump_assumptions", "carbon_intensity")
PARAMETER_AUDIT_KEYS = ("status", "n_parameters", "n_unsourced")
