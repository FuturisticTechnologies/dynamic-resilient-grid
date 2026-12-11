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


def test_table_is_written_under_the_report_folder(tmp_path):
    path = write_report_table(pd.DataFrame({"a": [1, 2]}), tmp_path / "nested", "demo")
    assert path.name == "demo.csv"
    assert pd.read_csv(path)["a"].tolist() == [1, 2]


def test_run_report_keeps_other_sections_and_stamps_the_period(tmp_path):
    path = tmp_path / "run_report.json"
    path.write_text(json.dumps({"data": {"rows": 3}}), encoding="utf-8")
    period = {"start": "2013-03-01", "end": "2013-03-05"}
    update_run_report(path, "demo", {"value": 1}, period)
    report = json.loads(path.read_text(encoding="utf-8"))
    assert report["data"] == {"rows": 3}
    assert report["demo"] == {"data_period": period, "value": 1}
