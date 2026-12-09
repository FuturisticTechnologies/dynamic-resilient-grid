"""Resuming the nightly pipeline after a failed stage (DRG-202).

A retry reuses the stages that finished under the same configuration, re-runs
the stage that failed and every stage after it, and starts clean when the
configuration has changed.
"""

from __future__ import annotations

import pytest

from drg.checkpoints import StageCheckpoints


def _stage_factory(calls: list[str]):
    def stage(name: str, value):
        def fn():
            calls.append(name)
            return value

        return fn

    return stage


def test_retry_reuses_finished_stages_and_reruns_the_failed_one(tmp_path):
    calls: list[str] = []
    stage = _stage_factory(calls)

    first = StageCheckpoints(tmp_path, "cfg-1", resume=False)
    assert first.run("ingest", stage("ingest", [1, 2])) == [1, 2]
    assert first.run("eda", stage("eda", {"ok": True})) == {"ok": True}

    def broken():
        calls.append("features")
        raise RuntimeError("disk full")

    with pytest.raises(RuntimeError):
        first.run("features", broken)

    retry = StageCheckpoints(tmp_path, "cfg-1", resume=True)
    assert retry.run("ingest", stage("ingest", None)) == [1, 2]
    assert retry.run("eda", stage("eda", None)) == {"ok": True}
    assert retry.run("features", stage("features", "built")) == "built"

    assert calls == ["ingest", "eda", "features", "features"]
    assert retry.reused == ["ingest", "eda"]
    assert retry.rerun == ["features"]


def test_changed_configuration_reruns_every_stage(tmp_path):
    calls: list[str] = []
    stage = _stage_factory(calls)

    first = StageCheckpoints(tmp_path, "cfg-1", resume=False)
    first.run("ingest", stage("ingest", 1))

    retry = StageCheckpoints(tmp_path, "cfg-2", resume=True)
    assert retry.run("ingest", stage("ingest", 2)) == 2

    assert retry.reused == []
    assert calls == ["ingest", "ingest"]


def test_rerunning_a_stage_invalidates_the_later_ones(tmp_path):
    calls: list[str] = []
    stage = _stage_factory(calls)

    first = StageCheckpoints(tmp_path, "cfg-1", resume=False)
    for name in ("ingest", "eda", "features"):
        first.run(name, stage(name, name))
    (tmp_path / "eda.pkl").unlink()

    retry = StageCheckpoints(tmp_path, "cfg-1", resume=True)
    assert retry.run("ingest", stage("ingest", None)) == "ingest"
    assert retry.run("eda", stage("eda", "eda")) == "eda"
    assert retry.run("features", stage("features", "features")) == "features"

    assert retry.reused == ["ingest"]
    assert retry.rerun == ["eda", "features"]
