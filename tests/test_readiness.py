"""Readiness gating (DRG-207): the replica reports ready only once its artifacts load."""

from __future__ import annotations

from fastapi import HTTPException
from fastapi.testclient import TestClient


def test_ready_is_503_with_the_reason_when_an_artifact_is_missing(monkeypatch):
    from drg.api import main as api

    def no_demand():
        raise HTTPException(503, "Processed demand not found. Run: python -m drg.cli ingest")

    monkeypatch.setattr(api, "_demand", no_demand)
    monkeypatch.setitem(api._readiness, "ready", False)
    monkeypatch.setitem(api._readiness, "missing", [])

    with TestClient(api.app) as client:  # start-up runs against the missing artifact
        resp = client.get("/ready")

    assert resp.status_code == 503
    assert "Processed demand not found" in resp.json()["detail"]
    assert api._readiness["ready"] is False


def test_ready_is_200_with_time_to_ready_once_artifacts_load(monkeypatch):
    from drg.api import main as api

    def artifacts_loaded() -> list[str]:
        api._readiness.update(ready=True, missing=[], time_to_ready_s=1.2)
        return []

    monkeypatch.setattr(api, "load_artifacts", artifacts_loaded)
    monkeypatch.setitem(api._readiness, "ready", False)

    with TestClient(api.app) as client:
        resp = client.get("/ready")

    assert resp.status_code == 200
    assert resp.json() == {"ready": True, "time_to_ready_s": 1.2}
