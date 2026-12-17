"""Unit tests for the outbound allow-list matching rule (DRG-238)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_egress_allowlist.py"


@pytest.fixture(scope="module")
def checker():
    spec = importlib.util.spec_from_file_location("check_egress_allowlist", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "host, fqdn",
    [
        ("api.open-meteo.com", "api.open-meteo.com"),
        ("myacr.azurecr.io", "*.azurecr.io"),
        ("a.b.blob.core.windows.net", "*.blob.core.windows.net"),
    ],
)
def test_covered_matches_exact_and_wildcard(checker, host, fqdn):
    assert checker.covered(host, fqdn)


@pytest.mark.parametrize(
    "host, fqdn",
    [
        ("api.open-meteo.com.evil.example", "api.open-meteo.com"),
        ("archive-api.open-meteo.com", "api.open-meteo.com"),
        ("azurecr.io", "*.azurecr.io"),  # the bare apex is not a subdomain
        ("evilazurecr.io", "*.azurecr.io"),
    ],
)
def test_covered_rejects_lookalikes_and_bare_apex(checker, host, fqdn):
    assert not checker.covered(host, fqdn)
