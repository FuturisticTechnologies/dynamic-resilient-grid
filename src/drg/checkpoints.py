"""Stage checkpoints for the nightly pipeline (DRG-202).

Each finished stage result is pickled under ``<report_dir>/checkpoints`` and
the manifest records which stages finished, and the fingerprint of the
configuration they ran with. A retry with ``resume=True`` reuses the stages
that finished under the same configuration and re-runs the rest. Once a stage
re-runs, every later stage re-runs too, because its inputs may have changed.

Only point ``resume`` at a checkpoint directory this pipeline wrote itself.

from __future__ import annotations

import hashlib
import json
import pickle
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

from drg.utils.logging_utils import get_logger

log = get_logger(__name__)

T = TypeVar("T")
MANIFEST = "manifest.json"


def config_fingerprint(raw: dict[str, Any], equipment: dict[str, Any] | None) -> str:
    """Stable hash of the settings that every stage result depends on."""
    payload = json.dumps({"raw": raw, "equipment": equipment}, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
