"""Auditable household -> neighbourhood assignment record (DRG-144).

The assignment itself lives in :func:`drg.data.aggregation.assign_neighbourhoods`.
This module adds what an analyst needs around it:

* the settings that define the rule (salt, group size, group count) and a
  stable hash of them, so a table can always be tied to the config that made it;
* the assignment table written to ``data/interim`` with that hash in the file
  name and a JSON sidecar;
* a plain-language statement of the rule for the run report (AS-01:
  neighbourhoods stand in for LV feeders, they are not physical assets);
* a check that a table on disk still matches the current config.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pandas as pd

from drg.data.aggregation import DEFAULT_SALT, registered_counts
from drg.utils.logging_utils import get_logger

log = get_logger(__name__)

ALGORITHM = "blake2b-64(salt|household_id) rank, round-robin deal"
TABLE_PREFIX = "neighbourhood_assignment"


def assignment_settings(cfg: Any) -> dict[str, Any]:
    """The inputs that fully determine the assignment, read from config."""
    data = cfg.data
    return {
        "algorithm": ALGORITHM,
        "salt": str(data.get("assignment_salt", DEFAULT_SALT)),
        "n_neighbourhoods": int(data.get("n_neighbourhoods", 4)),
        "households_per_neighbourhood": int(data.get("households_per_neighbourhood", 120)),
    }


def assignment_config_hash(settings: Mapping[str, Any], length: int = 12) -> str:
    """Stable short hash of the assignment settings."""
    payload = json.dumps(dict(settings), sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:length]


def assignment_table(membership: Mapping[str, str], config_hash: str) -> pd.DataFrame:
    """Sorted ``household_id, neighbourhood_id, config_hash`` table."""
    table = pd.DataFrame(sorted(membership.items()), columns=["household_id", "neighbourhood_id"])
    table["config_hash"] = config_hash
    return table


def assignment_paths(interim_dir: Path, config_hash: str) -> tuple[Path, Path]:
    base = Path(interim_dir) / f"{TABLE_PREFIX}_{config_hash}"
    return base.with_suffix(".csv"), base.with_suffix(".json")


def write_assignment_table(
    membership: Mapping[str, str], settings: Mapping[str, Any], interim_dir: Path
) -> Path:
    """Write the table (CSV) and its settings sidecar (JSON); return the CSV path."""
    digest = assignment_config_hash(settings)
    csv_path, json_path = assignment_paths(interim_dir, digest)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    assignment_table(membership, digest).to_csv(csv_path, index=False, lineterminator="\n")
    sidecar = {
        "config_hash": digest,
        "settings": dict(settings),
        "n_households": len(membership),
        "registered_counts": dict(sorted(registered_counts(membership).items())),
    }
    json_path.write_text(json.dumps(sidecar, indent=2, sort_keys=True), encoding="utf-8")
    log.info("wrote neighbourhood assignment %s (config %s)", csv_path.name, digest)
    return csv_path


def verify_assignment_table(csv_path: Path, settings: Mapping[str, Any]) -> bool:
    """True when the table on disk was built from exactly these settings."""
    path = Path(csv_path)
    if not path.exists():
        return False
    stored = pd.read_csv(path, usecols=["config_hash"], nrows=1)
    return bool(len(stored)) and stored["config_hash"].iloc[0] == assignment_config_hash(settings)


def assignment_rule_statement(settings: Mapping[str, Any]) -> str:
    """Plain-language rule for the run report (AS-01)."""
    return (
        f"Each household is ranked by a BLAKE2b hash of '<salt>|<household id>' "
        f"(salt '{settings['salt']}'), independent of row order and with no random draw. "
        f"The first {settings['n_neighbourhoods']} x {settings['households_per_neighbourhood']} "
        f"households are dealt round-robin into {settings['n_neighbourhoods']} neighbourhoods "
        f"of {settings['households_per_neighbourhood']}; the rest are excluded. "
        "Neighbourhoods are a statistical proxy for LV feeders (AS-01): results hold per group "
        "but cannot be mapped to a physical asset."
    )


def assignment_report(cfg: Any) -> dict[str, Any]:
    """JSON-ready block for ``run_report.json``."""
    settings = assignment_settings(cfg)
    digest = assignment_config_hash(settings)
    csv_path, _ = assignment_paths(cfg.paths.interim_dir, digest)
    return {
        "rule": assignment_rule_statement(settings),
        "settings": settings,
        "config_hash": digest,
        "table": str(csv_path),
        "table_matches_config": verify_assignment_table(csv_path, settings),
        "assumption": "AS-01",
    }
