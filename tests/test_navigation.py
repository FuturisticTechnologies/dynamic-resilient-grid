"""Headline outputs are reachable within three clicks, and the steps match the dashboard (DRG-157)."""

from __future__ import annotations

from pathlib import Path

from drg.dashboard.navigation import HEADLINES, MAX_CLICKS, over_limit, write_walkthrough

APP = (Path(__file__).resolve().parents[1] / "src" / "drg" / "dashboard" / "app.py").read_text(
    encoding="utf-8"
)


def test_every_headline_is_within_the_click_limit():
    assert over_limit() == []
    assert all(h.clicks <= MAX_CLICKS for h in HEADLINES)


def test_each_tab_step_names_a_tab_that_exists():
    tab_line = APP.split("tab_replay, tab_stress, tab_scenario, tab_sens, tab_explain = st.tabs(", 1)[1]
    tab_labels = tab_line.split("]", 1)[0]
    for headline in HEADLINES:
        for step in headline.steps:
            if step.kind == "tab":
                assert f'"{step.label}"' in tab_labels, step.label


def test_button_steps_exist_in_the_replay_controls():
    for headline in HEADLINES:
        for step in headline.steps:
            if step.kind == "button":
                assert step.label.split(" ", 1)[1] in APP, step.label


def test_landing_metrics_named_in_the_path_exist():
    assert '"Forecast R²"' in APP or "Forecast R" in APP
    assert "Stress frequency" in APP


def test_over_limit_flags_a_long_path():
    from drg.dashboard.navigation import Headline, Step

    long = Headline("x", tuple(Step("tab", f"t{i}", 1) for i in range(4)), "y")
    assert over_limit((long,)) == ["x"]


def test_walkthrough_is_written_for_uat(tmp_path):
    path = write_walkthrough(tmp_path / "walkthrough.md")
    text = path.read_text(encoding="utf-8")
    assert text.count("## ") == len(HEADLINES)
    assert "Limit: 3 clicks" in text
