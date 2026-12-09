"""Provenance audit of live-view values stays in step with the dashboard (DRG-163)."""

from __future__ import annotations

from pathlib import Path

from drg.dashboard.provenance import ENTRIES, STATUSES

ROOT = Path(__file__).resolve().parents[1] / "src" / "drg"
APP = (ROOT / "dashboard" / "app.py").read_text(encoding="utf-8") + (
    ROOT / "data" / "context_panel.py"
).read_text(encoding="utf-8")


def test_every_listed_label_still_appears_on_the_page():
    missing = [e.label for e in ENTRIES if e.label not in APP]
    assert missing == []


def test_every_status_is_from_the_agreed_vocabulary():
    assert all(e.status in STATUSES for e in ENTRIES)


def test_labelled_feeds_record_a_source_and_retrieval_age():
    feeds = [e for e in ENTRIES if e.value_kind == "live feed"]
    assert feeds and all("shown" in e.as_of for e in feeds)


def test_wrong_source_labels_are_called_out():
    wrong = [e for e in ENTRIES if e.status == "WRONG-SOURCE-LABEL"]
    assert wrong and all(e.note for e in wrong)
