"""Data source selection (DRG-178): synthetic by default, licensed only when configured."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("source", ROOT / "src" / "drg" / "data" / "source.py")
source = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(source)


def test_synthetic_is_the_default():
    assert source.resolve_source({}, {}).name == "synthetic"


def test_licensed_needs_a_path():
    with pytest.raises(ValueError, match="DRG_LICENSED_PATH"):
        source.resolve_source({"source": "licensed"}, {})


def test_environment_switches_source_without_a_code_change():
    spec = source.resolve_source({"source": "synthetic"}, {"DRG_DATA_SOURCE": "licensed", "DRG_LICENSED_PATH": "abfss://x"})
    assert spec.name == "licensed"


def test_unknown_source_is_rejected():
    with pytest.raises(ValueError, match="unknown data source"):
        source.resolve_source({"source": "scraped"}, {})


def test_provenance_hashes_the_path_instead_of_storing_it():
    spec = source.DataSource("licensed", "abfss://private/extract")
    record = source.provenance(spec)
    assert record["source"] == "licensed"
    assert "abfss" not in str(record)


def test_outputs_with_household_ids_are_refused():
    with pytest.raises(ValueError, match="household identifiers"):
        source.assert_aggregate_only(["neighbourhood_id", "LCLid"])
    source.assert_aggregate_only(["neighbourhood_id", "hour", "demand_kwh"])
