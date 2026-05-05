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


def validate_frequencies(frequencies: pd.DataFrame) -> pd.DataFrame:
    """Columns, one row per scenario and neighbourhood, values between 0 and 1."""
    needed = {SCENARIO_COLUMN, "neighbourhood_id", FREQUENCY_COLUMN}
    missing = needed - set(frequencies.columns)
    if missing:
        raise ValueError(f"missing columns: {sorted(missing)}")
    if frequencies.duplicated([SCENARIO_COLUMN, "neighbourhood_id"]).any():
        raise ValueError("more than one row for a scenario and neighbourhood")
    if frequencies[FREQUENCY_COLUMN].isna().any():
        raise ValueError("stress_frequency has missing values")
    if not frequencies[FREQUENCY_COLUMN].between(0.0, 1.0).all():
        raise ValueError("stress_frequency must be between 0 and 1")
    return frequencies


def rank_table(frequencies: pd.DataFrame) -> pd.DataFrame:
    """Neighbourhoods by scenario: the rank of each (1 = most often stressed, ties share the lowest rank)."""
    wide = validate_frequencies(frequencies).pivot(
        index="neighbourhood_id", columns=SCENARIO_COLUMN, values=FREQUENCY_COLUMN
    )
    return wide.rank(ascending=False, method="min")


def common_neighbourhoods(frequencies: pd.DataFrame) -> pd.DataFrame:
    """Keep neighbourhoods that appear in every scenario; fewer than five is an error."""
    counts = frequencies.groupby("neighbourhood_id")[SCENARIO_COLUMN].nunique()
    keep = counts[counts == frequencies[SCENARIO_COLUMN].nunique()].index
    if len(keep) < MIN_NEIGHBOURHOODS:
        raise ValueError(f"only {len(keep)} neighbourhood(s) are in every scenario")
    return frequencies[frequencies["neighbourhood_id"].isin(keep)]


def spearman(a: pd.Series, b: pd.Series) -> float:
    """Pearson correlation of the average ranks; NaN when either side has no spread."""
    ra, rb = a.rank(method="average"), b.rank(method="average")
    if ra.std(ddof=0) == 0 or rb.std(ddof=0) == 0:
        return float("nan")
    return float(np.corrcoef(ra, rb)[0, 1])


def kendall(a: pd.Series, b: pd.Series) -> float:
    """Kendall tau-a: concordant minus discordant pairs over all pairs."""
    x, y = a.to_numpy(dtype=float), b.to_numpy(dtype=float)
    n = len(x)
    if n < 2:
        return float("nan")
    sign = np.sign(x[:, None] - x[None, :]) * np.sign(y[:, None] - y[None, :])
    return float(sign[np.triu_indices(n, k=1)].sum() / (n * (n - 1) / 2))


def top_group(frequency: pd.Series, fraction: float = TOP_FRACTION) -> set[str]:
    """The ceil(fraction * n) neighbourhoods with the highest frequency (at least one)."""
    size = max(1, int(np.ceil(fraction * len(frequency))))
    return set(frequency.sort_values(ascending=False, kind="stable").head(size).index)


def stability_table(frequencies: pd.DataFrame, baseline: str = BASELINE) -> pd.DataFrame:
    """Per scenario: Spearman rho, Kendall tau, top-group overlap and the largest rank move."""
    data = common_neighbourhoods(validate_frequencies(frequencies))
    wide = data.pivot(index="neighbourhood_id", columns=SCENARIO_COLUMN, values=FREQUENCY_COLUMN)
    if baseline not in wide.columns:
        raise ValueError(f"baseline scenario {baseline!r} not in the data")
    ranks = wide.rank(ascending=False, method="min")
    base_top = top_group(wide[baseline])
    rows = []
    for scenario in wide.columns:
        if scenario == baseline:
            continue
        top = top_group(wide[scenario])
        move = (ranks[scenario] - ranks[baseline]).abs()
        rows.append(
            {
                "scenario": scenario,
                "n_neighbourhoods": int(len(wide)),
                "spearman_rho": spearman(wide[baseline], wide[scenario]),
                "kendall_tau": kendall(wide[baseline], wide[scenario]),
                "top_group_size": len(base_top),
                "top_group_overlap": len(base_top & top) / len(base_top),
                "max_rank_move": int(move.max()),
                "mean_rank_move": float(move.mean()),
            }
        )
    table = pd.DataFrame(rows)
    table["stable"] = table["spearman_rho"] >= STABLE_RHO
    return table


def rank_range(frequencies: pd.DataFrame) -> pd.DataFrame:
    """Best rank, worst rank and the spread per neighbourhood over every scenario, most variable first."""
    ranks = rank_table(common_neighbourhoods(frequencies))
    out = pd.DataFrame({"best_rank": ranks.min(axis=1), "worst_rank": ranks.max(axis=1)})
    out["rank_spread"] = out["worst_rank"] - out["best_rank"]
    out["median_rank"] = ranks.median(axis=1)
    return out.sort_values(["rank_spread", "median_rank"], ascending=[False, True]).reset_index()


def always_in_top_group(frequencies: pd.DataFrame, fraction: float = TOP_FRACTION) -> list[str]:
    """Neighbourhoods in the top group of every scenario, for targeting that does not depend on the scenario."""
    data = common_neighbourhoods(validate_frequencies(frequencies))
    wide = data.pivot(index="neighbourhood_id", columns=SCENARIO_COLUMN, values=FREQUENCY_COLUMN)
    groups = [top_group(wide[c], fraction) for c in wide.columns]
    return sorted(set.intersection(*groups))


def write_ranking_report(
    frequencies: pd.DataFrame,
    report_dir: str | Path,
    *,
    period: dict[str, str],
    baseline: str = BASELINE,
    run_report: str | Path | None = None,
) -> dict[str, Any]:
    """Write the stability, rank range and rank tables and add a ``ranking_stability`` section.

    ``period`` is the start and end date of the data behind the stress frequencies.
    """
    stability = stability_table(frequencies, baseline)
    ranges = rank_range(frequencies)
    ranks = rank_table(common_neighbourhoods(frequencies)).reset_index()
    write_report_table(stability, report_dir, "ranking_stability_by_scenario")
    write_report_table(ranges, report_dir, "ranking_rank_range")
    write_report_table(ranks, report_dir, "ranking_by_scenario")
    summary = {
        "baseline": baseline,
        "n_scenarios_compared": int(len(stability)),
        "n_neighbourhoods_compared": int(ranks.shape[0]),
        "n_neighbourhoods_left_out": int(frequencies["neighbourhood_id"].nunique() - ranks.shape[0]),
        "min_spearman_rho": float(stability["spearman_rho"].min()),
        "all_scenarios_stable": bool(stability["stable"].all()),
        "unstable_scenarios": stability.loc[~stability["stable"], "scenario"].tolist(),
        "always_in_top_group": always_in_top_group(frequencies),
        "most_variable_neighbourhoods": ranges["neighbourhood_id"].head(3).tolist(),
    }
    update_run_report(
        run_report or Path(report_dir) / "run_report.json", "ranking_stability", summary, period
    )
    return {"stability": stability, "rank_range": ranges, "ranks": ranks, "summary": summary}
