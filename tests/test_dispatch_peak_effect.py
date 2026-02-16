"""Battery and flexible-load dispatch effect on peak demand (DRG-240)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from drg.analysis.dispatch_peak_effect import align_runs


def _frame(nid: str, peak_slot: int, peak_kwh: float, others: dict[int, float] | None = None, days: int = 3):
    """Three March days of flat 2 kWh demand with one named half-hour set to ``peak_kwh``."""
    stamps = pd.date_range("2013-03-04", periods=days * 48, freq="30min")
    slot = stamps.hour * 2 + stamps.minute // 30
    demand = np.full(len(stamps), 2.0)
    for at, value in {peak_slot: peak_kwh, **(others or {})}.items():
        demand[slot == at] = value
    return pd.DataFrame({"timestamp": stamps, "neighbourhood_id": nid, "demand_kwh": demand})


def _runs() -> tuple[pd.DataFrame, pd.DataFrame]:
    """N01 peak falls 8 to 6, N02 peak moves from 18:00 to 19:00 at the same height, N03 is unchanged."""
    baseline = pd.concat([_frame("N01", 36, 8.0), _frame("N02", 36, 8.0), _frame("N03", 36, 8.0)])
    dispatched = pd.concat(
        [
            _frame("N01", 36, 6.0),
            _frame("N02", 38, 8.0, others={36: 5.0}),
            _frame("N03", 36, 8.0),
        ]
    )
    return baseline.reset_index(drop=True), dispatched.reset_index(drop=True)


def test_align_pairs_each_half_hour():
    paired = align_runs(*_runs())
    assert len(paired) == 3 * 3 * 48
    n01 = paired[(paired["neighbourhood_id"] == "N01") & (paired["slot"] == 36)]
    assert (n01["change_kwh"] == -2.0).all()
    assert set(paired.columns) >= {"baseline_kwh", "dispatched_kwh", "date", "slot", "change_kwh"}


def test_align_rejects_a_missing_column():
    baseline, dispatched = _runs()
    with pytest.raises(ValueError, match="missing"):
        align_runs(baseline.drop(columns="demand_kwh"), dispatched)


def test_align_rejects_runs_that_share_nothing():
    baseline, dispatched = _runs()
    dispatched["timestamp"] = dispatched["timestamp"] + pd.Timedelta(days=365)
    with pytest.raises(ValueError, match="share no half-hours"):
        align_runs(baseline, dispatched)
