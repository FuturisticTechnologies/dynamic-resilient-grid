"""Calibrated synthetic smart-meter fallback.

The Low Carbon London dataset (UK Data Service study 7857) is licence
controlled and cannot be redistributed, so DRG ships a calibrated generator
that reproduces the statistical properties the framework depends on:

* half-hourly resolution, 48 periods per day;
* bimodal weekday load curve (07:00-09:00 and 17:00-21:00 peaks);
* flatter, later weekend profile;
* bank holidays follow the weekend profile, Christmas and New Year get an uplift;
* winter amplification from seasonality and electric heating (heating-degree response);
* lighting that follows real sunset and sunrise, including the autumn clock change;
* household diversity (aggregate coefficient of variation ~ 1/sqrt(N));
* partial household reporting: individual meters drop out at random and
  occasional multi-day outages take a block of meters offline, so the
  contributing household count varies per half-hour exactly as it does in
  the real aggregation (DRG-29).

Every generated series is reproducible from ``seed``. The end-use model in
:func:`expected_household_demand` is the single source of the expected load
shape; the calibration statistics in :mod:`drg.data.calibration` check the
generated output against target bands.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from drg.data.aggregation import finalise_neighbourhood_demand, to_contract_layout
from drg.data.uk_calendar import bank_holiday_mask, festive_mask, is_dark
from drg.utils.logging_utils import get_logger

log = get_logger(__name__)

# Column order of the default (contract) layout. ``n_households`` is the
# registered household count, constant per neighbourhood (and repeated in
# ``n_households_registered`` for site-size consumers); the per-half-hour
# count of meters that reported is kept in ``n_households_reporting``.
OUTPUT_COLUMNS = (
    "timestamp",
    "neighbourhood_id",
    "demand_kwh",
    "demand_observed_kwh",
    "demand_per_household_kwh",
    "n_households",
    "n_households_registered",
    "n_households_reporting",
    "household_coverage",
    "temperature_c",
)

# Half-hourly weekday / weekend shape factors (48 values each), normalised to
# mean 1.0. Derived from published UK domestic profile class 1 load curves.
# fmt: off
_WEEKDAY_SHAPE = np.array([
    0.62, 0.57, 0.53, 0.50, 0.48, 0.47, 0.46, 0.46, 0.48, 0.53, 0.62, 0.76,
    0.93, 1.06, 1.10, 1.05, 0.98, 0.93, 0.90, 0.88, 0.87, 0.87, 0.88, 0.90,
    0.92, 0.94, 0.96, 0.99, 1.03, 1.10, 1.22, 1.40, 1.62, 1.80, 1.88, 1.86,
    1.78, 1.68, 1.56, 1.44, 1.32, 1.20, 1.08, 0.97, 0.87, 0.79, 0.72, 0.67,
])
_WEEKEND_SHAPE = np.array([
    0.68, 0.62, 0.57, 0.53, 0.50, 0.48, 0.47, 0.46, 0.46, 0.48, 0.53, 0.61,
    0.72, 0.85, 0.97, 1.06, 1.10, 1.11, 1.10, 1.08, 1.06, 1.05, 1.05, 1.06,
    1.08, 1.10, 1.11, 1.12, 1.14, 1.18, 1.27, 1.42, 1.58, 1.72, 1.79, 1.78,
    1.71, 1.62, 1.52, 1.42, 1.32, 1.22, 1.12, 1.02, 0.92, 0.84, 0.77, 0.72,
])
# fmt: on

# Meter reporting behaviour used to simulate partial households.
_METER_MISS_RATE = 0.01  # independent chance a single meter misses a half-hour
_OUTAGE_EVENTS_PER_YEAR = 1.5  # multi-day comms outages per neighbourhood
_OUTAGE_SHARE = (0.15, 0.45)  # share of meters an outage takes offline
_OUTAGE_DAYS = (1, 7)
_SITE_DROPOUT_RATE = 0.0006  # whole-site comms loss per half-hour

_HOURS_PER_YEAR_HH = 48 * 365


@dataclass(frozen=True)
class CalibrationParams:
    """Tunable behaviour of the generator. Defaults are the calibrated values.

    Energy values are kWh per household per half-hour unless stated otherwise.
    """

    base_kwh_hh: float = 0.125  # appliance and base load at shape factor 1.0
    household_cv: float = 0.5  # half-hourly household variability (aggregates as cv/sqrt(N))
    heat_kwh_per_degree: float = 0.0125  # electric heating per degree-half-hour below base
    heat_base_c: float = 15.5  # heating base temperature (UK convention)
    seasonal_amplitude: float = 0.10  # annual swing in appliance use
    seasonal_peak_doy: float = 15.0  # day of year of the appliance-use peak
    lighting_kwh_hh: float = 0.06  # lighting while awake and after dark
    festive_uplift: float = 1.18  # appliance multiplier on Christmas and New Year days

    def to_dict(self) -> dict[str, float]:
        return asdict(self)


DEFAULT_PARAMS = CalibrationParams()


def simulate_reporting_households(
    n_periods: int,
    registered: int,
    rng: np.random.Generator,
    periods_per_day: int = 48,
) -> np.ndarray:
    """Number of households whose meter reported, per half-hour."""
    missed = rng.binomial(registered, _METER_MISS_RATE, n_periods)
    offline = np.zeros(n_periods, dtype=int)
    n_events = rng.poisson(_OUTAGE_EVENTS_PER_YEAR * n_periods / (365 * periods_per_day))
    for _ in range(int(n_events)):
        start = int(rng.integers(0, n_periods))
        length = int(rng.integers(_OUTAGE_DAYS[0], _OUTAGE_DAYS[1] + 1)) * periods_per_day
        share = rng.uniform(*_OUTAGE_SHARE)
        offline[start : start + length] = np.maximum(
            offline[start : start + length], int(round(share * registered))
        )
    return np.clip(registered - offline - missed, 0, registered)


def synthetic_temperature(index: pd.DatetimeIndex, seed: int = 42) -> pd.Series:
    """London-like half-hourly air temperature (deg C).

    Annual sinusoid + diurnal sinusoid + AR(1) synoptic weather noise.
    """
    rng = np.random.default_rng(seed + 991)
    doy = index.dayofyear.to_numpy(dtype=float)
    tod = index.hour.to_numpy(dtype=float) + index.minute.to_numpy(dtype=float) / 60.0

    annual = 11.0 - 6.6 * np.cos(2 * np.pi * (doy - 20.0) / 365.25)
    diurnal = 3.1 * np.sin(2 * np.pi * (tod - 9.0) / 24.0)

    # AR(1) synoptic anomaly evolving on a daily timescale
    n_days = int((index[-1].normalize() - index[0].normalize()).days) + 2
    anomaly = np.zeros(n_days)
    for i in range(1, n_days):
        anomaly[i] = 0.86 * anomaly[i - 1] + rng.normal(0, 1.9)
    day_index = (index.normalize() - index[0].normalize()).days.to_numpy()
    synoptic = anomaly[np.clip(day_index, 0, n_days - 1)]

    temp = annual + diurnal + synoptic + rng.normal(0, 0.35, len(index))
    return pd.Series(np.round(temp, 2), index=index, name="temperature_c")


def expected_household_demand(
    index: pd.DatetimeIndex,
    temperature: np.ndarray,
    wealth: float,
    elec_heat_share: float,
    params: CalibrationParams = DEFAULT_PARAMS,
) -> pd.DataFrame:
    """Expected kWh per household per half-hour, split by end use.

    Returns columns ``appliance``, ``heating``, ``lighting`` and ``total``
    (their sum), indexed by ``index``.

    * appliance: base load x daily shape (weekend shape on weekends and bank
      holidays) x annual seasonality x festive uplift;
    * heating: electrically heated homes only, proportional to heating degrees
      below the base temperature and weighted towards the evening;
    * lighting: only while awake and after dark, so it follows the sun and
      therefore the clock change.
    """
    temp = np.asarray(temperature, dtype=float)
    period = (index.hour * 2 + index.minute // 30).to_numpy()
    weekend_like = (index.dayofweek.to_numpy() >= 5) | bank_holiday_mask(index)
    shape = np.where(weekend_like, _WEEKEND_SHAPE[period], _WEEKDAY_SHAPE[period])

    seasonal = 1.0 + params.seasonal_amplitude * np.cos(
        2 * np.pi * (index.dayofyear.to_numpy() - params.seasonal_peak_doy) / 365.25
    )
    festive = np.where(festive_mask(index), params.festive_uplift, 1.0)
    appliance = wealth * params.base_kwh_hh * shape * seasonal * festive

    hdd = np.clip(params.heat_base_c - temp, 0.0, None)
    evening_weight = (
        0.55
        + 0.85 * np.exp(-0.5 * ((period - 38) / 7.0) ** 2)
        + 0.45 * np.exp(-0.5 * ((period - 15) / 5.0) ** 2)
    )
    heating = elec_heat_share * params.heat_kwh_per_degree * hdd * evening_weight

    awake = index.hour.to_numpy() >= 6
    lighting = params.lighting_kwh_hh * (is_dark(index) & awake)

    return pd.DataFrame(
        {
            "appliance": appliance,
            "heating": heating,
            "lighting": lighting,
            "total": appliance + heating + lighting,
        },
        index=index,
    )


def generate_synthetic_neighbourhoods(
    start: str = "2012-01-01",
    end: str = "2014-02-28",
    n_neighbourhoods: int = 4,
    households_per_neighbourhood: int = 120,
    seed: int = 42,
    freq: str = "30min",
    temperature: pd.Series | None = None,
    min_household_coverage: float = 0.5,
    params: CalibrationParams = DEFAULT_PARAMS,
    layout: str = "contract",
) -> pd.DataFrame:
    """Return tidy half-hourly neighbourhood demand.

    Default (``layout="contract"``) columns are :data:`OUTPUT_COLUMNS`:
    ``n_households`` is the registered household count, constant per
    neighbourhood, and ``n_households_reporting`` the meters that reported in
    each half-hour. This is the layout :func:`drg.data.validation.validate_demand_table`
    checks. ``layout="reporting"`` returns the DRG-29 aggregation layout, which
    the Low Carbon London cleaning stage consumes.

    When ``temperature`` is supplied (for example the real ERA5 reanalysis
    series fetched from Open-Meteo) the heating response is driven by observed
    London weather, so the fallback dataset still exhibits genuine weather
    dependence rather than a synthetic sinusoid.
    """
    if n_neighbourhoods < 1 or households_per_neighbourhood < 1:
        raise ValueError("n_neighbourhoods and households_per_neighbourhood must be >= 1")
    if layout not in ("contract", "reporting"):
        raise ValueError(f"unknown layout {layout!r}")

    rng = np.random.default_rng(seed)
    index = pd.date_range(start=start, end=end, freq=freq, inclusive="left")
    if len(index) == 0:
        raise ValueError("Empty date range for synthetic generation")

    if temperature is not None and len(temperature):
        values = np.asarray(temperature, dtype=float)
        if len(values) != len(index):
            raise ValueError(f"temperature has {len(values)} values for {len(index)} half-hours")
        temperature = pd.Series(values, index=index).interpolate(limit_direction="both")
        log.info("synthetic demand driven by supplied (observed) temperature series")
    else:
        temperature = synthetic_temperature(index, seed=seed)

    frames = []
    for n_id in range(n_neighbourhoods):
        nid = f"N{n_id + 1:02d}"
        n_households = int(households_per_neighbourhood)

        # Neighbourhood archetype: affluence multiplier + electric heating share
        wealth = float(np.clip(rng.normal(1.0, 0.13), 0.7, 1.4))
        elec_heat_share = float(np.clip(rng.normal(0.16, 0.06), 0.03, 0.35))
        mean_hh = expected_household_demand(index, temperature.to_numpy(), wealth, elec_heat_share, params)[
            "total"
        ].to_numpy()

        # Household diversity: independent household noise averages to cv/sqrt(N),
        # with AR(1) persistence over consecutive half-hours (unit variance).
        noise = rng.normal(0.0, 1.0, len(index))
        for i in range(1, len(noise)):
            noise[i] = 0.55 * noise[i - 1] + 0.835 * noise[i]
        cv = params.household_cv / np.sqrt(n_households)
        demand = n_households * mean_hh * (1.0 + cv * noise)

        # Rare, short data-quality dropouts (whole-site comms loss)
        dropout = rng.random(len(index)) < _SITE_DROPOUT_RATE
        demand[dropout] = np.nan

        # Partial households: only the reporting meters contribute to the
        # observed sum. A separate stream keeps the demand draws above stable.
        reporting = simulate_reporting_households(
            len(index), n_households, np.random.default_rng(seed + 7919 * (n_id + 1))
        )
        reporting[dropout] = 0
        observed = np.clip(demand, 0.0, None) * reporting / n_households
        observed[reporting == 0] = np.nan

        site = finalise_neighbourhood_demand(
            pd.DataFrame(
                {
                    "timestamp": index,
                    "neighbourhood_id": nid,
                    "demand_observed_kwh": np.round(observed, 4),
                    "n_households": reporting,
                }
            ),
            {nid: n_households},
            min_household_coverage=min_household_coverage,
        )
        site["demand_kwh"] = site["demand_kwh"].round(4)
        site["temperature_c"] = temperature.to_numpy()
        frames.append(site)

    out = pd.concat(frames, ignore_index=True)
    if layout == "contract":
        out = to_contract_layout(out)[list(OUTPUT_COLUMNS)]
    log.info(
        "generated synthetic demand: %s rows, %s neighbourhoods, %s -> %s",
        f"{len(out):,}",
        n_neighbourhoods,
        index[0].date(),
        index[-1].date(),
    )
    return out
