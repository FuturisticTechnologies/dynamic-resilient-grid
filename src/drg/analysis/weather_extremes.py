"""Cold-snap and heatwave stress events against the rest of the year (DRG-241).

The coldest and hottest runs of days in the observed weather series are found first. Modelled
demand and stress frequency in those periods are then compared with every other day of the
data, for each neighbourhood. Last, the modelled temperature is checked against the observed
one: the modelled extremes are in line with the observed ones when they fall on the same days
and the temperature is within a tolerance.

Temperatures are daily means. A day only counts when enough of its readings are present, so a
half-empty day cannot look like a cold snap.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from drg.analysis.report_io import data_period, update_run_report, write_report_table
from drg.stress.detection import StressThresholds, compute_thresholds, detect_stress

# the length of a cold snap or heatwave, in days
WINDOW_DAYS = 3
# a day needs this many readings to count: hourly weather, and half-hourly modelled temperature
MIN_HOURS_PER_DAY = 18
MIN_PERIODS_PER_DAY = 36
# modelled and observed mean temperatures of a period agree when they are within this many degrees
TOLERANCE_C = 1.5
# and the modelled extreme must cover at least this share of the observed extreme's days
MIN_OVERLAP = 0.5
KINDS = ("cold_snap", "heatwave")
PERIOD_COLUMNS = ["kind", "rank", "start", "end", "days", "mean_c", "extreme_c"]


def daily_temperature(frame: pd.DataFrame, min_readings: int = MIN_HOURS_PER_DAY) -> pd.DataFrame:
    """Mean, lowest and highest temperature of each calendar day that has enough readings."""
    missing = [c for c in ("timestamp", "temperature_c") if c not in frame.columns]
    if missing:
        raise ValueError(f"temperature table is missing {missing}")
    stamps = pd.DatetimeIndex(pd.to_datetime(frame["timestamp"]))
    if stamps.tz is not None:
        stamps = stamps.tz_localize(None)
    readings = pd.Series(frame["temperature_c"].to_numpy(dtype=float), index=stamps).dropna()
    if readings.empty:
        raise ValueError("the temperature series has no readings")
    daily = readings.groupby(readings.index.normalize()).agg(
        mean_c="mean", min_c="min", max_c="max", readings="size"
    )
    daily.index.name = "date"
    return daily[daily["readings"] >= min_readings].reset_index()


def extreme_periods(daily: pd.DataFrame, window_days: int = WINDOW_DAYS, count: int = 1) -> pd.DataFrame:
    """The coldest and hottest runs of ``window_days`` consecutive days, best first."""
    if window_days < 1:
        raise ValueError("a window must be at least one day")
    by_date = daily.set_index("date").asfreq("D")
    if len(by_date) < window_days:
        raise ValueError(
            f"the weather series covers {len(by_date)} days, fewer than the {window_days}-day window"
        )
    rolling = by_date["mean_c"].rolling(window_days, min_periods=window_days).mean().dropna()
    rows = []
    for kind, ascending in (("cold_snap", True), ("heatwave", False)):
        picked: list[tuple[pd.Timestamp, pd.Timestamp]] = []
        ranked = rolling.sort_values(ascending=ascending, kind="stable")
        for end, mean in ranked.items():
            start = end - pd.Timedelta(days=window_days - 1)
            # a run that shares a day with one already chosen is the same event, not the next one
            if any(start <= other_end and end >= other_start for other_start, other_end in picked):
                continue
            picked.append((start, end))
            rank = len(picked)
            window = by_date.loc[start:end]
            extreme = window["min_c"].min() if kind == "cold_snap" else window["max_c"].max()
            rows.append(
                {
                    "kind": kind,
                    "rank": rank,
                    "start": start,
                    "end": end,
                    "days": window_days,
                    "mean_c": float(mean),
                    "extreme_c": float(extreme),
                }
            )
            if rank == count:
                break
    return pd.DataFrame(rows, columns=PERIOD_COLUMNS)


def label_days(dates: pd.Series, periods: pd.DataFrame) -> pd.Series:
    """``cold_snap``, ``heatwave`` or ``rest`` for each date; ``rest`` is every day outside the periods."""
    labels = pd.Series("rest", index=dates.index, dtype=object)
    for period in periods.itertuples(index=False):
        labels.loc[(dates >= period.start) & (dates <= period.end)] = period.kind
    return labels


def compare_with_rest(
    demand: pd.DataFrame,
    periods: pd.DataFrame,
    thresholds: dict[str, StressThresholds] | None = None,
) -> pd.DataFrame:
    """Demand and stress frequency in each extreme period against the rest of the data, per neighbourhood.

    Stress is a half-hour at or above the neighbourhood's own threshold (the 95th percentile of its
    demand unless ``thresholds`` are given). ``demand_ratio`` is mean demand in the period over mean
    demand on the other days; ``stress_share_difference`` is the gap between the two stress shares.
    """
    frame = demand[["timestamp", "neighbourhood_id", "demand_kwh"]].dropna().copy()
    frame["timestamp"] = pd.to_datetime(frame["timestamp"])
    if thresholds is None:
        thresholds = compute_thresholds(frame)
    flagged = detect_stress(frame, thresholds)
    flagged["period"] = label_days(flagged["timestamp"].dt.normalize(), periods)
    table = (
        flagged.groupby(["neighbourhood_id", "period"], sort=True)
        .agg(
            half_hours=("demand_kwh", "size"),
            mean_kwh=("demand_kwh", "mean"),
            stress_half_hours=("is_stress", "sum"),
        )
        .reset_index()
    )
    table["stress_share"] = table["stress_half_hours"] / table["half_hours"]
    rest = table[table["period"] == "rest"].set_index("neighbourhood_id")
    out = table[table["period"] != "rest"].copy()
    out["rest_mean_kwh"] = out["neighbourhood_id"].map(rest["mean_kwh"])
    out["rest_stress_share"] = out["neighbourhood_id"].map(rest["stress_share"])
    out["demand_ratio"] = out["mean_kwh"] / out["rest_mean_kwh"]
    out["stress_share_difference"] = out["stress_share"] - out["rest_stress_share"]
    # a ratio of shares is undefined when the rest of the data never had a stress half-hour
    out["stress_ratio"] = out["stress_share"] / out["rest_stress_share"].where(out["rest_stress_share"] > 0)
    return out.reset_index(drop=True)


def modelled_temperature(demand: pd.DataFrame) -> pd.DataFrame:
    """The temperature the model used at each half-hour, averaged over the neighbourhoods."""
    if "temperature_c" not in demand.columns:
        raise ValueError("the demand table has no modelled temperature_c column")
    frame = demand[["timestamp", "temperature_c"]].dropna()
    return frame.groupby("timestamp", as_index=False)["temperature_c"].mean()


def modelled_vs_observed(
    observed: pd.DataFrame,
    demand: pd.DataFrame,
    window_days: int = WINDOW_DAYS,
    tolerance_c: float = TOLERANCE_C,
    min_overlap: float = MIN_OVERLAP,
) -> pd.DataFrame:
    """Are the modelled extremes in line with the observed ones?

    For each observed period the modelled mean temperature on the same days is compared with the
    observed mean, and the modelled series is searched for its own coldest and hottest run. The
    period is *in line* when those runs share at least ``min_overlap`` of the observed days and the
    two mean temperatures differ by no more than ``tolerance_c``.
    """
    columns = [
        "kind",
        "rank",
        "observed_start",
        "observed_end",
        "observed_mean_c",
        "modelled_mean_c",
        "difference_c",
        "modelled_start",
        "modelled_end",
        "overlap_share",
        "in_line",
    ]
    if observed.empty:
        return pd.DataFrame(columns=columns)
    daily = daily_temperature(modelled_temperature(demand), MIN_PERIODS_PER_DAY)
    own = extreme_periods(daily, window_days, count=int(observed["rank"].max()))
    by_date = daily.set_index("date")["mean_c"]
    rows = []
    for period in observed.itertuples(index=False):
        days = pd.date_range(period.start, period.end, freq="D")
        on_days = by_date.reindex(days)
        modelled_mean = float(on_days.mean()) if on_days.notna().all() else float("nan")
        match = own[(own["kind"] == period.kind) & (own["rank"] == period.rank)]
        if match.empty:
            start = end = pd.NaT
            shared = 0
        else:
            start, end = match.iloc[0]["start"], match.iloc[0]["end"]
            shared = max(0, (min(end, period.end) - max(start, period.start)).days + 1)
        difference = modelled_mean - period.mean_c
        overlap = shared / len(days)
        rows.append(
            {
                "kind": period.kind,
                "rank": period.rank,
                "observed_start": period.start,
                "observed_end": period.end,
                "observed_mean_c": period.mean_c,
                "modelled_mean_c": modelled_mean,
                "difference_c": difference,
                "modelled_start": start,
                "modelled_end": end,
                "overlap_share": overlap,
                "in_line": bool(overlap >= min_overlap and abs(difference) <= tolerance_c),
            }
        )
    return pd.DataFrame(rows, columns=columns)


def _by_kind(table: pd.DataFrame, column: str) -> dict[str, dict[str, float]]:
    """``{period: {neighbourhood: value}}`` for one column, leaving out values that are not finite."""
    nested: dict[str, dict[str, float]] = {}
    for row in table.itertuples(index=False):
        value = getattr(row, column)
        if pd.notna(value):
            nested.setdefault(row.period, {})[str(row.neighbourhood_id)] = round(float(value), 4)
    return nested


def write_extremes_report(
    weather: pd.DataFrame,
    demand: pd.DataFrame,
    report_dir: str | Path,
    *,
    run_report: str | Path | None = None,
    window_days: int = WINDOW_DAYS,
    count: int = 1,
    thresholds: dict[str, StressThresholds] | None = None,
) -> dict[str, Any]:
    """Write the extreme periods, the demand comparison and the model check; update the run report."""
    daily = daily_temperature(weather)
    periods = extreme_periods(daily, window_days, count)
    comparison = compare_with_rest(demand, periods, thresholds)
    write_report_table(periods, report_dir, "weather_extreme_periods")
    write_report_table(comparison, report_dir, "weather_extreme_demand")
    summary: dict[str, Any] = {
        "window_days": window_days,
        "periods": [
            {
                "kind": p.kind,
                "rank": int(p.rank),
                "start": p.start.date().isoformat(),
                "end": p.end.date().isoformat(),
                "mean_c": round(p.mean_c, 2),
            }
            for p in periods.itertuples(index=False)
        ],
        "demand_ratio": _by_kind(comparison, "demand_ratio"),
        "stress_share_difference": _by_kind(comparison, "stress_share_difference"),
    }
    agreement = None
    if "temperature_c" in demand.columns:
        agreement = modelled_vs_observed(periods, demand, window_days)
        write_report_table(agreement, report_dir, "weather_extreme_model_check")
        summary["modelled_in_line"] = {
            f"{row.kind}_{row.rank}": bool(row.in_line) for row in agreement.itertuples(index=False)
        }
        summary["tolerance_c"] = TOLERANCE_C
    else:
        summary["modelled_in_line"] = None
    target = run_report or Path(report_dir) / "run_report.json"
    update_run_report(target, "weather_extremes", summary, data_period(daily, "date"))
    return {"periods": periods, "comparison": comparison, "agreement": agreement, "summary": summary}
