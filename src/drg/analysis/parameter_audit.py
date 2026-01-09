"""Automated audit of derived figures against UK planning ranges (DRG-149).

Every scenario reports a few figures that planners compare with published
planning assumptions: EV and heat-pump ADMD and the energy per car per day. The
ranges live in ``electrification.planning_ranges`` in the configuration. On every
run each applicable figure is checked, and a figure outside its range becomes a
warning. The figure itself is never changed.

A figure is *not applicable* when the technology is not adopted in that scenario
(its adoption is zero, so the figure has no meaning) or the value is missing.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import pandas as pd

# figure -> the adoption level that must be non-zero for the figure to apply
FIGURE_ADOPTION: dict[str, str] = {
    "ev_admd_kw": "ev_adoption",
    "ev_kwh_per_car_per_day": "ev_adoption",
    "heat_pump_admd_kw": "hp_adoption",
}

AUDIT_COLUMNS: tuple[str, ...] = ("figure", "value", "lower", "upper", "status", "source")
IN_RANGE, OUT_OF_RANGE, NOT_APPLICABLE = "IN RANGE", "OUT OF RANGE", "NOT APPLICABLE"


@dataclass(frozen=True)
class PlanningRange:
    figure: str
    lower: float
    upper: float
    source: str


def load_planning_ranges(section: Mapping[str, Any] | None) -> dict[str, PlanningRange]:
    """Read the configured ranges. Raises ``ValueError`` on a missing or inverted band."""
    ranges: dict[str, PlanningRange] = {}
    for figure, spec in (section or {}).items():
        if figure not in FIGURE_ADOPTION:
            raise ValueError(f"planning range for unknown figure {figure!r}")
        lower, upper = float(spec["lower"]), float(spec["upper"])
        if lower > upper:
            raise ValueError(f"planning range {figure}: lower {lower} is above upper {upper}")
        source = str(spec.get("source", "")).strip()
        if not source:
            raise ValueError(f"planning range {figure} has no source")
        ranges[figure] = PlanningRange(figure, lower, upper, source)
    return ranges


def audit_figures(values: Mapping[str, Any], ranges: Mapping[str, PlanningRange]) -> pd.DataFrame:
    """Check one scenario's figures. ``values`` is a scenario summary or grid row."""
    rows = []
    for figure, rng in ranges.items():
        value = values.get(figure, math.nan)
        adoption_key = FIGURE_ADOPTION[figure]
        adopted = float(values.get(adoption_key, 0.0) or 0.0) > 0.0
        if not adopted or value is None or not math.isfinite(float(value)):
            status = NOT_APPLICABLE
        elif rng.lower <= float(value) <= rng.upper:
            status = IN_RANGE
        else:
            status = OUT_OF_RANGE
        rows.append(
            {
                "figure": figure,
                "value": float(value) if value is not None else math.nan,
                "lower": rng.lower,
                "upper": rng.upper,
                "status": status,
                "source": rng.source,
            }
        )
    return pd.DataFrame(rows, columns=list(AUDIT_COLUMNS))


def audit_grid(grid: pd.DataFrame, ranges: Mapping[str, PlanningRange]) -> pd.DataFrame:
    """Audit every scenario row of a sweep or sensitivity grid."""
    parts = []
    for idx, row in grid.reset_index(drop=True).iterrows():
        table = audit_figures(row.to_dict(), ranges)
        table.insert(0, "label", row.get("label", str(idx)))
        parts.append(table)
    if not parts:
        return pd.DataFrame(columns=["label", *AUDIT_COLUMNS])
    return pd.concat(parts, ignore_index=True)


def audit_warnings(table: pd.DataFrame) -> list[str]:
    """One human-readable warning per out-of-range figure."""
    bad = table[table["status"] == OUT_OF_RANGE]
    return [
        f"{r.figure} = {r.value:.2f} is outside the planning range {r.lower:g}-{r.upper:g} ({r.source})"
        for r in bad.itertuples(index=False)
    ]
