"""Scenario sweep against the baseline: change in stress frequency and its spread (DRG-162).

Input is a per-run table (one row per scenario and seeded run, as written by the
scenario distribution, DRG-148). Each scenario is compared with the baseline
within the same run, so the two share the same seed. The change is then
summarised across runs and the scenarios are ranked by the median change, with
the largest increase first.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

REQUIRED = {"scenario", "run", "stress_frequency_pct"}
BASELINE_DEFAULT = "EV0_HP0"


def rank_scenarios(runs: pd.DataFrame, *, baseline: str = BASELINE_DEFAULT) -> pd.DataFrame:
    missing = REQUIRED - set(runs.columns)
    if missing:
        raise ValueError(f"per-run table is missing {sorted(missing)}")
    if baseline not in set(runs["scenario"]):
        raise ValueError(f"baseline scenario {baseline!r} is not in the sweep")
    base = runs[runs["scenario"] == baseline].set_index("run")["stress_frequency_pct"]
    rows = []
    for name, part in runs[runs["scenario"] != baseline].groupby("scenario"):
        paired = part.set_index("run")["stress_frequency_pct"]
        shared = paired.index.intersection(base.index)
        if shared.empty:
            raise ValueError(f"scenario {name!r} shares no seeded run with the baseline")
        change = (paired.loc[shared] - base.loc[shared]).to_numpy(dtype=float)
        rows.append(
            {
                "scenario": name,
                "runs": int(len(shared)),
                "baseline_stress_pct": float(base.loc[shared].mean()),
                "stress_pct": float(paired.loc[shared].mean()),
                "change_pp_median": float(np.median(change)),
                "change_pp_p5": float(np.percentile(change, 5)),
                "change_pp_p95": float(np.percentile(change, 95)),
                "change_pp_sd": float(np.std(change, ddof=1)) if len(change) > 1 else 0.0,
            }
        )
    ranked = pd.DataFrame(rows).sort_values("change_pp_median", ascending=False, kind="mergesort")
    ranked.insert(0, "rank", range(1, len(ranked) + 1))
    return ranked.reset_index(drop=True)


def write_ranking(ranked: pd.DataFrame, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    ranked.to_csv(path, index=False)
    return path
