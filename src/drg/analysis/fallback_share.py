"""Share of fallback and synthetic values per pipeline run and per output (DRG-243).

Weather, carbon intensity and demand each arrive with a ``source`` label. A value is a *fallback*
when it did not come from the live or measured source: a synthetic series used offline, a
climatology filled in for a gap, a value interpolated between neighbours. This module counts
those values for every pipeline run, reports the share for each input, and carries it through to the
output tables and the dashboard datasets that are built from those inputs. A run whose share is
above the agreed limit is flagged.

The values table has one row per run, kind and source:

* ``run_id``   -- the pipeline run;
* ``kind``     -- ``weather``, ``carbon_intensity`` or ``demand``;
* ``source``   -- the label the value carried;
* ``n_values`` -- how many values carried it.
"""

from __future__ import annotations

KINDS = ("weather", "carbon_intensity", "demand")
ORIGINS = ("real", "fallback", "unclassified")
# the sources that are the real thing for each kind
REAL_SOURCES = {
    "weather": {"open-meteo", "open-meteo-era5", "openweathermap", "observed"},
    "carbon_intensity": {"measured", "carbon-intensity-api"},
    "demand": {"low-carbon-london"},
}
# the sources that stand in for it
FALLBACK_SOURCES = {
    "weather": {"synthetic", "climatology", "climatology-proxy", "interpolated", "unfilled", "unavailable"},
    "carbon_intensity": {"synthetic", "climatology-proxy", "interpolated", "unavailable"},
    "demand": {"synthetic"},
}
# agreed limit: a run with more than this share of fallback values in any input is flagged
AGREED_LIMIT = 0.10
REQUIRED_COLUMNS = ("run_id", "kind", "source", "n_values")
