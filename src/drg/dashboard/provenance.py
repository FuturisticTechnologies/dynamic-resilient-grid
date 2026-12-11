"""Provenance of the values on the live view (DRG-163).

Each derived value shown on the live view is listed with its source and whether
the page says where it comes from and as of when. ``status`` is one of:

* ``OK``                   -- source and date are shown with the value;
* ``PARTIAL``              -- source or method is shown elsewhere on the page, but not with the value;
* ``UNLABELLED``           -- nothing on the page says what period or source the value uses;
* ``WRONG-SOURCE-LABEL``   -- the label names one thing but the value is another.

``tests/test_provenance.py`` checks that every label still appears in the
dashboard source, so the list cannot drift away from the page unnoticed.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

OK, PARTIAL, UNLABELLED, WRONG = "OK", "PARTIAL", "UNLABELLED", "WRONG-SOURCE-LABEL"
STATUSES = (OK, PARTIAL, UNLABELLED, WRONG)


@dataclass(frozen=True)
class Provenance:
    label: str
    location: str
    value_kind: str
    source: str
    as_of: str  # the date or period shown on the page, or "not shown"
    status: str
    note: str


ENTRIES: tuple[Provenance, ...] = (
    Provenance(
        "Peak demand",
        "landing KPI row",
        "observed data",
        "neighbourhood demand (selected site)",
        "not shown",
        UNLABELLED,
        "no period stated; the window is the whole loaded history",
    ),
    Provenance(
        "stress threshold",
        "landing KPI row",
        "statistical threshold",
        "baseline demand distribution, per neighbourhood",
        "baseline period not shown",
        PARTIAL,
        "method is described in 'How stress is defined'; the baseline period is not",
    ),
    Provenance(
        "Stress frequency",
        "landing KPI row",
        "derived from observed data",
        "is_stress over the loaded history",
        "not shown",
        UNLABELLED,
        "no window stated, unlike the scenario metric",
    ),
    Provenance(
        "Load factor",
        "landing KPI row",
        "derived ratio",
        "mean / max of site demand",
        "not shown",
        UNLABELLED,
        "the definition and window are not on the page",
    ),
    Provenance(
        "Forecast R²",
        "landing KPI row",
        "model metric",
        "model_metrics.json, champion model on the test window",
        "test window not shown",
        PARTIAL,
        "the champion name is shown; the test window is not",
    ),
    Provenance(
        "Temperature",
        "sidebar, live context",
        "live feed",
        "Open-Meteo, or OpenWeatherMap when keyed",
        "retrieval age and source shown",
        OK,
        "label gives the source and minutes since retrieval (DRG-154)",
    ),
    Provenance(
        "Carbon intensity",
        "sidebar, live context",
        "live feed",
        "ESO Carbon Intensity API: regional forecast, else national forecast",
        "retrieval age and source shown",
        WRONG,
        "the label says intensity; the value is the forecast, which the label does not say",
    ),
    Provenance(
        "Measured",
        "replay header",
        "replayed observed data",
        "historical demand replayed on the replay clock",
        "replay clock shown",
        PARTIAL,
        "the banner says it is a replay; the metric label alone does not",
    ),
    Provenance(
        "Forecast",
        "replay header",
        "one-step model forecast",
        "champion model at the replay clock",
        "forecast time shown",
        OK,
        "label gives the forecast time and the value is labelled as a forecast",
    ),
    Provenance(
        "Stress state",
        "replay header",
        "derived severity state",
        "P95 threshold with the configured elevated band",
        "threshold method shown",
        OK,
        "state, icon and headroom are shown; the band is in config",
    ),
    Provenance(
        "Peak amplification",
        "scenario studio",
        "scenario output",
        "electrification scenario engine, selected adoption",
        "equipment profile shown",
        OK,
        "the caption names the equipment profile and its hash (DRG-150)",
    ),
    Provenance(
        "Stress frequency",
        "scenario studio",
        "scenario output",
        "scenario against the base case, same history",
        "change vs base shown",
        PARTIAL,
        "the change is shown; the window is not",
    ),
)


def audit_table(entries: tuple[Provenance, ...] = ENTRIES) -> pd.DataFrame:
    return pd.DataFrame([e.__dict__ for e in entries])


def write_log(path: Path, entries: tuple[Provenance, ...] = ENTRIES) -> dict[str, int]:
    table = audit_table(entries)
    counts = table["status"].value_counts().to_dict()
    lines = [
        "# Provenance of values on the live view",
        "",
        "Status: OK (source and date shown), PARTIAL (shown elsewhere on the page), "
        "UNLABELLED (no period or source), WRONG-SOURCE-LABEL (label and value differ).",
        "",
        table.to_markdown(index=False),
        "",
        "Counts: " + ", ".join(f"{k} {counts.get(k, 0)}" for k in STATUSES),
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return {k: int(counts.get(k, 0)) for k in STATUSES}
