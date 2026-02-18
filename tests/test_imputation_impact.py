"""Effect of imputed half-hours on demand totals and stress frequency (DRG-242)."""

from __future__ import annotations

import pandas as pd
import pytest

from drg.analysis.imputation_impact import prepare_readings

RAMP_DAY_KWH = 72.0  # 48 half-hours of 1 + slot / 47


def _site(nid: str, imputed: list[tuple[int, int, int, float]] | None = None, days: int = 10):
    """Ten March days of a ramp from 1 to 2 kWh across the day.

    Each ``imputed`` entry is (day, first slot, length, value): those half-hours are marked imputed
    and given ``value``.
    """
    stamps = pd.date_range("2013-03-04", periods=days * 48, freq="30min")
    slot = stamps.hour * 2 + stamps.minute // 30
    frame = pd.DataFrame(
        {
            "timestamp": stamps,
            "neighbourhood_id": nid,
            "demand_kwh": 1.0 + slot.to_numpy() / 47,
            "is_imputed": False,
        }
    )
    for day, first, length, value in imputed or []:
        rows = (frame.index >= day * 48 + first) & (frame.index < day * 48 + first + length)
        frame.loc[rows, "demand_kwh"] = value
        frame.loc[rows, "is_imputed"] = True
    return frame


def _demand() -> pd.DataFrame:
    """N01 has a run of four filled half-hours at 5 kWh, N02 none, N03 one filled half-hour at 1.4 kWh."""
    return pd.concat(
        [
            _site("N01", [(2, 10, 4, 5.0)]),
            _site("N02"),
            _site("N03", [(4, 20, 1, 1.4)]),
        ],
        ignore_index=True,
    )


def test_prepare_keeps_the_columns_in_time_order():
    shuffled = _demand().sample(frac=1.0, random_state=1)
    frame = prepare_readings(shuffled)
    assert list(frame.columns) == ["timestamp", "neighbourhood_id", "demand_kwh", "is_imputed"]
    assert frame["is_imputed"].dtype == bool
    assert frame.groupby("neighbourhood_id")["timestamp"].apply(lambda s: s.is_monotonic_increasing).all()


def test_prepare_treats_a_missing_flag_as_not_imputed_and_drops_repeats():
    demand = _site("N01")
    demand["is_imputed"] = demand["is_imputed"].astype(object)
    demand.loc[0, "is_imputed"] = None
    frame = prepare_readings(pd.concat([demand, demand.iloc[:5]], ignore_index=True))
    assert len(frame) == 480
    assert not frame["is_imputed"].any()


def test_prepare_rejects_a_table_without_the_flag():
    with pytest.raises(ValueError, match="is_imputed"):
        prepare_readings(_demand().drop(columns="is_imputed"))
