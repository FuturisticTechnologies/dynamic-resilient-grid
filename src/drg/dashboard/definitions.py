"""Fixed wording and tables for what "stress" means on every page (DRG-155).

The statement is one constant so every page shows the same words. The wording
is a draft and must be agreed with the Planning Lead before it is published;
``WORDING_STATUS`` says so in the info panel until that happens.
"""

from __future__ import annotations

import pandas as pd

from drg.stress.detection import StressThresholds

STRESS_STATEMENT = (
    "Stress means demand at or above this neighbourhood's own P95 threshold, set from its "
    "historical demand. It is a statistical flag. It is not a cable, transformer or "
    "capacity limit."
)
WORDING_STATUS = "Draft wording: to be agreed with the Planning Lead before publication."


def threshold_method_text(percentile: float, sigma: float) -> str:
    return (
        f"The primary threshold is the {percentile:g}th percentile of each neighbourhood's baseline "
        f"half-hourly demand. The sensitivity check uses mean + {sigma:g} standard deviations of the "
        "same baseline. A period is flagged as stress when its demand reaches the threshold. "
        "The sensitivity check shows how the stress share changes if the threshold is set that way instead."
    )


def threshold_table(thresholds: dict[str, StressThresholds]) -> pd.DataFrame:
    """One row per neighbourhood: the primary and sensitivity thresholds and their baseline."""
    rows = [
        {
            "neighbourhood": t.neighbourhood_id,
            f"P{t.percentile:g} threshold (kWh)": round(t.primary_kwh, 3),
            "mean + SD sensitivity (kWh)": round(t.sensitivity_kwh, 3),
            "baseline mean (kWh)": round(t.baseline_mean_kwh, 3),
            "baseline SD (kWh)": round(t.baseline_std_kwh, 3),
            "baseline periods": t.n_observations,
        }
        for t in thresholds.values()
    ]
    return pd.DataFrame(rows)
