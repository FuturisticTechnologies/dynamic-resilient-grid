"""Neighbourhood ranking stability (DRG-233)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.ranking_stability import (
    always_in_top_group,
    common_neighbourhoods,
    kendall,
    rank_range,
    rank_table,
    spearman,
    stability_table,
    top_group,
    validate_frequencies,
    write_ranking_report,
)

IDS = [f"N{i:02d}" for i in range(10)]
BASE = np.linspace(0.50, 0.05, 10)  # N00 is the most often stressed


def _frequencies(**scenarios: np.ndarray) -> pd.DataFrame:
    rows = []
    for scenario, values in {"baseline": BASE, **scenarios}.items():
        rows.extend(
            {"scenario": scenario, "neighbourhood_id": i, "stress_frequency": float(v)}
            for i, v in zip(IDS, values)
        )
    return pd.DataFrame(rows)


def _swapped() -> np.ndarray:
    values = BASE.copy()
    values[[0, 9]] = values[[9, 0]]  # the most and least stressed swap places
    return values


def test_input_must_be_complete_and_in_range():
    good = _frequencies()
    assert validate_frequencies(good) is good
    with pytest.raises(ValueError, match="missing columns"):
        validate_frequencies(good.drop(columns="stress_frequency"))
    with pytest.raises(ValueError, match="more than one row"):
        validate_frequencies(pd.concat([good, good.iloc[:1]]))
    with pytest.raises(ValueError, match="between 0 and 1"):
        validate_frequencies(good.assign(stress_frequency=1.5))
    with pytest.raises(ValueError, match="missing values"):
        validate_frequencies(good.assign(stress_frequency=np.nan))


def test_rank_one_is_the_most_often_stressed_and_ties_share_a_rank():
    ranks = rank_table(_frequencies())
    assert ranks.loc["N00", "baseline"] == 1
    assert ranks.loc["N09", "baseline"] == 10
    tied = _frequencies()
    tied.loc[tied["neighbourhood_id"].isin(["N00", "N01"]), "stress_frequency"] = 0.5
    assert rank_table(tied).loc[["N00", "N01"], "baseline"].tolist() == [1, 1]


def test_neighbourhoods_missing_from_a_scenario_are_dropped():
    data = _frequencies(high=BASE)
    data = data[~((data["scenario"] == "high") & (data["neighbourhood_id"] == "N05"))]
    assert "N05" not in set(common_neighbourhoods(data)["neighbourhood_id"])
    with pytest.raises(ValueError, match="in every scenario"):
        common_neighbourhoods(data[data["neighbourhood_id"].isin(["N00", "N01"])])


def test_spearman_and_kendall_for_same_reversed_and_flat():
    a = pd.Series(BASE)
    assert spearman(a, a * 2) == pytest.approx(1.0)
    assert spearman(a, -a) == pytest.approx(-1.0)
    assert kendall(a, a * 2) == pytest.approx(1.0)
    assert kendall(a, -a) == pytest.approx(-1.0)
    assert np.isnan(spearman(a, pd.Series(np.ones(10))))
    assert np.isnan(kendall(pd.Series([1.0]), pd.Series([2.0])))


def test_one_swap_changes_kendall_by_a_known_amount():
    swapped = pd.Series(_swapped())
    # swapping the two extremes flips 17 of the 45 pairs (the extreme pair and 2 x 8 inner pairs)
    assert kendall(pd.Series(BASE), swapped) == pytest.approx((45 - 2 * 17) / 45)
