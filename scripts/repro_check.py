"""Nightly reproducibility check (DRG-176).

Runs the offline pipeline twice on synthetic data, each run in its own data and
artifact folders. It then compares the run report and key outputs by SHA-256 and
fails on any difference. Each run is also timed against the one-hour limit (AC-01).

    python scripts/repro_check.py --out artifacts/repro
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

RUNTIME_LIMIT_S = 3600
RUN_COMMAND = [sys.executable, "-m", "drg.cli", "run-all", "--offline", "--no-lstm"]

# fields that change between runs for reasons other than the result
VOLATILE_KEYS = {"generated_at", "started_at", "finished_at", "created_at", "runtime_seconds", "elapsed_seconds"}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalise(obj):
    """Drop volatile fields recursively so two identical runs hash the same."""
    if isinstance(obj, dict):
        return {k: normalise(v) for k, v in obj.items() if k not in VOLATILE_KEYS}
    if isinstance(obj, list):
        return [normalise(v) for v in obj]
    return obj


def report_hash(path: Path) -> str:
    payload = json.dumps(normalise(json.loads(path.read_text(encoding="utf-8"))), sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
