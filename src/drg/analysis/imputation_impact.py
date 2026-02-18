"""Effect of imputed half-hours on demand totals and stress frequency (DRG-242).

The cleaning step fills short gaps in a neighbourhood's demand by interpolation and flags the rows
it filled in ``is_imputed``. This module counts those half-hours for each neighbourhood, then works
out the demand total, the mean demand and the stress frequency twice: with every value as supplied,
and without the imputed ones. A neighbourhood where the two differ by more than the agreed
tolerance is named, with the reason.
"""

from __future__ import annotations

import pandas as pd

# agreed tolerances: imputed energy as a share of the total (and the shift in mean demand) ...
TOLERANCE_DEMAND_SHARE = 0.02
# ... and the change in the share of half-hours at stress (0.5 percentage points)
TOLERANCE_STRESS_SHARE = 0.005
REQUIRED_COLUMNS = ("timestamp", "neighbourhood_id", "demand_kwh", "is_imputed")


def prepare_readings(demand: pd.DataFrame) -> pd.DataFrame:
    """The columns needed, in time order, with ``is_imputed`` as a plain True/False."""
    missing = [c for c in REQUIRED_COLUMNS if c not in demand.columns]
    if missing:
        raise ValueError(f"demand table is missing {missing}")
    frame = demand[list(REQUIRED_COLUMNS)].dropna(subset=["timestamp", "neighbourhood_id", "demand_kwh"])
    frame = frame.copy()
    frame["timestamp"] = pd.to_datetime(frame["timestamp"])
    frame["is_imputed"] = frame["is_imputed"].fillna(False).astype(bool)
    frame = frame.drop_duplicates(["neighbourhood_id", "timestamp"], keep="last")
    return frame.sort_values(["neighbourhood_id", "timestamp"]).reset_index(drop=True)
