"""Smart-meter data completeness (DRG-216)."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from drg.analysis.data_completeness import (
    classify_half_hours,
    completeness_tables,
    coverage_by_half_hour,
    coverage_by_neighbourhood,
    expected_grid,
    flag_below_agreed,
    gaps_by_month,
    write_completeness_report,
)


def _demand() -> pd.DataFrame:
    """N01: two days with 1 partial, 1 empty and 6 absent half-hours. N02: complete."""
    stamps = pd.date_range("2013-03-01", periods=96, freq="30min")
    rows = []
    for nid in ("N01", "N02"):
        for ts in stamps:
            rows.append(
                {
                    "timestamp": ts,
                    "neighbourhood_id": nid,
                    "n_households_registered": 10,
                    "n_households_reporting": 10,
                }
            )
    frame = pd.DataFrame(rows)
    n01 = frame["neighbourhood_id"] == "N01"
    frame.loc[n01 & (frame["timestamp"] == stamps[5]), "n_households_reporting"] = 7
    frame.loc[n01 & (frame["timestamp"] == stamps[6]), "n_households_reporting"] = 0
    dropped = [stamps[10], *stamps[20:25]]
    return frame[~(n01 & frame["timestamp"].isin(dropped))].reset_index(drop=True)


def test_grid_restores_the_absent_half_hours():
    grid = expected_grid(_demand())
    assert len(grid) == 2 * 96
    assert int((~grid["row_present"]).sum()) == 6


def test_status_classes_are_assigned():
    counts = classify_half_hours(expected_grid(_demand()))["status"].value_counts()
    assert counts["partial"] == 1
    assert counts["no_readings"] == 1
    assert counts["missing_row"] == 6
    assert counts["complete"] == 96 + 88


def test_share_complete_by_neighbourhood():
    classified = classify_half_hours(expected_grid(_demand()))
    table = coverage_by_neighbourhood(classified).set_index("neighbourhood_id")
    assert table.loc["N01", "share_complete"] == pytest.approx(88 / 96)
    assert table.loc["N02", "share_complete"] == 1.0
    assert table.loc["N01", "periods"] == 96


def test_gaps_by_month_place_the_gap_in_time():
    monthly = gaps_by_month(classify_half_hours(expected_grid(_demand())))
    assert monthly["month"].unique().tolist() == ["2013-03"]
    assert monthly.set_index("neighbourhood_id").loc["N01", "missing_row"] == 6


def test_half_hour_profile_has_forty_eight_slots_and_shows_the_gap():
    profile = coverage_by_half_hour(classify_half_hours(expected_grid(_demand())))
    n01 = profile[profile["neighbourhood_id"] == "N01"].set_index("half_hour")
    assert len(n01) == 48
    assert n01.loc[5, "share_complete"] == 0.5  # partial on day one, complete on day two
    assert n01.loc[22, "share_complete"] == 0.5  # slots 20-24 absent on day one only


def test_neighbourhood_below_the_agreed_level_is_flagged():
    tables = completeness_tables(_demand(), minimum=0.95)
    flags = tables["by_neighbourhood"].set_index("neighbourhood_id")["below_agreed"]
    assert bool(flags["N01"]) is True
    assert bool(flags["N02"]) is False


def test_invalid_agreed_level_is_rejected():
    with pytest.raises(ValueError, match="agreed coverage"):
        flag_below_agreed(pd.DataFrame({"share_complete": [1.0]}), minimum=0)


def test_report_writes_csv_files_and_a_dated_run_report_section(tmp_path):
    result = write_completeness_report(_demand(), tmp_path)
    assert (tmp_path / "data_completeness_by_month.csv").exists()
    report = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))
    section = report["data_completeness"]
    assert section["data_period"] == {"start": "2013-03-01", "end": "2013-03-02"}
    assert section["below_agreed"] == ["N01"]
    assert result["summary"]["share_complete"]["N02"] == 1.0


def test_missing_columns_are_reported():
    with pytest.raises(ValueError, match="n_households_reporting"):
        expected_grid(_demand().drop(columns=["n_households_reporting"]))


def test_generator_output_is_profiled_for_every_neighbourhood(synthetic_df):
    tables = completeness_tables(synthetic_df)
    assert set(tables["by_neighbourhood"]["neighbourhood_id"]) == set(synthetic_df["neighbourhood_id"])
    assert tables["by_half_hour"]["half_hour"].nunique() == 48
