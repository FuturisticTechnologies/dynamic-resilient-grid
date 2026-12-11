"""Named severity states, headroom and alert kinds for the live view (DRG-153).

Each half-hour gets one state, read against the neighbourhood's P95 threshold:

* ``stress``   -- demand at or above the threshold;
* ``elevated`` -- demand at or above ``elevated_ratio`` x threshold but below it;
* ``normal``   -- anything lower.

The state is always shown with its icon and label as well as its colour, so it
does not rely on colour alone (DRG-156). Forecast-based pre-emptive alerts are
a different kind from measured alerts and carry their own label and icon, so a
forecast warning is never mistaken for a measured stress event.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import pandas as pd

STATES: tuple[str, ...] = ("normal", "elevated", "stress")
ICONS: Mapping[str, str] = {"normal": "✔", "elevated": "▲", "stress": "✖"}
LABELS: Mapping[str, str] = {"normal": "Normal", "elevated": "Elevated", "stress": "Stress"}
# colours are paired with the icon and label above; they are never the only cue
COLOURS: Mapping[str, str] = {"normal": "#2E7D32", "elevated": "#B26A00", "stress": "#C62828"}

ALERT_MEASURED = "measured"
ALERT_FORECAST = "forecast"
ALERT_LABELS: Mapping[str, str] = {
    ALERT_MEASURED: "Measured stress",
    ALERT_FORECAST: "Forecast pre-emptive alert",
}
ALERT_ICONS: Mapping[str, str] = {ALERT_MEASURED: "✖", ALERT_FORECAST: "◷"}


@dataclass(frozen=True)
class SeverityBands:
    elevated_ratio: float

    def __post_init__(self) -> None:
        if not 0.0 < self.elevated_ratio < 1.0:
            raise ValueError(f"severity elevated_ratio must be between 0 and 1 (got {self.elevated_ratio})")

    @classmethod
    def from_config(cls, section: Mapping[str, float] | None) -> SeverityBands:
        section = section or {}
        return cls(elevated_ratio=float(section.get("elevated_ratio", 0.85)))


def classify_severity(demand: pd.Series, threshold: float, bands: SeverityBands) -> pd.Series:
    """The named state of each demand value against the P95 threshold."""
    if not threshold > 0:
        raise ValueError(f"threshold must be positive (got {threshold})")
    values = pd.to_numeric(demand, errors="coerce")
    state = pd.Series("normal", index=demand.index, dtype=object)
    state[values >= bands.elevated_ratio * threshold] = "elevated"
    state[values >= threshold] = "stress"
    state[values.isna()] = None
    return state


def headroom(demand: pd.Series, threshold: float) -> pd.DataFrame:
    """Headroom to the threshold in kW and as a share of it; negative means over."""
    if not threshold > 0:
        raise ValueError(f"threshold must be positive (got {threshold})")
    values = pd.to_numeric(demand, errors="coerce")
    kw = threshold - values
    return pd.DataFrame(
        {"headroom_kw": kw, "headroom_pct": 100.0 * kw / threshold},
        index=demand.index,
    )


def alert_kind(is_stress: bool, forecast_is_stress: bool) -> str | None:
    """A measured alert wins over a forecast one; neither gives no alert."""
    if is_stress:
        return ALERT_MEASURED
    if forecast_is_stress:
        return ALERT_FORECAST
    return None


def badge(state: str) -> str:
    """Icon, label and colour for one state, for the live view."""
    if state not in STATES:
        raise ValueError(f"unknown severity state {state!r}")
    return f"{ICONS[state]} {LABELS[state]}"
