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


def _write_tree(root: Path, allowlist: dict, source: str) -> None:
    (root / "infra" / "azure").mkdir(parents=True)
    (root / "infra" / "azure" / "egress-allowlist.json").write_text(
        __import__("json").dumps(allowlist), encoding="utf-8"
    )
    (root / "src").mkdir()
    (root / "src" / "client.py").write_text(source, encoding="utf-8")


@pytest.fixture
def tree(checker, tmp_path, monkeypatch):
    monkeypatch.setattr(checker, "ROOT", tmp_path)
    monkeypatch.setattr(checker, "ALLOWLIST", tmp_path / "infra" / "azure" / "egress-allowlist.json")
    return tmp_path


def _allow(*fqdns):
    return {"allow": [{"fqdn": f, "source": "app", "purpose": "test"} for f in fqdns]}


def test_main_passes_when_every_called_host_is_listed(checker, tree, capsys):
    _write_tree(tree, _allow("api.open-meteo.com"), 'URL = "https://api.open-meteo.com/v1"\n')
    assert checker.main() == 0
    assert "OK: 1 external host(s)" in capsys.readouterr().out


def test_main_fails_on_a_host_missing_from_the_allow_list(checker, tree, capsys):
    _write_tree(tree, _allow("api.open-meteo.com"), 'URL = "https://api.example.org/x"\n')
    assert checker.main() == 1
    out = capsys.readouterr().out
    assert "error: api.example.org is called at" in out
    assert "client.py:1" in out


def test_main_ignores_hosts_listed_as_documentation(checker, tree):
    allow = _allow("api.open-meteo.com")
    allow["ignored_hosts"] = [{"host": "docs.example.org", "reason": "link in a comment"}]
    _write_tree(tree, allow, '# see https://docs.example.org/guide\n')
    assert checker.main() == 0
