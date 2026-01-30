"""Shared report helpers for the analyst tasks."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from drg.analysis.report_io import data_period, update_run_report, write_report_table


def test_data_period_is_first_and_last_date():
    frame = pd.DataFrame(
        {"timestamp": pd.to_datetime(["2013-03-02 10:00", "2013-03-01 23:30", "2013-03-05 00:00"])}
    )
    assert data_period(frame) == {"start": "2013-03-01", "end": "2013-03-05"}


def test_data_period_rejects_an_empty_table():
    with pytest.raises(ValueError, match="empty"):
        data_period(pd.DataFrame({"timestamp": pd.to_datetime([])}))
