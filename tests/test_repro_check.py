"""Reproducibility check (DRG-176): hashing, normalisation, comparison and runtime limit."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("repro_check", ROOT / "scripts" / "repro_check.py")
repro = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(repro)


def _write_run(root: Path, *, generated_at: str, metric: float) -> None:
    reports = root / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "run_report.json").write_text(
        json.dumps({"generated_at": generated_at, "model": {"rmse": metric}}), encoding="utf-8"
    )
    (reports / "model_metrics.json").write_text(json.dumps({"rmse": metric}), encoding="utf-8")
    (reports / "sensitivity_grid.parquet").write_bytes(b"grid")


def test_timestamps_do_not_make_identical_runs_differ(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    _write_run(a, generated_at="2026-02-18T02:00:00", metric=0.9)
    _write_run(b, generated_at="2026-02-18T03:17:44", metric=0.9)
    assert repro.compare(a, b) == []


def test_a_changed_metric_is_reported(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    _write_run(a, generated_at="x", metric=0.9)
    _write_run(b, generated_at="x", metric=0.91)
    problems = repro.compare(a, b)
    assert any("run_report.json" in p for p in problems)
    assert any("model_metrics.json" in p for p in problems)


def test_a_missing_output_is_reported(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    _write_run(a, generated_at="x", metric=0.9)
    _write_run(b, generated_at="x", metric=0.9)
    (b / "reports" / "sensitivity_grid.parquet").unlink()
    assert any("missing" in p for p in repro.compare(a, b))


def test_runs_over_one_hour_are_flagged():
    assert repro.runtime_problems({"run A": 3599.0, "run B": 3601.0})
    assert repro.runtime_problems({"run A": 120.0, "run B": 130.0}) == []
