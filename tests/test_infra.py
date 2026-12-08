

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
