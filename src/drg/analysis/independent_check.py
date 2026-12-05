"""Independent recomputation of stress frequency and duration (DRG-159).

The stored outputs come from ``stress.detection`` and ``analysis.sensitivity``.
This module recomputes the same metrics from the raw half-hourly values with
plain loops, sharing no helper with them, and compares the two. A difference is
kept in the log with its likely cause, so a mismatch is explained rather than
hidden.

Definitions used here (the ones the stored outputs are meant to follow):

* stress frequency: share of a neighbourhood's half-hours at or above its
  threshold, in percent; the scenario value is the mean over neighbourhoods;
* event: a run of at least ``min_event_periods`` consecutive stress periods;
* mean event hours: mean event length in hours, per neighbourhood that has
  events; the scenario value is the mean over those neighbourhoods;
* stress events: the total number of events over all neighbourhoods.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

HOURS_PER_PERIOD = 0.5


@dataclass(frozen=True)
class Comparison:
    metric: str
    recomputed: float
    stored: float
    difference: float
    matches: bool
    note: str


def recompute_stress(
    frame: pd.DataFrame,
    thresholds: Mapping[str, float],
    *,
    value_col: str,
    neighbourhood_col: str = "neighbourhood_id",
    timestamp_col: str = "timestamp",
    min_event_periods: int = 2,
) -> dict[str, float]:
    """Stress frequency, mean event hours and event count from raw values."""
    frequencies: list[float] = []
    event_hours: list[float] = []
    n_events = 0
    for nid, part in frame.groupby(neighbourhood_col):
        threshold = float(thresholds[str(nid)])
        ordered = part.sort_values(timestamp_col)
        values = ordered[value_col].tolist()
        flagged = [v is not None and not math.isnan(v) and v >= threshold for v in values]
        frequencies.append(100.0 * sum(flagged) / len(flagged))
        lengths: list[int] = []
        run = 0
        for is_flag in flagged + [False]:
            if is_flag:
                run += 1
            else:
                if run >= min_event_periods:
                    lengths.append(run)
                run = 0
        n_events += len(lengths)
        if lengths:
            event_hours.append(sum(lengths) / len(lengths) * HOURS_PER_PERIOD)
    return {
        "stress_frequency_pct": sum(frequencies) / len(frequencies) if frequencies else float("nan"),
        "mean_event_hours": sum(event_hours) / len(event_hours) if event_hours else float("nan"),
        "n_stress_events": float(n_events),
    }


def compare(
    recomputed: Mapping[str, float],
    stored: Mapping[str, float],
    *,
    rel_tol: float = 1e-6,
) -> list[Comparison]:
    """Compare each metric; a mismatch gets a note that points at the likely cause."""
    causes = {
        "stress_frequency_pct": "stored value may use a different sample (neighbourhoods or window) or a "
        "different threshold",
        "mean_event_hours": "event length rule differs (minimum run length, or how gaps split a run)",
        "n_stress_events": "event counting differs (minimum run length or gap handling)",
    }
    rows = []
    for metric, cause in causes.items():
        a, b = float(recomputed[metric]), float(stored[metric])
        both_nan = math.isnan(a) and math.isnan(b)
        matches = both_nan or (
            not math.isnan(a) and not math.isnan(b) and math.isclose(a, b, rel_tol=rel_tol, abs_tol=1e-9)
        )
        note = "matches" if matches else cause
        rows.append(
            Comparison(
                metric, a, b, a - b if not (math.isnan(a) or math.isnan(b)) else float("nan"), matches, note
            )
        )
    return rows


def write_log(comparisons: list[Comparison], scenario: str, path: Path) -> dict[str, int]:
    table = pd.DataFrame([c.__dict__ for c in comparisons])
    mismatches = int((~table["matches"]).sum())
    lines = [
        "# Independent recomputation of stress frequency and duration",
        "",
        f"Scenario: {scenario}. Recomputed from raw half-hourly values, separately from the stored outputs.",
        "",
        table.to_markdown(index=False),
        "",
        f"Mismatches: {mismatches} of {len(table)} metrics.",
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return {"metrics": len(table), "mismatches": mismatches}
