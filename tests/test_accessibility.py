"""Greyscale and colour-blindness check of the status palette (DRG-156)."""

from __future__ import annotations

import numpy as np
import pytest

from drg.dashboard.accessibility import (
    contrast_ratio,
    greyscale,
    hex_to_rgb,
    palette_check,
    simulate,
    write_log,
)
from drg.dashboard.theme import STATUS

WHITE = "#FFFFFF"


def test_hex_parsing_and_bad_input():
    assert hex_to_rgb("#FFFFFF").tolist() == [1.0, 1.0, 1.0]
    with pytest.raises(ValueError, match="six-digit"):
        hex_to_rgb("#FFF")


def test_black_and_white_luminance_and_contrast():
    assert greyscale(hex_to_rgb("#000000")) == pytest.approx(0.0)
    assert greyscale(hex_to_rgb(WHITE)) == pytest.approx(1.0)
    assert contrast_ratio(hex_to_rgb("#000000"), hex_to_rgb(WHITE)) == pytest.approx(21.0)


def test_neutral_grey_is_unchanged_by_every_deficiency():
    grey = np.array([0.5, 0.5, 0.5])
    for deficiency in ("protanopia", "deuteranopia", "tritanopia"):
        assert np.allclose(simulate(grey, deficiency), grey, atol=0.02)


def test_unknown_deficiency_is_rejected():
    with pytest.raises(ValueError, match="unknown deficiency"):
        simulate(hex_to_rgb(WHITE), "achromatopsia")


def test_every_status_is_checked_in_every_view():
    contrast, pairs = palette_check(STATUS, WHITE)
    views = set(contrast["view"])
    assert views == {"normal", "protanopia", "deuteranopia", "tritanopia", "greyscale"}
    normal = contrast[contrast["view"] == "normal"]
    assert set(normal["status"]) == set(STATUS)
    assert not pairs.empty


def test_log_is_written_with_its_findings(tmp_path):
    path = tmp_path / "palette_check.md"
    counts = write_log(STATUS, path, WHITE)
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# Status palette")
    assert "## Pairs that are not distinct" in text
    assert set(counts) == {"pairs_not_distinct", "contrast_failures"}
