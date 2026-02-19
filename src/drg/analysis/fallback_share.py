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

from pathlib import Path
from typing import Any

import pandas as pd

from drg.analysis.report_io import update_run_report, write_report_table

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


def check_values(values: pd.DataFrame) -> pd.DataFrame:
    """The values table with its columns checked: known kinds and a count of zero or more."""
    missing = [c for c in REQUIRED_COLUMNS if c not in values.columns]
    if missing:
        raise ValueError(f"values table is missing {missing}")
    frame = values[list(REQUIRED_COLUMNS)].copy()
    unknown = sorted(set(frame["kind"]) - set(KINDS))
    if unknown:
        raise ValueError(f"unknown kind {unknown}; expected one of {list(KINDS)}")
    counts = pd.to_numeric(frame["n_values"], errors="coerce")
    if counts.isna().any() or (counts < 0).any():
        raise ValueError("n_values must be a number of zero or more")
    frame["n_values"] = counts.astype(int)
    return frame


def classify_source(kind: str, source: str) -> str:
    """``real``, ``fallback`` or ``unclassified`` (a source the lists above do not name)."""
    if source in FALLBACK_SOURCES[kind]:
        return "fallback"
    if source in REAL_SOURCES[kind]:
        return "real"
    return "unclassified"


def classify_sources(values: pd.DataFrame) -> pd.DataFrame:
    """The values table with an ``origin`` column."""
    frame = check_values(values)
    frame["origin"] = [classify_source(k, s) for k, s in zip(frame["kind"], frame["source"])]
    return frame


def count_sources(run_id: str, kind: str, frame: pd.DataFrame, source_col: str = "source") -> pd.DataFrame:
    """Values-table rows for one run and kind, counted from the ``source`` column of a pipeline table.

    A table with no source column, or a row with no label, is counted under ``unknown`` so that
    it shows up as unclassified rather than disappearing from the share.
    """
    if source_col in frame.columns:
        counts = frame[source_col].fillna("unknown").astype(str).value_counts()
    else:
        counts = pd.Series({"unknown": len(frame)}, dtype=int)
    return pd.DataFrame(
        {"run_id": run_id, "kind": kind, "source": counts.index.to_numpy(), "n_values": counts.to_numpy()}
    )


def share_per_run(values: pd.DataFrame) -> pd.DataFrame:
    """Real, fallback and unclassified values and the fallback share, per run and kind."""
    frame = classify_sources(values)
    counts = (
        frame.groupby(["run_id", "kind", "origin"])["n_values"]
        .sum()
        .unstack(fill_value=0)
        .reindex(columns=list(ORIGINS), fill_value=0)
        .rename(columns={o: f"{o}_values" for o in ORIGINS})
    )
    counts["n_values"] = counts.sum(axis=1)
    known = counts["n_values"].where(counts["n_values"] > 0)
    counts["share_fallback"] = counts["fallback_values"] / known
    counts["share_unclassified"] = counts["unclassified_values"] / known
    return counts.reset_index()


def _worst(part: pd.DataFrame) -> tuple[str, float]:
    """The kind with the highest fallback share in a run, and that share."""
    shares = part.set_index("kind")["share_fallback"].dropna()
    if shares.empty:
        return "", float("nan")
    return str(shares.idxmax()), float(shares.max())


def flag_runs(
    shares: pd.DataFrame, limit: float = AGREED_LIMIT, expected_kinds: tuple[str, ...] = KINDS
) -> pd.DataFrame:
    """One row per run; ``above_limit`` is true when any input has more fallback than ``limit``.

    ``kinds_missing`` names an expected input the run recorded no values for. Such a run cannot be
    judged on that input, so it is marked ``incomplete`` instead of passing by default.
    """
    if not 0.0 <= limit <= 1.0:
        raise ValueError("the agreed limit must be between 0 and 1")
    rows = []
    for run_id, part in shares.groupby("run_id", sort=True):
        over = part[part["share_fallback"] > limit]
        total = int(part["n_values"].sum())
        fallback = int(part["fallback_values"].sum())
        worst_kind, worst_share = _worst(part)
        absent = [k for k in expected_kinds if k not in set(part["kind"])]
        rows.append(
            {
                "run_id": run_id,
                "n_values": total,
                "fallback_values": fallback,
                "share_fallback": fallback / total if total else float("nan"),
                "worst_kind": worst_kind,
                "worst_share": worst_share,
                "kinds_above_limit": "; ".join(over["kind"]),
                "above_limit": not over.empty,
                "kinds_missing": "; ".join(absent),
                "incomplete": bool(absent),
                "limit": limit,
            }
        )
    return pd.DataFrame(rows)


# the output tables of a run and the inputs each is built from
OUTPUT_TABLES = {
    "feature_table": ("demand", "weather"),
    "forecast_test": ("demand", "weather"),
    "stress_events": ("demand",),
    "stress_summary": ("demand",),
    "scenario_results": ("demand", "weather", "carbon_intensity"),
    "scenario_sweep": ("demand", "weather", "carbon_intensity"),
    "sensitivity_grid": ("demand", "weather"),
}
# the datasets the dashboard reads and the inputs each is built from
DASHBOARD_DATASETS = {
    "neighbourhood_demand": ("demand",),
    "stress_events": ("demand",),
    "forecast_test": ("demand", "weather"),
    "scenario_results": ("demand", "weather", "carbon_intensity"),
    "live_context": ("weather", "carbon_intensity"),
}


def share_by_output(
    shares: pd.DataFrame,
    outputs: dict[str, tuple[str, ...]],
    layer: str = "output_table",
    limit: float = AGREED_LIMIT,
) -> pd.DataFrame:
    """Fallback share of each output (or dashboard dataset) in each run, from the inputs it is built from."""
    rows = []
    for run_id, part in shares.groupby("run_id", sort=True):
        by_kind = part.set_index("kind")
        for name, kinds in outputs.items():
            used = by_kind.reindex(list(kinds))
            rows.append(
                {
                    "run_id": run_id,
                    "layer": layer,
                    "output": name,
                    "inputs": "; ".join(kinds),
                    "n_values": int(used["n_values"].sum()),
                    "fallback_values": int(used["fallback_values"].sum()),
                    "share_fallback": _pooled_share(used),
                    "inputs_missing": "; ".join(used.index[used["n_values"].isna()]),
                }
            )
    table = pd.DataFrame(rows)
    table["above_limit"] = table["share_fallback"] > limit
    table["limit"] = limit
    return table


def _pooled_share(used: pd.DataFrame) -> float:
    """Fallback values over all values across the inputs of an output; a large input counts for more."""
    total = used["n_values"].sum()
    return float(used["fallback_values"].sum() / total) if total > 0 else float("nan")


def write_fallback_report(
    values: pd.DataFrame,
    report_dir: str | Path,
    *,
    period: dict[str, str],
    run_report: str | Path | None = None,
    limit: float = AGREED_LIMIT,
    outputs: dict[str, tuple[str, ...]] | None = None,
    datasets: dict[str, tuple[str, ...]] | None = None,
) -> dict[str, Any]:
    """Write the share tables as CSV and add the flagged runs to the run report.

    ``period`` is the date range of the data the runs used; the values table carries no dates of its own.
    """
    shares = share_per_run(values)
    runs = flag_runs(shares, limit)
    by_output = pd.concat(
        [
            share_by_output(shares, OUTPUT_TABLES if outputs is None else outputs, "output_table", limit),
            share_by_output(
                shares, DASHBOARD_DATASETS if datasets is None else datasets, "dashboard_dataset", limit
            ),
        ],
        ignore_index=True,
    )
    write_report_table(shares, report_dir, "fallback_share_by_input")
    write_report_table(runs, report_dir, "fallback_share_by_run")
    write_report_table(by_output, report_dir, "fallback_share_by_output")
    over = by_output[by_output["above_limit"]]
    summary = {
        "limit": limit,
        "runs": int(len(runs)),
        "runs_above_limit": runs.loc[runs["above_limit"], "run_id"].astype(str).tolist(),
        "runs_incomplete": runs.loc[runs["incomplete"], "run_id"].astype(str).tolist(),
        "share_fallback_by_run": {
            str(r): round(float(s), 4) for r, s in zip(runs["run_id"], runs["share_fallback"])
        },
        "outputs_above_limit": {
            str(run): sorted(f"{row.layer}/{row.output}" for row in part.itertuples())
            for run, part in over.groupby("run_id")
        },
        "unclassified_values": int(shares["unclassified_values"].sum()),
    }
    target = run_report or Path(report_dir) / "run_report.json"
    update_run_report(target, "fallback_share", summary, period)
    return {"shares": shares, "runs": runs, "by_output": by_output, "summary": summary}
