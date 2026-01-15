

def test_registry_refuses_anonymous_and_admin_access():
    registry = _read("registry.bicep")
    assert "anonymousPullEnabled: false" in registry
    assert "adminUserEnabled: false" in registry


def test_every_image_runs_as_non_root_uid_10001():
    for dockerfile in ("Dockerfile.api", "Dockerfile.dashboard", "Dockerfile.pipeline"):
        text = (ROOT / "docker" / dockerfile).read_text(encoding="utf-8")
        assert "--uid 10001" in text, f"{dockerfile} must create uid 10001"
        assert "USER drg" in text, f"{dockerfile} must switch to the non-root user"
