"""P95 threshold stability across years and window lengths (DRG-225)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.threshold_stability import (
    all_windows,
    baseline_assessment,
    recommend_per_neighbourhood,
    recommend_window,
    reference_thresholds,
    stability_table,
    window_thresholds,
    write_stability_report,
    yearly_thresholds,
)


def _demand(growth_per_year: float = 0.0, years: int = 3, seed: int = 1) -> pd.DataFrame:
    """Half-hourly demand with a yearly cycle, an evening peak, noise and optional growth."""
    stamps = pd.date_range("2012-01-01", periods=365 * years * 48, freq="30min")
    rng = np.random.default_rng(seed)
    season = 10.0 + 4.0 * np.cos(2 * np.pi * (stamps.dayofyear - 15) / 365.25)
    slot = stamps.hour * 2 + stamps.minute // 30
    shape = 1.0 + 0.4 * np.sin(2 * np.pi * (slot - 30) / 48)
    elapsed_years = (stamps - stamps[0]).days / 365.0
    values = season * shape * (1.0 + growth_per_year * elapsed_years) + rng.normal(0.0, 0.3, len(stamps))
    return pd.DataFrame({"timestamp": stamps, "neighbourhood_id": "N01", "demand_kwh": values})


def _two_sites(**kwargs) -> pd.DataFrame:
    first = _demand(seed=1, **kwargs)
    second = _demand(seed=2, **kwargs).assign(
        neighbourhood_id="N02", demand_kwh=lambda d: d["demand_kwh"] * 1.5
    )
    return pd.concat([first, second], ignore_index=True)


def test_reference_is_the_full_period_p95():
    demand = _demand()
    assert reference_thresholds(demand)["N01"] == pytest.approx(np.percentile(demand["demand_kwh"], 95))


def test_yearly_thresholds_deviate_little_when_each_year_is_a_full_cycle():
    yearly = yearly_thresholds(_demand())
    assert yearly["year"].tolist() == [2012, 2013, 2014]
    assert yearly["deviation_pct"].abs().max() < 2.0
    assert yearly["full_year"].all()


def test_yearly_change_is_only_between_complete_years():
    yearly = yearly_thresholds(_demand(years=2).iloc[:-17000]).set_index("year")  # 2013 is cut short
    assert not bool(yearly.loc[2013, "full_year"])
    assert pd.isna(yearly.loc[2013, "change_pct"])


def test_windows_start_every_step_and_must_fit_inside_the_data():
    windows = window_thresholds(_demand(), 365)
    assert windows["window_days"].eq(365).all()
    assert windows["start"].diff().dropna().eq(pd.Timedelta(days=30)).all()
    assert len(windows) == 25  # starts at day 0, 30, ..., 720 of 1095


def test_a_window_with_gaps_is_skipped():
    demand = _demand(years=1)
    demand = demand[~((demand["timestamp"] >= "2012-02-01") & (demand["timestamp"] < "2012-02-20"))]
    windows = window_thresholds(demand, 30)
    assert not windows["start"].between("2012-01-05", "2012-02-19").any()


def test_all_windows_covers_every_length():
    windows = all_windows(_demand(), (30, 90))
    assert sorted(windows["window_days"].unique()) == [30, 90]


def test_short_windows_move_the_threshold_far_more_than_year_long_windows():
    demand = _demand()
    stability = stability_table(all_windows(demand, (30, 365)), reference_thresholds(demand)).set_index(
        "window_days"
    )
    assert stability.loc[30, "max_abs_dev_pct"] > 15.0
    assert stability.loc[365, "max_abs_dev_pct"] < 3.0
    assert stability.loc[30, "spread_pct"] > stability.loc[365, "spread_pct"]


def test_a_length_with_one_window_is_not_judged():
    demand = _demand(years=1)
    stability = stability_table(all_windows(demand, (30, 365)), reference_thresholds(demand)).set_index(
        "window_days"
    )
    assert stability.loc[365, "n_windows"] == 1
    assert not bool(stability.loc[365, "judged"])
    assert bool(stability.loc[30, "judged"])


def test_the_year_long_window_is_the_shortest_stable_one_for_a_seasonal_series():
    demand = _two_sites()
    stability = stability_table(all_windows(demand), reference_thresholds(demand))
    recommendation = recommend_window(stability, tolerance_pct=5.0)
    assert recommendation["window_days"] == 365
    assert recommendation["worst_deviation_pct"] <= 5.0
    per_site = recommend_per_neighbourhood(stability, 5.0).set_index("neighbourhood_id")
    assert per_site["shortest_stable_window_days"].tolist() == [365, 365]


def test_no_window_is_stable_when_demand_grows_quickly():
    demand = _demand(growth_per_year=0.4)
    stability = stability_table(all_windows(demand), reference_thresholds(demand))
    recommendation = recommend_window(stability, tolerance_pct=5.0)
    assert recommendation["window_days"] is None
    assert "trend" in recommendation["reason"]


def test_report_gives_the_recommendation_and_the_dates(tmp_path):
    result = write_stability_report(_demand(), tmp_path)
    section = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))["p95_stability"]
    assert section["recommendation"]["window_days"] == 365
    assert section["data_period"] == {"start": "2012-01-01", "end": "2014-12-30"}
    assert set(section["reference_p95_kwh"]) == {"N01"}
    assert (tmp_path / "p95_stability_by_window.csv").exists()
    assert len(result["yearly"]) == 3


def test_missing_columns_are_reported():
    with pytest.raises(ValueError, match="demand_kwh"):
        reference_thresholds(_demand().drop(columns=["demand_kwh"]))


def test_baseline_assessment_compares_the_baseline_with_the_recommended_window():
    recommendation = {"window_days": 365, "tolerance_pct": 5.0}
    assert "at least the recommended 365" in baseline_assessment(recommendation, 730)
    assert "shorter than the recommended 365" in baseline_assessment(recommendation, 90)
    assert "cannot be confirmed" in baseline_assessment({"window_days": None, "tolerance_pct": 5.0}, 730)


def test_report_carries_the_baseline_assessment_when_a_baseline_is_given(tmp_path):
    write_stability_report(_demand(), tmp_path, baseline_days=90)
    section = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))["p95_stability"]
    assert "shorter than the recommended 365" in section["baseline_assessment"]
    write_stability_report(_demand(), tmp_path)
    again = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))["p95_stability"]
    assert again["baseline_assessment"] is None
