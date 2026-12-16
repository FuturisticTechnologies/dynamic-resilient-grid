"""Licence guard (DRG-168): licensed smart-meter data must be refused, synthetic data allowed."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "check_licensed_data", ROOT / "scripts" / "check_licensed_data.py"
)
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)


def test_lcl_named_extract_is_blocked(tmp_path):
    extract = tmp_path / "LCL_meter_extract.csv"
    extract.write_text("x\n", encoding="utf-8")
    assert guard.violations(extract)


def test_lcl_header_is_blocked_even_under_a_neutral_name(tmp_path):
    extract = tmp_path / "readings.csv"
    extract.write_text("LCLid,stdorToU,DateTime,KWH/hh (per half hour)\n", encoding="utf-8")
    assert guard.violations(extract)


def test_synthetic_output_is_allowed(tmp_path):
    synthetic = tmp_path / "synthetic_meters.csv"
    synthetic.write_text("neighbourhood_id,timestamp,kwh\n", encoding="utf-8")
    assert guard.violations(synthetic) == []


def test_dockerignore_keeps_data_and_logs_out_of_images():
    lines = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert "data/" in lines
    assert "logs/" in lines


def test_any_file_under_the_raw_or_interim_area_is_blocked():
    assert guard.violations(Path("data/raw/readings.parquet"))
    assert guard.violations(Path("data/interim/households.csv"))


def test_gitkeep_placeholders_in_the_working_areas_are_allowed():
    assert guard.violations(Path("data/raw/.gitkeep")) == []
    assert guard.violations(Path("data/interim/.gitkeep")) == []
