"""Holiday and special-day demand effect (DRG-230).

Daily demand per neighbourhood is compared on bank holidays, school holidays and in
Christmas week with comparable normal days: the same weekday type (weekday, Saturday or
Sunday) in the same month. The effect is the ratio of the special day mean to the mean of
its comparable days, with the number of days behind it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.report_io import data_period, update_run_report, write_report_table
from drg.data.uk_calendar import bank_holiday_mask

CHRISTMAS_WEEK = ((12, 24), (12, 31))  # inclusive (month, day) bounds
MIN_COMPARABLE_DAYS = 5  # fewer comparable days than this and the ratio is not reported
MIN_SPECIAL_DAYS = 2
MIN_THIN_DAYS = 8  # fewer special days than this in total: treat the effect as indicative only
SCHOOL_HOLIDAY_COLUMN = "is_school_holiday"


def daily_demand(frame: pd.DataFrame) -> pd.DataFrame:
    """Total kWh per neighbourhood and calendar day, with the half-hours that day."""
    data = frame.assign(date=pd.to_datetime(frame["timestamp"]).dt.normalize())
    daily = (
        data.groupby(["neighbourhood_id", "date"])
        .agg(demand_kwh=("demand_kwh", "sum"), n_half_hours=("demand_kwh", "size"))
        .reset_index()
    )
    return daily


def complete_days(daily: pd.DataFrame, expected: int = 48) -> pd.DataFrame:
    """Days with all half-hours present; clock-change days (46 or 50) and gaps are left out.

    A short or partial day would look like a low-demand day and bias the comparison.
    """
    return daily[daily["n_half_hours"] == expected].reset_index(drop=True)


def day_type(dates: pd.Series) -> pd.Series:
    """weekday, saturday or sunday."""
    weekday = pd.to_datetime(dates).dt.dayofweek
    return pd.Series(
        np.select([weekday == 5, weekday == 6], ["saturday", "sunday"], "weekday"), index=dates.index
    )


def christmas_week_mask(dates: pd.Series) -> pd.Series:
    """True from 24 December to 31 December."""
    stamps = pd.to_datetime(dates)
    key = stamps.dt.month * 100 + stamps.dt.day
    (m0, d0), (m1, d1) = CHRISTMAS_WEEK
    return (key >= m0 * 100 + d0) & (key <= m1 * 100 + d1)


def school_holiday_dates(path: str | Path) -> set[pd.Timestamp]:
    """Dates from a calendar file with a ``date`` column (one row per school holiday day)."""
    table = pd.read_csv(path, parse_dates=["date"])
    return set(table["date"].dt.normalize())


def classify_days(daily: pd.DataFrame, school_holidays: set[pd.Timestamp] | None = None) -> pd.DataFrame:
    """Add ``day_type``, ``special`` (bank_holiday, christmas_week, school_holiday or normal), month.

    A day takes the first class that applies, in that order, so Christmas Day is a bank holiday
    and is not counted again in Christmas week.
    """
    out = daily.copy()
    dates = pd.to_datetime(out["date"])
    out["day_type"] = day_type(dates)
    out["month"] = dates.dt.month
    bank = bank_holiday_mask(pd.DatetimeIndex(dates))
    xmas = christmas_week_mask(dates).to_numpy()
    school = dates.isin(list(school_holidays or [])).to_numpy()
    out["special"] = np.select(
        [bank, xmas, school], ["bank_holiday", "christmas_week", "school_holiday"], "normal"
    )
    return out


def effect_for_class(days: pd.DataFrame, special: str) -> pd.DataFrame:
    """Mean demand on ``special`` days against normal days of the same day type and month.

    Each special day is matched to the mean of normal days with its day type and month in the same
    neighbourhood; the effect is the mean of those ratios (1.10 is 10% above normal).
    """
    normal = days[days["special"] == "normal"]
    base = normal.groupby(["neighbourhood_id", "day_type", "month"])["demand_kwh"].agg(["mean", "size"])
    base = base.rename(columns={"mean": "normal_kwh", "size": "n_comparable"}).reset_index()
    chosen = days[days["special"] == special].merge(
        base, on=["neighbourhood_id", "day_type", "month"], how="left"
    )
    chosen = chosen[chosen["n_comparable"] >= MIN_COMPARABLE_DAYS]
    chosen = chosen.assign(ratio=chosen["demand_kwh"] / chosen["normal_kwh"])
    return chosen


def effect_table(
    days: pd.DataFrame, classes: tuple[str, ...] = ("bank_holiday", "school_holiday", "christmas_week")
) -> pd.DataFrame:
    """Mean ratio, spread and day count per neighbourhood and special class."""
    rows = []
    for special in classes:
        matched = effect_for_class(days, special)
        for nid, part in matched.groupby("neighbourhood_id"):
            if len(part) < MIN_SPECIAL_DAYS:
                continue
            rows.append(
                {
                    "neighbourhood_id": nid,
                    "special": special,
                    "n_special_days": int(len(part)),
                    "mean_comparable_days": float(part["n_comparable"].mean()),
                    "effect_ratio": float(part["ratio"].mean()),
                    "effect_pct": float(100.0 * (part["ratio"].mean() - 1.0)),
                    "ratio_std": float(part["ratio"].std(ddof=1)),
                    "ratio_se": float(part["ratio"].std(ddof=1) / np.sqrt(len(part))),
                }
            )
    return pd.DataFrame(rows, columns=_EFFECT_COLUMNS)


_EFFECT_COLUMNS = [
    "neighbourhood_id",
    "special",
    "n_special_days",
    "mean_comparable_days",
    "effect_ratio",
    "effect_pct",
    "ratio_std",
    "ratio_se",
]


def overall_effect(table: pd.DataFrame) -> pd.DataFrame:
    """Effect per special class across neighbourhoods, weighted by the number of special days."""
    rows = []
    for special, part in table.groupby("special"):
        weights = part["n_special_days"]
        ratio = float(np.average(part["effect_ratio"], weights=weights))
        rows.append(
            {
                "special": special,
                "n_neighbourhoods": int(len(part)),
                "n_special_days": int(weights.sum()),
                "effect_ratio": ratio,
                "effect_pct": 100.0 * (ratio - 1.0),
                "lowest_neighbourhood_pct": float(part["effect_pct"].min()),
                "highest_neighbourhood_pct": float(part["effect_pct"].max()),
                "thin_evidence": bool(weights.sum() < MIN_THIN_DAYS),
            }
        )
    return pd.DataFrame(rows)


def christmas_day_profile(days: pd.DataFrame) -> pd.DataFrame:
    """Mean demand on each day of Christmas week against the January-to-November weekday mean."""
    base = days[(days["special"] == "normal") & (days["day_type"] == "weekday")]
    base_mean = base.groupby("neighbourhood_id")["demand_kwh"].mean().rename("weekday_mean_kwh")
    xmas = days[days["special"].isin(["christmas_week", "bank_holiday"]) & (days["month"] == 12)].copy()
    xmas = xmas[pd.to_datetime(xmas["date"]).dt.day >= 24]
    xmas = xmas.merge(base_mean, on="neighbourhood_id")
    xmas["day"] = pd.to_datetime(xmas["date"]).dt.strftime("%d %b")
    out = (
        xmas.groupby("day")
        .agg(demand_kwh=("demand_kwh", "mean"), weekday_mean_kwh=("weekday_mean_kwh", "mean"))
        .reset_index()
    )
    out["ratio_to_weekday"] = out["demand_kwh"] / out["weekday_mean_kwh"]
    return out


def write_special_day_report(
    frame: pd.DataFrame,
    report_dir: str | Path,
    *,
    school_holidays: set[pd.Timestamp] | None = None,
    run_report: str | Path | None = None,
) -> dict[str, Any]:
    """Write the effect tables and add a ``special_day_effect`` section to the run report."""
    days = classify_days(complete_days(daily_demand(frame)), school_holidays)
    table = effect_table(days)
    overall = overall_effect(table)
    write_report_table(table, report_dir, "special_day_effect_by_neighbourhood")
    write_report_table(overall, report_dir, "special_day_effect_overall")
    write_report_table(christmas_day_profile(days), report_dir, "christmas_week_profile")
    summary = {
        "effect_pct": {r.special: round(r.effect_pct, 2) for r in overall.itertuples()},
        "n_special_days": {r.special: int(r.n_special_days) for r in overall.itertuples()},
        "thin_evidence": [r.special for r in overall.itertuples() if r.thin_evidence],
        "school_holidays_supplied": bool(school_holidays),
        "days_dropped_incomplete": int(len(daily_demand(frame)) - len(complete_days(daily_demand(frame)))),
    }
    update_run_report(
        run_report or Path(report_dir) / "run_report.json", "special_day_effect", summary, data_period(frame)
    )
    return {"days": days, "by_neighbourhood": table, "overall": overall, "summary": summary}
