"""DRG-146: no household-level value may leave the pipeline."""

from __future__ import annotations

from drg.data.output_guard import household_columns


def test_identifier_spellings_are_all_caught():
    columns = ["neighbourhood_id", "household_id", "Household ID", "LCLid", "household-id"]
    assert household_columns(columns) == ["Household ID", "LCLid", "household-id", "household_id"]


def test_aggregate_columns_are_not_flagged():
    assert household_columns(["neighbourhood_id", "timestamp", "n_households_reporting"]) == []


def _demand(counts):
    import pandas as pd

    return pd.DataFrame(
        {
            "neighbourhood_id": "N1",
            "timestamp": pd.date_range("2025-01-01", periods=len(counts), freq="30min"),
            "demand_kwh": [5.0] * len(counts),
            "n_households_reporting": counts,
        }
    )


def test_value_below_the_minimum_is_suppressed_not_shown():
    from drg.data.output_guard import suppress_small_counts

    out = suppress_small_counts(_demand([3, 10, 25]))
    assert out["demand_kwh"].isna().tolist() == [True, False, False]
    assert out["suppressed"].tolist() == [True, False, False]


def test_table_without_a_household_count_is_left_alone():
    import pandas as pd

    from drg.data.output_guard import suppress_small_counts

    table = pd.DataFrame({"hour": [1, 2], "kwh": [1.0, 2.0]})
    assert suppress_small_counts(table) is table


def test_household_column_stops_the_write():
    import pytest

    from drg.data.output_guard import HouseholdDataLeak, guard_table

    with pytest.raises(HouseholdDataLeak, match="household_id"):
        guard_table(_demand([20, 20]).assign(household_id="h1"), "interim.parquet")


def test_payload_with_a_nested_household_key_is_refused():
    import pytest

    from drg.data.output_guard import HouseholdDataLeak, assert_payload_aggregate

    assert_payload_aggregate({"ticks": [{"neighbourhood_id": "N1", "kwh": 1.0}]})
    with pytest.raises(HouseholdDataLeak):
        assert_payload_aggregate({"ticks": [{"LCLid": "MAC000002"}]}, "/forecast")


def test_write_table_refuses_a_household_column(tmp_path):
    import pandas as pd
    import pytest

    from drg.data.output_guard import HouseholdDataLeak
    from drg.utils.io import write_table

    with pytest.raises(HouseholdDataLeak):
        write_table(pd.DataFrame({"household_id": ["h1"], "kwh": [1.0]}), tmp_path / "out.csv")
    assert not (tmp_path / "out.csv").exists()


def test_write_table_allows_household_level_files_in_the_interim_area(tmp_path):
    import pandas as pd

    from drg.utils.io import write_table

    path = write_table(pd.DataFrame({"household_id": ["h1"], "kwh": [1.0]}), tmp_path / "interim" / "x.csv")
    assert path.exists()


def test_report_table_is_suppressed_and_household_columns_are_refused(tmp_path):
    import pandas as pd
    import pytest

    from drg.analysis.report_io import write_report_table
    from drg.data.output_guard import HouseholdDataLeak

    path = write_report_table(_demand([4, 30]), tmp_path, "demand")
    written = pd.read_csv(path)
    assert written["demand_kwh"].isna().tolist() == [True, False]
    with pytest.raises(HouseholdDataLeak):
        write_report_table(_demand([30]).assign(LCLid="MAC1"), tmp_path, "bad")
