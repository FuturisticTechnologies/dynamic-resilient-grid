"""Effect of battery and flexible-load dispatch on neighbourhood peak demand (DRG-240).

The same neighbourhoods are run twice: once without dispatch and once with the modelled
battery and flexible-load dispatch. For each neighbourhood the highest half-hour of demand is
compared between the two runs, and the reduction is reported in kWh and as a share of the
baseline peak. The comparison is repeated for every day, so a day on which dispatch only moved
the peak to another half-hour can be told apart from a day on which the peak fell. Neighbourhoods
where dispatch changed nothing at all are listed.

A half-hour *slot* runs from 0 (00:00) to 47 (23:30).
"""

from __future__ import annotations

import pandas as pd

# a change smaller than this is rounding, not an effect of dispatch
TOLERANCE_KWH = 0.01
REQUIRED_COLUMNS = ("timestamp", "neighbourhood_id", "demand_kwh")
KEYS = ["timestamp", "neighbourhood_id"]
EFFECTS = ("fell", "moved", "unchanged", "rose")


def _require_columns(frame: pd.DataFrame, name: str) -> None:
    missing = [c for c in REQUIRED_COLUMNS if c not in frame.columns]
    if missing:
        raise ValueError(f"{name} demand table is missing {missing}")
