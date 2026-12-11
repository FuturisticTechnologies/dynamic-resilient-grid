"""The synthetic generator: schema, reproducibility and physical behaviour."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from drg.data.synthetic import (
    _WEEKEND_SHAPE,
    DEFAULT_PARAMS,
    OUTPUT_COLUMNS,
    CalibrationParams,
    expected_household_demand,
    generate_synthetic_neighbourhoods,
    synthetic_temperature,
)


# --------------------------------------------------------------------------
# schema
# --------------------------------------------------------------------------
def test_output_schema(small_df):
    assert tuple(small_df.columns) == OUTPUT_COLUMNS
    assert pd.api.types.is_datetime64_any_dtype(small_df["timestamp"])
    assert pd.api.types.is_float_dtype(small_df["demand_kwh"])
    assert pd.api.types.is_integer_dtype(small_df["n_households"])
    assert set(small_df["neighbourhood_id"]) == {"N01", "N02"}


def test_row_count_is_neighbourhoods_times_periods(small_df):
    assert len(small_df) == 2 * 14 * 48


def test_48_periods_every_day(synthetic_default):
    per_day = synthetic_default.groupby(
        ["neighbourhood_id", synthetic_default["timestamp"].dt.normalize()]
    ).size()
    assert (per_day == 48).all()


def test_demand_non_negative_and_mostly_present(synthetic_default):
    demand = synthetic_default["demand_kwh"]
    assert (demand.dropna() >= 0).all()
    assert demand.isna().mean() < 0.005


def test_household_count_constant_per_neighbourhood(synthetic_default):
    assert (synthetic_default.groupby("neighbourhood_id")["n_households"].nunique() == 1).all()


# --------------------------------------------------------------------------
# reproducibility
# --------------------------------------------------------------------------
def test_same_seed_is_bit_identical():
    a = generate_synthetic_neighbourhoods(start="2013-01-01", end="2013-02-01", seed=11)
    b = generate_synthetic_neighbourhoods(start="2013-01-01", end="2013-02-01", seed=11)
    pd.testing.assert_frame_equal(a, b)


def test_different_seed_differs():
    a = generate_synthetic_neighbourhoods(start="2013-01-01", end="2013-02-01", seed=11)
    b = generate_synthetic_neighbourhoods(start="2013-01-01", end="2013-02-01", seed=12)
    assert not np.allclose(a["demand_kwh"].fillna(0), b["demand_kwh"].fillna(0))


def test_temperature_reproducible():
    idx = pd.date_range("2013-01-01", periods=480, freq="30min")
    pd.testing.assert_series_equal(synthetic_temperature(idx, 3), synthetic_temperature(idx, 3))


# --------------------------------------------------------------------------
# argument validation
# --------------------------------------------------------------------------
def test_empty_range_raises():
    with pytest.raises(ValueError, match="Empty date range"):
        generate_synthetic_neighbourhoods(start="2013-01-02", end="2013-01-01")


@pytest.mark.parametrize("kwargs", [{"n_neighbourhoods": 0}, {"households_per_neighbourhood": 0}])
def test_invalid_sizes_raise(kwargs):
    with pytest.raises(ValueError):
        generate_synthetic_neighbourhoods(start="2013-01-01", end="2013-01-02", **kwargs)


def test_small_neighbourhoods_respect_requested_size():
    df = generate_synthetic_neighbourhoods(
        start="2013-01-01", end="2013-01-02", households_per_neighbourhood=10, seed=1
    )
    assert (df["n_households"] >= 10).all()


# --------------------------------------------------------------------------
# weather
# --------------------------------------------------------------------------
def test_supplied_temperature_is_used_and_drives_heating():
    kwargs = {
        "start": "2013-01-07",
        "end": "2013-01-21",
        "n_neighbourhoods": 2,
        "seed": 5,
    }
    n = 14 * 48
    cold = generate_synthetic_neighbourhoods(temperature=pd.Series(np.full(n, -2.0)), **kwargs)
    mild = generate_synthetic_neighbourhoods(temperature=pd.Series(np.full(n, 14.0)), **kwargs)
    assert (cold["temperature_c"] == -2.0).all()
    assert cold["demand_kwh"].sum() > mild["demand_kwh"].sum() * 1.03


def test_supplied_temperature_gaps_are_interpolated():
    n = 2 * 48
    temp = pd.Series(np.linspace(0, 10, n))
    temp.iloc[10:20] = np.nan
    df = generate_synthetic_neighbourhoods(
        start="2013-01-07", end="2013-01-09", n_neighbourhoods=1, temperature=temp
    )
    assert df["temperature_c"].notna().all()


# --------------------------------------------------------------------------
# end-use decomposition
# --------------------------------------------------------------------------
def _expected(day: str, temp: float = 5.0, params: CalibrationParams = DEFAULT_PARAMS):
    idx = pd.date_range(day, periods=48, freq="30min")
    return expected_household_demand(idx, np.full(48, temp), 1.0, 0.16, params)


def test_components_sum_to_total():
    parts = _expected("2013-01-16")
    np.testing.assert_allclose(parts[["appliance", "heating", "lighting"]].sum(axis=1), parts["total"])


def test_no_heating_above_base_temperature():
    assert (_expected("2013-01-16", temp=20.0)["heating"] == 0).all()


def test_no_lighting_at_midsummer_noon():
    parts = _expected("2013-06-21")
    assert parts.loc["2013-06-21 12:00", "lighting"] == 0
    assert parts.loc["2013-06-21 22:30", "lighting"] > 0


def test_no_lighting_while_asleep():
    parts = _expected("2013-12-18")
    assert parts.loc["2013-12-18 03:00", "lighting"] == 0


def test_lighting_appears_at_17h_after_clocks_go_back():
    before = _expected("2013-10-25")
    after = _expected("2013-10-28")
    assert before.loc["2013-10-25 17:00", "lighting"] == 0
    assert after.loc["2013-10-28 17:00", "lighting"] > 0


def test_bank_holiday_uses_weekend_shape():
    # Easter Monday 2013; shape is the only within-day variation in appliances
    appliance = _expected("2013-04-01")["appliance"].to_numpy()
    np.testing.assert_allclose(
        appliance / appliance.mean(), _WEEKEND_SHAPE / _WEEKEND_SHAPE.mean(), rtol=1e-3
    )


def test_festive_uplift_applies_on_christmas_day():
    christmas = _expected("2013-12-25")["appliance"].sum()
    boxing_eve_week = _expected("2013-12-22")["appliance"].sum()  # ordinary Sunday
    assert christmas / boxing_eve_week == pytest.approx(DEFAULT_PARAMS.festive_uplift, rel=0.01)


def test_params_override_switches_off_lighting():
    parts = _expected("2013-12-18", params=CalibrationParams(lighting_kwh_hh=0.0))
    assert (parts["lighting"] == 0).all()


def test_params_are_serialisable():
    d = DEFAULT_PARAMS.to_dict()
    assert d["base_kwh_hh"] == DEFAULT_PARAMS.base_kwh_hh
    assert CalibrationParams(**d) == DEFAULT_PARAMS
