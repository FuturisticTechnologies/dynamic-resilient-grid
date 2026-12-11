"""Data status file (DRG-211): a failed run must keep the last good refresh time."""

from __future__ import annotations

import pytest

from drg.status import read_status, write_status


def test_failed_refresh_keeps_the_last_successful_time(tmp_path):
    path = tmp_path / "status.json"

    ok = write_status(path, "ok", "Data refreshed")
    failed = write_status(path, "failed", "Refresh failed")

    assert ok.last_successful_refresh is not None
    assert failed.state == "failed"
    assert failed.last_successful_refresh == ok.last_successful_refresh
    assert read_status(path).state == "failed"


def test_unknown_state_is_rejected_and_missing_file_reads_as_none(tmp_path):
    path = tmp_path / "status.json"

    assert read_status(path) is None
    with pytest.raises(ValueError):
        write_status(path, "broken")
