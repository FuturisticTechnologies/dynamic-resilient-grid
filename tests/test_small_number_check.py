"""Household count check for small-number suppression (DRG-217)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.small_number_check import (
    apply_suppression,
    below_minimum,
    check_dataset,
    household_counts,
    leaks_in_table,
    scan_datasets,
    suppressed_keys,
    suppression_summary,
    write_suppression_report,
)


def _demand() -> pd.DataFrame:
    """N01 has two half-hours with fewer than 10 reporting households; N02 has none."""
    stamps = pd.date_range("2013-03-01", periods=6, freq="30min")
    n01 = pd.DataFrame(
        {"timestamp": stamps, "neighbourhood_id": "N01", "n_households_reporting": [12, 10, 9, 3, 12, 12]}
    )
    n02 = pd.DataFrame({"timestamp": stamps, "neighbourhood_id": "N02", "n_households_reporting": [20] * 6})
    frame = pd.concat([n01, n02], ignore_index=True)
    frame["demand_kwh"] = np.arange(1.0, 13.0)
    return frame


def test_household_counts_use_the_reporting_meters():
    counts = household_counts(_demand())
    assert counts["households"].tolist()[:6] == [12, 10, 9, 3, 12, 12]


def test_only_half_hours_under_the_minimum_are_listed():
    below = below_minimum(_demand(), minimum=10)
    assert below["households"].tolist() == [9, 3]
    assert below["neighbourhood_id"].unique().tolist() == ["N01"]
    assert below["demand_kwh"].tolist() == [3.0, 4.0]


def test_a_count_equal_to_the_minimum_is_not_suppressed():
    assert 10 not in below_minimum(_demand(), minimum=10)["households"].tolist()
    with pytest.raises(ValueError, match="at least 1"):
        below_minimum(_demand(), minimum=0)


def test_summary_counts_suppressed_half_hours_per_neighbourhood():
    summary = suppression_summary(_demand(), minimum=10).set_index("neighbourhood_id")
    assert summary.loc["N01", "suppressed"] == 2
    assert summary.loc["N01", "min_households"] == 3
    assert summary.loc["N01", "share_suppressed"] == pytest.approx(2 / 6)
    assert summary.loc["N02", "suppressed"] == 0


def test_registered_count_is_used_when_no_reporting_count_exists():
    frame = _demand().rename(columns={"n_households_reporting": "n_households"})
    assert household_counts(frame)["households"].min() == 3
    with pytest.raises(ValueError, match="household count"):
        household_counts(frame.drop(columns=["n_households"]))


def test_unsuppressed_output_leaks_both_suppressed_half_hours():
    demand = _demand()
    keys = suppressed_keys(demand, minimum=10)
    leaks = leaks_in_table(demand, keys)
    assert len(leaks) == 2
    assert leaks["demand_kwh"].tolist() == [3.0, 4.0]


def test_key_timestamps_are_matched_when_stored_as_text():
    demand = _demand()
    keys = suppressed_keys(demand, minimum=10)
    as_text = demand.assign(timestamp=demand["timestamp"].astype(str))
    assert len(leaks_in_table(as_text, keys)) == 2


def test_suppression_blanks_values_and_passes_the_check():
    demand = _demand()
    keys = suppressed_keys(demand, minimum=10)
    published = apply_suppression(demand, minimum=10)
    assert published["demand_kwh"].isna().sum() == 2
    assert published["suppressed"].sum() == 2
    assert leaks_in_table(published, keys).empty
    assert demand["demand_kwh"].notna().all()  # the input is not changed


def test_dataset_without_half_hourly_values_is_not_checkable():
    keys = suppressed_keys(_demand(), minimum=10)
    result = check_dataset(
        "stress_summary.parquet", pd.DataFrame({"neighbourhood_id": ["N01"], "peak_kwh": [3.0]}), keys
    )
    assert result["checkable"] is False
    assert result["passed"] is True
    assert "no half-hourly" in result["reason"]


def test_scan_reports_one_row_per_dataset():
    demand = _demand()
    keys = suppressed_keys(demand, minimum=10)
    scan = scan_datasets({"raw": demand, "published": apply_suppression(demand, 10)}, keys).set_index(
        "dataset"
    )
    assert bool(scan.loc["raw", "passed"]) is False
    assert scan.loc["raw", "leaked_rows"] == 2
    assert bool(scan.loc["published", "passed"]) is True


def test_report_confirms_no_suppressed_value_is_published(tmp_path):
    demand = _demand()
    result = write_suppression_report(
        demand, {"dashboard": apply_suppression(demand, 10)}, tmp_path, minimum=10
    )
    report = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))["small_number_check"]
    assert report["no_suppressed_value_published"] is True
    assert report["suppressed_half_hours"] == 2
    assert report["data_period"]["start"] == "2013-03-01"
    assert (tmp_path / "small_number_suppressed_half_hours.csv").exists()
    assert result["scan"]["passed"].all()


def test_report_names_a_dataset_that_leaks(tmp_path):
    demand = _demand()
    result = write_suppression_report(demand, {"scenario_results.parquet": demand}, tmp_path, minimum=10)
    assert result["payload"]["datasets_with_suppressed_values"] == ["scenario_results.parquet"]
    assert result["payload"]["no_suppressed_value_published"] is False
