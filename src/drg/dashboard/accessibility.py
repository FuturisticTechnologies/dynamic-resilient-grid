"""Greyscale and colour-blindness check for the status palette (DRG-156).

Status colours must stay distinguishable without colour: every status also
carries an icon and a text label (see ``theme.severity_badge``). This module
checks the palette itself. It simulates protanopia, deuteranopia and
tritanopia with the Machado et al. (2009) severity-1.0 matrices, converts to
greyscale with Rec. 709 luminance, and reports the WCAG contrast of each
colour against the page background and the distance between every pair of
statuses after simulation.

The distance threshold is a rule of thumb for a quick screen, not a standard;
the log records the numbers so a reviewer can judge them.
"""

from __future__ import annotations

from collections.abc import Mapping
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

# Machado, Oliveira & Fernandes (2009), severity 1.0, applied to linear RGB
_MACHADO = {
    "protanopia": np.array(
        [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]]
    ),
    "deuteranopia": np.array(
        [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]]
    ),
    "tritanopia": np.array(
        [[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.303900]]
    ),
}
PAIR_DISTANCE_MIN = 0.12  # on a 0-1 scale per channel, Euclidean in sRGB after simulation
CONTRAST_MIN = 3.0  # WCAG non-text contrast against the background


def hex_to_rgb(colour: str) -> np.ndarray:
    value = colour.lstrip("#")
    if len(value) != 6:
        raise ValueError(f"colour {colour!r} is not a six-digit hex value")
    return np.array([int(value[i : i + 2], 16) / 255.0 for i in (0, 2, 4)])


def _linear(rgb: np.ndarray) -> np.ndarray:
    return np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)


def _encoded(linear: np.ndarray) -> np.ndarray:
    linear = np.clip(linear, 0.0, 1.0)
    return np.where(linear <= 0.0031308, 12.92 * linear, 1.055 * linear ** (1 / 2.4) - 0.055)


def simulate(rgb: np.ndarray, deficiency: str) -> np.ndarray:
    """How an sRGB colour looks to a viewer with the given deficiency."""
    if deficiency not in _MACHADO:
        raise ValueError(f"unknown deficiency {deficiency!r}")
    return _encoded(_MACHADO[deficiency] @ _linear(rgb))


def greyscale(rgb: np.ndarray) -> float:
    """Relative luminance (Rec. 709 on linear light), 0 black to 1 white."""
    lin = _linear(rgb)
    return float(0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2])


def contrast_ratio(a: np.ndarray, b: np.ndarray) -> float:
    la, lb = greyscale(a), greyscale(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def palette_check(
    palette: Mapping[str, str],
    background: str = "#FFFFFF",
    views: tuple[str, ...] = ("normal", *_MACHADO, "greyscale"),
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Contrast per status and distance per status pair, for each view of the palette."""
    colours = {k: hex_to_rgb(v) for k, v in palette.items()}
    bg = hex_to_rgb(background)
    contrast_rows, pair_rows = [], []
    for view in views:
        if view == "normal":
            seen = colours
        elif view == "greyscale":
            seen = {k: np.repeat(greyscale(v), 3) for k, v in colours.items()}
        else:
            seen = {k: simulate(v, view) for k, v in colours.items()}
        bg_seen = bg if view in ("normal", "greyscale") else simulate(bg, view)
        for name, rgb in seen.items():
            contrast_rows.append(
                {
                    "view": view,
                    "status": name,
                    "contrast_vs_background": round(contrast_ratio(rgb, bg_seen), 2),
                    "passes_contrast": contrast_ratio(rgb, bg_seen) >= CONTRAST_MIN,
                }
            )
        for (a, ra), (b, rb) in combinations(seen.items(), 2):
            distance = float(np.linalg.norm(ra - rb))
            pair_rows.append(
                {
                    "view": view,
                    "pair": f"{a} / {b}",
                    "distance": round(distance, 3),
                    "distinct": distance >= PAIR_DISTANCE_MIN,
                }
            )
    return pd.DataFrame(contrast_rows), pd.DataFrame(pair_rows)


def write_log(palette: Mapping[str, str], path: Path, background: str = "#FFFFFF") -> dict[str, int]:
    """Write the greyscale and colour-blindness findings as a Markdown log."""
    # alias keys that share one colour are checked once; the log lists them
    unique: dict[str, str] = {}
    aliases: dict[str, list[str]] = {}
    for name, colour in palette.items():
        key = colour.upper()
        unique.setdefault(key, colour)
        aliases.setdefault(key, []).append(name)
    shared = {k: v for k, v in aliases.items() if len(v) > 1}
    contrast, pairs = palette_check({f"{'/'.join(v)}": unique[k] for k, v in aliases.items()}, background)
    failing_pairs = pairs[~pairs["distinct"]]
    failing_contrast = contrast[~contrast["passes_contrast"]]
    lines = [
        "# Status palette: greyscale and colour-blindness check",
        "",
        f"Background: {background}. Thresholds: pair distance >= {PAIR_DISTANCE_MIN}, "
        f"contrast >= {CONTRAST_MIN}:1.",
        "Every status also carries an icon and a text label, so a pair that is hard to tell apart "
        "by colour is still readable.",
        "",
        "## Alias keys sharing one colour",
        "",
        "\n".join(f"- {' = '.join(v)} ({k})" for k, v in shared.items()) or "None.",
        "",
        "## Pairs that are not distinct",
        "",
        failing_pairs.to_markdown(index=False) if len(failing_pairs) else "None.",
        "",
        "## Statuses below the contrast threshold",
        "",
        failing_contrast.to_markdown(index=False) if len(failing_contrast) else "None.",
        "",
        "## All contrast values",
        "",
        contrast.to_markdown(index=False),
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return {"pairs_not_distinct": int(len(failing_pairs)), "contrast_failures": int(len(failing_contrast))}
