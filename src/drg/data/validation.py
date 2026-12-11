"""Data contract for the neighbourhood half-hourly demand table.

Both producers - the Low Carbon London loader and the synthetic generator -
must emit a table every downstream stage (features, models, stress analysis)
can rely on without defensive code. This module states that contract as
executable checks:

    report = validate_demand_table(df)
    report.raise_if_failed()      # or inspect report.to_frame()

Checks are named and individually reported so a failing run tells the
analyst exactly which property broke, not just that something did.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from drg.utils.logging_utils import get_logger

log = get_logger(__name__)

REQUIRED_COLUMNS = ("timestamp", "neighbourhood_id", "demand_kwh", "n_households")
OPTIONAL_COLUMNS = ("temperature_c", "source")
PERIOD = pd.Timedelta(minutes=30)

# plausibility envelopes
TEMPERATURE_RANGE_C = (-20.0, 40.0)
# 3 kWh per household per half hour = a 6 kW sustained mean across every home
MAX_KWH_PER_HOUSEHOLD_HH = 3.0


class DataContractError(ValueError):
    """Raised when a demand table violates the data contract."""


@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    detail: str = ""
    severity: str = "error"  # "error" fails the contract, "warning" does not


@dataclass
class ValidationReport:
    checks: list[CheckResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks if c.severity == "error")

    @property
    def errors(self) -> list[CheckResult]:
        return [c for c in self.checks if not c.passed and c.severity == "error"]

    @property
    def warnings(self) -> list[CheckResult]:
        return [c for c in self.checks if not c.passed and c.severity == "warning"]

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame([c.__dict__ for c in self.checks])

    def raise_if_failed(self) -> None:
        if not self.passed:
            lines = "\n".join(f"  - {c.name}: {c.detail}" for c in self.errors)
            raise DataContractError(f"demand table violates the data contract:\n{lines}")


# --------------------------------------------------------------------------
# individual checks: each returns (passed, detail)
# --------------------------------------------------------------------------
def _check_columns(df: pd.DataFrame) -> tuple[bool, str]:
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    return not missing, (f"missing columns: {missing}" if missing else "all required present")


def _check_dtypes(df: pd.DataFrame) -> tuple[bool, str]:
    problems = []
    if not pd.api.types.is_datetime64_any_dtype(df["timestamp"]):
        problems.append(f"timestamp is {df['timestamp'].dtype}, expected datetime64")
    if not pd.api.types.is_float_dtype(df["demand_kwh"]):
        problems.append(f"demand_kwh is {df['demand_kwh'].dtype}, expected float")
    if not pd.api.types.is_integer_dtype(df["n_households"]):
        problems.append(f"n_households is {df['n_households'].dtype}, expected integer")
    if "temperature_c" in df and not pd.api.types.is_float_dtype(df["temperature_c"]):
        problems.append(f"temperature_c is {df['temperature_c'].dtype}, expected float")
    return not problems, "; ".join(problems) or "dtypes ok"


def _check_unique_keys(df: pd.DataFrame) -> tuple[bool, str]:
    dupes = int(df.duplicated(["timestamp", "neighbourhood_id"]).sum())
    return dupes == 0, f"{dupes} duplicate (timestamp, neighbourhood_id) rows"


def _check_regular_grid(df: pd.DataFrame) -> tuple[bool, str]:
    bad = {}
    for nid, sub in df.groupby("neighbourhood_id", observed=True):
        ts = sub["timestamp"].sort_values()
        if (ts.dt.minute % 30 != 0).any() or (ts.dt.second != 0).any():
            bad[nid] = "off-grid timestamps"
            continue
        steps = ts.diff().dropna()
        n_gaps = int((steps != PERIOD).sum())
        if n_gaps:
            bad[nid] = f"{n_gaps} irregular steps"
    return not bad, (f"irregular: {bad}" if bad else "30-minute grid in every neighbourhood")


def _check_complete_days(df: pd.DataFrame) -> tuple[bool, str]:
    per_day = df.groupby(["neighbourhood_id", df["timestamp"].dt.normalize()], observed=True).size()
    # first and last day may be partial when a range starts or ends mid-day
    interior = per_day.groupby(level=0, group_keys=False).apply(lambda s: s.iloc[1:-1])
    short = int((interior != 48).sum())
    return short == 0, f"{short} interior days without exactly 48 periods"


def _check_non_negative(df: pd.DataFrame) -> tuple[bool, str]:
    values = df["demand_kwh"].dropna()
    neg = int((values < 0).sum())
    inf = int((~np.isfinite(values)).sum())
    return neg == 0 and inf == 0, f"{neg} negative, {inf} non-finite readings"


def _check_missing_rate(df: pd.DataFrame, max_missing: float) -> tuple[bool, str]:
    rate = float(df["demand_kwh"].isna().mean())
    return rate <= max_missing, f"missing rate {rate:.4%} (limit {max_missing:.2%})"


def _check_households(df: pd.DataFrame) -> tuple[bool, str]:
    if (df["n_households"] < 1).any():
        return False, "n_households < 1 present"
    varying = df.groupby("neighbourhood_id", observed=True)["n_households"].nunique()
    varying = varying[varying > 1]
    if len(varying):
        return False, f"n_households varies within {list(varying.index)}"
    return True, "constant, positive household counts"


def _check_per_household_plausible(df: pd.DataFrame) -> tuple[bool, str]:
    per_hh = df["demand_kwh"] / df["n_households"]
    worst = float(per_hh.max()) if per_hh.notna().any() else 0.0
    return worst <= MAX_KWH_PER_HOUSEHOLD_HH, (
        f"max {worst:.3f} kWh per household per half hour (limit {MAX_KWH_PER_HOUSEHOLD_HH})"
    )


def _check_temperature(df: pd.DataFrame) -> tuple[bool, str]:
    if "temperature_c" not in df:
        return True, "no temperature column"
    lo, hi = TEMPERATURE_RANGE_C
    t = df["temperature_c"].dropna()
    out = int(((t < lo) | (t > hi)).sum())
    return out == 0, f"{out} readings outside {lo}..{hi} degC"


def _check_temperature_shared(df: pd.DataFrame) -> tuple[bool, str]:
    """All neighbourhoods share one weather series (same city)."""
    if "temperature_c" not in df:
        return True, "no temperature column"
    spread = df.groupby("timestamp")["temperature_c"].nunique(dropna=True)
    n = int((spread > 1).sum())
    return n == 0, f"{n} timestamps with differing temperature across neighbourhoods"


# --------------------------------------------------------------------------
# entry point
# --------------------------------------------------------------------------
def validate_demand_table(
    df: pd.DataFrame,
    *,
    max_missing: float = 0.005,
    require_complete_days: bool = True,
) -> ValidationReport:
    """Run every contract check and return a :class:`ValidationReport`.

    ``require_complete_days`` should be False for cleaned tables, where
    ``clean_demand`` deliberately drops low-coverage days.
    """
    report = ValidationReport()
    ok, detail = _check_columns(df)
    report.checks.append(CheckResult("required_columns", ok, detail))
    if not ok or df.empty:
        if df.empty:
            report.checks.append(CheckResult("non_empty", False, "table has no rows"))
        return report

    # cleaning drops whole low-coverage days, which leaves gaps in the grid
    gap_severity = "error" if require_complete_days else "warning"
    checks: list[tuple[str, Callable[[], tuple[bool, str]], str]] = [
        ("dtypes", lambda: _check_dtypes(df), "error"),
        ("unique_keys", lambda: _check_unique_keys(df), "error"),
        ("regular_30min_grid", lambda: _check_regular_grid(df), gap_severity),
        ("complete_days", lambda: _check_complete_days(df), gap_severity),
        ("non_negative_finite", lambda: _check_non_negative(df), "error"),
        ("missing_rate", lambda: _check_missing_rate(df, max_missing), "error"),
        ("household_counts", lambda: _check_households(df), "error"),
        (
            "per_household_plausible",
            lambda: _check_per_household_plausible(df),
            "error",
        ),
        ("temperature_range", lambda: _check_temperature(df), "error"),
        ("temperature_shared", lambda: _check_temperature_shared(df), "warning"),
    ]
    for name, fn, severity in checks:
        try:
            ok, detail = fn()
        except Exception as exc:  # noqa: BLE001 - a crashing check is a failing check
            ok, detail = False, f"check raised {type(exc).__name__}: {exc}"
        report.checks.append(CheckResult(name, ok, detail, severity))

    for c in report.errors:
        log.warning("data contract FAIL %s: %s", c.name, c.detail)
    for c in report.warnings:
        log.info("data contract warning %s: %s", c.name, c.detail)
    return report
