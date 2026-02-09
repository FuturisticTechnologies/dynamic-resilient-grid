"""EV charging profile validation against published profiles (DRG-219).

The modelled profile is the mean charging power per EV for each half-hour of the
day, from the same household simulation the scenarios use. It is compared with a
published UK profile in three respects: the time of the daily peak, the size of
the peak and the energy charged per day. A difference above the agreed tolerance
is recorded together with the model setting that most likely explains it.

The published values are not bundled with the code. The analyst supplies the
profile with its source and edition (see ``docs/validation/ev_profile_validation.md``),
so every comparison names the reference it was made against.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.report_io import update_run_report, write_report_table
from drg.simulation.electrification import EVConfig, ev_daily_kwh, simulate_ev_load

HOURS_PER_PERIOD = 0.5
SLOTS = 48
# agreed tolerances: peak time in minutes, peak size and daily energy as a percentage of the published value
TOLERANCES = {"peak_time_minutes": 60.0, "peak_size_pct": 20.0, "daily_energy_pct": 15.0}
PUBLISHED_COLUMNS = ("half_hour", "kw_per_ev", "source")
