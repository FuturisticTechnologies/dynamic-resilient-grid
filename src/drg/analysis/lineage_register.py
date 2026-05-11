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


def load_register(path: str | Path) -> pd.DataFrame:
    """The register with ``inputs`` as a list of step ids (a cell holds ids separated by semicolons)."""
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    return normalise_register(table)


def normalise_register(table: pd.DataFrame) -> pd.DataFrame:
    """Trim spaces, split ``inputs`` into a list and check the columns are there."""
    missing = [c for c in REGISTER_COLUMNS if c not in table.columns]
    if missing:
        raise ValueError(f"register is missing columns: {missing}")
    out = table[list(REGISTER_COLUMNS)].copy()
    for column in REGISTER_COLUMNS:
        out[column] = out[column].fillna("").astype(str).str.strip()
    out["inputs"] = out["inputs"].map(
        lambda cell: [p.strip() for p in cell.split(INPUT_SEPARATOR) if p.strip()]
    )
    return out


def validate_register(register: pd.DataFrame) -> list[str]:
    """Problems that stop a trace from being trusted; an empty list means the register is consistent."""
    problems = []
    ids = register["step_id"]
    if (ids == "").any():
        problems.append("a step has no step_id")
    for step_id in ids[ids.duplicated()].unique():
        problems.append(f"duplicate step_id {step_id}")
    for row in register.itertuples():
        if row.stage not in STAGES:
            problems.append(f"{row.step_id}: unknown stage {row.stage!r}")
        if row.provenance not in PROVENANCE_ORDER:
            problems.append(f"{row.step_id}: unknown provenance {row.provenance!r}")
        if row.status not in (OPEN, CLOSED):
            problems.append(f"{row.step_id}: status must be open or closed")
        if row.stage == "raw" and row.inputs:
            problems.append(f"{row.step_id}: a raw source cannot have inputs")
        if row.stage != "raw" and not row.inputs:
            problems.append(f"{row.step_id}: {row.stage} step has no inputs")
        for source in row.inputs:
            if source not in set(ids):
                problems.append(f"{row.step_id}: input {source} is not in the register")
    return problems
