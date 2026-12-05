"""Live context panel: temperature and carbon intensity with source and age (DRG-154).

``fetch_context_snapshot`` already retries and degrades when a feed is down.
This module adds what the panel needs on top of that:

* each feed is labelled ``live``, ``stale`` (older than the configured limit)
  or ``unavailable`` (no value), together with its source and retrieval time;
* snapshots are cached for a fixed interval, and when a refresh fails the last
  good snapshot is kept and labelled stale rather than blanking the panel;
* a labelled fallback is returned when nothing has ever been fetched, so the
  rest of the page does not depend on the feeds.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pandas as pd

LIVE, STALE, UNAVAILABLE = "live", "stale", "unavailable"
STATUS_ICON = {LIVE: "✔", STALE: "◷", UNAVAILABLE: "✖"}
TEMPERATURE, CARBON = "Temperature", "Carbon intensity"


@dataclass(frozen=True)
class FeedView:
    name: str
    value: float | None
    unit: str
    source: str
    retrieved_at: str | None
    age_minutes: float | None
    status: str
    label: str

    @property
    def badge(self) -> str:
        return f"{STATUS_ICON[self.status]} {self.status.capitalize()}"


def _age_minutes(retrieved_at: str | None, now: pd.Timestamp) -> float | None:
    if not retrieved_at:
        return None
    stamp = pd.Timestamp(retrieved_at)
    if stamp.tzinfo is None:
        stamp = stamp.tz_localize("UTC")
    return max(0.0, (now - stamp).total_seconds() / 60.0)


def _feed(
    name: str,
    value: Any,
    unit: str,
    source: str | None,
    retrieved_at: str | None,
    now: pd.Timestamp,
    stale_after_minutes: float,
) -> FeedView:
    source_text = source or "no source"
    age = _age_minutes(retrieved_at, now)
    if value is None or source in (None, "unavailable"):
        status = UNAVAILABLE
        label = f"{name} unavailable: no value from {source_text}"
    elif age is None or age > stale_after_minutes:
        status = STALE
        when = "unknown time" if age is None else f"{age:.0f} min ago"
        label = f"{name} is stale: retrieved {when} from {source_text}"
    else:
        status = LIVE
        label = f"{name} from {source_text}, retrieved {age:.0f} min ago"
    return FeedView(
        name=name,
        value=None if value is None else float(value),
        unit=unit,
        source=source_text,
        retrieved_at=retrieved_at,
        age_minutes=None if age is None else round(age, 1),
        status=status,
        label=label,
    )


def build_panel(
    snapshot: dict[str, Any],
    *,
    now: pd.Timestamp | None = None,
    stale_after_minutes: float = 60.0,
) -> list[FeedView]:
    """Temperature and carbon-intensity feeds, each labelled for the panel."""
    now = now if now is not None else pd.Timestamp.now(tz="UTC")
    retrieved = snapshot.get("retrieved_at")
    weather = snapshot.get("weather") or {}
    carbon = snapshot.get("carbon_intensity") or {}
    carbon_value = carbon.get("regional_forecast_gco2_kwh")
    if carbon_value is None:
        carbon_value = carbon.get("national_forecast_gco2_kwh")
    return [
        _feed(
            TEMPERATURE,
            weather.get("temperature_c"),
            "°C",
            weather.get("source"),
            retrieved,
            now,
            stale_after_minutes,
        ),
        _feed(
            CARBON,
            carbon_value,
            "gCO₂/kWh",
            carbon.get("source"),
            retrieved,
            now,
            stale_after_minutes,
        ),
    ]


def empty_snapshot() -> dict[str, Any]:
    """Labelled fallback used when no feed has ever returned a snapshot."""
    return {
        "retrieved_at": None,
        "weather": {"temperature_c": None, "source": "unavailable"},
        "carbon_intensity": {"source": "unavailable"},
    }


class SnapshotCache:
    """Keep one snapshot for ``ttl_seconds``; on a failed refresh keep the last good one."""

    def __init__(self, ttl_seconds: float, clock: Callable[[], float] = time.monotonic) -> None:
        if ttl_seconds <= 0:
            raise ValueError("cache interval must be positive")
        self.ttl_seconds = float(ttl_seconds)
        self._clock = clock
        self._value: dict[str, Any] | None = None
        self._stored_at: float | None = None

    def get(self, fetch: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        now = self._clock()
        fresh = (
            self._value is not None
            and self._stored_at is not None
            and now - self._stored_at < self.ttl_seconds
        )
        if fresh:
            return self._value  # type: ignore[return-value]
        try:
            value = fetch()
        except Exception:
            # keep the previous snapshot; its retrieved_at ages it into "stale"
            return self._value if self._value is not None else empty_snapshot()
        self._value, self._stored_at = value, now
        return value
