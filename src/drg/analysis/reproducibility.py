"""Reproducibility check of a full run from the master seed (DRG-231).

A run is a function ``run(seed)`` that returns its outputs as ``{name: DataFrame}``.
The check runs it twice with the same seed and compares every output cell by cell, then
runs it once with a different seed. The same seed must give the same outputs; a different
seed must change the outputs that use randomness. An output that does not change with the
seed is listed, because it either has no random part or is not using the seed.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.report_io import update_run_report, write_report_table

Outputs = Mapping[str, pd.DataFrame]
RunFunction = Callable[[int], Outputs]

DEFAULT_RTOL = 0.0  # same seed on the same machine should be bit for bit
DEFAULT_ATOL = 0.0
IDENTICAL = "identical"
WITHIN_TOLERANCE = "within tolerance"
DIFFERENT = "different"
MISSING = "missing in one run"
