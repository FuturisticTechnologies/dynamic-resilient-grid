"""Scenario grid coverage and monotonicity check (DRG-227).

The sensitivity grid holds one precomputed result for every pair of EV and heat-pump
adoption levels. Two properties are checked:

* **coverage** -- every pair of configured levels has exactly one row with its metrics filled in;
* **monotonicity** -- with one adoption held fixed, peak amplification and stress frequency
  never fall as the other adoption rises.

Each missing or non-monotonic point is listed with its likely cause. A fall no larger than
the run-to-run noise of the metric is kept in the list but marked as within noise, so it can
be told from a real fall.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.report_io import update_run_report, write_report_table
from drg.config import Config

EV, HP = "ev_adoption", "hp_adoption"
METRICS = ("peak_amplification_pct", "stress_frequency_pct")
TOLERANCE = 1e-9  # a fall smaller than this is rounding, not a fall
# run-to-run noise of each metric; a fall up to this size is marked as within noise
NOISE = {"peak_amplification_pct": 0.5, "stress_frequency_pct": 0.25}


def _rounded(grid: pd.DataFrame) -> pd.DataFrame:
    """Copy with the adoption columns rounded, so a level matches however it was written."""
    return grid.assign(**{EV: grid[EV].round(6), HP: grid[HP].round(6)})


def expected_points(ev_levels: list[float], hp_levels: list[float]) -> pd.DataFrame:
    """Every pair of the configured EV and heat-pump levels."""
    pairs = [(round(float(e), 6), round(float(h), 6)) for e in ev_levels for h in hp_levels]
    return pd.DataFrame(pairs, columns=[EV, HP])


def coverage_check(
    grid: pd.DataFrame, ev_levels: list[float], hp_levels: list[float], metrics: tuple[str, ...] = METRICS
) -> pd.DataFrame:
    """One row per expected point with its row count and status: present, missing or duplicate."""
    expected = expected_points(ev_levels, hp_levels)
    grid = _rounded(grid)
    counts = grid.groupby([EV, HP]).size().rename("rows").reset_index()
    empty = grid.assign(_empty=grid[list(metrics)].isna().any(axis=1)).groupby([EV, HP])["_empty"].any()
    table = expected.merge(counts, on=[EV, HP], how="left").merge(
        empty.reset_index(), on=[EV, HP], how="left"
    )
    table["rows"] = table["rows"].fillna(0).astype(int)
    table["empty_metric"] = table["_empty"].fillna(False).astype(bool)
    table = table.drop(columns="_empty")
    table["status"] = np.select([table["rows"] == 0, table["rows"] > 1], ["missing", "duplicate"], "present")
    return table


def point_causes(coverage: pd.DataFrame) -> pd.DataFrame:
    """Points that are missing, duplicated or have an empty metric, each with its likely cause."""
    problems = coverage[(coverage["status"] != "present") | coverage["empty_metric"]].copy()
    causes = []
    for row in problems.itertuples(index=False):
        if row.status == "missing":
            causes.append(
                "no precomputed row for this pair; the sweep did not reach it "
                "(check the sweep log and that the adoption levels match the configuration)"
            )
        elif row.status == "duplicate":
            causes.append(f"{row.rows} rows for one point; the sweep wrote it more than once")
        else:
            causes.append("a metric is empty; the run for this point did not finish")
    problems["cause"] = causes
    return problems.reset_index(drop=True)


def monotonic_violations(grid: pd.DataFrame, metric: str) -> pd.DataFrame:
    """Steps where ``metric`` falls as one adoption rises with the other held fixed."""
    rows = []
    for fixed, along in ((HP, EV), (EV, HP)):
        for level, part in grid.groupby(fixed):
            if part[along].nunique() < 2:
                continue  # one level on this axis: nothing to compare
            part = part.sort_values(along)
            values, steps = part[metric].to_numpy(dtype=float), part[along].to_numpy(dtype=float)
            for i in range(len(part) - 1):
                drop = values[i] - values[i + 1]
                if drop > TOLERANCE:
                    rows.append(
                        {
                            "metric": metric,
                            "axis": along,
                            "fixed_axis": fixed,
                            "fixed_level": float(level),
                            "from_level": steps[i],
                            "to_level": steps[i + 1],
                            "from_value": values[i],
                            "to_value": values[i + 1],
                            "drop": drop,
                        }
                    )
    columns = [
        "metric",
        "axis",
        "fixed_axis",
        "fixed_level",
        "from_level",
        "to_level",
        "from_value",
        "to_value",
        "drop",
    ]
    return pd.DataFrame(rows, columns=columns)


def _runs_at(grid: pd.DataFrame, ev: float, hp: float) -> float:
    """Monte Carlo runs behind a point; infinite when the grid does not record it."""
    if "monte_carlo_runs" not in grid.columns:
        return float("inf")
    rows = grid[np.isclose(grid[EV], ev) & np.isclose(grid[HP], hp)]
    return float(rows["monte_carlo_runs"].min()) if len(rows) else float("inf")


def explain_violation(row: Any, grid: pd.DataFrame) -> tuple[str, str]:
    """Severity (``within noise`` or ``real``) and the likely cause of one fall."""
    ev_from, hp_from = (
        (row.from_level, row.fixed_level) if row.axis == EV else (row.fixed_level, row.from_level)
    )
    ev_to, hp_to = (row.to_level, row.fixed_level) if row.axis == EV else (row.fixed_level, row.to_level)
    runs = min(_runs_at(grid, ev_from, hp_from), _runs_at(grid, ev_to, hp_to))
    noise = NOISE.get(row.metric, 0.0)
    if row.drop <= noise:
        extra = (
            "one Monte Carlo run per point, so sampling noise is the likely cause"
            if runs <= 1
            else ("more runs per point would narrow it")
        )
        return (
            "within noise",
            f"the fall of {row.drop:.3g} is no larger than the {noise:g} run-to-run noise; {extra}",
        )
    return "real", (
        f"the fall of {row.drop:.3g} exceeds the {noise:g} noise level; likely causes are adoption draws "
        "that are not nested between points (a lower adoption draws different households) or a threshold "
        "that moves with the scenario; check the seeds and that thresholds come from the baseline"
    )


def monotonicity_table(grid: pd.DataFrame, metrics: tuple[str, ...] = METRICS) -> pd.DataFrame:
    """All falls for the given metrics, each with its severity and likely cause."""
    parts = [monotonic_violations(grid, metric) for metric in metrics]
    table = pd.concat(parts, ignore_index=True)
    explained = [explain_violation(row, grid) for row in table.itertuples(index=False)]
    table["severity"] = [s for s, _ in explained]
    table["cause"] = [c for _, c in explained]
    return table


def levels_from_config(cfg: Config) -> tuple[list[float], list[float]]:
    """EV and heat-pump adoption levels the sweep was configured to cover."""
    electrification = cfg.electrification
    ev = [float(x) for x in electrification["ev"]["adoption_levels"]]
    hp = [float(x) for x in electrification["heat_pump"]["adoption_levels"]]
    return ev, hp


def write_grid_report(
    grid: pd.DataFrame,
    ev_levels: list[float],
    hp_levels: list[float],
    report_dir: str | Path,
    *,
    run_report: str | Path | None = None,
    period: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Write the coverage problems and the falls, and add the verdict to ``run_report.json``."""
    coverage = coverage_check(grid, ev_levels, hp_levels)
    problems = point_causes(coverage)
    falls = monotonicity_table(grid)
    write_report_table(problems, report_dir, "scenario_grid_coverage_problems")
    write_report_table(falls, report_dir, "scenario_grid_monotonicity")
    real = falls[falls["severity"] == "real"]
    summary = {
        "expected_points": int(len(coverage)),
        "present_points": int((coverage["status"] == "present").sum()),
        "problem_points": [[float(e), float(h)] for e, h in zip(problems[EV], problems[HP])],
        "falls": int(len(falls)),
        "real_falls": int(len(real)),
        "passed": bool(problems.empty and real.empty),
    }
    target = run_report or Path(report_dir) / "run_report.json"
    update_run_report(
        target, "scenario_grid_check", summary, period or {"start": "not dated", "end": "not dated"}
    )
    return {"coverage": coverage, "problems": problems, "falls": falls, "summary": summary}


def unexpected_points(grid: pd.DataFrame, ev_levels: list[float], hp_levels: list[float]) -> pd.DataFrame:
    """Adoption pairs present in the grid that are not in the configured levels."""
    expected = expected_points(ev_levels, hp_levels)
    seen = _rounded(grid)[[EV, HP]].drop_duplicates()
    merged = seen.merge(expected, on=[EV, HP], how="left", indicator=True)
    return merged[merged["_merge"] == "left_only"].drop(columns="_merge").reset_index(drop=True)
