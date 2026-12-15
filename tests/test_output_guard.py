"""DRG-146: no household-level value may leave the pipeline."""

from __future__ import annotations

from drg.data.output_guard import household_columns


def test_identifier_spellings_are_all_caught():
    columns = ["neighbourhood_id", "household_id", "Household ID", "LCLid", "household-id"]
    assert household_columns(columns) == ["Household ID", "LCLid", "household-id", "household_id"]


def test_aggregate_columns_are_not_flagged():
    assert household_columns(["neighbourhood_id", "timestamp", "n_households_reporting"]) == []
