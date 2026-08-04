"""Calibration report for the synthetic smart-meter generator (DRG-24).

``build_calibration_report`` checks a demand table against the calibration
targets and the data contract, then writes the evidence to a folder:

* ``calibration_report.md``    summary with the target table, contract and figures;
* ``calibration_metrics.csv``  one row per target with value, band and status;
* ``calibration_metrics.json`` machine-readable pass/fail and statistics;
* ``data_contract.csv``        every contract check and its detail;
* ``profile_table.csv``        mean kWh per household by half-hour and day type;
* ``monthly_table.csv``        monthly means, with temperature where present;
* ``figures/*.png``            the daily, seasonal, weather, clock-change and end-use views.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from drg.data.calibration import (
    HDD_BASE_C,
    CalibrationResult,
    Target,
    compute_calibration_statistics,
    diversity_scaling,
    evaluate_calibration,
    load_calibration_targets,
    profile_table,
)
from drg.data.synthetic import DEFAULT_PARAMS, expected_household_demand
from drg.data.uk_calendar import bst_bounds
from drg.data.validation import ValidationReport, validate_demand_table
from drg.utils.logging_utils import get_logger

log = get_logger(__name__)

_DPI = 110
_COLOURS = {"weekday": "#1f4e79", "weekend": "#c55a11", "holiday": "#548235"}


@dataclass
class CalibrationReport:
    report_path: Path
    figures: dict[str, Path]
    statistics: dict[str, float]
    result: CalibrationResult
    contract: ValidationReport
    tables: dict[str, Path] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return self.result.passed

    @property
    def contract_passed(self) -> bool:
        return self.contract.passed


def build_calibration_report(
    df: pd.DataFrame,
    out_dir: str | Path,
    include_diversity: bool = True,
    targets: dict[str, Target] | None = None,
) -> CalibrationReport:
    """Evaluate ``df`` and write the calibration report into ``out_dir``."""
    out = Path(out_dir)
    fig_dir = out / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)

    stats = compute_calibration_statistics(df)
    if include_diversity:
        slope, diversity = diversity_scaling()
        stats["diversity_scaling_slope"] = slope
        diversity.to_csv(out / "diversity_table.csv", index=False)
    result = evaluate_calibration(stats, targets or load_calibration_targets())
    contract = validate_demand_table(df)

    profile = profile_table(df)
    monthly = _monthly_table(df)
    tables = {
        "profile_table": out / "profile_table.csv",
        "monthly_table": out / "monthly_table.csv",
        "data_contract": out / "data_contract.csv",
        "metrics_csv": out / "calibration_metrics.csv",
        "metrics_json": out / "calibration_metrics.json",
    }
    profile.to_csv(tables["profile_table"], index=False)
    monthly.to_csv(tables["monthly_table"], index=False)
    contract.to_frame().to_csv(tables["data_contract"], index=False)
    result.table.to_csv(tables["metrics_csv"], index=False)
    tables["metrics_json"].write_text(
        json.dumps(
            {
                "passed": result.passed,
                "contract_passed": contract.passed,
                "statistics": {k: _json_number(v) for k, v in stats.items()},
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    figures = _render_figures(df, profile, monthly, fig_dir)
    report_path = out / "calibration_report.md"
    report_path.write_text(_markdown(result, contract, figures, include_diversity), encoding="utf-8")
    log.info("calibration report written to %s (passed=%s)", report_path, result.passed)
    return CalibrationReport(report_path, figures, stats, result, contract, tables)


# --------------------------------------------------------------------------
# tables
# --------------------------------------------------------------------------
def _monthly_table(df: pd.DataFrame) -> pd.DataFrame:
    ts = pd.DatetimeIndex(df["timestamp"])
    per_hh = df["demand_kwh"].to_numpy(dtype=float) / df["n_households"].to_numpy(dtype=float)
    frame = pd.DataFrame({"month": ts.to_period("M").astype(str), "per_hh": per_hh})
    if "temperature_c" in df:
        frame["temperature_c"] = df["temperature_c"].to_numpy(dtype=float)
    agg = {"kwh_per_household_halfhour": ("per_hh", "mean"), "rows": ("per_hh", "size")}
    if "temperature_c" in frame:
        agg["mean_temperature_c"] = ("temperature_c", "mean")
    return frame.groupby("month").agg(**agg).reset_index()


def _json_number(value: float) -> float | None:
    return None if value is None or math.isnan(value) else float(value)


# --------------------------------------------------------------------------
# figures
# --------------------------------------------------------------------------
def _save(fig: Figure, path: Path) -> Path:
    fig.tight_layout()
    FigureCanvasAgg(fig)
    fig.savefig(path, dpi=_DPI)
    return path


def _render_figures(
    df: pd.DataFrame, profile: pd.DataFrame, monthly: pd.DataFrame, fig_dir: Path
) -> dict[str, Path]:
    figures = {
        "daily_profiles": _plot_daily_profiles(profile, fig_dir / "daily_profiles.png"),
        "monthly_seasonality": _plot_monthly(monthly, fig_dir / "monthly_seasonality.png"),
        "daylight_saving_step": _plot_clock_change(df, fig_dir / "daylight_saving_step.png"),
        "end_use_decomposition": _plot_end_uses(fig_dir / "end_use_decomposition.png"),
    }
    if "temperature_c" in df:
        figures["temperature_response"] = _plot_temperature(df, fig_dir / "temperature_response.png")
    return figures


def _plot_daily_profiles(profile: pd.DataFrame, path: Path) -> Path:
    fig = Figure(figsize=(8, 4.2))
    ax = fig.add_subplot(111)
    x = np.arange(48)
    for name, colour in _COLOURS.items():
        ax.plot(x, profile[name].to_numpy(), label=name, color=colour, linewidth=1.8)
    ax.set_xticks([0, 12, 24, 36, 47], ["00:00", "06:00", "12:00", "18:00", "23:30"])
    ax.set_ylabel("kWh per household per half-hour")
    ax.set_title("Typical day by day type")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def _plot_monthly(monthly: pd.DataFrame, path: Path) -> Path:
    fig = Figure(figsize=(8, 4.2))
    ax = fig.add_subplot(111)
    labels = [m[2:] for m in monthly["month"]]
    ax.bar(labels, monthly["kwh_per_household_halfhour"], color=_COLOURS["weekday"], alpha=0.85)
    ax.set_ylabel("mean kWh per household per half-hour")
    ax.set_title("Seasonality")
    ax.tick_params(axis="x", rotation=60)
    if "mean_temperature_c" in monthly:
        twin = ax.twinx()
        twin.plot(labels, monthly["mean_temperature_c"], color=_COLOURS["weekend"], marker="o")
        twin.set_ylabel("mean temperature (C)")
    return _save(fig, path)


def _plot_temperature(df: pd.DataFrame, path: Path) -> Path:
    sub = df.dropna(subset=["temperature_c", "demand_kwh"])
    daily = (
        pd.DataFrame(
            {
                "nb": sub["neighbourhood_id"].to_numpy(),
                "date": pd.DatetimeIndex(sub["timestamp"]).normalize(),
                "kwh": sub["demand_kwh"].to_numpy(dtype=float)
                / sub["n_households"].to_numpy(dtype=float)
                * 48.0,
                "hdd": np.clip(HDD_BASE_C - sub["temperature_c"].to_numpy(dtype=float), 0.0, None),
            }
        )
        .groupby(["nb", "date"])
        .mean(numeric_only=True)
    )
    fig = Figure(figsize=(8, 4.2))
    ax = fig.add_subplot(111)
    ax.scatter(daily["hdd"], daily["kwh"], s=6, alpha=0.35, color=_COLOURS["weekday"])
    if len(daily) > 2 and daily["hdd"].std() > 0:
        slope, intercept = np.polyfit(daily["hdd"], daily["kwh"], 1)
        xs = np.linspace(daily["hdd"].min(), daily["hdd"].max(), 50)
        ax.plot(
            xs,
            slope * xs + intercept,
            color=_COLOURS["weekend"],
            linewidth=2,
            label=f"fit: {slope:.3f} kWh per HDD",
        )
        ax.legend()
    ax.set_xlabel(f"heating degree-days (base {HDD_BASE_C} C)")
    ax.set_ylabel("kWh per household per day")
    ax.set_title("Heating response")
    ax.grid(alpha=0.3)
    return _save(fig, path)


def _plot_clock_change(df: pd.DataFrame, path: Path) -> Path:
    ts = pd.DatetimeIndex(df["timestamp"])
    per_hh = df["demand_kwh"].to_numpy(dtype=float) / df["n_households"].to_numpy(dtype=float)
    frame = pd.DataFrame({"date": ts.normalize(), "period": ts.hour * 2 + ts.minute // 30, "per_hh": per_hh})
    fig = Figure(figsize=(8, 4.2))
    ax = fig.add_subplot(111)
    years = sorted(set(ts.year))
    drawn = False
    for year in years:
        change = bst_bounds(year)[1].normalize()
        before = frame[(frame["date"] >= change - pd.Timedelta(days=7)) & (frame["date"] < change)]
        after = frame[(frame["date"] >= change) & (frame["date"] < change + pd.Timedelta(days=7))]
        if before.empty or after.empty:
            continue
        x = np.arange(48)
        ax.plot(
            x,
            before.groupby("period")["per_hh"].mean().reindex(x).to_numpy(),
            color=_COLOURS["weekday"],
            linestyle="--",
            label=f"{year} week before",
        )
        ax.plot(
            x,
            after.groupby("period")["per_hh"].mean().reindex(x).to_numpy(),
            color=_COLOURS["weekend"],
            label=f"{year} week after",
        )
        drawn = True
        break  # one autumn change is enough to show the step
    if not drawn:
        ax.text(0.5, 0.5, "no autumn clock change in this data", ha="center", transform=ax.transAxes)
    ax.set_xticks([0, 12, 24, 36, 47], ["00:00", "06:00", "12:00", "18:00", "23:30"])
    ax.set_ylabel("kWh per household per half-hour")
    ax.set_title("Autumn clock change: evening demand")
    ax.grid(alpha=0.3)
    if drawn:
        ax.legend()
    return _save(fig, path)


def _plot_end_uses(path: Path) -> Path:
    fig = Figure(figsize=(8, 4.2))
    days = {"winter weekday (16 Jan)": ("2013-01-16", 6.0), "summer weekday (19 Jun)": ("2013-06-19", 17.0)}
    for col, (label, (day, temp)) in enumerate(days.items(), start=1):
        index = pd.date_range(day, periods=48, freq="30min")
        parts = expected_household_demand(index, np.full(48, temp), 1.0, 0.16, DEFAULT_PARAMS)
        ax = fig.add_subplot(1, len(days), col)
        x = np.arange(48)
        bottom = np.zeros(48)
        for name, colour in (("appliance", "#1f4e79"), ("heating", "#c55a11"), ("lighting", "#ffc000")):
            values = parts[name].to_numpy()
            ax.fill_between(x, bottom, bottom + values, label=name, color=colour, alpha=0.85)
            bottom = bottom + values
        ax.set_title(label, fontsize=10)
        ax.set_xticks([0, 24, 47], ["00:00", "12:00", "23:30"])
        ax.set_ylabel("kWh per household per half-hour")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    fig.suptitle("Expected end-use split (average household)")
    return _save(fig, path)


# --------------------------------------------------------------------------
# markdown
# --------------------------------------------------------------------------
def _fmt(value: float) -> str:
    return "-" if value is None or (isinstance(value, float) and math.isnan(value)) else f"{value:,.4g}"


def _markdown(
    result: CalibrationResult,
    contract: ValidationReport,
    figures: dict[str, Path],
    include_diversity: bool,
) -> str:
    verdict = "PASS" if result.passed else "FAIL"
    lines = [
        "# Synthetic demand calibration report",
        "",
        f"**Overall: {verdict}**",
        "",
        f"Data contract: {'PASS' if contract.passed else 'FAIL'} "
        f"({len(contract.checks)} checks, {len(contract.errors)} errors, {len(contract.warnings)} warnings)",
        "",
        "## Calibration targets",
        "",
        "| Metric | Value | Band | Status | Source |",
        "|---|---|---|---|---|",
    ]
    for row in result.table.itertuples(index=False):
        band = f"{row.lower:g} to {row.upper:g}"
        lines.append(f"| {row.metric} | {_fmt(row.value)} | {band} | {row.status} | {row.source} |")
    if not include_diversity:
        lines += ["", "`diversity_scaling_slope` is skipped in a quick run; run without `--quick` to fit it."]
    lines += ["", "## Data contract", "", "| Check | Result | Detail |", "|---|---|---|"]
    for check in contract.checks:
        result_text = "PASS" if check.passed else check.severity.upper()
        lines.append(f"| {check.name} | {result_text} | {check.detail} |")
    lines += ["", "## Figures", ""]
    titles = {
        "daily_profiles": "Typical day",
        "monthly_seasonality": "Seasonality",
        "temperature_response": "Heating response",
        "daylight_saving_step": "Autumn clock change",
        "end_use_decomposition": "End-use split",
    }
    for key, title in titles.items():
        if key in figures:
            lines += [f"### {title}", "", f"![{title}](figures/{key}.png)", ""]
    return "\n".join(lines)
