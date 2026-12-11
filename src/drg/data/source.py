"""Choosing the data source: synthetic by default, licensed only when configured (DRG-178).

The licensed extract is read in place through the managed identity, in chunks, and only
neighbourhood aggregates are written out. Switching sources is configuration, not code.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

SOURCES = ("synthetic", "licensed")


@dataclass(frozen=True)
class DataSource:
    name: str
    licensed_path: str | None = None


def resolve_source(data_cfg: Mapping, env: Mapping[str, str]) -> DataSource:
    """Pick the data source from the config, then require the licensed path if needed."""
    name = str(env.get("DRG_DATA_SOURCE") or data_cfg.get("source") or "synthetic").strip().lower()
    if name not in SOURCES:
        raise ValueError(f"unknown data source {name!r}; expected one of {SOURCES}")
    if name == "synthetic":
        return DataSource("synthetic")

    path = env.get("DRG_LICENSED_PATH") or (data_cfg.get("licensed") or {}).get("path")
    if not path:
        raise ValueError("licensed data selected but DRG_LICENSED_PATH is not set")
    return DataSource("licensed", str(path))


def provenance(source: DataSource) -> dict[str, str]:
    """Record which source produced the run. The path itself is hashed, not stored."""
    import hashlib

    record = {"source": source.name}
    if source.licensed_path:
        record["licensed_path_sha256"] = hashlib.sha256(source.licensed_path.encode("utf-8")).hexdigest()
    return record


# columns that identify a household and must never reach an output
RAW_IDENTIFIERS = frozenset({"householdid", "lclid", "household_id"})


def assert_aggregate_only(columns) -> None:
    """Refuse to write an output that still carries household identifiers."""
    leaked = sorted(str(c) for c in columns if str(c).lower() in RAW_IDENTIFIERS)
    if leaked:
        raise ValueError(f"output carries household identifiers: {leaked}")
