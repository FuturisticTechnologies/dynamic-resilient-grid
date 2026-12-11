"""DRG-143: low-coverage day exclusion, gap repair, robust outliers and the run-report counts.

Each acceptance criterion from the ticket has its own test. The boundary cases
(38 vs 39 of 48 readings, a 6- vs 7-period gap) are checked exactly.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from drg.data.lcl_loader import (
    QualityRules,
    clean_demand,
    clean_demand_with_report,
    read_quality_report,
    robust_outlier_mask,
    short_gap_mask,
    write_quality_report,
)

START = "2014-01-01"


def _frame(values: np.ndarray, nid: str = "N01", start: str = START) -> pd.DataFrame:
    index = pd.date_range(start, periods=len(values), freq="30min")
    return pd.DataFrame(
        {
            "timestamp": index,
            "neighbourhood_id": nid,
            "demand_kwh": values,
            "n_households": 50,
            "n_households_registered": 50,
        }
    )


def _baseline(n_days: int, value: float = 10.0) -> np.ndarray:
    """A realistic-ish flat series with a little spread so the MAD is non-zero."""
    base = value + 0.1 * (np.arange(48 * n_days) % 5)
    return base.astype(float)


# --------------------------------------------------------------------------
# criterion 1: a day with fewer than 80% of its 48 half-hours present is excluded
# --------------------------------------------------------------------------
def test_day_with_38_of_48_readings_is_excluded_whole(cfg):
    values = _baseline(3)
    df = _frame(values).drop(index=[48 + i for i in range(0, 48, 5)][:10])  # 10 gone -> 38 present on day 2

    out, quality = clean_demand_with_report(df, cfg)

    day2 = out["timestamp"].dt.date == pd.Timestamp("2014-01-02").date()
    assert not day2.any(), "the thin day must be dropped in full, not partly counted"
    assert set(out["timestamp"].dt.date) == {pd.Timestamp("2014-01-01").date(), pd.Timestamp("2014-01-03").date()}
    row = quality.iloc[0]
    assert row["days_excluded"] == 1
    assert row["days_retained"] == 2


def test_day_with_exactly_39_of_48_readings_is_kept(cfg):
    values = _baseline(3)
    # nine scattered single gaps on day 2 -> 39 present (81%), all repairable
    drop = [48 + i for i in range(0, 45, 5)]
    assert len(drop) == 9
    df = _frame(values).drop(index=drop)

    out, quality = clean_demand_with_report(df, cfg)

    assert quality.iloc[0]["days_excluded"] == 0
    assert len(out) == 3 * 48, "a retained day keeps all 48 half-hours after repair"


def test_repair_cannot_rescue_a_thin_day(cfg):
    """Coverage is judged before repair: 38 present plus short gaps must still be excluded."""
    values = _baseline(2)
    drop = [48 + i for i in range(0, 48, 5)][:10]  # 10 single gaps, each one repairable on its own
    df = _frame(values).drop(index=drop)

    out, quality = clean_demand_with_report(df, cfg)

    assert quality.iloc[0]["days_excluded"] == 1
    assert not (out["timestamp"] >= pd.Timestamp("2014-01-02")).any()


# --------------------------------------------------------------------------
# criterion 2: short gaps repaired by a documented rule; longer gaps stay missing
# --------------------------------------------------------------------------
def test_gap_of_six_periods_is_repaired_and_flagged(cfg):
    values = _baseline(2)
    df = _frame(values).drop(index=list(range(10, 16)))  # run of 6

    out, quality = clean_demand_with_report(df, cfg)

    assert len(out) == 2 * 48
    repaired = out[out["timestamp"].isin(_frame(values).timestamp.iloc[10:16])]
    assert len(repaired) == 6
    assert repaired["is_imputed"].all()
    assert quality.iloc[0]["gaps_filled"] == 6
    assert quality.iloc[0]["half_hours_left_missing"] == 0


def test_gap_of_seven_periods_stays_missing_and_is_not_partly_filled(cfg):
    """interpolate(limit=6) alone would fill 6 of the 7; the whole run must stay missing."""
    values = _baseline(2)
    timestamps = _frame(values).timestamp
    df = _frame(values).drop(index=list(range(10, 17)))  # run of 7

    out, quality = clean_demand_with_report(df, cfg)

    assert not out["timestamp"].isin(timestamps.iloc[10:17]).any()
    assert len(out) == 2 * 48 - 7
    assert quality.iloc[0]["gaps_filled"] == 0
    assert quality.iloc[0]["half_hours_left_missing"] == 7


def test_short_gap_mask_measures_whole_runs():
    s = pd.Series([1, np.nan, np.nan, 4, np.nan, np.nan, np.nan, np.nan, 9.0])
    mask = short_gap_mask(s, max_len=2)
    assert mask.tolist() == [False, True, True, False, False, False, False, False, False]


# --------------------------------------------------------------------------
# criterion 3: implausible readings treated by a robust rule, never silently clipped
# --------------------------------------------------------------------------
def test_robust_mask_uses_median_and_mad():
    s = pd.Series([9.0, 10.0, 11.0, 10.0, 9.0, 11.0, 10.0, 10.0, 14.0])
    # median 10, MAD 1 -> threshold 3.5 flags only 14 (|4| > 3.5)
    assert robust_outlier_mask(s, 3.5).tolist() == [False] * 8 + [True]


def test_robust_mask_falls_back_to_mean_deviation_when_mad_is_zero():
    s = pd.Series([10.0, 10.0, 10.0, 10.0, 50.0])
    assert robust_outlier_mask(s, 3.5).tolist() == [False, False, False, False, True]


def test_spike_is_replaced_by_interpolation_not_clipped(cfg):
    values = _baseline(3)
    timestamps = _frame(values).timestamp
    spike_at = 100
    values[spike_at] = 5000.0

    out, quality = clean_demand_with_report(_frame(values), cfg)

    row = out.set_index("timestamp")["demand_kwh"]
    assert 5000.0 not in row.to_numpy(), "the spike must not survive, clipped or not"
    expected = (values[spike_at - 1] + values[spike_at + 1]) / 2
    assert row.loc[timestamps.iloc[spike_at]] == pytest.approx(expected, rel=1e-6)
    assert out.loc[out["timestamp"] == timestamps.iloc[spike_at], "is_imputed"].all()
    assert quality.iloc[0]["outliers_flagged"] == 1


def test_clean_demand_still_returns_only_the_frame(cfg):
    values = _baseline(2)
    out = clean_demand(_frame(values), cfg)
    assert isinstance(out, pd.DataFrame)
    assert len(out) == 2 * 48


# --------------------------------------------------------------------------
# criterion 4: excluded days and treated readings per neighbourhood in the run report
# --------------------------------------------------------------------------
def test_report_counts_are_per_neighbourhood(cfg):
    thin = _baseline(3)
    df_a = _frame(thin, nid="N01").drop(index=[48 + i for i in range(0, 48, 5)][:10])
    b_values = _baseline(3)
    b_values[30] = 4000.0
    df_b = _frame(b_values, nid="N02")
    df = pd.concat([df_a, df_b], ignore_index=True)

    _, quality = clean_demand_with_report(df, cfg)
    by_nid = quality.set_index("neighbourhood_id")

    assert by_nid.loc["N01", "days_excluded"] == 1
    assert by_nid.loc["N02", "days_excluded"] == 0
    assert by_nid.loc["N01", "outliers_flagged"] == 0
    assert by_nid.loc["N02", "outliers_flagged"] == 1
    assert by_nid.loc["N02", "readings_treated"] == by_nid.loc["N02", "outliers_flagged"] + by_nid.loc[
        "N02", "gaps_filled"
    ]


def test_quality_report_round_trips_to_json(cfg, tmp_path):
    df = _frame(_baseline(3)).drop(index=[48 + i for i in range(0, 48, 5)][:10])
    _, quality = clean_demand_with_report(df, cfg)
    rules = QualityRules.from_config(cfg)

    path = tmp_path / "data_quality.json"
    assert read_quality_report(path) is None, "no report yet"
    write_quality_report(quality, rules, path)
    loaded = read_quality_report(path)

    assert loaded["rules"] == {
        "expected_periods_per_day": 48,
        "min_coverage": 0.8,
        "max_gap_periods": 6,
        "outlier_mad_threshold": 3.5,
    }
    assert loaded["totals"]["days_excluded"] == 1
    assert loaded["neighbourhoods"][0]["neighbourhood_id"] == "N01"


def test_rules_come_from_config(cfg):
    rules = QualityRules.from_config(cfg)
    assert rules.expected_periods_per_day == 48
    assert rules.min_coverage == pytest.approx(0.8)
    assert rules.max_gap_periods == 6
    assert rules.outlier_mad_threshold == pytest.approx(3.5)
