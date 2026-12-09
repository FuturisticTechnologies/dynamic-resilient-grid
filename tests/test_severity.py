"""Severity states, headroom and alert kinds (DRG-153)."""

from __future__ import annotations

import pandas as pd
import pytest

from drg.config import load_config
from drg.stress.severity import (
    ALERT_FORECAST,
    ALERT_MEASURED,
    ICONS,
    LABELS,
    SeverityBands,
    alert_kind,
    badge,
    classify_severity,
    headroom,
)

BANDS = SeverityBands(elevated_ratio=0.85)


def test_states_follow_the_bands_against_the_threshold():
    demand = pd.Series([50.0, 84.9, 85.0, 99.9, 100.0, 120.0])
    states = classify_severity(demand, threshold=100.0, bands=BANDS).tolist()
    assert states == ["normal", "normal", "elevated", "elevated", "stress", "stress"]


def test_missing_demand_has_no_state():
    states = classify_severity(pd.Series([float("nan"), 90.0]), threshold=100.0, bands=BANDS)
    assert states.iloc[0] is None
    assert states.iloc[1] == "elevated"


def test_headroom_in_kw_and_percent_is_negative_when_over():
    result = headroom(pd.Series([80.0, 125.0]), threshold=100.0)
    assert result["headroom_kw"].tolist() == pytest.approx([20.0, -25.0])
    assert result["headroom_pct"].tolist() == pytest.approx([20.0, -25.0])


def test_bands_must_sit_strictly_inside_zero_and_one():
    with pytest.raises(ValueError, match="between 0 and 1"):
        SeverityBands(elevated_ratio=1.0)
    with pytest.raises(ValueError, match="between 0 and 1"):
        SeverityBands(elevated_ratio=0.0)


def test_bands_default_when_unset():
    assert SeverityBands.from_config(None).elevated_ratio == pytest.approx(0.85)


def test_configured_band_is_read_from_config():
    cfg = load_config()
    assert SeverityBands.from_config(cfg.stress.get("severity")).elevated_ratio == pytest.approx(0.85)


def test_threshold_must_be_positive():
    with pytest.raises(ValueError, match="positive"):
        classify_severity(pd.Series([1.0]), threshold=0.0, bands=BANDS)
    with pytest.raises(ValueError, match="positive"):
        headroom(pd.Series([1.0]), threshold=-1.0)


def test_each_state_has_an_icon_and_label_not_only_colour():
    for state in ("normal", "elevated", "stress"):
        text = badge(state)
        assert ICONS[state] in text and LABELS[state] in text
    with pytest.raises(ValueError, match="unknown severity state"):
        badge("critical")


def test_measured_alert_takes_precedence_over_forecast():
    assert alert_kind(is_stress=True, forecast_is_stress=True) == ALERT_MEASURED
    assert alert_kind(is_stress=False, forecast_is_stress=True) == ALERT_FORECAST
    assert alert_kind(is_stress=False, forecast_is_stress=False) is None
