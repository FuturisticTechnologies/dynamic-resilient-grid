"""EV charging profile validation against published profiles (DRG-219)."""

from __future__ import annotations

import json
from functools import lru_cache

import numpy as np
import pandas as pd
import pytest

from drg.analysis.ev_profile_validation import (
    compare_profiles,
    likely_cause,
    load_published_profile,
    modelled_profile,
    profile_metrics,
    record_differences,
    write_ev_validation_report,
)
from drg.simulation.electrification import EVConfig


@lru_cache(maxsize=1)
def _modelled() -> pd.DataFrame:
    return modelled_profile(n_households=200, days=14, seed=5)


def _published(
    shift_slots: int = 0, scale: float = 1.0, source: str = "test reference, 2024"
) -> pd.DataFrame:
    """The modelled profile moved earlier by ``shift_slots`` half-hours and scaled."""
    frame = _modelled().copy()
    for day_type in frame["day_type"].unique():
        rows = frame["day_type"] == day_type
        frame.loc[rows, "kw_per_ev"] = np.roll(frame.loc[rows, "kw_per_ev"].to_numpy(), -shift_slots) * scale
    frame["source"] = source
    return frame


def test_profile_metrics_find_peak_slot_size_and_energy():
    power = np.zeros(48)
    power[36] = 4.0
    power[37] = 2.0
    profile = pd.DataFrame({"day_type": "weekday", "half_hour": range(48), "kw_per_ev": power})
    metrics = profile_metrics(profile).iloc[0]
    assert metrics["peak_slot"] == 36
    assert metrics["peak_kw"] == 4.0
    assert metrics["daily_kwh"] == pytest.approx(3.0)


def test_published_profile_needs_every_half_hour_and_a_source():
    good = _published()
    assert len(load_published_profile(good)) == len(good)
    with pytest.raises(ValueError, match="half-hour"):
        load_published_profile(good.iloc[1:])
    with pytest.raises(ValueError, match="source"):
        load_published_profile(good.assign(source=""))
    with pytest.raises(ValueError, match="missing"):
        load_published_profile(good.drop(columns=["source"]))
    with pytest.raises(ValueError, match="negative"):
        load_published_profile(good.assign(kw_per_ev=-1.0))


def test_published_profile_can_be_read_from_csv(tmp_path):
    path = tmp_path / "published.csv"
    _published().to_csv(path, index=False)
    assert load_published_profile(path)["source"].iloc[0] == "test reference, 2024"


def test_modelled_profile_has_both_day_types_and_the_configured_energy():
    profile = _modelled()
    assert set(profile["day_type"]) == {"weekday", "weekend"}
    assert profile.groupby("day_type").size().eq(48).all()
    daily = profile_metrics(profile)["daily_kwh"]
    assert daily.between(3.0, 8.0).all()  # about 5 kWh per EV per day at 6,800 miles a year


def test_an_empty_fleet_is_rejected():
    with pytest.raises(ValueError, match="no EVs"):
        modelled_profile(n_households=10, adoption=0.0)


def test_identical_profile_is_within_every_tolerance():
    comparison = compare_profiles(_modelled(), load_published_profile(_published()))
    assert comparison["within_tolerance"].all()
    assert comparison["difference"].abs().max() == pytest.approx(0.0)
    assert len(comparison) == 6  # two day types, three metrics


def test_difference_above_tolerance_is_recorded_with_a_cause():
    published = load_published_profile(_published(shift_slots=6, scale=0.5))
    comparison = compare_profiles(_modelled(), published)
    row = comparison[
        (comparison["day_type"] == "weekday") & (comparison["metric"] == "peak_time_minutes")
    ].iloc[0]
    assert row["difference"] == pytest.approx(180.0)
    assert not row["within_tolerance"]
    recorded = record_differences(comparison)
    assert len(recorded) == 6
    assert recorded["likely_cause"].str.len().gt(20).all()
    assert recorded["likely_cause"].str.contains("later than published").any()


def test_tolerance_can_be_widened():
    published = load_published_profile(_published(shift_slots=6))
    comparison = compare_profiles(_modelled(), published, {"peak_time_minutes": 240.0})
    assert comparison[comparison["metric"] == "peak_time_minutes"]["within_tolerance"].all()


def test_cause_names_the_setting_behind_the_difference():
    cfg = EVConfig(weekday_arrival_mean_h=19.0, charger_kw=11.0)
    assert "19 h" in likely_cause("peak_time_minutes", 90.0, cfg)
    assert "11 kW" in likely_cause("peak_size_pct", 30.0, cfg)
    assert "miles a year" in likely_cause("daily_energy_pct", -20.0, cfg)


def test_peak_time_difference_goes_the_short_way_round_midnight():
    published = _published()
    model = _modelled().copy()
    model.loc[model["day_type"] == "weekday", "kw_per_ev"] = 0.0
    model.loc[(model["day_type"] == "weekday") & (model["half_hour"] == 47), "kw_per_ev"] = 3.0
    published.loc[published["day_type"] == "weekday", "kw_per_ev"] = 0.0
    published.loc[(published["day_type"] == "weekday") & (published["half_hour"] == 1), "kw_per_ev"] = 3.0
    comparison = compare_profiles(model, load_published_profile(published))
    row = comparison[
        (comparison["day_type"] == "weekday") & (comparison["metric"] == "peak_time_minutes")
    ].iloc[0]
    assert row["difference"] == pytest.approx(-60.0)


def test_report_names_the_reference_and_counts_the_differences(tmp_path):
    write_ev_validation_report(_published(shift_slots=6), tmp_path, n_households=200, days=14, seed=5)
    section = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))["ev_profile_validation"]
    assert section["reference"] == ["test reference, 2024"]
    assert section["differences_above_tolerance"] >= 2
    assert section["data_period"] == {"start": "2013-01-07", "end": "2013-01-20"}
    assert (tmp_path / "ev_profile_differences.csv").exists()
    assert len(section["causes"]) == section["differences_above_tolerance"]
