"""Click paths to each BRD headline output, from the landing page (DRG-157).

Every headline is listed with the steps a user takes. A step is either the
landing page itself (no click), a tab, or a button. The limit is three clicks.
``tests/test_navigation.py`` checks each step against the dashboard source, so
a renamed tab or heading fails the test rather than silently breaking the path.
The same data writes the walkthrough script for the UAT pack.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

MAX_CLICKS = 3

LANDING = "landing"
TAB = "tab"
BUTTON = "button"


@dataclass(frozen=True)
class Step:
    kind: str  # LANDING, TAB or BUTTON
    label: str
    clicks: int  # 0 for landing content that is already on screen


@dataclass(frozen=True)
class Headline:
    name: str
    steps: tuple[Step, ...]
    expected: str

    @property
    def clicks(self) -> int:
        return sum(step.clicks for step in self.steps)


HEADLINES: tuple[Headline, ...] = (
    Headline(
        "Forecast versus benchmark",
        (Step(LANDING, "Forecast R² metric in the top row", 0),),
        "The champion model's forecast R² is shown beside the other headline figures.",
    ),
    Headline(
        "Per-site stress statistics",
        (
            Step(LANDING, "Stress frequency metric in the top row", 0),
            Step(TAB, "Stress profile", 1),
        ),
        "Stress frequency, threshold and the stress profile for the chosen site.",
    ),
    Headline(
        "Grid result (scenario)",
        (Step(TAB, "Scenario studio", 1),),
        "Peak amplification, energy growth and the new peak under the chosen adoption.",
    ),
    Headline(
        "Elasticity of stress to adoption",
        (Step(TAB, "Sensitivity", 1),),
        "The adoption sensitivity section shows how peak and stress respond to each technology.",
    ),
    Headline(
        "SHAP rankings",
        (Step(TAB, "Explainability", 1),),
        "Global feature importance (mean absolute SHAP) and the stress-period ranking.",
    ),
    Headline(
        "Replay alert",
        (
            Step(TAB, "Replay (historical)", 0),
            Step(BUTTON, "▶ Play", 1),
            Step(BUTTON, "⏭ Step", 1),
        ),
        "Pressing play or step advances the replay and raises stress and pre-emptive alerts.",
    ),
)


def over_limit(headlines: tuple[Headline, ...] = HEADLINES) -> list[str]:
    """Headlines whose path is longer than the limit (empty when every path is short enough)."""
    return [h.name for h in headlines if h.clicks > MAX_CLICKS]


def write_walkthrough(path: Path, headlines: tuple[Headline, ...] = HEADLINES) -> Path:
    """The walkthrough script for the UAT pack: one section per headline."""
    lines = [
        "# Walkthrough: headline outputs in three clicks or fewer",
        "",
        "Start on the landing page. Each headline below lists the steps to reach it, the number of "
        f"clicks, and what you should see. Limit: {MAX_CLICKS} clicks.",
        "",
    ]
    for number, headline in enumerate(headlines, 1):
        lines += [f"## {number}. {headline.name} ({headline.clicks} click(s))", ""]
        for step_no, step in enumerate(headline.steps, 1):
            action = {"landing": "Look at", "tab": "Open the tab", "button": "Press"}[step.kind]
            lines.append(f"{step_no}. {action}: **{step.label}**")
        lines += ["", f"Expected: {headline.expected}", ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
