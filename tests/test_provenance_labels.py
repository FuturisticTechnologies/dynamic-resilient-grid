"""DRG-145: the provenance label vocabulary and the per-label counts."""

from __future__ import annotations

import pandas as pd
import pytest

from drg.data.provenance_labels import (
    FALLBACK,
    MEASUREMENT,
    PROJECTION,
    PROVENANCE_COLUMN,
    PROVENANCE_LABELS,
    SYNTHETIC,
    invalid_labels,
    label_for_source,
    provenance_counts,
    provenance_report,
)


def test_there_are_exactly_four_labels():
    assert PROVENANCE_LABELS == (MEASUREMENT, PROJECTION, FALLBACK, SYNTHETIC)


@pytest.mark.parametrize(
    ("source", "label"),
    [
        ("measured", MEASUREMENT),
        ("open-meteo-era5", MEASUREMENT),
        ("low-carbon-london", MEASUREMENT),
        ("climatology-proxy", PROJECTION),
        ("interpolated", FALLBACK),
        ("synthetic", SYNTHETIC),
    ],
)
def test_existing_source_values_map_to_a_label(source, label):
    assert label_for_source(source) == label


def test_unknown_source_is_refused_not_guessed():
    with pytest.raises(ValueError, match="no provenance label"):
        label_for_source("some-new-feed")


def test_invalid_labels_flags_missing_and_unknown_rows():
    s = pd.Series([MEASUREMENT, None, "estimated", FALLBACK])
    assert invalid_labels(s).tolist() == [False, True, True, False]


def test_counts_list_every_label_with_rows_and_share():
    df = pd.DataFrame({PROVENANCE_COLUMN: [MEASUREMENT] * 3 + [PROJECTION]})
    counts = provenance_counts(df)
    assert list(counts) == list(PROVENANCE_LABELS)
    assert counts[MEASUREMENT] == {"rows": 3, "share": 0.75}
    assert counts[PROJECTION] == {"rows": 1, "share": 0.25}
    assert counts[FALLBACK] == {"rows": 0, "share": 0.0}


def test_counts_report_unlabelled_rows_instead_of_hiding_them():
    df = pd.DataFrame({PROVENANCE_COLUMN: [MEASUREMENT, None]})
    assert provenance_counts(df)["unlabelled"] == {"rows": 1, "share": 0.5}


def test_a_table_without_the_column_is_all_unlabelled():
    assert provenance_counts(pd.DataFrame({"x": [1, 2]})) == {"unlabelled": {"rows": 2, "share": 1.0}}


def test_report_skips_empty_tables():
    full = pd.DataFrame({PROVENANCE_COLUMN: [SYNTHETIC]})
    report = provenance_report({"weather": full, "carbon": pd.DataFrame(), "demand": None})
    assert list(report) == ["weather"]
