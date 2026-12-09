"""Coverage summary per neighbourhood and day group (DRG-158)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from drg.data.quality_summary import neighbourhood_coverage, summarise_coverage


def _series(days: int = 4, drop: list[int] | None = None) -> pd.Series:
    index = pd.date_range("2026-03-01", periods=days * 48, freq="30min")
    values = np.ones(len(index))
    for i in drop or []:
        values[i] = np.nan
    return pd.Series(values, index=index)


def test_complete_days_are_full():
    result = neighbourhood_coverage(_series(4))
    assert result["days"] == 4
    assert result["full_days"] == 4
    assert result["share_full"] == pytest.approx(1.0)
    assert result["missing_periods"] == 0


def test_a_short_gap_makes_its_day_a_short_gap_day():
    # two missing half-hours (one hour) inside day 2
    result = neighbourhood_coverage(_series(4, drop=[48 + 10, 48 + 11]))
    assert result["short_gap_days"] == 1
    assert result["long_gap_days"] == 0
    assert result["full_days"] == 3


def test_a_long_gap_marks_every_day_it_touches():
    # seven missing half-hours (3.5 h) cross the boundary between day 2 and day 3
    drop = list(range(48 + 44, 48 + 44 + 7))
    result = neighbourhood_coverage(_series(4, drop=drop))
    assert result["long_gap_days"] == 2
    assert result["full_days"] == 2


def test_shares_add_up_to_one():
    result = neighbourhood_coverage(_series(5, drop=[5, 6, 100]))
    total = result["share_full"] + result["share_short_gap"] + result["share_long_gap"]
    assert total == pytest.approx(1.0, abs=1e-3)


def test_summary_has_one_row_per_neighbourhood_with_the_data_dates():
    base = _series(3)
    demand = pd.concat(
        [
            pd.DataFrame({"neighbourhood_id": "A", "timestamp": base.index, "demand_kwh": base.values}),
            pd.DataFrame({"neighbourhood_id": "B", "timestamp": base.index, "demand_kwh": base.values}),
        ]
    )
    table = summarise_coverage(demand)
    assert list(table["neighbourhood"]) == ["A", "B"]
    assert table.loc[0, "data_end"].startswith("2026-03-03 23:30")
    assert table.loc[0, "data_start"].startswith("2026-03-01 00:00")
