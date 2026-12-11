"""Forecast error by temperature band (DRG-229)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from drg.analysis.forecast_by_temperature import (
    alert_reliability,
    attach_temperature,
    champion_model,
    cold_snap_bias,
    cold_snap_mask,
    error_table,
    least_reliable_bands,
    load_thresholds,
    temperature_band,
    write_forecast_report,
)

THRESHOLDS = {"N01": 12.0}
# (daily mean temperature, forecast offset): freezing under-predicts, warm over-predicts
DAYS = [(-3.0, -3.0), (3.0, -1.0), (7.0, 0.0), (12.0, 0.0), (18.0, 5.0)]


def _forecast() -> pd.DataFrame:
    """Twenty days, four per band. Actual is 14 (stress) or 8; the forecast adds the band offset and noise."""
    stamps = pd.date_range("2013-01-07", periods=20 * 48, freq="30min")
    day = np.arange(len(stamps)) // 48
    slot = np.arange(len(stamps)) % 48
    actual = np.where(slot < 24, 14.0, 8.0)
    temperature = np.array([DAYS[d // 4][0] for d in day])
    offset = np.array([DAYS[d // 4][1] for d in day])
    jitter = np.where(slot % 2 == 0, 0.5, -0.5)  # keeps the mean bias exact but gives the errors a spread
    return pd.DataFrame(
        {
            "timestamp": stamps,
            "neighbourhood_id": "N01",
            "actual": actual,
            "xgboost": actual + offset + jitter,
            "ridge": actual + 1.0,
            "temperature_c": temperature,
        }
    )


def test_temperatures_fall_in_left_closed_bands():
    bands = temperature_band(pd.Series([-0.1, 0.0, 4.9, 5.0, 14.9, 15.0, 30.0])).astype(str).tolist()
    assert bands[0].startswith("freezing")
    assert bands[1].startswith("cold")
    assert bands[3].startswith("cool")
    assert bands[5].startswith("warm")
    assert bands[6].startswith("warm")


def test_bias_in_each_band_is_the_known_offset():
    table = error_table(_forecast(), "xgboost").set_index("band")
    assert table["n"].tolist() == [192] * 5
    assert table["bias_kwh"].tolist() == pytest.approx([-3.0, -1.0, 0.0, 0.0, 5.0])
    assert table["mae_kwh"].tolist() == pytest.approx([3.0, 1.0, 0.5, 0.5, 5.0])
    assert table["rmse_kwh"].iloc[0] == pytest.approx(np.sqrt(9.25))
    assert table["share_under"].iloc[0] == 1.0
    assert table["bias_pct"].iloc[0] == pytest.approx(100 * -3.0 / 11.0)


def test_percentage_error_ignores_near_zero_demand():
    frame = _forecast()
    frame.loc[frame.index[:10], "actual"] = 0.0
    table = error_table(frame, "xgboost")
    assert table["mape_pct"].notna().all()


def test_temperature_is_taken_from_the_nearest_hour_when_missing():
    forecast = _forecast().drop(columns="temperature_c").iloc[:96]
    weather = pd.DataFrame(
        {"timestamp": pd.date_range("2013-01-07", periods=48, freq="h"), "temperature_c": np.arange(48.0)}
    )
    attached = attach_temperature(forecast, weather)
    assert attached.loc[attached["timestamp"] == "2013-01-07 03:30", "temperature_c"].iloc[0] in (3.0, 4.0)
    assert attached.loc[attached["timestamp"] == "2013-01-07 06:00", "temperature_c"].iloc[0] == 6.0


def test_missing_weather_is_an_error():
    with pytest.raises(ValueError, match="no weather table"):
        attach_temperature(_forecast().drop(columns="temperature_c"))


def test_only_the_run_of_cold_days_is_a_cold_snap():
    inside = cold_snap_mask(_forecast())
    assert inside.sum() == 4 * 48
    assert inside.iloc[:192].all()
    assert not inside.iloc[192:].any()


def test_a_short_cold_spell_is_not_a_cold_snap():
    frame = _forecast()
    frame.loc[frame.index[:96], "temperature_c"] = 10.0  # only two cold days remain
    assert cold_snap_mask(frame).sum() == 0


def test_forecast_under_predicts_in_the_cold_snap_but_not_elsewhere():
    table = cold_snap_bias(_forecast(), "xgboost").set_index("period")
    assert table.loc["cold snap", "bias_kwh"] == pytest.approx(-3.0)
    assert bool(table.loc["cold snap", "under_predicts"]) is True
    assert table.loc["other days", "bias_kwh"] == pytest.approx((-1.0 + 0.0 + 0.0 + 5.0) / 4)
    assert bool(table.loc["other days", "under_predicts"]) is False


def test_alerts_fail_in_the_freezing_and_warm_bands():
    table = alert_reliability(_forecast(), "xgboost", THRESHOLDS).set_index("band")
    freezing, cold, warm = table.iloc[0], table.iloc[1], table.iloc[4]
    assert freezing["recall"] == 0.0  # 14 - 3 = 11 stays under the threshold of 12
    assert cold["recall"] == 1.0 and cold["precision"] == 1.0  # 14 - 1 = 13 still alerts
    assert warm["recall"] == 1.0
    assert warm["precision"] == pytest.approx(0.5)  # 8 + 5 = 13 alerts on every quiet half-hour
    assert table["n_stress"].tolist() == [96] * 5
    assert table["reliable"].tolist() == [False, True, True, True, False]


def test_least_reliable_bands_are_listed_worst_first():
    reliability = alert_reliability(_forecast(), "xgboost", THRESHOLDS)
    bands = least_reliable_bands(reliability)
    assert len(bands) == 2
    assert bands[0].startswith("freezing")
    assert bands[1].startswith("warm")


def test_a_band_with_too_few_stress_half_hours_is_not_judged():
    frame = _forecast()
    frame["actual"] = frame["actual"].where(frame["temperature_c"] != 18.0, 8.0)  # no stress at all when warm
    table = alert_reliability(frame, "xgboost", THRESHOLDS)
    assert not bool(table["judged"].iloc[4])
    assert all(not b.startswith("warm") for b in least_reliable_bands(table))


def test_report_answers_both_questions(tmp_path):
    forecast = _forecast()
    write_forecast_report(forecast, THRESHOLDS, tmp_path, model="xgboost")
    section = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))[
        "forecast_by_temperature"
    ]
    assert section["under_predicts_in_cold_snaps"] is True
    assert len(section["least_reliable_alert_bands"]) == 2
    assert section["bias_pct_by_band"]["freezing (below 0 C)"] < 0
    assert section["data_period"] == {"start": "2013-01-07", "end": "2013-01-26"}
    assert (tmp_path / "forecast_alert_reliability.csv").exists()


def test_thresholds_are_read_from_the_stress_file(tmp_path):
    path = tmp_path / "stress_thresholds.json"
    path.write_text(json.dumps({"N01": {"primary_kwh": 28.7, "sensitivity_kwh": 30.0}}), encoding="utf-8")
    assert load_thresholds(path) == {"N01": 28.7}


def test_champion_is_the_preferred_model_or_the_first_model_column():
    forecast = _forecast()
    assert champion_model(forecast) == "xgboost"
    assert champion_model(forecast.drop(columns="xgboost")) == "ridge"
    with pytest.raises(ValueError, match="no model column"):
        champion_model(forecast[["timestamp", "neighbourhood_id", "actual"]])
