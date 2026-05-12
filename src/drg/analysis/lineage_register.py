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


def upstream_steps(register: pd.DataFrame, step_id: str) -> list[str]:
    """``step_id`` and every step it reads, directly or not, nearest first. A cycle is an error."""
    inputs = dict(zip(register["step_id"], register["inputs"]))
    if step_id not in inputs:
        raise KeyError(f"unknown step {step_id}")
    order: list[str] = []
    seen: set[str] = set()
    queue = [step_id]
    while queue:
        current = queue.pop(0)
        if current in seen:
            continue
        seen.add(current)
        order.append(current)
        queue.extend(inputs.get(current, []))
    if _has_cycle(inputs, step_id):
        raise ValueError(f"lineage of {step_id} contains a cycle")
    return order


def _has_cycle(inputs: dict[str, list[str]], start: str) -> bool:
    """Depth first search with a path stack."""
    state: dict[str, int] = {}

    def visit(node: str) -> bool:
        state[node] = 1
        for nxt in inputs.get(node, []):
            if state.get(nxt) == 1 or (nxt not in state and nxt in inputs and visit(nxt)):
                return True
        state[node] = 2
        return False

    return visit(start)


def raw_sources(register: pd.DataFrame, step_id: str) -> list[str]:
    """Step ids of the raw sources in the lineage of ``step_id``."""
    stage = dict(zip(register["step_id"], register["stage"]))
    return sorted(s for s in upstream_steps(register, step_id) if stage.get(s) == "raw")


def weakest_provenance(register: pd.DataFrame, step_id: str) -> str:
    """The weakest label among the steps ``step_id`` depends on (assumed is weaker than modelled)."""
    label = dict(zip(register["step_id"], register["provenance"]))
    ranks = [
        PROVENANCE_ORDER.index(label[s])
        for s in upstream_steps(register, step_id)
        if label[s] in PROVENANCE_ORDER
    ]
    return PROVENANCE_ORDER[max(ranks)] if ranks else "unknown"


def open_steps(register: pd.DataFrame, step_id: str | None = None) -> list[str]:
    """Open steps in the whole register, or only those a given value depends on."""
    status = dict(zip(register["step_id"], register["status"]))
    scope = register["step_id"].tolist() if step_id is None else upstream_steps(register, step_id)
    return [s for s in scope if status[s] == OPEN]


def trace_dashboard_values(register: pd.DataFrame) -> pd.DataFrame:
    """For each dashboard step: raw sources, depth, weakest provenance label and the open steps behind it."""
    rows = []
    for row in register[register["stage"] == "dashboard"].itertuples():
        chain = upstream_steps(register, row.step_id)
        rows.append(
            {
                "dashboard_value": row.step_id,
                "description": row.description,
                "n_steps": len(chain),
                "raw_sources": ", ".join(raw_sources(register, row.step_id)),
                "weakest_provenance": weakest_provenance(register, row.step_id),
                "n_open_steps": len(open_steps(register, row.step_id)),
                "open_steps": ", ".join(open_steps(register, row.step_id)),
            }
        )
    return pd.DataFrame(rows)


def unused_steps(register: pd.DataFrame) -> list[str]:
    """Steps that are not in the lineage of any dashboard value; usually dead code or a missing link."""
    used: set[str] = set()
    for step_id in register.loc[register["stage"] == "dashboard", "step_id"]:
        used.update(upstream_steps(register, step_id))
    return [
        s
        for s in register["step_id"]
        if s not in used and s not in set(register.loc[register["stage"] == "dashboard", "step_id"])
    ]


def undocumented_steps(register: pd.DataFrame) -> pd.DataFrame:
    """Steps with no owner, and open steps with no note saying why they are open."""
    no_owner = register[register["owner"] == ""].assign(problem="no owner")
    no_reason = register[(register["status"] == OPEN) & (register["note"] == "")].assign(
        problem="open with no reason"
    )
    return pd.concat([no_owner, no_reason])[["step_id", "stage", "problem"]].reset_index(drop=True)


def write_lineage_report(
    register: pd.DataFrame,
    report_dir: str | Path,
    *,
    run_date: str,
    run_report: str | Path | None = None,
) -> dict[str, Any]:
    """Write the trace and open-step tables and add a ``lineage_register`` section to the run report.

    The register must be consistent first (see ``validate_register``); ``run_date`` is YYYY-MM-DD.
    """
    problems = validate_register(register)
    if problems:
        raise ValueError("register is not consistent: " + "; ".join(problems))
    trace = trace_dashboard_values(register)
    gaps = undocumented_steps(register)
    write_report_table(trace, report_dir, "lineage_dashboard_values")
    write_report_table(
        register.assign(inputs=register["inputs"].map(INPUT_SEPARATOR.join)), report_dir, "lineage_register"
    )
    write_report_table(gaps, report_dir, "lineage_undocumented_steps")
    write_report_table(provenance_counts(register), report_dir, "lineage_provenance_counts")
    summary = {
        "n_steps": int(len(register)),
        "n_dashboard_values": int(len(trace)),
        "n_open_steps": len(open_steps(register)),
        "open_steps": open_steps(register),
        "unused_steps": unused_steps(register),
        "dashboard_values_depending_on_assumed": trace.loc[
            trace["weakest_provenance"] == "assumed", "dashboard_value"
        ].tolist(),
        "n_undocumented": int(len(gaps)),
    }
    update_run_report(
        run_report or Path(report_dir) / "run_report.json",
        "lineage_register",
        summary,
        {"start": run_date, "end": run_date},
    )
    return {"trace": trace, "undocumented": gaps, "summary": summary}


def provenance_counts(register: pd.DataFrame) -> pd.DataFrame:
    """Number of steps for each provenance label, in the order from strongest to weakest."""
    counts = register["provenance"].value_counts()
    return pd.DataFrame(
        {"provenance": list(PROVENANCE_ORDER), "n_steps": [int(counts.get(p, 0)) for p in PROVENANCE_ORDER]}
    )
