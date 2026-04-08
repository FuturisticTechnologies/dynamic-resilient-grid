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
