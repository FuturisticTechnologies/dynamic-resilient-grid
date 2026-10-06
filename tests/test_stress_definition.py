"""Fixed stress definition and threshold table shown on every page (DRG-155)."""

from __future__ import annotations

from drg.dashboard.definitions import (
    STRESS_STATEMENT,
    WORDING_STATUS,
    threshold_method_text,
    threshold_table,
)
from drg.stress.detection import StressThresholds


def _thresholds() -> dict[str, StressThresholds]:
    t = StressThresholds(
        neighbourhood_id="N1",
        percentile=95.0,
        primary_kwh=3.2,
        sensitivity_kwh=3.4,
        baseline_mean_kwh=1.6,
        baseline_std_kwh=0.9,
        baseline_peak_kwh=4.1,
        n_observations=2880,
    )
    return {"N1": t}


def test_statement_says_stress_is_the_neighbourhood_p95_and_not_a_network_limit():
    assert "neighbourhood's own P95" in STRESS_STATEMENT
    assert "not a cable, transformer or" in STRESS_STATEMENT
    assert "Planning Lead" in WORDING_STATUS


def test_method_text_names_the_percentile_and_the_sensitivity_rule():
    text = threshold_method_text(95, 2)
    assert "95th percentile" in text
    assert "mean + 2 standard deviations" in text


def test_threshold_table_has_both_thresholds_and_the_baseline():
    table = threshold_table(_thresholds())
    row = table.iloc[0]
    assert row["neighbourhood"] == "N1"
    assert row["P95 threshold (kWh)"] == 3.2
    assert row["mean + SD sensitivity (kWh)"] == 3.4
    assert row["baseline periods"] == 2880
