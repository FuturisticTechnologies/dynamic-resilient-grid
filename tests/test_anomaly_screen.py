"""Outlier and anomaly screening of half-hourly demand (DRG-228)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.anomaly_screen import (
    anomaly_counts,
    anomaly_list,
    flat_run_lengths,
    negative_mask,
    p95_effect,
    screen,
    write_anomaly_report,
)


def _demand(spikes: list[int] | None = None) -> pd.DataFrame:
    """Three weeks of one neighbourhood with a daily shape and noise, plus known anomalies:

    a spike at half-hour 300, a negative reading at 500, a flat run of 8 at 700 and one of 14 at 900.
    """
    stamps = pd.date_range("2013-03-04", periods=21 * 48, freq="30min")
    slot = np.arange(len(stamps)) % 48
    rng = np.random.default_rng(3)
    values = (5.0 + 3.0 * np.sin(2 * np.pi * (slot - 30) / 48) + rng.normal(0.0, 0.1, len(stamps))).round(3)
    values[300] *= 5
    values[500] = -2.0
    values[700:708] = 4.2
    values[900:914] = 3.3
    for index in spikes or []:
        values[index] *= 3
    return pd.DataFrame({"timestamp": stamps, "neighbourhood_id": "N01", "demand_kwh": values})


def test_negative_readings_are_found():
    assert negative_mask(pd.Series([1.0, -0.1, 0.0, np.nan])).tolist() == [False, True, False, False]


def test_flat_run_lengths_count_the_whole_run_for_every_member():
    lengths = flat_run_lengths(pd.Series([1.0, 2.0, 2.0, 2.0, 3.0, np.nan, 3.0]))
    assert lengths.iloc[:5].tolist() == [1, 3, 3, 3, 1]
    assert pd.isna(lengths.iloc[5])
    assert lengths.iloc[6] == 1


def test_each_injected_anomaly_is_found_with_one_kind():
    found = anomaly_list(screen(_demand())).set_index("timestamp")
    stamps = _demand()["timestamp"]
    assert found.loc[stamps[300], "kind"] == "spike"
    assert found.loc[stamps[500], "kind"] == "negative"
    assert found["kind"].value_counts().to_dict() == {"flat_line": 22, "spike": 1, "negative": 1}
    assert found.loc[stamps[705], "kind"] == "flat_line"
    assert found.index.is_unique


def test_a_clean_series_has_no_anomalies():
    clean = _demand().iloc[:200]
    assert anomaly_list(screen(clean)).empty


def test_treatment_depends_on_kind_and_gap_length():
    screened = screen(_demand()).set_index("timestamp")
    stamps = _demand()["timestamp"]
    assert screened.loc[stamps[300], "treatment"] == "set missing, interpolated"
    assert screened.loc[stamps[500], "treatment"] == "set missing, interpolated"
    assert screened.loc[stamps[703], "treatment"] == "kept, flagged"  # flat run of 8: a short stretch
    assert screened.loc[stamps[905], "treatment"] == "set missing, left as gap"  # flat run of 14


def test_treated_values_are_interpolated_kept_or_missing():
    screened = screen(_demand()).set_index("timestamp")
    stamps = _demand()["timestamp"]
    assert 0 < screened.loc[stamps[300], "treated_kwh"] < 12  # back to a normal value
    assert screened.loc[stamps[500], "treated_kwh"] > 0
    assert screened.loc[stamps[703], "treated_kwh"] == 4.2
    assert pd.isna(screened.loc[stamps[905], "treated_kwh"])


def test_counts_by_neighbourhood_and_month():
    counts = anomaly_counts(screen(_demand()))
    assert counts["month"].tolist() == ["2013-03"]
    row = counts.iloc[0]
    assert (row["negative"], row["flat_line"], row["spike"], row["total"]) == (1, 22, 1, 24)


def test_effect_on_p95_matches_a_direct_recomputation():
    screened = screen(_demand())
    effect = p95_effect(screened).iloc[0]
    assert effect["p95_treated_kwh"] == pytest.approx(np.percentile(screened["treated_kwh"].dropna(), 95))
    assert effect["p95_raw_kwh"] == pytest.approx(np.percentile(screened["demand_kwh"], 95))
    assert effect["anomaly_half_hours"] == 24


def test_many_spikes_pull_the_raw_threshold_up():
    spikes = list(range(10, 1000, 15))  # 66 spikes, about 6.5% of the readings
    effect = p95_effect(screen(_demand(spikes))).iloc[0]
    assert effect["change_pct"] < -10.0
    short = _demand().iloc[:300].copy()  # under two weeks: the plain robust test is used
    short.loc[100, "demand_kwh"] = 80.0
    assert (screen(short)["kind"] == "spike").sum() == 1


def test_report_gives_counts_treatments_and_rules(tmp_path):
    result = write_anomaly_report(_demand(), tmp_path)
    section = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))["anomaly_screen"]
    assert section["anomalies_by_kind"] == {"flat_line": 22, "spike": 1, "negative": 1}
    assert section["treatment_by_kind"]["flat_line"] == {"kept, flagged": 8, "set missing, left as gap": 14}
    assert section["rules"]["flat_set_missing_periods"] == 12
    assert section["data_period"] == {"start": "2013-03-04", "end": "2013-03-24"}
    assert (tmp_path / "anomaly_list.csv").exists()
    assert len(result["anomalies"]) == 24


def test_missing_columns_are_reported():
    with pytest.raises(ValueError, match="demand_kwh"):
        screen(_demand().drop(columns=["demand_kwh"]))
