"""Calibration report and the calibrate_synthetic.py command line."""

from __future__ import annotations

import importlib.util
import json

import pytest

from drg.config import PROJECT_ROOT
from drg.reporting.calibration_report import build_calibration_report


@pytest.fixture(scope="module")
def report(synthetic_default, tmp_path_factory):
    out = tmp_path_factory.mktemp("calibration")
    return build_calibration_report(synthetic_default, out, include_diversity=False)


def test_report_files_written(report):
    out = report.report_path.parent
    for name in (
        "calibration_report.md",
        "calibration_metrics.csv",
        "calibration_metrics.json",
        "data_contract.csv",
        "profile_table.csv",
        "monthly_table.csv",
    ):
        assert (out / name).exists(), name


def test_all_figures_rendered(report):
    expected = {
        "daily_profiles",
        "monthly_seasonality",
        "temperature_response",
        "daylight_saving_step",
        "end_use_decomposition",
    }
    assert expected <= set(report.figures)
    for path in report.figures.values():
        assert path.stat().st_size > 10_000, path


def test_markdown_summary(report):
    text = report.report_path.read_text(encoding="utf-8")
    assert "**Overall: PASS**" in text
    assert "## Calibration targets" in text
    assert "figures/daily_profiles.png" in text
    assert "diversity_scaling_slope" in text  # listed even when skipped


def test_metrics_json(report):
    payload = json.loads((report.report_path.parent / "calibration_metrics.json").read_text())
    assert payload["passed"] is True
    assert payload["contract_passed"] is True
    assert payload["statistics"]["annual_kwh_per_household"] > 0


def test_cli_quick_run(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "calibrate_synthetic", PROJECT_ROOT / "scripts" / "calibrate_synthetic.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.main(["--quick", "--out", str(tmp_path)]) == 0
    assert (tmp_path / "calibration_report.md").exists()
