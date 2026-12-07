"""Low Carbon London (UK Data Service study 7857) ingestion.

The published half-hourly release is a set of very large CSVs with the
columns ``LCLid, stdorToU, DateTime, KWH/hh (per half hour)``. They are read
in chunks so the pipeline runs inside the 8 GB RAM stated in the proposal
system requirements; households are folded into fixed-size low-voltage
"neighbourhood" groups (4 x ~120 by default) ordered by a stable hash of the
meter id, and each chunk is aggregated immediately so peak memory stays
proportional to the chunk, not to the dataset. The number of households that
reported in every half-hour is kept alongside the total (DRG-29).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from drg.config import Config
from drg.data.aggregation import (
    DEFAULT_SALT,
    aggregate_household_reads,
    assign_neighbourhoods,
    combine_partial_aggregates,
    finalise_neighbourhood_demand,
    registered_counts,
    to_contract_layout,
)
from drg.data.assignment import assignment_settings, write_assignment_table
from drg.data.quality_summary import summarise_coverage
from drg.data.synthetic import generate_synthetic_neighbourhoods
from drg.utils.io import write_table
from drg.utils.logging_utils import get_logger

log = get_logger(__name__)


# --------------------------------------------------------------------------
# discovery
# --------------------------------------------------------------------------
def discover_lcl_files(cfg: Config) -> list[Path]:
    """Return every candidate raw LCL CSV, sorted for deterministic runs."""
    pattern = cfg.data.get("lcl_glob", "data/raw/**/*.csv")
    root = cfg.paths.root
    if Path(pattern).is_absolute():
        base = Path(pattern)
        files = sorted(base.parent.glob(base.name))
    else:
        files = sorted(root.glob(pattern))
    return [f for f in files if f.is_file() and f.stat().st_size > 0]


def _stable_group(meter_id: str, n_groups: int) -> int:
    digest = hashlib.blake2b(str(meter_id).encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big") % n_groups


def _resolve_columns(columns: Iterable[str], mapping: dict[str, str]) -> dict[str, str]:
    """Match configured column names case/whitespace-insensitively."""
    norm = {str(c).strip().lower(): c for c in columns}
    resolved: dict[str, str] = {}
    for canonical, configured in mapping.items():
        key = str(configured).strip().lower()
        if key in norm:
            resolved[canonical] = norm[key]
            continue
        # tolerate the several published spellings of the energy column
        if canonical == "energy_kwh":
            for candidate in norm:
                if "kwh" in candidate:
                    resolved[canonical] = norm[candidate]
                    break
        elif canonical == "timestamp":
            for candidate in norm:
                if "date" in candidate or "time" in candidate:
                    resolved[canonical] = norm[candidate]
                    break
        elif canonical == "household_id":
            for candidate in norm:
                if "id" in candidate:
                    resolved[canonical] = norm[candidate]
                    break
    return resolved


# --------------------------------------------------------------------------
# chunked load + aggregation
# --------------------------------------------------------------------------
def _iter_chunks(path: Path, chunk_size: int) -> Iterator[pd.DataFrame]:
    yield from pd.read_csv(
        path,
        chunksize=chunk_size,
        low_memory=False,
        on_bad_lines="skip",
    )


def _normalise_chunk(chunk: pd.DataFrame, cols: dict[str, str]) -> pd.DataFrame:
    df = chunk[[cols["household_id"], cols["timestamp"], cols["energy_kwh"]]].copy()
    df.columns = ["household_id", "timestamp", "demand_kwh"]
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce", format="mixed")
    df["demand_kwh"] = pd.to_numeric(df["demand_kwh"], errors="coerce")
    return df.dropna(subset=["timestamp", "household_id", "demand_kwh"])


def _scan_household_ids(files: list[Path], mapping: dict[str, str], chunk_size: int) -> set[str]:
    """First pass: collect meter ids only, so membership can be fixed up front."""
    ids: set[str] = set()
    for path in files:
        header = pd.read_csv(path, nrows=0)
        cols = _resolve_columns(header.columns, mapping)
        if "household_id" not in cols:
            log.warning("skipping %s: cannot resolve the household id column", path.name)
            continue
        for chunk in pd.read_csv(
            path, usecols=[cols["household_id"]], chunksize=chunk_size, on_bad_lines="skip"
        ):
            ids.update(chunk[cols["household_id"]].dropna().astype(str).unique().tolist())
    return ids


def load_lcl_halfhourly(cfg: Config, files: list[Path] | None = None) -> pd.DataFrame:
    """Aggregate raw LCL meter readings into neighbourhood half-hourly demand.

    Households are assigned to ``n_neighbourhoods`` fixed-size groups of
    ``households_per_neighbourhood`` meters (see
    :func:`drg.data.aggregation.assign_neighbourhoods`). Returns the columns in
    :data:`drg.data.aggregation.AGGREGATE_COLUMNS`, including the number of
    households that actually reported in each half-hour.
    """
    files = files if files is not None else discover_lcl_files(cfg)
    if not files:
        raise FileNotFoundError(
            "No Low Carbon London CSV files found. Place the study 7857 "
            f"half-hourly extract under {cfg.paths.raw_dir} or leave "
            "data.synthetic.enabled true to use the calibrated fallback."
        )

    n_groups = int(cfg.data.get("n_neighbourhoods", 4))
    per_group = int(cfg.data.get("households_per_neighbourhood", 120))
    min_cov = float(cfg.data.get("min_household_coverage", 0.5))
    mapping = cfg.data["column_map"]
    chunk_size = int(cfg.data.get("chunk_size", 1_000_000))

    salt = str(cfg.data.get("assignment_salt", DEFAULT_SALT))
    membership = assign_neighbourhoods(
        _scan_household_ids(files, mapping, chunk_size), n_groups, per_group, salt
    )
    write_assignment_table(membership, assignment_settings(cfg), cfg.paths.interim_dir)
    log.info(
        "neighbourhood membership: %s",
        ", ".join(f"{k}={v}" for k, v in sorted(registered_counts(membership).items())),
    )

    parts: list[pd.DataFrame] = []
    total_rows = 0
    for path in files:
        log.info("reading %s (%.1f MB)", path.name, path.stat().st_size / 1e6)
        for chunk in _iter_chunks(path, chunk_size):
            cols = _resolve_columns(chunk.columns, mapping)
            missing = {"household_id", "timestamp", "energy_kwh"} - cols.keys()
            if missing:
                log.warning("skipping %s: cannot resolve columns %s", path.name, missing)
                break
            df = _normalise_chunk(chunk, cols)
            if df.empty:
                continue
            parts.append(aggregate_household_reads(df, membership))
            total_rows += len(df)

    partial = combine_partial_aggregates(parts)
    if partial.empty:
        raise ValueError("LCL files were found but no usable rows could be parsed.")

    out = finalise_neighbourhood_demand(partial, registered_counts(membership), min_cov)
    log.info(
        "aggregated %s raw readings -> %s neighbourhood rows",
        f"{total_rows:,}",
        f"{len(out):,}",
    )
    return out


# --------------------------------------------------------------------------
# cleaning
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class QualityRules:
    """The written cleaning rules for one run (DRG-143). Recorded in the run report."""

    expected_periods_per_day: int = 48
    min_coverage: float = 0.8
    max_gap_periods: int = 6
    outlier_mad_threshold: float = 3.5

    @classmethod
    def from_config(cls, cfg: Config) -> QualityRules:
        q = cfg.data.get("quality", {})
        return cls(
            expected_periods_per_day=int(q.get("expected_periods_per_day", 48)),
            min_coverage=float(q.get("min_coverage", 0.8)),
            max_gap_periods=int(q.get("max_gap_periods", 6)),
            outlier_mad_threshold=float(q.get("outlier_mad_threshold", 3.5)),
        )


def robust_outlier_mask(values: pd.Series, threshold: float) -> pd.Series:
    """True where a present reading lies more than ``threshold`` x MAD from the median.

    The median and median absolute deviation (MAD) are taken over the present
    readings. When more than half the readings are identical the MAD is zero,
    so the mean absolute deviation is used instead; a lone spike on a flat line
    is still caught. Nothing is clipped here: callers set flagged readings to
    missing so the gap rule decides what happens to them.
    """
    obs = values.dropna()
    if obs.empty:
        return pd.Series(False, index=values.index)
    med = float(obs.median())
    dev = (obs - med).abs()
    scale = float(dev.median())
    if not scale > 0:
        scale = float(dev.mean())
    if not np.isfinite(scale) or scale <= 0:
        return pd.Series(False, index=values.index)
    return ((values - med).abs() > threshold * scale).astype(bool)


def short_gap_mask(values: pd.Series, max_len: int) -> pd.Series:
    """True for missing readings that belong to a run of at most ``max_len`` periods.

    Measuring whole runs (rather than letting ``interpolate(limit=...)`` fill the
    first ``max_len`` points of any run) keeps every longer gap entirely missing.
    """
    missing = values.isna()
    run = (missing != missing.shift()).cumsum()
    run_len = missing.groupby(run).transform("sum")
    return missing & (run_len <= max_len)


def clean_demand_with_report(df: pd.DataFrame, cfg: Config) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Clean neighbourhood demand and return ``(cleaned, quality_per_neighbourhood)``.

    Rules, applied per neighbourhood in this order (see :class:`QualityRules`):

    1. **Low-coverage days (DRG-143).** A calendar day with fewer than
       ``min_coverage`` x ``expected_periods_per_day`` readings present (39 of
       48 by default) is excluded in full. Presence is counted on the readings
       as they arrived, before any repair, so repaired values cannot rescue a
       thin day. Excluded days are never partly counted or used as anchors.
    2. **Implausible readings (DRG-143).** Readings more than
       ``outlier_mad_threshold`` x MAD from the neighbourhood median are set to
       missing. They are never clipped.
    3. **Gap repair (DRG-37).** A run of at most ``max_gap_periods`` missing
       half-hours is filled by time interpolation. Longer runs stay missing and
       their rows are dropped.

    Half-hours masked for low household coverage arrive as NaN demand and go
    through the same rules. ``n_households`` keeps the count that actually
    reported (0 for a filled-in half-hour) and ``is_imputed`` flags rows whose
    demand was filled in.
    """
    rules = QualityRules.from_config(cfg)

    cleaned: list[pd.DataFrame] = []
    report: list[dict[str, object]] = []
    for nid, sub in df.groupby("neighbourhood_id", observed=True):
        sub = sub.sort_values("timestamp").drop_duplicates("timestamp")
        full = pd.date_range(sub["timestamp"].min(), sub["timestamp"].max(), freq="30min")
        sub = sub.set_index("timestamp").reindex(full)
        sub.index.name = "timestamp"
        sub["neighbourhood_id"] = nid
        # Household counts: a half-hour with no row had no meter reporting, so
        # its contributing count is 0; the registered size is a site property.
        if "n_households_registered" not in sub:
            sub["n_households_registered"] = sub["n_households"]
        sub["n_households_registered"] = sub["n_households_registered"].ffill().bfill()
        sub["n_households"] = sub["n_households"].fillna(0)
        if "demand_observed_kwh" in sub:
            sub["household_coverage"] = (
                sub["n_households"] / sub["n_households_registered"].replace(0, np.nan)
            ).fillna(0.0)

        raw = sub["demand_kwh"]
        day = pd.Series(sub.index.date, index=sub.index)

        # 1. low-coverage days: judged on readings present before any repair
        present_per_day = raw.groupby(day).count()
        day_ok = (present_per_day / rules.expected_periods_per_day) >= rules.min_coverage
        excluded_days = set(present_per_day.index[~day_ok.to_numpy()])
        keep = ~day.isin(excluded_days).to_numpy()

        values = raw.where(keep)

        # 2. implausible readings: flagged and set to missing, never clipped
        flagged = robust_outlier_mask(values, rules.outlier_mad_threshold).to_numpy()
        values = values.mask(flagged)

        # 3. short gaps repaired by time interpolation; longer gaps stay missing
        short = short_gap_mask(values, rules.max_gap_periods)
        interpolated = values.interpolate(method="time", limit_area="inside")
        repaired = values.where(~short, interpolated).where(keep)

        raw_missing = raw.isna().to_numpy()
        filled = (raw_missing & keep) & repaired.notna().to_numpy()
        outliers = flagged & keep
        left_missing = keep & repaired.isna().to_numpy()

        report.append(
            {
                "neighbourhood_id": nid,
                "days_total": int(present_per_day.size),
                "days_excluded": len(excluded_days),
                "days_retained": int(present_per_day.size - len(excluded_days)),
                "half_hours_present": int(raw.notna().sum()),
                "outliers_flagged": int(outliers.sum()),
                "gaps_filled": int(filled.sum()),
                "readings_treated": int(outliers.sum() + filled.sum()),
                "half_hours_left_missing": int(left_missing.sum()),
            }
        )

        sub["demand_kwh"] = repaired
        sub["is_imputed"] = (raw_missing | flagged) & repaired.notna().to_numpy()
        if "demand_per_household_kwh" in sub:
            sub["demand_per_household_kwh"] = repaired / sub["n_households_registered"].replace(0, np.nan)

        sub = sub[keep].dropna(subset=["demand_kwh"])
        cleaned.append(sub.reset_index())

    out = pd.concat(cleaned, ignore_index=True)
    out["n_households"] = out["n_households"].astype(int)
    out["n_households_registered"] = out["n_households_registered"].astype(int)
    quality = pd.DataFrame(report)
    log.info(
        "cleaning: %s -> %s rows retained (%.1f%%); %s days excluded, %s readings treated",
        f"{len(df):,}",
        f"{len(out):,}",
        100.0 * len(out) / max(len(df), 1),
        int(quality["days_excluded"].sum()),
        int(quality["readings_treated"].sum()),
    )
    return out.sort_values(["neighbourhood_id", "timestamp"]).reset_index(drop=True), quality


def clean_demand(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Cleaned demand only; see :func:`clean_demand_with_report` for the rules and report."""
    out, _ = clean_demand_with_report(df, cfg)
    return out


def write_quality_report(quality: pd.DataFrame, rules: QualityRules, path: Path) -> dict[str, object]:
    """Persist the per-neighbourhood data-quality counts for ``run_report.json``."""
    counts = [c for c in quality.columns if c != "neighbourhood_id"]
    payload: dict[str, object] = {
        "rules": asdict(rules),
        "totals": {c: int(quality[c].sum()) for c in counts},
        "neighbourhoods": quality.to_dict(orient="records"),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return payload


def write_coverage_report(
    coverage: pd.DataFrame, cleaned: pd.DataFrame, source: str, path: Path
) -> dict[str, object]:
    """Day-group coverage per neighbourhood, stamped with the date of the data (DRG-158)."""
    payload: dict[str, object] = {
        "source": source,
        "data_date": str(pd.to_datetime(cleaned["timestamp"]).max()),
        "neighbourhoods": coverage.to_dict(orient="records"),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return payload


def read_quality_report(path: Path) -> dict[str, object] | None:
    """The last written data-quality report, or None when none exists yet."""
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
# public entry point
# --------------------------------------------------------------------------
def _observed_temperature(cfg: Config, index: pd.DatetimeIndex) -> pd.Series | None:
    """Real ERA5 temperature for the study period, or None when offline."""
    try:
        from drg.data.external_apis import build_temperature_series

        frame = build_temperature_series(
            index,
            latitude=float(cfg.external["latitude"]),
            longitude=float(cfg.external["longitude"]),
            api_key=cfg.openweather_key,
            cache_dir=cfg.paths.external_dir,
            allow_network=True,
            seed=cfg.seed,
        )
        if frame.empty or frame["source"].iloc[0] == "synthetic":
            return None
        return pd.Series(frame["temperature_c"].to_numpy(), index=index)
    except Exception as exc:  # pragma: no cover - network dependent
        log.warning("could not fetch observed temperature for the fallback dataset: %s", exc)
        return None


def build_neighbourhood_demand(cfg: Config, force: bool = False) -> pd.DataFrame:
    """Produce (and cache) the processed neighbourhood demand table.

    Uses real Low Carbon London data when present, otherwise falls back to the
    calibrated synthetic generator so the whole framework is runnable offline.
    """
    target = cfg.paths.neighbourhood_demand
    if target.exists() and not force:
        log.info("using cached %s", target.name)
        return pd.read_parquet(target)

    try:
        raw = load_lcl_halfhourly(cfg)
        source = "low-carbon-london"
    except FileNotFoundError as exc:
        if not cfg.data.get("synthetic", {}).get("enabled", True):
            raise
        log.warning("%s", exc)
        log.warning("falling back to the calibrated synthetic generator")
        syn = cfg.data["synthetic"]
        index = pd.date_range(syn["start"], syn["end"], freq="30min", inclusive="left")
        raw = generate_synthetic_neighbourhoods(
            start=syn["start"],
            end=syn["end"],
            n_neighbourhoods=int(syn["n_neighbourhoods"]),
            households_per_neighbourhood=int(syn["households_per_neighbourhood"]),
            seed=cfg.seed,
            temperature=_observed_temperature(cfg, index),
            min_household_coverage=float(cfg.data.get("min_household_coverage", 0.5)),
            layout="reporting",  # the cleaning stage works on the DRG-29 aggregation layout
        )
        source = "synthetic"

    # coverage is measured on the raw series, before gap repair hides the gaps (DRG-158)
    coverage = summarise_coverage(
        raw, value_col="demand_kwh", max_short_gap_periods=QualityRules.from_config(cfg).max_gap_periods
    )
    keep_temp = "temperature_c" in raw.columns
    cleaned, quality = clean_demand_with_report(raw[[c for c in raw.columns if c != "temperature_c"]], cfg)
    if keep_temp:
        cleaned = cleaned.merge(
            raw[["timestamp", "neighbourhood_id", "temperature_c"]],
            on=["timestamp", "neighbourhood_id"],
            how="left",
        )
    cleaned = to_contract_layout(cleaned)
    cleaned["source"] = source
    write_table(cleaned, target)
    write_quality_report(quality, QualityRules.from_config(cfg), cfg.paths.report_dir / "data_quality.json")
    write_coverage_report(coverage, cleaned, source, cfg.paths.report_dir / "data_coverage.json")
    log.info("wrote %s (%s rows, source=%s)", target, f"{len(cleaned):,}", source)
    return cleaned
