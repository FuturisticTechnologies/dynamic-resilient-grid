"""Atomic publishing and a run lock for the shared artifact volume (DRG-196).

Pipeline outputs are written to a staging directory and swapped into place in
one rename, so a reader never sees a half-written file. A run lock stops two
pipeline runs writing the same artifacts at once.

from __future__ import annotations

import json
import os
import shutil
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

LOCK_NAME = "run.lock"
STALE_AFTER_S = 6 * 3600


class RunLockHeld(RuntimeError):
    """Another pipeline run holds the lock on this artifact directory."""


def acquire_run_lock(directory: Path) -> Path:
    """Create the lock file exclusively, so only one run can hold it."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / LOCK_NAME
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise RunLockHeld(f"{path} is held by another run") from exc
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump({"pid": os.getpid(), "started": time.time()}, fh)
    return path


def release_run_lock(directory: Path) -> None:
    (directory / LOCK_NAME).unlink(missing_ok=True)
