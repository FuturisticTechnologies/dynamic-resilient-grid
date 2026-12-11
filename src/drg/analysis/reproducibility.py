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


def frame_digest(frame: pd.DataFrame) -> str:
    """SHA-256 of the table content: column names, dtypes and values in row order."""
    hasher = hashlib.sha256()
    hasher.update("|".join(f"{c}:{frame[c].dtype}" for c in frame.columns).encode("utf-8"))
    hasher.update(pd.util.hash_pandas_object(frame, index=False).to_numpy().tobytes())
    return hasher.hexdigest()


def cell_differences(
    left: pd.DataFrame, right: pd.DataFrame, rtol: float = DEFAULT_RTOL, atol: float = DEFAULT_ATOL
) -> dict[str, Any]:
    """Number of differing cells and the largest absolute and relative difference.

    Tables with different shapes or columns are different without a cell count.
    """
    if list(left.columns) != list(right.columns) or left.shape != right.shape:
        return {
            "same_shape": False,
            "n_cells": int(left.size),
            "n_different": None,
            "max_abs_diff": None,
            "max_rel_diff": None,
        }
    different = 0
    max_abs = 0.0
    max_rel = 0.0
    for column in left.columns:
        a, b = left[column].reset_index(drop=True), right[column].reset_index(drop=True)
        if pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(b):
            av, bv = a.to_numpy(dtype=float), b.to_numpy(dtype=float)
            both_nan = np.isnan(av) & np.isnan(bv)
            close = np.isclose(av, bv, rtol=rtol, atol=atol, equal_nan=True) | both_nan
            different += int((~close).sum())
            diff = np.abs(av - bv)[~both_nan]
            if diff.size:
                max_abs = max(max_abs, float(np.nanmax(diff)))
                scale = np.maximum(np.abs(av), np.abs(bv))[~both_nan]
                with np.errstate(divide="ignore", invalid="ignore"):
                    rel = np.where(scale > 0, diff / scale, 0.0)
                max_rel = max(max_rel, float(np.nanmax(rel)))
        else:
            equal = (a == b) | (a.isna() & b.isna())
            different += int((~equal).sum())
    return {
        "same_shape": True,
        "n_cells": int(left.size),
        "n_different": different,
        "max_abs_diff": max_abs,
        "max_rel_diff": max_rel,
    }


def compare_outputs(
    first: Outputs, second: Outputs, rtol: float = DEFAULT_RTOL, atol: float = DEFAULT_ATOL
) -> pd.DataFrame:
    """One row per output name found in either run, with its status and differences."""
    rows = []
    for name in sorted(set(first) | set(second)):
        if name not in first or name not in second:
            rows.append(
                {
                    "output": name,
                    "status": MISSING,
                    "n_cells": None,
                    "n_different": None,
                    "max_abs_diff": None,
                    "max_rel_diff": None,
                }
            )
            continue
        stats = cell_differences(first[name], second[name], rtol, atol)
        if not stats["same_shape"]:
            status = DIFFERENT
        elif frame_digest(first[name]) == frame_digest(second[name]):
            status = IDENTICAL
        elif stats["n_different"] == 0:
            status = WITHIN_TOLERANCE
        else:
            status = DIFFERENT
        rows.append(
            {"output": name, "status": status, **{k: v for k, v in stats.items() if k != "same_shape"}}
        )
    return pd.DataFrame(rows)


def same_seed_check(
    run: RunFunction, seed: int, rtol: float = DEFAULT_RTOL, atol: float = DEFAULT_ATOL
) -> pd.DataFrame:
    """Run ``run(seed)`` twice and compare every output."""
    first = run(seed)
    second = run(seed)
    table = compare_outputs(first, second, rtol, atol)
    table.insert(0, "check", "same seed")
    return table


def other_seed_check(
    run: RunFunction, seed: int, other_seed: int, baseline: Outputs | None = None
) -> pd.DataFrame:
    """Compare ``run(seed)`` with ``run(other_seed)``; an output that did not change is flagged.

    Outputs that do not use randomness (for example the cleaned input) legitimately stay the same,
    so ``seed_insensitive`` is a list to read, not a failure.
    """
    if other_seed == seed:
        raise ValueError("the second seed must differ from the master seed")
    first = baseline if baseline is not None else run(seed)
    table = compare_outputs(first, run(other_seed))
    table.insert(0, "check", "different seed")
    table["seed_insensitive"] = table["status"] == IDENTICAL
    return table


def verdict(same_seed: pd.DataFrame, other_seed: pd.DataFrame) -> dict[str, Any]:
    """Reproducible when every output is unchanged by a repeat run; seed is used when some output moved."""
    failed = same_seed[same_seed["status"].isin([DIFFERENT, MISSING])]["output"].tolist()
    moved = other_seed[other_seed["status"] == DIFFERENT]["output"].tolist()
    return {
        "reproducible": not failed,
        "outputs_that_changed_on_repeat": failed,
        "seed_has_an_effect": bool(moved),
        "outputs_that_changed_with_seed": moved,
        "seed_insensitive_outputs": other_seed[other_seed["seed_insensitive"]]["output"].tolist(),
    }


def sub_seeds(master_seed: int, names: list[str]) -> dict[str, int]:
    """A stable seed per stage name from the master seed, independent of the order of ``names``."""
    if len(set(names)) != len(names):
        raise ValueError("stage names must be unique")
    ordered = sorted(names)
    children = np.random.SeedSequence(master_seed).spawn(len(ordered))
    return {name: int(child.generate_state(1)[0]) for name, child in zip(ordered, children)}


def reproducibility_report(
    run: RunFunction,
    master_seed: int,
    report_dir: str | Path,
    *,
    other_seed: int | None = None,
    rtol: float = DEFAULT_RTOL,
    atol: float = DEFAULT_ATOL,
    run_date: str | None = None,
    run_report: str | Path | None = None,
) -> dict[str, Any]:
    """Same-seed twice, then a different seed; write both tables and a ``reproducibility`` run report section.

    ``run_date`` (YYYY-MM-DD) is the day of the run; it defaults to today.
    """
    other = master_seed + 1 if other_seed is None else other_seed
    baseline = run(master_seed)
    same = compare_outputs(baseline, run(master_seed), rtol, atol)
    same.insert(0, "check", "same seed")
    different = other_seed_check(run, master_seed, other, baseline=baseline)
    write_report_table(same, report_dir, "reproducibility_same_seed")
    write_report_table(different, report_dir, "reproducibility_other_seed")
    summary = {
        "master_seed": master_seed,
        "other_seed": other,
        "rtol": rtol,
        "atol": atol,
        **verdict(same, different),
    }
    day = run_date or pd.Timestamp.now().date().isoformat()
    period = {"start": day, "end": day}
    update_run_report(run_report or Path(report_dir) / "run_report.json", "reproducibility", summary, period)
    return {"same_seed": same, "other_seed": different, "summary": summary}


def load_output_folder(folder: str | Path) -> dict[str, pd.DataFrame]:
    """Every CSV and parquet file in ``folder`` as a table named by its file stem."""
    outputs: dict[str, pd.DataFrame] = {}
    for path in sorted(Path(folder).iterdir()):
        if path.suffix == ".csv":
            outputs[path.stem] = pd.read_csv(path)
        elif path.suffix == ".parquet":
            outputs[path.stem] = pd.read_parquet(path)
    return outputs


def describe_verdict(summary: Mapping[str, Any]) -> str:
    """One paragraph for the run report."""
    if summary["reproducible"]:
        text = f"Two runs with seed {summary['master_seed']} gave the same outputs."
    else:
        text = (
            "Runs with the same seed differ in: " + ", ".join(summary["outputs_that_changed_on_repeat"]) + "."
        )
    if summary["seed_has_an_effect"]:
        n_moved = len(summary["outputs_that_changed_with_seed"])
        text += f" Seed {summary['other_seed']} changed {n_moved} output(s)."
    else:
        text += " Changing the seed changed nothing, so the seed may not be reaching the random steps."
    return text
