"""Provenance labels for derived values (DRG-145).

Every value in the weather, carbon-intensity and demand tables says whether it
was measured, projected or substituted, so a labelled carbon-intensity
projection is never read as a measurement.

Four labels, in a ``provenance`` column next to the existing ``source`` column
(which keeps naming the feed or method):

* ``measurement`` -- observed by a meter, the ERA5 reanalysis or the ESO archive;
* ``projection``  -- derived for a period the source does not cover (carbon intensity
  before the ESO archive starts in 2018);
* ``fallback``    -- substituted because an external call failed or left a gap (FR-05);
* ``synthetic``   -- generated offline, never observed.
"""

from __future__ import annotations

import pandas as pd

MEASUREMENT = "measurement"
PROJECTION = "projection"
FALLBACK = "fallback"
SYNTHETIC = "synthetic"

PROVENANCE_COLUMN = "provenance"
PROVENANCE_LABELS: tuple[str, ...] = (MEASUREMENT, PROJECTION, FALLBACK, SYNTHETIC)

# the ``source`` values written before DRG-145, mapped to the label they imply
SOURCE_TO_LABEL: dict[str, str] = {
    "measured": MEASUREMENT,
    "open-meteo-era5": MEASUREMENT,
    "low-carbon-london": MEASUREMENT,
    "climatology-proxy": PROJECTION,
    "interpolated": FALLBACK,
    "synthetic": SYNTHETIC,
}


def label_for_source(source: object) -> str:
    """The provenance label implied by a legacy ``source`` value.

    An unknown or missing source is not guessed at: it raises, so a new feed has to be
    given a label on purpose.
    """
    try:
        return SOURCE_TO_LABEL[str(source)]
    except KeyError:
        raise ValueError(
            f"no provenance label for source {source!r}; known: {sorted(SOURCE_TO_LABEL)}"
        ) from None


def invalid_labels(series: pd.Series) -> pd.Series:
    """Rows whose label is missing or not one of :data:`PROVENANCE_LABELS`."""
    return series.isna() | ~series.isin(PROVENANCE_LABELS)


def provenance_counts(df: pd.DataFrame) -> dict[str, dict[str, float]]:
    """Row count and share per label, for the run report.

    Every label is listed, including those with no rows, so two reports can be
    compared key for key. A table without the column reports ``unlabelled`` rows
    instead of being skipped.
    """
    n = len(df)
    if PROVENANCE_COLUMN not in df.columns:
        return {"unlabelled": {"rows": n, "share": 1.0 if n else 0.0}}
    labelled = df[PROVENANCE_COLUMN]
    counts = {label: int((labelled == label).sum()) for label in PROVENANCE_LABELS}
    unlabelled = int(invalid_labels(labelled).sum())
    if unlabelled:
        counts["unlabelled"] = unlabelled
    return {
        label: {"rows": rows, "share": round(rows / n, 6) if n else 0.0} for label, rows in counts.items()
    }


def provenance_report(tables: dict[str, pd.DataFrame]) -> dict[str, dict[str, dict[str, float]]]:
    """Per-table provenance counts; an empty or absent table is left out."""
    return {name: provenance_counts(df) for name, df in tables.items() if df is not None and len(df)}
