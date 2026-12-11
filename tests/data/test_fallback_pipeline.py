"""End to end: no LCL files on disk -> calibrated synthetic fallback -> cleaned table.

This is the path a fresh clone, a reviewer or CI takes, so it must work with
no dataset, no API key and no network.
"""

from __future__ import annotations

import pytest

from drg.config import load_config
from drg.data.lcl_loader import build_neighbourhood_demand, discover_lcl_files
from drg.data.validation import validate_demand_table


@pytest.fixture
def offline_cfg(tmp_path, monkeypatch):
    # force the observed-weather lookup to fail fast, as it would offline
    monkeypatch.setattr("drg.data.lcl_loader._observed_temperature", lambda cfg, index: None)
    return load_config(
        overrides={
            "paths": {
                "data_dir": str(tmp_path / "data"),
                "raw_dir": str(tmp_path / "data/raw"),
                "interim_dir": str(tmp_path / "data/interim"),
                "processed_dir": str(tmp_path / "data/processed"),
                "external_dir": str(tmp_path / "data/external"),
                "artifact_dir": str(tmp_path / "artifacts"),
                "model_dir": str(tmp_path / "artifacts/models"),
                "figure_dir": str(tmp_path / "artifacts/figures"),
                "report_dir": str(tmp_path / "artifacts/reports"),
            },
            "data": {
                "lcl_glob": str(tmp_path / "data/raw/*.csv"),
                "synthetic": {"start": "2013-01-01", "end": "2013-03-01"},
            },
        }
    )


def test_no_lcl_files_found(offline_cfg):
    assert discover_lcl_files(offline_cfg) == []


def test_fallback_builds_a_contract_compliant_table(offline_cfg):
    df = build_neighbourhood_demand(offline_cfg, force=True)
    assert (df["source"] == "synthetic").all()
    assert offline_cfg.paths.neighbourhood_demand.exists()
    report = validate_demand_table(df.drop(columns="source"), require_complete_days=False, max_missing=0.0)
    assert report.passed, report.to_frame().to_string()


def test_fallback_disabled_raises(offline_cfg):
    offline_cfg.data["synthetic"]["enabled"] = False
    with pytest.raises(FileNotFoundError):
        build_neighbourhood_demand(offline_cfg, force=True)
