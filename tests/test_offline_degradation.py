"""Offline degradation (DRG-179): when external APIs fail, the retry is bounded and the
result is labelled as unavailable or synthetic, never shown as current."""

from __future__ import annotations

import json

import pandas as pd
import pytest
import requests

from drg.data import external_apis as api


@pytest.fixture(autouse=True)
def _no_backoff_sleep(monkeypatch):
    monkeypatch.setattr(api._get_json.retry, "sleep", lambda _seconds: None)


def _response(status: int = 200, payload: dict | None = None) -> requests.Response:
    resp = requests.Response()
    resp.status_code = status
    resp._content = json.dumps(payload or {}).encode("utf-8")
    resp.headers["Content-Type"] = "application/json"
    resp.url = "https://example.test"
    return resp


def test_timeouts_are_retried_until_the_api_answers(monkeypatch):
    calls = {"n": 0}

    def slow_then_fine(url, params=None, timeout=None):
        calls["n"] += 1
        if calls["n"] < 3:
            raise requests.Timeout("slow")
        return _response(payload={"ok": 1})

    session = requests.Session()
    monkeypatch.setattr(session, "get", slow_then_fine)
    assert api._get_json(session, "https://example.test") == {"ok": 1}
    assert calls["n"] == 3


@pytest.mark.parametrize("status", [429, 500, 503])
def test_rate_limits_and_server_errors_give_up_after_four_attempts(monkeypatch, status):
    calls = {"n": 0}

    def failing(url, params=None, timeout=None):
        calls["n"] += 1
        return _response(status)

    session = requests.Session()
    monkeypatch.setattr(session, "get", failing)
    with pytest.raises(requests.HTTPError):
        api._get_json(session, "https://example.test")
    assert calls["n"] == 4


def test_carbon_intensity_reports_unavailable_when_offline(monkeypatch):
    def offline(*args, **kwargs):
        raise requests.ConnectionError("network blocked")

    monkeypatch.setattr(requests.Session, "get", offline)
    out = api.CarbonIntensityClient().current()
    assert out["source"] == "unavailable"
    assert "national_actual_gco2_kwh" not in out


def test_weather_reports_unavailable_when_offline(monkeypatch):
    def offline(*args, **kwargs):
        raise requests.ConnectionError("network blocked")

    monkeypatch.setattr(requests.Session, "get", offline)
    out = api.WeatherClient().current()
    assert out["source"] == "unavailable"
    assert out["temperature_c"] is None


def test_gaps_in_observed_temperature_are_tagged_synthetic(monkeypatch):
    index = pd.date_range("2024-01-01", periods=96, freq="30min")
    observed = pd.DataFrame(
        {"timestamp": pd.date_range("2024-01-01", periods=12, freq="h"), "temperature_c": 5.0}
    )
    monkeypatch.setattr(api.WeatherClient, "archive", lambda self, start, end: observed)

    frame = api.build_temperature_series(index, latitude=51.5, longitude=-0.1)

    assert (frame.loc[frame["timestamp"] > observed["timestamp"].max(), "source"] == "synthetic").all()
    assert frame["temperature_c"].notna().all()


def test_no_network_means_synthetic_throughout():
    index = pd.date_range("2024-01-01", periods=48, freq="30min")
    frame = api.build_temperature_series(index, latitude=51.5, longitude=-0.1, allow_network=False)
    assert set(frame["source"]) == {"synthetic"}
