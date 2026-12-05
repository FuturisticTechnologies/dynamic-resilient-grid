"""Two-source comparison of a weather variable, day by day (DRG-161)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from drg.data.source_comparison import compare_sources


def _hourly(days: int, value: float, start: str = "2026-01-01") -> pd.Series:
    index = pd.date_range(start, periods=days * 24, freq="h")
    return pd.Series(np.full(len(index), value), index=index)


def test_a_constant_bias_is_reported_per_day():
    a = _hourly(3, 5.0)
    b = _hourly(3, 5.5)
    result = compare_sources(a, b, variable="temperature_c", source_a="A", source_b="B", tolerance=1.0)
    assert len(result.daily) == 3
    assert result.daily["difference"].tolist() == pytest.approx([0.5, 0.5, 0.5])
    assert not result.daily["flagged"].any()


def test_days_above_tolerance_are_flagged():
    a = pd.concat([_hourly(1, 5.0), _hourly(1, 5.0, "2026-01-02")])
    b = pd.concat([_hourly(1, 5.0), _hourly(1, 8.0, "2026-01-02")])
    result = compare_sources(a, b, variable="temperature_c", source_a="A", source_b="B", tolerance=1.0)
    assert result.daily["flagged"].tolist() == [False, True]


def test_monthly_summary_reports_mean_difference_and_share_flagged():
    a = _hourly(2, 5.0)
    b = _hourly(2, 7.0)
    result = compare_sources(a, b, variable="temperature_c", source_a="A", source_b="B", tolerance=1.0)
    month = result.monthly.iloc[0]
    assert month["month"] == "2026-01"
    assert month["mean_difference"] == pytest.approx(2.0)
    assert month["share_flagged"] == pytest.approx(1.0)


def test_incomplete_days_are_left_out():
    a = _hourly(2, 5.0).iloc[:-10]  # the second day is short of readings
    b = _hourly(2, 5.0)
    result = compare_sources(a, b, variable="temperature_c", source_a="A", source_b="B", tolerance=1.0)
    assert len(result.daily) == 1


def test_sources_with_no_shared_days_are_rejected():
    a = _hourly(1, 5.0)
    b = _hourly(1, 5.0, "2026-03-01")
    with pytest.raises(ValueError, match="share no complete days"):
        compare_sources(a, b, variable="temperature_c", source_a="A", source_b="B", tolerance=1.0)


def test_recommendation_does_not_pick_a_winner_without_a_reference():
    a = _hourly(2, 5.0)
    b = _hourly(2, 6.0)
    result = compare_sources(a, b, variable="temperature_c", source_a="A", source_b="B", tolerance=1.0)
    assert "neither A nor B can be called more accurate" in result.recommendation


def test_tolerance_must_be_positive():
    with pytest.raises(ValueError, match="positive"):
        compare_sources(_hourly(1, 1.0), _hourly(1, 1.0), variable="x", source_a="A", source_b="B", tolerance=0)
