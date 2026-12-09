"""Data contract for the neighbourhood demand table."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from drg.data.validation import DataContractError, validate_demand_table


def _failed(report) -> set[str]:
    return {c.name for c in report.errors}


def test_synthetic_output_meets_contract(synthetic_df):
    report = validate_demand_table(synthetic_df)
    assert report.passed, report.to_frame().to_string()
    assert not report.warnings


def test_report_frame_lists_every_check(small_df):
    frame = validate_demand_table(small_df).to_frame()
    assert {"name", "passed", "detail", "severity"} <= set(frame.columns)
    assert len(frame) >= 10


def test_missing_column(small_df):
    report = validate_demand_table(small_df.drop(columns="n_households"))
    assert _failed(report) == {"required_columns"}


def test_empty_table(small_df):
    report = validate_demand_table(small_df.iloc[0:0])
    assert not report.passed
    assert "non_empty" in _failed(report)


def test_duplicate_keys(small_df):
    report = validate_demand_table(pd.concat([small_df, small_df.iloc[:5]], ignore_index=True))
    assert "unique_keys" in _failed(report)


def test_negative_demand(small_df):
    small_df.loc[3, "demand_kwh"] = -1.0
    assert "non_negative_finite" in _failed(validate_demand_table(small_df))


def test_infinite_demand(small_df):
    small_df.loc[3, "demand_kwh"] = np.inf
    assert "non_negative_finite" in _failed(validate_demand_table(small_df))


def test_off_grid_timestamp(small_df):
    small_df.loc[5, "timestamp"] += pd.Timedelta(minutes=7)
    assert "regular_30min_grid" in _failed(validate_demand_table(small_df))


def test_missing_rate_limit(small_df):
    small_df.loc[small_df.index[:100], "demand_kwh"] = np.nan
    report = validate_demand_table(small_df, max_missing=0.005)
    assert "missing_rate" in _failed(report)
    assert validate_demand_table(small_df, max_missing=0.2).passed


def test_varying_household_count(small_df):
    small_df.loc[0, "n_households"] += 1
    assert "household_counts" in _failed(validate_demand_table(small_df))


def test_implausible_per_household_load(small_df):
    small_df.loc[0, "demand_kwh"] = small_df.loc[0, "n_households"] * 10.0
    assert "per_household_plausible" in _failed(validate_demand_table(small_df))


def test_temperature_out_of_range(small_df):
    small_df.loc[0, "temperature_c"] = 55.0
    assert "temperature_range" in _failed(validate_demand_table(small_df))


def test_wrong_dtype(small_df):
    small_df["n_households"] = small_df["n_households"].astype(float)
    assert "dtypes" in _failed(validate_demand_table(small_df))


def test_dropped_day_is_error_raw_but_warning_when_cleaned(small_df):
    day = pd.Timestamp("2013-03-10")
    gappy = small_df[small_df["timestamp"].dt.normalize() != day]
    assert "complete_days" not in _failed(validate_demand_table(gappy))  # still 48/day
    assert "regular_30min_grid" in _failed(validate_demand_table(gappy))

    cleaned = validate_demand_table(gappy, require_complete_days=False)
    assert cleaned.passed
    assert {c.name for c in cleaned.warnings} == {"regular_30min_grid"}


def test_raise_if_failed(small_df):
    small_df.loc[3, "demand_kwh"] = -1.0
    with pytest.raises(DataContractError, match="non_negative_finite"):
        validate_demand_table(small_df).raise_if_failed()


def test_raise_if_failed_silent_on_pass(small_df):
    validate_demand_table(small_df).raise_if_failed()
