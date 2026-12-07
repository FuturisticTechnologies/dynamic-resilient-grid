"""Deterministic household -> neighbourhood assignment tests (DRG-144, AC-15)."""

from __future__ import annotations

import subprocess
import sys

import pandas as pd
import pytest

from drg.data.aggregation import aggregate_to_neighbourhoods, assign_neighbourhoods, registered_counts
from drg.data.assignment import (
    assignment_config_hash,
    assignment_report,
    assignment_rule_statement,
    assignment_settings,
    verify_assignment_table,
    write_assignment_table,
)

IDS = [f"MAC{i:06d}" for i in range(400)]


def _reads(ids, periods=6):
    index = pd.date_range("2013-01-01", periods=periods, freq="30min")
    return pd.DataFrame(
        [(h, t, 0.1 + (i % 7) * 0.05) for i, h in enumerate(ids) for t in index],
        columns=["household_id", "timestamp", "demand_kwh"],
    )


def test_assignment_ignores_row_order():
    assert assign_neighbourhoods(IDS, 4, 100) == assign_neighbourhoods(IDS[::-1], 4, 100)


def test_salt_changes_the_assignment():
    a = assign_neighbourhoods(IDS, 4, 50, salt="salt-a")
    b = assign_neighbourhoods(IDS, 4, 50, salt="salt-b")
    assert a != b


def test_group_size_is_fixed_from_config():
    counts = registered_counts(assign_neighbourhoods(IDS, 4, 100, salt="s"))
    assert set(counts.values()) == {100}


def test_assignment_is_stable_across_processes():
    """Python's built-in hash() is randomised per process; ours must not be."""
    code = (
        "from drg.data.aggregation import assign_neighbourhoods;"
        "m=assign_neighbourhoods([f'MAC{i:06d}' for i in range(400)],4,100,'s');"
        "print(sorted(m.items())[:5])"
    )
    runs = {
        subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
        for _ in range(2)
    }
    assert len(runs) == 1


def test_aggregation_twice_is_bit_identical():
    """AC-15: two runs on the same inputs give identical neighbourhood series."""
    reads = _reads(IDS)
    first = aggregate_to_neighbourhoods(reads, 4, 100, salt="s")
    second = aggregate_to_neighbourhoods(reads.sample(frac=1.0, random_state=3), 4, 100, salt="s")
    pd.testing.assert_frame_equal(first, second, check_exact=True)
    assert first.to_csv(index=False) == second.to_csv(index=False)


def test_assignment_table_written_with_config_hash(tmp_path, cfg):
    settings = assignment_settings(cfg)
    membership = assign_neighbourhoods(IDS, 4, 100, settings["salt"])
    path = write_assignment_table(membership, settings, tmp_path)
    table = pd.read_csv(path)
    assert list(table.columns) == ["household_id", "neighbourhood_id", "config_hash"]
    assert table["config_hash"].eq(assignment_config_hash(settings)).all()
    assert assignment_config_hash(settings) in path.name
    assert verify_assignment_table(path, settings)
    assert not verify_assignment_table(path, {**settings, "salt": "other"})


def test_table_bytes_are_identical_between_runs(tmp_path, cfg):
    settings = assignment_settings(cfg)
    membership = assign_neighbourhoods(IDS, 4, 100, settings["salt"])
    a = write_assignment_table(membership, settings, tmp_path / "a").read_bytes()
    reordered = dict(reversed(list(membership.items())))
    b = write_assignment_table(reordered, settings, tmp_path / "b").read_bytes()
    assert a == b


def test_config_hash_tracks_every_setting(cfg):
    base = assignment_settings(cfg)
    h = assignment_config_hash(base)
    for key, value in [("salt", "x"), ("n_neighbourhoods", 9), ("households_per_neighbourhood", 7)]:
        assert assignment_config_hash({**base, key: value}) != h


def test_run_report_states_the_rule(cfg):
    settings = assignment_settings(cfg)
    block = assignment_report(cfg)
    assert block["assumption"] == "AS-01"
    assert "feeder" in block["rule"] and "random" in block["rule"]
    assert block["config_hash"] == assignment_config_hash(settings)
    assert str(settings["households_per_neighbourhood"]) in assignment_rule_statement(settings)


def test_bad_sizes_still_rejected():
    with pytest.raises(ValueError):
        assign_neighbourhoods(IDS, 0, 10, salt="s")
