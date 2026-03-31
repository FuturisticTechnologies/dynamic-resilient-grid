"""Run lock and atomic publishing for the shared artifact volume (DRG-196).

Two runs must never write at once, and a reader must see either the old
outputs or the new ones, never a mix.
"""

from __future__ import annotations

import pytest

from drg.publish import RunLockHeld, acquire_run_lock, publish_directory, release_run_lock


def test_second_run_is_refused_until_the_first_releases(tmp_path):
    acquire_run_lock(tmp_path)
    with pytest.raises(RunLockHeld):
        acquire_run_lock(tmp_path)

    release_run_lock(tmp_path)
    acquire_run_lock(tmp_path)


def test_publish_swaps_the_whole_directory_and_leaves_no_old_copy(tmp_path):
    live = tmp_path / "reports"
    live.mkdir()
    (live / "metrics.json").write_text("old", encoding="utf-8")

    staging = tmp_path / "reports.staging"
    staging.mkdir()
    (staging / "metrics.json").write_text("new", encoding="utf-8")

    publish_directory(staging, live)

    assert (live / "metrics.json").read_text(encoding="utf-8") == "new"
    assert not staging.exists()
    assert not (tmp_path / "reports.old").exists()
