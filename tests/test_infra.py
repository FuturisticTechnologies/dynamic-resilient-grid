"""Static checks on the Azure Bicep templates. They read the files only, so they
run offline without an Azure subscription."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULES = ROOT / "infra" / "azure" / "modules"


def _read(name: str) -> str:
    return (MODULES / name).read_text(encoding="utf-8")


def test_storage_is_private_and_tls12_only():
    storage = _read("storage.bicep")
    assert "allowBlobPublicAccess: false" in storage
    assert "minimumTlsVersion: 'TLS1_2'" in storage
    assert "supportsHttpsTrafficOnly: true" in storage


def test_storage_account_key_is_never_an_output():
    assert "output primaryKey" not in _read("storage.bicep")


def test_region_policy_is_assigned_to_the_resource_group():
    policy = _read("policy.bicep")
    assert "Microsoft.Authorization/policyAssignments" in policy
    assert "e56962a6-4747-49cd-b67b-bf8b01975c4c" in policy, "must use the built-in Allowed locations policy"
    assert "'uksouth'" in policy


def test_registry_refuses_anonymous_and_admin_access():
    registry = _read("registry.bicep")
    assert "anonymousPullEnabled: false" in registry
    assert "adminUserEnabled: false" in registry


def test_every_image_runs_as_non_root_uid_10001():
    for dockerfile in ("Dockerfile.api", "Dockerfile.dashboard", "Dockerfile.pipeline"):
        text = (ROOT / "docker" / dockerfile).read_text(encoding="utf-8")
        assert "--uid 10001" in text, f"{dockerfile} must create uid 10001"
        assert "USER drg" in text, f"{dockerfile} must switch to the non-root user"


def test_nightly_job_has_failure_missed_and_overrun_alerts():
    alerts = _read("job-alerts.bicep")
    for rule in ("jobFailed", "jobMissed", "jobOverrun"):
        assert f"resource {rule} 'Microsoft.Insights/scheduledQueryRules" in alerts, rule
    assert "ago(1h)" in alerts, "overrun threshold must be one hour"


def test_app_alerts_cover_5xx_503_and_data_quality():
    alerts = _read("app-alerts.bicep")
    for rule in ("server5xx", "server503", "dataQuality"):
        assert f"resource {rule} 'Microsoft.Insights/scheduledQueryRules" in alerts, rule


def test_workbook_is_valid_json_with_the_required_tiles():
    import json

    workbook = json.loads(_read("workbook.json"))
    titles = " ".join(str(item.get("content", {})) for item in workbook["items"])
    for tile in ("API latency", "cold start", "Nightly job", "Endpoint health"):
        assert tile.lower() in titles.lower(), tile


def test_budget_alerts_at_50_80_and_100_percent():
    budget = _read("budgets.bicep")
    for threshold in (50, 80, 100):
        assert f"threshold: {threshold}" in budget, f"missing {threshold}% alert"
