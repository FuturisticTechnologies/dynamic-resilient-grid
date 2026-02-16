"""Battery and flexible-load dispatch effect on peak demand (DRG-240)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.dispatch_peak_effect import (
    align_runs,
    daily_peak_effect,
    dispatch_footprint,
    peak_moves,
    peak_per_neighbourhood,
    unmatched_half_hours,
    write_dispatch_report,
)


def _frame(nid: str, peak_slot: int, peak_kwh: float, others: dict[int, float] | None = None, days: int = 3):
    """Three March days of flat 2 kWh demand with one named half-hour set to ``peak_kwh``."""
    stamps = pd.date_range("2013-03-04", periods=days * 48, freq="30min")
    slot = stamps.hour * 2 + stamps.minute // 30
    demand = np.full(len(stamps), 2.0)
    for at, value in {peak_slot: peak_kwh, **(others or {})}.items():
        demand[slot == at] = value
    return pd.DataFrame({"timestamp": stamps, "neighbourhood_id": nid, "demand_kwh": demand})


def _runs() -> tuple[pd.DataFrame, pd.DataFrame]:
    """N01 peak falls 8 to 6, N02 peak moves from 18:00 to 19:00 at the same height, N03 is unchanged."""
    baseline = pd.concat([_frame("N01", 36, 8.0), _frame("N02", 36, 8.0), _frame("N03", 36, 8.0)])
    dispatched = pd.concat(
        [
            _frame("N01", 36, 6.0),
            _frame("N02", 38, 8.0, others={36: 5.0}),
            _frame("N03", 36, 8.0),
        ]
    )
    return baseline.reset_index(drop=True), dispatched.reset_index(drop=True)


def test_align_pairs_each_half_hour():
    paired = align_runs(*_runs())
    assert len(paired) == 3 * 3 * 48
    n01 = paired[(paired["neighbourhood_id"] == "N01") & (paired["slot"] == 36)]
    assert (n01["change_kwh"] == -2.0).all()
    assert set(paired.columns) >= {"baseline_kwh", "dispatched_kwh", "date", "slot", "change_kwh"}


def test_align_rejects_a_missing_column():
    baseline, dispatched = _runs()
    with pytest.raises(ValueError, match="missing"):
        align_runs(baseline.drop(columns="demand_kwh"), dispatched)


def test_align_rejects_runs_that_share_nothing():
    baseline, dispatched = _runs()
    dispatched["timestamp"] = dispatched["timestamp"] + pd.Timedelta(days=365)
    with pytest.raises(ValueError, match="share no half-hours"):
        align_runs(baseline, dispatched)


def test_peak_reduction_for_each_neighbourhood():
    table = peak_per_neighbourhood(align_runs(*_runs())).set_index("neighbourhood_id")
    assert table.loc["N01", "baseline_peak_kwh"] == 8.0
    assert table.loc["N01", "dispatched_peak_kwh"] == 6.0
    assert table.loc["N01", "reduction_kwh"] == 2.0
    assert table.loc["N01", "reduction_pct"] == pytest.approx(25.0)
    assert table["effect"].to_dict() == {"N01": "fell", "N02": "unchanged", "N03": "unchanged"}


def test_a_peak_that_moves_at_the_same_height_is_not_a_reduction():
    table = peak_per_neighbourhood(align_runs(*_runs())).set_index("neighbourhood_id")
    assert table.loc["N02", "reduction_kwh"] == 0.0
    assert bool(table.loc["N02", "peak_time_changed"])
    assert not bool(table.loc["N03", "peak_time_changed"])


def test_each_day_is_classed():
    daily = daily_peak_effect(align_runs(*_runs()))
    assert len(daily) == 9
    by_site = daily.groupby("neighbourhood_id")["effect"].agg(lambda s: set(s)).to_dict()
    assert by_site == {"N01": {"fell"}, "N02": {"moved"}, "N03": {"unchanged"}}
    n02 = daily[daily["neighbourhood_id"] == "N02"]
    assert (n02["baseline_slot"] == 36).all()
    assert (n02["dispatched_slot"] == 38).all()
    assert n02["slot_moved"].all()


def test_rounding_noise_is_not_an_effect():
    baseline, dispatched = _runs()
    quiet = dispatched["neighbourhood_id"] == "N03"
    dispatched.loc[quiet, "demand_kwh"] = dispatched.loc[quiet, "demand_kwh"] * (1 + 1e-12)
    daily = daily_peak_effect(align_runs(baseline, dispatched))
    assert set(daily.loc[daily["neighbourhood_id"] == "N03", "effect"]) == {"unchanged"}


def test_a_higher_peak_with_dispatch_is_reported_as_a_rise():
    baseline, dispatched = _runs()
    raised = (dispatched["neighbourhood_id"] == "N03") & (dispatched["timestamp"].dt.hour == 18)
    dispatched.loc[raised, "demand_kwh"] = 9.0
    daily = daily_peak_effect(align_runs(baseline, dispatched))
    assert set(daily.loc[daily["neighbourhood_id"] == "N03", "effect"]) == {"rose"}


def test_moves_name_the_half_hours():
    moves = peak_moves(daily_peak_effect(align_runs(*_runs())))
    assert len(moves) == 1
    row = moves.iloc[0]
    assert (row["neighbourhood_id"], row["from_time"], row["to_time"], row["days"]) == (
        "N02",
        "18:00",
        "19:00",
        3,
    )
    assert row["first_date"] == pd.Timestamp("2013-03-04")
    assert row["last_date"] == pd.Timestamp("2013-03-06")


def test_no_moves_gives_an_empty_table_with_the_columns():
    baseline, _ = _runs()
    moves = peak_moves(daily_peak_effect(align_runs(baseline, baseline)))
    assert moves.empty
    assert "to_time" in moves.columns


def test_footprint_lists_the_neighbourhood_where_nothing_changed():
    table = dispatch_footprint(align_runs(*_runs())).set_index("neighbourhood_id")
    assert table["no_difference"].to_dict() == {"N01": False, "N02": False, "N03": True}
    assert table.loc["N01", "half_hours_changed"] == 3
    assert table.loc["N01", "max_abs_change_kwh"] == 2.0
    assert table.loc["N02", "half_hours_changed"] == 6
    assert table.loc["N02", "net_change_kwh"] == pytest.approx(9.0)
    assert table.loc["N03", "max_abs_change_kwh"] == 0.0


def test_unmatched_half_hours_are_counted():
    baseline, dispatched = _runs()
    short = dispatched.iloc[1:].reset_index(drop=True)
    assert unmatched_half_hours(baseline, short) == {"baseline_only": 1, "dispatched_only": 0}


def test_report_writes_tables_and_the_run_report_section(tmp_path):
    result = write_dispatch_report(*_runs(), tmp_path)
    for name in (
        "dispatch_peak_by_neighbourhood",
        "dispatch_peak_by_day",
        "dispatch_peak_moves",
        "dispatch_footprint",
    ):
        assert (tmp_path / f"{name}.csv").exists()
    section = json.loads((tmp_path / "run_report.json").read_text())["dispatch_peak_effect"]
    assert section["data_period"] == {"start": "2013-03-04", "end": "2013-03-06"}
    assert section["peak_reduction_kwh"] == {"N01": 2.0, "N02": 0.0, "N03": 0.0}
    assert section["peak_reduction_pct"]["N01"] == 25.0
    assert section["days_peak_moved"] == {"N01": 0, "N02": 3, "N03": 0}
    assert section["no_difference"] == ["N03"]
    assert result["summary"]["unmatched_half_hours"] == {"baseline_only": 0, "dispatched_only": 0}


def test_report_keeps_other_sections_of_the_run_report(tmp_path):
    (tmp_path / "run_report.json").write_text(json.dumps({"stress": {"n_events": 4}}))
    write_dispatch_report(*_runs(), tmp_path)
    report = json.loads((tmp_path / "run_report.json").read_text())
    assert report["stress"] == {"n_events": 4}
    assert "dispatch_peak_effect" in report
