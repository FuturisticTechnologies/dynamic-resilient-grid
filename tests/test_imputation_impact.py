"""Effect of imputed half-hours on demand totals and stress frequency (DRG-242)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.imputation_impact import (
    demand_with_and_without,
    impact_table,
    imputed_counts,
    prepare_readings,
    stress_with_and_without,
    write_imputation_report,
)
from drg.stress.detection import compute_thresholds

RAMP_DAY_KWH = 72.0  # 48 half-hours of 1 + slot / 47


def _site(nid: str, imputed: list[tuple[int, int, int, float]] | None = None, days: int = 10):
    """Ten March days of a ramp from 1 to 2 kWh across the day.

    Each ``imputed`` entry is (day, first slot, length, value): those half-hours are marked imputed
    and given ``value``.
    """
    stamps = pd.date_range("2013-03-04", periods=days * 48, freq="30min")
    slot = stamps.hour * 2 + stamps.minute // 30
    frame = pd.DataFrame(
        {
            "timestamp": stamps,
            "neighbourhood_id": nid,
            "demand_kwh": 1.0 + slot.to_numpy() / 47,
            "is_imputed": False,
        }
    )
    for day, first, length, value in imputed or []:
        rows = (frame.index >= day * 48 + first) & (frame.index < day * 48 + first + length)
        frame.loc[rows, "demand_kwh"] = value
        frame.loc[rows, "is_imputed"] = True
    return frame


def _demand() -> pd.DataFrame:
    """N01 has a run of four filled half-hours at 5 kWh, N02 none, N03 one filled half-hour at 1.4 kWh."""
    return pd.concat(
        [
            _site("N01", [(2, 10, 4, 5.0)]),
            _site("N02"),
            _site("N03", [(4, 20, 1, 1.4)]),
        ],
        ignore_index=True,
    )


def test_prepare_keeps_the_columns_in_time_order():
    shuffled = _demand().sample(frac=1.0, random_state=1)
    frame = prepare_readings(shuffled)
    assert list(frame.columns) == ["timestamp", "neighbourhood_id", "demand_kwh", "is_imputed"]
    assert frame["is_imputed"].dtype == bool
    assert frame.groupby("neighbourhood_id")["timestamp"].apply(lambda s: s.is_monotonic_increasing).all()


def test_prepare_treats_a_missing_flag_as_not_imputed_and_drops_repeats():
    demand = _site("N01")
    demand["is_imputed"] = demand["is_imputed"].astype(object)
    demand.loc[0, "is_imputed"] = None
    frame = prepare_readings(pd.concat([demand, demand.iloc[:5]], ignore_index=True))
    assert len(frame) == 480
    assert not frame["is_imputed"].any()


def test_prepare_rejects_a_table_without_the_flag():
    with pytest.raises(ValueError, match="is_imputed"):
        prepare_readings(_demand().drop(columns="is_imputed"))


def test_counts_per_neighbourhood():
    counts = imputed_counts(prepare_readings(_demand())).set_index("neighbourhood_id")
    assert counts["half_hours"].tolist() == [480, 480, 480]
    assert counts["imputed"].tolist() == [4, 0, 1]
    assert counts.loc["N01", "share_imputed"] == pytest.approx(4 / 480)
    assert counts["longest_run"].tolist() == [4, 0, 1]


def test_longest_run_is_the_longest_of_several():
    frame = prepare_readings(_site("N09", [(1, 0, 2, 1.0), (5, 30, 3, 1.0)]))
    counts = imputed_counts(frame).iloc[0]
    assert counts["imputed"] == 5
    assert counts["longest_run"] == 3


def test_a_run_does_not_continue_across_dropped_half_hours():
    site = _site("N09", [(1, 46, 2, 1.0), (2, 11, 2, 1.0)])
    dropped = (site.index >= 2 * 48) & (site.index < 2 * 48 + 11)
    counts = imputed_counts(prepare_readings(site[~dropped])).iloc[0]
    assert counts["imputed"] == 4
    assert counts["longest_run"] == 2


def test_a_run_continues_across_midnight():
    counts = imputed_counts(prepare_readings(_site("N09", [(1, 46, 4, 1.0)]))).iloc[0]
    assert counts["longest_run"] == 4


def test_demand_totals_with_and_without_the_imputed_half_hours():
    table = demand_with_and_without(prepare_readings(_demand())).set_index("neighbourhood_id")
    replaced = 4 + 46 / 47  # what the four half-hours would have been without the fill
    total_with = 10 * RAMP_DAY_KWH - replaced + 20.0
    total_without = 10 * RAMP_DAY_KWH - replaced
    assert table.loc["N01", "total_with_kwh"] == pytest.approx(total_with)
    assert table.loc["N01", "total_without_kwh"] == pytest.approx(total_without)
    assert table.loc["N01", "imputed_kwh"] == pytest.approx(20.0)
    assert table.loc["N01", "imputed_share_of_total"] == pytest.approx(20.0 / total_with)
    shift = (total_with / 480 - total_without / 476) / (total_without / 476)
    assert table.loc["N01", "mean_difference_share"] == pytest.approx(shift)


def test_a_neighbourhood_with_nothing_imputed_has_no_difference():
    table = demand_with_and_without(prepare_readings(_demand())).set_index("neighbourhood_id")
    assert table.loc["N02", "imputed_kwh"] == 0.0
    assert table.loc["N02", "imputed_share_of_total"] == 0.0
    assert table.loc["N02", "mean_difference_share"] == pytest.approx(0.0)


def _fixed_thresholds():
    """A stress threshold of 3 kWh for every neighbourhood."""
    history = pd.DataFrame({"neighbourhood_id": ["N01", "N02", "N03"] * 100, "demand_kwh": 3.0})
    return compute_thresholds(history)


def test_stress_share_with_and_without_against_a_fixed_threshold():
    table = stress_with_and_without(prepare_readings(_demand()), _fixed_thresholds()).set_index(
        "neighbourhood_id"
    )
    assert table.loc["N01", "stress_share_with"] == pytest.approx(4 / 480)
    assert table.loc["N01", "stress_share_without"] == 0.0
    assert table.loc["N01", "stress_share_difference"] == pytest.approx(4 / 480)
    assert table.loc["N02", "stress_share_difference"] == 0.0
    assert table.loc["N03", "stress_share_difference"] == 0.0
    assert (table["threshold_with_kwh"] == 3.0).all()


def test_without_fixed_thresholds_each_version_has_its_own():
    table = stress_with_and_without(prepare_readings(_demand())).set_index("neighbourhood_id")
    assert table.loc["N02", "threshold_with_kwh"] == table.loc["N02", "threshold_without_kwh"]
    assert table.loc["N01", "threshold_with_kwh"] >= table.loc["N01", "threshold_without_kwh"]


def test_a_neighbourhood_with_every_value_imputed_has_no_version_without():
    demand = pd.concat([_demand(), _site("N04", [(0, 0, 480, 2.0)])], ignore_index=True)
    table = stress_with_and_without(prepare_readings(demand)).set_index("neighbourhood_id")
    assert np.isnan(table.loc["N04", "stress_share_without"])
    assert np.isnan(table.loc["N04", "stress_share_difference"])
    assert table.loc["N01", "stress_share_without"] >= 0.0


def test_the_neighbourhood_over_tolerance_is_named_with_the_reason():
    table = impact_table(prepare_readings(_demand()), thresholds=_fixed_thresholds()).set_index(
        "neighbourhood_id"
    )
    assert table["above_tolerance"].to_dict() == {"N01": True, "N02": False, "N03": False}
    # the mean moves by 1.9%, inside the 2% tolerance, so only the other two figures are named
    assert table.loc["N01", "reasons"] == "demand_total; stress_frequency"
    assert table.loc["N03", "reasons"] == ""


def test_a_wider_tolerance_clears_the_neighbourhood():
    table = impact_table(
        prepare_readings(_demand()),
        demand_tolerance=0.05,
        stress_tolerance=0.05,
        thresholds=_fixed_thresholds(),
    )
    assert not table["above_tolerance"].any()


def test_a_tighter_tolerance_adds_the_mean_and_the_small_neighbourhood():
    table = impact_table(
        prepare_readings(_demand()),
        demand_tolerance=0.001,
        stress_tolerance=0.005,
        thresholds=_fixed_thresholds(),
    ).set_index("neighbourhood_id")
    assert table.loc["N01", "reasons"] == "demand_total; demand_mean; stress_frequency"
    assert table.loc["N03", "reasons"] == "demand_total"


def test_report_writes_the_table_and_the_run_report_section(tmp_path):
    result = write_imputation_report(_demand(), tmp_path, thresholds=_fixed_thresholds())
    written = pd.read_csv(tmp_path / "imputation_impact.csv")
    assert written["neighbourhood_id"].tolist() == ["N01", "N02", "N03"]
    section = json.loads((tmp_path / "run_report.json").read_text())["imputation_impact"]
    assert section["data_period"] == {"start": "2013-03-04", "end": "2013-03-13"}
    assert section["half_hours_imputed"] == 5
    assert section["share_imputed"] == {"N01": 0.0083, "N02": 0.0, "N03": 0.0021}
    assert section["above_tolerance"] == {"N01": "demand_total; stress_frequency"}
    assert result["summary"]["demand_tolerance"] == 0.02


def test_report_with_nothing_above_tolerance_lists_no_neighbourhoods(tmp_path):
    write_imputation_report(_site("N01"), tmp_path)
    section = json.loads((tmp_path / "run_report.json").read_text())["imputation_impact"]
    assert section["above_tolerance"] == {}
    assert section["half_hours_imputed"] == 0
