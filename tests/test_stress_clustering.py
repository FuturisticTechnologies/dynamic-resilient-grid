"""Stress event duration and clustering analysis (DRG-226)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.stress_clustering import (
    add_gaps_and_clusters,
    attach_temperature,
    cluster_table,
    clustering_summary,
    compare_scenarios,
    duration_table,
    prepare_events,
    profile_by,
    scenario_events,
    write_clustering_report,
)
from drg.stress.detection import StressThresholds


def _event(nid: str, start: str, periods: int) -> dict:
    first = pd.Timestamp(start)
    last = first + pd.Timedelta(minutes=30 * (periods - 1))
    return {
        "neighbourhood_id": nid,
        "start": first,
        "end": last,
        "duration_periods": periods,
        "duration_hours": periods * 0.5,
    }


def _events() -> pd.DataFrame:
    """N01: two events 2 h apart on Monday 7 Jan, one on Wednesday 9 Jan, one on Tuesday 16 Jul."""
    rows = [
        _event("N01", "2013-01-07 17:00", 2),
        _event("N01", "2013-01-07 20:00", 3),
        _event("N01", "2013-01-09 18:00", 4),
        _event("N01", "2013-07-16 17:30", 2),
        _event("N02", "2013-01-08 18:00", 2),
    ]
    return pd.DataFrame(rows)


def test_prepare_adds_season_and_weekday():
    frame = prepare_events(_events())
    assert frame["weekday"].tolist()[:3] == ["Monday", "Monday", "Wednesday"]
    assert frame["season"].tolist()[-2:] == ["summer", "winter"]


def test_duration_table_counts_events_in_each_length_class():
    table = duration_table(_events()).set_index("neighbourhood_id")
    assert table.loc["N01", "n_events"] == 4
    assert table.loc["N01", "max_hours"] == 2.0
    assert table.loc["N01", "mean_hours"] == pytest.approx(1.375)
    assert table.loc["N01", "up to 1 h"] == 2
    assert table.loc["N01", "1-2 h"] == 2
    assert table.loc["N01", "over 3 h"] == 0


def test_missing_columns_are_reported():
    with pytest.raises(ValueError, match="duration_hours"):
        prepare_events(_events().drop(columns=["duration_hours"]))


def test_gap_is_measured_from_the_end_of_the_last_half_hour():
    frame = add_gaps_and_clusters(_events()).set_index(["neighbourhood_id", "start"])
    second = frame.loc[("N01", pd.Timestamp("2013-01-07 20:00"))]
    assert second["gap_hours"] == pytest.approx(2.0)  # 17:30 + 30 min = 18:00, then 2 h to 20:00
    assert pd.isna(frame.loc[("N01", pd.Timestamp("2013-01-07 17:00")), "gap_hours"])


def test_events_less_than_a_day_apart_share_a_cluster():
    clusters = cluster_table(_events())
    n01 = clusters[clusters["neighbourhood_id"] == "N01"]
    assert n01["n_events"].tolist() == [2, 1, 1]
    assert n01["span_hours"].iloc[0] == pytest.approx(4.5)  # 17:00 to 21:30


def test_summary_gives_the_share_of_events_in_clusters():
    summary = clustering_summary(_events()).set_index("neighbourhood_id")
    assert summary.loc["N01", "n_clusters"] == 3
    assert summary.loc["N01", "share_in_clusters"] == pytest.approx(0.5)
    assert summary.loc["N01", "largest_cluster_events"] == 2
    assert summary.loc["N02", "share_in_clusters"] == 0.0


def test_season_and_weekday_shares():
    season = profile_by(_events(), "season").set_index("season")
    assert season.loc["winter", "n_events"] == 4
    assert season.loc["summer", "share_pct"] == pytest.approx(20.0)
    assert season.loc["spring", "n_events"] == 0
    weekday = profile_by(_events(), "weekday").set_index("weekday")
    assert weekday.loc["Monday", "n_events"] == 2
    assert weekday.loc["Saturday", "n_events"] == 0
    assert weekday["even_share_pct"].iloc[0] == pytest.approx(100 / 7)


def test_temperature_at_the_start_of_each_event_gives_its_band():
    stamps = pd.date_range("2013-01-01", "2013-07-31", freq="30min")
    weather = pd.DataFrame({"timestamp": stamps, "temperature_c": np.where(stamps.month == 7, 20.0, 3.0)})
    profile = profile_by(attach_temperature(_events(), weather), "temperature_band").set_index(
        "temperature_band"
    )
    assert profile.loc["0-5 C", "n_events"] == 4
    assert profile.loc["15 C and above", "n_events"] == 1
    assert profile.loc["below 0 C", "n_events"] == 0


def _scenario_frame() -> pd.DataFrame:
    """Four days for N01. Baseline stress at half-hours 20-23 and 30-31 (and a single one at 100);
    the scenario adds shoulders that join the first two runs and turn the single one into an event."""
    stamps = pd.date_range("2013-01-07", periods=192, freq="30min")
    base = np.full(192, 5.0)
    base[20:24] = 10.0
    base[30:32] = 10.0
    base[100] = 10.0
    electrified = base.copy()
    electrified[24:30] = 8.0
    electrified[[98, 99, 101, 102]] = 8.0
    return pd.DataFrame(
        {"timestamp": stamps, "neighbourhood_id": "N01", "base_kwh": base, "electrified_kwh": electrified}
    )


def _thresholds() -> dict[str, StressThresholds]:
    return {"N01": StressThresholds("N01", 95.0, 8.0, 9.0, 5.0, 1.0, 10.0, 192)}


def test_scenario_events_use_the_baseline_threshold():
    events = scenario_events(_scenario_frame(), _thresholds())
    assert events["baseline"]["duration_periods"].tolist() == [4, 2]
    assert events["electrified"]["duration_periods"].tolist() == [12, 5]


def test_comparison_shows_longer_events_and_less_clustering_in_the_scenario():
    table = compare_scenarios(scenario_events(_scenario_frame(), _thresholds())).set_index("scenario")
    assert table.loc["baseline", "share_in_clusters"] == pytest.approx(1.0)
    assert table.loc["electrified", "share_in_clusters"] == pytest.approx(0.0)
    assert table.loc["electrified", "mean_hours_change"] == pytest.approx(4.25 - 1.5)
    assert table.loc["electrified", "events_vs_baseline_x"] == pytest.approx(1.0)


def test_comparison_needs_the_baseline():
    with pytest.raises(ValueError, match="baseline"):
        compare_scenarios({"electrified": _events()})


def test_report_writes_the_tables_and_a_dated_summary(tmp_path):
    events = scenario_events(_scenario_frame(), _thresholds())
    write_clustering_report(events, tmp_path)
    section = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))["stress_clustering"]
    assert section["baseline_events"] == 2
    assert section["scenarios"] == {"baseline": 2, "electrified": 2}
    assert section["data_period"] == {"start": "2013-01-07", "end": "2013-01-07"}
    assert (tmp_path / "stress_events_by_weekday.csv").exists()
    assert not (tmp_path / "stress_events_by_temperature_band.csv").exists()
