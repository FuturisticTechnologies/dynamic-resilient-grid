"""Weather series gap and coverage analysis (DRG-222)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.weather_coverage import (
    check_labels,
    fill_series,
    gap_runs,
    gaps_by_month,
    hourly_series,
    implausible_mask,
    provenance_counts,
    unlabelled_fills,
    write_weather_report,
)


def _weather() -> pd.DataFrame:
    """Fourteen January days with the same daily cycle, then known damage:

    hour 0 is absent (the series starts at hour 1), hours 10-11 are missing (2 h),
    100-109 are missing (10 h), hour 200 reads 55 C (out of range), hour 250 is a +20 C spike.
    """
    stamps = pd.date_range("2013-01-01", periods=14 * 24, freq="h")
    temperature = 10.0 + 5.0 * np.sin(2 * np.pi * (stamps.hour / 24.0))
    frame = pd.DataFrame({"timestamp": stamps, "temperature_c": temperature})
    frame.loc[200, "temperature_c"] = 55.0
    frame.loc[250, "temperature_c"] += 20.0
    return frame.drop(index=[0, 10, 11, *range(100, 110)]).reset_index(drop=True)


def _filled():
    return fill_series(hourly_series(_weather()))


def test_grid_is_complete_and_missing_hours_are_nan():
    series = hourly_series(_weather())
    assert len(series) == 14 * 24 - 1  # the series starts at hour 1 because hour 0 is absent
    assert int(series.isna().sum()) == 12


def test_missing_columns_are_reported():
    with pytest.raises(ValueError, match="temperature_c"):
        hourly_series(_weather().drop(columns=["temperature_c"]))


def test_out_of_range_value_and_a_single_spike_are_flagged_but_not_the_hour_after():
    series = hourly_series(_weather())
    flagged = implausible_mask(series)
    stamps = flagged[flagged].index
    assert len(stamps) == 2
    assert pd.Timestamp("2013-01-09 08:00") in stamps  # hour 200
    assert pd.Timestamp("2013-01-11 10:00") in stamps  # hour 250
    assert not flagged[pd.Timestamp("2013-01-11 11:00")]


def test_a_level_shift_is_not_a_spike():
    series = pd.Series([5.0, 5.0, 20.0, 20.0, 20.0], index=pd.date_range("2013-01-01", periods=5, freq="h"))
    assert not implausible_mask(series).any()


def test_gap_runs_give_start_end_and_length():
    mask = pd.Series([False, True, True, False, True], index=pd.date_range("2013-01-01", periods=5, freq="h"))
    runs = gap_runs(mask)
    assert runs["hours"].tolist() == [2, 1]
    assert runs["start"].iloc[0] == pd.Timestamp("2013-01-01 01:00")
    assert runs["end"].iloc[0] == pd.Timestamp("2013-01-01 02:00")
    assert gap_runs(pd.Series([False, False])).empty


def test_short_gap_is_interpolated_and_close_to_the_truth():
    filled, log = _filled()
    row = filled[filled["timestamp"] == pd.Timestamp("2013-01-01 10:00")].iloc[0]
    truth = 10.0 + 5.0 * np.sin(2 * np.pi * (10 / 24.0))
    assert row["provenance"] == "interpolated"
    assert row["gap_hours"] == 2
    assert row["temperature_c"] == pytest.approx(truth, abs=0.8)
    assert log.loc[log["hours"] == 2, "filled_by"].iloc[0] == "interpolated"


def test_long_gap_and_the_series_edge_use_climatology():
    filled, log = _filled()
    long_gap = filled[
        (filled["timestamp"] >= "2013-01-05 04:00") & (filled["timestamp"] <= "2013-01-05 13:00")
    ]
    assert (long_gap["provenance"] == "climatology").all()
    truth = 10.0 + 5.0 * np.sin(2 * np.pi * (long_gap["timestamp"].dt.hour / 24.0))
    assert long_gap["temperature_c"].to_numpy() == pytest.approx(truth.to_numpy())
    assert log.loc[log["hours"] == 10, "filled_by"].iloc[0] == "climatology"


def test_implausible_hours_are_replaced_and_labelled():
    filled, log = _filled()
    row = filled[filled["timestamp"] == pd.Timestamp("2013-01-09 08:00")].iloc[0]
    assert row["original"] == 55.0
    assert row["temperature_c"] < 20.0
    assert row["provenance"] == "interpolated"
    assert set(log["reason"]) == {"missing", "implausible"}


def test_provenance_counts_and_label_check():
    filled, _ = _filled()
    counts = provenance_counts(filled)
    assert counts["interpolated"] == 4  # 2 h gap, hour 200, hour 250
    assert counts["climatology"] == 10
    assert counts["unfilled"] == 0
    check_labels(filled)


def test_an_unlabelled_fill_is_caught():
    filled, _ = _filled()
    broken = filled.copy()
    broken.loc[broken["provenance"] == "interpolated", "provenance"] = "observed"
    assert len(unlabelled_fills(broken)) == 4
    with pytest.raises(ValueError, match="no provenance label"):
        check_labels(broken)


def test_monthly_table_counts_gaps_and_the_longest():
    filled, log = _filled()
    table = gaps_by_month(filled, log).set_index("month")
    january = table.loc["2013-01"]
    assert january["hours"] == 14 * 24 - 1
    assert january["missing"] == 12
    assert january["implausible"] == 2
    assert january["interpolated"] == 4
    assert january["climatology"] == 10
    assert january["longest_gap_hours"] == 10
    assert january["share_filled"] == pytest.approx(14 / (14 * 24 - 1))


def test_report_writes_the_gap_log_and_the_labelled_filled_values(tmp_path):
    write_weather_report(_weather(), tmp_path)
    section = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))["weather_coverage"]
    assert section["provenance_hours"]["interpolated"] == 4
    assert section["longest_gap_hours"] == 10
    assert section["every_filled_value_labelled"] is True
    assert section["data_period"] == {"start": "2013-01-01", "end": "2013-01-14"}
    filled = pd.read_csv(tmp_path / "weather_filled_values.csv")
    assert set(filled["provenance"]) == {"interpolated", "climatology"}
    assert len(filled) == 14
