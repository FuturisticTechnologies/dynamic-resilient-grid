"""Neighbourhood ranking stability across scenarios (DRG-233).

Neighbourhoods are ranked by how often they are under stress (rank 1 is the most often
stressed). The check asks whether that ranking holds when the scenario changes (for example
EV and heat pump uptake): rank correlation with the baseline scenario, how many of the top
neighbourhoods stay in the top group, and how far each neighbourhood moves.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.report_io import update_run_report, write_report_table

BASELINE = "baseline"
TOP_FRACTION = 0.2  # the top group is the most stressed fifth of the neighbourhoods
MIN_NEIGHBOURHOODS = 5
STABLE_RHO = 0.9  # rank correlation at or above this counts as a stable ranking
SCENARIO_COLUMN = "scenario"
FREQUENCY_COLUMN = "stress_frequency"
