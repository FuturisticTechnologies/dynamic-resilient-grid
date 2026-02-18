"""Effect of imputed half-hours on demand totals and stress frequency (DRG-242).

The cleaning step fills short gaps in a neighbourhood's demand by interpolation and flags the rows
it filled in ``is_imputed``. This module counts those half-hours for each neighbourhood, then works
out the demand total, the mean demand and the stress frequency twice: with every value as supplied,
and without the imputed ones. A neighbourhood where the two differ by more than the agreed
tolerance is named, with the reason.
"""

from __future__ import annotations

# agreed tolerances: imputed energy as a share of the total (and the shift in mean demand) ...
TOLERANCE_DEMAND_SHARE = 0.02
# ... and the change in the share of half-hours at stress (0.5 percentage points)
TOLERANCE_STRESS_SHARE = 0.005
REQUIRED_COLUMNS = ("timestamp", "neighbourhood_id", "demand_kwh", "is_imputed")
