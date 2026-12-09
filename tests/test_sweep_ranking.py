"""Scenario sweep ranked against the baseline within each seeded run (DRG-162)."""

from __future__ import annotations

import pandas as pd
import pytest

from drg.analysis.sweep_ranking import rank_scenarios


def _runs() -> pd.DataFrame:
    rows = []
    for run in range(5):
        rows.append({"scenario": "EV0_HP0", "run": run, "stress_frequency_pct": 2.0})
        rows.append({"scenario": "EV80_HP0", "run": run, "stress_frequency_pct": 3.0})  # +1 every run
        rows.append({"scenario": "EV40_HP30", "run": run, "stress_frequency_pct": 2.5 + 0.2 * (run - 2)})
    return pd.DataFrame(rows)


def test_scenarios_are_ranked_by_median_change_largest_first():
    ranked = rank_scenarios(_runs())
    assert ranked["scenario"].tolist() == ["EV80_HP0", "EV40_HP30"]
    assert ranked["rank"].tolist() == [1, 2]


def test_change_is_paired_within_the_same_run():
    ranked = rank_scenarios(_runs()).set_index("scenario")
    assert ranked.loc["EV80_HP0", "change_pp_median"] == pytest.approx(1.0)
    assert ranked.loc["EV80_HP0", "change_pp_sd"] == pytest.approx(0.0)


def test_spread_across_seeds_is_reported():
    ranked = rank_scenarios(_runs()).set_index("scenario")
    spread = ranked.loc["EV40_HP30"]
    assert spread["change_pp_p5"] <= spread["change_pp_median"] <= spread["change_pp_p95"]
    assert spread["change_pp_sd"] > 0


def test_missing_baseline_is_rejected():
    with pytest.raises(ValueError, match="baseline scenario"):
        rank_scenarios(_runs(), baseline="nope")


def test_missing_columns_are_rejected():
    with pytest.raises(ValueError, match="missing"):
        rank_scenarios(pd.DataFrame({"scenario": ["a"]}))
