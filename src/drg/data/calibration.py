"""Calibration statistics for the synthetic demand generator (DRG-24).

The generator is only useful if its output behaves like metered demand. This
module measures a demand table against a set of target bands and reports which
bands it meets:

    stats = compute_calibration_statistics(df)
    result = evaluate_calibration(stats, load_calibration_targets())
    result.passed, result.table

Targets live in ``configs/calibration_targets.yaml``. Each one names the
statistic it constrains, a lower and upper bound, whether it is required, and
where the band came from. A statistic that cannot be computed from the table
(for example the autumn clock change when the table covers only March) is
reported as ``NO DATA`` rather than raising.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from drg.config import PROJECT_ROOT
from drg.data.uk_calendar import bank_holiday_mask, bst_bounds, festive_mask, is_dark
from drg.utils.logging_utils import get_logger

log = get_logger(__name__)

DEFAULT_TARGETS = PROJECT_ROOT / "configs" / "calibration_targets.yaml"

HALF_HOURS_PER_YEAR = 48 * 365
# UK convention for degree-day statistics
HDD_BASE_C = 15.5
# days either side of a clock change excluded from the diversity estimate,
# where the lighting step would otherwise read as household noise
_CLOCK_CHANGE_EXCLUSION_DAYS = 8
# half-hours of the evening window used for the clock-change step (16:00-18:00)
_EVENING_PERIODS = range(32, 36)
_MIN_DAYS_FOR_REGRESSION = 30


@dataclass(frozen=True)
class Target:
    """An acceptance band for one calibration statistic (bounds inclusive)."""

    name: str
    lower: float
    upper: float
    required: bool = True
    source: str = ""
    description: str = ""

    def contains(self, value: float) -> bool:
        return bool(np.isfinite(value)) and self.lower <= value <= self.upper


@dataclass
class CalibrationResult:
    """Outcome of :func:`evaluate_calibration`."""

    table: pd.DataFrame

    @property
    def failures(self) -> pd.DataFrame:
        bad = self.table["required"] & self.table["status"].isin(["FAIL", "NO DATA"])
        return self.table[bad].reset_index(drop=True)

    @property
    def passed(self) -> bool:
        return self.failures.empty


def load_calibration_targets(path: str | Path | None = None) -> dict[str, Target]:
    """Read the target bands from YAML. Raises ``ValueError`` on an inverted band."""
    source = Path(path) if path is not None else DEFAULT_TARGETS
    raw = yaml.safe_load(source.read_text(encoding="utf-8"))["targets"]
    targets: dict[str, Target] = {}
    for name, spec in raw.items():
        lower, upper = float(spec["lower"]), float(spec["upper"])
        if lower > upper:
            raise ValueError(f"target {name}: lower bound {lower} is above upper bound {upper}")
        targets[name] = Target(
            name=name,
            lower=lower,
            upper=upper,
            required=bool(spec.get("required", True)),
            source=str(spec.get("source", "")),
            description=str(spec.get("description", "")),
        )
    return targets


def evaluate_calibration(stats: dict[str, float], targets: dict[str, Target]) -> CalibrationResult:
    """Check each statistic against its band.

    Status is ``PASS`` or ``FAIL`` when a value exists, ``NO DATA`` when the
    value is NaN, and ``SKIPPED`` when an optional target has no statistic.
    An optional target never blocks ``passed``; ``WARN`` marks an optional
    target that is outside its band.
    """
    rows = []
    for name, target in targets.items():
        value = float(stats.get(name, np.nan)) if name in stats else np.nan
        if name not in stats and not target.required:
            status = "SKIPPED"
        elif not np.isfinite(value):
            status = "NO DATA"
        elif target.contains(value):
            status = "PASS"
        elif target.required:
            status = "FAIL"
        else:
            status = "WARN"
        rows.append(
            {
                "metric": name,
                "value": value,
                "lower": target.lower,
                "upper": target.upper,
                "required": target.required,
                "status": status,
                "source": target.source,
                "description": target.description,
            }
        )
    return CalibrationResult(pd.DataFrame(rows))


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _finite(values) -> np.ndarray:
    arr = np.asarray(values, dtype=float)
    return arr[np.isfinite(arr)]


def _mean(values) -> float:
    arr = _finite(values)
    return float(arr.mean()) if arr.size else float("nan")


def _frame(df: pd.DataFrame) -> pd.DataFrame:
    """Per-row working columns shared by every statistic."""
    ts = pd.DatetimeIndex(df["timestamp"])
    holiday = bank_holiday_mask(ts)
    registered = df["n_households"].to_numpy(dtype=float)
    out = pd.DataFrame(
        {
            "neighbourhood_id": df["neighbourhood_id"].to_numpy(),
            "timestamp": ts,
            "date": ts.normalize(),
            "period": ts.hour * 2 + ts.minute // 30,
            "month": ts.month,
            "holiday": holiday,
            "weekend_like": (ts.dayofweek >= 5) | holiday,
            "per_hh": df["demand_kwh"].to_numpy(dtype=float) / registered,
        }
    )
    if "temperature_c" in df:
        out["temperature_c"] = df["temperature_c"].to_numpy(dtype=float)
    # Partial households: divide the observed sum by the meters that reported,
    # so the per-household mean is unbiased when coverage varies.
    if {"demand_observed_kwh", "n_households_reporting"} <= set(df.columns):
        reporting = df["n_households_reporting"].to_numpy(dtype=float)
        out["reporting"] = reporting
        out["pht"] = df["demand_observed_kwh"].to_numpy(dtype=float) / np.where(
            reporting > 0, reporting, np.nan
        )
    else:
        out["reporting"] = registered
        out["pht"] = out["per_hh"]
    return out


# --------------------------------------------------------------------------
# profiles
# --------------------------------------------------------------------------
def profile_table(df: pd.DataFrame) -> pd.DataFrame:
    """Mean kWh per household for each half-hour of the day, by day type."""
    f = _frame(df)
    table = pd.DataFrame(
        {
            "clock_time": [f"{p // 2:02d}:{30 * (p % 2):02d}" for p in range(48)],
        }
    )
    day_types = {
        "weekday": ~f["weekend_like"],
        "weekend": f["weekend_like"] & ~f["holiday"],
        "holiday": f["holiday"],
    }
    for name, mask in day_types.items():
        profile = f.loc[mask].groupby("period")["per_hh"].mean()
        table[name] = profile.reindex(range(48)).to_numpy()
    return table


# --------------------------------------------------------------------------
# statistics
# --------------------------------------------------------------------------
def _temperature_sensitivity(f: pd.DataFrame) -> float:
    """kWh per household per day for each degree-day of heating demand."""
    if "temperature_c" not in f or f["temperature_c"].isna().all():
        return float("nan")
    sub = f.dropna(subset=["temperature_c", "per_hh"])
    daily = (
        pd.DataFrame(
            {
                "nb": sub["neighbourhood_id"].to_numpy(),
                "date": sub["date"].to_numpy(),
                "kwh": sub["per_hh"].to_numpy() * 48.0,
                "hdd": np.clip(HDD_BASE_C - sub["temperature_c"].to_numpy(), 0.0, None),
            }
        )
        .groupby(["nb", "date"])
        .agg(kwh=("kwh", "mean"), hdd=("hdd", "mean"), n=("kwh", "size"))
    )
    daily = daily[daily["n"] >= 40]
    if len(daily) < _MIN_DAYS_FOR_REGRESSION or daily["hdd"].std() == 0:
        return float("nan")
    return float(np.polyfit(daily["hdd"], daily["kwh"], 1)[0])


def _dst_evening_step(f: pd.DataFrame) -> float:
    """Relative rise in 16:00-18:00 demand in the week after the autumn clock change."""
    steps = []
    for year in np.unique(f["date"].dt.year):
        change = bst_bounds(int(year))[1].normalize()
        window = f["period"].isin(_EVENING_PERIODS)
        before = f.loc[
            window & (f["date"] >= change - pd.Timedelta(days=7)) & (f["date"] < change),
            "per_hh",
        ]
        after = f.loc[
            window & (f["date"] >= change) & (f["date"] < change + pd.Timedelta(days=7)),
            "per_hh",
        ]
        b, a = _mean(before), _mean(after)
        if np.isfinite(b) and np.isfinite(a) and b > 0:
            steps.append(a / b - 1.0)
    return _mean(steps)


def _near_clock_change(dates: pd.Series) -> np.ndarray:
    near = np.zeros(len(dates), dtype=bool)
    for year in np.unique(dates.dt.year):
        for bound in bst_bounds(int(year)):
            gap = (dates - bound.normalize()).dt.days.abs()
            near |= gap.to_numpy() <= _CLOCK_CHANGE_EXCLUSION_DAYS
    return near


def _remove_slot_drivers(f: pd.DataFrame, resid: pd.Series, cols: list[str]) -> pd.Series:
    """Least-squares removal of ``cols`` from ``resid``, fitted per neighbourhood and half-hour."""
    values = resid.to_numpy(dtype=float).copy()
    design = f[cols].to_numpy(dtype=float)
    for positions in f.groupby(["neighbourhood_id", "period"]).indices.values():
        # lstsq returns the minimum-norm fit, so a driver that is constant in
        # this slot (lighting by day) contributes nothing and the rest still fit
        x = design[positions]
        beta = np.linalg.lstsq(x, values[positions], rcond=None)[0]
        values[positions] -= x @ beta
    return pd.Series(values, index=f.index)


def _residual_ratio(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Household noise relative to each half-hour's expected level.

    The expected level is a centred 15-day rolling mean over the same
    half-hour and day type, so seasonality and slow drift drop out. Heating
    response to daily temperature is regressed out. Festive days and the weeks
    either side of a clock change are excluded because their level shifts are
    systematic, not household noise. Returns the ratios and the reporting
    counts for the retained rows.
    """
    f = _frame(df)
    f = f[f["pht"].notna() & (f["reporting"] > 0)]
    keep = ~festive_mask(pd.DatetimeIndex(f["timestamp"])) & ~_near_clock_change(f["date"])
    f = f[keep].sort_values(["neighbourhood_id", "weekend_like", "period", "date"]).copy()
    if f.empty:
        return np.array([]), np.array([])

    group = ["neighbourhood_id", "weekend_like", "period"]
    grouped = f.groupby(group)
    f["level"] = grouped["pht"].transform(lambda s: s.rolling(15, center=True, min_periods=5).mean())
    resid = f["pht"] - f["level"]
    # Known drivers that move with the weather or the sun rather than with
    # households: heating (degree-days) and lighting (after dark). Each is
    # centred on its own rolling level, then regressed out per neighbourhood
    # and half-hour, because heating and lighting weights both depend on the
    # half-hour and the neighbourhood.
    drivers = []
    if "temperature_c" in f and f["temperature_c"].notna().any():
        f["hdd"] = np.clip(HDD_BASE_C - f["temperature_c"], 0.0, None)
        drivers.append("hdd")
    timestamps = pd.DatetimeIndex(f["timestamp"])
    f["dark"] = (is_dark(timestamps) & (timestamps.hour >= 6)).astype(float)
    drivers.append("dark")
    centred = []
    for name in drivers:
        f[f"{name}_c"] = (
            f[name]
            - f.groupby(group)[name].transform(lambda s: s.rolling(15, center=True, min_periods=5).mean())
        ).fillna(0.0)
        centred.append(f"{name}_c")
    resid = _remove_slot_drivers(f, resid.fillna(0.0), centred)

    ratio = (resid / f["level"]).replace([np.inf, -np.inf], np.nan)
    valid = ratio.notna().to_numpy()
    return ratio.to_numpy()[valid], f["reporting"].to_numpy()[valid]


def _aggregate_residual_cv(df: pd.DataFrame) -> float:
    ratio, _ = _residual_ratio(df)
    return float(np.sqrt(np.mean(ratio**2))) if ratio.size >= 50 else float("nan")


def implied_household_cv(df: pd.DataFrame) -> float:
    """Per-household half-hourly variability implied by the aggregate noise.

    The aggregate residual CV falls as 1/sqrt(N), so scaling it back up by the
    typical number of reporting households recovers the household-level CV.
    """
    ratio, reporting = _residual_ratio(df)
    if ratio.size < 50:
        return float("nan")
    return float(np.sqrt(np.mean(ratio**2)) * np.sqrt(np.mean(reporting)))


def _peak_ratio(profile: np.ndarray, numerator: slice, denominator: slice) -> float:
    top = _finite(profile[numerator])
    low = _finite(profile[denominator])
    if top.size == 0 or low.size == 0 or low.min() <= 0:
        return float("nan")
    return float(top.max() / low.min())


def compute_calibration_statistics(df: pd.DataFrame) -> dict[str, float]:
    """Every statistic that has a target band, from one demand table.

    ``diversity_scaling_slope`` is not included: it needs fresh generator runs
    at several sizes and is produced by :func:`diversity_scaling`.
    """
    f = _frame(df)
    summer = _mean(f.loc[f["month"].isin([6, 7, 8]), "per_hh"])
    winter = _mean(f.loc[f["month"].isin([12, 1, 2]), "per_hh"])
    weekday = profile_table(df)["weekday"].to_numpy()
    return {
        "annual_kwh_per_household": _mean(f["per_hh"]) * HALF_HOURS_PER_YEAR,
        "winter_to_summer_ratio": winter / summer if summer > 0 else float("nan"),
        "temperature_sensitivity_kwh_per_hdd": _temperature_sensitivity(f),
        "dst_evening_step": _dst_evening_step(f),
        "weekday_morning_peak_ratio": _peak_ratio(weekday, slice(12, 20), slice(20, 30)),
        "weekday_evening_peak_ratio": _peak_ratio(weekday, slice(30, 44), slice(20, 30)),
        "implied_household_cv": implied_household_cv(df),
    }


def diversity_scaling(
    sizes: tuple[int, ...] = (30, 120, 480),
    start: str = "2013-01-01",
    end: str = "2013-03-01",
    n_neighbourhoods: int = 4,
    seed: int = 42,
) -> tuple[float, pd.DataFrame]:
    """Regenerate at several neighbourhood sizes and fit the diversity exponent.

    Returns ``(slope, table)`` where ``slope`` is d log(CV) / d log(N) for the
    aggregate residual CV. Independent households give a slope of -0.5.
    """
    from drg.data.synthetic import generate_synthetic_neighbourhoods

    rows = []
    for n in sizes:
        df = generate_synthetic_neighbourhoods(
            start=start,
            end=end,
            n_neighbourhoods=n_neighbourhoods,
            households_per_neighbourhood=int(n),
            seed=seed,
        )
        rows.append(
            {
                "households": int(n),
                "residual_cv": _aggregate_residual_cv(df),
                "implied_household_cv": implied_household_cv(df),
            }
        )
    table = pd.DataFrame(rows)
    slope = float(np.polyfit(np.log(table["households"]), np.log(table["residual_cv"]), 1)[0])
    log.info("diversity scaling slope %.3f over sizes %s", slope, list(sizes))
    return slope, table
