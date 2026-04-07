"""Stress event duration and clustering analysis (DRG-226).

Stress events (``drg.stress.detection.stress_events``) are examined for

* **length** -- how long events last, in classes from up to an hour to over three hours;
* **proximity** -- the time between one event and the next, and *clusters*: events with
  no more than ``CLUSTER_GAP_HOURS`` between them form one cluster;
* **when they happen** -- the share of events by season, weekday and outdoor temperature;
* **scenarios** -- the same measures for the baseline and for each scenario, side by side.

Scenario events are found against the *baseline* threshold, as in the stress analysis, so a
scenario that raises demand raises the number and length of events.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from drg.analysis.peak_timing import SEASON_BY_MONTH
from drg.analysis.report_io import update_run_report, write_report_table
from drg.stress.detection import StressThresholds, detect_stress, stress_events

HOURS_PER_PERIOD = 0.5
CLUSTER_GAP_HOURS = 24.0  # events closer together than this belong to the same cluster
LENGTH_BINS = (0.0, 1.0, 2.0, 3.0, np.inf)
LENGTH_LABELS = ("up to 1 h", "1-2 h", "2-3 h", "over 3 h")
TEMPERATURE_BINS = (-np.inf, 0.0, 5.0, 10.0, 15.0, np.inf)
TEMPERATURE_LABELS = ("below 0 C", "0-5 C", "5-10 C", "10-15 C", "15 C and above")
REQUIRED = ("neighbourhood_id", "start", "end", "duration_hours")


def prepare_events(events: pd.DataFrame) -> pd.DataFrame:
    """Sorted copy with the season and weekday of each event's start."""
    missing = [c for c in REQUIRED if c not in events.columns]
    if missing:
        raise ValueError(f"events table is missing {missing}")
    frame = events.copy()
    frame["start"] = pd.to_datetime(frame["start"])
    frame["end"] = pd.to_datetime(frame["end"])
    frame["season"] = frame["start"].dt.month.map(SEASON_BY_MONTH)
    frame["weekday"] = frame["start"].dt.day_name()
    frame["is_weekend"] = frame["start"].dt.dayofweek >= 5
    return frame.sort_values(["neighbourhood_id", "start"]).reset_index(drop=True)


def duration_table(events: pd.DataFrame) -> pd.DataFrame:
    """Per neighbourhood: number of events, mean, median and longest length, and the count in each class."""
    frame = prepare_events(events)
    frame["length_class"] = pd.cut(
        frame["duration_hours"], bins=list(LENGTH_BINS), labels=list(LENGTH_LABELS)
    )
    grouped = frame.groupby("neighbourhood_id")["duration_hours"]
    table = pd.DataFrame(
        {
            "n_events": grouped.size(),
            "mean_hours": grouped.mean(),
            "median_hours": grouped.median(),
            "max_hours": grouped.max(),
        }
    )
    classes = pd.crosstab(frame["neighbourhood_id"], frame["length_class"]).reindex(
        columns=list(LENGTH_LABELS), fill_value=0
    )
    return table.join(classes).reset_index()


def add_gaps_and_clusters(events: pd.DataFrame, cluster_gap_hours: float = CLUSTER_GAP_HOURS) -> pd.DataFrame:
    """Add the gap since the previous event of the same neighbourhood and a cluster number."""
    frame = prepare_events(events)
    previous_end = frame.groupby("neighbourhood_id")["end"].shift()
    # the last half-hour of an event runs for 30 minutes after its timestamp
    frame["gap_hours"] = (frame["start"] - previous_end).dt.total_seconds() / 3600.0 - HOURS_PER_PERIOD
    starts_cluster = (frame["gap_hours"].isna() | (frame["gap_hours"] > cluster_gap_hours)).astype(int)
    frame["cluster_id"] = starts_cluster.groupby(frame["neighbourhood_id"]).cumsum()
    return frame


def cluster_table(events: pd.DataFrame, cluster_gap_hours: float = CLUSTER_GAP_HOURS) -> pd.DataFrame:
    """Events, span and stress hours of each cluster."""
    frame = add_gaps_and_clusters(events, cluster_gap_hours)
    table = (
        frame.groupby(["neighbourhood_id", "cluster_id"])
        .agg(
            n_events=("start", "size"),
            start=("start", "min"),
            end=("end", "max"),
            stress_hours=("duration_hours", "sum"),
        )
        .reset_index()
    )
    table["span_hours"] = (table["end"] - table["start"]).dt.total_seconds() / 3600.0 + HOURS_PER_PERIOD
    return table


def clustering_summary(events: pd.DataFrame, cluster_gap_hours: float = CLUSTER_GAP_HOURS) -> pd.DataFrame:
    """Events, clusters, share of events in a cluster of two or more, and the typical gap."""
    frame = add_gaps_and_clusters(events, cluster_gap_hours)
    clusters = cluster_table(events, cluster_gap_hours)
    rows = []
    for nid, part in clusters.groupby("neighbourhood_id"):
        n_events = int(part["n_events"].sum())
        in_clusters = int(part.loc[part["n_events"] >= 2, "n_events"].sum())
        gaps = frame.loc[frame["neighbourhood_id"] == nid, "gap_hours"].dropna()
        rows.append(
            {
                "neighbourhood_id": nid,
                "n_events": n_events,
                "n_clusters": int(len(part)),
                "mean_events_per_cluster": n_events / len(part),
                "share_in_clusters": in_clusters / n_events,
                "largest_cluster_events": int(part["n_events"].max()),
                "median_gap_hours": float(gaps.median()) if len(gaps) else float("nan"),
            }
        )
    return pd.DataFrame(rows)


def attach_temperature(events: pd.DataFrame, weather: pd.DataFrame) -> pd.DataFrame:
    """Add the temperature at (or just before) each event's start and its band."""
    frame = prepare_events(events)
    series = weather[["timestamp", "temperature_c"]].copy()
    series["timestamp"] = pd.to_datetime(series["timestamp"])
    merged = pd.merge_asof(
        frame.sort_values("start"), series.sort_values("timestamp"), left_on="start", right_on="timestamp"
    ).drop(columns="timestamp")
    merged["temperature_band"] = pd.cut(
        merged["temperature_c"], bins=list(TEMPERATURE_BINS), labels=list(TEMPERATURE_LABELS), right=False
    )
    return merged.sort_values(["neighbourhood_id", "start"]).reset_index(drop=True)


def profile_by(events: pd.DataFrame, column: str) -> pd.DataFrame:
    """Events and their share for each value of ``column`` (``season``, ``weekday`` or ``temperature_band``)."""
    frame = events if column in events.columns else prepare_events(events)
    counts = frame[column].value_counts()
    if column == "temperature_band":
        counts = counts.reindex(list(TEMPERATURE_LABELS), fill_value=0)
    elif column == "weekday":
        order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        counts = counts.reindex(order, fill_value=0)
    elif column == "season":
        counts = counts.reindex(["winter", "spring", "summer", "autumn"], fill_value=0)
    table = counts.rename_axis(column).rename("n_events").reset_index()
    table["share_pct"] = 100.0 * table["n_events"] / max(int(table["n_events"].sum()), 1)
    if column == "weekday":
        table["even_share_pct"] = 100.0 / 7.0
    return table


def scenario_events(
    frame: pd.DataFrame,
    thresholds: Mapping[str, StressThresholds],
    columns: Mapping[str, str] | None = None,
    min_periods: int = 2,
) -> dict[str, pd.DataFrame]:
    """Stress events for each demand column of a scenario table, all against the same thresholds."""
    columns = columns or {"baseline": "base_kwh", "electrified": "electrified_kwh"}
    out = {}
    for name, column in columns.items():
        flagged = detect_stress(frame.assign(demand_kwh=frame[column]), dict(thresholds))
        out[name] = stress_events(flagged, min_periods=min_periods)
    return out


def compare_scenarios(
    events_by_scenario: Mapping[str, pd.DataFrame], baseline: str = "baseline"
) -> pd.DataFrame:
    """One row per scenario with the length and clustering measures and the change from the baseline."""
    if baseline not in events_by_scenario:
        raise ValueError(f"the baseline scenario {baseline!r} is not among the events supplied")
    rows = []
    for name, events in events_by_scenario.items():
        if events.empty:
            rows.append({"scenario": name, "n_events": 0})
            continue
        frame = prepare_events(events)
        clusters = clustering_summary(events)
        total = int(clusters["n_events"].sum())
        rows.append(
            {
                "scenario": name,
                "n_events": total,
                "mean_hours": float(frame["duration_hours"].mean()),
                "max_hours": float(frame["duration_hours"].max()),
                "n_clusters": int(clusters["n_clusters"].sum()),
                "share_in_clusters": float(
                    (clusters["share_in_clusters"] * clusters["n_events"]).sum() / total
                ),
                "winter_share_pct": float(100.0 * (frame["season"] == "winter").mean()),
                "weekend_share_pct": float(100.0 * frame["is_weekend"].mean()),
            }
        )
    table = pd.DataFrame(rows).set_index("scenario")
    reference = table.loc[baseline]
    table["events_vs_baseline_x"] = (
        table["n_events"] / reference["n_events"] if reference["n_events"] else np.nan
    )
    table["mean_hours_change"] = table["mean_hours"] - reference["mean_hours"]
    table["cluster_share_change_pp"] = 100.0 * (table["share_in_clusters"] - reference["share_in_clusters"])
    return table.reset_index()


def write_clustering_report(
    events_by_scenario: Mapping[str, pd.DataFrame],
    report_dir: str | Path,
    *,
    weather: pd.DataFrame | None = None,
    run_report: str | Path | None = None,
    baseline: str = "baseline",
) -> dict[str, Any]:
    """Write the baseline tables and the scenario comparison; add a summary to ``run_report.json``."""
    base = events_by_scenario[baseline]
    comparison = compare_scenarios(events_by_scenario, baseline)
    durations, clusters = duration_table(base), clustering_summary(base)
    base_with_weather = attach_temperature(base, weather) if weather is not None else prepare_events(base)
    write_report_table(durations, report_dir, "stress_event_durations")
    write_report_table(clusters, report_dir, "stress_event_clusters")
    write_report_table(comparison, report_dir, "stress_clustering_by_scenario")
    for column in ("season", "weekday") + (("temperature_band",) if weather is not None else ()):
        write_report_table(profile_by(base_with_weather, column), report_dir, f"stress_events_by_{column}")
    summary = {
        "baseline_events": int(len(base)),
        "cluster_gap_hours": CLUSTER_GAP_HOURS,
        "scenarios": comparison.set_index("scenario")["n_events"].astype(int).to_dict(),
        "baseline_share_in_clusters": float(clusters["share_in_clusters"].mean()),
    }
    period = {"start": base["start"].min().date().isoformat(), "end": base["end"].max().date().isoformat()}
    update_run_report(
        run_report or Path(report_dir) / "run_report.json", "stress_clustering", summary, period
    )
    return {"durations": durations, "clusters": clusters, "comparison": comparison, "summary": summary}
