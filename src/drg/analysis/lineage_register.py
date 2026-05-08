"""Data lineage register from raw source to dashboard value (DRG-235).

The register has one row per step that makes a value: a raw source, a cleaning or
aggregation step, a model output, a dashboard value. Each step names the steps it reads
(``inputs``), carries a provenance label, and says whether it is still open (not
documented or not checked). From the register the module traces any dashboard value back to
its raw sources, finds the open steps on the way, and reports the weakest provenance label
that the value depends on.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from drg.analysis.report_io import update_run_report, write_report_table

REGISTER_COLUMNS = ("step_id", "stage", "description", "inputs", "provenance", "status", "owner", "note")
STAGES = ("raw", "clean", "aggregate", "model", "dashboard")
# strongest first; a value is only as strong as the weakest label in its lineage
PROVENANCE_ORDER = ("measured", "published", "derived", "modelled", "assumed")
OPEN = "open"
CLOSED = "closed"
INPUT_SEPARATOR = ";"
