"""Stress event duration and clustering analysis (DRG-226)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.stress_clustering import (
    add_gaps_and_clusters,
    attach_temperature,
    cluster_table,
    clustering_summary,
    compare_scenarios,
    duration_table,
    prepare_events,
    profile_by,
    scenario_events,
    write_clustering_report,
)
from drg.stress.detection import StressThresholds


def _event(nid: str, start: str, periods: int) -> dict:
    first = pd.Timestamp(start)
    last = first + pd.Timedelta(minutes=30 * (periods - 1))
    return {
        "neighbourhood_id": nid,
        "start": first,
        "end": last,
        "duration_periods": periods,
        "duration_hours": periods * 0.5,
    }


def _events() -> pd.DataFrame:
    """N01: two events 2 h apart on Monday 7 Jan, one on Wednesday 9 Jan, one on Tuesday 16 Jul."""
    rows = [
        _event("N01", "2013-01-07 17:00", 2),
        _event("N01", "2013-01-07 20:00", 3),
        _event("N01", "2013-01-09 18:00", 4),
        _event("N01", "2013-07-16 17:30", 2),
        _event("N02", "2013-01-08 18:00", 2),
    ]
    return pd.DataFrame(rows)


def test_prepare_adds_season_and_weekday():
    frame = prepare_events(_events())
    assert frame["weekday"].tolist()[:3] == ["Monday", "Monday", "Wednesday"]
    assert frame["season"].tolist()[-2:] == ["summer", "winter"]


def test_duration_table_counts_events_in_each_length_class():
    table = duration_table(_events()).set_index("neighbourhood_id")
    assert table.loc["N01", "n_events"] == 4
    assert table.loc["N01", "max_hours"] == 2.0
    assert table.loc["N01", "mean_hours"] == pytest.approx(1.375)
    assert table.loc["N01", "up to 1 h"] == 2
    assert table.loc["N01", "1-2 h"] == 2
    assert table.loc["N01", "over 3 h"] == 0


def test_missing_columns_are_reported():
    with pytest.raises(ValueError, match="duration_hours"):
        prepare_events(_events().drop(columns=["duration_hours"]))
