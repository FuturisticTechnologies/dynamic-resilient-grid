"""Live context panel: labels, staleness, fallback and cache interval (DRG-154)."""

from __future__ import annotations

import pandas as pd
import pytest

from drg.data.context_panel import (
    CARBON,
    LIVE,
    STALE,
    TEMPERATURE,
    UNAVAILABLE,
    SnapshotCache,
    build_panel,
    empty_snapshot,
)

NOW = pd.Timestamp("2026-02-02T12:00:00Z")


def _snapshot(minutes_ago: float = 5.0, *, weather_source="open-meteo", carbon=None) -> dict:
    retrieved = (NOW - pd.Timedelta(minutes=minutes_ago)).isoformat()
    return {
        "retrieved_at": retrieved,
        "weather": {"temperature_c": 4.2, "source": weather_source},
        "carbon_intensity": (
            carbon
            if carbon is not None
            else {
                "regional_forecast_gco2_kwh": 180.0,
                "national_forecast_gco2_kwh": 170.0,
                "source": "carbon-intensity-api",
            }
        ),
    }


def _feed(panel, name):
    return next(f for f in panel if f.name == name)


def test_fresh_feeds_are_live_with_source_and_retrieval_age():
    panel = build_panel(_snapshot(5.0), now=NOW, stale_after_minutes=60)
    temp = _feed(panel, TEMPERATURE)
    assert temp.status == LIVE
    assert temp.source == "open-meteo"
    assert temp.age_minutes == pytest.approx(5.0)
    assert "retrieved 5 min ago" in temp.label
    assert temp.badge.startswith("✔")


def test_old_values_are_labelled_stale_not_live():
    panel = build_panel(_snapshot(90.0), now=NOW, stale_after_minutes=60)
    assert all(f.status == STALE for f in panel)
    assert "stale" in _feed(panel, TEMPERATURE).label


def test_carbon_uses_regional_value_then_national():
    regional = build_panel(_snapshot(), now=NOW)
    assert _feed(regional, CARBON).value == pytest.approx(180.0)
    national = build_panel(
        _snapshot(carbon={"national_forecast_gco2_kwh": 170.0, "source": "carbon-intensity-api"}), now=NOW
    )
    assert _feed(national, CARBON).value == pytest.approx(170.0)


def test_a_down_feed_is_labelled_unavailable_and_the_other_still_shows():
    panel = build_panel(_snapshot(weather_source="unavailable"), now=NOW)
    temp = _feed(panel, TEMPERATURE)
    assert temp.status == UNAVAILABLE
    assert "unavailable" in temp.label
    assert _feed(panel, CARBON).status == LIVE


def test_empty_fallback_labels_both_feeds_unavailable():
    panel = build_panel(empty_snapshot(), now=NOW)
    assert [f.status for f in panel] == [UNAVAILABLE, UNAVAILABLE]
    assert all(f.value is None for f in panel)


def test_cache_reuses_a_snapshot_within_the_interval_and_refetches_after():
    clock = {"t": 0.0}
    calls = []

    def fetch():
        calls.append(clock["t"])
        return _snapshot()

    cache = SnapshotCache(ttl_seconds=900, clock=lambda: clock["t"])
    cache.get(fetch)
    clock["t"] = 600.0
    cache.get(fetch)
    assert len(calls) == 1
    clock["t"] = 901.0
    cache.get(fetch)
    assert len(calls) == 2


def test_failed_refresh_keeps_the_last_good_snapshot():
    clock = {"t": 0.0}
    good = _snapshot()
    cache = SnapshotCache(ttl_seconds=60, clock=lambda: clock["t"])
    assert cache.get(lambda: good) is good

    def broken():
        raise RuntimeError("feed down")

    clock["t"] = 120.0
    assert cache.get(broken) is good


def test_failed_first_fetch_returns_the_labelled_fallback():
    def broken():
        raise RuntimeError("feed down")

    result = SnapshotCache(ttl_seconds=60).get(broken)
    assert result == empty_snapshot()


def test_cache_interval_must_be_positive():
    with pytest.raises(ValueError):
        SnapshotCache(ttl_seconds=0)
